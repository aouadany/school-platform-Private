"""Request and response shapes for the accounts API. Adapted from the reuse source (only the
auth and user-management shapes; provenance table in docs/)."""

import re
import uuid
from datetime import datetime
from typing import Annotated, Literal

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


_SLUG = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")  # the same rule as the database CHECK
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
RESERVED_SLUGS = frozenset({"www", "api", "admin", "app", "mail", "static", "assets", "login", "auth", "support", "help",
                            "status", "owner", "platform", "school", "schools", "content", "lrs", "lti", "cdn"})


def _clean_slug(v: str | None) -> str | None:
    if v is None or not v.strip():
        return None
    v = v.strip().lower()
    if v in RESERVED_SLUGS:
        raise ValueError("this slug is reserved")
    if not _SLUG.match(v):
        raise ValueError("slug: 1-63 characters, a-z, 0-9 and hyphens, not starting or ending with a hyphen")
    return v


def _clean_color(v: str | None) -> str | None:
    if v is None or not v.strip():
        return None
    if not _COLOR.match(v.strip()):
        raise ValueError("colour must look like #1a2b3c")
    return v.strip().lower()


class MembershipOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    school_name: str
    role: str


class SchoolOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str | None = None
    active: bool
    arabic_enabled: bool
    html_blocks_enabled: bool = True
    brand_color: str | None = None
    assets: list[str] = []  # which branding images exist: logo, favicon, sign_in_image
    my_roles: list[str] = []  # the signed-in person's roles in this school ("school_admin" for the owner)


class SchoolCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    slug: str | None = None

    @field_validator("slug")
    @classmethod
    def _slug(cls, v: str | None) -> str | None:
        return _clean_slug(v)


class SchoolOwnerPatchIn(BaseModel):
    """The owner's edit: everything a school admin may change, plus the slug and the on/off switch."""
    name: str | None = Field(default=None, min_length=1, max_length=120)
    slug: str | None = None
    active: bool | None = None
    arabic_enabled: bool | None = None
    html_blocks_enabled: bool | None = None
    brand_color: str | None = None  # present and empty/null = clear

    @field_validator("slug")
    @classmethod
    def _slug(cls, v: str | None) -> str | None:
        return _clean_slug(v)

    @field_validator("brand_color")
    @classmethod
    def _color(cls, v: str | None) -> str | None:
        return _clean_color(v)


class SchoolSettingsIn(BaseModel):
    """A school admin's edit of their own school."""
    name: str | None = Field(default=None, min_length=1, max_length=120)
    arabic_enabled: bool | None = None
    html_blocks_enabled: bool | None = None
    brand_color: str | None = None  # present and empty/null = clear

    @field_validator("brand_color")
    @classmethod
    def _color(cls, v: str | None) -> str | None:
        return _clean_color(v)


class MembershipAddIn(BaseModel):
    role: str

    @field_validator("role")
    @classmethod
    def _role(cls, v: str) -> str:
        if v not in SCHOOL_ROLES:
            raise ValueError("role must be one of: " + ", ".join(SCHOOL_ROLES))
        return v


class OwnerRoleIn(MembershipAddIn):
    school_id: uuid.UUID


class MeOut(BaseModel):
    id: uuid.UUID
    email: str | None = None
    role: str  # platform level: "owner" or "user"
    school_roles: list[str] = []  # from memberships (all schools)
    schools: list[SchoolOut] = []  # the person's schools with their roles there (empty for the owner: see /api/admin/schools)
    display_name: str
    first_name: str | None = None
    last_name: str | None = None
    username: str | None = None
    email_unverified: bool = False
    must_change_password: bool = False
    language: str | None = None  # the interface language this person chose (en, fr, ar); None = never chosen


class MyLanguageIn(BaseModel):
    language: Literal["en", "fr", "ar"]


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
        # What the person will be (a membership in the creating school). The owner account is made only by the seed
        # command, never through the API.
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


class ChildOut(BaseModel):
    id: uuid.UUID
    display_name: str


class UserOut(BaseModel):
    id: uuid.UUID
    email: str | None = None
    username: str | None = None
    role: str  # platform level: "owner" or "user"
    school_roles: list[str] = []  # roles shown in this view (in one school's view: only that school's roles)
    memberships: list[MembershipOut] = []
    children: list[ChildOut] = []  # a parent's children (in one school's view: that school's students)
    parents: list[ChildOut] = []  # a student's parents
    teachers: list[ChildOut] = []  # a coordinator's assigned teachers (in one school's view: that school's)
    display_name: str
    first_name: str | None = None
    last_name: str | None = None
    active: bool
    must_change_password: bool
    can_manage: bool = False  # may the person looking reset this account's password / turn it on or off (can_manage_account)


class UserCreatedOut(UserOut):
    # Shown ONCE, here. It is never stored in clear and cannot be read again.
    temporary_password: str


class PasswordResetOut(BaseModel):
    temporary_password: str


class PasswordEventOut(BaseModel):
    kind: str
    actor_id: uuid.UUID | None
    actor_name: str | None = None  # who did it (their display name); None for the seed or a removed account
    created_at: str


class ParentLinkIn(BaseModel):
    parent_id: uuid.UUID
    child_id: uuid.UUID


class AssignTeachersIn(BaseModel):
    """The whole set of teachers a coordinator looks after (replaces the old set)."""
    teacher_ids: list[uuid.UUID] = Field(max_length=500)


class TeacherOut(BaseModel):
    id: uuid.UUID
    display_name: str
    email: str | None = None
    username: str | None = None




class ClassIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    grade: str | None = Field(default=None, max_length=20)
    subject: str | None = Field(default=None, max_length=120)
    teacher_ids: list[uuid.UUID] = Field(default=[], max_length=100)  # admin only; a teacher's own class names themself

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("a class needs a name")
        return v

    @field_validator("grade", "subject")
    @classmethod
    def _blank(cls, v: str | None) -> str | None:
        return " ".join(v.split()) or None if v else None


class ClassPatchIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    grade: str | None = Field(default=None, max_length=20)
    subject: str | None = Field(default=None, max_length=120)
    archived: bool | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = " ".join(v.split())
        if not v:
            raise ValueError("a class needs a name")
        return v


class ClassStudentsIn(BaseModel):
    student_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)


class ClassOut(BaseModel):
    id: uuid.UUID
    name: str
    grade: str | None = None
    subject: str | None = None
    archived: bool
    teachers: list[ChildOut] = []
    student_count: int = 0
    can_edit: bool = False
    pending_count: int = 0  # join requests waiting for a decision (counted only for people who may decide)


class RosterRowOut(TeacherOut):
    can_reset: bool = False  # may the person looking reset THIS student's password (same rule the reset route enforces)


class ClassCourseOut(BaseModel):
    """5d: a course this class is licensed for, and how many of its students wait for a seat."""
    course_id: uuid.UUID
    title: str
    waiting: int


class ClassDetailOut(ClassOut):
    # None for a student: a student sees the class and its teachers, never the other students.
    students: list[RosterRowOut] | None = None
    licensed_for: list[ClassCourseOut] | None = None  # 5d: None for a student
    my_groups: list[str] | None = None  # 7b: a student only: the groups they are in that the teacher made visible


class StudentChoiceOut(BaseModel):
    id: uuid.UUID
    display_name: str
    username: str | None = None


# --- Join codes and requests (group 4b) ----------------------------------------------------------------------------

class CodeCreateIn(BaseModel):
    expires_in_days: int = Field(default=7, ge=1, le=90)
    max_uses: int | None = Field(default=None, ge=1, le=1000)


class CodeOut(BaseModel):
    id: uuid.UUID
    code: str
    expires_at: str
    max_uses: int | None = None
    uses: int = 0
    state: Literal["active", "expired", "used_up", "revoked"]


class JoinIn(BaseModel):
    code: str = Field(max_length=64)


class JoinOut(BaseModel):
    result: Literal["waiting", "already_asked", "already_in"]  # new request sent / asked before, nothing new sent / in the class
    class_name: str


class JoinRequestOut(BaseModel):
    """A pending request (a student's own, or one a teacher decides on)."""
    student_id: uuid.UUID
    display_name: str
    username: str | None = None
    class_id: uuid.UUID
    class_name: str
    requested_at: str | None = None


class MyJoinOut(BaseModel):
    """A student's own request, in any of their schools: waiting, refused or approved."""
    class_id: uuid.UUID
    class_name: str
    school_id: uuid.UUID
    school_name: str
    status: Literal["waiting", "refused", "approved", "added"]  # added = the teacher put the student in by hand
    requested_at: str | None = None


class ImportDuplicateOut(BaseModel):
    name: str
    class_name: str | None  # where the existing student is (None: in the school, in no class)
    row: int | None  # set when the match is an earlier row of the same file


class ImportRowOut(BaseModel):
    """One row of the import preview. Never carries a password."""
    row: int
    role: str | None
    first_name: str
    last_name: str
    email: str
    username: str
    class_name: str
    new_class: bool
    generated_username: str
    duplicate: ImportDuplicateOut | None
    problems: list[str]


class ImportWarningOut(BaseModel):
    code: str
    count: int


class ImportPreviewOut(BaseModel):
    total: int
    ok: int
    errors: int
    rows: list[ImportRowOut]
    new_classes: list[str]
    warnings: list[ImportWarningOut]
    duplicates: int
    can_confirm: bool


class PackageAuOut(BaseModel):
    """One activity (AU) of the package: launch file, launch method, moveOn and masteryScore are the AU's own."""
    au_id: str
    title: str
    launch_path: str
    launch_method: str
    move_on: str
    mastery_score: float | None = None
    launch_parameters: str | None = None
    entitlement_key: str | None = None
    position: int


class PackageFactsOut(BaseModel):
    cmi5_course_id: str
    title: str
    language: str | None = None
    au_ids: list[str]
    au_count: int
    aus: list[PackageAuOut]
    has_scorm: bool
    scorm_version: str | None = None
    file_count: int
    size_bytes: int
    zip_bytes: int


class PackageReportOut(BaseModel):
    """The result of checking an uploaded package. ``upload_id`` is set only when there are no errors."""
    upload_id: str | None
    ok: bool
    errors: list[dict]
    warnings: list[dict]
    facts: PackageFactsOut | None
    existing_course: dict | None


class PublishIn(BaseModel):
    publish: bool = True  # False: keep it as a draft


class VersionOut(BaseModel):
    id: uuid.UUID
    number: int
    status: str
    au_count: int
    size_bytes: int
    file_count: int
    has_scorm: bool
    scorm_version: str | None
    warnings: list[dict]
    created_at: datetime
    published_at: datetime | None


class CourseOut(BaseModel):
    id: uuid.UUID
    cmi5_course_id: str
    title: str
    language: str | None
    subject: str | None
    grade: str | None
    chapter: str | None
    status: str
    created_at: datetime
    versions: list[VersionOut]
    live_schools: int = 0  # schools that may use the course now (live grants); group 5b


class CoursePatchIn(BaseModel):
    """Only the fields sent are changed. An empty tag clears it."""
    title: str | None = Field(default=None, max_length=300)
    subject: str | None = Field(default=None, max_length=120)
    grade: str | None = Field(default=None, max_length=120)
    chapter: str | None = Field(default=None, max_length=120)
    status: Literal["active", "retired"] | None = None


Seats = Annotated[int | None, Field(ge=0, le=100000)]  # 5d: None = unlimited


class GrantIn(BaseModel):
    school_id: uuid.UUID
    starts_at: datetime | None = None  # omitted = now
    ends_at: datetime | None = None  # omitted = no end
    student_seats: Seats = None
    teacher_seats: Seats = None


class GrantPatchIn(BaseModel):
    """Dates change only when ``starts_at`` is sent (then a missing ``ends_at`` = no end); each seat number only when sent
    (null = unlimited). Reducing seats below what is used ends the newest licences (owner answer A)."""
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    student_seats: Seats = None
    teacher_seats: Seats = None


class GrantOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    school_name: str
    school_active: bool
    starts_at: datetime
    ends_at: datetime | None
    status: str
    live: bool
    created_at: datetime
    revoked_at: datetime | None
    granted_by_name: str | None
    revoked_by_name: str | None
    # 5d: numbers only, never names (owner answer D)
    student_seats: int | None
    teacher_seats: int | None
    students_used: int
    students_waiting: int
    teachers_used: int


class ContentEventOut(BaseModel):
    action: str
    created_at: datetime
    actor_name: str | None
    school_name: str | None
    version_number: int | None


class CourseDetailOut(CourseOut):
    grants: list[GrantOut]
    events: list[ContentEventOut]


class SchoolCourseOut(BaseModel):
    """A course as a school sees it ("Our content"): no course id IRI, no versions, nothing about other schools."""
    id: uuid.UUID
    title: str
    language: str | None
    subject: str | None
    grade: str | None
    chapter: str | None
    version_number: int
    au_count: int
    available_from: datetime
    available_until: datetime | None
    # 5d
    student_seats: int | None
    teacher_seats: int | None
    students_used: int
    students_waiting: int
    teachers_used: int


class LicenceIn(BaseModel):
    """5d: a licence given by hand by the school admin."""
    user_id: uuid.UUID
    role: Literal["student", "teacher"]


class ClassLicenceIn(BaseModel):
    class_id: uuid.UUID


class LicenceOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    role: str
    source: str  # person | class
    class_name: str | None
    state: str  # live | waiting | ended
    created_at: datetime
    started_at: datetime | None
    ended_at: datetime | None
    ended_reason: str | None
    waiting_position: int | None  # 1 = next to get a seat


class ClassLicenceOut(BaseModel):
    id: uuid.UUID
    class_id: uuid.UUID
    class_name: str
    started_at: datetime
    students: int  # active students in the class now


class LicenceNoticeOut(BaseModel):
    """Told to the school admin when the owner reduced seats and the newest licences ended (owner answer A)."""
    id: uuid.UUID
    course_id: uuid.UUID
    course_title: str
    student_count: int
    teacher_count: int
    created_at: datetime
    names: list[str]


class LicencesOut(BaseModel):
    """One course's licences in one school (school admins only)."""
    course_id: uuid.UUID
    title: str
    grant_live: bool
    student_seats: int | None
    teacher_seats: int | None
    students_used: int
    students_waiting: int
    teachers_used: int
    people: list[LicenceOut]  # live and waiting
    ended: list[LicenceOut]  # the last 100 that ended
    classes: list[ClassLicenceOut]  # class licences that are on
    notices: list[LicenceNoticeOut]


class PreviewAuOut(BaseModel):
    position: int
    title: str


class PreviewLinkOut(BaseModel):
    """A one-time address on the content server (``expires_in`` seconds to start it). Nothing is tracked in a preview."""
    url: str
    expires_in: int
    position: int
    au_title: str
    version_number: int
    aus: list[PreviewAuOut]


class MyTestOut(BaseModel):
    """Group 6a: the person's own open TEST of a course (never anybody else's)."""
    course_id: uuid.UUID
    started_at: datetime
    status: str
    aus_satisfied: int
    aus_counted: int
    seconds_spent: int
    last_at: datetime | None


class RefusalOut(BaseModel):
    """Group 6a, owner only: statements of a version the platform refused, per AU and cmi5 rule (counts, never content)."""
    version_number: int
    au_title: str
    rule: str
    count: int
    first_seen_at: datetime
    last_seen_at: datetime


class MyCourseAuOut(BaseModel):
    """Group 6b: one activity of a course with several, for the student who opens it."""
    position: int
    title: str
    status: str
    satisfied: bool


class MyCourseOut(BaseModel):
    """Group 6b: a course on a student's "My courses": their licence state and their OWN progress. Nothing about seats,
    other students or the school's grant beyond the dates the course can be used."""
    course_id: uuid.UUID
    title: str
    subject: str | None
    grade: str | None
    chapter: str | None
    language: str | None
    state: str  # open / not_available / waiting / ended
    waiting_position: int | None
    available_from: datetime
    available_until: datetime | None
    status: str
    aus_satisfied: int
    aus_counted: int
    seconds_spent: int
    last_at: datetime | None
    aus: list[MyCourseAuOut]


# --- Group 6c: class progress ------------------------------------------------------------------------------------------

class ProgressCellOut(BaseModel):
    course_id: uuid.UUID
    licence: Literal["live", "waiting", "ended", "none"]
    opened: bool
    status: str
    aus_satisfied: int
    aus_counted: int
    seconds_spent: int
    last_at: datetime | None


class ProgressRowOut(BaseModel):
    student_id: uuid.UUID
    display_name: str
    cells: list[ProgressCellOut]


class ProgressCourseColOut(BaseModel):
    course_id: uuid.UUID
    title: str
    au_count: int


class ClassProgressOut(BaseModel):
    """6c: the class's students x the courses that matter to the class; real progress only (never a test)."""
    class_id: uuid.UUID
    class_name: str
    courses: list[ProgressCourseColOut]
    students: list[ProgressRowOut]
