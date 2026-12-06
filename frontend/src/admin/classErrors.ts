import { authErrorKey } from "../auth/errors";
import { ApiError } from "../shared/api";

/** Plain-language key for a class screen error (never the server's own text). */
export function classErrorKey(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 409) return err.detail.includes("archived") ? "classes.detail.archivedNote" : "classes.nameTaken";
    if (err.status === 422) return "classes.refused";
    if (err.status === 404) return "classes.notFound";
    if (err.status === 403) return "admin.users.notAllowed";
  }
  return authErrorKey(err);
}
