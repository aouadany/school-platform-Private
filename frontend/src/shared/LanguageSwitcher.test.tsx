import { fireEvent, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import i18n from "./i18n"; // real i18next instance (EN default)
import { ARABIC_ENABLED, LanguageSwitcher } from "./LanguageSwitcher";

afterEach(async () => {
  vi.restoreAllMocks();
  await i18n.changeLanguage("en"); // reset for other tests
});

describe("LanguageSwitcher", () => {
  it("offers exactly English and Français while Arabic is switched off, even where a flow allows it", () => {
    const view = render(<LanguageSwitcher arabic arabicEnabled={false} />);
    expect(view.getAllByRole("button").map((b) => b.textContent)).toEqual(["English", "Français"]);
  });

  it("offers all three by default, because Arabic is switched on in features.ts", () => {
    expect(ARABIC_ENABLED).toBe(true);
    const view = render(<LanguageSwitcher arabic />);
    expect(view.getAllByRole("button").map((b) => b.textContent)).toEqual(["English", "Français", "العربية (preview)"]);
  });

  it("offers all three when the switch is on", () => {
    const view = render(<LanguageSwitcher arabic arabicEnabled />);
    expect(view.getAllByRole("button").map((b) => b.textContent)).toEqual(["English", "Français", "العربية (preview)"]);
  });

  it("shows each language's full name in its own script", () => {
    const { getByText } = render(<LanguageSwitcher arabic arabicEnabled />);
    expect(getByText("English")).toBeTruthy();
    expect(getByText("Français")).toBeTruthy();
    expect(getByText("العربية")).toBeTruthy();
  });

  it("omits Arabic unless arabic is set (EN/FR-only flows)", () => {
    const { queryByText } = render(<LanguageSwitcher />);
    expect(queryByText("English")).toBeTruthy();
    expect(queryByText("Français")).toBeTruthy();
    expect(queryByText("العربية")).toBeNull();
  });

  it("switches language on click (label change only — same changeLanguage logic)", () => {
    const spy = vi.spyOn(i18n, "changeLanguage");
    const { getByText } = render(<LanguageSwitcher arabic arabicEnabled />);
    fireEvent.click(getByText("Français"));
    expect(spy).toHaveBeenCalledWith("fr");
    fireEvent.click(getByText("العربية"));
    expect(spy).toHaveBeenCalledWith("ar");
  });

  it("marks the Arabic label as an RTL island so it can't reorder against the LTR options", () => {
    const { getByText } = render(<LanguageSwitcher arabic arabicEnabled />);
    expect(getByText("العربية").getAttribute("dir")).toBe("rtl");
    expect(getByText("English").getAttribute("dir")).toBe("ltr");
  });

  it("reflects the active language and is keyboard/AT friendly (aria-pressed)", () => {
    const { getByText } = render(<LanguageSwitcher arabic arabicEnabled />);
    const en = getByText("English");
    expect(en.className).toContain("active");
    expect(en.getAttribute("aria-pressed")).toBe("true");
    expect(getByText("Français").getAttribute("aria-pressed")).toBe("false");
  });
});

describe("LanguageSwitcher preview label", () => {
  it("marks Arabic as a preview, in the interface language", async () => {
    const view = render(<LanguageSwitcher arabic />);
    expect(view.getByText("(preview)")).toBeTruthy();
    await i18n.changeLanguage("fr");
    expect(view.getByText("(aperçu)")).toBeTruthy();
  });
});
