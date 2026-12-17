import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";

import { useSchool } from "../schools/SchoolContext";
import { NoSchool } from "../schools/SchoolScoped";
import { api, peopleApi, type ClassLicence, type ClassRow, type CourseLicences, type Licence, type UserRow } from "../shared/api";
import { Modal } from "../shared/Modal";
import { SpBadge, SpButton, SpCard, SpInput, SpSegmented, SpSelect } from "../shared/primitives";
import { contentErrorKey } from "./importErrors";
import { LicenceNotices } from "./LicenceNotices";

const CELL = { textAlign: "start", verticalAlign: "top", padding: "6px 10px" } as const;

type Tab = "student" | "teacher" | "class";
type Confirm = { kind: "end"; licence: Licence } | { kind: "classOff"; cl: ClassLicence };

/** The licences of ONE course in the selected school (group 5d), for its school admins only (the owner sees numbers only,
 *  on the course page). Give a licence to a student or a teacher, or to a whole class; end one; see the waiting line and
 *  the licences that ended. Every change asks the server, which answers with the whole course again. */
export function LicencesPage() {
  const { t, i18n } = useTranslation();
  const { courseId = "" } = useParams();
  const { current } = useSchool();
  const schoolId = current?.id ?? "";
  const [data, setData] = useState<CourseLicences | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<Tab>("student");
  const [confirm, setConfirm] = useState<Confirm | null>(null);

  useEffect(() => {
    if (!schoolId) return;
    let live = true;
    setData(null);
    setError(null);
    api.licences.get(schoolId, courseId).then((d) => live && setData(d)).catch((e) => live && setError(contentErrorKey(e)));
    return () => {
      live = false;
    };
  }, [schoolId, courseId]);

  /** Run one change; on success show what the server returns and say what happened (`done` reads the new state). */
  const run = useCallback(async (change: () => Promise<CourseLicences>, done: (d: CourseLicences) => string) => {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const d = await change();
      setData(d);
      setMessage(done(d));
      return true;
    } catch (e) {
      setError(contentErrorKey(e));
      return false;
    } finally {
      setBusy(false);
    }
  }, []);

  if (!schoolId) return <NoSchool />;
  const day = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString(i18n.language) : "");

  if (!data) {
    return (
      <main style={{ padding: 24, maxInlineSize: 1000, marginInline: "auto" }}>
        <p><Link to="/our-content">{t("licences.back")}</Link></p>
        {error ? <p role="alert">{t(error)}</p> : <p role="status">{t("common.loading")}</p>}
      </main>
    );
  }

  async function give(person: UserRow, role: "student" | "teacher") {
    await run(() => api.licences.give(schoolId, courseId, person.id, role), (d) => {
      const row = d.people.find((p) => p.user_id === person.id && p.role === role);
      return row?.state === "waiting"
        ? t("licences.waitingNow", { name: person.display_name, place: row.waiting_position ?? "" })
        : t("licences.givenNow", { name: person.display_name });
    });
  }

  async function confirmed() {
    const c = confirm;
    setConfirm(null);
    if (!c) return;
    if (c.kind === "end") await run(() => api.licences.end(schoolId, c.licence.id), () => t("licences.endedNow", { name: c.licence.name }));
    if (c.kind === "classOff") await run(() => api.licences.classOff(schoolId, c.cl.id), () => t("licences.classes.offNow", { name: c.cl.class_name }));
  }

  const of = (used: number, seats: number | null) =>
    seats === null ? t("licences.usedUnlimited", { used }) : t("licences.usedOf", { used, seats });
  const rows = data.people.filter((p) => tab !== "class" && p.role === tab);
  const holders = new Set(data.people.map((p) => `${p.role}:${p.user_id}`));

  return (
    <main style={{ padding: 24, maxInlineSize: 1000, marginInline: "auto" }}>
      <p><Link to="/our-content">{t("licences.back")}</Link></p>
      <h1>{t("licences.title", { course: data.title })}</h1>
      <p>{t("licences.intro")}</p>
      {!data.grant_live && <p role="note">{t("licences.notLive")}</p>}
      <LicenceNotices notices={data.notices} busy={busy}
        onDismiss={(n) => void run(async () => {
          await api.licences.dismiss(schoolId, n.id);
          return api.licences.get(schoolId, courseId);
        }, () => t("licences.notices.dismissedNow"))} />
      {error && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(error)}</p>}
      {message && <p role="status">{message}</p>}

      <SpCard>
        <h2>{t("licences.seatsTitle")}</h2>
        <dl style={{ display: "grid", gridTemplateColumns: "max-content 1fr", gap: "4px 16px", marginBlock: 0 }}>
          <dt>{t("licences.students")}</dt>
          <dd style={{ margin: 0 }}>
            {of(data.students_used, data.student_seats)}
            {data.students_waiting > 0 && <> · {t("licences.waitingCount", { count: data.students_waiting })}</>}
          </dd>
          <dt>{t("licences.teachers")}</dt>
          <dd style={{ margin: 0 }}>{of(data.teachers_used, data.teacher_seats)}</dd>
        </dl>
        <p><small>{t("licences.seatsHelp")}</small></p>
      </SpCard>

      <SpCard>
        <SpSegmented<Tab> ariaLabel={t("licences.show")} value={tab} onChange={setTab} options={[
          { value: "student", label: t("licences.students") },
          { value: "teacher", label: t("licences.teachers") },
          { value: "class", label: t("licences.classes.title") },
        ]} />
        {tab === "class" ? (
          <ClassesPanel schoolId={schoolId} data={data} busy={busy}
            onOn={(c) => void run(() => api.licences.classOn(schoolId, courseId, c.id), () => t("licences.classes.onNow", { name: c.name }))}
            onOff={(cl) => setConfirm({ kind: "classOff", cl })} />
        ) : (
          <>
            <GivePanel key={tab} schoolId={schoolId} role={tab} busy={busy} holders={holders} onGive={(p) => void give(p, tab)} />
            <h3>{t(tab === "student" ? "licences.studentsWith" : "licences.teachersWith")}</h3>
            {rows.length === 0 ? (
              <p>{t("licences.noneYet")}</p>
            ) : (
              <table>
                <thead>
                  <tr>
                    <th scope="col" style={CELL}>{t("licences.name")}</th>
                    <th scope="col" style={CELL}>{t("licences.from")}</th>
                    <th scope="col" style={CELL}>{t("licences.state")}</th>
                    <th scope="col" style={CELL}>{t("licences.since")}</th>
                    <th scope="col" style={CELL}>{t("content.course.actions")}</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((p) => (
                    <tr key={p.id}>
                      <td style={CELL}>{p.name}</td>
                      <td style={CELL}>{p.source === "class" ? t("licences.fromClass", { name: p.class_name ?? "" }) : t("licences.byHand")}</td>
                      <td style={CELL}>
                        {p.state === "live" ? (
                          <SpBadge tone="success">{t("licences.stateLive")}</SpBadge>
                        ) : (
                          <SpBadge tone="warning">{t("licences.stateWaiting", { place: p.waiting_position ?? "" })}</SpBadge>
                        )}
                      </td>
                      <td style={CELL}>{day(p.state === "live" ? p.started_at : p.created_at)}</td>
                      <td style={CELL}>
                        {p.source === "person" ? (
                          <SpButton variant="tertiary" disabled={busy} onClick={() => setConfirm({ kind: "end", licence: p })}
                            aria-label={t("licences.endNamed", { name: p.name })}>
                            {t("licences.end")}
                          </SpButton>
                        ) : (
                          <small>{t("licences.fromClassHelp")}</small>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </>
        )}
      </SpCard>

      <SpCard>
        <details>
          <summary>{t("licences.endedTitle", { count: data.ended.length })}</summary>
          {data.ended.length === 0 ? (
            <p>{t("licences.endedNone")}</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th scope="col" style={CELL}>{t("licences.name")}</th>
                  <th scope="col" style={CELL}>{t("licences.role")}</th>
                  <th scope="col" style={CELL}>{t("licences.endedOn")}</th>
                  <th scope="col" style={CELL}>{t("licences.why")}</th>
                </tr>
              </thead>
              <tbody>
                {data.ended.map((p) => (
                  <tr key={p.id}>
                    <td style={CELL}>{p.name}</td>
                    <td style={CELL}>{t(`roles.${p.role}`)}</td>
                    <td style={CELL}>{day(p.ended_at)}</td>
                    <td style={CELL}>{t(`licences.reason.${p.ended_reason ?? "revoked"}`, { name: p.class_name ?? "" })}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </details>
      </SpCard>

      <Modal open={confirm !== null} onClose={() => setConfirm(null)}
        title={confirm?.kind === "end" ? t("licences.endNamed", { name: confirm.licence.name })
          : confirm ? t("licences.classes.offNamed", { name: confirm.cl.class_name }) : ""}
        footer={<SpButton variant="secondary" onClick={() => setConfirm(null)}>{t("dialog.cancel")}</SpButton>}>
        {confirm?.kind === "end" && <p>{t("licences.endBody", { name: confirm.licence.name })}</p>}
        {confirm?.kind === "classOff" && <p>{t("licences.classes.offBody", { name: confirm.cl.class_name, count: confirm.cl.students })}</p>}
        <SpButton onClick={() => void confirmed()}>
          {confirm?.kind === "end" ? t("licences.end") : t("licences.classes.off")}
        </SpButton>
      </Modal>
    </main>
  );
}

/** Search the school's students (or teachers) by name and give a licence by hand. */
function GivePanel({ schoolId, role, busy, holders, onGive }: {
  schoolId: string;
  role: "student" | "teacher";
  busy: boolean;
  holders: Set<string>;
  onGive: (p: UserRow) => void;
}) {
  const { t } = useTranslation();
  const [q, setQ] = useState("");
  const [found, setFound] = useState<UserRow[] | null>(null);
  const [failed, setFailed] = useState(false);

  async function search(e: FormEvent) {
    e.preventDefault();
    setFailed(false);
    try {
      setFound((await peopleApi(schoolId).list(q.trim(), role)).filter((u) => u.active));
    } catch {
      setFailed(true);
      setFound(null);
    }
  }

  return (
    <div style={{ marginBlock: 16 }}>
      <h3>{t(role === "student" ? "licences.giveStudent" : "licences.giveTeacher")}</h3>
      {role === "teacher" && <p>{t("licences.teacherHelp")}</p>}
      <form onSubmit={search} role="search" style={{ display: "flex", gap: 8, alignItems: "end", flexWrap: "wrap" }}>
        <div className="field">
          <label htmlFor="licence-search">{t("licences.searchLabel")}</label>
          <SpInput id="licence-search" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <SpButton type="submit" variant="secondary">{t("licences.search")}</SpButton>
      </form>
      {failed && <p role="alert">{t("auth.errors.generic")}</p>}
      {found !== null && (found.length === 0 ? (
        <p role="status">{t("licences.searchNone")}</p>
      ) : (
        <ul style={{ listStyle: "none", padding: 0, display: "grid", gap: 6 }}>
          {found.map((u) => (
            <li key={u.id} style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
              <span>{u.display_name}{u.username && <> <small dir="ltr">({u.username})</small></>}</span>
              {holders.has(`${role}:${u.id}`) ? (
                <small>{t("licences.alreadyHas")}</small>
              ) : (
                <SpButton variant="tertiary" disabled={busy} onClick={() => onGive(u)}
                  aria-label={t("licences.giveNamed", { name: u.display_name })}>
                  {t("licences.give")}
                </SpButton>
              )}
            </li>
          ))}
        </ul>
      ))}
    </div>
  );
}

/** Whole classes: every student of a licensed class gets a licence (or waits for a seat); leaving the class ends it. */
function ClassesPanel({ schoolId, data, busy, onOn, onOff }: {
  schoolId: string;
  data: CourseLicences;
  busy: boolean;
  onOn: (c: ClassRow) => void;
  onOff: (cl: ClassLicence) => void;
}) {
  const { t, i18n } = useTranslation();
  const [classes, setClasses] = useState<ClassRow[]>([]);
  const [chosen, setChosen] = useState("");

  useEffect(() => {
    api.classes.list(schoolId).then(setClasses).catch(() => setClasses([]));
  }, [schoolId]);

  const on = new Set(data.classes.map((c) => c.class_id));
  const choices = classes.filter((c) => !c.archived && !on.has(c.id));
  const day = (iso: string) => new Date(iso).toLocaleDateString(i18n.language);

  function submit(e: FormEvent) {
    e.preventDefault();
    const c = choices.find((x) => x.id === chosen);
    if (c) {
      onOn(c);
      setChosen("");
    }
  }

  return (
    <div style={{ marginBlock: 16 }}>
      <h3>{t("licences.classes.give")}</h3>
      <p>{t("licences.classes.help")}</p>
      <form onSubmit={submit} style={{ display: "flex", gap: 8, alignItems: "end", flexWrap: "wrap" }}>
        <div className="field">
          <label htmlFor="licence-class">{t("licences.classes.class")}</label>
          <SpSelect id="licence-class" value={chosen} onChange={(e) => setChosen(e.target.value)}>
            <option value="">{t("licences.classes.choose")}</option>
            {choices.map((c) => (
              <option key={c.id} value={c.id}>{t("licences.classes.option", { name: c.name, count: c.student_count })}</option>
            ))}
          </SpSelect>
        </div>
        <SpButton type="submit" disabled={busy || !chosen}>{t("licences.classes.on")}</SpButton>
      </form>
      <h3>{t("licences.classes.list")}</h3>
      {data.classes.length === 0 ? (
        <p>{t("licences.classes.none")}</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th scope="col" style={CELL}>{t("licences.classes.class")}</th>
              <th scope="col" style={CELL}>{t("licences.classes.students")}</th>
              <th scope="col" style={CELL}>{t("licences.since")}</th>
              <th scope="col" style={CELL}>{t("content.course.actions")}</th>
            </tr>
          </thead>
          <tbody>
            {data.classes.map((cl) => (
              <tr key={cl.id}>
                <td style={CELL}>{cl.class_name}</td>
                <td style={CELL}>{cl.students}</td>
                <td style={CELL}>{day(cl.started_at)}</td>
                <td style={CELL}>
                  <SpButton variant="tertiary" disabled={busy} onClick={() => onOff(cl)}
                    aria-label={t("licences.classes.offNamed", { name: cl.class_name })}>
                    {t("licences.classes.off")}
                  </SpButton>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
