import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import "../shared/i18n";
import { setAccessToken } from "../shared/api";
import { MyTeachersPage } from "./MyTeachersPage";

const CURRENT = { id: "s1", name: "School One" };
vi.mock("../schools/SchoolContext", () => ({ useSchool: () => ({ current: CURRENT }) }));

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

let reply: Response;
let urls: string[];

beforeEach(() => {
  setAccessToken("t");
  urls = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string) => { urls.push(url); return reply.clone(); }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("My teachers (a coordinator's only page)", () => {
  it("lists the assigned teachers with name and email, from the school's my-teachers endpoint", async () => {
    reply = json(200, [{ id: "t1", display_name: "Tina Teacher", email: "tina@example.test", username: null }]);
    render(<MemoryRouter><MyTeachersPage /></MemoryRouter>);
    expect(await screen.findByText("Tina Teacher")).toBeTruthy();
    expect(screen.getByText("tina@example.test")).toBeTruthy();
    expect(urls).toEqual(["/api/schools/s1/my-teachers"]);
    expect(screen.getByRole("link", { name: "Classes of Tina Teacher" }).getAttribute("href")).toBe("/classes?teacher=t1");
  });

  it("says so when no teacher is assigned yet", async () => {
    reply = json(200, []);
    render(<MemoryRouter><MyTeachersPage /></MemoryRouter>);
    expect(await screen.findByText(/No teacher is assigned to you yet/)).toBeTruthy();
  });
});
