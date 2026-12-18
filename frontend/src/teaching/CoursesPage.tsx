import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { useSchool } from "../schools/SchoolContext";
import { api, type PageLanguage, type TeachingCourseRow } from "../shared/api";
import { Modal } from "../shared/Modal";
import { SpButton, SpInput, SpSelect } from "../shared/primitives";
import { StateTag } from "./StateTag";
import { teachingErrorKey } from "./teachingErrors";
import "./teaching.css";

/** Group 7a: the courses a person may see in the chosen school (a teacher: their own and those they co-edit; a school
 *  admin: all; a coordinator: those of their teachers, read only). "New course" for teachers and school admins. */
export function CoursesPage() {
  const { t, i18n } = useTranslation();
  const { current, myRoles } = useSchool();
  const { user } = useAuth();
  const nav = useNavigate();
  const [rows, setRows] = useState<TeachingCourseRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const canCreate = user?.role === "owner" || myRoles.includes("teacher") || myRoles.includes("school_admin");

  useEffect(() => {
    if (!current) return;
    let live = true;
    api.teaching.list(current.id).then((r) => live && (setRows(r), setError(null))).catch((e) => live && setError(teachingErrorKey(e)));
    return () => {
      live = false;
    };
  }, [current]);

  return (
    <main className="teaching-main">
      <h1>{t("teaching.list.title")}</h1>
      <p>{t("teaching.list.intro")}</p>
      {canCreate && <SpButton onClick={() => setCreating(true)}>{t("teaching.list.new")}</SpButton>}
      {error && <p role="alert" className="error-text">{t(error)}</p>}
      {!rows && !error && <p role="status">{t("common.loading")}</p>}
      {rows && rows.length === 0 && <p>{t("teaching.list.none")}</p>}
      {rows && rows.length > 0 && (
        <div role="region" aria-label={t("teaching.list.tableLabel")} tabIndex={0} style={{ overflowX: "auto", marginBlockStart: 16 }}>
          <table style={{ borderCollapse: "collapse", minInlineSize: "100%" }}>
            <thead>
              <tr>
                <th scope="col" style={th}>{t("teaching.list.course")}</th>
                <th scope="col" style={th}>{t("teaching.list.state")}</th>
                <th scope="col" style={th}>{t("teaching.list.author")}</th>
                <th scope="col" style={th}>{t("teaching.list.contents")}</th>
                <th scope="col" style={th}>{t("teaching.list.givenTo")}</th>
                <th scope="col" style={th}>{t("teaching.list.changed")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <th scope="row" style={{ ...td, fontWeight: 600 }}><Link to={`/courses/${r.id}`}>{r.title}</Link></th>
                  <td style={td}><StateTag state={r.state} /></td>
                  <td style={td}>{r.author_name ?? t("teaching.list.noAuthor")}{!r.can_edit && <> · {t("teaching.list.readOnly")}</>}</td>
                  <td style={td}>{t("teaching.list.counts", { sections: r.sections, items: r.items })}</td>
                  <td style={td}>{r.given_to && r.given_to.length ? r.given_to.join(", ") : t("teaching.list.givenToNone")}</td>
                  <td style={td}>{new Date(r.updated_at).toLocaleDateString(i18n.language, { day: "numeric", month: "short", year: "numeric" })}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {current && (
        <NewCourseDialog open={creating} onClose={() => setCreating(false)}
          create={async (title, language) => {
            const c = await api.teaching.create(current.id, { title, language });
            nav(`/courses/${c.id}`);
          }} />
      )}
    </main>
  );
}

const th = { textAlign: "start" as const, padding: "8px", borderBlockEnd: "1px solid var(--sp-border)" };
const td = { textAlign: "start" as const, padding: "8px", borderBlockEnd: "1px solid var(--sp-border)", verticalAlign: "top" as const };

function NewCourseDialog({ open, onClose, create }: { open: boolean; onClose: () => void; create: (title: string, l: PageLanguage) => Promise<void> }) {
  const { t, i18n } = useTranslation();
  const [title, setTitle] = useState("");
  const [language, setLanguage] = useState<PageLanguage>("en");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (open) {
      setTitle("");
      setLanguage((["en", "fr", "ar"].includes(i18n.language.slice(0, 2)) ? i18n.language.slice(0, 2) : "en") as PageLanguage);
      setError(null);
    }
  }, [open, i18n.language]);
  async function go() {
    if (!title.trim()) return setError("teaching.error.titleNeeded");
    setBusy(true);
    try {
      await create(title.trim(), language);
    } catch (e) {
      setError(teachingErrorKey(e));
      setBusy(false);
    }
  }
  return (
    <Modal open={open} onClose={onClose} title={t("teaching.list.new")}
      footer={<>
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton onClick={() => void go()} disabled={busy}>{busy ? t("common.saving") : t("teaching.list.create")}</SpButton>
      </>}>
      <div className="field">
        <label htmlFor="new-course-title">{t("teaching.field.title")}</label>
        <SpInput id="new-course-title" value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="new-course-lang">{t("teaching.field.courseLanguage")}</label>
        <SpSelect id="new-course-lang" value={language} onChange={(e) => setLanguage(e.target.value as PageLanguage)}>
          <option value="en">{t("teaching.language.en")}</option>
          <option value="fr">{t("teaching.language.fr")}</option>
          <option value="ar">{t("teaching.language.ar")}</option>
        </SpSelect>
      </div>
      <p><small>{t("teaching.list.draftNote")}</small></p>
      {error && <p role="alert" className="error-text">{t(error)}</p>}
    </Modal>
  );
}
