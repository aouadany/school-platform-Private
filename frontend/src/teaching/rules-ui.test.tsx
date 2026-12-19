import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import { AuthProvider } from "../auth/AuthContext";
import i18n from "../shared/i18n";
import {
  setAccessToken, type Grid, type Me, type MyTeachingCourse, type SchoolRow, type TeachingCourse, type TeachingItem,
} from "../shared/api";

// Group 7c: the Rules dialog in the builder, the student's padlock and reasons, the teacher's grid and overrides.

const school = (roles: string[]): SchoolRow => ({
  id: "sa", name: "School A", slug: null, active: true, arabic_enabled: true, brand_color: null, assets: [], my_roles: roles,
});
function me(roles: string[]): Me {
  return {
    id: "u1", email: "t@example.test", role: "user", school_roles: roles, schools: [school(roles)], display_name: "Tia Teacher",
    first_name: "Tia", last_name: "Teacher", username: null, email_unverified: false, must_change_password: false,
  };
}
function json(status: number, body: unknown): Response {
  return new Response(status === 204 ? null : JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const S = "/api/schools/sa";
const T = `${S}/teaching/courses/c1`;
const item = (over: Partial<TeachingItem>): TeachingItem => ({
  id: "i1", section_id: "s1", kind: "page", title: "Reading", state: "published", available_from: null, available_until: null,
  language: "en", completion_rule: "viewed", conditions: {}, hide_when_locked: false, ...over,
});
const COURSE: TeachingCourse = {
  id: "c1", title: "Forces", description: null, language: "en", state: "published", ever_published: true, author_id: "u1",
  author_name: "Tia Teacher", updated_at: "2026-12-18T10:00:00Z", can_edit: true, can_manage: true, editors: [],
  audience_names: {},
  sections: [{ id: "s1", title: "Week 1", state: "published", available_from: null, available_until: null, in_order: false, conditions: {},
    items: [item({}), item({ id: "i2", kind: "link", title: "Simulation", url: "https://example.org/sim", language: null })] }],
};
const GRID: Grid = {
  classes: [{ id: "k1", name: "7A", archived: false }], class_id: "k1", can_override: true,
  items: [{ id: "i1", title: "Reading", kind: "page", section_title: "Week 1", completion_rule: "viewed" },
    { id: "i2", title: "Simulation", kind: "link", section_title: "Week 1", completion_rule: "viewed" }],
  groups: [{ id: "g1", name: "Group A", member_ids: ["st1"] }],
  students: [
    { id: "st1", display_name: "Sam Stone", done: 1, counted: 2, cells: {
      i1: { status: "complete", locked: false, reasons: [], override: null, hidden: false },
      i2: { status: "not_started", locked: false, reasons: [], override: null, hidden: false } } },
    { id: "st2", display_name: "Lina Lake", done: 0, counted: 2, cells: {
      i1: { status: "not_started", locked: false, reasons: [], override: null, hidden: false },
      i2: { status: "not_started", locked: true, override: null, hidden: false,
        reasons: [{ code: "item", need: "complete", title: "Reading", item_id: "i1" }] } } },
  ],
};

let who: Me;
let grid: Grid;
let mine: MyTeachingCourse;
let patchAnswer: Response | null;
let calls: { method: string; url: string; body: unknown }[];

beforeEach(() => {
  setAccessToken(null);
  window.localStorage.clear();
  calls = [];
  grid = structuredClone(GRID);
  patchAnswer = null;
  mine = {
    course_id: "c1", title: "Forces", description: null, language: "en", state: "open", available_until: null,
    sections: [{ id: "s1", title: "Week 1", locked: false, reasons: [], items: [
      { id: "i1", section_id: "s1", kind: "page", title: "Reading", language: "en", viewed: true, done: false, completion_rule: "done",
        status: "started", complete: false, counted: true, locked: false, reasons: [], can_mark: true },
      { id: "i2", section_id: "s1", kind: "link", title: "Simulation", url: "https://example.org/sim", viewed: false, done: false,
        completion_rule: "viewed", status: "not_started", complete: false, counted: true, locked: true, can_mark: false,
        reasons: [{ code: "item", need: "complete", title: "Reading", item_id: "i1" }] },
      { id: "i3", section_id: "s1", kind: "page", title: "Extra", language: "en", viewed: false, done: false, completion_rule: "viewed",
        status: "not_started", complete: false, counted: true, locked: true, can_mark: false,
        reasons: [{ code: "any", of: [{ code: "item", need: "complete", title: "Reading", item_id: "i1" },
          { code: "opens", at: "2027-01-12T08:00:00Z" }] }] },
    ] }],
  };
  void i18n.changeLanguage("en");
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = typeof init?.body === "string" ? JSON.parse(init.body) : init?.body;
    calls.push({ method, url, body });
    if (url === "/api/auth/refresh") return json(200, { access_token: "t", idle_timeout_seconds: null });
    if (url === "/api/auth/me") return json(200, who);
    if (url === T) return json(200, COURSE);
    if (url === `${T}/given`) return json(200, { assignments: [], warnings: [], reached: 0 });
    if (url.startsWith(`${T}/grid`) && method === "GET") return json(200, grid);
    if (url === `${T}/grid/override`) {
      const b = body as { student_id: string; item_id: string; override: "complete" | "excused" | null };
      const cell = grid.students.find((s) => s.id === b.student_id)!.cells[b.item_id];
      Object.assign(cell, b.override === "excused" ? { status: "excused", locked: false } : {}, { override: b.override });
      return json(200, grid);
    }
    if (url.startsWith(`${T}/items/`) && method === "PATCH") return patchAnswer ?? json(200, item({}));
    if (url === `${S}/my-courses/teaching/c1`) return json(200, mine);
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

describe("the Rules dialog (7c)", () => {
  it("saves a completion rule, a condition and 'only for' a group; a loop is explained with the titles", async () => {
    who = me(["teacher"]);
    open("/courses/c1");
    fireEvent.click(await screen.findByRole("button", { name: "More for Simulation" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Rules" }));
    const dialog = await screen.findByRole("dialog", { name: "Rules: Simulation" });
    fireEvent.change(within(dialog).getByLabelText("Done when"), { target: { value: "done" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add a condition" }));
    expect((within(dialog).getByLabelText("Condition 1: wait for") as HTMLSelectElement).value).toBe("item:i1");
    fireEvent.click(await within(dialog).findByLabelText("Group A"));
    fireEvent.click(within(dialog).getByLabelText(/Hide it while it is locked/));
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await screen.findByText("The rules were saved.");
    const patch = calls.find((c) => c.method === "PATCH" && c.url === `${T}/items/i2`);
    expect(patch?.body).toEqual({
      completion_rule: "done", hide_when_locked: true,
      conditions: { op: "all", rules: [{ type: "item", item_id: "i1", need: "complete" }], only: { group_ids: ["g1"], student_ids: [] } },
    });

    patchAnswer = json(422, { detail: "loop", error_code: "condition_loop", titles: ["Reading", "Simulation"] });
    fireEvent.click(screen.getByRole("button", { name: "More for Simulation" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Rules" }));
    const again = await screen.findByRole("dialog", { name: "Rules: Simulation" });
    fireEvent.click(within(again).getByRole("button", { name: "Save" }));
    const alert = await within(again).findByRole("alert");
    expect(alert.textContent).toContain("These items would wait for each other");
    expect(within(alert).getAllByRole("listitem").map((li) => li.textContent)).toEqual(["Reading", "Simulation"]);
  });
});

describe("the student's padlock (7c)", () => {
  it("a locked item shows a padlock, the reason in words, and cannot be opened; Mark as done follows the rule", async () => {
    who = me(["student"]);
    open("/my-courses/t/c1");
    expect(await screen.findByRole("heading", { name: "Forces" })).toBeTruthy();
    expect(screen.getAllByText("Locked").length).toBe(2);
    expect(screen.getAllByText("Opens after \u201cReading\u201d is done.").length).toBe(2);  // once alone, once in "one of"
    expect(screen.getByText("Opens when one of these is met:")).toBeTruthy();
    const openSim = screen.getByRole("button", { name: "Open Simulation" }) as HTMLButtonElement;
    expect(openSim.disabled).toBe(true);
    expect(openSim.getAttribute("aria-describedby")).toBe("lock-i2");
    expect(screen.getByRole("button", { name: "Mark Reading as done" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Mark Simulation as done" })).toBeNull();
  });
});

describe("the teacher's grid (7c)", () => {
  it("shows each cell in words, why a cell is locked, and excuses a student", async () => {
    who = me(["teacher"]);
    open("/courses/c1/progress");
    expect(await screen.findByRole("heading", { name: "Students' progress" })).toBeTruthy();
    const table = await screen.findByRole("table");
    expect(within(table).getByRole("rowheader", { name: "Sam Stone" })).toBeTruthy();
    expect(within(table).getByRole("button", { name: "Sam Stone, Reading" }).textContent).toContain("Done");
    expect(within(table).getByRole("button", { name: "Lina Lake, Simulation" }).textContent).toContain("Locked");
    expect(within(table).getByText("1 of 2")).toBeTruthy();
    // the group filter
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "g1" } });
    expect(within(screen.getByRole("table")).queryByRole("rowheader", { name: "Lina Lake" })).toBeNull();
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "" } });
    fireEvent.click(within(screen.getByRole("table")).getByRole("button", { name: "Lina Lake, Simulation" }));
    const dialog = await screen.findByRole("dialog", { name: "Lina Lake: Simulation" });
    expect(within(dialog).getByText("Why it is locked for Lina Lake:")).toBeTruthy();
    expect(within(dialog).getByText("Opens after \u201cReading\u201d is done.")).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: "Excuse" }));
    await screen.findByText("The student is excused for this item.");
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ class_id: "k1", student_id: "st2", item_id: "i2", override: "excused" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Lina Lake, Simulation" }).textContent).toContain("Excused"));
  });

  it("someone who may only look gets no buttons to change results", async () => {
    who = me(["coordinator"]);
    grid = { ...structuredClone(GRID), can_override: false };
    open("/courses/c1/progress");
    fireEvent.click(await screen.findByRole("button", { name: "Lina Lake, Simulation" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryByRole("button", { name: "Excuse" })).toBeNull();
    expect(within(dialog).queryByRole("button", { name: "Mark as done" })).toBeNull();
    expect(screen.getByText(/only an editor of the course who teaches this class/)).toBeTruthy();
  });
});
