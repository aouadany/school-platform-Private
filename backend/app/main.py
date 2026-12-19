"""FastAPI app factory and router wiring. Adapted from the reuse source (this project wires only the
accounts routers; the password-change gate is registered on the app so a new route cannot forget it)."""
import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from app import cmi5_launch, content_packages
from app.api import admin, admin_content, auth, my_courses, school_classes, school_content, school_import, school_joins, school_licences, school_people, school_teaching, schools, xapi
from app.db import AsyncSessionLocal
from app.api.errors import CodedError
from app.api.security import enforce_password_change_required


log = logging.getLogger("app")
STAGING_CLEANUP_SECONDS = 60 * 60


async def staging_cleanup_once() -> int:
    """Delete checked uploads nobody saved or discarded for 24 hours (group 5c: at api start, then every hour)."""
    try:
        return await run_in_threadpool(content_packages.purge_staging)
    except Exception:  # noqa: BLE001 - a cleanup problem must never stop the api; logged without any content
        log.exception("staging cleanup failed")
        return 0


async def close_launches_once() -> int:
    """Group 6a: tracked launches whose 3 hours are over end as abandoned (at api start, then every hour)."""
    try:
        async with AsyncSessionLocal() as session:
            return await cmi5_launch.close_expired(session)
    except Exception:  # noqa: BLE001 - never stops the api; logged without any content
        log.exception("closing expired launches failed")
        return 0


async def _staging_cleanup_loop() -> None:
    while True:
        await staging_cleanup_once()
        await close_launches_once()
        await asyncio.sleep(STAGING_CLEANUP_SECONDS)


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = None if os.environ.get("APP_ENV") == "test" else asyncio.create_task(_staging_cleanup_loop())
    try:
        yield
    finally:
        if task:
            task.cancel()


def create_app() -> FastAPI:
    app = FastAPI(title="School Platform API", dependencies=[Depends(enforce_password_change_required)], lifespan=lifespan)

    origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True,
                           allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(CodedError)
    async def _coded(_: Request, exc: CodedError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, headers=exc.headers,
                            content={**exc.extra, "detail": exc.detail, "error_code": exc.error_code})

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(auth.router)
    app.include_router(admin.router)
    app.include_router(admin_content.router)
    app.include_router(admin.parent_router)
    app.include_router(schools.owner_router)
    app.include_router(schools.router)
    app.include_router(school_people.router)
    app.include_router(school_classes.router)
    app.include_router(school_joins.router)
    app.include_router(school_import.router)
    app.include_router(school_content.router)
    app.include_router(school_licences.router)
    app.include_router(school_joins.student_router)
    app.include_router(my_courses.router)
    app.include_router(xapi.router)
    app.include_router(school_teaching.router)
    return app


app = create_app()
