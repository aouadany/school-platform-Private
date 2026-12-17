"""Structural guards: one migration head, no drift between models and migrations, every route guarded or on the reviewed
public list, the seed command, and the brand scan. Adapted from the reuse source's tests (rewritten; provenance table in docs/)."""
import os
import re
import subprocess
import sys

from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import select, text

from app.api.security import get_current_user, require_owner
from app.db import AsyncSessionLocal, engine
from app.main import app
from app.models import Base, User

HERE = os.path.dirname(os.path.dirname(__file__))


def test_migration_chain_has_exactly_one_head():
    cfg = Config(os.path.join(HERE, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(HERE, "migrations"))
    assert len(ScriptDirectory.from_config(cfg).get_heads()) == 1


async def test_models_and_migrations_agree():
    """Autogenerate against the migrated test database finds nothing to change."""
    def diff(sync_conn):
        return compare_metadata(MigrationContext.configure(sync_conn), Base.metadata)

    async with engine.connect() as conn:
        assert await conn.run_sync(diff) == []


# Routes that are public on purpose. Anything else under /api must resolve its caller (or be owner-only).
PUBLIC = {("POST", "/api/auth/login"), ("POST", "/api/auth/refresh"), ("POST", "/api/auth/logout"), ("GET", "/health"),
          # Group 6a: called by lessons through the content server (gateway key + one-time fetch secret / auth token).
          ("POST", "/api/cmi5/fetch/{secret}"), ("GET", "/api/xapi/{path:path}"), ("PUT", "/api/xapi/{path:path}"),
          ("POST", "/api/xapi/{path:path}"), ("DELETE", "/api/xapi/{path:path}")}


def _dependency_calls(route) -> set:
    out, stack = set(), [route.dependant]
    while stack:
        d = stack.pop()
        out.add(d.call)
        stack.extend(d.dependencies)
    return out


def test_every_route_is_public_on_purpose_or_requires_a_signed_in_user():
    seen_public = set()
    for route in app.routes:
        methods = getattr(route, "methods", None)
        if not methods or not hasattr(route, "dependant"):
            continue
        for m in methods - {"HEAD", "OPTIONS"}:
            key = (m, route.path)
            calls = _dependency_calls(route)
            guarded = get_current_user in calls
            if key in PUBLIC:
                seen_public.add(key)
                continue
            if route.path.startswith(("/docs", "/redoc", "/openapi")):
                continue
            assert guarded, f"{key} is neither public on purpose nor requires a signed-in user"
    assert seen_public == PUBLIC, "the public list names a route that does not exist"


def test_admin_routes_are_owner_only():
    for route in app.routes:
        if getattr(route, "path", "").startswith("/api/admin"):
            assert require_owner in _dependency_calls(route), route.path


def test_every_school_route_goes_through_the_school_door():
    """Group 3: a route under /api/schools/{school_id} that forgot school_actor would let any signed-in person in."""
    checked = 0
    for route in app.routes:
        if getattr(route, "path", "").startswith("/api/schools/{school_id}"):
            names = [getattr(c, "__name__", "") for c in _dependency_calls(route)]
            assert any(n.startswith("school_actor_") for n in names), route.path
            checked += 1
    assert checked >= 15


async def test_seed_owner_creates_once_never_resets_and_never_prints_the_password(capsys):
    from app.seed_owner import seed_owner

    secret_pw = "a-test-only-owner-password"
    assert await seed_owner("Boss@Example.test", secret_pw) == "created"
    assert await seed_owner("boss@example.test", "a-different-password-123") == "exists"
    async with AsyncSessionLocal() as s:
        owners = (await s.execute(select(User).where(User.role == "owner"))).scalars().all()
        assert len(owners) == 1 and owners[0].email == "boss@example.test"
        assert owners[0].must_change_password is False and secret_pw not in (owners[0].password_hash or "")
    assert secret_pw not in capsys.readouterr().out


async def test_seed_owner_refuses_bad_input_without_echoing_the_password():
    from app.seed_owner import seed_owner
    for email, pw in (("", "a-long-enough-password"), ("not-an-email", "a-long-enough-password"), ("a@example.test", "abc123xy"), ("a@example.test", None)):
        try:
            await seed_owner(email, pw)
        except ValueError as exc:
            assert (pw or "zzz") not in str(exc) or pw is None
        else:
            raise AssertionError("expected a refusal")


def test_seed_owner_command_prints_nothing_secret():
    env = {**os.environ, "OWNER_EMAIL": "cli@example.test", "OWNER_PASSWORD": "abc123xy"}
    out = subprocess.run([sys.executable, "-m", "app.seed_owner"], cwd=HERE, env=env, capture_output=True, text=True)
    assert out.returncode == 1 and "abc123xy" not in out.stdout + out.stderr


def test_no_brand_words_in_the_backend():
    banned = re.compile(r"Habib|Scientifica|CRDP|Learn ?Stick|learning_?stick|\bLS-", re.I)
    this = os.path.abspath(__file__)
    for base, _dirs, files in os.walk(HERE):
        # .local is the laptop's git-ignored working folder (mounted into the dev api): logins, tools, the content store.
        if "__pycache__" in base or os.path.relpath(base, HERE).split(os.sep)[0] == ".local":
            continue
        for f in files:
            p = os.path.join(base, f)
            if p == this or not f.endswith((".py", ".txt", ".ini", ".mako", ".md")):
                continue
            for n, line in enumerate(open(p, encoding="utf8"), 1):
                if banned.search(line):
                    raise AssertionError(f"{p}:{n}: {line.strip()[:100]}")
