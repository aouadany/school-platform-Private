import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { api, type ClassGroup, type ClassRow, type RosterRow } from "../shared/api";
import { Modal } from "../shared/Modal";
import { RowMenu } from "../shared/RowMenu";
import { CheckLine } from "../shared/CheckLine";
import { SpButton, SpInput, SpSelect } from "../shared/primitives";
import { groupErrorKey as teachingErrorKey } from "../teaching/teachingErrors";
import "../teaching/teaching.css";

/** Group 7b: the groups of one class. The class's teachers and the school admin make them (tick students, split at random,
 *  copy the names from another class they teach), rename, change members, show the name to its members, archive (never
 *  delete). A coordinator reads. Students never see this list (only their own visible groups' names, on the class page). */
export function ClassGroups({ schoolId, classId, students, canEdit }: {
  schoolId: string; classId: string; students: RosterRow[]; canEdit: boolean;
}) {
  const { t } = useTranslation();
  const [groups, setGroups] = useState<ClassGroup[] | null>(null);
  const [archived, setArchived] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [editing, setEditing] = useState<ClassGroup | "new" | null>(null);
  const [splitting, setSplitting] = useState(false);
  const [copying, setCopying] = useState(false);

  const load = useCallback(() => {
    api.groups.list(schoolId, classId, archived).then((g) => (setGroups(g), setError(null))).catch((e) => setError(teachingErrorKey(e)));
  }, [schoolId, classId, archived]);
  useEffect(load, [load]);

  async function act(run: () => Promise<ClassGroup[]>, done: string): Promise<boolean> {
    setError(null);
    try {
      setGroups(await run());
      setNotice(t(done));
      return true;
    } catch (e) {
      setError(teachingErrorKey(e));
      return false;
    }
  }

  return (
    <section aria-labelledby="groups-title" className="field-stack">
      <h2 id="groups-title">{t("groups.title")}</h2>
      <p><small>{t("groups.help")}</small></p>
      {error && !editing && !splitting && !copying && <p role="alert" className="error-text">{t(error)}</p>}
      <p role="status" aria-live="polite">{notice}</p>
      {canEdit && (
        <div className="teaching-row">
          <SpButton onClick={() => (setError(null), setEditing("new"))}>{t("groups.new")}</SpButton>
          <SpButton variant="secondary" onClick={() => (setError(null), setSplitting(true))}>{t("groups.split")}</SpButton>
          <SpButton variant="secondary" onClick={() => (setError(null), setCopying(true))}>{t("groups.copy")}</SpButton>
        </div>
      )}
      <CheckLine checked={archived} onChange={setArchived}>{t("groups.showArchived")}</CheckLine>
      {groups === null && !error && <p role="status">{t("common.loading")}</p>}
      {groups !== null && groups.length === 0 && <p>{t("groups.none")}</p>}
      {groups !== null && groups.length > 0 && (
        <ul className="group-list">
          {groups.map((g) => (
            <li key={g.id} className="group-card">
              <div className="teaching-row" style={{ justifyContent: "space-between" }}>
                <span>
                  <strong>{g.name}</strong>{" "}
                  {g.archived && <span className="state-tag">{t("groups.archivedBadge")}</span>}{" "}
                  {g.visible_to_members && <span className="state-tag"><span aria-hidden="true">👁 </span>{t("groups.visibleBadge")}</span>}{" "}
                  <small>{t("groups.memberCount", { count: g.members.length })}</small>
                </span>
                {g.can_edit && (
                  <RowMenu label={t("groups.menu")} ariaLabel={t("groups.menuNamed", { name: g.name })} items={[
                    ...(!g.archived ? [{ key: "edit", label: t("groups.edit"), onSelect: () => (setError(null), setEditing(g)) }] : []),
                    g.archived
                      ? { key: "restore", label: t("groups.restore"), onSelect: () => void act(() => api.groups.change(schoolId, classId, g.id, { archived: false }, archived), "groups.restored") }
                      : { key: "archive", label: t("groups.archive"), onSelect: () => void act(() => api.groups.change(schoolId, classId, g.id, { archived: true }, archived), "groups.archived") },
                  ]} />
                )}
              </div>
              <p style={{ marginBlock: "4px 0" }}>
                {g.members.length ? g.members.map((m) => m.display_name).join(", ") : <small>{t("groups.empty")}</small>}
              </p>
            </li>
          ))}
        </ul>
      )}

      {editing && (
        <GroupDialog group={editing === "new" ? null : editing} students={students} error={error}
          onClose={() => (setEditing(null), setError(null))}
          save={(b) => act(() => editing === "new"
            ? api.groups.create(schoolId, classId, { name: b.name, student_ids: b.student_ids, visible_to_members: b.visible_to_members }, archived)
            : api.groups.change(schoolId, classId, editing.id, b, archived), editing === "new" ? "groups.created" : "groups.saved")
            .then((ok) => ok && setEditing(null))} />
      )}
      {splitting && (
        <SplitDialog count={students.length} error={error} onClose={() => (setSplitting(false), setError(null))}
          save={(n, prefix) => act(() => api.groups.split(schoolId, classId, n, prefix, archived), "groups.splitDone")
            .then((ok) => ok && setSplitting(false))} />
      )}
      {copying && (
        <CopyDialog schoolId={schoolId} classId={classId} error={error} onClose={() => (setCopying(false), setError(null))}
          save={(from) => act(() => api.groups.copy(schoolId, classId, from, archived), "groups.copyDone")
            .then((ok) => ok && setCopying(false))} />
      )}
    </section>
  );
}

function GroupDialog({ group, students, error, onClose, save }: {
  group: ClassGroup | null; students: RosterRow[]; error: string | null; onClose: () => void;
  save: (b: { name: string; student_ids: string[]; visible_to_members: boolean }) => Promise<unknown>;
}) {
  const { t } = useTranslation();
  const [name, setName] = useState(group?.name ?? "");
  const [visible, setVisible] = useState(group?.visible_to_members ?? false);
  const [picked, setPicked] = useState<Set<string>>(new Set(group?.members.map((m) => m.id) ?? []));
  return (
    <Modal open onClose={onClose} title={group ? t("groups.editNamed", { name: group.name }) : t("groups.new")}
      footer={<>
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton disabled={!name.trim()} onClick={() => void save({ name: name.trim(), student_ids: [...picked], visible_to_members: visible })}>
          {t("teaching.save")}
        </SpButton>
      </>}>
      <div className="field">
        <label htmlFor="group-name">{t("groups.name")}</label>
        <SpInput id="group-name" value={name} maxLength={80} onChange={(e) => setName(e.target.value)} />
      </div>
      <fieldset className="plain-fieldset">
        <legend>{t("groups.membersLegend")}</legend>
        {students.length === 0 ? <p><small>{t("classes.detail.noStudents")}</small></p> : students.map((s) => (
          <CheckLine key={s.id} checked={picked.has(s.id)} onChange={(on) => setPicked((prev) => {
            const next = new Set(prev);
            if (on) next.add(s.id); else next.delete(s.id);
            return next;
          })}>{s.display_name}</CheckLine>
        ))}
      </fieldset>
      <CheckLine checked={visible} onChange={setVisible}>{t("groups.visible")}</CheckLine>
      <p><small>{t("groups.visibleHelp")}</small></p>
      {error && <p role="alert" className="error-text">{t(error)}</p>}
    </Modal>
  );
}

function SplitDialog({ count, error, onClose, save }: {
  count: number; error: string | null; onClose: () => void; save: (n: number, prefix: string) => Promise<unknown>;
}) {
  const { t } = useTranslation();
  const [n, setN] = useState("2");
  const [prefix, setPrefix] = useState(t("groups.splitPrefixDefault"));
  const num = Number(n);
  const ok = Number.isInteger(num) && num >= 2 && num <= Math.min(20, count) && prefix.trim().length > 0;
  return (
    <Modal open onClose={onClose} title={t("groups.split")}
      footer={<>
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton disabled={!ok} onClick={() => void save(num, prefix.trim())}>{t("groups.splitGo")}</SpButton>
      </>}>
      <p>{t("groups.splitHelp", { count })}</p>
      <div className="field">
        <label htmlFor="split-count">{t("groups.splitCount")}</label>
        <SpInput id="split-count" type="number" min={2} max={Math.min(20, count)} value={n} onChange={(e) => setN(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="split-prefix">{t("groups.splitPrefix")}</label>
        <SpInput id="split-prefix" value={prefix} maxLength={60} onChange={(e) => setPrefix(e.target.value)} />
        <small>{t("groups.splitPrefixHelp", { name: `${prefix.trim() || "…"} 1` })}</small>
      </div>
      {count < 2 && <p>{t("groups.splitTooFew")}</p>}
      {error && <p role="alert" className="error-text">{t(error)}</p>}
    </Modal>
  );
}

function CopyDialog({ schoolId, classId, error, onClose, save }: {
  schoolId: string; classId: string; error: string | null; onClose: () => void; save: (from: string) => Promise<unknown>;
}) {
  const { t } = useTranslation();
  const [classes, setClasses] = useState<ClassRow[] | null>(null);
  const [from, setFrom] = useState("");
  useEffect(() => {
    api.classes.list(schoolId).then((all) => {
      const mine = all.filter((c) => c.can_edit && c.id !== classId && !c.archived);
      setClasses(mine);
      if (mine.length) setFrom(mine[0].id);
    }).catch(() => setClasses([]));
  }, [schoolId, classId]);
  return (
    <Modal open onClose={onClose} title={t("groups.copy")}
      footer={<>
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton disabled={!from} onClick={() => void save(from)}>{t("groups.copyGo")}</SpButton>
      </>}>
      <p>{t("groups.copyHelp")}</p>
      {classes === null ? <p role="status">{t("common.loading")}</p> : classes.length === 0 ? <p>{t("groups.copyNone")}</p> : (
        <div className="field">
          <label htmlFor="copy-from">{t("groups.copyFrom")}</label>
          <SpSelect id="copy-from" value={from} onChange={(e) => setFrom(e.target.value)}>
            {classes.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </SpSelect>
        </div>
      )}
      {error && <p role="alert" className="error-text">{t(error)}</p>}
    </Modal>
  );
}
