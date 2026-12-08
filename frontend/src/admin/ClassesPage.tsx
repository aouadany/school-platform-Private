import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";

import { useSchool } from "../schools/SchoolContext";
import { NoSchool } from "../schools/SchoolScoped";
import { api, peopleApi, type ClassRow, type TeacherRow } from "../shared/api";
import { SpBadge, SpButton, SpCard, SpInput } from "../shared/primitives";
import { classErrorKey } from "./classErrors";

const CELL = { textAlign: "start", verticalAlign: "middle", padding: "8px 12px" } as const;

/** Classes of the selected school for a school admin, a teacher or a coordinator. Admin: all classes, creates any class
 *  and names its teachers. Teacher: their classes, creates their own. Coordinator: the classes of their assigned
 *  teachers, read only. `?teacher=<id>` narrows the list to one teacher (the link on "My teachers"). */
export function ClassesPage() {
  const { t } = useTranslation();
  const { current, myRoles } = useSchool();
  const [params, setParams] = useSearchParams();
  const teacherId = params.get("teacher") ?? undefined;
  const isAdmin = myRoles.includes("school_admin");
  const canCreate = isAdmin || myRoles.includes("teacher");
  const coordinatorOnly = !isAdmin && !myRoles.includes("teacher") && myRoles.includes("coordinator");
  const [rows, setRows] = useState<ClassRow[]>([]);
  const [showArchived, setShowArchived] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({ name: "", grade: "", subject: "" });
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [teachers, setTeachers] = useState<TeacherRow[]>([]);
  const schoolId = current?.id;

  const load = useCallback(async () => {
    if (!schoolId) return;
    try {
      setRows(await api.classes.list(schoolId, { archived: showArchived, teacherId }));
      setError(null);
    } catch (e) {
      setError(classErrorKey(e));
    }
  }, [schoolId, showArchived, teacherId]);
  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!schoolId || !isAdmin) return;
    peopleApi(schoolId).list("", "teacher").then((r) => setTeachers(r.map((u) => ({
      id: u.id, display_name: u.display_name, email: u.email, username: u.username })))).catch(() => setTeachers([]));
  }, [schoolId, isAdmin]);

  async function create(e: FormEvent) {
    e.preventDefault();
    if (!schoolId || !form.name.trim()) return;
    setError(null);
    try {
      await api.classes.create(schoolId, {
        name: form.name.trim(), grade: form.grade.trim() || null, subject: form.subject.trim() || null,
        ...(isAdmin ? { teacher_ids: [...chosen] } : {}),
      });
      setForm({ name: "", grade: "", subject: "" });
      setChosen(new Set());
      await load();
    } catch (err) {
      setError(classErrorKey(err));
    }
  }

  if (!current) return <NoSchool />; // the owner's "All people": classes belong to one school

  const filterName = teacherId ? rows.flatMap((r) => r.teachers).find((x) => x.id === teacherId)?.display_name : undefined;

  return (
    <main style={{ maxInlineSize: 1000, marginInline: "auto", padding: 24 }}>
      <h1>{t("classes.title")}</h1>
      <p>{coordinatorOnly ? t("classes.introCoordinator") : t("classes.intro")}</p>
      {canCreate && (
        <SpCard>
          <h2>{t("classes.create")}</h2>
          <form onSubmit={create}>
            <div className="field">
              <label htmlFor="cls-name">{t("classes.name")}</label>
              <SpInput id="cls-name" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            </div>
            <div className="field">
              <label htmlFor="cls-grade">{t("classes.grade")}</label>
              <SpInput id="cls-grade" value={form.grade} onChange={(e) => setForm({ ...form, grade: e.target.value })} />
            </div>
            <div className="field">
              <label htmlFor="cls-subject">{t("classes.subject")}</label>
              <SpInput id="cls-subject" value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} />
            </div>
            {isAdmin ? (
              <fieldset style={{ border: 0, padding: 0, margin: 0 }}>
                <legend>{t("classes.createTeachers")}</legend>
                {teachers.map((x) => (
                  <label key={x.id} htmlFor={`new-teacher-${x.id}`} style={{ display: "block", marginBlock: 4 }}>
                    <input id={`new-teacher-${x.id}`} type="checkbox" checked={chosen.has(x.id)}
                      onChange={(e) => setChosen((prev) => {
                        const next = new Set(prev);
                        if (e.target.checked) next.add(x.id); else next.delete(x.id);
                        return next;
                      })} />{" "}
                    {x.display_name}
                  </label>
                ))}
              </fieldset>
            ) : (
              <p>{t("classes.createOwn")}</p>
            )}
            <SpButton type="submit" disabled={!form.name.trim()}>{t("classes.createSubmit")}</SpButton>
          </form>
        </SpCard>
      )}
      {error && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(error)}</p>}
      {teacherId && (
        <p>
          {filterName ? t("classes.filteredBy", { name: filterName }) : null}{" "}
          <SpButton variant="tertiary" onClick={() => setParams({})}>{t("classes.clearFilter")}</SpButton>
        </p>
      )}
      {!coordinatorOnly && (
        <div className="field">
          <input id="cls-archived" type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} />{" "}
          <label htmlFor="cls-archived">{t("classes.showArchived")}</label>
        </div>
      )}
      {rows.length === 0 ? (
        <p>{t("classes.none")}</p>
      ) : (
        <div style={{ overflowX: "auto" }}>
          <table style={{ inlineSize: "100%", borderCollapse: "collapse" }}>
            <thead>
              <tr>
                <th scope="col" style={CELL}>{t("classes.name")}</th>
                <th scope="col" style={CELL}>{t("classes.grade")}</th>
                <th scope="col" style={CELL}>{t("classes.teachers")}</th>
                <th scope="col" style={CELL}>{t("classes.students")}</th>
                <th scope="col" style={CELL}>{t("classes.status")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((c) => (
                <tr key={c.id}>
                  <td style={CELL}>
                    <Link to={`/classes/${c.id}`} aria-label={t("classes.openNamed", { name: c.name })}>{c.name}</Link>
                    {c.subject && <div><small>{c.subject}</small></div>}
                    {(c.pending_count ?? 0) > 0 && (
                      <div><SpBadge tone="warning">{t("joins.waitingBadge", { count: c.pending_count })}</SpBadge></div>
                    )}
                  </td>
                  <td style={CELL}>{c.grade ?? ""}</td>
                  <td style={CELL}>{c.teachers.length ? c.teachers.map((x) => x.display_name).join(", ") : t("classes.noTeachers")}</td>
                  <td style={CELL}>{c.student_count}</td>
                  <td style={CELL}>
                    <SpBadge tone={c.archived ? "neutral" : "success"}>{c.archived ? t("classes.archivedBadge") : t("classes.activeBadge")}</SpBadge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </main>
  );
}
