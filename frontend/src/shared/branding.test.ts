import { describe, expect, it } from "vitest";

import { contrast, deriveAccent, type Theme } from "./branding";

const THEMES: Theme[] = ["paper", "slate"];
const SURFACE: Record<Theme, string> = { paper: "#ffffff", slate: "#151f32" };
// Awkward colours on purpose: pale, saturated, dark, mid-grey, neon.
const COLOURS = ["#ffff00", "#fff3b0", "#ff0000", "#00ff00", "#0000ff", "#000000", "#ffffff", "#777777", "#0e3a5f", "#ff00ff", "#e6e6fa"];

describe("brand colour -> accent tokens", () => {
  it("is readable (WCAG AA) for every colour in both themes", () => {
    for (const theme of THEMES) {
      for (const c of COLOURS) {
        const a = deriveAccent(c, theme);
        expect(contrast(a.fg, a.primary), `${c} ${theme}: text on button`).toBeGreaterThanOrEqual(4.5);
        expect(contrast(a.primary, SURFACE[theme]), `${c} ${theme}: colour on page`).toBeGreaterThanOrEqual(4.5);
        expect(contrast(a.focus, SURFACE[theme]), `${c} ${theme}: focus ring`).toBeGreaterThanOrEqual(4.5);
        expect(contrast(a.fg, a.hover), `${c} ${theme}: hover`).toBeGreaterThanOrEqual(4.5);
      }
    }
  });

  it("keeps a colour that is already readable and says when it had to change one", () => {
    expect(deriveAccent("#0e3a5f", "paper")).toMatchObject({ primary: "#0e3a5f", adjusted: false });
    expect(deriveAccent("#ffff00", "paper").adjusted).toBe(true);
    expect(deriveAccent("#ffff00", "paper").primary).not.toBe("#ffff00");
  });

  it("accepts capitals and refuses anything that is not #rrggbb", () => {
    expect(deriveAccent("#0E3A5F", "paper").primary).toBe("#0e3a5f");
    expect(() => deriveAccent("red", "paper")).toThrow();
  });
});
