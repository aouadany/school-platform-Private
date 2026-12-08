"""Auth endpoints: password login -> JWT, the current-user probe, the refresh/logout flow and change-password.
Source: learnstick e820849e backend/app/api/auth.py, adapted (no schools, no SSO, no role switching yet).

The access token is a short-lived JWT bound to a rotating refresh session (app/sessions.py) by its ``sid`` claim. EVERY
login opens a session; "remember me" decides only whether the cookie is persistent. ``/refresh`` trades the cookie for a
fresh access token (rotating the secret, keeping the session); ``/logout`` revokes the session. Neither carries a role
guard: both must work when the access token is already dead, so they are in the reviewed public list.
"""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import auth_throttle, password_history, roles, sessions
from app.api.errors import CodedError
from app.api.request_meta import client_ip
from app.api.schemas import ChangePasswordIn, LoginIn, MeOut, MyLanguageIn, MyNameIn, TokenOut
from app.api.security import (
    create_access_token,
    get_current_user,
    hash_password,
    optional_session_claim,
    verify_password,
)
from app.api.session_cookie import clear_refresh_cookie, read_refresh_cookie, set_refresh_cookie
from app.db import get_session
from app.api.schools import school_out
from app.models import Membership, School, User

router = APIRouter(prefix="/api/auth", tags=["auth"])

_INVALID_SESSION = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="no valid session")


def _invalid_session_clearing_cookie() -> JSONResponse:
    """The 401 for a refused refresh, WITH the cookie deletion on it (raising after clearing would drop the deletion)."""
    resp = JSONResponse(status_code=status.HTTP_401_UNAUTHORIZED, content={"detail": "no valid session"})
    clear_refresh_cookie(resp)
    return resp


def too_many_attempts(exc: auth_throttle.Throttled) -> HTTPException:
    """The 429 every password door returns once a limit is reached: the same for a known or an unknown e-mail."""
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="too many attempts; please wait and try again",
        headers={"Retry-After": str(exc.retry_after)},
    )


@router.post("/login", response_model=TokenOut)
async def login(
    body: LoginIn,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> TokenOut:
    # Throttle first: a blocked attempt costs no password-hash work, and an unknown e-mail is counted like a known one.
    try:
        slot = await auth_throttle.reserve(email=body.email, ip=client_ip(request))
    except auth_throttle.Throttled as exc:
        raise too_many_attempts(exc)
    # The field takes an email or a username, in any capitals. A username may itself be an email address: an ident with
    # "@" that is no account's email is tried as a username. Sign-in names one account or none.
    ident = body.email.strip().lower()
    hits: list[User] = []
    if "@" in ident:
        hits = list((await session.execute(select(User).where(func.lower(User.email) == ident).limit(2))).scalars())
    if not hits:
        hits = list((await session.execute(select(User).where(func.lower(User.username) == ident).limit(2))).scalars())
    user = hits[0] if len(hits) == 1 else None
    # Same error whether the email is unknown or the password is wrong (no user enumeration).
    if user is None or not verify_password(user.password_hash, body.password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid email or password")
    await auth_throttle.release(slot)
    if not user.active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="account is deactivated")
    # A temporary password works within its 7 days until the person has actually chosen a new one. Every sign-in with it
    # is sent to "Choose a new password"; closing that screen does not use it up.
    if user.must_change_password and user.temp_password_expires_at is not None:
        now = datetime.now(timezone.utc)
        if now > user.temp_password_expires_at:
            raise CodedError(status.HTTP_403_FORBIDDEN, "temporary_password_expired",
                             "this temporary password has expired: ask for a new one")
        if user.temp_password_used_at is None:
            user.temp_password_used_at = now
    now = datetime.now(timezone.utc)
    raw, row = await sessions.open_exclusive(
        session, user_id=user.id, single_session=await roles.is_student_only(session, user), now=now,
        user_agent=request.headers.get("user-agent"), ip=client_ip(request), persistent=body.remember_me,
    )
    await session.commit()
    return session_token_out(response, user, row, raw)


def session_token_out(response: Response, user: User, row, raw: str) -> TokenOut:
    """The sign-in response for a freshly opened or rotated session. The refresh token always goes into the HttpOnly
    cookie: persistent for a remembered session, a browser-session cookie for a short one."""
    set_refresh_cookie(response, raw, persistent=sessions.is_persistent(row))
    return TokenOut(access_token=create_access_token(user, session_id=row.id),
                    idle_timeout_seconds=sessions.idle_timeout_seconds(row))


@router.post("/refresh", response_model=TokenOut)
async def refresh(request: Request, response: Response, session: AsyncSession = Depends(get_session)) -> TokenOut:
    """Trade the refresh cookie for a fresh access token, rotating the secret. Any failure clears the cookie and returns
    401 so the client falls back to the login screen."""
    raw = read_refresh_cookie(request)
    if not raw:
        raise _INVALID_SESSION
    now = datetime.now(timezone.utc)
    try:
        row, is_current = await sessions.resolve(session, raw, now=now)
    except sessions.SessionInvalid:
        await session.commit()  # resolve may have revoked the session (reuse detection): persist that
        return _invalid_session_clearing_cookie()
    user = await session.get(User, row.user_id)
    if user is None or not user.active:
        await sessions.revoke(session, row, now=now)
        await session.commit()
        return _invalid_session_clearing_cookie()
    if is_current:
        new_raw = await sessions.rotate(session, row, now=now)
        await session.commit()
        # Same session, rotated secret: rotation is not a new sign-in and must not evict the account's own session.
        return session_token_out(response, user, row, new_raw)
    sessions.touch(row, now=now)  # in-grace previous secret: do not rotate again
    await session.commit()
    return TokenOut(access_token=create_access_token(user, session_id=row.id),
                    idle_timeout_seconds=sessions.idle_timeout_seconds(row))


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
    claim: tuple[uuid.UUID, uuid.UUID] | None = Depends(optional_session_claim),
) -> dict[str, bool]:
    """Revoke this device's session and clear the cookie. Idempotent. The session is found by the refresh cookie and/or
    the access token's ``sid`` (a login without "remember me" has no cookie to identify it). Only THIS session ends."""
    now = datetime.now(timezone.utc)
    raw = read_refresh_cookie(request)
    if raw:
        try:
            row, _ = await sessions.resolve(session, raw, now=now)
            await sessions.revoke(session, row, now=now)
        except sessions.SessionInvalid:
            pass
    if claim is not None:
        user_id, session_id = claim
        # Ownership is checked against the subject of the SAME signed token that supplied the id.
        await sessions.revoke_by_id(session, session_id=session_id, user_id=user_id, now=now)
    await session.commit()
    clear_refresh_cookie(response)
    return {"ok": True}


async def _me_out(session: AsyncSession, user: User) -> MeOut:
    school_roles = (await roles.summaries(session, [user.id]))[user.id]
    mine: dict = {}
    for sid, role in await session.execute(select(Membership.school_id, Membership.role).where(Membership.user_id == user.id)):
        mine.setdefault(sid, set()).add(role)
    schools = []
    for school in (await session.execute(select(School).where(School.id.in_(mine), School.active.is_(True))
                                         .order_by(School.name, School.id))).scalars():
        schools.append(await school_out(session, school, mine[school.id]))
    return MeOut(id=user.id, email=user.email, role=user.role, school_roles=school_roles, schools=schools,
                 display_name=user.display_name,
                 first_name=user.first_name, last_name=user.last_name, username=user.username,
                 email_unverified=user.email_unverified, must_change_password=user.must_change_password,
                 language=user.language)


@router.get("/me", response_model=MeOut)
async def me(user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> MeOut:
    return await _me_out(session, user)


@router.patch("/me/name", response_model=MeOut)
async def update_my_name(body: MyNameIn, user: User = Depends(get_current_user),
                         session: AsyncSession = Depends(get_session)) -> MeOut:
    """Staff edit their own first and family name on My account. A student cannot (their school admin does). Nobody
    edits their own email or username here."""
    if await roles.is_student_only(session, user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ask your school admin to change your name")
    user.first_name, user.last_name = body.first_name.strip(), body.last_name.strip() or None
    user.display_name = " ".join(x for x in (user.first_name, user.last_name) if x)
    await session.commit()
    await session.refresh(user)
    return await _me_out(session, user)


@router.patch("/me/language", response_model=MeOut)
async def update_my_language(body: MyLanguageIn, user: User = Depends(get_current_user),
                             session: AsyncSession = Depends(get_session)) -> MeOut:
    """Remember the interface language this person chose, so any device they sign in on shows it. Arabic may be saved only
    by someone who can be offered it (the owner, or a person with a school that turned Arabic on)."""
    out = await _me_out(session, user)
    if body.language == "ar" and user.role != "owner" and not any(s.arabic_enabled for s in out.schools):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Arabic is not offered to you")
    user.language = body.language
    await session.commit()
    out.language = body.language
    return out


@router.post("/change-password")
async def change_password(
    body: ChangePasswordIn,
    request: Request,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, bool]:
    """Self-service password change: the account acting on ITSELF, so it must prove the current password.

    400, not 401, on a wrong current password: the caller IS authenticated, and the client's 401 handling would misread a
    typo as the session having ended. Throttled like login, in the SAME account bucket."""
    try:
        slot = await auth_throttle.reserve(email=user.email or user.username or "", ip=client_ip(request))
    except auth_throttle.Throttled as exc:
        raise too_many_attempts(exc)
    if not verify_password(user.password_hash, body.current_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="current password is incorrect")
    await auth_throttle.release(slot)
    password_history.record(session, user_id=user.id, actor_id=user.id,
                            kind="first_sign_in_change" if user.must_change_password else "own_change")
    user.password_hash = hash_password(body.new_password)
    # The account has now chosen its own password: whatever an admin minted it with no longer applies.
    user.must_change_password = False
    user.temp_password_expires_at = user.temp_password_used_at = user.temp_password_issued_at = None
    await session.commit()
    return {"ok": True}
