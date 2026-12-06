"""Usernames for students without an email (owner 2026-11-06, migration 0150).

A username is first.last in plain lowercase letters (accents dropped, other characters removed), plus a number when it
is taken: rami.haddad, rami.haddad2, ... It is unique across the platform (sign-in has no school field), compared
case-insensitively. The account's email is then the placeholder "<username>@no-email.invalid": ".invalid" is reserved
and never routable, and every reader of users.email keeps working.
"""

from __future__ import annotations

import re
import unicodedata

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User

PLACEHOLDER_DOMAIN = "no-email.invalid"
MAX_LEN = 40


# A username given in the import (owner 2026-11-09): 3 to 40 of a-z 0-9 . _ -, starting with a letter or digit.
_VALID = re.compile(r"^[a-z0-9][a-z0-9._-]{2,39}$")
# Owner 2026-12-04 (team feedback item 1): a username may also be an email address (lower case, at most 254).
_EMAIL_SHAPED = re.compile(r"^[a-z0-9._%+'-]+@[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$")
# A real email (owner 2026-12-04, Join): something@domain.tld, no spaces, one "@".
_REAL_EMAIL = re.compile(r"^[^@\s]+@[^@\s.]+(\.[^@\s.]+)*\.[^@\s.]{2,}$")


def valid(username: str) -> bool:
    if "@" in username:
        return len(username) <= 254 and bool(_EMAIL_SHAPED.match(username)) and not username.endswith(
            "@" + PLACEHOLDER_DOMAIN)
    return bool(_VALID.match(username))


def is_real_email(email: str | None) -> bool:
    """Has "@" and a domain with a dot, and is not the placeholder of a student without an email."""
    e = (email or "").strip().lower()
    return bool(_REAL_EMAIL.match(e)) and has_real_email(e)


async def sign_in_taken(session: AsyncSession, name: str, exclude_id=None) -> bool:
    """Owner 2026-12-04: what a person signs in with must name one account. A username is taken when another account
    already has it as its username OR as its email (any capitals), so "rami@school.com" can never be both."""
    name = (name or "").strip().lower()
    stmt = select(User.id).where((func.lower(User.username) == name) | (func.lower(User.email) == name))
    if exclude_id is not None:
        stmt = stmt.where(User.id != exclude_id)
    return (await session.execute(stmt.limit(1))).first() is not None


def placeholder_email(username: str) -> str:
    return f"{username}@{PLACEHOLDER_DOMAIN}"


def has_real_email(email: str | None) -> bool:
    return bool(email) and not email.lower().endswith("@" + PLACEHOLDER_DOMAIN)


def _slug(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "", text)


def base_username(first: str, last: str) -> str:
    parts = [p for p in (_slug(first), _slug(last)) if p]
    return (".".join(parts) or "student")[: MAX_LEN - 4]


async def taken_like(session: AsyncSession, base: str) -> set[str]:
    """Usernames already used that start with ``base`` (lower-cased)."""
    rows = (await session.execute(select(func.lower(User.username)).where(
        func.lower(User.username).like(base.replace("%", "").replace("_", "\\_") + "%")))).scalars()
    return {r for r in rows if r}


def first_free(base: str, taken: set[str]) -> str:
    if base not in taken:
        return base
    n = 2
    while f"{base}{n}" in taken:
        n += 1
    return f"{base}{n}"


async def new_username(session: AsyncSession, first: str, last: str, reserved: set[str] | None = None) -> str:
    """A free username for this name; ``reserved`` holds the ones already given in the same batch."""
    base = base_username(first, last)
    return first_free(base, await taken_like(session, base) | (reserved or set()))
