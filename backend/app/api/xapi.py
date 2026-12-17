"""The lesson-facing routes of tracking (group 6a): cmi5 fetch and the xAPI gateway. No signed-in user: a lesson proves
itself with its one-time fetch secret, then with its auth token. Only the content server may call these (it adds the
X-Gateway-Key header, derived from the key it shares with the api); anything else gets a plain 404.
Rules: app/cmi5_launch.py (fetch), app/xapi_gateway.py (everything else)."""

import hmac

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app import cmi5_launch, xapi_gateway
from app.db import get_session
from content_server import tokens

router = APIRouter(tags=["xapi gateway"])


def _from_content_server(request: Request) -> bool:
    given = request.headers.get("x-gateway-key", "")
    return bool(given) and hmac.compare_digest(given, tokens.gateway_key())


def _no_store(resp: Response) -> Response:
    resp.headers["Cache-Control"] = "no-store"
    return resp


@router.post("/api/cmi5/fetch/{secret}", include_in_schema=False)
async def cmi5_fetch(secret: str, request: Request, session: AsyncSession = Depends(get_session)) -> Response:
    if not _from_content_server(request):
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    status, body = await cmi5_launch.fetch(session, secret)
    return _no_store(JSONResponse(body, status_code=status))


@router.api_route("/api/xapi/{path:path}", methods=["GET", "PUT", "POST", "DELETE"], include_in_schema=False)
async def xapi(path: str, request: Request, session: AsyncSession = Depends(get_session)) -> Response:
    if not _from_content_server(request):
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    reply = await xapi_gateway.handle(session, method=request.method, path=path, params=dict(request.query_params),
                                      body=await request.body(), headers={k.lower(): v for k, v in request.headers.items()})
    return _no_store(Response(reply.body, status_code=reply.status, headers=reply.headers or {}))
