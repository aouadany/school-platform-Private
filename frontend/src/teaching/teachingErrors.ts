import { authErrorKey } from "../auth/errors";
import { classErrorKey } from "../admin/classErrors";
import { ApiError } from "../shared/api";

const CODES = [
  "course_not_found", "read_only", "not_allowed", "was_published", "editor_not_teacher", "section_not_found", "item_not_found",
  "dates", "too_many", "page_invalid", "html_blocks_off", "file_missing", "link_invalid", "lesson_not_available", "file_type", "file_too_big",
  "file_empty", "file_mismatch", "file_not_found", "order_changed", "cannot_open", "bad_kind",
  // 7b: groups, giving a course, the student's side
  "not_your_class", "no_target", "class_archived", "group_not_found", "not_in_class", "assignment_not_found", "has_results",
  "no_licence", "course_closed", "cannot_mark", "name_taken", "too_many_groups", "split_count", "group_archived",
  // 7c: rules, locks, the grid
  "rule_invalid", "conditions_invalid", "condition_self", "condition_target", "condition_loop", "used_by_condition", "locked",
  "student_not_found", "class_not_found", "bad_override",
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

/** The same for the groups of a class (7b): our codes first, else the class screen's own words. */
export function groupErrorKey(err: unknown): string {
  if (err instanceof ApiError && err.code && CODES.includes(err.code)) return `teaching.error.${err.code}`;
  return classErrorKey(err);
}
