import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { authErrorKey } from "../auth/errors";
import { roleKeys } from "../auth/roles";
import { useSchool } from "../schools/SchoolContext";
import { ApiError, peopleApi, type ChildRow, type MembershipRow, type PasswordEventRow, type SchoolRow, type TeacherRow, type UserRow } from "../shared/api";
import { Modal } from "../shared/Modal";
import { RowMenu, type RowMenuItem } from "../shared/RowMenu";
import { SpBadge, SpButton, SpCard, SpInput, SpSelect } from "../shared/primitives";

const ALL_ROLES = ["school_admin", "coordinator", "teacher", "student", "parent"] as const;

const MIN_TEMP_PASSWORD = 10; // the server enforces the same floor

const CELL = { textAlign: "start", verticalAlign: "middle", padding: "8px 12px" } as const;

/** "Link a child" and "Assign teachers" belong to people who hold the Parent / Coordinator role (in the school shown). */
const has = (u: UserRow, role: string) => u.school_roles.includes(role);

function errorKey(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 409 && err.detail.includes("at least one")) return "admin.roles.lastAdmin";
    if (err.status === 409 && err.detail.includes("already has")) return "admin.roles.duplicate";
    if (err.status === 409 && err.detail.includes("Unlink the children")) return "admin.roles.unlinkFirst";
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
  const { t, i18n } = useTranslation();
  const api = useMemo(() => peopleApi(schoolId), [schoolId]);
  const isAdmin = myRoles.includes("school_admin");
  const creatable = isAdmin ? ALL_ROLES : [];
  const [rows, setRows] = useState<UserRow[]>([]);
  const [q, setQ] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [reveal, setReveal] = useState<{ who: string; password: string | null } | null>(null);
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

  // --- Reset password: a dialog (never a browser confirm) with two choices, generate or type a temporary password.
  const [resetting, setResetting] = useState<UserRow | null>(null);
  const [mode, setMode] = useState<"generate" | "type">("generate");
  const [typed, setTyped] = useState("");
  const [resetError, setResetError] = useState<string | null>(null);

  function openReset(u: UserRow) {
    setResetting(u);
    setMode("generate");
    setTyped("");
    setResetError(null);
  }

  async function doReset(e: FormEvent) {
    e.preventDefault();
    if (!resetting) return;
    if (mode === "type" && typed.length < MIN_TEMP_PASSWORD) {
      setResetError("admin.users.resetDialog.tooShort");
      return;
    }
    setResetError(null);
    try {
      const r = await api.resetPassword(resetting.id, mode === "type" ? typed : undefined);
      // A generated password is shown ONCE; a typed one is already known to the person who typed it.
      setReveal({ who: resetting.display_name, password: mode === "type" ? null : r.temporary_password });
      setResetting(null);
      await load();
    } catch (err) {
      setResetError(errorKey(err));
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

  // Removing the Student role deletes the person's class places (and their class history): ask first, in our Modal.
  const [confirmRemove, setConfirmRemove] = useState<{ m: MembershipRow; count: number } | null>(null);

  async function doRemove(m: MembershipRow) {
    if (!editing) return;
    setRolesError(null);
    try {
      setMemberships(await api.removeRole(editing.id, m.id));
      await load();
    } catch (err) {
      setRolesError(errorKey(err));
    }
  }

  async function removeMembership(m: MembershipRow) {
    if (!editing) return;
    if (m.role === "student") {
      try {
        const { count } = await api.classPlaces(editing.id, m.school_id);
        if (count > 0) {
          setConfirmRemove({ m, count });
          return;
        }
      } catch (err) {
        setRolesError(errorKey(err));
        return;
      }
    }
    await doRemove(m);
  }

  // --- Assign teachers: a coordinator's teachers (school admin or owner, one school).
  const [assigning, setAssigning] = useState<UserRow | null>(null);
  const [teachers, setTeachers] = useState<UserRow[]>([]);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [assignError, setAssignError] = useState<string | null>(null);

  async function openAssign(c: UserRow) {
    if (!api.listTeachers) return;
    setAssignError(null);
    setAssigning(c);
    try {
      const [all, mine] = await Promise.all([api.list("", "teacher"), api.listTeachers(c.id)]);
      setTeachers(all.filter((x) => x.id !== c.id));
      setChosen(new Set(mine.map((x: TeacherRow) => x.id)));
    } catch (err) {
      setAssignError(errorKey(err));
    }
  }

  async function saveAssign() {
    if (!assigning || !api.setTeachers) return;
    setAssignError(null);
    try {
      await api.setTeachers(assigning.id, [...chosen]);
      setAssigning(null);
      await load();
    } catch (err) {
      setAssignError(errorKey(err));
    }
  }

  // --- Password history: date, kind and who. The server decides who may look (people they may manage; the owner, anyone).
  const [history, setHistory] = useState<{ who: string; rows: PasswordEventRow[] | null; error: string | null } | null>(null);

  async function openHistory(u: UserRow) {
    setHistory({ who: u.display_name, rows: null, error: null });
    try {
      setHistory({ who: u.display_name, rows: await api.passwordHistory(u.id), error: null });
    } catch (err) {
      setHistory({ who: u.display_name, rows: null, error: errorKey(err) });
    }
  }

  /** The rarer actions live under "More" on each row. */
  const moreItems = (u: UserRow): RowMenuItem[] => [
    ...(api.listChildren && has(u, "parent")
      ? [{ key: "link", label: t("admin.users.link.open"), ariaLabel: t("admin.users.link.openNamed", { name: u.display_name }),
           onSelect: () => void openLink(u) }]
      : []),
    ...(api.setTeachers && isAdmin && has(u, "coordinator")
      ? [{ key: "assign", label: t("admin.users.assign.open"), ariaLabel: t("admin.users.assign.openNamed", { name: u.display_name }),
           onSelect: () => void openAssign(u) }]
      : []),
    ...(isAdmin
      ? [{ key: "roles", label: t("admin.roles.open"), ariaLabel: t("admin.roles.openNamed", { name: u.display_name }),
           onSelect: () => openRoles(u) }]
      : []),
    ...(u.can_manage
      ? [{ key: "history", label: t("admin.users.history.open"), ariaLabel: t("admin.users.history.openNamed", { name: u.display_name }),
           onSelect: () => void openHistory(u) }]
      : []),
  ];
  const canManage = (u: UserRow) => u.can_manage; // decided by the server (can_manage_account), never guessed here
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
                  {u.teachers.length > 0 && (
                    <div><small>{t("admin.users.teachersLine", { names: u.teachers.map((x) => x.display_name).join(", ") })}</small></div>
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
                        <SpButton variant="tertiary" onClick={() => openReset(u)}
                          aria-label={t("admin.users.resetNamed", { name: u.display_name })}>
                          {t("admin.users.reset")}
                        </SpButton>
                      )}
                      {canManage(u) && (
                        <SpButton variant="tertiary" onClick={() => toggle(u)}>
                          {u.active ? t("admin.users.deactivate") : t("admin.users.activate")}
                        </SpButton>
                      )}
                      {moreItems(u).length > 0 && (
                        <RowMenu label={t("admin.users.more")} ariaLabel={t("admin.users.moreNamed", { name: u.display_name })}
                          items={moreItems(u)} />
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
        open={assigning !== null}
        onClose={() => setAssigning(null)}
        title={t("admin.users.assign.title", { name: assigning?.display_name })}
        footer={<SpButton variant="secondary" onClick={() => setAssigning(null)}>{t("dialog.cancel")}</SpButton>}
      >
        {teachers.length === 0 ? (
          <p>{t("admin.users.assign.noTeachers")}</p>
        ) : (
          <fieldset style={{ border: 0, padding: 0, margin: 0 }}>
            <legend>{t("admin.users.assign.legend")}</legend>
            {teachers.map((x) => (
              <label key={x.id} htmlFor={`assign-${x.id}`} style={{ display: "block", marginBlock: 6 }}>
                <input id={`assign-${x.id}`} type="checkbox" checked={chosen.has(x.id)}
                  onChange={(e) => setChosen((prev) => {
                    const next = new Set(prev);
                    if (e.target.checked) next.add(x.id); else next.delete(x.id);
                    return next;
                  })} />{" "}
                {x.display_name}{x.email ? ` (${x.email})` : ""}
              </label>
            ))}
          </fieldset>
        )}
        {assignError && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(assignError)}</p>}
        <SpButton onClick={saveAssign}>{t("admin.users.assign.save")}</SpButton>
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
            {ALL_ROLES.filter((r) => !memberships.some((m) => m.role === r && (schoolId !== null || m.school_id === addSchool))).map((r) => (
              <option key={r} value={r}>{t(`roles.${r}`)}</option>
            ))}
          </SpSelect>
        </div>
        {rolesError && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(rolesError)}</p>}
        <SpButton onClick={addMembership} disabled={!addRole || (schoolId === null && !addSchool)}>{t("admin.roles.addSubmit")}</SpButton>
      </Modal>
      <Modal
        open={confirmRemove !== null}
        onClose={() => setConfirmRemove(null)}
        title={t("admin.roles.studentConfirm.title", { name: editing?.display_name })}
        footer={<SpButton variant="secondary" onClick={() => setConfirmRemove(null)}>{t("dialog.cancel")}</SpButton>}
      >
        <p>{t("admin.roles.studentConfirm.body", { count: confirmRemove?.count ?? 0 })}</p>
        <SpButton onClick={() => { const m = confirmRemove?.m; setConfirmRemove(null); if (m) void doRemove(m); }}>
          {t("admin.roles.studentConfirm.confirm")}
        </SpButton>
      </Modal>
      <Modal
        open={reveal !== null}
        onClose={() => setReveal(null)}
        title={t("admin.users.revealTitle")}
        footer={<SpButton onClick={() => setReveal(null)}>{t("dialog.close")}</SpButton>}
      >
        {reveal?.password === null ? (
          <p>{t("admin.users.resetDialog.typedDone", { name: reveal?.who })}</p>
        ) : (
          <>
            <p>{t("admin.users.revealBody", { name: reveal?.who })}</p>
            <p>
              <code dir="ltr" data-testid="temp-password" style={{ fontSize: "1.2em" }}>{reveal?.password}</code>
            </p>
          </>
        )}
        <p>{t("admin.users.revealNote")}</p>
      </Modal>
      <Modal
        open={history !== null}
        onClose={() => setHistory(null)}
        title={t("admin.users.history.title", { name: history?.who })}
        footer={<SpButton onClick={() => setHistory(null)}>{t("dialog.close")}</SpButton>}
      >
        {history?.error && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(history.error)}</p>}
        {history?.rows && history.rows.length === 0 && <p>{t("admin.users.history.none")}</p>}
        {history?.rows && history.rows.length > 0 && (
          <table style={{ inlineSize: "100%", borderCollapse: "collapse" }}>
            <thead>
              <tr>
                <th scope="col" style={CELL}>{t("admin.users.history.date")}</th>
                <th scope="col" style={CELL}>{t("admin.users.history.kind")}</th>
                <th scope="col" style={CELL}>{t("admin.users.history.by")}</th>
              </tr>
            </thead>
            <tbody>
              {history.rows.map((r, i) => (
                <tr key={i}>
                  <td style={CELL}>{new Date(r.created_at).toLocaleString(i18n.language)}</td>
                  <td style={CELL}>{t(`admin.users.history.${r.kind}`)}</td>
                  <td style={CELL}>
                    {r.actor_name ?? (r.kind === "own_change" || r.kind === "first_sign_in_change"
                      ? t("admin.users.history.bySelf") : t("admin.users.history.byUnknown"))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <p><small>{t("admin.users.history.note")}</small></p>
      </Modal>
      <Modal
        open={resetting !== null}
        onClose={() => setResetting(null)}
        title={t("admin.users.resetDialog.title", { name: resetting?.display_name })}
        footer={<SpButton variant="secondary" onClick={() => setResetting(null)}>{t("dialog.cancel")}</SpButton>}
      >
        <form onSubmit={doReset}>
          <p>{t("admin.users.resetDialog.body")}</p>
          <fieldset style={{ border: 0, padding: 0, margin: 0 }}>
            <legend style={{ position: "absolute", inlineSize: 1, blockSize: 1, overflow: "hidden", clip: "rect(0 0 0 0)" }}>{t("admin.users.resetDialog.choice")}</legend>
            <label htmlFor="reset-mode-generate" style={{ display: "block", marginBlock: 8 }}>
              <input id="reset-mode-generate" type="radio" name="reset-mode" checked={mode === "generate"} onChange={() => setMode("generate")} />{" "}
              {t("admin.users.resetDialog.generate")}
            </label>
            <label htmlFor="reset-mode-type" style={{ display: "block", marginBlock: 8 }}>
              <input id="reset-mode-type" type="radio" name="reset-mode" checked={mode === "type"} onChange={() => setMode("type")} />{" "}
              {t("admin.users.resetDialog.type")}
            </label>
          </fieldset>
          {mode === "type" && (
            <div className="field">
              <label htmlFor="reset-typed">{t("admin.users.resetDialog.typedLabel")}</label>
              <SpInput id="reset-typed" dir="ltr" autoComplete="off" value={typed} onChange={(e) => setTyped(e.target.value)} />
              <small>{t("admin.users.resetDialog.typedHint", { count: MIN_TEMP_PASSWORD })}</small>
            </div>
          )}
          {resetError && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(resetError, { count: MIN_TEMP_PASSWORD })}</p>}
          <SpButton type="submit">{t("admin.users.resetDialog.submit")}</SpButton>
        </form>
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
