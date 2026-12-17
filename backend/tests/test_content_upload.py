"""Group 5a: owner uploads a cmi5 package, the check report, staging and publishing. Every package here is invented and built in
code (a few KB); no real content is ever in the repository."""
import io
import logging
import os
import struct
import uuid
import zipfile

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import package_check
from app.content_store import LocalContentStore, StoreError, get_store
from app.db import AsyncSessionLocal
from app.models import ContentAu, ContentCourse, ContentEvent, ContentGrant, ContentVersion

from .conftest import bearer, make_school, make_user, token_for

CID = "urn:test:inv:course1"
AU1 = CID + ":au1"
NS = "https://w3id.org/xapi/profiles/cmi5/v1/CourseStructure.xsd"


def cmi5_xml(course=CID, title="Invented lesson", lang="en", aus=None, root="courseStructure", extra="", raw_au=None) -> bytes:
    aus = aus if aus is not None else [(AU1, "index.html", {"moveOn": "Completed", "launchMethod": "AnyWindow"})]
    au_xml = raw_au if raw_au is not None else "".join(
        f'<au id="{aid}" {" ".join(f"{k}=" + chr(34) + str(v) + chr(34) for k, v in attrs.items())}>'
        f'<title><langstring lang="en">AU</langstring></title><url>{url}</url></au>' for aid, url, attrs in aus)
    return (f'<?xml version="1.0" encoding="UTF-8"?>{extra}<{root} xmlns="{NS}"><course id="{course}">'
            f'<title><langstring lang="{lang}">{title}</langstring></title></course>{au_xml}</{root}>').encode()


def make_zip(files: dict | list, comp=zipfile.ZIP_DEFLATED) -> bytes:
    """files: {path: bytes} or a list of (path or ZipInfo, bytes) for the odd cases."""
    items = list(files.items()) if isinstance(files, dict) else files
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", comp) as z:
        for name, data in items:
            z.writestr(name, data)
    return out.getvalue()


def package(course=CID, aus=None, **extra_files) -> dict:
    files = {"cmi5.xml": cmi5_xml(course=course, aus=aus), "index.html": b"<html><body>Hello</body></html>"}
    files.update({k.replace("__", "/").replace("_dot_", "."): v for k, v in extra_files.items()})
    return files


async def owner_and_schools():
    a = await make_school("School A")
    owner = await make_user("owner", email="owner@example.test")
    admin = await make_user("school_admin", email="admin@example.test", school=a)
    teacher = await make_user("teacher", email="teacher@example.test", school=a)
    return owner, a, admin, teacher


async def hdr(client, email="owner@example.test"):
    return bearer(await token_for(client, email))


async def up(client, data: bytes, name="course.zip", who="owner@example.test"):
    return await client.post("/api/admin/content/uploads", headers=await hdr(client, who), files={"file": (name, data)})


async def staged_ok(client, data: bytes, **kw):
    r = await up(client, data, **kw)
    assert r.status_code == 200, r.text
    assert r.json()["ok"], r.json()["errors"]
    return r.json()


async def publish(client, upload_id, publish=True):
    return await client.post(f"/api/admin/content/uploads/{upload_id}/publish", headers=await hdr(client), json={"publish": publish})


def codes(r) -> list[str]:
    return [e["code"] for e in r.json()["errors"]]


def staging_ids() -> list[str]:
    return sorted({k.split("/")[1] for k in get_store().list("staging")})


async def count(model):
    async with AsyncSessionLocal() as s:
        return (await s.execute(select(func.count()).select_from(model))).scalar_one()


# --- who may use it ---------------------------------------------------------------------------------------------------

async def test_only_the_owner_may_upload_publish_or_list(client):
    await owner_and_schools()
    data = make_zip(package())
    for who in ("admin@example.test", "teacher@example.test"):
        h = await hdr(client, who)
        assert (await client.post("/api/admin/content/uploads", headers=h, files={"file": ("c.zip", data)})).status_code == 403
        assert (await client.post("/api/admin/content/uploads/" + "a" * 32 + "/publish", headers=h, json={})).status_code == 403
        assert (await client.delete("/api/admin/content/uploads/" + "a" * 32, headers=h)).status_code == 403
        assert (await client.get("/api/admin/content/courses", headers=h)).status_code == 403
    assert (await client.get("/api/admin/content/courses")).status_code == 401
    assert staging_ids() == [] and await count(ContentCourse) == 0


def test_every_content_admin_route_has_the_owner_guard():
    from app.main import app
    for route in app.routes:
        if getattr(route, "path", "").startswith("/api/admin/content"):
            assert any(d.call.__name__ == "require_owner" for d in route.dependant.dependencies), route.path


# --- the good path ----------------------------------------------------------------------------------------------------

async def test_a_good_package_is_checked_then_published_as_version_1(client):
    owner, *_ = await owner_and_schools()
    rep = await staged_ok(client, make_zip(package()))
    f = rep["facts"]
    assert (f["cmi5_course_id"], f["title"], f["au_count"]) == (CID, "Invented lesson", 1)
    assert [(a["au_id"], a["launch_path"], a["move_on"], a["launch_method"], a["position"]) for a in f["aus"]] == [
        (AU1, "index.html", "Completed", "AnyWindow", 1)]
    assert f["has_scorm"] is False and f["file_count"] == 2 and rep["errors"] == [] and rep["existing_course"] is None
    assert "sha256" not in f
    # checked only: nothing in the database, files waiting in staging
    assert await count(ContentCourse) == 0 and staging_ids() == [rep["upload_id"]]
    r = await publish(client, rep["upload_id"])
    assert r.status_code == 201 and r.json()["number"] == 1 and r.json()["status"] == "published"
    async with AsyncSessionLocal() as s:
        course = (await s.execute(select(ContentCourse))).scalar_one()
        v = (await s.execute(select(ContentVersion))).scalar_one()
        assert course.cmi5_course_id == CID and course.title == "Invented lesson" and course.status == "active" and course.created_by == owner.id
        assert v.status == "published" and v.published_at is not None and v.storage_prefix == f"courses/{course.id}/v1" and len(v.sha256) == 64
        actions = sorted((await s.execute(select(ContentEvent.action))).scalars())
        assert actions == ["published", "uploaded"]
    store = get_store()
    assert store.get(f"{v.storage_prefix}/files/index.html") == b"<html><body>Hello</body></html>"
    assert staging_ids() == []  # staging is gone once published
    listed = (await client.get("/api/admin/content/courses", headers=await hdr(client))).json()
    assert [(c["title"], [x["number"] for x in c["versions"]]) for c in listed] == [("Invented lesson", [1])]


async def test_publish_as_a_draft_keeps_it_unpublished(client):
    await owner_and_schools()
    rep = await staged_ok(client, make_zip(package()))
    r = await publish(client, rep["upload_id"], publish=False)
    assert r.status_code == 201 and r.json()["status"] == "draft" and r.json()["published_at"] is None


async def test_french_and_arabic_titles_and_launch_query_and_encoded_path(client):
    await owner_and_schools()
    xml = cmi5_xml(title="Les condensateurs — chapitre 13", lang="fr", aus=[(AU1, "my%20page.html?mode=a#x", {})])
    rep = await staged_ok(client, make_zip({"cmi5.xml": xml, "my page.html": b"<p>x</p>"}))
    assert rep["facts"]["title"] == "Les condensateurs — chapitre 13" and rep["facts"]["language"] == "fr"
    assert rep["facts"]["aus"][0]["launch_path"] == "my page.html?mode=a"  # the AU's own query string is kept (6c)
    xml = cmi5_xml(course=CID + "ar", title="المكثفات", lang="ar")
    rep = await staged_ok(client, make_zip({"cmi5.xml": xml, "index.html": b"<p>x</p>"}))
    assert rep["facts"]["title"] == "المكثفات"


async def test_nested_blocks_and_several_aus_are_read(client):
    await owner_and_schools()
    raw = (f'<block id="{CID}:b1"><title><langstring lang="en">B</langstring></title>'
           f'<au id="{CID}:a1" moveOn="Passed" masteryScore="0.8"><title><langstring lang="en">A</langstring></title><url>index.html</url></au>'
           f'<au id="{CID}:a2"><title><langstring lang="en">A2</langstring></title><url>index.html</url></au></block>')
    rep = await staged_ok(client, make_zip({"cmi5.xml": cmi5_xml(raw_au=raw), "index.html": b"x"}))
    f = rep["facts"]
    assert f["au_count"] == 2 and [(a["move_on"], a["mastery_score"]) for a in f["aus"]] == [("Passed", 0.8), ("NotApplicable", None)]


async def test_every_au_keeps_its_own_launch_file_method_move_on_and_mastery(client):
    """In cmi5 these belong to each AU, not to the package: nothing of the second AU may be lost or replaced by the first."""
    await owner_and_schools()
    a2 = CID + ":au2"
    raw = (f'<au id="{AU1}" moveOn="Completed" launchMethod="AnyWindow"><title><langstring lang="en">Intro</langstring></title><url>index.html</url></au>'
           f'<au id="{a2}" moveOn="Passed" masteryScore="0.8" launchMethod="OwnWindow"><title><langstring lang="en">Quiz</langstring></title><url>quiz/q.html?x=1</url></au>')
    rep = await staged_ok(client, make_zip({"cmi5.xml": cmi5_xml(raw_au=raw), "index.html": b"a", "quiz/q.html": b"b"}))
    assert rep["facts"]["au_count"] == 2 and [a["position"] for a in rep["facts"]["aus"]] == [1, 2]
    r = await publish(client, rep["upload_id"])
    assert r.status_code == 201
    async with AsyncSessionLocal() as s:
        rows = (await s.execute(select(ContentAu).order_by(ContentAu.position))).scalars().all()
        v = (await s.execute(select(ContentVersion))).scalar_one()
    assert [(a.au_id, a.title, a.launch_path, a.launch_method, a.move_on, float(a.mastery_score) if a.mastery_score is not None else None, a.position)
            for a in rows] == [(AU1, "Intro", "index.html", "AnyWindow", "Completed", None, 1),
                               (a2, "Quiz", "quiz/q.html?x=1", "OwnWindow", "Passed", 0.8, 2)]
    assert v.au_count == 2 and v.au_ids == [AU1, a2] and all(a.version_id == v.id for a in rows)


# --- refusals: the zip itself -----------------------------------------------------------------------------------------

def _info(name: str, mode: int | None = None, flag_bits: int = 0) -> zipfile.ZipInfo:
    i = zipfile.ZipInfo(name)
    if mode is not None:
        i.external_attr = mode << 16
    i.flag_bits = flag_bits
    return i


HOSTILE = [
    ("zip-slip", [("../evil.html", b"x")], "bad_path"),
    ("zip-slip deeper", [("a/../../evil.html", b"x")], "bad_path"),
    ("absolute path", [("/etc/evil.html", b"x")], "bad_path"),
    ("drive letter", [("C:/evil.html", b"x")], "bad_path"),
    ("backslash", [("a\\evil.html", b"x")], "bad_path"),
    ("symlink", [(_info("link.html", 0o120777), b"index.html")], "symlink"),
    ("device file", [(_info("dev.html", 0o020644), b"")], "symlink"),
    ("name collision by capitals", [("Page.html", b"a"), ("page.HTML", b"b")], "name_collision"),
    ("php", [("shell.php", b"<?php ?>")], "file_type_forbidden"),
    ("exe", [("setup.exe", b"MZ")], "file_type_forbidden"),
    ("jar", [("app.jar", b"PK")], "file_type_forbidden"),
    ("nested zip", [("inner.zip", b"PK")], "file_type_forbidden"),
    ("htaccess", [(".htaccess", b"x")], "file_type_forbidden"),
    ("word file", [("notes.docx", b"x")], "file_type_not_allowed"),
    ("no extension", [("README", b"x")], "file_type_not_allowed"),
]


@pytest.mark.parametrize("label,extra,code", HOSTILE, ids=[h[0] for h in HOSTILE])
async def test_hostile_zips_are_refused_and_leave_nothing(client, label, extra, code):
    await owner_and_schools()
    base = [("cmi5.xml", cmi5_xml()), ("index.html", b"x")]
    data = make_zip(base + extra)
    r = await up(client, data)
    assert r.status_code == 200 and r.json()["ok"] is False and r.json()["upload_id"] is None
    assert code in codes(r), (label, codes(r))
    assert staging_ids() == [] and await count(ContentCourse) == 0  # nothing left behind



async def test_an_encrypted_entry_is_refused(client):
    await owner_and_schools()
    data = bytearray(make_zip({"cmi5.xml": cmi5_xml(), "index.html": b"x", "secret.html": b"y"}))
    pos = data.index(b"PK")
    while True:  # set the "encrypted" flag in the central directory entry of secret.html
        nlen = struct.unpack("<H", data[pos + 28:pos + 30])[0]
        if bytes(data[pos + 46:pos + 46 + nlen]) == b"secret.html":
            data[pos + 8] |= 0x1
            break
        pos = data.index(b"PK", pos + 4)
    r = await up(client, bytes(data))
    assert codes(r) == ["encrypted"] and staging_ids() == []


async def test_duplicate_entry_names_are_refused(client):
    await owner_and_schools()
    with pytest.warns(UserWarning):
        data = make_zip([("cmi5.xml", cmi5_xml()), ("index.html", b"a"), ("index.html", b"b")])
    r = await up(client, data)
    assert "duplicate_name" in codes(r) and staging_ids() == []


async def test_not_a_zip_truncated_and_lying_headers_are_refused(client):
    await owner_and_schools()
    assert codes(await up(client, b"this is not a zip at all")) == ["not_a_zip"]
    good = make_zip(package())
    assert codes(await up(client, good[: len(good) // 2])) == ["not_a_zip"]
    # a central directory that declares a smaller size than the real file: the read fails its check, never trusted
    data = bytearray(make_zip({"cmi5.xml": cmi5_xml(), "index.html": b"<html>" + b"a" * 5000 + b"</html>"}))
    pos = data.index(b"PK")
    while True:  # find the central header whose name is index.html
        nlen = struct.unpack("<H", data[pos + 28:pos + 30])[0]
        if bytes(data[pos + 46:pos + 46 + nlen]) == b"index.html":
            break
        pos = data.index(b"PK\x01\x02", pos + 4)
    data[pos + 24:pos + 28] = struct.pack("<I", 10)
    r = await up(client, bytes(data))
    assert r.json()["ok"] is False and codes(r)[0] in ("zip_corrupt", "size_mismatch")
    assert staging_ids() == []


async def test_a_zip_bomb_too_many_files_and_size_limits_are_refused(client, monkeypatch):
    await owner_and_schools()
    bomb = make_zip({"cmi5.xml": cmi5_xml(), "index.html": b"x", "big.txt": b"\0" * (6 * 1024 * 1024)})
    assert len(bomb) < 100_000 and "zip_bomb" in codes(await up(client, bomb))
    many = make_zip({"cmi5.xml": cmi5_xml(), "index.html": b"x", **{f"f{i}.txt": b"x" for i in range(5)}})
    monkeypatch.setattr(package_check, "MAX_FILES", 4)
    assert "too_many_files" in codes(await up(client, many))
    monkeypatch.setattr(package_check, "MAX_FILES", 5000)
    monkeypatch.setattr(package_check, "MAX_UNZIPPED", 100)
    assert "too_big_unzipped" in codes(await up(client, make_zip(package(extra_dot_txt=b"y" * 200))))
    monkeypatch.setattr(package_check, "MAX_UNZIPPED", 10**9)
    monkeypatch.setattr(package_check, "MAX_FILE", 50)
    assert "file_too_big" in codes(await up(client, make_zip({"cmi5.xml": cmi5_xml(), "index.html": b"x" * 100})))
    monkeypatch.setattr(package_check, "MAX_FILE", 10**9)
    monkeypatch.setattr(package_check, "MAX_ZIP_BYTES", 100)
    r = await up(client, make_zip(package()))
    assert r.status_code == 413 and r.json()["error_code"] == "package_too_big"
    assert staging_ids() == [] and await count(ContentCourse) == 0


# --- refusals: cmi5.xml -----------------------------------------------------------------------------------------------

def bad_au(url="index.html", attrs="", extra=""):
    return (f'<au id="{AU1}" {attrs}><title><langstring lang="en">A</langstring></title><url>{url}</url>{extra}</au>')


CMI5_CASES = [
    ("launch file missing", dict(raw_au=bad_au("missing.html")), "au_file_missing"),
    ("http launch url", dict(raw_au=bad_au("https://example.com/x.html")), "au_external_url"),
    ("javascript url", dict(raw_au=bad_au("javascript:alert(1)")), "au_external_url"),
    ("data url", dict(raw_au=bad_au("data:text/html,x")), "au_external_url"),
    ("protocol-relative url", dict(raw_au=bad_au("//example.com/x.html")), "au_external_url"),
    ("parent path", dict(raw_au=bad_au("../x.html")), "au_bad_url"),
    ("absolute path", dict(raw_au=bad_au("/index.html")), "au_bad_url"),
    ("empty url", dict(raw_au=bad_au("")), "au_no_url"),
    ("bad moveOn", dict(raw_au=bad_au(attrs='moveOn="Maybe"')), "bad_move_on"),
    ("bad launchMethod", dict(raw_au=bad_au(attrs='launchMethod="Popup"')), "bad_launch_method"),
    ("mastery over 1", dict(raw_au=bad_au(attrs='masteryScore="1.5"')), "bad_mastery_score"),
    ("mastery text", dict(raw_au=bad_au(attrs='masteryScore="high"')), "bad_mastery_score"),
    ("mastery nan", dict(raw_au=bad_au(attrs='masteryScore="nan"')), "bad_mastery_score"),
    ("launch parameters too long", dict(raw_au=bad_au(extra="<launchParameters>" + "p" * 4001 + "</launchParameters>")), "bad_launch_parameters"),
    ("entitlement key too long", dict(raw_au=bad_au(extra="<entitlementKey>" + "k" * 1001 + "</entitlementKey>")), "bad_entitlement_key"),
    ("no AU", dict(raw_au=""), "no_au"),
    ("bad AU id", dict(raw_au=bad_au().replace(AU1, "not an iri")), "bad_au_id"),
    ("duplicate AU id", dict(raw_au=bad_au() + bad_au()), "duplicate_au_id"),
    ("bad course id", dict(course="not an iri"), "bad_course_id"),
    # 6c, found by the ADL test suite (CATAPULT 201-2, 201-4, 204, 205-1, 205-2)
    ("bad block id", dict(raw_au=f'<block id="not an iri"><title><langstring lang="en">B</langstring></title>{bad_au()}</block>'),
     "bad_block_id"),
    ("duplicate block id", dict(raw_au=f'<block id="{CID}:b"><title><langstring lang="en">B</langstring></title>{bad_au()}</block>'
                                       f'<block id="{CID}:b"><title><langstring lang="en">B</langstring></title>'
                                       f'{bad_au().replace(AU1, AU1 + "x")}</block>'), "duplicate_block_id"),
    ("bad objective id", dict(raw_au=f'<objectives><objective id="w3id.org/no-scheme"><title><langstring lang="en">O</langstring>'
                                     f'</title></objective></objectives>{bad_au()}'), "bad_objective_id"),
    ("duplicate objective id", dict(raw_au=f'<objectives><objective id="{CID}:o"/><objective id="{CID}:o"/></objectives>{bad_au()}'),
     "duplicate_objective_id"),
    ("launch url uses a cmi5 name", dict(raw_au=bad_au("index.html?endpoint=http://example.org/lrs")), "au_url_reserved_param"),
    ("wrong root", dict(root="other"), "not_course_structure"),
]


@pytest.mark.parametrize("label,kw,code", CMI5_CASES, ids=[c[0] for c in CMI5_CASES])
async def test_each_cmi5_rule_is_enforced(client, label, kw, code):
    await owner_and_schools()
    r = await up(client, make_zip({"cmi5.xml": cmi5_xml(**kw), "index.html": b"x"}))
    assert r.json()["ok"] is False and code in codes(r), (label, codes(r))
    assert staging_ids() == []


async def test_blocks_are_kept_inner_first_with_every_au_inside(client):
    """6c: the platform says when a block is satisfied, so it keeps each block and ALL the AUs inside it (nested too)."""
    await owner_and_schools()
    au = lambda i: f'<au id="{CID}:au{i}"><title><langstring lang="en">A</langstring></title><url>index.html</url></au>'
    t = '<title><langstring lang="en">B</langstring></title>'
    raw = f'<block id="{CID}:outer">{t}{au(1)}<block id="{CID}:inner">{t}{au(2)}{au(3)}</block></block>{au(4)}'
    rep = await staged_ok(client, make_zip({"cmi5.xml": cmi5_xml(raw_au=raw), "index.html": b"x"}))
    assert rep["facts"]["au_ids"] == [f"{CID}:au{i}" for i in (1, 2, 3, 4)]
    r = await publish(client, rep["upload_id"])
    async with AsyncSessionLocal() as s:
        v = await s.get(ContentVersion, uuid.UUID(r.json()["id"]))
    assert v.blocks == [{"block_id": f"{CID}:inner", "au_ids": [f"{CID}:au2", f"{CID}:au3"]},
                        {"block_id": f"{CID}:outer", "au_ids": [f"{CID}:au1", f"{CID}:au2", f"{CID}:au3"]}]


async def test_hostile_xml_is_refused(client):
    await owner_and_schools()
    xxe = '<!DOCTYPE c [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
    laughs = ('<!DOCTYPE l [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;"><!ENTITY c "&b;&b;&b;&b;">]>')
    for doctype in (xxe, laughs):
        r = await up(client, make_zip({"cmi5.xml": cmi5_xml(extra=doctype, title="&x;"), "index.html": b"x"}))
        assert "xml_forbidden" in codes(r) or "xml_invalid" in codes(r)
    r = await up(client, make_zip({"cmi5.xml": b"<courseStructure><course", "index.html": b"x"}))
    assert codes(r) == ["xml_invalid"]
    assert staging_ids() == []


async def test_no_title_is_refused_and_a_missing_manifest_is_named(client):
    await owner_and_schools()
    no_title = cmi5_xml().replace(b'<title><langstring lang="en">Invented lesson</langstring></title>', b"")
    assert "no_title" in codes(await up(client, make_zip({"cmi5.xml": no_title, "index.html": b"x"})))
    r = await up(client, make_zip({"index.html": b"x"}))
    assert codes(r) == ["no_manifest"]
    r = await up(client, make_zip({"course/cmi5.xml": cmi5_xml(), "course/index.html": b"x"}))
    assert codes(r) == ["cmi5_not_at_root"]


# --- dual packages and SCORM-only -------------------------------------------------------------------------------------

MANIFEST_12 = (b'<?xml version="1.0"?><manifest identifier="m1" xmlns="http://www.imsproject.org/xsd/imscp_rootv1p1p2" '
               b'xmlns:adlcp="http://www.adlnet.org/xsd/adlcp_rootv1p2"><metadata><schema>ADL SCORM</schema>'
               b'<schemaversion>1.2</schemaversion></metadata><organizations/><resources/></manifest>')
SCHEMAS = {name: b'<?xml version="1.0"?><xsd:schema xmlns:xsd="http://www.w3.org/2001/XMLSchema"/>' for name in (
    "imscp_rootv1p1p2.xsd", "adlcp_rootv1p2.xsd", "ims_xml.xsd", "imsmd_rootv1p2p1.xsd")}


def dual(manifest=MANIFEST_12) -> dict:
    files = {"cmi5.xml": cmi5_xml(), "index.html": b"<html>lesson</html>", "imsmanifest.xml": manifest,
             "scorm/lesson.js": b"var API = null;", "shared/course.js": b"//js", "audio/a1.mp3": b"ID3" + b"\0" * 64,
             "captions/en.vtt": b"WEBVTT\n\n00:00.000 --> 00:01.000\nHi\n", "xsd/imsmd.dtd": b"<!ELEMENT a ANY>"}
    files.update({name: data for name, data in SCHEMAS.items()})
    return files


async def test_a_typical_dual_package_with_scorm_schema_files_passes_and_keeps_every_file(client):
    await owner_and_schools()
    files = dual()
    rep = await staged_ok(client, make_zip(files))
    f = rep["facts"]
    assert f["has_scorm"] is True and f["scorm_version"] == "1.2" and f["file_count"] == len(files)
    assert not any(w["code"] in ("external_references",) for w in rep["warnings"])
    assert (await publish(client, rep["upload_id"])).status_code == 201
    async with AsyncSessionLocal() as s:
        v = (await s.execute(select(ContentVersion))).scalar_one()
        assert v.has_scorm is True and v.scorm_version == "1.2"
    store = get_store()
    for path, data in files.items():  # the SCORM files are stored untouched, byte for byte
        assert store.get(f"{v.storage_prefix}/files/{path}") == data, path


async def test_scorm_2004_unknown_and_unreadable_manifests(client):
    await owner_and_schools()
    m2004 = MANIFEST_12.replace(b"<schemaversion>1.2</schemaversion>", b"<schemaversion>2004 4th Edition</schemaversion>")
    assert (await staged_ok(client, make_zip(dual(m2004))))["facts"]["scorm_version"] == "2004"
    odd = MANIFEST_12.replace(b"<schemaversion>1.2</schemaversion>", b"<schemaversion>9.9</schemaversion>")
    rep = await staged_ok(client, make_zip(dual(odd)))
    assert rep["facts"]["scorm_version"] is None and "scorm_version_unknown" in [w["code"] for w in rep["warnings"]]
    rep = await staged_ok(client, make_zip(dual(b"<manifest")))
    assert "scorm_manifest_unreadable" in [w["code"] for w in rep["warnings"]] and rep["facts"]["has_scorm"] is True
    xxe = b'<!DOCTYPE m [<!ENTITY x SYSTEM "file:///etc/passwd">]><manifest>&x;</manifest>'
    assert "xml_forbidden" in codes(await up(client, make_zip(dual(xxe))))


async def test_scorm_only_is_refused_with_its_own_code(client):
    await owner_and_schools()
    r = await up(client, make_zip({"imsmanifest.xml": MANIFEST_12, "index.html": b"x", **SCHEMAS}))
    assert r.status_code == 200 and r.json()["ok"] is False and codes(r) == ["scorm_only"]
    assert staging_ids() == [] and await count(ContentCourse) == 0


# --- warnings: they do not block ---------------------------------------------------------------------------------------

async def test_warnings_are_given_in_codes_and_do_not_block(client, monkeypatch):
    await owner_and_schools()
    monkeypatch.setattr(package_check, "BIG_FILE_WARNING", 10)
    files = package(
        script_dot_js=b"var x = eval('1+1'); var f = new Function('a', 'return a');",
        lib_dot_js=b'fetch("https://cdn.example.com/lib.js"); var ns = "http://www.w3.org/2000/svg";',
        icon_dot_svg=b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
        big_dot_txt=b"y" * 50)
    files[".DS_Store"] = b"junk"
    files["__MACOSX/._index.html"] = b"junk"
    files["cmi5.xml"] = cmi5_xml(aus=[(AU1, "index.html", {"moveOn": "Passed"})])
    rep = await staged_ok(client, make_zip(files))
    w = {x["code"]: x for x in rep["warnings"]}
    assert w["may_need_eval"]["names"] == ["script.js"]
    assert w["external_references"]["hosts"] == ["cdn.example.com"]  # the w3.org namespace is not an external reference
    assert w["svg_script"]["names"] == ["icon.svg"] and "no_mastery_score" in w and "big_file" in w and w["junk_skipped"]["count"] >= 2
    r = await publish(client, rep["upload_id"])
    assert r.status_code == 201
    store = get_store()
    async with AsyncSessionLocal() as s:
        v = (await s.execute(select(ContentVersion))).scalar_one()
    assert not store.exists(f"{v.storage_prefix}/files/.DS_Store") and not store.list(f"{v.storage_prefix}/files/__MACOSX")
    assert {x["code"] for x in v.warnings} >= {"may_need_eval", "external_references"}  # kept with the version


# --- versions ---------------------------------------------------------------------------------------------------------

async def test_same_course_id_makes_a_new_version_and_withdraws_the_old_one(client):
    await owner_and_schools()
    r1 = await publish(client, (await staged_ok(client, make_zip(package())))["upload_id"])
    rep = await staged_ok(client, make_zip(package(extra_dot_txt=b"v2")))
    assert rep["existing_course"]["next_number"] == 2 and rep["existing_course"]["title"] == "Invented lesson"
    r2 = await publish(client, rep["upload_id"])
    assert r2.json()["number"] == 2 and r2.json()["status"] == "published"
    async with AsyncSessionLocal() as s:
        rows = {v.number: v for v in (await s.execute(select(ContentVersion))).scalars()}
        assert (rows[1].status, rows[2].status) == ("withdrawn", "published") and await s.scalar(select(func.count()).select_from(ContentCourse)) == 1
        events = (await s.execute(select(ContentEvent.action))).scalars().all()
        assert sorted(events) == ["published", "published", "uploaded", "uploaded", "withdrawn"]
    store = get_store()
    assert store.exists(rows[1].storage_prefix + "/files/index.html") and store.exists(rows[2].storage_prefix + "/files/extra.txt")  # old files kept


async def test_a_new_version_must_keep_every_published_au_id_and_may_add_more(client):
    await owner_and_schools()
    two = package(aus=[(AU1, "index.html", {}), (CID + ":au2", "index.html", {})])
    await publish(client, (await staged_ok(client, make_zip(two)))["upload_id"])
    r = await up(client, make_zip(package()))  # drops au2
    assert r.json()["ok"] is False and codes(r) == ["au_ids_missing"] and r.json()["errors"][0]["ids"] == [CID + ":au2"]
    assert staging_ids() == []
    three = package(aus=[(AU1, "index.html", {}), (CID + ":au2", "index.html", {}), (CID + ":au3", "index.html", {})])
    assert (await publish(client, (await staged_ok(client, make_zip(three)))["upload_id"])).json()["number"] == 2


async def test_a_draft_never_published_does_not_pin_its_au_ids(client):
    await owner_and_schools()
    two = package(aus=[(AU1, "index.html", {}), (CID + ":au2", "index.html", {})])
    await publish(client, (await staged_ok(client, make_zip(two)))["upload_id"], publish=False)  # draft only
    assert (await up(client, make_zip(package()))).json()["ok"] is True


async def test_publishing_a_draft_course_version_then_another_keeps_one_published(client):
    await owner_and_schools()
    await publish(client, (await staged_ok(client, make_zip(package())))["upload_id"], publish=False)
    await publish(client, (await staged_ok(client, make_zip(package(extra_dot_txt=b"2"))))["upload_id"])
    await publish(client, (await staged_ok(client, make_zip(package(extra_dot_txt=b"3"))))["upload_id"])
    async with AsyncSessionLocal() as s:
        st = {v.number: v.status for v in (await s.execute(select(ContentVersion))).scalars()}
    assert st == {1: "draft", 2: "withdrawn", 3: "published"}


# --- storing is all or nothing; staging expires -----------------------------------------------------------------------

async def test_a_failure_while_storing_leaves_no_rows_and_no_final_files(client, monkeypatch):
    await owner_and_schools()
    rep = await staged_ok(client, make_zip(package()))
    store = get_store()

    def boom(*a, **k):
        raise RuntimeError("disk full")
    monkeypatch.setattr(store, "move_prefix", boom)
    with pytest.raises(RuntimeError):
        await publish(client, rep["upload_id"])
    assert await count(ContentCourse) == 0 and await count(ContentVersion) == 0 and await count(ContentEvent) == 0
    assert store.list("courses") == [] and staging_ids() == [rep["upload_id"]]  # still waiting: the owner can try again
    monkeypatch.undo()
    assert (await publish(client, rep["upload_id"])).status_code == 201


async def test_a_failure_at_commit_removes_the_stored_files_again(client, monkeypatch):
    await owner_and_schools()
    rep = await staged_ok(client, make_zip(package()))
    store = get_store()
    state = {"moved": False}
    real_move, real_commit = store.move_prefix, AsyncSession.commit

    def moving(*a, **k):
        real_move(*a, **k)
        state["moved"] = True

    async def commit(self):
        if state["moved"]:
            raise IntegrityError("x", {}, Exception("race"))
        return await real_commit(self)
    monkeypatch.setattr(store, "move_prefix", moving)
    monkeypatch.setattr(AsyncSession, "commit", commit)
    r = await publish(client, rep["upload_id"])
    assert r.status_code == 409 and r.json()["error_code"] == "content_conflict"
    monkeypatch.undo()
    assert await count(ContentCourse) == 0 and await count(ContentVersion) == 0
    assert store.list("courses") == []  # the files that had been moved are gone


async def test_staged_uploads_expire_after_24_hours_and_can_be_discarded(client):
    await owner_and_schools()
    store = get_store()
    old = await staged_ok(client, make_zip(package()))
    report = store.root / "staging" / old["upload_id"] / "report.json"
    past = report.stat().st_mtime - 25 * 3600
    os.utime(report, (past, past))
    r = await publish(client, old["upload_id"])  # expired: gone
    assert r.status_code == 404 and r.json()["error_code"] == "upload_not_found" and staging_ids() == []
    a = await staged_ok(client, make_zip(package()))
    r = await client.delete(f"/api/admin/content/uploads/{a['upload_id']}", headers=await hdr(client))
    assert r.status_code == 204 and staging_ids() == []
    assert (await publish(client, a["upload_id"])).status_code == 404
    # the next upload also clears an old one nobody confirmed
    b = await staged_ok(client, make_zip(package()))
    rb = store.root / "staging" / b["upload_id"] / "report.json"
    os.utime(rb, (past, past))
    c = await staged_ok(client, make_zip(package(extra_dot_txt=b"1")))
    assert staging_ids() == [c["upload_id"]]
    assert (await client.post("/api/admin/content/uploads/not-an-id/publish", headers=await hdr(client), json={})).status_code == 404


async def test_the_package_text_and_names_are_never_logged(client, caplog):
    await owner_and_schools()
    with caplog.at_level(logging.DEBUG):
        rep = await staged_ok(client, make_zip(package(secretmark_dot_html=b"<p>TOPSECRETMARK</p>")))
        await publish(client, rep["upload_id"])
    assert "TOPSECRETMARK" not in caplog.text and "secretmark" not in caplog.text


# --- the store and the database rules ---------------------------------------------------------------------------------

def test_the_local_store_refuses_bad_keys_and_moves_folders_whole(tmp_path):
    s = LocalContentStore(tmp_path)
    for key in ("../x", "/abs", "a/../../x", "a\\b", "C:/x", "", "a\x00b"):
        with pytest.raises(StoreError):
            s.put(key, b"x")
    s.put("a/b/c.txt", b"hello")
    assert s.get("a/b/c.txt") == b"hello" and s.list("a") == ["a/b/c.txt"] and s.exists("a/b/c.txt")
    s.move_prefix("a/b", "z/b")
    assert not s.exists("a/b/c.txt") and s.get("z/b/c.txt") == b"hello"
    s.put("a/b/c.txt", b"other")
    with pytest.raises(StoreError):
        s.move_prefix("a/b", "z/b")  # never overwrites
    with pytest.raises(StoreError):
        s.delete_prefix("")
    s.delete_prefix("z")
    assert s.list("z") == []


def test_clean_name_rules():
    c = package_check.clean_name
    assert c("a/b.html") == "a/b.html" and c("./a//b.html") == "a/b.html"
    for bad in ("../a", "a/../b", "/a", "C:\\a", "a\\b", "a\x00b", "a\nb", ""):
        assert c(bad) is None, bad


async def _course(s):
    c = ContentCourse(cmi5_course_id="urn:t:" + os.urandom(4).hex(), title="T")
    s.add(c)
    await s.flush()
    return c


def _version(course_id, number, status="draft", sha="a" * 64, **kw):
    from datetime import datetime, timezone
    values = dict(course_id=course_id, number=number, status=status, storage_prefix="p/" + os.urandom(6).hex(), sha256=sha, size_bytes=1,
                  file_count=1, au_count=1, au_ids=["urn:x:1"],
                  published_at=datetime.now(timezone.utc) if status in ("published", "withdrawn") else None)
    values.update(kw)
    return ContentVersion(**values)


async def test_database_keeps_one_published_version_per_course_and_checks_values(client):
    from datetime import datetime, timedelta, timezone
    school = await make_school("S")
    async with AsyncSessionLocal() as s:
        c = await _course(s)
        s.add_all([_version(c.id, 1, "published"), _version(c.id, 2, "withdrawn")])
        await s.commit()
        cid = c.id
    for bad in (_version(cid, 3, "published"), _version(cid, 2), _version(cid, 4, sha="XYZ"), _version(cid, 0)):
        async with AsyncSessionLocal() as s:
            s.add(bad)
            with pytest.raises(IntegrityError):
                await s.commit()
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as s:  # grants: end after start; one ACTIVE grant per course and school; revoked needs a date
        s.add(ContentGrant(course_id=cid, school_id=school.id, starts_at=now, ends_at=now - timedelta(days=1)))
        with pytest.raises(IntegrityError):
            await s.commit()
    async with AsyncSessionLocal() as s:
        s.add(ContentGrant(course_id=cid, school_id=school.id, starts_at=now))
        await s.commit()
    async with AsyncSessionLocal() as s:
        s.add(ContentGrant(course_id=cid, school_id=school.id, starts_at=now))
        with pytest.raises(IntegrityError):
            await s.commit()
    async with AsyncSessionLocal() as s:
        s.add(ContentGrant(course_id=cid, school_id=school.id, starts_at=now, status="revoked"))  # revoked but no revoked_at
        with pytest.raises(IntegrityError):
            await s.commit()
    async with AsyncSessionLocal() as s:
        s.add(ContentGrant(course_id=cid, school_id=school.id, starts_at=now, status="revoked", revoked_at=now))  # history rows are fine
        await s.commit()


async def _must_fail(obj):
    async with AsyncSessionLocal() as s:
        s.add(obj)
        with pytest.raises(IntegrityError):
            await s.commit()


async def test_database_checks_on_versions_and_aus(client):
    from datetime import datetime, timezone
    async with AsyncSessionLocal() as s:
        c = await _course(s)
        first = _version(c.id, 1, storage_prefix="courses/x/v1")
        s.add(first)
        await s.commit()
        cid, vid = c.id, first.id
    await _must_fail(_version(cid, 2, storage_prefix="courses/x/v1"))                      # one folder, one version
    await _must_fail(_version(cid, 2, au_count=2))                                        # au_ids and au_count must agree
    await _must_fail(_version(cid, 2, au_count=1, au_ids=[]))
    await _must_fail(_version(cid, 2, has_scorm=False, scorm_version="1.2"))             # a SCORM version needs the flag
    await _must_fail(_version(cid, 2, status="draft", published_at=datetime.now(timezone.utc)))
    await _must_fail(_version(cid, 2, status="published", published_at=None))
    async with AsyncSessionLocal() as s:  # the good ones still go in
        s.add_all([_version(cid, 2, has_scorm=True, scorm_version="2004"), _version(cid, 3, status="withdrawn")])
        await s.commit()
    ok = dict(version_id=vid, au_id="urn:x:1", title="T", launch_path="index.html", launch_method="AnyWindow", move_on="Completed", position=1)
    async with AsyncSessionLocal() as s:
        s.add(ContentAu(**ok))
        await s.commit()
    await _must_fail(ContentAu(**{**ok, "position": 2}))                                   # same AU id twice in a version
    await _must_fail(ContentAu(**{**ok, "au_id": "urn:x:2"}))                              # same position twice
    await _must_fail(ContentAu(**{**ok, "au_id": "urn:x:2", "position": 2, "move_on": "Maybe"}))
    await _must_fail(ContentAu(**{**ok, "au_id": "urn:x:2", "position": 2, "mastery_score": 1.5}))
    await _must_fail(ContentAu(**{**ok, "au_id": "urn:x:2", "position": 2, "launch_method": "Popup"}))


# --- discarding, and publishing a new version over the old one --------------------------------------------------------

async def test_discarding_a_checked_upload_writes_no_row_and_no_audit_event(client):
    """A checked upload exists only in staging; the database hears about it when it is saved or published. So discarding never
    has a row to delete (the audit trail's version link is RESTRICT)."""
    await owner_and_schools()
    rep = await staged_ok(client, make_zip(package()))
    assert (await count(ContentCourse), await count(ContentVersion), await count(ContentAu), await count(ContentEvent)) == (0, 0, 0, 0)
    assert (await client.delete(f"/api/admin/content/uploads/{rep['upload_id']}", headers=await hdr(client))).status_code == 204
    assert (await count(ContentCourse), await count(ContentVersion), await count(ContentAu), await count(ContentEvent)) == (0, 0, 0, 0)
    assert staging_ids() == []


async def test_publishing_withdraws_the_old_version_in_the_same_transaction(client, monkeypatch):
    await owner_and_schools()
    await publish(client, (await staged_ok(client, make_zip(package())))["upload_id"])
    rep = await staged_ok(client, make_zip(package(extra_dot_txt=b"2")))
    store = get_store()
    real = store.move_prefix

    def boom(*a, **k):
        raise RuntimeError("disk full")
    monkeypatch.setattr(store, "move_prefix", boom)
    with pytest.raises(RuntimeError):  # fails AFTER the old version was marked withdrawn in the session
        await publish(client, rep["upload_id"])
    async with AsyncSessionLocal() as s:  # ...so the old one must still be published, and the new one not there
        st = {v.number: v.status for v in (await s.execute(select(ContentVersion))).scalars()}
    assert st == {1: "published"}
    monkeypatch.setattr(store, "move_prefix", real)
    r = await publish(client, rep["upload_id"])  # the unique-published index never fails: old withdrawn first, then the new one
    assert r.status_code == 201 and r.json()["status"] == "published"
    async with AsyncSessionLocal() as s:
        st = {v.number: v.status for v in (await s.execute(select(ContentVersion))).scalars()}
        withdrawn = (await s.execute(select(func.count()).select_from(ContentEvent).where(ContentEvent.action == "withdrawn"))).scalar_one()
    assert st == {1: "withdrawn", 2: "published"} and withdrawn == 1


async def test_an_expired_but_active_grant_still_blocks_a_new_grant_and_dates_are_changed_instead(client):
    """The database allows one ACTIVE grant per course and school, whatever its dates. An expired one that nobody revoked still
    occupies the place, so a new grant is refused; the way forward is to change its dates (audit action grant_changed)
    or revoke it. (The screens and routes for grants come in 5b; this pins the rule they rely on.)"""
    from datetime import datetime, timedelta, timezone
    school = await make_school("S")
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as s:
        c = await _course(s)
        g = ContentGrant(course_id=c.id, school_id=school.id, starts_at=now - timedelta(days=30), ends_at=now - timedelta(days=1))
        s.add(g)
        await s.commit()
        cid, gid = c.id, g.id
    await _must_fail(ContentGrant(course_id=cid, school_id=school.id, starts_at=now))
    async with AsyncSessionLocal() as s:  # change the dates of the same grant
        g = await s.get(ContentGrant, gid)
        g.ends_at = now + timedelta(days=30)
        s.add(ContentEvent(course_id=cid, school_id=school.id, action="grant_changed"))
        await s.commit()
    async with AsyncSessionLocal() as s:
        assert (await s.get(ContentGrant, gid)).ends_at > now
        assert (await s.execute(select(ContentEvent.action))).scalars().all() == ["grant_changed"]
    async with AsyncSessionLocal() as s:  # revoking frees the place for a fresh grant
        g = await s.get(ContentGrant, gid)
        g.status, g.revoked_at = "revoked", now
        await s.commit()
    async with AsyncSessionLocal() as s:
        s.add(ContentGrant(course_id=cid, school_id=school.id, starts_at=now))
        await s.commit()


async def test_launch_parameters_and_entitlement_key_are_stored_per_au_and_otherwise_null(client):
    """Stored only (the launch group uses them): an AU with both keeps them exactly, an AU with neither (or empty elements) has NULL."""
    await owner_and_schools()
    a2, a3 = CID + ":au2", CID + ":au3"
    params = '{"level": 2, "lang": "fr", "note": "é & <b>"}'
    raw = (f'<au id="{AU1}"><title><langstring lang="en">One</langstring></title><url>index.html</url></au>'
           f'<au id="{a2}"><title><langstring lang="en">Two</langstring></title><url>index.html</url>'
           f'<launchParameters>{params.replace("&", "&amp;").replace("<", "&lt;")}</launchParameters><entitlementKey>key-123</entitlementKey></au>'
           f'<au id="{a3}"><title><langstring lang="en">Three</langstring></title><url>index.html</url>'
           f'<launchParameters>  </launchParameters><entitlementKey/></au>')
    rep = await staged_ok(client, make_zip({"cmi5.xml": cmi5_xml(raw_au=raw), "index.html": b"x"}))
    assert [(a["launch_parameters"], a["entitlement_key"]) for a in rep["facts"]["aus"]] == [(None, None), (params, "key-123"), (None, None)]
    assert (await publish(client, rep["upload_id"])).status_code == 201
    async with AsyncSessionLocal() as s:
        rows = (await s.execute(select(ContentAu).order_by(ContentAu.position))).scalars().all()
    assert [(a.launch_parameters, a.entitlement_key) for a in rows] == [(None, None), (params, "key-123"), (None, None)]


async def test_database_limits_on_launch_parameters_and_entitlement_key(client):
    async with AsyncSessionLocal() as s:
        c = await _course(s)
        v = _version(c.id, 1)
        s.add(v)
        await s.commit()
        vid = v.id
    base = dict(version_id=vid, title="T", launch_path="index.html", launch_method="AnyWindow", move_on="Completed")
    await _must_fail(ContentAu(**base, au_id="u:1", position=1, launch_parameters=""))
    await _must_fail(ContentAu(**base, au_id="u:1", position=1, launch_parameters="x" * 4001))
    await _must_fail(ContentAu(**base, au_id="u:1", position=1, entitlement_key=""))
    await _must_fail(ContentAu(**base, au_id="u:1", position=1, entitlement_key="x" * 1001))
    async with AsyncSessionLocal() as s:
        s.add(ContentAu(**base, au_id="u:1", position=1, launch_parameters="x" * 4000, entitlement_key="y" * 1000))
        await s.commit()
