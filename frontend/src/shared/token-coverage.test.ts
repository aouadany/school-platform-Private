import { describe, expect, it } from "vitest";

import theme from "./theme.css?raw";
import ds from "./design-system.css?raw";
import prim from "./primitives/primitives.css?raw";

// Phase 1 dev test (owner 2026-12-02): rules that used never-defined tokens fell back to fixed light colours
// (a white sticky Create bar in Slate, 1.4:1). Every var(--x) a stylesheet reads must be defined somewhere.
const css = [theme, ds, prim].join("\n");
// Deliberately undefined: the fallback IS the intended fixed value (amber figure badge on white text).
const ALLOWED = new Set(["--accent"]);

describe("design tokens", () => {
  it("every token a stylesheet reads is defined", () => {
    const defined = new Set([...css.matchAll(/(--[\w-]+)\s*:/g)].map((m) => m[1]));
    const used = new Set([...css.matchAll(/var\(\s*(--[\w-]+)/g)].map((m) => m[1]));
    const missing = [...used].filter((v) => !defined.has(v) && !ALLOWED.has(v)).sort();
    expect(missing).toEqual([]);
  });

  it("uses logical properties only (RTL-safe): no physical left/right layout properties", () => {
    const physical =
      /(^|[;{\s])(left|right|float|margin-left|margin-right|padding-left|padding-right|border-left|border-right|border-top-left-radius|border-top-right-radius|border-bottom-left-radius|border-bottom-right-radius)\s*:|text-align:\s*(left|right)/m;
    expect(css.match(physical)?.[0] ?? null).toBeNull();
  });
});
