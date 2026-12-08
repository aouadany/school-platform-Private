"""Group 4b: join codes, requests and approval. The rules are in app/join_codes.py and docs/GROUP-4-PLAN.md section 7."""
import asyncio
import logging

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app import auth_throttle
from app.db import AsyncSessionLocal
from app.join_codes import ALPHABET, NOT_VALID
from app.models import ClassCode, ClassStudent, JoinEvent

from .conftest import login, make_school, make_user
from .test_classes import c, fill, hdr, new_class, world

A_STUDENT = "s1.a@example.test"
TOM = "t1.a@example.test"
ADMIN = "admin.a@example.test"


def j(school, tail=""):
    return f"/api/schools/{school.id}{tail}"


async def make_code(client, w, cls, who=TOM, **body):
    r = await client.post(c(w.a, f"/{cls['id']}/codes"), headers=await hdr(client, who), json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def redeem(client, w, code, who=A_STUDENT, school=None):
    return await client.post(j(school or w.a, "/join"), headers=await hdr(client, who), json={"code": code})


async def roster_names(client, w, cls, who=ADMIN):
    r = await client.get(c(w.a, f"/{cls['id']}"), headers=await hdr(client, who))
    return sorted(s["display_name"] for s in r.json()["students"])


async def test_a_teacher_makes_lists_and_revokes_codes_and_nobody_else_may(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    code = await make_code(client, w, cls, expires_in_days=3, max_uses=5)
    assert len(code["code"]) == 8 and set(code["code"]) <= set(ALPHABET) and code["state"] == "active" and code["max_uses"] == 5
    assert "0" not in ALPHABET and "O" not in ALPHABET and "1" not in ALPHABET and "I" not in ALPHABET and "L" not in ALPHABET
    url = c(w.a, f"/{cls['id']}/codes")
    listed = (await client.get(url, headers=await hdr(client, TOM))).json()
    assert [x["code"] for x in listed] == [code["code"]]
    assert (await client.get(url, headers=await hdr(client, ADMIN))).status_code == 200
    # a coordinator is read-only; another teacher and a student cannot see the class's codes at all; another school's admin neither
    assert (await client.get(url, headers=await hdr(client, "coord.a@example.test"))).status_code == 403
    assert (await client.post(url, headers=await hdr(client, "coord.a@example.test"), json={})).status_code == 403
    assert (await client.get(url, headers=await hdr(client, "t2.a@example.test"))).status_code == 404
    assert (await client.post(url, headers=await hdr(client, "t2.a@example.test"), json={})).status_code == 404
    assert (await client.get(url, headers=await hdr(client, A_STUDENT))).status_code == 404
    assert (await client.get(url, headers=await hdr(client, "admin.b@example.test"))).status_code == 404
    for bad in ({"expires_in_days": 0}, {"expires_in_days": 91}, {"max_uses": 0}, {"max_uses": 1001}):
        assert (await client.post(url, headers=await hdr(client, TOM), json=bad)).status_code == 422
    other = await make_code(client, w, cls)
    assert other["code"] != code["code"]
    gone = await client.delete(f"{url}/{code['id']}", headers=await hdr(client, TOM))
    assert gone.status_code == 200 and gone.json()["state"] == "revoked"
    assert (await client.delete(f"{url}/{code['id']}", headers=await hdr(client, "t2.a@example.test"))).status_code == 404


async def test_redeeming_makes_a_pending_place_that_a_teacher_approves(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    code = (await make_code(client, w, cls))["code"]
    r = await redeem(client, w, code.lower())  # capitals do not matter
    assert r.status_code == 200 and r.json() == {"result": "waiting", "class_name": "Class 1"}
    assert await roster_names(client, w, cls) == []  # a pending student is not in the class anywhere
    assert (await client.get(c(w.a), headers=await hdr(client, A_STUDENT))).json() == []
    assert (await client.get(c(w.a, f"/{cls['id']}"), headers=await hdr(client, A_STUDENT))).status_code == 404
    mine = await client.get(j(w.a, "/join-requests"), headers=await hdr(client, A_STUDENT))
    assert [x["class_name"] for x in mine.json()] == ["Class 1"]
    reqs = await client.get(c(w.a, f"/{cls['id']}/requests"), headers=await hdr(client, TOM))
    assert [x["display_name"] for x in reqs.json()] == ["Sam Student"]
    assert [x["pending_count"] for x in (await client.get(c(w.a), headers=await hdr(client, TOM))).json()] == [1]
    assert [x["pending_count"] for x in (await client.get(c(w.a), headers=await hdr(client, "coord.a@example.test"))).json()] == [0]
    ok = await client.post(c(w.a, f"/{cls['id']}/requests/{w.s1.id}/approve"), headers=await hdr(client, TOM))
    assert ok.status_code == 200
    assert await roster_names(client, w, cls) == ["Sam Student"]
    assert [x["name"] for x in (await client.get(c(w.a), headers=await hdr(client, A_STUDENT))).json()] == ["Class 1"]
    # deciding twice, or on someone who never asked, is a 404
    assert (await client.post(c(w.a, f"/{cls['id']}/requests/{w.s1.id}/approve"), headers=await hdr(client, TOM))).status_code == 404
    assert (await client.post(c(w.a, f"/{cls['id']}/requests/{w.s2.id}/refuse"), headers=await hdr(client, TOM))).status_code == 404
    async with AsyncSessionLocal() as s:
        acts = [e.action for e in (await s.execute(select(JoinEvent).order_by(JoinEvent.created_at))).scalars()]
        assert acts == ["requested", "approved"]


async def test_repeating_a_code_makes_no_second_row_and_an_active_student_is_told_so(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    code = (await make_code(client, w, cls, max_uses=1))["code"]
    for _ in range(3):
        assert (await redeem(client, w, code)).json()["result"] == "waiting"  # the code is not used up by repeats
    async with AsyncSessionLocal() as s:
        assert len((await s.execute(select(ClassStudent).where(ClassStudent.student_id == w.s1.id))).scalars().all()) == 1
        assert (await s.execute(select(ClassCode.uses))).scalar_one() == 1
        assert len((await s.execute(select(JoinEvent))).scalars().all()) == 1
    await client.post(c(w.a, f"/{cls['id']}/requests/{w.s1.id}/approve"), headers=await hdr(client, TOM))
    again = await redeem(client, w, code)
    assert again.status_code == 200 and again.json()["result"] == "already_in"


async def test_a_refusal_stands_but_the_teacher_can_still_add_the_student_by_hand(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    code = (await make_code(client, w, cls))["code"]
    await redeem(client, w, code)
    assert (await client.post(c(w.a, f"/{cls['id']}/requests/{w.s1.id}/refuse"), headers=await hdr(client, TOM))).status_code == 200
    assert await roster_names(client, w, cls) == []
    r = await redeem(client, w, code)
    assert r.status_code == 404 and r.json()["detail"] == NOT_VALID
    await fill(client, w, cls, [w.s1])
    assert await roster_names(client, w, cls) == ["Sam Student"]


async def test_every_bad_code_gets_the_same_answer(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    other_school = await new_class(client, w, name="Other", teachers=())
    expired = await make_code(client, w, cls)
    revoked = await make_code(client, w, cls)
    used_up = await make_code(client, w, cls, max_uses=1)
    archived = await make_code(client, w, other_school, who=ADMIN)
    live = await make_code(client, w, cls)
    async with AsyncSessionLocal() as s:
        await s.execute(text("UPDATE class_codes SET expires_at = now() - interval '1 minute' WHERE id = :i"), {"i": expired["id"]})
        await s.commit()
    await client.delete(c(w.a, f"/{cls['id']}/codes/{revoked['id']}"), headers=await hdr(client, TOM))
    assert (await redeem(client, w, used_up["code"], who="s2.a@example.test")).status_code == 200  # takes the only use
    await client.patch(c(w.a, f"/{other_school['id']}"), headers=await hdr(client, ADMIN), json={"archived": True})
    answers = []
    for code in (expired["code"], revoked["code"], used_up["code"], archived["code"], "ZZZZZZZZ", "short", "", "  ", live["code"] + "X"):
        r = await redeem(client, w, code)
        answers.append((r.status_code, r.json()["detail"]))
    assert set(answers) == {(404, NOT_VALID)}, answers
    # a student of School B using School A's live code, on either school's door
    b_student = "s.b@example.test"
    assert (await redeem(client, w, live["code"], who=b_student, school=w.b)).json()["detail"] == NOT_VALID
    assert (await redeem(client, w, live["code"], who=b_student, school=w.a)).status_code == 404  # School A does not exist for them
    # an expired code made valid again would work: proves the state, not the code, decided
    assert (await redeem(client, w, live["code"])).json()["result"] == "waiting"


async def test_only_students_of_the_school_can_redeem_and_the_answer_does_not_say_why(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    code = (await make_code(client, w, cls))["code"]
    for who in (TOM, "coord.a@example.test", ADMIN, "owner@example.test"):
        r = await redeem(client, w, code, who=who)
        assert (r.status_code, r.json()["detail"]) == (404, NOT_VALID), who
    parent = await make_user("parent", email="par.a@example.test", school=w.a)
    r = await redeem(client, w, code, who=parent.email)
    assert (r.status_code, r.json()["detail"]) == (404, NOT_VALID)
    async with AsyncSessionLocal() as s:
        assert (await s.execute(select(ClassStudent))).first() is None
        assert (await s.execute(select(ClassCode.uses))).scalar_one() == 0


async def test_two_students_racing_for_the_last_use_only_one_wins(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    code = (await make_code(client, w, cls, max_uses=1))["code"]
    h1, h2 = await hdr(client, "s1.a@example.test"), await hdr(client, "s2.a@example.test")
    r1, r2 = await asyncio.gather(client.post(j(w.a, "/join"), headers=h1, json={"code": code}),
                                  client.post(j(w.a, "/join"), headers=h2, json={"code": code}))
    assert sorted([r1.status_code, r2.status_code]) == [200, 404]
    async with AsyncSessionLocal() as s:
        assert len((await s.execute(select(ClassStudent))).scalars().all()) == 1
        assert (await s.execute(select(ClassCode.uses))).scalar_one() == 1


async def test_the_same_student_twice_at_once_makes_one_row(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    code = (await make_code(client, w, cls))["code"]
    h = await hdr(client, A_STUDENT)
    rs = await asyncio.gather(*[client.post(j(w.a, "/join"), headers=h, json={"code": code}) for _ in range(4)])
    assert [r.status_code for r in rs] == [200] * 4 and {r.json()["result"] for r in rs} == {"waiting"}
    async with AsyncSessionLocal() as s:
        assert len((await s.execute(select(ClassStudent))).scalars().all()) == 1
        assert (await s.execute(select(ClassCode.uses))).scalar_one() == 1


async def test_failed_codes_are_throttled_per_account_in_their_own_bucket(client, monkeypatch):
    monkeypatch.setattr(auth_throttle, "ACCOUNT_LIMIT", 3)
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    good = (await make_code(client, w, cls))["code"]
    for _ in range(3):
        assert (await redeem(client, w, "ZZZZZZZZ")).status_code == 404
    blocked = await redeem(client, w, "ZZZZZZZZ")
    assert blocked.status_code == 429 and "Retry-After" in blocked.headers
    assert (await redeem(client, w, good)).status_code == 429  # even the right code waits
    assert (await redeem(client, w, "ZZZZZZZZ", who="s2.a@example.test")).status_code == 404  # another student is not affected
    # the password door has its own buckets: signing in still works
    assert (await login(client, A_STUDENT)).status_code == 200


async def test_a_good_code_gives_its_slot_back(client, monkeypatch):
    monkeypatch.setattr(auth_throttle, "ACCOUNT_LIMIT", 2)
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    good = (await make_code(client, w, cls))["code"]
    for _ in range(5):
        assert (await redeem(client, w, good)).status_code == 200


async def test_the_code_is_never_logged(client, caplog, capsys):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    code = (await make_code(client, w, cls))["code"]
    with caplog.at_level(logging.DEBUG):
        await redeem(client, w, code)
        await redeem(client, w, "QQQQQQQQ")
    out = capsys.readouterr()
    assert code not in caplog.text and code not in out.out and code not in out.err and "QQQQQQQQ" not in caplog.text
    async with AsyncSessionLocal() as s:  # and the audit trail has the code's id, not its text
        for e in (await s.execute(select(JoinEvent))).scalars():
            assert code not in str(e.__dict__)


async def test_a_student_withdraws_and_may_ask_again(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    code = (await make_code(client, w, cls))["code"]
    await redeem(client, w, code)
    h = await hdr(client, A_STUDENT)
    left = await client.delete(j(w.a, f"/join-requests/{cls['id']}"), headers=h)
    assert left.status_code == 200 and left.json() == []
    assert (await client.delete(j(w.a, f"/join-requests/{cls['id']}"), headers=h)).status_code == 404
    assert (await client.get(c(w.a, f"/{cls['id']}/requests"), headers=await hdr(client, TOM))).json() == []
    assert (await redeem(client, w, code)).json()["result"] == "waiting"
    async with AsyncSessionLocal() as s:
        acts = [e.action for e in (await s.execute(select(JoinEvent).order_by(JoinEvent.created_at))).scalars()]
        assert acts == ["requested", "withdrawn", "requested"]
    # only students use these two routes
    assert (await client.get(j(w.a, "/join-requests"), headers=await hdr(client, TOM))).status_code == 403


async def test_who_may_decide_and_what_an_archived_class_allows(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    code = (await make_code(client, w, cls))["code"]
    await redeem(client, w, code)
    ask = c(w.a, f"/{cls['id']}/requests/{w.s1.id}")
    assert (await client.post(ask + "/approve", headers=await hdr(client, "coord.a@example.test"))).status_code == 403
    assert (await client.post(ask + "/approve", headers=await hdr(client, "t2.a@example.test"))).status_code == 404
    assert (await client.post(ask + "/approve", headers=await hdr(client, "s2.a@example.test"))).status_code == 404
    assert (await client.post(ask + "/approve", headers=await hdr(client, "admin.b@example.test"))).status_code == 404
    assert (await client.get(c(w.a, f"/{cls['id']}/requests"), headers=await hdr(client, "t2.a@example.test"))).status_code == 404
    await client.patch(c(w.a, f"/{cls['id']}"), headers=await hdr(client, ADMIN), json={"archived": True})
    assert (await client.post(ask + "/approve", headers=await hdr(client, ADMIN))).status_code == 409
    assert (await client.post(c(w.a, f"/{cls['id']}/codes"), headers=await hdr(client, ADMIN), json={})).status_code == 409
    assert (await client.post(ask + "/refuse", headers=await hdr(client, ADMIN))).status_code == 200  # a refusal is still fine
    assert (await client.get(j(w.a, "/join-requests"), headers=await hdr(client, A_STUDENT))).json() == []


async def test_removing_the_student_role_removes_the_waiting_request_and_the_database_keeps_codes_in_their_school(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    code = (await make_code(client, w, cls))["code"]
    await redeem(client, w, code)
    async with AsyncSessionLocal() as s:
        await s.execute(text("DELETE FROM memberships WHERE user_id = :u AND role = 'student'"), {"u": w.s1.id})
        await s.commit()
        assert (await s.execute(select(ClassStudent))).first() is None
    async with AsyncSessionLocal() as s:  # a code whose school is not its class's school cannot exist
        with pytest.raises(IntegrityError):
            await s.execute(text("INSERT INTO class_codes (class_id, school_id, code, expires_at) VALUES (:c, :s, 'ABCDEFGH', now())"),
                            {"c": cls["id"], "s": w.b.id})
            await s.commit()
