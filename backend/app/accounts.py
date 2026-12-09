"""Creating an account: ONE rule set for every path that makes one. Adapted from the reuse source (provenance table in docs/).

- Email: stored trimmed and in lower case; one account per email ignoring capitals (checked here and by the database:
  uq_users_email_lower).
- Username (a student without an email): one account per username ignoring capitals (uq_users_username_lower).
- A password someone else hands over is TEMPORARY: it works within 7 days until a new password is chosen, and every
  sign-in with it must choose a new one (app.api.security.temp_password_fields).
"""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.security import generate_temp_password, hash_password, temp_password_fields
from app.models import User

EMAIL_TAKEN = "a user with this email already exists"


def normalize_email(raw: str) -> str:
    return (raw or "").strip().lower()


async def email_in_use(session: AsyncSession, email: str) -> bool:
    # A username may be an email address, so an email is also "in use" when it is someone's username (sign-in must name
    # one account).
    e = normalize_email(email)
    return (await session.execute(select(User.id).where(
        (func.lower(User.email) == e) | (func.lower(User.username) == e)).limit(1))).first() is not None


async def username_in_use(session: AsyncSession, username: str) -> bool:
    return (await session.execute(select(User.id).where(
        func.lower(User.username) == (username or "").strip().lower()).limit(1))).first() is not None


async def require_free_email(session: AsyncSession, email: str) -> str:
    """The normalised email, or 409 when an account already uses it (any capitals)."""
    email = normalize_email(email)
    if await email_in_use(session, email):
        raise HTTPException(status.HTTP_409_CONFLICT, EMAIL_TAKEN)
    return email


def new_account(*, email: str | None, role: str, display_name: str, password: str | None = None, now=None,
                **fields) -> tuple[User, str]:
    """A new account with a TEMPORARY password (the one given, or a generated one), not yet added to the session.
    Returns (user, the temporary password to hand over). The caller has checked the email and username are free."""
    temp = password or generate_temp_password()
    fields.setdefault("active", True)
    user = User(email=normalize_email(email) if email else None, role=role, display_name=display_name, password_hash=hash_password(temp),
                **temp_password_fields(now), **fields)
    return user, temp
