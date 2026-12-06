import { fireEvent, render } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import primitivesCss from "./primitives.css?raw";
import { SpBadge, SpCode, SpSegmented, SpToggle } from "./index";

describe("SpToggle (design V3 on/off setting)", () => {
  it("is a real switch with its state written beside it", () => {
    const onChange = vi.fn();
    const v = render(<SpToggle checked={false} onChange={onChange} label="Student report note" onText="On" offText="Off" />);
    const sw = v.getByRole("switch", { name: "Student report note" });
    expect(sw.getAttribute("aria-checked")).toBe("false");
    expect(v.getByText("Off")).toBeTruthy();
    fireEvent.click(sw);
    expect(onChange).toHaveBeenCalledWith(true);
  });

  it("shows On when checked and does nothing when disabled", () => {
    const onChange = vi.fn();
    const v = render(<SpToggle checked onChange={onChange} label="X" onText="On" offText="Off" disabled />);
    expect(v.getByRole("switch").getAttribute("aria-checked")).toBe("true");
    expect(v.getByText("On")).toBeTruthy();
    fireEvent.click(v.getByRole("switch"));
    expect(onChange).not.toHaveBeenCalled();
  });
});

function Seg({ initial = "all" }: { initial?: string }) {
  const [v, setV] = useState(initial);
  return (
    <SpSegmented ariaLabel="Which misconceptions" value={v} onChange={setV} options={[
      { value: "all", label: "All" },
      { value: "prior", label: "Prior" },
      { value: "unit", label: "Unit", disabled: true, title: "After teaching only" },
    ]} />
  );
}

describe("SpSegmented (design V3 one-of-N choice)", () => {
  it("is a radio group with one Tab stop and a tick on the chosen option (not colour alone)", () => {
    const v = render(<Seg />);
    expect(v.getByRole("radiogroup", { name: "Which misconceptions" })).toBeTruthy();
    const [all, prior, unit] = v.getAllByRole("radio");
    expect(all.getAttribute("aria-checked")).toBe("true");
    expect(all.tabIndex).toBe(0);
    expect(prior.tabIndex).toBe(-1);
    expect(all.querySelector("svg")).not.toBeNull();
    expect(prior.querySelector("svg")).toBeNull();
    expect((unit as HTMLButtonElement).disabled).toBe(true);
    expect(unit.getAttribute("title")).toBe("After teaching only");
  });

  it("arrow keys move and select, skipping a disabled option; Home/End jump", () => {
    const v = render(<Seg />);
    const radios = () => v.getAllByRole("radio");
    fireEvent.keyDown(radios()[0], { key: "ArrowRight" });
    expect(radios()[1].getAttribute("aria-checked")).toBe("true");
    expect(document.activeElement).toBe(radios()[1]);
    fireEvent.keyDown(radios()[1], { key: "ArrowRight" }); // Unit is disabled: wraps to All
    expect(radios()[0].getAttribute("aria-checked")).toBe("true");
    fireEvent.keyDown(radios()[0], { key: "End" });
    expect(radios()[1].getAttribute("aria-checked")).toBe("true");
    fireEvent.keyDown(radios()[1], { key: "Home" });
    expect(radios()[0].getAttribute("aria-checked")).toBe("true");
  });

  it("works with numbers (the 3 / 2 per misconception choice)", () => {
    const onChange = vi.fn();
    const v = render(<SpSegmented ariaLabel="Per misconception" value={3} onChange={onChange}
      options={[{ value: 3, label: "3" }, { value: 2, label: "2" }]} />);
    fireEvent.click(v.getByRole("radio", { name: "2" }));
    expect(onChange).toHaveBeenCalledWith(2);
  });
});

describe("SpBadge / SpCode", () => {
  it("a badge is read-only: a span, not focusable, no button role", () => {
    const v = render(<SpBadge tone="prior">Prior</SpBadge>);
    const b = v.getByText("Prior");
    expect(b.tagName).toBe("SPAN");
    expect(b.getAttribute("tabindex")).toBeNull();
    expect(v.queryByRole("button")).toBeNull();
  });

  it("only the badge and the switch track use the 999px radius; buttons use 10px", () => {
    expect(primitivesCss).toMatch(/\.sp-badge \{[^}]*border-radius: var\(--sp-radius-badge\)/);
    expect(primitivesCss).toMatch(/\.sp-btn \{[^}]*border-radius: var\(--sp-radius-control\)/);
  });

  it("a code is an LTR <bdi> island", () => {
    const v = render(<SpCode>PH-M-DENS-010</SpCode>);
    const c = v.getByText("PH-M-DENS-010");
    expect(c.tagName).toBe("BDI");
    expect(c.getAttribute("dir")).toBe("ltr");
  });
});
