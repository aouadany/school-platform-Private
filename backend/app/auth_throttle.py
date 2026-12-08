"""Failed-password throttle, shared by every door that checks a password (owner 2026-10-19).

Five doors check the same password: ``POST /api/auth/login``, ``/api/auth/change-password`` and the
four redemption flows that attach a code to an EXISTING account (``app/codes/redemption.py``). A
limit on one door alone would leave the other four open, so they share two buckets:

- ``pw:account`` — failed checks per account (lower-cased e-mail), ``AUTH_RATE_ACCOUNT_LIMIT``;
- ``pw:ip`` — failed checks per source IP, ``AUTH_RATE_IP_LIMIT`` (high: a school sits behind one
  NAT address).

Both in fixed windows of ``AUTH_RATE_WINDOW_MINUTES``. Only FAILURES count, so a classroom signing
in correctly never trips anything.

**Reserve, then release.** An attempt first *reserves* a slot in both buckets — one atomic
``INSERT .. ON CONFLICT DO UPDATE .. WHERE count < limit`` each, in one short transaction — and only
then is the password hash checked; a correct password gives the slots back (:func:`release`). So a
blocked attempt costs no argon2 work, and parallel guesses can never exceed the limit (a
check-then-count design lets every request in flight pass the check before any of them counts).
An attempt that dies between the two (an unexpected error) stays counted: fail safe.

The counters use their OWN connection and commit at once. They must not ride on the caller's
transaction: the redemption flows hold the code row ``FOR UPDATE`` until their own commit, and a
commit here would release that lock early.

An unknown e-mail is counted exactly like a known one — the 429 must not tell an attacker which
addresses have accounts. Keys are stored as SHA-256 hashes, never the raw e-mail or IP.

Code redemption keeps its OWN per-IP limit on invalid codes (``redemption.MAX_FAILED_ATTEMPTS_PER_IP``);
this module is only about passwords.
"""

from __future__ import annotations

import hashlib
import math
import os
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, update
from sqlalchemy.dialects.postgresql import insert

from app.db import AsyncSessionLocal
from app.models import AuthRateLimit

BUCKET_ACCOUNT = "pw:account"
BUCKET_IP = "pw:ip"

WINDOW = timedelta(minutes=int(os.environ.get("AUTH_RATE_WINDOW_MINUTES", "15")))
ACCOUNT_LIMIT = int(os.environ.get("AUTH_RATE_ACCOUNT_LIMIT", "10"))
IP_LIMIT = int(os.environ.get("AUTH_RATE_IP_LIMIT", "100"))

# Rows are useless once their window has passed; roughly one reservation in a hundred sweeps them.
_PURGE_AFTER = timedelta(days=1)
_PURGE_PROBABILITY = 0.01

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


class Throttled(Exception):
    """Too many failed password checks for this account or this IP. ``retry_after`` is the number
    of seconds until the current window ends (for the ``Retry-After`` header)."""

    def __init__(self, retry_after: int) -> None:
        super().__init__(f"throttled; retry after {retry_after}s")
        self.retry_after = retry_after


@dataclass(frozen=True)
class Reservation:
    """The slots one attempt holds; hand it back to :func:`release` when the password was right."""

    window_start: datetime
    keys: tuple[tuple[str, str], ...]


def key_hash(value: str) -> str:
    return hashlib.sha256(value.strip().lower().encode("utf-8")).hexdigest()


def window_start(now: datetime) -> datetime:
    width = WINDOW.total_seconds()
    return _EPOCH + timedelta(seconds=math.floor((now - _EPOCH).total_seconds() / width) * width)


def _limits(scope: str = "pw") -> tuple[tuple[str, int], ...]:
    # Read at call time, so tests can lower them with monkeypatch. Another scope (join codes, group 4b) has its own
    # two buckets with the same limits, so wrong codes never use up anyone's password attempts.
    return ((f"{scope}:account", ACCOUNT_LIMIT), (f"{scope}:ip", IP_LIMIT))


async def reserve(*, email: str, ip: str, now: datetime | None = None, scope: str = "pw") -> Reservation:
    """Take one slot in the account and IP buckets, or raise :class:`Throttled` and take none."""
    now = now or datetime.now(timezone.utc)
    start = window_start(now)
    idents = {f"{scope}:account": key_hash(email), f"{scope}:ip": key_hash(ip or "unknown")}
    async with AsyncSessionLocal() as s:
        # Always the same bucket order, so two reservations can never deadlock on each other's rows.
        for bucket, limit in _limits(scope):
            table = AuthRateLimit.__table__
            stmt = (
                insert(table)
                .values(bucket=bucket, key_hash=idents[bucket], window_start=start, count=1)
                .on_conflict_do_update(
                    index_elements=["bucket", "key_hash", "window_start"],
                    set_={"count": table.c.count + 1},
                    where=table.c.count < limit,
                )
                .returning(table.c.count)
            )
            if (await s.execute(stmt)).scalar_one_or_none() is None:
                await s.rollback()  # undo the slot already taken in an earlier bucket
                raise Throttled(retry_after=max(1, math.ceil((start + WINDOW - now).total_seconds())))
        if random.random() < _PURGE_PROBABILITY:
            await purge(s, now)
        await s.commit()
    return Reservation(window_start=start, keys=tuple(idents.items()))


async def release(reservation: Reservation) -> None:
    """Give the slots back: the password was right, so this attempt is not a failure."""
    async with AsyncSessionLocal() as s:
        for bucket, key in reservation.keys:
            await s.execute(
                update(AuthRateLimit)
                .where(
                    AuthRateLimit.bucket == bucket,
                    AuthRateLimit.key_hash == key,
                    AuthRateLimit.window_start == reservation.window_start,
                    AuthRateLimit.count > 0,
                )
                .values(count=AuthRateLimit.count - 1)
            )
        await s.commit()


async def purge(session, now: datetime) -> None:
    await session.execute(
        delete(AuthRateLimit).where(AuthRateLimit.window_start < now - _PURGE_AFTER)
    )
