import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";

import { useSchool } from "../schools/SchoolContext";
import { api, type ClassProgress, type ProgressCell } from "../shared/api";
import { ProgressBadge } from "../shared/ProgressBadge";
import { classErrorKey } from "./classErrors";

function Cell({ c }: { c: ProgressCell }) {
  const { t, i18n } = useTranslation();
  const licence = c.licence === "live" ? null : t(`classProgress.licence.${c.licence}`);
  if (!c.opened) {
    return <>{licence ?? <ProgressBadge status="not_started" />}</>;
  }
  return (
    <span style={{ display: "inline-flex", flexDirection: "column", gap: 2, alignItems: "flex-start" }}>
      <ProgressBadge status={c.status} />
      <small>{t("classProgress.done", { done: c.aus_satisfied, total: c.aus_counted, minutes: Math.round(c.seconds_spent / 60) })}</small>
      {c.last_at && (
        <small>{t("classProgress.last", { date: new Date(c.last_at).toLocaleDateString(i18n.language, { day: "numeric", month: "short" }) })}</small>
      )}
      {licence && <small>{licence}</small>}
    </span>
  );
}

/** Group 6c: the Progress table of one class, for the people who see its students (school admin, its teachers, the
 *  coordinators of its teachers). One row per student, one column per course; real progress only. A real table with
 *  row and column headers, in a box that scrolls sideways (reachable with the keyboard) on a narrow screen. */
export function ClassProgressPage() {
  const { t } = useTranslation();
  const { id = "" } = useParams();
  const { current } = useSchool();
  const [data, setData] = useState<ClassProgress | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!current) return;
    let live = true;
    api.classes.progress(current.id, id).then((r) => live && (setData(r), setError(null))).catch((e) => live && setError(classErrorKey(e)));
    return () => {
      live = false;
    };
  }, [current, id]);

  return (
    <main style={{ maxInlineSize: 1200, marginInline: "auto", padding: 24 }}>
      <p><Link to={`/classes/${id}`}>{t("classProgress.back")}</Link></p>
      <h1>{data ? t("classProgress.title", { name: data.class_name }) : t("classProgress.link")}</h1>
      <p>{t("classProgress.intro")}</p>
      {error && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(error)}</p>}
      {!data && !error && <p role="status">{t("common.loading")}</p>}
      {data && data.students.length === 0 && <p>{t("classProgress.noStudents")}</p>}
      {data && data.students.length > 0 && data.courses.length === 0 && <p>{t("classProgress.noCourses")}</p>}
      {data && data.students.length > 0 && data.courses.length > 0 && (
        <div role="region" aria-label={t("classProgress.tableLabel")} tabIndex={0} style={{ overflowX: "auto" }}>
          <table style={{ borderCollapse: "collapse", minInlineSize: "100%" }}>
            <caption style={{ textAlign: "start", paddingBlockEnd: 8 }}>
              {t("classProgress.caption", { students: data.students.length, courses: data.courses.length })}
            </caption>
            <thead>
              <tr>
                <th scope="col" style={th}>{t("classProgress.student")}</th>
                {data.courses.map((c) => (
                  <th key={c.course_id} scope="col" style={th}>{c.title}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.students.map((r) => (
                <tr key={r.student_id}>
                  <th scope="row" style={{ ...td, textAlign: "start", fontWeight: 600 }}>{r.display_name}</th>
                  {r.cells.map((c) => (
                    <td key={c.course_id} style={td}><Cell c={c} /></td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </main>
  );
}

const th = { textAlign: "start" as const, padding: "8px 12px", borderBlockEnd: "2px solid var(--sp-border)", verticalAlign: "bottom" as const };
const td = { padding: "8px 12px", borderBlockEnd: "1px solid var(--sp-border)", verticalAlign: "top" as const };
