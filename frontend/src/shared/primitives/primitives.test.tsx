import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Ltr } from "../bidi";
import { SpButton, SpCard, SpChip, SpEyebrow, SpProgressBar } from "./index";

// The primitives are built on --sp-* tokens + CSS logical properties. These assert the structural
// contract (correct classes / variants, the LTR island for codes, the accessible progress role);
// the actual look/mirroring is eyeballed on the /styleguide page (LTR/RTL × Latin/Arabic).

describe("Ls primitives", () => {
  it("SpButton applies the variant class and defaults to type=button", () => {
    const { getByRole } = render(<SpButton variant="secondary">Go</SpButton>);
    const btn = getByRole("button");
    expect(btn.className).toContain("sp-btn");
    expect(btn.className).toContain("sp-btn--secondary");
    expect(btn.getAttribute("type")).toBe("button");
  });

  it("SpCard adds the hero class only when hero is set", () => {
    const { container: plain } = render(<SpCard>x</SpCard>);
    expect(plain.querySelector(".sp-card")).not.toBeNull();
    expect(plain.querySelector(".sp-card--hero")).toBeNull();
    const { container: hero } = render(<SpCard hero>x</SpCard>);
    expect(hero.querySelector(".sp-card--hero")).not.toBeNull();
  });

  it("SpChip maps tone to the tinted-pill class", () => {
    const { container } = render(<SpChip tone="danger">Needs review</SpChip>);
    expect(container.querySelector(".sp-chip--danger")).not.toBeNull();
  });

  it("SpChip keeps an objective code as an LTR island", () => {
    const { container } = render(
      <SpChip tone="info">
        <Ltr>GE-1.1</Ltr>
      </SpChip>,
    );
    const island = container.querySelector("bdi");
    expect(island?.getAttribute("dir")).toBe("ltr");
    expect(island?.textContent).toBe("GE-1.1");
  });

  it("SpEyebrow renders the pulsing dot only when requested", () => {
    const { container: withDot } = render(<SpEyebrow dot>Report</SpEyebrow>);
    expect(withDot.querySelector(".sp-eyebrow__dot")).not.toBeNull();
    const { container: without } = render(<SpEyebrow>Report</SpEyebrow>);
    expect(without.querySelector(".sp-eyebrow__dot")).toBeNull();
  });

  it("SpProgressBar clamps value and exposes an accessible progress role", () => {
    const { getByRole } = render(<SpProgressBar value={1.5} label="Mastery" />);
    const bar = getByRole("progressbar");
    expect(bar.getAttribute("aria-valuenow")).toBe("100"); // clamped 0..1 → 0..100
    const fill = bar.querySelector(".sp-progress__fill") as HTMLElement;
    expect(fill.style.inlineSize).toBe("100%");
  });
});
