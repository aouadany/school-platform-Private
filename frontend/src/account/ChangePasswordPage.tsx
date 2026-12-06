import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { authErrorKey } from "../auth/errors";
import { api } from "../shared/api";
import { PasswordField } from "../shared/PasswordField";
import { SpButton, SpCard } from "../shared/primitives";

export const MIN_PASSWORD_LENGTH = 10;

/** Self-service password change; also where a person with a temporary password is sent first. Source idea: learnstick
 *  e820849e frontend/src/account/ChangePasswordPage.tsx (rewritten). */
export function ChangePasswordPage() {
  const { t } = useTranslation();
  const { user, reload } = useAuth();
  const nav = useNavigate();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const forced = user?.must_change_password ?? false;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (next.length < MIN_PASSWORD_LENGTH) return setError("account.password.tooShort");
    if (next !== again) return setError("account.password.mismatch");
    if (next === current) return setError("account.password.same");
    setBusy(true);
    setError(null);
    try {
      await api.changePassword(current, next);
      await reload();
      nav("/", { replace: true });
    } catch (err) {
      setError(authErrorKey(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main style={{ maxInlineSize: 480, marginInline: "auto", padding: 24 }}>
      <h1>{t(forced ? "account.password.titleForced" : "account.password.title")}</h1>
      {forced && <p role="status">{t("account.password.forcedBody")}</p>}
      <SpCard>
        <form onSubmit={submit} noValidate>
          <PasswordField label={t("account.password.current")} autoComplete="current-password" value={current}
            onChange={(e) => setCurrent(e.target.value)} />
          <PasswordField label={t("account.password.new", { count: MIN_PASSWORD_LENGTH })} autoComplete="new-password"
            value={next} onChange={(e) => setNext(e.target.value)} />
          <PasswordField label={t("account.password.again")} autoComplete="new-password" value={again}
            onChange={(e) => setAgain(e.target.value)} />
          {error && (
            <p role="alert" style={{ color: "var(--sp-danger)" }}>
              {t(error, { count: MIN_PASSWORD_LENGTH })}
            </p>
          )}
          <SpButton type="submit" disabled={busy}>
            {t("account.password.submit")}
          </SpButton>
        </form>
      </SpCard>
    </main>
  );
}
