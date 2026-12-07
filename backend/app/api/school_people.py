"""People of ONE school: list, create, turn off, reset password, roles ("Edit roles"), parent links. Group 3.

Every route depends on ``school_actor`` (app/school_access.py), the single door. Who may do what (owner 2026-12-06):
- school admin (and the owner, in every school): everything below, for people of the school.
- coordinator: none of the people screens. Only "My teachers" (GET /my-teachers): the teachers assigned to them by a
  school admin. Their students and classes, and resets for students of their teachers' classes, come with group 4.
A person outside the school is a 404."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import people
from app.api.schemas import (
    AssignTeachersIn,
    ChildOut,
    TeacherOut,
    MembershipAddIn,
    MembershipOut,
    ParentLinkIn,
    PasswordEventOut,
    PasswordResetOut,
    ResetPasswordIn,
    UserCreatedOut,
    UserCreateIn,
    UserOut,
    UserPatchIn,
)
from app.db import get_session
from app.models import Membership, ParentLink, PasswordEvent, User
from app.school_access import (
    ADMIN,
    STAFF,
    Actor,
    can_manage_account,
    get_person,
    in_school,
    roles_in_school,
    school_actor,
)

router = APIRouter(prefix="/api/schools/{school_id}", tags=["school people"])

admin_only = school_actor(ADMIN)
staff = school_actor(*STAFF)


async def _manageable(session: AsyncSession, actor: Actor, user_id: uuid.UUID) -> User:
    person = await get_person(session, actor, user_id)
    if not await can_manage_account(session, actor, person):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "you may not manage this account")
    return person


@router.get("/users", response_model=list[UserOut])
async def list_users(role: str | None = None, q: str | None = None, actor: Actor = Depends(staff),
                     session: AsyncSession = Depends(get_session)) -> list[UserOut]:
    sid = actor.school.id
    stmt = select(User).where(in_school(sid)).order_by(User.display_name, User.id).limit(500)
    if role:
        stmt = stmt.where(User.id.in_(select(Membership.user_id).where(Membership.school_id == sid, Membership.role == role)))
    if q:
        like = "%" + q.strip().lower().replace("%", "").replace("_", "\\_") + "%"
        stmt = stmt.where(func.lower(User.display_name).like(like) | func.lower(func.coalesce(User.email, "")).like(like)
                          | func.lower(func.coalesce(User.username, "")).like(like))
    users = list((await session.execute(stmt)).scalars())
    outs = await people.user_outs(session, users, sid)
    for out, u in zip(outs, users):
        out.can_manage = await can_manage_account(session, actor, u)
    return outs


@router.post("/users", response_model=UserCreatedOut, status_code=status.HTTP_201_CREATED)
async def create_user(body: UserCreateIn, actor: Actor = Depends(staff),
                      session: AsyncSession = Depends(get_session)) -> UserCreatedOut:
    user, temp = await people.create_person(session, actor, body)
    out = (await people.user_out(session, user, actor.school.id)).model_dump()
    out["can_manage"] = await can_manage_account(session, actor, user)
    return UserCreatedOut(**out, temporary_password=temp)


@router.patch("/users/{user_id}", response_model=UserOut)
async def patch_user(user_id: uuid.UUID, body: UserPatchIn, actor: Actor = Depends(staff),
                     session: AsyncSession = Depends(get_session)) -> UserOut:
    if body.active is False:  # the real reason first: the only admin may not be turned off, whoever asks
        await people.refuse_last_admin(session, await get_person(session, actor, user_id))
    person = await _manageable(session, actor, user_id)
    if body.first_name is not None:
        person.first_name = body.first_name.strip()
    if body.last_name is not None:
        person.last_name = body.last_name.strip() or None
    if body.first_name is not None or body.last_name is not None:
        person.display_name = " ".join(x for x in (person.first_name, person.last_name) if x)
    if body.active is not None:
        await people.set_active(session, person, body.active)
    await session.commit()
    out = await people.user_out(session, person, actor.school.id)
    out.can_manage = await can_manage_account(session, actor, person)
    return out


@router.post("/users/{user_id}/reset-password", response_model=PasswordResetOut)
async def reset_password(user_id: uuid.UUID, body: ResetPasswordIn, actor: Actor = Depends(staff),
                         session: AsyncSession = Depends(get_session)) -> PasswordResetOut:
    person = await _manageable(session, actor, user_id)
    return PasswordResetOut(temporary_password=await people.reset_password(session, actor.user, person, body.new_password))


@router.get("/users/{user_id}/class-places")
async def class_places(user_id: uuid.UUID, actor: Actor = Depends(staff), session: AsyncSession = Depends(get_session)) -> dict[str, int]:
    """How many class places this person has in this school (any status). Used by the "Remove the Student role" warning."""
    person = await get_person(session, actor, user_id)
    return {"count": await people.class_place_count(session, person.id, actor.school.id)}


@router.get("/users/{user_id}/password-history", response_model=list[PasswordEventOut])
async def password_history_of(user_id: uuid.UUID, actor: Actor = Depends(staff),
                              session: AsyncSession = Depends(get_session)) -> list[PasswordEventOut]:
    """Date, kind and who: never the password."""
    person = await _manageable(session, actor, user_id)
    rows = (await session.execute(select(PasswordEvent).where(PasswordEvent.user_id == person.id)
                                  .order_by(PasswordEvent.created_at.desc(), PasswordEvent.id))).scalars()
    return [PasswordEventOut(kind=r.kind, actor_id=r.actor_id, created_at=r.created_at.isoformat()) for r in rows]


# --- Edit roles: school admins only -----------------------------------------------------------------------------------

@router.get("/users/{user_id}/roles", response_model=list[MembershipOut])
async def list_roles(user_id: uuid.UUID, actor: Actor = Depends(admin_only),
                     session: AsyncSession = Depends(get_session)) -> list[MembershipOut]:
    person = await get_person(session, actor, user_id)
    return (await people.user_out(session, person, actor.school.id)).memberships


@router.post("/users/{user_id}/roles", response_model=list[MembershipOut], status_code=status.HTTP_201_CREATED)
async def add_role(user_id: uuid.UUID, body: MembershipAddIn, actor: Actor = Depends(admin_only),
                   session: AsyncSession = Depends(get_session)) -> list[MembershipOut]:
    person = await get_person(session, actor, user_id)
    await people.add_role(session, actor, person, body.role)
    return (await people.user_out(session, person, actor.school.id)).memberships


@router.delete("/users/{user_id}/roles/{membership_id}", response_model=list[MembershipOut])
async def remove_role(user_id: uuid.UUID, membership_id: uuid.UUID, actor: Actor = Depends(admin_only),
                      session: AsyncSession = Depends(get_session)) -> list[MembershipOut]:
    person = await get_person(session, actor, user_id)
    await people.remove_role(session, actor, person, membership_id)
    return (await people.user_out(session, person, actor.school.id)).memberships


# --- Coordinators and their teachers ----------------------------------------------------------------------------------

@router.get("/users/{user_id}/teachers", response_model=list[TeacherOut])
async def teachers_of(user_id: uuid.UUID, actor: Actor = Depends(admin_only),
                      session: AsyncSession = Depends(get_session)) -> list[TeacherOut]:
    person = await get_person(session, actor, user_id)
    return await people.assigned_teachers(session, actor.school.id, person.id)


@router.put("/users/{user_id}/teachers", response_model=list[TeacherOut])
async def assign_teachers(user_id: uuid.UUID, body: AssignTeachersIn, actor: Actor = Depends(admin_only),
                          session: AsyncSession = Depends(get_session)) -> list[TeacherOut]:
    """School admin (or owner): set the teachers a coordinator looks after. Replaces the old set."""
    person = await get_person(session, actor, user_id)
    await people.set_teachers(session, actor, person, body.teacher_ids)
    return await people.assigned_teachers(session, actor.school.id, person.id)


@router.get("/my-teachers", response_model=list[TeacherOut])
async def my_teachers(actor: Actor = Depends(school_actor("coordinator")),
                      session: AsyncSession = Depends(get_session)) -> list[TeacherOut]:
    """A coordinator's own list: only the teachers assigned to them in this school (name and email). Nobody else."""
    return await people.assigned_teachers(session, actor.school.id, actor.user.id)


# --- Parent links (inside one school) ---------------------------------------------------------------------------------

LINK_RULE = "a link joins a person with the Parent role to a student of this school"


async def _child_of_school(session: AsyncSession, actor: Actor, child_id: uuid.UUID) -> User:
    child = await get_person(session, actor, child_id)
    if "student" not in await roles_in_school(session, child.id, actor.school.id):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, LINK_RULE)
    return child


async def _parent_of_school(session: AsyncSession, actor: Actor, parent_id: uuid.UUID) -> User:
    parent = await get_person(session, actor, parent_id)
    if "parent" not in await roles_in_school(session, parent.id, actor.school.id):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, LINK_RULE)
    return parent


@router.post("/parent-links", status_code=status.HTTP_201_CREATED)
async def create_parent_link(body: ParentLinkIn, actor: Actor = Depends(staff),
                             session: AsyncSession = Depends(get_session)) -> dict[str, bool]:
    # Both people must belong to THIS school (a person from another school is a 404): the parent holds the Parent role
    # here and the child is a student here.
    parent = await _parent_of_school(session, actor, body.parent_id)
    child = await _child_of_school(session, actor, body.child_id)
    if parent.id == child.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, LINK_RULE)
    session.add(ParentLink(parent_id=parent.id, child_id=child.id, created_by=actor.user.id))
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "this parent is already linked to this student")
    return {"ok": True}


@router.get("/parent-links", response_model=list[ChildOut])
async def list_parent_links(parent_id: uuid.UUID, actor: Actor = Depends(staff),
                            session: AsyncSession = Depends(get_session)) -> list[ChildOut]:
    """The children of one parent that belong to this school."""
    parent = await get_person(session, actor, parent_id)
    rows = (await session.execute(
        select(User.id, User.display_name).join(ParentLink, ParentLink.child_id == User.id)
        .where(ParentLink.parent_id == parent.id, User.id.in_(select(Membership.user_id).where(
            Membership.school_id == actor.school.id, Membership.role == "student")))
        .order_by(User.display_name, User.id))).all()
    return [ChildOut(id=i, display_name=n) for i, n in rows]


@router.delete("/parent-links", status_code=status.HTTP_200_OK)
async def delete_parent_link(body: ParentLinkIn, actor: Actor = Depends(staff),
                             session: AsyncSession = Depends(get_session)) -> dict[str, bool]:
    await get_person(session, actor, body.parent_id)  # unlinking stays possible even if the role was since removed
    await _child_of_school(session, actor, body.child_id)
    link = (await session.execute(select(ParentLink).where(
        ParentLink.parent_id == body.parent_id, ParentLink.child_id == body.child_id))).scalar_one_or_none()
    if link is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such link")
    await session.delete(link)
    await session.commit()
    return {"ok": True}
