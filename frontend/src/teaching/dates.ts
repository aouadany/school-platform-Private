/** "2027-01-10T08:00" (the person's own time) from an ISO date, and back. */
export function toLocalInput(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}
export function fromLocalInput(v: string): string | null {
  return v ? new Date(v).toISOString() : null;
}

/** A date field the browser shows half typed (a day without a time) reads as empty: refuse it instead of saving "no date"
 *  (tester 2026-12-18). Fields are found by id: `${idp}-from` and `${idp}-until`. */
export function datesProblem(idp: string, from: string, until: string): string | null {
  const half = [`${idp}-from`, `${idp}-until`].some((id) => (document.getElementById(id) as HTMLInputElement | null)?.validity.badInput);
  if (half) return "teaching.error.dateIncomplete";
  if (from && until && from >= until) return "teaching.error.dates";
  return null;
}
