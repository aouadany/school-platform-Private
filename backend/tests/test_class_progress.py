"""Group 6c: the Progress table of a class (who sees it, which courses, real progress only). Invented people and courses;
the LRS is the fake of test_tracking."""
from sqlalchemy import select

from app.db import AsyncSessionLocal
from app.models import ClassTeacher, CoordinatorTeacher, User

from .test_licences import ADMIN, OWNER, add, base, class_on, give, grant, h, remove
from .test_my_courses import open_, setup
from .test_tracking import Lesson, content, fake_lrs  # noqa: F401  (fixtures)


async def progress(client, w, who, class_id=None):
    return await client.get(f"{base(w)}/classes/{class_id or w['c7a']}/progress", headers=await h(client, who))


async def staff(w):
    """t0 teaches 7A; the coordinator looks after t0; t1 teaches nothing."""
    async with AsyncSessionLocal() as s:
        coord = (await s.execute(select(User).where(User.email == "coord.a@example.test"))).scalar_one()
        s.add(ClassTeacher(class_id=w["c7a"], school_id=w["a"].id, teacher_id=w["t"][0].id))
        s.add(CoordinatorTeacher(school_id=w["a"].id, coordinator_id=coord.id, teacher_id=w["t"][0].id))
        await s.commit()


async def test_who_sees_the_progress_of_a_class(client, fake_lrs):
    w = await setup()
    await staff(w)
    await add(client, w, w["c7a"], w["s"][0])
    for who, code in ((OWNER, 200), (ADMIN, 200), ("t0.a@example.test", 200), ("coord.a@example.test", 200),
                      ("t1.a@example.test", 404), ("s0.a@example.test", 403), ("admin.b@example.test", 404)):
        assert (await progress(client, w, who)).status_code == code, who


async def test_columns_cells_and_real_progress_only(client, content, fake_lrs):
    w = await setup()
    await staff(w)
    s0, s1, s2 = w["s"][0], w["s"][1], w["s"][2]
    await grant(client, w)
    await add(client, w, w["c7a"], s0, s1)
    # no class licence and no licence: the class has no course column yet
    t = (await progress(client, w, ADMIN)).json()
    assert t["courses"] == [] and [r["display_name"] for r in t["students"]] == ["Student 0", "Student 1"]
    # one student licensed by hand: the course becomes a column; the other student's cell says "none"
    await give(client, w, s0)
    t = (await progress(client, w, "t0.a@example.test")).json()
    assert [c["title"] for c in t["courses"]] == [w["course"].title]
    cells = {r["display_name"]: r["cells"][0] for r in t["students"]}
    assert (cells["Student 0"]["licence"], cells["Student 0"]["opened"], cells["Student 0"]["status"]) == ("live", False, "not_started")
    assert cells["Student 1"]["licence"] == "none"
    # Student 0 opens and completes: counted. The school admin's own TEST never shows.
    lesson = await Lesson(content, (await open_(client, w, s0)).json()["url"]).start()
    sid = next(iter((await lesson.launch_data())["contextTemplate"]["extensions"].values()))
    for verb in ("initialized", "completed", "terminated"):
        assert (await lesson.send(lesson.st(verb, sid))).status_code == 200
    assert (await client.post(f"{base(w)}/content/{w['course'].id}/test-launch", headers=await h(client))).status_code == 200
    t = (await progress(client, w, "coord.a@example.test")).json()
    cells = {r["display_name"]: r["cells"][0] for r in t["students"]}
    c0 = cells["Student 0"]
    assert (c0["opened"], c0["status"], c0["aus_satisfied"], c0["aus_counted"], c0["seconds_spent"]) == (True, "completed", 1, 1, 65)
    assert c0["last_at"] and cells["Student 1"]["status"] == "not_started"
    # a student of another class is never a row; one who leaves the class disappears from it
    await add(client, w, w["c7b"], s2)
    await remove(client, w, w["c7a"], s1)
    t = (await progress(client, w, ADMIN)).json()
    assert [r["display_name"] for r in t["students"]] == ["Student 0"]


async def test_a_licensed_class_shows_its_course_and_the_waiting_line(client, fake_lrs):
    w = await setup(student_seats=1)
    await staff(w)
    await grant(client, w)
    await add(client, w, w["c7a"], w["s"][0], w["s"][1])
    assert (await class_on(client, w, w["c7a"])).status_code == 200
    t = (await progress(client, w, ADMIN)).json()
    assert len(t["courses"]) == 1 and t["courses"][0]["au_count"] == 1
    assert sorted(r["cells"][0]["licence"] for r in t["students"]) == ["live", "waiting"]
