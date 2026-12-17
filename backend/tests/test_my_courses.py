"""Group 6b: a student's "My courses" and Open / Continue (a REAL, counted launch). The LRS is the fake of test_tracking;
people and courses are invented."""
from datetime import timedelta

from sqlalchemy import select, update

from app.db import AsyncSessionLocal
from app import cmi5
from app.models import Cmi5Registration, ContentAu, ContentCourse, ContentEvent, ContentGrant, ContentVersion, ProgressCourse

from .test_content_grants import NOW
from .test_content_preview import put_version
from .test_licences import ADMIN, OWNER, add, base, class_on, give, grant, h, remove, world
from .test_tracking import AU_IRI, Lesson, content, fake_lrs  # noqa: F401  (fixtures)

AU2_IRI = "urn:test:inv:c:au2"


async def setup(two_aus=False, student_seats=2):
    w = await world(student_seats=student_seats)
    async with AsyncSessionLocal() as s:
        v1 = (await s.execute(select(ContentVersion).where(ContentVersion.course_id == w["course"].id))).scalar_one()
        s.add(ContentAu(version_id=v1.id, au_id=AU_IRI, title="Lesson", launch_path="index.html", launch_method="AnyWindow",
                        move_on="Completed", position=1))
        if two_aus:
            s.add(ContentAu(version_id=v1.id, au_id=AU2_IRI, title="Quiz", launch_path="index.html", launch_method="AnyWindow",
                            move_on="Completed", position=2))
            await s.execute(update(ContentVersion).where(ContentVersion.id == v1.id).values(au_count=2, au_ids=[AU_IRI, AU2_IRI]))
        await s.commit()
    put_version(v1.storage_prefix, {"index.html": b"<p>tracked lesson</p>"})
    w["v1"] = v1
    return w


async def mine(client, w, who):
    return await client.get(f"{base(w)}/my-courses", headers=await h(client, who.email if hasattr(who, "email") else who))


async def open_(client, w, who, au=None):
    url = f"{base(w)}/my-courses/{w['course'].id}/open" + (f"?au={au}" if au else "")
    return await client.post(url, headers=await h(client, who.email))


async def test_only_students_and_only_their_licensed_courses(client, fake_lrs):
    w = await setup()
    sam = w["s"][0]
    await grant(client, w)
    # no licence yet: nothing, and no launch
    assert (await mine(client, w, sam)).json() == []
    assert (await open_(client, w, sam)).status_code == 404
    # others have no My courses
    for who in (OWNER, ADMIN, "t0.a@example.test", "coord.a@example.test"):
        assert (await mine(client, w, who)).status_code == 403, who
    # a student of another school: not this school's door
    assert (await client.get(f"{base(w)}/my-courses", headers=await h(client, "s.b@example.test"))).status_code == 404
    assert (await give(client, w, sam)).status_code == 200
    [c] = (await mine(client, w, sam)).json()
    assert (c["state"], c["status"], c["aus_satisfied"], c["aus_counted"], c["seconds_spent"]) == ("open", "not_started", 0, 1, 0)
    assert c["title"] == w["course"].title and c["aus"] == [] and "student_seats" not in c
    # another student without a licence still sees nothing
    assert (await mine(client, w, w["s"][1])).json() == []


async def test_open_counts_resume_continue_and_never_a_test(client, content, fake_lrs):
    w = await setup()
    sam = w["s"][0]
    await grant(client, w)
    await give(client, w, sam)
    r = await open_(client, w, sam)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    lesson = await Lesson(content, r.json()["url"]).start()
    data = await lesson.launch_data()
    sid = data["contextTemplate"]["extensions"]
    assert cmi5.EXT_TEST not in sid  # a real launch: no test mark
    session_id = sid[cmi5.EXT_SESSION]
    assert (await lesson.send(lesson.st("initialized", session_id))).status_code == 200
    [c] = (await mine(client, w, sam)).json()
    assert c["status"] == "in_progress" and c["last_at"]
    # Continue: same registration; the old launch is abandoned
    again = await Lesson(content, (await open_(client, w, sam)).json()["url"]).start()
    assert again.q["registration"] == lesson.q["registration"]
    sid2 = next(iter((await again.launch_data())["contextTemplate"]["extensions"].values()))
    for verb in ("initialized", "completed", "terminated"):
        assert (await again.send(again.st(verb, sid2))).status_code == 200
    [c] = (await mine(client, w, sam)).json()
    assert (c["status"], c["aus_satisfied"], c["aus_counted"], c["seconds_spent"]) == ("completed", 1, 1, 65)
    async with AsyncSessionLocal() as s:
        regs = (await s.execute(select(Cmi5Registration))).scalars().all()
        assert len(regs) == 1 and regs[0].is_test is False and regs[0].user_id == sam.id
        # no "test launched" history line for a student's launch
        assert not (await s.execute(select(ContentEvent).where(ContentEvent.action == "test_launched"))).scalars().all()
    assert "satisfied" in fake_lrs.verbs()
    # the school admin's own TEST of the same course does not touch Sam's progress
    test = await client.post(f"{base(w)}/content/{w['course'].id}/test-launch", headers=await h(client, ADMIN))
    assert test.status_code == 200
    [c] = (await mine(client, w, sam)).json()
    assert c["status"] == "completed"


async def test_several_activities_open_the_next_one_not_done(client, content, fake_lrs):
    w = await setup(two_aus=True)
    sam = w["s"][0]
    await grant(client, w)
    await give(client, w, sam)
    [c] = (await mine(client, w, sam)).json()
    assert [(a["position"], a["title"], a["status"]) for a in c["aus"]] == [(1, "Lesson", "not_started"), (2, "Quiz", "not_started")]
    first = (await open_(client, w, sam)).json()
    assert first["position"] == 1
    lesson = await Lesson(content, first["url"]).start()
    sid = next(iter((await lesson.launch_data())["contextTemplate"]["extensions"].values()))
    for verb in ("initialized", "completed", "terminated"):
        assert (await lesson.send(lesson.st(verb, sid))).status_code == 200
    [c] = (await mine(client, w, sam)).json()
    assert (c["status"], c["aus_satisfied"], c["aus_counted"]) == ("in_progress", 1, 2)
    assert [a["status"] for a in c["aus"]] == ["completed", "not_started"]
    assert (await open_(client, w, sam)).json()["position"] == 2  # Continue goes to the quiz
    assert (await open_(client, w, sam, au=1)).json()["position"] == 1  # the student may still choose the lesson
    assert (await open_(client, w, sam, au=9)).status_code == 404


async def test_waiting_ended_and_not_available(client, fake_lrs):
    w = await setup(student_seats=1)
    s0, s1 = w["s"][0], w["s"][1]
    gid = (await grant(client, w))["id"]
    await add(client, w, w["c7a"], s0, s1)
    assert (await class_on(client, w, w["c7a"])).status_code == 200
    states = {}
    for who in (s0, s1):
        [c] = (await mine(client, w, who)).json()
        states[who.display_name] = (c["state"], c["waiting_position"])
    assert sorted(states.values()) == [("open", None), ("waiting", 1)]
    waiting = s1 if states[s1.display_name][0] == "waiting" else s0
    seated = s0 if waiting is s1 else s1
    assert (await open_(client, w, waiting)).status_code == 404  # waiting: no launch
    assert (await open_(client, w, seated)).status_code == 200  # the seated student opens the course once
    # ... then leaves the class: their licence ends (listed as "ended": their work is kept), the waiting one gets the seat
    await remove(client, w, w["c7a"], seated)
    [c] = (await mine(client, w, seated)).json()
    assert c["state"] == "ended" and c["waiting_position"] is None
    assert (await open_(client, w, seated)).status_code == 404
    [c] = (await mine(client, w, waiting)).json()
    assert c["state"] == "open"
    # an ended licence of a course the student never opened is not listed (tester, 2026-12-17: Sally and an old grant)
    s2 = w["s"][2]
    await add(client, w, w["c7a"], s2)  # waits (no free seat) ...
    await remove(client, w, w["c7a"], s2)  # ... and leaves: an ended licence, nothing opened
    assert (await mine(client, w, s2)).json() == []
    # the grant ends: the course stays listed as not available, and cannot be opened
    async with AsyncSessionLocal() as s:
        await s.execute(update(ContentGrant).where(ContentGrant.id == gid).values(ends_at=NOW - timedelta(minutes=1),
                                                                                    starts_at=NOW - timedelta(days=2)))
        await s.commit()
    [c] = (await mine(client, w, waiting)).json()
    assert c["state"] == "not_available" and c["available_until"]
    assert (await open_(client, w, waiting)).status_code == 404
    # course retired: not available either
    async with AsyncSessionLocal() as s:
        await s.execute(update(ContentGrant).where(ContentGrant.id == gid).values(ends_at=None))
        await s.execute(update(ContentCourse).where(ContentCourse.id == w["course"].id).values(status="retired"))
        await s.commit()
    [c] = (await mine(client, w, waiting)).json()
    assert c["state"] == "not_available"


async def test_progress_survives_a_licence_that_ends_and_comes_back(client, content, fake_lrs):
    w = await setup()
    sam = w["s"][0]
    await grant(client, w)
    await give(client, w, sam)
    lesson = await Lesson(content, (await open_(client, w, sam)).json()["url"]).start()
    sid = next(iter((await lesson.launch_data())["contextTemplate"]["extensions"].values()))
    assert (await lesson.send(lesson.st("initialized", sid), lesson.st("completed", sid))).status_code == 200
    # the licence is ended by hand, then given again: the same registration continues (GROUP-6-PLAN decision 8)
    v = (await client.get(f"{base(w)}/content/{w['course'].id}/licences", headers=await h(client))).json()
    lid = next(p["id"] for p in v["people"] if p["name"] == sam.display_name)
    assert (await client.post(f"{base(w)}/licences/{lid}/end", headers=await h(client))).status_code == 200
    [c] = (await mine(client, w, sam)).json()
    assert c["state"] == "ended" and c["status"] == "completed"  # the work is kept
    await give(client, w, sam)
    [c] = (await mine(client, w, sam)).json()
    assert (c["state"], c["status"]) == ("open", "completed")
    again = await Lesson(content, (await open_(client, w, sam)).json()["url"]).start()
    assert again.q["registration"] == lesson.q["registration"]
    async with AsyncSessionLocal() as s:
        assert (await s.execute(select(ProgressCourse.status))).scalar_one() == "completed"
