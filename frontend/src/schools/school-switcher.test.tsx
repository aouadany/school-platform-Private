import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import "../shared/i18n";
import type { SchoolRow } from "../shared/api";

const state: { role: string; schools: SchoolRow[]; current: SchoolRow | null; allPeople: boolean; showSwitcher: boolean } = {
  role: "user", schools: [], current: null, allPeople: false, showSwitcher: false,
};
const select = vi.fn();

vi.mock("../auth/AuthContext", () => ({ useAuth: () => ({ user: { role: state.role } }) }));
vi.mock("./SchoolContext", () => ({
  ALL: "all",
  useSchool: () => ({ schools: state.schools, current: state.current, allPeople: state.allPeople, showSwitcher: state.showSwitcher, select }),
}));

import { SchoolSwitcher } from "./SchoolSwitcher";

const school = (id: string, name: string): SchoolRow => ({
  id, name, slug: null, active: true, arabic_enabled: false, brand_color: null, assets: [], my_roles: ["teacher"],
});

afterEach(() => {
  cleanup();
  select.mockReset();
});

describe("school switcher", () => {
  it("is not shown to a person with one school", () => {
    Object.assign(state, { role: "user", schools: [school("a", "A")], current: school("a", "A"), showSwitcher: false });
    render(<SchoolSwitcher />);
    expect(screen.queryByLabelText("School")).toBeNull();
  });

  it("is shown with more than one school and changes the selected school", () => {
    Object.assign(state, { role: "user", schools: [school("a", "School A"), school("b", "School B")], current: school("a", "School A"), showSwitcher: true });
    render(<SchoolSwitcher />);
    const sel = screen.getByLabelText("School") as HTMLSelectElement;
    expect(Array.from(sel.options).map((o) => o.text)).toEqual(["School A", "School B"]);
    fireEvent.change(sel, { target: { value: "b" } });
    expect(select).toHaveBeenCalledWith("b");
  });

  it("offers the owner an All people choice", () => {
    Object.assign(state, { role: "owner", schools: [school("a", "School A")], current: school("a", "School A"), showSwitcher: true });
    render(<SchoolSwitcher />);
    const sel = screen.getByLabelText("School") as HTMLSelectElement;
    expect(Array.from(sel.options).map((o) => o.text)).toEqual(["All people (owner)", "School A"]);
  });
});
