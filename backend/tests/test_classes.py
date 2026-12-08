"""Group 4a: classes, rosters, the coordinator's view, and password resets by teachers and coordinators."""
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.db import AsyncSessionLocal
from app.models import ClassStudent, ClassTeacher, CoordinatorTeacher, PasswordEvent, User

from .conftest import add_role, bearer, make_school, make_user, token_for


class World:
    pass


async def world() -> World:
    w = World()
    w.a, w.b = await make_school("School A"), await make_school("School B")
    mk = lambda role, tag, sch, name: make_user(role, email=f"{tag}@example.test", school=sch, display_name=name)  # noqa: E731
    w.admin = await mk("school_admin", "admin.a", w.a, "Alice Admin")
    w.coord = await mk("coordinator", "coord.a", w.a, "Carla Coord")
    w.t1 = await mk("teacher", "t1.a", w.a, "Tom Teacher")
    w.t2 = await mk("teacher", "t2.a", w.a, "Tina Teacher")
    w.t3 = await mk("teacher", "t3.a", w.a, "Theo Teacher")
    w.s1 = await mk("student", "s1.a", w.a, "Sam Student")
    w.s2 = await mk("student", "s2.a", w.a, "Sally Student")
    w.s3 = await mk("student", "s3.a", w.a, "Stan Student")
    w.admin_b = await mk("school_admin", "admin.b", w.b, "Bob Admin")
    w.tb = await mk("teacher", "t.b", w.b, "Tess Teacher")
    w.sb = await mk("student", "s.b", w.b, "Sid Student")
    w.owner = await make_user("owner", email="owner@example.test")
    async with AsyncSessionLocal() as s:  # the coordinator looks after Tom and Tina, not Theo
        for t in (w.t1, w.t2):
            s.add(CoordinatorTeacher(school_id=w.a.id, coordinator_id=w.coord.id, teacher_id=t.id))
        await s.commit()
    return w


async def hdr(client, email):
    return bearer(await token_for(client, email))


def c(school, tail=""):
    return f"/api/schools/{school.id}/classes{tail}"


async def new_class(client, w, who="admin.a@example.test", name="Class 1", teachers=(), **extra):
    h = await hdr(client, who)
    r = await client.post(c(w.a), headers=h, json={"name": name, "teacher_ids": [str(t.id) for t in teachers], **extra})
    assert r.status_code == 201, r.text
    return r.json()


async def fill(client, w, cls, students, who="admin.a@example.test"):
    h = await hdr(client, who)
    r = await client.post(c(w.a, f"/{cls['id']}/students"), headers=h, json={"student_ids": [str(s.id) for s in students]})
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- creating and editing

async def test_admin_creates_any_class_and_a_teacher_creates_their_own(client):
    w = await world()
    made = await new_class(client, w, teachers=(w.t1, w.t2), grade="7", subject="Maths")
    assert made["name"] == "Class 1" and made["grade"] == "7" and sorted(t["display_name"] for t in made["teachers"]) == ["Tina Teacher", "Tom Teacher"]
    h = await hdr(client, "t3.a@example.test")  # a teacher names nobody else: they become the teacher
    r = await client.post(c(w.a), headers=h, json={"name": "Theo's class", "teacher_ids": [str(w.t1.id)]})
    assert r.status_code == 201 and [t["display_name"] for t in r.json()["teachers"]] == ["Theo Teacher"] and r.json()["can_edit"] is True
    for who in ("coord.a@example.test", "s1.a@example.test"):
        assert (await client.post(c(w.a), headers=await hdr(client, who), json={"name": "Nope"})).status_code == 403


async def test_class_names_are_unique_per_school_until_archived_and_teachers_must_be_teachers_of_the_school(client):
    w = await world()
    h = await hdr(client, "admin.a@example.test")
    first = await new_class(client, w, name="Year 7A")
    assert (await client.post(c(w.a), headers=h, json={"name": "  year   7a "})).status_code == 409
    bb = await new_class_b(client, w, "Year 7A")  # the same name in school B is fine
    assert bb
    assert (await client.patch(c(w.a, f"/{first['id']}"), headers=h, json={"archived": True})).json()["archived"] is True
    again = await client.post(c(w.a), headers=h, json={"name": "Year 7A"})  # an archived class frees its name
    assert again.status_code == 201
    assert (await client.patch(c(w.a, f"/{first['id']}"), headers=h, json={"archived": False})).status_code == 409  # now taken
    for bad in (w.s1, w.tb, w.coord):  # a student, a teacher of another school, a non-teacher
        r = await client.post(c(w.a), headers=h, json={"name": "X " + bad.display_name, "teacher_ids": [str(bad.id)]})
        assert r.status_code == 422, bad.display_name


async def new_class_b(client, w, name):
    h = await hdr(client, "admin.b@example.test")
    r = await client.post(c(w.b), headers=h, json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()


async def test_edit_archive_and_who_may(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    ht1, ht2, hco = [await hdr(client, e) for e in ("t1.a@example.test", "t2.a@example.test", "coord.a@example.test")]
    ok = await client.patch(c(w.a, f"/{cls['id']}"), headers=ht1, json={"name": "Renamed", "grade": "8", "subject": ""})
    assert ok.status_code == 200 and ok.json()["name"] == "Renamed" and ok.json()["subject"] is None
    assert (await client.patch(c(w.a, f"/{cls['id']}"), headers=ht2, json={"name": "Mine now"})).status_code == 404  # not their class
    assert (await client.patch(c(w.a, f"/{cls['id']}"), headers=hco, json={"name": "Mine now"})).status_code == 403  # coordinator: read only
    assert (await client.patch(c(w.a, f"/{cls['id']}"), headers=ht1, json={"name": ""})).status_code == 422


async def test_only_an_admin_sets_the_teachers_of_a_class(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    ha, ht1 = await hdr(client, "admin.a@example.test"), await hdr(client, "t1.a@example.test")
    url = c(w.a, f"/{cls['id']}/teachers")
    assert (await client.put(url, headers=ht1, json={"teacher_ids": [str(w.t2.id)]})).status_code == 403
    r = await client.put(url, headers=ha, json={"teacher_ids": [str(w.t2.id), str(w.t3.id)]})
    assert r.status_code == 200 and sorted(t["display_name"] for t in r.json()["teachers"]) == ["Theo Teacher", "Tina Teacher"]
    assert (await client.put(url, headers=ha, json={"teacher_ids": [str(w.tb.id)]})).status_code == 422
    assert (await client.get(c(w.a, f"/{cls['id']}"), headers=ht1)).status_code == 404  # Tom no longer teaches it


# ---------------------------------------------------------------- who sees what

async def test_each_person_sees_only_their_classes(client):
    w = await world()
    c1 = await new_class(client, w, name="Tom's", teachers=(w.t1,))
    c2 = await new_class(client, w, name="Tina's", teachers=(w.t2,))
    c3 = await new_class(client, w, name="Theo's", teachers=(w.t3,))
    await fill(client, w, c1, [w.s1])
    await fill(client, w, c3, [w.s2])
    names = lambda r: sorted(x["name"] for x in r.json())  # noqa: E731
    got = {e: names(await client.get(c(w.a), headers=await hdr(client, e))) for e in (
        "admin.a@example.test", "t1.a@example.test", "coord.a@example.test", "s1.a@example.test", "s3.a@example.test")}
    assert got["admin.a@example.test"] == ["Theo's", "Tina's", "Tom's"]
    assert got["t1.a@example.test"] == ["Tom's"]
    assert got["coord.a@example.test"] == ["Tina's", "Tom's"]  # Theo is not one of their teachers
    assert got["s1.a@example.test"] == ["Tom's"] and got["s3.a@example.test"] == []
    hco = await hdr(client, "coord.a@example.test")
    assert (await client.get(c(w.a, f"/{c3['id']}"), headers=hco)).status_code == 404
    only_tom = await client.get(c(w.a) + f"?teacher_id={w.t1.id}", headers=hco)
    assert names(only_tom) == ["Tom's"]
    assert names(await client.get(c(w.a) + f"?teacher_id={w.t3.id}", headers=hco)) == []  # the filter cannot widen the view
    assert c2


async def test_the_coordinator_sees_the_roster_read_only_and_a_student_never_sees_classmates(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    await fill(client, w, cls, [w.s1, w.s2])
    hco, hs = await hdr(client, "coord.a@example.test"), await hdr(client, "s1.a@example.test")
    d = (await client.get(c(w.a, f"/{cls['id']}"), headers=hco)).json()
    assert [s["display_name"] for s in d["students"]] == ["Sally Student", "Sam Student"] and d["can_edit"] is False and all(s["can_reset"] for s in d["students"])
    me = (await client.get(c(w.a, f"/{cls['id']}"), headers=hs)).json()
    assert me["students"] is None and me["student_count"] == 0 and [t["display_name"] for t in me["teachers"]] == ["Tom Teacher"]
    for method, tail, body in (("POST", "/students", {"student_ids": [str(w.s3.id)]}), ("DELETE", f"/students/{w.s1.id}", None)):
        assert (await client.request(method, c(w.a, f"/{cls['id']}{tail}"), headers=hco, json=body)).status_code == 403
        assert (await client.request(method, c(w.a, f"/{cls['id']}{tail}"), headers=hs, json=body)).status_code == 403
    assert (await client.get(c(w.a, f"/{cls['id']}/addable-students?q=sa"), headers=hco)).status_code == 403


async def test_archived_classes_are_hidden_from_students_and_listed_on_request(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    await fill(client, w, cls, [w.s1])
    ha, hs = await hdr(client, "admin.a@example.test"), await hdr(client, "s1.a@example.test")
    await client.patch(c(w.a, f"/{cls['id']}"), headers=ha, json={"archived": True})
    assert (await client.get(c(w.a), headers=hs)).json() == []
    assert (await client.get(c(w.a, f"/{cls['id']}"), headers=hs)).status_code == 404
    assert (await client.get(c(w.a), headers=ha)).json() == []
    assert [x["name"] for x in (await client.get(c(w.a) + "?include_archived=true", headers=ha)).json()] == ["Class 1"]
    r = await client.post(c(w.a, f"/{cls['id']}/students"), headers=ha, json={"student_ids": [str(w.s2.id)]})
    assert r.status_code == 409  # no new students in an archived class


# ---------------------------------------------------------------- the roster

async def test_adding_and_removing_students(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    ht1 = await hdr(client, "t1.a@example.test")
    d = await fill(client, w, cls, [w.s1, w.s2], who="t1.a@example.test")
    assert d["student_count"] == 2
    assert (await fill(client, w, cls, [w.s1], who="t1.a@example.test"))["student_count"] == 2  # again: no second place
    for bad in (w.sb, w.t2, w.coord):  # another school's student, a teacher, a coordinator
        r = await client.post(c(w.a, f"/{cls['id']}/students"), headers=ht1, json={"student_ids": [str(bad.id), str(w.s3.id)]})
        assert r.status_code == 422, bad.display_name
    assert (await client.get(c(w.a, f"/{cls['id']}"), headers=ht1)).json()["student_count"] == 2  # nothing half-added
    gone = await client.delete(c(w.a, f"/{cls['id']}/students/{w.s1.id}"), headers=ht1)
    assert gone.status_code == 200 and [s["display_name"] for s in gone.json()["students"]] == ["Sally Student"]
    assert (await client.delete(c(w.a, f"/{cls['id']}/students/{w.s1.id}"), headers=ht1)).status_code == 404
    back = await fill(client, w, cls, [w.s1], who="t1.a@example.test")  # a student who left can be added again
    assert back["student_count"] == 2
    async with AsyncSessionLocal() as s:
        rows = (await s.execute(select(ClassStudent).where(ClassStudent.student_id == w.s1.id))).scalars().all()
    assert len(rows) == 1 and rows[0].status == "active"


async def test_the_student_picker_is_small_and_never_shows_other_schools_or_emails(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    await fill(client, w, cls, [w.s1])
    ht1 = await hdr(client, "t1.a@example.test")
    url = c(w.a, f"/{cls['id']}/addable-students")
    assert (await client.get(url + "?q=s", headers=ht1)).json() == []  # needs two letters
    found = (await client.get(url + "?q=student", headers=ht1)).json()
    assert [f["display_name"] for f in found] == ["Sally Student", "Stan Student"]  # Sam is in the class; Sid is in school B
    assert all(set(f) == {"id", "display_name", "username"} for f in found)
    assert (await client.get(url + "?q=sid", headers=ht1)).json() == []


async def test_removing_a_role_removes_the_person_from_their_classes(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1, w.t2))
    await fill(client, w, cls, [w.s1])
    ha = await hdr(client, "admin.a@example.test")
    users = f"/api/schools/{w.a.id}/users"
    for person, role in ((w.t1, "teacher"), (w.s1, "student")):
        roles = (await client.get(f"{users}/{person.id}/roles", headers=ha)).json()
        mid = next(m["id"] for m in roles if m["role"] == role)
        assert (await client.delete(f"{users}/{person.id}/roles/{mid}", headers=ha)).status_code == 200
    d = (await client.get(c(w.a, f"/{cls['id']}"), headers=ha)).json()
    assert [t["display_name"] for t in d["teachers"]] == ["Tina Teacher"] and d["students"] == []


# ---------------------------------------------------------------- other schools and the database

async def test_nothing_of_school_b_is_reachable_from_school_a(client):
    w = await world()
    cb = await new_class_b(client, w, "B class")
    ha = await hdr(client, "admin.a@example.test")
    b = f"/api/schools/{w.b.id}/classes"
    calls = [("GET", b, None), ("POST", b, {"name": "X"}), ("GET", f"{b}/{cb['id']}", None), ("PATCH", f"{b}/{cb['id']}", {"name": "X"}),
             ("PUT", f"{b}/{cb['id']}/teachers", {"teacher_ids": []}), ("POST", f"{b}/{cb['id']}/students", {"student_ids": [str(w.sb.id)]}),
             ("DELETE", f"{b}/{cb['id']}/students/{w.sb.id}", None), ("GET", f"{b}/{cb['id']}/addable-students?q=si", None),
             ("POST", f"{b}/{cb['id']}/students/{w.sb.id}/reset-password", {})]
    for method, url, body in calls:
        assert (await client.request(method, url, headers=ha, json=body)).status_code == 404, (method, url)
    # School A's own routes with school B's class id: also not found, never a leak.
    for method, tail, body in (("GET", "", None), ("PATCH", "", {"name": "X"}), ("POST", f"/students/{w.sb.id}/reset-password", {})):
        assert (await client.request(method, c(w.a, f"/{cb['id']}{tail}"), headers=ha, json=body)).status_code == 404


async def test_the_database_keeps_classes_inside_one_school(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    from app.models import Class
    async with AsyncSessionLocal() as s:
        s.add(ClassTeacher(class_id=cls["id"], school_id=w.a.id, teacher_id=w.tb.id))  # a teacher of school B in school A's class
        with pytest.raises(IntegrityError):
            await s.commit()
    async with AsyncSessionLocal() as s:
        s.add(ClassStudent(class_id=cls["id"], school_id=w.a.id, student_id=w.sb.id))
        with pytest.raises(IntegrityError):
            await s.commit()
    async with AsyncSessionLocal() as s:  # a class of school A claimed by school B
        s.add(ClassStudent(class_id=cls["id"], school_id=w.b.id, student_id=w.sb.id))
        with pytest.raises(IntegrityError):
            await s.commit()
    async with AsyncSessionLocal() as s:  # a teacher cannot be put in as a student, nor the reverse
        s.add(ClassStudent(class_id=cls["id"], school_id=w.a.id, student_id=w.t2.id))
        with pytest.raises(IntegrityError):
            await s.commit()
    await fill(client, w, cls, [w.s1])
    async with AsyncSessionLocal() as s:  # a class that still has students cannot be deleted
        with pytest.raises(IntegrityError):
            await s.execute(text("DELETE FROM classes WHERE id = :i"), {"i": cls["id"]})
            await s.commit()
    assert Class


# ---------------------------------------------------------------- password resets

async def reset(client, who, w, cls, student, body=None):
    return await client.post(c(w.a, f"/{cls['id']}/students/{student.id}/reset-password"), headers=await hdr(client, who), json=body or {})


async def test_a_teacher_resets_a_student_of_their_own_class_and_it_is_recorded(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    await fill(client, w, cls, [w.s1])
    r = await reset(client, "t1.a@example.test", w, cls, w.s1)
    assert r.status_code == 200 and len(r.json()["temporary_password"]) >= 10
    typed = await reset(client, "t1.a@example.test", w, cls, w.s1, {"new_password": "typed-temp-pw-1"})
    assert typed.status_code == 200 and typed.json()["temporary_password"] == "typed-temp-pw-1"
    assert (await reset(client, "t1.a@example.test", w, cls, w.s1, {"new_password": "short"})).status_code == 422
    async with AsyncSessionLocal() as s:
        events = (await s.execute(select(PasswordEvent).where(PasswordEvent.user_id == w.s1.id, PasswordEvent.kind == "staff_reset"))).scalars().all()
        assert len(events) == 2 and {e.actor_id for e in events} == {w.t1.id}
        assert (await s.get(User, w.s1.id)).must_change_password is True
    # The history (owner's view) names the teacher and says "reset by a teacher or coordinator", never the password.
    hist = (await client.get(f"/api/admin/users/{w.s1.id}/password-history", headers=await hdr(client, "owner@example.test"))).json()
    assert [h["kind"] for h in hist][:2] == ["staff_reset", "staff_reset"] and hist[0]["actor_name"] == w.t1.display_name
    assert "typed-temp-pw-1" not in str(hist) and r.json()["temporary_password"] not in str(hist)
    # The student can sign in with the typed temporary password (and must change it).
    login = await client.post("/api/auth/login", json={"email": "s1.a@example.test", "password": "typed-temp-pw-1", "remember_me": False})
    assert login.status_code == 200


async def test_the_reset_power_follows_the_class_at_once(client):
    w = await world()
    c1 = await new_class(client, w, name="Tom's", teachers=(w.t1,))
    await new_class(client, w, name="Tina's", teachers=(w.t2,))
    await fill(client, w, c1, [w.s1, w.s2])
    ha = await hdr(client, "admin.a@example.test")
    assert (await reset(client, "t2.a@example.test", w, c1, w.s1)).status_code == 404  # another teacher's class
    assert (await reset(client, "t1.a@example.test", w, c1, w.s3)).status_code == 404  # a student who is not in the class
    # the student leaves the class -> the power ends
    await client.delete(c(w.a, f"/{c1['id']}/students/{w.s1.id}"), headers=ha)
    assert (await reset(client, "t1.a@example.test", w, c1, w.s1)).status_code == 404
    # the class is archived -> the power ends (the admin still has the general rule)
    await client.patch(c(w.a, f"/{c1['id']}"), headers=ha, json={"archived": True})
    assert (await reset(client, "t1.a@example.test", w, c1, w.s2)).status_code == 403
    assert (await reset(client, "admin.a@example.test", w, c1, w.s2)).status_code == 200
    await client.patch(c(w.a, f"/{c1['id']}"), headers=ha, json={"archived": False})
    assert (await reset(client, "t1.a@example.test", w, c1, w.s2)).status_code == 200
    # the teacher leaves the class -> the power ends
    await client.put(c(w.a, f"/{c1['id']}/teachers"), headers=ha, json={"teacher_ids": [str(w.t3.id)]})
    assert (await reset(client, "t1.a@example.test", w, c1, w.s2)).status_code == 404


async def test_the_reset_limits_student_role_only_and_no_other_school(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    await fill(client, w, cls, [w.s1, w.s2, w.s3])
    await add_role(w.s2, w.b, "student")  # a student who also belongs to school B
    await add_role(w.s3, w.a, "parent")  # a student who is also a parent: not "Student role only"
    for student in (w.s2, w.s3):
        assert (await reset(client, "t1.a@example.test", w, cls, student)).status_code == 403
        assert (await reset(client, "coord.a@example.test", w, cls, student)).status_code == 403
    assert (await reset(client, "t1.a@example.test", w, cls, w.s1)).status_code == 200
    # nobody resets themself through a class: a teacher who is also in the roster as a student is refused too
    await add_role(w.t1, w.a, "student")
    await fill(client, w, cls, [w.t1])
    assert (await reset(client, "t1.a@example.test", w, cls, w.t1)).status_code == 403


async def test_can_reset_per_student_matches_what_the_server_accepts(client):
    """Each roster row says whether THIS person may reset THAT student; the button is shown only then."""
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    await fill(client, w, cls, [w.s1, w.s2, w.s3])
    await add_role(w.s2, w.b, "student")  # also in school B: teacher/coordinator/admin of A may not reset
    await add_role(w.s3, w.a, "parent")   # not Student-role-only: teacher/coordinator may not, the admin may
    ha = await hdr(client, "admin.a@example.test")

    async def flags(who: str) -> dict[str, bool]:
        d = (await client.get(c(w.a, f"/{cls['id']}"), headers=await hdr(client, who))).json()
        return {s["display_name"]: s["can_reset"] for s in d["students"]}

    for who in ("t1.a@example.test", "coord.a@example.test"):
        assert await flags(who) == {"Sam Student": True, "Sally Student": False, "Stan Student": False}
    assert await flags("admin.a@example.test") == {"Sam Student": True, "Sally Student": False, "Stan Student": True}
    # the flag and the route agree, student by student
    for student in (w.s1, w.s2, w.s3):
        for who in ("t1.a@example.test", "coord.a@example.test", "admin.a@example.test"):
            shown = (await flags(who))[student.display_name]
            assert (await reset(client, who, w, cls, student)).status_code == (200 if shown else 403)
    # archived class: teacher and coordinator lose the flag, the admin keeps the general rule
    await client.patch(c(w.a, f"/{cls['id']}"), headers=ha, json={"archived": True})
    assert not any((await flags("t1.a@example.test")).values())
    assert not any((await flags("coord.a@example.test")).values())


async def test_people_rows_say_whether_the_account_can_be_managed(client):
    w = await world()
    ha = await hdr(client, "admin.a@example.test")
    await add_role(w.s2, w.b, "student")  # belongs to another school too: this school's admin may not manage the account
    rows = (await client.get(f"/api/schools/{w.a.id}/users", headers=ha)).json()
    by = {r["display_name"]: r["can_manage"] for r in rows}
    assert by["Sam Student"] is True and by["Sally Student"] is False
    assert by["Alice Admin"] is False  # never yourself
    ho = await hdr(client, "owner@example.test")
    allrows = (await client.get("/api/admin/users", headers=ho)).json()
    assert all(r["can_manage"] is (r["role"] != "owner") for r in allrows)


async def test_a_coordinator_resets_only_students_of_their_teachers_classes(client):
    w = await world()
    mine = await new_class(client, w, name="Tom's", teachers=(w.t1,))
    theirs = await new_class(client, w, name="Theo's", teachers=(w.t3,))
    await fill(client, w, mine, [w.s1])
    await fill(client, w, theirs, [w.s2])
    assert (await reset(client, "coord.a@example.test", w, mine, w.s1)).status_code == 200
    assert (await reset(client, "coord.a@example.test", w, theirs, w.s2)).status_code == 404
    async with AsyncSessionLocal() as s:
        ev = (await s.execute(select(PasswordEvent).where(PasswordEvent.user_id == w.s1.id, PasswordEvent.kind == "staff_reset"))).scalars().all()
        assert [e.actor_id for e in ev] == [w.coord.id]
        # unassign the teacher: the next reset is a 404 at once
        await s.execute(text("DELETE FROM coordinator_teachers WHERE teacher_id = :t"), {"t": w.t1.id})
        await s.commit()
    assert (await reset(client, "coord.a@example.test", w, mine, w.s1)).status_code == 404
    # a student, and a teacher who is not in the class, have no power
    assert (await reset(client, "s2.a@example.test", w, theirs, w.s2)).status_code == 403


async def test_a_class_reset_never_lists_or_logs_the_password(client, capsys):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    await fill(client, w, cls, [w.s1])
    secret = (await reset(client, "t1.a@example.test", w, cls, w.s1, {"new_password": "very-secret-temp-9"})).json()["temporary_password"]
    ht1 = await hdr(client, "t1.a@example.test")
    for url in (c(w.a), c(w.a, f"/{cls['id']}"), f"/api/schools/{w.a.id}/my-teachers"):
        assert secret not in (await client.get(url, headers=ht1)).text
    out = capsys.readouterr()
    assert secret not in out.out and secret not in out.err


async def test_class_places_count_any_status_and_only_this_school(client):
    w = await world()
    c1 = await new_class(client, w, name="One", teachers=(w.t1,))
    c2 = await new_class(client, w, name="Two", teachers=(w.t1,))
    await fill(client, w, c1, [w.s1])
    await fill(client, w, c2, [w.s1])
    ha = await hdr(client, "admin.a@example.test")
    url = f"/api/schools/{w.a.id}/users/{w.s1.id}/class-places"
    assert (await client.get(url, headers=ha)).json() == {"count": 2}
    await client.delete(c(w.a, f"/{c1['id']}/students/{w.s1.id}"), headers=ha)  # left: still history, still counted
    assert (await client.get(url, headers=ha)).json() == {"count": 2}
    assert (await client.get(f"/api/schools/{w.a.id}/users/{w.s2.id}/class-places", headers=ha)).json() == {"count": 0}
    assert (await client.get(f"/api/schools/{w.a.id}/users/{w.sb.id}/class-places", headers=ha)).status_code == 404  # school B's student
    for who in ("t1.a@example.test", "coord.a@example.test", "s1.a@example.test"):
        assert (await client.get(url, headers=await hdr(client, who))).status_code == 403
    ho = await hdr(client, "owner@example.test")
    assert (await client.get(f"/api/admin/users/{w.s1.id}/class-places?school_id={w.a.id}", headers=ho)).json() == {"count": 2}
    assert (await client.get(f"/api/admin/users/{w.s1.id}/class-places?school_id={w.b.id}", headers=ho)).json() == {"count": 0}
    assert (await client.get(f"/api/admin/users/{w.s1.id}/class-places?school_id={w.a.id}", headers=ha)).status_code == 403
    # Removing the Student role really does delete every place (the warning is true).
    roles = (await client.get(f"/api/schools/{w.a.id}/users/{w.s1.id}/roles", headers=ha)).json()
    mid = next(m["id"] for m in roles if m["role"] == "student")
    assert (await client.delete(f"/api/schools/{w.a.id}/users/{w.s1.id}/roles/{mid}", headers=ha)).status_code == 200
    async with AsyncSessionLocal() as s2:
        left = (await s2.execute(select(ClassStudent).where(ClassStudent.student_id == w.s1.id))).scalars().all()
    assert left == []
