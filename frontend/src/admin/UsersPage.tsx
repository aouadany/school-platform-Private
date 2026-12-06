import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { authErrorKey } from "../auth/errors";
import { heldRoles, roleKeys } from "../auth/roles";
import { useSchool } from "../schools/SchoolContext";
import { ApiError, peopleApi, type ChildRow, type MembershipRow, type SchoolRow, type UserRow } from "../shared/api";
import { Modal } from "../shared/Modal";
import { SpBadge, SpButton, SpCard, SpInput, SpSelect } from "../shared/primitives";

const ALL_ROLES = ["school_admin", "coordinator", "teacher", "student", "parent"] as const;
const COORDINATOR_MAY_CREATE = ["teacher", "student", "parent"];
const SCHOOL_ROLES = ["school_admin", "coordinator", "teacher", "student"] as const;

const CELL = { textAlign: "start", verticalAlign: "middle", padding: "8px 12px" } as const;

/** Only role is Student: a child cannot be a parent, so no "Link a child" on this row. */
function studentOnly(u: UserRow): boolean {
  const held = heldRoles(u);
  return held.length === 1 && held[0] === "student";
}

function errorKey(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 409 && err.detail.includes("at least one")) return "admin.roles.lastAdmin";
    if (err.status === 409 && err.detail.includes("already has")) return "admin.roles.duplicate";
    if (err.status === 403) return "admin.users.notAllowed";
  }
  return authErrorKey(err);
}

interface Props {
  /** The school whose people are shown; null = the owner's "All people" view. */
  schoolId: string | null;
  /** What the signed-in person is in this school (the owner counts as school_admin everywhere). */
  myRoles: string[];
  /** Every school (used by the owner's All people view to pick where a role is added). */
  schools?: SchoolRow[];
}

/** People of one school (or, for the owner, everybody): list, create (the temporary password is shown ONCE), reset
 *  password, turn off, Link a child, Edit roles. What each button does is limited by the server; the screen only hides
 *  what the person could not do. Source idea: learnstick e820849e frontend/src/admin/UsersPage.tsx + ResetPasswordModal.tsx
 *  (rewritten, much smaller). */
export function UsersPage({ schoolId, myRoles, schools = [] }: Props) {
  const { t } = useTranslation();
  const api = useMemo(() => peopleApi(schoolId), [schoolId]);
  const isAdmin = myRoles.includes("school_admin");
  const creatable = isAdmin ? ALL_ROLES : ALL_ROLES.filter((r) => COORDINATOR_MAY_CREATE.includes(r));
  const [rows, setRows] = useState<UserRow[]>([]);
  const [q, setQ] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [reveal, setReveal] = useState<{ who: string; password: string } | null>(null);
  const [form, setForm] = useState({ first: "", last: "", email: "", role: "" as string });

  const load = useCallback(async () => {
    try {
      setRows(await api.list(q));
      setError(null);
    } catch (e) {
      setError(errorKey(e));
    }
  }, [api, q]);
  useEffect(() => {
    void load();
  }, [load]);

  async function create(e: FormEvent) {
    e.preventDefault();
    if (!form.role || !api.create) return;
    setError(null);
    try {
      const made = await api.create({
        first_name: form.first.trim(),
        last_name: form.last.trim(),
        role: form.role,
        ...(form.email.trim() ? { email: form.email.trim() } : {}),
      });
      setReveal({ who: made.display_name, password: made.temporary_password });
      setForm({ first: "", last: "", email: "", role: "" });
      await load();
    } catch (err) {
      setError(errorKey(err));
    }
  }

  async function reset(u: UserRow) {
    if (!window.confirm(t("admin.users.confirmReset", { name: u.display_name }))) return;
    try {
      const r = await api.resetPassword(u.id);
      setReveal({ who: u.display_name, password: r.temporary_password });
    } catch (err) {
      setError(errorKey(err));
    }
  }

  async function toggle(u: UserRow) {
    try {
      await api.setActive(u.id, !u.active);
      await load();
    } catch (err) {
      setError(errorKey(err));
    }
  }

  // --- Link a child: the parent whose dialog is open, their linked children, the students to pick from.
  const [linking, setLinking] = useState<UserRow | null>(null);
  const [children, setChildren] = useState<ChildRow[]>([]);
  const [students, setStudents] = useState<UserRow[]>([]);
  const [pick, setPick] = useState("");
  const [linkError, setLinkError] = useState<string | null>(null);

  function linkErrorKey(err: unknown): string {
    if (err instanceof ApiError && err.status === 409) return "admin.users.link.duplicate";
    if (err instanceof ApiError && (err.status === 422 || err.status === 404)) return "admin.users.link.refused";
    return errorKey(err);
  }

  async function openLink(parent: UserRow) {
    if (!api.listChildren) return;
    setLinkError(null);
    setPick("");
    setLinking(parent);
    try {
      const [kids, all] = await Promise.all([api.listChildren(parent.id), api.list("", "student")]);
      setChildren(kids);
      setStudents(all.filter((s) => s.id !== parent.id));
    } catch (err) {
      setLinkError(linkErrorKey(err));
    }
  }

  async function link() {
    if (!linking || !pick || !api.linkChild || !api.listChildren) return;
    setLinkError(null);
    try {
      await api.linkChild(linking.id, pick);
      setChildren(await api.listChildren(linking.id));
      setPick("");
      await load();
    } catch (err) {
      setLinkError(linkErrorKey(err));
    }
  }

  async function unlink(child: ChildRow) {
    if (!linking || !api.unlinkChild || !api.listChildren) return;
    setLinkError(null);
    try {
      await api.unlinkChild(linking.id, child.id);
      setChildren(await api.listChildren(linking.id));
      await load();
    } catch (err) {
      setLinkError(linkErrorKey(err));
    }
  }

  // --- Edit roles: the person's memberships (this school's, or all of them in All people), remove and add.
  const [editing, setEditing] = useState<UserRow | null>(null);
  const [memberships, setMemberships] = useState<MembershipRow[]>([]);
  const [addRole, setAddRole] = useState("");
  const [addSchool, setAddSchool] = useState("");
  const [rolesError, setRolesError] = useState<string | null>(null);

  function openRoles(u: UserRow) {
    setEditing(u);
    setMemberships(u.memberships);
    setAddRole("");
    setAddSchool(schoolId ?? "");
    setRolesError(null);
  }

  async function addMembership() {
    const target = schoolId ?? addSchool;
    if (!editing || !addRole || !target) return;
    setRolesError(null);
    try {
      setMemberships(await api.addRole(editing.id, addRole, target));
      setAddRole("");
      await load();
    } catch (err) {
      setRolesError(errorKey(err));
    }
  }

  async function removeMembership(m: MembershipRow) {
    if (!editing) return;
    setRolesError(null);
    try {
      setMemberships(await api.removeRole(editing.id, m.id));
      await load();
    } catch (err) {
      setRolesError(errorKey(err));
    }
  }

  const canManage = (u: UserRow) => u.role !== "owner" && (isAdmin || studentOnly(u));
  const roleText = (u: UserRow) =>
    schoolId === null && u.memberships.length > 0
      ? u.memberships.map((m) => `${t(`roles.${m.role}`)} · ${m.school_name}`).join(", ")
      : roleKeys(u).map((k) => t(k)).join(", ");

  return (
    <main style={{ maxInlineSize: 960, marginInline: "auto", padding: 24 }}>
      <h1>{schoolId === null ? t("admin.people.allTitle") : t("admin.users.title")}</h1>
      {api.create && (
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
                {creatable.map((r) => (
                  <option key={r} value={r}>{t(`roles.${r}`)}</option>
                ))}
              </SpSelect>
            </div>
            <div style={{ alignSelf: "end" }}>
              <SpButton type="submit" disabled={!form.role}>{t("admin.users.createSubmit")}</SpButton>
            </div>
          </form>
        </SpCard>
      )}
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
                <td style={CELL}>
                  {roleText(u)}
                  {u.children.length > 0 && (
                    <div><small>{t("admin.users.parentOf", { names: u.children.map((c) => c.display_name).join(", ") })}</small></div>
                  )}
                  {u.parents.length > 0 && (
                    <div><small>{t("admin.users.parentIs", { names: u.parents.map((p) => p.display_name).join(", ") })}</small></div>
                  )}
                </td>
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
                      {canManage(u) && (
                        <SpButton variant="tertiary" onClick={() => reset(u)}>{t("admin.users.reset")}</SpButton>
                      )}
                      {api.listChildren && !studentOnly(u) && (
                        <SpButton variant="tertiary" onClick={() => openLink(u)}
                          aria-label={t("admin.users.link.openNamed", { name: u.display_name })}>
                          {t("admin.users.link.open")}
                        </SpButton>
                      )}
                      {isAdmin && (
                        <SpButton variant="tertiary" onClick={() => openRoles(u)}
                          aria-label={t("admin.roles.openNamed", { name: u.display_name })}>
                          {t("admin.roles.open")}
                        </SpButton>
                      )}
                      {canManage(u) && (
                        <SpButton variant="tertiary" onClick={() => toggle(u)}>
                          {u.active ? t("admin.users.deactivate") : t("admin.users.activate")}
                        </SpButton>
                      )}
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
        open={editing !== null}
        onClose={() => setEditing(null)}
        title={t("admin.roles.title", { name: editing?.display_name })}
        footer={<SpButton onClick={() => setEditing(null)}>{t("dialog.close")}</SpButton>}
      >
        <h3>{t("admin.roles.current")}</h3>
        {memberships.length === 0 ? (
          <p>{t("admin.roles.none")}</p>
        ) : (
          <ul>
            {memberships.map((m) => {
              const label = schoolId === null ? `${t(`roles.${m.role}`)} · ${m.school_name}` : t(`roles.${m.role}`);
              return (
                <li key={m.id}>
                  {label}{" "}
                  <SpButton variant="tertiary" onClick={() => removeMembership(m)}
                    aria-label={t("admin.roles.removeNamed", { role: label })}>
                    {t("admin.roles.remove")}
                  </SpButton>
                </li>
              );
            })}
          </ul>
        )}
        {schoolId === null && (
          <div className="field">
            <label htmlFor="role-school">{t("admin.roles.school")}</label>
            <SpSelect id="role-school" value={addSchool} onChange={(e) => setAddSchool(e.target.value)}>
              <option value="">{t("admin.roles.chooseSchool")}</option>
              {schools.map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </SpSelect>
          </div>
        )}
        <div className="field">
          <label htmlFor="role-add">{t("admin.roles.add")}</label>
          <SpSelect id="role-add" value={addRole} onChange={(e) => setAddRole(e.target.value)}>
            <option value="">{t("admin.users.chooseRole")}</option>
            {SCHOOL_ROLES.filter((r) => !memberships.some((m) => m.role === r && (schoolId !== null || m.school_id === addSchool))).map((r) => (
              <option key={r} value={r}>{t(`roles.${r}`)}</option>
            ))}
          </SpSelect>
        </div>
        {rolesError && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(rolesError)}</p>}
        <SpButton onClick={addMembership} disabled={!addRole || (schoolId === null && !addSchool)}>{t("admin.roles.addSubmit")}</SpButton>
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

/** The People page: reads the school chosen in the header switcher (or the owner's All people view). */
export function PeoplePage() {
  const { current, allPeople, myRoles, schools } = useSchool();
  if (!allPeople && !current) return <EmptyPeople />;
  return <UsersPage key={allPeople ? "all" : current?.id} schoolId={allPeople ? null : (current?.id ?? null)}
    myRoles={allPeople ? ["school_admin"] : myRoles} schools={schools} />;
}

function EmptyPeople() {
  const { t } = useTranslation();
  return (
    <main style={{ maxInlineSize: 960, marginInline: "auto", padding: 24 }}>
      <h1>{t("admin.users.title")}</h1>
      <p>{t("admin.people.noSchool")}</p>
    </main>
  );
}
