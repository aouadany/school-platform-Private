import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";

import { authErrorKey } from "../auth/errors";
import { useSchool } from "../schools/SchoolContext";
import { api, ApiError, type SchoolRow } from "../shared/api";
import { Modal } from "../shared/Modal";
import { SpBadge, SpButton, SpCard, SpInput } from "../shared/primitives";

const CELL = { textAlign: "start", verticalAlign: "middle", padding: "8px 12px" } as const;

function errorKey(err: unknown): string {
  if (err instanceof ApiError && err.status === 409) return "admin.schools.slugTaken";
  if (err instanceof ApiError && err.status === 422) return err.detail.includes("reserved") ? "admin.schools.slugReserved" : "admin.schools.slugInvalid";
  return authErrorKey(err);
}

/** Owner -> Schools: create a school, rename it, set its address name (slug), turn it off or on, and open its people. */
export function SchoolsPage() {
  const { t } = useTranslation();
  const { schools, reload, select } = useSchool();
  const nav = useNavigate();
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<SchoolRow | null>(null);
  const [editName, setEditName] = useState("");
  const [editSlug, setEditSlug] = useState("");
  const [editError, setEditError] = useState<string | null>(null);

  async function create(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api.schools.create(name.trim(), slug);
      setName("");
      setSlug("");
      await reload();
    } catch (err) {
      setError(errorKey(err));
    }
  }

  function openEdit(s: SchoolRow) {
    setEditing(s);
    setEditName(s.name);
    setEditSlug(s.slug ?? "");
    setEditError(null);
  }

  async function saveEdit(e: FormEvent) {
    e.preventDefault();
    if (!editing) return;
    setEditError(null);
    try {
      await api.schools.ownerEdit(editing.id, { name: editName.trim(), slug: editSlug.trim() || null });
      setEditing(null);
      await reload();
    } catch (err) {
      setEditError(errorKey(err));
    }
  }

  async function toggle(s: SchoolRow) {
    try {
      await api.schools.ownerEdit(s.id, { active: !s.active });
      await reload();
    } catch (err) {
      setError(errorKey(err));
    }
  }

  return (
    <main style={{ maxInlineSize: 960, marginInline: "auto", padding: 24 }}>
      <h1>{t("admin.schools.title")}</h1>
      <SpCard>
        <h2>{t("admin.schools.create")}</h2>
        <form onSubmit={create} style={{ display: "grid", gap: 12, gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))" }}>
          <div className="field">
            <label htmlFor="sc-name">{t("admin.schools.name")}</label>
            <SpInput id="sc-name" required value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="sc-slug">{t("admin.schools.slug")}</label>
            <SpInput id="sc-slug" dir="ltr" value={slug} onChange={(e) => setSlug(e.target.value)} />
            <small>{t("admin.schools.slugHint")}</small>
          </div>
          <div style={{ alignSelf: "end" }}>
            <SpButton type="submit" disabled={!name.trim()}>{t("admin.schools.createSubmit")}</SpButton>
          </div>
        </form>
      </SpCard>
      {error && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(error)}</p>}
      <div style={{ overflowX: "auto", marginBlockStart: 16 }}>
        <table style={{ inlineSize: "100%", borderCollapse: "collapse" }}>
          <thead>
            <tr>
              <th scope="col" style={CELL}>{t("admin.schools.name")}</th>
              <th scope="col" style={CELL}>{t("admin.schools.slug")}</th>
              <th scope="col" style={CELL}>{t("admin.users.status")}</th>
              <th scope="col" style={CELL}>{t("admin.users.actions")}</th>
            </tr>
          </thead>
          <tbody>
            {schools.map((s) => (
              <tr key={s.id}>
                <td style={CELL}>{s.name}</td>
                <td style={CELL}><span dir="ltr">{s.slug ?? "—"}</span></td>
                <td style={CELL}>
                  <SpBadge tone={s.active ? "success" : "neutral"}>
                    {s.active ? t("admin.users.active") : t("admin.users.inactive")}
                  </SpBadge>
                </td>
                <td style={CELL}>
                  <div style={{ display: "flex", flexWrap: "wrap", marginInlineStart: -8 }}>
                    <SpButton variant="tertiary" aria-label={t("admin.schools.openNamed", { name: s.name })}
                      onClick={() => { select(s.id); nav("/people"); }}>
                      {t("admin.schools.open")}
                    </SpButton>
                    <SpButton variant="tertiary" aria-label={t("admin.schools.editNamed", { name: s.name })} onClick={() => openEdit(s)}>
                      {t("admin.schools.edit")}
                    </SpButton>
                    <SpButton variant="tertiary" onClick={() => toggle(s)}>
                      {s.active ? t("admin.users.deactivate") : t("admin.users.activate")}
                    </SpButton>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Modal
        open={editing !== null}
        onClose={() => setEditing(null)}
        title={t("admin.schools.editTitle", { name: editing?.name })}
        footer={<SpButton variant="secondary" onClick={() => setEditing(null)}>{t("dialog.close")}</SpButton>}
      >
        <form onSubmit={saveEdit}>
          <div className="field">
            <label htmlFor="se-name">{t("admin.schools.name")}</label>
            <SpInput id="se-name" required value={editName} onChange={(e) => setEditName(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="se-slug">{t("admin.schools.slug")}</label>
            <SpInput id="se-slug" dir="ltr" value={editSlug} onChange={(e) => setEditSlug(e.target.value)} />
            <small>{t("admin.schools.slugHint")}</small>
          </div>
          {editError && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(editError)}</p>}
          <SpButton type="submit" disabled={!editName.trim()}>{t("account.save")}</SpButton>
        </form>
      </Modal>
    </main>
  );
}
