"""Group 6b: a student's "My courses" and Open / Continue (a REAL, counted cmi5 launch). Students only: the owner, school
admins, teachers, coordinators and parents get 403 (they use "Test (tracked)" from 6a)."""

import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app import my_courses
from app.api.errors import CodedError
from app.api.schemas import MyCourseOut, PreviewLinkOut
from app.db import get_session
from app.school_access import Actor, school_actor

router = APIRouter(prefix="/api/schools/{school_id}/my-courses", tags=["my courses"])

_ANY = school_actor("student")


async def student(actor: Actor = Depends(_ANY)) -> Actor:
    if actor.is_owner or "student" not in actor.roles:
        raise CodedError(status.HTTP_403_FORBIDDEN, "students_only", "only students have My courses")
    return actor


@router.get("", response_model=list[MyCourseOut])
async def list_my_courses(actor: Actor = Depends(student), session: AsyncSession = Depends(get_session)) -> list[MyCourseOut]:
    return [MyCourseOut(**c) for c in await my_courses.my_courses(session, actor.school, actor.user)]


@router.post("/{course_id}/open", response_model=PreviewLinkOut)
async def open_my_course(course_id: uuid.UUID, au: int | None = Query(default=None, ge=1, le=10000),
                         actor: Actor = Depends(student), session: AsyncSession = Depends(get_session)) -> Response:
    """A one-time link to the lesson; everything the lesson sends counts in the student's progress."""
    body = PreviewLinkOut(**await my_courses.open_course(session, actor.school, actor.user, course_id, au))
    return Response(body.model_dump_json(), media_type="application/json", headers={"Cache-Control": "no-store"})
