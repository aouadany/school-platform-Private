import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import { AuthProvider } from "../auth/AuthContext";
import i18n from "../shared/i18n";
import { setAccessToken, type Me, type MyCourse, type SchoolRow } from "../shared/api";

// Group 6b: a student's "My courses", Open / Continue (a real launch), waiting / ended / not available.

const school = (roles: string[]): SchoolRow => ({
  id: "sa", name: "School A", slug: null, active: true, arabic_enabled: false, brand_color: null, assets: [], my_roles: roles,
});

function me(roles: string[]): Me {
  return {
    id: "u1", email: "s@example.test", role: "user", school_roles: roles, schools: [school(roles)], display_name: "Sam Student",
    first_name: "Sam", last_name: "Student", username: null, email_unverified: false, must_change_password: false,
  };
}

const base = (over: Partial<MyCourse>): MyCourse => ({
  course_id: "c1", title: "Waves", subject: "Physics", grade: "G11", chapter: "13", language: "en", state: "open",
  waiting_position: null, available_from: "2026-12-01T00:00:00Z", available_until: "2027-07-01T00:00:00Z",
  status: "not_started", aus_satisfied: 0, aus_counted: 1, seconds_spent: 0, last_at: null, aus: [], ...over,
});

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const CONTENT = "http://127.0.0.1:8100";
const LINK = { url: `${CONTENT}/launch?t=tok`, expires_in: 60, position: 1, au_title: "Lesson one", version_number: 3,
  aus: [{ position: 1, title: "Lesson one" }] };

let who: Me;
let courses: MyCourse[];
let calls: { method: string; url: string }[];
let answer: (method: string, url: string) => Response | null;

beforeEach(() => {
  setAccessToken(null);
  window.localStorage.clear();
  calls = [];
  courses = [];
  answer = () => null;
  void i18n.changeLanguage("en");
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    calls.push({ method, url });
    const special = answer(method, url);
    if (special) return special;
    if (url === "/api/auth/refresh") return json(200, { access_token: "t", idle_timeout_seconds: null });
    if (url === "/api/auth/me") return json(200, who);
    if (url === "/api/schools/sa/my-courses") return json(200, courses);
    if (url === "/api/schools/sa/classes") return json(200, []);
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

describe("My courses (6b)", () => {
  it("a student has the link; Open starts a real launch, and the lesson's end closes the window and shows the progress", async () => {
    who = me(["student"]);
    courses = [base({})];
    answer = (m, u) => (m === "POST" && u === "/api/schools/sa/my-courses/c1/open" ? json(200, LINK) : null);
    open("/my-courses");
    expect(await screen.findByRole("link", { name: "My courses" })).toBeTruthy();
    expect(await screen.findByRole("heading", { name: "Waves" })).toBeTruthy();
    expect(screen.getByText("Not started")).toBeTruthy();
    expect(screen.getByText("0 of 1 done · 0 min")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Open Waves" }));
    const d = await screen.findByRole("dialog", { name: "Waves" });
    expect(d.textContent).toContain("Your progress is saved as you go.");
    expect(d.textContent).not.toContain("test");
    expect(d.textContent).not.toContain("Version 3");
    expect((await within(d).findByTitle("Lesson: Lesson one")).getAttribute("sandbox")).toBe("allow-scripts allow-same-origin");
    courses = [base({ status: "completed", aus_satisfied: 1, seconds_spent: 780, last_at: "2026-12-17T09:13:00Z" })];
    window.dispatchEvent(new MessageEvent("message", { origin: "http://evil.test", data: { type: "sp-lesson-done" } }));
    expect(screen.getByRole("dialog")).toBeTruthy();
    window.dispatchEvent(new MessageEvent("message", { origin: CONTENT, data: { type: "sp-lesson-done" } }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(await screen.findByText("Completed")).toBeTruthy();
    expect(screen.getByText("1 of 1 done · 13 min")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Open Waves again" })).toBeTruthy();
  });

  it("in progress says Continue; several activities each have their own Open", async () => {
    who = me(["student"]);
    courses = [base({ status: "in_progress", aus_satisfied: 1, aus_counted: 2, aus: [
      { position: 1, title: "Lesson one", status: "completed", satisfied: true },
      { position: 2, title: "Quiz", status: "not_started", satisfied: false },
    ] })];
    answer = (m, u) => (m === "POST" && u.startsWith("/api/schools/sa/my-courses/c1/open") ? json(200, LINK) : null);
    open("/my-courses");
    expect(await screen.findByRole("button", { name: "Continue Waves" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Open Quiz" }));
    await screen.findByRole("dialog", { name: "Waves" });
    expect(calls.some((c) => c.method === "POST" && c.url === "/api/schools/sa/my-courses/c1/open?au=2")).toBe(true);
  });

  it("waiting, ended and not available say so in words and have no button", async () => {
    who = me(["student"]);
    courses = [
      base({ course_id: "c2", title: "Light", state: "waiting", waiting_position: 2 }),
      base({ course_id: "c3", title: "Sound", state: "ended", status: "in_progress" }),
      base({ course_id: "c4", title: "Heat", state: "not_available", available_from: "2099-01-01T00:00:00Z" }),
    ];
    open("/my-courses");
    expect(await screen.findByText(/number 2 in line/)).toBeTruthy();
    expect(screen.getByText(/You no longer have this course. Your work is kept./)).toBeTruthy();
    expect(screen.getByText(/Available from/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Open|Continue/ })).toBeNull();
  });

  it("says in words when progress cannot be saved, and when there is no course", async () => {
    who = me(["student"]);
    courses = [base({})];
    answer = (m, u) => (m === "POST" && u === "/api/schools/sa/my-courses/c1/open"
      ? json(503, { detail: "x", error_code: "tracking_unavailable" }) : null);
    open("/my-courses");
    fireEvent.click(await screen.findByRole("button", { name: "Open Waves" }));
    const d = await screen.findByRole("dialog", { name: "Waves" });
    expect((await within(d).findByRole("alert")).textContent).toContain("Saving progress is not available right now");
    expect(d.querySelector("iframe")).toBeNull();
    cleanup();
    courses = [];
    open("/my-courses");
    expect(await screen.findByText(/You have no course yet/)).toBeTruthy();
  });

  it("is not offered to a teacher, and is in French", async () => {
    who = me(["teacher"]);
    open("/my-courses");
    await screen.findByRole("link", { name: "Classes" });
    expect(screen.queryByRole("link", { name: "My courses" })).toBeNull();
    cleanup();
    who = me(["student"]);
    courses = [base({ status: "in_progress" })];
    await i18n.changeLanguage("fr");
    open("/my-courses");
    expect(await screen.findByRole("heading", { name: "Mes cours" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Continuer Waves" })).toBeTruthy();
    expect(screen.getByText("En cours")).toBeTruthy();
  });
});
