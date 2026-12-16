/** Grant dates are whole days for people and exact times for the server (group 5b).
 *  - A start date means "from the beginning of that day" (local time).
 *  - An end date means "up to and including that day": it is sent as the beginning of the NEXT day, because the server
 *    treats the end as the first moment the course is no longer available.
 *  `<input type="date">` values are "YYYY-MM-DD". */

function pad(n: number): string {
  return String(n).padStart(2, "0");
}

function localDay(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function midnight(day: string): Date {
  const [y, m, d] = day.split("-").map(Number);
  return new Date(y, m - 1, d);
}

export function todayInput(): string {
  return localDay(new Date());
}

export function startIso(day: string): string {
  return midnight(day).toISOString();
}

export function endIso(day: string): string {
  const next = midnight(day);
  next.setDate(next.getDate() + 1);
  return next.toISOString();
}

/** The date input value for a stored start. */
export function startInput(iso: string): string {
  return localDay(new Date(iso));
}

/** The date input value for a stored end: the last day the course is available. */
export function endInput(iso: string): string {
  return localDay(new Date(new Date(iso).getTime() - 1));
}

/** The last day the course is available, as a Date to format (from a stored end). */
export function lastDay(iso: string): Date {
  return new Date(new Date(iso).getTime() - 1);
}
