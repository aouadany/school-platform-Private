"""Checking an uploaded course package (group 5a). A package is a zip with ``cmi5.xml`` at its root (alone, or inside a dual
cmi5 + SCORM package). Nothing here ever RUNS anything from the package: files are only read as bytes, counted and,
for scripts, searched for text patterns.

``check_package`` works in two passes. Pass 1 looks only at the zip's list of entries (names, sizes, types) and stops at the
first set of errors. Pass 2 reads every file with a byte cap (the declared size is never trusted), hands it to ``put_file``
(the staging store) and scans scripts; it reads ``cmi5.xml`` and, if present, ``imsmanifest.xml``.

The result has ``errors`` (the package is refused), ``warnings`` (shown in words, they do not block) and ``facts``. Each issue
is ``{"code": ..., "count": n, "names": [...up to 10...], ...}``; the screen turns the code into words."""

from __future__ import annotations

import hashlib
import os
import posixpath
import re
import tempfile
import unicodedata
import zipfile
import zlib
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import unquote

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

# --- limits (decision 10), module level so a test can lower them --------------------------------------------------------
MAX_ZIP_BYTES = 300 * 1024 * 1024
MAX_FILES = 5_000
MAX_UNZIPPED = 1_500 * 1024 * 1024
MAX_FILE = 100 * 1024 * 1024
MAX_RATIO = 100  # an entry over 1 MB that expands more than this is a bomb
BIG_FILE_WARNING = 20 * 1024 * 1024
MANY_FILES_WARNING = 2_000
SCAN_MAX = 5 * 1024 * 1024  # scripts bigger than this are not searched
XML_MAX = 2 * 1024 * 1024

# --- file types (decision 11): what we serve, and as what ---------------------------------------------------------------
CONTENT_TYPES = {
    "html": "text/html", "htm": "text/html", "css": "text/css", "js": "text/javascript", "mjs": "text/javascript",
    "json": "application/json", "xml": "application/xml", "xsd": "application/xml", "dtd": "text/plain",
    "txt": "text/plain", "csv": "text/csv", "vtt": "text/vtt", "map": "application/json",
    "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp",
    "avif": "image/avif", "svg": "image/svg+xml", "ico": "image/x-icon",
    "woff": "font/woff", "woff2": "font/woff2", "ttf": "font/ttf", "otf": "font/otf", "eot": "application/vnd.ms-fontobject",
    "mp3": "audio/mpeg", "m4a": "audio/mp4", "ogg": "audio/ogg", "wav": "audio/wav", "aac": "audio/aac",
    "mp4": "video/mp4", "webm": "video/webm", "ogv": "video/ogg", "pdf": "application/pdf",
}
ALLOWED_EXTENSIONS = frozenset(CONTENT_TYPES)
# Never accepted, and named as such: programs, server scripts and archives.
FORBIDDEN_EXTENSIONS = frozenset(
    "php php3 php4 php5 phtml py pyc rb pl sh bash bat cmd exe dll so dylib jar war class jsp jspx asp aspx cgi com msi scr "
    "vbs ps1 zip rar 7z tar gz tgz bz2 xz apk dmg iso swf htaccess".split())
JUNK_NAMES = frozenset((".ds_store", "thumbs.db", "desktop.ini"))
EXTERNAL_OK_HOSTS = frozenset((
    "www.w3.org", "w3.org", "purl.org", "adlnet.gov", "www.adlnet.gov", "w3id.org", "www.imsglobal.org", "imsglobal.org",
    "ns.adobe.com", "schemas.microsoft.com", "xmlpull.org", "www.ieee.org", "localhost", "127.0.0.1"))
MOVE_ON = ("NotApplicable", "Passed", "Completed", "CompletedAndPassed", "CompletedOrPassed")
LAUNCH_METHODS = ("AnyWindow", "OwnWindow")
MAX_LAUNCH_PARAMETERS = 4000
MAX_ENTITLEMENT_KEY = 1000

_IRI = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*:\S+$")
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*:")
_DRIVE = re.compile(r"^[A-Za-z]:")
_HOST = re.compile(r"https?://([A-Za-z0-9._-]+)", re.I)
_QUERY = re.compile(r"^[A-Za-z0-9._~%!$&'()*+,;=:@/?-]{1,900}$")
_EVAL = re.compile(r"\beval\s*\(|\bnew\s+Function\s*\(")


@dataclass
class Result:
    errors: list[dict] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)
    facts: dict = field(default_factory=dict)

    def error(self, code: str, name: str | None = None, **extra) -> None:
        _add(self.errors, code, name, extra)

    def warn(self, code: str, name: str | None = None, **extra) -> None:
        _add(self.warnings, code, name, extra)


def _add(issues: list[dict], code: str, name: str | None, extra: dict) -> None:
    for i in issues:
        if i["code"] == code and all(i.get(k) == v for k, v in extra.items() if k not in ("count", "names")):
            i["count"] += 1
            if name and len(i["names"]) < 10:
                i["names"].append(name)
            return
    issues.append({"code": code, "count": 1, "names": [name] if name else [], **extra})


# --- names ------------------------------------------------------------------------------------------------------------

def clean_name(name: str) -> str | None:
    """The entry's path as a safe relative path ('a/b.html'), or None when it must be refused. A leading './' and doubled
    slashes are tidied; '..', a backslash, a drive letter, an absolute path, a NUL or a control character are refused."""
    if not name or "\\" in name or any(ord(c) < 32 for c in name) or name.startswith("/") or _DRIVE.match(name):
        return None
    parts = [p for p in name.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts) or len(name) > 500 or any(len(p) > 200 for p in parts):
        return None
    return "/".join(parts)


def extension(path: str) -> str:
    base = posixpath.basename(path)
    return base.rsplit(".", 1)[-1].lower() if "." in base else ""


def _is_junk(path: str) -> bool:
    parts = path.split("/")
    return parts[0] == "__MACOSX" or parts[-1].lower() in JUNK_NAMES


# --- cmi5.xml ---------------------------------------------------------------------------------------------------------

def _local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _children(el, name: str):
    return [c for c in el if _local(c.tag) == name]


def _descendants(el, name: str):
    return [c for c in el.iter() if _local(c.tag) == name]


def parse_cmi5(data: bytes, files: set[str], res: Result) -> None:
    if len(data) > XML_MAX:
        return res.error("xml_too_big", "cmi5.xml")
    try:
        root = SafeET.fromstring(data, forbid_dtd=True)
    except DefusedXmlException:
        return res.error("xml_forbidden", "cmi5.xml")
    except Exception:
        return res.error("xml_invalid", "cmi5.xml")
    if _local(root.tag) != "courseStructure":
        return res.error("not_course_structure", "cmi5.xml")
    course = (_children(root, "course") or [None])[0]
    cid = (course.get("id") or "").strip() if course is not None else ""
    if not cid or len(cid) > 1000 or not _IRI.match(cid):
        res.error("bad_course_id", "cmi5.xml")
    titles = []
    if course is not None:
        for t in _children(course, "title"):
            for ls in _children(t, "langstring"):
                text = " ".join((ls.text or "").split())
                if text:
                    titles.append(((ls.get("lang") or "").strip(), text))
    if not titles:
        res.error("no_title", "cmi5.xml")
    aus = _descendants(root, "au")
    if not aus:
        res.error("no_au", "cmi5.xml")
    blocks = _check_blocks_and_objectives(root, res)
    seen: set[str] = set()
    au_ids: list[str] = []
    au_rows: list[dict] = []
    for au in aus:
        aid = (au.get("id") or "").strip()
        if not aid or len(aid) > 1000 or not _IRI.match(aid):
            res.error("bad_au_id", aid[:80] or None)
            continue
        if aid in seen:
            res.error("duplicate_au_id", aid[:80])
        seen.add(aid)
        au_ids.append(aid)
        move_on = (au.get("moveOn") or "NotApplicable").strip()
        method = (au.get("launchMethod") or "AnyWindow").strip()
        if move_on not in MOVE_ON:
            res.error("bad_move_on", aid[:80])
        if method not in LAUNCH_METHODS:
            res.error("bad_launch_method", aid[:80])
        mastery = None
        raw = au.get("masteryScore")
        if raw not in (None, ""):
            try:
                mastery = float(raw)
                if not 0 <= mastery <= 1 or mastery != mastery:
                    raise ValueError
            except ValueError:
                res.error("bad_mastery_score", aid[:80])
                mastery = None
        url_el = (_children(au, "url") or [None])[0]
        url = (url_el.text or "").strip() if url_el is not None else ""
        path = _launch_path(url, files, aid, res)
        au_title = next((" ".join((ls.text or "").split()) for t in _children(au, "title") for ls in _children(t, "langstring")
                         if (ls.text or "").strip()), "")
        extras = {}
        for tag, key, limit, code in (("launchParameters", "launch_parameters", MAX_LAUNCH_PARAMETERS, "bad_launch_parameters"),
                                      ("entitlementKey", "entitlement_key", MAX_ENTITLEMENT_KEY, "bad_entitlement_key")):
            el = (_children(au, tag) or [None])[0]
            text = (el.text or "").strip() if el is not None else ""
            if len(text) > limit:
                res.error(code, aid[:80])
                text = ""
            extras[key] = text or None  # stored only; nothing reads them before the launch group
        au_rows.append({"au_id": aid, "title": (au_title or aid)[:300], "launch_path": path, "launch_method": method,
                        "move_on": move_on, "mastery_score": mastery, "position": len(au_rows) + 1, **extras})
    if not au_rows or res.errors:
        return
    lang, title = next(((l, t) for l, t in titles if l.lower().startswith("en")), titles[0])
    res.facts.update(cmi5_course_id=cid, title=title[:300], language=lang[:35] if lang else None, au_ids=au_ids,
                     au_count=len(au_ids), aus=au_rows, blocks=blocks)
    if any(a["move_on"] in ("Passed", "CompletedAndPassed", "CompletedOrPassed") and a["mastery_score"] is None for a in au_rows):
        res.warn("no_mastery_score")


# cmi5 8.1: the platform adds these to the launch link; a lesson's own query string must not use them.
RESERVED_PARAMS = frozenset(("endpoint", "fetch", "actor", "registration", "activityId"))


def _check_blocks_and_objectives(root, res: Result) -> list[dict]:
    """Block and objective ids: IRIs, each used once (cmi5 3.0, 13.1.2, 13.1.3). Returns every block with the ids of ALL the
    AUs inside it (nested blocks too), inner blocks first: the platform says when a block is satisfied (cmi5 9.3.9)."""
    blocks: list[dict] = []
    seen: set[str] = set()

    def walk(el) -> list[str]:
        inside: list[str] = []
        for child in el:
            name = _local(child.tag)
            if name == "au":
                aid = (child.get("id") or "").strip()
                if aid:
                    inside.append(aid)
            elif name == "block":
                bid = (child.get("id") or "").strip()
                if not bid or len(bid) > 1000 or not _IRI.match(bid):
                    res.error("bad_block_id", bid[:80] or None)
                elif bid in seen:
                    res.error("duplicate_block_id", bid[:80])
                seen.add(bid)
                found = walk(child)
                blocks.append({"block_id": bid, "au_ids": found})  # after its inner blocks: they are satisfied first
                inside.extend(found)
        return inside

    walk(root)
    objectives: set[str] = set()
    for obj in _descendants(root, "objective"):
        oid = obj.get("id")
        if oid is None:
            continue  # an AU's or block's <objective idref="..."/> points to one; only definitions carry "id"
        oid = oid.strip()
        if not oid or len(oid) > 1000 or not _IRI.match(oid):
            res.error("bad_objective_id", oid[:80] or None)
        elif oid in objectives:
            res.error("duplicate_objective_id", oid[:80])
        objectives.add(oid)
    return blocks


def _launch_path(url: str, files: set[str], au_id: str, res: Result) -> str | None:
    if not url:
        res.error("au_no_url", au_id[:80])
        return None
    if _SCHEME.match(url) or url.startswith("//"):  # http(s), javascript:, data:, file:, protocol-relative: outside our protection
        res.error("au_external_url", url[:120])
        return None
    path_part = re.split(r"[?#]", url, maxsplit=1)[0]
    query = url.split("#", 1)[0].split("?", 1)[1] if "?" in url.split("#", 1)[0] else ""
    clash = sorted({unquote(p.split("=", 1)[0]) for p in query.split("&") if p} & RESERVED_PARAMS)
    if clash:
        res.error("au_url_reserved_param", url[:120], params=", ".join(clash))
        return None
    path = clean_name(unquote(path_part))
    if not path:
        res.error("au_bad_url", url[:120])
        return None
    if path not in files:
        res.error("au_file_missing", path[:120])
        return None
    if query and not _QUERY.match(query):
        res.error("au_bad_url", url[:120])
        return None
    # The AU's own query string is kept: the platform adds the cmi5 parameters after it (cmi5 8.1).
    return path + (f"?{query}" if query else "")


def parse_scorm_manifest(data: bytes, res: Result) -> None:
    res.facts["has_scorm"] = True
    if len(data) > XML_MAX:
        return res.warn("scorm_manifest_unreadable")
    try:
        root = SafeET.fromstring(data)
    except DefusedXmlException:
        return res.error("xml_forbidden", "imsmanifest.xml")
    except Exception:
        return res.warn("scorm_manifest_unreadable")
    versions = [" ".join((e.text or "").split()) for e in _descendants(root, "schemaversion")]
    joined = " ".join(versions)
    if "1.2" in joined:
        res.facts["scorm_version"] = "1.2"
    elif "2004" in joined or "CAM 1.3" in joined:
        res.facts["scorm_version"] = "2004"
    else:
        res.warn("scorm_version_unknown")


# --- the whole package ------------------------------------------------------------------------------------------------

def _hash_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def check_package(zip_path: str, put_file: Callable[[str, str], None] | None = None) -> Result:
    """Check the zip at ``zip_path``. ``put_file(relative_path, temp_file_path)`` receives each accepted file (the staging
    store); pass None for a dry run. Never raises for a bad package: it returns errors."""
    res = Result()
    size = os.path.getsize(zip_path)
    if size > MAX_ZIP_BYTES:
        res.error("too_big_zip")
        return res
    try:
        zf = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError):
        res.error("not_a_zip")
        return res
    with zf:
        entries = _entries(zf, res)
        if res.errors:
            return res
        _manifests(zf, entries, res)
        if res.errors:
            return res
        _extract(zf, entries, res, put_file)
    if not res.errors:
        res.facts.update(sha256=_hash_file(zip_path), zip_bytes=size)
    return res


def _entries(zf: zipfile.ZipFile, res: Result) -> dict[str, zipfile.ZipInfo]:
    """Pass 1: the list of entries only. Returns {clean path: info} for the files that will be kept."""
    infos = zf.infolist()
    if len(infos) > MAX_FILES + 1000:  # directories and junk count here, files are counted below
        res.error("too_many_files", count=len(infos))
        return {}
    kept: dict[str, zipfile.ZipInfo] = {}
    folded: dict[str, str] = {}
    declared = 0
    for info in infos:
        path = clean_name(info.filename)
        if path is None:
            res.error("bad_path", info.filename.encode("unicode_escape").decode()[:120])
            continue
        if info.is_dir() or not path:
            continue
        if _is_junk(path):
            res.warn("junk_skipped", path)
            continue
        mode = (info.external_attr >> 16) & 0o170000
        if mode and mode != 0o100000:
            res.error("symlink", path)
            continue
        if info.flag_bits & 0x1:
            res.error("encrypted", path)
            continue
        key = unicodedata.normalize("NFC", path).casefold()
        if path in kept:
            res.error("duplicate_name", path)
            continue
        if key in folded:
            res.error("name_collision", path)
            continue
        ext = extension(path)
        if ext in FORBIDDEN_EXTENSIONS:
            res.error("file_type_forbidden", path, extension=ext)
            continue
        if ext not in ALLOWED_EXTENSIONS:
            res.error("file_type_not_allowed", path, extension=ext or "(none)")
            continue
        if info.file_size > MAX_FILE:
            res.error("file_too_big", path)
            continue
        if info.file_size > 1024 * 1024 and info.compress_size and info.file_size / info.compress_size > MAX_RATIO:
            res.error("zip_bomb", path)
            continue
        declared += info.file_size
        folded[key] = path
        kept[path] = info
    if len(kept) > MAX_FILES:
        res.error("too_many_files", count=len(kept))
    if declared > MAX_UNZIPPED:
        res.error("too_big_unzipped")
    if not kept and not res.errors:
        res.error("no_files")
    return kept


def _manifests(zf: zipfile.ZipFile, entries: dict[str, zipfile.ZipInfo], res: Result) -> None:
    """Which manifest(s) the package has, before anything is stored."""
    if "cmi5.xml" in entries:
        return
    if "imsmanifest.xml" in entries:
        return res.error("scorm_only")
    if any(p.endswith("/cmi5.xml") and p.count("/") == 1 for p in entries):
        return res.error("cmi5_not_at_root")
    res.error("no_manifest")


def _extract(zf: zipfile.ZipFile, entries: dict[str, zipfile.ZipInfo], res: Result,
             put_file: Callable[[str, str], None] | None) -> None:
    """Pass 2: read every file with a byte cap, store it, scan scripts, read the manifests."""
    total = 0
    external: dict[str, int] = {}
    evals: list[str] = []
    svg_scripts: list[str] = []
    cmi5 = scorm = None
    with tempfile.TemporaryDirectory(prefix="pkg-") as tmpdir:
        for n, (path, info) in enumerate(sorted(entries.items())):
            tmp = os.path.join(tmpdir, f"f{n}")
            got = 0
            try:
                with zf.open(info) as src, open(tmp, "wb") as out:
                    while chunk := src.read(1024 * 1024):
                        got += len(chunk)
                        if got > MAX_FILE or total + got > MAX_UNZIPPED:
                            res.error("size_mismatch", path)
                            return
                        out.write(chunk)
            except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError, OSError):
                res.error("zip_corrupt", path)
                return
            total += got
            ext = extension(path)
            if path in ("cmi5.xml", "imsmanifest.xml"):
                data = open(tmp, "rb").read(XML_MAX + 1)
                if path == "cmi5.xml":
                    cmi5 = data
                else:
                    scorm = data
            if ext in ("html", "htm", "js", "mjs", "css", "svg") and got <= SCAN_MAX:
                text = open(tmp, "rb").read().decode("utf-8", "ignore")
                if ext != "svg":
                    for host in _HOST.findall(text):
                        host = host.lower().rstrip(".")
                        if host not in EXTERNAL_OK_HOSTS:
                            external[host] = external.get(host, 0) + 1
                    if ext in ("html", "htm", "js", "mjs") and _EVAL.search(text):
                        evals.append(path)
                elif re.search(r"<script|\son[a-z]+\s*=", text, re.I):
                    svg_scripts.append(path)
            if got > BIG_FILE_WARNING:
                res.warn("big_file", path)
            if put_file is not None:
                put_file(path, tmp)
            os.unlink(tmp)
    files = set(entries)
    res.facts.update(file_count=len(entries), size_bytes=total, has_scorm=False, scorm_version=None)
    if cmi5 is not None:
        parse_cmi5(cmi5, files, res)
    if scorm is not None:
        parse_scorm_manifest(scorm, res)
    if external:
        res.warn("external_references", hosts=sorted(external)[:10])
    for p in evals:
        res.warn("may_need_eval", p)
    for p in svg_scripts:
        res.warn("svg_script", p)
    if len(entries) > MANY_FILES_WARNING:
        res.warn("many_files", count_files=len(entries))
