import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import "../shared/i18n";
import i18n from "../shared/i18n";
import { setAccessToken, type UserRow } from "../shared/api";
import { chooseFromMore } from "./more-menu";
import { UsersPage } from "./UsersPage";

function row(id: string, name: string, over: Partial<UserRow> = {}): UserRow {
  return {
    id, email: `${id}@example.test`, username: null, role: "user", school_roles: [], memberships: [], children: [], parents: [], teachers: [],
    display_name: name, first_name: name, last_name: null, active: true, must_change_password: false, can_manage: true, ...over,
  };
}

const PARENT = row("p1", "Pat Parent", { school_roles: ["parent"] });
const COORD = row("c1", "Cleo Coordinator", { school_roles: ["coordinator"] });
const KID = row("s1", "Sam Student", { school_roles: ["student"] });
const OTHER = row("x1", "Olga Other", { school_roles: ["teacher"], can_manage: false });

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

let historyStatus = 200;
beforeEach(() => {
  setAccessToken("t");
  historyStatus = 200;
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url.includes("/password-history")) {
      return historyStatus === 200
        ? json(200, [
          { kind: "staff_reset", actor_id: "t1", actor_name: "Tom Teacher", created_at: "2026-12-07T10:00:00Z" },
          { kind: "own_change", actor_id: "s1", actor_name: null, created_at: "2026-12-06T09:00:00Z" },
          { kind: "account_created", actor_id: "a1", actor_name: "Ada Admin", created_at: "2026-12-05T08:00:00Z" },
        ])
        : json(historyStatus, { detail: "no" });
    }
    if (url.includes("/teachers")) return json(200, []);
    if (url.includes("/parent-links")) return json(200, []);
    if (url.includes("/roles")) return json(200, []);
    if (url.startsWith("/api/schools/s1/users")) return json(200, [PARENT, COORD, KID, OTHER]);
    return json(404, { detail: "unknown" });
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  void i18n.changeLanguage("en");
});

async function openAndClose(person: string, item: string, dialogName: RegExp) {
  render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
  const more = await screen.findByRole("button", { name: `More actions for ${person}` });
  await chooseFromMore(person, item);
  const dialog = await screen.findByRole("dialog", { name: dialogName });
  // Close with the Close button in the footer (the header cross has the same name; take the last).
  const closers = within(dialog).getAllByRole("button", { name: /^(Close|Cancel)$/ });
  fireEvent.click(closers[closers.length - 1]);
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(document.activeElement).toBe(more);
}

describe("closing a dialog opened from the More menu returns focus to that row's More button", () => {
  it("Assign teachers", async () => {
    await openAndClose("Cleo Coordinator", "Assign teachers to Cleo Coordinator", /Teachers of Cleo/);
  });
  it("Edit roles", async () => {
    await openAndClose("Sam Student", "Edit roles of Sam Student", /Roles of Sam/);
  });
  it("Link a child", async () => {
    await openAndClose("Pat Parent", "Link a child to Pat Parent", /Children of Pat/);
  });
  it("Password history", async () => {
    await openAndClose("Sam Student", "Password history of Sam Student", /Password history of Sam/);
  });
  it("also with Escape", async () => {
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    const more = await screen.findByRole("button", { name: "More actions for Sam Student" });
    await chooseFromMore("Sam Student", "Edit roles of Sam Student");
    await screen.findByRole("dialog");
    fireEvent.keyDown(document, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(document.activeElement).toBe(more);
  });
});

describe("Password history dialog", () => {
  it("shows date, kind and who, in English, and never a password", async () => {
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    await chooseFromMore("Sam Student", "Password history of Sam Student");
    const d = await screen.findByRole("dialog", { name: "Password history of Sam Student" });
    await within(d).findByText("Reset by a teacher or coordinator");
    expect(within(d).getByText("Changed by the person")).toBeTruthy();
    expect(within(d).getByText("Account created")).toBeTruthy();
    expect(within(d).getByText("Tom Teacher")).toBeTruthy();
    expect(within(d).getByText("Ada Admin")).toBeTruthy();
    expect(within(d).getByText("The person themself")).toBeTruthy();
    expect(within(d).getAllByRole("row")).toHaveLength(4);
    expect(d.textContent ?? "").not.toMatch(/temp|secret/i);
  });

  it("is translated to French", async () => {
    await i18n.changeLanguage("fr");
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    fireEvent.click(await screen.findByRole("button", { name: "Plus d'actions pour Sam Student" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Historique des mots de passe de Sam Student" }));
    const d = await screen.findByRole("dialog", { name: "Historique des mots de passe de Sam Student" });
    expect(await within(d).findByText("Réinitialisé par un enseignant ou un coordinateur")).toBeTruthy();
    expect(within(d).getByText("Compte créé")).toBeTruthy();
    expect(within(d).getByText("Modifié par la personne")).toBeTruthy();
  });

  it("is offered only on rows the person may manage", async () => {
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    fireEvent.click(await screen.findByRole("button", { name: "More actions for Olga Other" }));
    expect(screen.queryByRole("menuitem", { name: /Password history/ })).toBeNull();
  });

  it("says so when the server refuses", async () => {
    historyStatus = 404;
    render(<UsersPage schoolId="s1" myRoles={["school_admin"]} />);
    await chooseFromMore("Sam Student", "Password history of Sam Student");
    const d = await screen.findByRole("dialog");
    expect(await within(d).findByRole("alert")).toBeTruthy();
  });
});
