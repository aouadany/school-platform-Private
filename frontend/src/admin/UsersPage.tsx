import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { authErrorKey } from "../auth/errors";
import { heldRoles, roleKeys } from "../auth/roles";
import { api, ApiError, type ChildRow, type UserRow } from "../shared/api";
import { Modal } from "../shared/Modal";
import { SpBadge, SpButton, SpCard, SpInput, SpSelect } from "../shared/primitives";

const CELL = { textAlign: "start", verticalAlign: "middle", padding: "8px 12px" } as const;

/** Only role is Student: a child cannot be a parent, so no "Link a child" on this row. */
function studentOnly(u: UserRow): boolean {
  const held = heldRoles(u);
  return held.length === 1 && held[0] === "student";
}

const CREATABLE = ["school_admin", "coordinator", "teacher", "student", "parent"] as const;

/** Owner -> Users: list, create (the temporary password is shown ONCE), reset password, deactivate. Source idea:
 *  learnstick e820849e frontend/src/admin/UsersPage.tsx + ResetPasswordModal.tsx (rewritten, much smaller). Owner only
 *  for now; school admins get a school-scoped version in group 3. */
export function UsersPage() {
  const { t } = useTranslation();
  const [rows, setRows] = useState<UserRow[]>([]);
  const [q, setQ] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [reveal, setReveal] = useState<{ who: string; password: string } | null>(null);
  const [form, setForm] = useState({ first: "", last: "", email: "", role: "" as string });

  const load = useCallback(async () => {
    try {
      setRows(await api.admin.listUsers(q));
    } catch (e) {
      setError(authErrorKey(e));
    }
  }, [q]);
  useEffect(() => {
    void load();
  }, [load]);

  async function create(e: FormEvent) {
    e.preventDefault();
    if (!form.role) return;
    setError(null);
    try {
      const made = await api.admin.createUser({
        first_name: form.first.trim(),
        last_name: form.last.trim(),
        role: form.role,
        ...(form.email.trim() ? { email: form.email.trim() } : {}),
      });
      setReveal({ who: made.display_name, password: made.temporary_password });
      setForm({ first: "", last: "", email: "", role: form.role });
      await load();
    } catch (err) {
      setError(authErrorKey(err));
    }
  }

  async function reset(u: UserRow) {
    if (!window.confirm(t("admin.users.confirmReset", { name: u.display_name }))) return;
    try {
      const r = await api.admin.resetPassword(u.id);
      setReveal({ who: u.display_name, password: r.temporary_password });
    } catch (err) {
      setError(authErrorKey(err));
    }
  }

  // "Link a child": the parent whose dialog is open, their linked children, the students to pick from.
  const [linking, setLinking] = useState<UserRow | null>(null);
  const [children, setChildren] = useState<ChildRow[]>([]);
  const [students, setStudents] = useState<UserRow[]>([]);
  const [pick, setPick] = useState("");
  const [linkError, setLinkError] = useState<string | null>(null);

  async function openLink(parent: UserRow) {
    setLinkError(null);
    setPick("");
    setLinking(parent);
    try {
      const [kids, all] = await Promise.all([api.admin.listChildren(parent.id), api.admin.listUsers("", "student")]);
      setChildren(kids);
      setStudents(all.filter((s) => s.id !== parent.id));
    } catch (err) {
      setLinkError(authErrorKey(err));
    }
  }

  function linkErrorKey(err: unknown): string {
    if (err instanceof ApiError && err.status === 409) return "admin.users.link.duplicate";
    if (err instanceof ApiError && err.status === 422) return "admin.users.link.refused";
    return authErrorKey(err);
  }

  async function link() {
    if (!linking || !pick) return;
    setLinkError(null);
    try {
      await api.admin.linkChild(linking.id, pick);
      setChildren(await api.admin.listChildren(linking.id));
      setPick("");
      await load();
    } catch (err) {
      setLinkError(linkErrorKey(err));
    }
  }

  async function unlink(child: ChildRow) {
    if (!linking) return;
    setLinkError(null);
    try {
      await api.admin.unlinkChild(linking.id, child.id);
      setChildren(await api.admin.listChildren(linking.id));
      await load();
    } catch (err) {
      setLinkError(linkErrorKey(err));
    }
  }

  async function toggle(u: UserRow) {
    try {
      await api.admin.setActive(u.id, !u.active);
      await load();
    } catch (err) {
      setError(authErrorKey(err));
    }
  }

  return (
    <main style={{ maxInlineSize: 960, marginInline: "auto", padding: 24 }}>
      <h1>{t("admin.users.title")}</h1>
      <SpCard>
        <h2>{t("admin.users.create")}</h2>
        <form onSubmit={create} style={{ display: "grid", gap: 12, gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))" }}>
          <div className="field">
            <label htmlFor="nu-first">{t("account.firstName")}</label>
            <SpInput id="nu-first" required value={form.first} onChange={(e) => setForm({ ...form, first: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="nu-last">{t("account.lastName")}</label>
            <SpInput id="nu-last" value={form.last} onChange={(e) => setForm({ ...form, last: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="nu-email">{t("account.email")}</label>
            <SpInput id="nu-email" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
            {form.role === "student" && <small>{t("admin.users.emailHint")}</small>}
          </div>
          <div className="field">
            <label htmlFor="nu-role">{t("account.role")}</label>
            <SpSelect id="nu-role" required value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
              <option value="">{t("admin.users.chooseRole")}</option>
              {CREATABLE.map((r) => (
                <option key={r} value={r}>{t(`roles.${r}`)}</option>
              ))}
            </SpSelect>
          </div>
          <div style={{ alignSelf: "end" }}>
            <SpButton type="submit" disabled={!form.role}>{t("admin.users.createSubmit")}</SpButton>
          </div>
        </form>
      </SpCard>
      {error && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(error)}</p>}
      <div className="field" style={{ marginBlock: 16 }}>
        <label htmlFor="user-search">{t("admin.users.search")}</label>
        <SpInput id="user-search" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <div style={{ overflowX: "auto" }}>
        <table style={{ inlineSize: "100%", borderCollapse: "collapse" }}>
          <thead>
            <tr>
              <th scope="col" style={CELL}>{t("admin.users.name")}</th>
              <th scope="col" style={CELL}>{t("account.role")}</th>
              <th scope="col" style={CELL}>{t("admin.users.signIn")}</th>
              <th scope="col" style={CELL}>{t("admin.users.status")}</th>
              <th scope="col" style={CELL}>{t("admin.users.actions")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((u) => (
              <tr key={u.id}>
                <td style={CELL}>{u.display_name}</td>
                <td style={CELL}>{roleKeys(u).map((k) => t(k)).join(", ")}</td>
                <td style={CELL}>{u.username ?? u.email}</td>
                <td style={CELL}>
                  <SpBadge tone={u.active ? "success" : "neutral"}>
                    {u.active ? t("admin.users.active") : t("admin.users.inactive")}
                  </SpBadge>{" "}
                  {u.must_change_password && <SpBadge tone="warning">{t("admin.users.tempPassword")}</SpBadge>}
                </td>
                <td style={CELL}>
                  {u.role !== "owner" && (
                    <div style={{ display: "flex", flexWrap: "wrap", marginInlineStart: -8 }}>
                      <SpButton variant="tertiary" onClick={() => reset(u)}>{t("admin.users.reset")}</SpButton>
                      {!studentOnly(u) && (
                        <SpButton variant="tertiary" onClick={() => openLink(u)}
                          aria-label={t("admin.users.link.openNamed", { name: u.display_name })}>
                          {t("admin.users.link.open")}
                        </SpButton>
                      )}
                      <SpButton variant="tertiary" onClick={() => toggle(u)}>
                        {u.active ? t("admin.users.deactivate") : t("admin.users.activate")}
                      </SpButton>
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Modal
        open={linking !== null}
        onClose={() => setLinking(null)}
        title={t("admin.users.link.title", { name: linking?.display_name })}
        footer={<SpButton onClick={() => setLinking(null)}>{t("dialog.close")}</SpButton>}
      >
        <h3>{t("admin.users.link.current")}</h3>
        {children.length === 0 ? (
          <p>{t("admin.users.link.none")}</p>
        ) : (
          <ul>
            {children.map((c) => (
              <li key={c.id}>
                {c.display_name}{" "}
                <SpButton variant="tertiary" onClick={() => unlink(c)}
                  aria-label={t("admin.users.link.unlinkNamed", { name: c.display_name })}>
                  {t("admin.users.link.unlink")}
                </SpButton>
              </li>
            ))}
          </ul>
        )}
        <div className="field">
          <label htmlFor="link-student">{t("admin.users.link.pick")}</label>
          <SpSelect id="link-student" value={pick} onChange={(e) => setPick(e.target.value)}>
            <option value="">{t("admin.users.link.choose")}</option>
            {students.filter((s) => !children.some((c) => c.id === s.id)).map((s) => (
              <option key={s.id} value={s.id}>{s.display_name}{s.username ? ` (${s.username})` : ""}</option>
            ))}
          </SpSelect>
        </div>
        {linkError && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(linkError)}</p>}
        <SpButton onClick={link} disabled={!pick}>{t("admin.users.link.submit")}</SpButton>
      </Modal>
      <Modal
        open={reveal !== null}
        onClose={() => setReveal(null)}
        title={t("admin.users.revealTitle")}
        footer={<SpButton onClick={() => setReveal(null)}>{t("dialog.close")}</SpButton>}
      >
        <p>{t("admin.users.revealBody", { name: reveal?.who })}</p>
        <p>
          <code dir="ltr" data-testid="temp-password" style={{ fontSize: "1.2em" }}>{reveal?.password}</code>
        </p>
        <p>{t("admin.users.revealNote")}</p>
      </Modal>
    </main>
  );
}
