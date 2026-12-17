import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import { AuthProvider } from "../auth/AuthContext";
import i18n from "../shared/i18n";
import { setAccessToken, type ContentCourseDetail, type Me, type MyTest, type SchoolCourse, type SchoolRow } from "../shared/api";

// Group 6a: tracked test launches, "your test", start again, and the owner's list of refused records.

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
let myTests: MyTest[];
let calls: { method: string; url: string; body: unknown }[];
let answer: (method: string, url: string) => Response | null;

beforeEach(() => {
  setAccessToken(null);
  window.localStorage.clear();
  calls = [];
  myTests = [];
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
    if (url === "/api/admin/content/courses/c1/my-test") return json(200, null);
    if (url === "/api/admin/content/courses/c1/refusals") return json(200, []);
    if (url === "/api/schools/sa/content") return json(200, OURS);
    if (url === "/api/schools/sa/content/my-tests") return json(200, myTests);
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



const sent = (method: string, url: string) => calls.filter((c) => c.method === method && c.url === url);
const CONTENT = "http://127.0.0.1:8100";
const LINK = { url: `${CONTENT}/launch?t=tok`, expires_in: 60, position: 1, au_title: "Lesson one", version_number: 1,
  aus: [{ position: 1, title: "Lesson one" }] };
const DONE: MyTest = { course_id: "c1", started_at: "2026-12-17T09:00:00Z", status: "completed", aus_satisfied: 1, aus_counted: 1,
  seconds_spent: 780, last_at: "2026-12-17T09:13:00Z" };

describe("Tracked test (6a) in Our content", () => {
  it("opens a recorded test; the lesson's end closes the dialog and the row shows the person's own result", async () => {
    who = me("user", ["school_admin"]);
    answer = (m, u) => (m === "POST" && u === "/api/schools/sa/content/c1/test-launch" ? json(200, LINK) : null);
    open("/our-content");
    expect(await screen.findByText("No tracked test yet.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Tracked test of Waves" }));
    const d = await screen.findByRole("dialog", { name: "Tracked test: Waves" });
    expect(d.textContent).toContain("everything the lesson sends is recorded, marked as a test");
    expect((await within(d).findByTitle("Lesson: Lesson one")).getAttribute("sandbox")).toBe("allow-scripts allow-same-origin");
    // a message from another origin is ignored
    window.dispatchEvent(new MessageEvent("message", { origin: "http://evil.test", data: { type: "sp-lesson-done" } }));
    expect(screen.getByRole("dialog")).toBeTruthy();
    myTests = [DONE];
    window.dispatchEvent(new MessageEvent("message", { origin: CONTENT, data: { type: "sp-lesson-done" } }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(await screen.findByText("Completed")).toBeTruthy();
    expect(screen.getByText("Your test · 1 of 1 done · 13 min")).toBeTruthy();
  });

  it("start my test again keeps nothing on screen and says the old test is kept", async () => {
    who = me("user", ["teacher"]);
    myTests = [DONE];
    answer = (m, u) => {
      if (m === "POST" && u === "/api/schools/sa/content/c1/my-test/restart") {
        myTests = [];
        return new Response(null, { status: 204 });
      }
      return null;
    };
    open("/our-content");
    fireEvent.click(await screen.findByRole("button", { name: "Start my test of Waves again" }));
    expect(await screen.findByText("Your test starts from zero next time. The old one is kept.")).toBeTruthy();
    expect(await screen.findByText("No tracked test yet.")).toBeTruthy();
    expect(sent("POST", "/api/schools/sa/content/c1/my-test/restart")).toHaveLength(1);
  });

  it("says in words when recording is not available", async () => {
    who = me("user", ["school_admin"]);
    answer = (m, u) => (m === "POST" && u.endsWith("/test-launch") ? json(503, { detail: "x", error_code: "tracking_unavailable" }) : null);
    open("/our-content");
    fireEvent.click(await screen.findByRole("button", { name: "Tracked test of Waves" }));
    const d = await screen.findByRole("dialog", { name: "Tracked test: Waves" });
    expect((await within(d).findByRole("alert")).textContent).toContain("Recording is not available right now");
    expect(d.querySelector("iframe")).toBeNull();
  });

  it("is French", async () => {
    who = me("user", ["teacher"]);
    await i18n.changeLanguage("fr");
    open("/our-content");
    expect(await screen.findByRole("button", { name: "Test suivi de Waves" })).toBeTruthy();
    expect(screen.getByText("Pas encore de test suivi.")).toBeTruthy();
  });
});

describe("Tracked test (6a) on the owner's course page", () => {
  it("tests any version, shows the owner's own test and the refused records in plain words", async () => {
    who = me("owner");
    answer = (m, u) => {
      if (m === "POST" && u === "/api/admin/content/versions/v2/test-launch") return json(200, LINK);
      if (u === "/api/admin/content/courses/c1/my-test") return json(200, { ...DONE, status: "in_progress", aus_satisfied: 0 });
      if (u === "/api/admin/content/courses/c1/refusals") {
        return json(200, [{ version_number: 1, au_title: "Lesson one", rule: "second_completed", count: 3,
          first_seen_at: "2026-12-17T09:00:00Z", last_seen_at: "2026-12-17T09:10:00Z" }]);
      }
      return null;
    };
    open("/admin/content/c1");
    expect(await screen.findByText("In progress")).toBeTruthy();
    const table = (await screen.findByText("Said completed a second time")).closest("table")!;
    expect(within(table).getByText("3")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Tracked test of version 2" }));
    const d = await screen.findByRole("dialog", { name: "Tracked test: Waves · Version 2" });
    expect(await within(d).findByTitle("Lesson: Lesson one")).toBeTruthy();
    expect(sent("POST", "/api/admin/content/versions/v2/test-launch")).toHaveLength(1);
  });

  it("says when nothing was refused", async () => {
    who = me("owner");
    open("/admin/content/c1");
    expect(await screen.findByText("Nothing refused.")).toBeTruthy();
  });
});
