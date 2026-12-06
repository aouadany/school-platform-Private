"""The limits of a school (group 3): what a school admin and a coordinator may do, and the proof that neither can reach
another school's people. Plan: docs/GROUP-3-PLAN.md section 4."""
from sqlalchemy import select

from app.db import AsyncSessionLocal
from app.models import MembershipEvent, ParentLink, PasswordEvent

from .conftest import add_role, bearer, login, make_school, make_user, token_for


class World:
    """Two schools, each with staff and people. Emails are invented."""


async def world(client) -> World:
    w = World()
    w.a, w.b = await make_school("School A"), await make_school("School B")
    for sch, tag in ((w.a, "a"), (w.b, "b")):
        for role in ("school_admin", "coordinator", "teacher", "student"):
            setattr(w, f"{role}_{tag}", await make_user(role, email=f"{role}.{tag}@example.test", school=sch,
                                                        display_name=f"{role} {tag}".title()))
    w.owner = await make_user("owner", email="owner@example.test")
    return w


async def hdr(client, email):
    return bearer(await token_for(client, email))


def u(school, tail=""):
    return f"/api/schools/{school.id}/users{tail}"


async def test_a_school_admin_sees_only_their_own_schools_people(client):
    w = await world(client)
    h = await hdr(client, "school_admin.a@example.test")
    names = sorted(p["display_name"] for p in (await client.get(u(w.a), headers=h)).json())
    assert names == ["Coordinator A", "School_Admin A", "Student A", "Teacher A"]
    assert all(" B" not in n for n in names)
    assert [p["display_name"] for p in (await client.get(u(w.a) + "?q=student", headers=h)).json()] == ["Student A"]


async def test_a_school_admin_cannot_reach_another_school_at_all(client):
    """Every school-scoped route, school B's id, school A's admin: 404 (the school does not exist for them)."""
    w = await world(client)
    h = await hdr(client, "school_admin.a@example.test")
    b, victim = w.b, w.student_b
    calls = [("GET", u(b), None), ("POST", u(b), {"email": "n@example.test", "first_name": "N", "role": "teacher"}),
             ("PATCH", u(b, f"/{victim.id}"), {"active": False}),
             ("POST", u(b, f"/{victim.id}/reset-password"), {}),
             ("GET", u(b, f"/{victim.id}/password-history"), None),
             ("GET", u(b, f"/{victim.id}/roles"), None),
             ("POST", u(b, f"/{victim.id}/roles"), {"role": "teacher"}),
             ("GET", f"/api/schools/{b.id}", None), ("PATCH", f"/api/schools/{b.id}/settings", {"name": "Hacked"}),
             ("PUT", f"/api/schools/{b.id}/assets/logo", None), ("GET", f"/api/schools/{b.id}/assets/logo", None),
             ("POST", f"/api/schools/{b.id}/parent-links", {"parent_id": str(victim.id), "child_id": str(victim.id)}),
             ("GET", f"/api/schools/{b.id}/parent-links?parent_id={victim.id}", None)]
    for method, url, body in calls:
        r = await client.request(method, url, headers=h, json=body)
        assert r.status_code == 404, (method, url, r.status_code)


async def test_a_school_admin_cannot_touch_another_schools_person_through_their_own_school(client):
    """Use school A's door with a person of school B: 404, and nothing changes."""
    w = await world(client)
    h = await hdr(client, "school_admin.a@example.test")
    v = w.student_b
    for method, tail, body in (("PATCH", "", {"active": False}), ("POST", "/reset-password", {}),
                               ("GET", "/password-history", None), ("GET", "/roles", None),
                               ("POST", "/roles", {"role": "teacher"})):
        r = await client.request(method, u(w.a, f"/{v.id}{tail}"), headers=h, json=body)
        assert r.status_code == 404, (method, tail, r.status_code)
    assert (await login(client, "student.b@example.test")).status_code == 200  # still active, password unchanged
    async with AsyncSessionLocal() as s:
        assert (await s.execute(select(PasswordEvent).where(PasswordEvent.user_id == v.id))).first() is None


async def test_the_owner_acts_in_every_school(client):
    w = await world(client)
    h = await hdr(client, "owner@example.test")
    assert len((await client.get(u(w.b), headers=h)).json()) == 4
    r = await client.post(u(w.b, f"/{w.student_b.id}/reset-password"), headers=h, json={})
    assert r.status_code == 200


async def test_only_staff_may_use_the_people_screens(client):
    w = await world(client)
    for who in ("teacher.a", "student.a"):
        h = await hdr(client, f"{who}@example.test")
        assert (await client.get(u(w.a), headers=h)).status_code == 403
        assert (await client.post(u(w.a), headers=h, json={"first_name": "N", "role": "student"})).status_code == 403
    assert (await client.get(u(w.a))).status_code == 401
    # Someone with no school at all: 404 on any school.
    await make_user("none", email="nobody@example.test")
    assert (await client.get(u(w.a), headers=await hdr(client, "nobody@example.test"))).status_code == 404


async def test_a_school_admin_creates_any_role_and_appoints_another_admin(client):
    w = await world(client)
    h = await hdr(client, "school_admin.a@example.test")
    made = {}
    for role in ("school_admin", "coordinator", "teacher", "student", "parent"):
        r = await client.post(u(w.a), headers=h, json={"email": f"new.{role}@example.test", "first_name": role, "role": role})
        assert r.status_code == 201, (role, r.text)
        made[role] = r.json()
        assert len(r.json()["temporary_password"]) >= 10
    assert made["school_admin"]["school_roles"] == ["school_admin"] and made["school_admin"]["role"] == "user"
    assert made["parent"]["school_roles"] == [] and made["parent"]["is_parent"] is False
    # The new parent is already visible to this school (they were made here), before any child is linked.
    assert "parent" in [p["display_name"] for p in (await client.get(u(w.a) + "?q=parent", headers=h)).json()]
    # ... and invisible to the other school.
    hb = await hdr(client, "school_admin.b@example.test")
    assert (await client.get(u(w.a, f"/{made['parent']['id']}/roles"), headers=hb)).status_code == 404
    assert all(p["display_name"] != "parent" for p in (await client.get(u(w.b) + "?q=parent", headers=hb)).json())
    async with AsyncSessionLocal() as s:
        events = (await s.execute(select(MembershipEvent).where(MembershipEvent.school_id == w.a.id))).scalars().all()
    assert {e.role for e in events if str(e.user_id) == made["school_admin"]["id"]} == {"school_admin"}
    bad = await client.post(u(w.a), headers=h, json={"email": "o@example.test", "first_name": "X", "role": "owner"})
    assert bad.status_code == 422
    assert (await client.post(u(w.a), headers=h, json={"first_name": "T", "role": "teacher"})).status_code == 422


async def test_a_coordinator_creates_teachers_students_parents_but_not_admins_or_coordinators(client):
    w = await world(client)
    h = await hdr(client, "coordinator.a@example.test")
    for role in ("teacher", "student", "parent"):
        assert (await client.post(u(w.a), headers=h, json={"email": f"c.{role}@example.test", "first_name": role, "role": role})).status_code == 201
    for role in ("coordinator", "school_admin"):
        assert (await client.post(u(w.a), headers=h, json={"email": f"c.{role}@example.test", "first_name": role, "role": role})).status_code == 403


async def test_a_coordinator_resets_students_only_and_it_is_recorded(client):
    w = await world(client)
    h = await hdr(client, "coordinator.a@example.test")
    r = await client.post(u(w.a, f"/{w.student_a.id}/reset-password"), headers=h, json={})
    assert r.status_code == 200 and len(r.json()["temporary_password"]) >= 10
    async with AsyncSessionLocal() as s:
        events = (await s.execute(select(PasswordEvent).where(PasswordEvent.user_id == w.student_a.id))).scalars().all()
    assert [(e.kind, e.actor_id) for e in events] == [("admin_reset", w.coordinator_a.id)]
    for other in (w.teacher_a, w.coordinator_a, w.school_admin_a):  # never teachers, coordinators or admins (nor oneself)
        assert (await client.post(u(w.a, f"/{other.id}/reset-password"), headers=h, json={})).status_code == 403, other.display_name
        assert (await client.patch(u(w.a, f"/{other.id}"), headers=h, json={"active": False})).status_code == 403
    # A student who is also a teacher is not "only a student".
    both = await make_user("student", email="both@example.test", school=w.a, also=("teacher",))
    assert (await client.post(u(w.a, f"/{both.id}/reset-password"), headers=h, json={})).status_code == 403
    # Turning a student off is allowed.
    assert (await client.patch(u(w.a, f"/{w.student_a.id}"), headers=h, json={"active": False})).json()["active"] is False


async def test_a_school_admin_resets_their_schools_people_but_not_themselves_or_the_owner(client):
    w = await world(client)
    h = await hdr(client, "school_admin.a@example.test")
    for p in (w.teacher_a, w.coordinator_a, w.student_a):
        assert (await client.post(u(w.a, f"/{p.id}/reset-password"), headers=h, json={})).status_code == 200
    assert (await client.post(u(w.a, f"/{w.school_admin_a.id}/reset-password"), headers=h, json={})).status_code == 403


async def test_a_person_in_two_schools_is_only_resettable_by_the_owner(client):
    """An account is one thing across schools: school A's admin must not take over someone who also works for school B."""
    w = await world(client)
    await add_role(w.teacher_a, w.b, "teacher")
    ha = await hdr(client, "school_admin.a@example.test")
    assert (await client.post(u(w.a, f"/{w.teacher_a.id}/reset-password"), headers=ha, json={})).status_code == 403
    assert (await client.patch(u(w.a, f"/{w.teacher_a.id}"), headers=ha, json={"active": False})).status_code == 403
    ho = await hdr(client, "owner@example.test")
    assert (await client.post(u(w.a, f"/{w.teacher_a.id}/reset-password"), headers=ho, json={})).status_code == 200
    # Each school sees only its own role for that person.
    row_a = next(p for p in (await client.get(u(w.a), headers=ha)).json() if p["id"] == str(w.teacher_a.id))
    assert [m["school_name"] for m in row_a["memberships"]] == ["School A"]
    hb = await hdr(client, "school_admin.b@example.test")
    row_b = next(p for p in (await client.get(u(w.b), headers=hb)).json() if p["id"] == str(w.teacher_a.id))
    assert [m["school_name"] for m in row_b["memberships"]] == ["School B"]


async def test_edit_roles_add_remove_audit_and_admin_only(client):
    w = await world(client)
    h = await hdr(client, "school_admin.a@example.test")
    t = w.teacher_a
    r = await client.post(u(w.a, f"/{t.id}/roles"), headers=h, json={"role": "coordinator"})
    assert r.status_code == 201 and sorted(m["role"] for m in r.json()) == ["coordinator", "teacher"]
    assert (await client.post(u(w.a, f"/{t.id}/roles"), headers=h, json={"role": "coordinator"})).status_code == 409
    assert (await client.post(u(w.a, f"/{t.id}/roles"), headers=h, json={"role": "owner"})).status_code == 422
    mid = next(m["id"] for m in r.json() if m["role"] == "teacher")
    left = await client.delete(u(w.a, f"/{t.id}/roles/{mid}"), headers=h)
    assert [m["role"] for m in left.json()] == ["coordinator"]
    async with AsyncSessionLocal() as s:
        events = (await s.execute(select(MembershipEvent).where(MembershipEvent.user_id == t.id)
                                  .order_by(MembershipEvent.created_at))).scalars().all()
    assert [(e.action, e.role, e.actor_id) for e in events] == [
        ("added", "coordinator", w.school_admin_a.id), ("removed", "teacher", w.school_admin_a.id)]
    # A coordinator cannot edit roles, whoever it is.
    hc = await hdr(client, "coordinator.a@example.test")
    assert (await client.get(u(w.a, f"/{t.id}/roles"), headers=hc)).status_code == 403
    assert (await client.post(u(w.a, f"/{t.id}/roles"), headers=hc, json={"role": "school_admin"})).status_code == 403


async def test_the_last_school_admin_cannot_be_removed_or_turned_off(client):
    w = await world(client)
    ho = await hdr(client, "owner@example.test")  # even the owner: the school must keep an admin
    mid = (await client.get(u(w.a, f"/{w.school_admin_a.id}/roles"), headers=ho)).json()[0]["id"]
    r = await client.delete(u(w.a, f"/{w.school_admin_a.id}/roles/{mid}"), headers=ho)
    assert r.status_code == 409
    assert (await client.patch(u(w.a, f"/{w.school_admin_a.id}"), headers=ho, json={"active": False})).status_code == 409
    # Appoint a second admin; now the first can be removed, and then the second is the last.
    hadm = await hdr(client, "school_admin.a@example.test")
    await client.post(u(w.a, f"/{w.teacher_a.id}/roles"), headers=hadm, json={"role": "school_admin"})
    assert (await client.delete(u(w.a, f"/{w.school_admin_a.id}/roles/{mid}"), headers=ho)).status_code == 200
    second = next(m["id"] for m in (await client.get(u(w.a, f"/{w.teacher_a.id}/roles"), headers=ho)).json() if m["role"] == "school_admin")
    assert (await client.delete(u(w.a, f"/{w.teacher_a.id}/roles/{second}"), headers=ho)).status_code == 409
    # An inactive second admin does not count as "another admin".
    async with AsyncSessionLocal() as s:
        from app.models import User
        (await s.get(User, w.school_admin_a.id)).active = False
        await s.commit()
    assert (await client.patch(u(w.a, f"/{w.teacher_a.id}"), headers=ho, json={"active": False})).status_code == 409


async def test_parent_links_stay_inside_one_school(client):
    w = await world(client)
    ha = await hdr(client, "school_admin.a@example.test")
    parent_a = (await client.post(u(w.a), headers=ha, json={"email": "pa@example.test", "first_name": "Pa", "role": "parent"})).json()
    link = lambda child: {"parent_id": parent_a["id"], "child_id": str(child.id)}  # noqa: E731
    base = f"/api/schools/{w.a.id}/parent-links"
    assert (await client.post(base, headers=ha, json=link(w.student_a))).status_code == 201
    assert (await client.post(base, headers=ha, json=link(w.student_a))).status_code == 409
    assert (await client.post(base, headers=ha, json=link(w.teacher_a))).status_code == 422  # child must be a student
    assert (await client.post(base, headers=ha, json=link(w.student_b))).status_code == 404  # another school's student
    # A parent of school B cannot be linked through school A either.
    hb = await hdr(client, "school_admin.b@example.test")
    parent_b = (await client.post(u(w.b), headers=hb, json={"email": "pb@example.test", "first_name": "Pb", "role": "parent"})).json()
    assert (await client.post(base, headers=ha, json={"parent_id": parent_b["id"], "child_id": str(w.student_a.id)})).status_code == 404
    got = await client.get(f"{base}?parent_id={parent_a['id']}", headers=ha)
    assert [c["display_name"] for c in got.json()] == ["Student A"]
    # The coordinator may link and unlink too; a teacher may not.
    hc = await hdr(client, "coordinator.a@example.test")
    assert (await client.request("DELETE", base, headers=hc, json=link(w.student_a))).status_code == 200
    assert (await client.post(base, headers=hc, json=link(w.student_a))).status_code == 201
    ht = await hdr(client, "teacher.a@example.test")
    assert (await client.post(base, headers=ht, json=link(w.student_a))).status_code == 403
    async with AsyncSessionLocal() as s:
        assert len((await s.execute(select(ParentLink))).all()) == 1


async def test_a_school_that_is_turned_off_locks_out_its_staff_but_not_the_owner(client):
    w = await world(client)
    ho = await hdr(client, "owner@example.test")
    assert (await client.patch(f"/api/admin/schools/{w.a.id}", headers=ho, json={"active": False})).status_code == 200
    ha = await hdr(client, "school_admin.a@example.test")
    assert (await client.get(u(w.a), headers=ha)).status_code == 403
    assert (await client.get(u(w.a), headers=ho)).status_code == 200
    # People can still sign in, and their school list leaves the turned-off school out.
    me = (await client.get("/api/auth/me", headers=ha)).json()
    assert me["schools"] == []


async def test_me_lists_the_persons_schools_with_their_roles(client):
    w = await world(client)
    await add_role(w.teacher_a, w.b, "coordinator")
    me = (await client.get("/api/auth/me", headers=await hdr(client, "teacher.a@example.test"))).json()
    assert [(s["name"], s["my_roles"]) for s in me["schools"]] == [("School A", ["teacher"]), ("School B", ["coordinator"])]
    assert (await client.get("/api/auth/me", headers=await hdr(client, "owner@example.test"))).json()["schools"] == []


async def test_removing_a_two_school_person_from_one_school_cuts_access_at_once_and_keeps_the_rest(client):
    """School A's admin removes the person's A role through Edit roles: the account stays active, the B role is intact,
    and an access token issued BEFORE the removal gets 404 on school A's routes on its very next request (roles are read
    from the database on every request, never from the token)."""
    w = await world(client)
    await add_role(w.teacher_a, w.b, "coordinator")
    person = await hdr(client, "teacher.a@example.test")  # signed in before the removal
    assert (await client.get(u(w.a), headers=person)).status_code == 403  # a teacher: wrong role, but the school exists for them
    await add_role(w.teacher_a, w.a, "coordinator")
    assert (await client.get(u(w.a), headers=person)).status_code == 200  # now staff of A, with the same token
    ha = await hdr(client, "school_admin.a@example.test")
    roles = (await client.get(u(w.a, f"/{w.teacher_a.id}/roles"), headers=ha)).json()
    assert sorted(m["role"] for m in roles) == ["coordinator", "teacher"]
    for m in roles:
        assert (await client.delete(u(w.a, f"/{w.teacher_a.id}/roles/{m['id']}"), headers=ha)).status_code == 200
    # Same token, next request: school A no longer exists for them (404 on every A route), and the account is fine.
    for method, url in (("GET", u(w.a)), ("GET", f"/api/schools/{w.a.id}"), ("POST", u(w.a))):
        assert (await client.request(method, url, headers=person, json={})).status_code == 404, url
    me = await client.get("/api/auth/me", headers=person)
    assert me.status_code == 200 and me.json()["role"] == "user"
    assert [(s["name"], s["my_roles"]) for s in me.json()["schools"]] == [("School B", ["coordinator"])]
    assert (await client.get(u(w.b), headers=person)).status_code == 200  # B intact
    async with AsyncSessionLocal() as s:
        from app.models import User
        assert (await s.get(User, w.teacher_a.id)).active is True
    # Not created by school A and now in none of its rows, the person is invisible to A: A cannot find them or give the
    # role back (404). Re-adding an account that exists elsewhere is owner-only for now (invitation comes later).
    assert (await client.post(u(w.a, f"/{w.teacher_a.id}/roles"), headers=ha, json={"role": "teacher"})).status_code == 404
    ho = await hdr(client, "owner@example.test")
    r = await client.post(f"/api/admin/users/{w.teacher_a.id}/memberships", headers=ho, json={"school_id": str(w.a.id), "role": "teacher"})
    assert r.status_code == 201


async def test_lists_show_who_is_whose_parent_in_the_school_view_and_in_all_people(client):
    w = await world(client)
    ha = await hdr(client, "school_admin.a@example.test")
    ho = await hdr(client, "owner@example.test")
    mom = (await client.post(u(w.a), headers=ha, json={"email": "mom@example.test", "first_name": "Mom", "role": "parent"})).json()
    sibling = await make_user("student", email="sib@example.test", school=w.a, display_name="Sib A")
    base = f"/api/schools/{w.a.id}/parent-links"
    for kid in (w.student_a, sibling):
        assert (await client.post(base, headers=ha, json={"parent_id": mom["id"], "child_id": str(kid.id)})).status_code == 201

    def by_name(rows):
        return {r["display_name"]: r for r in rows}
    for rows in (by_name((await client.get(u(w.a), headers=ha)).json()), by_name((await client.get("/api/admin/users", headers=ho)).json())):
        assert [c["display_name"] for c in rows["Mom"]["children"]] == ["Sib A", "Student A"] and rows["Mom"]["is_parent"] is True
        assert [p["display_name"] for p in rows["Student A"]["parents"]] == ["Mom"]
        assert [p["display_name"] for p in rows["Sib A"]["parents"]] == ["Mom"]
        assert rows["Teacher A"]["children"] == [] and rows["Teacher A"]["parents"] == []
    # Unlinking is reflected at once.
    assert (await client.request("DELETE", base, headers=ha, json={"parent_id": mom["id"], "child_id": str(sibling.id)})).status_code == 200
    rows = by_name((await client.get(u(w.a), headers=ha)).json())
    assert [c["display_name"] for c in rows["Mom"]["children"]] == ["Student A"] and rows["Sib A"]["parents"] == []


async def test_a_parent_account_stays_a_parent_with_no_child_linked(client):
    """Created with role Parent: remembered (parent_account), also after the last child is unlinked. A teacher who was
    merely linked is not marked."""
    w = await world(client)
    ha = await hdr(client, "school_admin.a@example.test")
    mom = (await client.post(u(w.a), headers=ha, json={"email": "mom2@example.test", "first_name": "Mom", "role": "parent"})).json()
    assert mom["parent_account"] is True and mom["is_parent"] is False and mom["children"] == []
    base = f"/api/schools/{w.a.id}/parent-links"
    link = {"parent_id": mom["id"], "child_id": str(w.student_a.id)}
    assert (await client.post(base, headers=ha, json=link)).status_code == 201
    assert (await client.request("DELETE", base, headers=ha, json=link)).status_code == 200
    row = next(p for p in (await client.get(u(w.a) + "?q=mom", headers=ha)).json() if p["id"] == mom["id"])
    assert row["parent_account"] is True and row["is_parent"] is False and row["children"] == []
    teacher_link = {"parent_id": str(w.teacher_a.id), "child_id": str(w.student_a.id)}
    assert (await client.post(base, headers=ha, json=teacher_link)).status_code == 201
    assert (await client.request("DELETE", base, headers=ha, json=teacher_link)).status_code == 200
    t_row = next(p for p in (await client.get(u(w.a) + "?q=teacher", headers=ha)).json() if p["id"] == str(w.teacher_a.id))
    assert t_row["parent_account"] is False


async def test_a_typed_temporary_password_follows_the_same_rules_as_a_generated_one(client):
    """Admin and coordinator may type the temporary password: min 10 characters, forced change, 7-day expiry, history
    admin_reset, sessions end. A coordinator still only for students."""
    from datetime import datetime, timedelta, timezone

    from app.models import User
    w = await world(client)
    typed = "typed-temp-pw-123"
    for who, target, expected in (("school_admin.a", w.teacher_a, 200), ("coordinator.a", w.student_a, 200),
                                  ("coordinator.a", w.teacher_a, 403)):
        h = await hdr(client, f"{who}@example.test")
        assert (await client.post(u(w.a, f"/{target.id}/reset-password"), headers=h, json={"new_password": "short"})).status_code in (422, 403)
        r = await client.post(u(w.a, f"/{target.id}/reset-password"), headers=h, json={"new_password": typed})
        assert r.status_code == expected, (who, r.status_code)
        if expected == 200:
            assert r.json()["temporary_password"] == typed
            login_r = await login(client, target.email, typed)
            assert login_r.status_code == 200
            me = await client.get("/api/auth/me", headers=bearer(login_r.json()["access_token"]))
            assert me.json()["must_change_password"] is True
            async with AsyncSessionLocal() as s:
                user = await s.get(User, target.id)
                left = user.temp_password_expires_at - datetime.now(timezone.utc)
                assert timedelta(days=6, hours=23) < left <= timedelta(days=7)
                events = (await s.execute(select(PasswordEvent).where(PasswordEvent.user_id == target.id))).scalars().all()
                assert [e.kind for e in events][-1] == "admin_reset"
