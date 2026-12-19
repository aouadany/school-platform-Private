import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import { AuthProvider } from "../auth/AuthContext";
import "../shared/i18n";
import type { Me, SchoolRow } from "../shared/api";
import { setAccessToken } from "../shared/api";

/** Every form control must have an accessible name (WCAG 2.2: 1.3.1, 3.3.2, 4.1.2). The check is deliberately strict:
 *  an explicit <label for>, aria-label or aria-labelledby; a label wrapped around the control does not count. */
function unlabelled(root: ParentNode): string[] {
  const out: string[] = [];
  root.querySelectorAll<HTMLElement>("input, select, textarea").forEach((el) => {
    if (el instanceof HTMLInputElement && ["hidden", "submit", "button"].includes(el.type)) return;
    const byFor = el.id ? Array.from(root.querySelectorAll("label")).find((l) => l.htmlFor === el.id) : null;
    const labelledBy = el.getAttribute("aria-labelledby");
    const ok = Boolean(el.getAttribute("aria-label")?.trim()) || Boolean(labelledBy && document.getElementById(labelledBy)?.textContent?.trim())
      || Boolean(byFor?.textContent?.trim());
    if (!ok) out.push(`${el.tagName.toLowerCase()}${el.id ? "#" + el.id : ""}${(el as HTMLInputElement).type ? `[type=${(el as HTMLInputElement).type}]` : ""}`);
  });
  return out;
}

const school = (id: string, name: string, roles: string[]): SchoolRow => ({
  id, name, slug: "a-school", active: true, arabic_enabled: true, brand_color: "#0e3a5f", assets: [], my_roles: roles,
});
const SCHOOLS = [school("sa", "School A", ["school_admin"]), school("sb", "School B", ["school_admin"])];

function me(role: "owner" | "user"): Me {
  return {
    id: "o1", email: "o@example.test", role, school_roles: role === "owner" ? [] : ["school_admin"], schools: role === "owner" ? [] : SCHOOLS,
    display_name: "Pat Test", first_name: "Pat", last_name: "Test", username: null, email_unverified: false, must_change_password: false,
  };
}

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

let who: Me;
beforeEach(() => {
  setAccessToken(null);
  window.localStorage.clear();
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/api/auth/refresh") return json(200, { access_token: "t", idle_timeout_seconds: null });
    if (url === "/api/auth/me") return json(200, who);
    if (url === "/api/admin/schools") return json(200, SCHOOLS);
    if (url.includes("/users") || url.includes("/teachers")) return json(200, []);
    if (url.includes("/classes/c1/groups")) return json(200, []);
    if (url.includes("/classes/c1")) return json(200, { id: "c1", name: "Year 7A", grade: null, subject: null, archived: false, teachers: [], student_count: 0, can_edit: true, can_reset: true, students: [] });
    if (url.includes("/classes")) return json(200, []);
    return json(404, { detail: "unknown" });
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function open(at: string) {
  return render(
    <MemoryRouter initialEntries={[at]}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("every form control has a label", () => {
  it("School settings (admin)", async () => {
    who = me("user");
    const { container } = open("/school/settings");
    await screen.findByLabelText(/Offer Arabic/);
    expect(unlabelled(container)).toEqual([]);
  });

  it("People (admin): the create form", async () => {
    who = me("user");
    const { container } = open("/people");
    await screen.findByLabelText("First name");
    expect(unlabelled(container)).toEqual([]);
  });

  it("People: the Reset password dialog", async () => {
    who = me("user");
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url === "/api/auth/refresh") return json(200, { access_token: "t", idle_timeout_seconds: null });
      if (url === "/api/auth/me") return json(200, who);
      if (url.includes("/users")) return json(200, [{
        id: "t1", email: "t@example.test", username: null, role: "user", school_roles: ["teacher"], memberships: [], children: [], parents: [],
        teachers: [], display_name: "Tina Teacher", first_name: "Tina", last_name: null, active: true, must_change_password: false, can_manage: true,
      }]);
      return json(404, { detail: "unknown" });
    }));
    open("/people");
    fireEvent.click(await screen.findByRole("button", { name: "Reset password of Tina Teacher" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(dialog.querySelectorAll<HTMLInputElement>("input[type=radio]")[1]);
    expect(unlabelled(dialog)).toEqual([]);
  });

  it("Schools (owner), the header switcher and the sign-in page", async () => {
    who = me("owner");
    const { container, unmount } = open("/admin/schools");
    await screen.findAllByText("School A");
    expect(unlabelled(container)).toEqual([]);
    unmount();
    cleanup();
    vi.stubGlobal("fetch", vi.fn(async () => json(401, { detail: "no" })));
    const login = open("/login");
    await screen.findByLabelText("Email or username");
    expect(unlabelled(login.container)).toEqual([]);
  });

  it("Classes (admin): the create form, and a class page with its edit and add-student forms", async () => {
    who = me("user");
    const list = open("/classes");
    await screen.findByLabelText("Class name");
    expect(unlabelled(list.container)).toEqual([]);
    list.unmount();
    const one = open("/classes/c1");
    await screen.findByLabelText(/Find a student by name/);
    expect(unlabelled(one.container)).toEqual([]);
  });

  it("My account and Change password", async () => {
    who = me("user");
    const first = open("/account");
    await screen.findByLabelText("First name");
    expect(unlabelled(first.container)).toEqual([]);
    first.unmount();
    const second = open("/change-password");
    await screen.findByLabelText("Current password");
    expect(unlabelled(second.container)).toEqual([]);
  });
});
