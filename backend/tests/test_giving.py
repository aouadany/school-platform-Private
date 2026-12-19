"""Group 7b: groups inside a class, giving a teacher's course to a class / groups / chosen students, and the student's side
(the course page, viewed and "Mark as done" recorded). Invented people and courses only."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.db import AsyncSessionLocal
from app.models import ItemProgress

from .test_licences import ADMIN, add, base, give as give_licence, grant, h, remove
from .test_my_courses import setup
from .test_teaching import COORD, T0, T1, add_item, add_section, coordinate, doc, new_course, para, tb
from .test_tracking import fake_lrs  # noqa: F401  (fixture)

S0, S1, S2, S3 = (f"s{i}.a@example.test" for i in range(4))


def cb(w, cls) -> str:
    return f"{base(w)}/classes/{w[cls]}"


async def teach(client, w, cls, *teachers):
    r = await client.put(f"{cb(w, cls)}/teachers", headers=await h(client), json={"teacher_ids": [str(t.id) for t in teachers]})
    assert r.status_code == 200, r.text


async def class_world(client):
    """School A: T0 teaches 7A (Students 0-2), T1 teaches 7B (Student 3)."""
    w = await setup()
    await teach(client, w, "c7a", w["t"][0])
    await teach(client, w, "c7b", w["t"][1])
    await add(client, w, w["c7a"], *w["s"][:3])
    await add(client, w, w["c7b"], w["s"][3])
    return w


async def new_group(client, w, cls="c7a", name="Group A", students=(), who=T0, visible=False):
    r = await client.post(f"{cb(w, cls)}/groups", headers=await h(client, who),
                          json={"name": name, "student_ids": [str(s.id) for s in students], "visible_to_members": visible})
    return r


def names(groups) -> dict[str, list[str]]:
    return {g["name"]: [m["display_name"] for m in g["members"]] for g in groups}


async def published_course(client, w, who=T0):
    """A published course with one published section holding a published page and a published link."""
    c = await new_course(client, w, who=who)
    url = f"{tb(w)}/courses/{c['id']}"
    s1 = await add_section(client, w, c["id"], who=who)
    page = (await add_item(client, w, c["id"], s1["id"], "page", "Reading", {"doc": doc(para("Ohm's law"))}, who=who)).json()
    link = (await add_item(client, w, c["id"], s1["id"], "link", "Simulation", {"url": "https://example.test/sim"}, who=who)).json()
    draft = (await add_item(client, w, c["id"], s1["id"], "page", "Not yet", {}, who=who)).json()
    hdr = await h(client, who)
    for it in (page, link):
        assert (await client.patch(f"{url}/items/{it['id']}", headers=hdr, json={"state": "published"})).status_code == 200
    assert (await client.patch(f"{url}/sections/{s1['id']}", headers=hdr, json={"state": "published"})).status_code == 200
    assert (await client.patch(url, headers=hdr, json={"state": "published"})).status_code == 200
    return c, page, link, draft


async def give(client, w, cid, who=T0, cls="c7a", **body):
    body.setdefault("whole_class", False)
    return await client.post(f"{tb(w)}/courses/{cid}/given", headers=await h(client, who), json={"class_id": str(w[cls]), **body})


async def mine(client, w, who):
    r = await client.get(f"{base(w)}/my-courses/teaching", headers=await h(client, who))
    assert r.status_code == 200, r.text
    return {c["title"]: c["state"] for c in r.json()}


def iso(dt: datetime) -> str:
    return dt.isoformat()


# --- Groups -------------------------------------------------------------------------------------------------------------

async def test_groups_who_makes_and_sees_them(client):
    w = await class_world(client)
    s0, s1, s3 = w["s"][0], w["s"][1], w["s"][3]
    r = await new_group(client, w, students=[s0, s1])
    assert r.status_code == 201 and names(r.json()) == {"Group A": ["Student 0", "Student 1"]}
    # a member must be an active student of THIS class
    r = await new_group(client, w, name="Wrong", students=[s3])
    assert r.status_code == 422 and r.json()["error_code"] == "not_in_class"
    # the same live name twice (any capitals): refused
    r = await new_group(client, w, name="group a")
    assert r.status_code == 409 and r.json()["error_code"] == "name_taken"
    # the teacher of another class, a coordinator of nobody: the class does not exist; a student: not their screen
    url = f"{cb(w, 'c7a')}/groups"
    for who, code in ((T1, 404), (COORD, 404), (S0, 403)):
        assert (await client.get(url, headers=await h(client, who))).status_code == code, who
    # the coordinator of the class's teacher reads, never changes; the school admin does both
    await coordinate(w, w["t"][0])
    r = await client.get(url, headers=await h(client, COORD))
    assert r.status_code == 200 and r.json()[0]["can_edit"] is False
    assert (await new_group(client, w, name="B", who=COORD)).status_code == 403
    assert (await new_group(client, w, name="B", who=ADMIN)).status_code == 201


async def test_split_copy_archive_and_leaving(client):
    w = await class_world(client)
    url = f"{cb(w, 'c7a')}/groups"
    r = await client.post(f"{url}/split", headers=await h(client, T0), json={"count": 2, "prefix": "Team"})
    assert r.status_code == 201
    got = names(r.json())
    assert set(got) == {"Team 1", "Team 2"} and sorted(len(m) for m in got.values()) == [1, 2]
    assert sorted(sum(got.values(), [])) == ["Student 0", "Student 1", "Student 2"]
    r = await client.post(f"{url}/split", headers=await h(client, T0), json={"count": 4})
    assert r.status_code == 422 and r.json()["error_code"] == "split_count"  # more groups than students
    # copy the names into 7B: only from a class you teach
    r = await client.post(f"{cb(w, 'c7b')}/groups/copy", headers=await h(client, T1), json={"from_class_id": str(w["c7a"])})
    assert r.status_code == 404  # T1 does not teach 7A: it does not exist for them
    r = await client.post(f"{cb(w, 'c7b')}/groups/copy", headers=await h(client), json={"from_class_id": str(w["c7a"])})
    assert r.status_code == 201 and names(r.json()) == {"Team 1": [], "Team 2": []}
    # archive frees the name; an archived group is listed only on request
    gid = r.json()[0]["id"]
    r = await client.patch(f"{cb(w, 'c7b')}/groups/{gid}", headers=await h(client, T1), json={"archived": True})
    assert [g["name"] for g in r.json()] == ["Team 2"]
    assert (await new_group(client, w, cls="c7b", name="Team 1", who=T1)).status_code == 201
    r = await client.get(f"{cb(w, 'c7b')}/groups?include_archived=true", headers=await h(client, T1))
    assert [(g["name"], g["archived"]) for g in r.json()] == [("Team 1", False), ("Team 2", False), ("Team 1", True)]
    # a student who leaves the class leaves its groups
    s0 = w["s"][0]
    await remove(client, w, w["c7a"], s0)
    got = names((await client.get(url, headers=await h(client, T0))).json())
    assert "Student 0" not in sum(got.values(), [])
    await add(client, w, w["c7a"], s0)  # back in the class: in no group until added
    got = names((await client.get(url, headers=await h(client, T0))).json())
    assert "Student 0" not in sum(got.values(), [])


async def test_a_student_sees_only_their_visible_group_names(client):
    w = await class_world(client)
    s0 = w["s"][0]
    await new_group(client, w, name="Remedial", students=[s0])
    await new_group(client, w, name="Team red", students=[s0], visible=True)
    await new_group(client, w, name="Team blue", students=[w["s"][1]], visible=True)
    r = await client.get(cb(w, "c7a"), headers=await h(client, S0))
    assert r.status_code == 200 and r.json()["my_groups"] == ["Team red"] and r.json()["students"] is None
    r = await client.get(cb(w, "c7a"), headers=await h(client, T0))
    assert r.json()["my_groups"] is None


# --- Giving a course ----------------------------------------------------------------------------------------------------

async def test_who_gives_and_to_which_class(client):
    w = await class_world(client)
    c, *_ = await published_course(client, w)
    # T0 teaches 7A only: 7B is refused; the school admin may give to any class
    choices = (await client.get(f"{tb(w)}/courses/{c['id']}/give-classes", headers=await h(client, T0))).json()
    assert [x["name"] for x in choices] == ["7A"]
    r = await give(client, w, c["id"], cls="c7b", whole_class=True)
    assert r.status_code == 403 and r.json()["error_code"] == "not_your_class"
    r = await give(client, w, c["id"], whole_class=False)
    assert r.status_code == 422 and r.json()["error_code"] == "no_target"
    r = await give(client, w, c["id"], who=ADMIN, cls="c7b", whole_class=True)
    assert r.status_code == 200 and r.json()["reached"] == 1
    [a] = r.json()["assignments"]
    assert (a["class_name"], a["target"], a["state"], a["after_until"]) == ("7B", "class", "open", "read_only")
    # T0 sees it, but may not change what the admin gave to 7B (not their class)
    r = await client.get(f"{tb(w)}/courses/{c['id']}/given", headers=await h(client, T0))
    assert r.json()["assignments"][0]["can_change"] is False
    assert (await client.delete(f"{tb(w)}/courses/{c['id']}/given/{a['id']}", headers=await h(client, T0))).status_code == 403
    # T1 teaches 7B: sees the course now, read only (question 2), and it is listed with the class it is given to
    rows = (await client.get(f"{tb(w)}/courses", headers=await h(client, T1))).json()
    assert [(x["title"], x["can_edit"], x["given_to"]) for x in rows] == [(c["title"], False, ["7B"])]
    r = await client.patch(f"{tb(w)}/courses/{c['id']}", headers=await h(client, T1), json={"title": "Mine now"})
    assert r.status_code == 403 and r.json()["error_code"] == "read_only"
    assert (await give(client, w, c["id"], who=T1, cls="c7b", whole_class=True)).status_code == 403


async def test_whole_class_groups_and_chosen_students_add_up(client):
    w = await class_world(client)
    s0, s1, s2 = w["s"][:3]
    c, *_ = await published_course(client, w)
    ga = (await new_group(client, w, name="Group A", students=[s0])).json()[0]
    r = await give(client, w, c["id"], group_ids=[ga["id"]], student_ids=[str(s0.id), str(s2.id)])
    assert r.status_code == 200 and r.json()["reached"] == 2
    assert [await mine(client, w, x) for x in (S0, S1, S2)] == [{c["title"]: "open"}, {}, {c["title"]: "open"}]
    # live group: Student 1 joins Group A and gets the course
    await client.patch(f"{cb(w, 'c7a')}/groups/{ga['id']}", headers=await h(client, T0),
                       json={"student_ids": [str(s0.id), str(s1.id)]})
    assert await mine(client, w, S1) == {c["title"]: "open"}
    # an archived group gives nothing (Student 0 still has it by name)
    await client.patch(f"{cb(w, 'c7a')}/groups/{ga['id']}", headers=await h(client, T0), json={"archived": True})
    assert [await mine(client, w, x) for x in (S0, S1)] == [{c["title"]: "open"}, {}]
    # leaving the class ends everything given through it (the chosen student too)
    await remove(client, w, w["c7a"], s2)
    assert await mine(client, w, S2) == {}
    # the whole class: live, a newcomer gets it
    r = await give(client, w, c["id"], whole_class=True)
    assert r.json()["reached"] == 2
    await add(client, w, w["c7a"], s2)
    assert await mine(client, w, S2) == {c["title"]: "open"}
    # a student of another class or another school: nothing
    assert await mine(client, w, "s3.a@example.test") == {}
    assert (await client.get(f"{base(w)}/my-courses/teaching/{c['id']}", headers=await h(client, "s3.a@example.test"))).status_code == 404


async def test_draft_dates_read_only_and_closed(client):
    w = await class_world(client)
    c, page, *_ = await published_course(client, w)
    url = f"{tb(w)}/courses/{c['id']}"
    now = datetime.now(timezone.utc)
    r = await give(client, w, c["id"], whole_class=True, available_from=iso(now + timedelta(days=2)),
                   available_until=iso(now + timedelta(days=1)))
    assert r.status_code == 422 and r.json()["error_code"] == "dates"
    r = await give(client, w, c["id"], whole_class=True, available_from=iso(now + timedelta(days=2)))
    [row] = (await client.get(f"{base(w)}/my-courses/teaching", headers=await h(client, S0))).json()
    assert row["state"] == "upcoming" and row["available_from"]
    assert (await client.get(f"{base(w)}/my-courses/teaching/{c['id']}", headers=await h(client, S0))).status_code == 404
    aid = r.json()["assignments"][0]["id"]
    # after "until": read only (default), the page still opens but nothing is recorded and nothing is marked done
    r = await client.patch(f"{url}/given/{aid}", headers=await h(client, T0),
                           json={"available_from": iso(now - timedelta(days=3)), "available_until": iso(now - timedelta(days=1))})
    assert r.json()["assignments"][0]["state"] == "read_only"
    assert await mine(client, w, S0) == {c["title"]: "read_only"}
    mc = f"{base(w)}/my-courses/teaching/{c['id']}/items/{page['id']}"
    assert (await client.get(f"{mc}/page", headers=await h(client, S0))).status_code == 200
    r = await client.post(f"{mc}/done", headers=await h(client, S0))
    assert r.status_code == 409 and r.json()["error_code"] == "course_closed"
    async with AsyncSessionLocal() as s:
        assert (await s.execute(select(ItemProgress))).first() is None
    # closed: gone from the list
    await client.patch(f"{url}/given/{aid}", headers=await h(client, T0),
                       json={"available_until": iso(now - timedelta(days=1)), "after_until": "closed"})
    assert await mine(client, w, S0) == {}
    # back open, then the course is hidden: students see nothing
    await client.patch(f"{url}/given/{aid}", headers=await h(client, T0), json={})
    assert await mine(client, w, S0) == {c["title"]: "open"}
    await client.patch(url, headers=await h(client, T0), json={"state": "hidden"})
    assert await mine(client, w, S0) == {}


# --- The student's side ------------------------------------------------------------------------------------------------

async def test_the_student_course_page_viewed_done_and_statements(client, fake_lrs):
    w = await class_world(client)
    c, page, link, draft = await published_course(client, w)
    await give(client, w, c["id"], whole_class=True)
    mc = f"{base(w)}/my-courses/teaching/{c['id']}"
    r = await client.get(mc, headers=await h(client, S0))
    assert r.status_code == 200
    [sec] = r.json()["sections"]
    assert [(i["title"], i["viewed"], i["done"]) for i in sec["items"]] == [("Reading", False, False), ("Simulation", False, False)]
    # only students: the teacher uses the builder
    assert (await client.get(mc, headers=await h(client, T0))).status_code == 403
    # a draft item cannot be reached by guessing its id
    assert (await client.get(f"{mc}/items/{draft['id']}/page", headers=await h(client, S0))).status_code == 404
    # reading the page records "viewed" once (one statement), marking done records "done"
    r = await client.get(f"{mc}/items/{page['id']}/page", headers=await h(client, S0))
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store" and r.json()["doc"]["content"][0]["type"] == "paragraph"
    await client.get(f"{mc}/items/{page['id']}/page", headers=await h(client, S0))
    r = await client.post(f"{mc}/items/{page['id']}/done", headers=await h(client, S0))
    assert r.status_code == 200 and r.json()["sections"][0]["items"][0]["done"] is True
    assert (await client.post(f"{mc}/items/{link['id']}/viewed", headers=await h(client, S0))).status_code == 204
    verbs = [st["verb"]["id"].rsplit("/", 1)[1] for st in fake_lrs.statements]
    assert verbs == ["experienced", "completed", "experienced"]
    st = fake_lrs.statements[1]
    assert st["object"]["id"].endswith(f"/xapi/activities/tcourse/{c['id']}/item/{page['id']}")
    assert st["result"] == {"completion": True} and "mbox" not in st["actor"] and "name" not in st["actor"]
    assert st["context"]["contextActivities"]["parent"][0]["id"].endswith(f"/tcourse/{c['id']}")
    rows = (await client.get(f"{base(w)}/my-courses/teaching", headers=await h(client, S0))).json()
    assert (rows[0]["items_done"], rows[0]["items_counted"]) == (2, 2)  # 7c: the default rule is "viewed"
    # an item a student opened is hidden, never deleted
    r = await client.delete(f"{tb(w)}/courses/{c['id']}/items/{page['id']}", headers=await h(client, T0))
    assert r.status_code == 409 and r.json()["error_code"] == "has_results"
    r = await client.delete(f"{tb(w)}/courses/{c['id']}/sections/{sec['id']}", headers=await h(client, T0))
    assert r.status_code == 409 and r.json()["error_code"] == "has_results"
    # the LRS away: the student is not blocked, the fact is kept
    fake_lrs.down = True
    assert (await client.post(f"{mc}/items/{link['id']}/done", headers=await h(client, S0))).status_code == 200
    async with AsyncSessionLocal() as s:
        done = (await s.execute(select(ItemProgress).where(ItemProgress.item_id == link["id"]))).scalar_one()
        assert done.done_at is not None


async def test_lessons_need_the_students_own_licence_and_the_teacher_is_warned(client, fake_lrs):
    w = await class_world(client)
    await grant(client, w)
    c = await new_course(client, w, who=ADMIN)
    url = f"{tb(w)}/courses/{c['id']}"
    s1 = await add_section(client, w, c["id"], who=ADMIN)
    [choice] = (await client.get(f"{tb(w)}/lessons", headers=await h(client, ADMIN))).json()
    lesson = {"content_course_id": choice["content_course_id"], "au_id": choice["aus"][0]["au_id"]}
    it = (await add_item(client, w, c["id"], s1["id"], "lesson", "Lesson", lesson, who=ADMIN)).json()
    hdr = await h(client, ADMIN)
    await client.patch(f"{url}/items/{it['id']}", headers=hdr, json={"state": "published"})
    await client.patch(f"{url}/sections/{s1['id']}", headers=hdr, json={"state": "published"})
    await client.patch(url, headers=hdr, json={"state": "published"})
    r = await give(client, w, c["id"], who=ADMIN, whole_class=True)
    assert r.json()["warnings"] == [{"content_course_id": choice["content_course_id"], "title": w["course"].title,
                                     "missing": 3, "total": 3}]
    mc = f"{base(w)}/my-courses/teaching/{c['id']}"
    [item] = (await client.get(mc, headers=await h(client, S0))).json()["sections"][0]["items"]
    assert (item["lesson"]["available"], item["lesson"]["licensed"], item["lesson"]["status"]) == (True, False, "not_started")
    r = await client.post(f"{mc}/items/{it['id']}/open", headers=await h(client, S0))
    assert r.status_code == 409 and r.json()["error_code"] == "no_licence"
    # with a licence: a real launch; giving the course gave no licence to anyone else
    assert (await give_licence(client, w, w["s"][0])).status_code == 200
    r = await client.post(f"{mc}/items/{it['id']}/open", headers=await h(client, S0))
    assert r.status_code == 200 and r.json()["opens"] == "lesson" and "/launch?t=" in r.json()["url"]
    r = await client.get(f"{url}/given", headers=hdr)
    assert r.json()["warnings"][0]["missing"] == 2
    # a lesson is not marked done by hand
    r = await client.post(f"{mc}/items/{it['id']}/done", headers=await h(client, S0))
    assert r.status_code == 409 and r.json()["error_code"] == "cannot_mark"
