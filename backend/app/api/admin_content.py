"""Content for the platform OWNER (group 5a): upload a course package, read the check report, publish it. Behind the owner
guard like /api/admin/schools. Schools never reach these routes (they get /api/schools/{id}/content in 5b)."""

import uuid

from fastapi import APIRouter, Depends, File, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import content_packages as packages
from app.api.schemas import CourseOut, PackageReportOut, PublishIn, VersionOut
from app.api.security import require_owner
from app.db import get_session
from app.models import ContentCourse, ContentVersion, User

router = APIRouter(prefix="/api/admin/content", tags=["content"], dependencies=[Depends(require_owner)])
NO_STORE = {"Cache-Control": "no-store"}


def _version(v: ContentVersion) -> VersionOut:
    return VersionOut(id=v.id, number=v.number, status=v.status, au_count=v.au_count, size_bytes=v.size_bytes, file_count=v.file_count,
                      has_scorm=v.has_scorm, scorm_version=v.scorm_version, warnings=v.warnings, created_at=v.created_at,
                      published_at=v.published_at)


@router.post("/uploads", response_model=PackageReportOut)
async def upload(file: UploadFile = File(...), owner: User = Depends(require_owner),
                 session: AsyncSession = Depends(get_session)) -> PackageReportOut:
    """Check a package. Nothing is published: a package without errors waits (24 hours) for the owner to confirm."""
    return PackageReportOut(**await packages.stage_upload(session, owner, file))


@router.post("/uploads/{upload_id}/publish", response_model=VersionOut, status_code=status.HTTP_201_CREATED)
async def publish(upload_id: str, body: PublishIn, owner: User = Depends(require_owner),
                  session: AsyncSession = Depends(get_session)) -> VersionOut:
    return _version(await packages.publish_staged(session, owner, upload_id, body.publish))


@router.delete("/uploads/{upload_id}", status_code=status.HTTP_204_NO_CONTENT)
async def discard(upload_id: str) -> Response:
    packages.discard_staged(upload_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/courses", response_model=list[CourseOut])
async def courses(session: AsyncSession = Depends(get_session)) -> list[CourseOut]:
    rows = list((await session.execute(select(ContentCourse).order_by(ContentCourse.title, ContentCourse.id))).scalars())
    versions: dict[uuid.UUID, list[ContentVersion]] = {c.id: [] for c in rows}
    for v in (await session.execute(select(ContentVersion).order_by(ContentVersion.number.desc()))).scalars():
        versions.setdefault(v.course_id, []).append(v)
    return [CourseOut(id=c.id, cmi5_course_id=c.cmi5_course_id, title=c.title, language=c.language, subject=c.subject, grade=c.grade,
                      chapter=c.chapter, status=c.status, created_at=c.created_at, versions=[_version(v) for v in versions[c.id]])
            for c in rows]
