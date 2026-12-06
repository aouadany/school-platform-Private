import { ApiError } from "../shared/api";

/** Maps a failed request to a translation key (never shows raw server text). Same idea as learnstick e820849e
 *  frontend/src/auth/joinErrors.ts. */
export function authErrorKey(e: unknown): string {
  if (!(e instanceof ApiError)) return "auth.errors.network";
  if (e.code === "temporary_password_expired") return "auth.errors.tempExpired";
  if (e.status === 429) return "auth.errors.tooMany";
  if (e.status === 401) return "auth.errors.invalid";
  if (e.status === 403) return "auth.errors.deactivated";
  if (e.status === 400) return "auth.errors.currentWrong";
  if (e.status === 409) return "admin.errors.taken";
  if (e.status === 422) return "auth.errors.invalidInput";
  return "auth.errors.generic";
}
