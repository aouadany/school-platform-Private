import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import "../shared/i18n";
import { setAccessToken, type ClassDetail, type ClassRow } from "../shared/api";
import { MyClassesPage } from "../student/MyClassesPage";
import { ClassPage } from "./ClassPage";
import { ClassesPage } from "./ClassesPage";

const state = { roles: ["school_admin"] as string[] };
const CURRENT = { id: "s1", name: "School One" }; // one constant object: a new one per render would loop the effects
vi.mock("../schools/SchoolContext", () => ({
  useSchool: () => ({ current: CURRENT, myRoles: state.roles }),
}));

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const TOM = { id: "t1", display_name: "Tom Teacher" };
const klass = (over: Partial<ClassRow> = {}): ClassRow => ({
  id: "c1", name: "Year 7A", grade: "7", subject: "Maths", archived: false, teachers: [TOM], student_count: 2, can_edit: false, ...over,
});
const detail = (over: Partial<ClassDetail> = {}): ClassDetail => ({
  ...klass(), can_edit: true,
  students: [{ id: "k1", display_name: "Kai Kid", email: null, username: "kai.kid", can_reset: true }, { id: "k2", display_name: "Kim Kid", email: "kim@example.test", username: null, can_reset: true }],
  ...over,
});

let calls: { method: string; url: string; body: unknown }[];
let reply: (method: string, url: string, body: unknown) => Response | undefined;

beforeEach(() => {
  setAccessToken("t");
  calls = [];
  reply = () => undefined;
  state.roles = ["school_admin"];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ method, url, body });
    const r = reply(method, url, body);
    if (r) return r;
    if (url.includes("/users?") && url.includes("role=teacher")) return json(200, [{ ...TOM, email: "tom@example.test", username: null }]);
    return json(404, { detail: "unknown" });
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const at = (path: string, el = <ClassesPage />) => render(
  <MemoryRouter initialEntries={[path]}>
    <Routes>
      <Route path="/classes" element={<ClassesPage />} />
      <Route path="/classes/:id" element={<ClassPage />} />
      <Route path="/my-classes" element={<MyClassesPage />} />
      <Route path="*" element={el} />
    </Routes>
  </MemoryRouter>,
);

describe("Classes list", () => {
  it("a school admin creates a class and names its teachers", async () => {
    reply = (m, u) => (u.startsWith("/api/schools/s1/classes") && m === "GET" ? json(200, [klass()]) : m === "POST" ? json(201, detail()) : undefined);
    at("/classes");
    await screen.findByRole("link", { name: "Open Year 7A" });
    fireEvent.change(screen.getByLabelText("Class name"), { target: { value: "Year 8B" } });
    fireEvent.click(await screen.findByLabelText("Tom Teacher"));
    fireEvent.click(screen.getByRole("button", { name: "Create class" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Year 8B", grade: null, subject: null, teacher_ids: ["t1"] }));
    await waitFor(() => expect((screen.getByLabelText("Class name") as HTMLInputElement).value).toBe(""));
  });

  it("a teacher creates their own class and is not asked for teachers", async () => {
    state.roles = ["teacher"];
    reply = (m, u) => (m === "GET" && u.startsWith("/api/schools/s1/classes") ? json(200, []) : m === "POST" ? json(201, detail()) : undefined);
    at("/classes");
    await screen.findByText("No class to show yet.");
    expect(screen.getByText("You will be the teacher of this class.")).toBeTruthy();
    expect(screen.queryByLabelText("Tom Teacher")).toBeNull();
    fireEvent.change(screen.getByLabelText("Class name"), { target: { value: "Mine" } });
    fireEvent.click(screen.getByRole("button", { name: "Create class" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Mine", grade: null, subject: null }));
  });

  it("a coordinator has no create form and no archived switch, and a teacher link narrows the list", async () => {
    state.roles = ["coordinator"];
    reply = (m, u) => (m === "GET" && u.startsWith("/api/schools/s1/classes") ? json(200, [klass()]) : undefined);
    at("/classes?teacher=t1");
    await screen.findByRole("link", { name: "Open Year 7A" });
    expect(screen.queryByRole("button", { name: "Create class" })).toBeNull();
    expect(screen.queryByLabelText("Show archived classes")).toBeNull();
    expect(screen.getByText(/classes of the teachers assigned to you/i)).toBeTruthy();
    expect(calls[0].url).toBe("/api/schools/s1/classes?teacher_id=t1");
    expect(screen.getByText(/classes of Tom Teacher\./)).toBeTruthy();
  });

  it("says plainly when the class name is taken", async () => {
    reply = (m, u) => (m === "GET" && u.startsWith("/api/schools/s1/classes") ? json(200, []) : m === "POST" ? json(409, { detail: "a class with this name already exists in this school" }) : undefined);
    at("/classes");
    fireEvent.change(await screen.findByLabelText("Class name"), { target: { value: "Year 7A" } });
    fireEvent.click(screen.getByRole("button", { name: "Create class" }));
    expect((await screen.findByRole("alert")).textContent).toContain("already exists");
  });
});

describe("One class", () => {
  const open = (d: ClassDetail) => {
    reply = (m, u) => (m === "GET" && u === "/api/schools/s1/classes/c1" ? json(200, d) : undefined);
    at("/classes/c1");
  };

  it("a teacher of the class edits, removes and resets", async () => {
    state.roles = ["teacher"];
    open(detail());
    await screen.findByText("Kai Kid");
    expect(screen.getByLabelText("Class name")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Reset password of Kai Kid" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Remove Kai Kid from the class" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Set the teachers" })).toBeNull(); // admin only
  });

  it("a coordinator sees the students and can reset, but changes nothing", async () => {
    state.roles = ["coordinator"];
    open(detail({ can_edit: false }));
    await screen.findByText("Kai Kid");
    expect(screen.getByRole("button", { name: "Reset password of Kim Kid" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Remove/ })).toBeNull();
    expect(screen.queryByLabelText("Class name")).toBeNull();
    expect(screen.queryByText("Add students")).toBeNull();
  });

  it("a student sees the class and its teachers, never the students", async () => {
    state.roles = ["student"];
    open(detail({ can_edit: false, students: null, student_count: 0 }));
    await screen.findByRole("heading", { name: /Year 7A/ });
    expect(screen.getByRole("link", { name: "Back to my classes" }).getAttribute("href")).toBe("/my-classes");
    expect(screen.getByText(/Tom Teacher/)).toBeTruthy();
    expect(screen.queryByText("Kai Kid")).toBeNull();
    expect(screen.queryByRole("heading", { name: /Students/ })).toBeNull();
  });

  it("a student's back link goes to My classes, also while loading or when the class is not found", async () => {
    state.roles = ["student"];
    reply = () => json(404, { detail: "not found" });
    at("/classes/c1");
    const link = await screen.findByRole("link", { name: "Back to my classes" });
    expect(link.getAttribute("href")).toBe("/my-classes");
  });

  it("Reset password shows only on the students this person may reset (per row)", async () => {
    state.roles = ["teacher"];
    const d = detail();
    open({ ...d, students: [{ ...d.students![0], can_reset: true }, { ...d.students![1], can_reset: false }] });
    await screen.findByText("Kai Kid");
    expect(screen.getByRole("button", { name: "Reset password of Kai Kid" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Reset password of Kim Kid" })).toBeNull();
  });

  it("a search with fewer than 2 letters says so and asks nothing of the server", async () => {
    reply = (m, u) => (m === "GET" && u === "/api/schools/s1/classes/c1" ? json(200, detail()) : undefined);
    at("/classes/c1");
    fireEvent.change(await screen.findByLabelText(/Find a student by name/), { target: { value: "k" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    expect(await screen.findByText("Type at least 2 letters.")).toBeTruthy();
    expect(screen.queryByText("No student found.")).toBeNull();
    expect(calls.some((c) => c.url.includes("addable-students"))).toBe(false);
  });

  it("an archived class offers no way to add students", async () => {
    open(detail({ archived: true }));
    await screen.findByText("Kai Kid");
    expect(screen.queryByText("Add students")).toBeNull();
    expect(screen.getByRole("button", { name: "Bring this class back" })).toBeTruthy();
  });

  it("finds a student by name and adds them", async () => {
    reply = (m, u, body) => {
      if (m === "GET" && u === "/api/schools/s1/classes/c1") return json(200, detail());
      if (u.startsWith("/api/schools/s1/classes/c1/addable-students")) return json(200, [{ id: "k9", display_name: "Kit Kid", username: "kit.kid" }]);
      if (m === "POST" && u === "/api/schools/s1/classes/c1/students") return json(200, detail({ student_count: 3, students: [...(detail().students ?? []), { id: "k9", display_name: "Kit Kid", email: null, username: "kit.kid", can_reset: true }] }));
      void body;
      return undefined;
    };
    at("/classes/c1");
    fireEvent.change(await screen.findByLabelText(/Find a student by name/), { target: { value: "kit" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    fireEvent.click(await screen.findByRole("button", { name: "Add Kit Kid" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toEqual({ student_ids: ["k9"] }));
    expect(await screen.findByRole("button", { name: "Remove Kit Kid from the class" })).toBeTruthy();
    expect(screen.getByText("Kit Kid was added.")).toBeTruthy();
  });

  it("5d: shows the courses the class is licensed for, and says when an added student waits for a seat", async () => {
    const waves = (waiting: number) => [{ course_id: "w", title: "Waves", waiting }, { course_id: "o", title: "Optics", waiting: 0 }];
    reply = (m, u) => {
      if (m === "GET" && u === "/api/schools/s1/classes/c1") return json(200, detail({ licensed_for: waves(1) }));
      if (u.startsWith("/api/schools/s1/classes/c1/addable-students")) return json(200, [{ id: "k9", display_name: "Kit Kid", username: "kit.kid" }]);
      if (m === "POST" && u === "/api/schools/s1/classes/c1/students") return json(200, detail({ licensed_for: waves(2) }));
      return undefined;
    };
    at("/classes/c1");
    expect(await screen.findByText(/Licensed for: Waves \(1 student waiting for a seat\), Optics/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText(/Find a student by name/), { target: { value: "kit" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    fireEvent.click(await screen.findByRole("button", { name: "Add Kit Kid" }));
    expect((await screen.findByText(/Kit Kid was added\./)).textContent)
      .toBe("Kit Kid was added. No seat was free for Waves: Kit Kid is on the waiting line and gets the next free seat.");
  });

  it("5d: no licence line when the class has none", async () => {
    reply = (m, u) => (m === "GET" && u === "/api/schools/s1/classes/c1" ? json(200, detail({ licensed_for: [] })) : undefined);
    at("/classes/c1");
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByText(/Licensed for/)).toBeNull();
  });

  it("the reset dialog posts to the class route, shows a generated password once, and accepts a typed one", async () => {
    state.roles = ["teacher"];
    reply = (m, u, body) => {
      if (m === "GET" && u === "/api/schools/s1/classes/c1") return json(200, detail());
      if (u.startsWith("/api/schools/s1/classes/c1/students/k") && u.endsWith("/reset-password")) {
        return json(200, { temporary_password: (body as { new_password?: string }).new_password ?? "generated-temp-1" });
      }
      return undefined;
    };
    at("/classes/c1");
    fireEvent.click(await screen.findByRole("button", { name: "Reset password of Kai Kid" }));
    let dialog = await screen.findByRole("dialog", { name: "Reset password of Kai Kid" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Reset password" }));
    expect((await screen.findByTestId("temp-password")).textContent).toBe("generated-temp-1");
    fireEvent.click(within(screen.getByRole("dialog")).getAllByRole("button", { name: "Close" }).pop()!);
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    fireEvent.click(screen.getByRole("button", { name: "Reset password of Kim Kid" }));
    dialog = await screen.findByRole("dialog", { name: "Reset password of Kim Kid" });
    fireEvent.click(within(dialog).getByLabelText("Type a temporary password"));
    fireEvent.change(within(dialog).getByLabelText("Temporary password"), { target: { value: "short" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Reset password" }));
    expect(within(dialog).getByRole("alert").textContent).toContain("at least 10");
    fireEvent.change(within(dialog).getByLabelText("Temporary password"), { target: { value: "typed-temp-pw-1" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Reset password" }));
    expect(await screen.findByText(/Give them the temporary password you typed/)).toBeTruthy();
    expect(screen.queryByTestId("temp-password")).toBeNull();
    expect(calls.filter((c) => c.url.endsWith("/reset-password")).map((c) => c.body)).toEqual([{}, { new_password: "typed-temp-pw-1" }]);
  });

  it("a refused reset says so in plain words", async () => {
    state.roles = ["teacher"];
    reply = (m, u) => {
      if (m === "GET" && u === "/api/schools/s1/classes/c1") return json(200, detail());
      if (u.endsWith("/reset-password")) return json(403, { detail: "you may not reset this account" });
      return undefined;
    };
    at("/classes/c1");
    fireEvent.click(await screen.findByRole("button", { name: "Reset password of Kai Kid" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Reset password" }));
    expect((await within(dialog).findByRole("alert")).textContent).toContain("not allowed to do this");
  });
});

describe("My classes (student)", () => {
  it("lists the classes with their teachers", async () => {
    state.roles = ["student"];
    reply = (m, u) => (m === "GET" && u === "/api/schools/s1/classes" ? json(200, [klass({ student_count: 0 })]) : undefined);
    at("/my-classes");
    expect(await screen.findByRole("link", { name: "Open Year 7A" })).toBeTruthy();
    expect(screen.getByText(/Tom Teacher/)).toBeTruthy();
  });

  it("says so when there is no class yet", async () => {
    state.roles = ["student"];
    reply = (m, u) => (m === "GET" && u === "/api/schools/s1/classes" ? json(200, []) : undefined);
    at("/my-classes");
    expect(await screen.findByText("You are not in a class yet.")).toBeTruthy();
  });
});
