"""Group 6c: rebuilding the progress tables from the LRS (app/rebuild_progress.py). The LRS is the fake of test_tracking
(oldest first, paged with "more", like SQL LRS). Invented people and courses."""
from sqlalchemy import delete, select

from app import rebuild_progress
from app.db import AsyncSessionLocal
from app.models import Cmi5Registration, ProgressAu, ProgressCourse

from .test_licences import give, grant
from .test_my_courses import open_, setup
from .test_tracking import Lesson, content, fake_lrs  # noqa: F401  (fixtures)


async def finished_student(client, content, w, verbs=("initialized", "completed", "terminated")):
    sam = w["s"][0]
    await grant(client, w)
    await give(client, w, sam)
    lesson = await Lesson(content, (await open_(client, w, sam)).json()["url"]).start()
    sid = next(iter((await lesson.launch_data())["contextTemplate"]["extensions"].values()))
    for verb in verbs:
        assert (await lesson.send(lesson.st(verb, sid))).status_code == 200
    async with AsyncSessionLocal() as s:
        return (await s.execute(select(Cmi5Registration))).scalar_one().id


async def course_row(reg_id):
    async with AsyncSessionLocal() as s:
        pc = await s.get(ProgressCourse, reg_id)
        return (pc.status, pc.aus_satisfied, pc.aus_counted, pc.seconds_spent)


async def spoil(reg_id):
    """The progress tables lost (or never got) what the LRS holds."""
    async with AsyncSessionLocal() as s:
        await s.execute(delete(ProgressAu).where(ProgressAu.registration_id == reg_id))
        pc = await s.get(ProgressCourse, reg_id)
        pc.status, pc.aus_satisfied, pc.seconds_spent, pc.satisfied_at = "not_started", 0, 0, None
        await s.commit()


async def test_dry_run_changes_nothing_and_apply_rebuilds(client, content, fake_lrs, capsys):
    w = await setup()
    reg = await finished_student(client, content, w)
    good = await course_row(reg)
    assert good == ("completed", 1, 1, 65)
    await spoil(reg)
    sent_before = len(fake_lrs.statements)
    assert await rebuild_progress.main([]) == 0
    out = capsys.readouterr().out
    assert "CHANGED" in out and "DRY RUN" in out and "would change" in out
    assert "Student" not in out and "@" not in out  # ids only, never a name or email
    assert await course_row(reg) == ("not_started", 0, 1, 0)  # rolled back
    assert await rebuild_progress.main(["--registration", str(reg), "--apply"]) == 0
    assert "WRITTEN" in capsys.readouterr().out
    assert await course_row(reg) == good
    async with AsyncSessionLocal() as s:
        pa = (await s.execute(select(ProgressAu))).scalar_one()
        pc = await s.get(ProgressCourse, reg)
    assert pa.completed_at and pa.satisfied_at and pc.satisfied_at
    assert len(fake_lrs.statements) == sent_before  # the tool sends nothing to the LRS
    # a second run finds nothing to change
    assert await rebuild_progress.main(["--course", str(w["course"].id)]) == 0
    assert "0 would change" in capsys.readouterr().out


async def test_long_histories_are_read_page_by_page(client, content, fake_lrs, monkeypatch):
    monkeypatch.setattr(rebuild_progress, "PAGE", 2)
    w = await setup()
    reg = await finished_student(client, content, w)
    await spoil(reg)
    async with AsyncSessionLocal() as s:
        assert len(await rebuild_progress.statements_of(reg)) == len(
            [x for x in fake_lrs.statements if x["context"]["registration"] == str(reg)]) >= 5
        await rebuild_progress.rebuild(s, registration_id=reg)
        await s.commit()
    assert await course_row(reg) == ("completed", 1, 1, 65)


async def test_in_progress_stays_in_progress_and_lrs_down_changes_nothing(client, content, fake_lrs, capsys):
    w = await setup()
    reg = await finished_student(client, content, w, verbs=("initialized",))
    assert await course_row(reg) == ("in_progress", 0, 1, 0)
    async with AsyncSessionLocal() as s:
        [r] = await rebuild_progress.rebuild(s, registration_id=reg)
        await s.rollback()
    assert not r.changed and r.after == ("in_progress", 0, 1, 0)
    await spoil(reg)
    fake_lrs.down = True
    assert await rebuild_progress.main(["--apply"]) == 2
    assert "Nothing changed" in capsys.readouterr().out
    assert await course_row(reg) == ("not_started", 0, 1, 0)
