"""Group 5b: a course after upload (title, tags, retire), its versions (publish, withdraw), grants to schools and what a
school sees ("Our content"). Courses here are rows made in code (no package needed) except where the upload path is the
point. Everything is invented."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import content_grants
from app.db import AsyncSessionLocal
from app.models import ContentCourse, ContentEvent, ContentGrant, ContentVersion, School

from .conftest import bearer, make_school, make_user, token_for
from .test_content_upload import make_zip, package, publish, staged_ok

NOW = datetime.now(timezone.utc)
AU = "urn:test:inv:c:au1"


async def make_course(title="Invented course", versions=(("published", [AU]),), status="active", cmi5="urn:test:inv:c") -> tuple:
    """A course with versions given as (status, au_ids), numbered 1, 2, ... in order."""
    async with AsyncSessionLocal() as s:
        c = ContentCourse(cmi5_course_id=cmi5, title=title, status=status)
        s.add(c)
        await s.flush()
        made = []
        for n, (st, ids) in enumerate(versions, start=1):
            v = ContentVersion(course_id=c.id, number=n, status=st, storage_prefix=f"courses/{c.id}/v{n}", sha256="0" * 64,
                               size_bytes=10, file_count=2, au_count=len(ids), au_ids=list(ids),
                               published_at=NOW if st in ("published", "withdrawn") else None)
            s.add(v)
            await s.flush()
            made.append(v)
        await s.commit()
        return c, made


async def setup():
    a = await make_school("School A")
    b = await make_school("School B")
    await make_user("owner", email="owner@example.test")
    await make_user("school_admin", email="admin.a@example.test", school=a)
    await make_user("teacher", email="teacher.a@example.test", school=a)
    await make_user("coordinator", email="coord.a@example.test", school=a)
    await make_user("student", email="student.a@example.test", school=a)
    await make_user("parent", email="parent.a@example.test", school=a)
    await make_user("school_admin", email="admin.b@example.test", school=b)
    return a, b


async def h(client, email="owner@example.test"):
    return bearer(await token_for(client, email))


def iso(d: datetime) -> str:
    return d.isoformat()


async def give(client, course_id, school_id, starts=None, ends=None):
    body = {"school_id": str(school_id)}
    if starts is not None:
        body["starts_at"] = iso(starts)
    if ends is not None:
        body["ends_at"] = iso(ends)
    return await client.post(f"/api/admin/content/courses/{course_id}/grants", headers=await h(client), json=body)


async def ours(client, school, email):
    return await client.get(f"/api/schools/{school.id}/content", headers=await h(client, email))


def grant_of(detail: dict, school_id) -> dict:
    return next(g for g in detail["grants"] if g["school_id"] == str(school_id) and g["status"] == "active")


async def events(course_id) -> list[str]:
    async with AsyncSessionLocal() as s:
        return list((await s.execute(select(ContentEvent.action).where(ContentEvent.course_id == course_id)
                                     .order_by(ContentEvent.created_at, ContentEvent.id))).scalars())


# --- Live-now: one definition ------------------------------------------------------------------------------------------

def _g(status="active", starts=NOW, ends=None) -> ContentGrant:
    return ContentGrant(status=status, starts_at=starts, ends_at=ends)


@pytest.mark.parametrize("grant,live", [
    (_g(starts=NOW), True),                                          # starts exactly now
    (_g(starts=NOW + timedelta(seconds=1)), False),                  # not started
    (_g(starts=NOW - timedelta(days=1), ends=NOW), False),           # ends exactly now: over
    (_g(starts=NOW - timedelta(days=1), ends=NOW + timedelta(seconds=1)), True),
    (_g(starts=NOW - timedelta(days=1), ends=None), True),           # no end
    (_g(status="revoked", starts=NOW - timedelta(days=1)), False),
])
def test_is_live_at_its_edges(grant, live):
    assert content_grants.is_live(grant, NOW) is live


async def test_sql_and_python_live_rules_agree():
    a = await make_school("School A")
    c, _ = await make_course()
    cases = [(NOW, None), (NOW + timedelta(hours=1), None), (NOW - timedelta(days=2), NOW - timedelta(days=1)),
             (NOW - timedelta(days=1), NOW + timedelta(days=1))]
    for starts, ends in cases:
        async with AsyncSessionLocal() as s:
            await s.execute(ContentGrant.__table__.delete())
            g = ContentGrant(course_id=c.id, school_id=a.id, starts_at=starts, ends_at=ends)
            s.add(g)
            await s.commit()
            in_sql = (await s.execute(select(ContentGrant.id).where(content_grants.live_condition(NOW)))).first() is not None
            assert in_sql is content_grants.is_live(g, NOW), (starts, ends)


# --- Grants ----------------------------------------------------------------------------------------------------------

async def test_nothing_is_granted_by_default(client):
    a, _ = await setup()
    await make_course()
    r = await ours(client, a, "admin.a@example.test")
    assert r.status_code == 200 and r.json() == []


async def test_grant_shows_the_course_to_that_school_only(client):
    a, b = await setup()
    c, _ = await make_course(title="Waves", cmi5="urn:test:inv:waves")
    r = await give(client, c.id, a.id, ends=NOW + timedelta(days=30))
    assert r.status_code == 201, r.text
    g = grant_of(r.json(), a.id)
    assert g["live"] and g["school_name"] == "School A" and g["granted_by_name"]
    assert r.json()["live_schools"] == 1
    assert (await ours(client, a, "teacher.a@example.test")).json() == []  # 5d: a teacher needs a teacher licence
    for who in ("admin.a@example.test",):
        rows = (await ours(client, a, who)).json()
        assert [x["title"] for x in rows] == ["Waves"]
        assert rows[0]["version_number"] == 1 and rows[0]["available_until"] is not None
        assert "cmi5_course_id" not in rows[0] and "versions" not in rows[0]
    assert (await ours(client, b, "admin.b@example.test")).json() == []
    assert await events(c.id) == ["granted"]


async def test_owner_sees_school_content_and_course_list_counts(client):
    a, _ = await setup()
    c, _ = await make_course()
    await give(client, c.id, a.id)
    assert [x["id"] for x in (await ours(client, a, "owner@example.test")).json()] == [str(c.id)]
    listed = (await client.get("/api/admin/content/courses", headers=await h(client))).json()
    assert listed[0]["live_schools"] == 1


async def test_who_may_read_our_content(client):
    a, b = await setup()
    for who in ("coord.a@example.test", "student.a@example.test", "parent.a@example.test"):
        assert (await ours(client, a, who)).status_code == 403, who
    # another school's people: the school does not exist for them
    assert (await ours(client, a, "admin.b@example.test")).status_code == 404
    assert (await client.get(f"/api/schools/{a.id}/content")).status_code == 401


async def test_school_routes_never_reach_owner_content_routes(client):
    a, _ = await setup()
    c, _ = await make_course()
    for method, url in (("GET", f"/api/admin/content/courses/{c.id}"), ("PATCH", f"/api/admin/content/courses/{c.id}"),
                        ("POST", f"/api/admin/content/courses/{c.id}/grants"),
                        ("POST", f"/api/admin/content/versions/{uuid.uuid4()}/publish"),
                        ("POST", f"/api/admin/content/grants/{uuid.uuid4()}/revoke")):
        r = await client.request(method, url, headers=await h(client, "admin.a@example.test"), json={})
        assert r.status_code == 403, (method, url, r.status_code)


async def test_one_active_grant_per_course_and_school(client):
    a, _ = await setup()
    c, _ = await make_course()
    assert (await give(client, c.id, a.id)).status_code == 201
    r = await give(client, c.id, a.id)
    assert r.status_code == 409 and r.json()["error_code"] == "grant_exists"
    async with AsyncSessionLocal() as s:  # and the database refuses it too
        s.add(ContentGrant(course_id=c.id, school_id=a.id, starts_at=NOW))
        with pytest.raises(IntegrityError):
            await s.commit()


async def test_period_rules(client):
    a, _ = await setup()
    c, _ = await make_course()
    r = await give(client, c.id, a.id, starts=NOW, ends=NOW)
    assert r.status_code == 422 and r.json()["error_code"] == "grant_bad_period"
    r = await give(client, c.id, a.id, starts=NOW, ends=NOW - timedelta(days=1))
    assert r.status_code == 422
    r = await client.post(f"/api/admin/content/courses/{c.id}/grants", headers=await h(client),
                          json={"school_id": str(a.id), "starts_at": "2026-12-01T00:00:00"})  # no time zone
    assert r.status_code == 422 and r.json()["error_code"] == "grant_bad_period"
    async with AsyncSessionLocal() as s:  # the database CHECK as well
        s.add(ContentGrant(course_id=c.id, school_id=a.id, starts_at=NOW, ends_at=NOW - timedelta(seconds=1)))
        with pytest.raises(IntegrityError):
            await s.commit()


async def test_future_and_ended_grants_are_not_shown_to_the_school(client):
    a, _ = await setup()
    c, _ = await make_course()
    r = await give(client, c.id, a.id, starts=NOW + timedelta(days=3))
    assert r.status_code == 201 and grant_of(r.json(), a.id)["live"] is False
    assert (await ours(client, a, "admin.a@example.test")).json() == []
    gid = grant_of(r.json(), a.id)["id"]
    r = await client.patch(f"/api/admin/content/grants/{gid}", headers=await h(client),
                           json={"starts_at": iso(NOW - timedelta(days=10)), "ends_at": iso(NOW - timedelta(days=1))})
    assert r.status_code == 200 and grant_of(r.json(), a.id)["live"] is False
    assert (await ours(client, a, "admin.a@example.test")).json() == []
    r = await client.patch(f"/api/admin/content/grants/{gid}", headers=await h(client),
                           json={"starts_at": iso(NOW - timedelta(days=10)), "ends_at": None})
    assert grant_of(r.json(), a.id)["live"] is True
    assert len((await ours(client, a, "admin.a@example.test")).json()) == 1
    assert await events(c.id) == ["granted", "grant_changed", "grant_changed"]


async def test_revoke_keeps_history_and_a_new_grant_can_follow(client):
    a, _ = await setup()
    c, _ = await make_course()
    gid = grant_of((await give(client, c.id, a.id)).json(), a.id)["id"]
    r = await client.post(f"/api/admin/content/grants/{gid}/revoke", headers=await h(client))
    assert r.status_code == 200
    old = next(g for g in r.json()["grants"] if g["id"] == gid)
    assert old["status"] == "revoked" and old["revoked_at"] and old["revoked_by_name"] and old["live"] is False
    assert (await ours(client, a, "admin.a@example.test")).json() == []
    again = await client.post(f"/api/admin/content/grants/{gid}/revoke", headers=await h(client))
    assert again.status_code == 409 and again.json()["error_code"] == "grant_revoked"
    changed = await client.patch(f"/api/admin/content/grants/{gid}", headers=await h(client), json={"starts_at": iso(NOW)})
    assert changed.status_code == 409
    r = await give(client, c.id, a.id)
    assert r.status_code == 201 and len(r.json()["grants"]) == 2
    assert len((await ours(client, a, "admin.a@example.test")).json()) == 1
    assert await events(c.id) == ["granted", "revoked", "granted"]


async def test_grant_errors(client):
    a, _ = await setup()
    c, _ = await make_course(status="retired")
    r = await give(client, c.id, a.id)
    assert r.status_code == 409 and r.json()["error_code"] == "course_retired"
    c2, _ = await make_course(cmi5="urn:test:inv:other")
    r = await give(client, c2.id, uuid.uuid4())
    assert r.status_code == 404 and r.json()["error_code"] == "school_not_found"
    r = await give(client, uuid.uuid4(), a.id)
    assert r.status_code == 404 and r.json()["error_code"] == "course_not_found"
    r = await client.patch(f"/api/admin/content/grants/{uuid.uuid4()}", headers=await h(client), json={"starts_at": iso(NOW)})
    assert r.status_code == 404 and r.json()["error_code"] == "grant_not_found"


async def test_a_switched_off_school_sees_nothing_but_the_owner_still_does(client):
    a, _ = await setup()
    c, _ = await make_course()
    await give(client, c.id, a.id)
    async with AsyncSessionLocal() as s:
        (await s.get(School, a.id)).active = False
        await s.commit()
    assert (await ours(client, a, "admin.a@example.test")).status_code == 403
    detail = (await client.get(f"/api/admin/content/courses/{c.id}", headers=await h(client))).json()
    assert grant_of(detail, a.id)["school_active"] is False


# --- What makes a course visible -------------------------------------------------------------------------------------

async def test_a_school_sees_only_active_courses_with_a_published_version(client):
    a, _ = await setup()
    draft_only, _ = await make_course(title="Draft only", versions=(("draft", [AU]),), cmi5="urn:test:inv:d")
    retired, _ = await make_course(title="Retired", status="active", cmi5="urn:test:inv:r")
    shown, _ = await make_course(title="Shown", cmi5="urn:test:inv:s")
    for c in (draft_only, retired, shown):
        assert (await give(client, c.id, a.id)).status_code == 201
    r = await client.patch(f"/api/admin/content/courses/{retired.id}", headers=await h(client), json={"status": "retired"})
    assert r.status_code == 200 and r.json()["status"] == "retired"
    assert [x["title"] for x in (await ours(client, a, "admin.a@example.test")).json()] == ["Shown"]
    # making it active again brings it back (the grant was kept)
    await client.patch(f"/api/admin/content/courses/{retired.id}", headers=await h(client), json={"status": "active"})
    assert [x["title"] for x in (await ours(client, a, "admin.a@example.test")).json()] == ["Retired", "Shown"]


async def test_edit_title_and_tags(client):
    await setup()
    c, _ = await make_course()
    r = await client.patch(f"/api/admin/content/courses/{c.id}", headers=await h(client),
                           json={"title": "  Électricité – Condensateurs ", "subject": "Physique", "grade": "G11", "chapter": "13"})
    d = r.json()
    assert (d["title"], d["subject"], d["grade"], d["chapter"]) == ("Électricité – Condensateurs", "Physique", "G11", "13")
    r = await client.patch(f"/api/admin/content/courses/{c.id}", headers=await h(client), json={"chapter": "  "})
    assert r.json()["chapter"] is None and r.json()["subject"] == "Physique"  # only what was sent changes
    r = await client.patch(f"/api/admin/content/courses/{c.id}", headers=await h(client), json={"title": "   "})
    assert r.status_code == 422 and r.json()["error_code"] == "course_title_required"
    r = await client.patch(f"/api/admin/content/courses/{c.id}", headers=await h(client), json={"subject": "x" * 121})
    assert r.status_code == 422
    r = await client.patch(f"/api/admin/content/courses/{c.id}", headers=await h(client), json={"status": "deleted"})
    assert r.status_code == 422


# --- Versions --------------------------------------------------------------------------------------------------------

async def test_publish_a_draft_withdraws_the_published_one_in_one_step(client):
    a, _ = await setup()
    c, (v1, v2) = await make_course(versions=(("published", [AU]), ("draft", [AU, AU + "b"])))
    await give(client, c.id, a.id)
    r = await client.post(f"/api/admin/content/versions/{v2.id}/publish", headers=await h(client))
    assert r.status_code == 200
    by_number = {v["number"]: v["status"] for v in r.json()["versions"]}
    assert by_number == {1: "withdrawn", 2: "published"}
    assert (await ours(client, a, "admin.a@example.test")).json()[0]["version_number"] == 2
    # going back: the withdrawn version 1 may be published again (it was published before)
    r = await client.post(f"/api/admin/content/versions/{v1.id}/publish", headers=await h(client))
    assert {v["number"]: v["status"] for v in r.json()["versions"]} == {1: "published", 2: "withdrawn"}
    assert sorted(await events(c.id)) == ["granted", "published", "published", "withdrawn", "withdrawn"]  # pairs share one transaction time
    # publishing the published version again changes nothing
    r = await client.post(f"/api/admin/content/versions/{v1.id}/publish", headers=await h(client))
    assert r.status_code == 200 and len(await events(c.id)) == 5


async def test_a_draft_must_keep_every_published_activity_id(client):
    await setup()
    c, (_v1, v2) = await make_course(versions=(("published", [AU, AU + "b"]), ("draft", [AU])))
    r = await client.post(f"/api/admin/content/versions/{v2.id}/publish", headers=await h(client))
    assert r.status_code == 422 and r.json()["error_code"] == "au_ids_missing" and AU + "b" in r.json()["detail"]
    async with AsyncSessionLocal() as s:
        assert (await s.get(ContentVersion, v2.id)).status == "draft"


async def test_withdraw_hides_the_course_from_schools(client):
    a, _ = await setup()
    c, (v1,) = await make_course()
    await give(client, c.id, a.id)
    r = await client.post(f"/api/admin/content/versions/{v1.id}/withdraw", headers=await h(client))
    assert r.status_code == 200 and r.json()["versions"][0]["status"] == "withdrawn"
    assert (await ours(client, a, "admin.a@example.test")).json() == []
    r = await client.post(f"/api/admin/content/versions/{v1.id}/withdraw", headers=await h(client))
    assert r.status_code == 409 and r.json()["error_code"] == "version_not_published"
    r = await client.post(f"/api/admin/content/versions/{uuid.uuid4()}/withdraw", headers=await h(client))
    assert r.status_code == 404


async def test_course_detail_has_versions_grants_and_history(client):
    a, b = await setup()
    c, (v1,) = await make_course()
    await give(client, c.id, a.id)
    gid = grant_of((await give(client, c.id, b.id)).json(), b.id)["id"]
    await client.post(f"/api/admin/content/grants/{gid}/revoke", headers=await h(client))
    d = (await client.get(f"/api/admin/content/courses/{c.id}", headers=await h(client))).json()
    assert [v["number"] for v in d["versions"]] == [1]
    assert [(g["school_name"], g["status"]) for g in d["grants"]] == [("School A", "active"), ("School B", "revoked")]
    assert [e["action"] for e in d["events"]] == ["revoked", "granted", "granted"]
    assert {e["school_name"] for e in d["events"]} == {"School A", "School B"} and d["events"][0]["actor_name"]
    assert (await client.get(f"/api/admin/content/courses/{uuid.uuid4()}", headers=await h(client))).status_code == 404


async def test_uploaded_package_then_grant_end_to_end(client):
    """The real path: upload a package (5a), publish it, grant it, the school sees it."""
    a, _ = await setup()
    up = await staged_ok(client, make_zip(package()))
    assert (await publish(client, up["upload_id"])).status_code == 201
    course = (await client.get("/api/admin/content/courses", headers=await h(client))).json()[0]
    assert (await give(client, course["id"], a.id)).status_code == 201
    rows = (await ours(client, a, "admin.a@example.test")).json()
    assert [x["title"] for x in rows] == ["Invented lesson"] and rows[0]["au_count"] == 1


async def test_seed_reset_removes_demo_grants_first():
    """--reset deletes the demo schools; their grants (and history lines) must not block it, and courses stay."""
    from app import seed_dev
    a = await make_school("School A")
    owner = await make_user("owner", email="owner@example.test")
    c, _ = await make_course()
    async with AsyncSessionLocal() as s:
        s.add(ContentGrant(course_id=c.id, school_id=a.id, starts_at=NOW, granted_by=owner.id))
        s.add(ContentEvent(course_id=c.id, school_id=a.id, actor_id=owner.id, action="granted"))
        await s.commit()
        await seed_dev._remove_demo(s)
    async with AsyncSessionLocal() as s:
        assert await s.get(ContentCourse, c.id) is not None
        assert (await s.execute(select(ContentGrant))).first() is None
