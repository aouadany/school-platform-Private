import { describe, expect, it } from "vitest";
import rawDesignCss from "./design-system.css?raw";

const designCss = rawDesignCss.replace(/\r\n/g, "\n"); // the file may be checked out with Windows line ends

// Design rule: fully round (pill) shapes are for read-only badges and the toggle track only. Clickable controls take
// the 10px control radius. The design layer is loaded last, so its rule is the one that applies.
function rule(css: string, selector: string): string {
  const start = css.indexOf(`${selector} {`);
  expect(start, `rule "${selector}" exists`).toBeGreaterThan(-1);
  return css.slice(start, css.indexOf("}", start));
}

describe("No fully round clickable control", () => {
  it("buttons use the control radius, not the pill", () => {
    expect(rule(designCss, ".sp-btn")).toMatch(/border-radius: var\(--sp-radius-control\)/);
  });

  it("segmented options and language buttons use the control radius (less the container padding)", () => {
    expect(rule(designCss, ".seg-btn,\n.segmented button")).toMatch(/border-radius: calc\(var\(--sp-radius-control\) - 2px\)/);
    expect(rule(designCss, ".lang-switch button")).toMatch(/border-radius: calc\(var\(--sp-radius-control\) - 2px\)/);
  });
});
