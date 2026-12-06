"""Owner 2026-12-06: email is optional, but every account has an email or a username; a username can never equal another
account's email (and the other way round); constraint and index names are the agreed ones."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app import accounts, usernames
from app.db import AsyncSessionLocal
from app.models import User

from .conftest import make_user


async def test_database_refuses_an_account_with_neither_email_nor_username():
    async with AsyncSessionLocal() as s:
        s.add(User(email=None, username=None, role="student", display_name="Nobody"))
        with pytest.raises(IntegrityError) as err:
            await s.commit()
    assert "ck_users_email_or_username" in str(err.value)


async def test_many_accounts_may_have_no_email():
    await make_user("student", email=None, username="a.one")
    await make_user("student", email=None, username="b.two")  # NULL emails do not collide


async def test_email_is_still_unique_ignoring_capitals():
    await make_user("teacher", email="same@example.test")
    with pytest.raises(IntegrityError):
        await make_user("teacher", email="SAME@example.test")


async def test_a_username_cannot_equal_another_accounts_email():
    owner = await make_user("teacher", email="rami@school.example")
    async with AsyncSessionLocal() as s:
        assert await usernames.sign_in_taken(s, "Rami@School.example")
        assert not await usernames.sign_in_taken(s, "Rami@School.example", exclude_id=owner.id)
        assert not await usernames.sign_in_taken(s, "someone.else")


async def test_an_email_cannot_equal_another_accounts_username():
    await make_user("student", email=None, username="kim@home.example")
    async with AsyncSessionLocal() as s:
        assert await accounts.email_in_use(s, "KIM@home.example")
        assert await accounts.username_in_use(s, "kim@home.example")


async def test_agreed_constraint_and_index_names_exist():
    async with AsyncSessionLocal() as s:
        cons = {r[0] for r in await s.execute(text("select conname from pg_constraint"))}
        idx = {r[0] for r in await s.execute(text("select indexname from pg_indexes"))}
    assert {"uq_parent_links_parent_child", "ck_users_email_or_username"} <= cons
    assert "parent_child" not in cons
    assert {"ix_sessions_expires_at", "uq_users_email_lower"} <= idx
