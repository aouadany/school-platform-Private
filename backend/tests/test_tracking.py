"""Group 6a, step 3: the cmi5 rules, the tracked test launch, fetch, the xAPI gateway (through the content server) and
progress. The LRS is an in-memory fake here (httpx MockTransport); ``test_full_run_against_the_real_lrs`` uses the real
one and runs only with LRS_INTEGRATION=1. Every course and person is invented."""
import json
import os
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update

import content_server.main as cs
from app import cmi5, cmi5_launch, lrs
from app.db import AsyncSessionLocal
from app.main import app
from app.models import (
    Cmi5Launch, Cmi5Refusal, Cmi5Registration, ContentAu, ContentEvent, ProgressAu, ProgressCourse, User,
)

from .conftest import make_school, make_user
from .test_content_grants import give, make_course
from .test_content_preview import h, put_version

ORIGIN = os.environ["CONTENT_ORIGIN"]
AU_IRI = "urn:test:inv:c:au1"
COURSE_IRI = "urn:test:inv:c"
V103 = {"X-Experience-API-Version": "1.0.3"}


# --- A fake LRS ---------------------------------------------------------------------------------------------------------

class FakeLrs:
    def __init__(self):
        self.statements: list[dict] = []
        self.state: dict[tuple, bytes] = {}
        self.down = False

    def verbs(self) -> list[str]:
        return [cmi5.CMI5_VERB.get(s["verb"]["id"], s["verb"]["id"]) for s in self.statements]

    def handler(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            return httpx.Response(503)
        path = request.url.path.split("/xapi", 1)[1]
        q = dict(request.url.params)
        if path == "/about":
            return httpx.Response(200, json={"version": ["1.0.3"]})
        if path == "/statements" and request.method == "GET":  # like the real LRS: oldest first, pages with "more"
            reg, limit, start = q.get("registration"), int(q.get("limit", 0) or 0), int(q.get("from", 0) or 0)
            mine = [x for x in self.statements if (x.get("context") or {}).get("registration") == reg]
            page = mine[start:start + limit] if limit else mine[start:]
            nxt = start + len(page)
            more = f"/xapi/statements?registration={reg}&limit={limit}&from={nxt}" if limit and nxt < len(mine) else ""
            return httpx.Response(200, json={"statements": page, "more": more})
        if path == "/statements" and request.method in ("POST", "PUT"):
            data = json.loads(request.content)
            items = data if isinstance(data, list) else [data]
            stamp = datetime.now(timezone.utc).isoformat()
            for x in items:
                x.setdefault("timestamp", stamp)
                x.setdefault("stored", stamp)
            self.statements.extend(items)
            return httpx.Response(200 if request.method == "POST" else 204, json=[s.get("id") for s in items]
                                  if request.method == "POST" else None)
        if path == "/activities/state":
            agent = json.dumps(json.loads(q["agent"]), sort_keys=True) if q.get("agent") else None
            key = (q.get("activityId"), agent, q.get("registration"), q.get("stateId"))
            if request.method == "GET":
                return httpx.Response(200, content=self.state[key]) if key in self.state else httpx.Response(404)
            if request.method == "PUT":  # like the real LRS (SQL LRS): replacing needs If-Match / If-None-Match
                exists = key in self.state
                if (request.headers.get("if-none-match") == "*" and exists) or (request.headers.get("if-match") == "*" and not exists):
                    return httpx.Response(412)
                if exists and not ({"if-match", "if-none-match"} & set(request.headers.keys())):
                    return httpx.Response(409)
            if request.method in ("PUT", "POST"):
                self.state[key] = request.content
                return httpx.Response(204)
            self.state.pop(key, None)
            return httpx.Response(204)
        if path in ("/agents/profile", "/activities/profile"):
            return httpx.Response(404)
        return httpx.Response(400)


@pytest.fixture
def fake_lrs(monkeypatch):
    fake = FakeLrs()
    monkeypatch.setenv("LRS_API_KEY", "test-key")
    monkeypatch.setenv("LRS_API_SECRET", "test-secret")
    lrs.use_transport(httpx.MockTransport(fake.handler))
    yield fake
    lrs.use_transport(None)


@pytest_asyncio.fixture
async def content():
    cs._redis = None
    await cs.redis_client().flushdb()
    cs._api_transport = ASGITransport(app=app)
    async with AsyncClient(transport=ASGITransport(app=cs.app), base_url="http://content.test") as c:
        yield c
    cs._api_transport = None
    await cs.redis_client().flushdb()
    await cs._redis.aclose()
    cs._redis = None


# --- Pure rules ---------------------------------------------------------------------------------------------------------

ACTOR = cmi5.actor_for("http://app.test", uuid.UUID(int=7))
REG = str(uuid.UUID(int=8))
SID = str(uuid.UUID(int=9))


def view(**kw) -> cmi5.SessionView:
    base = dict(actor=ACTOR, registration=REG, session_id=SID, au_iri=AU_IRI, course_iri=COURSE_IRI, launch_mode="Normal",
                mastery_score=None)
    base.update(kw)
    return cmi5.SessionView(**base)


def st(verb: str, obj: str = AU_IRI, actor=ACTOR, reg=REG, sid=SID, cmi5_cat=True, result=None) -> dict:
    s = {"id": str(uuid.uuid4()), "actor": actor, "verb": {"id": cmi5.V.get(verb, verb)},
         "object": {"objectType": "Activity", "id": obj},
         "context": {"registration": reg, "extensions": {cmi5.EXT_SESSION: sid},
                     "contextActivities": {"category": [{"id": cmi5.CMI5_CATEGORY}] if cmi5_cat else []}}}
    if verb in cmi5.NEEDS_DURATION and result is None:
        result = {"duration": "PT1M5S"}
    if result is not None:
        s["result"] = result
    return s


PROGRESSED = "http://adlnet.gov/expapi/verbs/progressed"


@pytest.mark.parametrize("statements,expected", [
    ([st("initialized"), st(PROGRESSED, AU_IRI + ":section:s01"), st("completed"), st("terminated")], None),
    ([st("initialized"), st(PROGRESSED, COURSE_IRI + ":x")], None),
    ([st("completed")], "before_initialized"),
    # an audio clip or section "completed" without the cmi5 category is an allowed statement (Capacitors, tester 2026-12-17)
    ([st("initialized"), st("completed", AU_IRI + ":audio:s01.mp3", cmi5_cat=False),
      st("completed", AU_IRI + ":audio:s02.mp3", cmi5_cat=False), st("completed"), st("terminated")], None),
    # ... but with the cmi5 category it must be about the AU
    ([st("initialized"), st("completed", AU_IRI + ":audio:s01.mp3")], "activity"),
    # ... and the AU's own completed must carry the category
    ([st("initialized"), st("completed", cmi5_cat=False)], "cmi5_context"),
    ([st(PROGRESSED)], "before_initialized"),
    ([st("initialized"), st("initialized")], "second_initialized"),
    ([st("initialized"), st("terminated"), st(PROGRESSED)], "after_terminated"),
    ([st("initialized", actor=cmi5.actor_for("http://app.test", uuid.UUID(int=1)))], "actor"),
    ([st("initialized", actor={"mbox": "mailto:x@example.test"})], "actor"),
    ([st("initialized", reg=str(uuid.uuid4()))], "registration"),
    ([st("initialized", obj="urn:other:course:au")], "activity"),
    ([st("initialized", obj=AU_IRI + ":section:s01")], "activity"),
    ([st("initialized"), st(PROGRESSED, "urn:test:inv:cX")], "activity"),
    ([st("initialized"), st("http://adlnet.gov/expapi/verbs/voided")], "voiding"),
    ([st("initialized"), st("satisfied")], "platform_verb"),
    ([st("launched")], "platform_verb"),
    ([st("initialized", cmi5_cat=False)], "cmi5_context"),
    ([st("initialized", sid=str(uuid.uuid4()))], "session"),
    ([st("initialized"), st("completed", result={})], "duration_missing"),
    ([st("initialized"), st("completed"), st("completed")], "second_completed"),
    ([st("initialized"), st("passed", result={"duration": "PT1S"})], "success_missing"),
    ([st("initialized"), st("passed", result={"duration": "PT1S", "success": True})], None),
    ([st("initialized"), st("passed", result={"duration": "PT1S", "success": True}), st("passed", result={"duration": "PT1S", "success": True})], "second_passed"),
    ([st("initialized"), st("passed", result={"duration": "PT1S", "success": True}), st("failed", result={"duration": "PT1S", "success": False})], "failed_after_passed"),
    ("bad", "bad_statement"),
])
def test_cmi5_rules(statements, expected):
    v = view()
    got = None
    for s in (statements if isinstance(statements, list) else [statements]):
        got = cmi5.check(s, v)
        if got:
            break
    assert got == expected


def test_mastery_score_and_launch_mode_rules():
    ok = {"duration": "PT1S", "success": True, "score": {"scaled": 0.8}}
    for result, verb, mastery, expected in (
        (ok, "passed", 0.8, None),
        ({**ok, "score": {"scaled": 0.79}}, "passed", 0.8, "passed_below_mastery"),
        ({"duration": "PT1S", "success": True}, "passed", 0.8, "score_missing"),
        ({"duration": "PT1S", "success": False, "score": {"scaled": 0.8}}, "failed", 0.8, "failed_at_mastery"),
        ({"duration": "PT1S", "success": False, "score": {"scaled": 0.5}}, "failed", 0.8, None),
    ):
        v = view(mastery_score=mastery)
        assert cmi5.check(st("initialized"), v) is None
        assert cmi5.check(st(verb, result=result), v) == expected, (verb, result)
    v = view(launch_mode="Browse")
    assert cmi5.check(st("initialized"), v) is None
    assert cmi5.check(st("completed"), v) == "not_normal_mode"


def test_durations_moveon_and_launch_url():
    assert [cmi5.duration_seconds(d) for d in ("PT1H2M3.6S", "P1DT1S", "PT0S", "PT", "1 minute", None, "P2D")] == \
        [3723, 86401, 0, None, None, None, 172800]
    assert cmi5.au_satisfied("CompletedAndPassed", True, False) is False
    assert cmi5.au_satisfied("CompletedOrPassed", False, True) is True
    assert cmi5.au_satisfied("NotApplicable", False, False) is True
    url = cmi5.launch_url("index.html?lang=en", endpoint="http://c/xapi/", fetch="http://c/fetch/abc", actor=ACTOR,
                          registration=uuid.UUID(REG), activity_id=AU_IRI)
    path, _, query = url.partition("?")
    q = parse_qs(query)
    assert path == "index.html" and q["lang"] == ["en"] and q["endpoint"] == ["http://c/xapi/"]
    assert json.loads(q["actor"][0]) == ACTOR and q["registration"] == [REG] and q["activityId"] == [AU_IRI]
    assert "@" not in json.dumps(ACTOR) and "name" not in ACTOR  # no person's name or email reaches the LRS


# --- Launch, fetch, gateway -----------------------------------------------------------------------------------------------

async def setup_school(move_on="Completed", mastery=None):
    a = await make_school("School A")
    b = await make_school("School B")
    await make_user("owner", email="owner@example.test")
    for role in ("school_admin", "teacher", "coordinator", "student"):
        await make_user(role, email=f"{role}.a@example.test", school=a)
    await make_user("school_admin", email="admin.b@example.test", school=b)
    c, (v1,) = await make_course()
    put_version(v1.storage_prefix, {"index.html": b"<p>tracked lesson</p>"})
    async with AsyncSessionLocal() as s:
        s.add(ContentAu(version_id=v1.id, au_id=AU_IRI, title="Lesson", launch_path="index.html", launch_method="AnyWindow",
                        move_on=move_on, mastery_score=mastery, position=1))
        await s.commit()
    return a, b, c, v1


async def launch_as(client, a, c, who="school_admin.a@example.test"):
    return await client.post(f"/api/schools/{a.id}/content/{c.id}/test-launch", headers=await h(client, who))


class Lesson:
    """Plays the lesson's part: opens the link, reads the cmi5 parameters, fetches its token, talks to /xapi/."""

    def __init__(self, content, url):
        self.content, self.url = content, url

    async def open(self):
        r = await self.content.get(self.url[len(ORIGIN):])
        assert r.status_code == 302, r.text
        loc = r.headers["location"]
        page = await self.content.get(loc)
        assert page.status_code == 200 and b"tracked lesson" in page.content
        self.q = {k: v[0] for k, v in parse_qs(urlsplit(loc).query).items()}
        assert self.q["endpoint"] == ORIGIN + "/xapi/" and self.q["fetch"].startswith(ORIGIN + "/fetch/")
        self.actor = json.loads(self.q["actor"])
        return self

    async def fetch(self):
        r = await self.content.post(self.q["fetch"][len(ORIGIN):])
        return r

    async def start(self):
        await self.open()
        r = await self.fetch()
        assert r.status_code == 200, r.text
        self.auth = {"Authorization": "Basic " + r.json()["auth-token"], **V103}
        return self

    async def launch_data(self) -> dict:
        r = await self.content.get("/xapi/activities/state", headers=self.auth, params={
            "activityId": AU_IRI, "agent": json.dumps(self.actor), "registration": self.q["registration"], "stateId": "LMS.LaunchData"})
        assert r.status_code == 200, r.text
        return r.json()

    async def send(self, *statements, auth=None):
        return await self.content.post("/xapi/statements", headers=auth or self.auth, json=list(statements))

    def st(self, verb, sid, obj=AU_IRI, result=None):
        return st(verb, obj=obj, actor=self.actor, reg=self.q["registration"], sid=sid, result=result)


async def test_who_may_make_a_tracked_test_launch(client, fake_lrs):
    a, b, c, v1 = await setup_school()
    assert (await launch_as(client, a, c)).status_code == 404  # not granted
    await give(client, c.id, a.id)
    for who, code in (("school_admin.a@example.test", 200), ("owner@example.test", 200), ("teacher.a@example.test", 404),
                      ("coordinator.a@example.test", 403), ("student.a@example.test", 403), ("admin.b@example.test", 404)):
        assert (await launch_as(client, a, c, who)).status_code == code, who
    r = await client.post(f"/api/admin/content/versions/{v1.id}/test-launch", headers=await h(client))
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store" and r.json()["au_title"] == "Lesson"
    async with AsyncSessionLocal() as s:
        regs = (await s.execute(select(Cmi5Registration))).scalars().all()
        # admin and owner: one open test registration each (the owner's second launch continues the same test)
        assert len(regs) == 2 and all(r.is_test for r in regs)
        events = (await s.execute(select(ContentEvent.action).where(ContentEvent.action == "test_launched"))).scalars().all()
        assert len(events) == 3
    assert fake_lrs.verbs().count("launched") == 3


async def test_lrs_down_means_no_launch_and_nothing_half_made(client, fake_lrs):
    a, b, c, v1 = await setup_school()
    await give(client, c.id, a.id)
    fake_lrs.down = True
    r = await launch_as(client, a, c)
    assert r.status_code == 503 and r.json()["error_code"] == "tracking_unavailable"
    async with AsyncSessionLocal() as s:
        assert (await s.execute(select(Cmi5Launch))).scalars().all() == []
        assert (await s.execute(select(Cmi5Registration))).scalars().all() == []


async def test_full_tracked_run_through_the_content_server(client, content, fake_lrs):
    a, b, c, v1 = await setup_school()
    await give(client, c.id, a.id)
    r = await launch_as(client, a, c)
    assert r.status_code == 200, r.text
    lesson = await Lesson(content, r.json()["url"]).start()
    # fetch works once (cmi5 error 1 the second time)
    again = await lesson.fetch()
    assert again.status_code == 400 and again.json()["error-code"] == "1"
    # LaunchData was written by the platform and the lesson can read it, not change it
    data = await lesson.launch_data()
    sid = data["contextTemplate"]["extensions"][cmi5.EXT_SESSION]
    assert data["launchMode"] == "Normal" and data["moveOn"] == "Completed" and data["returnURL"] == ORIGIN + "/done"
    assert data["contextTemplate"]["extensions"][cmi5.EXT_TEST] is True
    r = await content.put("/xapi/activities/state", headers=lesson.auth, content=b"{}", params={
        "activityId": AU_IRI, "agent": json.dumps(lesson.actor), "registration": lesson.q["registration"], "stateId": "LMS.LaunchData"})
    assert r.status_code == 403
    # its own resume document works
    params = {"activityId": AU_IRI, "agent": json.dumps(lesson.actor), "registration": lesson.q["registration"], "stateId": "cmi.suspend"}
    assert (await content.put("/xapi/activities/state", headers=lesson.auth, params=params, content=b'{"page":2}')).status_code == 204
    # saving again replaces it (a 1.0.3 lesson sends no If-Match; the LRS would answer 409 without the platform's help)
    assert (await content.put("/xapi/activities/state", headers=lesson.auth, params=params, content=b'{"page":3}')).status_code == 204
    r = await content.get("/xapi/activities/state", headers=lesson.auth, params=params)
    assert r.status_code == 200 and r.json() == {"page": 3} and "content-security-policy" in r.headers
    # another person's or another activity's state: refused
    other = {**params, "activityId": "urn:other"}
    assert (await content.get("/xapi/activities/state", headers=lesson.auth, params=other)).status_code == 403
    # statements
    assert (await lesson.send(lesson.st("initialized", sid))).status_code == 200
    assert (await lesson.send(lesson.st(PROGRESSED, sid, AU_IRI + ":section:s01"))).status_code == 200
    # a narration clip played to the end ("completed" about the clip, no cmi5 category) is stored and counts for nothing
    clip = st("completed", AU_IRI + ":audio:s01.mp3", actor=lesson.actor, reg=lesson.q["registration"], sid=sid, cmi5_cat=False)
    assert (await lesson.send(clip)).status_code == 200
    async with AsyncSessionLocal() as s:
        pc = (await s.execute(select(ProgressCourse))).scalar_one()
        assert pc.status == "in_progress" and pc.aus_counted == 1 and pc.aus_satisfied == 0
    assert (await lesson.send(lesson.st("completed", sid))).status_code == 200
    assert (await lesson.send(lesson.st("terminated", sid, result={"duration": "PT12M30S"}))).status_code == 200
    async with AsyncSessionLocal() as s:
        pc = (await s.execute(select(ProgressCourse))).scalar_one()
        pa = (await s.execute(select(ProgressAu))).scalar_one()
        la = (await s.execute(select(Cmi5Launch))).scalar_one()
    assert pc.status == "completed" and pc.satisfied_at and pc.aus_satisfied == 1 and pc.seconds_spent == 750
    assert pa.completed_at and pa.satisfied_at and la.initialized_at and la.terminated_at
    assert fake_lrs.verbs() == ["launched", "initialized", PROGRESSED, "completed", "completed", "satisfied", "terminated"]
    assert fake_lrs.statements[3]["object"]["id"].endswith(":audio:s01.mp3")  # the clip, stored as sent
    sat = fake_lrs.statements[5]
    assert sat["object"]["id"] == COURSE_IRI and sat["object"]["definition"]["type"] == cmi5.COURSE_TYPE
    # a late batch (sent before the end, arriving just after terminated): its section / audio records are accepted ...
    late = st(PROGRESSED, AU_IRI + ":section:s02", actor=lesson.actor, reg=lesson.q["registration"], sid=sid, cmi5_cat=False)
    assert (await lesson.send(late)).status_code == 200
    # ... but never a result, even late
    r = await lesson.send(lesson.st("completed", sid))
    assert r.status_code == 403 and r.json()["rule"] == "after_terminated"
    # after the grace minute: refused and counted for the owner
    async with AsyncSessionLocal() as s:
        await s.execute(update(Cmi5Launch).values(terminated_at=Cmi5Launch.terminated_at - timedelta(minutes=2)))
        await s.commit()
    r = await lesson.send(late)
    assert r.status_code == 403 and r.json()["rule"] == "after_terminated"
    async with AsyncSessionLocal() as s:
        ref = (await s.execute(select(Cmi5Refusal))).scalar_one()
    assert (ref.rule, ref.count, ref.au_iri) == ("after_terminated", 2, AU_IRI)
    async with AsyncSessionLocal() as s:
        pc = (await s.execute(select(ProgressCourse))).scalar_one()
    assert pc.status == "completed" and pc.seconds_spent == 750  # nothing late changed the progress


async def test_gateway_refusals_and_doors(client, content, fake_lrs):
    a, b, c, v1 = await setup_school()
    await give(client, c.id, a.id)
    lesson = await Lesson(content, (await launch_as(client, a, c)).json()["url"]).start()
    sid = (await lesson.launch_data())["contextTemplate"]["extensions"][cmi5.EXT_SESSION]
    r = await lesson.send(lesson.st("completed", sid))
    assert r.status_code == 403 and r.json()["rule"] == "before_initialized"
    bad_actor = st("initialized", actor=cmi5.actor_for(lesson.actor["account"]["homePage"], uuid.uuid4()),
                   reg=lesson.q["registration"], sid=sid)
    assert (await lesson.send(bad_actor)).json()["rule"] == "actor"
    # one bad statement refuses the whole request: nothing reaches the LRS
    before = len(fake_lrs.statements)
    r = await lesson.send(lesson.st("initialized", sid), lesson.st("satisfied", sid))
    assert r.status_code == 403 and r.json()["rule"] == "platform_verb" and len(fake_lrs.statements) == before
    # reading statements, unknown resources, wrong version, no or bad token
    assert (await content.get("/xapi/statements", headers=lesson.auth)).status_code == 403
    assert (await content.get("/xapi/agents", headers=lesson.auth)).status_code == 403
    assert (await content.post("/xapi/statements", headers={**lesson.auth, "X-Experience-API-Version": "2.0.0"},
                               json=[])).status_code == 400
    assert (await content.post("/xapi/statements", headers=V103, json=[])).status_code == 401
    assert (await content.post("/xapi/statements", headers={"Authorization": "Basic nope", **V103}, json=[])).status_code == 401
    assert (await content.get("/xapi/about")).status_code == 200
    assert (await content.get("/xapi/../launch")).status_code == 404
    # the api's own routes answer only the content server
    assert (await client.post("/api/xapi/statements", headers=lesson.auth, json=[])).status_code == 404
    assert (await client.post("/api/cmi5/fetch/whatever")).status_code == 404
    async with AsyncSessionLocal() as s:
        rules = dict((await s.execute(select(Cmi5Refusal.rule, Cmi5Refusal.count))).all())
    assert rules == {"before_initialized": 1, "actor": 1, "platform_verb": 1}


async def test_a_new_launch_abandons_the_open_one_and_keeps_the_registration(client, content, fake_lrs):
    a, b, c, v1 = await setup_school()
    await give(client, c.id, a.id)
    first = await Lesson(content, (await launch_as(client, a, c)).json()["url"]).start()
    sid1 = (await first.launch_data())["contextTemplate"]["extensions"][cmi5.EXT_SESSION]
    assert (await first.send(first.st("initialized", sid1), first.st("completed", sid1))).status_code == 200
    second = await Lesson(content, (await launch_as(client, a, c)).json()["url"]).start()
    assert second.q["registration"] == first.q["registration"]
    assert "abandoned" in fake_lrs.verbs()
    # the old token is dead; the new launch cannot complete twice in the same registration
    assert (await first.send(first.st(PROGRESSED, sid1))).status_code == 401
    sid2 = (await second.launch_data())["contextTemplate"]["extensions"][cmi5.EXT_SESSION]
    assert sid2 != sid1
    r = await second.send(second.st("initialized", sid2), second.st("completed", sid2))
    assert r.status_code == 403 and r.json()["rule"] == "second_completed"


async def test_graded_lesson_passed_with_best_score(client, content, fake_lrs):
    a, b, c, v1 = await setup_school(move_on="Passed", mastery=0.7)
    await give(client, c.id, a.id)
    lesson = await Lesson(content, (await launch_as(client, a, c)).json()["url"]).start()
    sid = (await lesson.launch_data())["contextTemplate"]["extensions"][cmi5.EXT_SESSION]
    fail = lesson.st("failed", sid, result={"duration": "PT1M", "success": False, "score": {"scaled": 0.4}})
    win = lesson.st("passed", sid, result={"duration": "PT1M", "success": True, "score": {"scaled": 0.85}})
    assert (await lesson.send(lesson.st("initialized", sid), fail)).status_code == 200
    async with AsyncSessionLocal() as s:
        assert (await s.execute(select(ProgressCourse.status))).scalar_one() == "failed"
    assert (await lesson.send(win)).status_code == 200
    async with AsyncSessionLocal() as s:
        pc = (await s.execute(select(ProgressCourse))).scalar_one()
        pa = (await s.execute(select(ProgressAu))).scalar_one()
    assert pc.status == "passed" and float(pa.score_scaled) == 0.85 and pa.failed_at and pa.passed_at


async def test_expired_launches_are_closed_as_abandoned(client, content, fake_lrs):
    a, b, c, v1 = await setup_school()
    await give(client, c.id, a.id)
    lesson = await Lesson(content, (await launch_as(client, a, c)).json()["url"]).start()
    sid = (await lesson.launch_data())["contextTemplate"]["extensions"][cmi5.EXT_SESSION]
    assert (await lesson.send(lesson.st("initialized", sid))).status_code == 200
    async with AsyncSessionLocal() as s:
        await s.execute(update(Cmi5Launch).values(launched_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                                                  expires_at=datetime(2026, 1, 1, 3, tzinfo=timezone.utc)))
        await s.commit()
    async with AsyncSessionLocal() as s:
        assert await cmi5_launch.close_expired(s) == 1
    async with AsyncSessionLocal() as s:
        assert (await s.execute(select(Cmi5Launch.abandoned_at))).scalar_one() is not None
        assert await cmi5_launch.close_expired(s) == 0
    assert fake_lrs.verbs()[-1] == "abandoned"
    assert (await lesson.send(lesson.st(PROGRESSED, sid))).status_code == 401


async def test_the_lrs_never_gets_a_name_or_email(client, content, fake_lrs):
    a, b, c, v1 = await setup_school()
    await give(client, c.id, a.id)
    await launch_as(client, a, c)
    async with AsyncSessionLocal() as s:
        admin = (await s.execute(select(User).where(User.email == "school_admin.a@example.test"))).scalar_one()
    sent = json.dumps(fake_lrs.statements) + json.dumps([v.decode() for v in fake_lrs.state.values()])
    assert "example.test" not in sent and "Test school_admin" not in sent and str(admin.id) not in sent
    assert str(admin.tracking_id) in sent


# --- One full run against the real LRS (on demand) -----------------------------------------------------------------------

@pytest.mark.skipif(os.environ.get("LRS_INTEGRATION") != "1", reason="needs the running LRS: LRS_INTEGRATION=1")
async def test_full_run_against_the_real_lrs(client, content):
    """Writes ONE invented test registration into the development LRS (marked test)."""
    a, b, c, v1 = await setup_school()
    await give(client, c.id, a.id)
    lesson = await Lesson(content, (await launch_as(client, a, c)).json()["url"]).start()
    sid = (await lesson.launch_data())["contextTemplate"]["extensions"][cmi5.EXT_SESSION]
    for s_ in (lesson.st("initialized", sid), lesson.st("completed", sid), lesson.st("terminated", sid)):
        r = await lesson.send(s_)
        assert r.status_code == 200, r.text
    async with AsyncSessionLocal() as s:
        assert (await s.execute(select(ProgressCourse.status))).scalar_one() == "completed"
    # the owner's bug of 2026-12-17: open the test again (LMS.LaunchData is written a second time) and save twice
    again = await Lesson(content, (await launch_as(client, a, c)).json()["url"]).start()
    assert again.q["registration"] == lesson.q["registration"]
    params = {"activityId": AU_IRI, "agent": json.dumps(again.actor), "registration": again.q["registration"], "stateId": "cmi.suspend"}
    for page in (b'{"page":1}', b'{"page":2}'):
        assert (await content.put("/xapi/activities/state", headers=again.auth, params=params, content=page)).status_code == 204
    assert (await content.get("/xapi/activities/state", headers=again.auth, params=params)).json() == {"page": 2}
    stored = await lrs.request("GET", "statements", params={"registration": lesson.q["registration"]})
    verbs = {cmi5.CMI5_VERB.get(x["verb"]["id"]) for x in stored.json()["statements"]}
    assert {"launched", "initialized", "completed", "satisfied", "terminated"} <= verbs


# --- Step 4: my test, start again, refusals for the owner -----------------------------------------------------------------

async def test_my_test_status_restart_and_owner_refusals(client, content, fake_lrs):
    a, b, c, v1 = await setup_school()
    await give(client, c.id, a.id)
    admin = await h(client, "school_admin.a@example.test")
    assert (await client.get(f"/api/schools/{a.id}/content/my-tests", headers=admin)).json() == []
    lesson = await Lesson(content, (await launch_as(client, a, c)).json()["url"]).start()
    sid = (await lesson.launch_data())["contextTemplate"]["extensions"][cmi5.EXT_SESSION]
    await lesson.send(lesson.st("initialized", sid), lesson.st("completed", sid))
    await lesson.send(lesson.st("completed", sid))  # refused: second_completed
    mine = (await client.get(f"/api/schools/{a.id}/content/my-tests", headers=admin)).json()
    assert [(m["course_id"], m["status"], m["aus_satisfied"]) for m in mine] == [(str(c.id), "completed", 1)]
    # nobody else sees it: the teacher has no test, the owner's own test is separate
    owner = await h(client)
    assert (await client.get(f"/api/admin/content/courses/{c.id}/my-test", headers=owner)).json() is None
    # start again: the test is kept as history, the next launch is a new registration
    assert (await client.post(f"/api/schools/{a.id}/content/{c.id}/my-test/restart", headers=admin)).status_code == 204
    assert (await client.get(f"/api/schools/{a.id}/content/my-tests", headers=admin)).json() == []
    again = await Lesson(content, (await launch_as(client, a, c)).json()["url"]).start()
    assert again.q["registration"] != lesson.q["registration"]
    async with AsyncSessionLocal() as s:
        assert len((await s.execute(select(Cmi5Registration))).scalars().all()) == 2
    # the owner reads the refusals of the course; schools cannot
    r = await client.get(f"/api/admin/content/courses/{c.id}/refusals", headers=owner)
    assert r.status_code == 200
    assert [(x["version_number"], x["au_title"], x["rule"], x["count"]) for x in r.json()] == [(1, "Lesson", "second_completed", 1)]
    assert (await client.get(f"/api/admin/content/courses/{c.id}/refusals", headers=admin)).status_code == 403
    # the owner's own test from the course page
    assert (await client.post(f"/api/admin/content/versions/{v1.id}/test-launch", headers=owner)).status_code == 200
    got = (await client.get(f"/api/admin/content/courses/{c.id}/my-test", headers=owner)).json()
    assert got["status"] == "in_progress"
    assert (await client.post(f"/api/admin/content/courses/{c.id}/my-test/restart", headers=owner)).status_code == 204


async def test_the_done_page_tells_the_dialog_and_nothing_else(content):
    r = await content.get("/done")
    assert r.status_code == 200 and b"sp-lesson-done" in r.content and "frame-ancestors" in r.headers["content-security-policy"]
