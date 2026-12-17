"""The user account. Adapted from the reuse source (provenance table in docs/): roles are this project's six
(no publisher tier), no institution/publisher columns yet (schools arrive in group 3)."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Text, event, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_at_column, uuid_pk

# Platform level only. School roles are in memberships (app.models.memberships); parent comes from parent_links.
PLATFORM_ROLES = ("owner", "user")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('owner', 'user')", name="role"),
        CheckConstraint("email IS NOT NULL OR username IS NOT NULL", name="email_or_username"),
        CheckConstraint("language IS NULL OR language IN ('en', 'fr', 'ar')", name="language"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # NULL for a student without an email (no placeholder addresses). Every account has an email or a username.
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    # A student without an email signs in with this (generated first.last, see app.usernames).
    username: Mapped[str | None] = mapped_column(Text, nullable=True)
    # NULL = no password to check (e.g. a future SSO-only account). Never "any password accepted".
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    first_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    # True when the person added their own email on My account (not verified: the app cannot send email yet).
    email_unverified: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    # The interface language the person chose (en, fr, ar). NULL = never chosen: the device decides.
    language: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Who created this account. NULL = unknown or created by the seed command; never invented.
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    # Someone else minted this account's password: the account must choose its own before doing anything else.
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    # A temporary password has a limited life (7 days) until a new password is chosen.
    temp_password_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    temp_password_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    temp_password_issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The school whose staff created this person. Lets a school see a parent it just created, before any child is linked.
    home_school_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("schools.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    # Group 6: who the LRS thinks this person is (xAPI account name). Random, made once, never shown, never another id.
    tracking_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, unique=True,
                                                   server_default=text("gen_random_uuid()"))


def _split_name(mapper, connection, target: "User") -> None:  # noqa: ARG001 - SQLAlchemy event signature
    """An account created without first/family name gets them from display_name (first word / the rest)."""
    if target.first_name is None and target.last_name is None and target.display_name:
        first, _, rest = target.display_name.strip().partition(" ")
        target.first_name = first or None
        target.last_name = rest.strip() or None


event.listen(User, "before_insert", _split_name)

Index("ix_users_home_school_id", User.home_school_id)
# One account per sign-in name, ignoring capitals.
Index("uq_users_username_lower", func.lower(User.username), unique=True, postgresql_where=User.username.isnot(None))
Index("uq_users_email_lower", func.lower(User.email), unique=True)
