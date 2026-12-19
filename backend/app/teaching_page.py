"""A page written in the course builder (group 7a, decision 3): structured JSON in the editor's own format (a ProseMirror
document, as saved by TipTap), NEVER HTML. The app shows it with its own code (CLAUDE.md rule 9). This module is the
server's gate: anything not on the lists below is refused, so no script, no style, no HTML and no outside image can be
stored, whatever a client sends.

Allowed: paragraphs, headings (levels 2-4; the page title is the level 1), bullet and numbered lists, quotes, line breaks,
horizontal lines, tables (header cells and cells, spans up to 10), images of THIS course (by file id, with a text
alternative), and the text marks bold, italic, underline, strike-through and links (https, or mailto).

Group 8a, the document editor (docs/GROUP-8-PLAN.md decision 2) adds:
- ``math`` (in a line) and ``mathBlock`` (on its own line): LaTeX text whose commands come from an allowed list (no
  links, no styles, no macros); the screen turns it into MathML element by element (never innerHTML);
- ``video``: a YouTube or Vimeo video by its id and a title; the screen builds the privacy-mode address itself;
- ``attachment``: a file of THIS course (by file id), shown as a card that opens in the viewer or downloads;
- ``callout``: a box (note / tip / warning) holding other blocks;
- ``htmlBlock`` (teachers only): HTML pasted by the teacher, NEVER shown in the app: it is saved as its own file on the
  content server and shown in a sandboxed frame from there (CLAUDE.md rule 9). ``embedId`` is set here, from the HTML.
A student's document (8b) is checked with ``allow_html=False, allow_video=False``."""

from __future__ import annotations

import hashlib
import json
import re
import uuid

MAX_BYTES = 1_000_000  # 8a: was 200 KB; HTML blocks and maths make documents longer (about 300 pages of plain text)
MAX_DEPTH = 12
MAX_NODES = 5_000
MAX_TEXT = 20_000

_BLOCKS_WITH_CONTENT = {"doc", "paragraph", "heading", "bulletList", "orderedList", "listItem", "blockquote",
                        "table", "tableRow", "tableHeader", "tableCell"}
_BLOCKS_WITH_CONTENT |= {"callout"}
_LEAVES = {"text", "hardBreak", "horizontalRule", "image", "math", "mathBlock", "video", "attachment", "htmlBlock"}
_ATTRS = {
    "heading": {"level"},
    "orderedList": {"start", "type"},
    "image": {"fileId", "alt"},
    "tableHeader": {"colspan", "rowspan", "colwidth"},
    "tableCell": {"colspan", "rowspan", "colwidth"},
    "paragraph": {"textAlign"},
    "math": {"latex"},
    "mathBlock": {"latex"},
    "video": {"provider", "videoId", "title"},
    "attachment": {"fileId"},
    "callout": {"tone"},
    "htmlBlock": {"html", "title", "height", "embedId"},
}
_REQUIRED = {"math": {"latex"}, "mathBlock": {"latex"}, "video": {"provider", "videoId", "title"},
             "attachment": {"fileId"}, "callout": {"tone"}, "htmlBlock": {"html", "title"}}

MAX_LATEX = 2_000
MAX_HTML = 50_000
_VIDEO_ID = {"youtube": re.compile(r"^[A-Za-z0-9_-]{11}$"), "vimeo": re.compile(r"^[0-9]{1,12}$")}
# LaTeX commands a page may use: letters, operators, layout of formulas. Nothing that makes a link, loads anything,
# defines a command or sets a style or a class (\href, \url, \includegraphics, \def, \newcommand, \style, \class...).
LATEX_COMMANDS = frozenset("""
frac dfrac tfrac cfrac sqrt root binom dbinom tbinom over choose
left right middle big Big bigg Bigg bigl bigr Bigl Bigr
sum prod coprod int iint iiint oint lim limsup liminf max min sup inf det gcd deg dim exp ln log lg sin cos tan cot sec csc
arcsin arccos arctan sinh cosh tanh coth arg ker hom Pr mod bmod pmod
alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi omicron pi varpi rho varrho sigma
varsigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega
pm mp times div cdot ast star circ bullet cap cup setminus wedge vee oplus ominus otimes oslash odot dagger
le leq ge geq neq ne approx equiv sim simeq cong propto ll gg prec succ subset supset subseteq supseteq in notin ni
perp parallel mid nmid models vdash
to gets rightarrow leftarrow Rightarrow Leftarrow leftrightarrow Leftrightarrow longrightarrow longleftarrow
Longrightarrow Longleftarrow longleftrightarrow iff implies uparrow downarrow mapsto rightleftharpoons
leftrightharpoons xrightarrow xleftarrow nearrow searrow
infty partial nabla forall exists nexists emptyset varnothing neg lnot angle measuredangle triangle square degree
prime hbar ell Re Im aleph wp therefore because ldots cdots vdots ddots dots dotsc dotsb
vec overrightarrow overleftarrow overline underline hat widehat tilde widetilde bar dot ddot overbrace underbrace
overset underset stackrel boxed cancel bcancel xcancel
text mathrm mathbf mathit mathsf mathtt mathbb mathcal mathfrak textbf textit operatorname
quad qquad enspace thinspace negthinspace
begin end matrix pmatrix bmatrix vmatrix Vmatrix cases array aligned
lbrace rbrace langle rangle lfloor rfloor lceil rceil vert Vert lvert rvert lVert rVert backslash
displaystyle textstyle scriptstyle
ohm micro celsius percent
""".split())
_LATEX_CMD = re.compile(r"\\([A-Za-z]+|.)")
_LATEX_ENVIRONMENTS = {"matrix", "pmatrix", "bmatrix", "vmatrix", "Vmatrix", "cases", "array", "aligned"}
_MARKS = {"bold", "italic", "underline", "strike", "link"}
_LINK = re.compile(r"^(https://[^\s<>\"']{1,2000}|mailto:[^\s<>\"']{3,300})$", re.IGNORECASE)


class PageError(ValueError):
    pass


def empty() -> dict:
    return {"type": "doc", "content": [{"type": "paragraph"}]}


def check(doc: object, *, allow_html: bool = True, allow_video: bool = True) -> tuple[dict, set[uuid.UUID]]:
    """The cleaned document and the ids of the images it shows (attachments: ``attachments()``). Raises PageError with a
    short reason. A student's document is checked with ``allow_html=False, allow_video=False``."""
    if not isinstance(doc, dict) or doc.get("type") != "doc":
        raise PageError("not a page")
    if len(json.dumps(doc, separators=(",", ":"))) > MAX_BYTES:
        raise PageError("page too long")
    images: set[uuid.UUID] = set()
    count = [0]
    cleaned = _node(doc, 0, images, count)
    kinds = _kinds(cleaned)
    if not allow_html and "htmlBlock" in kinds:
        raise PageError("element not allowed: htmlBlock")
    if not allow_video and "video" in kinds:
        raise PageError("element not allowed: video")
    images = {uuid.UUID(x) for x in _ids(cleaned, "image")}
    return cleaned, images


def check_latex(value: object) -> str:
    """A formula, if every command in it is on the allowed list."""
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_LATEX:
        raise PageError("a formula holds 1 to 2000 characters")
    if "\x00" in value or "$" in value or "#" in value:
        raise PageError("this formula uses a sign that is not allowed")
    for m in _LATEX_CMD.finditer(value):
        cmd = m.group(1)
        if cmd.isalpha() and cmd not in LATEX_COMMANDS:
            raise PageError(f"this formula command is not allowed: \\{cmd[:30]}")
    for env in re.findall(r"\\(?:begin|end)\{([^}]*)\}", value):
        if env not in _LATEX_ENVIRONMENTS:
            raise PageError("this formula layout is not allowed")
    return value.strip()


def embed_id(html: str) -> str:
    return hashlib.sha256(html.encode("utf-8")).hexdigest()[:32]


def _walk(n: dict):
    yield n
    for c in n.get("content") or []:
        if isinstance(c, dict):
            yield from _walk(c)


def _kinds(doc: dict) -> set[str]:
    return {n.get("type") for n in _walk(doc)}


def _ids(doc: dict, kind: str) -> set[str]:
    return {str(n["attrs"]["fileId"]) for n in _walk(doc)
            if n.get("type") == kind and isinstance(n.get("attrs"), dict) and n["attrs"].get("fileId")}


def attachments(doc: dict) -> set[uuid.UUID]:
    """The ids of the course files a document shows as attachment cards."""
    return {uuid.UUID(x) for x in _ids(doc, "attachment")}


def files_used(doc: dict) -> set[str]:
    """Every course file a document uses (images and attachments), as text ids."""
    return _ids(doc, "image") | _ids(doc, "attachment")


def embeds(doc: dict) -> dict[str, str]:
    """embedId -> HTML of every HTML block of a document."""
    return {n["attrs"]["embedId"]: n["attrs"]["html"] for n in _walk(doc)
            if n.get("type") == "htmlBlock" and isinstance(n.get("attrs"), dict) and n["attrs"].get("embedId")
            and isinstance(n["attrs"].get("html"), str)}


EMBED_PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer"><style>html,body{margin:0;padding:0}body{font-family:system-ui,sans-serif}</style>
</head><body>
%s
</body></html>
"""


def embed_page(html: str) -> bytes:
    """The file the content server serves for an HTML block (its own page, in a sandboxed frame)."""
    return (EMBED_PAGE % html).encode("utf-8")


def _node(n: object, depth: int, images: set[uuid.UUID], count: list[int]) -> dict:
    if not isinstance(n, dict) or not isinstance(n.get("type"), str):
        raise PageError("bad element")
    count[0] += 1
    if count[0] > MAX_NODES or depth > MAX_DEPTH:
        raise PageError("page too complex")
    kind = n["type"]
    if kind not in _BLOCKS_WITH_CONTENT and kind not in _LEAVES:
        raise PageError(f"element not allowed: {kind[:40]}")
    if set(n) - {"type", "attrs", "content", "text", "marks"}:
        raise PageError("bad element")
    out: dict = {"type": kind}
    attrs = _attrs(kind, n.get("attrs"), images)
    if attrs:
        out["attrs"] = attrs
    if kind == "text":
        text = n.get("text")
        if not isinstance(text, str) or not text or len(text) > MAX_TEXT:
            raise PageError("bad text")
        out["text"] = text
        marks = _marks(n.get("marks"))
        if marks:
            out["marks"] = marks
        return out
    if "text" in n or "marks" in n:
        raise PageError("bad element")
    content = n.get("content")
    if content is not None:
        if kind in _LEAVES or not isinstance(content, list):
            raise PageError("bad element")
        out["content"] = [_node(c, depth + 1, images, count) for c in content]
    return out


def _attrs(kind: str, raw: object, images: set[uuid.UUID]) -> dict:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise PageError("bad element")
    allowed = _ATTRS.get(kind, set())
    out: dict = {}
    for key, value in raw.items():
        if value is None:
            continue
        if key not in allowed:
            raise PageError(f"setting not allowed: {kind[:40]}.{str(key)[:40]}")
        if kind == "heading" and key == "level":
            if value not in (2, 3, 4):
                raise PageError("bad heading level")
        elif key == "start":
            if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 10_000:
                raise PageError("bad list")
        elif key == "type":
            if value not in ("1", "a", "A", "i", "I"):
                raise PageError("bad list")
        elif key in ("colspan", "rowspan"):
            if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 10:
                raise PageError("bad table")
        elif key == "colwidth":
            if not (isinstance(value, list) and len(value) <= 10
                    and all(isinstance(w, int) and not isinstance(w, bool) and 10 <= w <= 2000 for w in value)):
                raise PageError("bad table")
        elif key == "textAlign":
            if value not in ("start", "center", "end", "left", "right"):
                raise PageError("bad alignment")
        elif key == "fileId":
            try:
                images.add(uuid.UUID(str(value)))
            except ValueError:
                raise PageError("bad image") from None
            value = str(uuid.UUID(str(value)))
        elif key == "alt":
            if not isinstance(value, str) or len(value) > 300:
                raise PageError("bad image text")
        elif key == "latex":
            value = check_latex(value)
        elif key == "provider":
            if value not in _VIDEO_ID:
                raise PageError("videos come from YouTube or Vimeo")
        elif key == "videoId":
            if not isinstance(value, str):
                raise PageError("bad video")
        elif key == "title":
            if not isinstance(value, str) or not value.strip() or len(value) > 200:
                raise PageError("a video or HTML block needs a title")
            value = value.strip()
        elif key == "tone":
            if value not in ("note", "tip", "warning"):
                raise PageError("bad box")
        elif key == "html":
            if not isinstance(value, str) or not value.strip() or len(value) > MAX_HTML:
                raise PageError("an HTML block holds 1 to 50 000 characters")
        elif key == "height":
            if not isinstance(value, int) or isinstance(value, bool) or not 100 <= value <= 1200:
                raise PageError("an HTML block is 100 to 1200 pixels high")
        elif key == "embedId":
            continue  # set below from the HTML itself, never taken from the client
        out[key] = value
    if kind == "image" and "fileId" not in out:
        raise PageError("bad image")
    if kind == "attachment":
        if "fileId" not in out:
            raise PageError("bad attachment")
    missing = _REQUIRED.get(kind, set()) - set(out)
    if missing:
        raise PageError(f"bad element: {kind}")
    if kind == "video" and not _VIDEO_ID[out["provider"]].match(out["videoId"]):
        raise PageError("bad video")
    if kind == "htmlBlock":
        out["embedId"] = embed_id(out["html"])
    return out


def _marks(raw: object) -> list[dict]:
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > 6:
        raise PageError("bad text")
    out = []
    for m in raw:
        if not isinstance(m, dict) or m.get("type") not in _MARKS or set(m) - {"type", "attrs"}:
            raise PageError("text style not allowed")
        if m["type"] != "link":
            if m.get("attrs"):
                raise PageError("text style not allowed")
            out.append({"type": m["type"]})
            continue
        href = (m.get("attrs") or {}).get("href")
        if not isinstance(href, str) or not _LINK.match(href):
            raise PageError("links must start with https:// or mailto:")
        out.append({"type": "link", "attrs": {"href": href}})
    return out


def rewrite_images(doc: dict, mapping: dict[str, str]) -> dict:
    """A copy of the page with image and attachment file ids replaced (used when a course is copied)."""
    def walk(n: dict) -> dict:
        out = dict(n)
        if n.get("type") in ("image", "attachment") and isinstance(n.get("attrs"), dict):
            attrs = dict(n["attrs"])
            attrs["fileId"] = mapping.get(str(attrs.get("fileId")), attrs.get("fileId"))
            out["attrs"] = attrs
        if isinstance(n.get("content"), list):
            out["content"] = [walk(c) for c in n["content"]]
        return out
    return walk(doc)
