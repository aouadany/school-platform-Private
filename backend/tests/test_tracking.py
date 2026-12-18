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
    Cmi5Launch, Cmi5Refusal, Cmi5Registration, ContentAu, ContentEvent, ContentVersion, ProgressAu, ProgressCourse, User,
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


def st(verb: str, obj: str = AU_IRI, actor=ACTOR, reg=REG, sid=SID, cmi5_cat=True, result=None, mastery=None) -> dict:
    s = {"id": str(uuid.uuid4()), "actor": actor, "verb": {"id": cmi5.V.get(verb, verb)},
         "object": {"objectType": "Activity", "id": obj},
         "context": {"registration": reg, "extensions": {cmi5.EXT_SESSION: sid},
                     "contextActivities": {"category": [{"id": cmi5.CMI5_CATEGORY}] if cmi5_cat else []}}}
    s["timestamp"] = cmi5.now_iso()
    if mastery is not None:
        s["context"]["extensions"][cmi5.EXT_MASTERY] = mastery
    if verb in cmi5.NEEDS_DURATION and result is None:
        result = {"duration": "PT1M5S"}
        if verb == "completed":
            result["completion"] = True  # cmi5 9.5.3
    if result is not None:
        s["result"] = result
        if cmi5_cat and ("success" in result or "completion" in result):
            s["context"]["contextActivities"]["category"].append({"id": cmi5.MOVEON_CATEGORY})  # cmi5 9.6.2.2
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
    ([st("initialized"), st("completed", result={"completion": True})], "duration_missing"),
    ([st("initialized"), st("completed"), st("completed")], "second_completed"),
    ([st("initialized"), st("passed", result={"duration": "PT1S"})], "success_missing"),
    ([st("initialized"), st("passed", result={"duration": "PT1S", "success": True})], None),
    ([st("initialized"), st("passed", result={"duration": "PT1S", "success": True}), st("passed", result={"duration": "PT1S", "success": True})], "second_passed"),
    ([st("initialized"), st("passed", result={"duration": "PT1S", "success": True}), st("failed", result={"duration": "PT1S", "success": False})], "failed_after_passed"),
    # 6c (ADL test suite): one passed / failed per session, failed twice too (cmi5 9.3.0.0-2, -3)
    ([st("initialized"), st("failed", result={"duration": "PT1S", "success": False}),
      st("failed", result={"duration": "PT1S", "success": False})], "second_result"),
    ([st("initialized"), st("failed", result={"duration": "PT1S", "success": False}),
      st("passed", result={"duration": "PT1S", "success": True})], "second_result"),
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


def _bad(verb="completed", **kw):
    """A statement made wrong by ``kw`` (applied after it is built): key -> value, or None to remove."""
    x = st(verb, mastery=kw.pop("_mastery", None), result=kw.pop("_result", None))
    for path, value in kw.items():
        *parents, last = path.split("__")
        node = x
        for p in parents:
            node = node[p]
        if value is None:
            node.pop(last, None)
        else:
            node[last] = value
    return x


MOVEON = {"id": cmi5.MOVEON_CATEGORY}
CMI5_CAT = {"id": cmi5.CMI5_CATEGORY}
PASSED = {"duration": "PT1S", "success": True}


@pytest.mark.parametrize("statement,expected", [
    (_bad(id=None), "id_missing"),
    (_bad(id="not-a-uuid"), "id_missing"),
    (_bad(timestamp=None), "timestamp"),
    (_bad(timestamp="2026-12-17T10:00:00-06:00"), "timestamp"),
    (_bad(PROGRESSED, context__extensions={}), "session"),          # an allowed statement needs the session id too
    (_bad(result__completion=False), "completion_missing"),
    (_bad(result__completion=None), "completion_missing"),
    (_bad("passed", _result={**PASSED, "completion": True}), "completion_not_allowed"),
    (_bad(result__success=True), "success_not_allowed"),
    (_bad(result__score={"scaled": 0.5}), "score_not_allowed"),
    (_bad(context__contextActivities__category=[CMI5_CAT]), "moveon_missing"),
    (_bad("passed", _result=PASSED, context__contextActivities__category=[CMI5_CAT]), "moveon_missing"),
    (_bad("terminated", context__contextActivities__category=[CMI5_CAT, MOVEON]), "moveon_not_allowed"),
    (_bad(PROGRESSED, context__contextActivities__category=[MOVEON]), "moveon_not_allowed"),
    (_bad("passed", _result={**PASSED, "score": {"raw": 9, "max": 10}}), "score_range"),
    (_bad("passed", _result={**PASSED, "score": {"raw": 9, "min": 0}}), "score_range"),
    (_bad("passed", _mastery=0.8, _result={**PASSED, "score": {"scaled": 0.9}}), "mastery_wrong"),  # the view's mark is 0.7
    (_bad("passed", _mastery=0.7, _result={**PASSED, "score": {"scaled": 0.9, "raw": 9, "min": 0, "max": 10}}), None),
])
def test_statement_shape_rules(statement, expected):
    """6c, found by the ADL test suite (CATAPULT 005-1): cmi5 9.1, 9.5, 9.6.2.2, 9.6.3.1, 9.7."""
    v = view(mastery_score=0.7)
    assert cmi5.check(st("initialized"), v) is None
    assert cmi5.check(statement, v) == expected


def test_mastery_score_and_launch_mode_rules():
    ok = {"duration": "PT1S", "success": True, "score": {"scaled": 0.8}}
    for result, verb, mastery, expected in (
        (ok, "passed", 0.8, None),
        ({**ok, "score": {"scaled": 0.79}}, "passed", 0.8, "passed_below_mastery"),
        # a score is optional (cmi5 9.3.4.0-2): passed / failed without one is accepted (6c, ADL test suite)
        ({"duration": "PT1S", "success": True}, "passed", 0.8, None),
        ({"duration": "PT1S", "success": False}, "failed", 0.8, None),
        ({"duration": "PT1S", "success": False, "score": {"scaled": 0.8}}, "failed", 0.8, "failed_at_mastery"),
        ({"duration": "PT1S", "success": False, "score": {"scaled": 0.5}}, "failed", 0.8, None),
    ):
        v = view(mastery_score=mastery)
        assert cmi5.check(st("initialized"), v) is None
        assert cmi5.check(st(verb, result=result, mastery=mastery), v) == expected, (verb, result)
    # with a pass mark, a score must say which pass mark it used (9.6.3.2-2); without a pass mark nothing is asked
    v = view(mastery_score=0.8)
    assert cmi5.check(st("initialized"), v) is None
    assert cmi5.check(st("passed", result=ok), v) == "mastery_missing"
    v = view()
    assert cmi5.check(st("initialized"), v) is None
    assert cmi5.check(st("passed", result=ok), v) is None
    # "initialized" only after the learner preferences were read (cmi5 11.0)
    v = view(prefs_read=False)
    assert cmi5.check(st("initialized"), v) == "before_preferences"
    v.prefs_read = True
    assert cmi5.check(st("initialized"), v) is None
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

async def setup_school(move_on="Completed", mastery=None, block=None):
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
        if block:
            await s.execute(update(ContentVersion).where(ContentVersion.id == v1.id).values(
                blocks=[{"block_id": block, "au_ids": [AU_IRI]}]))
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
        self.au = self.q["activityId"]  # the platform's id for the AU (cmi5 8.1.5), never the publisher's
        return self

    async def fetch(self):
        r = await self.content.post(self.q["fetch"][len(ORIGIN):])
        return r

    async def start(self, prefs=True):
        await self.open()
        r = await self.fetch()
        assert r.status_code == 200, r.text
        self.auth = {"Authorization": "Basic " + r.json()["auth-token"], **V103}
        if prefs:
            assert (await self.prefs()).status_code in (200, 404)  # cmi5 11.0: before "initialized"
        return self

    async def prefs(self):
        return await self.content.get("/xapi/agents/profile", headers=self.auth, params={
            "agent": json.dumps(self.actor), "profileId": cmi5.LEARNER_PREFERENCES})

    async def launch_data(self) -> dict:
        r = await self.content.get("/xapi/activities/state", headers=self.auth, params={
            "activityId": self.au, "agent": json.dumps(self.actor), "registration": self.q["registration"], "stateId": "LMS.LaunchData"})
        assert r.status_code == 200, r.text
        return r.json()

    async def send(self, *statements, auth=None):
        return await self.content.post("/xapi/statements", headers=auth or self.auth, json=list(statements))

    def st(self, verb, sid, obj=None, result=None):
        return st(verb, obj=obj or self.au, actor=self.actor, reg=self.q["registration"], sid=sid, result=result)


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
    assert again.status_code == 200 and again.json()["error-code"] == "1" and "auth-token" not in again.json()
    # LaunchData was written by the platform and the lesson can read it, not change it
    data = await lesson.launch_data()
    sid = data["contextTemplate"]["extensions"][cmi5.EXT_SESSION]
    assert data["launchMode"] == "Normal" and data["moveOn"] == "Completed" and data["returnURL"] == ORIGIN + "/done"
    assert data["contextTemplate"]["extensions"][cmi5.EXT_TEST] is True
    r = await content.put("/xapi/activities/state", headers=lesson.auth, content=b"{}", params={
        "activityId": lesson.au, "agent": json.dumps(lesson.actor), "registration": lesson.q["registration"], "stateId": "LMS.LaunchData"})
    assert r.status_code == 403
    # its own resume document works
    params = {"activityId": lesson.au, "agent": json.dumps(lesson.actor), "registration": lesson.q["registration"], "stateId": "cmi.suspend"}
    assert (await content.put("/xapi/activities/state", headers=lesson.auth, params=params, content=b'{"page":2}')).status_code == 204
    # saving again replaces it (a 1.0.3 lesson sends no If-Match; the LRS would answer 409 without the platform's help)
    assert (await content.put("/xapi/activities/state", headers=lesson.auth, params=params, content=b'{"page":3}')).status_code == 204
    r = await content.get("/xapi/activities/state", headers=lesson.auth, params=params)
    assert r.status_code == 200 and r.json() == {"page": 3} and "content-security-policy" in r.headers
    # a lesson library that adds its own "/" after the endpoint's (found by the ADL test suite, 6c) reaches the same door
    r = await content.get("/xapi//activities/state", headers=lesson.auth, params=params)
    assert r.status_code == 200 and r.json() == {"page": 3}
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
    # the platform's own course id (cmi5 9.3.9.0-8), the publisher's in "grouping" (9.6.2.3-2)
    assert sat["object"]["id"] == cmi5.platform_iri(cmi5_launch.homepage(), c.id) != COURSE_IRI
    assert sat["object"]["definition"]["type"] == cmi5.COURSE_TYPE
    assert {"id": COURSE_IRI} in sat["context"]["contextActivities"]["grouping"]
    # the AU is named by the platform's id; the publisher's AU id is in "grouping" of launched and of the context template
    launched = fake_lrs.statements[0]
    assert launched["object"]["id"] == lesson.au != AU_IRI and {"id": AU_IRI} in launched["context"]["contextActivities"]["grouping"]
    assert {"id": AU_IRI} in data["contextTemplate"]["contextActivities"]["grouping"]
    # a late batch (sent before the end, arriving just after terminated): its section / audio records are accepted ...
    late = st(PROGRESSED, AU_IRI + ":section:s02", actor=lesson.actor, reg=lesson.q["registration"], sid=sid, cmi5_cat=False)
    assert (await lesson.send(late)).status_code == 200
    # ... and so is the lesson's last save of its place (sent on Close), but not a delete
    place = {"activityId": lesson.au, "agent": json.dumps(lesson.actor), "registration": lesson.q["registration"], "stateId": "cmi.suspend"}
    assert (await lesson.content.put("/xapi/activities/state", headers=lesson.auth, params=place, content=b'{"page":7}')).status_code == 204
    assert (await lesson.content.get("/xapi/activities/state", headers=lesson.auth, params=place)).json() == {"page": 7}
    assert (await lesson.content.delete("/xapi/activities/state", headers=lesson.auth, params=place)).status_code == 403
    # ... but never a result, even late
    r = await lesson.send(lesson.st("completed", sid))
    assert r.status_code == 403 and r.json()["rule"] == "after_terminated"
    # after the grace minute: refused and counted for the owner
    async with AsyncSessionLocal() as s:
        await s.execute(update(Cmi5Launch).values(terminated_at=Cmi5Launch.terminated_at - timedelta(minutes=2)))
        await s.commit()
    r = await lesson.send(late)
    assert r.status_code == 403 and r.json()["rule"] == "after_terminated"
    assert (await lesson.content.put("/xapi/activities/state", headers=lesson.auth, params=place, content=b'{"page":8}')).status_code == 403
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
    fail["context"]["extensions"][cmi5.EXT_MASTERY] = 0.7
    assert (await lesson.send(lesson.st("initialized", sid), fail)).status_code == 200
    async with AsyncSessionLocal() as s:
        assert (await s.execute(select(ProgressCourse.status))).scalar_one() == "failed"
    # one passed / failed per session (cmi5 9.3.0.0-3): the second try is a new launch of the same registration
    win = lesson.st("passed", sid, result={"duration": "PT1M", "success": True, "score": {"scaled": 0.85}})
    win["context"]["extensions"][cmi5.EXT_MASTERY] = 0.7
    r = await lesson.send(win)
    assert r.status_code == 403 and r.json()["rule"] == "second_result"
    again = await Lesson(content, (await launch_as(client, a, c)).json()["url"]).start()
    sid2 = (await again.launch_data())["contextTemplate"]["extensions"][cmi5.EXT_SESSION]
    assert again.au == lesson.au and again.q["registration"] == lesson.q["registration"]  # same id within the registration
    win = again.st("passed", sid2, result={"duration": "PT1M", "success": True, "score": {"scaled": 0.85}})
    win["context"]["extensions"][cmi5.EXT_MASTERY] = 0.7
    assert (await again.send(again.st("initialized", sid2), win)).status_code == 200
    async with AsyncSessionLocal() as s:
        pc = (await s.execute(select(ProgressCourse))).scalar_one()
        pa = (await s.execute(select(ProgressAu))).scalar_one()
    assert pc.status == "passed" and float(pa.score_scaled) == 0.85 and pa.failed_at and pa.passed_at
    # the launch statement carries the pass mark (cmi5 9.6.3.2-1)
    assert fake_lrs.statements[0]["context"]["extensions"][cmi5.EXT_MASTERY] == 0.7


BLOCK_IRI = COURSE_IRI + ":block1"


async def test_block_and_course_satisfied_with_the_platform_ids(client, content, fake_lrs):
    """6c (ADL test suite, cmi5 9.3.9): when the last AU of a block is satisfied the platform says so for the BLOCK, then the
    course; each with ITS own id (type block / course), the publisher's id in grouping, the session that caused it."""
    a, b, c, v1 = await setup_school(block=BLOCK_IRI)
    await give(client, c.id, a.id)
    lesson = await Lesson(content, (await launch_as(client, a, c)).json()["url"]).start()
    sid = (await lesson.launch_data())["contextTemplate"]["extensions"][cmi5.EXT_SESSION]
    assert (await lesson.send(lesson.st("initialized", sid), lesson.st("completed", sid))).status_code == 200
    assert fake_lrs.verbs() == ["launched", "initialized", "completed", "satisfied", "satisfied"]
    block, course = fake_lrs.statements[3], fake_lrs.statements[4]
    home = cmi5_launch.homepage()
    assert block["object"] == {"objectType": "Activity", "id": cmi5.platform_iri(home, c.id, "block", BLOCK_IRI),
                               "definition": {"type": cmi5.BLOCK_TYPE}}
    assert {"id": BLOCK_IRI} in block["context"]["contextActivities"]["grouping"]
    assert course["object"]["id"] == cmi5.platform_iri(home, c.id) and {"id": COURSE_IRI} in course["context"]["contextActivities"]["grouping"]
    assert block["context"]["extensions"][cmi5.EXT_SESSION] == course["context"]["extensions"][cmi5.EXT_SESSION] == sid
    assert all(cmi5.platform_iri(home, c.id) in x for x in (block["object"]["id"], lesson.au))  # ours, made from the course row
    # sent once: a second launch says nothing more
    await Lesson(content, (await launch_as(client, a, c)).json()["url"]).start()
    assert fake_lrs.verbs().count("satisfied") == 2


async def test_not_applicable_is_satisfied_when_the_registration_starts(client, content, fake_lrs):
    """cmi5 9.6.1.1: moveOn is evaluated at registration: block and course "satisfied" come BEFORE "launched"."""
    a, b, c, v1 = await setup_school(move_on="NotApplicable", block=BLOCK_IRI)
    await give(client, c.id, a.id)
    assert (await launch_as(client, a, c)).status_code == 200
    assert fake_lrs.verbs() == ["satisfied", "satisfied", "launched"]
    assert [st["object"]["definition"]["type"] for st in fake_lrs.statements[:2]] == [cmi5.BLOCK_TYPE, cmi5.COURSE_TYPE]


async def test_initialized_only_after_the_learner_preferences_are_read(client, content, fake_lrs):
    """cmi5 11.0 (ADL test suite): the lesson reads cmi5LearnerPreferences first; an earlier "initialized" is refused."""
    a, b, c, v1 = await setup_school()
    await give(client, c.id, a.id)
    lesson = await Lesson(content, (await launch_as(client, a, c)).json()["url"]).start(prefs=False)
    sid = (await lesson.launch_data())["contextTemplate"]["extensions"][cmi5.EXT_SESSION]
    r = await lesson.send(lesson.st("initialized", sid))
    assert r.status_code == 403 and r.json()["rule"] == "before_preferences"
    assert (await lesson.prefs()).status_code == 404  # none saved yet: that counts as read
    assert (await lesson.send(lesson.st("initialized", sid))).status_code == 200
    # the publisher's AU id is not the activity any more (cmi5 8.1.5.0-6)
    r = await lesson.send(lesson.st("completed", sid, obj=AU_IRI))
    assert r.status_code == 403 and r.json()["rule"] == "activity"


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
    params = {"activityId": again.au, "agent": json.dumps(again.actor), "registration": again.q["registration"], "stateId": "cmi.suspend"}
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
