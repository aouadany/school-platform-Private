import { ARABIC_ENABLED } from "./features";

/** Which interface language to start in, and how a choice is remembered.
 *
 *  Signed in: the language saved on the account wins (applied by App's HeaderLanguage, on sign-in and on reload).
 *  Before sign-in: the last choice made on THIS device; else the browser's language when it is English or French
 *  (never Arabic from the browser: Arabic is offered only where a school switched it on); else English. */
export const LANG_KEY = "sp-lang";
export type Lang = "en" | "fr" | "ar";

export function isLang(x: unknown): x is Lang {
  return x === "en" || x === "fr" || x === "ar";
}

function storedLanguage(): Lang | null {
  try {
    const v = window.localStorage.getItem(LANG_KEY);
    return isLang(v) && (v !== "ar" || ARABIC_ENABLED) ? v : null;
  } catch {
    return null;
  }
}

function browserLanguage(): Lang | null {
  const list = typeof navigator === "undefined" ? [] : (navigator.languages?.length ? navigator.languages : [navigator.language]);
  for (const tag of list) {
    const primary = (tag || "").toLowerCase().split("-")[0];
    if (primary === "en" || primary === "fr") return primary;
  }
  return null;
}

/** The language to show when nobody is signed in (and before the account's own language is known). */
export function deviceLanguage(): Lang {
  return storedLanguage() ?? browserLanguage() ?? "en";
}

/** Remember a choice on this device (the account keeps its own copy, saved by the header switcher). */
export function rememberLanguage(code: string): void {
  if (!isLang(code)) return;
  try {
    window.localStorage.setItem(LANG_KEY, code);
  } catch {
    /* storage blocked: the choice holds for this page only */
  }
}
