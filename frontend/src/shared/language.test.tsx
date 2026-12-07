import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import { AuthProvider } from "../auth/AuthContext";
import i18n from "./i18n";
import { deviceLanguage, LANG_KEY } from "./language";
import { setAccessToken, type Me, type SchoolRow } from "./api";

const school = (arabic: boolean): SchoolRow => ({
  id: "sa", name: "School A", slug: null, active: true, arabic_enabled: arabic, brand_color: null, assets: [], my_roles: ["teacher"],
});
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

let who: Me;
let calls: { method: string; url: string; body: unknown }[];
let saveReply: (language: string) => Response;

const me = (language: string | null, arabic = false): Me => ({
  id: "d1", email: "dana@example.test", role: "user", school_roles: ["teacher"], schools: [school(arabic)],
  display_name: "Dana Test", first_name: "Dana", last_name: "Test", username: null, email_unverified: false,
  must_change_password: false, language,
});

beforeEach(async () => {
  setAccessToken(null);
  calls = [];
  window.localStorage.clear();
  await i18n.changeLanguage("en");
  saveReply = (language) => json(200, { ...who, language });
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    calls.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (url === "/api/auth/refresh") return json(200, { access_token: "t", idle_timeout_seconds: null });
    if (url === "/api/auth/me") return json(200, who);
    if (url === "/api/auth/me/language" && method === "PATCH") {
      const language = (JSON.parse(String(init?.body)) as { language: string }).language;
      const r = saveReply(language);
      if (r.ok) who = { ...who, language };
      return r;
    }
    return json(404, { detail: "unknown" });
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const open = () => render(
  <MemoryRouter initialEntries={["/"]}>
    <AuthProvider>
      <App />
    </AuthProvider>
  </MemoryRouter>,
);
const withBrowser = (languages: string[]) => vi.spyOn(window.navigator, "languages", "get").mockReturnValue(languages);

describe("before sign-in: this device's last choice, else the browser, else English", () => {
  it("the device's last choice wins over the browser", () => {
    withBrowser(["en-US"]);
    window.localStorage.setItem(LANG_KEY, "fr");
    expect(deviceLanguage()).toBe("fr");
  });
  it("with no choice yet: the browser language when it is English or French", () => {
    withBrowser(["fr-CA", "en"]);
    expect(deviceLanguage()).toBe("fr");
    withBrowser(["en-GB"]);
    expect(deviceLanguage()).toBe("en");
  });
  it("any other browser language (including Arabic, which only a school can offer) gives English", () => {
    withBrowser(["de-DE"]);
    expect(deviceLanguage()).toBe("en");
    withBrowser(["ar-EG"]);
    expect(deviceLanguage()).toBe("en");
    withBrowser(["ar", "fr"]); // Arabic is skipped, the next supported one is used
    expect(deviceLanguage()).toBe("fr");
  });
  it("a junk stored value is ignored", () => {
    withBrowser(["fr"]);
    window.localStorage.setItem(LANG_KEY, "klingon");
    expect(deviceLanguage()).toBe("fr");
  });
});

describe("signed in: the language is kept on the account", () => {
  it("sign-in on another browser (nothing stored there) uses the saved language", async () => {
    who = me("fr");
    open();
    expect(await screen.findByRole("heading", { name: /Bienvenue, Dana/ })).toBeTruthy();
    expect(document.documentElement.lang).toBe("fr");
    expect(window.localStorage.getItem(LANG_KEY)).toBe("fr"); // and this device remembers it for the sign-in page
  });

  it("a reload keeps the language", async () => {
    who = me(null);
    const first = open();
    await screen.findByRole("heading", { name: /Welcome, Dana/ });
    fireEvent.click(screen.getByRole("button", { name: "Français" }));
    await screen.findByRole("heading", { name: /Bienvenue, Dana/ });
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH" && c.url === "/api/auth/me/language")).toBe(true));
    first.unmount();
    await i18n.changeLanguage("en"); // a reload starts from scratch...
    window.localStorage.clear(); // ...even with the device memory gone: the account has it
    open();
    expect(await screen.findByRole("heading", { name: /Bienvenue, Dana/ })).toBeTruthy();
  });

  it("choosing a language in the header saves it on the account (and on this device)", async () => {
    who = me("fr");
    open();
    await screen.findByRole("heading", { name: /Bienvenue, Dana/ });
    fireEvent.click(screen.getByRole("button", { name: "English" }));
    await screen.findByRole("heading", { name: /Welcome, Dana/ });
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ language: "en" }));
    expect(window.localStorage.getItem(LANG_KEY)).toBe("en");
    expect(who.language).toBe("en");
  });

  it("if saving fails the page keeps the choice and nothing breaks", async () => {
    who = me("en");
    saveReply = () => json(500, { detail: "down" });
    open();
    await screen.findByRole("heading", { name: /Welcome, Dana/ });
    fireEvent.click(screen.getByRole("button", { name: "Français" }));
    await screen.findByRole("heading", { name: /Bienvenue, Dana/ });
  });
});

describe("Arabic only where the school offers it", () => {
  it("a person who chose Arabic sees English when the school has Arabic off", async () => {
    who = me("ar", false);
    open();
    await screen.findByRole("heading", { name: /Welcome, Dana/ });
    await waitFor(() => expect(document.documentElement.lang).toBe("en"));
    expect(document.documentElement.dir).toBe("ltr");
    expect(screen.queryByRole("button", { name: /العربية/ })).toBeNull();
  });

  it("and sees Arabic (right to left) where the school offers it", async () => {
    who = me("ar", true);
    open();
    await waitFor(() => expect(document.documentElement.lang).toBe("ar"));
    expect(document.documentElement.dir).toBe("rtl");
    expect(screen.getByRole("button", { name: /العربية/ })).toBeTruthy();
  });

  it("a school turning Arabic off while it is chosen: the account keeps 'ar', the screen shows English", async () => {
    who = me("ar", true);
    const first = open();
    await waitFor(() => expect(document.documentElement.lang).toBe("ar"));
    first.unmount();
    who = me("ar", false); // the school switched Arabic off; the person reloads
    open();
    await waitFor(() => expect(document.documentElement.lang).toBe("en"));
    expect(who.language).toBe("ar");
    expect(calls.some((c) => c.method === "PATCH")).toBe(false); // the fallback is not a new choice, nothing is overwritten
  });
});
