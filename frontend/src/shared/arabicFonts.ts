import { ARABIC_ENABLED } from "./features";

/** The Arabic font faces live in their own stylesheet (/fonts/arabic.css) and are linked only while the interface
 *  is Arabic AND Arabic is switched on (ARABIC_ENABLED). With Arabic off (today), no Arabic font file is ever
 *  requested. Idempotent: one <link>, added once. */
export const ARABIC_FONTS_HREF = "/fonts/arabic.css";

export function loadArabicFontsFor(language: string, enabled: boolean = ARABIC_ENABLED): boolean {
  if (!enabled || (language || "").split("-")[0] !== "ar" || typeof document === "undefined") return false;
  if (document.querySelector(`link[data-sp-arabic-fonts]`)) return true;
  const link = document.createElement("link");
  link.rel = "stylesheet";
  link.href = ARABIC_FONTS_HREF;
  link.setAttribute("data-sp-arabic-fonts", "");
  document.head.appendChild(link);
  return true;
}
