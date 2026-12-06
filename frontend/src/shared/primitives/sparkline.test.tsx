import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Sparkline } from "./Sparkline";

describe("Sparkline", () => {
  it("renders a polyline with one point per value and a labelled svg", () => {
    const { container } = render(<Sparkline points={[25, 50, 75]} ariaLabel="trend" />);
    const svg = container.querySelector("svg.sp-sparkline") as SVGElement;
    expect(svg.getAttribute("aria-label")).toBe("trend");
    const poly = svg.querySelector("polyline") as SVGElement;
    expect(poly.getAttribute("points")!.trim().split(/\s+/).length).toBe(3);
    // higher value → visually higher (smaller y): the 75 point sits above the 25 point.
    const ys = poly.getAttribute("points")!.trim().split(/\s+/).map((p) => Number(p.split(",")[1]));
    expect(ys[2]).toBeLessThan(ys[0]);
  });

  it("renders nothing for an empty series", () => {
    const { container } = render(<Sparkline points={[]} />);
    expect(container.querySelector("svg")).toBeNull();
  });
});
