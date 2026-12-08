"""Excel / CSV import for ONE school (group 4c): school admin and owner only, behind the same door as every school
route. Nothing is written by the preview. The confirm step re-reads the same file, checks it again and creates everything
in one transaction; the logins file is returned in that one response and kept nowhere. Rules: app/roster_import.py."""

from fastapi import APIRouter, Depends, File, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app import roster_import as ri
from app.api.schemas import ImportPreviewOut, ImportRowOut, ImportWarningOut
from app.db import get_session
from app.school_access import ADMIN, Actor, school_actor

router = APIRouter(prefix="/api/schools/{school_id}/import", tags=["school import"])
ADMIN_ONLY = school_actor(ADMIN)
NO_STORE = {"Cache-Control": "no-store"}


async def _upload(file: UploadFile) -> tuple[str, bytes]:
    data = await file.read(ri.MAX_BYTES + 1)  # never read more than the cap
    return file.filename or "", data


def _preview(result: ri.Result) -> ImportPreviewOut:
    rows = [ImportRowOut(row=r.n, role=r.role, first_name=r.first, last_name=r.last, email=r.email, username=r.username,
                         class_name=r.class_name, new_class=r.new_class, generated_username=r.generated, duplicate=r.duplicate,
                         problems=r.problems) for r in result.rows]
    return ImportPreviewOut(
        total=len(rows), ok=len(rows) - result.errors, errors=result.errors, rows=rows, new_classes=result.new_class_names,
        warnings=[ImportWarningOut(**w) for w in result.warnings], duplicates=result.duplicates, can_confirm=result.errors == 0)


@router.get("/template")
async def template(lang: str = "en", actor: Actor = Depends(ADMIN_ONLY)) -> Response:
    return Response(ri.template_bytes(lang), media_type=ri.XLSX_TYPE, headers={
        **NO_STORE, "Content-Disposition": f'attachment; filename="people-template-{"fr" if lang == "fr" else "en"}.xlsx"'})


@router.post("/preview", response_model=ImportPreviewOut)
async def preview(file: UploadFile = File(...), actor: Actor = Depends(ADMIN_ONLY),
                  session: AsyncSession = Depends(get_session)) -> ImportPreviewOut:
    """Check the file and say what would happen. Writes nothing."""
    name, data = await _upload(file)
    return _preview(await ri.check_rows(session, actor.school.id, ri.read_file(name, data), detailed=actor.is_owner))


@router.post("/confirm")
async def confirm(lang: str = "en", duplicates_ok: bool = False, file: UploadFile = File(...), actor: Actor = Depends(ADMIN_ONLY),
                  session: AsyncSession = Depends(get_session)) -> Response:
    """Read and check the same file again; if every row is right create everything at once and return the logins file
    (once, never stored). If any row is wrong nothing is created and the preview is returned with 422."""
    name, data = await _upload(file)
    result = await ri.check_rows(session, actor.school.id, ri.read_file(name, data), detailed=actor.is_owner)
    if result.errors:
        raise ri.CodedError(422, "import_has_errors", f"{result.errors} row(s) need fixing; nothing was created")
    if result.duplicates and not duplicates_ok:  # the person must have looked at the possible duplicates
        raise ri.CodedError(422, "import_needs_duplicate_ok", f"{result.duplicates} possible duplicate(s) need confirming")
    logins, counts = await ri.create_people(session, actor, result)
    return Response(ri.logins_bytes(logins, lang), media_type=ri.XLSX_TYPE, headers={
        **NO_STORE, "Content-Disposition": 'attachment; filename="logins.xlsx"',
        "X-Import-Students": str(counts["students"]), "X-Import-Teachers": str(counts["teachers"]),
        "X-Import-Classes": str(counts["classes"])})
