import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";

import { useSchool } from "../schools/SchoolContext";
import { api, type MyTeachingCourse, type MyTeachingItem, type ProgressStatus } from "../shared/api";
import { ProgressBadge } from "../shared/ProgressBadge";
import { SpButton } from "../shared/primitives";
import { ItemViewer, type Opening } from "../teaching/OpenItem";
import { Locked } from "../teaching/Reasons";
import { teachingErrorKey } from "../teaching/teachingErrors";
import "../teaching/teaching.css";

/** The student's status for an item: an icon AND a word, never colour alone. */
function ItemStatus({ item }: { item: MyTeachingItem }) {
  const { t } = useTranslation();
  const st = item.status;
  if (item.kind === "lesson" && st !== "excused" && !(st === "complete" && item.lesson?.status === "not_started")) {
    return <ProgressBadge status={(item.lesson?.status ?? "not_started") as ProgressStatus} />;
  }
  const key = st === "excused" ? "excused" : (st ? st === "complete" : item.done) ? "done"
    : (st ? st === "started" : item.viewed) ? "viewed" : "new";
  const icon = { done: "✓", viewed: "◐", new: "○", excused: "–" }[key];
  return <span className="state-tag"><span aria-hidden="true">{icon}</span> {t(`myTeaching.status.${key}`)}</span>;
}

/** Group 7b: a teacher's course given to the student. Pages, files and links open here (what they open is recorded the
 *  first time); "Mark as done" says they finished it (once, for good). A lesson from Our content is a real launch and
 *  needs their own licence. After the closing date (read-only) they can still open everything, nothing is recorded. */
export function MyTeachingCoursePage() {
  const { t, i18n } = useTranslation();
  const { id = "" } = useParams();
  const { current } = useSchool();
  const sid = current?.id ?? "";
  const [course, setCourse] = useState<MyTeachingCourse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [opening, setOpening] = useState<Opening | null>(null);

  const load = useCallback(() => {
    if (!sid) return;
    api.myTeaching.get(sid, id).then((c) => (setCourse(c), setError(null))).catch((e) => setError(teachingErrorKey(e)));
  }, [sid, id]);
  useEffect(load, [load]);

  const loadPage = useCallback((itemId: string) => api.myTeaching.page(sid, id, itemId), [sid, id]);
  const loadOpen = useCallback((itemId: string) => api.myTeaching.open(sid, id, itemId), [sid, id]);
  const close = useCallback(() => {
    setOpening(null);
    load();  // viewed may have changed
  }, [load]);

  async function done(item: MyTeachingItem) {
    setError(null);
    try {
      setCourse(await api.myTeaching.done(sid, id, item.id));
      setNotice(t("myTeaching.marked", { title: item.title }));
    } catch (e) {
      setError(teachingErrorKey(e));
    }
  }

  if (!course) {
    return (
      <main className="teaching-main">
        <p><Link to="/my-courses">{t("myTeaching.back")}</Link></p>
        {error ? <p role="alert" className="error-text">{t(error)}</p> : <p role="status">{t("common.loading")}</p>}
      </main>
    );
  }
  const open = course.state === "open";
  const until = course.available_until
    ? new Date(course.available_until).toLocaleString(i18n.language, { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" })
    : null;
  return (
    <main className="teaching-main" lang={course.language} dir={course.language === "ar" ? "rtl" : undefined}>
      <p><Link to="/my-courses">{t("myTeaching.back")}</Link></p>
      <h1>{course.title}</h1>
      {course.description && <p>{course.description}</p>}
      {open && until && <p>{t("myCourses.until", { date: until })}</p>}
      {!open && <p role="note" className="student-view-note">{t("myTeaching.readOnlyNote")}</p>}
      {error && <p role="alert" className="error-text">{t(error)}</p>}
      <p role="status" aria-live="polite">{notice}</p>
      {course.sections.length === 0 && <p>{t("teaching.student.empty")}</p>}
      {course.sections.map((s) => (
        <section key={s.id} className="builder-section" aria-labelledby={`ms-${s.id}`}>
          <h2 id={`ms-${s.id}`} style={{ margin: 0, fontSize: "1.2em" }}>{s.title}</h2>
          {s.locked && <Locked reasons={s.reasons ?? []} />}
          {s.items.length === 0 ? <p><small>{t("teaching.section.empty")}</small></p> : (
            <ul className="builder-items">
              {s.items.map((it) => (
                <li key={it.id} className="builder-item">
                  <span className="builder-meta">
                    <span className="state-tag">{t(`teaching.kind.${it.kind}`)}</span>
                    <strong>{it.title}</strong>
                    <ItemStatus item={it} />
                  </span>
                  {it.locked && !s.locked && <Locked reasons={it.reasons ?? []} id={`lock-${it.id}`} />}
                  <span className="builder-meta">
                    {it.kind === "lesson" && it.lesson && !it.lesson.licensed && !it.locked && <small>{t("myTeaching.noLicence")}</small>}
                    <SpButton variant="secondary"
                      disabled={!!it.locked || (it.kind === "lesson" && !(it.lesson?.available && it.lesson.licensed))}
                      onClick={() => setOpening({ item: it })}
                      aria-describedby={it.locked && !s.locked ? `lock-${it.id}` : undefined}
                      aria-label={t("teaching.item.openNamed", { title: it.title })}>{t("teaching.item.open")}</SpButton>
                    {(it.can_mark ?? (open && it.kind !== "lesson" && !it.done)) && (
                      <SpButton variant="tertiary" onClick={() => void done(it)} aria-label={t("myTeaching.markNamed", { title: it.title })}>
                        {t("myTeaching.mark")}
                      </SpButton>
                    )}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      ))}
      <ItemViewer opening={opening} onClose={close} loadPage={loadPage} loadOpen={loadOpen} student
        onLinkOpened={() => {
          const item = opening?.item;
          if (item && open) void api.myTeaching.viewed(sid, id, item.id).catch(() => undefined);
        }} />
    </main>
  );
}
