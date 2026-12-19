import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";

import { useSchool } from "../schools/SchoolContext";
import { api, type Grid, type GridCell } from "../shared/api";
import { Modal } from "../shared/Modal";
import { SpButton, SpSelect } from "../shared/primitives";
import { ReasonList, useRuleText } from "./Reasons";
import { teachingErrorKey } from "./teachingErrors";
import "./teaching.css";

type Shown = "complete" | "excused" | "failed" | "locked" | "started" | "not_started" | "not_for";

/** What a cell shows: done and excused first, then locked, then how far the student got. */
function shown(c: GridCell | undefined): Shown {
  if (!c || c.status === "not_for") return "not_for";
  if (c.status === "complete" || c.status === "excused") return c.status;
  if (c.locked) return "locked";
  return c.status;
}
const ICON: Record<Shown, string> = {
  complete: "✓", excused: "–", failed: "✗", locked: "🔒", started: "◐", not_started: "○", not_for: "·",
};

function CellText({ cell }: { cell: GridCell | undefined }) {
  const { t } = useTranslation();
  const s = shown(cell);
  return (
    <>
      <span aria-hidden="true">{ICON[s]}</span> {t(`grid.status.${s}`)}
      {cell?.override && <small> {t("grid.byTeacher")}</small>}
    </>
  );
}

/** Group 7c: the teacher's grid for a course given to a class: students x published items, a status in an icon AND a
 *  word in every cell; click a cell to see why it is locked for that student, and (editors who teach the class, school
 *  admins) mark it complete or excuse it. Nothing the student did is rewritten. */
export function ProgressGridPage() {
  const { t } = useTranslation();
  const { id = "" } = useParams();
  const { current } = useSchool();
  const sid = current?.id ?? "";
  const ruleText = useRuleText();
  const [grid, setGrid] = useState<Grid | null>(null);
  const [classId, setClassId] = useState<string | null>(null);
  const [group, setGroup] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [open, setOpen] = useState<{ student: string; item: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    if (!sid) return;
    api.teaching.grid(sid, id, classId).then((g) => (setGrid(g), setError(null))).catch((e) => setError(teachingErrorKey(e)));
  }, [sid, id, classId]);
  useEffect(load, [load]);

  async function override(value: "complete" | "excused" | null) {
    if (!grid?.class_id || !open) return;
    setBusy(true);
    try {
      setGrid(await api.teaching.override(sid, id, { class_id: grid.class_id, student_id: open.student, item_id: open.item, override: value }));
      setNotice(t(value ? `grid.notice.${value}` : "grid.notice.cleared"));
      setOpen(null);
    } catch (e) {
      setError(teachingErrorKey(e));
    } finally {
      setBusy(false);
    }
  }

  const members = group ? new Set(grid?.groups.find((g) => g.id === group)?.member_ids ?? []) : null;
  const students = (grid?.students ?? []).filter((s) => !members || members.has(s.id));
  const student = open ? grid?.students.find((s) => s.id === open.student) : undefined;
  const item = open ? grid?.items.find((i) => i.id === open.item) : undefined;
  const cell = student && item ? student.cells[item.id] : undefined;

  return (
    <main className="teaching-main">
      <p><Link to={`/courses/${id}`}>{t("grid.back")}</Link></p>
      <h1>{t("grid.title")}</h1>
      {error && <p role="alert" className="error-text">{t(error)}</p>}
      <p role="status" aria-live="polite">{notice}</p>
      {!grid && !error && <p role="status">{t("common.loading")}</p>}
      {grid && grid.classes.length === 0 && <p>{t("grid.noClass")}</p>}
      {grid && grid.classes.length > 0 && (
        <>
          <div className="teaching-row">
            <div className="field">
              <label htmlFor="grid-class">{t("teaching.give.class")}</label>
              <SpSelect id="grid-class" value={grid.class_id ?? ""} onChange={(e) => (setClassId(e.target.value), setGroup(""))}>
                {grid.classes.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </SpSelect>
            </div>
            {grid.groups.length > 0 && (
              <div className="field">
                <label htmlFor="grid-group">{t("grid.groupFilter")}</label>
                <SpSelect id="grid-group" value={group} onChange={(e) => setGroup(e.target.value)}>
                  <option value="">{t("grid.allStudents")}</option>
                  {grid.groups.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
                </SpSelect>
              </div>
            )}
          </div>
          {!grid.can_override && <p><small>{t("grid.readOnly")}</small></p>}
          {grid.items.length === 0 && <p>{t("grid.noItems")}</p>}
          {students.length === 0 && <p>{t("grid.noStudents")}</p>}
          {grid.items.length > 0 && students.length > 0 && (
            <div style={{ overflowX: "auto" }} tabIndex={0} role="region" aria-label={t("grid.tableLabel")}>
              <table className="give-table grid-table">
                <thead>
                  <tr>
                    <th scope="col">{t("grid.student")}</th>
                    {grid.items.map((i) => (
                      <th key={i.id} scope="col">
                        {i.title}<br /><small>{t(`teaching.kind.${i.kind}`)} · {i.section_title}</small><br />
                        <small>{ruleText(i.completion_rule)}</small>
                      </th>
                    ))}
                    <th scope="col">{t("grid.total")}</th>
                  </tr>
                </thead>
                <tbody>
                  {students.map((s) => (
                    <tr key={s.id}>
                      <th scope="row">{s.display_name}</th>
                      {grid.items.map((i) => (
                        <td key={i.id}>
                          <button type="button" className="grid-cell" onClick={() => setOpen({ student: s.id, item: i.id })}
                            aria-label={t("grid.cellNamed", { student: s.display_name, item: i.title })}>
                            <CellText cell={s.cells[i.id]} />
                          </button>
                        </td>
                      ))}
                      <td>{t("grid.doneOf", { done: s.done, total: s.counted })}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
      {open && student && item && (
        <Modal open onClose={() => setOpen(null)} title={t("grid.cellTitle", { student: student.display_name, item: item.title })}
          footer={<>
            {grid?.can_override && cell && cell.status !== "not_for" && <>
              {cell.override !== "complete" && <SpButton variant="secondary" disabled={busy} onClick={() => void override("complete")}>{t("grid.markComplete")}</SpButton>}
              {cell.override !== "excused" && <SpButton variant="secondary" disabled={busy} onClick={() => void override("excused")}>{t("grid.excuse")}</SpButton>}
              {cell.override && <SpButton variant="secondary" disabled={busy} onClick={() => void override(null)}>{t("grid.clear")}</SpButton>}
            </>}
            <SpButton onClick={() => setOpen(null)}>{t("dialog.close")}</SpButton>
          </>}>
          <p><CellText cell={cell} /></p>
          {cell?.status === "not_for" && <p>{t("grid.notForHelp")}</p>}
          {cell?.override && <p>{t(`grid.overrideHelp.${cell.override}`)}</p>}
          {cell?.locked && cell.status !== "not_for" && (
            <>
              <p><strong>{t("grid.whyLocked", { student: student.display_name })}</strong></p>
              <ReasonList reasons={cell.reasons} />
              {cell.hidden && <p><small>{t("grid.hiddenHelp")}</small></p>}
            </>
          )}
          <p><small>{t("grid.ruleIs", { rule: ruleText(item.completion_rule) })}</small></p>
        </Modal>
      )}
    </main>
  );
}
