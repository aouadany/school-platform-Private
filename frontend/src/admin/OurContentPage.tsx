import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { useSchool } from "../schools/SchoolContext";
import { NoSchool } from "../schools/SchoolScoped";
import { api, type SchoolCourse } from "../shared/api";
import { SpButton, SpCard } from "../shared/primitives";
import { lastDay } from "./contentDates";
import { PreviewDialog } from "./PreviewDialog";
import { contentErrorKey } from "./importErrors";

const CELL = { textAlign: "start", verticalAlign: "top", padding: "6px 10px" } as const;

/** "Our content" (group 5b): the courses the selected school may use now, for its school admins and teachers (the owner
 *  sees it for the school chosen in the header). The server decides what is live; a course whose grant ended is simply
 *  not in the list. Preview (5c) opens the published version without recording anything. */
export function OurContentPage() {
  const { t, i18n } = useTranslation();
  const { current } = useSchool();
  const schoolId = current?.id ?? "";
  const [rows, setRows] = useState<SchoolCourse[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [previewing, setPreviewing] = useState<SchoolCourse | null>(null);

  useEffect(() => {
    if (!schoolId) return;
    let live = true;
    api.content.ours(schoolId).then((r) => live && setRows(r)).catch((e) => live && setError(contentErrorKey(e)));
    return () => {
      live = false;
    };
  }, [schoolId]);

  const day = (d: Date | string) => new Date(d).toLocaleDateString(i18n.language);
  const tags = (c: SchoolCourse) => [c.subject, c.grade, c.chapter].filter(Boolean).join(" · ");
  if (!schoolId) return <NoSchool />;

  return (
    <main style={{ padding: 24, maxInlineSize: 1000, marginInline: "auto" }}>
      <h1>{t("ourContent.title")}</h1>
      <p>{t("ourContent.intro")}</p>
      {error && <p role="alert">{t(error)}</p>}
      {!error && rows === null && <p role="status">{t("common.loading")}</p>}
      {rows !== null && (
        <SpCard>
          {rows.length === 0 ? (
            <p>{t("ourContent.none")}</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th scope="col" style={CELL}>{t("content.fTitle")}</th>
                  <th scope="col" style={CELL}>{t("ourContent.tags")}</th>
                  <th scope="col" style={CELL}>{t("content.fAus")}</th>
                  <th scope="col" style={CELL}>{t("ourContent.available")}</th>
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
                    <td style={CELL}>
                      <SpButton variant="tertiary" onClick={() => setPreviewing(c)} aria-label={t("preview.openNamed", { title: c.title })}>
                        {t("preview.open")}
                      </SpButton>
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
    </main>
  );
}
