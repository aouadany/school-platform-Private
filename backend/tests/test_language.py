"""The interface language is remembered on the account (users.language), so any device shows the person's choice."""
from app.db import AsyncSessionLocal
from app.models import School, User

from .conftest import bearer, make_school, make_user, token_for


async def lang_of(client, email: str):
    """Sign in afresh (a different 'browser') and read the saved language."""
    return (await client.get("/api/auth/me", headers=bearer(await token_for(client, email)))).json()["language"]


async def test_nothing_is_saved_until_the_person_chooses(client):
    await make_user("teacher", email="t@example.test", school=await make_school("A"))
    assert await lang_of(client, "t@example.test") is None


async def test_a_saved_language_follows_the_account_to_another_sign_in(client):
    await make_user("teacher", email="t@example.test", school=await make_school("A"))
    h = bearer(await token_for(client, "t@example.test"))
    r = await client.patch("/api/auth/me/language", headers=h, json={"language": "fr"})
    assert r.status_code == 200 and r.json()["language"] == "fr"
    assert await lang_of(client, "t@example.test") == "fr"  # a second, separate sign-in
    await client.patch("/api/auth/me/language", headers=h, json={"language": "en"})
    assert await lang_of(client, "t@example.test") == "en"


async def test_only_english_french_and_arabic_are_accepted(client):
    await make_user("student", email="s@example.test", school=await make_school("A"))
    h = bearer(await token_for(client, "s@example.test"))
    for bad in ("de", "", "EN", None, 5):
        assert (await client.patch("/api/auth/me/language", headers=h, json={"language": bad})).status_code == 422, bad
    assert (await client.patch("/api/auth/me/language", headers=h, json={})).status_code == 422
    assert (await client.patch("/api/auth/me/language", json={"language": "fr"})).status_code == 401  # signed in only
    async with AsyncSessionLocal() as s:
        assert [u.language for u in (await s.execute(User.__table__.select())).all()] == [None]


async def test_arabic_can_be_saved_only_where_a_school_offers_it(client):
    a, b = await make_school("A"), await make_school("B")
    await make_user("teacher", email="t@example.test", school=a)
    h = bearer(await token_for(client, "t@example.test"))
    assert (await client.patch("/api/auth/me/language", headers=h, json={"language": "ar"})).status_code == 403
    async with AsyncSessionLocal() as s:
        (await s.get(School, a.id)).arabic_enabled = True
        await s.commit()
    assert (await client.patch("/api/auth/me/language", headers=h, json={"language": "ar"})).json()["language"] == "ar"
    # the school turns Arabic off again: the saved choice stays on the account; the screen falls back to English by itself
    async with AsyncSessionLocal() as s:
        (await s.get(School, a.id)).arabic_enabled = False
        await s.commit()
    me = (await client.get("/api/auth/me", headers=h)).json()
    assert me["language"] == "ar" and me["schools"][0]["arabic_enabled"] is False
    assert b  # (school B is untouched)


async def test_the_owner_may_save_arabic(client):
    await make_user("owner", email="owner@example.test")
    h = bearer(await token_for(client, "owner@example.test"))
    assert (await client.patch("/api/auth/me/language", headers=h, json={"language": "ar"})).json()["language"] == "ar"
