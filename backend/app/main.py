"""FastAPI app factory and router wiring. Adapted from the reuse source (this project wires only the
accounts routers; the password-change gate is registered on the app so a new route cannot forget it)."""
import os

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import admin, admin_content, auth, school_classes, school_content, school_import, school_joins, school_people, schools
from app.api.errors import CodedError
from app.api.security import enforce_password_change_required


def create_app() -> FastAPI:
    app = FastAPI(title="School Platform API", dependencies=[Depends(enforce_password_change_required)])

    origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True,
                           allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(CodedError)
    async def _coded(_: Request, exc: CodedError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, headers=exc.headers,
                            content={"detail": exc.detail, "error_code": exc.error_code})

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
    app.include_router(school_joins.student_router)
    return app


app = create_app()
