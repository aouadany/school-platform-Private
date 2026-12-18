"""Uploading a course package, in two steps (group 5a). Rules: docs/GROUP-5-PLAN.md section 5.

1. ``stage_upload``  streams the zip to a temporary file, checks it and, when it has no errors, keeps its files in
   ``staging/<id>`` of the content store with a ``report.json`` next to them. A refused package leaves nothing behind.
2. ``publish_staged`` (the owner confirms, no second upload) makes the course (or the next VERSION of the course whose cmi5
   id already exists), moves the staged files to their final place in ONE step, writes the audit lines and commits. If
   anything fails nothing is left half stored: no row, and the moved files are removed again.

A new version must keep every AU id that any earlier published version had (the tracking ids never change; new ones may be
added). Staged uploads that nobody confirmed are deleted after 24 hours."""

from __future__ import annotations

import json
import os
import tempfile
import uuid
from datetime import datetime, timezone

from fastapi import UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import package_check
from app.api.errors import CodedError
from app.content_store import ContentStore, get_store
from app.models import ContentAu, ContentCourse, ContentEvent, ContentVersion, User

STAGING_TTL_SECONDS = 24 * 60 * 60


def _staging(upload_id: str) -> str:
    return f"staging/{upload_id}"


def purge_staging(store: ContentStore | None = None, max_age: float = STAGING_TTL_SECONDS) -> int:
    """Delete staged uploads older than ``max_age`` seconds. Returns how many were removed."""
    store = store or get_store()
    ids = sorted({k.split("/")[1] for k in store.list("staging") if k.count("/") >= 2})
    removed = 0
    for i in ids:
        marker = f"staging/{i}/report.json"
        try:
            age = store.age_seconds(marker) if store.exists(marker) else max_age + 1  # no report: an interrupted upload
        except OSError:
            age = max_age + 1
        if age > max_age:
            store.delete_prefix(_staging(i))
            removed += 1
    return removed


async def _spool(upload: UploadFile) -> str:
    """The uploaded bytes in a private temporary file, refusing anything over the size cap while it arrives."""
    fd, path = tempfile.mkstemp(prefix="upload-", suffix=".zip")
    size = 0
    try:
        with os.fdopen(fd, "wb") as out:
            while chunk := await upload.read(1024 * 1024):
                size += len(chunk)
                if size > package_check.MAX_ZIP_BYTES:
                    raise CodedError(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "package_too_big", "the package is too big")
                out.write(chunk)
    except BaseException:
        os.unlink(path)
        raise
    return path


async def kept_au_ids(session: AsyncSession, cmi5_course_id: str) -> tuple[ContentCourse | None, set[str]]:
    """The course with this cmi5 id (if any) and every AU id any of its versions has ever PUBLISHED."""
    course = (await session.execute(select(ContentCourse).where(ContentCourse.cmi5_course_id == cmi5_course_id))).scalar_one_or_none()
    if course is None:
        return None, set()
    rows = (await session.execute(select(ContentVersion.au_ids).where(
        ContentVersion.course_id == course.id, ContentVersion.published_at.is_not(None)))).scalars()
    return course, {a for ids in rows for a in ids}


async def stage_upload(session: AsyncSession, owner: User, upload: UploadFile) -> dict:
    store = get_store()
    await run_in_threadpool(purge_staging, store)
    upload_id = uuid.uuid4().hex
    path = await _spool(upload)
    try:
        res = await run_in_threadpool(
            package_check.check_package, path,
            lambda rel, tmp: store.put_file(f"{_staging(upload_id)}/files/{rel}", tmp))
    finally:
        os.unlink(path)
    existing = None
    if not res.errors:
        course, kept = await kept_au_ids(session, res.facts["cmi5_course_id"])
        if course is not None:
            missing = sorted(kept - set(res.facts["au_ids"]))
            if missing:
                res.error("au_ids_missing", ids=missing[:20])
            else:
                number = (await session.execute(select(func.max(ContentVersion.number)).where(ContentVersion.course_id == course.id))).scalar_one()
                existing = {"course_id": str(course.id), "title": course.title, "next_number": (number or 0) + 1}
    if res.errors:
        await run_in_threadpool(store.delete_prefix, _staging(upload_id))  # a refused package leaves nothing behind
        return {"upload_id": None, "ok": False, "errors": res.errors, "warnings": res.warnings, "facts": None, "existing_course": None}
    report = {"created_at": datetime.now(timezone.utc).isoformat(), "uploaded_by": str(owner.id), "facts": res.facts,
              "warnings": res.warnings, "existing_course": existing}
    store.put(f"{_staging(upload_id)}/report.json", json.dumps(report).encode())
    public = {k: v for k, v in res.facts.items() if k != "sha256"}
    return {"upload_id": upload_id, "ok": True, "errors": [], "warnings": res.warnings, "facts": public, "existing_course": existing}


def _load_report(store: ContentStore, upload_id: str) -> dict:
    if not upload_id.isalnum() or len(upload_id) != 32 or not store.exists(f"{_staging(upload_id)}/report.json"):
        raise CodedError(status.HTTP_404_NOT_FOUND, "upload_not_found", "this upload is no longer waiting")
    if store.age_seconds(f"{_staging(upload_id)}/report.json") > STAGING_TTL_SECONDS:
        store.delete_prefix(_staging(upload_id))
        raise CodedError(status.HTTP_404_NOT_FOUND, "upload_not_found", "this upload is no longer waiting")
    return json.loads(store.get(f"{_staging(upload_id)}/report.json"))


def discard_staged(upload_id: str) -> None:
    store = get_store()
    _load_report(store, upload_id)
    store.delete_prefix(_staging(upload_id))


async def publish_staged(session: AsyncSession, owner: User, upload_id: str, publish: bool) -> ContentVersion:
    store = get_store()
    report = _load_report(store, upload_id)
    facts = report["facts"]
    course, kept = await kept_au_ids(session, facts["cmi5_course_id"])
    if course is not None and kept - set(facts["au_ids"]):
        raise CodedError(status.HTTP_422_UNPROCESSABLE_ENTITY, "au_ids_missing", "a new version must keep every AU id")
    moved: str | None = None
    try:
        if course is None:
            course = ContentCourse(cmi5_course_id=facts["cmi5_course_id"], title=facts["title"], language=facts.get("language"),
                                   created_by=owner.id)
            session.add(course)
            await session.flush()
        number = ((await session.execute(select(func.max(ContentVersion.number)).where(ContentVersion.course_id == course.id))).scalar_one() or 0) + 1
        prefix = f"courses/{course.id}/v{number}"
        now = datetime.now(timezone.utc)
        if publish:  # one published version per course: the one before is withdrawn first (the database enforces it)
            previous = (await session.execute(select(ContentVersion).where(
                ContentVersion.course_id == course.id, ContentVersion.status == "published"))).scalars().all()
            for old in previous:
                old.status = "withdrawn"
                session.add(ContentEvent(course_id=course.id, version_id=old.id, actor_id=owner.id, action="withdrawn"))
            await session.flush()
        version = ContentVersion(
            course_id=course.id, number=number, status="published" if publish else "draft", storage_prefix=prefix,
            sha256=facts["sha256"], size_bytes=facts["size_bytes"], file_count=facts["file_count"], has_scorm=facts["has_scorm"],
            scorm_version=facts.get("scorm_version"), au_count=facts["au_count"], au_ids=facts["au_ids"], blocks=facts.get("blocks", []),
            warnings=report["warnings"], uploaded_by=owner.id, published_at=now if publish else None)
        session.add(version)
        await session.flush()
        session.add_all(ContentAu(version_id=version.id, au_id=a["au_id"], title=a["title"], launch_path=a["launch_path"],
                                  launch_method=a["launch_method"], move_on=a["move_on"], mastery_score=a["mastery_score"],
                                  launch_parameters=a.get("launch_parameters"), entitlement_key=a.get("entitlement_key"),
                                  position=a["position"]) for a in facts["aus"])
        session.add(ContentEvent(course_id=course.id, version_id=version.id, actor_id=owner.id, action="uploaded"))
        if publish:
            session.add(ContentEvent(course_id=course.id, version_id=version.id, actor_id=owner.id, action="published"))
        store.move_prefix(f"{_staging(upload_id)}/files", f"{prefix}/files")
        moved = prefix
        await session.commit()
    except IntegrityError:
        await session.rollback()
        if moved:
            store.delete_prefix(moved)
        raise CodedError(status.HTTP_409_CONFLICT, "content_conflict", "something changed while publishing; nothing was saved")
    except BaseException:
        await session.rollback()
        if moved:
            store.delete_prefix(moved)
        raise
    store.delete_prefix(_staging(upload_id))
    return version
