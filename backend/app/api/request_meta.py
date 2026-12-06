"""Small request-context helpers shared across auth surfaces."""

from __future__ import annotations

from fastapi import Request


def client_ip(request: Request) -> str:
    """Best-effort source IP. Prefer the first X-Forwarded-For hop (set by the reverse proxy in
    production); fall back to the socket peer."""
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"
