import { useTranslation } from "react-i18next";

import { ARABIC_ENABLED } from "./features";
import { rememberLanguage } from "./language";

/** The one language switcher used across the app (header, auth screens, student runtime). Each
 *  language is shown by its own proper name in its own script — English / Français / العربية — a
 *  label-only presentation; clicking still just calls i18n.changeLanguage(code), unchanged.
 *
 *  "العربية" is Arabic (RTL): each button carries its own `lang`/`dir`, so the Arabic label is a
 *  self-contained RTL island inside the otherwise-LTR pill row and can't reorder against or squeeze
 *  its LTR neighbors. `arabic` gates whether Arabic is offered at all (some flows are EN/FR-only). */
const LANGS = [
  { code: "en", label: "English", dir: "ltr" as const },
  { code: "fr", label: "Français", dir: "ltr" as const },
  { code: "ar", label: "العربية", dir: "rtl" as const },
];

/** THE switch now lives in features.ts (with the other owner switches); re-exported here for existing imports. */
export { ARABIC_ENABLED } from "./features";

export function LanguageSwitcher({
  arabic = false,
  arabicEnabled = ARABIC_ENABLED,
  onChoose,
}: {
  /** Called after a language is chosen (the header uses it to save the choice on the account). */
  onChoose?: (code: string) => void;
  arabic?: boolean;
  /** For tests; the app uses ARABIC_ENABLED. */
  arabicEnabled?: boolean;
}) {
  const { i18n, t } = useTranslation();
  const langs = arabic && arabicEnabled ? LANGS : LANGS.filter((l) => l.code !== "ar");
  return (
    <div className="lang-switch">
      {langs.map((l) => (
        <button
          key={l.code}
          type="button"
          lang={l.code}
          dir={l.dir}
          className={i18n.language === l.code ? "active" : ""}
          aria-pressed={i18n.language === l.code}
          onClick={() => {
            void i18n.changeLanguage(l.code);
            rememberLanguage(l.code); // this device's last choice (used before sign-in)
            onChoose?.(l.code);
          }}
        >
          {l.label}
          {l.code === "ar" ? <small className="lang-preview"> ({t("language.preview")})</small> : null}
        </button>
      ))}
    </div>
  );
}
