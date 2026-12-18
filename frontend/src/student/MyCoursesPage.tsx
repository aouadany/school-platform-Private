import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { PreviewDialog } from "../admin/PreviewDialog";
import { contentErrorKey } from "../admin/importErrors";
import { useSchool } from "../schools/SchoolContext";
import { api, type MyCourse, type MyTeachingRow } from "../shared/api";
import { ProgressBadge } from "../shared/ProgressBadge";
import { SpButton, SpCard } from "../shared/primitives";

function when(iso: string, lang: string) {
  return new Date(iso).toLocaleDateString(lang, { day: "numeric", month: "long", year: "numeric" });
}

/** Group 6b: the courses a student holds a licence for in this school, with their OWN progress. Open / Continue starts a
 *  real launch (everything counts); the lesson runs in the same protected window as a preview. A course they wait for, or
 *  whose licence ended, says so and has no button. Nothing about seats or other students. */
export function MyCoursesPage() {
  const { t, i18n } = useTranslation();
  const { current } = useSchool();
  const [rows, setRows] = useState<MyCourse[] | null>(null);
  const [taught, setTaught] = useState<MyTeachingRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [opened, setOpened] = useState<{ course: MyCourse; au?: number } | null>(null);

  const reload = useCallback(() => {
    if (!current) return;
    api.myCourses.list(current.id).then((r) => (setRows(r), setError(null))).catch((e) => setError(contentErrorKey(e)));
    api.myTeaching.list(current.id).then(setTaught).catch(() => setTaught([]));
  }, [current]);

  useEffect(() => {
    setRows(null);
    reload();
  }, [reload]);

  const close = useCallback(() => {
    setOpened(null);
    reload();
  }, [reload]);

  return (
    <main style={{ maxInlineSize: 900, marginInline: "auto", padding: 24 }}>
      <h1>{t("myCourses.title")}</h1>
      <p>{t("myCourses.intro")}</p>
      {error && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(error)}</p>}
      {rows === null && !error && <p role="status">{t("common.loading")}</p>}
      {rows !== null && rows.length === 0 && taught !== null && taught.length === 0 && <p>{t("myCourses.none")}</p>}
      {taught !== null && taught.length > 0 && (
        <>
          <h2>{t("myTeaching.title")}</h2>
          <ul style={{ listStyle: "none", padding: 0, margin: "0 0 16px", display: "grid", gap: 12 }}>
            {taught.map((c) => (
              <li key={c.course_id}>
                <SpCard>
                  <h3 style={{ fontSize: "1.15rem", marginBlock: "0 4px" }}>
                    {c.state === "upcoming" ? c.title : (
                      <Link to={`/my-courses/t/${c.course_id}`} aria-label={t("myTeaching.openNamed", { title: c.title })}>{c.title}</Link>
                    )}
                  </h3>
                  {c.description && <p style={{ marginBlock: "0 8px" }}><small>{c.description}</small></p>}
                  {c.state === "upcoming" && c.available_from && <p style={{ margin: 0 }}>{t("myCourses.notYet", { date: when(c.available_from, i18n.language) })}</p>}
                  {c.state !== "upcoming" && (
                    <p style={{ margin: 0 }}>
                      <small>{t("myTeaching.doneCount", { done: c.items_done, total: c.items_counted })}</small>
                      {c.state === "open" && c.available_until && <small> · {t("myCourses.until", { date: when(c.available_until, i18n.language) })}</small>}
                      {c.state === "read_only" && <small> · {t("myTeaching.readOnly")}</small>}
                    </p>
                  )}
                </SpCard>
              </li>
            ))}
          </ul>
          {(rows ?? []).length > 0 && <h2>{t("myTeaching.licensedTitle")}</h2>}
        </>
      )}
      <ul style={{ listStyle: "none", padding: 0, margin: 0, display: "grid", gap: 12 }}>
        {(rows ?? []).map((c) => {
          const meta = [c.subject, c.grade, c.chapter].filter(Boolean).join(" · ");
          const label = c.status === "not_started" ? "open" : c.status === "in_progress" ? "continue" : "again";
          return (
            <li key={c.course_id}>
              <SpCard>
                <h2 style={{ fontSize: "1.15rem", marginBlock: "0 4px" }}>{c.title}</h2>
                {meta && <p style={{ marginBlock: "0 8px" }}><small>{meta}</small></p>}
                {c.state === "open" && (
                  <>
                    <p style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", marginBlock: "0 8px" }}>
                      <ProgressBadge status={c.status} />
                      <small>
                        {t("myCourses.line", { done: c.aus_satisfied, total: c.aus_counted, minutes: Math.round(c.seconds_spent / 60) })}
                      </small>
                      {c.last_at && <small>{t("myCourses.last", { date: when(c.last_at, i18n.language) })}</small>}
                    </p>
                    {c.available_until && (
                      <p style={{ marginBlock: "0 8px" }}><small>{t("myCourses.until", { date: when(c.available_until, i18n.language) })}</small></p>
                    )}
                    <SpButton onClick={() => setOpened({ course: c })} aria-label={t(`myCourses.${label}Named`, { title: c.title })}>
                      {t(`myCourses.${label}`)}
                    </SpButton>
                    {c.aus.length > 1 && (
                      <ul style={{ marginBlock: "12px 0", paddingInlineStart: 20 }}>
                        {c.aus.map((a) => (
                          <li key={a.position} style={{ marginBlockEnd: 6 }}>
                            <span style={{ display: "inline-flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
                              {a.title} <ProgressBadge status={a.status} />
                              <SpButton variant="tertiary" onClick={() => setOpened({ course: c, au: a.position })}
                                aria-label={t("myCourses.openActivity", { title: a.title })}>
                                {t("myCourses.openShort")}
                              </SpButton>
                            </span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </>
                )}
                {c.state === "waiting" && <p style={{ margin: 0 }}>{t("myCourses.waiting", { number: c.waiting_position })}</p>}
                {c.state === "ended" && (
                  <p style={{ margin: 0 }}>
                    {c.status !== "not_started" && <><ProgressBadge status={c.status} />{" "}</>}
                    {t("myCourses.ended")}
                  </p>
                )}
                {c.state === "not_available" && (
                  <p style={{ margin: 0 }}>
                    {new Date(c.available_from) > new Date()
                      ? t("myCourses.notYet", { date: when(c.available_from, i18n.language) })
                      : t("myCourses.notAvailable")}
                  </p>
                )}
              </SpCard>
            </li>
          );
        })}
      </ul>
      <PreviewDialog
        student
        title={opened ? opened.course.title : null}
        load={(position) => api.myCourses.open(current!.id, opened!.course.course_id, position ?? opened?.au)}
        onClose={close}
      />
    </main>
  );
}
