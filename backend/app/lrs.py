"""The LRS client (group 6a): the ONLY place that talks to the LRS (SQL LRS inside Docker). The key pair comes from the
environment (LRS_API_KEY / LRS_API_SECRET, from .env); it is never logged, never sent to a browser.

Tests replace the transport with ``use_transport`` (an httpx MockTransport), so no test needs a running LRS except the one
full run that asks for it."""

from __future__ import annotations

import json
import os

import httpx

XAPI_VERSION = "1.0.3"
TIMEOUT = httpx.Timeout(10.0, connect=3.0)

_transport: httpx.AsyncBaseTransport | None = None


class LrsUnavailable(Exception):
    """The LRS could not be reached or answered with a server error. Callers answer 503 ``tracking_unavailable``."""


def use_transport(transport: httpx.AsyncBaseTransport | None) -> None:
    global _transport
    _transport = transport


def base_url() -> str:
    return os.environ.get("LRS_URL", "http://lrs:8080/xapi").rstrip("/")


def _auth() -> httpx.BasicAuth:
    key, secret = os.environ.get("LRS_API_KEY", ""), os.environ.get("LRS_API_SECRET", "")
    if not key or not secret:
        raise LrsUnavailable("LRS key is not set")
    return httpx.BasicAuth(key, secret)


async def request(method: str, path: str, *, params: dict | None = None, content: bytes | None = None,
                  headers: dict | None = None) -> httpx.Response:
    """One call to the LRS. ``path`` is relative to the xAPI root (``statements``, ``activities/state``...)."""
    h = {"X-Experience-API-Version": XAPI_VERSION}
    h.update(headers or {})
    try:
        async with httpx.AsyncClient(base_url=base_url(), auth=_auth(), timeout=TIMEOUT, transport=_transport) as client:
            resp = await client.request(method, "/" + path.lstrip("/"), params=params, content=content, headers=h)
    except httpx.HTTPError as exc:
        raise LrsUnavailable(type(exc).__name__) from exc
    if resp.status_code >= 500:
        raise LrsUnavailable(f"status {resp.status_code}")
    return resp


async def send_statements(statements: list[dict]) -> None:
    resp = await request("POST", "statements", content=json.dumps(statements).encode(),
                         headers={"Content-Type": "application/json"})
    if resp.status_code != 200:
        raise LrsUnavailable(f"statements refused: {resp.status_code}")


async def put_document(path: str, *, params: dict, content: bytes, headers: dict | None = None) -> httpx.Response:
    """PUT a document (state or profile), creating or replacing it.

    The LRS refuses (409) to replace an existing document unless the request says so with If-Match / If-None-Match
    (xAPI 2.0 rule; 1.0.3 lessons usually send neither). When the caller sent neither, try "create only"
    (If-None-Match: *) and, if the document exists (412), "replace" (If-Match: *). A caller's own header is kept as is."""
    h = dict(headers or {})
    if any(k.lower() in ("if-match", "if-none-match") for k in h):
        return await request("PUT", path, params=params, content=content, headers=h)
    resp = await request("PUT", path, params=params, content=content, headers={**h, "If-None-Match": "*"})
    if resp.status_code == 412:
        resp = await request("PUT", path, params=params, content=content, headers={**h, "If-Match": "*"})
    return resp


async def put_state(*, activity_id: str, agent: dict, registration: str, state_id: str, document: dict) -> None:
    resp = await put_document("activities/state",
                              params={"activityId": activity_id, "agent": json.dumps(agent, separators=(",", ":")),
                                      "registration": registration, "stateId": state_id},
                              content=json.dumps(document).encode(), headers={"Content-Type": "application/json"})
    if resp.status_code != 204:
        raise LrsUnavailable(f"state refused: {resp.status_code}")
