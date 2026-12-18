import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { api, type ContentCourse, type PackageIssue, type PackageReport } from "../shared/api";
import { SpButton, SpCard } from "../shared/primitives";
import { contentErrorKey } from "./importErrors";

const CELL = { textAlign: "start", verticalAlign: "top", padding: "6px 10px" } as const;
const WARN = { borderInlineStart: "4px solid #b45309", paddingInlineStart: 8 } as const;
const ERR = { borderInlineStart: "4px solid #b91c1c", paddingInlineStart: 8 } as const;

/** The platform owner's Content page (group 5a): upload a cmi5 course package, read the check report in plain words, then
 *  publish it (or keep it as a draft, or discard it). Nothing is stored until the owner publishes. */
export function ContentPage() {
  const { t, i18n } = useTranslation();
  const [file, setFile] = useState<File | null>(null);
  const [report, setReport] = useState<PackageReport | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [courses, setCourses] = useState<ContentCourse[]>([]);

  const load = useCallback(async () => {
    try {
      setCourses(await api.content.courses());
    } catch (e) {
      setError(contentErrorKey(e));
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);

  const mb = (bytes: number) => t("content.mb", { size: (bytes / (1024 * 1024)).toFixed(1) });
  const date = (iso: string) => new Date(iso).toLocaleDateString(i18n.language);

  function words(kind: "error" | "warn", i: PackageIssue): string {
    const shown = i.names.join(", ");
    const more = i.count > i.names.length ? ` ${t("content.andMore", { count: i.count - i.names.length })}` : "";
    return (
      t(`content.${kind}.${i.code}`, {
        names: shown + more, extension: i.extension, hosts: i.hosts?.join(", "), ids: i.ids?.join(", "), params: i.params, count: i.count,
      }) as string
    );
  }

  async function check(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    setReport(null);
    try {
      setReport(await api.content.upload(file));
    } catch (err) {
      setError(contentErrorKey(err, "content.error.generic"));
    } finally {
      setBusy(false);
    }
  }

  async function publish(live: boolean) {
    if (!report?.upload_id) return;
    setBusy(true);
    setError(null);
    try {
      const v = await api.content.publish(report.upload_id, live);
      setMessage(t(live ? "content.published" : "content.drafted", { number: v.number }));
      setReport(null);
      setFile(null);
      await load();
    } catch (err) {
      setError(contentErrorKey(err, "content.error.generic"));
    } finally {
      setBusy(false);
    }
  }

  async function discard() {
    if (!report?.upload_id) return;
    try {
      await api.content.discard(report.upload_id);
    } catch {
      /* already gone: the same result */
    }
    setReport(null);
    setFile(null);
  }

  const f = report?.facts;
  return (
    <main style={{ padding: 24, maxInlineSize: 1000, marginInline: "auto" }}>
      <h1>{t("content.title")}</h1>
      <p>{t("content.intro")}</p>

      <SpCard>
        <form onSubmit={check} style={{ display: "flex", gap: 12, alignItems: "end", flexWrap: "wrap" }}>
          <label style={{ display: "grid", gap: 4 }}>
            {t("content.file")}
            <input
              type="file"
              accept=".zip"
              onChange={(e) => {
                setFile(e.target.files?.[0] ?? null);
                setReport(null);
                setMessage(null);
                setError(null);
              }}
            />
          </label>
          <SpButton type="submit" disabled={!file || busy}>{t("content.check")}</SpButton>
        </form>
      </SpCard>

      {error && <p role="alert">{t(error)}</p>}
      {message && <p role="status">{message}</p>}

      {report && !report.ok && (
        <SpCard>
          <h2>
            <span aria-hidden="true">✕ </span>
            {t("content.refused")}
          </h2>
          <ul style={{ listStyle: "none", paddingInlineStart: 0 }}>
            {report.errors.map((i, n) => (
              <li key={`${i.code}-${n}`} style={{ ...ERR, marginBlock: 8 }}>
                <strong>{t("content.errorLabel")} </strong>
                {words("error", i)}
              </li>
            ))}
          </ul>
        </SpCard>
      )}

      {report?.ok && f && (
        <SpCard>
          <h2>
            <span aria-hidden="true">✓ </span>
            {t("content.okTitle")}
          </h2>
          <p>
            {report.existing_course
              ? t("content.newVersion", { number: report.existing_course.next_number, title: report.existing_course.title })
              : t("content.newCourse")}
          </p>
          <h3>{t("content.facts")}</h3>
          <table>
            <tbody>
              <tr><th scope="row" style={CELL}>{t("content.fTitle")}</th><td style={CELL}>{f.title}</td></tr>
              <tr><th scope="row" style={CELL}>{t("content.fCourse")}</th><td style={CELL}><code>{f.cmi5_course_id}</code></td></tr>
              <tr><th scope="row" style={CELL}>{t("content.fAus")}</th><td style={CELL}>{f.au_count}</td></tr>
              <tr><th scope="row" style={CELL}>{t("content.fFiles")}</th><td style={CELL}>{f.file_count}</td></tr>
              <tr><th scope="row" style={CELL}>{t("content.fSize")}</th><td style={CELL}>{mb(f.size_bytes)}</td></tr>
              <tr>
                <th scope="row" style={CELL}>{t("content.fScorm")}</th>
                <td style={CELL}>
                  {f.has_scorm
                    ? f.scorm_version
                      ? t("content.scormKept", { version: f.scorm_version })
                      : t("content.scormKeptNoVersion")
                    : t("content.noScorm")}
                </td>
              </tr>
            </tbody>
          </table>
          <h3>{t("content.fAus")}</h3>
          <table>
            <thead>
              <tr>
                <th scope="col" style={CELL}>{t("content.fTitle")}</th>
                <th scope="col" style={CELL}>{t("content.fLaunch")}</th>
                <th scope="col" style={CELL}>{t("content.fMoveOn")}</th>
              </tr>
            </thead>
            <tbody>
              {f.aus.map((a) => (
                <tr key={a.au_id}>
                  <td style={CELL}>{a.title}</td>
                  <td style={CELL}><code>{a.launch_path}</code></td>
                  <td style={CELL}>{a.move_on}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {report.warnings.length > 0 && (
            <>
              <h3>{t("content.warnings")}</h3>
              <ul style={{ listStyle: "none", paddingInlineStart: 0 }}>
                {report.warnings.map((i, n) => (
                  <li key={`${i.code}-${n}`} style={{ ...WARN, marginBlock: 8 }}>
                    <strong>{t("content.warningLabel")} </strong>
                    {words("warn", i)}
                  </li>
                ))}
              </ul>
            </>
          )}
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <SpButton onClick={() => void publish(true)} disabled={busy}>{t("content.publish")}</SpButton>
            <SpButton variant="secondary" onClick={() => void publish(false)} disabled={busy}>{t("content.draft")}</SpButton>
            <SpButton variant="secondary" onClick={() => void discard()} disabled={busy}>{t("content.discard")}</SpButton>
          </div>
        </SpCard>
      )}

      <SpCard>
        <h2>{t("content.courses")}</h2>
        {courses.length === 0 ? (
          <p>{t("content.none")}</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th scope="col" style={CELL}>{t("content.fTitle")}</th>
                <th scope="col" style={CELL}>{t("content.fCourse")}</th>
                <th scope="col" style={CELL}>{t("content.versions")}</th>
                <th scope="col" style={CELL}>{t("content.schools")}</th>
              </tr>
            </thead>
            <tbody>
              {courses.map((c) => (
                <tr key={c.id}>
                  <td style={CELL}>
                    <Link to={`/admin/content/${c.id}`}>{c.title}</Link>
                    {c.status === "retired" && <> ({t("content.course.retired")})</>}
                  </td>
                  <td style={CELL}><code>{c.cmi5_course_id}</code></td>
                  <td style={CELL}>
                    <ul style={{ margin: 0, paddingInlineStart: 18 }}>
                      {c.versions.map((v) => (
                        <li key={v.id}>
                          {t("content.version", { number: v.number })}:{" "}
                          {t(v.status === "published" ? "content.statusPublished" : v.status === "draft" ? "content.statusDraft" : "content.statusWithdrawn")},{" "}
                          {mb(v.size_bytes)}, {date(v.created_at)}
                          {v.has_scorm ? ` (${t("content.fScorm")})` : ""}
                        </li>
                      ))}
                    </ul>
                  </td>
                  <td style={CELL}>{t("content.liveSchools", { count: c.live_schools })}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </SpCard>
    </main>
  );
}
