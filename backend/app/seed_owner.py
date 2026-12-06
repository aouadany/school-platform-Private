"""Create the first owner account from OWNER_EMAIL and OWNER_PASSWORD (environment / .env). New in this project.

    python -m app.seed_owner

- Reads the two values from the environment only. The password is NEVER printed or logged (not even its length).
- Does nothing if an owner with that email already exists (it never resets a password).
- Refuses a password shorter than the platform floor, and an email that is not an email.
- The owner chose this password in .env, so it is not temporary (no forced change)."""
import asyncio
import os
import re
import sys

from sqlalchemy import func, select

from app.accounts import normalize_email
from app.api.security import MIN_PASSWORD_LENGTH, hash_password
from app.db import AsyncSessionLocal, engine
from app.models import User

_EMAIL = re.compile(r"^[^@\s]+@[^@\s.]+(\.[^@\s.]+)*\.[^@\s.]{2,}$")


async def seed_owner(email: str | None, password: str | None) -> str:
    """Returns one of: 'created', 'exists'. Raises ValueError (with a message that never contains the password)."""
    email = normalize_email(email or "")
    if not _EMAIL.match(email):
        raise ValueError("OWNER_EMAIL is missing or is not a valid email")
    if not password or len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"OWNER_PASSWORD is missing or shorter than {MIN_PASSWORD_LENGTH} characters")
    async with AsyncSessionLocal() as session:
        existing = (await session.execute(select(User.id).where(func.lower(User.email) == email))).first()
        if existing is not None:
            return "exists"
        session.add(User(email=email, role="owner", display_name="Owner", password_hash=hash_password(password),
                         active=True))
        await session.commit()
    return "created"


async def _main() -> int:
    try:
        result = await seed_owner(os.environ.get("OWNER_EMAIL"), os.environ.get("OWNER_PASSWORD"))
    except ValueError as exc:
        print(f"seed_owner: {exc}", file=sys.stderr)
        return 1
    finally:
        await engine.dispose()
    print("owner account created" if result == "created" else "an owner account with this email already exists: nothing changed")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main()))
