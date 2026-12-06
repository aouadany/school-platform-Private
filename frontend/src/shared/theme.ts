import { useCallback, useEffect, useState } from "react";

/** The two colour themes (design V3, 2026-12-02): Paper (light, the default) and Slate (dark). Crisp was dropped; a
 *  saved "crisp" (or anything else) falls back to Paper. The choice is kept in this browser only (owner 2026-11-12:
 *  localStorage, nothing on the account); every storage call is fail-safe. /theme-init.js applies it before first
 *  paint. */
export const THEMES = ["paper", "slate"] as const;
export type Theme = (typeof THEMES)[number];
export const DEFAULT_THEME: Theme = "paper";
export const THEME_STORAGE_KEY = "sp-theme";

export function isTheme(v: unknown): v is Theme {
  return typeof v === "string" && (THEMES as readonly string[]).includes(v);
}

export function storedTheme(): Theme {
  try {
    const v = window.localStorage.getItem(THEME_STORAGE_KEY);
    return isTheme(v) ? v : DEFAULT_THEME;
  } catch {
    return DEFAULT_THEME;
  }
}

export function currentTheme(): Theme {
  const v = document.documentElement.getAttribute("data-theme");
  return isTheme(v) ? v : DEFAULT_THEME;
}

const listeners = new Set<(t: Theme) => void>();

export function setTheme(theme: Theme): void {
  document.documentElement.setAttribute("data-theme", theme);
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, theme);
  } catch {
    /* storage blocked: the theme still applies for this page */
  }
  listeners.forEach((l) => l(theme));
}

/** The active theme, kept in step across every switcher on the page. */
export function useTheme(): [Theme, (t: Theme) => void] {
  const [theme, setState] = useState<Theme>(currentTheme);
  useEffect(() => {
    listeners.add(setState);
    return () => {
      listeners.delete(setState);
    };
  }, []);
  const choose = useCallback((t: Theme) => setTheme(t), []);
  return [theme, choose];
}
