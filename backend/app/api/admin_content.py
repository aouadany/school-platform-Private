"""Content for the platform OWNER, behind the owner guard like /api/admin/schools. Group 5a: upload a course package, read
the check report, publish it. Group 5b: one course (title, tags, retire), its versions (publish, withdraw), its grants to
schools (give, change the dates, revoke) and its history. Schools never reach these routes (they have
/api/schools/{id}/content, app/api/school_content.py). Rules: app/content_grants.py."""

import uuid

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import aliased
from sqlalchemy.ext.asyncio import AsyncSession

from app import cmi5_launch, test_status
from app import content_grants as grants
from app import licences
from app import content_preview as preview
from app import content_packages as packages
from app.api.schemas import (
    ContentEventOut,
    CourseDetailOut,
    CourseOut,
    CoursePatchIn,
    GrantIn,
    GrantOut,
    GrantPatchIn,
    PackageReportOut,
    MyTestOut,
    PreviewLinkOut,
    RefusalOut,
    PublishIn,
    VersionOut,
)
from app.api.errors import CodedError
from app.api.security import require_owner
from app.db import get_session
from app.models import ContentCourse, ContentEvent, ContentGrant, ContentVersion, School, User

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


def _course(c: ContentCourse, versions: list[ContentVersion], live: int) -> dict:
    return dict(id=c.id, cmi5_course_id=c.cmi5_course_id, title=c.title, language=c.language, subject=c.subject, grade=c.grade,
                chapter=c.chapter, status=c.status, created_at=c.created_at, versions=[_version(v) for v in versions], live_schools=live)


@router.get("/courses", response_model=list[CourseOut])
async def courses(session: AsyncSession = Depends(get_session)) -> list[CourseOut]:
    rows = list((await session.execute(select(ContentCourse).order_by(ContentCourse.title, ContentCourse.id))).scalars())
    versions: dict[uuid.UUID, list[ContentVersion]] = {c.id: [] for c in rows}
    for v in (await session.execute(select(ContentVersion).order_by(ContentVersion.number.desc()))).scalars():
        versions.setdefault(v.course_id, []).append(v)
    live = await grants.live_school_counts(session)
    return [CourseOut(**_course(c, versions[c.id], live.get(c.id, 0))) for c in rows]


async def _detail(session: AsyncSession, course_id: uuid.UUID) -> CourseDetailOut:
    course = await grants.get_course(session, course_id)
    versions = list((await session.execute(select(ContentVersion).where(ContentVersion.course_id == course.id)
                                           .order_by(ContentVersion.number.desc()))).scalars())
    now = grants.now_utc()
    giver, revoker = aliased(User), aliased(User)
    grant_rows = (await session.execute(
        select(ContentGrant, School.name, School.active, giver.display_name, revoker.display_name)
        .join(School, School.id == ContentGrant.school_id)
        .outerjoin(giver, giver.id == ContentGrant.granted_by)
        .outerjoin(revoker, revoker.id == ContentGrant.revoked_by)
        .where(ContentGrant.course_id == course.id)
        .order_by((ContentGrant.status == "active").desc(), School.name, ContentGrant.created_at.desc()))).all()
    n = await licences.counts(session, [g.id for g, *_ in grant_rows])
    grant_outs = [GrantOut(id=g.id, school_id=g.school_id, school_name=name, school_active=active, starts_at=g.starts_at, ends_at=g.ends_at,
                           status=g.status, live=grants.is_live(g, now), created_at=g.created_at, revoked_at=g.revoked_at,
                           granted_by_name=by, revoked_by_name=rby, student_seats=g.student_seats, teacher_seats=g.teacher_seats,
                           students_used=n.get((g.id, "student", "live"), 0), students_waiting=n.get((g.id, "student", "waiting"), 0),
                           teachers_used=n.get((g.id, "teacher", "live"), 0))
                  for g, name, active, by, rby in grant_rows]
    event_rows = (await session.execute(
        select(ContentEvent.action, ContentEvent.created_at, User.display_name, School.name, ContentVersion.number)
        .outerjoin(User, User.id == ContentEvent.actor_id)
        .outerjoin(School, School.id == ContentEvent.school_id)
        .outerjoin(ContentVersion, ContentVersion.id == ContentEvent.version_id)
        .where(ContentEvent.course_id == course.id)
        .order_by(ContentEvent.created_at.desc(), ContentEvent.id).limit(100))).all()
    events = [ContentEventOut(action=a, created_at=at, actor_name=who, school_name=sn, version_number=vn) for a, at, who, sn, vn in event_rows]
    live = sum(1 for g in grant_outs if g.live)
    return CourseDetailOut(**_course(course, versions, live), grants=grant_outs, events=events)


@router.get("/courses/{course_id}", response_model=CourseDetailOut)
async def course_detail(course_id: uuid.UUID, session: AsyncSession = Depends(get_session)) -> CourseDetailOut:
    return await _detail(session, course_id)


@router.patch("/courses/{course_id}", response_model=CourseDetailOut)
async def edit_course(course_id: uuid.UUID, body: CoursePatchIn, session: AsyncSession = Depends(get_session)) -> CourseDetailOut:
    course = await grants.get_course(session, course_id)
    await grants.edit_course(session, course, {k: getattr(body, k) for k in body.model_fields_set})
    return await _detail(session, course_id)


@router.post("/versions/{version_id}/publish", response_model=CourseDetailOut)
async def publish_version(version_id: uuid.UUID, owner: User = Depends(require_owner),
                          session: AsyncSession = Depends(get_session)) -> CourseDetailOut:
    v = await grants.publish_version(session, owner, version_id)
    return await _detail(session, v.course_id)


@router.post("/versions/{version_id}/withdraw", response_model=CourseDetailOut)
async def withdraw_version(version_id: uuid.UUID, owner: User = Depends(require_owner),
                           session: AsyncSession = Depends(get_session)) -> CourseDetailOut:
    v = await grants.withdraw_version(session, owner, version_id)
    return await _detail(session, v.course_id)


@router.post("/courses/{course_id}/grants", response_model=CourseDetailOut, status_code=status.HTTP_201_CREATED)
async def give_grant(course_id: uuid.UUID, body: GrantIn, owner: User = Depends(require_owner),
                     session: AsyncSession = Depends(get_session)) -> CourseDetailOut:
    course = await grants.get_course(session, course_id)
    await grants.grant(session, owner, course, body.school_id, body.starts_at, body.ends_at, body.student_seats, body.teacher_seats)
    return await _detail(session, course_id)


@router.patch("/grants/{grant_id}", response_model=CourseDetailOut)
async def change_grant(grant_id: uuid.UUID, body: GrantPatchIn, owner: User = Depends(require_owner),
                       session: AsyncSession = Depends(get_session)) -> CourseDetailOut:
    sent = body.model_fields_set
    dates = (body.starts_at, body.ends_at) if body.starts_at is not None else None
    seats = {k: getattr(body, k) for k in ("student_seats", "teacher_seats") if k in sent}
    g = await grants.change_grant(session, owner, grant_id, dates, seats)
    return await _detail(session, g.course_id)


@router.post("/grants/{grant_id}/revoke", response_model=CourseDetailOut)
async def revoke_grant(grant_id: uuid.UUID, owner: User = Depends(require_owner),
                       session: AsyncSession = Depends(get_session)) -> CourseDetailOut:
    g = await grants.revoke_grant(session, owner, grant_id)
    return await _detail(session, g.course_id)


@router.post("/versions/{version_id}/preview", response_model=PreviewLinkOut)
async def preview_version(version_id: uuid.UUID, au: int | None = Query(default=None, ge=1, le=10000),
                          owner: User = Depends(require_owner), session: AsyncSession = Depends(get_session)) -> Response:
    """Group 5c: the owner previews ANY version (a draft too). A one-time link; nothing is tracked."""
    body = PreviewLinkOut(**await preview.owner_link(session, owner, version_id, au))
    return Response(body.model_dump_json(), media_type="application/json", headers=NO_STORE)


@router.post("/versions/{version_id}/test-launch", response_model=PreviewLinkOut)
async def test_launch_version(version_id: uuid.UUID, au: int | None = Query(default=None, ge=1, le=10000),
                              owner: User = Depends(require_owner), session: AsyncSession = Depends(get_session)) -> Response:
    """Group 6a: the owner makes a TRACKED test launch of ANY version (a draft too), with no school."""
    version = await session.get(ContentVersion, version_id)
    if version is None:
        raise CodedError(status.HTTP_404_NOT_FOUND, "version_not_found", "version not found")
    chosen = await cmi5_launch.pick_au(session, version, au)
    body = PreviewLinkOut(**await cmi5_launch.start(session, user=owner, version=version, au=chosen, school_id=None, is_test=True))
    return Response(body.model_dump_json(), media_type="application/json", headers=NO_STORE)


@router.get("/courses/{course_id}/my-test", response_model=MyTestOut | None)
async def owner_my_test(course_id: uuid.UUID, owner: User = Depends(require_owner),
                        session: AsyncSession = Depends(get_session)) -> MyTestOut | None:
    found = await test_status.my_tests(session, owner.id, [course_id])
    return MyTestOut(**found[0]) if found else None


@router.post("/courses/{course_id}/my-test/restart", status_code=status.HTTP_204_NO_CONTENT)
async def owner_restart_test(course_id: uuid.UUID, owner: User = Depends(require_owner),
                             session: AsyncSession = Depends(get_session)) -> Response:
    await test_status.restart(session, owner.id, course_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/courses/{course_id}/refusals", response_model=list[RefusalOut])
async def course_refusals(course_id: uuid.UUID, session: AsyncSession = Depends(get_session)) -> list[RefusalOut]:
    """Group 6a: what the course's lessons sent that the cmi5 rules made us refuse (counts per version, AU and rule)."""
    return [RefusalOut(**r) for r in await test_status.refusals(session, course_id)]
