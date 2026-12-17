import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { useSchool } from "../schools/SchoolContext";
import { NoSchool } from "../schools/SchoolScoped";
import { api, type LicenceNotice, type MyTest, type SchoolCourse } from "../shared/api";
import { SpButton, SpCard } from "../shared/primitives";
import { lastDay } from "./contentDates";
import { LicenceNotices } from "./LicenceNotices";
import { MyTestLine } from "./MyTest";
import { PreviewDialog } from "./PreviewDialog";
import { contentErrorKey } from "./importErrors";

const CELL = { textAlign: "start", verticalAlign: "top", padding: "6px 10px" } as const;

/** "Our content" (group 5b): the courses the selected school may use now, for its school admins and teachers (the owner
 *  sees it for the school chosen in the header). The server decides what is live; a course whose grant ended is simply
 *  not in the list. Preview (5c) opens the published version without recording anything.
 *  5d: a teacher sees only the courses they have a teacher licence for. School admins (and the owner) see the seat
 *  numbers; school admins also open each course's Licences page and see the notices left when seats were reduced.
 *  6a: "Test (tracked)" records a test launch of the person's own (marked test); each row shows that person's own test. */
export function OurContentPage() {
  const { t, i18n } = useTranslation();
  const { current, myRoles } = useSchool();
  const { user } = useAuth();
  const schoolId = current?.id ?? "";
  const owner = user?.role === "owner";
  const schoolAdmin = !owner && myRoles.includes("school_admin"); // the owner sees numbers only, never names
  const seatsShown = owner || schoolAdmin;
  const [rows, setRows] = useState<SchoolCourse[] | null>(null);
  const [notices, setNotices] = useState<LicenceNotice[]>([]);
  const [noticeError, setNoticeError] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [previewing, setPreviewing] = useState<SchoolCourse | null>(null);
  const [testing, setTesting] = useState<SchoolCourse | null>(null);
  const [tests, setTests] = useState<Record<string, MyTest>>({});
  const [testMessage, setTestMessage] = useState<string | null>(null);

  const loadTests = useCallback(() => {
    if (!schoolId) return;
    api.content.myTests(schoolId)
      .then((list) => setTests(Object.fromEntries(list.map((x) => [x.course_id, x]))))
      .catch(() => setTests({}));
  }, [schoolId]);

  useEffect(loadTests, [loadTests]);

  function restart(c: SchoolCourse) {
    setTestMessage(null);
    api.content.restartTestForSchool(schoolId, c.id)
      .then(() => {
        setTestMessage(t("testLaunch.restarted"));
        loadTests();
      })
      .catch((e) => setTestMessage(t(contentErrorKey(e))));
  }

  useEffect(() => {
    if (!schoolId) return;
    let live = true;
    api.content.ours(schoolId).then((r) => live && setRows(r)).catch((e) => live && setError(contentErrorKey(e)));
    if (schoolAdmin) api.licences.notices(schoolId).then((n) => live && setNotices(n)).catch(() => live && setNotices([]));
    return () => {
      live = false;
    };
  }, [schoolId, schoolAdmin]);

  function dismiss(n: LicenceNotice) {
    setNoticeError(false);
    api.licences.dismiss(schoolId, n.id).then(setNotices).catch(() => setNoticeError(true));
  }

  const of = (used: number, seats: number | null) =>
    seats === null ? t("content.grants.usedUnlimited", { used }) : t("content.grants.usedOf", { used, seats });

  const day = (d: Date | string) => new Date(d).toLocaleDateString(i18n.language);
  const tags = (c: SchoolCourse) => [c.subject, c.grade, c.chapter].filter(Boolean).join(" · ");
  if (!schoolId) return <NoSchool />;

  return (
    <main style={{ padding: 24, maxInlineSize: 1000, marginInline: "auto" }}>
      <h1>{t("ourContent.title")}</h1>
      <p>{t("ourContent.intro")}</p>
      <LicenceNotices notices={notices} onDismiss={dismiss} />
      {noticeError && <p role="alert">{t("auth.errors.generic")}</p>}
      {error && <p role="alert">{t(error)}</p>}
      {testMessage && <p role="status">{testMessage}</p>}
      {!error && rows === null && <p role="status">{t("common.loading")}</p>}
      {rows !== null && (
        <SpCard>
          {rows.length === 0 ? (
            <p>{t(owner || schoolAdmin || !myRoles.includes("teacher") ? "ourContent.none" : "ourContent.noneTeacher")}</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th scope="col" style={CELL}>{t("content.fTitle")}</th>
                  <th scope="col" style={CELL}>{t("ourContent.tags")}</th>
                  <th scope="col" style={CELL}>{t("content.fAus")}</th>
                  <th scope="col" style={CELL}>{t("ourContent.available")}</th>
                  {seatsShown && <th scope="col" style={CELL}>{t("content.grants.seats")}</th>}
                  <th scope="col" style={CELL}>{t("testLaunch.yours")}</th>
                  <th scope="col" style={CELL}>{t("content.course.actions")}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((c) => (
                  <tr key={c.id}>
                    <td style={CELL}>{c.title}</td>
                    <td style={CELL}>{tags(c) || t("ourContent.noTags")}</td>
                    <td style={CELL}>{c.au_count}</td>
                    <td style={CELL}>
                      {c.available_until ? t("ourContent.until", { date: day(lastDay(c.available_until)) }) : t("ourContent.noEnd")}
                    </td>
                    {seatsShown && (
                      <td style={CELL}>
                        <span style={{ display: "grid", gap: 2 }}>
                          <span>{t("content.grants.studentsLine", { numbers: of(c.students_used, c.student_seats) })}</span>
                          {c.students_waiting > 0 && <span>{t("content.grants.waiting", { count: c.students_waiting })}</span>}
                          <span>{t("content.grants.teachersLine", { numbers: of(c.teachers_used, c.teacher_seats) })}</span>
                        </span>
                      </td>
                    )}
                    <td style={CELL}><MyTestLine test={tests[c.id]} title={c.title} onRestart={() => restart(c)} /></td>
                    <td style={CELL}>
                      <SpButton variant="tertiary" onClick={() => setPreviewing(c)} aria-label={t("preview.openNamed", { title: c.title })}>
                        {t("preview.open")}
                      </SpButton>{" "}
                      <SpButton variant="tertiary" onClick={() => setTesting(c)} aria-label={t("testLaunch.openNamed", { title: c.title })}>
                        {t("testLaunch.open")}
                      </SpButton>
                      {schoolAdmin && (
                        <>
                          {" "}
                          <Link to={`/our-content/${c.id}/licences`} aria-label={t("licences.openNamed", { title: c.title })}>
                            {t("licences.open")}
                          </Link>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </SpCard>
      )}
      <PreviewDialog title={previewing?.title ?? null} onClose={() => setPreviewing(null)}
        load={(au) => api.content.previewForSchool(schoolId, previewing!.id, au)} />
      <PreviewDialog tracked title={testing?.title ?? null}
        onClose={() => {
          setTesting(null);
          loadTests();
        }}
        load={(au) => api.content.testForSchool(schoolId, testing!.id, au)} />
    </main>
  );
}
