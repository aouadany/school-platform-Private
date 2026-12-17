"""What ONE school may use ("Our content", group 5b; preview links, 5c): the courses granted to the school that are live now. Behind
``school_actor`` like every school route: school admins and teachers (the owner acts as a school admin); coordinators,
students and parents get nothing in this group. A school never learns that a course or a grant exists elsewhere."""

import uuid

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app import content_grants as grants
from app import content_preview as preview
from app.api.schemas import PreviewLinkOut, SchoolCourseOut
from app.db import get_session
from app.school_access import ADMIN, Actor, school_actor

router = APIRouter(prefix="/api/schools/{school_id}", tags=["school content"])

READERS = school_actor(ADMIN, "teacher")


@router.get("/content", response_model=list[SchoolCourseOut])
async def our_content(actor: Actor = Depends(READERS), session: AsyncSession = Depends(get_session)) -> list[SchoolCourseOut]:
    return [SchoolCourseOut(id=c.id, title=c.title, language=c.language, subject=c.subject, grade=c.grade, chapter=c.chapter,
                            version_number=number, au_count=au_count, available_from=g.starts_at, available_until=g.ends_at)
            for c, g, number, au_count in await grants.school_courses(session, actor.school.id)]


@router.post("/content/{course_id}/preview", response_model=PreviewLinkOut)
async def preview_course(course_id: uuid.UUID, au: int | None = Query(default=None, ge=1, le=10000), actor: Actor = Depends(READERS),
                         session: AsyncSession = Depends(get_session)) -> Response:
    """Group 5c: a one-time link to the published version of a course this school may use now. Nothing is tracked."""
    body = PreviewLinkOut(**await preview.school_link(session, actor.user, actor.school, course_id, au))
    return Response(body.model_dump_json(), media_type="application/json", headers={"Cache-Control": "no-store"})
