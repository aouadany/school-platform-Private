"""Sign-in, sessions, change-password, the temporary-password rules and the throttle.
Adapted from learnstick e820849e tests: test_auth_sessions, test_change_password, test_password_change_gate,
test_single_active_session, test_auth_rate_limits, test_empty_password_guard (rewritten for this project)."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update

from app import auth_throttle
from app.db import AsyncSessionLocal
from app.models import PasswordEvent, Session, User

from .conftest import PASSWORD, bearer, login, make_user, token_for


async def test_health_is_public(client):
    r = await client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


async def test_login_success_and_me(client):
    u = await make_user("teacher", email="Ada@Example.test", display_name="Ada Lovelace")
    assert (await login(client, "ADA@EXAMPLE.TEST")).status_code == 200  # stored lower case; typed in any capitals
    r = await login(client, "ada@example.test")  # (a teacher may have several sessions)
    assert r.status_code == 200
    me = await client.get("/api/auth/me", headers=bearer(r.json()["access_token"]))
    assert me.status_code == 200
    body = me.json()
    assert body["id"] == str(u.id) and body["role"] == "user" and body["school_roles"] == ["teacher"] and body["email"] == "ada@example.test"
    assert "password_hash" not in body and PASSWORD not in str(body) and "argon2" not in str(body)


async def test_wrong_password_and_unknown_email_look_the_same(client):
    await make_user("teacher", email="a@example.test")
    wrong = await login(client, "a@example.test", "not-the-password")
    unknown = await login(client, "nobody@example.test", "whatever-password")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


async def test_empty_password_never_signs_in(client):
    await make_user("teacher", email="e@example.test")
    assert (await login(client, "e@example.test", "")).status_code == 401
    # Even a stored hash of nothing at all (NULL) cannot verify.
    async with AsyncSessionLocal() as s:
        await s.execute(update(User).where(User.email == "e@example.test").values(password_hash=None))
        await s.commit()
    assert (await login(client, "e@example.test", PASSWORD)).status_code == 401


async def test_student_signs_in_with_username(client):
    await make_user("student", email=None, username="rami.haddad")
    assert (await login(client, "Rami.Haddad")).status_code == 200


async def test_change_password_works_for_an_account_without_email(client):
    await make_user("student", email=None, username="no.mail")
    tok = (await login(client, "no.mail")).json()["access_token"]
    r = await client.post("/api/auth/change-password", headers=bearer(tok),
                          json={"current_password": PASSWORD, "new_password": "a-brand-new-password"})
    assert r.status_code == 200


async def test_deactivated_account_cannot_sign_in_and_old_token_stops(client):
    u = await make_user("teacher", email="d@example.test")
    token = await token_for(client, "d@example.test")
    async with AsyncSessionLocal() as s:
        await s.execute(update(User).where(User.id == u.id).values(active=False))
        await s.commit()
    assert (await login(client, "d@example.test")).status_code == 403
    assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 401


async def test_missing_or_bad_token_is_401(client):
    assert (await client.get("/api/auth/me")).status_code == 401
    assert (await client.get("/api/auth/me", headers=bearer("junk"))).status_code == 401


async def test_refresh_rotates_and_logout_ends_the_session(client):
    await make_user("owner", email="o@example.test")
    r = await login(client, "o@example.test", remember_me=True)
    assert r.status_code == 200
    cookie = client.cookies.get("sp_refresh")
    assert cookie
    r2 = await client.post("/api/auth/refresh")
    assert r2.status_code == 200 and client.cookies.get("sp_refresh") != cookie
    token = r2.json()["access_token"]
    assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 200
    out = await client.post("/api/auth/logout", headers=bearer(token))
    assert out.status_code == 200
    assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 401
    assert (await client.post("/api/auth/refresh")).status_code == 401


async def test_replayed_old_refresh_secret_kills_the_session(client):
    await make_user("owner", email="o2@example.test")
    await login(client, "o2@example.test", remember_me=True)
    old = client.cookies.get("sp_refresh")
    await client.post("/api/auth/refresh")           # rotates: `old` is now the previous secret (in its grace window)
    await client.post("/api/auth/refresh")           # rotates again: `old` is now two secrets behind
    client.cookies.set("sp_refresh", old, path="/api/auth")
    assert (await client.post("/api/auth/refresh")).status_code == 401
    async with AsyncSessionLocal() as s:
        row = (await s.execute(select(Session))).scalars().one()
        assert row.revoked_reason == "reuse_detected"


async def test_only_a_student_only_person_has_one_live_session(client):
    await make_user("student", email="s1@example.test")
    t1 = await token_for(client, "s1@example.test")
    t2 = await token_for(client, "s1@example.test")
    r = await client.get("/api/auth/me", headers=bearer(t1))
    assert r.status_code == 401 and r.json()["detail"] == "session superseded"
    assert (await client.get("/api/auth/me", headers=bearer(t2))).status_code == 200


async def test_everyone_else_may_have_several_live_sessions(client):
    # owner, teacher, a person who is student AND teacher, a parent, a person with no role yet
    await make_user("owner", email="ow@example.test")
    await make_user("teacher", email="t@example.test")
    await make_user("student", email="st@example.test", also=("teacher",))
    await make_user("parent", email="pa@example.test")
    await make_user("none", email="no@example.test")
    for ident in ("ow", "t", "st", "pa", "no"):
        first = await token_for(client, f"{ident}@example.test")
        await token_for(client, f"{ident}@example.test")
        assert (await client.get("/api/auth/me", headers=bearer(first))).status_code == 200, ident


async def test_me_reports_platform_level_school_roles_and_parenthood(client):
    await make_user("teacher", email="m@example.test", also=("coordinator",))
    me = (await client.get("/api/auth/me", headers=bearer(await token_for(client, "m@example.test")))).json()
    assert me["role"] == "user" and me["school_roles"] == ["coordinator", "teacher"] and me["is_parent"] is False


async def test_access_token_carries_only_the_platform_level(client):
    import jwt
    await make_user("teacher", email="tk@example.test", also=("school_admin",))
    token = await token_for(client, "tk@example.test")
    claims = jwt.decode(token, options={"verify_signature": False})
    assert claims["role"] == "user" and "school_roles" not in claims


async def test_change_password_rules(client):
    await make_user("teacher", email="c@example.test")
    h = bearer(await token_for(client, "c@example.test"))
    wrong = await client.post("/api/auth/change-password", headers=h,
                              json={"current_password": "nope-nope-nope", "new_password": "a-brand-new-password"})
    assert wrong.status_code == 400  # 400, not 401: the person IS signed in
    short = await client.post("/api/auth/change-password", headers=h,
                              json={"current_password": PASSWORD, "new_password": "short"})
    assert short.status_code == 422
    ok = await client.post("/api/auth/change-password", headers=h,
                           json={"current_password": PASSWORD, "new_password": "a-brand-new-password"})
    assert ok.status_code == 200
    assert (await login(client, "c@example.test", PASSWORD)).status_code == 401
    assert (await login(client, "c@example.test", "a-brand-new-password")).status_code == 200
    async with AsyncSessionLocal() as s:
        kinds = [e.kind for e in (await s.execute(select(PasswordEvent))).scalars()]
    assert kinds == ["own_change"]


async def test_temporary_password_must_be_replaced_before_anything_else(client):
    u = await make_user("teacher", email="tmp@example.test", must_change_password=True,
                        temp_password_issued_at=datetime.now(timezone.utc),
                        temp_password_expires_at=datetime.now(timezone.utc) + timedelta(days=7))
    h = bearer(await token_for(client, "tmp@example.test"))
    assert (await client.get("/api/auth/me", headers=h)).json()["must_change_password"] is True
    blocked = await client.get("/api/parent/children", headers=h)
    assert blocked.status_code == 403 and blocked.json()["detail"] == "password_change_required"
    ok = await client.post("/api/auth/change-password", headers=h,
                           json={"current_password": PASSWORD, "new_password": "my-own-new-password"})
    assert ok.status_code == 200
    async with AsyncSessionLocal() as s:
        user = await s.get(User, u.id)
        assert not user.must_change_password and user.temp_password_expires_at is None
        kinds = [e.kind for e in (await s.execute(select(PasswordEvent))).scalars()]
    assert kinds == ["first_sign_in_change"]
    # Now an ordinary 403 (wrong role), no longer the password gate.
    assert (await client.get("/api/parent/children", headers=h)).json()["detail"] != "password_change_required"


async def test_expired_temporary_password_is_refused_with_a_code(client):
    await make_user("teacher", email="old@example.test", must_change_password=True,
                    temp_password_expires_at=datetime.now(timezone.utc) - timedelta(minutes=1))
    r = await login(client, "old@example.test")
    assert r.status_code == 403 and r.json()["error_code"] == "temporary_password_expired"


async def test_failed_attempts_are_throttled_per_account(client, monkeypatch):
    monkeypatch.setattr(auth_throttle, "ACCOUNT_LIMIT", 3)
    await make_user("teacher", email="th@example.test")
    for _ in range(3):
        assert (await login(client, "th@example.test", "wrong-password-x")).status_code == 401
    blocked = await login(client, "th@example.test", PASSWORD)
    assert blocked.status_code == 429 and "Retry-After" in blocked.headers
    # An unknown address is counted exactly the same, so the 429 reveals nothing.
    for _ in range(3):
        await login(client, "ghost@example.test", "wrong-password-x")
    assert (await login(client, "ghost@example.test", "wrong-password-x")).status_code == 429


async def test_correct_passwords_never_trip_the_throttle(client, monkeypatch):
    monkeypatch.setattr(auth_throttle, "ACCOUNT_LIMIT", 2)
    await make_user("teacher", email="ok@example.test")
    for _ in range(6):
        assert (await login(client, "ok@example.test")).status_code == 200
