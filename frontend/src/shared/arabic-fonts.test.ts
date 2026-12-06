import { afterEach, describe, expect, it } from "vitest";
import { ARABIC_FONTS_HREF, loadArabicFontsFor } from "./arabicFonts";
import { ARABIC_ENABLED } from "./features";
import themeCss from "./theme.css?raw";

afterEach(() => document.querySelectorAll("link[data-sp-arabic-fonts]").forEach((l) => l.remove()));

describe("Arabic fonts load only when Arabic is on (design V3)", () => {
  it("Arabic is switched on by the code constant in features.ts", () => {
    expect(ARABIC_ENABLED).toBe(true);
  });

  it("the main stylesheet declares no Arabic font face", () => {
    expect(themeCss).not.toMatch(/@font-face\s*\{[^}]*Baloo Bhaijaan/);
    expect(themeCss).not.toMatch(/@font-face\s*\{[^}]*IBM Plex Sans Arabic/);
  });

  it("with Arabic off, even an Arabic language links nothing", () => {
    expect(loadArabicFontsFor("ar", false)).toBe(false);
    expect(document.querySelector(`link[href="${ARABIC_FONTS_HREF}"]`)).toBeNull();
  });

  it("with Arabic on, Arabic links the font sheet once; English and French never do", () => {
    expect(loadArabicFontsFor("en", true)).toBe(false);
    expect(loadArabicFontsFor("fr", true)).toBe(false);
    expect(loadArabicFontsFor("ar", true)).toBe(true);
    expect(loadArabicFontsFor("ar-LB", true)).toBe(true);
    expect(document.querySelectorAll(`link[href="${ARABIC_FONTS_HREF}"]`)).toHaveLength(1);
  });
});
