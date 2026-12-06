import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Navigate, useNavigate } from "react-router-dom";

import { LanguageSwitcher } from "../shared/LanguageSwitcher";
import { PasswordField } from "../shared/PasswordField";
import { SpButton, SpCard, SpEyebrow, SpInput } from "../shared/primitives";
import { ThemeSwitcher } from "../shared/ThemeSwitcher";
import { useAuth } from "./AuthContext";
import { authErrorKey } from "./errors";

/** Sign-in screen: an email or (for a student without one) a username, and a password. Source idea: learnstick e820849e
 *  frontend/src/auth/LoginPage.tsx (rewritten). No demo credentials are ever prefilled. */
export function LoginPage() {
  const { t } = useTranslation();
  const { signIn, user } = useAuth();
  const nav = useNavigate();
  const [ident, setIdent] = useState("");
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to={user.must_change_password ? "/change-password" : "/"} replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!ident.trim() || !password) {
      setError("auth.errors.missing");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const me = await signIn(ident.trim(), password, remember);
      nav(me.must_change_password ? "/change-password" : "/", { replace: true });
    } catch (err) {
      setError(authErrorKey(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main style={{ maxInlineSize: 420, marginInline: "auto", padding: 24 }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <SpEyebrow dot>{t("brand")}</SpEyebrow>
        <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
          <LanguageSwitcher arabic />
          <ThemeSwitcher />
        </div>
      </header>
      <h1>{t("auth.login.title")}</h1>
      <SpCard hero>
        <form onSubmit={submit} noValidate>
          <div className="field">
            <label htmlFor="login-ident">{t("auth.login.ident")}</label>
            <SpInput id="login-ident" autoComplete="username" autoCapitalize="none" value={ident}
              onChange={(e) => setIdent(e.target.value)} />
          </div>
          <PasswordField label={t("auth.login.password")} autoComplete="current-password" value={password}
            onChange={(e) => setPassword(e.target.value)} />
          <label htmlFor="login-remember" style={{ display: "flex", gap: 8, alignItems: "center", marginBlock: 12 }}>
            <input id="login-remember" type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
            {t("auth.login.remember")}
          </label>
          {error && (
            <p role="alert" style={{ color: "var(--sp-danger)" }}>
              {t(error)}
            </p>
          )}
          <SpButton type="submit" disabled={busy}>
            {busy ? t("auth.login.submitting") : t("auth.login.submit")}
          </SpButton>
        </form>
      </SpCard>
    </main>
  );
}
