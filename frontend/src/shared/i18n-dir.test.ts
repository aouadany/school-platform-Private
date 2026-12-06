import { afterEach, describe, expect, it } from "vitest";

import i18n, { dirFor } from "./i18n";

// The RTL `dir` switch: dirFor is pure; importing i18n wires a languageChanged listener that keeps
// <html dir> in sync (the mechanism that was entirely missing before).

describe("dirFor", () => {
  it("maps ar (and regional variants) to rtl, others to ltr", () => {
    expect(dirFor("ar")).toBe("rtl");
    expect(dirFor("ar-LB")).toBe("rtl");
    expect(dirFor("en")).toBe("ltr");
    expect(dirFor("fr")).toBe("ltr");
    expect(dirFor("")).toBe("ltr");
  });
});

describe("document dir follows the active language", () => {
  afterEach(async () => {
    await i18n.changeLanguage("en");
  });

  it("sets <html dir=rtl> when switching to Arabic and back to ltr for English", async () => {
    await i18n.changeLanguage("ar");
    expect(document.documentElement.dir).toBe("rtl");
    expect(document.documentElement.lang).toBe("ar");

    await i18n.changeLanguage("fr");
    expect(document.documentElement.dir).toBe("ltr");
    expect(document.documentElement.lang).toBe("fr");
  });
});
