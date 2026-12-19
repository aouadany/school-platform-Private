import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import { AuthProvider } from "../auth/AuthContext";
import i18n from "../shared/i18n";
import { setAccessToken, type Me, type PageDoc, type SchoolRow, type TeachingCourse, type TeachingItem } from "../shared/api";
import { dropOnItem, moveItem, moveSection } from "./builderOrder";
import { cleanDoc } from "./PageEditorPage";
import { PageView } from "./PageView";
import { openNow } from "./StudentView";

// Group 7a: the course builder (list, builder, student view, page editor, the page renderer and the order rules).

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

const item = (id: string, over: Partial<TeachingItem> = {}): TeachingItem => ({
  id, section_id: "s1", kind: "link", title: `Item ${id}`, state: "published", available_from: null, available_until: null,
  url: "https://example.org/x", ...over,
});
function course(over: Partial<TeachingCourse> = {}): TeachingCourse {
  return {
    id: "c1", title: "Forces", description: null, language: "en", state: "draft", ever_published: false, author_id: "u1",
    author_name: "Tia Teacher", updated_at: "2026-12-18T10:00:00Z", can_edit: true, can_manage: true, editors: [],
    sections: [
      { id: "s1", title: "Start", state: "published", available_from: null, available_until: null, in_order: false,
        items: [item("i1"), item("i2", { state: "draft" })] },
      { id: "s2", title: "Then", state: "draft", available_from: null, available_until: null, in_order: false, items: [] },
    ],
    ...over,
  };
}

const API = "/api/schools/sa/teaching";
let who: Me;
let current: TeachingCourse;
let calls: { method: string; url: string; body: unknown }[];
let answer: (method: string, url: string, body: unknown) => Response | null;

beforeEach(() => {
  setAccessToken(null);
  window.localStorage.clear();
  calls = [];
  answer = () => null;
  current = course();
  void i18n.changeLanguage("en");
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = typeof init?.body === "string" ? JSON.parse(init.body) : init?.body;
    calls.push({ method, url, body });
    const special = answer(method, url, body);
    if (special) return special;
    if (url === "/api/auth/refresh") return json(200, { access_token: "t", idle_timeout_seconds: null });
    if (url === "/api/auth/me") return json(200, who);
    if (url === `${API}/courses` && method === "GET") {
      return json(200, [{ ...current, sections: 2, items: 2 }]);
    }
    if (url === `${API}/courses` && method === "POST") return json(201, course({ id: "c9", title: (body as { title: string }).title }));
    if (url === `${API}/courses/c1/given`) return json(200, { assignments: [], warnings: [], reached: 0 });
    if (url.startsWith(`${API}/courses/c1`) && method === "GET" && !url.includes("/items/")) return json(200, current);
    if (url === `${API}/courses/c9`) return json(200, course({ id: "c9", sections: [] }));
    if (url === `${API}/courses/c1` && method === "PATCH") return json(200, (current = { ...current, ...(body as object) }));
    if (url === `${API}/courses/c1/order`) return json(200, current);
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

describe("order rules", () => {
  const order = [{ id: "a", items: ["1", "2", "3"] }, { id: "b", items: ["4"] }];
  it("moves sections and items, also across sections; dropping on an item below lands after it", () => {
    expect(moveSection(order, "b", 0).map((s) => s.id)).toEqual(["b", "a"]);
    expect(moveItem(order, "1", "a", 2)[0].items).toEqual(["2", "3", "1"]);
    expect(moveItem(order, "1", "b", Infinity)).toEqual([{ id: "a", items: ["2", "3"] }, { id: "b", items: ["4", "1"] }]);
    expect(dropOnItem(order, "1", "2")[0].items).toEqual(["2", "1", "3"]);
    expect(dropOnItem(order, "3", "1")[0].items).toEqual(["3", "1", "2"]);
    expect(dropOnItem(order, "4", "2")).toEqual([{ id: "a", items: ["1", "4", "2", "3"] }, { id: "b", items: [] }]);
    expect(moveItem(order, "nope", "a", 0)).toBe(order);
  });

  it("open now: published and inside the dates", () => {
    const now = Date.parse("2027-01-10T10:00:00Z");
    expect(openNow({ state: "published", available_from: null, available_until: null }, now)).toBe(true);
    expect(openNow({ state: "draft", available_from: null, available_until: null }, now)).toBe(false);
    expect(openNow({ state: "published", available_from: "2027-01-11T00:00:00Z", available_until: null }, now)).toBe(false);
    expect(openNow({ state: "published", available_from: null, available_until: "2027-01-10T10:00:00Z" }, now)).toBe(false);
  });
});

describe("page renderer and saved document", () => {
  const doc: PageDoc = {
    type: "doc", content: [
      { type: "heading", attrs: { level: 3 }, content: [{ type: "text", text: "Title" }] },
      { type: "paragraph", content: [
        { type: "text", text: "safe", marks: [{ type: "link", attrs: { href: "https://example.org" } }, { type: "bold" }] },
        { type: "text", text: "bad", marks: [{ type: "link", attrs: { href: "javascript:alert(1)" } }] },
      ] },
      { type: "script", content: [{ type: "text", text: "never" }] },
      { type: "image", attrs: { fileId: "f1", alt: "A wave" } },
      { type: "image", attrs: { fileId: "unknown", alt: "Lost" } },
    ],
  };

  it("builds only known elements; unsafe links are plain text; images only from this course", () => {
    const { container } = render(<PageView doc={doc} language="ar" mediaBase="https://media.test/m/" images={{ f1: "files/f1/w.png" }} />);
    expect(container.firstElementChild?.getAttribute("dir")).toBe("rtl");
    expect(screen.getByRole("heading", { level: 3, name: "Title" })).toBeTruthy();
    const link = screen.getByRole("link", { name: "safe" });
    expect(link.getAttribute("href")).toBe("https://example.org");
    expect(link.getAttribute("rel")).toBe("noopener noreferrer");
    expect(screen.queryByRole("link", { name: "bad" })).toBeNull();
    expect(screen.queryByText("never")).toBeNull();
    expect(screen.getByRole("img", { name: "A wave" }).getAttribute("src")).toBe("https://media.test/m/files/f1/w.png");
    expect(screen.queryByRole("img", { name: "Lost" })).toBeNull();
  });

  it("the saved document keeps no image address, size or link target", () => {
    const out = cleanDoc({ type: "doc", content: [
      { type: "image", attrs: { src: "https://media.test/x.png", alt: "A", title: "t", fileId: "f1", width: 30 } },
      { type: "paragraph", attrs: { textAlign: null }, content: [
        { type: "text", text: "x", marks: [{ type: "link", attrs: { href: "https://a.test", target: "_blank", rel: "x" } }] },
      ] },
      { type: "orderedList", attrs: { start: 1, type: null }, content: [] },
    ] });
    expect(out).toEqual({ type: "doc", content: [
      { type: "image", attrs: { fileId: "f1", alt: "A" } },
      { type: "paragraph", content: [{ type: "text", text: "x", marks: [{ type: "link", attrs: { href: "https://a.test" } }] }] },
      { type: "orderedList", content: [] },
    ] });
  });
});

describe("course builder screens (7a)", () => {
  it("a teacher has Courses in the menu, sees the list and creates a draft course", async () => {
    who = me(["teacher"]);
    open("/");
    fireEvent.click(await screen.findByRole("link", { name: "Courses" }));
    expect(await screen.findByRole("link", { name: "Forces" })).toBeTruthy();
    expect(screen.getByText("Draft")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "New course" }));
    const dialog = await screen.findByRole("dialog", { name: "New course" });
    fireEvent.change(within(dialog).getByLabelText("Title"), { target: { value: "Light" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Create the course" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.url === `${API}/courses`)).toBe(true));
    expect(calls.find((c) => c.method === "POST" && c.url === `${API}/courses`)?.body).toEqual({ title: "Light", language: "en" });
    expect(await screen.findByText("No section yet. Add the first one below.")).toBeTruthy();
  });

  it("publish, move an item down with the menu (keyboard way), delete only while never published", async () => {
    who = me(["teacher"]);
    open("/courses/c1");
    fireEvent.click(await screen.findByRole("button", { name: "Publish the course" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ state: "published" });
    expect(await screen.findByRole("button", { name: "Hide the course" })).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "More for Item i1" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Move down" }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/order"))).toBe(true));
    expect(calls.find((c) => c.url.endsWith("/order"))?.body).toEqual({ sections: [{ id: "s1", items: ["i2", "i1"] }, { id: "s2", items: [] }] });

    fireEvent.click(screen.getAllByRole("button", { name: "More" })[0]);
    expect(await screen.findByRole("menuitem", { name: "Delete the course" })).toBeTruthy();
  });

  it("a course published once offers no Delete; a read-only person sees no controls", async () => {
    who = me(["coordinator"]);
    current = course({ ever_published: true, state: "hidden", can_edit: false, can_manage: false });
    open("/courses/c1");
    expect(await screen.findByText("Hidden: students do not see this course. It stays here and can be published again.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Back to draft" })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Add to / })).toBeNull();
    expect(screen.queryByLabelText("New section title")).toBeNull();
    expect(screen.queryByRole("button", { name: "More for Item i1" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "More" }));
    expect(screen.queryByRole("menuitem", { name: "Delete the course" })).toBeNull();
  });

  it("See it as a student: only published parts; a link shows its address and opens in a new tab", async () => {
    who = me(["teacher"]);
    current = course({ state: "published", ever_published: true });
    open("/courses/c1");
    fireEvent.click(await screen.findByRole("button", { name: "See it as a student" }));
    expect(screen.getByRole("heading", { name: "Start" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Then" })).toBeNull();
    expect(screen.getByText("Item i1")).toBeTruthy();
    expect(screen.queryByText("Item i2")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Open Item i1" }));
    const dialog = await screen.findByRole("dialog", { name: "Item i1" });
    const a = within(dialog).getByRole("link", { name: "Open the link in a new tab" });
    expect(a.getAttribute("target")).toBe("_blank");
    expect(a.getAttribute("rel")).toBe("noopener noreferrer");
  });

  it("a picture opens in a sandboxed frame with a new-tab link; a PDF opens in a new tab; an office file is a download", async () => {
    who = me(["teacher"]);
    current = course({ sections: [{ id: "s1", title: "Start", state: "published", available_from: null, available_until: null, in_order: false,
      items: [
        item("f1", { kind: "file", url: null, file: { id: "x1", name: "wave.png", ext: "png", size: 2048, opens: "viewer" } }),
        item("f2", { kind: "file", url: null, file: { id: "x2", name: "plan.docx", ext: "docx", size: 2048, opens: "download" } }),
        item("f3", { kind: "file", url: null, file: { id: "x3", name: "notes.pdf", ext: "pdf", size: 2048, opens: "viewer" } }),
      ] }] });
    let n = 0;
    answer = (m, u) => {
      const hit = /\/items\/(f\d)\/open$/.exec(u);
      return m === "POST" && hit ? json(200, { url: `http://127.0.0.1:8100/launch?t=${hit[1]}-${++n}`, opens: hit[1] === "f2" ? "download" : "viewer", expires_in: 60 }) : null;
    };
    const close = () => {
      const closers = within(screen.getByRole("dialog")).getAllByRole("button", { name: "Close" });
      fireEvent.click(closers[closers.length - 1]);
    };
    open("/courses/c1");
    fireEvent.click(await screen.findByRole("button", { name: "Open Item f1" }));
    const frame = await screen.findByTitle("Content: Item f1");
    expect(frame.getAttribute("sandbox")).toBe("allow-scripts allow-same-origin");
    expect(frame.getAttribute("src")).toMatch(/launch\?t=f1-/);
    const tab = await screen.findByRole("link", { name: "Open it in a new tab" });
    expect(tab.getAttribute("target")).toBe("_blank");
    expect(tab.getAttribute("href")).not.toBe(frame.getAttribute("src")); // each link works once: its own
    close();
    fireEvent.click(screen.getByRole("button", { name: "Open Item f2" }));
    expect((await screen.findByRole("link", { name: "Download plan.docx" })).getAttribute("href")).toMatch(/launch\?t=f2-/);
    close();
    fireEvent.click(screen.getByRole("button", { name: "Open Item f3" }));
    const pdf = await screen.findByRole("link", { name: "Open notes.pdf in a new tab" });
    expect(pdf.getAttribute("target")).toBe("_blank");
    expect(pdf.getAttribute("rel")).toBe("noopener noreferrer");
    expect(screen.queryByTitle("Content: Item f3")).toBeNull();
  });

  it("a section's closing date before its opening date is refused in the dialog, nothing is saved", async () => {
    who = me(["teacher"]);
    open("/courses/c1");
    fireEvent.click(await screen.findByRole("button", { name: "More for section Start" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Edit the section" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit the section" });
    fireEvent.change(within(dialog).getByLabelText("Opens on (optional)"), { target: { value: "2026-12-20T08:00" } });
    fireEvent.change(within(dialog).getByLabelText("Closes on (optional)"), { target: { value: "2026-12-15T08:00" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByText("The closing date must come after the opening date.")).toBeTruthy();
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);
  });

  it("the page editor loads the page, shows Arabic right to left and saves JSON without addresses", async () => {
    who = me(["teacher"]);
    const page = { id: "p1", title: "Intro", language: "ar", can_edit: true, media_base: "https://media.test/m/", images: { f1: "files/f1/w.png" },
      doc: { type: "doc", content: [{ type: "paragraph", content: [{ type: "text", text: "مرحبا" }] }, { type: "image", attrs: { fileId: "f1", alt: "Wave" } }] } };
    answer = (m, u) => u === `${API}/courses/c1/items/p1/page` ? json(200, page)
      : m === "PATCH" && u === `${API}/courses/c1/items/p1` ? json(200, item("p1", { kind: "page" })) : null;
    const { container } = open("/courses/c1/pages/p1");
    expect(await screen.findByRole("heading", { name: "Page: Intro" })).toBeTruthy();
    await waitFor(() => expect(container.querySelector(".page-editor")?.textContent).toContain("مرحبا"));
    expect(container.querySelector(".page-editor")?.getAttribute("dir")).toBe("rtl");
    expect(screen.getByRole("toolbar", { name: "Formatting" })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: "Intro 2" } });
    fireEvent.click(screen.getByRole("button", { name: "Save the page" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
    const sent = calls.find((c) => c.method === "PATCH")?.body as { title: string; payload: { language: string; doc: PageDoc } };
    expect(sent.title).toBe("Intro 2");
    expect(sent.payload.language).toBe("ar");
    expect(JSON.stringify(sent.payload.doc)).not.toContain("media.test");
    expect(sent.payload.doc.content?.find((n) => n.type === "image")?.attrs).toEqual({ fileId: "f1", alt: "Wave" });
    expect(await screen.findByText("All changes saved")).toBeTruthy();
  });
});
