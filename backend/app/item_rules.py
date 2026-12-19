"""Rules inside a teacher's course (group 7c). Plan: docs/GROUP-7-PLAN.md decisions 8-12.

Three things per section and item, stored on the row (migration 0009 already holds the columns):
- **completion rule** (items only, ``teaching_items.completion_rule``): ``none`` / ``viewed`` / ``done`` (the student
  marks it) for a page, file or link; ``none`` / ``moveon`` (what the lesson's own cmi5 moveOn says) / ``completed`` /
  ``passed`` / ``score:N`` (best score at least N %) for a lesson. Empty = the default: ``viewed``, ``moveon``.
- **conditions to open** (``conditions`` JSON): ``{"op": "all"|"any", "rules": [...], "only": {...}}``. A rule is
  ``{"type": "item", "item_id", "need": complete|passed|failed|score_min|score_max, "value"}`` or
  ``{"type": "section", "section_id"}`` (that section complete). ``only`` = ``{"group_ids": [...], "student_ids": [...]}``:
  the section or item exists only for those students (decision 8); others never see it. Dates stay the row's own
  available_from / until. A section's conditions apply to everything in it; ``in_order`` on a section: an item opens
  after the counted items above it are complete. The tree has one level now (nested AND / OR later, same JSON).
- **hide when locked** (items): a locked item is not listed at all instead of showing the padlock and its reason.

NOTHING is stored as "unlocked" (findings, mistake 1): locks are computed from the records every time, so they follow
the records, the dates and the teacher's overrides. Completion depends only on records (item_progress, the lesson's
cmi5 progress) and overrides, never on locks, so evaluating can never loop. A teacher's override: ``complete`` counts
as complete whatever the rule; ``excused`` takes the item out of the student's count and meets the conditions that ask
for it complete, passed or a minimum score (not "failed" / "score at most")."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    ClassGroup, ClassGroupMember, Cmi5Registration, ItemProgress, ProgressAu, TeachingItem, TeachingSection,
)

PLAIN_RULES = ("none", "viewed", "done")
LESSON_RULES = ("none", "moveon", "completed", "passed")
NEEDS = ("complete", "passed", "failed", "score_min", "score_max")
LESSON_NEEDS = ("passed", "failed", "score_min", "score_max")
MAX_RULES = 20
MAX_ONLY = 300


class RuleError(ValueError):
    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code


def default_rule(kind: str) -> str:
    return "moveon" if kind == "lesson" else "viewed"


def rule_of(it: TeachingItem) -> str:
    return it.completion_rule or default_rule(it.kind)


def check_rule(kind: str, raw: str | None) -> str | None:
    """The completion rule to store (None = the default), or RuleError."""
    if raw is None or raw == "" or raw == default_rule(kind):
        return None
    if kind == "lesson" and raw.startswith("score:"):
        n = raw[6:]
        if n.isdigit() and 1 <= int(n) <= 100 and str(int(n)) == n:
            return raw
        raise RuleError("rule_invalid", "a score is a whole number from 1 to 100")
    if raw in (LESSON_RULES if kind == "lesson" else PLAIN_RULES):
        return raw
    raise RuleError("rule_invalid", "this completion rule does not fit this item")


def _ids(raw: object, limit: int) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > limit:
        raise RuleError("conditions_invalid", "too many names in 'only for'")
    out = []
    for x in raw:
        try:
            s = str(uuid.UUID(str(x)))
        except ValueError:
            raise RuleError("conditions_invalid", "not an id") from None
        if s not in out:
            out.append(s)
    return out


def check_conditions(raw: dict | None, *, own: tuple[str, uuid.UUID], section_id: uuid.UUID | None,
                     items: dict[uuid.UUID, TeachingItem], sections: dict[uuid.UUID, TeachingSection]) -> dict:
    """Normalise what the builder sent. ``own`` = ("item" | "section", id); ``section_id`` = the item's own section.
    Group and student ids are checked against the school by the caller."""
    if not raw:
        return {}
    if not isinstance(raw, dict):
        raise RuleError("conditions_invalid", "conditions must be an object")
    op = raw.get("op", "all")
    if op not in ("all", "any"):
        raise RuleError("conditions_invalid", "op is all or any")
    rules_in = raw.get("rules") or []
    if not isinstance(rules_in, list) or len(rules_in) > MAX_RULES:
        raise RuleError("conditions_invalid", f"at most {MAX_RULES} conditions")
    rules: list[dict] = []
    for r in rules_in:
        if not isinstance(r, dict):
            raise RuleError("conditions_invalid", "a condition is an object")
        if r.get("type") == "item":
            try:
                iid = uuid.UUID(str(r.get("item_id")))
            except ValueError:
                raise RuleError("condition_target", "this item is not in the course") from None
            target = items.get(iid)
            if target is None:
                raise RuleError("condition_target", "this item is not in the course")
            if own == ("item", iid):
                raise RuleError("condition_self", "an item cannot wait for itself")
            need = r.get("need", "complete")
            if need not in NEEDS or (need in LESSON_NEEDS and target.kind != "lesson"):
                raise RuleError("conditions_invalid", "passed, failed and scores are for lessons only")
            rule = {"type": "item", "item_id": str(iid), "need": need}
            if need in ("score_min", "score_max"):
                v = r.get("value")
                if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 100:
                    raise RuleError("conditions_invalid", "a score is a whole number from 0 to 100")
                rule["value"] = v
        elif r.get("type") == "section":
            try:
                sid = uuid.UUID(str(r.get("section_id")))
            except ValueError:
                raise RuleError("condition_target", "this section is not in the course") from None
            if sid not in sections:
                raise RuleError("condition_target", "this section is not in the course")
            if own == ("section", sid) or sid == section_id:
                raise RuleError("condition_self", "a section cannot wait for itself")
            rule = {"type": "section", "section_id": str(sid)}
        else:
            raise RuleError("conditions_invalid", "unknown condition")
        if rule not in rules:
            rules.append(rule)
    only_in = raw.get("only") or {}
    if not isinstance(only_in, dict):
        raise RuleError("conditions_invalid", "'only for' must be an object")
    only = {"group_ids": _ids(only_in.get("group_ids"), MAX_ONLY), "student_ids": _ids(only_in.get("student_ids"), MAX_ONLY)}
    out: dict = {}
    if rules:
        out["op"], out["rules"] = op, rules
    if only["group_ids"] or only["student_ids"]:
        out["only"] = only
    return out


def referenced(conditions: dict) -> tuple[set[str], set[str]]:
    """(item ids, section ids) a conditions tree waits for."""
    its, secs = set(), set()
    for r in (conditions or {}).get("rules", []):
        if r.get("type") == "item":
            its.add(r["item_id"])
        elif r.get("type") == "section":
            secs.add(r["section_id"])
    return its, secs


def find_loop(sections: list[TeachingSection], items: list[TeachingItem]) -> list[str] | None:
    """Titles of items that wait for each other (nobody could ever open them), or None. Edge A -> B: to open A, B must
    be complete, and completing B needs B open."""
    by_section: dict[uuid.UUID, list[TeachingItem]] = {s.id: [] for s in sections}
    for it in sorted(items, key=lambda i: (i.position, str(i.id))):
        by_section.setdefault(it.section_id, []).append(it)
    sec = {s.id: s for s in sections}
    counted = {s: [i for i in its if rule_of(i) != "none"] for s, its in by_section.items()}

    def needs(cond: dict) -> set[uuid.UUID]:
        its, secs = referenced(cond)
        out = {uuid.UUID(i) for i in its}
        for s in secs:
            out |= {i.id for i in counted.get(uuid.UUID(s), [])}
        return out

    edges: dict[uuid.UUID, set[uuid.UUID]] = {}
    for sid, its in by_section.items():
        s = sec.get(sid)
        from_section = needs(s.conditions) if s else set()
        before: list[uuid.UUID] = []
        for it in its:
            e = needs(it.conditions) | from_section
            if s is not None and s.in_order:
                e |= set(before)
            edges[it.id] = e
            if rule_of(it) != "none":
                before.append(it.id)
    titles = {i.id: i.title for i in items}
    state: dict[uuid.UUID, int] = {}
    stack: list[uuid.UUID] = []

    def visit(n: uuid.UUID) -> list[uuid.UUID] | None:
        state[n] = 1
        stack.append(n)
        for m in edges.get(n, ()):
            if m not in edges:
                continue
            if state.get(m) == 1:
                return stack[stack.index(m):]
            if m not in state:
                found = visit(m)
                if found:
                    return found
        stack.pop()
        state[n] = 2
        return None

    for n in edges:
        if n not in state:
            loop = visit(n)
            if loop:
                return [titles[i] for i in loop]
    return None


# --- One student's facts ----------------------------------------------------------------------------------------------

@dataclass
class Facts:
    viewed: bool = False
    done: bool = False
    override: str | None = None
    started: bool = False  # a lesson was opened
    completed: bool = False
    passed: bool = False
    failed: bool = False
    satisfied: bool = False
    score: float | None = None  # best, 0-100


async def load_facts(session: AsyncSession, course_id: uuid.UUID, items: list[TeachingItem],
                     student_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[uuid.UUID, Facts]]:
    """student -> item -> Facts (only items with something recorded)."""
    out: dict[uuid.UUID, dict[uuid.UUID, Facts]] = {s: {} for s in student_ids}
    if not student_ids:
        return out
    for p in (await session.execute(select(ItemProgress).where(ItemProgress.course_id == course_id,
                                                               ItemProgress.student_id.in_(student_ids)))).scalars():
        out[p.student_id][p.item_id] = Facts(viewed=p.viewed_at is not None, done=p.done_at is not None, override=p.override)
    lessons = [i for i in items if i.kind == "lesson"]
    cids = set()
    for it in lessons:
        try:
            cids.add(uuid.UUID(str((it.payload or {}).get("content_course_id"))))
        except ValueError:
            pass
    if not cids:
        return out
    regs = (await session.execute(select(Cmi5Registration).where(
        Cmi5Registration.user_id.in_(student_ids), Cmi5Registration.is_test.is_(False),
        Cmi5Registration.course_id.in_(cids)))).scalars().all()
    if not regs:
        return out
    aus = {str((i.payload or {}).get("au_id")) for i in lessons}
    rows: dict[tuple, ProgressAu] = {}
    for p in (await session.execute(select(ProgressAu).where(ProgressAu.registration_id.in_([r.id for r in regs]),
                                                             ProgressAu.au_iri.in_(aus)))).scalars():
        rows[(p.registration_id, p.au_iri)] = p
    reg_of = {(r.user_id, str(r.course_id)): r.id for r in regs}
    for sid in student_ids:
        for it in lessons:
            pl = it.payload or {}
            rid = reg_of.get((sid, str(pl.get("content_course_id"))))
            p = rows.get((rid, str(pl.get("au_id")))) if rid else None
            if p is None:
                continue
            f = out[sid].setdefault(it.id, Facts())
            f.started = True
            f.completed = p.completed_at is not None
            f.passed = p.passed_at is not None
            f.failed = p.failed_at is not None and p.passed_at is None
            f.satisfied = p.satisfied_at is not None
            f.score = None if p.score_scaled is None else round(float(p.score_scaled) * 100, 2)
    return out


async def load_groups(session: AsyncSession, student_ids: list[uuid.UUID]) -> dict[uuid.UUID, set[str]]:
    """student -> ids of the live groups they are in."""
    out: dict[uuid.UUID, set[str]] = {s: set() for s in student_ids}
    if student_ids:
        rows = await session.execute(select(ClassGroupMember.student_id, ClassGroupMember.group_id)
                                     .join(ClassGroup, ClassGroup.id == ClassGroupMember.group_id)
                                     .where(ClassGroupMember.student_id.in_(student_ids), ClassGroup.archived_at.is_(None)))
        for s, g in rows.all():
            out[s].add(str(g))
    return out


# --- Evaluation -------------------------------------------------------------------------------------------------------

def complete(it: TeachingItem, f: Facts | None, rule: str | None = None) -> bool:
    if f is None:
        return False
    if f.override == "complete":
        return True
    rule = rule or rule_of(it)
    if rule == "none":
        rule = default_rule(it.kind)
    if rule == "viewed":
        return f.viewed or f.done
    if rule == "done":
        return f.done
    if rule == "moveon":
        return f.satisfied
    if rule == "completed":
        return f.completed
    if rule == "passed":
        return f.passed
    if rule.startswith("score:"):
        return f.score is not None and f.score >= int(rule[6:])
    return False


def status(it: TeachingItem, f: Facts | None) -> str:
    """excused / complete / failed / started / not_started."""
    if f is not None and f.override == "excused":
        return "excused"
    if rule_of(it) != "none" and complete(it, f):
        return "complete"
    if f is not None and f.failed:
        return "failed"
    if f is not None and (f.viewed or f.done or f.started or f.override == "complete"):
        return "complete" if f.override == "complete" else "started"
    return "not_started"


def _applies(conditions: dict, student_id: uuid.UUID, groups: set[str]) -> bool:
    only = (conditions or {}).get("only")
    if not only:
        return True
    return str(student_id) in only.get("student_ids", []) or bool(groups & set(only.get("group_ids", [])))


@dataclass
class Lock:
    locked: bool = False
    reasons: list[dict] = field(default_factory=list)


@dataclass
class ItemView:
    item: TeachingItem
    applies: bool
    lock: Lock
    status: str
    complete: bool
    counted: bool  # counts in "N of M": has a rule, is for this student, not excused
    hidden: bool  # not shown to the student (not for them, or locked with "hide when locked")


@dataclass
class SectionView:
    section: TeachingSection
    applies: bool
    lock: Lock
    items: list[ItemView]


class CourseRules:
    """The published sections and items of one course, ready to be evaluated for any number of students."""

    def __init__(self, sections: list[TeachingSection], items: list[TeachingItem]):
        self.sections = sorted([s for s in sections if s.state == "published"], key=lambda s: (s.position, str(s.id)))
        live = {s.id for s in self.sections}
        self.items: dict[uuid.UUID, list[TeachingItem]] = {s.id: [] for s in self.sections}
        for it in sorted(items, key=lambda i: (i.position, str(i.id))):
            if it.state == "published" and it.section_id in live:
                self.items[it.section_id].append(it)
        self.by_id = {i.id: i for its in self.items.values() for i in its}
        self.all_items = {i.id: i for i in items}
        self.section_by_id = {s.id: s for s in sections}

    @classmethod
    async def load(cls, session: AsyncSession, course_id: uuid.UUID) -> CourseRules:
        sections = list((await session.execute(select(TeachingSection).where(TeachingSection.course_id == course_id))).scalars())
        items = list((await session.execute(select(TeachingItem).where(TeachingItem.course_id == course_id))).scalars())
        return cls(sections, items)

    def published_items(self) -> list[TeachingItem]:
        return [i for s in self.sections for i in self.items[s.id]]

    def _title(self, iid: str) -> str:
        it = self.all_items.get(uuid.UUID(iid))
        return it.title if it else ""

    def _met(self, r: dict, student_id: uuid.UUID, groups: set[str], facts: dict[uuid.UUID, Facts]) -> bool:
        if r["type"] == "item":
            it = self.all_items.get(uuid.UUID(r["item_id"]))
            if it is None:
                return True
            if not (self._item_applies(it, student_id, groups)):
                return True  # waiting for an item that is not for this student would block them for ever
            f = facts.get(it.id)
            need = r["need"]
            if f is not None and f.override == "excused" and need in ("complete", "passed", "score_min"):
                return True
            if need == "complete":
                return complete(it, f)
            if f is None:
                return False
            if need == "passed":
                return f.passed or f.override == "complete"
            if need == "failed":
                return f.failed
            if need == "score_min":
                return f.override == "complete" or (f.score is not None and f.score >= r["value"])
            return f.score is not None and f.score <= r["value"]
        return self.section_complete(uuid.UUID(r["section_id"]), student_id, groups, facts)

    def _item_applies(self, it: TeachingItem, student_id: uuid.UUID, groups: set[str]) -> bool:
        s = self.section_by_id.get(it.section_id)
        return _applies(it.conditions, student_id, groups) and (s is None or _applies(s.conditions, student_id, groups))

    def section_complete(self, section_id: uuid.UUID, student_id: uuid.UUID, groups: set[str],
                         facts: dict[uuid.UUID, Facts]) -> bool:
        for it in self.items.get(section_id, []):
            if rule_of(it) == "none" or not self._item_applies(it, student_id, groups):
                continue
            f = facts.get(it.id)
            if f is not None and f.override == "excused":
                continue
            if not complete(it, f):
                return False
        return True

    def _reason(self, r: dict) -> dict:
        if r["type"] == "item":
            out = {"code": "item", "need": r["need"], "title": self._title(r["item_id"]), "item_id": r["item_id"]}
            if "value" in r:
                out["value"] = r["value"]
            return out
        s = self.section_by_id.get(uuid.UUID(r["section_id"]))
        return {"code": "section", "title": s.title if s else "", "section_id": r["section_id"]}

    def _conditions(self, cond: dict, student_id: uuid.UUID, groups: set[str], facts: dict[uuid.UUID, Facts]) -> list[dict]:
        rules = (cond or {}).get("rules") or []
        if not rules:
            return []
        unmet = [r for r in rules if not self._met(r, student_id, groups, facts)]
        if (cond.get("op") == "any" and len(unmet) < len(rules)) or not unmet:
            return []
        if cond.get("op") == "any" and len(unmet) > 1:
            return [{"code": "any", "of": [self._reason(r) for r in unmet]}]
        return [self._reason(r) for r in unmet]

    @staticmethod
    def _dates(x, now: datetime) -> list[dict]:
        if x.available_from and x.available_from > now:
            return [{"code": "opens", "at": x.available_from.isoformat()}]
        if x.available_until and x.available_until <= now:
            return [{"code": "closed", "at": x.available_until.isoformat()}]
        return []

    def for_student(self, student_id: uuid.UUID, groups: set[str], facts: dict[uuid.UUID, Facts], now: datetime) -> list[SectionView]:
        out = []
        for s in self.sections:
            s_applies = _applies(s.conditions, student_id, groups)
            s_reasons = self._dates(s, now) + self._conditions(s.conditions, student_id, groups, facts)
            s_lock = Lock(bool(s_reasons), s_reasons)
            views = []
            before: list[ItemView] = []
            for it in self.items[s.id]:
                applies = s_applies and _applies(it.conditions, student_id, groups)
                f = facts.get(it.id)
                reasons = [] if not s_lock.locked else [{"code": "section_locked", "title": s.title}]
                reasons += self._dates(it, now)
                if s.in_order:
                    waiting = next((b for b in before if b.counted and not b.complete), None)
                    if waiting is not None:
                        reasons.append({"code": "in_order", "title": waiting.item.title, "item_id": str(waiting.item.id)})
                reasons += self._conditions(it.conditions, student_id, groups, facts)
                st = status(it, f)
                done = st == "complete"
                counted = applies and rule_of(it) != "none" and st != "excused"
                # A finished item stays open: locks are about getting in, not about taking away what was done.
                lock = Lock(bool(reasons) and not done, reasons if not done else [])
                hidden = (not applies) or (lock.locked and it.hide_when_locked)
                v = ItemView(it, applies, lock, st, done, counted and not (lock.locked and it.hide_when_locked), hidden)
                views.append(v)
                if applies:
                    before.append(v)
            out.append(SectionView(s, s_applies, s_lock, views))
        return out


def counts(views: list[SectionView]) -> tuple[int, int]:
    """(complete, counted) over the sections a student has."""
    done = total = 0
    for s in views:
        if not s.applies:
            continue
        for v in s.items:
            if v.counted:
                total += 1
                done += int(v.complete)
    return done, total
