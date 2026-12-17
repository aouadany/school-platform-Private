"""Preview links (group 5c): the api checks who may open what and hands out a ONE-TIME launch address on the content
server (60 seconds to start; then a 3-hour viewing). Nothing is tracked in a preview. Rules: docs/GROUP-5-PLAN.md
sections 4 and 6.

- A school (school admin or teacher; the owner acting in the school): only a course the school may use NOW (the same
  ``live_condition`` as "Our content": live grant, course active, published version), and only while the school is on.
- The owner: any version of any course (a draft too, to check it before publishing).
Every link writes a ``preview_opened`` history line. The token only reads the static files of that one version."""

from __future__ import annotations

import os
import uuid

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import content_grants as grants
from app.api.errors import CodedError
from app.models import ContentAu, ContentEvent, ContentVersion, School, User
from content_server import tokens


def content_origin() -> str:
    return os.environ.get("CONTENT_ORIGIN", "http://127.0.0.1:8100").rstrip("/")


async def _link(session: AsyncSession, actor: User, version: ContentVersion, position: int | None,
                school_id: uuid.UUID | None) -> dict:
    aus = list((await session.execute(select(ContentAu).where(ContentAu.version_id == version.id)
                                      .order_by(ContentAu.position))).scalars())
    if not aus:
        raise CodedError(status.HTTP_404_NOT_FOUND, "course_not_found", "nothing to open")
    chosen = next((a for a in aus if a.position == position), None) if position else aus[0]
    if chosen is None:
        raise CodedError(status.HTTP_404_NOT_FOUND, "au_not_found", "no such activity")
    token = tokens.make_launch(version.storage_prefix, str(version.id), chosen.launch_path)
    session.add(ContentEvent(course_id=version.course_id, version_id=version.id, school_id=school_id, actor_id=actor.id,
                             action="preview_opened"))
    await session.commit()
    return {"url": f"{content_origin()}/launch?t={token}", "expires_in": tokens.LAUNCH_SECONDS, "position": chosen.position,
            "au_title": chosen.title, "version_number": version.number,
            "aus": [{"position": a.position, "title": a.title} for a in aus]}


async def owner_link(session: AsyncSession, owner: User, version_id: uuid.UUID, position: int | None) -> dict:
    version = await session.get(ContentVersion, version_id)
    if version is None:
        raise CodedError(status.HTTP_404_NOT_FOUND, "version_not_found", "version not found")
    return await _link(session, owner, version, position, None)


async def school_link(session: AsyncSession, actor: User, school: School, course_id: uuid.UUID, position: int | None,
                      teacher_id: uuid.UUID | None = None) -> dict:
    """``teacher_id``: a teacher (not admin) needs a live teacher licence (5d)."""
    version = await school_version(session, school, course_id, teacher_id)
    return await _link(session, actor, version, position, school.id)


async def school_version(session: AsyncSession, school: School, course_id: uuid.UUID,
                         teacher_id: uuid.UUID | None = None) -> ContentVersion:
    """The published version of a course this school may use NOW (also the rule of tracked launches, 6a)."""
    if not school.active:  # the owner passes the school door even for a school that is off; links never do
        raise CodedError(status.HTTP_403_FORBIDDEN, "school_off", "this school is turned off")
    if not any(course.id == course_id for course, *_ in await grants.school_courses(session, school.id, teacher_id=teacher_id)):
        raise CodedError(status.HTTP_404_NOT_FOUND, "course_not_found", "course not found")  # also: another school's course
    return (await session.execute(select(ContentVersion).where(
        ContentVersion.course_id == course_id, ContentVersion.status == "published"))).scalar_one()
