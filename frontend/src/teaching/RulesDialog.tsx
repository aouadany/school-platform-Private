import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import {
  api, ApiError, type ConditionRule, type Conditions, type Grid, type Need, type TeachingCourse, type TeachingItem, type TeachingSection,
} from "../shared/api";
import { CheckLine } from "../shared/CheckLine";
import { Modal } from "../shared/Modal";
import { SpButton, SpSelect } from "../shared/primitives";
import { teachingErrorKey } from "./teachingErrors";

export type RulesTarget = { kind: "item"; item: TeachingItem } | { kind: "section"; section: TeachingSection };

const PLAIN = ["viewed", "done", "none"];
const LESSON = ["moveon", "completed", "passed", "score", "none"];
const LESSON_NEEDS: Need[] = ["complete", "passed", "failed", "score_min", "score_max"];

/** Group 7c: the rules of a section or an item. Item: when it counts as done, conditions to open it, "only for", hide
 *  it while locked. Section: "do it in order", conditions, "only for". Everything in plain words; the server refuses a
 *  condition that makes items wait for each other and says which. */
export function RulesDialog({ schoolId, course, target, onClose, saved }: {
  schoolId: string; course: TeachingCourse; target: RulesTarget; onClose: () => void; saved: () => void;
}) {
  const { t } = useTranslation();
  const own = target.kind === "item" ? target.item : target.section;
  const cond: Conditions = own.conditions ?? {};
  const lesson = target.kind === "item" && target.item.kind === "lesson";
  const startRule = target.kind === "item" ? target.item.completion_rule ?? (lesson ? "moveon" : "viewed") : "";
  const [rule, setRule] = useState(startRule.startsWith("score:") ? "score" : startRule);
  const [score, setScore] = useState(startRule.startsWith("score:") ? startRule.slice(6) : "70");
  const [hide, setHide] = useState(target.kind === "item" && !!target.item.hide_when_locked);
  const [inOrder, setInOrder] = useState(target.kind === "section" && target.section.in_order);
  const [op, setOp] = useState<"all" | "any">(cond.op ?? "all");
  const [rows, setRows] = useState<ConditionRule[]>(cond.rules ?? []);
  const [groups, setGroups] = useState<string[]>(cond.only?.group_ids ?? []);
  const [students, setStudents] = useState<string[]>(cond.only?.student_ids ?? []);
  const [grid, setGrid] = useState<Grid | null>(null);
  const [classId, setClassId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [titles, setTitles] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  // "Only for" chooses among the groups and students of the classes the course is given to.
  useEffect(() => {
    let live = true;
    api.teaching.grid(schoolId, course.id, classId).then((g) => live && setGrid(g)).catch(() => live && setGrid(null));
    return () => { live = false; };
  }, [schoolId, course.id, classId]);

  const items = course.sections.flatMap((s) => s.items.map((i) => ({ ...i, sectionTitle: s.title })));
  const ownSection = target.kind === "item" ? target.item.section_id : target.section.id;
  const itemChoices = items.filter((i) => i.id !== own.id);
  const sectionChoices = course.sections.filter((s) => s.id !== ownSection);
  const names: Record<string, string> = { ...(course.audience_names ?? {}) };
  for (const g of grid?.groups ?? []) names[g.id] = `${g.name}, ${grid?.classes.find((c) => c.id === grid.class_id)?.name ?? ""}`;
  for (const s of grid?.students ?? []) names[s.id] = s.display_name;
  const idp = `rules-${own.id}`;

  function setRow(i: number, r: ConditionRule) {
    setRows((x) => x.map((y, j) => (j === i ? r : y)));
  }
  function toggle(list: string[], set: (v: string[]) => void, id: string, on: boolean) {
    set(on ? [...list, id] : list.filter((x) => x !== id));
  }

  async function save() {
    setError(null);
    setTitles([]);
    if (rule === "score" && !(/^\d+$/.test(score) && +score >= 1 && +score <= 100)) {
      setError("rules.error.score");
      return;
    }
    if (rows.some((r) => r.type === "item" && (r.need === "score_min" || r.need === "score_max")
      && !(Number.isInteger(r.value) && (r.value ?? -1) >= 0 && (r.value ?? 101) <= 100))) {
      setError("rules.error.score");
      return;
    }
    const conditions: Conditions = {
      op, rules: rows,
      only: { group_ids: groups, student_ids: students },
    };
    setBusy(true);
    try {
      if (target.kind === "item") {
        await api.teaching.patchItem(schoolId, course.id, target.item.id, {
          completion_rule: rule === "score" ? `score:${+score}` : rule, conditions, hide_when_locked: hide,
        });
      } else {
        await api.teaching.patchSection(schoolId, course.id, target.section.id, { in_order: inOrder, conditions });
      }
      saved();
    } catch (e) {
      setError(teachingErrorKey(e));
      if (e instanceof ApiError) setTitles(e.titles);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal open wide onClose={onClose} title={t("rules.title", { title: own.title })}
      footer={<>
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton onClick={() => void save()} disabled={busy}>{t("teaching.save")}</SpButton>
      </>}>
      {target.kind === "item" && (
        <fieldset className="plain-fieldset">
          <legend>{t("rules.doneWhen")}</legend>
          <div className="field">
            <label htmlFor={`${idp}-rule`}>{t("rules.ruleLabel")}</label>
            <SpSelect id={`${idp}-rule`} value={rule} onChange={(e) => setRule(e.target.value)}>
              {(lesson ? LESSON : PLAIN).map((r) => <option key={r} value={r}>{t(`rules.choice.${r}`)}</option>)}
            </SpSelect>
          </div>
          {rule === "score" && (
            <div className="field">
              <label htmlFor={`${idp}-score`}>{t("rules.scoreLabel")}</label>
              <input id={`${idp}-score`} className="text-input" type="number" min={1} max={100} value={score}
                onChange={(e) => setScore(e.target.value)} />
            </div>
          )}
        </fieldset>
      )}

      <fieldset className="plain-fieldset">
        <legend>{t("rules.opensWhen")}</legend>
        {target.kind === "section" && (
          <CheckLine checked={inOrder} onChange={setInOrder}>{t("rules.inOrder")}</CheckLine>
        )}
        {rows.length === 0 && <p><small>{t("rules.noConditions")}</small></p>}
        {rows.length > 1 && (
          <div className="field">
            <label htmlFor={`${idp}-op`}>{t("rules.opLabel")}</label>
            <SpSelect id={`${idp}-op`} value={op} onChange={(e) => setOp(e.target.value as "all" | "any")}>
              <option value="all">{t("rules.op.all")}</option>
              <option value="any">{t("rules.op.any")}</option>
            </SpSelect>
          </div>
        )}
        <ol className="condition-list">
          {rows.map((r, i) => {
            const what = r.type === "item" ? `item:${r.item_id}` : `section:${r.section_id}`;
            const waitsFor = r.type === "item" ? items.find((x) => x.id === r.item_id) : null;
            const needs: Need[] = waitsFor?.kind === "lesson" ? LESSON_NEEDS : ["complete"];
            return (
              <li key={i} className="teaching-row">
                <div className="field">
                  <label htmlFor={`${idp}-what-${i}`}>{t("rules.whatLabel", { n: i + 1 })}</label>
                  <SpSelect id={`${idp}-what-${i}`} value={what} onChange={(e) => {
                    const [type, id] = e.target.value.split(":");
                    setRow(i, type === "item" ? { type: "item", item_id: id, need: "complete" } : { type: "section", section_id: id });
                  }}>
                    {itemChoices.map((x) => <option key={x.id} value={`item:${x.id}`}>{t("rules.itemChoice", { title: x.title, section: x.sectionTitle })}</option>)}
                    {sectionChoices.map((s) => <option key={s.id} value={`section:${s.id}`}>{t("rules.sectionChoice", { title: s.title })}</option>)}
                  </SpSelect>
                </div>
                {r.type === "item" && (
                  <div className="field">
                    <label htmlFor={`${idp}-need-${i}`}>{t("rules.needLabel", { n: i + 1 })}</label>
                    <SpSelect id={`${idp}-need-${i}`} value={r.need}
                      onChange={(e) => setRow(i, { ...r, need: e.target.value as Need, value: e.target.value.startsWith("score") ? r.value ?? 70 : undefined })}>
                      {needs.map((n) => <option key={n} value={n}>{t(`rules.need.${n}`)}</option>)}
                    </SpSelect>
                  </div>
                )}
                {r.type === "item" && (r.need === "score_min" || r.need === "score_max") && (
                  <div className="field">
                    <label htmlFor={`${idp}-value-${i}`}>{t("rules.valueLabel", { n: i + 1 })}</label>
                    <input id={`${idp}-value-${i}`} className="text-input" type="number" min={0} max={100} value={r.value ?? ""}
                      onChange={(e) => setRow(i, { ...r, value: e.target.value === "" ? undefined : Number(e.target.value) })} />
                  </div>
                )}
                <SpButton variant="tertiary" onClick={() => setRows((x) => x.filter((_, j) => j !== i))}
                  aria-label={t("rules.removeNamed", { n: i + 1 })}>{t("rules.remove")}</SpButton>
              </li>
            );
          })}
        </ol>
        <SpButton variant="secondary" disabled={itemChoices.length + sectionChoices.length === 0 || rows.length >= 20}
          onClick={() => setRows((x) => [...x, itemChoices.length
            ? { type: "item", item_id: itemChoices[0].id, need: "complete" } : { type: "section", section_id: sectionChoices[0].id }])}>
          {t("rules.add")}
        </SpButton>
        {target.kind === "item" && (
          <CheckLine checked={hide} onChange={setHide}>{t("rules.hide")}</CheckLine>
        )}
      </fieldset>

      <fieldset className="plain-fieldset">
        <legend>{t("rules.onlyFor")}</legend>
        <p><small>{t("rules.onlyHelp")}</small></p>
        {groups.length + students.length > 0 && (
          <ul className="chosen-list">
            {[...groups.map((g) => ({ id: g, kind: "g" })), ...students.map((s) => ({ id: s, kind: "s" }))].map((x) => (
              <li key={x.id}>
                {names[x.id] ?? "?"}{" "}
                <SpButton variant="tertiary" aria-label={t("rules.removeNamedOnly", { name: names[x.id] ?? "?" })}
                  onClick={() => (x.kind === "g" ? setGroups : setStudents)((l) => l.filter((y) => y !== x.id))}>{t("rules.remove")}</SpButton>
              </li>
            ))}
          </ul>
        )}
        {grid && grid.classes.length > 0 ? (
          <>
            <div className="field">
              <label htmlFor={`${idp}-class`}>{t("teaching.give.class")}</label>
              <SpSelect id={`${idp}-class`} value={grid.class_id ?? ""} onChange={(e) => setClassId(e.target.value)}>
                {grid.classes.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </SpSelect>
            </div>
            {grid.groups.length > 0 && <p><strong>{t("rules.groups")}</strong></p>}
            {grid.groups.map((g) => (
              <CheckLine key={g.id} checked={groups.includes(g.id)} onChange={(on) => toggle(groups, setGroups, g.id, on)}>{g.name}</CheckLine>
            ))}
            {grid.students.length > 0 && <p><strong>{t("rules.students")}</strong></p>}
            {grid.students.map((s) => (
              <CheckLine key={s.id} checked={students.includes(s.id)} onChange={(on) => toggle(students, setStudents, s.id, on)}>{s.display_name}</CheckLine>
            ))}
          </>
        ) : <p><small>{t("rules.giveFirst")}</small></p>}
      </fieldset>
      {error && (
        <div role="alert" className="error-text">
          <p>{t(error)}</p>
          {titles.length > 0 && <ul>{titles.map((x, i) => <li key={i}>{x}</li>)}</ul>}
        </div>
      )}
    </Modal>
  );
}
