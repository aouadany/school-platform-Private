import { useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";

import { useSchool } from "../schools/SchoolContext";
import { ApiError, api, type MyJoin } from "../shared/api";
import { SpButton, SpInput } from "../shared/primitives";

/** A student types a join code. The CODE decides the school (the student must be a student there), so this page does not
 *  depend on the school chosen in the header. The answer is plain: waiting for the teacher, already in, or "not valid"
 *  (the same words for every bad code). Below, the student's own requests with their state, in words: Waiting (with
 *  Withdraw), Refused, Approved (with a link to the class). */
export function JoinClassPage() {
  const { t } = useTranslation();
  const { current, select } = useSchool();
  const nav = useNavigate();
  const [code, setCode] = useState("");
  const [message, setMessage] = useState<{ key: string; name?: string; alert: boolean } | null>(null);
  const [mine, setMine] = useState<MyJoin[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    api.joins.mine().then((r) => live && setMine(r)).catch(() => undefined);
    return () => {
      live = false;
    };
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!code.trim()) return;
    setBusy(true);
    setMessage(null);
    try {
      const r = await api.joins.redeem(code);
      const key = { waiting: "joins.student.waiting", already_asked: "joins.student.alreadyAsked", already_in: "joins.student.alreadyIn" }[r.result];
      setMessage({ key, name: r.class_name, alert: false });
      setCode("");
      setMine(await api.joins.mine());
    } catch (err) {
      const status = err instanceof ApiError ? err.status : 0;
      setMessage({ key: status === 429 ? "joins.student.tooMany" : status === 404 ? "joins.student.notValid" : "joins.student.failed", alert: true });
    } finally {
      setBusy(false);
    }
  }

  async function withdraw(r: MyJoin) {
    try {
      setMine(await api.joins.withdraw(r.class_id));
      setMessage({ key: "joins.student.withdrawn", name: r.class_name, alert: false });
    } catch {
      setMessage({ key: "joins.student.failed", alert: true });
    }
  }

  // The class lives under its own school: when that is not the school shown in the header, switch to it first.
  function openClass(r: MyJoin) {
    if (r.school_id !== current?.id) select(r.school_id);
    nav(`/classes/${r.class_id}`);
  }

  const several = new Set(mine.map((r) => r.school_id)).size > 1 || mine.some((r) => r.school_id !== current?.id);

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
      {mine.length > 0 && (
        <>
          <h2>{t("joins.student.myRequests")}</h2>
          <ul style={{ listStyle: "none", padding: 0 }}>
            {mine.map((r) => (
              <li key={r.class_id} style={{ marginBlock: 10 }}>
                <strong>{r.class_name}</strong>{several ? ` (${r.school_name})` : ""} — {t(`joins.student.status.${r.status}`)}{" "}
                {r.status === "waiting" && (
                  <SpButton variant="tertiary" onClick={() => withdraw(r)} aria-label={t("joins.student.withdrawNamed", { name: r.class_name })}>
                    {t("joins.student.withdraw")}
                  </SpButton>
                )}
                {(r.status === "approved" || r.status === "added") && (
                  <SpButton variant="tertiary" onClick={() => openClass(r)} aria-label={t("joins.student.openNamed", { name: r.class_name })}>
                    {t("joins.student.open")}
                  </SpButton>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
    </main>
  );
}
