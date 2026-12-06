import { fireEvent, render } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import "./i18n";
import { Modal } from "./Modal";

function Page() {
  const [open, setOpen] = useState(false);
  return (
    <div>
      <button type="button" onClick={() => setOpen(true)}>Open</button>
      <button type="button">Behind</button>
      <Modal open={open} onClose={() => setOpen(false)} title="Edit" footer={<button type="button">Save</button>}>
        <input aria-label="Name" />
      </Modal>
    </div>
  );
}

describe("Modal (design V3 accessibility)", () => {
  it("is a named dialog; focus moves in, Tab stays inside, Escape closes, focus returns to the opener", () => {
    const v = render(<Page />);
    const opener = v.getByRole("button", { name: "Open" });
    opener.focus();
    fireEvent.click(opener);
    const dialog = v.getByRole("dialog", { name: "Edit" });
    expect(dialog.getAttribute("aria-modal")).toBe("true");
    const name = v.getByRole("textbox", { name: "Name" });
    expect(document.activeElement).toBe(name); // first control in the body
    // Tab from the last control wraps to the first (the close button); Shift+Tab from the first wraps to the last.
    const save = v.getByRole("button", { name: "Save" });
    save.focus();
    fireEvent.keyDown(document, { key: "Tab" });
    expect(document.activeElement).toBe(v.getByRole("button", { name: "Close" }));
    fireEvent.keyDown(document, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(save);
    fireEvent.keyDown(document, { key: "Escape" });
    expect(v.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(opener);
  });

  it("makes the page behind inert while open, and gives it back on close", () => {
    const v = render(<Page />);
    fireEvent.click(v.getByRole("button", { name: "Open" }));
    expect(v.container.parentElement!.hasAttribute("inert") || v.container.hasAttribute("inert")).toBe(true);
    fireEvent.click(v.getByRole("button", { name: "Close" }));
    expect(v.container.hasAttribute("inert")).toBe(false);
    expect(document.querySelectorAll("[inert]")).toHaveLength(0);
  });

  it("the close button is an SVG icon with a name, not a text glyph", () => {
    const v = render(<Page />);
    fireEvent.click(v.getByRole("button", { name: "Open" }));
    const close = v.getByRole("button", { name: "Close" });
    expect(close.querySelector("svg")).not.toBeNull();
    expect(close.textContent).toBe("");
  });
});
