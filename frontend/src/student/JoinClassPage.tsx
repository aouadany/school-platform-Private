import { useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { useSchool } from "../schools/SchoolContext";
import { ApiError, api, type JoinRequest } from "../shared/api";
import { SpButton, SpInput } from "../shared/primitives";

/** A student types a join code. The answer is plain: waiting for the teacher, already in, or "not valid" (the same words
 *  for every bad code, so a code's existence is not revealed). Waiting requests can be withdrawn. */
export function JoinClassPage() {
  const { t } = useTranslation();
  const { current } = useSchool();
  const schoolId = current?.id;
  const [code, setCode] = useState("");
  const [message, setMessage] = useState<{ key: string; name?: string; alert: boolean } | null>(null);
  const [waiting, setWaiting] = useState<JoinRequest[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!schoolId) return;
    let live = true;
    api.joins.mine(schoolId).then((r) => live && setWaiting(r)).catch(() => undefined);
    return () => {
      live = false;
    };
  }, [schoolId]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!schoolId || !code.trim()) return;
    setBusy(true);
    setMessage(null);
    try {
      const r = await api.joins.redeem(schoolId, code);
      setMessage({ key: r.result === "waiting" ? "joins.student.waiting" : "joins.student.alreadyIn", name: r.class_name, alert: false });
      setCode("");
      setWaiting(await api.joins.mine(schoolId));
    } catch (err) {
      const status = err instanceof ApiError ? err.status : 0;
      setMessage({ key: status === 429 ? "joins.student.tooMany" : status === 404 ? "joins.student.notValid" : "joins.student.failed", alert: true });
    } finally {
      setBusy(false);
    }
  }

  async function withdraw(r: JoinRequest) {
    if (!schoolId) return;
    try {
      setWaiting(await api.joins.withdraw(schoolId, r.class_id));
      setMessage({ key: "joins.student.withdrawn", name: r.class_name, alert: false });
    } catch {
      setMessage({ key: "joins.student.failed", alert: true });
    }
  }

  return (
    <main style={{ maxInlineSize: 640, marginInline: "auto", padding: 24 }}>
      <p><Link to="/my-classes">{t("classes.detail.backMine")}</Link></p>
      <h1>{t("joins.student.title")}</h1>
      <p>{t("joins.student.intro")}</p>
      <form onSubmit={submit}>
        <div className="field">
          <label htmlFor="join-code">{t("joins.student.codeLabel")}</label>
          <SpInput id="join-code" dir="ltr" autoComplete="off" autoCapitalize="characters" spellCheck={false} maxLength={20}
            value={code} onChange={(e) => setCode(e.target.value)} />
        </div>
        <SpButton type="submit" disabled={busy || !code.trim()}>{t("joins.student.submit")}</SpButton>
      </form>
      {message && (
        <p role={message.alert ? "alert" : "status"} style={message.alert ? { color: "var(--sp-danger)" } : undefined}>
          {t(message.key, { name: message.name })}
        </p>
      )}
      {waiting.length > 0 && (
        <>
          <h2>{t("joins.student.waitingTitle")}</h2>
          <ul>
            {waiting.map((r) => (
              <li key={r.class_id}>
                {r.class_name} — {t("joins.student.waitingFor")}{" "}
                <SpButton variant="tertiary" onClick={() => withdraw(r)} aria-label={t("joins.student.withdrawNamed", { name: r.class_name })}>
                  {t("joins.student.withdraw")}
                </SpButton>
              </li>
            ))}
          </ul>
        </>
      )}
    </main>
  );
}
