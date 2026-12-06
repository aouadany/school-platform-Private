import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import { AuthProvider } from "../auth/AuthContext";
import "../shared/i18n";
import type { Me, SchoolRow } from "../shared/api";
import { setAccessToken } from "../shared/api";

/** Route guards and School settings follow the SELECTED school (tester round 1, group 3). */

const school = (id: string, name: string, roles: string[], over: Partial<SchoolRow> = {}): SchoolRow => ({
  id, name, slug: null, active: true, arabic_enabled: false, brand_color: null, assets: [], my_roles: roles, ...over,
});

function me(schools: SchoolRow[]): Me {
  return {
    id: "d1", email: "dana@example.test", role: "user", school_roles: Array.from(new Set(schools.flatMap((s) => s.my_roles))),
    schools, display_name: "Dana Test", first_name: "Dana", last_name: "Test", username: null,
    email_unverified: false, must_change_password: false,
  };
}

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

let who: Me;
let calls: string[];
let patchReply: (body: Record<string, unknown>) => Me | null;

beforeEach(() => {
  setAccessToken(null);
  calls = [];
  patchReply = () => null;
  window.localStorage.clear();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      calls.push(`${method} ${url}`);
      if (url === "/api/auth/refresh") return json(200, { access_token: "t", idle_timeout_seconds: null });
      if (url === "/api/auth/me") return json(200, who);
      if (url.endsWith("/settings") && method === "PATCH") {
        const next = patchReply(JSON.parse(String(init?.body)));
        if (next) who = next;
        return json(200, {});
      }
      if (/\/assets\//.test(url) && method === "GET") return new Response(new Blob(["x"]), { status: 200 });
      if (url.includes("/users")) return json(200, []);
      return json(404, { detail: "unknown" });
    }),
  );
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: vi.fn(() => "blob:fake"), revokeObjectURL: vi.fn() }));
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

const A = () => school("sa", "School A", ["teacher"]);
const B = () => school("sb", "School B", ["school_admin"]);

describe("route guards use the roles in the selected school", () => {
  it("Dana (teacher in A, admin in B) with School A selected: People and School settings are not allowed, and call nothing", async () => {
    who = me([A(), B()]);
    window.localStorage.setItem("sp-school", "sa");
    const first = open("/people");
    expect(await screen.findByRole("heading", { name: "Not allowed" })).toBeTruthy();
    first.unmount();
    open("/school/settings");
    expect(await screen.findByRole("heading", { name: "Not allowed" })).toBeTruthy();
    expect(calls.filter((c) => c.includes("/users") || c.includes("/settings") || c.includes("/assets"))).toEqual([]);
  });

  it("the same person with School B selected opens People", async () => {
    who = me([A(), B()]);
    window.localStorage.setItem("sp-school", "sb");
    open("/people");
    await waitFor(() => expect(calls.some((c) => c.startsWith("GET /api/schools/sb/users"))).toBe(true));
    expect(screen.queryByRole("heading", { name: "Not allowed" })).toBeNull();
  });

  it("a coordinator of A who is only a teacher in B: My teachers is allowed in A, not in B", async () => {
    who = me([school("sa", "School A", ["coordinator"]), school("sb", "School B", ["teacher"])]);
    window.localStorage.setItem("sp-school", "sb");
    expect(await (async () => { open("/my-teachers"); return screen.findByRole("heading", { name: "Not allowed" }); })()).toBeTruthy();
  });
});

describe("School settings", () => {
  it("opens with the saved values of the selected school (name, Arabic box, colour)", async () => {
    who = me([
      school("sa", "School A", ["school_admin"], { arabic_enabled: true, brand_color: "#0e3a5f" }),
      school("sb", "School B", ["school_admin"], { arabic_enabled: false, brand_color: "#aa3300" }),
    ]);
    window.localStorage.setItem("sp-school", "sa");
    const first = open("/school/settings");
    await waitFor(() => expect((screen.getByLabelText("School name") as HTMLInputElement).value).toBe("School A"));
    expect((screen.getByLabelText(/Offer Arabic/) as HTMLInputElement).checked).toBe(true);
    expect((document.getElementById("ss-colour") as HTMLInputElement).value).toBe("#0e3a5f");
    first.unmount();
    window.localStorage.setItem("sp-school", "sb");
    open("/school/settings");
    await waitFor(() => expect((screen.getByLabelText("School name") as HTMLInputElement).value).toBe("School B"));
    expect((screen.getByLabelText(/Offer Arabic/) as HTMLInputElement).checked).toBe(false);
    expect((document.getElementById("ss-colour") as HTMLInputElement).value).toBe("#aa3300");
  });

  it("switching school in the header reloads the form with the other school's values", async () => {
    who = me([
      school("sa", "School A", ["school_admin"], { brand_color: "#0e3a5f" }),
      school("sb", "School B", ["school_admin"], { brand_color: "#aa3300" }),
    ]);
    window.localStorage.setItem("sp-school", "sa");
    open("/school/settings");
    await waitFor(() => expect((screen.getByLabelText("School name") as HTMLInputElement).value).toBe("School A"));
    fireEvent.change(screen.getByLabelText("School"), { target: { value: "sb" } });
    await waitFor(() => expect((screen.getByLabelText("School name") as HTMLInputElement).value).toBe("School B"));
    expect((document.getElementById("ss-colour") as HTMLInputElement).value).toBe("#aa3300");
  });

  it("shows a button in the preview, with readable text on it", async () => {
    who = me([school("sa", "School A", ["school_admin"])]);
    open("/school/settings");
    fireEvent.change(await screen.findByLabelText(/Brand colour/), { target: { value: "#ffff00" } });
    const button = await screen.findByTestId("preview-button");
    expect(button.textContent).toBe("A button");
    expect(button.style.background).not.toBe("");
  });

  it("saving Arabic updates the header language switcher at once, without a reload", async () => {
    who = me([school("sa", "School A", ["school_admin"])]);
    patchReply = (body) => me([school("sa", "School A", ["school_admin"], { arabic_enabled: Boolean(body.arabic_enabled) })]);
    open("/school/settings");
    await screen.findByLabelText(/Offer Arabic/);
    expect(screen.queryByRole("button", { name: /العربية/ })).toBeNull();
    fireEvent.click(screen.getByLabelText(/Offer Arabic/));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("button", { name: /العربية/ })).toBeTruthy();
    expect(calls.filter((c) => c === "GET /api/auth/me").length).toBeGreaterThanOrEqual(2); // the account was read again
    fireEvent.click(screen.getByLabelText(/Offer Arabic/)); // off again
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: /العربية/ })).toBeNull());
  });

  it("uploading a logo shows it in the header and in the card, and Remove takes it away, at once", async () => {
    who = me([school("sa", "School A", ["school_admin"])]);
    const base = globalThis.fetch as unknown as (u: string, i?: RequestInit) => Promise<Response>;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      if (url === "/api/schools/sa/assets/logo" && method === "PUT") {
        who = me([school("sa", "School A", ["school_admin"], { assets: ["logo"] })]);
        return json(200, {});
      }
      if (url === "/api/schools/sa/assets/logo" && method === "DELETE") {
        who = me([school("sa", "School A", ["school_admin"])]);
        return json(200, {});
      }
      return base(url, init);
    }));
    const { container } = open("/school/settings");
    const input = (await screen.findByLabelText(/Upload .*logo/i)) as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File(["x"], "logo.png", { type: "image/png" })] } });
    await waitFor(() => expect(container.querySelectorAll("img").length).toBe(2)); // header + card
    fireEvent.click(await screen.findByRole("button", { name: /Remove .*logo/i }));
    await waitFor(() => expect(container.querySelectorAll("img").length).toBe(0));
    expect(screen.getAllByText("No image yet.").length).toBeGreaterThan(0);
  });
});
