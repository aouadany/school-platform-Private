import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";

import { api, type ContentCourseDetail, type ContentGrant, type ContentVersion, type SchoolRow } from "../shared/api";
import { Modal } from "../shared/Modal";
import { SpBadge, SpButton, SpCard, SpInput, SpSelect } from "../shared/primitives";
import { endInput, endIso, lastDay, startInput, startIso, todayInput } from "./contentDates";
import { contentErrorKey } from "./importErrors";
import { PreviewDialog } from "./PreviewDialog";

const CELL = { textAlign: "start", verticalAlign: "top", padding: "6px 10px" } as const;

type Confirm =
  | { kind: "publish"; version: ContentVersion }
  | { kind: "withdraw"; version: ContentVersion }
  | { kind: "revoke"; grant: ContentGrant }
  | { kind: "retire" };

/** One course for the platform owner (group 5b): title and tags, retire, versions (publish / withdraw), grants to schools
 *  (give, change the dates, revoke) and the history. Every change asks the server, which answers with the whole course. */
export function CoursePage() {
  const { t, i18n } = useTranslation();
  const { id = "" } = useParams();
  const [course, setCourse] = useState<ContentCourseDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({ title: "", subject: "", grade: "", chapter: "" });
  const [confirm, setConfirm] = useState<Confirm | null>(null);
  const [granting, setGranting] = useState(false);
  const [editing, setEditing] = useState<ContentGrant | null>(null);
  const [previewing, setPreviewing] = useState<ContentVersion | null>(null);

  const show = useCallback((c: ContentCourseDetail) => {
    setCourse(c);
    setForm({ title: c.title, subject: c.subject ?? "", grade: c.grade ?? "", chapter: c.chapter ?? "" });
  }, []);

  useEffect(() => {
    let live = true;
    api.content.course(id).then((c) => live && show(c)).catch((e) => live && setError(contentErrorKey(e)));
    return () => {
      live = false;
    };
  }, [id, show]);

  const day = (iso: string | Date) => new Date(iso).toLocaleDateString(i18n.language);
  const when = (iso: string) => new Date(iso).toLocaleString(i18n.language);

  /** Run one change; on success show the course the server returns and say `done`. */
  async function run(change: () => Promise<ContentCourseDetail>, done: string): Promise<boolean> {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      show(await change());
      setMessage(done);
      return true;
    } catch (e) {
      setError(contentErrorKey(e));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function save(e: FormEvent) {
    e.preventDefault();
    await run(() => api.content.editCourse(id, form), t("content.course.saved"));
  }

  async function confirmed() {
    const c = confirm;
    setConfirm(null);
    if (!c) return;
    if (c.kind === "publish") await run(() => api.content.publishVersion(c.version.id), t("content.course.publishedNow", { number: c.version.number }));
    if (c.kind === "withdraw") await run(() => api.content.withdrawVersion(c.version.id), t("content.course.withdrawnNow", { number: c.version.number }));
    if (c.kind === "revoke") await run(() => api.content.revokeGrant(c.grant.id), t("content.grants.revokedNow", { school: c.grant.school_name }));
    if (c.kind === "retire") await run(() => api.content.editCourse(id, { status: "retired" }), t("content.course.retiredNow"));
  }

  if (!course) {
    return (
      <main style={{ padding: 24, maxInlineSize: 1000, marginInline: "auto" }}>
        <p><Link to="/admin/content">{t("content.course.back")}</Link></p>
        {error ? <p role="alert">{t(error)}</p> : <p role="status">{t("common.loading")}</p>}
      </main>
    );
  }

  const retired = course.status === "retired";
  const grantedSchools = new Set(course.grants.filter((g) => g.status === "active").map((g) => g.school_id));

  function versionStatus(v: ContentVersion): string {
    return t(v.status === "published" ? "content.statusPublished" : v.status === "draft" ? "content.statusDraft" : "content.statusWithdrawn");
  }

  function grantState(g: ContentGrant): string {
    if (g.status === "revoked") return t("content.grants.stateRevoked", { date: day(g.revoked_at ?? g.created_at) });
    if (g.live) return t("content.grants.stateLive");
    if (new Date(g.starts_at) > new Date()) return t("content.grants.stateNotStarted", { date: day(g.starts_at) });
    return t("content.grants.stateEnded", { date: day(lastDay(g.ends_at ?? g.starts_at)) });
  }

  function historyWords(e: ContentCourseDetail["events"][number]): string {
    return t(`content.history.${e.action}`, { number: e.version_number ?? "", school: e.school_name ?? "" });
  }

  return (
    <main style={{ padding: 24, maxInlineSize: 1000, marginInline: "auto" }}>
      <p><Link to="/admin/content">{t("content.course.back")}</Link></p>
      <h1>
        {course.title}{" "}
        {retired && <SpBadge tone="warning">{t("content.course.retired")}</SpBadge>}
      </h1>
      <p><code dir="ltr">{course.cmi5_course_id}</code></p>
      {error && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(error)}</p>}
      {message && <p role="status">{message}</p>}

      <SpCard>
        <h2>{t("content.course.details")}</h2>
        <form onSubmit={save} style={{ display: "grid", gap: 12, maxInlineSize: 520 }}>
          {(["title", "subject", "grade", "chapter"] as const).map((k) => (
            <div className="field" key={k}>
              <label htmlFor={`course-${k}`}>{t(`content.course.${k}`)}</label>
              <SpInput id={`course-${k}`} value={form[k]} required={k === "title"} maxLength={k === "title" ? 300 : 120}
                onChange={(e) => setForm({ ...form, [k]: e.target.value })} />
            </div>
          ))}
          <div>
            <SpButton type="submit" disabled={busy}>{t("content.course.save")}</SpButton>
          </div>
        </form>
        <h3>{t("content.course.statusTitle")}</h3>
        <p>{retired ? t("content.course.retiredBody") : t("content.course.activeBody")}</p>
        {retired ? (
          <SpButton variant="secondary" disabled={busy}
            onClick={() => void run(() => api.content.editCourse(id, { status: "active" }), t("content.course.activeNow"))}>
            {t("content.course.makeActive")}
          </SpButton>
        ) : (
          <SpButton variant="secondary" disabled={busy} onClick={() => setConfirm({ kind: "retire" })}>{t("content.course.retire")}</SpButton>
        )}
      </SpCard>

      <SpCard>
        <h2>{t("content.versions")}</h2>
        <p>{t("content.course.versionsHelp")}</p>
        <table>
          <thead>
            <tr>
              <th scope="col" style={CELL}>{t("content.course.version")}</th>
              <th scope="col" style={CELL}>{t("content.course.state")}</th>
              <th scope="col" style={CELL}>{t("content.fAus")}</th>
              <th scope="col" style={CELL}>{t("content.fSize")}</th>
              <th scope="col" style={CELL}>{t("content.course.uploaded")}</th>
              <th scope="col" style={CELL}>{t("content.course.actions")}</th>
            </tr>
          </thead>
          <tbody>
            {course.versions.map((v) => (
              <tr key={v.id}>
                <td style={CELL}>{t("content.version", { number: v.number })}</td>
                <td style={CELL}>
                  <SpBadge tone={v.status === "published" ? "success" : "neutral"}>{versionStatus(v)}</SpBadge>
                </td>
                <td style={CELL}>{v.au_count}</td>
                <td style={CELL}>{t("content.mb", { size: (v.size_bytes / (1024 * 1024)).toFixed(1) })}</td>
                <td style={CELL}>{day(v.created_at)}</td>
                <td style={CELL}>
                  <SpButton variant="tertiary" onClick={() => setPreviewing(v)}
                    aria-label={t("preview.openVersion", { number: v.number })}>
                    {t("preview.open")}
                  </SpButton>{" "}
                  {v.status === "published" ? (
                    <SpButton variant="tertiary" disabled={busy} onClick={() => setConfirm({ kind: "withdraw", version: v })}
                      aria-label={t("content.course.withdrawNamed", { number: v.number })}>
                      {t("content.course.withdraw")}
                    </SpButton>
                  ) : (
                    <SpButton variant="tertiary" disabled={busy} onClick={() => setConfirm({ kind: "publish", version: v })}
                      aria-label={t("content.course.publishNamed", { number: v.number })}>
                      {t("content.course.publish")}
                    </SpButton>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </SpCard>

      <SpCard>
        <h2>{t("content.grants.title")}</h2>
        <p>{t("content.grants.help")}</p>
        <SpButton onClick={() => setGranting(true)} disabled={busy || retired}>{t("content.grants.give")}</SpButton>
        {retired && <p>{t("content.grants.retiredNote")}</p>}
        {course.grants.length === 0 ? (
          <p>{t("content.grants.none")}</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th scope="col" style={CELL}>{t("content.grants.school")}</th>
                <th scope="col" style={CELL}>{t("content.grants.from")}</th>
                <th scope="col" style={CELL}>{t("content.grants.until")}</th>
                <th scope="col" style={CELL}>{t("content.course.state")}</th>
                <th scope="col" style={CELL}>{t("content.course.actions")}</th>
              </tr>
            </thead>
            <tbody>
              {course.grants.map((g) => (
                <tr key={g.id}>
                  <td style={CELL}>
                    {g.school_name}
                    {!g.school_active && <> <SpBadge tone="warning">{t("content.grants.schoolOff")}</SpBadge></>}
                  </td>
                  <td style={CELL}>{day(g.starts_at)}</td>
                  <td style={CELL}>{g.ends_at ? day(lastDay(g.ends_at)) : t("content.grants.noEnd")}</td>
                  <td style={CELL}>
                    <SpBadge tone={g.live ? "success" : g.status === "revoked" ? "neutral" : "warning"}>{grantState(g)}</SpBadge>
                  </td>
                  <td style={CELL}>
                    {g.status === "active" && (
                      <span style={{ display: "inline-flex", gap: 8, flexWrap: "wrap" }}>
                        <SpButton variant="tertiary" disabled={busy} onClick={() => setEditing(g)}
                          aria-label={t("content.grants.changeNamed", { school: g.school_name })}>
                          {t("content.grants.change")}
                        </SpButton>
                        <SpButton variant="tertiary" disabled={busy} onClick={() => setConfirm({ kind: "revoke", grant: g })}
                          aria-label={t("content.grants.revokeNamed", { school: g.school_name })}>
                          {t("content.grants.revoke")}
                        </SpButton>
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </SpCard>

      <SpCard>
        <h2>{t("content.history.title")}</h2>
        {course.events.length === 0 ? (
          <p>{t("content.history.none")}</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th scope="col" style={CELL}>{t("content.history.when")}</th>
                <th scope="col" style={CELL}>{t("content.history.what")}</th>
                <th scope="col" style={CELL}>{t("content.history.who")}</th>
              </tr>
            </thead>
            <tbody>
              {course.events.map((e, n) => (
                <tr key={n}>
                  <td style={CELL}>{when(e.created_at)}</td>
                  <td style={CELL}>{historyWords(e)}</td>
                  <td style={CELL}>{e.actor_name ?? t("content.history.unknown")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </SpCard>

      <Modal
        open={confirm !== null}
        onClose={() => setConfirm(null)}
        title={confirm ? confirmTitle(confirm, t) : ""}
        footer={<SpButton variant="secondary" onClick={() => setConfirm(null)}>{t("dialog.cancel")}</SpButton>}
      >
        {confirm && <p>{confirmBody(confirm, t, course.live_schools)}</p>}
        <SpButton onClick={() => void confirmed()}>{confirm ? confirmTitle(confirm, t) : ""}</SpButton>
      </Modal>

      <PreviewDialog
        title={previewing ? `${course.title} · ${t("content.version", { number: previewing.number })}` : null}
        onClose={() => setPreviewing(null)}
        load={(au) => api.content.previewVersion(previewing!.id, au)}
      />
      <GrantDialog
        open={granting}
        schoolsToSkip={grantedSchools}
        onClose={() => setGranting(false)}
        onSave={async (body) => {
          const ok = await run(() => api.content.grant(id, body), t("content.grants.givenNow"));
          if (ok) setGranting(false);
          return ok;
        }}
        errorText={granting && error ? t(error) : null}
      />
      <DatesDialog
        grant={editing}
        onClose={() => setEditing(null)}
        onSave={async (body) => {
          const g = editing;
          if (!g) return false;
          const ok = await run(() => api.content.changeGrant(g.id, body), t("content.grants.changedNow", { school: g.school_name }));
          if (ok) setEditing(null);
          return ok;
        }}
        errorText={editing && error ? t(error) : null}
      />
    </main>
  );
}

type T = (key: string, opts?: Record<string, unknown>) => string;

function confirmTitle(c: Confirm, t: T): string {
  if (c.kind === "publish") return t("content.course.publishNamed", { number: c.version.number });
  if (c.kind === "withdraw") return t("content.course.withdrawNamed", { number: c.version.number });
  if (c.kind === "revoke") return t("content.grants.revokeNamed", { school: c.grant.school_name });
  return t("content.course.retire");
}

function confirmBody(c: Confirm, t: T, liveSchools: number): string {
  if (c.kind === "publish") return t("content.course.publishBody", { count: liveSchools });
  if (c.kind === "withdraw") return t("content.course.withdrawBody", { count: liveSchools });
  if (c.kind === "revoke") return t("content.grants.revokeBody", { school: c.grant.school_name });
  return t("content.course.retireBody");
}

/** The two date fields shared by "Grant to a school" and "Change the dates". Returns null when the end is before the start. */
function Period({ start, end, setStart, setEnd, idPrefix }: {
  start: string; end: string; setStart: (v: string) => void; setEnd: (v: string) => void; idPrefix: string;
}) {
  const { t } = useTranslation();
  return (
    <>
      <div className="field">
        <label htmlFor={`${idPrefix}-start`}>{t("content.grants.from")}</label>
        <SpInput id={`${idPrefix}-start`} type="date" required value={start} onChange={(e) => setStart(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor={`${idPrefix}-end`}>{t("content.grants.untilOptional")}</label>
        <SpInput id={`${idPrefix}-end`} type="date" value={end} onChange={(e) => setEnd(e.target.value)} />
        <small>{t("content.grants.untilHelp")}</small>
      </div>
    </>
  );
}

function periodBody(start: string, end: string): { starts_at: string; ends_at: string | null } | null {
  if (!start || (end && end < start)) return null;
  return { starts_at: startIso(start), ends_at: end ? endIso(end) : null };
}

function GrantDialog({ open, schoolsToSkip, onClose, onSave, errorText }: {
  open: boolean;
  schoolsToSkip: Set<string>;
  onClose: () => void;
  onSave: (body: { school_id: string; starts_at: string; ends_at: string | null }) => Promise<boolean>;
  errorText: string | null;
}) {
  const { t } = useTranslation();
  const [schools, setSchools] = useState<SchoolRow[]>([]);
  const [schoolId, setSchoolId] = useState("");
  const [start, setStart] = useState(todayInput());
  const [end, setEnd] = useState("");
  const [local, setLocal] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setSchoolId("");
    setStart(todayInput());
    setEnd("");
    setLocal(null);
    api.schools.listAll().then(setSchools).catch(() => setSchools([]));
  }, [open]);

  const choices = schools.filter((s) => !schoolsToSkip.has(s.id));

  async function submit(e: FormEvent) {
    e.preventDefault();
    const period = periodBody(start, end);
    if (!schoolId) return setLocal(t("content.grants.chooseSchool"));
    if (!period) return setLocal(t("content.course.error.badPeriod"));
    setLocal(null);
    await onSave({ school_id: schoolId, ...period });
  }

  return (
    <Modal open={open} onClose={onClose} title={t("content.grants.give")}
      footer={<SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>}>
      <form onSubmit={submit} style={{ display: "grid", gap: 12 }}>
        <div className="field">
          <label htmlFor="grant-school">{t("content.grants.school")}</label>
          <SpSelect id="grant-school" value={schoolId} onChange={(e) => setSchoolId(e.target.value)} required>
            <option value="">{t("content.grants.chooseSchool")}</option>
            {choices.map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </SpSelect>
          {schools.length > 0 && choices.length === 0 && <small>{t("content.grants.allGranted")}</small>}
        </div>
        <Period idPrefix="grant" start={start} end={end} setStart={setStart} setEnd={setEnd} />
        {(local || errorText) && <p role="alert" style={{ color: "var(--sp-danger)" }}>{local ?? errorText}</p>}
        <div>
          <SpButton type="submit">{t("content.grants.giveSubmit")}</SpButton>
        </div>
      </form>
    </Modal>
  );
}

function DatesDialog({ grant, onClose, onSave, errorText }: {
  grant: ContentGrant | null;
  onClose: () => void;
  onSave: (body: { starts_at: string; ends_at: string | null }) => Promise<boolean>;
  errorText: string | null;
}) {
  const { t } = useTranslation();
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [local, setLocal] = useState<string | null>(null);

  useEffect(() => {
    if (!grant) return;
    setStart(startInput(grant.starts_at));
    setEnd(grant.ends_at ? endInput(grant.ends_at) : "");
    setLocal(null);
  }, [grant]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const period = periodBody(start, end);
    if (!period) return setLocal(t("content.course.error.badPeriod"));
    setLocal(null);
    await onSave(period);
  }

  return (
    <Modal open={grant !== null} onClose={onClose} title={t("content.grants.changeNamed", { school: grant?.school_name })}
      footer={<SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>}>
      <form onSubmit={submit} style={{ display: "grid", gap: 12 }}>
        <Period idPrefix="dates" start={start} end={end} setStart={setStart} setEnd={setEnd} />
        {(local || errorText) && <p role="alert" style={{ color: "var(--sp-danger)" }}>{local ?? errorText}</p>}
        <div>
          <SpButton type="submit">{t("content.grants.saveDates")}</SpButton>
        </div>
      </form>
    </Modal>
  );
}
