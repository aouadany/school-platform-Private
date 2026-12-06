"""Sign-in security: argon2 password hashing, short-lived JWT access tokens bound to a refresh session, and the role
guards. Source: learnstick e820849e backend/app/api/security.py, adapted: this project's six roles, SECRET_KEY instead of
JWT_SECRET, no school/publisher scoping yet (schools arrive in group 3).

Guards: ``require_owner`` is an exact match. ``require_roles(...)`` allows exactly the roles named (a higher role does
NOT automatically reach a lower surface: say who may in the route). Every route that is not in the reviewed public list
(tests/test_route_guard_coverage.py) must carry one of these or ``get_current_user``."""

import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import roles as app_roles
from app import sessions
from app.db import get_session
from app.models import Session as SessionRow
from app.models import User

_ALGORITHM = "HS256"
# Access tokens are short-lived: a leaked one is useless within minutes, and the refresh cookie silently re-mints them.
_TOKEN_TTL = timedelta(minutes=int(os.environ.get("ACCESS_TOKEN_TTL_MINUTES", "15")))
_ph = PasswordHasher()

# Auto-error off so a missing header yields our own 401.
_bearer = HTTPBearer(auto_error=False)


@lru_cache
def _jwt_secret() -> str:
    secret = os.environ.get("SECRET_KEY")
    if not secret:
        raise RuntimeError("SECRET_KEY is not set")
    return secret


def hash_password(password: str) -> str:
    # Never store a hash of the empty password.
    if not password:
        raise ValueError("refusing to hash an empty password")
    return _ph.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    # NULL means no password was ever set, so no password can verify (checked before argon2 sees it).
    if password_hash is None:
        return False
    # An empty password never verifies, whatever the stored hash.
    if not password:
        return False
    try:
        return _ph.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def generate_temp_password() -> str:
    """One-time password for admin-created users (~12 URL-safe characters)."""
    return secrets.token_urlsafe(9)


# Length only, no composition rules: uppercase/digit/symbol requirements push people toward predictable substitutions
# and reject strong passphrases. Applied where a password is SET; the login field is intentionally unconstrained.
MIN_PASSWORD_LENGTH = 10

TEMP_PASSWORD_DAYS = 7


def temp_password_fields(now: datetime | None = None) -> dict:
    """ONE rule for every temporary password, whoever hands it out: it works within 7 days until the person has chosen a
    new password, and every sign-in with it must choose one. The fields to set on the account."""
    now = now or datetime.now(timezone.utc)
    return dict(must_change_password=True, temp_password_issued_at=now, temp_password_used_at=None,
                temp_password_expires_at=now + timedelta(days=TEMP_PASSWORD_DAYS))


def create_access_token(user: User, *, session_id: uuid.UUID | None = None) -> str:
    """Mint a short-lived access token. ``session_id`` binds it to a refresh session, which makes revocation immediate."""
    now = datetime.now(timezone.utc)
    # Only the platform level ("owner" | "user"): school roles are looked up per request, never trusted from a token.
    payload = {"sub": str(user.id), "role": user.role, "iat": now, "exp": now + _TOKEN_TTL}
    if session_id is not None:
        payload["sid"] = str(session_id)
    return jwt.encode(payload, _jwt_secret(), algorithm=_ALGORITHM)


def _decode_token(token: str) -> dict:
    try:
        # verify_iat=False: iat is informational (exp enforces expiry); validating it makes auth fragile to clock skew.
        return jwt.decode(token, _jwt_secret(), algorithms=[_ALGORITHM], leeway=30, options={"verify_iat": False})
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid or expired token") from exc


def session_claim_from_token(token: str | None) -> tuple[uuid.UUID, uuid.UUID] | None:
    """``(user_id, session_id)`` a bearer token vouches for, or None. Never raises (logout is idempotent). An EXPIRED
    token is refused, so a stale copy cannot end its victim's current session."""
    if not token:
        return None
    try:
        payload = _decode_token(token)
    except HTTPException:
        return None
    sid = payload.get("sid")
    if sid is None:
        return None
    try:
        return uuid.UUID(str(payload.get("sub", ""))), uuid.UUID(str(sid))
    except ValueError:
        return None


async def optional_session_claim(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> tuple[uuid.UUID, uuid.UUID] | None:
    return session_claim_from_token(creds.credentials if creds else None)


# The 401 an evicted device gets: distinguishable so the client can say "this account signed in somewhere else".
SESSION_SUPERSEDED_DETAIL = "session superseded"
SESSION_ENDED_DETAIL = "session is no longer active"


async def _assert_session_live(session: AsyncSession, payload: dict, user: User) -> None:
    """Refuse a token whose bound session has ended. A token with no ``sid`` is accepted only because every token the app
    mints carries one, and minting any token needs SECRET_KEY. The session must also belong to the token's subject."""
    sid_raw = payload.get("sid")
    if sid_raw is None:
        return
    try:
        sid = uuid.UUID(str(sid_raw))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="malformed token session") from exc
    row = await session.get(SessionRow, sid)
    now = datetime.now(timezone.utc)
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=SESSION_ENDED_DETAIL)
    if not sessions.is_live(row, now):
        detail = SESSION_SUPERSEDED_DETAIL if row.revoked_reason == sessions.REASON_SUPERSEDED else SESSION_ENDED_DETAIL
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


async def get_current_user_optional(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: AsyncSession = Depends(get_session),
) -> User | None:
    """The authenticated user, or None when NO bearer token was presented. A token that IS present but bad still raises."""
    if creds is None:
        return None
    payload = _decode_token(creds.credentials)
    try:
        user_id = uuid.UUID(payload.get("sub", ""))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="malformed token subject") from exc
    user = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="user no longer exists")
    # A deactivated account stops working at once, even with an already-issued token.
    if not user.active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="account is deactivated")
    await _assert_session_live(session, payload, user)
    return user


async def get_current_user(user: User | None = Depends(get_current_user_optional)) -> User:
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="missing bearer token")
    return user


# Route names (not path strings), so a route mounted under a different prefix later does not fall out of the list.
_PASSWORD_CHANGE_ALLOWLIST = frozenset({"me", "logout", "change_password", "health"})


async def enforce_password_change_required(
    request: Request,
    user: User | None = Depends(get_current_user_optional),
) -> None:
    """App-wide guard: an account that must change its password may do nothing else until it has. 403, not 401: the
    caller IS authenticated, and a 401 would send the client down its refresh-then-sign-out path."""
    if user is None or not user.must_change_password:
        return
    route_name = getattr(request.scope.get("route"), "name", None)
    if route_name in _PASSWORD_CHANGE_ALLOWLIST:
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="password_change_required")


def require_roles(*roles: str):
    """Guard factory: the caller must hold at least one of ``roles`` (school roles from memberships, "parent" from
    parent_links). The owner is not automatically included: use require_owner, or name the role."""
    allowed = frozenset(roles)

    async def _guard(user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> User:
        if not (await app_roles.held_roles(session, user)) & allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"role required: {', '.join(sorted(allowed))}")
        return user

    _guard.__name__ = "require_" + "_or_".join(sorted(allowed))
    return _guard


async def require_owner(user: User = Depends(get_current_user)) -> User:
    """Gate: the platform owner ONLY. Exact match: nobody below the owner, ever."""
    if user.role != "owner":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="owner role required")
    return user


require_parent = require_roles("parent")
require_student = require_roles("student")
require_teacher = require_roles("teacher")
