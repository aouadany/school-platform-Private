import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import { AuthProvider } from "../auth/AuthContext";
import "../shared/i18n";
import { setAccessToken, type Me, type SchoolRow } from "../shared/api";

/** Every school-scoped page follows the header school switcher: nothing of the previous school stays on screen, and the
 *  new school's data is loaded without a reload. One test per page, plus the owner's "All people". */

const school = (id: string, name: string, roles: string[]): SchoolRow => ({
  id, name, slug: null, active: true, arabic_enabled: false, brand_color: null, assets: [], my_roles: roles,
});

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

let who: Me;
let owner: SchoolRow[] | null;
let calls: string[];

const person = (name: string) => ({
  id: name, email: `${name}@example.test`, username: null, role: "user", school_roles: ["teacher"], memberships: [], children: [],
  parents: [], teachers: [], display_name: name, first_name: name, last_name: null, active: true, must_change_password: false,
  can_manage: true,
});
const klass = (name: string) => ({
  id: "c1", name, grade: null, subject: null, archived: false, teachers: [], student_count: 0, can_edit: true,
});

beforeEach(() => {
  setAccessToken(null);
  calls = [];
  owner = null;
  window.localStorage.clear();
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    calls.push(`${init?.method ?? "GET"} ${url}`);
    if (url === "/api/auth/refresh") return json(200, { access_token: "t", idle_timeout_seconds: null });
    if (url === "/api/auth/me") return json(200, who);
    if (url === "/api/admin/schools" && owner) return json(200, owner);
    if (url.startsWith("/api/admin/users")) return json(200, [person("Everybody")]);
    const m = /^\/api\/schools\/(sa|sb)\/(.*)$/.exec(url);
    if (!m) return json(404, { detail: "unknown" });
    const [, id, rest] = m;
    const tag = id === "sa" ? "Alpha" : "Bravo";
    if (rest.startsWith("classes/c1")) return id === "sa" ? json(200, { ...klass("Alpha class"), students: [] }) : json(404, { detail: "no" });
    if (rest.startsWith("classes")) return json(200, [klass(`${tag} class`)]);
    if (rest.startsWith("users")) return json(200, [person(`${tag} person`)]);
    if (rest.startsWith("my-teachers")) return json(200, [{ id: "t", display_name: `${tag} teacher`, email: null, username: "x" }]);
    return json(404, { detail: "unknown" });
  }));
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: vi.fn(() => "blob:fake"), revokeObjectURL: vi.fn() }));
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
const me = (schools: SchoolRow[], role = "user"): Me => ({
  id: "d1", email: "dana@example.test", role, school_roles: [...new Set(schools.flatMap((s) => s.my_roles))], schools,
  display_name: "Dana Test", first_name: "Dana", last_name: "Test", username: null, email_unverified: false, must_change_password: false,
});
const pick = (id: string) => fireEvent.change(screen.getByLabelText("School"), { target: { value: id } });

const ADMINS = () => [school("sa", "School A", ["school_admin"]), school("sb", "School B", ["school_admin"])];

describe("switching school in the header refreshes the page", () => {
  it("Classes: the other school's classes replace the old ones, with no reload", async () => {
    who = me(ADMINS());
    window.localStorage.setItem("sp-school", "sa");
    open("/classes");
    await screen.findByText("Alpha class");
    pick("sb");
    await screen.findByText("Bravo class");
    expect(screen.queryByText("Alpha class")).toBeNull();
    expect(calls.some((c) => c.startsWith("GET /api/schools/sb/classes"))).toBe(true);
  });

  it("Classes: a half-typed form and the archived tick do not travel to the other school", async () => {
    who = me(ADMINS());
    window.localStorage.setItem("sp-school", "sa");
    open("/classes");
    await screen.findByText("Alpha class");
    fireEvent.change(screen.getByLabelText("Class name"), { target: { value: "Half typed" } });
    fireEvent.click(screen.getByLabelText("Show archived classes"));
    pick("sb");
    await screen.findByText("Bravo class");
    expect((screen.getByLabelText("Class name") as HTMLInputElement).value).toBe("");
    expect((screen.getByLabelText("Show archived classes") as HTMLInputElement).checked).toBe(false);
  });

  it("One class: the other school does not show the first school's class", async () => {
    who = me(ADMINS());
    window.localStorage.setItem("sp-school", "sa");
    open("/classes/c1");
    await screen.findByRole("heading", { name: /Alpha class/ });
    pick("sb");
    await screen.findByText("This class was not found.");
    expect(screen.queryByText(/Alpha class/)).toBeNull();
  });

  it("People: the other school's people replace the old ones", async () => {
    who = me(ADMINS());
    window.localStorage.setItem("sp-school", "sa");
    open("/people");
    await screen.findByText("Alpha person");
    pick("sb");
    await screen.findByText("Bravo person");
    expect(screen.queryByText("Alpha person")).toBeNull();
  });

  it("School settings: the form shows the other school", async () => {
    who = me(ADMINS());
    window.localStorage.setItem("sp-school", "sa");
    open("/school/settings");
    await waitFor(() => expect((screen.getByLabelText("School name") as HTMLInputElement).value).toBe("School A"));
    pick("sb");
    await waitFor(() => expect((screen.getByLabelText("School name") as HTMLInputElement).value).toBe("School B"));
  });

  it("My teachers: the other school's teachers replace the old ones", async () => {
    who = me([school("sa", "School A", ["coordinator"]), school("sb", "School B", ["coordinator"])]);
    window.localStorage.setItem("sp-school", "sa");
    open("/my-teachers");
    await screen.findByText("Alpha teacher");
    pick("sb");
    await screen.findByText("Bravo teacher");
    expect(screen.queryByText("Alpha teacher")).toBeNull();
  });

  it("My classes (student): follows the school too", async () => {
    who = me([school("sa", "School A", ["student"]), school("sb", "School B", ["student"])]);
    window.localStorage.setItem("sp-school", "sa");
    open("/my-classes");
    await screen.findByText(/Alpha class/);
    pick("sb");
    await screen.findByText(/Bravo class/);
    expect(screen.queryByText(/Alpha class/)).toBeNull();
  });
});

describe("the owner's All people", () => {
  const asOwner = () => {
    owner = ADMINS();
    who = me([], "owner");
    window.localStorage.setItem("sp-school", "sa");
  };

  it("People shows everybody, then a school's people when one is chosen, and back", async () => {
    asOwner();
    open("/people");
    await screen.findByText("Alpha person");
    pick("all");
    await screen.findByText("Everybody");
    expect(screen.queryByText("Alpha person")).toBeNull();
    pick("sb");
    await screen.findByText("Bravo person");
    expect(screen.queryByText("Everybody")).toBeNull();
  });

  it("Classes: choosing All people clears the previous school's classes and asks for a school", async () => {
    asOwner();
    open("/classes");
    await screen.findByText("Alpha class");
    pick("all");
    await screen.findByText("Choose a school in the header to see this page.");
    expect(screen.queryByText("Alpha class")).toBeNull();
    pick("sb");
    await screen.findByText("Bravo class");
  });

  it("School settings and One class: the same, no stale data", async () => {
    asOwner();
    const first = open("/school/settings");
    await waitFor(() => expect((screen.getByLabelText("School name") as HTMLInputElement).value).toBe("School A"));
    pick("all");
    await screen.findByText("Choose a school in the header to see this page.");
    expect(screen.queryByLabelText("School name")).toBeNull();
    first.unmount();
    window.localStorage.setItem("sp-school", "sa");
    open("/classes/c1");
    await screen.findByRole("heading", { name: /Alpha class/ });
    pick("all");
    await screen.findByText("Choose a school in the header to see this page.");
    expect(screen.queryByText(/Alpha class/)).toBeNull();
  });
});
