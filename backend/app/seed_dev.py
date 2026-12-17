"""Recreate the dev test data in one go (development only; new in this project, group 3).

    docker compose -f docker-compose.dev.yml run --rm api python -m app.seed_dev          (first time)
    docker compose -f docker-compose.dev.yml run --rm api python -m app.seed_dev --reset  (delete the demo data, make it again)

Makes: School A and School B (with four classes: three in A, one in B), an invented demo course granted to School A (5c); in A an admin, a coordinator (looking after two teachers), teachers, students (with and
without an email), a parent linked to a child; in B an admin, a teacher and a student; one person in both schools.
All invented, all @seed.example.test.

- The TEMPORARY passwords are generated and written ONLY to a git-ignored local file (default /app/.local/dev-logins.txt,
  which is ./.local/dev-logins.txt on the laptop). They are never printed or logged.
- Refuses to run unless APP_ENV is "development". --reset removes only the demo people and the two demo schools."""
import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import delete, or_, select

from app import accounts, password_history, usernames
from app.content_store import get_store
from app.db import AsyncSessionLocal, engine
from app.models import Class, ClassCode, ClassStudent, ClassTeacher, ContentAu, ContentCourse, ContentEvent, ContentGrant, ContentVersion, CoordinatorTeacher, JoinEvent, Membership, ParentLink, School, User

DOMAIN = "seed.example.test"
SCHOOLS = ("School A", "School B")
LOGINS_FILE = Path(os.environ.get("DEV_LOGINS_FILE", "/app/.local/dev-logins.txt"))

# (school, first, last, roles, email or None)
PEOPLE = [
    ("School A", "Alice", "Admin", ["school_admin"], "alice.admin"),
    ("School A", "Carla", "Coordinator", ["coordinator"], "carla.coordinator"),
    ("School A", "Tom", "Teacher", ["teacher"], "tom.teacher"),
    ("School A", "Tina", "Teacher", ["teacher"], "tina.teacher"),
    ("School A", "Theo", "Teacher", ["teacher"], "theo.teacher"),  # not assigned to the coordinator
    ("School A", "Sam", "Student", ["student"], "sam.student"),
    ("School A", "Sally", "Student", ["student"], None),  # no email: signs in with a generated username
    ("School A", "Pat", "Parent", ["parent"], "pat.parent"),
    ("School B", "Bob", "Admin", ["school_admin"], "bob.admin"),
    ("School B", "Tess", "Teacher", ["teacher"], "tess.teacher"),
    ("School B", "Stan", "Student", ["student"], "stan.student"),
]
BOTH = ("Dana", "Both", "dana.both")  # teacher in A, school admin in B


async def _remove_demo(session) -> None:
    schools = list((await session.execute(select(School.id).where(School.name.in_(SCHOOLS)))).scalars())
    cond = User.email.like(f"%@{DOMAIN}")
    if schools:
        cond = or_(cond, User.home_school_id.in_(schools))
    if schools:  # classes first: a class with students cannot be deleted while they are in it
        # content grants of the demo schools (and their history lines) point at the school: removed first. The courses stay.
        for model in (ContentEvent, ContentGrant, JoinEvent, ClassCode, ClassStudent, ClassTeacher, Class):
            await session.execute(delete(model).where(model.school_id.in_(schools)))
    ids = list((await session.execute(select(User.id).where(cond, User.role != "owner"))).scalars())
    if ids:
        await session.execute(delete(User).where(User.id.in_(ids)))  # memberships, links, assignments cascade
    if schools:
        await session.execute(delete(School).where(School.id.in_(schools)))
    await session.commit()


DEMO_COURSE_ID = "urn:example:seed:demo-course"
DEMO_AU_ID = DEMO_COURSE_ID + ":lesson1"
DEMO_FILES = {
    "index.html": (b"<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><title>Demo lesson</title>"
                   b"<link rel=\"stylesheet\" href=\"style.css\"></head><body><h1>Demo lesson</h1>"
                   b"<p>An invented lesson made by the dev seed, to try the preview.</p><p id=\"js\">Script not run.</p>"
                   b"<script src=\"lesson.js\"></script></body></html>"),
    "style.css": b"body{font-family:sans-serif;margin:2rem}h1{color:#0e3a5f}",
    "lesson.js": b"document.getElementById('js').textContent='Script ran: the lesson files load from the content server.';",
}


async def _demo_course(session, school_id) -> None:
    """One invented, tiny course (group 5c) granted to School A only. Made once; later resets only grant it again. Its
    files are written to the content store; no real content is ever used."""
    course = (await session.execute(select(ContentCourse).where(ContentCourse.cmi5_course_id == DEMO_COURSE_ID))).scalar_one_or_none()
    if course is None:
        course = ContentCourse(cmi5_course_id=DEMO_COURSE_ID, title="Demo lesson (seed)", language="en", subject="Demo")
        session.add(course)
        await session.flush()
        prefix = f"courses/{course.id}/v1"
        store = get_store()
        for name, data in DEMO_FILES.items():
            store.put(f"{prefix}/files/{name}", data)
        version = ContentVersion(course_id=course.id, number=1, status="published", storage_prefix=prefix, sha256="0" * 64,
                                 size_bytes=sum(len(d) for d in DEMO_FILES.values()), file_count=len(DEMO_FILES), au_count=1,
                                 au_ids=[DEMO_AU_ID], published_at=datetime.now(timezone.utc))
        session.add(version)
        await session.flush()
        session.add(ContentAu(version_id=version.id, au_id=DEMO_AU_ID, title="Demo lesson", launch_path="index.html",
                              launch_method="AnyWindow", move_on="Completed", position=1))
    session.add(ContentGrant(course_id=course.id, school_id=school_id, starts_at=datetime.now(timezone.utc)))


async def seed(reset: bool = False) -> int:
    lines: list[str] = []
    async with AsyncSessionLocal() as session:
        exists = (await session.execute(select(School.id).where(School.name.in_(SCHOOLS)).limit(1))).first()
        if exists and not reset:
            raise ValueError("School A or School B already exists: use --reset to delete the demo data and make it again")
        if reset:
            await _remove_demo(session)
        schools = {n: School(name=n) for n in SCHOOLS}
        session.add_all(schools.values())
        await session.flush()
        made: dict[str, User] = {}

        async def person(school, first, last, roles, local, extra=()):
            email = f"{local}@{DOMAIN}" if local else None
            username = None if email else await usernames.new_username(session, first, last)
            user, temp = accounts.new_account(email=email, role="user", display_name=f"{first} {last}", first_name=first,
                                              last_name=last, username=username, home_school_id=schools[school].id)
            session.add(user)
            await session.flush()
            for sch, role in [(school, r) for r in roles] + list(extra):
                session.add(Membership(user_id=user.id, school_id=schools[sch].id, role=role))
            password_history.record(session, user_id=user.id, actor_id=None, kind="account_created")
            made[f"{first} {last}"] = user
            lines.append(f"{school:9} {'/'.join(roles + [r for _, r in extra]):14} {first} {last:12} "
                         f"{email or username:34} {temp}")

        for school, first, last, roles, local in PEOPLE:
            await person(school, first, last, roles, local)
        await person("School A", BOTH[0], BOTH[1], ["teacher"], BOTH[2], extra=[("School B", "school_admin")])
        await session.flush()
        a = schools["School A"].id
        session.add(ParentLink(parent_id=made["Pat Parent"].id, child_id=made["Sam Student"].id))
        for t in ("Tom Teacher", "Tina Teacher"):
            session.add(CoordinatorTeacher(school_id=a, coordinator_id=made["Carla Coordinator"].id, teacher_id=made[t].id))
        # Classes: Tom teaches 7A Maths (Sam, Sally), Tina teaches 8B Science (Sally), Theo (not Carla's) teaches 9C
        # History (nobody yet), School B has one class. A student who is also unassigned shows the coordinator's limits.
        def cls(school, name, grade, subject, teachers, students):
            c = Class(school_id=schools[school].id, name=name, grade=grade, subject=subject)
            session.add(c)
            return c, teachers, students
        planned = [cls("School A", "7A Maths", "7", "Maths", ["Tom Teacher"], ["Sam Student", "Sally Student"]),
                   cls("School A", "8B Science", "8", "Science", ["Tina Teacher"], ["Sally Student"]),
                   cls("School A", "9C History", "9", "History", ["Theo Teacher"], []),
                   cls("School B", "B1 Maths", "7", "Maths", ["Tess Teacher"], ["Stan Student"])]
        await session.flush()
        for c, teachers, students in planned:
            for name in teachers:
                session.add(ClassTeacher(class_id=c.id, school_id=c.school_id, teacher_id=made[name].id))
            for name in students:
                session.add(ClassStudent(class_id=c.id, school_id=c.school_id, student_id=made[name].id, status="active"))
        # Join codes (4b): 9C History (Theo, no students yet) has a live code (JNQP9C22, 7 days, 10 uses) that nobody used yet; 8B Science has a waiting
        # request from Sam (he asked with a code; the code is not shown anywhere, only the request).
        history, science = planned[2][0], planned[1][0]
        session.add(ClassCode(class_id=history.id, school_id=history.school_id, code="JNQP9C22", max_uses=10,
                              expires_at=datetime.now(timezone.utc) + timedelta(days=7), created_by=made["Theo Teacher"].id))
        waiting = ClassStudent(class_id=science.id, school_id=science.school_id, student_id=made["Sam Student"].id, status="pending",
                            requested_at=datetime.now(timezone.utc))
        session.add(waiting)
        session.add(JoinEvent(class_id=science.id, school_id=science.school_id, student_id=made["Sam Student"].id,
                              action="requested", actor_id=made["Sam Student"].id))
        await _demo_course(session, a)
        await session.commit()

    LOGINS_FILE.parent.mkdir(parents=True, exist_ok=True)
    LOGINS_FILE.write_text(
        "Dev test logins (temporary passwords: each person must choose their own at first sign-in; valid 7 days).\n"
        "This file is git-ignored. Do not share it.\n\n" + "\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


async def _main() -> int:
    if os.environ.get("APP_ENV") != "development":
        print("seed_dev: refused (only runs when APP_ENV is development)", file=sys.stderr)
        return 1
    try:
        count = await seed(reset="--reset" in sys.argv)
    except ValueError as exc:
        print(f"seed_dev: {exc}", file=sys.stderr)
        return 1
    finally:
        await engine.dispose()
    print(f"made {count} people in School A and School B; logins written to {LOGINS_FILE} (not shown here)")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main()))
