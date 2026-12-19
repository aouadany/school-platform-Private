"""The content server (group 5c): serves the static files of ONE course version to a browser that holds a valid token, on
its OWN origin (http://127.0.0.1:8100 on the laptop, content.<domain> online). It has no database, no login, no cookies,
and never imports the app. Rules: docs/GROUP-5-PLAN.md section 6.

Flow: the app hands out ``/launch?t=<launch token>`` (works once, within 60 seconds). This server checks it, remembers its
id in Redis so it cannot be used again, and redirects to ``/s/<session token>/<launch path>``. The package's relative links
(scripts, styles, the MP3s...) then resolve under the same ``/s/<session token>/`` prefix for 3 hours.

Every answer is a plain 404 when anything is wrong (bad, expired, reused or other-version token; a path that leaves the
version; a file type not in our table; a folder). File types come from OUR table, never from the file. Logs carry the
version id, the status and the path LENGTH only: never a token, never a path."""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path
from urllib.parse import quote, unquote

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse, RedirectResponse, Response, StreamingResponse
from starlette.routing import Route

from content_server import tokens

log = logging.getLogger("content_server")

# What we serve, and as what (the same table as the package check: a test keeps them equal).
CONTENT_TYPES = {
    "html": "text/html; charset=utf-8", "htm": "text/html; charset=utf-8", "css": "text/css; charset=utf-8",
    "js": "text/javascript; charset=utf-8", "mjs": "text/javascript; charset=utf-8", "json": "application/json",
    "xml": "application/xml", "xsd": "application/xml", "dtd": "text/plain; charset=utf-8", "txt": "text/plain; charset=utf-8",
    "csv": "text/csv; charset=utf-8", "vtt": "text/vtt; charset=utf-8", "map": "application/json",
    "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp",
    "avif": "image/avif", "svg": "image/svg+xml", "ico": "image/x-icon",
    "woff": "font/woff", "woff2": "font/woff2", "ttf": "font/ttf", "otf": "font/otf", "eot": "application/vnd.ms-fontobject",
    "mp3": "audio/mpeg", "m4a": "audio/mp4", "ogg": "audio/ogg", "wav": "audio/wav", "aac": "audio/aac",
    "mp4": "video/mp4", "webm": "video/webm", "ogv": "video/ogg", "pdf": "application/pdf",
    # group 7a: office files a teacher adds to a course. Always DOWNLOADED, never shown here (see DOWNLOAD_ONLY).
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "odt": "application/vnd.oasis.opendocument.text", "odp": "application/vnd.oasis.opendocument.presentation",
    "ods": "application/vnd.oasis.opendocument.spreadsheet",
}
DOWNLOAD_ONLY = {"docx", "pptx", "xlsx", "odt", "odp", "ods"}

CHUNK = 256 * 1024
LAUNCHES_PER_MINUTE_PER_IP = 30
REQUESTS_PER_MINUTE_PER_SESSION = 1200  # a lesson loads many files (the sample has 81) and seeks in its audio
_RANGE = re.compile(r"^bytes=(\d*)-(\d*)$")


def _store_root() -> Path:
    return Path(os.environ.get("CONTENT_STORE_DIR") or "/store").resolve()


def _frame_ancestors() -> str:
    return os.environ.get("CONTENT_FRAME_ANCESTORS", "http://127.0.0.1:5173 http://localhost:5173")


def csp() -> str:
    """Lessons from authoring tools use inline scripts, event handlers and styles, data: and blob: URIs, web fonts, media
    and blob: workers: those are allowed, on THIS origin only. 'unsafe-eval' is NOT allowed (the package check warns when a
    package may need it). Nothing may be sent elsewhere (connect-src 'self'): since 6a the lesson's xAPI endpoint and fetch URL are on this
    origin too, forwarded to the api."""
    return "; ".join((
        "default-src 'self' data: blob:",
        "script-src 'self' 'unsafe-inline' blob:",
        "style-src 'self' 'unsafe-inline' data:",
        "img-src 'self' data: blob:",
        "media-src 'self' data: blob:",
        "font-src 'self' data:",
        "connect-src 'self'",
        "worker-src 'self' blob:",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        f"frame-ancestors {_frame_ancestors()}",
    ))


def embed_csp() -> str:
    """8a: a teacher's HTML block (an embed code from GeoGebra, a form, a simulation) is its own page here, shown in a
    sandboxed frame. It may load and frame https sites (that is what embed codes do). It cannot reach the app (another
    origin), and no address is sent on (no-referrer). Known limit: it shares this origin with lessons; online, HTML
    blocks should move to their own origin before the first real school (DECISIONS 8a)."""
    return "; ".join((
        "default-src 'none'",
        "script-src https: 'unsafe-inline'",
        "style-src https: 'unsafe-inline'",
        "img-src https: data:",
        "media-src https:",
        "font-src https: data:",
        "frame-src https:",
        "connect-src https:",
        "form-action https:",
        "base-uri 'none'",
        "object-src 'none'",
        f"frame-ancestors {_frame_ancestors()}",
    ))


def is_embed(prefix: str, rel: str) -> bool:
    return prefix.startswith("schools/") and re.fullmatch(r"embeds/[0-9a-f]{32}\.html", rel) is not None


def _headers(extra: dict | None = None) -> dict:
    h = {
        "Content-Security-Policy": csp(),
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Cache-Control": "private, max-age=0, no-store",
        "Cross-Origin-Opener-Policy": "same-origin",
    }
    h.update(extra or {})
    return h


def not_found() -> Response:
    return PlainTextResponse("Not found", status_code=404, headers=_headers())


# --- Redis: one-time launch ids and rate limits ----------------------------------------------------------------------

_redis = None


def redis_client():
    global _redis
    if _redis is None:
        import redis.asyncio as redis
        _redis = redis.from_url(os.environ.get("REDIS_URL", "redis://redis:6379/0"))
    return _redis


async def _first_use(jti: str) -> bool:
    return bool(await redis_client().set(f"cs:jti:{jti}", b"1", nx=True, ex=tokens.LAUNCH_SECONDS * 2))


async def _within(bucket: str, limit: int) -> bool:
    r = redis_client()
    key = f"cs:rl:{bucket}"
    n = await r.incr(key)
    if n == 1:
        await r.expire(key, 60)
    return n <= limit


# --- Paths ------------------------------------------------------------------------------------------------------------

def safe_relative(raw: str) -> str | None:
    """The file path asked for, if it is a plain relative path inside the package; None otherwise. ``raw`` is the path as
    the router decoded it once; anything still encoded (``%2e%2e``, ``%2f``) is decoded again and checked again."""
    if not raw or len(raw) > 1000:
        return None
    for candidate in (raw, unquote(raw)):
        if "\x00" in candidate or "\\" in candidate or candidate.startswith("/") or re.match(r"^[A-Za-z]:", candidate):
            return None
        parts = candidate.split("/")
        if any(p in ("", ".", "..") for p in parts):
            return None
    if unquote(raw) != raw:
        return None  # a file name never needs a second level of encoding
    return raw


def _file_for(prefix: str, rel: str) -> Path | None:
    base = (_store_root() / prefix / "files").resolve()
    target = (base / rel).resolve()
    if base not in target.parents or not target.is_file():
        return None
    return target


def _ext(rel: str) -> str:
    name = rel.rsplit("/", 1)[-1]
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


# --- Routes -----------------------------------------------------------------------------------------------------------

async def health(_: Request) -> Response:
    return PlainTextResponse("ok")


async def launch(request: Request) -> Response:
    ip = request.client.host if request.client else "unknown"
    if not await _within(f"ip:{ip}", LAUNCHES_PER_MINUTE_PER_IP):
        return PlainTextResponse("Too many requests", status_code=429, headers=_headers())
    try:
        claims = tokens.read(request.query_params.get("t", ""), "launch")
    except tokens.TokenError:
        log.info("launch refused")
        return not_found()
    if not isinstance(claims.get("jti"), str) or not await _first_use(claims["jti"]):
        log.info("launch reused version=%s", claims.get("vid"))
        return not_found()
    launch_path = claims.get("lp") or ""
    path, _, query = launch_path.partition("?")
    if safe_relative(path) is None:
        return not_found()
    session = tokens.make_session(claims["pfx"], claims["vid"])
    target = f"/s/{session}/{quote(path)}" + (f"?{query}" if query else "")
    log.info("launch ok version=%s", claims["vid"])
    return RedirectResponse(target, status_code=302, headers=_headers())


async def serve(request: Request) -> Response:
    try:
        claims = tokens.read(request.path_params["session"], "session")
    except tokens.TokenError:
        return not_found()
    if not await _within(f"s:{claims.get('sid')}", REQUESTS_PER_MINUTE_PER_SESSION):
        return PlainTextResponse("Too many requests", status_code=429, headers=_headers())
    rel = safe_relative(request.path_params.get("path", ""))
    ctype = CONTENT_TYPES.get(_ext(rel)) if rel else None
    if ctype and _ext(rel) in DOWNLOAD_ONLY and not claims["pfx"].startswith("schools/"):
        ctype = None  # office files only in a teacher's course (7a); a publisher package is served as before
    embed = bool(rel) and is_embed(claims["pfx"], rel)
    if ctype and claims["pfx"].startswith("schools/") and _ext(rel) in ("html", "htm", "js", "mjs", "css", "svg") and not embed:
        ctype = None  # 8a: in a teacher's course, the only web pages served are its HTML blocks
    target = _file_for(claims["pfx"], rel) if rel and ctype else None
    if target is None:
        log.info("serve 404 version=%s path_len=%d", claims["vid"], len(request.path_params.get("path", "")))
        return not_found()
    size = target.stat().st_size
    start, end, status = 0, size - 1, 200
    rng = request.headers.get("range")
    if rng:
        m = _RANGE.match(rng.strip())
        if not m or (not m.group(1) and not m.group(2)):
            return Response(status_code=416, headers=_headers({"Content-Range": f"bytes */{size}"}))
        if m.group(1):
            start = int(m.group(1))
            end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
        else:  # the last N bytes
            start = max(size - int(m.group(2)), 0)
        if start > end or start >= size:
            return Response(status_code=416, headers=_headers({"Content-Range": f"bytes */{size}"}))
        status = 206
    length = end - start + 1
    headers = _headers({"Accept-Ranges": "bytes", "Content-Length": str(length)})
    if embed:
        headers["Content-Security-Policy"] = embed_csp()
    if _ext(rel) in DOWNLOAD_ONLY:
        headers["Content-Disposition"] = f'attachment; filename="{rel.rsplit("/", 1)[-1]}"'
    if status == 206:
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    log.info("serve %d version=%s path_len=%d", status, claims["vid"], len(rel or ""))
    if request.method == "HEAD":
        return Response(status_code=status, headers=headers, media_type=ctype)

    def chunks():
        with open(target, "rb") as f:
            f.seek(start)
            left = length
            while left > 0:
                data = f.read(min(CHUNK, left))
                if not data:
                    break
                left -= len(data)
                yield data

    return StreamingResponse(chunks(), status_code=status, headers=headers, media_type=ctype)


# --- Tracking (group 6a): the lesson's fetch URL and xAPI endpoint are on THIS origin (connect-src 'self' stays). Both are
# forwarded to the api, which checks everything; this server only adds the gateway key, limits sizes and rates, and never
# logs a token, a body or a query. ---------------------------------------------------------------------------------------

MAX_XAPI_BODY = 2 * 1024 * 1024
XAPI_PER_MINUTE_PER_TOKEN = 600
FORWARD_REQUEST_HEADERS = ("authorization", "content-type", "x-experience-api-version", "if-match", "if-none-match")
FORWARD_RESPONSE_HEADERS = ("content-type", "x-experience-api-version", "etag", "last-modified", "x-experience-api-consistent-through")


_api_transport = None  # tests route the forwarding straight into the api app


def _api_url() -> str:
    return os.environ.get("API_INTERNAL_URL", "http://api:8000").rstrip("/")


async def _forward(request: Request, target: str) -> Response:
    import hashlib

    import httpx

    body = await request.body()
    if len(body) > MAX_XAPI_BODY:
        return PlainTextResponse("Too large", status_code=413, headers=_headers())
    who = request.headers.get("authorization") or (request.client.host if request.client else "unknown")
    bucket = hashlib.sha256(who.encode()).hexdigest()[:24]
    if not await _within(f"x:{bucket}", XAPI_PER_MINUTE_PER_TOKEN):
        return PlainTextResponse("Too many requests", status_code=429, headers=_headers())
    headers = {k: v for k, v in request.headers.items() if k.lower() in FORWARD_REQUEST_HEADERS}
    headers["X-Gateway-Key"] = tokens.gateway_key()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=3.0), transport=_api_transport) as client:
            resp = await client.request(request.method, _api_url() + target, params=list(request.query_params.multi_items()),
                                        content=body or None, headers=headers)
    except httpx.HTTPError:
        log.info("gateway unreachable")
        return PlainTextResponse("Tracking is not available now", status_code=503, headers=_headers())
    log.info("gateway %s %d", request.method, resp.status_code)
    extra = {k: v for k, v in resp.headers.items() if k.lower() in FORWARD_RESPONSE_HEADERS}
    return Response(resp.content, status_code=resp.status_code, headers=_headers(extra))


async def fetch(request: Request) -> Response:
    return await _forward(request, "/api/cmi5/fetch/" + quote(request.path_params["secret"], safe=""))


async def xapi(request: Request) -> Response:
    # The endpoint ends with "/" (cmi5), and common lesson libraries add their own "/": accept "/xapi//statements" too.
    path = request.path_params.get("path", "").lstrip("/")
    if not re.fullmatch(r"[a-z]+(/[a-z]+)?/?", path):
        return not_found()
    return await _forward(request, "/api/xapi/" + path)


# The cmi5 returnURL (6a): when a lesson exits it opens this page in its frame. The page has no text; it tells the app's
# dialog (its parent window, one of the frame ancestors) that the lesson is finished, and the dialog closes itself.
DONE_PAGE = (b"<!doctype html><html><head><meta charset=\"utf-8\"><title>-</title></head><body><script>"
             b"try{parent.postMessage({type:\"sp-lesson-done\"},\"*\")}catch(e){}</script></body></html>")


async def done(_: Request) -> Response:
    return Response(DONE_PAGE, media_type="text/html; charset=utf-8", headers=_headers())


async def anything_else(_: Request) -> Response:
    return not_found()


app = Starlette(routes=[
    Route("/health", health),
    Route("/launch", launch),
    Route("/done", done),
    Route("/s/{session}/{path:path}", serve, methods=["GET", "HEAD"]),
    Route("/fetch/{secret}", fetch, methods=["POST"]),
    Route("/xapi/{path:path}", xapi, methods=["GET", "PUT", "POST", "DELETE"]),
    Route("/{rest:path}", anything_else, methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]),
])

