import { useTranslation } from "react-i18next";

import { useAuth } from "../auth/AuthContext";
import { SpSelect } from "../shared/primitives";
import { ALL, useSchool } from "./SchoolContext";

/** The header's school switcher: shown only when the person has more than one school (the owner always, with an
 *  "All people" choice). Everything school-scoped follows the selected school. */
export function SchoolSwitcher() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const { schools, current, allPeople, select, showSwitcher } = useSchool();
  if (!showSwitcher) return null;
  return (
    <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
      <label htmlFor="school-switch">{t("schools.switcher")}</label>
      <SpSelect id="school-switch" value={allPeople ? ALL : (current?.id ?? "")} onChange={(e) => select(e.target.value)}>
        {user?.role === "owner" && <option value={ALL}>{t("schools.all")}</option>}
        {schools.map((s) => (
          <option key={s.id} value={s.id}>{s.name}</option>
        ))}
      </SpSelect>
    </div>
  );
}
