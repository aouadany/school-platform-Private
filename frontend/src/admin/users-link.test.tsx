import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import "../shared/i18n";
import { setAccessToken, type UserRow } from "../shared/api";
import { chooseFromMore } from "./more-menu";
import { UsersPage } from "./UsersPage";

function row(id: string, name: string, over: Partial<UserRow> = {}): UserRow {
  return {
    id, email: `${id}@example.test`, username: null, role: "user", school_roles: [], memberships: [], children: [], parents: [], teachers: [],
    display_name: name, first_name: name, last_name: null, active: true, must_change_password: false, can_manage: over.role !== "owner", ...over,
  };
}

const PARENT = row("p1", "Pat Parent", { school_roles: ["parent"] });
const KID = row("s1", "Sam Student", { school_roles: ["student"] });

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

let linked: { id: string; display_name: string }[];
let linkStatus: number;
let calls: string[];

beforeEach(() => {
  setAccessToken("t");
  linked = [];
  linkStatus = 201;
  calls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      calls.push(`${method} ${url}`);
      if (url.startsWith("/api/schools/s1/users")) return json(200, url.includes("role=student") ? [KID] : [{ ...PARENT, children: linked }, { ...KID, parents: linked.length ? [{ id: PARENT.id, display_name: PARENT.display_name }] : [] }]);
      if (url.startsWith("/api/schools/s1/parent-links") && method === "GET") return json(200, linked);
      if (url === "/api/schools/s1/parent-links" && method === "POST") {
        if (linkStatus === 201) linked = [{ id: KID.id, display_name: KID.display_name }];
        return json(linkStatus, { detail: "x" });
      }
      if (url === "/api/schools/s1/parent-links" && method === "DELETE") {
        linked = [];
        return json(200, { ok: true });
      }
      return json(404, { detail: "unknown" });
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function openDialog() {
  render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
  await chooseFromMore("Pat Parent", "Link a child to Pat Parent");
  await screen.findByText("No child linked yet.");
}

describe("Link a child (owner, Users page)", () => {
  it("links a student, shows them, and unlinks them", async () => {
    await openDialog();
    fireEvent.change(screen.getByLabelText("Student to link"), { target: { value: KID.id } });
    fireEvent.click(screen.getByRole("button", { name: "Link" }));
    expect(await screen.findByRole("button", { name: "Unlink Sam Student" })).toBeTruthy();
    expect(calls).toContain("POST /api/schools/s1/parent-links");
    fireEvent.click(screen.getByRole("button", { name: "Unlink Sam Student" }));
    expect(await screen.findByText("No child linked yet.")).toBeTruthy();
    expect(calls).toContain("DELETE /api/schools/s1/parent-links");
  });

  it("offers only students, never the person themselves", async () => {
    await openDialog();
    const options = Array.from((screen.getByLabelText("Student to link") as HTMLSelectElement).options).map((o) => o.text);
    expect(options).toEqual(["Choose a student", "Sam Student"]);
  });

  it("has no Link a child item on a row whose only role is Student", async () => {
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    fireEvent.click(await screen.findByRole("button", { name: "More actions for Pat Parent" }));
    expect(screen.getByRole("menuitem", { name: "Link a child to Pat Parent" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "More actions for Pat Parent" }));
    fireEvent.click(screen.getByRole("button", { name: "More actions for Sam Student" }));
    expect(screen.queryByRole("menuitem", { name: /Link a child/ })).toBeNull();
    expect(screen.getByRole("menuitem", { name: "Edit roles of Sam Student" })).toBeTruthy();
  });

  it("starts the role on Choose a role, keeps Create disabled, and shows the email hint only for Student", async () => {
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    const role = (await screen.findByLabelText("Role")) as HTMLSelectElement;
    const create = screen.getByRole("button", { name: "Create" }) as HTMLButtonElement;
    expect(role.value).toBe("");
    expect(role.options[0].text).toBe("Choose a role");
    expect(create.disabled).toBe(true);
    expect(screen.queryByText(/Leave empty for a student/)).toBeNull();
    fireEvent.change(role, { target: { value: "teacher" } });
    expect(create.disabled).toBe(false);
    expect(screen.queryByText(/Leave empty for a student/)).toBeNull();
    fireEvent.change(role, { target: { value: "student" } });
    expect(screen.getByText(/Leave empty for a student/)).toBeTruthy();
  });

  it("keeps Link disabled until a student is chosen", async () => {
    await openDialog();
    expect((screen.getByRole("button", { name: "Link" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("shows a clear message when the server says it is a duplicate or not allowed", async () => {
    await openDialog();
    fireEvent.change(screen.getByLabelText("Student to link"), { target: { value: KID.id } });
    linkStatus = 409;
    fireEvent.click(screen.getByRole("button", { name: "Link" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("already linked"));
    linkStatus = 422;
    fireEvent.click(screen.getByRole("button", { name: "Link" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("must be a student"));
  });
});

describe("parent links in the table", () => {
  it("shows Parent of / Parent under the role and updates right after Link and Unlink", async () => {
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    await chooseFromMore("Pat Parent", "Link a child to Pat Parent");
    await screen.findByText("No child linked yet.");
    expect(screen.queryByText(/Parent of:/)).toBeNull();
    fireEvent.change(screen.getByLabelText("Student to link"), { target: { value: KID.id } });
    fireEvent.click(screen.getByRole("button", { name: "Link" }));
    expect(await screen.findByText("Parent of: Sam Student")).toBeTruthy(); // no page reload
    expect(screen.getByText("Parent: Pat Parent")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Unlink Sam Student" }));
    await waitFor(() => expect(screen.queryByText("Parent of: Sam Student")).toBeNull());
    expect(screen.queryByText("Parent: Pat Parent")).toBeNull();
  });

  it("lists several children of one parent", async () => {
    linked = [{ id: "s1", display_name: "Sam Student" }, { id: "s2", display_name: "Sue Student" }];
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    expect(await screen.findByText("Parent of: Sam Student, Sue Student")).toBeTruthy();
  });
});
