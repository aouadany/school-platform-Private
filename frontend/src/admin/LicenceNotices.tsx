import { useTranslation } from "react-i18next";

import type { LicenceNotice } from "../shared/api";
import { SpButton } from "../shared/primitives";

/** Notices left for the school admin when the owner reduced seats and the newest licences ended (5d, owner answer A).
 *  Each one stays until the admin dismisses it. Shown on "Our content" and on the course's Licences page. */
export function LicenceNotices({ notices, onDismiss, busy }: {
  notices: LicenceNotice[];
  onDismiss: (n: LicenceNotice) => void;
  busy?: boolean;
}) {
  const { t, i18n } = useTranslation();
  if (notices.length === 0) return null;
  const day = (iso: string) => new Date(iso).toLocaleDateString(i18n.language);
  return (
    <section aria-label={t("licences.notices.title")} style={{ display: "grid", gap: 12, marginBlockEnd: 16 }}>
      {notices.map((n) => (
        <div key={n.id} role="note"
          style={{ background: "var(--sp-warning-bg)", border: "1px solid var(--sp-warning)", borderRadius: 8, padding: "12px 16px" }}>
          <p style={{ marginBlock: 0 }}>
            <strong>{t("licences.notices.heading", { course: n.course_title, date: day(n.created_at) })}</strong>
          </p>
          <p>
            {n.student_count > 0 && t("licences.notices.students", { count: n.student_count })}{" "}
            {n.teacher_count > 0 && t("licences.notices.teachers", { count: n.teacher_count })}
          </p>
          {n.names.length > 0 && (
            <ul style={{ marginBlock: 4 }}>
              {n.names.map((name, i) => <li key={i}>{name}</li>)}
            </ul>
          )}
          <SpButton variant="secondary" disabled={busy} onClick={() => onDismiss(n)}
            aria-label={t("licences.notices.dismissNamed", { course: n.course_title })}>
            {t("licences.notices.dismiss")}
          </SpButton>
        </div>
      ))}
    </section>
  );
}
