import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import "../shared/i18n";
import type { Me } from "../shared/api";
import { setAccessToken } from "../shared/api";
import { AuthProvider } from "./AuthContext";

const TOKEN = { access_token: "t", idle_timeout_seconds: null };

function person(over: Partial<Me> = {}): Me {
  return {
    id: "1",
    email: "ada@example.test",
    role: "user",
    school_roles: ["teacher"],
    schools: [],
    display_name: "Ada Test",
    first_name: "Ada",
    last_name: "Test",
    username: null,
    email_unverified: false,
    must_change_password: false,
    ...over,
  };
}

interface World {
  session: boolean; // is there a refresh cookie
  me: Me;
  loginStatus: number;
  calls: string[];
}

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function installFetch(world: World) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const path = String(url);
      world.calls.push(`${init?.method ?? "GET"} ${path}`);
      if (path === "/api/auth/refresh") return world.session ? json(200, TOKEN) : json(401, { detail: "no" });
      if (path === "/api/auth/login") {
        if (world.loginStatus !== 200) return json(world.loginStatus, { detail: "bad" });
        world.session = true;
        return json(200, TOKEN);
      }
      if (path === "/api/auth/me") return json(200, world.me);
      if (path === "/api/auth/logout") {
        world.session = false;
        return json(200, { ok: true });
      }
      return json(404, { detail: "unknown" });
    }),
  );
}

function open(at: string) {
  return render(
    <MemoryRouter initialEntries={[at]}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>,
  );
}

let world: World;
beforeEach(() => {
  setAccessToken(null);
  world = { session: false, me: person(), loginStatus: 200, calls: [] };
  installFetch(world);
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("sign-in", () => {
  it("sends an anonymous visitor from a protected page to the sign-in page", async () => {
    open("/account");
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeTruthy();
  });

  it("asks for both fields before calling the server", async () => {
    open("/login");
    fireEvent.click(await screen.findByRole("button", { name: "Sign in" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Enter your email or username");
    expect(world.calls.some((c) => c.includes("/api/auth/login"))).toBe(false);
  });

  it("shows a translated message for a wrong password, never the server text", async () => {
    world.loginStatus = 401;
    open("/login");
    fireEvent.change(await screen.findByLabelText("Email or username"), { target: { value: "ada@example.test" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "wrong-password" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("not correct");
    expect(alert.textContent).not.toContain("bad");
  });

  it("signs in and lands on the welcome page", async () => {
    open("/login");
    fireEvent.change(await screen.findByLabelText("Email or username"), { target: { value: "ada@example.test" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "a-long-password" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { name: "Welcome, Ada" })).toBeTruthy();
  });

  it("restores a session from the refresh cookie on load", async () => {
    world.session = true;
    open("/");
    expect(await screen.findByRole("heading", { name: "Welcome, Ada" })).toBeTruthy();
  });
});

describe("role guard", () => {
  it("refuses the Users page to a teacher", async () => {
    world.session = true;
    open("/admin/users");
    expect(await screen.findByRole("heading", { name: "Not allowed" })).toBeTruthy();
  });

  it("shows the Users link only to the owner", async () => {
    world.session = true;
    world.me = person({ role: "owner", school_roles: [], display_name: "Owner One", first_name: "Owner" });
    open("/");
    expect(await screen.findByRole("link", { name: "Users" })).toBeTruthy();
  });

  it("sends a person with a temporary password to the change-password page first", async () => {
    world.session = true;
    world.me = person({ must_change_password: true });
    open("/account");
    expect(await screen.findByRole("heading", { name: "Choose your own password" })).toBeTruthy();
  });
});

describe("change password form", () => {
  async function openForm() {
    world.session = true;
    open("/change-password");
    await screen.findByRole("heading", { name: "Change password" });
  }

  it("refuses a short new password without calling the server", async () => {
    await openForm();
    fireEvent.change(screen.getByLabelText("Current password"), { target: { value: "old-password-1" } });
    fireEvent.change(screen.getByLabelText(/^New password \(/), { target: { value: "short" } });
    fireEvent.change(screen.getByLabelText("New password again"), { target: { value: "short" } });
    fireEvent.click(screen.getByRole("button", { name: "Change password" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("at least 10"));
    expect(world.calls.some((c) => c.includes("change-password"))).toBe(false);
  });

  it("refuses two different new passwords", async () => {
    await openForm();
    fireEvent.change(screen.getByLabelText("Current password"), { target: { value: "old-password-1" } });
    fireEvent.change(screen.getByLabelText(/^New password \(/), { target: { value: "new-password-12" } });
    fireEvent.change(screen.getByLabelText("New password again"), { target: { value: "new-password-13" } });
    fireEvent.click(screen.getByRole("button", { name: "Change password" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("not the same"));
  });
});

describe("several roles in one person", () => {
  it("shows every role a person holds, parent included", async () => {
    world.session = true;
    world.me = person({ school_roles: ["coordinator", "teacher", "parent"] });
    open("/");
    expect(await screen.findByText(/Coordinator, Teacher, Parent/)).toBeTruthy();
  });

  it("says so when a person has no role yet", async () => {
    world.session = true;
    world.me = person({ school_roles: [] });
    open("/");
    expect(await screen.findByText(/No role yet/)).toBeTruthy();
  });

  it("locks the name only for someone whose only role is student", async () => {
    world.session = true;
    world.me = person({ school_roles: ["student"] });
    const first = open("/account");
    expect(((await screen.findByLabelText("First name")) as HTMLInputElement).disabled).toBe(true);
    first.unmount();
    world.me = person({ school_roles: ["student", "teacher"] });
    open("/account");
    expect(((await screen.findByLabelText("First name")) as HTMLInputElement).disabled).toBe(false);
  });
});

describe("navigation by role in the selected school", () => {
  const school = (roles: string[]) => ({ id: "s1", name: "School One", slug: null, active: true, arabic_enabled: false, brand_color: null, assets: [], my_roles: roles });

  it("a coordinator gets My teachers and no People page; a school admin gets People and no My teachers", async () => {
    world.session = true;
    world.me = person({ school_roles: ["coordinator"], schools: [school(["coordinator"])] });
    const first = open("/");
    expect(await screen.findByRole("link", { name: "My teachers" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Users" })).toBeNull();
    first.unmount();
    world.me = person({ school_roles: ["school_admin"], schools: [school(["school_admin"])] });
    open("/");
    expect(await screen.findByRole("link", { name: "Users" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "My teachers" })).toBeNull();
  });

  it("teachers and coordinators get Classes, students get My classes, nobody else gets either", async () => {
    world.session = true;
    const cases: [string[], string | null, string | null][] = [
      [["teacher"], "Classes", null], [["coordinator"], "Classes", null], [["student"], null, "My classes"], [["parent"], null, null],
    ];
    for (const [roles, classes, mine] of cases) {
      world.me = person({ school_roles: roles, schools: [school(roles)] });
      const view = open("/");
      await screen.findByRole("heading", { name: "Welcome, Ada" });
      await waitFor(() => expect(Boolean(screen.queryByRole("link", { name: "Classes" }))).toBe(classes !== null));
      expect(Boolean(screen.queryByRole("link", { name: "My classes" }))).toBe(mine !== null);
      view.unmount();
    }
  });

  it("a student cannot open the Classes list, a parent cannot open a class", async () => {
    world.session = true;
    world.me = person({ school_roles: ["student"], schools: [school(["student"])] });
    const first = open("/classes");
    expect(await screen.findByRole("heading", { name: "Not allowed" })).toBeTruthy();
    first.unmount();
    world.me = person({ school_roles: ["parent"], schools: [school(["parent"])] });
    open("/classes/c1");
    expect(await screen.findByRole("heading", { name: "Not allowed" })).toBeTruthy();
  });
});
