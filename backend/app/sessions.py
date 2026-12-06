"""Refresh-session lifecycle: issue, resolve (verify), rotate, revoke (persistent-login chunk).

The one module that knows the refresh-token wire format and the rotation / reuse-detection rules.
No HTTP, no cookies — the endpoint layer (``app/api/auth.py``) translates these to Set-Cookie and
status codes. Pure-ish: every function takes ``now`` explicitly (deterministic, testable).

Token wire format: ``"{session_id.hex}.{secret}"``. The id finds the row (no global hash scan) and
lets us distinguish a *superseded token for a known session* (replay → revoke) from random junk
(just invalid). Only the secret's SHA-256 is stored — never the secret itself.
"""

import hashlib
import os
import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Session

# Lifetime rails (owner-decided): a session dies at the earlier of the absolute cap or the idle
# window. Tunable; kept here as module constants so the numbers are auditable in one place.
REFRESH_ABSOLUTE_TTL = timedelta(days=30)
REFRESH_IDLE_TTL = timedelta(days=14)
# How long the immediately-previous secret stays acceptable after a rotation — long enough to
# absorb a concurrent-tab refresh race (all tabs share one cookie), short enough that a stolen
# just-rotated token is useless almost immediately.
PREV_TOKEN_GRACE = timedelta(seconds=30)

# A session opened WITHOUT "keep me signed in" (owner decision 2026-10-19). It used to have no refresh
# path at all, so it died with its 15-minute access token: a teacher reviewing a quiz or a student
# mid-attempt was bounced to the login screen while working. Now it is refreshable, but SHORT: it ends
# after ``SHORT_SESSION_IDLE_TTL`` without a refresh (the client refreshes only while the person is
# active, and warns before the end) and at the latest ``SHORT_SESSION_ABSOLUTE_TTL`` after sign-in.
# Its refresh token is an HttpOnly BROWSER-SESSION cookie (no Max-Age), so closing the browser ends it
# client-side, and the server ends it after the idle window regardless (owner decision 2026-10-19).
SHORT_SESSION_IDLE_TTL = timedelta(minutes=int(os.environ.get("AUTH_SESSION_IDLE_MINUTES", "30")))
SHORT_SESSION_ABSOLUTE_TTL = timedelta(hours=int(os.environ.get("AUTH_SESSION_MAX_HOURS", "12")))
# Persistence is DERIVED from the row's own absolute window (no column, no migration): a remembered
# session is issued for REFRESH_ABSOLUTE_TTL (30 days), a short one for at most a day.
_PERSISTENT_IF_LONGER_THAN = timedelta(days=1)

# Why a session was ended. Stamped on the row (never inferred later) so the evicted client can be
# told which of these happened — "you were signed in somewhere else" and "you logged out" are the
# same 401 on the wire and completely different facts to the person reading the screen.
REASON_LOGOUT = "logout"
REASON_REUSE = "reuse_detected"
REASON_SUPERSEDED = "superseded"

# Roles held to ONE live session at a time (the anti-credential-sharing rule). Signing in evicts the
# account's other sessions rather than refusing the new login: a refused login strands the legitimate
# user behind a school-admin support request, while eviction is self-service — and the eviction
# NOTICE is the actual deterrent, since two people sharing an account keep visibly logging each
# other out.
#
# Deliberately NOT the admin roles: an owner/school admin working from a desktop and a
# laptop is ordinary, and they are not the sharing risk this rule exists for.
SINGLE_SESSION_ROLES: frozenset[str] = frozenset({"teacher", "student", "parent"})


class SessionError(Exception):
    """Base for refresh-session failures."""


class SessionInvalid(SessionError):
    """Unknown / malformed / expired / revoked — reported to the client as a plain 401."""


class SessionReuse(SessionInvalid):
    """A superseded secret was replayed for a still-live session (theft tripwire). The whole
    session is revoked as a side effect. Subclasses SessionInvalid so callers that only care about
    'not usable' need no extra branch."""


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def _new_secret() -> str:
    return secrets.token_urlsafe(32)  # 256-bit opaque secret


def _format_token(session_id: uuid.UUID, secret: str) -> str:
    return f"{session_id.hex}.{secret}"


def _parse_token(raw: str) -> tuple[uuid.UUID, str] | None:
    parts = raw.split(".", 1)
    if len(parts) != 2 or not parts[1]:
        return None
    try:
        return uuid.UUID(hex=parts[0]), parts[1]
    except ValueError:
        return None


def is_live(row: Session, now: datetime) -> bool:
    """The single liveness predicate for a session row: not revoked, inside the absolute cap, and
    inside the idle window.

    Public because ``app/api/security.py`` consults it on every bearer-authenticated request (the
    single-active-session policy binds an access token to its session). Two callers, one predicate —
    a second copy of these three conditions is how "revoked" starts meaning different things to the
    refresh path and the request path."""
    return (
        row.revoked_at is None
        and now <= row.expires_at
        and now <= row.last_used_at + idle_ttl(row)
    )


def is_persistent(row: Session) -> bool:
    """Whether this is a "keep me signed in" session (cookie, long idle window) rather than a short
    one (body token, ``SHORT_SESSION_IDLE_TTL``). Read off the absolute window it was issued with."""
    return row.expires_at - row.created_at > _PERSISTENT_IF_LONGER_THAN


def idle_ttl(row: Session) -> timedelta:
    return REFRESH_IDLE_TTL if is_persistent(row) else SHORT_SESSION_IDLE_TTL


def idle_timeout_seconds(row: Session) -> int | None:
    """What the client is told: the idle window it must keep alive and warn about, or None for a
    remembered session (long-lived; no warning)."""
    return None if is_persistent(row) else int(SHORT_SESSION_IDLE_TTL.total_seconds())


async def issue(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    now: datetime,
    user_agent: str | None,
    ip: str | None,
    persistent: bool = True,
) -> tuple[str, Session]:
    """Open a new session for a user (login / opt-in code redemption). Returns
    ``(raw_refresh_token, row)``; the caller commits and sets the cookie. The raw token is returned
    once, here — it is never recoverable from the row (only its hash is stored)."""
    secret = _new_secret()
    row = Session(
        id=uuid.uuid4(),
        user_id=user_id,
        secret_hash=_hash(secret),
        # Explicit (not the server default) so the absolute window that encodes persistence is exact,
        # including under a test's injected clock.
        created_at=now,
        last_used_at=now,
        expires_at=now + (REFRESH_ABSOLUTE_TTL if persistent else SHORT_SESSION_ABSOLUTE_TTL),
        user_agent=user_agent,
        ip=ip,
    )
    session.add(row)
    return _format_token(row.id, secret), row


async def open_exclusive(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    role: str,
    now: datetime,
    user_agent: str | None,
    ip: str | None,
    persistent: bool = True,
) -> tuple[str, Session]:
    """:func:`issue`, first evicting the account's other live sessions when ``role`` is held to one.

    The single place the single-session policy is applied, because it has two entry points (password
    login and code redemption) and a policy enforced at one of them is not a policy. Revoke-then-issue
    in that order, inside the caller's transaction, so there is never an instant where two sessions
    for the same account are live.

    A user whose role is unmetered keeps the previous behaviour exactly: a new session alongside the
    old ones."""
    if role in SINGLE_SESSION_ROLES:
        await revoke_all_for_user(session, user_id=user_id, now=now, reason=REASON_SUPERSEDED)
    return await issue(
        session, user_id=user_id, now=now, user_agent=user_agent, ip=ip, persistent=persistent
    )


async def resolve(
    session: AsyncSession, raw: str, *, now: datetime
) -> tuple[Session, bool]:
    """Verify a presented refresh token. Returns ``(row, is_current)`` — ``is_current`` False means
    the (in-grace) previous secret matched, so the caller should NOT rotate again. Raises
    :class:`SessionInvalid` for unknown/expired/revoked, or :class:`SessionReuse` (having revoked
    the session) when a superseded secret is replayed for a still-live session."""
    parsed = _parse_token(raw)
    if parsed is None:
        raise SessionInvalid()
    session_id, secret = parsed
    row = await session.get(Session, session_id)
    if row is None or not is_live(row, now):
        raise SessionInvalid()
    h = _hash(secret)
    if h == row.secret_hash:
        return row, True
    if (
        row.prev_secret_hash is not None
        and h == row.prev_secret_hash
        and row.rotated_at is not None
        and now - row.rotated_at <= PREV_TOKEN_GRACE
    ):
        return row, False
    # A known, live session but a secret that is neither current nor the in-grace previous one =
    # a replay of a rotated-away token. Fail safe: kill the session so neither party can refresh.
    row.revoked_at = now
    row.revoked_reason = REASON_REUSE
    raise SessionReuse()


async def rotate(session: AsyncSession, row: Session, *, now: datetime) -> str:
    """Rotate the session's secret (called after a current-secret match). Returns the new raw token;
    the caller commits and sets the cookie. Idle window resets (``last_used_at``); the absolute
    ``expires_at`` is never extended."""
    new_secret = _new_secret()
    row.prev_secret_hash = row.secret_hash
    row.secret_hash = _hash(new_secret)
    row.rotated_at = now
    row.last_used_at = now
    return _format_token(row.id, new_secret)


def touch(row: Session, *, now: datetime) -> None:
    """Mark activity without rotating (the in-grace previous-secret path)."""
    row.last_used_at = now


async def revoke(
    session: AsyncSession, row: Session, *, now: datetime, reason: str = REASON_LOGOUT
) -> None:
    """End a single session (explicit logout). Idempotent — revoking twice keeps the first reason,
    which is the true one (a session ends once)."""
    if row.revoked_at is None:
        row.revoked_at = now
        row.revoked_reason = reason


async def revoke_by_id(
    session: AsyncSession,
    *,
    session_id: uuid.UUID,
    user_id: uuid.UUID,
    now: datetime,
    reason: str = REASON_LOGOUT,
) -> bool:
    """Revoke one session by id, but ONLY if it belongs to ``user_id``. Returns whether it did.

    For logging out a session identified by an access token's ``sid`` rather than by the refresh
    cookie — the case where a login never dropped a cookie ("remember me" off) and so had nothing
    logout could previously identify.

    The ownership check is not a formality. ``/logout`` is deliberately unauthenticated (it must work
    with a dead cookie), so it takes an id supplied by the caller; without matching it against the
    token's own subject, a valid token for one account would be able to end another account's
    session. The caller must only pass a ``user_id`` that came from the SAME signed token as
    ``session_id``."""
    row = await session.get(Session, session_id)
    if row is None or row.user_id != user_id:
        return False
    await revoke(session, row, now=now, reason=reason)
    return True


async def revoke_all_for_user(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    now: datetime,
    reason: str = REASON_LOGOUT,
) -> int:
    """End every live session for a user ("log out everywhere" / forced logout). Returns the count
    revoked. The caller commits.

    ``reason`` is stamped on each row so the evicted device can be told WHY it was signed out —
    ``REASON_SUPERSEDED`` (someone signed in elsewhere) reads very differently to the user than an
    ordinary logout, and only the row knows which happened."""
    result = await session.execute(
        update(Session)
        .where(Session.user_id == user_id, Session.revoked_at.is_(None))
        .values(revoked_at=now, revoked_reason=reason)
    )
    return result.rowcount or 0
