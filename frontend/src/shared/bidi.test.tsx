import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Ltr } from "./bidi";

// The bidi test matrix from the audit: LTR islands (page refs, figure labels, objective
// codes, option letters, chunk labels) must stay isolated LTR runs inside (possibly) RTL Arabic
// text, so they don't reorder or mirror. We assert the isolation markers are present.

function isIsolated(el: Element | null): boolean {
  if (!el) return false;
  const style = el.getAttribute("style") || "";
  return el.getAttribute("dir") === "ltr" && /isolate/.test(style);
}

describe("Ltr", () => {
  it("wraps content in an LTR-isolated <bdi>", () => {
    const { container } = render(<Ltr>Figure 2.1</Ltr>);
    const bdi = container.querySelector("bdi");
    expect(bdi).not.toBeNull();
    expect(isIsolated(bdi)).toBe(true);
    expect(bdi?.textContent).toBe("Figure 2.1");
  });

  it("isolates an Arabic objective code with an LTR numeric suffix", () => {
    // في-1.1 : RTL prefix + LTR "-1.1" — the classic intra-token boundary.
    const { container } = render(<Ltr>{"في-1.1"}</Ltr>);
    expect(isIsolated(container.querySelector("bdi"))).toBe(true);
  });
});
