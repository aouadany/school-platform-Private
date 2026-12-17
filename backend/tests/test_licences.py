"""Group 5d, step 2: seats and licences (rules in app/licences.py; plan in docs/GROUP-5-PLAN.md section 12). Invented people
only. Most checks go through the real routes; the class changes use the class routes, so the hooks are tested too."""
import asyncio
import uuid
from datetime import timedelta

from sqlalchemy import select

from app.db import AsyncSessionLocal
from app.models import Class, ClassStudent, ContentEvent, ContentLicence, Membership

from .conftest import bearer, make_school, make_user, token_for
from .test_content_grants import NOW, make_course

OWNER = "owner@example.test"
ADMIN = "admin.a@example.test"


async def world(student_seats=2, teacher_seats=1, n_students=4):
    a = await make_school("School A")
    b = await make_school("School B")
    await make_user("owner", email=OWNER)
    await make_user("school_admin", email=ADMIN, school=a, display_name="Alice Admin")
    await make_user("school_admin", email="admin.b@example.test", school=b)
    teachers = [await make_user("teacher", email=f"t{i}.a@example.test", school=a, display_name=f"Teacher {i}") for i in range(2)]
    students = [await make_user("student", email=f"s{i}.a@example.test", school=a, display_name=f"Student {i}") for i in range(n_students)]
    await make_user("coordinator", email="coord.a@example.test", school=a)
    other = await make_user("student", email="s.b@example.test", school=b)
    course, _ = await make_course()
    async with AsyncSessionLocal() as s:
        c7a, c7b = Class(school_id=a.id, name="7A"), Class(school_id=a.id, name="7B")
        s.add_all([c7a, c7b])
        await s.commit()
    return dict(a=a, b=b, course=course, t=teachers, s=students, other=other, c7a=c7a.id, c7b=c7b.id,
                seats=(student_seats, teacher_seats))


async def h(client, email=ADMIN):
    return bearer(await token_for(client, email))


async def grant(client, w, **seats):
    body = {"school_id": str(w["a"].id), "student_seats": w["seats"][0], "teacher_seats": w["seats"][1], **seats}
    r = await client.post(f"/api/admin/content/courses/{w['course'].id}/grants", headers=await h(client, OWNER), json=body)
    assert r.status_code == 201, r.text
    return r.json()["grants"][0]


def base(w):
    return f"/api/schools/{w['a'].id}"


async def view(client, w, email=ADMIN):
    return await client.get(f"{base(w)}/content/{w['course'].id}/licences", headers=await h(client, email))


async def give(client, w, user, role="student"):
    return await client.post(f"{base(w)}/content/{w['course'].id}/licences", headers=await h(client),
                             json={"user_id": str(user.id), "role": role})


async def class_on(client, w, class_id):
    return await client.post(f"{base(w)}/content/{w['course'].id}/class-licences", headers=await h(client),
                             json={"class_id": str(class_id)})


async def add(client, w, class_id, *users):
    r = await client.post(f"{base(w)}/classes/{class_id}/students", headers=await h(client),
                          json={"student_ids": [str(u.id) for u in users]})
    assert r.status_code == 200, r.text


async def remove(client, w, class_id, user):
    r = await client.delete(f"{base(w)}/classes/{class_id}/students/{user.id}", headers=await h(client))
    assert r.status_code == 200, r.text


def states(v) -> dict[str, str]:
    """{name: state} of live and waiting licences."""
    return {p["name"]: p["state"] for p in v["people"]}


async def owner_seats(client, w, gid, **seats):
    return await client.patch(f"/api/admin/content/grants/{gid}", headers=await h(client, OWNER), json=seats)


# --- by hand -----------------------------------------------------------------------------------------------------------

async def test_by_hand_until_every_seat_is_used_then_end_frees_one(client):
    w = await world()
    await grant(client, w)
    assert (await give(client, w, w["s"][0])).status_code == 200
    assert (await give(client, w, w["s"][0])).json()["error_code"] == "licence_exists"
    r = await give(client, w, w["s"][1])
    assert r.json()["students_used"] == 2 and r.json()["student_seats"] == 2
    r = await give(client, w, w["s"][2])
    assert r.status_code == 409 and r.json()["error_code"] == "no_seat_left"
    assert (await give(client, w, w["t"][0], "teacher")).status_code == 200
    assert (await give(client, w, w["t"][1], "teacher")).json()["error_code"] == "no_seat_left"  # 1 teacher seat
    assert (await give(client, w, w["s"][0], "teacher")).json()["error_code"] == "licence_person_not_found"  # not a teacher
    assert (await give(client, w, w["other"])).json()["error_code"] == "licence_person_not_found"  # another school
    lid = next(p["id"] for p in (await view(client, w)).json()["people"] if p["name"] == "Student 0")
    r = await client.post(f"{base(w)}/licences/{lid}/end", headers=await h(client))
    assert r.json()["students_used"] == 1 and r.json()["ended"][0]["ended_reason"] == "revoked"
    assert (await give(client, w, w["s"][2])).status_code == 200


async def test_unlimited_seats(client):
    w = await world(student_seats=None, teacher_seats=None)
    await grant(client, w)
    for s in w["s"]:
        assert (await give(client, w, s)).status_code == 200
    assert (await view(client, w)).json()["students_used"] == 4


async def test_two_admins_at_once_cannot_pass_the_limit(client):
    w = await world(student_seats=1)
    await grant(client, w)
    results = await asyncio.gather(*(give(client, w, s) for s in w["s"]))
    assert sorted(r.status_code for r in results) == [200, 409, 409, 409]
    assert (await view(client, w)).json()["students_used"] == 1


# --- whole class, waiting line --------------------------------------------------------------------------------------

async def test_class_licence_gives_licences_then_waiting_line_then_seat_frees(client):
    w = await world(student_seats=2)
    await grant(client, w)
    await add(client, w, w["c7a"], w["s"][0], w["s"][1], w["s"][2])
    v = (await class_on(client, w, w["c7a"])).json()
    assert list(states(v).values()).count("live") == 2 and list(states(v).values()).count("waiting") == 1
    assert v["students_waiting"] == 1 and v["classes"][0]["students"] == 3
    await add(client, w, w["c7a"], w["s"][3])  # added later: waits behind the first one
    v = (await view(client, w)).json()
    waiting = [(p["name"], p["waiting_position"]) for p in v["people"] if p["state"] == "waiting"]
    assert [pos for _, pos in waiting] == [1, 2] and waiting[1][0] == "Student 3"
    first_waiting = waiting[0][0]
    live_one = next(u for u in w["s"] if states(v).get(u.display_name) == "live")
    await remove(client, w, w["c7a"], live_one)  # a seat frees: the first in line gets it
    v = (await view(client, w)).json()
    assert states(v)[first_waiting] == "live" and states(v)["Student 3"] == "waiting" and live_one.display_name not in states(v)
    assert any(e["ended_reason"] == "left_class" for e in v["ended"])


async def test_class_licence_off_ends_class_licences_but_keeps_by_hand_ones(client):
    w = await world(student_seats=None)
    await grant(client, w)
    await add(client, w, w["c7a"], w["s"][0], w["s"][1])
    await give(client, w, w["s"][0])  # by hand first
    v = (await class_on(client, w, w["c7a"])).json()
    assert (await class_on(client, w, w["c7a"])).json()["error_code"] == "class_licence_exists"
    r = await client.post(f"{base(w)}/class-licences/{v['classes'][0]['id']}/end", headers=await h(client))
    assert states(r.json()) == {"Student 0": "live"} and r.json()["classes"] == []
    lid = next(p["id"] for p in v["people"] if p["name"] == "Student 1")
    assert (await client.post(f"{base(w)}/licences/{lid}/end", headers=await h(client))).json()["error_code"] == "licence_ended"


async def test_a_class_licence_is_not_ended_one_by_one(client):
    w = await world()
    await grant(client, w)
    await add(client, w, w["c7a"], w["s"][0])
    v = (await class_on(client, w, w["c7a"])).json()
    r = await client.post(f"{base(w)}/licences/{v['people'][0]['id']}/end", headers=await h(client))
    assert r.status_code == 409 and r.json()["error_code"] == "licence_from_class"


async def test_moving_from_a_to_b_keeps_one_licence_without_a_gap_and_coming_back_continues(client):
    w = await world(student_seats=1)
    await grant(client, w)
    await add(client, w, w["c7a"], w["s"][0])
    await class_on(client, w, w["c7a"])
    await class_on(client, w, w["c7b"])
    await add(client, w, w["c7b"], w["s"][0])  # in both for a moment: still ONE licence
    v = (await view(client, w)).json()
    assert v["students_used"] == 1 and len(v["people"]) == 1
    await remove(client, w, w["c7a"], w["s"][0])  # now only in B
    v = (await view(client, w)).json()
    assert v["students_used"] == 1 and v["people"][0]["class_name"] == "7B" and v["people"][0]["state"] == "live"
    async with AsyncSessionLocal() as s:
        rows = (await s.execute(select(ContentLicence).where(ContentLicence.user_id == w["s"][0].id)
                                .order_by(ContentLicence.ended_at.nulls_last()))).scalars().all()
    assert [r.ended_reason for r in rows] == ["replaced", None]
    assert rows[1].started_at == rows[0].started_at  # continuous
    await remove(client, w, w["c7b"], w["s"][0])
    assert (await view(client, w)).json()["students_used"] == 0
    await add(client, w, w["c7a"], w["s"][0])  # comes back: a licence again (progress is per student + course, group 6)
    assert states((await view(client, w)).json()) == {"Student 0": "live"}


async def test_join_request_approved_gets_a_licence_and_archiving_turns_class_licences_off(client):
    w = await world()
    await grant(client, w)
    await class_on(client, w, w["c7a"])
    async with AsyncSessionLocal() as s:
        s.add(ClassStudent(class_id=w["c7a"], school_id=w["a"].id, student_id=w["s"][0].id, status="pending", requested_at=NOW))
        await s.commit()
    assert states((await view(client, w)).json()) == {}  # waiting for approval: no licence yet
    r = await client.post(f"{base(w)}/classes/{w['c7a']}/requests/{w['s'][0].id}/approve", headers=await h(client))
    assert r.status_code == 200, r.text
    assert states((await view(client, w)).json()) == {"Student 0": "live"}
    r = await client.patch(f"{base(w)}/classes/{w['c7a']}", headers=await h(client), json={"archived": True})
    assert r.status_code == 200, r.text
    v = (await view(client, w)).json()
    assert v["classes"] == [] and v["students_used"] == 0 and v["ended"][0]["ended_reason"] == "class_licence_off"


async def test_removing_the_role_frees_the_seat_for_the_waiting_line(client):
    w = await world(student_seats=1)
    await grant(client, w)
    await add(client, w, w["c7a"], w["s"][0], w["s"][1])
    await class_on(client, w, w["c7a"])
    async with AsyncSessionLocal() as s:
        mid = (await s.execute(select(Membership.id).where(Membership.user_id == w["s"][0].id))).scalar_one()
    r = await client.delete(f"{base(w)}/users/{w['s'][0].id}/roles/{mid}", headers=await h(client))
    assert r.status_code == 200, r.text
    assert states((await view(client, w)).json()) == {"Student 1": "live"}


# --- owner: seats ----------------------------------------------------------------------------------------------------

async def test_owner_reduces_seats_newest_end_with_a_notice_and_class_students_wait_again(client):
    w = await world(student_seats=3)
    g = await grant(client, w)
    await give(client, w, w["s"][0])  # oldest
    await add(client, w, w["c7a"], w["s"][1], w["s"][2])
    await class_on(client, w, w["c7a"])
    r = await owner_seats(client, w, g["id"], student_seats=1)
    assert r.status_code == 200, r.text
    og = r.json()["grants"][0]
    assert (og["student_seats"], og["students_used"], og["students_waiting"]) == (1, 1, 2)
    assert "people" not in og and "names" not in str(og)  # numbers only for the owner
    v = (await view(client, w)).json()
    assert states(v) == {"Student 0": "live", "Student 1": "waiting", "Student 2": "waiting"}
    notice = v["notices"][0]
    assert notice["student_count"] == 2 and notice["names"] == ["Student 1", "Student 2"]
    assert len((await client.get(f"{base(w)}/licence-notices", headers=await h(client))).json()) == 1
    r = await client.post(f"{base(w)}/licence-notices/{notice['id']}/dismiss", headers=await h(client))
    assert r.json() == []
    r = await owner_seats(client, w, g["id"], student_seats=None)  # unlimited: everyone waiting gets one
    assert r.json()["grants"][0]["students_used"] == 3
    async with AsyncSessionLocal() as s:
        actions = (await s.execute(select(ContentEvent.action))).scalars().all()
    assert actions.count("seats_changed") == 2


async def test_owner_seat_numbers_are_checked(client):
    w = await world()
    g = await grant(client, w)
    for bad in (-1, 100001, "x"):
        assert (await owner_seats(client, w, g["id"], student_seats=bad)).status_code == 422
    r = await owner_seats(client, w, g["id"], teacher_seats=0)
    assert r.json()["grants"][0]["teacher_seats"] == 0 and r.json()["grants"][0]["student_seats"] == 2  # the other is kept
    assert (await owner_seats(client, w, g["id"], starts_at=(NOW - timedelta(days=1)).isoformat())).status_code == 200


async def test_revoking_the_grant_ends_every_licence(client):
    w = await world()
    g = await grant(client, w)
    await give(client, w, w["s"][0])
    await add(client, w, w["c7a"], w["s"][1])
    await class_on(client, w, w["c7a"])
    await client.post(f"/api/admin/content/grants/{g['id']}/revoke", headers=await h(client, OWNER))
    async with AsyncSessionLocal() as s:
        reasons = (await s.execute(select(ContentLicence.ended_reason))).scalars().all()
    assert sorted(reasons) == ["grant_revoked", "grant_revoked"]
    assert (await view(client, w)).status_code == 404  # no active grant any more
    await add(client, w, w["c7b"], w["s"][2])  # class changes after the revoke do nothing
    await remove(client, w, w["c7a"], w["s"][1])


# --- who may do what ---------------------------------------------------------------------------------------------------

async def test_who_may_see_licences(client):
    w = await world()
    await grant(client, w)
    url = f"{base(w)}/content/{w['course'].id}/licences"
    assert (await client.get(url, headers=await h(client, OWNER))).json()["error_code"] == "owner_numbers_only"
    for who in ("t0.a@example.test", "coord.a@example.test", "s0.a@example.test"):
        assert (await client.get(url, headers=await h(client, who))).status_code == 403, who
    assert (await client.get(url, headers=await h(client, "admin.b@example.test"))).status_code == 404  # another school: not even its existence
    r = await client.get(f"/api/schools/{w['b'].id}/content/{w['course'].id}/licences", headers=await h(client, "admin.b@example.test"))
    assert r.status_code == 404  # B has no grant
    assert (await client.post(f"/api/schools/{w['b'].id}/licences/{uuid.uuid4()}/end",
                              headers=await h(client, "admin.b@example.test"))).status_code == 404


async def test_a_teacher_sees_and_previews_only_with_a_teacher_licence(client):
    w = await world()
    await grant(client, w)
    teacher = "t0.a@example.test"
    ours = f"{base(w)}/content"
    assert (await client.get(ours, headers=await h(client, teacher))).json() == []
    assert (await client.post(f"{ours}/{w['course'].id}/preview", headers=await h(client, teacher))).status_code == 404
    assert len((await client.get(ours, headers=await h(client))).json()) == 1  # the admin always sees it, no seat used
    await give(client, w, w["t"][0], "teacher")
    rows = (await client.get(ours, headers=await h(client, teacher))).json()
    assert [r["teachers_used"] for r in rows] == [1]


async def test_students_imported_into_a_licensed_class_get_licences_then_wait(client):
    from .test_import import csv_bytes
    w = await world(student_seats=1, n_students=0)
    await grant(client, w)
    await class_on(client, w, w["c7a"])
    data = csv_bytes("student,Iris,One,,,7A,,", "student,Ines,Two,,,7A,,", "student,Ivo,Three,,,7B,,")
    r = await client.post(f"{base(w)}/import/confirm?lang=en", headers=await h(client), files={"file": ("people.csv", data)})
    assert r.status_code == 200, r.text
    v = (await view(client, w)).json()
    assert sorted(states(v).values()) == ["live", "waiting"] and "Ivo Three" not in states(v)  # 7B is not licensed


async def test_the_class_page_says_what_the_class_is_licensed_for_and_who_waits(client):
    w = await world(student_seats=2)
    await grant(client, w)
    await add(client, w, w["c7a"], w["s"][0], w["s"][1], w["s"][2])
    page = f"{base(w)}/classes/{w['c7a']}"
    assert (await client.get(page, headers=await h(client))).json()["licensed_for"] == []
    await class_on(client, w, w["c7a"])
    r = await client.post(f"{page}/students", headers=await h(client), json={"student_ids": [str(w["s"][3].id)]})
    assert r.json()["licensed_for"] == [{"course_id": str(w["course"].id), "title": w["course"].title, "waiting": 2}]
    # a student of the class sees the class, never the licence line (nor the other students)
    r = await client.get(page, headers=bearer(await token_for(client, "s0.a@example.test")))
    assert r.status_code == 200 and r.json()["licensed_for"] is None
    # another class is not licensed
    assert (await client.get(f"{base(w)}/classes/{w['c7b']}", headers=await h(client))).json()["licensed_for"] == []
