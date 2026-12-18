"""Group 7a: the teacher's course builder (who sees and changes what, sections and items, pages, files, links, lessons,
order, copy, delete). Invented people, courses and files only."""
import uuid

from sqlalchemy import select

from app.content_store import get_store
from app.db import AsyncSessionLocal
from app.models import CoordinatorTeacher, TeachingFile, User

from .test_content_preview import _fresh_redis, content  # noqa: F401  (fixtures: the content server and its Redis)
from .test_licences import ADMIN, OWNER, base, give, grant, h
from .test_my_courses import setup

T0, T1, COORD = "t0.a@example.test", "t1.a@example.test", "coord.a@example.test"
PDF = b"%PDF-1.4\n% invented test file\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40
DOCX = b"PK\x03\x04" + b"\x00" * 40


def tb(w) -> str:
    return f"{base(w)}/teaching"


def doc(*blocks) -> dict:
    return {"type": "doc", "content": list(blocks) or [{"type": "paragraph"}]}


def para(text, *marks) -> dict:
    node = {"type": "text", "text": text}
    if marks:
        node["marks"] = list(marks)
    return {"type": "paragraph", "content": [node]}


async def new_course(client, w, who=T0, title="Electricity, part 1") -> dict:
    r = await client.post(f"{tb(w)}/courses", headers=await h(client, who), json={"title": title, "language": "en"})
    assert r.status_code == 201, r.text
    return r.json()


async def add_section(client, w, cid, who=T0, title="Week 1") -> dict:
    r = await client.post(f"{tb(w)}/courses/{cid}/sections", headers=await h(client, who), json={"title": title})
    assert r.status_code == 201, r.text
    return r.json()["sections"][-1]


async def add_item(client, w, cid, sid, kind, title, payload, who=T0):
    return await client.post(f"{tb(w)}/courses/{cid}/items", headers=await h(client, who),
                             json={"section_id": sid, "kind": kind, "title": title, "payload": payload})


async def upload(client, w, cid, name, data, kind="file", who=T0):
    return await client.post(f"{tb(w)}/courses/{cid}/files", headers=await h(client, who),
                             files={"file": (name, data)}, data={"kind": kind})


async def coordinate(w, teacher):
    async with AsyncSessionLocal() as s:
        coord = (await s.execute(select(User).where(User.email == COORD))).scalar_one()
        s.add(CoordinatorTeacher(school_id=w["a"].id, coordinator_id=coord.id, teacher_id=teacher.id))
        await s.commit()


async def test_who_sees_and_changes_a_course(client):
    w = await setup()
    c = await new_course(client, w)
    assert (c["state"], c["ever_published"], c["can_edit"], c["can_manage"], c["sections"]) == ("draft", False, True, True, [])
    url = f"{tb(w)}/courses/{c['id']}"
    # another teacher, a coordinator of nobody, another school: the course does not exist; a student: no door
    for who, code in ((T1, 404), (COORD, 404), ("admin.b@example.test", 404), ("s0.a@example.test", 403)):
        assert (await client.get(url, headers=await h(client, who))).status_code == code, who
    # a student may not make one
    r = await client.post(f"{tb(w)}/courses", headers=await h(client, "s0.a@example.test"), json={"title": "x"})
    assert r.status_code == 403
    # the coordinator of the author reads, never changes
    await coordinate(w, w["t"][0])
    r = await client.get(url, headers=await h(client, COORD))
    assert r.status_code == 200 and (r.json()["can_edit"], r.json()["can_manage"]) == (False, False)
    r = await client.patch(url, headers=await h(client, COORD), json={"title": "Changed"})
    assert r.status_code == 403 and r.json()["error_code"] == "read_only"
    r = await client.post(f"{tb(w)}/courses", headers=await h(client, COORD), json={"title": "x"})
    assert r.status_code == 403
    # the school admin and the owner: everything
    for who in (ADMIN, OWNER):
        r = await client.get(url, headers=await h(client, who))
        assert r.status_code == 200 and (r.json()["can_edit"], r.json()["can_manage"]) == (True, True), who
    # lists: the author and the admin see it, the other teacher does not
    assert [x["title"] for x in (await client.get(f"{tb(w)}/courses", headers=await h(client, T0))).json()] == [c["title"]]
    assert (await client.get(f"{tb(w)}/courses", headers=await h(client, T1))).json() == []
    assert len((await client.get(f"{tb(w)}/courses", headers=await h(client, ADMIN))).json()) == 1


async def test_co_editors(client):
    w = await setup()
    c = await new_course(client, w)
    url = f"{tb(w)}/courses/{c['id']}"
    t1 = w["t"][1]
    # a co-editor must be a teacher of this school
    r = await client.put(f"{url}/editors", headers=await h(client, T0), json={"teacher_ids": [str(w["s"][0].id)]})
    assert r.status_code == 422 and r.json()["error_code"] == "editor_not_teacher"
    r = await client.put(f"{url}/editors", headers=await h(client, T0), json={"teacher_ids": [str(t1.id)]})
    assert r.status_code == 200 and [e["display_name"] for e in r.json()["editors"]] == ["Teacher 1"]
    # the co-editor edits, but neither deletes nor chooses co-editors
    r = await client.patch(url, headers=await h(client, T1), json={"title": "Electricity, together"})
    assert r.status_code == 200 and (r.json()["can_edit"], r.json()["can_manage"]) == (True, False)
    assert (await client.put(f"{url}/editors", headers=await h(client, T1), json={"teacher_ids": []})).status_code == 403
    assert (await client.delete(url, headers=await h(client, T1))).status_code == 403
    assert [x["title"] for x in (await client.get(f"{tb(w)}/courses", headers=await h(client, T1))).json()] == ["Electricity, together"]
    # removed: the course is gone for them
    await client.put(f"{url}/editors", headers=await h(client, T0), json={"teacher_ids": []})
    assert (await client.get(url, headers=await h(client, T1))).status_code == 404


async def test_sections_items_states_and_delete(client):
    w = await setup()
    c = await new_course(client, w)
    url = f"{tb(w)}/courses/{c['id']}"
    s1 = await add_section(client, w, c["id"])
    assert s1["state"] == "draft"
    r = await add_item(client, w, c["id"], s1["id"], "page", "Ohm's law", {"doc": doc(para("V = R x I", {"type": "bold"}))})
    assert r.status_code == 201 and (r.json()["state"], r.json()["language"]) == ("draft", "en")
    page_id = r.json()["id"]
    r = await add_item(client, w, c["id"], s1["id"], "link", "Simulator", {"url": "https://example.org/sim"})
    assert r.status_code == 201 and r.json()["url"] == "https://example.org/sim"
    r = await add_item(client, w, c["id"], s1["id"], "link", "Plain", {"url": "http://example.org"})
    assert r.status_code == 422 and r.json()["error_code"] == "link_invalid"
    r = await add_item(client, w, c["id"], s1["id"], "link", "Script", {"url": "javascript:alert(1)"})
    assert r.status_code == 422
    # dates: the end after the start
    r = await client.patch(f"{url}/items/{page_id}", headers=await h(client, T0),
                           json={"available_from": "2027-01-10T08:00:00Z", "available_until": "2027-01-01T08:00:00Z"})
    assert r.status_code == 422 and r.json()["error_code"] == "dates"
    r = await client.patch(f"{url}/items/{page_id}", headers=await h(client, T0), json={"state": "published"})
    assert r.json()["state"] == "published"
    # a never-published course can be deleted ... a published one only hidden
    other = await new_course(client, w, title="Scratch")
    assert (await client.delete(f"{tb(w)}/courses/{other['id']}", headers=await h(client, T0))).status_code == 204
    r = await client.patch(url, headers=await h(client, T0), json={"state": "published"})
    assert (r.json()["state"], r.json()["ever_published"]) == ("published", True)
    r = await client.patch(url, headers=await h(client, T0), json={"state": "hidden"})
    assert (r.json()["state"], r.json()["ever_published"]) == ("hidden", True)
    r = await client.delete(url, headers=await h(client, T0))
    assert r.status_code == 409 and r.json()["error_code"] == "was_published"
    # a section goes with its items
    r = await client.delete(f"{url}/sections/{s1['id']}", headers=await h(client, T0))
    assert r.status_code == 200 and r.json()["sections"] == []


async def test_pages_accept_only_the_editor_structure(client):
    w = await setup()
    c = await new_course(client, w)
    s1 = await add_section(client, w, c["id"])
    good = doc({"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Capacitors"}]},
               para("See ", {"type": "italic"}),
               para("this site", {"type": "link", "attrs": {"href": "https://example.org", "target": "_blank", "rel": None}}),
               {"type": "bulletList", "content": [{"type": "listItem", "content": [para("one")]}]},
               {"type": "table", "content": [{"type": "tableRow", "content": [
                   {"type": "tableHeader", "attrs": {"colspan": 1, "rowspan": 1, "colwidth": None}, "content": [para("A")]}]}]})
    r = await add_item(client, w, c["id"], s1["id"], "page", "Good", {"doc": good, "language": "ar"})
    assert r.status_code == 201 and r.json()["language"] == "ar"
    page = (await client.get(f"{tb(w)}/courses/{c['id']}/items/{r.json()['id']}/page", headers=await h(client, T0))).json()
    link = page["doc"]["content"][2]["content"][0]["marks"][0]
    assert link == {"type": "link", "attrs": {"href": "https://example.org"}}  # only the address is kept
    bad = [
        doc({"type": "script", "content": [{"type": "text", "text": "x"}]}),
        doc({"type": "paragraph", "attrs": {"style": "color:red"}}),
        doc(para("x", {"type": "link", "attrs": {"href": "javascript:alert(1)"}})),
        doc(para("x", {"type": "link", "attrs": {"href": "http://example.org"}})),
        doc(para("x", {"type": "textStyle", "attrs": {"color": "red"}})),
        doc({"type": "heading", "attrs": {"level": 1}, "content": [{"type": "text", "text": "x"}]}),
        doc({"type": "image", "attrs": {"src": "https://evil.example/x.png"}}),
        doc({"type": "image", "attrs": {"fileId": str(uuid.uuid4()), "alt": "not ours"}}),
        {"type": "doc", "content": [{"type": "paragraph", "html": "<b>x</b>"}]},
        "<p>html</p>",
    ]
    for d in bad:
        r = await add_item(client, w, c["id"], s1["id"], "page", "Bad", {"doc": d})
        assert r.status_code == 422 and r.json()["error_code"] == "page_invalid", d


async def test_order_moves_sections_and_items(client):
    w = await setup()
    c = await new_course(client, w)
    url = f"{tb(w)}/courses/{c['id']}"
    a = await add_section(client, w, c["id"], title="A")
    b = await add_section(client, w, c["id"], title="B")
    i1 = (await add_item(client, w, c["id"], a["id"], "link", "One", {"url": "https://example.org/1"})).json()["id"]
    i2 = (await add_item(client, w, c["id"], a["id"], "link", "Two", {"url": "https://example.org/2"})).json()["id"]
    # B first; "Two" moves into B, "One" stays in A
    body = {"sections": [{"id": b["id"], "items": [i2]}, {"id": a["id"], "items": [i1]}]}
    r = await client.put(f"{url}/order", headers=await h(client, T0), json=body)
    assert r.status_code == 200
    assert [(s["title"], [i["title"] for i in s["items"]]) for s in r.json()["sections"]] == [("B", ["Two"]), ("A", ["One"])]
    # an order that forgets an item (someone else changed the course meanwhile): refused
    r = await client.put(f"{url}/order", headers=await h(client, T0), json={"sections": [{"id": b["id"], "items": []},
                                                                                        {"id": a["id"], "items": [i1]}]})
    assert r.status_code == 409 and r.json()["error_code"] == "order_changed"
    # another course's section is not this course's
    other = await new_course(client, w, title="Other")
    r = await add_item(client, w, other["id"], a["id"], "link", "x", {"url": "https://example.org"})
    assert r.status_code == 404 and r.json()["error_code"] == "section_not_found"


async def test_files_are_checked_stored_and_opened_on_the_content_server(client, content):
    w = await setup()
    c = await new_course(client, w)
    s1 = await add_section(client, w, c["id"])
    # refused: a type that could run, a renamed web page, an image slot with a PDF, an empty file
    for name, data, kind, code in (("page.html", b"<html>", "file", "file_type"), ("drawing.svg", b"<svg/>", "file", "file_type"),
                                   ("notes.pdf", b"<html><script>x</script>", "file", "file_mismatch"),
                                   ("photo.png", PDF, "image", "file_mismatch"), ("doc.pdf", PDF, "image", "file_type"),
                                   ("empty.pdf", b"", "file", "file_empty")):
        r = await upload(client, w, c["id"], name, data, kind)
        assert r.status_code == 422 and r.json()["error_code"] == code, name
    r = await upload(client, w, c["id"], "Lab sheet (v2).pdf", PDF)
    assert r.status_code == 201, r.text
    f = r.json()
    assert (f["name"], f["ext"], f["size"]) == ("Lab sheet (v2).pdf", "pdf", len(PDF)) and f["path"].endswith("/Lab-sheet-v2.pdf")
    r = await add_item(client, w, c["id"], s1["id"], "file", "Lab sheet", {"file_id": f["id"]})
    assert r.status_code == 201 and r.json()["file"]["opens"] == "viewer"
    item = r.json()
    r = await client.post(f"{tb(w)}/courses/{c['id']}/items/{item['id']}/open", headers=await h(client, T0))
    assert r.status_code == 200 and r.json()["opens"] == "viewer"
    opened = await content.get(_path(r.json()["url"]), follow_redirects=True)
    assert opened.status_code == 200 and opened.content == PDF and opened.headers["content-type"] == "application/pdf"
    # an office file is downloaded, never shown
    d = (await upload(client, w, c["id"], "Plan.docx", DOCX)).json()
    it2 = (await add_item(client, w, c["id"], s1["id"], "file", "Plan", {"file_id": d["id"]})).json()
    assert it2["file"]["opens"] == "download"
    r = await client.post(f"{tb(w)}/courses/{c['id']}/items/{it2['id']}/open", headers=await h(client, T0))
    got = await content.get(_path(r.json()["url"]), follow_redirects=True)
    assert got.status_code == 200 and got.headers["content-disposition"] == 'attachment; filename="Plan.docx"'
    # deleting the item deletes its file
    async with AsyncSessionLocal() as s:
        key = (await s.execute(select(TeachingFile.storage_key).where(TeachingFile.id == uuid.UUID(f["id"])))).scalar_one()
    assert get_store().exists(key)
    assert (await client.delete(f"{tb(w)}/courses/{c['id']}/items/{item['id']}", headers=await h(client, T0))).status_code == 204
    assert not get_store().exists(key)
    async with AsyncSessionLocal() as s:
        assert (await s.get(TeachingFile, uuid.UUID(f["id"]))) is None
    # a file item must point at a file of THIS course
    other = await new_course(client, w, title="Other")
    r = await add_item(client, w, other["id"], (await add_section(client, w, other["id"]))["id"], "file", "x", {"file_id": d["id"]})
    assert r.status_code == 422 and r.json()["error_code"] == "file_missing"


def _path(url: str) -> str:
    return "/" + url.split("://", 1)[1].split("/", 1)[1]


async def test_page_images_and_copy(client, content):
    w = await setup()
    c = await new_course(client, w)
    s1 = await add_section(client, w, c["id"])
    img = (await upload(client, w, c["id"], "circuit.png", PNG, kind="image")).json()
    page = doc(para("Look:"), {"type": "image", "attrs": {"fileId": img["id"], "alt": "A circuit", "src": None}})
    r = await add_item(client, w, c["id"], s1["id"], "page", "Circuits", {"doc": page})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    got = (await client.get(f"{tb(w)}/courses/{c['id']}/items/{pid}/page", headers=await h(client, T0))).json()
    assert got["images"] == {img["id"]: img["path"]}
    served = await content.get(_path(got["media_base"] + got["images"][img["id"]]))
    assert served.status_code == 200 and served.content == PNG
    # a copy: a new DRAFT course of the copier, every section, item and file with new ids, nothing shared
    await client.patch(f"{tb(w)}/courses/{c['id']}", headers=await h(client, T0), json={"state": "published"})
    r = await client.post(f"{tb(w)}/courses/{c['id']}/copy", headers=await h(client, ADMIN), json={"title": "Circuits 2027"})
    assert r.status_code == 201, r.text
    cp = r.json()
    assert (cp["title"], cp["state"], cp["ever_published"], cp["author_name"]) == ("Circuits 2027", "draft", False, "Alice Admin")
    [sec] = cp["sections"]
    [it] = sec["items"]
    assert it["id"] != pid and sec["id"] != s1["id"]
    copied = (await client.get(f"{tb(w)}/courses/{cp['id']}/items/{it['id']}/page", headers=await h(client, ADMIN))).json()
    [new_img] = copied["images"]
    assert new_img != img["id"] and copied["doc"]["content"][1]["attrs"]["fileId"] == new_img
    # deleting the copy's page leaves the original's image alone
    await client.delete(f"{tb(w)}/courses/{cp['id']}/items/{it['id']}", headers=await h(client, ADMIN))
    assert (await content.get(_path(got["media_base"] + got["images"][img["id"]]))).status_code == 200


async def test_lessons_from_our_content(client):
    w = await setup()
    c = await new_course(client, w, who=ADMIN)
    s1 = await add_section(client, w, c["id"], who=ADMIN)
    lesson = {"content_course_id": str(w["course"].id), "au_id": "https://example.test/au/1"}
    # no grant yet: the school may not use it
    assert (await client.get(f"{tb(w)}/lessons", headers=await h(client, ADMIN))).json() == []
    r = await add_item(client, w, c["id"], s1["id"], "lesson", "Lesson", lesson, who=ADMIN)
    assert r.status_code == 422 and r.json()["error_code"] == "lesson_not_available"
    await grant(client, w)
    [choice] = (await client.get(f"{tb(w)}/lessons", headers=await h(client, ADMIN))).json()
    au_id = choice["aus"][0]["au_id"]
    lesson["au_id"] = au_id
    r = await add_item(client, w, c["id"], s1["id"], "lesson", "Lesson", lesson, who=ADMIN)
    assert r.status_code == 201 and r.json()["lesson"]["available"] is True
    item = r.json()
    r = await client.post(f"{tb(w)}/courses/{c['id']}/items/{item['id']}/open", headers=await h(client, ADMIN))
    assert r.status_code == 200 and r.json()["opens"] == "lesson" and "/launch?t=" in r.json()["url"]
    # a teacher needs a teacher licence for it (5d), like in Our content
    tc = await new_course(client, w)
    ts = await add_section(client, w, tc["id"])
    assert (await client.get(f"{tb(w)}/lessons", headers=await h(client, T0))).json() == []
    r = await add_item(client, w, tc["id"], ts["id"], "lesson", "Lesson", lesson)
    assert r.status_code == 422
    assert (await give(client, w, w["t"][0], role="teacher")).status_code == 200
    r = await add_item(client, w, tc["id"], ts["id"], "lesson", "Lesson", lesson)
    assert r.status_code == 201


async def test_another_school_never_reaches_a_course(client):
    w = await setup()
    c = await new_course(client, w)
    s1 = await add_section(client, w, c["id"])
    other = f"/api/schools/{w['b'].id}/teaching/courses/{c['id']}"
    hb = await h(client, "admin.b@example.test")
    assert (await client.get(other, headers=hb)).status_code == 404
    assert (await client.patch(other, headers=hb, json={"title": "x"})).status_code == 404
    assert (await client.post(f"{other}/sections", headers=hb, json={"title": "x"})).status_code == 404
    assert (await client.post(f"{other}/items", headers=hb, json={"section_id": s1["id"], "kind": "link", "title": "x",
                                                                   "payload": {"url": "https://example.org"}})).status_code == 404
    assert (await client.post(f"{other}/copy", headers=hb, json={"title": "x"})).status_code == 404
    # and through School A's door, School B's admin is nobody
    assert (await client.get(f"{tb(w)}/courses/{c['id']}", headers=hb)).status_code == 404
