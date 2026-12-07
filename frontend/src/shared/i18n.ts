import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import { loadArabicFontsFor } from "./arabicFonts";
import { deviceLanguage } from "./language";
import { ar } from "./locales/ar";
import { en } from "./locales/en";
import { fr } from "./locales/fr";

// Strings live in locales/en.ts, fr.ts and ar.ts. Components read strings via t(). CSS uses logical properties, so switching to an RTL language only requires
// flipping the document `dir` (applyDocumentDir), not a layout rebuild.
const RTL_LANGUAGES = new Set(["ar"]);

export function dirFor(language: string): "rtl" | "ltr" {
  return RTL_LANGUAGES.has((language || "").split("-")[0]) ? "rtl" : "ltr";
}

// The missing mechanism: keep <html dir/lang> in sync with the active language so RTL languages
// actually render right-to-left. Called on init and on every language change.
function applyDocumentDir(language: string): void {
  if (typeof document !== "undefined") {
    document.documentElement.dir = dirFor(language);
    document.documentElement.lang = language;
  }
  // Arabic fonts only when the interface is Arabic and Arabic is switched on (features.ARABIC_ENABLED).
  loadArabicFontsFor(language);
}

i18n.use(initReactI18next).init({
  // `ar` is registered so the language + RTL are switchable now; missing keys fall back to English
  // until the reviewed Arabic bundle (locales/ar.ts) is filled in.
  resources: { en: { translation: en }, fr: { translation: fr }, ar: { translation: ar } },
  lng: deviceLanguage(), // this device's last choice, else the browser (English/French), else English
  fallbackLng: "en",
  supportedLngs: ["en", "fr", "ar"],
  interpolation: { escapeValue: false },
});

// Flip <html dir> whenever the language changes, and once for the initial language.
i18n.on("languageChanged", applyDocumentDir);
applyDocumentDir(i18n.language || "en");

export default i18n;
