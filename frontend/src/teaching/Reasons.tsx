import { useTranslation } from "react-i18next";

import type { Conditions, LockReason, TeachingCourse } from "../shared/api";

/** One reason in words (group 7c). The same sentences serve the student ("why can't I open it?"), the teacher's grid
 *  ("why is this locked for Sam?") and the builder's summary of a condition. */
export function useReasonText() {
  const { t, i18n } = useTranslation();
  const date = (iso: string) => new Date(iso).toLocaleString(i18n.language, { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
  return (r: LockReason): string => {
    switch (r.code) {
      case "opens":
      case "closed":
        return t(`rules.reason.${r.code}`, { date: date(r.at) });
      case "item":
        return t(`rules.reason.item_${r.need}`, { title: r.title, value: r.value ?? 0 });
      case "section":
      case "section_locked":
      case "in_order":
        return t(`rules.reason.${r.code}`, { title: r.title });
      case "any":
        return t("rules.reason.any");
    }
  };
}

/** A list of reasons; an "any of" reason lists its choices under it. */
export function ReasonList({ reasons }: { reasons: LockReason[] }) {
  const text = useReasonText();
  if (reasons.length === 0) return null;
  return (
    <ul className="reason-list">
      {reasons.map((r, i) => (
        <li key={i}>
          {text(r)}
          {r.code === "any" && <ul>{r.of.map((o, j) => <li key={j}>{text(o)}</li>)}</ul>}
        </li>
      ))}
    </ul>
  );
}

/** A padlock AND a word (never colour alone), then why. */
export function Locked({ reasons, id }: { reasons: LockReason[]; id?: string }) {
  const { t } = useTranslation();
  return (
    <div className="locked-box" id={id}>
      <span className="state-tag"><span aria-hidden="true">🔒</span> {t("rules.locked")}</span>
      <ReasonList reasons={reasons} />
    </div>
  );
}

/** What a condition tree says, in the same words, for the builder (titles from the course). */
export function conditionReasons(cond: Conditions | undefined, course: TeachingCourse): LockReason[] {
  const rules = cond?.rules ?? [];
  const items = new Map(course.sections.flatMap((s) => s.items).map((i) => [i.id, i.title]));
  const sections = new Map(course.sections.map((s) => [s.id, s.title]));
  const out: LockReason[] = rules.map((r) => r.type === "item"
    ? { code: "item", need: r.need, title: items.get(r.item_id) ?? "?", item_id: r.item_id, value: r.value }
    : { code: "section", title: sections.get(r.section_id) ?? "?", section_id: r.section_id });
  return cond?.op === "any" && out.length > 1 ? [{ code: "any", of: out }] : out;
}

/** The completion rule in words. */
export function useRuleText() {
  const { t } = useTranslation();
  return (rule: string | undefined) => rule?.startsWith("score:")
    ? t("rules.rule.score", { value: rule.slice(6) }) : t(`rules.rule.${rule ?? "viewed"}`);
}
