import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import {
  api, type AfterUntil, type Assignment, type ClassGroup, type GiveWindow, type Given, type RosterRow, type TeachingCourse,
} from "../shared/api";
import { Modal } from "../shared/Modal";
import { RowMenu } from "../shared/RowMenu";
import { CheckLine } from "../shared/CheckLine";
import { SpButton, SpSelect } from "../shared/primitives";
import { datesProblem, fromLocalInput, toLocalInput } from "./dates";
import { teachingErrorKey } from "./teachingErrors";

function when(iso: string, lang: string) {
  return new Date(iso).toLocaleString(lang, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

/** Who the row gives the course to, in words. */
function targetText(a: Assignment, t: (k: string, o?: Record<string, unknown>) => string) {
  if (a.target === "class") return t("teaching.give.wholeClass");
  if (a.target === "group") return t("teaching.give.groupNamed", { name: a.group_name ?? "" })
    + (a.group_archived ? ` (${t("groups.archivedBadge")})` : "");
  return t("teaching.give.studentNamed", { name: a.student_name ?? "" });
}

/** Group 7b: "Given to" on the course page: the classes, groups and students the course is given to, with their dates and
 *  what that means now (open / opens later / read only / closed: an icon AND a word, never colour alone). The author and
 *  co-editors give it to the classes they teach; a school admin to any class. */
export function GivePanel({ schoolId, course }: { schoolId: string; course: TeachingCourse }) {
  const { t, i18n } = useTranslation();
  const [given, setGiven] = useState<Given | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [giving, setGiving] = useState(false);
  const [changing, setChanging] = useState<Assignment | null>(null);
  const [taking, setTaking] = useState<Assignment | null>(null);

  const load = useCallback(() => {
    api.teaching.given(schoolId, course.id).then((g) => (setGiven(g), setError(null))).catch((e) => setError(teachingErrorKey(e)));
  }, [schoolId, course.id]);
  useEffect(load, [load]);

  async function act(run: () => Promise<Given>, done: string) {
    setError(null);
    try {
      setGiven(await run());
      setNotice(t(done));
      return true;
    } catch (e) {
      setError(teachingErrorKey(e));
      return false;
    }
  }

  const rows = given?.assignments ?? [];
  return (
    <section className="give-panel" aria-labelledby="given-title">
      <h2 id="given-title">{t("teaching.give.title")}</h2>
      {course.state !== "published" && <p><small>{t("teaching.give.notPublished")}</small></p>}
      {error && <p role="alert" className="error-text">{t(error)}</p>}
      <p role="status" aria-live="polite">{notice}</p>
      {given === null && !error && <p role="status">{t("common.loading")}</p>}
      {given !== null && rows.length === 0 && <p>{t("teaching.give.none")}</p>}
      {given !== null && rows.length > 0 && (
        <>
          <p>{t("teaching.give.reached", { count: given.reached })}</p>
          <div style={{ overflowX: "auto" }}>
            <table className="give-table">
              <thead>
                <tr>
                  <th scope="col">{t("teaching.give.class")}</th>
                  <th scope="col">{t("teaching.give.who")}</th>
                  <th scope="col">{t("teaching.give.dates")}</th>
                  <th scope="col">{t("teaching.give.now")}</th>
                  <th scope="col"><span className="visually-hidden">{t("teaching.give.actions")}</span></th>
                </tr>
              </thead>
              <tbody>
                {rows.map((a) => (
                  <tr key={a.id}>
                    <td>{a.class_name}{a.class_archived ? ` (${t("classes.archivedBadge")})` : ""}</td>
                    <td>{targetText(a, t)}</td>
                    <td>
                      {a.available_from || a.available_until ? (
                        <small>
                          {a.available_from && <>{t("teaching.give.fromShort", { date: when(a.available_from, i18n.language) })}<br /></>}
                          {a.available_until && t("teaching.give.untilShort", { date: when(a.available_until, i18n.language) })}
                          {a.available_until && <><br />{t(`teaching.give.after.${a.after_until}`)}</>}
                        </small>
                      ) : <small>{t("teaching.give.noDates")}</small>}
                    </td>
                    <td><span className={`state-tag give-${a.state}`}><span aria-hidden="true">{STATE_ICON[a.state]}</span> {t(`teaching.give.state.${a.state}`)}</span></td>
                    <td>
                      {a.can_change && (
                        <RowMenu label={t("teaching.give.menu")} ariaLabel={t("teaching.give.menuNamed", { who: `${a.class_name}, ${targetText(a, t)}` })}
                          items={[
                            { key: "dates", label: t("teaching.give.changeDates"), onSelect: () => setChanging(a) },
                            { key: "back", label: t("teaching.give.takeBack"), onSelect: () => setTaking(a) },
                          ]} />
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      {given?.warnings.map((w) => (
        <p key={w.content_course_id} role="note" className="give-warning">
          <span aria-hidden="true">⚠ </span>{t("teaching.give.noLicence", { missing: w.missing, total: w.total, title: w.title })}
        </p>
      ))}
      {course.can_edit && <SpButton onClick={() => setGiving(true)}>{t("teaching.give.button")}</SpButton>}

      {giving && (
        <GiveDialog schoolId={schoolId} courseId={course.id} onClose={() => setGiving(false)}
          done={(g) => (setGiven(g), setGiving(false), setNotice(t("teaching.give.done")))} />
      )}
      {changing && (
        <WindowDialog assignment={changing} onClose={() => (setChanging(null), setError(null))} error={error}
          save={(w) => act(() => api.teaching.changeGiven(schoolId, course.id, changing.id, w), "teaching.notice.saved")
            .then((ok) => ok && setChanging(null))} />
      )}
      {taking && (
        <Modal open onClose={() => setTaking(null)} title={t("teaching.give.takeBack")}
          footer={<>
            <SpButton variant="secondary" onClick={() => setTaking(null)}>{t("dialog.cancel")}</SpButton>
            <SpButton onClick={() => void act(() => api.teaching.takeBack(schoolId, course.id, taking.id), "teaching.give.takenBack")
              .then(() => setTaking(null))}>{t("teaching.give.takeBackYes")}</SpButton>
          </>}>
          <p>{t("teaching.give.takeBackText", { who: `${taking.class_name}, ${targetText(taking, t)}` })}</p>
        </Modal>
      )}
    </section>
  );
}

const STATE_ICON: Record<Assignment["state"], string> = { open: "●", upcoming: "◷", read_only: "◐", closed: "○" };

/** The dates of a target: from, until, and what happens after "until". */
function WindowFields({ idp, from, setFrom, until, setUntil, after, setAfter }: {
  idp: string; from: string; setFrom: (v: string) => void; until: string; setUntil: (v: string) => void;
  after: AfterUntil; setAfter: (v: AfterUntil) => void;
}) {
  const { t } = useTranslation();
  return (
    <>
      <div className="teaching-row">
        <div className="field">
          <label htmlFor={`${idp}-from`}>{t("teaching.give.from")}</label>
          <input id={`${idp}-from`} className="text-input" type="datetime-local" value={from} onChange={(e) => setFrom(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor={`${idp}-until`}>{t("teaching.give.until")}</label>
          <input id={`${idp}-until`} className="text-input" type="datetime-local" value={until} onChange={(e) => setUntil(e.target.value)} />
        </div>
      </div>
      <fieldset className="plain-fieldset">
        <legend>{t("teaching.give.afterLegend")}</legend>
        {(["read_only", "closed"] as const).map((v) => (
          <CheckLine key={v} type="radio" name={`${idp}-after`} value={v} checked={after === v} onChange={() => setAfter(v)}>
            {t(`teaching.give.afterChoice.${v}`)}
          </CheckLine>
        ))}
      </fieldset>
    </>
  );
}

function WindowDialog({ assignment, onClose, save, error }: {
  assignment: Assignment; onClose: () => void; save: (w: GiveWindow) => Promise<unknown>; error: string | null;
}) {
  const { t } = useTranslation();
  const [from, setFrom] = useState(toLocalInput(assignment.available_from));
  const [until, setUntil] = useState(toLocalInput(assignment.available_until));
  const [after, setAfter] = useState<AfterUntil>(assignment.after_until);
  const [problem, setProblem] = useState<string | null>(null);
  function go() {
    const p = datesProblem("window", from, until);
    setProblem(p);
    if (!p) void save({ available_from: fromLocalInput(from), available_until: fromLocalInput(until), after_until: after });
  }
  const shown = problem ?? error;
  return (
    <Modal open onClose={onClose} title={t("teaching.give.changeDates")}
      footer={<>
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton onClick={go}>{t("teaching.save")}</SpButton>
      </>}>
      <WindowFields idp="window" from={from} setFrom={setFrom} until={until} setUntil={setUntil} after={after} setAfter={setAfter} />
      {shown && <p role="alert" className="error-text">{t(shown)}</p>}
    </Modal>
  );
}

/** Give the course to ONE class: the whole class (live: newcomers get it), and / or groups (live), and / or chosen
 *  students; with dates. Giving it again to a target only changes its dates. */
function GiveDialog({ schoolId, courseId, onClose, done }: {
  schoolId: string; courseId: string; onClose: () => void; done: (g: Given) => void;
}) {
  const { t } = useTranslation();
  const [classes, setClasses] = useState<{ id: string; name: string }[] | null>(null);
  const [classId, setClassId] = useState("");
  const [groups, setGroups] = useState<ClassGroup[] | null>(null);
  const [students, setStudents] = useState<RosterRow[] | null>(null);
  const [whole, setWhole] = useState(true);
  const [pickedGroups, setPickedGroups] = useState<Set<string>>(new Set());
  const [pickedStudents, setPickedStudents] = useState<Set<string>>(new Set());
  const [from, setFrom] = useState("");
  const [until, setUntil] = useState("");
  const [after, setAfter] = useState<AfterUntil>("read_only");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.teaching.giveClasses(schoolId, courseId).then((c) => {
      setClasses(c);
      if (c.length) setClassId(c[0].id);
    }).catch((e) => setError(teachingErrorKey(e)));
  }, [schoolId, courseId]);

  useEffect(() => {
    setGroups(null);
    setStudents(null);
    setPickedGroups(new Set());
    setPickedStudents(new Set());
    if (!classId) return;
    let live = true;
    api.groups.list(schoolId, classId).then((g) => live && setGroups(g)).catch(() => live && setGroups([]));
    api.classes.get(schoolId, classId).then((c) => live && setStudents(c.students ?? [])).catch(() => live && setStudents([]));
    return () => {
      live = false;
    };
  }, [schoolId, classId]);

  function toggle(set: Set<string>, id: string, on: boolean) {
    const next = new Set(set);
    if (on) next.add(id); else next.delete(id);
    return next;
  }

  async function go() {
    const p = datesProblem("give", from, until);
    if (p) return setError(p);
    if (!whole && pickedGroups.size === 0 && pickedStudents.size === 0) return setError("teaching.give.chooseSomeone");
    setBusy(true);
    setError(null);
    try {
      done(await api.teaching.give(schoolId, courseId, {
        class_id: classId, whole_class: whole, group_ids: whole ? [] : [...pickedGroups], student_ids: whole ? [] : [...pickedStudents],
        available_from: fromLocalInput(from), available_until: fromLocalInput(until), after_until: after,
      }));
    } catch (e) {
      setError(teachingErrorKey(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal open onClose={onClose} title={t("teaching.give.button")}
      footer={<>
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton disabled={busy || !classId} onClick={() => void go()}>{t("teaching.give.save")}</SpButton>
      </>}>
      {classes === null && !error && <p role="status">{t("common.loading")}</p>}
      {classes !== null && classes.length === 0 && <p>{t("teaching.give.noClasses")}</p>}
      {classes !== null && classes.length > 0 && (
        <>
          <div className="field">
            <label htmlFor="give-class">{t("teaching.give.class")}</label>
            <SpSelect id="give-class" value={classId} onChange={(e) => setClassId(e.target.value)}>
              {classes.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </SpSelect>
          </div>
          <CheckLine checked={whole} onChange={setWhole}>{t("teaching.give.wholeClassLive")}</CheckLine>
          {!whole && (
            <>
              <fieldset className="plain-fieldset">
                <legend>{t("teaching.give.groupsLegend")}</legend>
                {groups === null ? <p role="status">{t("common.loading")}</p> : groups.length === 0 ? <p><small>{t("teaching.give.noGroups")}</small></p>
                  : groups.map((g) => (
                    <CheckLine key={g.id} checked={pickedGroups.has(g.id)} onChange={(on) => setPickedGroups((s) => toggle(s, g.id, on))}>
                      {g.name} <small>({t("groups.memberCount", { count: g.members.length })})</small>
                    </CheckLine>
                  ))}
              </fieldset>
              <fieldset className="plain-fieldset">
                <legend>{t("teaching.give.studentsLegend")}</legend>
                {students === null ? <p role="status">{t("common.loading")}</p> : students.length === 0 ? <p><small>{t("classes.detail.noStudents")}</small></p>
                  : students.map((s) => (
                    <CheckLine key={s.id} checked={pickedStudents.has(s.id)} onChange={(on) => setPickedStudents((x) => toggle(x, s.id, on))}>
                      {s.display_name}
                    </CheckLine>
                  ))}
              </fieldset>
            </>
          )}
          <WindowFields idp="give" from={from} setFrom={setFrom} until={until} setUntil={setUntil} after={after} setAfter={setAfter} />
          <p><small>{t("teaching.give.help")}</small></p>
        </>
      )}
      {error && <p role="alert" className="error-text">{t(error)}</p>}
    </Modal>
  );
}
