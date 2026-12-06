import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import "../shared/i18n";
import { setAccessToken, type MembershipRow, type SchoolRow, type UserRow } from "../shared/api";
import { chooseFromMore } from "./more-menu";
import { UsersPage } from "./UsersPage";

function row(id: string, name: string, roles: string[], over: Partial<UserRow> = {}): UserRow {
  const memberships: MembershipRow[] = roles.map((role) => ({ id: `${id}-${role}`, school_id: "s1", school_name: "School One", role }));
  return {
    id, email: `${id}@example.test`, username: null, role: "user", school_roles: roles, memberships, children: [], parents: [], is_parent: false, parent_account: false,
    display_name: name, first_name: name, last_name: null, active: true, must_change_password: false, ...over,
  };
}
const TEACHER = row("t1", "Tina Teacher", ["teacher"]);
const KID = row("k1", "Kai Kid", ["student"]);
const ADMIN = row("a1", "Ada Admin", ["school_admin"]);

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

let calls: string[];
let roleReply: (method: string) => Response;

beforeEach(() => {
  setAccessToken("t");
  calls = [];
  roleReply = () => json(200, []);
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      calls.push(`${method} ${url}`);
      if (url.includes("/roles") || url.includes("/memberships")) return roleReply(method);
      if (url.startsWith("/api/schools/s1/users") || url.startsWith("/api/admin/users")) return json(200, [TEACHER, KID, ADMIN]);
      return json(404, { detail: "unknown" });
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("People page: what each kind of staff sees", () => {
  it("a coordinator cannot edit roles, creates only teacher/student/parent, and manages students only", async () => {
    render(<UsersPage schoolId="s1" myRoles={["coordinator"]} />);
    await screen.findByText("Tina Teacher");
    fireEvent.click(screen.getByRole("button", { name: "More actions for Tina Teacher" }));
    expect(screen.getByRole("menuitem", { name: /Link a child/ })).toBeTruthy();
    expect(screen.queryByRole("menuitem", { name: /Edit roles/ })).toBeNull();
    const options = Array.from((screen.getByLabelText("Role") as HTMLSelectElement).options).map((o) => o.text);
    expect(options).toEqual(["Choose a role", "Teacher", "Student", "Parent"]);
    const kidRow = screen.getByText("Kai Kid").closest("tr")!;
    expect(within(kidRow).getByRole("button", { name: /Reset password/ })).toBeTruthy();
    expect(within(kidRow).getByRole("button", { name: "Turn off" })).toBeTruthy();
    for (const name of ["Tina Teacher", "Ada Admin"]) {
      const r = screen.getByText(name).closest("tr")!;
      expect(within(r).queryByRole("button", { name: /Reset password/ })).toBeNull();
      expect(within(r).queryByRole("button", { name: "Turn off" })).toBeNull();
    }
  });

  it("a school admin creates every role and sees Edit roles on every row", async () => {
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    await screen.findByText("Tina Teacher");
    const options = Array.from((screen.getByLabelText("Role") as HTMLSelectElement).options).map((o) => o.text);
    expect(options).toEqual(["Choose a role", "School admin", "Coordinator", "Teacher", "Student", "Parent"]);
    expect(screen.getAllByRole("button", { name: /More actions for/ })).toHaveLength(3);
    fireEvent.click(screen.getByRole("button", { name: "More actions for Kai Kid" }));
    expect(screen.getByRole("menuitem", { name: "Edit roles of Kai Kid" })).toBeTruthy();
  });

  it("the owner's All people view shows each role with its school and has no create form", async () => {
    render(<UsersPage schoolId={null} myRoles={["school_admin"]} schools={[]} />);
    await screen.findByText("Tina Teacher");
    expect(screen.getByText("Teacher · School One")).toBeTruthy();
    expect(screen.queryByLabelText("First name")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "More actions for Tina Teacher" }));
    expect(screen.queryByRole("menuitem", { name: /Link a child/ })).toBeNull();
    expect(screen.getByRole("menuitem", { name: "Edit roles of Tina Teacher" })).toBeTruthy();
    expect(calls).toContain("GET /api/admin/users");
  });
});

describe("Edit roles", () => {
  async function open() {
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    await chooseFromMore("Tina Teacher", "Edit roles of Tina Teacher");
    await screen.findByText("Current roles");
  }

  it("adds a role and removes one through the school's own endpoints", async () => {
    roleReply = (m) =>
      m === "POST"
        ? json(201, [...TEACHER.memberships, { id: "new", school_id: "s1", school_name: "School One", role: "coordinator" }])
        : json(200, []);
    await open();
    expect(screen.getByRole("button", { name: "Remove the role Teacher" })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Add a role"), { target: { value: "coordinator" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(await screen.findByRole("button", { name: "Remove the role Coordinator" })).toBeTruthy();
    expect(calls).toContain("POST /api/schools/s1/users/t1/roles");
    fireEvent.click(screen.getByRole("button", { name: "Remove the role Teacher" }));
    await waitFor(() => expect(calls).toContain("DELETE /api/schools/s1/users/t1/roles/t1-teacher"));
  });

  it("explains the last-admin rule and a duplicate in plain words", async () => {
    await open();
    roleReply = () => json(409, { detail: "a school must keep at least one active school admin" });
    fireEvent.click(screen.getByRole("button", { name: "Remove the role Teacher" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("at least one active school admin"));
    roleReply = () => json(409, { detail: "this person already has this role in this school" });
    fireEvent.change(screen.getByLabelText("Add a role"), { target: { value: "student" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("already has this role"));
  });

  it("in All people the owner picks the school before adding", async () => {
    const schools: SchoolRow[] = [{ id: "s2", name: "School Two", slug: null, active: true, arabic_enabled: false, brand_color: null, assets: [], my_roles: ["school_admin"] }];
    roleReply = (m) => json(m === "POST" ? 201 : 200, []);
    render(<UsersPage schoolId={null} myRoles={["school_admin"]} schools={schools} />);
    await chooseFromMore("Tina Teacher", "Edit roles of Tina Teacher");
    await screen.findByText("Current roles");
    const add = screen.getByRole("button", { name: "Add" }) as HTMLButtonElement;
    fireEvent.change(screen.getByLabelText("Add a role"), { target: { value: "teacher" } });
    expect(add.disabled).toBe(true); // no school chosen yet
    fireEvent.change(screen.getByLabelText("School"), { target: { value: "s2" } });
    fireEvent.click(add);
    await waitFor(() => expect(calls).toContain("POST /api/admin/users/t1/memberships"));
  });
});

describe("Create form", () => {
  it("is emptied after a successful Create: names, email, and the role back to Choose a role", async () => {
    const base = globalThis.fetch as unknown as (u: string, i?: RequestInit) => Promise<Response>;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/schools/s1/users" && init?.method === "POST") {
        return json(201, { ...TEACHER, display_name: "New Person", temporary_password: "temp-secret-123" });
      }
      return base(url, init);
    }));
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    await screen.findByText("Tina Teacher");
    fireEvent.change(screen.getByLabelText("First name"), { target: { value: "New" } });
    fireEvent.change(screen.getByLabelText("Last name"), { target: { value: "Person" } });
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "new@example.test" } });
    fireEvent.change(screen.getByLabelText("Role"), { target: { value: "teacher" } });
    fireEvent.click(screen.getByRole("button", { name: "Create" }));
    await screen.findByTestId("temp-password");
    expect((screen.getByLabelText("First name") as HTMLInputElement).value).toBe("");
    expect((screen.getByLabelText("Last name") as HTMLInputElement).value).toBe("");
    expect((screen.getByLabelText("Email") as HTMLInputElement).value).toBe("");
    expect((screen.getByLabelText("Role") as HTMLSelectElement).value).toBe("");
    expect((screen.getByRole("button", { name: "Create" }) as HTMLButtonElement).disabled).toBe(true);
  });
});

describe("Reset password dialog", () => {
  let resetBodies: unknown[];
  beforeEach(() => {
    resetBodies = [];
    const base = globalThis.fetch as unknown as (u: string, i?: RequestInit) => Promise<Response>;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/reset-password")) {
        resetBodies.push(JSON.parse(String(init?.body ?? "{}")));
        const typed = (resetBodies[resetBodies.length - 1] as { new_password?: string }).new_password;
        return json(200, { temporary_password: typed ?? "generated-temp-1" });
      }
      return base(url, init);
    }));
    vi.spyOn(window, "confirm").mockImplementation(() => { throw new Error("native confirm must not be used"); });
  });

  it("uses our dialog, generates a temporary password and shows it once", async () => {
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    fireEvent.click(await screen.findByRole("button", { name: "Reset password of Tina Teacher" }));
    const dialog = await screen.findByRole("dialog", { name: "Reset password of Tina Teacher" });
    expect((within(dialog).getByLabelText("Generate a temporary password") as HTMLInputElement).checked).toBe(true);
    fireEvent.click(within(dialog).getByRole("button", { name: "Reset password" }));
    expect((await screen.findByTestId("temp-password")).textContent).toBe("generated-temp-1");
    expect(resetBodies).toEqual([{}]);
  });

  it("lets you type a temporary password: at least 10 characters, then it is not shown again", async () => {
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    fireEvent.click(await screen.findByRole("button", { name: "Reset password of Tina Teacher" }));
    const dialog = await screen.findByRole("dialog", { name: "Reset password of Tina Teacher" });
    fireEvent.click(within(dialog).getByLabelText("Type a temporary password"));
    fireEvent.change(within(dialog).getByLabelText("Temporary password"), { target: { value: "short" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Reset password" }));
    expect(within(dialog).getByRole("alert").textContent).toContain("at least 10 characters");
    expect(resetBodies).toEqual([]);
    fireEvent.change(within(dialog).getByLabelText("Temporary password"), { target: { value: "typed-temp-pw-1" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Reset password" }));
    expect(await screen.findByText(/Give them the temporary password you typed/)).toBeTruthy();
    expect(screen.queryByTestId("temp-password")).toBeNull();
    expect(resetBodies).toEqual([{ new_password: "typed-temp-pw-1" }]);
  });

  it("a coordinator gets the same dialog, for a student", async () => {
    render(<UsersPage schoolId="s1" myRoles={["coordinator"]} />);
    fireEvent.click(await screen.findByRole("button", { name: "Reset password of Kai Kid" }));
    expect(await screen.findByRole("dialog", { name: "Reset password of Kai Kid" })).toBeTruthy();
  });
});

describe("More menu (keyboard)", () => {
  it("opens with ArrowDown, moves with the arrows, closes with Escape and returns focus to the button", async () => {
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    const button = await screen.findByRole("button", { name: "More actions for Tina Teacher" });
    button.focus();
    fireEvent.keyDown(button, { key: "ArrowDown" });
    const items = await screen.findAllByRole("menuitem");
    expect(items.map((i) => i.textContent)).toEqual(["Link a child", "Edit roles"]);
    await waitFor(() => expect(document.activeElement).toBe(items[0]));
    fireEvent.keyDown(items[0], { key: "ArrowDown" });
    expect(document.activeElement).toBe(items[1]);
    fireEvent.keyDown(items[1], { key: "ArrowDown" });
    expect(document.activeElement).toBe(items[0]); // wraps
    expect(button.getAttribute("aria-expanded")).toBe("true");
    fireEvent.keyDown(items[0], { key: "Escape" });
    expect(screen.queryByRole("menuitem")).toBeNull();
    expect(document.activeElement).toBe(button);
    expect(button.getAttribute("aria-expanded")).toBe("false");
  });
});

describe("A parent with no child", () => {
  it("is shown as Parent · no child linked yet, not No role yet, and a plain person is still No role yet", async () => {
    const base = globalThis.fetch as unknown as (u: string, i?: RequestInit) => Promise<Response>;
    const parent = row("p9", "Pam Parent", [], { parent_account: true });
    const plain = row("n9", "Nobody Yet", []);
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) =>
      url.startsWith("/api/schools/s1/users") ? json(200, [parent, plain]) : base(url, init)));
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    const parentRow = (await screen.findByText("Pam Parent")).closest("tr")!;
    expect(parentRow.textContent).toContain("Parent · no child linked yet");
    expect(parentRow.textContent).not.toContain("No role yet");
    expect(screen.getByText("Nobody Yet").closest("tr")!.textContent).toContain("No role yet");
  });
});
