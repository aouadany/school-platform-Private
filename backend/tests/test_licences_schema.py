"""Group 5d, step 1: the database rules of migration 0006, bypassing the app (seat COUNTS are the app's job, step 2)."""
import os
import subprocess
import sys
from datetime import datetime, timezone

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.db import AsyncSessionLocal
from app.models import (
    Class, ClassStudent, ContentClassLicence, ContentGrant, ContentLicence, ContentLicenceNotice, Membership,
)

from .conftest import make_school, make_user
from .test_content_grants import make_course

NOW = datetime(2026, 12, 17, tzinfo=timezone.utc)


async def setup():
    a = await make_school("School A")
    b = await make_school("School B")
    stu = await make_user("student", email="s.a@example.test", school=a)
    tea = await make_user("teacher", email="t.a@example.test", school=a)
    stu_b = await make_user("student", email="s.b@example.test", school=b)
    c, _ = await make_course()
    async with AsyncSessionLocal() as s:
        g = ContentGrant(course_id=c.id, school_id=a.id, starts_at=NOW, student_seats=30, teacher_seats=2)
        cls = Class(school_id=a.id, name="7A")
        s.add_all([g, cls])
        await s.flush()
        s.add(ClassStudent(class_id=cls.id, school_id=a.id, student_id=stu.id, status="active"))
        cl = ContentClassLicence(grant_id=g.id, school_id=a.id, class_id=cls.id)
        s.add(cl)
        await s.commit()
        return dict(a=a, b=b, stu=stu, tea=tea, stu_b=stu_b, g=g.id, cls=cls.id, cl=cl.id)


def live(x, user, role="student", **kw):
    base = dict(grant_id=x["g"], school_id=x["a"].id, user_id=user.id, role=role, source="person", state="live", started_at=NOW)
    base.update(kw)
    return ContentLicence(**base)


async def refused(row):
    async with AsyncSessionLocal() as s:
        s.add(row)
        with pytest.raises(IntegrityError):
            await s.commit()


async def test_good_rows_are_accepted():
    x = await setup()
    async with AsyncSessionLocal() as s:
        s.add_all([live(x, x["stu"], source="class", class_licence_id=x["cl"]), live(x, x["tea"], role="teacher")])
        await s.commit()
        n = ContentLicenceNotice(grant_id=x["g"], school_id=x["a"].id, student_count=1, teacher_count=0)
        s.add(n)
        await s.commit()


async def test_the_database_refuses_bad_licences():
    x = await setup()
    for bad in (
        live(x, x["stu_b"]),                                              # a student of another school
        live(x, x["stu"], school_id=x["b"].id),                           # grant of school A filed under school B
        live(x, x["stu"], role="teacher"),                                # not a teacher in that school
        live(x, x["tea"], role="teacher", source="class", class_licence_id=x["cl"]),  # teachers only by hand
        live(x, x["stu"], source="class"),                                # class source without its class licence
        live(x, x["stu"], class_licence_id=x["cl"]),                      # class licence on a by-hand licence
        live(x, x["stu"], started_at=None),                               # live without a start
        live(x, x["stu"], state="waiting", started_at=None),              # waiting by hand
        live(x, x["stu"], state="ended"),                                 # ended without a reason or time
        live(x, x["stu"], state="ended", ended_at=NOW, ended_reason="lost"),
        live(x, x["stu"], role="parent"),
        live(x, x["stu"], state="paused"),
    ):
        await refused(bad)


async def test_one_open_licence_per_grant_and_person_and_one_class_licence_on():
    x = await setup()
    async with AsyncSessionLocal() as s:
        s.add(live(x, x["stu"]))
        await s.commit()
    await refused(live(x, x["stu"], state="waiting", source="class", class_licence_id=x["cl"], started_at=None))
    async with AsyncSessionLocal() as s:  # ended rows are history: any number of them
        for _ in range(2):
            s.add(live(x, x["stu"], state="ended", ended_at=NOW, ended_reason="revoked"))
        await s.commit()
    await refused(ContentClassLicence(grant_id=x["g"], school_id=x["a"].id, class_id=x["cls"]))


async def test_seat_numbers():
    x = await setup()
    async with AsyncSessionLocal() as s:
        g = await s.get(ContentGrant, x["g"])
        for bad in (-1, 100001):
            g.student_seats = bad
            with pytest.raises(IntegrityError):
                await s.commit()
            await s.rollback()
            g = await s.get(ContentGrant, x["g"])
        g.student_seats, g.teacher_seats = None, 0  # unlimited / none
        await s.commit()


async def test_removing_the_role_removes_the_licences_but_a_class_licence_keeps_its_class():
    x = await setup()
    async with AsyncSessionLocal() as s:
        s.add(live(x, x["tea"], role="teacher"))
        await s.commit()
        await s.execute(delete(Membership).where(Membership.user_id == x["tea"].id))
        await s.commit()
        assert (await s.execute(select(ContentLicence))).scalars().all() == []
        with pytest.raises(IntegrityError):
            await s.execute(delete(Class).where(Class.id == x["cls"]))
            await s.commit()


def test_0006_down_and_up_again():
    """Down to 0005 and back to head on the test database (empty tables after other tests)."""
    here = os.path.dirname(os.path.dirname(__file__))
    for step in ("0005", "head"):
        subprocess.run([sys.executable, "-m", "alembic", "downgrade" if step == "0005" else "upgrade", step], cwd=here, check=True)
