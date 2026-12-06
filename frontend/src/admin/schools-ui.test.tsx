import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import "../shared/i18n";
import { setAccessToken, type MembershipRow, type SchoolRow, type UserRow } from "../shared/api";
import { UsersPage } from "./UsersPage";

function row(id: string, name: string, roles: string[], over: Partial<UserRow> = {}): UserRow {
  const memberships: MembershipRow[] = roles.map((role) => ({ id: `${id}-${role}`, school_id: "s1", school_name: "School One", role }));
  return {
    id, email: `${id}@example.test`, username: null, role: "user", school_roles: roles, memberships, children: [], parents: [], is_parent: false,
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
    expect(screen.queryByRole("button", { name: /Edit roles/ })).toBeNull();
    const options = Array.from((screen.getByLabelText("Role") as HTMLSelectElement).options).map((o) => o.text);
    expect(options).toEqual(["Choose a role", "Teacher", "Student", "Parent"]);
    const kidRow = screen.getByText("Kai Kid").closest("tr")!;
    expect(within(kidRow).getByRole("button", { name: "Reset password" })).toBeTruthy();
    expect(within(kidRow).getByRole("button", { name: "Turn off" })).toBeTruthy();
    for (const name of ["Tina Teacher", "Ada Admin"]) {
      const r = screen.getByText(name).closest("tr")!;
      expect(within(r).queryByRole("button", { name: "Reset password" })).toBeNull();
      expect(within(r).queryByRole("button", { name: "Turn off" })).toBeNull();
    }
  });

  it("a school admin creates every role and sees Edit roles on every row", async () => {
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    await screen.findByText("Tina Teacher");
    const options = Array.from((screen.getByLabelText("Role") as HTMLSelectElement).options).map((o) => o.text);
    expect(options).toEqual(["Choose a role", "School admin", "Coordinator", "Teacher", "Student", "Parent"]);
    expect(screen.getAllByRole("button", { name: /Edit roles of/ })).toHaveLength(3);
  });

  it("the owner's All people view shows each role with its school and has no create form", async () => {
    render(<UsersPage schoolId={null} myRoles={["school_admin"]} schools={[]} />);
    await screen.findByText("Tina Teacher");
    expect(screen.getByText("Teacher · School One")).toBeTruthy();
    expect(screen.queryByLabelText("First name")).toBeNull();
    expect(screen.queryByRole("button", { name: /Link a child/ })).toBeNull();
    expect(calls).toContain("GET /api/admin/users");
  });
});

describe("Edit roles", () => {
  async function open() {
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    fireEvent.click(await screen.findByRole("button", { name: "Edit roles of Tina Teacher" }));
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
    fireEvent.click(await screen.findByRole("button", { name: "Edit roles of Tina Teacher" }));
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
