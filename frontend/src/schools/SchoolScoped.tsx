import { Fragment, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { useSchool } from "./SchoolContext";

/** Wraps every school-scoped page. The page is keyed by the selected school (or "all" for the owner's All people), so
 *  when the header switcher changes it is built again from nothing: no list, form, search or open dialog of the
 *  previous school survives, and the page loads its own data for the new school. */
export function SchoolScoped({ children }: { children: ReactNode }) {
  const { current, allPeople } = useSchool();
  return <Fragment key={allPeople ? "all" : (current?.id ?? "none")}>{children}</Fragment>;
}

/** Shown by a page that needs one school when none is selected (the owner's "All people"). */
export function NoSchool() {
  const { t } = useTranslation();
  return (
    <main style={{ maxInlineSize: 960, marginInline: "auto", padding: 24 }}>
      <p role="status">{t("schools.chooseOne")}</p>
    </main>
  );
}
