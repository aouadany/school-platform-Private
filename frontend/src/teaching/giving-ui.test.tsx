import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import { AuthProvider } from "../auth/AuthContext";
import i18n from "../shared/i18n";
import {
  setAccessToken, type Assignment, type ClassGroup, type Given, type Me, type MyTeachingCourse, type SchoolRow, type TeachingCourse,
} from "../shared/api";

// Group 7b: groups on the class page, "Given to" on the course page, the student's teacher courses and course page.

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
const ROSTER = [
  { id: "st1", display_name: "Sam Stone", email: null, username: "sam", can_reset: false },
  { id: "st2", display_name: "Lina Lake", email: null, username: "lina", can_reset: false },
];
const CLASS = { id: "k1", name: "7A", grade: null, subject: null, archived: false, teachers: [], student_count: 2, can_edit: true,
  pending_count: 0, students: ROSTER, licensed_for: [] };
const group = (over: Partial<ClassGroup> = {}): ClassGroup => ({
  id: "g1", name: "Group A", visible_to_members: false, archived: false, members: [{ id: "st1", display_name: "Sam Stone" }],
  can_edit: true, ...over,
});
const COURSE: TeachingCourse = {
  id: "c1", title: "Forces", description: null, language: "en", state: "published", ever_published: true, author_id: "u1",
  author_name: "Tia Teacher", updated_at: "2026-12-18T10:00:00Z", can_edit: true, can_manage: true, editors: [], sections: [],
};
const row = (over: Partial<Assignment> = {}): Assignment => ({
  id: "a1", class_id: "k1", class_name: "7A", class_archived: false, target: "group", group_id: "g1", group_name: "Group A",
  group_archived: false, student_id: null, student_name: null, available_from: null, available_until: "2027-01-10T08:00:00Z",
  after_until: "read_only", state: "open", can_change: true, ...over,
});

let who: Me;
let groups: ClassGroup[];
let given: Given;
let mine: MyTeachingCourse;
let cls: typeof CLASS;
let calls: { method: string; url: string; body: unknown }[];

beforeEach(() => {
  setAccessToken(null);
  window.localStorage.clear();
  calls = [];
  groups = [group()];
  cls = CLASS;
  given = { assignments: [], warnings: [], reached: 0 };
  mine = {
    course_id: "c1", title: "Forces", description: null, language: "en", state: "open", available_until: null,
    sections: [{ id: "s1", title: "Start", items: [
      { id: "i1", section_id: "s1", kind: "page", title: "Reading", language: "en", viewed: true, done: false },
      { id: "i2", section_id: "s1", kind: "link", title: "Simulation", url: "https://example.org/sim", viewed: false, done: false },
      { id: "i3", section_id: "s1", kind: "lesson", title: "Lesson", viewed: false, done: false,
        lesson: { course_title: "Waves", au_title: "One", available: true, licensed: false, status: "not_started" } },
    ] }],
  };
  void i18n.changeLanguage("en");
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = typeof init?.body === "string" ? JSON.parse(init.body) : init?.body;
    calls.push({ method, url, body });
    if (url === "/api/auth/refresh") return json(200, { access_token: "t", idle_timeout_seconds: null });
    if (url === "/api/auth/me") return json(200, who);
    if (url.startsWith(`${S}/classes/k1/groups`)) {
      if (method === "POST" && url.includes("/split")) {
        groups = [group({ id: "g2", name: "Group 1" }), group({ id: "g3", name: "Group 2", members: [] })];
      } else if (method === "POST") groups = [...groups, group({ id: "g9", name: (body as { name: string }).name, members: [] })];
      return json(method === "POST" ? 201 : 200, groups);
    }
    if (url === `${S}/classes/k1`) return json(200, cls);
    if (url === `${S}/classes`) return json(200, [CLASS]);
    if (url === `${S}/teaching/courses/c1`) return json(200, COURSE);
    if (url === `${S}/teaching/courses/c1/give-classes`) return json(200, [{ id: "k1", name: "7A" }]);
    if (url === `${S}/teaching/courses/c1/given` && method === "POST") {
      given = { ...given, assignments: [row()] };
      return json(200, given);
    }
    if (url === `${S}/teaching/courses/c1/given/a1` && method === "DELETE") return json(200, (given = { ...given, assignments: [] }));
    if (url === `${S}/teaching/courses/c1/given`) return json(200, given);
    if (url === `${S}/my-courses`) return json(200, []);
    if (url === `${S}/my-courses/teaching`) {
      return json(200, [
        { course_id: "c1", title: "Forces", description: null, language: "en", state: "open", available_from: null, available_until: null,
          items_done: 1, items_counted: 2 },
        { course_id: "c2", title: "Energy", description: null, language: "en", state: "upcoming",
          available_from: "2027-02-01T08:00:00Z", available_until: null, items_done: 0, items_counted: 0 },
      ]);
    }
    if (url === `${S}/my-courses/teaching/c1`) return json(200, mine);
    if (url === `${S}/my-courses/teaching/c1/items/i1/done`) {
      mine.sections[0].items[0] = { ...mine.sections[0].items[0], done: true };
      return json(200, mine);
    }
    if (url === `${S}/my-courses/teaching/c1/items/i2/viewed`) return json(204, null);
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

describe("groups on the class page (7b)", () => {
  it("lists the groups; a new group is made from ticked students; split at random sends the number", async () => {
    who = me(["teacher"]);
    open("/classes/k1");
    expect(await screen.findByRole("heading", { name: "Groups" })).toBeTruthy();
    expect(await screen.findByText("Group A")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "New group" }));
    let dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Group name"), { target: { value: "Team red" } });
    fireEvent.click(within(dialog).getByLabelText("Lina Lake"));
    fireEvent.click(within(dialog).getByLabelText("Show the group's name to its students"));
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await screen.findByText("Team red");
    const post = calls.find((c) => c.method === "POST" && c.url === `${S}/classes/k1/groups`);
    expect(post?.body).toEqual({ name: "Team red", student_ids: ["st2"], visible_to_members: true });
    fireEvent.click(screen.getByRole("button", { name: "Split at random" }));
    dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Make the groups" }));
    await screen.findByText("Group 2");
    expect(calls.find((c) => c.url.endsWith("/groups/split"))?.body).toEqual({ count: 2, prefix: "Group" });
  });

  it("a coordinator sees the groups without the buttons", async () => {
    who = me(["coordinator"]);
    groups = [group({ can_edit: false })];
    cls = { ...CLASS, can_edit: false };
    open("/classes/k1");
    expect(await screen.findByText("Group A")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "New group" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Actions for the group Group A" })).toBeNull();
  });
});

describe("Given to on the course page (7b)", () => {
  it("gives the course to a group and a student; nothing chosen is refused before sending", async () => {
    who = me(["teacher"]);
    open("/courses/c1");
    expect(await screen.findByText("Not given to anyone yet.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Give to a class" }));
    const dialog = await screen.findByRole("dialog");
    await within(dialog).findByLabelText("Class");
    fireEvent.click(within(dialog).getByLabelText(/The whole class/));
    fireEvent.click(within(dialog).getByRole("button", { name: "Give the course" }));
    expect(await within(dialog).findByRole("alert")).toHaveProperty("textContent", "Choose the whole class, or at least one group or student.");
    expect(calls.some((c) => c.method === "POST" && c.url.endsWith("/given"))).toBe(false);
    fireEvent.click(await within(dialog).findByLabelText(/Group A/));
    fireEvent.click(await within(dialog).findByLabelText("Lina Lake"));
    fireEvent.click(within(dialog).getByRole("button", { name: "Give the course" }));
    await screen.findByText("The course was given.");
    const post = calls.find((c) => c.method === "POST" && c.url.endsWith("/given"));
    expect(post?.body).toEqual({ class_id: "k1", whole_class: false, group_ids: ["g1"], student_ids: ["st2"], available_from: null,
      available_until: null, after_until: "read_only" });
    expect(screen.getByText("Group: Group A")).toBeTruthy();
    expect(screen.getByText("Open")).toBeTruthy();
  });

  it("shows the licence warning in words, and Take back asks first", async () => {
    who = me(["teacher"]);
    given = { assignments: [row()], warnings: [{ content_course_id: "w1", title: "Waves", missing: 12, total: 25 }], reached: 25 };
    open("/courses/c1");
    expect(await screen.findByText(/12 of 25 students have no licence for Waves/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Actions for 7A, Group: Group A" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Take back" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/will no longer get this course/)).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: "Yes, take it back" }));
    await screen.findByText("Taken back.");
    expect(calls.some((c) => c.method === "DELETE" && c.url.endsWith("/given/a1"))).toBe(true);
  });
});

describe("the student's side (7b)", () => {
  it("My courses lists the teachers' courses; one that opens later has no link", async () => {
    who = me(["student"]);
    open("/my-courses");
    expect(await screen.findByRole("heading", { name: "From your teachers" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Open the course Forces" })).toBeTruthy();
    expect(screen.getByText("1 of 2 done")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Open the course Energy" })).toBeNull();
    expect(screen.getByText(/Available from/)).toBeTruthy();
  });

  it("the course page: status in words, Mark as done, a link records the visit, a lesson without a licence cannot open", async () => {
    who = me(["student"]);
    open("/my-courses/t/c1");
    expect(await screen.findByRole("heading", { name: "Forces" })).toBeTruthy();
    expect(screen.getByText("Opened")).toBeTruthy();
    expect(screen.getAllByText("Not opened").length).toBe(1);
    expect((screen.getByRole("button", { name: "Open Lesson" }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText("You have no place for this lesson yet.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Mark Lesson as done" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Mark Reading as done" }));
    await screen.findByText("\"Reading\" is marked as done.");
    expect(screen.getByText("Done")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Mark Reading as done" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Open Simulation" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryByText(/nothing is recorded/i)).toBeNull();
    const a = within(dialog).getByRole("link", { name: "Open the link in a new tab" });
    expect(a.getAttribute("rel")).toBe("noopener noreferrer");
    fireEvent.click(a);
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.url.endsWith("/items/i2/viewed"))).toBe(true));
  });

  it("read only after the closing date: a note, and no Mark as done", async () => {
    who = me(["student"]);
    mine = { ...mine, state: "read_only" };
    open("/my-courses/t/c1");
    expect(await screen.findByText(/This course is closed: you can still read it/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Mark Reading as done" })).toBeNull();
  });
});
