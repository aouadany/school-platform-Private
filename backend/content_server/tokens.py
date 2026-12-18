"""Signed tokens for protected content (group 5c). Used by the api (which MAKES launch tokens) and by the content server
(which CHECKS them and makes session tokens). Nothing here reads the database.

Format: ``<payload>.<signature>``, both base64url without padding. The payload is compact JSON; the signature is
HMAC-SHA256 with ``CONTENT_SIGNING_KEY`` over ``"cs1." + payload``. The key is separate from the app's SECRET_KEY, so an
app token is never a content token and the other way round (an app token has three parts and another key).

Claims:
- ``pur``  "launch" (one use, 60 seconds) or "session" (the viewing, 3 hours)
- ``pfx``  the storage prefix of ONE version (``courses/<course>/v<n>``): the token reads files of that version only
- ``vid``  the version id (for logs and audit; never a person)
- ``lp``   launch only: the launch path inside the package (with its query string, if any)
- ``jti``  launch only: random id, remembered by the content server so the link works once
- ``sid``  session only: random id, for rate limiting
- ``exp``  expiry, seconds since 1970 (UTC)"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time

LAUNCH_SECONDS = 60
SESSION_SECONDS = 3 * 60 * 60
MIN_KEY_LENGTH = 32
# a publisher course version (group 5), or a teacher's course of one school (group 7a: its files and page images)
_PREFIX = re.compile(r"^(courses/[0-9a-f-]{36}/v[1-9][0-9]{0,5}|schools/[0-9a-f-]{36}/tcourses/[0-9a-f-]{36})$")


class TokenError(Exception):
    """Any problem with a token. The caller answers a plain 404: no reason is ever given."""


def _key() -> bytes:
    key = os.environ.get("CONTENT_SIGNING_KEY", "")
    if len(key) < MIN_KEY_LENGTH:
        raise RuntimeError("CONTENT_SIGNING_KEY is not set (at least 32 characters)")
    return key.encode()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", text or ""):
        raise TokenError("bad encoding")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(payload: str) -> str:
    return _b64(hmac.new(_key(), ("cs1." + payload).encode(), hashlib.sha256).digest())


def _make(claims: dict) -> str:
    payload = _b64(json.dumps(claims, separators=(",", ":"), sort_keys=True).encode())
    return f"{payload}.{_sign(payload)}"


def make_launch(prefix: str, version_id: str, launch_path: str, now: float | None = None) -> str:
    if not _PREFIX.match(prefix):
        raise ValueError("bad storage prefix")
    now = time.time() if now is None else now
    return _make({"pur": "launch", "pfx": prefix, "vid": version_id, "lp": launch_path, "jti": secrets.token_hex(16),
                  "exp": int(now) + LAUNCH_SECONDS})


def make_session(prefix: str, version_id: str, now: float | None = None) -> str:
    now = time.time() if now is None else now
    return _make({"pur": "session", "pfx": prefix, "vid": version_id, "sid": secrets.token_hex(12),
                  "exp": int(now) + SESSION_SECONDS})


def read(token: str, purpose: str, now: float | None = None) -> dict:
    """The claims of a valid, unexpired token made for ``purpose``; otherwise TokenError."""
    if not isinstance(token, str) or len(token) > 4000 or token.count(".") != 1:
        raise TokenError("bad shape")
    payload, signature = token.split(".")
    if not hmac.compare_digest(_sign(payload), signature):
        raise TokenError("bad signature")
    try:
        claims = json.loads(_unb64(payload))
    except (ValueError, UnicodeDecodeError) as exc:
        raise TokenError("bad payload") from exc
    if not isinstance(claims, dict) or claims.get("pur") != purpose:
        raise TokenError("wrong purpose")
    if not isinstance(claims.get("exp"), int) or claims["exp"] <= (time.time() if now is None else now):
        raise TokenError("expired")
    if not isinstance(claims.get("pfx"), str) or not _PREFIX.match(claims["pfx"]):
        raise TokenError("bad prefix")
    return claims


def gateway_key() -> str:
    """Group 6a: the content server proves to the api that a fetch / xAPI call came through it (header X-Gateway-Key).
    Derived from the signing key both already share; never sent to a browser."""
    return hmac.new(_key(), b"cs1.gateway", hashlib.sha256).hexdigest()
