import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import i18n from "../shared/i18n";
import { setAccessToken, type ImportPreview } from "../shared/api";
import { ImportPage } from "./ImportPage";

const CURRENT = { id: "s1", name: "School One" };
vi.mock("../schools/SchoolContext", () => ({ useSchool: () => ({ current: CURRENT, myRoles: ["school_admin"], select: vi.fn() }) }));

function json(status: number, body: unknown, code?: string, detail?: string): Response {
  return new Response(JSON.stringify(code ? { detail: detail ?? "x", error_code: code } : body), {
    status, headers: { "Content-Type": "application/json" },
  });
}

const READY: ImportPreview = {
  total: 2, ok: 2, errors: 0, can_confirm: true, new_classes: ["7A"], warnings: [], duplicates: 0,
  rows: [
    { row: 2, role: "student", first_name: "Rami", last_name: "Haddad", email: "", username: "", class_name: "7A", new_class: true, generated_username: "rami.haddad", duplicate: null, problems: [] },
    { row: 3, role: "teacher", first_name: "Nora", last_name: "Teacher", email: "nora@example.test", username: "", class_name: "7A", new_class: true, generated_username: "", duplicate: null, problems: [] },
  ],
};
const BAD: ImportPreview = {
  total: 3, ok: 1, errors: 2, can_confirm: false, new_classes: [], warnings: [], duplicates: 0,
  rows: [
    { row: 2, role: "student", first_name: "Ann", last_name: "Kid", email: "", username: "", class_name: "7A", new_class: false, generated_username: "", duplicate: null, problems: [] },
    { row: 3, role: null, first_name: "Bo", last_name: "Kid", email: "", username: "", class_name: "7A", new_class: false, generated_username: "", duplicate: null, problems: ["unknown_role"] },
    { row: 4, role: "student", first_name: "Cy", last_name: "Kid", email: "s.a@example.test", username: "", class_name: "", new_class: false, generated_username: "", duplicate: null, problems: ["email_taken", "student_no_class"] },
  ],
};

let calls: { method: string; url: string; body: unknown }[];
let previewResponse: () => Response;
let confirmResponse: () => Response;
const created = vi.fn(() => "blob:logins");

beforeEach(() => {
  setAccessToken("t");
  calls = [];
  previewResponse = () => json(200, READY);
  confirmResponse = () => new Response(new Blob(["xlsx"]), { status: 200, headers: { "X-Import-Students": "1", "X-Import-Teachers": "1", "X-Import-Classes": "1" } });
  void i18n.changeLanguage("en");
  created.mockClear();
  Object.assign(URL, { createObjectURL: created, revokeObjectURL: vi.fn() });
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ method: init?.method ?? "GET", url, body: init?.body });
    if (url.startsWith("/api/schools/s1/import/template")) return new Response(new Blob(["tpl"]), { status: 200 });
    if (url === "/api/schools/s1/import/preview") return previewResponse();
    if (url.startsWith("/api/schools/s1/import/confirm")) return confirmResponse();
    return json(404, {});
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function open() {
  render(<MemoryRouter><ImportPage /></MemoryRouter>);
}
function pick(name = "people.csv") {
  const input = screen.getByLabelText("Excel or CSV file") as HTMLInputElement;
  fireEvent.change(input, { target: { files: [new File(["role\n"], name, { type: "text/csv" })] } });
}

describe("Import page", () => {
  it("offers the template in English and French", async () => {
    open();
    fireEvent.click(screen.getByRole("button", { name: "Download the template (French)" }));
    await waitFor(() => expect(calls.some((c) => c.url === "/api/schools/s1/import/template?lang=fr")).toBe(true));
    fireEvent.click(screen.getByRole("button", { name: "Download the template (English)" }));
    await waitFor(() => expect(calls.some((c) => c.url === "/api/schools/s1/import/template?lang=en")).toBe(true));
  });

  it("checks a file, shows the rows, and creates everything only after confirming", async () => {
    open();
    expect((screen.getByRole("button", { name: "Check the file" }) as HTMLButtonElement).disabled).toBe(true);
    pick();
    fireEvent.click(screen.getByRole("button", { name: "Check the file" }));
    expect(await screen.findByText("2 rows: 2 ready, 0 need fixing.")).toBeTruthy();
    expect(screen.getByText("This import will create 1 new class: 7A.")).toBeTruthy();
    expect(screen.getByText("Rami Haddad")).toBeTruthy();
    expect(screen.getByText("rami.haddad (will be made)")).toBeTruthy(); // the username that will be made is shown
    expect(calls.filter((c) => c.url.includes("/confirm"))).toHaveLength(0); // checking creates nothing
    const body = calls.find((c) => c.url.endsWith("/preview"))!.body as FormData;
    expect((body.get("file") as File).name).toBe("people.csv");

    fireEvent.click(screen.getByRole("button", { name: "Create 2 people" }));
    expect(await screen.findByText("Import finished")).toBeTruthy();
    expect(screen.getByText("Created 1 students, 1 teachers and 1 new classes.")).toBeTruthy();
    expect(calls.find((c) => c.url.startsWith("/api/schools/s1/import/confirm"))!.url).toContain("lang=en");
    // The logins file is handed over by a button, once; it is saved from memory.
    fireEvent.click(screen.getByRole("button", { name: "Download the logins file" }));
    expect(created).toHaveBeenCalled();
    expect(await screen.findByText("The logins file has been saved.")).toBeTruthy();
  });

  it("shows every problem in words, hides the good rows by default, and will not create", async () => {
    previewResponse = () => json(200, BAD);
    open();
    pick();
    fireEvent.click(screen.getByRole("button", { name: "Check the file" }));
    expect(await screen.findByText("3 rows: 1 ready, 2 need fixing.")).toBeTruthy();
    expect(screen.getByText("The role is not recognised. Use student or teacher.")).toBeTruthy();
    expect(screen.getByText("This email can't be used for a new account.")).toBeTruthy();
    expect(screen.getByText("A student needs a class.")).toBeTruthy();
    expect(screen.queryByText("Ann Kid")).toBeNull(); // only the rows that need fixing
    expect(screen.getAllByText("Needs fixing")).toHaveLength(2);    // in words, not colour alone
    fireEvent.click(screen.getByRole("checkbox", { name: "Show only the rows that need fixing" }));
    expect(screen.getByText("Ann Kid")).toBeTruthy();
    expect(within(screen.getByRole("table")).getByText("Ready")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Create 3 people" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("shows an amber, non-blocking warning when rows share a password", async () => {
    previewResponse = () => json(200, { ...READY, warnings: [{ code: "shared_password", count: 2 }] });
    open();
    pick();
    fireEvent.click(screen.getByRole("button", { name: "Check the file" }));
    expect(await screen.findByText(/2 rows use the same password/)).toBeTruthy();
    expect(screen.getByText("Warning:")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Create 2 people" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it.each([
    ["import_missing_columns", "last_name", "The file has no column for: last_name."],
    ["import_csv_encoding", undefined, "Save as CSV UTF-8, or use .xlsx."],
    ["import_too_many_rows", undefined, "The file has more than 2,000 rows. Split it into smaller files."],
    ["import_file_type", undefined, "Use an .xlsx or .csv file."],
  ])("explains %s in plain words", async (code, detail, words) => {
    previewResponse = () => json(422, {}, code, detail);
    open();
    pick();
    fireEvent.click(screen.getByRole("button", { name: "Check the file" }));
    expect((await screen.findByRole("alert")).textContent).toContain(words);
  });

  it("says when nothing was created because something changed", async () => {
    open();
    pick();
    fireEvent.click(screen.getByRole("button", { name: "Check the file" }));
    await screen.findByText("2 rows: 2 ready, 0 need fixing.");
    confirmResponse = () => json(409, {}, "import_conflict");
    fireEvent.click(screen.getByRole("button", { name: "Create 2 people" }));
    expect((await screen.findByRole("alert")).textContent).toContain("nothing was created");
    expect(screen.queryByText("Import finished")).toBeNull();
  });

  it("works in French (the logins file is asked for in French too)", async () => {
    await i18n.changeLanguage("fr");
    open();
    const input = screen.getByLabelText("Fichier Excel ou CSV") as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File(["x"], "classe.xlsx")] } });
    fireEvent.click(screen.getByRole("button", { name: "Vérifier le fichier" }));
    expect(await screen.findByText("2 lignes : 2 prêtes, 0 à corriger.")).toBeTruthy();
    expect(screen.getByText("Élève")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Créer 2 personnes" }));
    await screen.findByText("Import terminé");
    expect(calls.find((c) => c.url.startsWith("/api/schools/s1/import/confirm"))!.url).toContain("lang=fr");
  });
  it("flags possible duplicates in amber and needs a tick before creating", async () => {
    const dup: ImportPreview = {
      ...READY, duplicates: 2,
      rows: [
        { ...READY.rows[0], duplicate: { name: "Rami Haddad", class_name: "7A", row: null } },
        { ...READY.rows[1], role: "student", duplicate: { name: "Rami Haddad", class_name: null, row: 2 } },
      ],
    };
    previewResponse = () => json(200, dup);
    open();
    pick();
    fireEvent.click(screen.getByRole("button", { name: "Check the file" }));
    expect(await screen.findByText("Possible duplicate: Rami Haddad is already in 7A.")).toBeTruthy();
    expect(screen.getByText("Possible duplicate: Rami Haddad is also on row 2 of this file.")).toBeTruthy();
    expect(screen.getAllByText("Warning:").length).toBeGreaterThan(0);
    const create = screen.getByRole("button", { name: "Create 2 people" }) as HTMLButtonElement;
    expect(create.disabled).toBe(true); // until the person says they checked
    fireEvent.click(screen.getByRole("checkbox", { name: "I checked the possible duplicates; create these people anyway" }));
    expect(create.disabled).toBe(false);
    fireEvent.click(create);
    await screen.findByText("Import finished");
    expect(calls.find((c) => c.url.startsWith("/api/schools/s1/import/confirm"))!.url).toContain("duplicates_ok=true");
  });

  it("shows no duplicate tick when there is no possible duplicate", async () => {
    open();
    pick();
    fireEvent.click(screen.getByRole("button", { name: "Check the file" }));
    await screen.findByText("2 rows: 2 ready, 0 need fixing.");
    expect(screen.queryByRole("checkbox", { name: /possible duplicates/ })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Create 2 people" }));
    await screen.findByText("Import finished");
    expect(calls.find((c) => c.url.startsWith("/api/schools/s1/import/confirm"))!.url).not.toContain("duplicates_ok");
  });

  it("explains a refusal for unchecked duplicates", async () => {
    open();
    pick();
    fireEvent.click(screen.getByRole("button", { name: "Check the file" }));
    await screen.findByText("2 rows: 2 ready, 0 need fixing.");
    confirmResponse = () => json(422, {}, "import_needs_duplicate_ok");
    fireEvent.click(screen.getByRole("button", { name: "Create 2 people" }));
    expect((await screen.findByRole("alert")).textContent).toContain("checked the possible duplicates");
  });

  it("shows duplicates in French", async () => {
    await i18n.changeLanguage("fr");
    previewResponse = () => json(200, { ...READY, duplicates: 1, rows: [{ ...READY.rows[0], duplicate: { name: "Léa Bernard", class_name: "7A", row: null } }, READY.rows[1]] });
    open();
    fireEvent.change(screen.getByLabelText("Fichier Excel ou CSV"), { target: { files: [new File(["x"], "c.csv")] } });
    fireEvent.click(screen.getByRole("button", { name: "Vérifier le fichier" }));
    expect(await screen.findByText("Doublon possible : Léa Bernard est déjà dans 7A.")).toBeTruthy();
  });
});
