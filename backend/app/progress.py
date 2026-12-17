"""Progress summaries (group 6a): computed from the statements the gateway let through, per registration (so per person
and course, never per class or licence). They can always be rebuilt from the LRS (6c). Plan: GROUP-6-PLAN.md decision 9.

- ``progress_aus``: one row per AU the person opened: completed / passed / failed (with dates), best score for graded AUs,
  time from ``terminated`` durations, satisfied (the AU's moveOn rule is met).
- ``progress_courses``: one row per registration: not_started / in_progress / completed / passed / failed, how many AUs
  are satisfied of those that count (moveOn NotApplicable does not count), total time, last activity.
When a block or the course becomes satisfied for the first time, the platform sends the cmi5 ``satisfied`` statement for
it (6c: blocks too; ``progress_courses.blocks_satisfied`` remembers which blocks were announced)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import cmi5
from app.models import Cmi5Launch, Cmi5Registration, ContentAu, ContentCourse, ContentVersion, ProgressAu, ProgressCourse


async def au_row(session: AsyncSession, registration_id, au_iri: str, now: datetime) -> ProgressAu:
    row = await session.get(ProgressAu, (registration_id, au_iri), with_for_update=True)
    if row is None:
        row = ProgressAu(registration_id=registration_id, au_iri=au_iri, first_launched_at=now, last_at=now, seconds_spent=0)
        session.add(row)
        await session.flush()
    return row


async def course_row(session: AsyncSession, registration_id) -> ProgressCourse:
    row = await session.get(ProgressCourse, registration_id, with_for_update=True)
    if row is None:
        row = ProgressCourse(registration_id=registration_id, status="not_started", aus_satisfied=0, aus_counted=0, seconds_spent=0)
        session.add(row)
        await session.flush()
    return row


def _scaled(st: dict) -> float | None:
    result = st.get("result") if isinstance(st.get("result"), dict) else {}
    score = result.get("score") if isinstance(result.get("score"), dict) else {}
    s = score.get("scaled")
    return float(s) if isinstance(s, (int, float)) and not isinstance(s, bool) and -1 <= s <= 1 else None


async def apply(session: AsyncSession, reg: Cmi5Registration, launch: Cmi5Launch, au: ContentAu,
                accepted: list[tuple[str | None, dict]], now: datetime) -> None:
    """Record what the accepted statements of one request mean (in order). The caller holds the launch row lock."""
    pa = await au_row(session, reg.id, au.au_id, now)
    graded = au.mastery_score is not None
    for name, st in accepted:
        pa.last_at = now
        if name == "initialized":
            launch.initialized_at = launch.initialized_at or now
        elif name == "completed":
            pa.completed_at = pa.completed_at or now
        elif name in ("passed", "failed"):
            if name == "passed":
                pa.passed_at = pa.passed_at or now
            else:
                pa.failed_at = now
            s = _scaled(st)
            if graded and s is not None and (pa.score_scaled is None or s > float(pa.score_scaled)):
                pa.score_scaled = s
        elif name == "terminated":
            launch.terminated_at = now
            pa.seconds_spent += cmi5.duration_seconds((st.get("result") or {}).get("duration")) or 0
    if pa.satisfied_at is None and cmi5.au_satisfied(au.move_on, pa.completed_at is not None, pa.passed_at is not None):
        pa.satisfied_at = now
    await session.flush()


async def recompute(session: AsyncSession, reg: Cmi5Registration, version_id, now: datetime) -> tuple[list[str], bool]:
    """Refresh the course row from the AU rows. Returns the publisher ids of the blocks that have JUST become satisfied
    and whether the course just has: the caller sends ``satisfied`` for each (cmi5 9.3.9). An AU with moveOn
    NotApplicable counts as satisfied from the start of the registration (9.6.1.1)."""
    pc = await course_row(session, reg.id)
    aus = (await session.execute(select(ContentAu).where(ContentAu.version_id == version_id))).scalars().all()
    counted = {a.au_id for a in aus if a.move_on != "NotApplicable"}
    rows = (await session.execute(select(ProgressAu).where(ProgressAu.registration_id == reg.id))).scalars().all()
    satisfied_ids = {r.au_iri for r in rows if r.satisfied_at is not None} | {a.au_id for a in aus if a.move_on == "NotApplicable"}
    new_blocks: list[str] = []
    if rows:
        version = await session.get(ContentVersion, version_id)
        for b in version.blocks or []:
            if b["block_id"] not in pc.blocks_satisfied and set(b["au_ids"]) <= satisfied_ids:
                new_blocks.append(b["block_id"])
        if new_blocks:
            pc.blocks_satisfied = [*pc.blocks_satisfied, *new_blocks]
    mine = [r for r in rows if r.au_iri in counted]
    satisfied_n = sum(1 for r in mine if r.satisfied_at is not None)
    pc.aus_counted, pc.aus_satisfied = len(counted), satisfied_n
    pc.seconds_spent = sum(r.seconds_spent for r in rows)
    pc.last_at = max((r.last_at for r in rows), default=None)
    pc.updated_at = now
    done = bool(rows) and satisfied_n == len(counted)
    newly = done and pc.satisfied_at is None
    if done:
        pc.satisfied_at = pc.satisfied_at or now
        pc.status = "passed" if any(r.passed_at for r in mine) else "completed"
    elif any(r.failed_at and not r.passed_at for r in mine):
        pc.status = "failed"
    else:
        pc.status = "in_progress" if rows else "not_started"
    await session.flush()
    return new_blocks, newly


async def course_iri(session: AsyncSession, course_id) -> str:
    return (await session.get(ContentCourse, course_id)).cmi5_course_id
