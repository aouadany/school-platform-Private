import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { api, type CodeRow, type JoinRequest } from "../shared/api";
import { SpButton, SpCard, SpInput } from "../shared/primitives";
import { classErrorKey } from "./classErrors";

/** Join requests and join codes of one class, for the people who may decide (a teacher of the class, a school admin).
 *  Approve or refuse a waiting request; make a code with an expiry and an optional number of uses, copy it, revoke it. */
export function ClassJoins({ schoolId, classId, archived, onChanged }: {
  schoolId: string;
  classId: string;
  archived: boolean;
  /** The class changed (a student was approved): the page reloads its student list and counts. */
  onChanged: () => void;
}) {
  const { t, i18n } = useTranslation();
  const [requests, setRequests] = useState<JoinRequest[] | null>(null);
  const [codes, setCodes] = useState<CodeRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [days, setDays] = useState("7");
  const [uses, setUses] = useState("");
  const [copied, setCopied] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [r, c] = await Promise.all([api.joins.requests(schoolId, classId), api.joins.codes(schoolId, classId)]);
      setRequests(r);
      setCodes(c);
      setError(null);
    } catch (e) {
      setError(classErrorKey(e));
    }
  }, [schoolId, classId]);
  useEffect(() => {
    void load();
  }, [load]);

  async function decide(r: JoinRequest, approve: boolean) {
    setError(null);
    setStatus(null);
    try {
      await api.joins.decide(schoolId, classId, r.student_id, approve);
      setStatus(t(approve ? "joins.approved" : "joins.refused", { name: r.display_name }));
      await load();
      if (approve) onChanged();
    } catch (e) {
      setError(classErrorKey(e));
      await load();
    }
  }

  async function make(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setStatus(null);
    const d = Number(days);
    const m = uses.trim() === "" ? null : Number(uses);
    if (!Number.isInteger(d) || d < 1 || d > 90 || (m !== null && (!Number.isInteger(m) || m < 1 || m > 1000))) {
      setError("joins.badNumbers");
      return;
    }
    try {
      await api.joins.makeCode(schoolId, classId, { expires_in_days: d, max_uses: m });
      await load();
    } catch (err) {
      setError(classErrorKey(err));
    }
  }

  async function revoke(c: CodeRow) {
    setError(null);
    try {
      await api.joins.revokeCode(schoolId, classId, c.id);
      await load();
    } catch (err) {
      setError(classErrorKey(err));
    }
  }

  async function copy(c: CodeRow) {
    try {
      await navigator.clipboard.writeText(c.code);
      setCopied(c.id);
    } catch {
      setCopied(null); // the code stays on screen to be read out or copied by hand
    }
  }

  const when = (iso: string) => new Date(iso).toLocaleString(i18n.language);

  return (
    <>
      <SpCard>
        <h2>{t("joins.requestsTitle")}{requests && requests.length > 0 ? ` (${requests.length})` : ""}</h2>
        {error && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(error)}</p>}
        {status && <p role="status">{status}</p>}
        {requests !== null && requests.length === 0 && <p>{t("joins.noRequests")}</p>}
        {requests !== null && requests.length > 0 && (
          <ul>
            {requests.map((r) => (
              <li key={r.student_id} style={{ marginBlock: 8 }}>
                {r.display_name}{r.username ? ` (${r.username})` : ""}{r.requested_at ? ` — ${when(r.requested_at)}` : ""}{" "}
                <SpButton variant="tertiary" onClick={() => decide(r, true)} disabled={archived}
                  aria-label={t("joins.approveNamed", { name: r.display_name })}>{t("joins.approve")}</SpButton>
                <SpButton variant="tertiary" onClick={() => decide(r, false)}
                  aria-label={t("joins.refuseNamed", { name: r.display_name })}>{t("joins.refuse")}</SpButton>
              </li>
            ))}
          </ul>
        )}
      </SpCard>

      <SpCard>
        <h2>{t("joins.codesTitle")}</h2>
        <p>{t("joins.codesIntro")}</p>
        {!archived && (
          <form onSubmit={make} noValidate style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "end" }}>
            <div className="field">
              <label htmlFor="jc-days">{t("joins.days")}</label>
              <SpInput id="jc-days" type="number" min={1} max={90} inputMode="numeric" value={days} onChange={(e) => setDays(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="jc-uses">{t("joins.maxUses")}</label>
              <SpInput id="jc-uses" type="number" min={1} max={1000} inputMode="numeric" value={uses}
                onChange={(e) => setUses(e.target.value)} aria-describedby="jc-uses-hint" />
              <small id="jc-uses-hint">{t("joins.maxUsesHint")}</small>
            </div>
            <SpButton type="submit">{t("joins.makeCode")}</SpButton>
          </form>
        )}
        {codes !== null && codes.length === 0 && <p>{t("joins.noCodes")}</p>}
        {codes !== null && codes.length > 0 && (
          <ul style={{ listStyle: "none", padding: 0 }}>
            {codes.map((c) => (
              <li key={c.id} style={{ marginBlock: 12 }}>
                <code dir="ltr" style={{ fontSize: "1.3em", letterSpacing: "0.1em" }}>{c.code}</code>{" "}
                {/* The state is written out, never colour alone. */}
                <strong>{t(`joins.state.${c.state}`)}</strong>
                <div>
                  <small>
                    {t("joins.expires", { when: when(c.expires_at) })} · {t("joins.usedOf", { uses: c.uses, max: c.max_uses ?? "∞" })}
                  </small>
                </div>
                {c.state === "active" && (
                  <div>
                    <SpButton variant="tertiary" onClick={() => copy(c)} aria-label={t("joins.copyNamed", { code: c.code })}>
                      {copied === c.id ? t("joins.copied") : t("joins.copy")}
                    </SpButton>
                    <SpButton variant="tertiary" onClick={() => revoke(c)} aria-label={t("joins.revokeNamed", { code: c.code })}>
                      {t("joins.revoke")}
                    </SpButton>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </SpCard>
    </>
  );
}
