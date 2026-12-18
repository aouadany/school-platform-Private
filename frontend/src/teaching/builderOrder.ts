import type { TeachingCourse } from "../shared/api";

/** The order of a course as the server takes it: every section once, every item once (group 7a). */
export type Order = { id: string; items: string[] }[];

export function orderOf(course: TeachingCourse): Order {
  return course.sections.map((s) => ({ id: s.id, items: s.items.map((i) => i.id) }));
}

/** Move a section to position `to` (0 = first). */
export function moveSection(order: Order, id: string, to: number): Order {
  const from = order.findIndex((s) => s.id === id);
  if (from < 0) return order;
  const out = order.slice();
  const [s] = out.splice(from, 1);
  out.splice(Math.max(0, Math.min(to, out.length)), 0, s);
  return out;
}

/** Move an item into `section` at position `to` (to = Infinity: at the end). */
export function moveItem(order: Order, itemId: string, section: string, to: number): Order {
  const out = order.map((s) => ({ id: s.id, items: s.items.filter((i) => i !== itemId) }));
  const target = out.find((s) => s.id === section);
  if (!target || !order.some((s) => s.items.includes(itemId))) return order;
  target.items.splice(Math.max(0, Math.min(to, target.items.length)), 0, itemId);
  return out;
}

/** Where an item lands when dropped on another item: in front of it, or just after it when it comes from above it in the
 *  same section (so dragging one step down works). */
export function dropOnItem(order: Order, itemId: string, targetId: string): Order {
  const section = order.find((s) => s.items.includes(targetId));
  if (!section || itemId === targetId) return order;
  const from = section.items.indexOf(itemId);
  const at = section.items.indexOf(targetId);
  const t = section.items.filter((i) => i !== itemId).indexOf(targetId);
  return moveItem(order, itemId, section.id, from >= 0 && from < at ? t + 1 : t);
}

export function sameOrder(a: Order, b: Order): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}
