"""Group 7c: completion rules, conditions to open, "only for", locks with their reasons, the teacher's grid and overrides.
Invented people and courses only."""
import uuid
from datetime import datetime, timedelta, timezone

from app.item_rules import CourseRules, Facts, find_loop
from app.models import TeachingItem, TeachingSection

from .test_giving import S0, S1, class_world, give, new_group
from .test_licences import ADMIN, base, h
from .test_teaching import COORD, T0, T1, add_item, add_section, coordinate, doc, new_course, para, tb


async def built(client, w, who=T0):
    """A published course given to the whole of 7A: section "Week 1" with Reading (page), Simulation (link), Later (page);
    section "Week 2" with Quiz sheet (link)."""
    c = await new_course(client, w, who=who)
    url = f"{tb(w)}/courses/{c['id']}"
    hdr = await h(client, who)
    s1 = await add_section(client, w, c["id"], who=who)
    s2 = await add_section(client, w, c["id"], who=who, title="Week 2")
    out = {"c": c, "url": url, "s1": s1, "s2": s2}
    for key, sid, kind, title, payload in (
            ("reading", s1, "page", "Reading", {"doc": doc(para("Ohm"))}),
            ("sim", s1, "link", "Simulation", {"url": "https://example.test/sim"}),
            ("later", s1, "page", "Later", {}),
            ("quiz", s2, "link", "Quiz sheet", {"url": "https://example.test/quiz"})):
        it = (await add_item(client, w, c["id"], sid["id"], kind, title, payload, who=who)).json()
        assert (await client.patch(f"{url}/items/{it['id']}", headers=hdr, json={"state": "published"})).status_code == 200
        out[key] = it
    for s in (s1, s2):
        assert (await client.patch(f"{url}/sections/{s['id']}", headers=hdr, json={"state": "published"})).status_code == 200
    assert (await client.patch(url, headers=hdr, json={"state": "published"})).status_code == 200
    assert (await give(client, w, c["id"], who=who, whole_class=True)).status_code == 200
    return out


async def item(client, b, key, who=T0, **changes):
    return await client.patch(f"{b['url']}/items/{b[key]['id']}", headers=await h(client, who), json=changes)


def needs(b, key, need="complete", **extra):
    return {"type": "item", "item_id": b[key]["id"], "need": need, **extra}


async def page_of(client, w, b, who=S0) -> dict:
    r = await client.get(f"{base(w)}/my-courses/teaching/{b['c']['id']}", headers=await h(client, who))
    assert r.status_code == 200, r.text
    return {i["title"]: i for s in r.json()["sections"] for i in s["items"]} | {"_sections": r.json()["sections"]}


async def test_rules_are_checked_when_saved(client):
    w = await class_world(client)
    b = await built(client, w)
    bad = [
        ({"completion_rule": "passed"}, "rule_invalid"),  # a lesson rule on a page
        ({"completion_rule": "score:0"}, "rule_invalid"),
        ({"conditions": {"op": "all", "rules": [needs(b, "reading", "passed")]}}, "conditions_invalid"),
        ({"conditions": {"op": "maybe", "rules": []}}, "conditions_invalid"),
        ({"conditions": {"rules": [needs(b, "sim")]}}, "condition_self"),
        ({"conditions": {"rules": [{"type": "item", "item_id": str(uuid.uuid4())}]}}, "condition_target"),
        ({"conditions": {"rules": [{"type": "section", "section_id": b["s1"]["id"]}]}}, "condition_self"),  # its own section
        ({"conditions": {"only": {"group_ids": [str(uuid.uuid4())]}}}, "group_not_found"),
        ({"conditions": {"only": {"student_ids": [str(w["other"].id)]}}}, "not_in_class"),  # another school's person
    ]
    for body, code in bad:
        r = await item(client, b, "sim", **body)
        assert r.status_code == 422 and r.json()["error_code"] == code, (body, r.text)
    r = await item(client, b, "sim", completion_rule="done", conditions={"op": "all", "rules": [needs(b, "reading")]})
    assert r.status_code == 200 and r.json()["completion_rule"] == "done"
    assert r.json()["conditions"] == {"op": "all", "rules": [needs(b, "reading")]}
    # Reading waits for Simulation, which waits for Reading: nobody could ever open them
    r = await item(client, b, "reading", conditions={"rules": [needs(b, "sim")]})
    assert r.status_code == 422 and r.json()["error_code"] == "condition_loop"
    assert sorted(r.json()["titles"]) == ["Reading", "Simulation"]
    # "in order" makes Simulation wait for Reading: Reading cannot wait for Simulation either way
    r = await client.patch(f"{b['url']}/sections/{b['s1']['id']}", headers=await h(client), json={"in_order": True})
    assert r.status_code == 200
    # the default rule is given back as such; read-only people cannot change rules
    assert (await item(client, b, "sim", completion_rule=None)).json()["completion_rule"] == "viewed"
    await coordinate(w, w["t"][0])
    assert (await item(client, b, "sim", who=COORD, completion_rule="done")).json()["error_code"] == "read_only"


async def test_locks_reasons_and_mark_as_done(client):
    w = await class_world(client)
    b = await built(client, w)
    soon = (datetime.now(timezone.utc) + timedelta(days=3)).replace(microsecond=0)
    assert (await item(client, b, "reading", completion_rule="done")).status_code == 200
    assert (await item(client, b, "sim", conditions={"rules": [needs(b, "reading")]})).status_code == 200
    assert (await item(client, b, "later", available_from=soon.isoformat())).status_code == 200
    r = await client.patch(f"{b['url']}/sections/{b['s2']['id']}", headers=await h(client),
                           json={"conditions": {"rules": [{"type": "section", "section_id": b["s1"]["id"]}]}})
    assert r.status_code == 200
    p = await page_of(client, w, b)
    assert (p["Reading"]["locked"], p["Reading"]["can_mark"]) == (False, True)
    assert p["Simulation"]["locked"] and p["Simulation"]["reasons"] == [
        {"code": "item", "need": "complete", "title": "Reading", "item_id": b["reading"]["id"]}]
    assert p["Later"]["reasons"][0]["code"] == "opens" and p["Later"]["can_mark"] is False
    week2 = p["_sections"][1]
    assert week2["locked"] and week2["reasons"] == [{"code": "section", "title": "Week 1", "section_id": b["s1"]["id"]}]
    assert p["Quiz sheet"]["reasons"][0] == {"code": "section_locked", "title": "Week 2"}
    mc = f"{base(w)}/my-courses/teaching/{b['c']['id']}"
    r = await client.post(f"{mc}/items/{b['sim']['id']}/open", headers=await h(client, S0))
    assert r.status_code == 409 and r.json()["error_code"] == "locked"
    assert (await client.post(f"{mc}/items/{b['sim']['id']}/viewed", headers=await h(client, S0))).json()["error_code"] == "locked"
    # Viewing Reading is not enough: its rule is "marked done"
    await client.get(f"{mc}/items/{b['reading']['id']}/page", headers=await h(client, S0))
    assert (await page_of(client, w, b))["Simulation"]["locked"]
    assert (await client.post(f"{mc}/items/{b['reading']['id']}/done", headers=await h(client, S0))).status_code == 200
    p = await page_of(client, w, b)
    assert (p["Reading"]["status"], p["Reading"]["can_mark"], p["Simulation"]["locked"]) == ("complete", False, False)
    # another student's records open nothing for Student 1
    assert (await page_of(client, w, b, S1))["Simulation"]["locked"]
    # "hide when locked": the dated item is not listed, and not counted
    assert (await item(client, b, "later", hide_when_locked=True)).status_code == 200
    p = await page_of(client, w, b)
    assert "Later" not in p
    row = (await client.get(f"{base(w)}/my-courses/teaching", headers=await h(client, S0))).json()[0]
    assert (row["items_done"], row["items_counted"]) == (1, 3)  # Reading done; Simulation, Quiz sheet to do


async def test_only_for_groups_and_students(client):
    w = await class_world(client)
    b = await built(client, w)
    g = (await new_group(client, w, students=[w["s"][1]])).json()[0]
    r = await item(client, b, "sim", conditions={"only": {"group_ids": [g["id"]]}})
    assert r.status_code == 200
    r = await client.patch(f"{b['url']}/sections/{b['s2']['id']}", headers=await h(client),
                           json={"conditions": {"only": {"student_ids": [str(w["s"][2].id)]}}})
    assert r.status_code == 200
    detail = (await client.get(b["url"], headers=await h(client))).json()
    assert detail["audience_names"] == {g["id"]: "Group A, 7A", str(w["s"][2].id): "Student 2"}
    assert set(await page_of(client, w, b, S0)) == {"Reading", "Later", "_sections"}
    assert "Simulation" in await page_of(client, w, b, S1)
    p2 = await page_of(client, w, b, "s2.a@example.test")
    assert "Quiz sheet" in p2 and "Simulation" not in p2
    # not theirs: like a missing item
    mc = f"{base(w)}/my-courses/teaching/{b['c']['id']}"
    assert (await client.post(f"{mc}/items/{b['sim']['id']}/viewed", headers=await h(client, S0))).status_code == 404


async def test_the_grid_why_locked_and_overrides(client):
    w = await class_world(client)
    b = await built(client, w)
    await item(client, b, "sim", conditions={"rules": [needs(b, "reading")]})
    mc = f"{base(w)}/my-courses/teaching/{b['c']['id']}"
    await client.get(f"{mc}/items/{b['reading']['id']}/page", headers=await h(client, S0))
    r = await client.get(f"{b['url']}/grid", headers=await h(client))
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    g = r.json()
    assert g["class_id"] == str(w["c7a"]) and g["can_override"] is True
    assert [i["title"] for i in g["items"]] == ["Reading", "Simulation", "Later", "Quiz sheet"]
    rows = {s["display_name"]: s for s in g["students"]}
    assert list(rows) == ["Student 0", "Student 1", "Student 2"]
    s0, s1 = rows["Student 0"], rows["Student 1"]
    assert s0["cells"][b["reading"]["id"]]["status"] == "complete" and not s0["cells"][b["sim"]["id"]]["locked"]
    assert s1["cells"][b["sim"]["id"]]["locked"] and s1["cells"][b["sim"]["id"]]["reasons"][0]["title"] == "Reading"
    assert (s0["done"], s0["counted"], s1["done"]) == (1, 4, 0)
    ov = f"{b['url']}/grid/override"
    body = {"class_id": str(w["c7a"]), "student_id": str(w["s"][1].id), "item_id": b["reading"]["id"], "override": "excused"}
    g = (await client.put(ov, headers=await h(client), json=body)).json()
    s1 = next(s for s in g["students"] if s["display_name"] == "Student 1")
    assert s1["cells"][b["reading"]["id"]] | {"reasons": []} == {"status": "excused", "locked": False, "reasons": [],
                                                                   "override": "excused", "hidden": False}
    assert not s1["cells"][b["sim"]["id"]]["locked"] and s1["counted"] == 3  # excused meets "complete" and is not counted
    # the override is kept when the rule changes; the student's own page agrees
    assert (await item(client, b, "reading", completion_rule="done")).status_code == 200
    assert (await page_of(client, w, b, S1))["Reading"]["status"] == "excused"
    g = (await client.put(ov, headers=await h(client), json=body | {"override": "complete"})).json()
    assert next(s for s in g["students"] if s["display_name"] == "Student 1")["done"] == 1
    g = (await client.put(ov, headers=await h(client), json=body | {"override": None})).json()
    assert next(s for s in g["students"] if s["display_name"] == "Student 1")["cells"][b["reading"]["id"]]["override"] is None
    # the coordinator reads and cannot override; a teacher of another class does not even see the course
    await coordinate(w, w["t"][0])
    g = await client.get(f"{b['url']}/grid", headers=await h(client, COORD))
    assert g.status_code == 200 and g.json()["can_override"] is False
    r = await client.put(ov, headers=await h(client, COORD), json=body)
    assert r.status_code == 403 and r.json()["error_code"] == "not_allowed"
    assert (await client.get(f"{b['url']}/grid", headers=await h(client, T1))).status_code == 404
    r = await client.put(ov, headers=await h(client), json=body | {"student_id": str(w["s"][3].id)})
    assert r.status_code == 404 and r.json()["error_code"] == "student_not_found"  # 7B's student
    r = await client.get(f"{b['url']}/grid", headers=await h(client), params={"class_id": str(w["c7b"])})
    assert r.status_code == 404 and r.json()["error_code"] == "class_not_found"


async def test_delete_is_refused_while_a_condition_uses_it_and_copies_keep_rules(client):
    w = await class_world(client)
    b = await built(client, w)
    await item(client, b, "sim", conditions={"rules": [needs(b, "later")]})
    await client.patch(f"{b['url']}/sections/{b['s2']['id']}", headers=await h(client),
                       json={"conditions": {"rules": [{"type": "section", "section_id": b["s1"]["id"]}]}})
    r = await client.delete(f"{b['url']}/items/{b['later']['id']}", headers=await h(client))
    assert r.status_code == 409 and r.json()["error_code"] == "used_by_condition" and r.json()["titles"] == ["Simulation"]
    r = await client.delete(f"{b['url']}/sections/{b['s1']['id']}", headers=await h(client))
    assert r.status_code == 409 and r.json()["titles"] == ["Week 2"]
    r = await client.post(f"{b['url']}/copy", headers=await h(client), json={"title": "Copy"})
    copy = r.json()
    new = {i["title"]: i for s in copy["sections"] for i in s["items"]}
    assert new["Simulation"]["conditions"] == {"op": "all", "rules": [
        {"type": "item", "item_id": new["Later"]["id"], "need": "complete"}]}
    assert copy["sections"][1]["conditions"]["rules"][0]["section_id"] == copy["sections"][0]["id"]


def _item(section, title, kind="lesson", rule=None, cond=None, pos=0):
    return TeachingItem(id=uuid.uuid4(), section_id=section.id, course_id=section.course_id, school_id=section.school_id,
                        position=pos, kind=kind, title=title, state="published", completion_rule=rule,
                        conditions=cond or {}, hide_when_locked=False, payload={})


def test_lesson_conditions_scores_and_any():
    s = TeachingSection(id=uuid.uuid4(), course_id=uuid.uuid4(), school_id=uuid.uuid4(), position=0, title="Unit",
                        state="published", in_order=False, conditions={})
    test = _item(s, "Test", rule="score:70")
    rule = lambda need, **v: {"type": "item", "item_id": str(test.id), "need": need, **v}  # noqa: E731
    revision = _item(s, "Revision sheet", "page", cond={"op": "all", "rules": [rule("failed")]}, pos=1)
    extra = _item(s, "Extra", "page", cond={"op": "all", "rules": [rule("score_min", value=70)]}, pos=2)
    low = _item(s, "Help", "page", cond={"op": "all", "rules": [rule("score_max", value=50)]}, pos=3)
    either = _item(s, "Either", "page", cond={"op": "any", "rules": [rule("passed"), rule("score_min", value=90)]}, pos=4)
    rules = CourseRules([s], [test, revision, extra, low, either])
    now = datetime.now(timezone.utc)
    me = uuid.uuid4()

    def locked(facts):
        return {v.item.title: v.lock.locked for v in rules.for_student(me, set(), facts, now)[0].items}

    assert locked({}) == {"Test": False, "Revision sheet": True, "Extra": True, "Help": True, "Either": True}
    assert locked({test.id: Facts(started=True, failed=True, score=50)}) == {
        "Test": False, "Revision sheet": False, "Extra": True, "Help": False, "Either": True}  # at most 50 includes 50
    passed = {test.id: Facts(started=True, completed=True, passed=True, satisfied=True, score=70)}
    assert locked(passed) == {"Test": False, "Revision sheet": True, "Extra": False, "Help": True, "Either": False}
    v = rules.for_student(me, set(), {}, now)[0].items[4]
    assert v.lock.reasons[0]["code"] == "any" and len(v.lock.reasons[0]["of"]) == 2
    views = rules.for_student(me, set(), passed, now)
    assert views[0].items[0].status == "complete"  # score 70 meets "score:70"
    # an excused test opens what needs it passed, not the revision sheet for those who failed
    ex = {test.id: Facts(override="excused")}
    assert locked(ex)["Extra"] is False and locked(ex)["Revision sheet"] is True
    # loops: a chain is fine, a ring is not
    assert find_loop([s], [test, revision, extra]) is None
    test.conditions = {"op": "all", "rules": [{"type": "item", "item_id": str(extra.id), "need": "complete"}]}
    assert sorted(find_loop([s], [test, revision, extra])) == ["Extra", "Test"]
