"""Owner-only, platform-wide actions: see everybody, reset or turn off any account, give a role in ANY school, and what a
parent sees. Creating people, roles and parent links inside a school are in test_school_people.py.
Adapted from learnstick e820849e tests: test_admin_users, test_accounts_fix_2026_12_04, test_must_change_password_mint_sites."""
from sqlalchemy import select

from app.db import AsyncSessionLocal
from app.models import MembershipEvent, ParentLink, User

from .conftest import PASSWORD, bearer, login, make_school, make_user, token_for


async def owner_headers(client):
    await make_user("owner", email="owner@example.test")
    return bearer(await token_for(client, "owner@example.test"))


async def test_every_non_owner_role_is_refused_on_every_admin_route(client):
    victim = await make_user("teacher", email="victim@example.test")
    school = await make_school("S")
    calls = [("GET", "/api/admin/users", None), ("GET", "/api/admin/schools", None),
             ("POST", "/api/admin/schools", {"name": "New"}),
             ("PATCH", f"/api/admin/schools/{school.id}", {"active": False}),
             ("PATCH", f"/api/admin/users/{victim.id}", {"active": False}),
             ("POST", f"/api/admin/users/{victim.id}/reset-password", {}),
             ("GET", f"/api/admin/users/{victim.id}/password-history", None),
             ("POST", f"/api/admin/users/{victim.id}/memberships", {"school_id": str(school.id), "role": "teacher"})]
    for role in ("school_admin", "coordinator", "teacher", "student", "parent", "none"):
        await make_user(role, email=f"{role}@example.test")
    # Holding every school role at once still does not make anyone an owner.
    await make_user("school_admin", email="all@example.test", also=("coordinator", "teacher", "student"))
    for role in ("school_admin", "coordinator", "teacher", "student", "parent", "none", "all"):
        h = bearer(await token_for(client, f"{role}@example.test"))
        for method, url, body in calls:
            r = await client.request(method, url, headers=h, json=body)
            assert r.status_code == 403, (role, method, url, r.status_code)
    for method, url, body in calls:  # and anonymous: 401
        assert (await client.request(method, url, json=body)).status_code == 401


async def test_owner_sees_everybody_with_every_membership(client):
    h = await owner_headers(client)
    a, b = await make_school("Alpha School"), await make_school("Beta School")
    t = await make_user("teacher", email="two@example.test", school=a, display_name="Two Schools")
    from .conftest import add_role
    await add_role(t, b, "coordinator")
    await make_user("student", email="s@example.test", school=b, display_name="Only Beta")
    rows = (await client.get("/api/admin/users", headers=h)).json()
    two = next(r for r in rows if r["display_name"] == "Two Schools")
    assert sorted((m["school_name"], m["role"]) for m in two["memberships"]) == [("Alpha School", "teacher"), ("Beta School", "coordinator")]
    assert two["school_roles"] == ["coordinator", "teacher"]
    assert [u["display_name"] for u in (await client.get("/api/admin/users?role=student", headers=h)).json()] == ["Only Beta"]
    assert [u["display_name"] for u in (await client.get("/api/admin/users?q=two", headers=h)).json()] == ["Two Schools"]


async def test_owner_gives_and_removes_a_role_in_any_school_and_it_is_audited(client):
    h = await owner_headers(client)
    a, b = await make_school("A"), await make_school("B")
    person = await make_user("none", email="nr@example.test", display_name="No Role")
    r = await client.post(f"/api/admin/users/{person.id}/memberships", headers=h, json={"school_id": str(a.id), "role": "teacher"})
    assert r.status_code == 201 and [(m["school_name"], m["role"]) for m in r.json()] == [("A", "teacher")]
    r = await client.post(f"/api/admin/users/{person.id}/memberships", headers=h, json={"school_id": str(b.id), "role": "school_admin"})
    assert sorted(m["school_name"] for m in r.json()) == ["A", "B"]
    assert (await client.post(f"/api/admin/users/{person.id}/memberships", headers=h,
                              json={"school_id": str(a.id), "role": "teacher"})).status_code == 409
    assert (await client.post(f"/api/admin/users/{person.id}/memberships", headers=h,
                              json={"school_id": str(a.id), "role": "owner"})).status_code == 422
    teacher_m = next(m for m in r.json() if m["role"] == "teacher")
    left = await client.delete(f"/api/admin/users/{person.id}/memberships/{teacher_m['id']}", headers=h)
    assert left.status_code == 200 and [m["role"] for m in left.json()] == ["school_admin"]
    async with AsyncSessionLocal() as s:
        events = (await s.execute(select(MembershipEvent).where(MembershipEvent.user_id == person.id))).scalars().all()
    assert sorted((e.action, e.role) for e in events) == [("added", "school_admin"), ("added", "teacher"), ("removed", "teacher")]


async def test_reset_password_gives_a_temporary_one_ends_sessions_and_is_recorded(client):
    h = await owner_headers(client)
    u = await make_user("teacher", email="r@example.test")
    old = await token_for(client, "r@example.test")
    r = await client.post(f"/api/admin/users/{u.id}/reset-password", headers=h, json={})
    assert r.status_code == 200
    temp = r.json()["temporary_password"]
    assert (await client.get("/api/auth/me", headers=bearer(old))).status_code == 401
    assert (await login(client, "r@example.test", PASSWORD)).status_code == 401
    me = await client.get("/api/auth/me", headers=bearer((await login(client, "r@example.test", temp)).json()["access_token"]))
    assert me.json()["must_change_password"] is True
    hist = (await client.get(f"/api/admin/users/{u.id}/password-history", headers=h)).json()
    assert [e["kind"] for e in hist] == ["admin_reset"] and temp not in str(hist)


async def test_a_custom_reset_password_must_clear_the_length_floor(client):
    h = await owner_headers(client)
    u = await make_user("teacher", email="s@example.test")
    assert (await client.post(f"/api/admin/users/{u.id}/reset-password", headers=h, json={"new_password": "short"})).status_code == 422


async def test_the_owner_account_cannot_be_changed_or_reset_through_the_api(client):
    h = await owner_headers(client)
    async with AsyncSessionLocal() as s:
        oid = (await s.execute(select(User.id).where(User.role == "owner"))).scalar_one()
    assert (await client.patch(f"/api/admin/users/{oid}", headers=h, json={"active": False})).status_code == 403
    assert (await client.post(f"/api/admin/users/{oid}/reset-password", headers=h, json={})).status_code == 403


async def test_deactivating_signs_the_person_out_at_once(client):
    h = await owner_headers(client)
    u = await make_user("teacher", email="x1@example.test")
    token = await token_for(client, "x1@example.test")
    assert (await client.patch(f"/api/admin/users/{u.id}", headers=h, json={"active": False})).json()["active"] is False
    assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 401
    assert (await login(client, "x1@example.test")).status_code == 403


async def test_parent_sees_only_their_own_children(client):
    school = await make_school("S")
    admin = await make_user("school_admin", email="sa@example.test", school=school)
    h = bearer(await token_for(client, "sa@example.test"))
    p1, p2 = await make_user("parent", email="p1@example.test", school=school), await make_user("parent", email="p2@example.test", school=school)
    c1 = await make_user("student", email="c1@example.test", display_name="Child One", school=school)
    c2 = await make_user("student", email="c2@example.test", display_name="Child Two", school=school)
    assert admin
    for parent, child in ((p1, c1), (p2, c2)):
        r = await client.post(f"/api/schools/{school.id}/parent-links", headers=h, json={"parent_id": str(parent.id), "child_id": str(child.id)})
        assert r.status_code == 201
    mine = await client.get("/api/parent/children", headers=bearer(await token_for(client, "p1@example.test")))
    assert [c["display_name"] for c in mine.json()] == ["Child One"]
    # A student or teacher cannot use the parent surface.
    assert (await client.get("/api/parent/children", headers=bearer(await token_for(client, "c1@example.test")))).status_code == 403
    async with AsyncSessionLocal() as s:
        assert len((await s.execute(select(ParentLink))).all()) == 2
