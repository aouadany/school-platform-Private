import { useEffect, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { useSchool } from "../schools/SchoolContext";
import { NoSchool } from "../schools/SchoolScoped";
import { api, type ImportDone, type ImportPreview } from "../shared/api";
import { SpButton, SpCard } from "../shared/primitives";
import { importErrorKey, missingColumns } from "./importErrors";

const CELL = { textAlign: "start", verticalAlign: "top", padding: "6px 10px" } as const;

function save(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

/** Import students and teachers from an Excel or CSV file (school admin). Two steps: CHECK the file (nothing is written;
 *  every row is shown with its problems), then CREATE (the same file is checked again and everything is made at once).
 *  The logins file is handed over once: it lives only in this page's memory, never on the server. */
export function ImportPage() {
  const { t, i18n } = useTranslation();
  const { current } = useSchool();
  const lang: "en" | "fr" = i18n.language.startsWith("fr") ? "fr" : "en";
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [done, setDone] = useState<ImportDone | null>(null);
  const [saved, setSaved] = useState(false);
  const [onlyProblems, setOnlyProblems] = useState(true);
  const [error, setError] = useState<{ key: string; columns?: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [dupOk, setDupOk] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const schoolId = current?.id;

  // Leaving before the logins file is saved loses it for good, so the browser asks first.
  useEffect(() => {
    if (!done || saved) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [done, saved]);

  if (!schoolId) return <NoSchool />;

  const fail = (e: unknown) => setError({ key: importErrorKey(e), columns: missingColumns(e) });

  async function template(which: "en" | "fr") {
    try {
      save(await api.importer.template(schoolId!, which), `people-template-${which}.xlsx`);
    } catch (e) {
      fail(e);
    }
  }

  function choose(f: File | null) {
    setFile(f);
    setPreview(null);
    setDone(null);
    setError(null);
  }

  async function check(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setError(null);
    setPreview(null);
    setDupOk(false);
    try {
      const p = await api.importer.preview(schoolId!, file);
      setPreview(p);
      setOnlyProblems(p.errors > 0 || p.duplicates > 0);
    } catch (err) {
      fail(err);
    } finally {
      setBusy(false);
    }
  }

  async function create() {
    if (!file || !preview?.can_confirm || (preview.duplicates > 0 && !dupOk)) return;
    setBusy(true);
    setError(null);
    try {
      setDone(await api.importer.confirm(schoolId!, file, lang, dupOk));
      setSaved(false);
      setPreview(null);
      setFile(null);
      if (input.current) input.current.value = "";
    } catch (err) {
      fail(err);
    } finally {
      setBusy(false);
    }
  }

  function download() {
    if (!done) return;
    save(done.file, "logins.xlsx");
    setSaved(true);
  }

  const shown = preview ? (onlyProblems ? preview.rows.filter((r) => r.problems.length > 0 || r.duplicate) : preview.rows) : [];

  return (
    <main style={{ padding: 24, maxInlineSize: 1100, marginInline: "auto" }}>
      <h1>{t("import.title")}</h1>
      <p>{t("import.intro")}</p>

      <SpCard>
        <h2>{t("import.step1")}</h2>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <SpButton variant="secondary" onClick={() => void template("en")}>{t("import.templateEn")}</SpButton>
          <SpButton variant="secondary" onClick={() => void template("fr")}>{t("import.templateFr")}</SpButton>
        </div>
      </SpCard>

      <SpCard>
        <h2>{t("import.step2")}</h2>
        <form onSubmit={check} style={{ display: "flex", gap: 12, alignItems: "end", flexWrap: "wrap" }}>
          <label style={{ display: "grid", gap: 4 }}>
            {t("import.file")}
            <input ref={input} type="file" accept=".xlsx,.csv" onChange={(e) => choose(e.target.files?.[0] ?? null)} />
          </label>
          <SpButton type="submit" disabled={!file || busy}>{t("import.check")}</SpButton>
        </form>
        <p>{t("import.limits")}</p>
      </SpCard>

      {error && <p role="alert">{t(error.key, { columns: error.columns })}</p>}

      {preview && (
        <SpCard>
          <h2>{t("import.step3")}</h2>
          <p role="status">{t("import.summary", { total: preview.total, ok: preview.ok, errors: preview.errors })}</p>
          {preview.new_classes.length > 0 && (
            <p>{t("import.newClasses", { count: preview.new_classes.length, names: preview.new_classes.join(", ") })}</p>
          )}
          {preview.warnings.map((w) => (
            <p key={w.code} role="status" style={{ borderInlineStart: "4px solid #b45309", paddingInlineStart: 8 }}>
              <strong>{t("import.warning")}</strong> {t(`import.warn.${w.code}`, { count: w.count })}
            </p>
          ))}
          {preview.errors > 0 && <p>{t("import.fixThenCheck")}</p>}
          {(preview.errors > 0 || preview.duplicates > 0) && (
            <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <input type="checkbox" checked={onlyProblems} onChange={(e) => setOnlyProblems(e.target.checked)} />
              {t("import.onlyProblems")}
            </label>
          )}
          <div style={{ overflowX: "auto" }}>
            <table>
              <caption>{t("import.tableCaption")}</caption>
              <thead>
                <tr>
                  <th scope="col" style={CELL}>{t("import.col.row")}</th>
                  <th scope="col" style={CELL}>{t("import.col.role")}</th>
                  <th scope="col" style={CELL}>{t("import.col.name")}</th>
                  <th scope="col" style={CELL}>{t("import.col.signIn")}</th>
                  <th scope="col" style={CELL}>{t("import.col.class")}</th>
                  <th scope="col" style={CELL}>{t("import.col.result")}</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((r) => (
                  <tr key={r.row}>
                    <td style={CELL}>{r.row}</td>
                    <td style={CELL}>{r.role ? t(`import.role.${r.role}`) : ""}</td>
                    <td style={CELL}>{`${r.first_name} ${r.last_name}`.trim()}</td>
                    <td style={CELL}>{r.email || r.username || (r.generated_username ? t("import.willBe", { username: r.generated_username }) : t("import.generated"))}</td>
                    <td style={CELL}>
                      {r.class_name}
                      {r.new_class ? ` (${t("import.newClass")})` : ""}
                    </td>
                    <td style={CELL}>
                      {r.problems.length === 0 ? (
                        t("import.ready")
                      ) : (
                        <>
                          <strong>{t("import.needsFixing")}</strong>
                          <ul style={{ margin: 0, paddingInlineStart: 18 }}>
                            {r.problems.map((p) => (
                              <li key={p}>{t(`import.problem.${p}`)}</li>
                            ))}
                          </ul>
                        </>
                      )}
                      {r.duplicate && (
                        <p role="status" style={{ margin: "4px 0 0", borderInlineStart: "4px solid #b45309", paddingInlineStart: 8 }}>
                          <strong>{t("import.warning")}</strong>{" "}
                          {r.duplicate.row !== null
                            ? t("import.dup.inFile", { name: r.duplicate.name, row: r.duplicate.row })
                            : r.duplicate.class_name
                              ? t("import.dup.inClass", { name: r.duplicate.name, class: r.duplicate.class_name })
                              : t("import.dup.inSchool", { name: r.duplicate.name })}
                        </p>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {preview.duplicates > 0 && preview.can_confirm && (
            <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <input type="checkbox" checked={dupOk} onChange={(e) => setDupOk(e.target.checked)} />
              {t("import.dup.confirm")}
            </label>
          )}
          <p>
            <SpButton onClick={() => void create()} disabled={!preview.can_confirm || busy || (preview.duplicates > 0 && !dupOk)}>
              {t("import.create", { count: preview.total })}
            </SpButton>
          </p>
        </SpCard>
      )}

      {done && (
        <SpCard>
          <h2>{t("import.doneTitle")}</h2>
          <p role="status">{t("import.done", { students: done.students, teachers: done.teachers, classes: done.classes })}</p>
          <p>{t("import.logins")}</p>
          <SpButton onClick={download}>{t("import.downloadLogins")}</SpButton>
          {saved && <p role="status">{t("import.saved")}</p>}
        </SpCard>
      )}
    </main>
  );
}
