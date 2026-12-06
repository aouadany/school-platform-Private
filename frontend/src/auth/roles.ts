/** What a person is. The server decides (owner 2026-12-06): `role` is only the platform level ("owner" | "user"), school
 *  roles come from memberships (`school_roles`, several allowed) and "parent" from having linked children (`is_parent`).
 *  Screens use these helpers, never `role` alone, for anything below the owner. */
export interface Person {
  role: string;
  school_roles: string[];
  is_parent: boolean;
  parent_account?: boolean;
}

export function heldRoles(p: Person): string[] {
  if (p.role === "owner") return ["owner"];
  return [...p.school_roles, ...(p.is_parent ? ["parent"] : [])];
}

export function hasAnyRole(p: Person, roles: string[]): boolean {
  const held = heldRoles(p);
  return roles.some((r) => held.includes(r));
}

/** Translation keys (roles.*) for the roles a person holds; "none" until a school gives them one. */
export function roleKeys(p: Person): string[] {
  const held = heldRoles(p);
  // Created as a parent and no child linked (yet, or any more): still a parent, said so.
  if (held.length === 0 && p.parent_account) return ["roles.parentNoChild"];
  return (held.length ? held : ["none"]).map((r) => `roles.${r}`);
}

/** A person whose only role is student cannot edit their own name (their school does). */
export function isStudentOnly(p: Person): boolean {
  return p.role !== "owner" && p.school_roles.length === 1 && p.school_roles[0] === "student";
}
