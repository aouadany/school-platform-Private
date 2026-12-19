"""Schools: the owner creates and edits them (/api/admin/schools); a school's own admin edits its settings and branding
(/api/schools/{id}/...). Group 3."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import branding
from app.api.schemas import SchoolCreateIn, SchoolOut, SchoolOwnerPatchIn, SchoolSettingsIn
from app.api.security import require_owner
from app.db import get_session
from app.models import ASSET_KINDS, School, SchoolAsset
from app.school_access import ADMIN, Actor, school_actor

# Everyone who belongs to a school may read its name and branding (a parent too).
MEMBERS = (ADMIN, "coordinator", "teacher", "student", "parent")

owner_router = APIRouter(prefix="/api/admin/schools", tags=["schools"], dependencies=[Depends(require_owner)])
router = APIRouter(prefix="/api/schools/{school_id}", tags=["schools"])

SLUG_TAKEN = "this slug is already used by another school"


async def school_out(session: AsyncSession, school: School, my_roles: set[str] | frozenset[str] = frozenset()) -> SchoolOut:
    kinds = (await session.execute(select(SchoolAsset.kind).where(SchoolAsset.school_id == school.id))).scalars()
    return SchoolOut(id=school.id, name=school.name, slug=school.slug, active=school.active,
                     arabic_enabled=school.arabic_enabled, html_blocks_enabled=school.html_blocks_enabled, brand_color=school.brand_color, assets=sorted(kinds),
                     my_roles=sorted(my_roles))


async def _commit_slug(session: AsyncSession) -> None:
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, SLUG_TAKEN)


# --- owner ------------------------------------------------------------------------------------------------------------

@owner_router.get("", response_model=list[SchoolOut])
async def list_schools(session: AsyncSession = Depends(get_session)) -> list[SchoolOut]:
    schools = (await session.execute(select(School).order_by(School.name, School.id))).scalars().all()
    return [await school_out(session, s, {ADMIN}) for s in schools]


@owner_router.post("", response_model=SchoolOut, status_code=status.HTTP_201_CREATED)
async def create_school(body: SchoolCreateIn, session: AsyncSession = Depends(get_session)) -> SchoolOut:
    school = School(name=body.name.strip(), slug=body.slug)
    session.add(school)
    await _commit_slug(session)
    return await school_out(session, school, {ADMIN})


@owner_router.patch("/{school_id}", response_model=SchoolOut)
async def owner_edit_school(school_id: uuid.UUID, body: SchoolOwnerPatchIn, session: AsyncSession = Depends(get_session)) -> SchoolOut:
    school = await session.get(School, school_id)
    if school is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "school not found")
    sent = body.model_fields_set
    if body.name is not None:
        school.name = body.name.strip()
    if "slug" in sent:
        school.slug = body.slug
    if body.active is not None:
        school.active = body.active
    if body.arabic_enabled is not None:
        school.arabic_enabled = body.arabic_enabled
    if body.html_blocks_enabled is not None:
        school.html_blocks_enabled = body.html_blocks_enabled
    if "brand_color" in sent:
        school.brand_color = body.brand_color
    await _commit_slug(session)
    return await school_out(session, school, {ADMIN})


# --- the school's own admin -------------------------------------------------------------------------------------------

@router.get("", response_model=SchoolOut)
async def get_school(actor: Actor = Depends(school_actor(*MEMBERS)), session: AsyncSession = Depends(get_session)) -> SchoolOut:
    return await school_out(session, actor.school, actor.roles)


@router.patch("/settings", response_model=SchoolOut)
async def edit_settings(body: SchoolSettingsIn, actor: Actor = Depends(school_actor(ADMIN)),
                        session: AsyncSession = Depends(get_session)) -> SchoolOut:
    school, sent = actor.school, body.model_fields_set
    if body.name is not None:
        school.name = body.name.strip()
    if body.arabic_enabled is not None:
        school.arabic_enabled = body.arabic_enabled
    if body.html_blocks_enabled is not None:
        school.html_blocks_enabled = body.html_blocks_enabled
    if "brand_color" in sent:
        school.brand_color = body.brand_color
    await session.commit()
    return await school_out(session, school, actor.roles)


def _kind(kind: str) -> str:
    if kind not in ASSET_KINDS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown image kind")
    return kind


@router.put("/assets/{kind}", response_model=SchoolOut)
async def upload_asset(kind: str, request: Request, actor: Actor = Depends(school_actor(ADMIN)),
                       session: AsyncSession = Depends(get_session)) -> SchoolOut:
    """The raw image bytes as the request body (PNG or WebP). The limits are in app/branding.py."""
    _kind(kind)
    max_bytes = branding.LIMITS[kind][0]
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > max_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"the image is too large (at most {max_bytes // 1024} KB)")
    data = await request.body()
    try:
        ctype, w, h = branding.check(kind, data)
    except branding.BadImage as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    row = await session.get(SchoolAsset, (actor.school.id, kind))
    if row is None:
        session.add(SchoolAsset(school_id=actor.school.id, kind=kind, content_type=ctype, data=data, width=w, height=h))
    else:
        row.content_type, row.data, row.width, row.height = ctype, data, w, h
    await session.commit()
    return await school_out(session, actor.school, actor.roles)


@router.delete("/assets/{kind}", response_model=SchoolOut)
async def delete_asset(kind: str, actor: Actor = Depends(school_actor(ADMIN)),
                       session: AsyncSession = Depends(get_session)) -> SchoolOut:
    row = await session.get(SchoolAsset, (actor.school.id, _kind(kind)))
    if row is not None:
        await session.delete(row)
        await session.commit()
    return await school_out(session, actor.school, actor.roles)


@router.get("/assets/{kind}")
async def get_asset(kind: str, actor: Actor = Depends(school_actor(*MEMBERS)),
                    session: AsyncSession = Depends(get_session)) -> Response:
    """Any member of the school may see its branding. Served as a plain image: no sniffing, no scripts."""
    row = await session.get(SchoolAsset, (actor.school.id, _kind(kind)))
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no image")
    return Response(row.data, media_type=row.content_type, headers={
        "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox",
        "Cache-Control": "private, max-age=300"})
