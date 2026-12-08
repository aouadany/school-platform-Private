import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { classErrorKey } from "../admin/classErrors";
import { useSchool } from "../schools/SchoolContext";
import { api, type ClassRow } from "../shared/api";

/** A student's classes (active, not archived) with their teachers. Never the other students. */
export function MyClassesPage() {
  const { t } = useTranslation();
  const { current } = useSchool();
  const [rows, setRows] = useState<ClassRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!current) return;
    let live = true;
    api.classes.list(current.id).then((r) => live && (setRows(r), setError(null))).catch((e) => live && setError(classErrorKey(e)));
    return () => {
      live = false;
    };
  }, [current]);
  return (
    <main style={{ maxInlineSize: 800, marginInline: "auto", padding: 24 }}>
      <h1>{t("classes.mine.title")}</h1>
      <p>{t("classes.mine.intro")}</p>
      <p><Link to="/join">{t("nav.join")}</Link></p>
      {error && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(error)}</p>}
      {rows !== null && rows.length === 0 && <p>{t("classes.mine.none")}</p>}
      <ul>
        {(rows ?? []).map((c) => (
          <li key={c.id}>
            <Link to={`/classes/${c.id}`} aria-label={t("classes.openNamed", { name: c.name })}>{c.name}</Link>
            {" — "}
            {c.teachers.length ? c.teachers.map((x) => x.display_name).join(", ") : t("classes.noTeachers")}
          </li>
        ))}
      </ul>
    </main>
  );
}
