import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import i18n from "../shared/i18n";
import { setAccessToken, type ClassDetail, type ClassProgress } from "../shared/api";
import { ClassPage } from "./ClassPage";
import { ClassProgressPage } from "./ClassProgressPage";

// Group 6c: the Progress page of a class.

const state = { roles: ["teacher"] as string[] };
const CURRENT = { id: "s1", name: "School One" };
vi.mock("../schools/SchoolContext", () => ({
  useSchool: () => ({ current: CURRENT, myRoles: state.roles }),
}));

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const detail = (over: Partial<ClassDetail> = {}): ClassDetail => ({
  id: "c1", name: "Year 7A", grade: "7", subject: "Maths", archived: false, teachers: [], student_count: 2, can_edit: true,
  students: [{ id: "k1", display_name: "Kai Kid", email: null, username: "kai.kid", can_reset: false }],
  ...over,
});

const PROGRESS: ClassProgress = {
  class_id: "c1", class_name: "Year 7A",
  courses: [{ course_id: "w", title: "Waves", au_count: 1 }, { course_id: "l", title: "Light", au_count: 2 }],
  students: [
    { student_id: "k1", display_name: "Kai Kid", cells: [
      { course_id: "w", licence: "live", opened: true, status: "completed", aus_satisfied: 1, aus_counted: 1, seconds_spent: 780, last_at: "2026-12-17T09:13:00Z" },
      { course_id: "l", licence: "waiting", opened: false, status: "not_started", aus_satisfied: 0, aus_counted: 2, seconds_spent: 0, last_at: null },
    ] },
    { student_id: "k2", display_name: "Kim Kid", cells: [
      { course_id: "w", licence: "live", opened: false, status: "not_started", aus_satisfied: 0, aus_counted: 1, seconds_spent: 0, last_at: null },
      { course_id: "l", licence: "ended", opened: true, status: "in_progress", aus_satisfied: 1, aus_counted: 2, seconds_spent: 120, last_at: "2026-12-16T09:00:00Z" },
    ] },
  ],
};

let progress: ClassProgress | Response;

beforeEach(() => {
  setAccessToken("t");
  state.roles = ["teacher"];
  progress = PROGRESS;
  void i18n.changeLanguage("en");
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/api/schools/s1/classes/c1/progress") return progress instanceof Response ? progress : json(200, progress);
    if (url === "/api/schools/s1/classes/c1") return json(200, detail());
    return json(404, { detail: "unknown" });
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const at = (path: string) => render(
  <MemoryRouter initialEntries={[path]}>
    <Routes>
      <Route path="/classes/:id" element={<ClassPage />} />
      <Route path="/classes/:id/progress" element={<ClassProgressPage />} />
    </Routes>
  </MemoryRouter>,
);

describe("Class progress (6c)", () => {
  it("is linked from the class page and shows a real table with row and column headers", async () => {
    at("/classes/c1");
    fireEvent.click(await screen.findByRole("link", { name: "Progress" }));
    expect(await screen.findByRole("heading", { name: "Progress: Year 7A" })).toBeTruthy();
    const table = screen.getByRole("table");
    expect(within(table).getByText("2 students, 2 courses")).toBeTruthy();
    expect(within(table).getAllByRole("columnheader").map((h) => h.textContent)).toEqual(["Student", "Waves", "Light"]);
    expect(within(table).getAllByRole("rowheader").map((h) => h.textContent)).toEqual(["Kai Kid", "Kim Kid"]);
    const [kai, kim] = within(table).getAllByRole("row").slice(1);
    expect(kai.textContent).toContain("Completed");
    expect(kai.textContent).toContain("1 of 1 done · 13 min");
    expect(kai.textContent).toContain("Waiting for a place");
    expect(kim.textContent).toContain("Not started");
    expect(kim.textContent).toContain("In progress");
    expect(kim.textContent).toContain("Licence ended");
    // the box that scrolls sideways can be reached with the keyboard
    expect(screen.getByRole("region", { name: "Progress table (scrolls sideways)" }).getAttribute("tabindex")).toBe("0");
  });

  it("a student does not get the link (no student list) and the server's refusal is shown in words", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url === "/api/schools/s1/classes/c1") return json(200, detail({ students: null, can_edit: false }));
      if (url === "/api/schools/s1/classes/c1/progress") return json(403, { detail: "no" });
      return json(404, { detail: "unknown" });
    }));
    at("/classes/c1");
    await screen.findByRole("heading", { name: /Year 7A/ });
    expect(screen.queryByRole("link", { name: "Progress" })).toBeNull();
    cleanup();
    at("/classes/c1/progress");
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("says when there is no course or no student, and is in French", async () => {
    progress = { ...PROGRESS, courses: [], students: PROGRESS.students.map((s) => ({ ...s, cells: [] })) };
    at("/classes/c1/progress");
    expect(await screen.findByText(/No course yet: license the class/)).toBeTruthy();
    cleanup();
    progress = PROGRESS;
    await i18n.changeLanguage("fr");
    at("/classes/c1/progress");
    expect(await screen.findByRole("heading", { name: "Progression : Year 7A" })).toBeTruthy();
    expect(screen.getByText("Terminé")).toBeTruthy();
    expect(screen.getByText("En attente d'une place")).toBeTruthy();
  });
});
