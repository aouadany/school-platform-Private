import { useTranslation } from "react-i18next";

import type { TeachingCourse, TeachingItem, TeachingSection } from "../shared/api";
import { SpButton } from "../shared/primitives";
import type { Opening } from "./OpenItem";

/** Is it open to students NOW: published, and inside its dates. */
export function openNow(x: { state: string; available_from: string | null; available_until: string | null }, now = Date.now()): boolean {
  if (x.state !== "published") return false;
  if (x.available_from && Date.parse(x.available_from) > now) return false;
  if (x.available_until && Date.parse(x.available_until) <= now) return false;
  return true;
}

/** What a student would see today (group 7a preview): only published sections and items inside their dates; a draft
 *  course shows nothing. Giving the course to a class comes in 7b, rules and locks in 7c. */
export function StudentView({ course, onOpen }: { course: TeachingCourse; onOpen: (o: Opening) => void }) {
  const { t } = useTranslation();
  const sections: [TeachingSection, TeachingItem[]][] = course.state === "published"
    ? course.sections.filter((s) => openNow(s)).map((s) => [s, s.items.filter((i) => openNow(i))])
    : [];
  return (
    <div>
      <p className="student-view-note">{t("teaching.student.note")}</p>
      {course.state !== "published" && <p>{t("teaching.student.notPublished")}</p>}
      {course.state === "published" && sections.length === 0 && <p>{t("teaching.student.empty")}</p>}
      {sections.map(([s, items]) => (
        <section key={s.id} className="builder-section" aria-labelledby={`sv-${s.id}`}>
          <h2 id={`sv-${s.id}`} style={{ margin: 0, fontSize: "1.2em" }}>{s.title}</h2>
          {items.length === 0 ? <p><small>{t("teaching.section.empty")}</small></p> : (
            <ul className="builder-items">
              {items.map((it) => (
                <li key={it.id} className="builder-item">
                  <span className="builder-meta">
                    <span className="state-tag">{t(`teaching.kind.${it.kind}`)}</span>
                    <strong>{it.title}</strong>
                  </span>
                  <SpButton variant="secondary" onClick={() => onOpen({ item: it })}
                    disabled={it.kind === "lesson" && !it.lesson?.available}
                    aria-label={t("teaching.item.openNamed", { title: it.title })}>{t("teaching.item.open")}</SpButton>
                </li>
              ))}
            </ul>
          )}
        </section>
      ))}
    </div>
  );
}
