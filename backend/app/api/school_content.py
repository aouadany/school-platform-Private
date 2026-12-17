"""What ONE school may use ("Our content", group 5b; preview links, 5c): the courses granted to the school that are live now. Behind
``school_actor`` like every school route: school admins and teachers (the owner acts as a school admin); coordinators,
students and parents get nothing in this group. A school never learns that a course or a grant exists elsewhere."""

import uuid

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app import cmi5_launch, test_status
from app import content_grants as grants
from app import content_preview as preview
from app import licences
from app.api.schemas import MyTestOut, PreviewLinkOut, SchoolCourseOut
from app.db import get_session
from app.school_access import ADMIN, Actor, school_actor

router = APIRouter(prefix="/api/schools/{school_id}", tags=["school content"])

READERS = school_actor(ADMIN, "teacher")


def teacher_only(actor: Actor) -> uuid.UUID | None:
    """A teacher who is not a school admin sees and opens only the courses they hold a teacher licence for (5d)."""
    return None if actor.is_admin else actor.user.id


@router.get("/content", response_model=list[SchoolCourseOut])
async def our_content(actor: Actor = Depends(READERS), session: AsyncSession = Depends(get_session)) -> list[SchoolCourseOut]:
    rows = await grants.school_courses(session, actor.school.id, teacher_id=teacher_only(actor))
    n = await licences.counts(session, [g.id for _, g, *_ in rows])
    return [SchoolCourseOut(id=c.id, title=c.title, language=c.language, subject=c.subject, grade=c.grade, chapter=c.chapter,
                            version_number=number, au_count=au_count, available_from=g.starts_at, available_until=g.ends_at,
                            student_seats=g.student_seats, teacher_seats=g.teacher_seats,
                            students_used=n.get((g.id, "student", "live"), 0), students_waiting=n.get((g.id, "student", "waiting"), 0),
                            teachers_used=n.get((g.id, "teacher", "live"), 0))
            for c, g, number, au_count in rows]


@router.post("/content/{course_id}/preview", response_model=PreviewLinkOut)
async def preview_course(course_id: uuid.UUID, au: int | None = Query(default=None, ge=1, le=10000), actor: Actor = Depends(READERS),
                         session: AsyncSession = Depends(get_session)) -> Response:
    """Group 5c: a one-time link to the published version of a course this school may use now. Nothing is tracked."""
    body = PreviewLinkOut(**await preview.school_link(session, actor.user, actor.school, course_id, au, teacher_only(actor)))
    return Response(body.model_dump_json(), media_type="application/json", headers={"Cache-Control": "no-store"})


@router.post("/content/{course_id}/test-launch", response_model=PreviewLinkOut)
async def test_launch(course_id: uuid.UUID, au: int | None = Query(default=None, ge=1, le=10000), actor: Actor = Depends(READERS),
                      session: AsyncSession = Depends(get_session)) -> Response:
    """Group 6a: a TRACKED test launch of a course this school may use now (school admins; teachers with a teacher
    licence). Stored in the LRS marked "test", never counted in progress reports."""
    version = await preview.school_version(session, actor.school, course_id, teacher_only(actor))
    chosen = await cmi5_launch.pick_au(session, version, au)
    body = PreviewLinkOut(**await cmi5_launch.start(session, user=actor.user, version=version, au=chosen, school_id=actor.school.id,
                                                    is_test=True))
    return Response(body.model_dump_json(), media_type="application/json", headers={"Cache-Control": "no-store"})


@router.get("/content/my-tests", response_model=list[MyTestOut])
async def my_tests(actor: Actor = Depends(READERS), session: AsyncSession = Depends(get_session)) -> list[MyTestOut]:
    """Group 6a: the caller's own open tests of the courses this school may use now."""
    ids = [c.id for c, *_ in await grants.school_courses(session, actor.school.id, teacher_id=teacher_only(actor))]
    return [MyTestOut(**t) for t in await test_status.my_tests(session, actor.user.id, ids)]


@router.post("/content/{course_id}/my-test/restart", status_code=204)
async def restart_my_test(course_id: uuid.UUID, actor: Actor = Depends(READERS), session: AsyncSession = Depends(get_session)) -> Response:
    """Group 6a: "Start my test again": the open test is kept as history; the next test launch starts from zero."""
    await preview.school_version(session, actor.school, course_id, teacher_only(actor))
    await test_status.restart(session, actor.user.id, course_id)
    return Response(status_code=204)
