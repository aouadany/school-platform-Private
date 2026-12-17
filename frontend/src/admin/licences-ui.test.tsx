import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import { AuthProvider } from "../auth/AuthContext";
import i18n from "../shared/i18n";
import {
  setAccessToken, type ContentCourseDetail, type ContentGrant, type CourseLicences, type Licence, type LicenceNotice, type Me,
  type SchoolCourse, type SchoolRow,
} from "../shared/api";

// Group 5d: seats for the owner (numbers only) and licences for the school admin.

const school = (id: string, name: string, roles: string[]): SchoolRow => ({
  id, name, slug: null, active: true, arabic_enabled: false, brand_color: null, assets: [], my_roles: roles,
});

function me(role: "owner" | "user", roles: string[] = []): Me {
  const schools = role === "owner" ? [] : [school("sa", "School A", roles)];
  return {
    id: "u1", email: "u@example.test", role, school_roles: roles, schools, display_name: "Pat Test", first_name: "Pat",
    last_name: "Test", username: null, email_unverified: false, must_change_password: false,
  };
}

const GRANT = (over: Partial<ContentGrant> = {}): ContentGrant => ({
  id: "g1", school_id: "sa", school_name: "School A", school_active: true, starts_at: "2026-12-01T00:00:00Z",
  ends_at: null, status: "active", live: true, created_at: "2026-12-01T00:00:00Z", revoked_at: null,
  granted_by_name: "Owner", revoked_by_name: null,
  student_seats: 30, teacher_seats: null, students_used: 12, students_waiting: 2, teachers_used: 1, ...over,
});

function course(over: Partial<ContentGrant> = {}): ContentCourseDetail {
  return {
    id: "c1", cmi5_course_id: "urn:example:course:waves", title: "Waves", language: "en", subject: null, grade: null,
    chapter: null, status: "active", created_at: "2026-12-09T10:00:00Z", live_schools: 1, versions: [],
    grants: [GRANT(over)],
    events: [{ action: "seats_changed", created_at: "2026-12-10T09:00:00Z", actor_name: "Owner", school_name: "School A", version_number: null }],
  };
}

const OURS: SchoolCourse[] = [{
  id: "c1", title: "Waves", language: "en", subject: null, grade: null, chapter: null, version_number: 1, au_count: 1,
  available_from: "2026-12-01T00:00:00Z", available_until: null,
  student_seats: 30, teacher_seats: 2, students_used: 30, students_waiting: 1, teachers_used: 1,
}];

const NOTICE: LicenceNotice = {
  id: "n1", course_id: "c1", course_title: "Waves", student_count: 2, teacher_count: 0, created_at: "2026-12-15T10:00:00Z",
  names: ["Ann Kid", "Ben Kid"],
};

const L = (over: Partial<Licence>): Licence => ({
  id: "l1", user_id: "k1", name: "Kai Kid", role: "student", source: "person", class_name: null, state: "live",
  created_at: "2026-12-10T10:00:00Z", started_at: "2026-12-10T10:00:00Z", ended_at: null, ended_reason: null, waiting_position: null,
  ...over,
});

function licences(over: Partial<CourseLicences> = {}): CourseLicences {
  return {
    course_id: "c1", title: "Waves", grant_live: true, student_seats: 2, teacher_seats: null, students_used: 2,
    students_waiting: 1, teachers_used: 1,
    people: [
      L({}),
      L({ id: "l2", user_id: "k2", name: "Kim Kid", source: "class", class_name: "Year 7A" }),
      L({ id: "l3", user_id: "k3", name: "Kit Kid", source: "class", class_name: "Year 7A", state: "waiting", started_at: null, waiting_position: 1 }),
      L({ id: "l4", user_id: "t1", name: "Tom Teacher", role: "teacher" }),
    ],
    ended: [L({ id: "l9", user_id: "k8", name: "Old Kid", state: "ended", ended_at: "2026-12-12T10:00:00Z", ended_reason: "left_class", class_name: "Year 6B" })],
    classes: [{ id: "cl1", class_id: "y7a", class_name: "Year 7A", started_at: "2026-12-10T10:00:00Z", students: 2 }],
    notices: [],
    ...over,
  };
}

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

let who: Me;
let calls: { method: string; url: string; body: unknown }[];
let answer: (method: string, url: string) => Response | null;

beforeEach(() => {
  setAccessToken(null);
  window.localStorage.clear();
  calls = [];
  answer = () => null;
  void i18n.changeLanguage("en");
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    calls.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    const special = answer(method, url);
    if (special) return special;
    if (url === "/api/auth/refresh") return json(200, { access_token: "t", idle_timeout_seconds: null });
    if (url === "/api/auth/me") return json(200, who);
    if (url === "/api/admin/schools") return json(200, [school("sa", "School A", []), school("sb", "School B", [])]);
    if (url.startsWith("/api/admin/content/")) return json(200, course());
    if (url === "/api/schools/sa/content") return json(200, OURS);
    if (url === "/api/schools/sa/licence-notices") return json(200, []);
    if (url === "/api/schools/sa/content/c1/licences") return json(200, licences());
    if (url.startsWith("/api/schools/sa/users?")) {
      return json(200, [
        { id: "k5", display_name: "Kay Kid", username: "kay.kid", active: true },
        { id: "k1", display_name: "Kai Kid", username: "kai.kid", active: true },
        { id: "k6", display_name: "Off Kid", username: "off.kid", active: false },
      ]);
    }
    if (url.startsWith("/api/schools/sa/classes")) {
      return json(200, [
        { id: "y7a", name: "Year 7A", grade: null, subject: null, archived: false, teachers: [], student_count: 2, can_edit: true },
        { id: "y7b", name: "Year 7B", grade: null, subject: null, archived: false, teachers: [], student_count: 1, can_edit: true },
        { id: "y6", name: "Year 6", grade: null, subject: null, archived: true, teachers: [], student_count: 0, can_edit: true },
      ]);
    }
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

const sent = (method: string, part: string) => calls.filter((c) => c.method === method && c.url.includes(part));

describe("owner: seats on the course page (numbers only)", () => {
  it("shows used / bought and the waiting line for each school", async () => {
    who = me("owner");
    open("/admin/content/c1");
    const row = (await screen.findByRole("cell", { name: "School A" })).closest("tr")!;
    expect(within(row).getByText("Students: 12 / 30")).toBeTruthy();
    expect(within(row).getByText("2 waiting")).toBeTruthy();
    expect(within(row).getByText("Teachers: 1 (unlimited)")).toBeTruthy();
    expect(screen.getByText("Seats changed for School A")).toBeTruthy();
  });

  it("grants with seats; empty means unlimited; a wrong number is refused before sending", async () => {
    who = me("owner");
    open("/admin/content/c1");
    fireEvent.click(await screen.findByRole("button", { name: "Grant to a school" }));
    const d = await screen.findByRole("dialog", { name: "Grant to a school" });
    const select = within(d).getByLabelText("School") as HTMLSelectElement;
    await waitFor(() => expect(within(select).queryByRole("option", { name: "School B" })).toBeTruthy());
    fireEvent.change(select, { target: { value: "sb" } });
    fireEvent.change(within(d).getByLabelText("Student seats"), { target: { value: "2.5" } });
    fireEvent.click(within(d).getByRole("button", { name: "Grant" }));
    expect((await within(d).findByRole("alert")).textContent).toMatch(/whole number/);
    expect(sent("POST", "/grants")).toHaveLength(0);
    fireEvent.change(within(d).getByLabelText("Student seats"), { target: { value: " 40 " } });
    fireEvent.click(within(d).getByRole("button", { name: "Grant" }));
    await screen.findByText("The course is granted.");
    const body = sent("POST", "/api/admin/content/courses/c1/grants")[0].body as Record<string, unknown>;
    expect(body.student_seats).toBe(40);
    expect(body.teacher_seats).toBeNull();
  });

  it("change seats is filled in, warns that the newest licences end, and sends the seats only", async () => {
    who = me("owner");
    open("/admin/content/c1");
    fireEvent.click(await screen.findByRole("button", { name: "Change the seats for School A" }));
    const d = await screen.findByRole("dialog", { name: "Change the seats for School A" });
    expect((within(d).getByLabelText("Student seats") as HTMLInputElement).value).toBe("30");
    expect((within(d).getByLabelText("Teacher seats") as HTMLInputElement).value).toBe("");
    expect(within(d).queryByRole("note")).toBeNull();
    fireEvent.change(within(d).getByLabelText("Student seats"), { target: { value: "10" } });
    fireEvent.change(within(d).getByLabelText("Teacher seats"), { target: { value: "0" } });
    const note = within(d).getByRole("note");
    expect(note.textContent).toContain("2 student licences will end (the newest).");
    expect(note.textContent).toContain("1 teacher licence will end (the newest).");
    expect(note.textContent).toContain("notice with their names");
    fireEvent.click(within(d).getByRole("button", { name: "Save the seats" }));
    await screen.findByText("The seats for School A are saved.");
    expect(sent("PATCH", "/api/admin/content/grants/g1")[0].body).toEqual({ student_seats: 10, teacher_seats: 0 });
  });

  it("the owner with a school chosen sees the numbers in Our content but no Licences link", async () => {
    who = me("owner");
    window.localStorage.setItem("sp-school", "sa");
    answer = (_m, u) => (u === "/api/admin/schools" ? json(200, [school("sa", "School A", [])]) : null);
    open("/our-content");
    expect(await screen.findByText("Students: 30 / 30")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Licences for Waves" })).toBeNull();
    expect(sent("GET", "/licence-notices")).toHaveLength(0);
  });
});

describe("Our content (5d)", () => {
  it("a school admin sees the seats, the notices and a Licences link; dismissing a notice removes it", async () => {
    who = me("user", ["school_admin"]);
    answer = (m, u) => {
      if (m === "GET" && u === "/api/schools/sa/licence-notices") return json(200, [NOTICE]);
      if (m === "POST" && u === "/api/schools/sa/licence-notices/n1/dismiss") return json(200, []);
      return null;
    };
    open("/our-content");
    expect(await screen.findByText("Students: 30 / 30")).toBeTruthy();
    expect(screen.getByText("1 waiting")).toBeTruthy();
    expect(screen.getByText("Teachers: 1 / 2")).toBeTruthy();
    const note = await screen.findByRole("note");
    expect(note.textContent).toContain("2 student licences ended (the newest).");
    expect(within(note).getByText("Ann Kid")).toBeTruthy();
    fireEvent.click(within(note).getByRole("button", { name: "Dismiss the notice about Waves" }));
    await waitFor(() => expect(screen.queryByRole("note")).toBeNull());
    expect(screen.getByRole("link", { name: "Licences for Waves" }).getAttribute("href")).toBe("/our-content/c1/licences");
  });

  it("a teacher sees no seats, no notices, no Licences link, and is told how to get a course", async () => {
    who = me("user", ["teacher"]);
    answer = (_m, u) => (u === "/api/schools/sa/content" ? json(200, []) : null);
    open("/our-content");
    expect(await screen.findByText(/Your school admin gives teachers a licence/)).toBeTruthy();
    expect(sent("GET", "/licence-notices")).toHaveLength(0);
  });

  it("a teacher with a course sees no seat column", async () => {
    who = me("user", ["teacher"]);
    open("/our-content");
    expect(await screen.findByRole("cell", { name: "Waves" })).toBeTruthy();
    expect(screen.queryByRole("columnheader", { name: "Seats" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Licences for Waves" })).toBeNull();
  });
});

describe("Licences page (school admin)", () => {
  it("shows the counters, who has a seat, the waiting line and where each licence comes from", async () => {
    who = me("user", ["school_admin"]);
    open("/our-content/c1/licences");
    expect(await screen.findByRole("heading", { level: 1, name: "Licences: Waves" })).toBeTruthy();
    expect(screen.getByText(/2 used of 2/)).toBeTruthy();
    expect(screen.getByText(/1 waiting/)).toBeTruthy();
    expect(screen.getByText("1 used (unlimited)")).toBeTruthy();
    const kai = screen.getByRole("cell", { name: "Kai Kid" }).closest("tr")!;
    expect(within(kai).getByText("By hand")).toBeTruthy();
    expect(within(kai).getByText("Has a seat")).toBeTruthy();
    const kit = screen.getByRole("cell", { name: "Kit Kid" }).closest("tr")!;
    expect(within(kit).getByText("With the class Year 7A")).toBeTruthy();
    expect(within(kit).getByText("Waiting, number 1")).toBeTruthy();
    expect(within(kit).queryByRole("button")).toBeNull(); // from a class: ended through the class
    expect(within(kit).getByText(/Remove the student from the class/)).toBeTruthy();
    expect(screen.queryByRole("cell", { name: "Tom Teacher" })).toBeNull(); // on the Teachers tab
  });

  it("gives a licence to a student found by name; one who has it already, or is turned off, cannot be chosen", async () => {
    who = me("user", ["school_admin"]);
    answer = (m, u) => (m === "POST" && u === "/api/schools/sa/content/c1/licences"
      ? json(200, licences({ people: [...licences().people, L({ id: "l5", user_id: "k5", name: "Kay Kid", state: "waiting", started_at: null, waiting_position: 2 })] }))
      : null);
    open("/our-content/c1/licences");
    fireEvent.change(await screen.findByLabelText("Name or username"), { target: { value: "ka" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    expect(await screen.findByText("Already has a licence")).toBeTruthy(); // Kai Kid
    expect(screen.queryByText("Off Kid")).toBeNull();
    expect(sent("GET", "/api/schools/sa/users?")[0].url).toBe("/api/schools/sa/users?q=ka&role=student");
    fireEvent.click(screen.getByRole("button", { name: "Give a licence to Kay Kid" }));
    expect(await screen.findByText("No seat is free: Kay Kid is number 2 in the waiting line.")).toBeTruthy();
    expect(sent("POST", "/content/c1/licences")[0].body).toEqual({ user_id: "k5", role: "student" });
  });

  it("ends a licence given by hand after asking", async () => {
    who = me("user", ["school_admin"]);
    answer = (m, u) => (m === "POST" && u === "/api/schools/sa/licences/l1/end" ? json(200, licences()) : null);
    open("/our-content/c1/licences");
    fireEvent.click(await screen.findByRole("button", { name: "End the licence of Kai Kid" }));
    const d = await screen.findByRole("dialog", { name: "End the licence of Kai Kid" });
    expect(d.textContent).toContain("Their history is kept.");
    expect(sent("POST", "/end")).toHaveLength(0);
    fireEvent.click(within(d).getByRole("button", { name: "End the licence" }));
    expect(await screen.findByText("The licence of Kai Kid has ended.")).toBeTruthy();
    expect(sent("POST", "/api/schools/sa/licences/l1/end")).toHaveLength(1);
  });

  it("teachers have their own tab with a teacher licence", async () => {
    who = me("user", ["school_admin"]);
    open("/our-content/c1/licences");
    fireEvent.click(await screen.findByRole("radio", { name: /Teachers/ }));
    expect(await screen.findByRole("cell", { name: "Tom Teacher" })).toBeTruthy();
    expect(screen.queryByRole("cell", { name: "Kai Kid" })).toBeNull();
    expect(screen.getByText(/only with a teacher licence/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Name or username"), { target: { value: "to" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(sent("GET", "/users?")[0].url).toBe("/api/schools/sa/users?q=to&role=teacher"));
  });

  it("licenses a whole class (archived and already licensed classes are not offered) and turns one off after asking", async () => {
    who = me("user", ["school_admin"]);
    answer = (m, u) => {
      if (m === "POST" && u === "/api/schools/sa/content/c1/class-licences") return json(200, licences());
      if (m === "POST" && u === "/api/schools/sa/class-licences/cl1/end") return json(200, licences({ classes: [] }));
      return null;
    };
    open("/our-content/c1/licences");
    fireEvent.click(await screen.findByRole("radio", { name: /Classes/ }));
    const select = (await screen.findByLabelText("Class")) as HTMLSelectElement;
    await waitFor(() => expect(within(select).queryByRole("option", { name: "Year 7B (1 student)" })).toBeTruthy());
    expect(within(select).queryByRole("option", { name: /Year 7A/ })).toBeNull();
    expect(within(select).queryByRole("option", { name: /Year 6/ })).toBeNull();
    fireEvent.change(select, { target: { value: "y7b" } });
    fireEvent.click(screen.getByRole("button", { name: "License the class" }));
    expect(await screen.findByText("The class Year 7B is licensed.")).toBeTruthy();
    expect(sent("POST", "/class-licences")[0].body).toEqual({ class_id: "y7b" });

    fireEvent.click(screen.getByRole("button", { name: "Turn off the licence of the class Year 7A" }));
    const d = await screen.findByRole("dialog", { name: "Turn off the licence of the class Year 7A" });
    expect(d.textContent).toContain("The 2 students of Year 7A lose this course");
    fireEvent.click(within(d).getByRole("button", { name: "Turn off" }));
    expect(await screen.findByText("No class is licensed.")).toBeTruthy();
  });

  it("lists the licences that ended and why", async () => {
    who = me("user", ["school_admin"]);
    open("/our-content/c1/licences");
    fireEvent.click(await screen.findByText("Ended licences (1)"));
    const row = screen.getByRole("cell", { name: "Old Kid" }).closest("tr")!;
    expect(within(row).getByText("Left the class Year 6B")).toBeTruthy();
  });

  it("says a full course in words", async () => {
    who = me("user", ["school_admin"]);
    answer = (m, u) => (m === "POST" && u.endsWith("/licences") ? json(409, { detail: "x", error_code: "no_seat_left" }) : null);
    open("/our-content/c1/licences");
    fireEvent.change(await screen.findByLabelText("Name or username"), { target: { value: "kay" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    fireEvent.click(await screen.findByRole("button", { name: "Give a licence to Kay Kid" }));
    expect((await screen.findByRole("alert")).textContent).toBe("No seat is free. End a licence or ask the platform for more seats.");
  });

  it("a teacher is not allowed and nothing is asked", async () => {
    who = me("user", ["teacher"]);
    open("/our-content/c1/licences");
    expect(await screen.findByText("Not allowed")).toBeTruthy();
    expect(sent("GET", "/licences")).toHaveLength(0);
  });

  it("is French", async () => {
    who = me("user", ["school_admin"]);
    await i18n.changeLanguage("fr");
    open("/our-content/c1/licences");
    expect(await screen.findByRole("heading", { level: 1, name: "Licences : Waves" })).toBeTruthy();
    expect(screen.getByText("En attente, numéro 1")).toBeTruthy();
    expect(screen.getAllByText("Avec la classe Year 7A")).toHaveLength(2);
  });
});
