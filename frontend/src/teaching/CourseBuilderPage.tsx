import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router-dom";
import { combine } from "@atlaskit/pragmatic-drag-and-drop/combine";
import { draggable, dropTargetForElements, monitorForElements } from "@atlaskit/pragmatic-drag-and-drop/element/adapter";

import { useAuth } from "../auth/AuthContext";
import { useSchool } from "../schools/SchoolContext";
import {
  api, ApiError, type LessonChoice, type PageLanguage, type TeachingCourse, type TeachingItem, type TeachingKind, type TeachingSection,
  type TeachingState,
} from "../shared/api";
import { Modal } from "../shared/Modal";
import { RowMenu } from "../shared/RowMenu";
import { SpButton, SpInput, SpSelect } from "../shared/primitives";
import { datesProblem, fromLocalInput, toLocalInput } from "./dates";
import { dropOnItem, moveItem, moveSection, orderOf, sameOrder, type Order } from "./builderOrder";
import { GivePanel } from "./GivePanel";
import { OpenItem, type Opening } from "./OpenItem";
import { conditionReasons, ReasonList, useRuleText } from "./Reasons";
import { RulesDialog, type RulesTarget } from "./RulesDialog";
import { StateTag } from "./StateTag";
import { StudentView } from "./StudentView";
import { teachingErrorKey } from "./teachingErrors";
import "./teaching.css";


function DatesText({ from, until }: { from: string | null; until: string | null }) {
  const { t, i18n } = useTranslation();
  const f = (iso: string) => new Date(iso).toLocaleString(i18n.language, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  if (!from && !until) return null;
  return <small>{from && until ? t("teaching.dates.between", { from: f(from), until: f(until) })
    : from ? t("teaching.dates.from", { from: f(from) }) : t("teaching.dates.until", { until: f(until!) })}</small>;
}

type Dialog =
  | { kind: "details" } | { kind: "editors" } | { kind: "copy" } | { kind: "deleteCourse" }
  | { kind: "section"; section: TeachingSection } | { kind: "deleteSection"; section: TeachingSection }
  | { kind: "newItem"; section: TeachingSection } | { kind: "item"; item: TeachingItem } | { kind: "deleteItem"; item: TeachingItem }
  | { kind: "rules"; target: RulesTarget }
  | null;

/** 7c: a row's rules in words under its title (what makes it done, when it opens, who it is for). */
function RulesSummary({ course, conditions, rule, inOrder, hide }: {
  course: TeachingCourse; conditions: TeachingItem["conditions"]; rule?: string; inOrder?: boolean; hide?: boolean;
}) {
  const { t } = useTranslation();
  const ruleText = useRuleText();
  const reasons = conditionReasons(conditions, course);
  const only = conditions?.only;
  const names = course.audience_names ?? {};
  const onlyNames = only ? [...only.group_ids, ...only.student_ids].map((x) => names[x] ?? "?") : [];
  const showRule = rule !== undefined && rule !== "viewed" && rule !== "moveon";
  if (!showRule && !reasons.length && !onlyNames.length && !inOrder && !hide) return null;
  return (
    <div className="rules-summary">
      {showRule && <small>{ruleText(rule)}</small>}
      {inOrder && <small>{t("rules.summary.inOrder")}</small>}
      {reasons.length > 0 && <small>{t("rules.summary.conditions")}</small>}
      <ReasonList reasons={reasons} />
      {onlyNames.length > 0 && <small>{t("rules.summary.only", { names: onlyNames.join("; ") })}</small>}
      {hide && <small>{t("rules.summary.hide")}</small>}
    </div>
  );
}

/** Group 7a: the course builder. Sections and items, each a draft / published / hidden, with opening dates; reorder by
 *  drag and drop (mouse) AND by the Move buttons and menus (keyboard, screen readers); "See it as a student". A
 *  coordinator, or anyone who may only read, sees the same page without the controls. */
export function CourseBuilderPage() {
  const { t } = useTranslation();
  const { id = "" } = useParams();
  const { current, myRoles } = useSchool();
  const { user } = useAuth();
  const nav = useNavigate();
  const [course, setCourse] = useState<TeachingCourse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [errorTitles, setErrorTitles] = useState<string[]>([]);  // 7c: the conditions that use what was to be deleted
  const [notice, setNotice] = useState<string | null>(null);
  const [dialog, setDialog] = useState<Dialog>(null);
  const [studentView, setStudentView] = useState(false);
  const [opening, setOpening] = useState<Opening | null>(null);
  const [newSection, setNewSection] = useState("");
  const canCreate = user?.role === "owner" || myRoles.includes("teacher") || myRoles.includes("school_admin");
  const sid = current?.id ?? "";

  const load = useCallback(() => {
    if (!sid) return;
    api.teaching.get(sid, id).then((c) => (setCourse(c), setError(null))).catch((e) => setError(teachingErrorKey(e)));
  }, [sid, id]);
  useEffect(load, [load]);

  async function act(run: () => Promise<TeachingCourse | void>, done?: string) {
    setError(null);
    setErrorTitles([]);
    try {
      const c = await run();
      if (c) setCourse(c);
      else load();
      setNotice(done ? t(done) : null);
      setDialog(null);
      return true;
    } catch (e) {
      setError(teachingErrorKey(e));
      if (e instanceof ApiError) setErrorTitles(e.titles);
      if ((e as { code?: string }).code === "order_changed") load();
      return false;
    }
  }

  const saveOrder = useCallback((next: Order) => {
    if (!course || sameOrder(next, orderOf(course))) return;
    void act(() => api.teaching.order(sid, id, next), "teaching.notice.moved");
  }, [course, sid, id]);  // eslint-disable-line react-hooks/exhaustive-deps

  // Drag and drop (mouse and touch): one monitor works out the new order from what was dropped where.
  useEffect(() => monitorForElements({
    onDrop: ({ source, location }) => {
      if (!course) return;
      const target = location.current.dropTargets[0]?.data;
      if (!target) return;
      const order = orderOf(course);
      if (source.data.type === "item") {
        if (target.type === "item") saveOrder(dropOnItem(order, String(source.data.id), String(target.id)));
        else if (target.type === "section") saveOrder(moveItem(order, String(source.data.id), String(target.id), Infinity));
      } else if (source.data.type === "section" && target.type === "section") {
        saveOrder(moveSection(order, String(source.data.id), order.findIndex((s) => s.id === target.id)));
      }
    },
  }), [course, saveOrder]);

  if (!course) {
    return (
      <main className="teaching-main">
        <p><Link to="/courses">{t("teaching.builder.back")}</Link></p>
        {error ? <p role="alert" className="error-text">{t(error)}</p> : <p role="status">{t("common.loading")}</p>}
      </main>
    );
  }

  const edit = course.can_edit && !studentView;
  const order = orderOf(course);
  const stateButton = (next: TeachingState, label: string) => (
    <SpButton variant={next === "published" ? "primary" : "secondary"} onClick={() => void act(() => api.teaching.patch(sid, id, { state: next }),
      `teaching.notice.course.${next}`)}>{t(label)}</SpButton>
  );

  return (
    <main className="teaching-main">
      <p><Link to="/courses">{t("teaching.builder.back")}</Link></p>
      <h1>{course.title}</h1>
      <div className="builder-meta">
        <StateTag state={course.state} />
        <span>{t("teaching.builder.author", { name: course.author_name ?? t("teaching.list.noAuthor") })}</span>
        {course.editors.length > 0 && <span>· {t("teaching.builder.editors", { names: course.editors.map((e) => e.display_name).join(", ") })}</span>}
        {!course.can_edit && <span>· {t("teaching.list.readOnly")}</span>}
      </div>
      {course.description && <p>{course.description}</p>}
      <div className="teaching-row">
        {course.can_edit && !studentView && course.state !== "published" && stateButton("published", "teaching.builder.publish")}
        {course.can_edit && !studentView && course.state === "published" && stateButton("hidden", "teaching.builder.hide")}
        {course.can_edit && !studentView && course.state === "hidden" && stateButton("draft", "teaching.builder.toDraft")}
        <Link className="sp-btn sp-btn--secondary" to={`/courses/${id}/progress`}>{t("grid.open")}</Link>
        <SpButton variant="secondary" aria-pressed={studentView} onClick={() => setStudentView((v) => !v)}>
          {studentView ? t("teaching.builder.backToBuilder") : t("teaching.builder.studentView")}
        </SpButton>
        {!studentView && (
          <RowMenu label={t("teaching.builder.more")} items={[
            ...(course.can_edit ? [{ key: "details", label: t("teaching.builder.details"), onSelect: () => setDialog({ kind: "details" }) }] : []),
            ...(course.can_manage ? [{ key: "editors", label: t("teaching.builder.chooseEditors"), onSelect: () => setDialog({ kind: "editors" }) }] : []),
            ...(canCreate ? [{ key: "copy", label: t("teaching.builder.copy"), onSelect: () => setDialog({ kind: "copy" }) }] : []),
            ...(course.can_manage && !course.ever_published
              ? [{ key: "delete", label: t("teaching.builder.delete"), onSelect: () => setDialog({ kind: "deleteCourse" }) }] : []),
          ]} />
        )}
      </div>
      <p><small>{t(`teaching.builder.stateHelp.${course.state}`)}</small></p>
      {error && (
        <div role="alert" className="error-text">
          <p>{t(error)}</p>
          {errorTitles.length > 0 && <ul>{errorTitles.map((x, i) => <li key={i}>{x}</li>)}</ul>}
        </div>
      )}
      <p role="status" aria-live="polite">{notice}</p>

      {studentView ? (
        <StudentView course={course} onOpen={setOpening} />
      ) : (
        <>
          {course.sections.length === 0 && <p>{t("teaching.builder.noSections")}</p>}
          {course.sections.map((s, si) => (
            <SectionBlock key={s.id} section={s} index={si} count={course.sections.length} edit={edit}
              sections={course.sections} course={course}
              onMove={(to) => saveOrder(moveSection(order, s.id, to))}
              onMoveItem={(itemId, section, to) => saveOrder(moveItem(order, itemId, section, to))}
              onDialog={setDialog} onOpen={setOpening}
              onState={(it, state) => void act(async () => {
                await api.teaching.patchItem(sid, id, it.id, { state });
              }, `teaching.notice.item.${state}`)}
              onSectionState={(state) => void act(() => api.teaching.patchSection(sid, id, s.id, { state }), `teaching.notice.section.${state}`)}
              onPage={(it) => nav(`/courses/${id}/pages/${it.id}`)} />
          ))}
          {edit && (
            <form className="teaching-row" onSubmit={(e) => {
              e.preventDefault();
              if (newSection.trim()) void act(() => api.teaching.addSection(sid, id, newSection.trim()), "teaching.notice.sectionAdded")
                .then((ok) => ok && setNewSection(""));
            }}>
              <div className="field">
                <label htmlFor="new-section">{t("teaching.builder.newSection")}</label>
                <SpInput id="new-section" value={newSection} maxLength={200} onChange={(e) => setNewSection(e.target.value)} />
              </div>
              <SpButton type="submit" disabled={!newSection.trim()}>{t("teaching.builder.addSection")}</SpButton>
            </form>
          )}
          <GivePanel schoolId={sid} course={course} />
        </>
      )}

      <DetailsDialog open={dialog?.kind === "details"} course={course} onClose={() => setDialog(null)}
        save={(b) => act(() => api.teaching.patch(sid, id, b), "teaching.notice.saved")} />
      <EditorsDialog open={dialog?.kind === "editors"} course={course} schoolId={sid} onClose={() => setDialog(null)}
        save={(ids) => act(() => api.teaching.setEditors(sid, id, ids), "teaching.notice.saved")} />
      <CopyDialog open={dialog?.kind === "copy"} course={course} onClose={() => setDialog(null)}
        copy={async (title) => {
          try {
            const c = await api.teaching.copy(sid, id, title);
            setDialog(null);
            nav(`/courses/${c.id}`);
          } catch (e) {
            setError(teachingErrorKey(e));
            setDialog(null);
          }
        }} />
      <Confirm open={dialog?.kind === "deleteCourse"} title={t("teaching.builder.delete")} text={t("teaching.confirm.course", { title: course.title })}
        onClose={() => setDialog(null)} confirm={async () => {
          try {
            await api.teaching.remove(sid, id);
            nav("/courses");
          } catch (e) {
            setError(teachingErrorKey(e));
            setDialog(null);
          }
        }} />
      {dialog?.kind === "section" && (
        <SectionDialog section={dialog.section} error={error} onClose={() => (setDialog(null), setError(null))}
          save={(b) => act(() => api.teaching.patchSection(sid, id, dialog.section.id, b), "teaching.notice.saved")} />
      )}
      {dialog?.kind === "deleteSection" && (
        <Confirm open title={t("teaching.section.delete")} onClose={() => setDialog(null)}
          text={t(dialog.section.items.length ? "teaching.confirm.sectionWithItems" : "teaching.confirm.section",
            { title: dialog.section.title, count: dialog.section.items.length })}
          confirm={() => act(() => api.teaching.deleteSection(sid, id, dialog.section.id), "teaching.notice.deleted").then((ok) => { if (!ok) setDialog(null); })} />
      )}
      {dialog?.kind === "newItem" && current && (
        <ItemDialog schoolId={sid} courseId={id} section={dialog.section} courseLanguage={course.language} onClose={() => setDialog(null)}
          done={(item) => {
            setDialog(null);
            if (item.kind === "page") nav(`/courses/${id}/pages/${item.id}`);
            else {
              setNotice(t("teaching.notice.itemAdded"));
              load();
            }
          }} />
      )}
      {dialog?.kind === "item" && (
        <ItemDialog schoolId={sid} courseId={id} item={dialog.item} courseLanguage={course.language} onClose={() => setDialog(null)}
          done={() => {
            setDialog(null);
            setNotice(t("teaching.notice.saved"));
            load();
          }} />
      )}
      {dialog?.kind === "deleteItem" && (
        <Confirm open title={t("teaching.item.delete")} text={t("teaching.confirm.item", { title: dialog.item.title })}
          onClose={() => setDialog(null)}
          confirm={() => act(() => api.teaching.deleteItem(sid, id, dialog.item.id), "teaching.notice.deleted").then((ok) => { if (!ok) setDialog(null); })} />
      )}
      {dialog?.kind === "rules" && (
        <RulesDialog schoolId={sid} course={course} target={dialog.target} onClose={() => setDialog(null)}
          saved={() => {
            setDialog(null);
            setNotice(t("rules.saved"));
            load();
          }} />
      )}
      <OpenItem schoolId={sid} courseId={id} opening={opening} onClose={() => setOpening(null)} />
    </main>
  );
}

function SectionBlock({ section, index, count, edit, sections, course, onMove, onMoveItem, onDialog, onOpen, onState, onSectionState, onPage }: {
  section: TeachingSection;
  course: TeachingCourse;
  index: number;
  count: number;
  edit: boolean;
  sections: TeachingSection[];
  onMove: (to: number) => void;
  onMoveItem: (itemId: string, section: string, to: number) => void;
  onDialog: (d: Dialog) => void;
  onOpen: (o: Opening) => void;
  onState: (it: TeachingItem, s: TeachingState) => void;
  onSectionState: (s: TeachingState) => void;
  onPage: (it: TeachingItem) => void;
}) {
  const { t } = useTranslation();
  const ref = useRef<HTMLElement>(null);
  const handle = useRef<HTMLButtonElement>(null);
  const [over, setOver] = useState(false);
  const [dragging, setDragging] = useState(false);
  const headingId = `section-${section.id}`;

  useEffect(() => {
    if (!edit || !ref.current || !handle.current) return;
    return combine(
      draggable({ element: ref.current, dragHandle: handle.current, getInitialData: () => ({ type: "section", id: section.id }),
        onDragStart: () => setDragging(true), onDrop: () => setDragging(false) }),
      dropTargetForElements({ element: ref.current, getData: () => ({ type: "section", id: section.id }),
        onDragEnter: () => setOver(true), onDragLeave: () => setOver(false), onDrop: () => setOver(false) }),
    );
  }, [edit, section.id]);

  return (
    <section ref={ref} className="builder-section" aria-labelledby={headingId} data-drop={over} data-dragging={dragging}>
      <div className="builder-section-head">
        <div className="builder-meta">
          {edit && <button ref={handle} type="button" className="drag-handle" aria-hidden="true" tabIndex={-1}
            title={t("teaching.builder.dragHint")}>⋮⋮</button>}
          <h2 id={headingId} style={{ margin: 0, fontSize: "1.2em" }}>{section.title}</h2>
          <StateTag state={section.state} />
          <DatesText from={section.available_from} until={section.available_until} />
        </div>
        <RulesSummary course={course} conditions={section.conditions} inOrder={section.in_order} />
        {edit && (
          <div className="builder-meta">
            <SpButton variant="secondary" onClick={() => onDialog({ kind: "newItem", section })}
              aria-label={t("teaching.section.addItemNamed", { title: section.title })}>{t("teaching.section.addItem")}</SpButton>
            <RowMenu label={t("teaching.builder.more")} ariaLabel={t("teaching.section.moreNamed", { title: section.title })} items={[
              ...(section.state !== "published" ? [{ key: "pub", label: t("teaching.section.publish"), onSelect: () => onSectionState("published") }] : []),
              ...(section.state === "published" ? [{ key: "hide", label: t("teaching.section.hide"), onSelect: () => onSectionState("hidden") }] : []),
              { key: "edit", label: t("teaching.section.edit"), onSelect: () => onDialog({ kind: "section", section }) },
              { key: "rules", label: t("rules.open"), onSelect: () => onDialog({ kind: "rules", target: { kind: "section", section } }) },
              ...(index > 0 ? [{ key: "up", label: t("teaching.move.up"), onSelect: () => onMove(index - 1) }] : []),
              ...(index < count - 1 ? [{ key: "down", label: t("teaching.move.down"), onSelect: () => onMove(index + 1) }] : []),
              { key: "delete", label: t("teaching.section.delete"), onSelect: () => onDialog({ kind: "deleteSection", section }) },
            ]} />
          </div>
        )}
      </div>
      {section.items.length === 0 ? <p><small>{t("teaching.section.empty")}</small></p> : (
        <ul className="builder-items">
          {section.items.map((it, ii) => (
            <ItemRow key={it.id} item={it} index={ii} section={section} sections={sections} edit={edit} course={course}
              onMoveItem={onMoveItem} onDialog={onDialog} onOpen={onOpen} onState={onState} onPage={onPage} />
          ))}
        </ul>
      )}
    </section>
  );
}

function ItemRow({ item, index, section, sections, edit, course, onMoveItem, onDialog, onOpen, onState, onPage }: {
  item: TeachingItem;
  course: TeachingCourse;
  index: number;
  section: TeachingSection;
  sections: TeachingSection[];
  edit: boolean;
  onMoveItem: (itemId: string, section: string, to: number) => void;
  onDialog: (d: Dialog) => void;
  onOpen: (o: Opening) => void;
  onState: (it: TeachingItem, s: TeachingState) => void;
  onPage: (it: TeachingItem) => void;
}) {
  const { t } = useTranslation();
  const ref = useRef<HTMLLIElement>(null);
  const handle = useRef<HTMLButtonElement>(null);
  const [over, setOver] = useState(false);
  const [dragging, setDragging] = useState(false);

  useEffect(() => {
    if (!edit || !ref.current || !handle.current) return;
    return combine(
      draggable({ element: ref.current, dragHandle: handle.current, getInitialData: () => ({ type: "item", id: item.id }),
        onDragStart: () => setDragging(true), onDrop: () => setDragging(false) }),
      dropTargetForElements({ element: ref.current, getData: () => ({ type: "item", id: item.id }),
        canDrop: ({ source }) => source.data.type === "item",
        onDragEnter: () => setOver(true), onDragLeave: () => setOver(false), onDrop: () => setOver(false) }),
    );
  }, [edit, item.id]);

  const detail = item.kind === "file" && item.file ? `${item.file.name} · ${Math.max(1, Math.round(item.file.size / 1024))} KB`
    : item.kind === "link" ? item.url
    : item.kind === "lesson" && item.lesson ? (item.lesson.available
      ? `${item.lesson.course_title ?? ""} · ${item.lesson.au_title ?? ""}` : t("teaching.item.lessonUnavailable"))
    : item.kind === "page" ? t(`teaching.language.${item.language ?? "en"}`) : "";
  const others = sections.filter((s) => s.id !== section.id);
  return (
    <li ref={ref} className="builder-item" data-drop={over} data-dragging={dragging}>
      <div className="builder-meta">
        {edit && <button ref={handle} type="button" className="drag-handle" aria-hidden="true" tabIndex={-1}
          title={t("teaching.builder.dragHint")}>⋮⋮</button>}
        <span className="state-tag">{t(`teaching.kind.${item.kind}`)}</span>
        <strong>{item.title}</strong>
        <StateTag state={item.state} />
        {detail && <small>{detail}</small>}
        <DatesText from={item.available_from} until={item.available_until} />
      </div>
      <RulesSummary course={course} conditions={item.conditions} rule={item.completion_rule} hide={item.hide_when_locked} />
      <div className="builder-meta">
        <SpButton variant="secondary" onClick={() => onOpen({ item })} aria-label={t("teaching.item.openNamed", { title: item.title })}
          disabled={item.kind === "lesson" && !item.lesson?.available}>
          {t("teaching.item.open")}
        </SpButton>
        {edit && (
          <RowMenu label={t("teaching.builder.more")} ariaLabel={t("teaching.item.moreNamed", { title: item.title })} items={[
            ...(item.kind === "page" ? [{ key: "write", label: t("teaching.item.write"), onSelect: () => onPage(item) }] : []),
            { key: "edit", label: t("teaching.item.edit"), onSelect: () => onDialog({ kind: "item", item }) },
            { key: "rules", label: t("rules.open"), onSelect: () => onDialog({ kind: "rules", target: { kind: "item", item } }) },
            ...(item.state !== "published" ? [{ key: "pub", label: t("teaching.item.publish"), onSelect: () => onState(item, "published") }] : []),
            ...(item.state === "published" ? [{ key: "hide", label: t("teaching.item.hide"), onSelect: () => onState(item, "hidden") }] : []),
            ...(index > 0 ? [{ key: "up", label: t("teaching.move.up"), onSelect: () => onMoveItem(item.id, section.id, index - 1) }] : []),
            ...(index < section.items.length - 1
              ? [{ key: "down", label: t("teaching.move.down"), onSelect: () => onMoveItem(item.id, section.id, index + 1) }] : []),
            ...others.map((o) => ({ key: `to-${o.id}`, label: t("teaching.move.toSection", { title: o.title }),
              onSelect: () => onMoveItem(item.id, o.id, Infinity) })),
            { key: "delete", label: t("teaching.item.delete"), onSelect: () => onDialog({ kind: "deleteItem", item }) },
          ]} />
        )}
      </div>
    </li>
  );
}

// --- Dialogs -------------------------------------------------------------------------------------------------------------

function Confirm({ open, title, text, onClose, confirm }: { open: boolean; title: string; text: string; onClose: () => void; confirm: () => Promise<void> }) {
  const { t } = useTranslation();
  const [busy, setBusy] = useState(false);
  return (
    <Modal open={open} onClose={onClose} title={title}
      footer={<>
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton onClick={() => (setBusy(true), void confirm().finally(() => setBusy(false)))} disabled={busy}>{t("teaching.confirm.yes")}</SpButton>
      </>}>
      <p>{text}</p>
    </Modal>
  );
}

function DetailsDialog({ open, course, onClose, save }: {
  open: boolean; course: TeachingCourse; onClose: () => void;
  save: (b: { title: string; description: string | null; language: PageLanguage }) => Promise<boolean>;
}) {
  const { t } = useTranslation();
  const [title, setTitle] = useState(course.title);
  const [description, setDescription] = useState(course.description ?? "");
  const [language, setLanguage] = useState<PageLanguage>(course.language);
  useEffect(() => {
    if (open) {
      setTitle(course.title);
      setDescription(course.description ?? "");
      setLanguage(course.language);
    }
  }, [open, course]);
  return (
    <Modal open={open} onClose={onClose} title={t("teaching.builder.details")}
      footer={<>
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton disabled={!title.trim()} onClick={() => void save({ title: title.trim(), description: description.trim() || null, language })}>
          {t("teaching.save")}
        </SpButton>
      </>}>
      <div className="field">
        <label htmlFor="course-title">{t("teaching.field.title")}</label>
        <SpInput id="course-title" value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="course-desc">{t("teaching.field.description")}</label>
        <textarea id="course-desc" className="text-input" rows={3} maxLength={2000} value={description}
          onChange={(e) => setDescription(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="course-lang">{t("teaching.field.courseLanguage")}</label>
        <SpSelect id="course-lang" value={language} onChange={(e) => setLanguage(e.target.value as PageLanguage)}>
          <option value="en">{t("teaching.language.en")}</option>
          <option value="fr">{t("teaching.language.fr")}</option>
          <option value="ar">{t("teaching.language.ar")}</option>
        </SpSelect>
      </div>
    </Modal>
  );
}

function EditorsDialog({ open, course, schoolId, onClose, save }: {
  open: boolean; course: TeachingCourse; schoolId: string; onClose: () => void; save: (ids: string[]) => Promise<boolean>;
}) {
  const { t } = useTranslation();
  const [teachers, setTeachers] = useState<{ id: string; display_name: string }[] | null>(null);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  useEffect(() => {
    if (!open) return;
    setChosen(new Set(course.editors.map((e) => e.id)));
    api.teaching.teachers(schoolId).then(setTeachers).catch(() => setTeachers([]));
  }, [open, course, schoolId]);
  const list = (teachers ?? []).filter((x) => x.id !== course.author_id);
  return (
    <Modal open={open} onClose={onClose} title={t("teaching.builder.chooseEditors")}
      footer={<>
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton onClick={() => void save([...chosen])}>{t("teaching.save")}</SpButton>
      </>}>
      <p>{t("teaching.editors.help")}</p>
      {!teachers && <p role="status">{t("common.loading")}</p>}
      {teachers && list.length === 0 && <p>{t("teaching.editors.none")}</p>}
      <fieldset style={{ border: 0, padding: 0 }}>
        <legend className="visually-hidden">{t("teaching.builder.chooseEditors")}</legend>
        {list.map((x) => (
          <label key={x.id} style={{ display: "flex", gap: 8, alignItems: "center", minBlockSize: 32 }}>
            <input type="checkbox" checked={chosen.has(x.id)} onChange={(e) => {
              const next = new Set(chosen);
              if (e.target.checked) next.add(x.id);
              else next.delete(x.id);
              setChosen(next);
            }} />
            {x.display_name}
          </label>
        ))}
      </fieldset>
    </Modal>
  );
}

function CopyDialog({ open, course, onClose, copy }: { open: boolean; course: TeachingCourse; onClose: () => void; copy: (title: string) => Promise<void> }) {
  const { t } = useTranslation();
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (open) {
      setTitle(t("teaching.copy.defaultTitle", { title: course.title }).slice(0, 200));
      setBusy(false);
    }
  }, [open, course, t]);
  return (
    <Modal open={open} onClose={onClose} title={t("teaching.builder.copy")}
      footer={<>
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton disabled={!title.trim() || busy} onClick={() => (setBusy(true), void copy(title.trim()))}>
          {busy ? t("common.saving") : t("teaching.copy.make")}
        </SpButton>
      </>}>
      <p>{t("teaching.copy.help")}</p>
      <div className="field">
        <label htmlFor="copy-title">{t("teaching.field.title")}</label>
        <SpInput id="copy-title" value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
      </div>
    </Modal>
  );
}

function StateAndDates({ state, setState, from, setFrom, until, setUntil, idp }: {
  state: TeachingState; setState: (s: TeachingState) => void; from: string; setFrom: (v: string) => void;
  until: string; setUntil: (v: string) => void; idp: string;
}) {
  const { t } = useTranslation();
  return (
    <>
      <div className="field">
        <label htmlFor={`${idp}-state`}>{t("teaching.field.state")}</label>
        <SpSelect id={`${idp}-state`} value={state} onChange={(e) => setState(e.target.value as TeachingState)}>
          <option value="draft">{t("teaching.state.draft")}</option>
          <option value="published">{t("teaching.state.published")}</option>
          <option value="hidden">{t("teaching.state.hidden")}</option>
        </SpSelect>
      </div>
      <div className="teaching-row">
        <div className="field">
          <label htmlFor={`${idp}-from`}>{t("teaching.field.from")}</label>
          <input id={`${idp}-from`} className="text-input" type="datetime-local" value={from} onChange={(e) => setFrom(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor={`${idp}-until`}>{t("teaching.field.until")}</label>
          <input id={`${idp}-until`} className="text-input" type="datetime-local" value={until} onChange={(e) => setUntil(e.target.value)} />
        </div>
      </div>
      <p><small>{t("teaching.dates.help")}</small></p>
    </>
  );
}

function SectionDialog({ section, onClose, save, error }: {
  section: TeachingSection; onClose: () => void; error: string | null;
  save: (b: { title: string; state: TeachingState; available_from: string | null; available_until: string | null }) => Promise<boolean>;
}) {
  const { t } = useTranslation();
  const [title, setTitle] = useState(section.title);
  const [state, setState] = useState<TeachingState>(section.state);
  const [from, setFrom] = useState(toLocalInput(section.available_from));
  const [until, setUntil] = useState(toLocalInput(section.available_until));
  const [problem, setProblem] = useState<string | null>(null);
  function go() {
    const p = datesProblem("section", from, until);
    setProblem(p);
    if (!p) void save({ title: title.trim(), state, available_from: fromLocalInput(from), available_until: fromLocalInput(until) });
  }
  const shown = problem ?? error;
  return (
    <Modal open onClose={onClose} title={t("teaching.section.edit")}
      footer={<>
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton disabled={!title.trim()} onClick={go}>{t("teaching.save")}</SpButton>
      </>}>
      <div className="field">
        <label htmlFor="section-title">{t("teaching.field.title")}</label>
        <SpInput id="section-title" value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
      </div>
      <StateAndDates idp="section" state={state} setState={setState} from={from} setFrom={setFrom} until={until} setUntil={setUntil} />
      {shown && <p role="alert" className="error-text">{t(shown)}</p>}
    </Modal>
  );
}

/** Add an item to a section (choose its kind first), or change one. A page's text is written in the page editor. */
function ItemDialog({ schoolId, courseId, section, item, courseLanguage, onClose, done }: {
  schoolId: string; courseId: string; section?: TeachingSection; item?: TeachingItem; courseLanguage: PageLanguage;
  onClose: () => void; done: (item: TeachingItem) => void;
}) {
  const { t } = useTranslation();
  const [kind, setKind] = useState<TeachingKind>(item?.kind ?? "page");
  const [title, setTitle] = useState(item?.title ?? "");
  const [language, setLanguage] = useState<PageLanguage>(item?.language ?? courseLanguage);
  const [url, setUrl] = useState(item?.url ?? "https://");
  const [file, setFile] = useState<File | null>(null);
  const [lessons, setLessons] = useState<LessonChoice[] | null>(null);
  const [lessonCourse, setLessonCourse] = useState(item?.lesson?.content_course_id ?? "");
  const [lessonAu, setLessonAu] = useState(item?.lesson?.au_id ?? "");
  const [state, setState] = useState<TeachingState>(item?.state ?? "draft");
  const [from, setFrom] = useState(toLocalInput(item?.available_from ?? null));
  const [until, setUntil] = useState(toLocalInput(item?.available_until ?? null));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (kind === "lesson" && lessons === null) api.teaching.lessons(schoolId).then(setLessons).catch(() => setLessons([]));
  }, [kind, lessons, schoolId]);
  const chosenCourse = lessons?.find((l) => l.content_course_id === lessonCourse);

  async function go() {
    if (!title.trim()) return setError("teaching.error.titleNeeded");
    const p = item ? datesProblem("item", from, until) : null;
    if (p) return setError(p);
    setBusy(true);
    setError(null);
    try {
      let payload: Record<string, unknown> | undefined;
      if (kind === "link") payload = { url: url.trim() };
      if (kind === "lesson") payload = { content_course_id: lessonCourse, au_id: lessonAu };
      if (kind === "file" && file) payload = { file_id: (await api.teaching.upload(schoolId, courseId, file, "file")).id };
      if (kind === "file" && !file && !item) throw new Error("teaching.error.file_missing");
      if (item) {
        const out = await api.teaching.patchItem(schoolId, courseId, item.id, {
          title: title.trim(), state, available_from: fromLocalInput(from), available_until: fromLocalInput(until),
          ...(payload ? { payload } : {}),
        });
        done(out);
      } else {
        if (kind === "page") payload = { language, doc: { type: "doc", content: [{ type: "paragraph" }] } };
        done(await api.teaching.addItem(schoolId, courseId, { section_id: section!.id, kind, title: title.trim(), payload: payload ?? {} }));
      }
    } catch (e) {
      setError(e instanceof Error && e.message.startsWith("teaching.") ? e.message : teachingErrorKey(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal open onClose={onClose} title={item ? t("teaching.item.edit") : t("teaching.item.addTo", { title: section?.title ?? "" })}
      footer={<>
        <SpButton variant="secondary" onClick={onClose}>{t("dialog.cancel")}</SpButton>
        <SpButton onClick={() => void go()} disabled={busy}>
          {busy ? t("common.saving") : item ? t("teaching.save") : kind === "page" ? t("teaching.item.createPage") : t("teaching.item.add")}
        </SpButton>
      </>}>
      {!item && (
        <fieldset style={{ border: 0, padding: 0 }}>
          <legend>{t("teaching.item.kindQuestion")}</legend>
          {(["page", "file", "link", "lesson"] as TeachingKind[]).map((k) => (
            <label key={k} style={{ display: "flex", gap: 8, alignItems: "flex-start", minBlockSize: 32 }}>
              <input type="radio" name="item-kind" value={k} checked={kind === k} onChange={() => setKind(k)} />
              <span><strong>{t(`teaching.kind.${k}`)}</strong> <small>{t(`teaching.kindHelp.${k}`)}</small></span>
            </label>
          ))}
        </fieldset>
      )}
      <div className="field">
        <label htmlFor="item-title">{t("teaching.field.title")}</label>
        <SpInput id="item-title" value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
      </div>
      {kind === "page" && !item && (
        <div className="field">
          <label htmlFor="item-lang">{t("teaching.field.pageLanguage")}</label>
          <SpSelect id="item-lang" value={language} onChange={(e) => setLanguage(e.target.value as PageLanguage)}>
            <option value="en">{t("teaching.language.en")}</option>
            <option value="fr">{t("teaching.language.fr")}</option>
            <option value="ar">{t("teaching.language.ar")}</option>
          </SpSelect>
        </div>
      )}
      {kind === "link" && (
        <div className="field">
          <label htmlFor="item-url">{t("teaching.link.url")}</label>
          <SpInput id="item-url" value={url} inputMode="url" onChange={(e) => setUrl(e.target.value)} aria-describedby="item-url-help" />
          <small id="item-url-help">{t("teaching.item.linkHelp")}</small>
        </div>
      )}
      {kind === "file" && (
        <div className="field">
          <label htmlFor="item-file">{item ? t("teaching.item.replaceFile") : t("teaching.item.file")}</label>
          {item?.file && <p><small>{t("teaching.item.currentFile", { name: item.file.name })}</small></p>}
          <input id="item-file" type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} aria-describedby="item-file-help"
            accept=".pdf,.png,.jpg,.jpeg,.gif,.webp,.mp3,.m4a,.ogg,.wav,.mp4,.webm,.txt,.docx,.pptx,.xlsx,.odt,.odp,.ods" />
          <small id="item-file-help">{t("teaching.item.fileHelp")}</small>
        </div>
      )}
      {kind === "lesson" && (
        <>
          {lessons === null && <p role="status">{t("common.loading")}</p>}
          {lessons && lessons.length === 0 && <p>{t("teaching.item.noLessons")}</p>}
          {lessons && lessons.length > 0 && (
            <>
              <div className="field">
                <label htmlFor="item-lesson-course">{t("teaching.item.lessonCourse")}</label>
                <SpSelect id="item-lesson-course" value={lessonCourse} onChange={(e) => {
                  setLessonCourse(e.target.value);
                  setLessonAu(lessons.find((l) => l.content_course_id === e.target.value)?.aus[0]?.au_id ?? "");
                }}>
                  <option value="">{t("teaching.item.choose")}</option>
                  {lessons.map((l) => <option key={l.content_course_id} value={l.content_course_id}>{l.title}</option>)}
                </SpSelect>
              </div>
              {chosenCourse && chosenCourse.aus.length > 1 && (
                <div className="field">
                  <label htmlFor="item-lesson-au">{t("teaching.item.lessonActivity")}</label>
                  <SpSelect id="item-lesson-au" value={lessonAu} onChange={(e) => setLessonAu(e.target.value)}>
                    {chosenCourse.aus.map((a) => <option key={a.au_id} value={a.au_id}>{a.title}</option>)}
                  </SpSelect>
                </div>
              )}
              <p><small>{t("teaching.item.licenceNote")}</small></p>
            </>
          )}
        </>
      )}
      {item && <StateAndDates idp="item" state={state} setState={setState} from={from} setFrom={setFrom} until={until} setUntil={setUntil} />}
      {!item && <p><small>{t("teaching.item.draftNote")}</small></p>}
      {error && <p role="alert" className="error-text">{t(error)}</p>}
    </Modal>
  );
}
