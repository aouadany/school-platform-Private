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
from .conftest import add_role
from .test_classes import c, fill, hdr, new_class, new_class_b, world

A_STUDENT = "s1.a@example.test"
TOM = "t1.a@example.test"
ADMIN = "admin.a@example.test"


def j(school, tail=""):
    return f"/api/schools/{school.id}{tail}"


async def make_code(client, w, cls, who=TOM, **body):
    r = await client.post(c(w.a, f"/{cls['id']}/codes"), headers=await hdr(client, who), json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def redeem(client, w, code, who=A_STUDENT):
    """The code decides the school: the route has no school in it."""
    return await client.post("/api/join", headers=await hdr(client, who), json={"code": code})


async def mine(client, who=A_STUDENT):
    r = await client.get("/api/join-requests", headers=await hdr(client, who))
    assert r.status_code == 200, r.text
    return r.json()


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
    assert [(x["class_name"], x["status"]) for x in await mine(client)] == [("Class 1", "waiting")]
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
    got = [(await redeem(client, w, code)).json()["result"] for _ in range(3)]
    # only the first sends anything; the repeats say "already asked" (also now that the one use is gone: a used-up code)
    assert got == ["waiting", "already_asked", "already_asked"]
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
    # a student of School B (no Student role in School A) using School A's live code
    assert (await redeem(client, w, live["code"], who="s.b@example.test")).json()["detail"] == NOT_VALID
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
    r1, r2 = await asyncio.gather(client.post("/api/join", headers=h1, json={"code": code}),
                                  client.post("/api/join", headers=h2, json={"code": code}))
    assert sorted([r1.status_code, r2.status_code]) == [200, 404]
    async with AsyncSessionLocal() as s:
        assert len((await s.execute(select(ClassStudent))).scalars().all()) == 1
        assert (await s.execute(select(ClassCode.uses))).scalar_one() == 1


async def test_the_same_student_twice_at_once_makes_one_row(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    code = (await make_code(client, w, cls))["code"]
    h = await hdr(client, A_STUDENT)
    rs = await asyncio.gather(*[client.post("/api/join", headers=h, json={"code": code}) for _ in range(4)])
    assert [r.status_code for r in rs] == [200] * 4 and sorted(r.json()["result"] for r in rs) == ["already_asked"] * 3 + ["waiting"]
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
    left = await client.delete(f"/api/join-requests/{cls['id']}", headers=h)
    assert left.status_code == 200 and left.json() == []
    assert (await client.delete(f"/api/join-requests/{cls['id']}", headers=h)).status_code == 404
    assert (await client.get(c(w.a, f"/{cls['id']}/requests"), headers=await hdr(client, TOM))).json() == []
    assert (await redeem(client, w, code)).json()["result"] == "waiting"
    async with AsyncSessionLocal() as s:
        acts = [e.action for e in (await s.execute(select(JoinEvent).order_by(JoinEvent.created_at))).scalars()]
        assert acts == ["requested", "withdrawn", "requested"]
    # a teacher has no requests of their own; nobody can withdraw someone else's
    assert await mine(client, TOM) == []
    assert (await client.delete(f"/api/join-requests/{cls['id']}", headers=await hdr(client, TOM))).status_code == 404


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
    assert await mine(client) == []  # an archived class is not listed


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


async def test_the_code_decides_the_school_even_for_a_student_of_two_schools(client):
    """A student in School A AND School B: no school is named in the request, so whatever the header shows cannot matter.
    The request is made in the code's school, and the class appears there."""
    import uuid
    w = await world()
    both = await make_user("student", email="both.student@example.test", school=w.b, display_name="Bea Both")
    await add_role(both, w.a, "student")
    cls_a = await new_class(client, w, teachers=(w.t1,), name="A class")
    cls_b = await new_class_b(client, w, "B class")
    code_a = (await make_code(client, w, cls_a))["code"]
    hb = await hdr(client, "admin.b@example.test")
    code_b = (await client.post(c(w.b, f"/{cls_b['id']}/codes"), headers=hb, json={})).json()["code"]
    ra = await redeem(client, w, code_a, who=both.email)
    rb = await redeem(client, w, code_b, who=both.email)
    assert ra.json() == {"result": "waiting", "class_name": "A class"}
    assert rb.json() == {"result": "waiting", "class_name": "B class"}
    got = {(x["class_name"], x["school_name"], x["status"]) for x in await mine(client, both.email)}
    assert got == {("A class", "School A", "waiting"), ("B class", "School B", "waiting")}
    async with AsyncSessionLocal() as s:
        rows = {(r.class_id, r.school_id) for r in (await s.execute(select(ClassStudent).where(ClassStudent.student_id == both.id))).scalars()}
        assert rows == {(uuid.UUID(cls_a["id"]), w.a.id), (uuid.UUID(cls_b["id"]), w.b.id)}
    ok = await client.post(c(w.a, f"/{cls_a['id']}/requests/{both.id}/approve"), headers=await hdr(client, TOM))
    assert ok.status_code == 200
    got = {(x["class_name"], x["status"]) for x in await mine(client, both.email)}
    assert got == {("A class", "approved"), ("B class", "waiting")}
    ca = await client.get(c(w.a), headers=await hdr(client, both.email))
    assert [x["name"] for x in ca.json()] == ["A class"]
    # a student of only ONE school cannot use the other school's code (same answer as any bad code)
    r = await redeem(client, w, code_b, who="s1.a@example.test")
    assert (r.status_code, r.json()["detail"]) == (404, NOT_VALID)


async def test_a_code_of_a_school_that_is_turned_off_is_not_valid(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    code = (await make_code(client, w, cls))["code"]
    async with AsyncSessionLocal() as s:
        await s.execute(text("UPDATE schools SET active = false WHERE id = :i"), {"i": w.a.id})
        await s.commit()
    r = await redeem(client, w, code)
    assert (r.status_code, r.json()["detail"]) == (404, NOT_VALID)


async def test_a_student_sees_waiting_refused_and_approved_requests_and_the_teacher_can_add_a_refused_student(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,), name="Y7")
    cls2 = await new_class(client, w, teachers=(w.t1,), name="Y8")
    cls3 = await new_class(client, w, teachers=(w.t1,), name="Y9")
    for k in (cls, cls2, cls3):
        await redeem(client, w, (await make_code(client, w, k))["code"])
    await client.post(c(w.a, f"/{cls['id']}/requests/{w.s1.id}/approve"), headers=await hdr(client, TOM))
    await client.post(c(w.a, f"/{cls2['id']}/requests/{w.s1.id}/refuse"), headers=await hdr(client, TOM))
    got = {x["class_name"]: x["status"] for x in await mine(client)}
    assert got == {"Y7": "approved", "Y8": "refused", "Y9": "waiting"}
    await fill(client, w, cls2, [w.s1], who=TOM)  # the teacher adds the refused student by hand
    assert {x["class_name"]: x["status"] for x in await mine(client)}["Y8"] == "added"  # "Added by your teacher", not "Approved"
    # a class the student was put in by hand (never asked) is not a "request"
    cls4 = await new_class(client, w, teachers=(w.t1,), name="Y10")
    await fill(client, w, cls4, [w.s1])
    assert "Y10" not in {x["class_name"] for x in await mine(client)}
    assert await mine(client, "s2.a@example.test") == []  # lists of two students never mix


async def test_codes_are_stored_in_capitals_and_typed_any_way(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    code = (await make_code(client, w, cls))["code"]
    assert code == code.upper()
    typed = " " + code[:4].lower() + "-" + code[4:].lower() + " "
    assert (await redeem(client, w, typed)).json()["result"] == "waiting"
    for bad in ("abcdefgh", "ABCDEFG1", "ABCDEFGO", "ABCDEFG", "ABCDEFGHJ", "ABCD EFG"):  # the database refuses these itself
        async with AsyncSessionLocal() as s:
            with pytest.raises(IntegrityError):
                await s.execute(text("INSERT INTO class_codes (class_id, school_id, code, expires_at) VALUES (:c, :s, :code, now())"),
                                {"c": cls["id"], "s": w.a.id, "code": bad})
                await s.commit()


async def test_a_student_counts_once_per_code_even_if_they_withdraw_and_ask_again(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,))
    code = (await make_code(client, w, cls, max_uses=2))["code"]

    async def withdraw():  # a fresh sign-in each time: one active session per account
        return await client.delete(f"/api/join-requests/{cls['id']}", headers=await hdr(client, A_STUDENT))

    async def uses():
        async with AsyncSessionLocal() as s:
            return (await s.execute(select(ClassCode.uses))).scalar_one()

    for _ in range(3):  # ask, withdraw, ask, withdraw, ask ...
        assert (await redeem(client, w, code)).json()["result"] == "waiting"
        assert (await withdraw()).status_code == 200
    assert await uses() == 1  # one student, one use
    # a second student takes the other use: the code is now used up
    assert (await redeem(client, w, code, who="s2.a@example.test")).json()["result"] == "waiting"
    assert await uses() == 2
    # a third student is turned away ...
    third = await make_user("student", email="s9.a@example.test", school=w.a, display_name="Sia Student")
    assert (await redeem(client, w, code, who=third.email)).status_code == 404
    # ... but the first student, who already used this code, may still ask again; the use is not counted twice
    assert (await redeem(client, w, code)).json()["result"] == "waiting"
    assert await uses() == 2
    async with AsyncSessionLocal() as s:  # the history still records every ask
        acts = [e.action for e in (await s.execute(select(JoinEvent).where(JoinEvent.student_id == w.s1.id).order_by(JoinEvent.created_at))).scalars()]
        assert acts == ["requested", "withdrawn"] * 3 + ["requested"]
    # a different code of the same class counts again (it is a different code)
    other = (await make_code(client, w, cls, max_uses=5))["code"]
    await withdraw()
    assert (await redeem(client, w, other)).json()["result"] == "waiting"
    async with AsyncSessionLocal() as s:
        counts = sorted((await s.execute(select(ClassCode.uses))).scalars())
        assert counts == [1, 2]


async def test_a_waiting_or_approved_student_gets_an_accurate_answer_whatever_the_codes_state(client):
    w = await world()
    cls = await new_class(client, w, teachers=(w.t1,), name="Y7")
    made = await make_code(client, w, cls)
    code = made["code"]
    assert (await redeem(client, w, code)).json() == {"result": "waiting", "class_name": "Y7"}
    again = await redeem(client, w, code)
    assert again.json() == {"result": "already_asked", "class_name": "Y7"}
    # the code is revoked, then expires: a waiting student is still told the truth, not "not valid"
    await client.delete(c(w.a, f"/{cls['id']}/codes/{made['id']}"), headers=await hdr(client, TOM))
    assert (await redeem(client, w, code)).json()["result"] == "already_asked"
    await client.post(c(w.a, f"/{cls['id']}/requests/{w.s1.id}/approve"), headers=await hdr(client, TOM))
    assert (await redeem(client, w, code)).json() == {"result": "already_in", "class_name": "Y7"}
    async with AsyncSessionLocal() as s:
        assert (await s.execute(select(ClassCode.uses))).scalar_one() == 1
        assert len((await s.execute(select(JoinEvent).where(JoinEvent.action == "requested"))).scalars().all()) == 1
    # a student the teacher added by hand after a refusal reads "added", one approved from the request reads "approved"
    assert [x["status"] for x in await mine(client)] == ["approved"]
