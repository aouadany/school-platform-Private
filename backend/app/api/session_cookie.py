"""The refresh-token cookie: one place that knows its name and attributes (persistent-login chunk).

Attributes are env-driven so a single code path serves both topologies (never hard-coded literals,
which is where dev/prod cookie divergence bugs hide):

- ``HttpOnly`` always — the refresh token must be unreadable by JS (XSS can't lift it).
- ``Secure`` from ``SESSION_COOKIE_SECURE`` (default true; prod HTTPS). Dev over plain http sets it
  false so the cookie isn't silently dropped.
- ``SameSite`` from ``SESSION_COOKIE_SAMESITE`` (default ``lax``). Prod is same-origin (Caddy) and
  dev is same-origin behind the Vite ``/api`` proxy, so Lax is correct in both — no cross-site
  ``None`` needed.
- ``Path=/api/auth`` — the cookie rides only the refresh/logout calls, not every API request.
- No ``Domain`` (host-only): works for the production domain and localhost alike; a fixed Domain would
  break dev.
"""

from __future__ import annotations

import os

from fastapi import Request, Response

from app.sessions import REFRESH_ABSOLUTE_TTL

COOKIE_NAME = "sp_refresh"
COOKIE_PATH = "/api/auth"


def _secure() -> bool:
    return os.environ.get("SESSION_COOKIE_SECURE", "true").strip().lower() != "false"


def _samesite() -> str:
    v = os.environ.get("SESSION_COOKIE_SAMESITE", "lax").strip().lower()
    return v if v in ("lax", "strict", "none") else "lax"


def set_refresh_cookie(response: Response, token: str, *, persistent: bool = True) -> None:
    """Set the refresh-token cookie. A remembered session ("keep me signed in") gets a persistent
    cookie (Max-Age = the 30-day cap); a SHORT session (owner decision 2026-10-19) gets a browser-
    session cookie — no Max-Age/Expires, so it ends when the browser closes — while the server still
    ends it after ``app.sessions.SHORT_SESSION_IDLE_TTL`` idle or ``SHORT_SESSION_ABSOLUTE_TTL``.
    Same name, path, HttpOnly, Secure and SameSite either way."""
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=int(REFRESH_ABSOLUTE_TTL.total_seconds()) if persistent else None,
        httponly=True,
        secure=_secure(),
        samesite=_samesite(),
        path=COOKIE_PATH,
    )


def clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=COOKIE_NAME, path=COOKIE_PATH, httponly=True, secure=_secure(), samesite=_samesite()
    )


def read_refresh_cookie(request: Request) -> str | None:
    return request.cookies.get(COOKIE_NAME)
