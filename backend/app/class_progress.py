"""Group 6c: the Progress table of ONE class: one row per active student, one column per course that matters to the
class, each cell the student's REAL progress (never a test) and their licence state.

Who: the people who see the class's students (app/classes.py ``can_roster``): school admins (and the owner), teachers of
the class, coordinators of a teacher of the class (read only, owner answer to GROUP-6-PLAN section 8). Students and
parents: no.

Columns: the courses the class is licensed for now, plus every course of this school that one of the class's students
holds a live or waiting student licence for (given by hand). Courses of other schools never appear.
A cell: licence state (live / waiting / ended / none) and, when the student has opened the course, status, "x of y",
time, last opened. Only progress tables are read (never the LRS); nothing about answers."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (Class, ClassStudent, Cmi5Registration, ContentClassLicence, ContentCourse, ContentGrant,
                        ContentLicence, ContentVersion, ProgressCourse, User)


async def table(session: AsyncSession, cls: Class) -> dict:
    students = (await session.execute(
        select(User.id, User.display_name).join(ClassStudent, ClassStudent.student_id == User.id)
        .where(ClassStudent.class_id == cls.id, ClassStudent.status == "active")
        .order_by(func.lower(User.display_name), User.id))).all()
    ids = [sid for sid, _ in students]

    # Courses: licensed to the class now, or held (live / waiting) by one of its students in this school.
    class_courses = select(ContentGrant.course_id).join(ContentClassLicence, ContentClassLicence.grant_id == ContentGrant.id).where(
        ContentClassLicence.class_id == cls.id, ContentClassLicence.ended_at.is_(None), ContentGrant.status == "active")
    held = select(ContentGrant.course_id).join(ContentLicence, ContentLicence.grant_id == ContentGrant.id).where(
        ContentLicence.school_id == cls.school_id, ContentLicence.role == "student", ContentLicence.state != "ended",
        ContentLicence.user_id.in_(ids))
    wanted = ContentCourse.id.in_(class_courses) | ContentCourse.id.in_(held) if ids else ContentCourse.id.in_(class_courses)
    courses = (await session.execute(select(ContentCourse.id, ContentCourse.title).where(wanted)
                                     .order_by(func.lower(ContentCourse.title), ContentCourse.id))).all()
    course_ids = [cid for cid, _ in courses]

    au_counts = {cid: n for cid, n in (await session.execute(
        select(ContentVersion.course_id, ContentVersion.au_count).where(
            ContentVersion.course_id.in_(course_ids), ContentVersion.status == "published"))).all()} if course_ids else {}

    # Licence state per (student, course) in THIS school: an open one wins over ended ones.
    lic: dict[tuple, str] = {}
    if ids and course_ids:
        rows = (await session.execute(
            select(ContentLicence, ContentGrant.course_id).join(ContentGrant, ContentGrant.id == ContentLicence.grant_id)
            .where(ContentLicence.school_id == cls.school_id, ContentLicence.role == "student",
                   ContentLicence.user_id.in_(ids), ContentGrant.course_id.in_(course_ids),
                   ContentLicence.ended_reason.is_distinct_from("replaced"))
            .order_by(ContentLicence.created_at, ContentLicence.id))).all()
        for row, cid in rows:
            key = (row.user_id, cid)
            if key not in lic or lic[key] == "ended" or row.state != "ended":
                lic[key] = row.state

    prog: dict[tuple, ProgressCourse | None] = {}
    if ids and course_ids:
        for reg, pc in (await session.execute(
                select(Cmi5Registration, ProgressCourse)
                .outerjoin(ProgressCourse, ProgressCourse.registration_id == Cmi5Registration.id)
                .where(Cmi5Registration.user_id.in_(ids), Cmi5Registration.course_id.in_(course_ids),
                       Cmi5Registration.is_test.is_(False)))).all():
            prog[(reg.user_id, reg.course_id)] = pc

    out_rows = []
    for sid, name in students:
        cells = []
        for cid in course_ids:
            state = lic.get((sid, cid), "none")
            opened = (sid, cid) in prog
            pc = prog.get((sid, cid))
            cells.append({
                "course_id": cid, "licence": state, "opened": opened,
                "status": pc.status if pc else "not_started",
                "aus_satisfied": pc.aus_satisfied if pc else 0,
                "aus_counted": pc.aus_counted if pc else au_counts.get(cid, 0),
                "seconds_spent": pc.seconds_spent if pc else 0,
                "last_at": pc.last_at if pc else None,
            })
        out_rows.append({"student_id": sid, "display_name": name, "cells": cells})
    return {"class_id": cls.id, "class_name": cls.name,
            "courses": [{"course_id": cid, "title": title, "au_count": au_counts.get(cid, 0)} for cid, title in courses],
            "students": out_rows}
