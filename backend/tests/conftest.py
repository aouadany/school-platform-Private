"""Test isolation: a dedicated test database, built by the REAL migrations (so every run proves the migration), emptied
between tests. Adapted from the reuse source (rewritten; provenance table in docs/).

The test database is never the development database: its name is fixed here and the URL is rewritten before the app
imports. Test secrets are generated per run; nothing secret is written in this file."""
import os
import secrets
import subprocess
import sys
from urllib.parse import urlsplit, urlunsplit

import asyncpg
import pytest
import pytest_asyncio

TEST_DB = "school_platform_test"

_base = os.environ.get("DATABASE_URL", "postgresql://app:app@db:5432/school_platform")
_parts = urlsplit(_base.replace("postgresql+asyncpg://", "postgresql://"))
os.environ["DATABASE_URL"] = urlunsplit(_parts._replace(path="/" + TEST_DB))
_ADMIN_DSN = urlunsplit(_parts._replace(path="/postgres"))
if not os.environ.get("SECRET_KEY"):
    os.environ["SECRET_KEY"] = secrets.token_hex(32)
os.environ.setdefault("SESSION_COOKIE_SECURE", "false")
# Group 5c: a throw-away signing key per run, and Redis database 15 (never the development one, database 0).
os.environ["CONTENT_SIGNING_KEY"] = secrets.token_hex(32)
os.environ["REDIS_URL"] = "redis://redis:6379/15"
os.environ["CONTENT_ORIGIN"] = "http://content.test"
os.environ["APP_ENV"] = "test"
# Packages are stored in a throw-away folder in the tests, never in the development store.
import tempfile  # noqa: E402

os.environ["CONTENT_STORE_DIR"] = tempfile.mkdtemp(prefix="content-store-test-")

# Imported after the environment is set (the engine reads DATABASE_URL at import).
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import select, text  # noqa: E402

from app import accounts  # noqa: E402
from app.api import security  # noqa: E402
from app.db import AsyncSessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _database():
    """Create the test database and bring it to head with the real migrations."""
    async def make():
        conn = await asyncpg.connect(_ADMIN_DSN)
        try:
            await conn.execute(f'DROP DATABASE IF EXISTS "{TEST_DB}" WITH (FORCE)')
            await conn.execute(f'CREATE DATABASE "{TEST_DB}"')
        finally:
            await conn.close()

    import asyncio
    asyncio.run(make())
    here = os.path.dirname(os.path.dirname(__file__))
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=here, check=True)
    yield


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    yield
    import shutil
    for entry in os.scandir(os.environ["CONTENT_STORE_DIR"]):  # the package store starts empty in every test
        shutil.rmtree(entry.path, ignore_errors=True)
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE progress_aus, progress_courses, cmi5_refusals, cmi5_launches, cmi5_registrations, content_licences, content_licence_notices, content_class_licences, content_events, content_grants, content_versions, content_courses, auth_rate_limits, password_events, parent_links, class_students, class_teachers, classes, coordinator_teachers, membership_events, memberships, "
                                "school_assets, schools, sessions, users CASCADE"))


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


PASSWORD = "correct-horse-battery"  # a test-only value, used only against the throw-away test database


AUTO = object()  # make_user: "invent an email"; pass email=None for an account with no email


async def make_school(name="Test School", **fields):
    from app.models import School
    async with AsyncSessionLocal() as s:
        school = School(name=name, **fields)
        s.add(school)
        await s.commit()
        return school


async def _default_school():
    """The school a test person joins when the test does not name one (made once per test)."""
    from app.models import School
    async with AsyncSessionLocal() as s:
        found = (await s.execute(select(School).where(School.name == "Default School"))).scalars().first()
    return found or await make_school("Default School")


async def make_user(role="teacher", email=AUTO, password=PASSWORD, also=(), school=None, **fields):
    """Insert an account directly (bypassing the API) with a password of the person's own choosing.

    ``role``: "owner" is the platform owner; a school role (school_admin, coordinator, teacher, student) is a person
    with that membership in ``school`` (a default school when none is given), "parent" included; "none" is a person with
    no role at all. ``also``
    adds more school roles to the same person in the same school."""
    from app.models import Membership, User
    if email is AUTO:
        email = f"{role}-{secrets.token_hex(3)}@example.test"
    fields.setdefault("display_name", f"Test {role}")
    school_roles = [r for r in (role, *also) if r in ("school_admin", "coordinator", "teacher", "student", "parent")]
    if school is None and school_roles:
        school = await _default_school()
    async with AsyncSessionLocal() as s:
        u = User(email=accounts.normalize_email(email) if email else None, role="owner" if role == "owner" else "user",
                 password_hash=security.hash_password(password), **fields)
        s.add(u)
        await s.flush()
        for r in school_roles:
            s.add(Membership(user_id=u.id, school_id=school.id, role=r))
        await s.commit()
        return u


async def add_role(user, school, role):
    """Give an existing person one more membership (directly in the database)."""
    from app.models import Membership
    async with AsyncSessionLocal() as s:
        s.add(Membership(user_id=user.id, school_id=school.id, role=role))
        await s.commit()


async def login(client, ident, password=PASSWORD, remember_me=False):
    return await client.post("/api/auth/login", json={"email": ident, "password": password, "remember_me": remember_me})


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def token_for(client, ident, password=PASSWORD) -> str:
    r = await login(client, ident, password)
    assert r.status_code == 200, r.text
    return r.json()["access_token"]
