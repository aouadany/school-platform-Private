import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { authErrorKey } from "../auth/errors";
import { useSchool } from "../schools/SchoolContext";
import { NoSchool } from "../schools/SchoolScoped";
import { api, type TeacherRow } from "../shared/api";

const CELL = { textAlign: "start", verticalAlign: "middle", padding: "8px 12px" } as const;

/** A coordinator's page: only the teachers a school admin assigned to them (name and email). Nothing else in the school is
 *  visible to a coordinator. Open a teacher's classes from here. */
export function MyTeachersPage() {
  const { t } = useTranslation();
  const { current } = useSchool();
  const [rows, setRows] = useState<TeacherRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!current) return;
    let live = true;
    api
      .myTeachers(current.id)
      .then((r) => live && (setRows(r), setError(null)))
      .catch((e) => live && setError(authErrorKey(e)));
    return () => {
      live = false;
    };
  }, [current]);

  if (!current) return <NoSchool />;
  return (
    <main style={{ maxInlineSize: 960, marginInline: "auto", padding: 24 }}>
      <h1>{t("myTeachers.title")}</h1>
      <p>{t("myTeachers.intro")}</p>
      {error && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(error)}</p>}
      {rows !== null && rows.length === 0 && <p>{t("myTeachers.none")}</p>}
      {rows !== null && rows.length > 0 && (
        <table style={{ inlineSize: "100%", borderCollapse: "collapse" }}>
          <thead>
            <tr>
              <th scope="col" style={CELL}>{t("myTeachers.name")}</th>
              <th scope="col" style={CELL}>{t("myTeachers.signIn")}</th>
              <th scope="col" style={CELL}>{t("classes.title")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td style={CELL}>{r.display_name}</td>
                <td style={CELL}>{r.email ?? r.username}</td>
                <td style={CELL}>
                  <Link to={`/classes?teacher=${r.id}`} aria-label={t("myTeachers.classesLink", { name: r.display_name })}>{t("classes.title")}</Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </main>
  );
}
