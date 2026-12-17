import { authErrorKey } from "../auth/errors";
import { ApiError } from "../shared/api";

const BY_CODE: Record<string, string> = {
  import_missing_columns: "import.error.missingColumns",
  import_csv_encoding: "import.error.csvEncoding",
  import_too_many_rows: "import.error.tooManyRows",
  import_too_big: "import.error.tooBig",
  import_file_type: "import.error.fileType",
  import_empty: "import.error.empty",
  import_unreadable: "import.error.unreadable",
  import_has_errors: "import.error.hasErrors",
  import_conflict: "import.error.conflict",
  import_needs_duplicate_ok: "import.error.needsDuplicateOk",
};

/** Plain-language key for an import error (never the server's own text). */
export function importErrorKey(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.code && BY_CODE[err.code]) return BY_CODE[err.code];
    if (err.status === 403 || err.status === 404) return "admin.users.notAllowed";
  }
  return authErrorKey(err);
}

const BY_CONTENT_CODE: Record<string, string> = {
  package_too_big: "content.error.packageTooBig",
  upload_not_found: "content.error.uploadNotFound",
  content_conflict: "content.error.conflict",
  course_not_found: "content.course.error.notFound",
  course_title_required: "content.course.error.titleRequired",
  course_retired: "content.course.error.retired",
  version_not_found: "content.course.error.notFound",
  version_not_published: "content.course.error.notPublished",
  au_ids_missing: "content.course.error.auIdsMissing",
  school_not_found: "content.course.error.schoolNotFound",
  grant_exists: "content.course.error.grantExists",
  grant_bad_period: "content.course.error.badPeriod",
  grant_not_found: "content.course.error.notFound",
  grant_revoked: "content.course.error.grantRevoked",
  school_off: "preview.error.schoolOff",
  tracking_unavailable: "testLaunch.error.unavailable",
  au_not_found: "content.course.error.notFound",
  // 5d licences
  no_seat_left: "licences.error.noSeat",
  licence_exists: "licences.error.exists",
  licence_from_class: "licences.error.fromClass",
  licence_ended: "licences.error.ended",
  licence_not_found: "licences.error.notFound",
  licence_person_not_found: "licences.error.personNotFound",
  licence_bad_role: "licences.error.personNotFound",
  class_not_found: "licences.error.notFound",
  class_archived: "licences.error.classArchived",
  class_licence_exists: "licences.error.classExists",
  class_licence_not_found: "licences.error.notFound",
  class_licence_ended: "licences.error.notFound",
  notice_not_found: "licences.error.notFound",
  owner_numbers_only: "licences.error.ownerNumbers",
};

/** Plain-language key for a failed content request (never the server's own text). An unknown failure says "Something
 *  went wrong"; only the upload and save of a package say "The package could not be checked" (`fallback`). */
export function contentErrorKey(err: unknown, fallback = "auth.errors.generic"): string {
  if (err instanceof ApiError) {
    if (err.code && BY_CONTENT_CODE[err.code]) return BY_CONTENT_CODE[err.code];
    if (err.status === 403 || err.status === 404) return "admin.users.notAllowed";
  }
  return fallback;
}

/** The columns named by `import_missing_columns` (the server's detail is a comma list of column ids). */
export function missingColumns(err: unknown): string {
  return err instanceof ApiError && err.code === "import_missing_columns" ? err.detail : "";
}
