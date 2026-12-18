"""A page written in the course builder (group 7a, decision 3): structured JSON in the editor's own format (a ProseMirror
document, as saved by TipTap), NEVER HTML. The app shows it with its own code (CLAUDE.md rule 9). This module is the
server's gate: anything not on the lists below is refused, so no script, no style, no HTML and no outside image can be
stored, whatever a client sends.

Allowed: paragraphs, headings (levels 2-4; the page title is the level 1), bullet and numbered lists, quotes, line breaks,
horizontal lines, tables (header cells and cells, spans up to 10), images of THIS course (by file id, with a text
alternative), and the text marks bold, italic, underline, strike-through and links (https, or mailto)."""

from __future__ import annotations

import json
import re
import uuid

MAX_BYTES = 200_000
MAX_DEPTH = 12
MAX_NODES = 5_000
MAX_TEXT = 20_000

_BLOCKS_WITH_CONTENT = {"doc", "paragraph", "heading", "bulletList", "orderedList", "listItem", "blockquote",
                        "table", "tableRow", "tableHeader", "tableCell"}
_LEAVES = {"text", "hardBreak", "horizontalRule", "image"}
_ATTRS = {
    "heading": {"level"},
    "orderedList": {"start", "type"},
    "image": {"fileId", "alt"},
    "tableHeader": {"colspan", "rowspan", "colwidth"},
    "tableCell": {"colspan", "rowspan", "colwidth"},
    "paragraph": {"textAlign"},
}
_MARKS = {"bold", "italic", "underline", "strike", "link"}
_LINK = re.compile(r"^(https://[^\s<>\"']{1,2000}|mailto:[^\s<>\"']{3,300})$", re.IGNORECASE)


class PageError(ValueError):
    pass


def empty() -> dict:
    return {"type": "doc", "content": [{"type": "paragraph"}]}


def check(doc: object) -> tuple[dict, set[uuid.UUID]]:
    """The cleaned document and the ids of the images it shows. Raises PageError with a short reason."""
    if not isinstance(doc, dict) or doc.get("type") != "doc":
        raise PageError("not a page")
    if len(json.dumps(doc, separators=(",", ":"))) > MAX_BYTES:
        raise PageError("page too long")
    images: set[uuid.UUID] = set()
    count = [0]
    cleaned = _node(doc, 0, images, count)
    return cleaned, images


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
        out[key] = value
    if kind == "image" and "fileId" not in out:
        raise PageError("bad image")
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
    """A copy of the page with image file ids replaced (used when a course is copied)."""
    def walk(n: dict) -> dict:
        out = dict(n)
        if n.get("type") == "image" and isinstance(n.get("attrs"), dict):
            attrs = dict(n["attrs"])
            attrs["fileId"] = mapping.get(str(attrs.get("fileId")), attrs.get("fileId"))
            out["attrs"] = attrs
        if isinstance(n.get("content"), list):
            out["content"] = [walk(c) for c in n["content"]]
        return out
    return walk(doc)
