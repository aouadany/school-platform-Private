import { authErrorKey } from "../auth/errors";
import { ApiError } from "../shared/api";

const CODES = [
  "course_not_found", "read_only", "not_allowed", "was_published", "editor_not_teacher", "section_not_found", "item_not_found",
  "dates", "too_many", "page_invalid", "file_missing", "link_invalid", "lesson_not_available", "file_type", "file_too_big",
  "file_empty", "file_mismatch", "file_not_found", "order_changed", "cannot_open", "bad_kind",
];

/** Plain-language key for a course builder error (group 7a; never the server's own text). */
export function teachingErrorKey(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.code && CODES.includes(err.code)) return `teaching.error.${err.code}`;
    if (err.status === 413) return "teaching.error.file_too_big";
    if (err.status === 404) return "teaching.error.course_not_found";
    if (err.status === 403) return "teaching.error.not_allowed";
  }
  return authErrorKey(err);
}
