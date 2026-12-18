import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";

import { useSchool } from "../schools/SchoolContext";
import { NoSchool } from "../schools/SchoolScoped";
import { api, peopleApi, type ClassDetail, type StudentChoice, type TeacherRow } from "../shared/api";
import { Modal } from "../shared/Modal";
import { SpBadge, SpButton, SpCard, SpInput } from "../shared/primitives";
import { classErrorKey } from "./classErrors";
import { ClassGroups } from "./ClassGroups";
import { ClassJoins } from "./ClassJoins";
import { ResetStudentPassword } from "./ResetStudentPassword";

const CELL = { textAlign: "start", verticalAlign: "middle", padding: "8px 12px" } as const;

/** One class: details and archive (admin, or a teacher of the class), the teachers (admin), the students (add and remove
 *  for admin and the class's teachers), Reset password (teacher, coordinator, admin). A student sees only the class and
 *  its teachers; a coordinator sees everything read-only except the reset. */
export function ClassPage() {
  const { t } = useTranslation();
  const { id = "" } = useParams();
  const { current, myRoles } = useSchool();
  const schoolId = current?.id;
  const isAdmin = myRoles.includes("school_admin");
  // Where "back" goes: staff to the Classes list, a student (who has no such page) to My classes. Decided by role, so the
  // loading and error states below send a student to the right place too.
  const backTo = isAdmin || myRoles.includes("teacher") || myRoles.includes("coordinator") ? "/classes" : "/my-classes";
  const backKey = backTo === "/classes" ? "classes.detail.back" : "classes.detail.backMine";
  const [cls, setCls] = useState<ClassDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [form, setForm] = useState({ name: "", grade: "", subject: "" });
  const [resetting, setResetting] = useState<{ id: string; display_name: string } | null>(null);
  const [query, setQuery] = useState("");
  const [found, setFound] = useState<StudentChoice[] | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [tooShort, setTooShort] = useState(false);
  const [picking, setPicking] = useState(false);
  const [allTeachers, setAllTeachers] = useState<TeacherRow[]>([]);
  const [chosen, setChosen] = useState<Set<string>>(new Set());

  const show = useCallback((c: ClassDetail) => {
    setCls(c);
    setForm({ name: c.name, grade: c.grade ?? "", subject: c.subject ?? "" });
  }, []);

  useEffect(() => {
    if (!schoolId) return;
    let live = true;
    setCls(null);
    api.classes.get(schoolId, id).then((c) => live && (show(c), setError(null))).catch((e) => live && setError(classErrorKey(e)));
    return () => {
      live = false;
    };
  }, [schoolId, id, show]);

  async function act(run: () => Promise<ClassDetail>, after?: (c: ClassDetail) => void) {
    setError(null);
    setSaved(false);
    try {
      const c = await run();
      show(c);
      after?.(c);
    } catch (e) {
      setError(classErrorKey(e));
    }
  }

  async function search(e: FormEvent) {
    e.preventDefault();
    if (!schoolId) return;
    setNotice(null);
    if (query.trim().length < 2) {
      setFound(null);
      setTooShort(true);
      return;
    }
    setTooShort(false);
    try {
      setFound(await api.classes.findStudents(schoolId, id, query.trim()));
    } catch (err) {
      setError(classErrorKey(err));
    }
  }

  async function openTeachers() {
    if (!schoolId || !cls) return;
    const list = await peopleApi(schoolId).list("", "teacher").catch(() => []);
    setAllTeachers(list.map((u) => ({ id: u.id, display_name: u.display_name, email: u.email, username: u.username })));
    setChosen(new Set(cls.teachers.map((x) => x.id)));
    setPicking(true);
  }

  if (!current) return <NoSchool />;
  if (!cls) {
    return (
      <main style={{ maxInlineSize: 1000, marginInline: "auto", padding: 24 }}>
        <p><Link to={backTo}>{t(backKey)}</Link></p>
        {error ? <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(error)}</p> : <p role="status">{t("common.loading")}</p>}
      </main>
    );
  }
  const sid = current.id;
  const students = cls.students;
  return (
    <main style={{ maxInlineSize: 1000, marginInline: "auto", padding: 24 }}>
      <p><Link to={backTo}>{t(backKey)}</Link></p>
      <h1>{cls.name} {cls.archived && <SpBadge tone="neutral">{t("classes.archivedBadge")}</SpBadge>}</h1>
      <p>
        {[cls.grade, cls.subject].filter(Boolean).join(" · ")}
        {cls.grade || cls.subject ? " — " : ""}
        {t("classes.teachers")}: {cls.teachers.length ? cls.teachers.map((x) => x.display_name).join(", ") : t("classes.noTeachers")}
      </p>
      {cls.licensed_for && cls.licensed_for.length > 0 && (
        <p>
          {t("classes.detail.licensedFor")}{" "}
          {cls.licensed_for.map((c) => (c.waiting > 0 ? t("classes.detail.licensedWaiting", { title: c.title, count: c.waiting }) : c.title)).join(", ")}
        </p>
      )}
      {students !== null && <p><Link to={`/classes/${cls.id}/progress`}>{t("classProgress.link")}</Link></p>}
      {error && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(error)}</p>}
      {cls.archived && <p role="status">{t("classes.detail.archivedNote")}</p>}
      {cls.my_groups && cls.my_groups.length > 0 && <p>{t("groups.mine", { names: cls.my_groups.join(", ") })}</p>}

      {cls.can_edit && (
        <SpCard>
          <h2>{t("classes.detail.edit")}</h2>
          <form onSubmit={(e) => { e.preventDefault(); void act(() => api.classes.edit(sid, id, {
            name: form.name.trim(), grade: form.grade.trim() || null, subject: form.subject.trim() || null }), () => setSaved(true)); }}>
            <div className="field">
              <label htmlFor="cd-name">{t("classes.name")}</label>
              <SpInput id="cd-name" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            </div>
            <div className="field">
              <label htmlFor="cd-grade">{t("classes.grade")}</label>
              <SpInput id="cd-grade" value={form.grade} onChange={(e) => setForm({ ...form, grade: e.target.value })} />
            </div>
            <div className="field">
              <label htmlFor="cd-subject">{t("classes.subject")}</label>
              <SpInput id="cd-subject" value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} />
            </div>
            {saved && <p role="status">{t("classes.detail.saved")}</p>}
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <SpButton type="submit" disabled={!form.name.trim()}>{t("classes.detail.save")}</SpButton>
              <SpButton type="button" variant="secondary" onClick={() => act(() => api.classes.edit(sid, id, { archived: !cls.archived }))}>
                {cls.archived ? t("classes.detail.unarchive") : t("classes.detail.archive")}
              </SpButton>
              {isAdmin && <SpButton type="button" variant="secondary" onClick={openTeachers}>{t("classes.detail.setTeachers")}</SpButton>}
            </div>
          </form>
        </SpCard>
      )}

      {students !== null && (
        <>
          <h2>{t("classes.detail.studentsTitle")} ({cls.student_count})</h2>
          {students.length === 0 ? (
            <p>{t("classes.detail.noStudents")}</p>
          ) : (
            <div style={{ overflowX: "auto" }}>
              <table style={{ inlineSize: "100%", borderCollapse: "collapse" }}>
                <thead>
                  <tr>
                    <th scope="col" style={CELL}>{t("admin.users.name")}</th>
                    <th scope="col" style={CELL}>{t("classes.detail.signIn")}</th>
                    <th scope="col" style={CELL}>{t("classes.detail.actions")}</th>
                  </tr>
                </thead>
                <tbody>
                  {students.map((s) => (
                    <tr key={s.id}>
                      <td style={CELL}>{s.display_name}</td>
                      <td style={CELL}>{s.email ?? s.username}</td>
                      <td style={CELL}>
                        {s.can_reset && (
                          <SpButton variant="tertiary" onClick={() => setResetting({ id: s.id, display_name: s.display_name })}
                            aria-label={t("classes.detail.resetNamed", { name: s.display_name })}>
                            {t("admin.users.reset")}
                          </SpButton>
                        )}
                        {cls.can_edit && (
                          <SpButton variant="tertiary" onClick={() => act(() => api.classes.removeStudent(sid, id, s.id))}
                            aria-label={t("classes.detail.removeNamed", { name: s.display_name })}>
                            {t("classes.detail.remove")}
                          </SpButton>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}

      {students !== null && (
        <SpCard>
          <ClassGroups key={students.map((x) => x.id).join()} schoolId={sid} classId={id} students={students} canEdit={cls.can_edit && !cls.archived} />
        </SpCard>
      )}

      {cls.can_edit && !cls.archived && (
        <SpCard>
          <h2>{t("classes.detail.add")}</h2>
          <form onSubmit={search}>
            <div className="field">
              <label htmlFor="cd-find">{t("classes.detail.addSearch")}</label>
              <SpInput id="cd-find" value={query} onChange={(e) => setQuery(e.target.value)} aria-describedby="cd-find-hint" />
              <small id="cd-find-hint">{t("classes.detail.addHint")}</small>
            </div>
            <SpButton type="submit">{t("admin.users.search")}</SpButton>
          </form>
          {notice && <p role="status">{notice}</p>}
          {tooShort && <p role="status">{t("classes.detail.minLetters")}</p>}
          {found !== null && (found.length === 0 ? <p>{t("classes.detail.noMatch")}</p> : (
            <ul>
              {found.map((s) => (
                <li key={s.id}>
                  {s.display_name}{s.username ? ` (${s.username})` : ""}{" "}
                  <SpButton variant="tertiary" aria-label={t("classes.detail.addNamed", { name: s.display_name })}
                    onClick={() => act(() => api.classes.addStudents(sid, id, [s.id]), (after) => {
                      setFound((prev) => (prev ?? []).filter((x) => x.id !== s.id));
                      // 5d: the class is licensed but no seat was free, so the student joined the waiting line.
                      const before = new Map((cls.licensed_for ?? []).map((c) => [c.course_id, c.waiting]));
                      const full = (after.licensed_for ?? []).filter((c) => c.waiting > (before.get(c.course_id) ?? 0)).map((c) => c.title);
                      setNotice(t("classes.detail.added", { name: s.display_name })
                        + (full.length ? ` ${t("classes.detail.addedWaiting", { name: s.display_name, courses: full.join(", ") })}` : ""));
                    })}>
                    {t("admin.roles.addSubmit")}
                  </SpButton>
                </li>
              ))}
            </ul>
          ))}
        </SpCard>
      )}

      {cls.can_edit && (
        <ClassJoins schoolId={sid} classId={id} archived={cls.archived}
          onChanged={() => void api.classes.get(sid, id).then(show).catch((e) => setError(classErrorKey(e)))} />
      )}

      <ResetStudentPassword person={resetting} onClose={() => setResetting(null)}
        reset={(studentId, pw) => api.classes.resetPassword(sid, id, studentId, pw)} />
      <Modal
        open={picking}
        onClose={() => setPicking(false)}
        title={t("classes.detail.teachersTitle", { name: cls.name })}
        footer={<SpButton variant="secondary" onClick={() => setPicking(false)}>{t("dialog.cancel")}</SpButton>}
      >
        {allTeachers.length === 0 ? <p>{t("classes.detail.noTeachersInSchool")}</p> : (
          <fieldset style={{ border: 0, padding: 0, margin: 0 }}>
            <legend>{t("classes.detail.teachersLegend")}</legend>
            {allTeachers.map((x) => (
              <label key={x.id} htmlFor={`ct-${x.id}`} style={{ display: "block", marginBlock: 6 }}>
                <input id={`ct-${x.id}`} type="checkbox" checked={chosen.has(x.id)}
                  onChange={(e) => setChosen((prev) => {
                    const next = new Set(prev);
                    if (e.target.checked) next.add(x.id); else next.delete(x.id);
                    return next;
                  })} />{" "}
                {x.display_name}
              </label>
            ))}
          </fieldset>
        )}
        <SpButton onClick={() => act(() => api.classes.setTeachers(sid, id, [...chosen]), () => setPicking(false))}>
          {t("classes.detail.save")}
        </SpButton>
      </Modal>
    </main>
  );
}
