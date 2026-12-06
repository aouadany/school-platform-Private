"""Owner account management, password reset and history, and the parent-child link.
Adapted from learnstick e820849e tests: test_admin_users, test_accounts_fix_2026_12_04, test_must_change_password_mint_sites."""
from sqlalchemy import select

from app.db import AsyncSessionLocal
from app.models import ParentLink, PasswordEvent, User

from .conftest import PASSWORD, bearer, login, make_user, token_for


async def owner_headers(client):
    await make_user("owner", email="owner@example.test")
    return bearer(await token_for(client, "owner@example.test"))


async def test_owner_creates_a_user_with_a_temporary_password_shown_once(client):
    h = await owner_headers(client)
    r = await client.post("/api/admin/users", headers=h,
                          json={"email": "New.Teacher@Example.test", "first_name": "Nora", "last_name": "Said", "role": "teacher"})
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "new.teacher@example.test" and body["role"] == "user" and body["school_roles"] == ["teacher"]
    assert body["must_change_password"] is True and len(body["temporary_password"]) >= 10
    # The temporary password signs in, and sends the person to choose their own.
    assert (await login(client, "new.teacher@example.test", body["temporary_password"])).status_code == 200
    # It is never readable again, and never stored in clear.
    listed = await client.get("/api/admin/users", headers=h)
    assert "temporary_password" not in listed.text and body["temporary_password"] not in listed.text
    async with AsyncSessionLocal() as s:
        u = (await s.execute(select(User).where(User.email == "new.teacher@example.test"))).scalar_one()
        assert u.password_hash and body["temporary_password"] not in u.password_hash
        events = (await s.execute(select(PasswordEvent).where(PasswordEvent.user_id == u.id))).scalars().all()
        kinds = [e.kind for e in events]
    assert kinds == ["account_created"]


async def test_student_without_email_gets_a_username(client):
    h = await owner_headers(client)
    a = (await client.post("/api/admin/users", headers=h, json={"first_name": "Rami", "last_name": "Haddad", "role": "student"})).json()
    b = (await client.post("/api/admin/users", headers=h, json={"first_name": "Rami", "last_name": "Haddad", "role": "student"})).json()
    assert a["username"] == "rami.haddad" and b["username"] == "rami.haddad2"
    assert a["email"] is None and b["email"] is None  # no placeholder address
    assert (await login(client, "rami.haddad", a["temporary_password"])).status_code == 200
    me = await client.get("/api/auth/me", headers=bearer(
        (await login(client, "rami.haddad2", b["temporary_password"])).json()["access_token"]))
    assert me.status_code == 200 and me.json()["email"] is None and me.json()["username"] == "rami.haddad2"


async def test_only_a_student_may_be_created_without_an_email(client):
    h = await owner_headers(client)
    r = await client.post("/api/admin/users", headers=h, json={"first_name": "T", "role": "teacher"})
    assert r.status_code == 422


async def test_the_owner_role_cannot_be_created_through_the_api(client):
    h = await owner_headers(client)
    r = await client.post("/api/admin/users", headers=h, json={"email": "x@example.test", "first_name": "X", "role": "owner"})
    assert r.status_code == 422


async def test_duplicate_email_in_any_capitals_is_409(client):
    h = await owner_headers(client)
    body = {"email": "dup@example.test", "first_name": "D", "role": "teacher"}
    assert (await client.post("/api/admin/users", headers=h, json=body)).status_code == 201
    assert (await client.post("/api/admin/users", headers=h, json={**body, "email": "DUP@example.test"})).status_code == 409


async def test_every_non_owner_role_is_refused_on_every_admin_route(client):
    victim = await make_user("teacher", email="victim@example.test")
    calls = [("GET", "/api/admin/users", None), ("POST", "/api/admin/users", {"email": "z@example.test", "first_name": "Z", "role": "teacher"}),
             ("PATCH", f"/api/admin/users/{victim.id}", {"active": False}),
             ("POST", f"/api/admin/users/{victim.id}/reset-password", {}),
             ("GET", f"/api/admin/users/{victim.id}/password-history", None),
             ("POST", "/api/admin/parent-links", {"parent_id": str(victim.id), "child_id": str(victim.id)})]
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


async def test_search_and_filter_users(client):
    h = await owner_headers(client)
    await make_user("teacher", email="alpha@example.test", display_name="Alpha One")
    await make_user("student", email="beta@example.test", display_name="Beta Two")
    only = (await client.get("/api/admin/users?role=student", headers=h)).json()
    assert [u["display_name"] for u in only] == ["Beta Two"]
    found = (await client.get("/api/admin/users?q=alph", headers=h)).json()
    assert [u["display_name"] for u in found] == ["Alpha One"]


async def test_parent_sees_only_their_own_children(client):
    h = await owner_headers(client)
    p1, p2 = await make_user("parent", email="p1@example.test"), await make_user("parent", email="p2@example.test")
    c1 = await make_user("student", email="c1@example.test", display_name="Child One")
    c2 = await make_user("student", email="c2@example.test", display_name="Child Two")
    for parent, child in ((p1, c1), (p2, c2)):
        r = await client.post("/api/admin/parent-links", headers=h, json={"parent_id": str(parent.id), "child_id": str(child.id)})
        assert r.status_code == 201
    mine = await client.get("/api/parent/children", headers=bearer(await token_for(client, "p1@example.test")))
    assert [c["display_name"] for c in mine.json()] == ["Child One"]
    # A student or teacher cannot use the parent surface.
    assert (await client.get("/api/parent/children", headers=bearer(await token_for(client, "c1@example.test")))).status_code == 403


async def test_parent_link_rules(client):
    h = await owner_headers(client)
    p, c, t = (await make_user("parent", email="pp@example.test"), await make_user("student", email="cc@example.test"),
               await make_user("teacher", email="tt@example.test"))
    owner_id = (await client.get("/api/auth/me", headers=h)).json()["id"]
    link = {"parent_id": str(p.id), "child_id": str(c.id)}
    assert (await client.post("/api/admin/parent-links", headers=h, json=link)).status_code == 201
    assert (await client.post("/api/admin/parent-links", headers=h, json=link)).status_code == 409
    # The child must be a student, the owner cannot be a parent, and nobody is their own parent.
    assert (await client.post("/api/admin/parent-links", headers=h, json={"parent_id": str(p.id), "child_id": str(t.id)})).status_code == 422
    assert (await client.post("/api/admin/parent-links", headers=h, json={"parent_id": owner_id, "child_id": str(c.id)})).status_code == 422
    assert (await client.request("DELETE", "/api/admin/parent-links", headers=h, json=link)).status_code == 200
    async with AsyncSessionLocal() as s:
        assert (await s.execute(select(ParentLink))).first() is None


async def test_a_teacher_who_is_also_a_parent_gets_both_surfaces(client):
    """Several roles in one person: the teacher role does not stop parenthood, and parenthood adds no school role."""
    h = await owner_headers(client)
    t = await make_user("teacher", email="tp@example.test")
    child = await make_user("student", email="kid@example.test", display_name="Kid One")
    token = bearer(await token_for(client, "tp@example.test"))
    assert (await client.get("/api/parent/children", headers=token)).status_code == 403  # not a parent yet
    r = await client.post("/api/admin/parent-links", headers=h, json={"parent_id": str(t.id), "child_id": str(child.id)})
    assert r.status_code == 201
    assert [c["display_name"] for c in (await client.get("/api/parent/children", headers=token)).json()] == ["Kid One"]
    me = (await client.get("/api/auth/me", headers=token)).json()
    assert me["school_roles"] == ["teacher"] and me["is_parent"] is True
    assert (await client.get("/api/admin/users", headers=token)).status_code == 403


async def test_created_people_get_a_pending_membership_and_parents_get_none(client):
    from app.models import Membership
    h = await owner_headers(client)
    made = {}
    for role in ("teacher", "student", "parent"):
        r = await client.post("/api/admin/users", headers=h, json={"email": f"{role}.new@example.test", "first_name": role, "role": role})
        assert r.status_code == 201, r.text
        made[role] = r.json()
    assert made["teacher"]["role"] == "user" and made["teacher"]["school_roles"] == ["teacher"]
    assert made["parent"]["role"] == "user" and made["parent"]["school_roles"] == [] and made["parent"]["is_parent"] is False
    async with AsyncSessionLocal() as s:
        rows = (await s.execute(select(Membership))).scalars().all()
    assert sorted(m.role for m in rows) == ["student", "teacher"] and all(m.school_id is None for m in rows)
    bad = await client.post("/api/admin/users", headers=h, json={"email": "o@example.test", "first_name": "X", "role": "user"})
    assert bad.status_code == 422  # "user" and "owner" are platform levels, not something to create


async def test_the_same_school_role_cannot_be_given_twice_before_schools_exist():
    from sqlalchemy.exc import IntegrityError
    from app.models import Membership
    u = await make_user("teacher", email="dupm@example.test")
    async with AsyncSessionLocal() as s:
        s.add(Membership(user_id=u.id, school_id=None, role="teacher"))
        try:
            await s.commit()
        except IntegrityError as e:
            assert "uq_memberships_user_school_role" in str(e)
        else:
            raise AssertionError("duplicate pending membership was accepted")


async def test_owner_lists_a_parents_children_and_others_cannot(client):
    h = await owner_headers(client)
    p = await make_user("parent", email="lp@example.test")
    c1 = await make_user("student", email="lc1@example.test", display_name="Zed Child")
    c2 = await make_user("student", email="lc2@example.test", display_name="Amy Child")
    for c in (c1, c2):
        await client.post("/api/admin/parent-links", headers=h, json={"parent_id": str(p.id), "child_id": str(c.id)})
    r = await client.get(f"/api/admin/parent-links?parent_id={p.id}", headers=h)
    assert r.status_code == 200 and [c["display_name"] for c in r.json()] == ["Amy Child", "Zed Child"]
    assert (await client.get(f"/api/admin/parent-links?parent_id={p.id}",
                             headers=bearer(await token_for(client, "lp@example.test")))).status_code == 403
    assert (await client.get(f"/api/admin/parent-links?parent_id={p.id}")).status_code == 401
