"""Group 6c: rebuild the progress tables from the LRS (GROUP-6-PLAN: "progress can always be rebuilt from the LRS").

The LRS holds every statement the gateway let through; ``progress_aus`` / ``progress_courses`` are summaries of them.
This tool reads a registration's statements back (oldest first) and recomputes both tables with the same rules as
app/progress.py. It sends nothing to the LRS (no ``satisfied`` statement) and never deletes a registration.

Run by the owner (laptop, later the server), a DRY RUN by default: it prints what would change and rolls back.

    docker compose -f docker-compose.dev.yml exec api python -m app.rebuild_progress            # every registration, dry run
    docker compose -f docker-compose.dev.yml exec api python -m app.rebuild_progress --course <course id>
    docker compose -f docker-compose.dev.yml exec api python -m app.rebuild_progress --registration <id> --apply

The output lists registrations by id only (never a name)."""

from __future__ import annotations

import argparse
import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import cmi5, cmi5_launch, lrs, progress
from app.db import AsyncSessionLocal
from app.models import Cmi5Launch, Cmi5Registration, ContentAu, ContentCourse, ProgressAu, ProgressCourse

PAGE = 500


async def statements_of(registration: uuid.UUID) -> list[dict]:
    """Every statement of a registration, oldest first (follows the LRS's ``more`` links)."""
    out: list[dict] = []
    params: dict | None = {"registration": str(registration), "ascending": "true", "limit": PAGE}
    path = "statements"
    while True:
        resp = await lrs.request("GET", path, params=params)
        if resp.status_code != 200:
            raise lrs.LrsUnavailable(f"statements: {resp.status_code}")
        data = resp.json()
        out.extend(data.get("statements") or [])
        more = data.get("more") or ""
        if not more:
            return out
        # ``more`` is a path from the LRS root ("/xapi/statements?...&from=..."): keep what follows "/statements"
        path, params = "statements" + more.split("/statements", 1)[1], None


def _when(st: dict) -> datetime | None:
    raw = st.get("timestamp") or st.get("stored")
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")) if isinstance(raw, str) else None
    except ValueError:
        return None


def _inside(obj_id, au_iri: str) -> bool:
    return isinstance(obj_id, str) and (obj_id == au_iri or any(obj_id.startswith(au_iri.rstrip("/:") + s) for s in ":/#"))


@dataclass
class AuState:
    au: ContentAu
    first: datetime | None = None
    last: datetime | None = None
    completed: datetime | None = None
    passed: datetime | None = None
    failed: datetime | None = None
    satisfied: datetime | None = None
    score: float | None = None
    seconds: int = 0
    seen: bool = False


@dataclass
class Report:
    registration: uuid.UUID
    is_test: bool
    before: tuple | None
    after: tuple | None
    statements: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return self.before != self.after


def compute(aus: list[ContentAu], statements: list[dict], platform_ids: dict[str, str] | None = None) -> dict[str, AuState]:
    """Per AU, what the statements say (same meaning as app/progress.apply). ``platform_ids`` maps each publisher AU id to
    the platform's id for it (6c): statements name the AU by the platform's id; older ones by the publisher's."""
    state = {a.au_id: AuState(a) for a in aus}
    names = {a.au_id: {a.au_id, (platform_ids or {}).get(a.au_id, a.au_id)} for a in aus}
    for st in statements:
        obj = (st.get("object") or {}).get("id")
        when = _when(st)
        verb = cmi5.CMI5_VERB.get((st.get("verb") or {}).get("id"))
        ctx = st.get("context") if isinstance(st.get("context"), dict) else {}
        defined = verb is not None and (any(obj in n for n in names.values()) or cmi5._has_category(ctx, cmi5.CMI5_CATEGORY))
        for iri, s in state.items():
            if not any(_inside(obj, n) for n in names[iri]):
                continue
            s.seen = True
            if when:
                s.first = min(s.first, when) if s.first else when
                s.last = max(s.last, when) if s.last else when
            if not defined or obj not in names[iri]:
                continue
            if verb == "completed":
                s.completed = s.completed or when
            elif verb == "passed":
                s.passed = s.passed or when
                scaled = progress._scaled(st)
                if s.au.mastery_score is not None and scaled is not None and (s.score is None or scaled > s.score):
                    s.score = scaled
            elif verb == "failed":
                s.failed = when
                scaled = progress._scaled(st)
                if s.au.mastery_score is not None and scaled is not None and (s.score is None or scaled > s.score):
                    s.score = scaled
            elif verb == "terminated":
                s.seconds += cmi5.duration_seconds((st.get("result") or {}).get("duration")) or 0
            if s.satisfied is None and (verb == "satisfied" or cmi5.au_satisfied(
                    s.au.move_on, s.completed is not None, s.passed is not None)):
                s.satisfied = when
    return state


def _summary(pc: ProgressCourse | None) -> tuple | None:
    return None if pc is None else (pc.status, pc.aus_satisfied, pc.aus_counted, pc.seconds_spent)


async def rebuild_one(session: AsyncSession, reg: Cmi5Registration) -> Report:
    before = _summary(await session.get(ProgressCourse, reg.id))
    version_id = (await session.execute(select(Cmi5Launch.version_id).where(Cmi5Launch.registration_id == reg.id)
                                        .order_by(Cmi5Launch.launched_at.desc()).limit(1))).scalar_one_or_none()
    report = Report(reg.id, reg.is_test, before, before)
    if version_id is None:
        report.notes.append("never launched: left as it is")
        return report
    aus = list((await session.execute(select(ContentAu).where(ContentAu.version_id == version_id))).scalars())
    sts = await statements_of(reg.id)
    report.statements = len(sts)
    course = await session.get(ContentCourse, reg.course_id)
    state = compute(aus, sts, {a.au_id: cmi5_launch.au_iri(course, a) for a in aus})
    await session.execute(delete(ProgressAu).where(ProgressAu.registration_id == reg.id))
    await session.flush()
    for s in state.values():
        if not s.seen:
            continue
        session.add(ProgressAu(
            registration_id=reg.id, au_iri=s.au.au_id, first_launched_at=s.first or s.last, last_at=s.last or s.first,
            completed_at=s.completed, passed_at=s.passed, failed_at=s.failed, satisfied_at=s.satisfied,
            score_scaled=s.score, seconds_spent=s.seconds))
    await session.flush()
    pc = await progress.course_row(session, reg.id)
    pc.satisfied_at = None  # recompute sets it again when the course is done; then the true moment below
    await progress.recompute(session, reg, version_id, datetime.now().astimezone())
    sat = [s.satisfied for s in state.values() if s.seen and s.satisfied]
    if pc.satisfied_at is not None and sat:
        pc.satisfied_at = max(sat)
    await session.flush()
    report.after = _summary(pc)
    return report


async def rebuild(session: AsyncSession, *, course_id: uuid.UUID | None = None,
                  registration_id: uuid.UUID | None = None) -> list[Report]:
    q = select(Cmi5Registration).order_by(Cmi5Registration.created_at, Cmi5Registration.id)
    if course_id:
        q = q.where(Cmi5Registration.course_id == course_id)
    if registration_id:
        q = q.where(Cmi5Registration.id == registration_id)
    return [await rebuild_one(session, reg) for reg in (await session.execute(q)).scalars().all()]


def _fmt(t: tuple | None) -> str:
    return "-" if t is None else f"{t[0]} {t[1]}/{t[2]} {t[3]}s"


async def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Rebuild progress from the LRS (dry run unless --apply).")
    ap.add_argument("--course", type=uuid.UUID)
    ap.add_argument("--registration", type=uuid.UUID)
    ap.add_argument("--apply", action="store_true", help="write the result (default: show it and roll back)")
    args = ap.parse_args(argv)
    async with AsyncSessionLocal() as session:
        try:
            reports = await rebuild(session, course_id=args.course, registration_id=args.registration)
        except lrs.LrsUnavailable as exc:
            await session.rollback()
            print(f"The LRS did not answer ({exc}). Nothing changed.")
            return 2
        for r in reports:
            mark = "CHANGED" if r.changed else "same   "
            kind = "test" if r.is_test else "real"
            print(f"{mark} {r.registration} {kind:4} {r.statements:4} statements  {_fmt(r.before)}  ->  {_fmt(r.after)}"
                  + (f"  ({'; '.join(r.notes)})" if r.notes else ""))
        changed = sum(r.changed for r in reports)
        if args.apply:
            await session.commit()
            print(f"{len(reports)} registrations checked, {changed} changed. WRITTEN.")
        else:
            await session.rollback()
            print(f"{len(reports)} registrations checked, {changed} would change. DRY RUN: nothing was written "
                  "(add --apply to write).")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
