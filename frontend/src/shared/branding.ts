/** Per-school brand colour -> the accent tokens, always readable (WCAG 2.2 AA). Group 3.
 *
 *  A school picks one colour. We never use it blindly: for each theme we derive the four accent tokens and move the
 *  colour toward black or white until the pairs below pass, so a pale yellow or a dark navy both end up usable.
 *    - button text on the primary colour: 4.5:1        - the colour as text/icon/focus ring on the page surface: 4.5:1
 *  The result can differ from the picked colour; `adjusted` says so, and the settings page shows the real result. */

export type Theme = "paper" | "slate";

// The page surfaces the tokens sit on (theme.css: --sp-surface).
const SURFACE: Record<Theme, string> = { paper: "#ffffff", slate: "#151f32" };
const WHITE = "#ffffff";
const DARK_INK = "#0b1120";

type RGB = [number, number, number];

export function parseHex(hex: string): RGB {
  const m = /^#([0-9a-f]{6})$/i.exec(hex.trim());
  if (!m) throw new Error("not a #rrggbb colour");
  const n = parseInt(m[1], 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

export function toHex([r, g, b]: RGB): string {
  return "#" + [r, g, b].map((v) => Math.round(Math.min(255, Math.max(0, v))).toString(16).padStart(2, "0")).join("");
}

function luminance(hex: string): number {
  const [r, g, b] = parseHex(hex).map((v) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

function mix(hex: string, toward: string, amount: number): string {
  const a = parseHex(hex), b = parseHex(toward);
  return toHex([0, 1, 2].map((i) => a[i] + (b[i] - a[i]) * amount) as RGB);
}

/** Move `hex` toward `toward` in small steps until it reaches `min` contrast against `against`. */
function until(hex: string, toward: string, against: string, min: number): string {
  let out = hex;
  for (let i = 0; i <= 20 && contrast(out, against) < min; i++) out = mix(hex, toward, i / 20);
  return out;
}

export interface Accent {
  primary: string;
  hover: string;
  fg: string;
  focus: string;
  /** True when the school's colour had to be moved to be readable in this theme. */
  adjusted: boolean;
}

export function deriveAccent(brand: string, theme: Theme): Accent {
  const surface = SURFACE[theme];
  const edge = theme === "paper" ? "#000000" : "#ffffff"; // move toward the colour that separates from the surface
  let primary = until(brand.toLowerCase(), edge, surface, 4.5);
  // The button text must also reach 4.5:1 (a mid-tone can fail both white and dark text): keep moving toward the edge.
  const best = (c: string) => Math.max(contrast(c, WHITE), contrast(c, DARK_INK));
  for (let i = 1; i <= 20 && best(primary) < 4.5; i++) primary = mix(primary, edge, 0.05);
  const fg = contrast(primary, WHITE) >= contrast(primary, DARK_INK) ? WHITE : DARK_INK;
  const hover = mix(primary, theme === "paper" ? "#000000" : "#ffffff", 0.18);
  const hoverFg = contrast(hover, fg) >= 4.5 ? hover : primary; // keep the hover readable too
  return { primary, hover: hoverFg, fg, focus: primary, adjusted: primary !== brand.toLowerCase() };
}

const VARS = ["--sp-primary", "--sp-primary-hover", "--sp-primary-fg", "--sp-focus", "--sp-btn-primary-bg", "--sp-btn-primary-fg"] as const;

/** Apply (or, with null, clear) a school's accent on the page for the current theme. */
export function applyAccent(brand: string | null, theme: Theme, root: HTMLElement = document.documentElement): void {
  if (!brand) {
    VARS.forEach((v) => root.style.removeProperty(v));
    return;
  }
  const a = deriveAccent(brand, theme);
  root.style.setProperty("--sp-primary", a.primary);
  root.style.setProperty("--sp-primary-hover", a.hover);
  root.style.setProperty("--sp-primary-fg", a.fg);
  root.style.setProperty("--sp-focus", a.focus);
  root.style.setProperty("--sp-btn-primary-bg", a.primary); // primary buttons (design-system.css) use these two
  root.style.setProperty("--sp-btn-primary-fg", a.fg);
}

/** The browser tab: the school's name and its icon (or the platform's own when none). */
export function applyTabIdentity(title: string, faviconUrl: string | null): void {
  document.title = title;
  let link = document.querySelector<HTMLLinkElement>('link[rel="icon"]');
  if (!link) {
    link = document.createElement("link");
    link.rel = "icon";
    document.head.appendChild(link);
  }
  if (link.dataset.platformHref === undefined) link.dataset.platformHref = link.getAttribute("href") ?? "";
  const back = link.dataset.platformHref;
  if (faviconUrl) link.href = faviconUrl;
  else if (back) link.href = back;
  else link.removeAttribute("href");
}
