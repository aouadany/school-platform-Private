"""Group 5c: signed tokens, the content server (its own origin, no database) and preview links. Every package here is
invented and built in code; nothing real is in the repository."""
import logging
import os
import re
import time
import uuid
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

import content_server.main as cs
from app import package_check
from app.content_store import get_store
from app.db import AsyncSessionLocal
from app.models import ContentAu, ContentEvent, School
from content_server import tokens
from sqlalchemy import select

from .conftest import bearer, make_school, make_user, token_for
from .test_content_grants import NOW, give, make_course
from .test_content_upload import make_zip, package, publish, staged_ok

ORIGIN = os.environ["CONTENT_ORIGIN"]


@pytest_asyncio.fixture(autouse=True)
async def _fresh_redis():
    cs._redis = None  # one client per test (each test has its own event loop)
    await cs.redis_client().flushdb()
    yield
    await cs.redis_client().flushdb()
    await cs._redis.aclose()
    cs._redis = None


@pytest_asyncio.fixture
async def content():
    async with AsyncClient(transport=ASGITransport(app=cs.app), base_url="http://content.test") as c:
        yield c


def put_version(prefix: str, files: dict[str, bytes]) -> None:
    store = get_store()
    for name, data in files.items():
        store.put(f"{prefix}/files/{name}", data)


PFX = f"courses/{uuid.uuid4()}/v1"
FILES = {"index.html": b"<html><body>Hi</body></html>", "media/a b.mp3": bytes(range(256)) * 4, "notes.md": b"# not served",
         "css/s.css": b"body{}"}


def launch_url(prefix=PFX, lp="index.html", **kw) -> str:
    return "/launch?t=" + tokens.make_launch(prefix, "v-id", lp, **kw)


async def session_for(content, prefix=PFX, lp="index.html") -> str:
    r = await content.get(launch_url(prefix, lp))
    assert r.status_code == 302, r.text
    return r.headers["location"]


# --- Tokens ------------------------------------------------------------------------------------------------------------

def test_token_round_trip_and_refusals():
    t = tokens.make_launch(PFX, "v1", "index.html")
    assert tokens.read(t, "launch")["pfx"] == PFX
    with pytest.raises(tokens.TokenError):
        tokens.read(t, "session")  # wrong purpose
    payload, sig = t.split(".")
    for bad in (payload + "." + sig[:-2] + ("AA" if sig[-2:] != "AA" else "BB"), payload[:-2] + "xx." + sig, t + ".x", "", "a.b",
                "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2ln"):
        with pytest.raises(tokens.TokenError):
            tokens.read(bad, "launch")
    with pytest.raises(tokens.TokenError):
        tokens.read(tokens.make_launch(PFX, "v1", "index.html", now=time.time() - 61), "launch")  # expired
    with pytest.raises(ValueError):
        tokens.make_launch("courses/../../etc", "v1", "index.html")


def test_another_key_gives_another_signature(monkeypatch):
    t = tokens.make_launch(PFX, "v1", "index.html")
    monkeypatch.setenv("CONTENT_SIGNING_KEY", "x" * 64)
    with pytest.raises(tokens.TokenError):
        tokens.read(t, "launch")
    monkeypatch.setenv("CONTENT_SIGNING_KEY", "short")
    with pytest.raises(RuntimeError):
        tokens.make_launch(PFX, "v1", "index.html")


# --- Content server --------------------------------------------------------------------------------------------------

async def test_launch_works_once_then_serves_the_version(content):
    put_version(PFX, FILES)
    url = launch_url()
    r = await content.get(url)
    assert r.status_code == 302 and re.match(r"^/s/[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+/index\.html$", r.headers["location"])
    assert "set-cookie" not in r.headers
    assert (await content.get(url)).status_code == 404  # used once
    page = await content.get(r.headers["location"])
    assert page.status_code == 200 and page.text == "<html><body>Hi</body></html>"
    assert page.headers["content-type"].startswith("text/html")
    assert "set-cookie" not in page.headers


async def test_launch_keeps_the_query_of_the_launch_path(content):
    put_version(PFX, FILES)
    loc = await session_for(content, lp="index.html?lang=fr&x=1")
    assert loc.endswith("/index.html?lang=fr&x=1")


async def test_every_answer_has_the_protection_headers(content):
    put_version(PFX, FILES)
    loc = await session_for(content)
    for r in (await content.get(loc), await content.get("/nothing"), await content.get(launch_url())):
        h = r.headers
        assert h["x-content-type-options"] == "nosniff" and h["referrer-policy"] == "no-referrer"
        assert h["cache-control"] == "private, max-age=0, no-store"
        assert "frame-ancestors http://127.0.0.1:5173 http://localhost:5173" in h["content-security-policy"]


def test_csp_allows_authoring_tool_patterns_but_not_eval_or_other_sites():
    d = dict(part.strip().split(" ", 1) for part in cs.csp().split(";"))
    assert "'unsafe-inline'" in d["script-src"]  # inline scripts and onclick= handlers
    assert "'unsafe-inline'" in d["style-src"]  # inline styles
    assert "data:" in d["img-src"] and "blob:" in d["img-src"] and "data:" in d["font-src"]
    assert "'self'" in d["media-src"] and "blob:" in d["worker-src"]
    assert "unsafe-eval" not in cs.csp()
    assert d["connect-src"] == "'self'" and d["object-src"] == "'none'"
    assert "http" not in d["default-src"] and "*" not in cs.csp()


async def test_paths_that_leave_the_version_are_404(content):
    put_version(PFX, FILES)
    other = f"courses/{uuid.uuid4()}/v1"
    put_version(other, {"secret.html": b"other course"})
    loc = await session_for(content)
    base = loc.rsplit("/", 1)[0]
    for path in ("%2e%2e/%2e%2e/%2e%2e/" + other + "/files/secret.html", "css/%2e%2e/%2e%2e/files/index.html", "%252e%252e/index.html",
                 "css%5cs.css", "index.html%00", "%2Fetc/passwd", "css//s.css", "css/", "css", "", "notes.md",
                 "missing.html", "index.html%2500"):
        r = await content.get(f"{base}/{path}")
        assert r.status_code == 404, path
    assert (await content.get(f"{base}/css/s.css")).status_code == 200
    assert (await content.get(f"{base}/media/a%20b.mp3")).status_code == 200  # a space in a file name is fine


async def test_bad_tokens_on_files_are_404(content):
    put_version(PFX, FILES)
    loc = await session_for(content)
    token = loc.split("/")[2]
    launch_token = tokens.make_launch(PFX, "v", "index.html")
    expired = tokens.make_session(PFX, "v", now=time.time() - tokens.SESSION_SECONDS - 1)
    for t in (token[:-3] + "abc", launch_token, expired, "not-a-token"):
        assert (await content.get(f"/s/{t}/index.html")).status_code == 404


def test_safe_relative_unit():
    ok = ["index.html", "a/b.js", "media/a b.mp3", "x.y.z.png"]
    bad = ["", "/abs", "../x", "a/../b", "a//b", "./a", "a/.", "a\\b", "a\x00", "C:/x", "%2e%2e/x", "a%2fb", "x" * 1001]
    assert all(cs.safe_relative(p) == p for p in ok)
    assert all(cs.safe_relative(p) is None for p in bad)


async def test_ranges_for_audio_and_video(content):
    put_version(PFX, FILES)
    loc = await session_for(content)
    mp3 = loc.rsplit("/", 1)[0] + "/media/a%20b.mp3"
    size = len(FILES["media/a b.mp3"])
    r = await content.get(mp3, headers={"Range": "bytes=0-3"})
    assert r.status_code == 206 and r.content == bytes([0, 1, 2, 3]) and r.headers["content-range"] == f"bytes 0-3/{size}"
    assert r.headers["content-type"] == "audio/mpeg" and r.headers["accept-ranges"] == "bytes"
    r = await content.get(mp3, headers={"Range": "bytes=-2"})
    assert r.status_code == 206 and r.content == bytes([254, 255])
    r = await content.get(mp3, headers={"Range": f"bytes={size - 1}-"})
    assert r.status_code == 206 and len(r.content) == 1
    for bad in ("bytes=9-1", f"bytes={size}-", "bytes=a-b", "bytes=-", "items=0-1"):
        assert (await content.get(mp3, headers={"Range": bad})).status_code == 416, bad
    head = await content.head(mp3)
    assert head.status_code == 200 and head.headers["content-length"] == str(size) and head.content == b""


async def test_content_types_come_from_our_table(content):
    assert set(cs.CONTENT_TYPES) == set(package_check.CONTENT_TYPES) | cs.DOWNLOAD_ONLY  # + office files of teachers' courses (7a)
    for ext, ctype in package_check.CONTENT_TYPES.items():
        assert cs.CONTENT_TYPES[ext].split(";")[0] == ctype, ext
    put_version(PFX, {"index.html": b"x", "fake.png": b"<script>alert(1)</script>"})
    loc = await session_for(content)
    r = await content.get(loc.rsplit("/", 1)[0] + "/fake.png")
    assert r.headers["content-type"] == "image/png" and r.headers["x-content-type-options"] == "nosniff"
    # an office file in a publisher package is not served (only in a teacher's course, as a download)
    put_version(PFX, {"index.html": b"x", "plan.docx": b"PK\x03\x04"})
    assert (await content.get(loc.rsplit("/", 1)[0] + "/plan.docx")).status_code == 404


async def test_rate_limits(content, monkeypatch):
    put_version(PFX, FILES)
    monkeypatch.setattr(cs, "LAUNCHES_PER_MINUTE_PER_IP", 2)
    assert (await content.get(launch_url())).status_code == 302
    assert (await content.get(launch_url())).status_code == 302
    assert (await content.get(launch_url())).status_code == 429
    await cs.redis_client().flushdb()
    monkeypatch.setattr(cs, "REQUESTS_PER_MINUTE_PER_SESSION", 1)
    loc = await session_for(content)
    assert (await content.get(loc)).status_code == 200
    assert (await content.get(loc)).status_code == 429


async def test_no_token_and_no_path_in_the_logs(content, caplog):
    put_version(PFX, FILES)
    caplog.set_level(logging.DEBUG, logger="content_server")
    url = launch_url()
    loc = (await content.get(url)).headers["location"]
    await content.get(loc)
    await content.get(loc.rsplit("/", 1)[0] + "/missing-secret-name.html")
    text = "\n".join(r.getMessage() for r in caplog.records if r.name == "content_server")
    assert "launch ok" in text and "serve 200" in text and "serve 404" in text
    assert url.split("t=")[1] not in text and loc.split("/")[2] not in text
    assert "index.html" not in text and "missing-secret-name" not in text


async def test_the_content_server_never_answers_anything_else(content):
    for url in ("/", "/s", "/s/x", "/courses", f"/{PFX}/files/index.html", "/launch"):
        assert (await content.get(url)).status_code == 404, url
    assert (await content.post("/launch")).status_code in (404, 405)


def test_the_content_server_does_not_import_the_app():
    here = Path(cs.__file__).parent
    for f in here.glob("*.py"):
        text = f.read_text(encoding="utf-8")
        assert not re.search(r"^\s*(from|import)\s+app\b", text, re.M), f.name


# --- Preview links (api) -----------------------------------------------------------------------------------------------

async def school_people():
    a = await make_school("School A")
    b = await make_school("School B")
    await make_user("owner", email="owner@example.test")
    for role in ("school_admin", "teacher", "coordinator", "student"):
        await make_user(role, email=f"{role}.a@example.test", school=a)
    await make_user("school_admin", email="admin.b@example.test", school=b)
    return a, b


async def h(client, email="owner@example.test"):
    return bearer(await token_for(client, email))


async def follow(content, url: str) -> str:
    """Open a preview link the way the frame does: launch, then the first page. Returns the page text."""
    assert url.startswith(ORIGIN + "/launch?t=")
    r = await content.get(url[len(ORIGIN):])
    assert r.status_code == 302, r.text
    page = await content.get(r.headers["location"])
    assert page.status_code == 200
    return page.text


async def test_owner_previews_a_draft_end_to_end(client, content):
    await school_people()
    up = await staged_ok(client, make_zip(package()))
    v = (await publish(client, up["upload_id"], publish=False)).json()
    r = await client.post(f"/api/admin/content/versions/{v['id']}/preview", headers=await h(client))
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    body = r.json()
    assert body["expires_in"] == 60 and body["version_number"] == 1 and [a["position"] for a in body["aus"]] == [1]
    assert "Hello" in await follow(content, body["url"])
    async with AsyncSessionLocal() as s:
        assert (await s.execute(select(ContentEvent.action).where(ContentEvent.action == "preview_opened"))).scalars().all() == ["preview_opened"]


async def test_school_preview_rules(client, content):
    a, b = await school_people()
    c, (v1,) = await make_course()
    put_version(v1.storage_prefix, {"index.html": b"<p>granted lesson</p>"})
    async with AsyncSessionLocal() as s:
        s.add(ContentAu(version_id=v1.id, au_id="urn:test:inv:c:au1", title="Lesson", launch_path="index.html",
                        launch_method="AnyWindow", move_on="Completed", position=1))
        await s.commit()
    url = f"/api/schools/{a.id}/content/{c.id}/preview"
    assert (await client.post(url, headers=await h(client, "teacher.a@example.test"))).status_code == 404  # not granted
    gid = (await give(client, c.id, a.id)).json()["grants"][0]["id"]
    assert (await client.post(url, headers=await h(client, "teacher.a@example.test"))).status_code == 404  # 5d: no teacher licence yet
    teacher = (await client.get("/api/auth/me", headers=await h(client, "teacher.a@example.test"))).json()["id"]
    r = await client.post(f"/api/schools/{a.id}/content/{c.id}/licences", headers=await h(client, "school_admin.a@example.test"),
                          json={"user_id": teacher, "role": "teacher"})
    assert r.status_code == 200, r.text
    for who in ("teacher.a@example.test", "school_admin.a@example.test", "owner@example.test"):
        r = await client.post(url, headers=await h(client, who))
        assert r.status_code == 200, who
    assert "granted lesson" in await follow(content, r.json()["url"])
    for who in ("coordinator.a@example.test", "student.a@example.test"):
        assert (await client.post(url, headers=await h(client, who))).status_code == 403, who
    assert (await client.post(url, headers=await h(client, "admin.b@example.test"))).status_code == 404  # other school
    assert (await client.post(f"/api/schools/{b.id}/content/{c.id}/preview",
                              headers=await h(client, "admin.b@example.test"))).status_code == 404  # B has no grant
    # revoking stops NEW links at once
    await client.post(f"/api/admin/content/grants/{gid}/revoke", headers=await h(client))
    r = await client.post(url, headers=await h(client, "teacher.a@example.test"))
    assert r.status_code == 404 and r.json()["error_code"] == "course_not_found"


async def test_a_school_that_is_off_gets_no_link_even_for_the_owner(client):
    a, _ = await school_people()
    c, _ = await make_course()
    await give(client, c.id, a.id)
    async with AsyncSessionLocal() as s:
        (await s.get(School, a.id)).active = False
        await s.commit()
    r = await client.post(f"/api/schools/{a.id}/content/{c.id}/preview", headers=await h(client))
    assert r.status_code == 403 and r.json()["error_code"] == "school_off"
    assert (await client.post(f"/api/schools/{a.id}/content/{c.id}/preview",
                              headers=await h(client, "teacher.a@example.test"))).status_code == 403


async def test_choosing_an_activity(client, content):
    await school_people()
    aus = [("urn:test:inv:course1:au1", "index.html", {"moveOn": "Completed", "launchMethod": "AnyWindow"}),
           ("urn:test:inv:course1:au2", "two.html", {"moveOn": "Completed", "launchMethod": "AnyWindow"})]
    up = await staged_ok(client, make_zip(package(aus=aus, two_dot_html=b"<p>second activity</p>")))
    v = (await publish(client, up["upload_id"])).json()
    r = await client.post(f"/api/admin/content/versions/{v['id']}/preview?au=2", headers=await h(client))
    assert r.json()["position"] == 2 and "second activity" in await follow(content, r.json()["url"])
    r = await client.post(f"/api/admin/content/versions/{v['id']}/preview?au=3", headers=await h(client))
    assert r.status_code == 404 and r.json()["error_code"] == "au_not_found"
    r = await client.post(f"/api/admin/content/versions/{uuid.uuid4()}/preview", headers=await h(client))
    assert r.status_code == 404
    r = await client.post(f"/api/admin/content/versions/{v['id']}/preview", headers=await h(client, "school_admin.a@example.test"))
    assert r.status_code == 403  # owner route


async def test_tokens_are_not_interchangeable(client, content):
    await school_people()
    app_token = await token_for(client, "owner@example.test")
    assert (await content.get(f"/s/{app_token}/index.html")).status_code == 404
    assert (await content.get(f"/launch?t={app_token}")).status_code == 404
    content_token = tokens.make_session(PFX, "v")
    assert (await client.get("/api/admin/content/courses", headers=bearer(content_token))).status_code == 401


# --- Staging cleanup timer, seed course ----------------------------------------------------------------------------------

async def test_staging_cleanup_once_removes_old_uploads_and_never_fails(monkeypatch):
    from app import main
    store = get_store()
    store.put("staging/" + "a" * 32 + "/report.json", b"{}")
    store.put("staging/" + "b" * 32 + "/report.json", b"{}")
    old = time.time() - 25 * 3600
    os.utime(Path(os.environ["CONTENT_STORE_DIR"]) / "staging" / ("a" * 32) / "report.json", (old, old))
    assert await main.staging_cleanup_once() == 1
    assert store.list("staging") == ["staging/" + "b" * 32 + "/report.json"]

    def boom(*_a, **_k):
        raise OSError("disk")
    monkeypatch.setattr(main.content_packages, "purge_staging", boom)
    assert await main.staging_cleanup_once() == 0


async def test_seed_makes_one_demo_course_granted_to_school_a(tmp_path, monkeypatch):
    from app import seed_dev
    from app.models import ContentCourse, ContentGrant, ContentVersion
    monkeypatch.setattr(seed_dev, "LOGINS_FILE", tmp_path / "logins.txt")
    await seed_dev.seed()
    await seed_dev.seed(reset=True)  # made once; the new School A gets it again
    async with AsyncSessionLocal() as s:
        courses = (await s.execute(select(ContentCourse).where(ContentCourse.cmi5_course_id == seed_dev.DEMO_COURSE_ID))).scalars().all()
        assert len(courses) == 1
        grants = (await s.execute(select(School.name).join(ContentGrant, ContentGrant.school_id == School.id))).scalars().all()
        assert grants == ["School A"]
        version = (await s.execute(select(ContentVersion).where(ContentVersion.course_id == courses[0].id))).scalar_one()
    assert sorted(k.rsplit("/", 1)[-1] for k in get_store().list(version.storage_prefix)) == ["index.html", "lesson.js", "style.css"]
