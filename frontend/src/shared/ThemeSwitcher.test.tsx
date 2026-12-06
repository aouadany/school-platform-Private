import { fireEvent, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import "./i18n";
import { ThemeSwitcher } from "./ThemeSwitcher";
import { storedTheme, THEME_STORAGE_KEY, THEMES } from "./theme";

afterEach(() => {
  document.documentElement.removeAttribute("data-theme");
  window.localStorage.removeItem(THEME_STORAGE_KEY);
});

describe("ThemeSwitcher (Light/Dark toggle)", () => {
  it("has exactly two themes, Paper and Slate", () => {
    expect([...THEMES]).toEqual(["paper", "slate"]);
  });

  it("on Paper (the default) offers Dark, as one named button", () => {
    const v = render(<ThemeSwitcher />);
    const b = v.getByRole("button", { name: "Switch to the dark theme (Slate)" });
    expect(b.textContent).toBe("Dark");
    expect(b.querySelector("svg")).not.toBeNull();
  });

  it("switches to Slate and back, keeps it in this browser, and keeps every toggle in step", () => {
    const a = render(<ThemeSwitcher />);
    const b = render(<ThemeSwitcher />);
    fireEvent.click(a.getAllByRole("button", { name: "Switch to the dark theme (Slate)" })[0]);
    expect(document.documentElement.getAttribute("data-theme")).toBe("slate");
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("slate");
    const other = b.container.querySelector<HTMLButtonElement>('[data-testid="theme-toggle"]')!;
    expect(other.getAttribute("data-theme-current")).toBe("slate");
    expect(other.textContent).toBe("Light");
    expect(other.getAttribute("aria-label")).toBe("Switch to the light theme (Paper)");
    fireEvent.click(other);
    expect(document.documentElement.getAttribute("data-theme")).toBe("paper");
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("paper");
  });

  it("a saved 'crisp' (retired) falls back to Paper", () => {
    window.localStorage.setItem(THEME_STORAGE_KEY, "crisp");
    expect(storedTheme()).toBe("paper");
  });

  it("still switches when storage throws (private mode)", () => {
    const orig = Storage.prototype.setItem;
    Storage.prototype.setItem = () => { throw new Error("blocked"); };
    try {
      const v = render(<ThemeSwitcher />);
      fireEvent.click(v.getByTestId("theme-toggle"));
      expect(document.documentElement.getAttribute("data-theme")).toBe("slate");
    } finally {
      Storage.prototype.setItem = orig;
    }
  });
});
