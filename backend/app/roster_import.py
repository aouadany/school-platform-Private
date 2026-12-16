"""Excel / CSV import of students and teachers (group 4c). Adapted from the reuse source (provenance table in docs/), rewritten for our
model (memberships per school, classes, temporary passwords).

Two steps, and nothing is written in the first:
  1. ``read_file`` + ``check_rows``  -> every row with its problems (the PREVIEW).
  2. ``create_people``               -> the same file is read and checked again, then ONE transaction creates the
                                         accounts, memberships, classes and class places. All or nothing.

Safety (owner 2026-12-07): .xlsx and .csv only, 2 MB, at most 2,000 rows, cells read as plain values and never
evaluated, the file is processed in memory and never saved. Passwords (given or generated) are never logged, never put
in an error message and never stored anywhere except as the account's hash; the logins file is built in memory and
returned once.
"""

from __future__ import annotations

import asyncio
import csv
import io
import re
import unicodedata
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone
from functools import partial

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import accounts, licences, password_history, usernames
from app.api.errors import CodedError
from app.api.security import MIN_PASSWORD_LENGTH, generate_temp_password
from app.models import Class, ClassStudent, ClassTeacher, Membership, MembershipEvent, User
from app.school_access import Actor

MAX_ROWS = 2000
MAX_BYTES = 2 * 1024 * 1024
MAX_SCANNED_ROWS = 20_000  # blank rows below the data are skipped, but never scanned without end
MAX_UNZIPPED = 50 * 1024 * 1024  # an .xlsx is a zip: refuse a file that expands to a huge size

# The columns, and every header name accepted for each (English and French; capitals, accents and punctuation ignored).
COLUMNS = ("role", "first_name", "last_name", "email", "username", "class", "grade", "password")
REQUIRED = ("role", "first_name", "last_name")
ALIASES = {
    "role": {"role", "type"},
    "first_name": {"first name", "firstname", "given name", "prenom"},
    "last_name": {"last name", "lastname", "family name", "surname", "nom", "nom de famille"},
    "email": {"email", "e mail", "courriel", "adresse e mail", "adresse email", "adresse courriel"},
    "username": {"username", "user name", "login", "nom d utilisateur", "identifiant"},
    "class": {"class", "classe"},
    "grade": {"grade", "niveau", "year"},
    "password": {"password", "mot de passe", "motdepasse"},
}
ROLE_WORDS = {
    "student": "student", "eleve": "student", "etudiant": "student", "apprenant": "student",
    "teacher": "teacher", "enseignant": "teacher", "enseignante": "teacher", "professeur": "teacher", "prof": "teacher",
}
FORMULA_START = ("=", "+", "-", "@")
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def name_key(first: str, last: str) -> str:
    """A person's name for comparing: capitals, accents and Arabic marks ignored, spaces collapsed (any script)."""
    text = unicodedata.normalize("NFKD", f"{first} {last}".casefold())
    text = "".join(ch for ch in text if not unicodedata.combining(ch) and (ch.isalnum() or ch.isspace()))
    return " ".join(text.split())


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", (text or "").lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def refuse(code: str, detail: str, http: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> CodedError:
    return CodedError(http, code, detail)


# --- reading the file -------------------------------------------------------------------------------------------------

@dataclass
class RawRow:
    n: int  # the row number as the person sees it in the file (the header is row 1)
    cells: dict[str, str]
    password_problem: str | None = None


def _plain(value) -> str:
    """A cell as plain text. Numbers lose Excel's decimal point when whole; nothing is ever evaluated."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    return " ".join(str(value).split())


def _password_cell(cell) -> tuple[str, str | None]:
    """The password as text, or a problem code. Text stays exactly as typed (spaces at the ends trimmed). A date is
    refused (Excel turned the password into a date). A whole number is read with its leading zeros when the cell is
    formatted like 0000000000; any other number format reads the number as it shows."""
    v = cell.value
    if v is None:
        return "", None
    if isinstance(v, (datetime, date, time)):
        return "", "password_date"
    if isinstance(v, bool):
        return "", "bad_password"
    if isinstance(v, (int, float)):
        if isinstance(v, float) and not v.is_integer():
            return "", "password_number"
        text = str(int(v))
        fmt = getattr(cell, "number_format", "") or ""
        if re.fullmatch(r"0+", fmt):
            text = text.zfill(len(fmt))
        return text, None
    return str(v).strip(), None


def _map_headers(header: list[str]) -> dict[int, str]:
    found: dict[int, str] = {}
    for i, name in enumerate(header):
        folded = _fold(name)
        for col, names in ALIASES.items():
            if folded in names and col not in found.values():
                found[i] = col
                break
    missing = [c for c in REQUIRED if c not in found.values()]
    if missing:
        raise refuse("import_missing_columns", ", ".join(missing))
    return found


def _read_xlsx(data: bytes) -> list[RawRow]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
                raise refuse("import_too_big", "the file expands to too much data")
    except zipfile.BadZipFile:
        raise refuse("import_unreadable", "this is not a valid .xlsx file")
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
    except Exception:
        raise refuse("import_unreadable", "this is not a valid .xlsx file")
    try:
        ws = wb.worksheets[0]
        header_map: dict[int, str] | None = None
        rows: list[RawRow] = []
        for n, cells in enumerate(ws.iter_rows(), start=1):
            if n > MAX_SCANNED_ROWS:
                raise refuse("import_too_many_rows", f"more than {MAX_ROWS} rows")
            if header_map is None:
                if all(c.value in (None, "") for c in cells):
                    continue  # blank lines above the header
                header_map = _map_headers([_plain(c.value) for c in cells])
                continue
            fields: dict[str, str] = {}
            problem = None
            for i, c in enumerate(cells):
                col = header_map.get(i)
                if col is None:
                    continue
                if col == "password":
                    fields[col], problem = _password_cell(c)
                else:
                    fields[col] = _plain(c.value)
            if not any(fields.values()) and problem is None:
                continue  # an empty row
            rows.append(RawRow(n, fields, problem))
            if len(rows) > MAX_ROWS:
                raise refuse("import_too_many_rows", f"more than {MAX_ROWS} rows")
        if header_map is None:
            raise refuse("import_empty", "the file has no header row")
        return rows
    finally:
        wb.close()


def _read_csv(data: bytes) -> list[RawRow]:
    try:
        text = data.decode("utf-8-sig")  # a byte-order mark (Excel's "CSV UTF-8") is accepted
    except UnicodeDecodeError:
        raise refuse("import_csv_encoding", "Save as CSV UTF-8, or use .xlsx")
    sample = text[:4096]
    try:
        delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t").delimiter
    except csv.Error:
        delimiter = ","
    header_map: dict[int, str] | None = None
    rows: list[RawRow] = []
    for n, record in enumerate(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter), start=1):
        if n > MAX_SCANNED_ROWS:
            raise refuse("import_too_many_rows", f"more than {MAX_ROWS} rows")
        if header_map is None:
            if not any(x.strip() for x in record):
                continue
            header_map = _map_headers(record)
            continue
        fields = {col: ("" if i >= len(record) else (record[i].strip() if col == "password" else _plain(record[i])))
                  for i, col in header_map.items()}
        if not any(fields.values()):
            continue
        rows.append(RawRow(n, fields))
        if len(rows) > MAX_ROWS:
            raise refuse("import_too_many_rows", f"more than {MAX_ROWS} rows")
    if header_map is None:
        raise refuse("import_empty", "the file has no header row")
    return rows


def read_file(filename: str, data: bytes) -> list[RawRow]:
    """The rows of an uploaded file. Refuses anything that is not a small .xlsx or UTF-8 .csv."""
    if len(data) > MAX_BYTES:
        raise refuse("import_too_big", "the file is larger than 2 MB", status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
    name = (filename or "").lower()
    if name.endswith(".xlsx"):
        if not data.startswith(b"PK"):
            raise refuse("import_unreadable", "this is not a valid .xlsx file")
        rows = _read_xlsx(data)
    elif name.endswith(".csv"):
        rows = _read_csv(data)
    else:  # .xlsm (macros), .xls, anything else
        raise refuse("import_file_type", "use an .xlsx or .csv file")
    if not rows:
        raise refuse("import_empty", "the file has no people in it")
    return rows


# --- checking the rows ------------------------------------------------------------------------------------------------

@dataclass
class Checked:
    n: int
    role: str | None
    first: str
    last: str
    email: str
    username: str
    class_name: str
    grade: str
    password: str  # kept in memory only, for the confirm step; never put in any response
    problems: list[str] = field(default_factory=list)
    new_class: bool = False
    generated: str = ""  # the username that will be made (a student with no email and no username)
    duplicate: dict | None = None  # a student with this name is already there: {name, class_name, row}


@dataclass
class Result:
    rows: list[Checked]
    new_classes: dict[str, tuple[str, str]]  # lower-cased name -> (name as first written, grade) of classes to create
    warnings: list[dict]

    @property
    def duplicates(self) -> int:
        return sum(1 for r in self.rows if r.duplicate)

    @property
    def new_class_names(self) -> list[str]:
        return [name for name, _ in self.new_classes.values()]

    @property
    def errors(self) -> int:
        return sum(1 for r in self.rows if r.problems)


async def check_rows(session: AsyncSession, school_id, raw: list[RawRow], detailed: bool = False) -> Result:
    """``detailed`` (the platform owner only) says WHERE an already-used email or username is; a school admin gets one
    plain answer, so a school cannot learn which emails exist elsewhere on the platform."""
    rows: list[Checked] = []
    for r in raw:
        c = r.cells
        rows.append(Checked(
            n=r.n, role=ROLE_WORDS.get(_fold(c.get("role", ""))), first=c.get("first_name", ""), last=c.get("last_name", ""),
            email=c.get("email", "").lower(), username=c.get("username", "").lower(), class_name=c.get("class", ""),
            grade=c.get("grade", ""), password=c.get("password", ""), problems=[r.password_problem] if r.password_problem else []))
        row, given_role = rows[-1], c.get("role", "")
        if not row.role:
            row.problems.append("unknown_role" if given_role else "missing_role")
        if not row.first or not row.last:
            row.problems.append("missing_name")
        if len(row.first) > 100 or len(row.last) > 100 or len(row.class_name) > 120 or len(row.grade) > 20:
            row.problems.append("too_long")
        if any(x.startswith(FORMULA_START) for x in (row.first, row.last, row.class_name, row.grade) if x):
            row.problems.append("formula_start")
        if row.email and not usernames.is_real_email(row.email):
            row.problems.append("bad_email")
        if row.role == "teacher" and not row.email:
            row.problems.append("email_required")
        if row.username and not usernames.valid(row.username):
            row.problems.append("bad_username")
        if row.role == "student" and not row.class_name:
            row.problems.append("student_no_class")
        if row.password and len(row.password) < MIN_PASSWORD_LENGTH and "password_date" not in row.problems:
            row.problems.append("bad_password")

    # Sign-in names (emails and usernames share one namespace): repeated in the file, or already used by an account.
    seen: dict[str, int] = {}
    for row in rows:
        for kind, value in (("email", row.email), ("username", row.username)):
            if not value or f"bad_{kind}" in row.problems:
                continue
            if value in seen:
                row.problems.append(f"{kind}_duplicate")
            else:
                seen[value] = row.n
    if seen:
        where: dict[str, str] = {}  # taken name -> "this_school" | "other_school" | "no_school"
        found = (await session.execute(select(User.id, func.lower(User.email), func.lower(User.username)).where(
            func.lower(User.email).in_(seen) | func.lower(User.username).in_(seen)))).all()
        here = set((await session.execute(select(Membership.user_id).where(
            Membership.school_id == school_id, Membership.user_id.in_([f[0] for f in found] or [None])))).scalars())
        everyone = set((await session.execute(select(Membership.user_id).where(
            Membership.user_id.in_([f[0] for f in found] or [None])))).scalars())
        for uid, email, uname in found:
            kind = "this_school" if uid in here else "other_school" if uid in everyone else "no_school"
            for name in (email, uname):
                if name:
                    where[name] = kind
        for row in rows:
            for kind, value in (("email", row.email), ("username", row.username)):
                if value and value in where and f"{kind}_duplicate" not in row.problems:
                    row.problems.append(f"{kind}_taken_{where[value]}" if detailed else f"{kind}_taken")

    # Classes: an existing live class of this school is used; a new one needs a grade, the same everywhere in the file.
    live = {n.lower() for n in (await session.execute(select(Class.name).where(
        Class.school_id == school_id, Class.archived_at.is_(None)))).scalars()}
    grade_of: dict[str, str] = {}
    shown: dict[str, str] = {}
    for row in rows:
        key = row.class_name.lower()
        if key and key not in live:
            row.new_class = True
            shown.setdefault(key, row.class_name)
            if row.grade and key not in grade_of:
                grade_of[key] = row.grade
    for row in rows:
        key = row.class_name.lower()
        if row.new_class:
            if key not in grade_of:
                row.problems.append("class_needs_grade")
            elif row.grade and row.grade.lower() != grade_of[key].lower():
                row.problems.append("class_grade_conflict")

    # Possible duplicates (students with no email): the same first and last name as a student already in this school, in any
    # class, or as an earlier student row of the same file. Not a block, but the person must confirm them.
    existing: dict[str, list] = {}
    for uid, first, last, display in (await session.execute(
            select(User.id, User.first_name, User.last_name, User.display_name).join(Membership, Membership.user_id == User.id)
            .where(Membership.school_id == school_id, Membership.role == "student"))).all():
        existing.setdefault(name_key(first or "", last or "") if first else name_key(display or "", ""), []).append(uid)
    classes_of: dict = {}
    if existing:
        ids = [u for us in existing.values() for u in us]
        for sid, cname in (await session.execute(
                select(ClassStudent.student_id, Class.name).join(Class, Class.id == ClassStudent.class_id)
                .where(ClassStudent.school_id == school_id, ClassStudent.status == "active", ClassStudent.student_id.in_(ids))
                .order_by(Class.name))).all():
            classes_of.setdefault(sid, []).append(cname)
    earlier: dict[str, Checked] = {}
    for row in rows:
        if row.role != "student" or not row.first or not row.last:
            continue
        key = name_key(row.first, row.last)
        if not row.email:
            label = f"{row.first} {row.last}"
            if key in existing:
                names = sorted({c for u in existing[key] for c in classes_of.get(u, [])})
                row.duplicate = {"name": label, "class_name": ", ".join(names) or None, "row": None}
            elif key in earlier:
                row.duplicate = {"name": label, "class_name": earlier[key].class_name or None, "row": earlier[key].n}
        earlier.setdefault(key, row)

    # The username that will be made for a student with no email and no username (the same one the import then creates).
    reserved = set(seen)
    for row in rows:
        if row.role == "student" and not row.email and not row.username:
            row.generated = await usernames.new_username(session, row.first, row.last, reserved, salt=f"{row.first}|{row.last}|{row.n}")
            reserved.add(row.generated)

    # A password shared by several rows is allowed but worth a word (amber, not blocking).
    counts: dict[str, int] = {}
    for row in rows:
        if row.password and not row.problems:
            counts[row.password] = counts.get(row.password, 0) + 1
    shared = sum(n for n in counts.values() if n > 1)
    warnings = [{"code": "shared_password", "count": shared}] if shared else []

    return Result(rows=rows, new_classes={k: (shown[k], grade_of.get(k, "")) for k in sorted(shown)}, warnings=warnings)


# --- creating ---------------------------------------------------------------------------------------------------------

@dataclass
class Login:
    name: str
    role: str
    sign_in: str
    password: str
    class_name: str


_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="import-hash")


async def create_people(session: AsyncSession, actor: Actor, result: Result) -> tuple[list[Login], dict]:
    """Create everything in ONE transaction. ``result`` must have no errors (the caller checks). Returns the logins (kept
    in memory only) and the counts."""
    school_id = actor.school.id
    rows = result.rows
    try:
        # 1. the new classes
        made: dict[str, Class] = {}
        for key, (display, grade) in result.new_classes.items():
            cls = Class(school_id=school_id, name=display, grade=grade or None, created_by=actor.user.id)
            session.add(cls)
            made[key] = cls
        await session.flush()
        existing = {c.name.lower(): c for c in (await session.execute(select(Class).where(
            Class.school_id == school_id, Class.archived_at.is_(None)))).scalars()}
        by_name = {**existing, **made}

        # 2. the accounts (passwords are hashed four at a time: hashing is slow on purpose)
        plan: list[tuple[Checked, str | None, str | None, str]] = []
        for r in rows:
            username = r.username or r.generated or None  # a student with no email signs in with a generated username
            plan.append((r, r.email or None, username, r.password or generate_temp_password()))
        loop = asyncio.get_running_loop()
        built = await asyncio.gather(*(loop.run_in_executor(_POOL, partial(
            accounts.new_account, email=email, role="user", display_name=f"{r.first} {r.last}".strip(), password=pw,
            first_name=r.first, last_name=r.last or None, username=username, created_by=actor.user.id,
            home_school_id=school_id)) for r, email, username, pw in plan))
        users = [u for u, _ in built]
        session.add_all(users)
        await session.flush()

        # 3. memberships, history, class places
        now = datetime.now(timezone.utc)
        for (r, _email, _username, _pw), user in zip(plan, users):
            session.add(Membership(user_id=user.id, school_id=school_id, role=r.role, created_by=actor.user.id))
            session.add(MembershipEvent(actor_id=actor.user.id, user_id=user.id, school_id=school_id, role=r.role, action="added"))
            password_history.record(session, user_id=user.id, actor_id=actor.user.id, kind="account_created")
        await session.flush()
        for (r, *_), user in zip(plan, users):
            cls = by_name.get(r.class_name.lower()) if r.class_name else None
            if cls is None:
                continue
            if r.role == "student":
                session.add(ClassStudent(class_id=cls.id, school_id=school_id, student_id=user.id, status="active",
                                         decided_by=actor.user.id, decided_at=now, added_by=actor.user.id))
            else:
                session.add(ClassTeacher(class_id=cls.id, school_id=school_id, teacher_id=user.id, created_by=actor.user.id))
        for (r, *_), user in zip(plan, users):  # 5d: licensed classes give licences (or waiting places)
            if r.role == "student" and r.class_name:
                await licences.sync_student(session, school_id, user.id, actor.user.id)
        await session.commit()
    except IntegrityError:  # someone took a name or an email between the preview and now
        await session.rollback()
        raise refuse("import_conflict", "something changed while importing; nothing was saved. Preview again.",
                     status.HTTP_409_CONFLICT)
    logins = [Login(name=u.display_name, role=r.role or "", sign_in=u.username or u.email or "", password=pw,
                    class_name=r.class_name) for (r, _e, _u, pw), u in zip(plan, users)]
    counts = {"students": sum(1 for r in rows if r.role == "student"), "teachers": sum(1 for r in rows if r.role == "teacher"),
              "classes": len(made)}
    return logins, counts


# --- the files we hand out --------------------------------------------------------------------------------------------

HEADERS = {
    "en": ["role", "first name", "last name", "email", "username", "class", "grade", "password"],
    "fr": ["rôle", "prénom", "nom", "email", "nom d'utilisateur", "classe", "niveau", "mot de passe"],
}
HELP = {
    "en": [
        "One row per person. Delete nothing in row 1.",
        "role: student or teacher.   first name, last name: required.",
        "email: required for a teacher; optional for a student (a student without one gets a username like first.last).",
        "username: optional. 3 to 40 of a-z 0-9 . _ - (or an email address).",
        "class: required for a student; a teacher may leave it empty. A class that does not exist yet is created and needs a grade.",
        "grade: only needed when the class is new. Same grade for the same class everywhere in the file.",
        "password: optional. Empty = a temporary password is generated. Otherwise at least 10 characters; the cells are formatted as text.",
        "Everyone gets a TEMPORARY password and must choose a new one at first sign-in. The logins file is given once, after the import.",
        "Existing accounts are never changed: a row with an email or username already in use is refused.",
        "Up to 2,000 rows, 2 MB, .xlsx or .csv (UTF-8).",
    ],
    "fr": [
        "Une ligne par personne. Ne supprimez rien de la ligne 1.",
        "rôle : student/élève ou teacher/enseignant.   prénom, nom : obligatoires.",
        "email : obligatoire pour un enseignant ; facultatif pour un élève (sans email, il reçoit un identifiant du type prenom.nom).",
        "nom d'utilisateur : facultatif. 3 à 40 caractères a-z 0-9 . _ - (ou une adresse email).",
        "classe : obligatoire pour un élève ; un enseignant peut la laisser vide. Une classe qui n'existe pas encore est créée et exige un niveau.",
        "niveau : seulement quand la classe est nouvelle. Le même niveau pour la même classe dans tout le fichier.",
        "mot de passe : facultatif. Vide = un mot de passe temporaire est généré. Sinon au moins 10 caractères ; les cellules sont au format texte.",
        "Chacun reçoit un mot de passe TEMPORAIRE et doit en choisir un nouveau à la première connexion. Le fichier des identifiants est remis une seule fois, après l'import.",
        "Les comptes existants ne sont jamais modifiés : une ligne dont l'email ou l'identifiant est déjà utilisé est refusée.",
        "Jusqu'à 2 000 lignes, 2 Mo, .xlsx ou .csv (UTF-8).",
    ],
}
LOGIN_HEADERS = {
    "en": ["name", "role", "sign in with", "temporary password", "class"],
    "fr": ["nom", "rôle", "se connecte avec", "mot de passe temporaire", "classe"],
}


def _put(ws, row: int, col: int, value: str) -> None:
    """A text cell that Excel never reads as a formula, whatever it starts with (=, +, -, @). The cell is a string cell
    holding the exact text, so a password that starts with '-' is still exactly that password."""
    cell = ws.cell(row=row, column=col)
    cell.value = value
    cell.data_type = "s"


def template_bytes(lang: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    lang = "fr" if lang == "fr" else "en"
    wb = Workbook()
    ws = wb.active
    ws.title = "People" if lang == "en" else "Personnes"
    for i, h in enumerate(HEADERS[lang], start=1):
        _put(ws, 1, i, h)
        ws.cell(row=1, column=i).font = Font(bold=True)
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = 20
    for r in range(2, 2001):  # the password cells are text, so Excel keeps leading zeros and never turns it into a date
        ws.cell(row=r, column=8).number_format = "@"
    ws.freeze_panes = "A2"
    help_ws = wb.create_sheet("Help" if lang == "en" else "Aide")
    for i, line in enumerate(HELP[lang], start=1):
        _put(help_ws, i, 1, line)
    help_ws.column_dimensions["A"].width = 120
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def logins_bytes(logins: list[Login], lang: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    lang = "fr" if lang == "fr" else "en"
    wb = Workbook()
    ws = wb.active
    ws.title = "Logins" if lang == "en" else "Identifiants"
    for i, h in enumerate(LOGIN_HEADERS[lang], start=1):
        _put(ws, 1, i, h)
        ws.cell(row=1, column=i).font = Font(bold=True)
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = 26
    for r, lg in enumerate(logins, start=2):
        for i, v in enumerate((lg.name, lg.role, lg.sign_in, lg.password, lg.class_name), start=1):
            _put(ws, r, i, v)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
