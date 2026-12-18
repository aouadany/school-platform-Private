import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import i18n from "../shared/i18n";
import { setAccessToken, type ClassDetail, type CodeRow, type JoinRequest } from "../shared/api";
import { JoinClassPage } from "../student/JoinClassPage";
import { ClassPage } from "./ClassPage";
import { ClassesPage } from "./ClassesPage";

const state = { roles: ["school_admin"] as string[] };
const CURRENT = { id: "s1", name: "School One" };
const selectSchool = vi.fn();
vi.mock("../schools/SchoolContext", () => ({ useSchool: () => ({ current: CURRENT, myRoles: state.roles, select: selectSchool }) }));

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const TOM = { id: "t1", display_name: "Tom Teacher" };
const CLASS: ClassDetail = {
  id: "c1", name: "Year 7A", grade: "7", subject: null, archived: false, teachers: [TOM], student_count: 0, can_edit: true, students: [],
};
const REQ: JoinRequest = { student_id: "k1", display_name: "Kai Kid", username: "kai.kid", class_id: "c1", class_name: "Year 7A", requested_at: "2026-12-08T10:00:00Z" };
const CODE: CodeRow = { id: "cd1", code: "ABCD2345", expires_at: "2027-01-01T10:00:00Z", max_uses: 5, uses: 1, state: "active" };

let calls: { method: string; url: string; body: unknown }[];
let requests: JoinRequest[];
let codes: CodeRow[];
let redeemStatus: number;
let redeemResult: string;
let mineStatus: "waiting" | "refused" | "approved" | "added" | null;
const mineRows = () => (mineStatus ? [{ class_id: "c1", class_name: "Year 7A", school_id: "s1", school_name: "School One", status: mineStatus, requested_at: null }] : []);

beforeEach(() => {
  setAccessToken("t");
  calls = [];
  requests = [REQ];
  codes = [CODE];
  redeemStatus = 200;
  redeemResult = "waiting";
  mineStatus = null;
  selectSchool.mockClear();
  state.roles = ["school_admin"];
  void i18n.changeLanguage("en");
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ method, url, body });
    if (url === "/api/schools/s1/classes/c1" && method === "GET") return json(200, CLASS);
    if (url === "/api/schools/s1/classes/c1/requests") return json(200, requests);
    if (url.startsWith("/api/schools/s1/classes/c1/groups")) return json(200, []);
    if (url === "/api/schools/s1/classes/c1/codes" && method === "GET") return json(200, codes);
    if (url === "/api/schools/s1/classes/c1/codes" && method === "POST") {
      codes = [{ ...CODE, id: "cd2", code: "WXYZ6789", uses: 0, max_uses: body?.max_uses ?? null }, ...codes];
      return json(201, codes[0]);
    }
    if (url.startsWith("/api/schools/s1/classes/c1/codes/") && method === "DELETE") {
      codes = codes.map((c) => ({ ...c, state: "revoked" as const }));
      return json(200, codes[0]);
    }
    if (url.includes("/requests/") && method === "POST") {
      requests = [];
      return json(200, { result: "already_in", class_name: "Year 7A" });
    }
    if (url === "/api/schools/s1/classes" && method === "GET") return json(200, [{ ...CLASS, pending_count: 2 }]);
    if (url === "/api/join" && method === "POST") {
      if (redeemStatus === 200 && redeemResult === "waiting") mineStatus = "waiting";
      return redeemStatus === 200 ? json(200, { result: redeemResult, class_name: "Year 7A" }) : json(redeemStatus, { detail: "this code is not valid" });
    }
    if (url === "/api/join-requests" && method === "GET") return json(200, mineRows());
    if (url === "/api/join-requests/c1" && method === "DELETE") { mineStatus = null; return json(200, []); }
    return json(404, { detail: "unknown" });
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  void i18n.changeLanguage("en");
});

const classPage = () => render(
  <MemoryRouter initialEntries={["/classes/c1"]}><Routes><Route path="/classes/:id" element={<ClassPage />} /></Routes></MemoryRouter>);

describe("Join requests and codes on the class page (teacher, admin)", () => {
  it("lists waiting requests and approves one; the student list is reloaded", async () => {
    classPage();
    const approve = await screen.findByRole("button", { name: "Approve Kai Kid" });
    expect(screen.getByRole("heading", { name: "Join requests (1)" })).toBeTruthy();
    fireEvent.click(approve);
    expect(await screen.findByText("Kai Kid is now in the class.")).toBeTruthy();
    expect(calls.some((c) => c.method === "POST" && c.url === "/api/schools/s1/classes/c1/requests/k1/approve")).toBe(true);
    await waitFor(() => expect(screen.getByText("No one is waiting to join this class.")).toBeTruthy());
    expect(calls.filter((c) => c.url === "/api/schools/s1/classes/c1" && c.method === "GET").length).toBeGreaterThanOrEqual(2);
  });

  it("refuses a request", async () => {
    classPage();
    fireEvent.click(await screen.findByRole("button", { name: "Refuse Kai Kid" }));
    expect(await screen.findByText("Kai Kid was refused.")).toBeTruthy();
    expect(calls.some((c) => c.url.endsWith("/requests/k1/refuse"))).toBe(true);
  });

  it("makes a code with days and uses, shows it left-to-right with its state in words, and revokes it", async () => {
    classPage();
    await screen.findByText("ABCD2345");
    expect(screen.getByText("Active")).toBeTruthy();
    expect(screen.getByText("Used 1 of 5", { exact: false })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Valid for (days)"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText("Number of uses"), { target: { value: "20" } });
    fireEvent.click(screen.getByRole("button", { name: "Make a code" }));
    const fresh = await screen.findByText("WXYZ6789");
    expect(fresh.getAttribute("dir")).toBe("ltr");
    const made = calls.find((c) => c.method === "POST" && c.url.endsWith("/codes"));
    expect(made?.body).toEqual({ expires_in_days: 3, max_uses: 20 });
    fireEvent.click(screen.getByRole("button", { name: "Revoke code WXYZ6789" }));
    await waitFor(() => expect(screen.getAllByText("Revoked").length).toBeGreaterThan(0));
  });

  it("an empty number of uses means no limit, and bad numbers are refused before anything is sent", async () => {
    classPage();
    await screen.findByText("ABCD2345");
    fireEvent.change(screen.getByLabelText("Number of uses"), { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Make a code" }));
    await screen.findByText("WXYZ6789");
    expect(calls.find((c) => c.method === "POST" && c.url.endsWith("/codes"))?.body).toEqual({ expires_in_days: 7, max_uses: null });
    calls.length = 0;
    fireEvent.change(screen.getByLabelText("Valid for (days)"), { target: { value: "0" } });
    fireEvent.click(screen.getByRole("button", { name: "Make a code" }));
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });

  it("copies a code", async () => {
    const writeText = vi.fn(async () => undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    classPage();
    fireEvent.click(await screen.findByRole("button", { name: "Copy code ABCD2345" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("ABCD2345"));
    expect(await screen.findByRole("button", { name: "Copy code ABCD2345" })).toHaveProperty("textContent", "Copied");
  });

  it("a coordinator (read only) sees no join sections and the page asks the server for nothing about them", async () => {
    state.roles = ["coordinator"];
    reply_readonly();
    classPage();
    await screen.findByRole("heading", { name: "Year 7A" });
    expect(screen.queryByRole("heading", { name: /Join/ })).toBeNull();
    expect(calls.some((c) => c.url.endsWith("/codes") || c.url.endsWith("/requests"))).toBe(false);
  });

  it("is in French", async () => {
    await i18n.changeLanguage("fr");
    classPage();
    expect(await screen.findByRole("button", { name: "Accepter Kai Kid" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Codes d'inscription" })).toBeTruthy();
    expect(screen.getByText("Actif")).toBeTruthy();
  });

  it("the Classes list shows how many are waiting", async () => {
    render(<MemoryRouter><ClassesPage /></MemoryRouter>);
    expect(await screen.findByText("2 waiting")).toBeTruthy();
  });
});

function reply_readonly() {
  const original = globalThis.fetch;
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    calls.push({ method, url, body: undefined });
    if (url === "/api/schools/s1/classes/c1") return json(200, { ...CLASS, can_edit: false });
    return original(url, init);
  }));
}

describe("Join a class (student)", () => {
  beforeEach(() => {
    state.roles = ["student"];
  });
  const page = () => render(<MemoryRouter><JoinClassPage /></MemoryRouter>);

  it("sends the code in the body, shows 'waiting for your teacher', and lists the waiting request", async () => {
    page();
    fireEvent.change(screen.getByLabelText("Class code"), { target: { value: "abcd 2345" } });
    fireEvent.click(screen.getByRole("button", { name: "Join" }));
    expect(await screen.findByText("Request sent for Year 7A. Waiting for your teacher.")).toBeTruthy();
    const post = calls.find((c) => c.method === "POST" && c.url === "/api/join");
    expect(post?.body).toEqual({ code: "abcd 2345" });
    expect(calls.every((c) => !c.url.includes("ABCD") && !c.url.toLowerCase().includes("abcd"))).toBe(true); // never in an address
    expect(await screen.findByRole("button", { name: "Withdraw the request for Year 7A" })).toBeTruthy();
    expect((screen.getByLabelText("Class code") as HTMLInputElement).value).toBe("");
  });

  it("says 'already in' when the server does", async () => {
    redeemResult = "already_in";
    page();
    fireEvent.change(screen.getByLabelText("Class code"), { target: { value: "ABCD2345" } });
    fireEvent.click(screen.getByRole("button", { name: "Join" }));
    expect(await screen.findByText("You are already in Year 7A.")).toBeTruthy();
  });

  it("never says 'Request sent' when nothing new was sent: already asked, in English and French", async () => {
    redeemResult = "already_asked";
    page();
    fireEvent.change(screen.getByLabelText("Class code"), { target: { value: "ABCD2345" } });
    fireEvent.click(screen.getByRole("button", { name: "Join" }));
    expect(await screen.findByText("You have already asked to join Year 7A. Waiting for your teacher.")).toBeTruthy();
    expect(screen.queryByText(/Request sent/)).toBeNull();
    cleanup();
    await i18n.changeLanguage("fr");
    page();
    fireEvent.change(screen.getByLabelText("Code de la classe"), { target: { value: "ABCD2345" } });
    fireEvent.click(screen.getByRole("button", { name: "Rejoindre" }));
    expect(await screen.findByText("Vous avez déjà demandé à rejoindre Year 7A. En attente de votre enseignant.")).toBeTruthy();
  });

  it("a request the teacher added by hand reads 'Added by your teacher' (with the class link), not 'Approved'", async () => {
    mineStatus = "added";
    page();
    expect(await screen.findByText(/Added by your teacher/)).toBeTruthy();
    expect(screen.queryByText(/Approved/)).toBeNull();
    expect(screen.getByRole("button", { name: "Open Year 7A" })).toBeTruthy();
    cleanup();
    await i18n.changeLanguage("fr");
    page();
    expect(await screen.findByText(/Ajouté\(e\) par votre enseignant/)).toBeTruthy();
  });

  it("gives one plain message for any bad code, and a wait message when throttled", async () => {
    redeemStatus = 404;
    page();
    fireEvent.change(screen.getByLabelText("Class code"), { target: { value: "ZZZZZZZZ" } });
    fireEvent.click(screen.getByRole("button", { name: "Join" }));
    expect((await screen.findByRole("alert")).textContent).toBe("This code is not valid.");
    redeemStatus = 429;
    fireEvent.click(screen.getByRole("button", { name: "Join" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toMatch(/Too many tries/));
  });

  it("keeps Join disabled until a code is typed, and withdraws a request", async () => {
    page();
    expect((screen.getByRole("button", { name: "Join" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Class code"), { target: { value: "ABCD2345" } });
    fireEvent.click(screen.getByRole("button", { name: "Join" }));
    fireEvent.click(await screen.findByRole("button", { name: "Withdraw the request for Year 7A" }));
    expect(await screen.findByText("Your request for Year 7A was withdrawn.")).toBeTruthy();
    expect(calls.some((c) => c.method === "DELETE" && c.url === "/api/join-requests/c1")).toBe(true);
    await waitFor(() => expect(within(document.body).queryByRole("button", { name: /Withdraw the request/ })).toBeNull());
  });

  it("shows each request with its state in words: Waiting (Withdraw), Refused, Approved (a link to the class)", async () => {
    mineStatus = "waiting";
    const { unmount } = page();
    expect(await screen.findByText(/Waiting for your teacher/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Withdraw the request for Year 7A" })).toBeTruthy();
    unmount();
    mineStatus = "refused";
    const second = page();
    expect(await screen.findByText(/Refused/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Withdraw/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /Open Year 7A/ })).toBeNull();
    second.unmount();
    mineStatus = "approved";
    page();
    expect(await screen.findByText(/Approved/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Open Year 7A" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Withdraw/ })).toBeNull();
  });

  it("does not use the school shown in the header: no school in any address, and a class of another school switches to it", async () => {
    mineStatus = "approved";
    const rows = [{ class_id: "cx", class_name: "Year 9B", school_id: "s2", school_name: "School Two", status: "approved", requested_at: null }];
    const original = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) =>
      (url === "/api/join-requests" ? json(200, rows) : original(url, init))));
    page();
    expect(await screen.findByText(/School Two/)).toBeTruthy(); // the school is named when it is not the one in the header
    fireEvent.click(screen.getByRole("button", { name: "Open Year 9B" }));
    expect(selectSchool).toHaveBeenCalledWith("s2");
    expect(calls.every((c) => !c.url.startsWith("/api/schools/"))).toBe(true);
  });

  it("is in French", async () => {
    await i18n.changeLanguage("fr");
    redeemStatus = 404;
    page();
    expect(screen.getByRole("heading", { name: "Rejoindre une classe" })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Code de la classe"), { target: { value: "ZZZZZZZZ" } });
    fireEvent.click(screen.getByRole("button", { name: "Rejoindre" }));
    expect((await screen.findByRole("alert")).textContent).toBe("Ce code n'est pas valide.");
  });
});
