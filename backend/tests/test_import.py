"""Group 4c: Excel / CSV import of students and teachers. All names are invented."""
import io
import logging
from datetime import datetime

import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select

from app import roster_import
from app.db import AsyncSessionLocal
from app.models import Class, ClassStudent, ClassTeacher, Membership, PasswordEvent, User

from .conftest import PASSWORD, bearer, login, make_school, make_user, token_for

HEAD = "role,first name,last name,email,username,class,grade,password\n"


def csv_bytes(*lines: str, head: str = HEAD, bom: bool = False) -> bytes:
    return (("﻿" if bom else "") + head + "\n".join(lines) + "\n").encode("utf-8")


def xlsx_bytes(rows, header=("role", "first name", "last name", "email", "username", "class", "grade", "password"),
               password_format: str | None = None) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(list(header))
    for r in rows:
        ws.append(list(r))
    if password_format:
        for row in ws.iter_rows(min_row=2, min_col=8, max_col=8):
            row[0].number_format = password_format
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


class W:
    pass


async def world():
    w = W()
    w.a, w.b = await make_school("School A"), await make_school("School B")
    w.admin = await make_user("school_admin", email="admin.a@example.test", school=w.a, display_name="Alice Admin")
    w.teacher = await make_user("teacher", email="t.a@example.test", school=w.a, display_name="Tom Teacher")
    w.student = await make_user("student", email="s.a@example.test", school=w.a, display_name="Sam Student")
    w.admin_b = await make_user("school_admin", email="admin.b@example.test", school=w.b, display_name="Bob Admin")
    w.owner = await make_user("owner", email="owner@example.test")
    return w


async def hdr(client, email):
    return bearer(await token_for(client, email))


def url(school, tail):
    return f"/api/schools/{school.id}/import/{tail}"


async def preview(client, w, data, name="people.csv", who="admin.a@example.test"):
    return await client.post(url(w.a, "preview"), headers=await hdr(client, who), files={"file": (name, data)})


async def confirm(client, w, data, name="people.csv", who="admin.a@example.test", lang="en"):
    return await client.post(url(w.a, "confirm") + f"?lang={lang}", headers=await hdr(client, who), files={"file": (name, data)})


async def count(model):
    async with AsyncSessionLocal() as s:
        return (await s.execute(select(func.count()).select_from(model))).scalar_one()


def problems(r):
    return {row["row"]: row["problems"] for row in r.json()["rows"]}


GOOD = (
    "student,Rami,Haddad,,,7A,7,",
    "student,Léa,Bernard,lea.bernard@example.test,,7A,,",
    "student,ليلى,الحسن,,,7B,7,",
    "teacher,Nora,Teacher,nora.t@example.test,,7A,,",
)


# --- who may use it ---------------------------------------------------------------------------------------------------

async def test_only_a_school_admin_or_the_owner_may_import(client):
    w = await world()
    data = csv_bytes(*GOOD)
    before = await count(User)
    for who, ok in (("admin.a@example.test", True), ("owner@example.test", True), ("t.a@example.test", False),
                    ("s.a@example.test", False), ("admin.b@example.test", False)):
        h = await hdr(client, who)
        p = await client.post(url(w.a, "preview"), headers=h, files={"file": ("people.csv", data)})
        t = await client.get(url(w.a, "template"), headers=h)
        assert (p.status_code == 200) is ok and (t.status_code == 200) is ok, (who, p.status_code, t.status_code)
        if not ok:
            assert p.status_code in (403, 404) and t.status_code in (403, 404)
            c = await client.post(url(w.a, "confirm"), headers=await hdr(client, who), files={"file": ("people.csv", data)})
            assert c.status_code in (403, 404)
    assert await count(User) == before and await count(Class) == 0  # the refused calls created nothing


async def test_template_has_the_columns_in_english_and_french(client):
    w = await world()
    for lang, first in (("en", "role"), ("fr", "rôle")):
        r = await client.get(url(w.a, "template") + f"?lang={lang}", headers=await hdr(client, "admin.a@example.test"))
        assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
        wb = load_workbook(io.BytesIO(r.content))
        assert [c.value for c in wb.worksheets[0][1]][0] == first and len(wb.worksheets[0][1]) == 8
        assert wb.worksheets[0]["H2"].number_format == "@"  # password cells are text
    # The template, filled in by a person, is read back (French headers accepted).
    fr = xlsx_bytes([("élève", "Yara", "Nasser", None, None, "6C", 6, None)], header=("rôle", "prénom", "nom", "email", "nom d'utilisateur", "classe", "niveau", "mot de passe"))
    r = await preview(client, w, fr, "people.xlsx")
    assert r.status_code == 200 and r.json()["can_confirm"] is True


# --- the preview writes nothing ---------------------------------------------------------------------------------------

async def test_preview_writes_nothing_and_shows_every_row(client):
    w = await world()
    before = (await count(User), await count(Class), await count(Membership))
    r = await preview(client, w, csv_bytes(*GOOD))
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["total"], body["ok"], body["errors"], body["can_confirm"]) == (4, 4, 0, True)
    assert sorted(body["new_classes"]) == ["7A", "7B"]
    assert [x["first_name"] for x in body["rows"]] == ["Rami", "Léa", "ليلى", "Nora"]  # accents and Arabic kept
    assert (await count(User), await count(Class), await count(Membership)) == before
    assert "password" not in r.text.lower().replace("passwords", "")  # the preview never carries a password field


# --- confirm creates everything at once -------------------------------------------------------------------------------

async def test_confirm_creates_accounts_classes_places_and_returns_the_logins_once(client):
    w = await world()
    r = await confirm(client, w, csv_bytes(*GOOD))
    assert r.status_code == 200, r.text
    assert (r.headers["x-import-students"], r.headers["x-import-teachers"], r.headers["x-import-classes"]) == ("3", "1", "2")
    assert r.headers["cache-control"] == "no-store"
    rows = list(load_workbook(io.BytesIO(r.content)).worksheets[0].iter_rows(values_only=True))
    assert [c for c in rows[0]] == ["name", "role", "sign in with", "temporary password", "class"]
    by_name = {x[0]: x for x in rows[1:]}
    assert set(by_name) == {"Rami Haddad", "Léa Bernard", "ليلى الحسن", "Nora Teacher"}
    assert by_name["Rami Haddad"][2] == "rami.haddad"          # generated username
    assert by_name["Léa Bernard"][2] == "lea.bernard@example.test"
    async with AsyncSessionLocal() as s:
        classes = {c.name: c for c in (await s.execute(select(Class).where(Class.school_id == w.a.id))).scalars()}
        assert set(classes) == {"7A", "7B"} and classes["7A"].grade == "7" and classes["7B"].grade == "7"
        nora = (await s.execute(select(User).where(User.email == "nora.t@example.test"))).scalar_one()
        assert nora.must_change_password is True and nora.temp_password_expires_at is not None
        roles = (await s.execute(select(Membership.role).where(Membership.user_id == nora.id, Membership.school_id == w.a.id))).scalars().all()
        assert roles == ["teacher"]
        assert (await s.execute(select(ClassTeacher).where(ClassTeacher.teacher_id == nora.id, ClassTeacher.class_id == classes["7A"].id))).scalar_one()
        assert await s.scalar(select(func.count()).select_from(ClassStudent).where(ClassStudent.class_id == classes["7A"].id, ClassStudent.status == "active")) == 2
        ev = (await s.execute(select(PasswordEvent.kind).where(PasswordEvent.user_id == nora.id))).scalars().all()
        assert ev == ["account_created"]
        assert nora.password_hash != by_name["Nora Teacher"][3]  # only a hash is stored
    # The temporary password in the file really signs the person in, and it must be changed at once.
    lg = await login(client, "rami.haddad", by_name["Rami Haddad"][3])
    assert lg.status_code == 200
    async with AsyncSessionLocal() as s:
        assert (await s.execute(select(User.must_change_password).where(User.username == "rami.haddad"))).scalar_one() is True
    # Nothing keeps the file: asking again for the same file refuses (the accounts exist now and are never changed).
    again = await confirm(client, w, csv_bytes(*GOOD))
    assert again.status_code == 422 and again.json()["error_code"] == "import_has_errors"


async def test_logins_file_never_lets_excel_run_a_cell_and_keeps_the_exact_text(client):
    w = await world()
    r = await confirm(client, w, csv_bytes("student,Omar,Saleh,,,7A,7,=SUM(A1)xyz1234",
                                           "student,Dina,Saleh,,,7A,,-minus-pass-77",
                                           "student,Hugo,Saleh,,,7A,,@mention-pass-1"))
    assert r.status_code == 200, r.text
    ws = load_workbook(io.BytesIO(r.content)).worksheets[0]
    cells = {ws.cell(row=i, column=1).value: ws.cell(row=i, column=4) for i in range(2, 5)}
    assert cells["Omar Saleh"].value == "=SUM(A1)xyz1234" and cells["Omar Saleh"].data_type == "s"  # a text cell, not a formula
    assert cells["Dina Saleh"].value == "-minus-pass-77"                                              # the password is not altered
    assert cells["Hugo Saleh"].value == "@mention-pass-1"
    assert all(c.data_type == "s" for c in cells.values())


async def test_existing_class_is_used_and_an_archived_name_makes_a_new_class(client):
    w = await world()
    async with AsyncSessionLocal() as s:
        from datetime import timezone
        s.add(Class(school_id=w.a.id, name="Maths 8", grade="8", created_by=w.admin.id))
        s.add(Class(school_id=w.a.id, name="Old 9", grade="9", created_by=w.admin.id, archived_at=datetime.now(timezone.utc)))
        await s.commit()
    r = await preview(client, w, csv_bytes("student,Iris,One,,,maths 8,,", "student,Ines,Two,,,Old 9,9,"))
    assert r.json()["new_classes"] == ["Old 9"] and problems(r) == {2: [], 3: []}
    c = await confirm(client, w, csv_bytes("student,Iris,One,,,maths 8,,", "student,Ines,Two,,,Old 9,9,"))
    assert c.status_code == 200
    async with AsyncSessionLocal() as s:
        names = sorted((await s.execute(select(Class.name).where(Class.school_id == w.a.id))).scalars())
        assert names == ["Maths 8", "Old 9", "Old 9"]  # the archived one stays archived; a live one is made


async def test_a_teacher_without_a_class_is_created_with_no_class(client):
    w = await world()
    r = await confirm(client, w, csv_bytes("teacher,Solo,Teach,solo@example.test,,,,"))
    assert r.status_code == 200 and r.headers["x-import-classes"] == "0"
    assert await count(ClassTeacher) == 0


# --- refusals: one row at a time, the whole file waits ----------------------------------------------------------------

async def test_every_refusal_is_named_on_its_row_and_nothing_is_created(client):
    w = await world()  # existing: t.a@example.test, s.a@example.test; School B has admin.b@example.test
    rows = (
        "student,,Haddad,,,7A,7,",                                   # 2 missing first name
        "student,Ann,Nolast,,,7A,7,",                                 # 3 ok (control)
        "student,Bad,Email,not-an-email,,7A,7,",                      # 4 bad email
        "pupil,Wrong,Role,,,7A,7,",                                   # 5 unknown role
        "teacher,No,Email,,,7A,7,",                                   # 6 teacher needs an email
        "student,Dup,One,dup@example.test,,7A,7,",                    # 7 ok
        "student,Dup,Two,DUP@example.test,,7A,7,",                    # 8 email repeated in the file (capitals ignored)
        "student,Same,School,s.a@example.test,,7A,7,",                # 9 email used by an account of this school
        "student,Other,School,admin.b@example.test,,7A,7,",           # 10 email used by an account of ANOTHER school
        "student,No,Class,,,,,",                                      # 11 student without a class
        "student,New,Class,,,Brand New,,",                            # 12 new class without a grade
        "student,Bad,User,,x y!,7A,7,",                               # 13 bad username
        "student,User,One,,same.user,7A,7,",                          # 14 ok
        "student,User,Two,,Same.User,7A,7,",                          # 15 username repeated in the file
        "student,Short,Pass,,,7A,7,short",                            # 16 password under 10 characters
        "student,Grade,A,,,Mixed,5,",                                 # 17 ok
        "student,Grade,B,,,mixed,6,",                                 # 18 same new class, different grade
        "student,Form,Ula,,,=cmd,7,",                                 # 19 a class name that starts like a formula
    )
    before = await count(User)
    r = await preview(client, w, csv_bytes(*rows))
    assert r.status_code == 200 and r.json()["can_confirm"] is False
    p = problems(r)
    expect = {2: "missing_name", 4: "bad_email", 5: "unknown_role", 6: "email_required", 8: "email_duplicate", 9: "email_taken",
              10: "email_taken", 11: "student_no_class", 12: "class_needs_grade", 13: "bad_username", 15: "username_duplicate",
              16: "bad_password", 18: "class_grade_conflict", 19: "formula_start"}
    for n, code in expect.items():
        assert code in p[n], (n, p[n])
    for n in (3, 7, 14, 17):
        assert p[n] == [], (n, p[n])
    assert r.json()["errors"] == len(expect)
    c = await confirm(client, w, csv_bytes(*rows))
    assert c.status_code == 422 and c.json()["error_code"] == "import_has_errors"
    assert await count(User) == before and await count(Class) == 0  # all or nothing


async def test_a_username_that_is_someones_email_is_refused(client):
    w = await world()
    r = await preview(client, w, csv_bytes("student,Un,Used,,s.a@example.test,7A,7,"))
    assert "username_taken" in problems(r)[2]


async def test_something_taken_between_preview_and_confirm_creates_nothing(client):
    w = await world()
    data = csv_bytes(*GOOD)
    assert (await preview(client, w, data)).json()["can_confirm"] is True
    await make_user("student", email="lea.bernard@example.test", school=w.b)  # an account appears in the meantime
    before = (await count(User), await count(Class))
    c = await confirm(client, w, data)
    assert c.status_code == 422 and c.json()["error_code"] == "import_has_errors"
    assert (await count(User), await count(Class)) == before


async def test_a_database_conflict_during_confirm_rolls_everything_back(client, monkeypatch):
    """Even if the check passes, a conflict inside the transaction (a race) leaves nothing behind."""
    w = await world()
    real = roster_import.check_rows

    async def blind(session, school_id, raw, detailed=False):  # the check does not see the account created just after
        res = await real(session, school_id, raw, detailed)
        await make_user("student", email="lea.bernard@example.test", school=w.b)
        return res
    monkeypatch.setattr("app.api.school_import.ri.check_rows", blind)
    before = (await count(User), await count(Class))
    c = await confirm(client, w, csv_bytes(*GOOD))
    assert c.status_code == 409 and c.json()["error_code"] == "import_conflict"
    assert (await count(User) - 1, await count(Class)) == before  # only the account made by the "race" exists


# --- the file itself --------------------------------------------------------------------------------------------------

async def test_file_limits_and_types(client, monkeypatch):
    w = await world()
    many = csv_bytes(*[f"student,Kid{i},Num{i},,,7A,7," for i in range(2001)])
    r = await preview(client, w, many)
    assert r.status_code == 422 and r.json()["error_code"] == "import_too_many_rows"
    ok = csv_bytes(*[f"student,Kid{i},Num{i},,,7A,7," for i in range(2000)])
    assert (await preview(client, w, ok)).json()["total"] == 2000
    big = await preview(client, w, b"x" * (2 * 1024 * 1024 + 1))
    assert big.status_code == 413 and big.json()["error_code"] == "import_too_big"
    for name in ("people.xlsm", "people.xls", "people.txt", "people"):
        r = await preview(client, w, xlsx_bytes([("student", "A", "B", None, None, "7A", 7, None)]), name)
        assert r.status_code == 422 and r.json()["error_code"] == "import_file_type", name
    r = await preview(client, w, b"this is not a zip", "people.xlsx")
    assert r.status_code == 422 and r.json()["error_code"] == "import_unreadable"
    monkeypatch.setattr(roster_import, "MAX_UNZIPPED", 10)  # a file that expands to a huge size is refused
    r = await preview(client, w, xlsx_bytes([("student", "A", "B", None, None, "7A", 7, None)]), "people.xlsx")
    assert r.status_code == 422 and r.json()["error_code"] == "import_too_big"


async def test_missing_columns_and_empty_files_are_named(client):
    w = await world()
    r = await preview(client, w, b"role,first name\nstudent,Ann\n")
    assert r.status_code == 422 and r.json()["error_code"] == "import_missing_columns" and "last_name" in r.json()["detail"]
    r = await preview(client, w, HEAD.encode())
    assert r.status_code == 422 and r.json()["error_code"] == "import_empty"


async def test_csv_must_be_utf8_with_a_bom_accepted_and_semicolons_read(client):
    w = await world()
    latin = "role,first name,last name,email,username,class,grade,password\nstudent,Léa,Bernard,,,7A,7,\n".encode("latin-1")
    r = await preview(client, w, latin)
    assert r.status_code == 422 and r.json()["error_code"] == "import_csv_encoding" and "CSV UTF-8" in r.json()["detail"]
    r = await preview(client, w, csv_bytes("student,Léa,Bernard,,,7A,7,", bom=True))
    assert r.status_code == 200 and r.json()["rows"][0]["first_name"] == "Léa"
    semi = "rôle;prénom;nom;email;classe;niveau\nélève;Zoé;Dupont;;7A;7\nenseignant;Paul;Martin;paul@example.test;;\n".encode("utf-8")
    r = await preview(client, w, semi)
    assert r.status_code == 200 and [x["role"] for x in r.json()["rows"]] == ["student", "teacher"]
    assert r.json()["can_confirm"] is True


async def test_xlsx_with_accents_and_arabic_names_round_trips(client):
    w = await world()
    data = xlsx_bytes([("student", "Zoé", "Müller", None, None, "7أ", 7, None), ("teacher", "سامي", "علي", "sami@example.test", None, "7أ", None, None)])
    r = await confirm(client, w, data, "people.xlsx")
    assert r.status_code == 200, r.text
    async with AsyncSessionLocal() as s:
        assert (await s.execute(select(User.display_name).where(User.email == "sami@example.test"))).scalar_one() == "سامي علي"
        assert (await s.execute(select(Class.name).where(Class.school_id == w.a.id))).scalar_one() == "7أ"


async def test_a_cell_that_looks_like_a_formula_is_never_evaluated(client):
    w = await world()
    data = xlsx_bytes([("student", "=1+1", "Evil", None, None, "7A", 7, None), ("student", "Ok", "Kid", None, None, "7A", 7, "=1+1+1+1+1+1+1+1+1+1")])
    r = await preview(client, w, data, "people.xlsx")
    p = problems(r)
    assert "formula_start" in p[2] and p[3] == []  # a formula in a NAME is refused; in a password it is just text
    c = await confirm(client, w, xlsx_bytes([("student", "Ok", "Kid", None, None, "7A", 7, "=1+1+1+1+1+1+1+1+1+1")]), "people.xlsx")
    assert c.status_code == 200
    ws = load_workbook(io.BytesIO(c.content)).worksheets[0]
    assert ws["D2"].value == "=1+1+1+1+1+1+1+1+1+1"  # the exact text, not 10
    assert (await login(client, "ok.kid", "=1+1+1+1+1+1+1+1+1+1")).status_code == 200


# --- the password column ----------------------------------------------------------------------------------------------

async def test_given_passwords_are_text_trimmed_temporary_and_dates_are_refused(client):
    w = await world()
    data = xlsx_bytes([
        ("student", "Aa", "One", None, None, "7A", 7, "  spaced-pass-1  "),
        ("student", "Bb", "Two", None, None, "7A", 7, 123456789012),       # a whole number, general format
        ("student", "Cc", "Three", None, None, "7A", 7, datetime(2026, 1, 2)),  # Excel turned it into a date
        ("student", "Dd", "Four", None, None, "7A", 7, 12.5),
    ])
    r = await preview(client, w, data, "people.xlsx")
    p = problems(r)
    assert p[2] == [] and p[3] == [] and p[4] == ["password_date"] and p[5] == ["password_number"]
    ok = xlsx_bytes([("student", "Aa", "One", None, None, "7A", 7, "  spaced-pass-1  "),
                     ("student", "Bb", "Two", None, None, "7A", 7, 123456789012)])
    c = await confirm(client, w, ok, "people.xlsx")
    assert c.status_code == 200
    lg = await login(client, "aa.one", "spaced-pass-1")
    assert lg.status_code == 200
    async with AsyncSessionLocal() as s:  # temporary: it must be changed at first sign-in
        assert (await s.execute(select(User.must_change_password).where(User.username == "aa.one"))).scalar_one() is True
    assert (await login(client, "bb.two", "123456789012")).status_code == 200


async def test_leading_zeros_are_kept_for_text_and_for_zero_formatted_numbers(client):
    w = await world()
    from app import roster_import as ri
    data = xlsx_bytes([("student", "Zed", "One", None, None, "7A", 7, "0012345678"), ("student", "Zed", "Two", None, None, "7A", 7, 12345678)],
                      password_format="0000000000")
    rows = ri.read_file("p.xlsx", data)
    assert [r.cells["password"] for r in rows] == ["0012345678", "0012345678"]
    # In a CSV everything is text, so zeros stay.
    assert [r.cells["password"] for r in ri.read_file("p.csv", csv_bytes("student,Zed,One,,,7A,7, 0012345678 "))] == ["0012345678"]


async def test_rows_sharing_a_password_get_a_warning_that_does_not_block(client):
    w = await world()
    r = await preview(client, w, csv_bytes("student,Aa,One,,,7A,7,same-password-1", "student,Bb,Two,,,7A,7,same-password-1",
                                           "student,Cc,Three,,,7A,7,another-pass-9"))
    body = r.json()
    assert body["warnings"] == [{"code": "shared_password", "count": 2}] and body["can_confirm"] is True


# --- no password anywhere it should not be ----------------------------------------------------------------------------

async def test_no_password_in_logs_or_responses_except_the_logins_file(client, caplog):
    w = await world()
    secret = "very-secret-given-9"
    with caplog.at_level(logging.DEBUG):
        p = await preview(client, w, csv_bytes(f"student,Sec,Ret,,,7A,7,{secret}"))
        c = await confirm(client, w, csv_bytes(f"student,Sec,Ret,,,7A,7,{secret}"))
    assert secret not in p.text
    assert secret not in caplog.text
    ws = load_workbook(io.BytesIO(c.content)).worksheets[0]
    assert ws["D2"].value == secret  # the logins file is the one place it appears
    for lg in await client.get(f"/api/schools/{w.a.id}/people", headers=await hdr(client, "admin.a@example.test")), :
        assert secret not in lg.text
    async with AsyncSessionLocal() as s:  # not in any text column of the account
        u = (await s.execute(select(User).where(User.username == "sec.ret"))).scalar_one()
        assert secret not in repr({k: v for k, v in vars(u).items() if k != "_sa_instance_state"})


async def test_import_never_changes_an_existing_account(client):
    w = await world()
    r = await confirm(client, w, csv_bytes("student,Sam,Changed,s.a@example.test,,7A,7,"))
    assert r.status_code == 422
    async with AsyncSessionLocal() as s:
        u = (await s.execute(select(User).where(User.email == "s.a@example.test"))).scalar_one()
        assert u.display_name == "Sam Student"
    assert (await login(client, "s.a@example.test", PASSWORD)).status_code == 200


async def test_people_made_by_the_import_belong_only_to_the_importing_school(client):
    w = await world()
    assert (await confirm(client, w, csv_bytes(*GOOD))).status_code == 200
    async with AsyncSessionLocal() as s:
        mem = (await s.execute(select(Membership.school_id).join(User, User.id == Membership.user_id).where(User.email == "lea.bernard@example.test"))).scalars().all()
        assert mem == [w.a.id]
        assert await s.scalar(select(func.count()).select_from(Class).where(Class.school_id == w.b.id)) == 0


async def test_logins_file_is_xlsx_only_and_every_cell_is_a_text_cell(client):
    w = await world()
    r = await confirm(client, w, csv_bytes("student,Omar,Saleh,,,7A,7,=SUM(A1)xyz1234", "student,Dina,Saleh,,,7A,,-minus-pass-77",
                                           "teacher,Tara,Teach,tara@example.test,,7A,,"))
    assert r.status_code == 200
    assert r.headers["content-type"] == roster_import.XLSX_TYPE and r.headers["content-disposition"].endswith('.xlsx"')
    assert r.content.startswith(b"PK")  # a real .xlsx (zip), not text
    wb = load_workbook(io.BytesIO(r.content))
    assert len(wb.worksheets) == 1
    cells = [c for row in wb.worksheets[0].iter_rows() for c in row if c.value is not None]
    assert len(cells) == 5 * 4  # header + 3 people, 5 columns
    assert {c.data_type for c in cells} == {"s"}  # headers, names, sign-ins, passwords, classes: all text, none a formula
    # No other way to get the logins: there is no CSV route.
    for tail in ("logins", "logins.csv", "confirm.csv"):
        assert (await client.get(url(w.a, tail), headers=await hdr(client, "admin.a@example.test"))).status_code in (404, 405)


async def test_taken_email_and_username_read_the_same_for_every_school_but_the_owner_sees_why(client):
    w = await world()  # s.a@ is School A's student; admin.b@ is School B's admin
    nobody = await make_user("none", email="nobody@example.test")  # an account that belongs to no school
    rows = csv_bytes("student,Aa,One,s.a@example.test,,7A,7,", "student,Bb,Two,admin.b@example.test,,7A,7,",
                     "student,Cc,Three,nobody@example.test,,7A,7,")
    users = csv_bytes("student,Dd,Four,,s.a@example.test,7A,7,", "student,Ee,Five,,admin.b@example.test,7A,7,")
    admin = problems(await preview(client, w, rows))
    assert [admin[n] for n in (2, 3, 4)] == [["email_taken"]] * 3  # this school, another school, no school: one answer
    assert [problems(await preview(client, w, users))[n] for n in (2, 3)] == [["username_taken"]] * 2
    owner = problems(await preview(client, w, rows, who="owner@example.test"))
    assert [owner[n] for n in (2, 3, 4)] == [["email_taken_this_school"], ["email_taken_other_school"], ["email_taken_no_school"]]
    own_users = problems(await preview(client, w, users, who="owner@example.test"))
    assert own_users[2] == ["username_taken_this_school"] and own_users[3] == ["username_taken_other_school"]
    assert nobody.id  # (the account without a school exists)


# --- possible duplicates (students with no email) and usernames from any script ----------------------------------------

SAMPLE = (
    "student,Karim,Mansour,,,Import 7A,7,",
    "student,Léa,Fontaine,,,Import 7A,,",
    "student,ليلى,الحسن,,,Import 7B,7,",
    "student,Omar,Bakri,omar.bakri@example.test,,Import 7B,,",
    "teacher,Hana,Sabbagh,hana.sabbagh@example.test,,Import 7A,,",
)


async def test_reimporting_the_sample_flags_the_three_students_without_email(client):
    w = await world()
    assert (await confirm(client, w, csv_bytes(*SAMPLE))).status_code == 200
    again = csv_bytes("student,Karim,Mansour,,,Import 7A,,", "student,LÉA,fontaine,,,Import 7B,,", "student,ليلى,الحسن,,,Import 7A,,",
                      "student,Omar,Bakri,omar2.bakri@example.test,,Import 7B,,")
    r = await preview(client, w, again)
    rows = {x["row"]: x for x in r.json()["rows"]}
    assert r.json()["duplicates"] == 3 and r.json()["can_confirm"] is True  # a warning, not a block
    assert rows[2]["duplicate"] == {"name": "Karim Mansour", "class_name": "Import 7A", "row": None}
    assert rows[3]["duplicate"]["class_name"] == "Import 7A"      # accents and capitals ignored; shows where the existing one is
    assert rows[4]["duplicate"]["class_name"] == "Import 7B"      # Arabic names compared too
    assert rows[5]["duplicate"] is None                            # has an email: an email is its own identity
    # Creating needs the person to say they looked.
    before = await count(User)
    no = await confirm(client, w, again)
    assert no.status_code == 422 and no.json()["error_code"] == "import_needs_duplicate_ok" and await count(User) == before
    yes = await client.post(url(w.a, "confirm") + "?duplicates_ok=true", headers=await hdr(client, "admin.a@example.test"), files={"file": ("p.csv", again)})
    assert yes.status_code == 200 and await count(User) == before + 4


async def test_a_duplicate_inside_the_file_and_a_student_in_no_class_are_flagged(client):
    w = await world()  # Sam Student (s.a@) is in no class
    r = await preview(client, w, csv_bytes("student,Rima,Khoury,,,7A,7,", "student,rima,KHOURY,,,7B,7,", "student,Sam,Student,,,7A,,"))
    rows = {x["row"]: x for x in r.json()["rows"]}
    assert rows[2]["duplicate"] is None
    assert rows[3]["duplicate"] == {"name": "rima KHOURY", "class_name": "7A", "row": 2}
    assert rows[4]["duplicate"] == {"name": "Sam Student", "class_name": None, "row": None}
    assert r.json()["duplicates"] == 2 and r.json()["errors"] == 0
    # A file with no possible duplicate needs no tick.
    assert (await confirm(client, w, csv_bytes("student,Solo,Person,,,7A,7,"))).status_code == 200


async def test_usernames_are_latin_from_accents_and_arabic_and_the_preview_shows_them(client):
    w = await world()
    rows = ("student,Léa,Fontaine,,,7A,7,", "student,Zoë,Müller,,,7A,,", "student,ليلى,الحسن,,,7A,,", "student,محمد,العلي,,,7A,,",
            "student,François,Œuvre,,,7A,,")
    r = await preview(client, w, csv_bytes(*rows))
    made = [x["generated_username"] for x in r.json()["rows"]]
    assert made == ["lea.fontaine", "zoe.muller", "lyla.alhsn", "mhmd.alaly", "francois.oeuvre"]
    assert all(roster_import.usernames.valid(m) for m in made)
    c = await confirm(client, w, csv_bytes(*rows))  # the import makes exactly the names the preview showed
    sheet = list(load_workbook(io.BytesIO(c.content)).worksheets[0].iter_rows(values_only=True))[1:]
    assert [x[2] for x in sheet] == made


async def test_a_name_with_no_latin_letters_gets_student_and_four_digits_never_plain_student(client):
    w = await world()
    rows = ("student,李,明,,,7A,7,", "student,李,明华,,,7A,,", "student,Аня,Иванова,,,7A,,")  # Chinese, Chinese, Russian
    r = await preview(client, w, csv_bytes(*rows))
    made = [x["generated_username"] for x in r.json()["rows"]]
    import re
    assert all(re.fullmatch(r"student\d{4,}", m) for m in made) and len(set(made)) == 3 and "student" not in made
    c = await confirm(client, w, csv_bytes(*rows))
    assert c.status_code == 200, c.text
    sheet = list(load_workbook(io.BytesIO(c.content)).worksheets[0].iter_rows(values_only=True))[1:]
    assert [x[2] for x in sheet] == made  # the same names as the preview


def test_username_rules_unit():
    from app.usernames import base_username
    assert base_username("ليلى", "الحسن") == "lyla.alhsn"
    assert base_username("Léa", "") == "lea" and base_username("Éloïse", "D'Ávila") == "eloise.davila"
    a, b = base_username("李", "明", "k1"), base_username("李", "明", "k1")
    assert a == b and a.startswith("student") and len(a) == 11 and a != "student"
    assert base_username("李", "明").startswith("student")  # no salt: random digits
