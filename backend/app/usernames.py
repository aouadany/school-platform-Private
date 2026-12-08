"""Usernames for students without an email (owner 2026-11-06, migration 0150).

A username is first.last in plain lowercase letters (accents dropped, other characters removed), plus a number when it
is taken: rami.haddad, rami.haddad2, ... It is unique across the platform (sign-in has no school field), compared
case-insensitively. The account's email is then NULL (owner 2026-12-06: no placeholder addresses); the database requires
an email or a username on every account.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import unicodedata

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User

MAX_LEN = 40


# A username given in the import (owner 2026-11-09): 3 to 40 of a-z 0-9 . _ -, starting with a letter or digit.
_VALID = re.compile(r"^[a-z0-9][a-z0-9._-]{2,39}$")
# Owner 2026-12-04 (team feedback item 1): a username may also be an email address (lower case, at most 254).
_EMAIL_SHAPED = re.compile(r"^[a-z0-9._%+'-]+@[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$")
# A real email (owner 2026-12-04, Join): something@domain.tld, no spaces, one "@".
_REAL_EMAIL = re.compile(r"^[^@\s]+@[^@\s.]+(\.[^@\s.]+)*\.[^@\s.]{2,}$")


def valid(username: str) -> bool:
    if "@" in username:
        return len(username) <= 254 and bool(_EMAIL_SHAPED.match(username))
    return bool(_VALID.match(username))


def is_real_email(email: str | None) -> bool:
    """Has "@" and a domain with a dot."""
    return bool(_REAL_EMAIL.match((email or "").strip().lower()))


async def sign_in_taken(session: AsyncSession, name: str, exclude_id=None) -> bool:
    """Owner 2026-12-04: what a person signs in with must name one account. A username is taken when another account
    already has it as its username OR as its email (any capitals), so "rami@school.com" can never be both."""
    name = (name or "").strip().lower()
    stmt = select(User.id).where((func.lower(User.username) == name) | (func.lower(User.email) == name))
    if exclude_id is not None:
        stmt = stmt.where(User.id != exclude_id)
    return (await session.execute(stmt.limit(1))).first() is not None


# Arabic letters to Latin (a simple table, no short vowels: ليلى -> lyla, الحسن -> alhsn). Marks (fatha, kasra, shadda...)
# and the tatweel are dropped. Other scripts are not transliterated.
_ARABIC = {
    "ا": "a", "أ": "a", "إ": "i", "آ": "a", "ٱ": "a", "ء": "", "ب": "b", "ت": "t", "ث": "th", "ج": "j", "ح": "h",
    "خ": "kh", "د": "d", "ذ": "dh", "ر": "r", "ز": "z", "س": "s", "ش": "sh", "ص": "s", "ض": "d", "ط": "t", "ظ": "z",
    "ع": "a", "غ": "gh", "ف": "f", "ق": "q", "ك": "k", "ل": "l", "م": "m", "ن": "n", "ه": "h", "و": "w", "ي": "y",
    "ى": "a", "ة": "a", "ئ": "y", "ؤ": "w", "پ": "p", "چ": "ch", "ڤ": "v", "گ": "g",
}
# Latin letters that do not break down into a letter and an accent.
_LATIN = {"œ": "oe", "æ": "ae", "ø": "o", "ß": "ss", "đ": "d", "ł": "l", "ð": "d", "þ": "th"}


def _slug(text: str) -> str:
    text = "".join(_ARABIC.get(ch, ch) for ch in text.lower())
    text = unicodedata.normalize("NFKD", text)
    text = "".join(_LATIN.get(ch, ch) for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "", text)


def base_username(first: str, last: str, salt: str | None = None) -> str:
    """first.last in plain lowercase Latin letters (accents dropped, Arabic transliterated). When nothing usable is left
    (a name in another script) it is "student" plus 4 digits, never plain "student": random, or, given a ``salt``, fixed
    by it (so a preview and the later import make the same name)."""
    parts = [p for p in (_slug(first), _slug(last)) if p]
    if not parts:
        digits = int(hashlib.sha256((salt or "").encode()).hexdigest(), 16) % 10000 if salt is not None else secrets.randbelow(10000)
        return f"student{digits:04d}"
    return ".".join(parts)[: MAX_LEN - 4]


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


async def new_username(session: AsyncSession, first: str, last: str, reserved: set[str] | None = None,
                       salt: str | None = None) -> str:
    """A free username for this name; ``reserved`` holds the ones already given in the same batch."""
    base = base_username(first, last, salt)
    return first_free(base, await taken_like(session, base) | (reserved or set()))
