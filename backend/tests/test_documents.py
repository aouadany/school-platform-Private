"""Group 8a: the document editor's new elements (maths, video, attachment cards, boxes, HTML blocks) as the server
checks, stores and serves them; the school's switch for HTML blocks. Invented people, courses and files only."""
import pytest
from sqlalchemy import update

from app import teaching_page as pages
from app.content_store import get_store
from app.db import AsyncSessionLocal
from app.models import School
from content_server import main as cs

from .test_content_preview import _fresh_redis, content  # noqa: F401  (fixtures: the content server and its Redis)
from .test_licences import ADMIN, h
from .test_my_courses import setup
from .test_teaching import DOCX, PDF, PNG, T0, _path, add_item, add_section, doc, new_course, para, tb, upload

GEOGEBRA = '<iframe src="https://www.geogebra.org/material/iframe/id/abc" width="600" height="400"></iframe>'


def math(latex, block=False) -> dict:
    return {"type": "mathBlock" if block else "math", "attrs": {"latex": latex}}


# --- The check itself (no database) -------------------------------------------------------------------------------------

def test_maths_only_allowed_commands():
    ok = doc({"type": "paragraph", "content": [{"type": "text", "text": "Newton: "}, math(r"F = m \times a")]},
             math(r"\frac{1}{2} m v^{2} \le \sqrt{x_1} + \vec{v} \pm \pi \Omega", block=True),
             math(r"\begin{pmatrix} 1 & 0 \\ 0 & 1 \end{pmatrix}", block=True),
             math(r"\mathrm{H_2O} \rightarrow \text{water}"))
    cleaned, _ = pages.check(ok)
    assert cleaned["content"][0]["content"][1] == math(r"F = m \times a")
    for bad in (r"\href{https://evil.example}{x}", r"\url{x}", r"\includegraphics{x}", r"\def\x{1}", r"\style{color:red}{x}",
                r"\class{x}{y}", r"\begin{evil} x \end{evil}", "$x$", r"\newcommand{\x}{1}", "", "x" * 2001, 7):
        with pytest.raises(pages.PageError):
            pages.check(doc({"type": "paragraph", "content": [math(bad)]}))


def test_video_box_and_html_block_rules():
    video = {"type": "video", "attrs": {"provider": "youtube", "videoId": "dQw4w9WgXcQ", "title": "Forces in action"}}
    box = {"type": "callout", "attrs": {"tone": "tip"}, "content": [para("Remember the units.")]}
    block = {"type": "htmlBlock", "attrs": {"html": GEOGEBRA, "title": "Graph", "height": 420, "embedId": "chosen-by-client"}}
    cleaned, _ = pages.check(doc(video, box, block))
    assert cleaned["content"][0] == video and cleaned["content"][1] == box
    # the embed id comes from the HTML, never from the client
    assert cleaned["content"][2]["attrs"]["embedId"] == pages.embed_id(GEOGEBRA) != "chosen-by-client"
    assert pages.embeds(cleaned) == {pages.embed_id(GEOGEBRA): GEOGEBRA}
    assert pages.embed_id("<b>x</b>") == "e31e3a8eedaa655937bfed7e66be6af1"  # the editor computes the same (doc-ui.test.tsx)
    for bad in ({"type": "video", "attrs": {"provider": "dailymotion", "videoId": "x7tgad0", "title": "x"}},
                {"type": "video", "attrs": {"provider": "youtube", "videoId": "short", "title": "x"}},
                {"type": "video", "attrs": {"provider": "vimeo", "videoId": "76979871", "title": "  "}},
                {"type": "video", "attrs": {"provider": "youtube", "videoId": "dQw4w9WgXcQ", "title": "x", "src": "https://evil.example"}},
                {"type": "callout", "attrs": {"tone": "danger"}, "content": [para("x")]},
                {"type": "htmlBlock", "attrs": {"html": "x" * 50_001, "title": "Too long"}},
                {"type": "htmlBlock", "attrs": {"html": GEOGEBRA}},
                {"type": "htmlBlock", "attrs": {"html": GEOGEBRA, "title": "x", "height": 5000}},
                {"type": "attachment", "attrs": {}}):
        with pytest.raises(pages.PageError):
            pages.check(doc(bad))
    # a student's document (8b): no HTML block, no video
    with pytest.raises(pages.PageError):
        pages.check(doc(block), allow_html=False)
    with pytest.raises(pages.PageError):
        pages.check(doc(video), allow_video=False)
    assert pages.check(doc(box, math("x^2")), allow_html=False, allow_video=False)


# --- Through the API ------------------------------------------------------------------------------------------------------

async def test_attachments_are_this_course_files(client, content):
    w = await setup()
    c = await new_course(client, w)
    s1 = await add_section(client, w, c["id"])
    pdf = (await upload(client, w, c["id"], "Lab sheet.pdf", PDF)).json()
    plan = (await upload(client, w, c["id"], "Plan.docx", DOCX)).json()
    img = (await upload(client, w, c["id"], "circuit.png", PNG, kind="image")).json()
    page = doc(para("Read this first:"), {"type": "attachment", "attrs": {"fileId": pdf["id"]}},
               {"type": "attachment", "attrs": {"fileId": plan["id"]}})
    r = await add_item(client, w, c["id"], s1["id"], "page", "Week 1 notes", {"doc": page})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    got = (await client.get(f"{tb(w)}/courses/{c['id']}/items/{pid}/page", headers=await h(client, T0))).json()
    assert got["files"][pdf["id"]] == {"path": pdf["path"], "name": "Lab sheet.pdf", "ext": "pdf", "size": len(PDF), "opens": "viewer"}
    assert got["files"][plan["id"]]["opens"] == "download"
    served = await content.get(_path(got["media_base"] + got["files"][plan["id"]]["path"]))
    assert served.status_code == 200 and served.headers["content-disposition"].startswith("attachment")
    # an image is not an attachment, and a file of another course is refused
    other = await new_course(client, w, title="Other")
    theirs = (await upload(client, w, other["id"], "Theirs.pdf", PDF)).json()
    for fid in (img["id"], theirs["id"]):
        r = await add_item(client, w, c["id"], s1["id"], "page", "Bad", {"doc": doc({"type": "attachment", "attrs": {"fileId": fid}})})
        assert r.status_code == 422 and r.json()["error_code"] == "page_invalid"
    # a file still attached to a page is kept when another item using it goes; the copy gets its own file
    r = await client.post(f"{tb(w)}/courses/{c['id']}/copy", headers=await h(client, ADMIN), json={"title": "Copy"})
    cp = r.json()
    cp_item = cp["sections"][0]["items"][0]
    copied = (await client.get(f"{tb(w)}/courses/{cp['id']}/items/{cp_item['id']}/page", headers=await h(client, ADMIN))).json()
    assert set(copied["files"]) and not set(copied["files"]) & {pdf["id"], plan["id"]}


async def test_html_blocks_are_served_apart_and_can_be_turned_off(client, content):
    w = await setup()
    c = await new_course(client, w)
    s1 = await add_section(client, w, c["id"])
    block = {"type": "htmlBlock", "attrs": {"html": GEOGEBRA, "title": "Graph", "height": 420}}
    r = await add_item(client, w, c["id"], s1["id"], "page", "Graphs", {"doc": doc(para("Move the point:"), block)})
    assert r.status_code == 201, r.text
    got = (await client.get(f"{tb(w)}/courses/{c['id']}/items/{r.json()['id']}/page", headers=await h(client, T0))).json()
    assert got["html_blocks"] is True
    eid = got["doc"]["content"][1]["attrs"]["embedId"]
    served = await content.get(_path(got["media_base"] + f"embeds/{eid}.html"))
    assert served.status_code == 200 and served.headers["content-type"].startswith("text/html")
    assert GEOGEBRA.encode() in served.content
    policy = served.headers["content-security-policy"]
    assert "frame-src https:" in policy and "frame-ancestors" in policy and "'self'" not in policy
    # in a teacher's course, no other web page is ever served (a stored .html that is not an HTML block)
    store = get_store()
    key = f"schools/{w['a'].id}/tcourses/{c['id']}/files/notes/page.html"
    store.put(key, b"<script>x</script>")
    assert (await content.get(_path(got["media_base"] + "notes/page.html"))).status_code == 404
    assert cs.is_embed(f"schools/{w['a'].id}/tcourses/x", f"embeds/{eid}.html") and not cs.is_embed("content/x", f"embeds/{eid}.html")
    # the school admin turns HTML blocks off: new blocks are refused, pages say so
    r = await client.patch(f"/api/schools/{w['a'].id}/settings", headers=await h(client, ADMIN), json={"html_blocks_enabled": False})
    assert r.status_code == 200 and r.json()["html_blocks_enabled"] is False
    r = await add_item(client, w, c["id"], s1["id"], "page", "More", {"doc": doc(block)})
    assert r.status_code == 422 and r.json()["error_code"] == "html_blocks_off"
    got = (await client.get(f"{tb(w)}/courses/{c['id']}/items/{got['id']}/page", headers=await h(client, T0))).json()
    assert got["html_blocks"] is False
    # a teacher cannot change the switch
    r = await client.patch(f"/api/schools/{w['a'].id}/settings", headers=await h(client, T0), json={"html_blocks_enabled": True})
    assert r.status_code == 403
    async with AsyncSessionLocal() as s:
        await s.execute(update(School).where(School.id == w["a"].id).values(html_blocks_enabled=True))
        await s.commit()
