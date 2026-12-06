/** What a person is. The server decides (owner 2026-12-06): `role` is only the platform level ("owner" | "user"); school
 *  roles come from memberships (`school_roles`, several allowed). Parent is an explicit role like the others.
 *  Screens use these helpers, never `role` alone, for anything below the owner. */
export interface Person {
  role: string;
  school_roles: string[];
}

export function heldRoles(p: Person): string[] {
  if (p.role === "owner") return ["owner"];
  return [...p.school_roles];
}

export function hasAnyRole(p: Person, roles: string[]): boolean {
  const held = heldRoles(p);
  return roles.some((r) => held.includes(r));
}

/** Translation keys (roles.*) for the roles a person holds; "none" until a school gives them one. */
export function roleKeys(p: Person): string[] {
  const held = heldRoles(p);
  return (held.length ? held : ["none"]).map((r) => `roles.${r}`);
}

/** A person whose only role is student cannot edit their own name (their school does). */
export function isStudentOnly(p: Person): boolean {
  return p.role !== "owner" && p.school_roles.length === 1 && p.school_roles[0] === "student";
}
