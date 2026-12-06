import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { authErrorKey } from "../auth/errors";
import { isStudentOnly, roleKeys } from "../auth/roles";
import { api } from "../shared/api";
import { SpButton, SpCard, SpInput } from "../shared/primitives";

/** My account, for every role: name, email, username and the link to Change password. Staff edit their own name here;
 *  a student's name is changed by an admin. Source idea: learnstick e820849e frontend/src/account/MyAccountPage.tsx. */
export function MyAccountPage() {
  const { t } = useTranslation();
  const { user, setUser } = useAuth();
  const [first, setFirst] = useState(user?.first_name ?? "");
  const [last, setLast] = useState(user?.last_name ?? "");
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!user) return null;
  const canEditName = !isStudentOnly(user);

  async function save(e: FormEvent) {
    e.preventDefault();
    setSaved(false);
    setError(null);
    try {
      setUser(await api.updateName(first.trim(), last.trim()));
      setSaved(true);
    } catch (err) {
      setError(authErrorKey(err));
    }
  }

  return (
    <main style={{ maxInlineSize: 560, marginInline: "auto", padding: 24 }}>
      <h1>{t("account.title")}</h1>
      <SpCard>
        <form onSubmit={save}>
          <div className="field">
            <label htmlFor="acc-first">{t("account.firstName")}</label>
            <SpInput id="acc-first" value={first} disabled={!canEditName} onChange={(e) => setFirst(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="acc-last">{t("account.lastName")}</label>
            <SpInput id="acc-last" value={last} disabled={!canEditName} onChange={(e) => setLast(e.target.value)} />
          </div>
          {!canEditName && <p>{t("account.studentNameNote")}</p>}
          <dl style={{ margin: 0 }}>
            <dt style={{ fontWeight: 600 }}>{t("account.email")}</dt>
            <dd style={{ margin: "0 0 12px" }}>{user.email ?? t("account.noEmail")}</dd>
            {user.username && (
              <>
                <dt style={{ fontWeight: 600 }}>{t("account.username")}</dt>
                <dd style={{ margin: "0 0 12px" }}>{user.username}</dd>
              </>
            )}
            <dt style={{ fontWeight: 600 }}>{t("account.role")}</dt>
            <dd style={{ margin: "0 0 12px" }}>{roleKeys(user).map((k) => t(k)).join(", ")}</dd>
          </dl>
          {error && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(error)}</p>}
          {saved && <p role="status">{t("account.saved")}</p>}
          {canEditName && <SpButton type="submit">{t("account.save")}</SpButton>}
        </form>
      </SpCard>
      <p>
        <Link to="/change-password">{t("account.password.title")}</Link>
      </p>
    </main>
  );
}
