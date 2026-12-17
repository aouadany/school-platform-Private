import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import { AuthProvider } from "../auth/AuthContext";
import i18n from "../shared/i18n";
import { setAccessToken, type ContentCourseDetail, type Me, type SchoolCourse, type SchoolRow } from "../shared/api";
import { endInput, endIso, lastDay, startInput, startIso } from "./contentDates";

// Group 5b: the owner's course page (versions, grants, history) and "Our content" for school admins and teachers.

const school = (id: string, name: string, roles: string[]): SchoolRow => ({
  id, name, slug: null, active: true, arabic_enabled: false, brand_color: null, assets: [], my_roles: roles,
});
const SA = school("sa", "School A", []);
const SB = school("sb", "School B", []);

function me(role: "owner" | "user", roles: string[] = []): Me {
  const schools = role === "owner" ? [] : [school("sa", "School A", roles)];
  return {
    id: "u1", email: "u@example.test", role, school_roles: roles, schools, display_name: "Pat Test", first_name: "Pat",
    last_name: "Test", username: null, email_unverified: false, must_change_password: false,
  };
}

const V = (n: number, status: "draft" | "published" | "withdrawn") => ({
  id: `v${n}`, number: n, status, au_count: 1, size_bytes: 1024 * 1024, file_count: 3, has_scorm: false, scorm_version: null,
  warnings: [], created_at: "2026-12-09T10:00:00Z", published_at: status === "draft" ? null : "2026-12-09T10:00:00Z",
});

function course(over: Partial<ContentCourseDetail> = {}): ContentCourseDetail {
  return {
    id: "c1", cmi5_course_id: "urn:example:course:waves", title: "Waves", language: "en", subject: "Physics", grade: null,
    chapter: null, status: "active", created_at: "2026-12-09T10:00:00Z", live_schools: 1,
    versions: [V(2, "draft"), V(1, "published")],
    grants: [{
      id: "g1", school_id: "sa", school_name: "School A", school_active: true, starts_at: "2026-12-01T00:00:00Z",
      ends_at: "2027-07-01T00:00:00Z", status: "active", live: true, created_at: "2026-12-01T00:00:00Z", revoked_at: null,
      granted_by_name: "Owner", revoked_by_name: null,
      student_seats: null, teacher_seats: null, students_used: 0, students_waiting: 0, teachers_used: 0,
    }],
    events: [
      { action: "granted", created_at: "2026-12-10T09:00:00Z", actor_name: "Owner", school_name: "School A", version_number: null },
      { action: "published", created_at: "2026-12-09T10:00:00Z", actor_name: "Owner", school_name: null, version_number: 1 },
    ],
    ...over,
  };
}

const OURS: SchoolCourse[] = [{
  id: "c1", title: "Waves", language: "en", subject: "Physics", grade: "G11", chapter: "13", version_number: 1, au_count: 1,
  available_from: "2026-12-01T00:00:00Z", available_until: "2027-07-01T00:00:00Z",
  student_seats: null, teacher_seats: null, students_used: 0, students_waiting: 0, teachers_used: 0,
}];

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
    if (url === "/api/admin/schools") return json(200, [SA, SB]);
    if (url === "/api/admin/content/courses/c1") return json(200, course());
    if (url.startsWith("/api/admin/content/")) return json(200, course());
    if (url === "/api/schools/sa/content") return json(200, OURS);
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
const day = (d: string | Date) => new Date(d).toLocaleDateString("en");

describe("contentDates: whole days for people, exact times for the server", () => {
  it("an end date means 'through that day' and reads back as the same day", () => {
    expect(endInput(endIso("2027-06-30"))).toBe("2027-06-30");
    expect(startInput(startIso("2026-12-16"))).toBe("2026-12-16");
    expect(new Date(endIso("2027-06-30")).getTime() - new Date(startIso("2027-06-30")).getTime()).toBeGreaterThanOrEqual(23 * 3600 * 1000);
    expect(lastDay(endIso("2027-06-30")).getDate()).toBe(30);
  });
});

describe("owner: one course", () => {
  it("shows versions, schools and history in words", async () => {
    who = me("owner");
    open("/admin/content/c1");
    expect(await screen.findByRole("heading", { level: 1, name: /Waves/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Publish version 2" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Withdraw version 1" })).toBeTruthy();
    const row = screen.getByRole("cell", { name: "School A" }).closest("tr")!;
    expect(within(row).getByText("Available now")).toBeTruthy();
    expect(within(row).getByText(day(lastDay("2027-07-01T00:00:00Z")))).toBeTruthy();
    expect(screen.getByText("Granted to School A")).toBeTruthy();
    expect(screen.getByText("Version 1 published")).toBeTruthy();
  });

  it("saves the title and tags", async () => {
    who = me("owner");
    open("/admin/content/c1");
    const grade = await screen.findByLabelText("Grade");
    fireEvent.change(grade, { target: { value: "G11" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText("Saved.");
    expect(sent("PATCH", "/api/admin/content/courses/c1")[0].body).toEqual({ title: "Waves", subject: "Physics", grade: "G11", chapter: "" });
  });

  it("publishing a version asks first, says how many schools it reaches, then publishes", async () => {
    who = me("owner");
    open("/admin/content/c1");
    fireEvent.click(await screen.findByRole("button", { name: "Publish version 2" }));
    const d = await screen.findByRole("dialog", { name: "Publish version 2" });
    expect(d.textContent).toContain("1 school uses this course now");
    expect(sent("POST", "/publish")).toHaveLength(0);
    fireEvent.click(within(d).getAllByRole("button", { name: "Publish version 2" })[0]);
    await screen.findByText("Version 2 is published.");
    expect(sent("POST", "/api/admin/content/versions/v2/publish")).toHaveLength(1);
  });

  it("grants to a school not yet granted, with whole-day dates", async () => {
    who = me("owner");
    open("/admin/content/c1");
    fireEvent.click(await screen.findByRole("button", { name: "Grant to a school" }));
    const d = await screen.findByRole("dialog", { name: "Grant to a school" });
    const select = within(d).getByLabelText("School") as HTMLSelectElement;
    await waitFor(() => expect(within(select).queryByRole("option", { name: "School B" })).toBeTruthy());
    expect(within(select).queryByRole("option", { name: "School A" })).toBeNull(); // already has it
    fireEvent.change(select, { target: { value: "sb" } });
    fireEvent.change(within(d).getByLabelText("First day"), { target: { value: "2027-01-10" } });
    fireEvent.change(within(d).getByLabelText("Last day (optional)"), { target: { value: "2027-01-09" } });
    fireEvent.click(within(d).getByRole("button", { name: "Grant" }));
    expect(await within(d).findByRole("alert")).toBeTruthy();
    expect(sent("POST", "/grants")).toHaveLength(0);
    fireEvent.change(within(d).getByLabelText("Last day (optional)"), { target: { value: "2027-06-30" } });
    fireEvent.click(within(d).getByRole("button", { name: "Grant" }));
    await screen.findByText("The course is granted.");
    expect(sent("POST", "/api/admin/content/courses/c1/grants")[0].body).toEqual({
      school_id: "sb", starts_at: startIso("2027-01-10"), ends_at: endIso("2027-06-30"), student_seats: null, teacher_seats: null,
    });
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("a refusal from the server stays in the dialog, in words", async () => {
    who = me("owner");
    answer = (m, u) => (m === "POST" && u.endsWith("/grants") ? json(409, { detail: "x", error_code: "grant_exists" }) : null);
    open("/admin/content/c1");
    fireEvent.click(await screen.findByRole("button", { name: "Grant to a school" }));
    const d = await screen.findByRole("dialog", { name: "Grant to a school" });
    const select = within(d).getByLabelText("School") as HTMLSelectElement;
    await waitFor(() => expect(within(select).queryByRole("option", { name: "School B" })).toBeTruthy());
    fireEvent.change(select, { target: { value: "sb" } });
    fireEvent.click(within(d).getByRole("button", { name: "Grant" }));
    expect((await within(d).findByRole("alert")).textContent).toMatch(/already has this course/);
  });

  it("change dates is filled with the grant's days; revoke asks first", async () => {
    who = me("owner");
    open("/admin/content/c1");
    fireEvent.click(await screen.findByRole("button", { name: "Change the dates for School A" }));
    const d = await screen.findByRole("dialog", { name: "Change the dates for School A" });
    expect((within(d).getByLabelText("First day") as HTMLInputElement).value).toBe(startInput("2026-12-01T00:00:00Z"));
    expect((within(d).getByLabelText("Last day (optional)") as HTMLInputElement).value).toBe(endInput("2027-07-01T00:00:00Z"));
    fireEvent.change(within(d).getByLabelText("Last day (optional)"), { target: { value: "" } });
    fireEvent.click(within(d).getByRole("button", { name: "Save the dates" }));
    await screen.findByText("The dates for School A are saved.");
    expect(sent("PATCH", "/api/admin/content/grants/g1")[0].body).toEqual({ starts_at: startIso(startInput("2026-12-01T00:00:00Z")), ends_at: null });

    fireEvent.click(screen.getByRole("button", { name: "Revoke the grant of School A" }));
    const r = await screen.findByRole("dialog", { name: "Revoke the grant of School A" });
    expect(r.textContent).toContain("stops seeing this course at once");
    fireEvent.click(within(r).getAllByRole("button", { name: "Revoke the grant of School A" })[0]);
    await screen.findByText("The grant of School A is revoked.");
    expect(sent("POST", "/api/admin/content/grants/g1/revoke")).toHaveLength(1);
  });

  it("a retired course says so and cannot be granted", async () => {
    who = me("owner");
    answer = (m, u) => (u === "/api/admin/content/courses/c1" && m === "GET" ? json(200, course({ status: "retired" })) : null);
    open("/admin/content/c1");
    expect(await screen.findByRole("button", { name: "Make it active again" })).toBeTruthy();
    expect((screen.getByRole("button", { name: "Grant to a school" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("is French", async () => {
    who = me("owner");
    await i18n.changeLanguage("fr");
    open("/admin/content/c1");
    expect(await screen.findByRole("button", { name: "Attribuer à un établissement" })).toBeTruthy();
    expect(screen.getByText("Disponible")).toBeTruthy();
    expect(screen.getByText("Attribué à School A")).toBeTruthy();
  });

  it("only the owner reaches the course page", async () => {
    who = me("user", ["school_admin"]);
    open("/admin/content/c1");
    expect(await screen.findByText("Not allowed")).toBeTruthy();
    expect(sent("GET", "/api/admin/content/")).toHaveLength(0);
  });
});

describe("Our content", () => {
  it("a teacher sees the live courses of the school with their last day", async () => {
    who = me("user", ["teacher"]);
    open("/");
    fireEvent.click(await screen.findByRole("link", { name: "Our content" }));
    expect(await screen.findByRole("cell", { name: "Waves" })).toBeTruthy();
    expect(screen.getByText("Physics · G11 · 13")).toBeTruthy();
    expect(screen.getByText(`Until ${day(lastDay("2027-07-01T00:00:00Z"))}`)).toBeTruthy();
    // one read of the course list (6a adds a separate read of the person's own tests)
    expect(sent("GET", "/api/schools/sa/content").filter((c) => c.url.endsWith("/content"))).toHaveLength(1);
  });

  it("says when there is nothing", async () => {
    who = me("user", ["school_admin"]);
    answer = (_m, u) => (u === "/api/schools/sa/content" ? json(200, []) : null);
    open("/our-content");
    expect(await screen.findByText("Your school has no course yet.")).toBeTruthy();
  });

  it("coordinators and students have no link and are not allowed", async () => {
    for (const roles of [["coordinator"], ["student"]]) {
      who = me("user", roles);
      const view = open("/our-content");
      expect(await screen.findByText("Not allowed")).toBeTruthy();
      expect(screen.queryByRole("link", { name: "Our content" })).toBeNull();
      expect(sent("GET", "/content")).toHaveLength(0);
      view.unmount();
    }
  });
});

const LINK = (position = 1, aus = [{ position: 1, title: "Lesson one" }]) => ({
  url: `http://127.0.0.1:8100/launch?t=tok${position}`, expires_in: 60, position, au_title: aus[position - 1].title,
  version_number: 1, aus,
});

describe("A server failure on the course page", () => {
  it("says something went wrong, not that the package could not be checked", async () => {
    who = me("owner");
    answer = (m, u) => (m === "GET" && u === "/api/admin/content/courses/c1" ? json(500, { detail: "x" }) : null);
    open("/admin/content/c1");
    expect((await screen.findByRole("alert")).textContent).toBe("Something went wrong. Try again.");
  });
});

describe("Preview (5c)", () => {
  it("a teacher opens a course in a sandboxed frame from the content server; nothing is recorded", async () => {
    who = me("user", ["teacher"]);
    answer = (m, u) => (m === "POST" && u === "/api/schools/sa/content/c1/preview" ? json(200, LINK()) : null);
    open("/our-content");
    fireEvent.click(await screen.findByRole("button", { name: "Preview Waves" }));
    const d = await screen.findByRole("dialog", { name: "Preview: Waves" });
    const frame = await within(d).findByTitle("Lesson: Lesson one");
    expect(frame.getAttribute("src")).toBe("http://127.0.0.1:8100/launch?t=tok1");
    expect(frame.getAttribute("sandbox")).toBe("allow-scripts allow-same-origin");
    expect(frame.getAttribute("referrerpolicy")).toBe("no-referrer");
    expect(d.textContent).toContain("Preview: nothing is recorded.");
    expect(within(d).queryByLabelText("Activity")).toBeNull(); // one activity: no choice
    fireEvent.click(within(d).getAllByRole("button", { name: "Close" })[0]);
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("a course with several activities offers a choice; each choice asks for a new link", async () => {
    who = me("user", ["school_admin"]);
    const aus = [{ position: 1, title: "Lesson one" }, { position: 2, title: "Quiz" }];
    answer = (m, u) => {
      if (m !== "POST") return null;
      if (u === "/api/schools/sa/content/c1/preview") return json(200, LINK(1, aus));
      if (u === "/api/schools/sa/content/c1/preview?au=2") return json(200, LINK(2, aus));
      return null;
    };
    open("/our-content");
    fireEvent.click(await screen.findByRole("button", { name: "Preview Waves" }));
    const d = await screen.findByRole("dialog", { name: "Preview: Waves" });
    fireEvent.change(await within(d).findByLabelText("Activity"), { target: { value: "2" } });
    const frame = await within(d).findByTitle("Lesson: Quiz");
    expect(frame.getAttribute("src")).toBe("http://127.0.0.1:8100/launch?t=tok2");
  });

  it("a refusal is said in words and no frame is shown", async () => {
    who = me("user", ["teacher"]);
    answer = (m, u) => (m === "POST" && u.endsWith("/preview") ? json(403, { detail: "x", error_code: "school_off" }) : null);
    open("/our-content");
    fireEvent.click(await screen.findByRole("button", { name: "Preview Waves" }));
    const d = await screen.findByRole("dialog", { name: "Preview: Waves" });
    expect((await within(d).findByRole("alert")).textContent).toBe("This school is turned off, so its courses cannot be opened.");
    expect(d.querySelector("iframe")).toBeNull();
  });

  it("the owner previews any version from the course page (a draft too)", async () => {
    who = me("owner");
    answer = (m, u) => (m === "POST" && u === "/api/admin/content/versions/v2/preview" ? json(200, LINK()) : null);
    open("/admin/content/c1");
    fireEvent.click(await screen.findByRole("button", { name: "Preview version 2" }));
    const d = await screen.findByRole("dialog", { name: "Preview: Waves · Version 2" });
    expect(await within(d).findByTitle("Lesson: Lesson one")).toBeTruthy();
  });

  it("is French", async () => {
    who = me("user", ["teacher"]);
    await i18n.changeLanguage("fr");
    answer = (m, u) => (m === "POST" && u.endsWith("/preview") ? json(200, LINK()) : null);
    open("/our-content");
    fireEvent.click(await screen.findByRole("button", { name: "Aperçu de Waves" }));
    const d = await screen.findByRole("dialog", { name: "Aperçu : Waves" });
    expect(d.textContent).toContain("Aperçu : rien n'est enregistré.");
  });
});
