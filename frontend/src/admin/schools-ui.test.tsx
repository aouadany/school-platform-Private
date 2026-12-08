import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import "../shared/i18n";
import { setAccessToken, type MembershipRow, type SchoolRow, type UserRow } from "../shared/api";
import { chooseFromMore } from "./more-menu";
import { UsersPage } from "./UsersPage";

function row(id: string, name: string, roles: string[], over: Partial<UserRow> = {}): UserRow {
  const memberships: MembershipRow[] = roles.map((role) => ({ id: `${id}-${role}`, school_id: "s1", school_name: "School One", role }));
  return {
    id, email: `${id}@example.test`, username: null, role: "user", school_roles: roles, memberships, children: [], parents: [], teachers: [],
    display_name: name, first_name: name, last_name: null, active: true, must_change_password: false, can_manage: over.role !== "owner", ...over,
  };
}
const TEACHER = row("t1", "Tina Teacher", ["teacher"]);
const KID = row("k1", "Kai Kid", ["student"]);
const ADMIN = row("a1", "Ada Admin", ["school_admin"]);
const PARENT = row("p1", "Pam Parent", ["parent"]);
const COORD = row("c1", "Cora Coord", ["coordinator"], { teachers: [{ id: "t1", display_name: "Tina Teacher" }] });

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
      if (url.startsWith("/api/schools/s1/users") || url.startsWith("/api/admin/users")) return json(200, [TEACHER, KID, ADMIN, PARENT, COORD]);
      return json(404, { detail: "unknown" });
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("People page: what each kind of staff sees", () => {
  it("Link a child is on parents only, Assign teachers on coordinators only; a coordinator row lists their teachers", async () => {
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    await screen.findByText("Tina Teacher");
    const itemsOf = (name: string) => {
      fireEvent.click(screen.getByRole("button", { name: `More actions for ${name}` }));
      const names = screen.getAllByRole("menuitem").map((i) => i.textContent);
      fireEvent.keyDown(screen.getAllByRole("menuitem")[0], { key: "Escape" });
      return names;
    };
    expect(itemsOf("Pam Parent")).toEqual(["Link a child", "Edit roles", "Password history"]);
    expect(itemsOf("Cora Coord")).toEqual(["Assign teachers", "Edit roles", "Password history"]);
    expect(itemsOf("Tina Teacher")).toEqual(["Edit roles", "Password history"]);
    expect(itemsOf("Kai Kid")).toEqual(["Edit roles", "Password history"]);
    expect(screen.getByText("Cora Coord").closest("tr")!.textContent).toContain("Teachers: Tina Teacher");
  });

  it("Reset password and Turn off show only on rows the server says can be managed", async () => {
    const base = globalThis.fetch as unknown as (u: string, i?: RequestInit) => Promise<Response>;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => (
      url.startsWith("/api/schools/s1/users") ? json(200, [TEACHER, { ...KID, can_manage: false }]) : base(url, init))));
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    await screen.findByText("Kai Kid");
    expect(screen.getByRole("button", { name: "Reset password of Tina Teacher" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Reset password of Kai Kid" })).toBeNull();
    const kidRow = screen.getByText("Kai Kid").closest("tr")!;
    expect(within(kidRow).queryByRole("button", { name: /Turn off|Turn on/ })).toBeNull();
  });

  it("a school admin creates every role and sees Edit roles on every row", async () => {
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    await screen.findByText("Tina Teacher");
    const options = Array.from((screen.getByLabelText("Role") as HTMLSelectElement).options).map((o) => o.text);
    expect(options).toEqual(["Choose a role", "School admin", "Coordinator", "Teacher", "Student", "Parent"]);
    expect(screen.getAllByRole("button", { name: /More actions for/ })).toHaveLength(5);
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

describe("Turn off the only admin", () => {
  it("shows the last-admin reason, not the other-school message", async () => {
    const base = globalThis.fetch as unknown as (u: string, i?: RequestInit) => Promise<Response>;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/schools/s1/users/a1" && init?.method === "PATCH") {
        return json(409, { detail: "a school must keep at least one active school admin" });
      }
      return base(url, init);
    }));
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    await screen.findByText("Ada Admin");
    fireEvent.click(within(screen.getByText("Ada Admin").closest("tr")!).getByRole("button", { name: "Turn off" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("A school must keep at least one active school admin. Appoint another one first.");
    expect(alert.textContent).not.toContain("another school");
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
});

describe("More menu (keyboard)", () => {
  it("opens with ArrowDown, moves with the arrows, closes with Escape and returns focus to the button", async () => {
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    const button = await screen.findByRole("button", { name: "More actions for Pam Parent" });
    button.focus();
    fireEvent.keyDown(button, { key: "ArrowDown" });
    const items = await screen.findAllByRole("menuitem");
    expect(items.map((i) => i.textContent)).toEqual(["Link a child", "Edit roles", "Password history"]);
    await waitFor(() => expect(document.activeElement).toBe(items[0]));
    fireEvent.keyDown(items[0], { key: "ArrowDown" });
    expect(document.activeElement).toBe(items[1]);
    fireEvent.keyDown(items[1], { key: "ArrowDown" });
    expect(document.activeElement).toBe(items[2]);
    fireEvent.keyDown(items[2], { key: "ArrowDown" });
    expect(document.activeElement).toBe(items[0]); // wraps
    expect(button.getAttribute("aria-expanded")).toBe("true");
    fireEvent.keyDown(items[0], { key: "Escape" });
    expect(screen.queryByRole("menuitem")).toBeNull();
    expect(document.activeElement).toBe(button);
    expect(button.getAttribute("aria-expanded")).toBe("false");
  });
});

describe("Assign teachers", () => {
  it("shows the school's teachers with the coordinator's ticked, saves the whole set, and reloads the row", async () => {
    const base = globalThis.fetch as unknown as (u: string, i?: RequestInit) => Promise<Response>;
    const puts: unknown[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      if (url === "/api/schools/s1/users/c1/teachers" && method === "GET") return json(200, [{ id: "t1", display_name: "Tina Teacher", email: "t1@example.test", username: null }]);
      if (url === "/api/schools/s1/users/c1/teachers" && method === "PUT") { puts.push(JSON.parse(String(init?.body))); return json(200, []); }
      if (url.startsWith("/api/schools/s1/users?") && url.includes("role=teacher")) return json(200, [TEACHER, row("t2", "Theo Teacher", ["teacher"])]);
      return base(url, init);
    }));
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    await chooseFromMore("Cora Coord", "Assign teachers to Cora Coord");
    const dialog = await screen.findByRole("dialog", { name: "Teachers of Cora Coord" });
    const tina = (await within(dialog).findByLabelText(/Tina Teacher/)) as HTMLInputElement;
    const theo = within(dialog).getByLabelText(/Theo Teacher/) as HTMLInputElement;
    await waitFor(() => expect(tina.checked).toBe(true));
    expect(theo.checked).toBe(false);
    fireEvent.click(theo);
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(puts).toEqual([{ teacher_ids: ["t1", "t2"] }]));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Teachers of Cora Coord" })).toBeNull());
  });
});

describe("Remove the Student role (class places)", () => {
  async function openKid(count: number) {
    const base = globalThis.fetch as unknown as (u: string, i?: RequestInit) => Promise<Response>;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/schools/s1/users/k1/class-places") { calls.push(`GET ${url}`); return json(200, { count }); }
      return base(url, init);
    }));
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    await chooseFromMore("Kai Kid", "Edit roles of Kai Kid");
    await screen.findByText("Current roles");
  }
  const deletes = () => calls.filter((c) => c.startsWith("DELETE"));

  it("asks first, in our dialog, when the student has class places, and says how many", async () => {
    vi.spyOn(window, "confirm").mockImplementation(() => { throw new Error("native confirm must not be used"); });
    await openKid(3);
    fireEvent.click(screen.getByRole("button", { name: "Remove the role Student" }));
    const dialog = await screen.findByRole("dialog", { name: "Remove the Student role of Kai Kid?" });
    expect(dialog.textContent).toContain("This also removes them from 3 classes, including their class history. To keep their history when a student leaves the school, turn the account off instead.");
    expect(deletes()).toEqual([]);
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Remove the Student role of Kai Kid?" })).toBeNull());
    expect(deletes()).toEqual([]); // cancelling changes nothing
    fireEvent.click(screen.getByRole("button", { name: "Remove the role Student" }));
    fireEvent.click(within(await screen.findByRole("dialog", { name: "Remove the Student role of Kai Kid?" })).getByRole("button", { name: "Remove the role and the class places" }));
    await waitFor(() => expect(deletes()).toEqual(["DELETE /api/schools/s1/users/k1/roles/k1-student"]));
  });

  it("uses the singular for one class", async () => {
    await openKid(1);
    fireEvent.click(screen.getByRole("button", { name: "Remove the role Student" }));
    expect((await screen.findByRole("dialog", { name: "Remove the Student role of Kai Kid?" })).textContent).toContain("This also removes them from 1 class, including");
  });

  it("removes at once, with no dialog, when the student has no class place", async () => {
    await openKid(0);
    fireEvent.click(screen.getByRole("button", { name: "Remove the role Student" }));
    await waitFor(() => expect(deletes()).toEqual(["DELETE /api/schools/s1/users/k1/roles/k1-student"]));
    expect(screen.queryByRole("dialog", { name: "Remove the Student role of Kai Kid?" })).toBeNull();
  });

  it("does not even ask for the count when the role is not Student", async () => {
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    await chooseFromMore("Tina Teacher", "Edit roles of Tina Teacher");
    await screen.findByText("Current roles");
    fireEvent.click(screen.getByRole("button", { name: "Remove the role Teacher" }));
    await waitFor(() => expect(deletes()).toHaveLength(1));
    expect(calls.some((c) => c.includes("class-places"))).toBe(false);
  });
});

describe("Remove Parent while children are linked", () => {
  it("shows the clear refusal (Unlink the children first)", async () => {
    roleReply = (method) => (method === "DELETE" ? json(409, { detail: "Unlink the children first" }) : json(200, PARENT.memberships));
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    await chooseFromMore("Pam Parent", "Edit roles of Pam Parent");
    fireEvent.click(await screen.findByRole("button", { name: /Remove/ }));
    expect((await screen.findByRole("alert")).textContent).toContain("Unlink the children first");
  });
});
