import { useTranslation } from "react-i18next";

import { MoonIcon, SunIcon } from "./icons";
import { useTheme } from "./theme";

/** Light/Dark toggle in the header (design V3): one button that switches Paper <-> Slate. On Paper it offers
 *  "Dark" (moon), on Slate "Light" (sun); its accessible name says what a press does. Below 600px it is a 44x44
 *  icon-only button. The choice is remembered in this browser (theme.ts, fail-safe). */
export function ThemeSwitcher() {
  const { t } = useTranslation();
  const [theme, choose] = useTheme();
  const dark = theme === "slate";
  return (
    <button
      type="button"
      className="sp-theme-toggle"
      data-testid="theme-toggle"
      data-theme-current={theme}
      aria-label={dark ? t("theme.toLight") : t("theme.toDark")}
      title={dark ? t("theme.toLight") : t("theme.toDark")}
      onClick={() => choose(dark ? "paper" : "slate")}
    >
      {dark ? <SunIcon /> : <MoonIcon />}
      <span className="sp-theme-toggle__text" aria-hidden="true">
        {dark ? t("theme.light") : t("theme.dark")}
      </span>
    </button>
  );
}
