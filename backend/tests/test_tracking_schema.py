"""Group 6a, step 1: the database rules of migration 0007, bypassing the app (the gateway rules are the app's job)."""
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db import AsyncSessionLocal
from app.models import (
    Cmi5Launch, Cmi5Refusal, Cmi5Registration, ContentAu, ContentEvent, ProgressAu, ProgressCourse, User,
)

from .conftest import make_school, make_user
from .test_content_grants import make_course

NOW = datetime(2026, 12, 17, tzinfo=timezone.utc)
AU = "urn:test:inv:c:au1"


async def setup():
    a = await make_school("School A")
    stu = await make_user("student", email="s.a@example.test", school=a)
    owner = await make_user("owner", email="owner@example.test")
    c, (v,) = await make_course()
    async with AsyncSessionLocal() as s:
        au = ContentAu(version_id=v.id, au_id=AU, title="Invented lesson", launch_path="index.html", launch_method="AnyWindow",
                       move_on="Completed", position=1)
        reg = Cmi5Registration(user_id=stu.id, course_id=c.id, school_id=a.id, is_test=False)
        s.add_all([au, reg])
        await s.commit()
        return dict(a=a, stu=stu, owner=owner, c=c.id, v=v.id, au=au.id, reg=reg.id)


def launch(x, **kw):
    base = dict(registration_id=x["reg"], version_id=x["v"], au_row_id=x["au"], launch_mode="Normal", fetch_hash=os.urandom(8).hex(),
                launched_at=NOW, expires_at=NOW + timedelta(hours=3))
    base.update(kw)
    return Cmi5Launch(**base)


async def refused(row):
    async with AsyncSessionLocal() as s:
        s.add(row)
        with pytest.raises(IntegrityError):
            await s.commit()


async def accepted(*rows):
    async with AsyncSessionLocal() as s:
        s.add_all(rows)
        await s.commit()


async def test_every_person_has_their_own_tracking_id():
    await setup()
    await make_user("teacher", email="t@example.test")
    async with AsyncSessionLocal() as s:
        ids = (await s.execute(select(User.tracking_id))).scalars().all()
    assert len(ids) == 3 and None not in ids and len(set(ids)) == 3


async def test_one_real_registration_per_person_and_course_and_one_open_test():
    x = await setup()
    await refused(Cmi5Registration(user_id=x["stu"].id, course_id=x["c"], school_id=x["a"].id, is_test=False))
    # The owner's tests need no school; one open test at a time, ended ones stay.
    await accepted(Cmi5Registration(user_id=x["owner"].id, course_id=x["c"], is_test=True))
    await refused(Cmi5Registration(user_id=x["owner"].id, course_id=x["c"], is_test=True))
    await accepted(Cmi5Registration(user_id=x["owner"].id, course_id=x["c"], is_test=True, created_at=NOW, ended_at=NOW))
    for bad in (
        Cmi5Registration(user_id=x["owner"].id, course_id=x["c"], is_test=False),                      # real use needs a school
        Cmi5Registration(user_id=x["stu"].id, course_id=x["c"], school_id=x["a"].id, is_test=False, ended_at=NOW),  # real never ends
        Cmi5Registration(user_id=x["stu"].id, course_id=x["c"], is_test=True, created_at=NOW, ended_at=NOW - timedelta(1)),
    ):
        await refused(bad)


async def test_launch_rules():
    x = await setup()
    later = NOW + timedelta(minutes=1)
    await accepted(launch(x), launch(x, fetch_used_at=later, token_hash="t1", initialized_at=later, terminated_at=later),
                   launch(x, launch_mode="Browse", abandoned_at=later))
    for bad in (
        launch(x, launch_mode="Normal "),
        launch(x, expires_at=NOW),                                          # expiry after the launch
        launch(x, token_hash="t2"),                                         # a token only after the fetch
        launch(x, fetch_used_at=later),                                     # a fetch gives a token
        launch(x, initialized_at=later),                                    # initialized before the fetch
        launch(x, fetch_used_at=later, token_hash="t3", terminated_at=later),  # terminated before initialized
        launch(x, fetch_used_at=later, token_hash="t4", initialized_at=later, terminated_at=later, abandoned_at=later),
    ):
        await refused(bad)
    async with AsyncSessionLocal() as s:
        h = (await s.execute(select(Cmi5Launch.fetch_hash))).scalars().first()
    await refused(launch(x, fetch_hash=h))                                  # fetch secrets and tokens are unique
    await refused(launch(x, fetch_used_at=later, token_hash="t1"))


async def test_progress_rules():
    x = await setup()
    await accepted(ProgressAu(registration_id=x["reg"], au_iri=AU, first_launched_at=NOW, last_at=NOW, satisfied_at=NOW,
                              score_scaled=0.75, seconds_spent=60),
                   ProgressCourse(registration_id=x["reg"], status="completed", satisfied_at=NOW, aus_satisfied=1, aus_counted=1))
    for bad in (
        ProgressAu(registration_id=x["reg"], au_iri=AU, first_launched_at=NOW, last_at=NOW),          # one row per AU
        ProgressAu(registration_id=x["reg"], au_iri="b", first_launched_at=NOW, last_at=NOW, score_scaled=1.5),
        ProgressAu(registration_id=x["reg"], au_iri="c", first_launched_at=NOW, last_at=NOW, seconds_spent=-1),
        ProgressAu(registration_id=x["reg"], au_iri="d", first_launched_at=NOW, last_at=NOW, satisfied_at=NOW - timedelta(1)),
    ):
        await refused(bad)
    async with AsyncSessionLocal() as s:
        pc = await s.get(ProgressCourse, x["reg"])
        for field, value in (("status", "done"), ("aus_satisfied", 2), ("status", "failed"), ("seconds_spent", -5)):
            old = getattr(pc, field)
            setattr(pc, field, value)
            with pytest.raises(IntegrityError):
                await s.commit()
            await s.rollback()
            pc = await s.get(ProgressCourse, x["reg"])
            assert getattr(pc, field) == old


async def test_refusal_counts_and_the_new_history_action():
    x = await setup()
    await accepted(Cmi5Refusal(version_id=x["v"], au_iri=AU, rule="second_completed"),
                   ContentEvent(course_id=x["c"], version_id=x["v"], actor_id=x["owner"].id, action="test_launched"))
    for bad in (
        Cmi5Refusal(version_id=x["v"], au_iri=AU, rule="second_completed"),  # one counter per (version, AU, rule)
        Cmi5Refusal(version_id=x["v"], au_iri=AU, rule="Bad Rule"),
        Cmi5Refusal(version_id=x["v"], au_iri=AU, rule="x", count=0),
    ):
        await refused(bad)


async def test_tracking_history_is_never_deleted_with_a_person():
    x = await setup()
    async with AsyncSessionLocal() as s:
        await s.delete(await s.get(User, x["stu"].id))
        with pytest.raises(IntegrityError):
            await s.commit()


def test_0007_down_and_up_again():
    """Down to 0006 and back to head on the test database (empty tables after other tests)."""
    here = os.path.dirname(os.path.dirname(__file__))
    for args in (("downgrade", "0006"), ("upgrade", "head")):
        subprocess.run([sys.executable, "-m", "alembic", *args], cwd=here, check=True)
