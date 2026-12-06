"""Request and response shapes for the accounts API. Source: learnstick e820849e backend/app/api/schemas.py (only the
auth and user-management shapes; that file was shared by every router)."""

import re
import uuid

from pydantic import BaseModel, Field, field_validator

from app.api.security import MIN_PASSWORD_LENGTH
from app.models import SCHOOL_ROLES

CREATABLE_ROLES = (*SCHOOL_ROLES, "parent")

_EMAIL = re.compile(r"^[^@\s]+@[^@\s.]+(\.[^@\s.]+)*\.[^@\s.]{2,}$")


class LoginIn(BaseModel):
    # An email or, for a student without one, a username. Intentionally unconstrained (a short old password still works).
    email: str
    password: str
    remember_me: bool = False


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    # Seconds a short session may sit idle before it ends; None for a remembered session.
    idle_timeout_seconds: int | None = None


class MeOut(BaseModel):
    id: uuid.UUID
    email: str | None = None
    role: str  # platform level: "owner" or "user"
    school_roles: list[str] = []  # from memberships; empty until group 3 gives the person a school
    is_parent: bool = False  # has linked children
    display_name: str
    first_name: str | None = None
    last_name: str | None = None
    username: str | None = None
    email_unverified: bool = False
    must_change_password: bool = False


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=MIN_PASSWORD_LENGTH)


class MyNameIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(default="", max_length=100)


class UserCreateIn(BaseModel):
    # Email is optional for a student: they then get a username (first.last) and sign in with it.
    email: str | None = None
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(default="", max_length=100)
    role: str

    @field_validator("role")
    @classmethod
    def _role(cls, v: str) -> str:
        # What the person will be. The owner account is made only by the seed command, never through the API.
        # A school role becomes a (school-less, "pending") membership until group 3; "parent" gets no membership:
        # they become a parent when the owner links a child.
        if v not in CREATABLE_ROLES:
            raise ValueError("role must be one of: " + ", ".join(CREATABLE_ROLES))
        return v

    @field_validator("email")
    @classmethod
    def _email(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        v = v.strip().lower()
        if not _EMAIL.match(v):
            raise ValueError("this email is not valid")
        return v


class UserPatchIn(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    active: bool | None = None


class ResetPasswordIn(BaseModel):
    # Omitted = generate one. A custom one must clear the length floor.
    new_password: str | None = Field(default=None, min_length=MIN_PASSWORD_LENGTH)


class UserOut(BaseModel):
    id: uuid.UUID
    email: str | None = None
    username: str | None = None
    role: str  # platform level: "owner" or "user"
    school_roles: list[str] = []
    is_parent: bool = False
    display_name: str
    first_name: str | None = None
    last_name: str | None = None
    active: bool
    must_change_password: bool


class UserCreatedOut(UserOut):
    # Shown ONCE, here. It is never stored in clear and cannot be read again.
    temporary_password: str


class PasswordResetOut(BaseModel):
    temporary_password: str


class PasswordEventOut(BaseModel):
    kind: str
    actor_id: uuid.UUID | None
    created_at: str


class ParentLinkIn(BaseModel):
    parent_id: uuid.UUID
    child_id: uuid.UUID


class ChildOut(BaseModel):
    id: uuid.UUID
    display_name: str
