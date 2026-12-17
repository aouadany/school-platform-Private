import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import i18n from "../shared/i18n";
import { setAccessToken, type PackageReport } from "../shared/api";
import { contentErrorKey } from "./importErrors";
import { ApiError } from "../shared/api";
import { ContentPage } from "./ContentPage";

function json(status: number, body: unknown, code?: string): Response {
  return new Response(JSON.stringify(code ? { detail: "x", error_code: code } : body), {
    status, headers: { "Content-Type": "application/json" },
  });
}

const FACTS = {
  cmi5_course_id: "urn:example:course:demo", title: "Demo course", language: "en", au_ids: ["a1", "a2"], au_count: 2,
  aus: [
    { au_id: "a1", title: "Intro activity", launch_path: "index.html", launch_method: "AnyWindow", move_on: "Completed", mastery_score: null, launch_parameters: null, entitlement_key: null, position: 1 },
    { au_id: "a2", title: "Quiz activity", launch_path: "quiz/q.html", launch_method: "OwnWindow", move_on: "Passed", mastery_score: 0.8, launch_parameters: "{\"a\":1}", entitlement_key: "k", position: 2 },
  ],
  has_scorm: true, scorm_version: "1.2", file_count: 5, size_bytes: 2 * 1024 * 1024, zip_bytes: 1024,
};
const READY: PackageReport = {
  upload_id: "u".repeat(32), ok: true, errors: [], facts: FACTS, existing_course: null,
  warnings: [{ code: "may_need_eval", count: 1, names: ["js/app.js"] }],
};
const REFUSED: PackageReport = {
  upload_id: null, ok: false, facts: null, existing_course: null, warnings: [],
  errors: [{ code: "au_external_url", count: 1, names: ["https://cdn.example.test/x.html"] }, { code: "no_au", count: 1, names: [] }],
};

let calls: { method: string; url: string; body: unknown }[];
let uploadResponse: () => Response;
let publishResponse: () => Response;

beforeEach(() => {
  setAccessToken("t");
  calls = [];
  uploadResponse = () => json(200, READY);
  publishResponse = () => json(201, { id: "v1", number: 1, status: "published", au_count: 1, size_bytes: 1, file_count: 1, has_scorm: false, scorm_version: null, warnings: [], created_at: "2026-12-09T10:00:00Z", published_at: "2026-12-09T10:00:00Z" });
  void i18n.changeLanguage("en");
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ method: init?.method ?? "GET", url, body: init?.body });
    if (url === "/api/admin/content/courses") return json(200, []);
    if (url === "/api/admin/content/uploads" && init?.method === "POST") return uploadResponse();
    if (url.endsWith("/publish")) return publishResponse();
    if (init?.method === "DELETE") return new Response(null, { status: 204 });
    return json(404, {});
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function open() {
  render(<MemoryRouter><ContentPage /></MemoryRouter>);
}
function pick() {
  const input = screen.getByLabelText(i18n.t("content.file")) as HTMLInputElement;
  fireEvent.change(input, { target: { files: [new File(["zip"], "pkg.zip", { type: "application/zip" })] } });
  fireEvent.click(screen.getByRole("button", { name: i18n.t("content.check") }));
}

describe("Content page", () => {
  it("keeps the check button off until a file is chosen", () => {
    open();
    expect((screen.getByRole("button", { name: "Check the package" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("shows a ready package: facts, a warning in words, and the three buttons", async () => {
    open();
    pick();
    await screen.findByText("The package is ready");
    expect(screen.getByText("Demo course")).toBeTruthy();
    expect(screen.getByText("Intro activity")).toBeTruthy(); // every activity is listed with its own launch file and moveOn
    expect(screen.getByText("quiz/q.html")).toBeTruthy();
    expect(screen.getByText("Passed")).toBeTruthy();
    expect(screen.getByText(/may need eval/)).toBeTruthy();
    expect(screen.getByText(/This is a new course/)).toBeTruthy();
    for (const n of ["Publish now", "Save as a draft", "Discard"]) expect(screen.getByRole("button", { name: n })).toBeTruthy();
  });

  it("shows every refusal in words, never the raw code", async () => {
    uploadResponse = () => json(200, REFUSED);
    open();
    pick();
    await screen.findByText(/Refused/);
    expect(screen.getByText(/outside the package/)).toBeTruthy();
    expect(screen.queryByText(/au_external_url/)).toBeNull();
    expect(screen.queryByRole("button", { name: "Publish now" })).toBeNull();
  });

  it("publishes, saves a draft and discards with the right calls", async () => {
    open();
    pick();
    fireEvent.click(await screen.findByRole("button", { name: "Publish now" }));
    await screen.findByText("Published as version 1.");
    const pub = calls.find((c) => c.url.endsWith("/publish"))!;
    expect(JSON.parse(pub.body as string)).toEqual({ publish: true });

    pick();
    fireEvent.click(await screen.findByRole("button", { name: "Save as a draft" }));
    await waitFor(() => expect(calls.filter((c) => c.url.endsWith("/publish")).length).toBe(2));
    expect(JSON.parse(calls.filter((c) => c.url.endsWith("/publish"))[1].body as string)).toEqual({ publish: false });

    pick();
    fireEvent.click(await screen.findByRole("button", { name: "Discard" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));
    expect(screen.queryByText("The package is ready")).toBeNull();
  });

  it("says a new version of an existing course in words", async () => {
    uploadResponse = () => json(200, { ...READY, existing_course: { course_id: "c1", title: "Demo course", next_number: 2 } });
    open();
    pick();
    await screen.findByText(/version 2 of the course/);
  });

  it("explains a failed publish in words", async () => {
    publishResponse = () => json(409, {}, "content_conflict");
    open();
    pick();
    fireEvent.click(await screen.findByRole("button", { name: "Publish now" }));
    await screen.findByRole("alert");
    expect(screen.getByRole("alert").textContent).not.toMatch(/content_conflict/);
  });

  it("works in French", async () => {
    await i18n.changeLanguage("fr");
    open();
    pick();
    await screen.findByText(i18n.t("content.okTitle"));
    expect(screen.queryByText(/content\./)).toBeNull();
  });
});

describe("contentErrorKey", () => {
  it("maps the server codes to words", () => {
    expect(contentErrorKey(new ApiError(413, "x", "package_too_big"))).toBe("content.error.packageTooBig");
    expect(contentErrorKey(new ApiError(404, "x", "upload_not_found"))).toBe("content.error.uploadNotFound");
    expect(contentErrorKey(new ApiError(409, "x", "content_conflict"))).toBe("content.error.conflict");
    expect(contentErrorKey(new Error("boom"))).toBe("auth.errors.generic"); // a page that fails to load: not a package message
    expect(contentErrorKey(new ApiError(500, "x"), "content.error.generic")).toBe("content.error.generic"); // upload / save
  });
});
