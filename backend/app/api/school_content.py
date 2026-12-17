"""What ONE school may use ("Our content", group 5b): the courses granted to the school that are live now. Behind
``school_actor`` like every school route: school admins and teachers (the owner acts as a school admin); coordinators,
students and parents get nothing in this group. A school never learns that a course or a grant exists elsewhere."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app import content_grants as grants
from app.api.schemas import SchoolCourseOut
from app.db import get_session
from app.school_access import ADMIN, Actor, school_actor

router = APIRouter(prefix="/api/schools/{school_id}", tags=["school content"])

READERS = school_actor(ADMIN, "teacher")


@router.get("/content", response_model=list[SchoolCourseOut])
async def our_content(actor: Actor = Depends(READERS), session: AsyncSession = Depends(get_session)) -> list[SchoolCourseOut]:
    return [SchoolCourseOut(id=c.id, title=c.title, language=c.language, subject=c.subject, grade=c.grade, chapter=c.chapter,
                            version_number=number, au_count=au_count, available_from=g.starts_at, available_until=g.ends_at)
            for c, g, number, au_count in await grants.school_courses(session, actor.school.id)]
