/** Typed API client. The access token lives in memory only (never localStorage); persistence is the HttpOnly refresh
 *  cookie. Adapted from the reuse source (rewritten, accounts endpoints only; provenance table in docs/).
 *
 *  The API is called SAME-ORIGIN (/api/...): in development Vite proxies /api to the backend, in production the web
 *  server does. That is what lets the host-only refresh cookie work identically in both. */

export interface SchoolRow {
  id: string;
  name: string;
  slug: string | null;
  active: boolean;
  arabic_enabled: boolean;
  html_blocks_enabled?: boolean; // 8a: teachers may add HTML blocks to pages (school admin's switch, on by default)
  brand_color: string | null;
  assets: string[]; // logo, favicon, sign_in_image
  my_roles: string[];
}

export interface MembershipRow {
  id: string;
  school_id: string;
  school_name: string;
  role: string;
}

export interface SchoolSettings {
  name?: string;
  arabic_enabled?: boolean;
  html_blocks_enabled?: boolean;
  brand_color?: string | null;
}

export interface ClassRow {
  id: string;
  name: string;
  grade: string | null;
  subject: string | null;
  archived: boolean;
  teachers: ChildRow[];
  student_count: number;
  can_edit: boolean;
  /** Join requests waiting for a decision (only for people who may decide). */
  pending_count?: number;
}

export interface CodeRow {
  id: string;
  code: string;
  expires_at: string;
  max_uses: number | null;
  uses: number;
  state: "active" | "expired" | "used_up" | "revoked";
}

export interface MyJoin {
  class_id: string;
  class_name: string;
  school_id: string;
  school_name: string;
  status: "waiting" | "refused" | "approved" | "added";
  requested_at: string | null;
}

export interface JoinRequest {
  student_id: string;
  display_name: string;
  username: string | null;
  class_id: string;
  class_name: string;
  requested_at: string | null;
}

export interface PackageIssue {
  code: string;
  count: number;
  names: string[];
  extension?: string;
  hosts?: string[];
  ids?: string[];
  params?: string;
}

/** One activity (AU) of a package: launch file, method, moveOn and masteryScore belong to the AU. */
export interface PackageAu {
  au_id: string;
  title: string;
  launch_path: string;
  launch_method: string;
  move_on: string;
  mastery_score: number | null;
  launch_parameters: string | null;
  entitlement_key: string | null;
  position: number;
}

export interface PackageFacts {
  cmi5_course_id: string;
  title: string;
  language: string | null;
  au_ids: string[];
  au_count: number;
  aus: PackageAu[];
  has_scorm: boolean;
  scorm_version: string | null;
  file_count: number;
  size_bytes: number;
  zip_bytes: number;
}

/** The result of checking an uploaded course package; `upload_id` is set only when there are no errors. */
export interface PackageReport {
  upload_id: string | null;
  ok: boolean;
  errors: PackageIssue[];
  warnings: PackageIssue[];
  facts: PackageFacts | null;
  existing_course: { course_id: string; title: string; next_number: number } | null;
}

export interface ContentVersion {
  id: string;
  number: number;
  status: "draft" | "published" | "withdrawn";
  au_count: number;
  size_bytes: number;
  file_count: number;
  has_scorm: boolean;
  scorm_version: string | null;
  warnings: PackageIssue[];
  created_at: string;
  published_at: string | null;
}

export interface ContentCourse {
  id: string;
  cmi5_course_id: string;
  title: string;
  language: string | null;
  subject: string | null;
  grade: string | null;
  chapter: string | null;
  status: string;
  created_at: string;
  versions: ContentVersion[];
  /** Schools that may use the course now (live grants). */
  live_schools: number;
}

/** A grant of one course to one school (group 5b). `live` = the school may use it now (server-decided). */
export interface ContentGrant {
  id: string;
  school_id: string;
  school_name: string;
  school_active: boolean;
  starts_at: string;
  ends_at: string | null;
  status: "active" | "revoked";
  live: boolean;
  created_at: string;
  revoked_at: string | null;
  granted_by_name: string | null;
  revoked_by_name: string | null;
  /** 5d seats: null = unlimited. The owner sees numbers only, never names. */
  student_seats: number | null;
  teacher_seats: number | null;
  students_used: number;
  students_waiting: number;
  teachers_used: number;
}

/** What the owner sends for a grant's seats (null = unlimited). */
export interface SeatsBody {
  student_seats: number | null;
  teacher_seats: number | null;
}

export interface ContentHistoryRow {
  action: "uploaded" | "published" | "withdrawn" | "granted" | "grant_changed" | "revoked" | "preview_opened" | "test_launched"
    | "seats_changed" | "licences_changed";
  created_at: string;
  actor_name: string | null;
  school_name: string | null;
  version_number: number | null;
}

export interface ContentCourseDetail extends ContentCourse {
  grants: ContentGrant[];
  events: ContentHistoryRow[];
}

export interface CoursePatch {
  title?: string;
  subject?: string;
  grade?: string;
  chapter?: string;
  status?: "active" | "retired";
}

/** A one-time link to the content server (group 5c). Nothing is recorded in a preview. */
export interface PreviewLink {
  url: string;
  expires_in: number;
  position: number;
  au_title: string;
  version_number: number;
  aus: { position: number; title: string }[];
}

/** Group 6a: the caller's OWN open test of a course (tracked, marked "test"). */
export type ProgressStatus = "not_started" | "in_progress" | "completed" | "passed" | "failed";
/** Group 6b: a course on a student's "My courses" (their own licence state and progress only). */
export type MyCourseState = "open" | "not_available" | "waiting" | "ended";
export interface MyCourseAu {
  position: number;
  title: string;
  status: ProgressStatus;
  satisfied: boolean;
}
/** Group 6c: the Progress table of one class (real progress only, never a test). */
export interface ProgressCell {
  course_id: string;
  licence: "live" | "waiting" | "ended" | "none";
  opened: boolean;
  status: ProgressStatus;
  aus_satisfied: number;
  aus_counted: number;
  seconds_spent: number;
  last_at: string | null;
}
export interface ClassProgress {
  class_id: string;
  class_name: string;
  courses: { course_id: string; title: string; au_count: number }[];
  students: { student_id: string; display_name: string; cells: ProgressCell[] }[];
}
export interface MyCourse {
  course_id: string;
  title: string;
  subject: string | null;
  grade: string | null;
  chapter: string | null;
  language: string | null;
  state: MyCourseState;
  waiting_position: number | null;
  available_from: string;
  available_until: string | null;
  status: ProgressStatus;
  aus_satisfied: number;
  aus_counted: number;
  seconds_spent: number;
  last_at: string | null;
  aus: MyCourseAu[];
}
export interface MyTest {
  course_id: string;
  started_at: string;
  status: ProgressStatus;
  aus_satisfied: number;
  aus_counted: number;
  seconds_spent: number;
  last_at: string | null;
}

/** Group 6a, owner only: statements of a version the platform refused, per activity and cmi5 rule. */
export interface Refusal {
  version_number: number;
  au_title: string;
  rule: string;
  count: number;
  first_seen_at: string;
  last_seen_at: string;
}

/** A course as a school sees it ("Our content"). */
export interface SchoolCourse {
  id: string;
  title: string;
  language: string | null;
  subject: string | null;
  grade: string | null;
  chapter: string | null;
  version_number: number;
  au_count: number;
  available_from: string;
  available_until: string | null;
  student_seats: number | null;
  teacher_seats: number | null;
  students_used: number;
  students_waiting: number;
  teachers_used: number;
}

/** 5d: one licence in a school (school admins only). */
export interface Licence {
  id: string;
  user_id: string;
  name: string;
  role: "student" | "teacher";
  source: "person" | "class";
  class_name: string | null;
  state: "live" | "waiting" | "ended";
  created_at: string;
  started_at: string | null;
  ended_at: string | null;
  ended_reason: "revoked" | "left_class" | "class_licence_off" | "grant_revoked" | "seats_reduced" | "replaced" | null;
  /** 1 = next to get a seat. */
  waiting_position: number | null;
}

export interface ClassLicence {
  id: string;
  class_id: string;
  class_name: string;
  started_at: string;
  students: number;
}

/** Left for the school admin when the owner reduced seats and the newest licences ended. */
export interface LicenceNotice {
  id: string;
  course_id: string;
  course_title: string;
  student_count: number;
  teacher_count: number;
  created_at: string;
  names: string[];
}

export interface CourseLicences {
  course_id: string;
  title: string;
  grant_live: boolean;
  student_seats: number | null;
  teacher_seats: number | null;
  students_used: number;
  students_waiting: number;
  teachers_used: number;
  people: Licence[];
  ended: Licence[];
  classes: ClassLicence[];
  notices: LicenceNotice[];
}

export interface ImportRow {
  row: number;
  role: "student" | "teacher" | null;
  first_name: string;
  last_name: string;
  email: string;
  username: string;
  class_name: string;
  new_class: boolean;
  /** The username that will be made for a student with no email and no username. */
  generated_username: string;
  /** A student with the same name is already there (or earlier in the file): the person must confirm. */
  duplicate: { name: string; class_name: string | null; row: number | null } | null;
  /** Problem codes; the screen turns each into words. */
  problems: string[];
}

export interface ImportPreview {
  total: number;
  ok: number;
  errors: number;
  rows: ImportRow[];
  new_classes: string[];
  warnings: { code: string; count: number }[];
  duplicates: number;
  can_confirm: boolean;
}

export interface ImportDone {
  /** The logins file, returned once and kept nowhere on the server. */
  file: Blob;
  students: number;
  teachers: number;
  classes: number;
}

export interface ClassDetail extends ClassRow {
  /** null for a student: they never see the other students. */
  students: RosterRow[] | null;
  /** 5d: courses this class is licensed for (null for a student); `waiting` = its students waiting for a seat. */
  licensed_for?: { course_id: string; title: string; waiting: number }[] | null;
  /** 7b, a student only: the names of the groups they are in that the teacher made visible (null for staff). */
  my_groups?: string[] | null;
}

/** Group 7b: a group inside a class. */
export interface ClassGroup {
  id: string;
  name: string;
  visible_to_members: boolean;
  archived: boolean;
  members: { id: string; display_name: string }[];
  can_edit: boolean;
}
export interface GroupChanges {
  name?: string;
  student_ids?: string[];
  visible_to_members?: boolean;
  archived?: boolean;
}

/** A student in a class roster; `can_reset` is the server's answer for the person looking (same rule as the reset route). */
export interface RosterRow extends TeacherRow {
  can_reset: boolean;
}

export interface StudentChoice {
  id: string;
  display_name: string;
  username: string | null;
}

export interface ClassInput {
  name: string;
  grade?: string | null;
  subject?: string | null;
  teacher_ids?: string[];
}

export type AssetKind = "logo" | "favicon" | "sign_in_image";

export interface Me {
  id: string;
  email: string | null;
  role: string;
  school_roles: string[];
  schools: SchoolRow[];
  display_name: string;
  first_name: string | null;
  last_name: string | null;
  username: string | null;
  email_unverified: boolean;
  must_change_password: boolean;
  /** The interface language this person chose (en, fr, ar); null/absent = never chosen. */
  language?: string | null;
}

export interface UserRow {
  id: string;
  email: string | null;
  username: string | null;
  role: string;
  school_roles: string[];
  memberships: MembershipRow[];
  children: ChildRow[]; // a parent's children
  parents: ChildRow[]; // a student's parents
  teachers: ChildRow[]; // a coordinator's assigned teachers
  display_name: string;
  first_name: string | null;
  last_name: string | null;
  active: boolean;
  must_change_password: boolean;
  /** The server's answer for the person looking: may they reset this account / turn it on or off? */
  can_manage: boolean;
}

export interface ChildRow {
  id: string;
  display_name: string;
}

export interface TeacherRow {
  id: string;
  display_name: string;
  email: string | null;
  username: string | null;
}

export interface NewUser {
  email?: string;
  first_name: string;
  last_name: string;
  role: string;
}

/** Group 7a: the teacher's own courses (course builder). */
export type TeachingState = "draft" | "published" | "hidden";
export type TeachingKind = "page" | "file" | "link" | "lesson";
export type PageLanguage = "en" | "fr" | "ar";
export interface TeachingCourseRow {
  id: string;
  title: string;
  description: string | null;
  language: PageLanguage;
  state: TeachingState;
  ever_published: boolean;
  author_id: string | null;
  author_name: string | null;
  updated_at: string;
  sections: number;
  items: number;
  /** 7b: the live classes it is given to. */
  given_to?: string[];
  can_edit: boolean;
  can_manage: boolean;
}
export interface TeachingFileInfo {
  id: string;
  name: string;
  ext: string;
  size: number;
  opens: "viewer" | "download";
}
export interface TeachingLessonInfo {
  content_course_id: string | null;
  au_id: string | null;
  course_title: string | null;
  au_title: string | null;
  available: boolean;
}
export interface TeachingItem {
  id: string;
  section_id: string;
  kind: TeachingKind;
  title: string;
  state: TeachingState;
  available_from: string | null;
  available_until: string | null;
  language?: PageLanguage | null;
  file?: TeachingFileInfo | null;
  url?: string | null;
  lesson?: TeachingLessonInfo | null;
  /** 7c: "viewed" / "done" / "none" (page, file, link); "moveon" / "completed" / "passed" / "score:N" / "none" (lesson). */
  completion_rule?: string;
  conditions?: Conditions;
  hide_when_locked?: boolean;
}
/** 7c: conditions to open a section or an item, and "only for" (groups and students). */
export type Need = "complete" | "passed" | "failed" | "score_min" | "score_max";
export type ConditionRule =
  | { type: "item"; item_id: string; need: Need; value?: number }
  | { type: "section"; section_id: string };
export interface Conditions {
  op?: "all" | "any";
  rules?: ConditionRule[];
  only?: { group_ids: string[]; student_ids: string[] };
}
/** 7c: why something is locked, as codes the screen turns into words. */
export type LockReason =
  | { code: "opens" | "closed"; at: string }
  | { code: "item"; need: Need; title: string; item_id: string; value?: number }
  | { code: "section" | "section_locked"; title: string; section_id?: string }
  | { code: "in_order"; title: string; item_id: string }
  | { code: "any"; of: LockReason[] };
export interface TeachingSection {
  id: string;
  title: string;
  state: TeachingState;
  available_from: string | null;
  available_until: string | null;
  in_order: boolean;
  conditions?: Conditions;
  items: TeachingItem[];
}
export interface TeachingCourse extends Omit<TeachingCourseRow, "sections" | "items"> {
  editors: { id: string; display_name: string }[];
  sections: TeachingSection[];
  audience_names?: Record<string, string>;
}
/** 7c: the teacher's grid for one class. */
export type CellStatus = "excused" | "complete" | "failed" | "started" | "not_started" | "not_for";
export interface GridCell {
  status: CellStatus;
  locked: boolean;
  reasons: LockReason[];
  override: "complete" | "excused" | null;
  hidden: boolean;
}
export interface Grid {
  classes: { id: string; name: string; archived: boolean }[];
  class_id: string | null;
  can_override: boolean;
  items: { id: string; title: string; kind: TeachingKind; section_title: string; completion_rule: string }[];
  groups: { id: string; name: string; member_ids: string[] }[];
  students: { id: string; display_name: string; done: number; counted: number; cells: Record<string, GridCell> }[];
}
/** A page: the editor's JSON document (never HTML) and where its images are on the content server. */
export interface PageDoc {
  type: string;
  attrs?: Record<string, unknown>;
  content?: PageDoc[];
  text?: string;
  marks?: { type: string; attrs?: Record<string, unknown> }[];
}
export interface TeachingPage {
  id: string;
  title: string;
  language: PageLanguage;
  doc: PageDoc;
  can_edit: boolean;
  media_base: string;
  images: Record<string, string>;
  /** 8a: the course files the page shows as attachment cards. */
  files?: Record<string, PageFile>;
  /** 8a: false when the school turned HTML blocks off. */
  html_blocks?: boolean;
}
export interface PageFile {
  path: string;
  name: string;
  ext: string;
  size: number;
  opens: "viewer" | "download";
}
export interface TeachingUpload {
  id: string;
  name: string;
  ext: string;
  size: number;
  kind: "file" | "image";
  path: string;
}
export interface TeachingOpen {
  url: string;
  opens: "viewer" | "download" | "lesson";
  expires_in: number;
}
export interface LessonChoice {
  content_course_id: string;
  title: string;
  aus: { au_id: string; title: string; position: number }[];
}
/** Group 7b: who a teacher's course is given to. */
export type AfterUntil = "read_only" | "closed";
export interface GiveWindow {
  available_from: string | null;
  available_until: string | null;
  after_until: AfterUntil;
}
export interface Assignment extends GiveWindow {
  id: string;
  class_id: string;
  class_name: string;
  class_archived: boolean;
  target: "class" | "group" | "student";
  group_id: string | null;
  group_name: string | null;
  group_archived: boolean;
  student_id: string | null;
  student_name: string | null;
  state: "open" | "upcoming" | "read_only" | "closed";
  can_change: boolean;
}
export interface Given {
  assignments: Assignment[];
  warnings: { content_course_id: string; title: string; missing: number; total: number }[];
  reached: number;
}
export interface GiveBody extends GiveWindow {
  class_id: string;
  whole_class: boolean;
  group_ids: string[];
  student_ids: string[];
}
/** Group 7b: a teacher's course as the student it is given to sees it. */
export interface MyTeachingRow {
  course_id: string;
  title: string;
  description: string | null;
  language: PageLanguage;
  state: "open" | "read_only" | "upcoming";
  available_from: string | null;
  available_until: string | null;
  items_done: number;
  items_counted: number;
}
export interface MyTeachingItem {
  id: string;
  section_id: string;
  kind: TeachingKind;
  title: string;
  language?: PageLanguage | null;
  file?: TeachingFileInfo | null;
  url?: string | null;
  lesson?: { course_title: string | null; au_title: string | null; available: boolean; licensed: boolean; status: string } | null;
  viewed: boolean;
  done: boolean;
  completion_rule?: string;
  status?: CellStatus;
  complete?: boolean;
  counted?: boolean;
  locked?: boolean;
  reasons?: LockReason[];
  can_mark?: boolean;
}
export interface MyTeachingCourse {
  course_id: string;
  title: string;
  description: string | null;
  language: PageLanguage;
  state: "open" | "read_only";
  available_until: string | null;
  sections: { id: string; title: string; locked?: boolean; reasons?: LockReason[]; items: MyTeachingItem[] }[];
}
export type MyPage = Omit<TeachingPage, "can_edit">;
export interface ItemChanges {
  title?: string;
  state?: TeachingState;
  available_from?: string | null;
  available_until?: string | null;
  payload?: Record<string, unknown>;
  completion_rule?: string | null;
  conditions?: Conditions;
  hide_when_locked?: boolean;
}
export interface SectionChanges {
  title?: string;
  state?: TeachingState;
  available_from?: string | null;
  available_until?: string | null;
  in_order?: boolean;
  conditions?: Conditions;
}

export class ApiError extends Error {
  status: number;
  detail: string;
  code: string | null;
  /** 7c: the titles some answers name (the items a condition uses, the items that wait for each other). */
  titles: string[];
  constructor(status: number, detail: string, code: string | null = null, titles: string[] = []) {
    super(detail);
    this.status = status;
    this.detail = detail;
    this.code = code;
    this.titles = titles;
  }
}

const BASE = import.meta.env.VITE_API_BASE ?? "";
let accessToken: string | null = null;
let idleTimeoutSeconds: number | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}
export function hasAccessToken(): boolean {
  return accessToken !== null;
}
export function getIdleTimeoutSeconds(): number | null {
  return idleTimeoutSeconds;
}

async function parseError(res: Response): Promise<ApiError> {
  let detail = res.statusText;
  let code: string | null = null;
  let titles: string[] = [];
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") detail = body.detail;
    else if (Array.isArray(body?.detail)) detail = body.detail.map((d: { msg?: string }) => d.msg).join("; ");
    if (typeof body?.error_code === "string") code = body.error_code;
    if (Array.isArray(body?.titles)) titles = body.titles.filter((x: unknown): x is string => typeof x === "string");
  } catch {
    /* not JSON */
  }
  return new ApiError(res.status, detail, code, titles);
}

interface TokenOut {
  access_token: string;
  idle_timeout_seconds: number | null;
}

function takeToken(t: TokenOut): void {
  accessToken = t.access_token;
  idleTimeoutSeconds = t.idle_timeout_seconds;
}

/** Trade the refresh cookie for a new access token. Resolves false when there is no valid session. */
export async function refreshSession(): Promise<boolean> {
  const res = await fetch(`${BASE}/api/auth/refresh`, { method: "POST", credentials: "include" });
  if (!res.ok) {
    accessToken = null;
    return false;
  }
  takeToken(await res.json());
  return true;
}

const NO_REFRESH = ["/api/auth/login", "/api/auth/refresh", "/api/auth/logout"];

/** `raw` sends the bytes as they are (an image upload) instead of JSON. */
async function send(method: string, path: string, body?: unknown, raw?: Blob | FormData, retry = true): Promise<Response> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers,
    credentials: "include",
    body: raw ?? (body === undefined ? undefined : JSON.stringify(body)),
  });
  if (res.status === 401 && retry && !NO_REFRESH.includes(path)) {
    // The access token may just have expired: one silent refresh, then once more.
    if (await refreshSession()) return send(method, path, body, raw, false);
  }
  if (!res.ok) throw await parseError(res);
  return res;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  return (await (await send(method, path, body)).json()) as T;
}

function qs(params: Record<string, string>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v) p.set(k, v);
  const s = p.toString();
  return s ? `?${s}` : "";
}

/** The people operations of ONE school, or of the whole platform (schoolId null = the owner's "All people" view, where
 *  there is no create and no parent link, because both belong to a school). */
export interface PeopleApi {
  list: (q?: string, role?: string) => Promise<UserRow[]>;
  create?: (u: NewUser) => Promise<UserRow & { temporary_password: string }>;
  setActive: (id: string, active: boolean) => Promise<UserRow>;
  resetPassword: (id: string, newPassword?: string) => Promise<{ temporary_password: string }>;
  listChildren?: (parentId: string) => Promise<ChildRow[]>;
  linkChild?: (parent_id: string, child_id: string) => Promise<{ ok: boolean }>;
  unlinkChild?: (parent_id: string, child_id: string) => Promise<{ ok: boolean }>;
  addRole: (userId: string, role: string, schoolId?: string) => Promise<MembershipRow[]>;
  removeRole: (userId: string, membershipId: string) => Promise<MembershipRow[]>;
  /** Class places (any status) a person has in a school: the warning before removing their Student role. */
  classPlaces: (userId: string, schoolId: string) => Promise<{ count: number }>;
  /** Coordinators' teachers (one school only). */
  listTeachers?: (coordinatorId: string) => Promise<TeacherRow[]>;
  setTeachers?: (coordinatorId: string, teacherIds: string[]) => Promise<TeacherRow[]>;
  /** Password history: date, kind and who. Never a password. */
  passwordHistory: (userId: string) => Promise<PasswordEventRow[]>;
}

export interface PasswordEventRow {
  kind: "account_created" | "admin_reset" | "staff_reset" | "own_change" | "first_sign_in_change";
  actor_id: string | null;
  actor_name: string | null;
  created_at: string;
}

export function peopleApi(schoolId: string | null): PeopleApi {
  if (schoolId === null) {
    return {
      list: (q = "", role = "") => request<UserRow[]>("GET", `/api/admin/users${qs({ q, role })}`),
      setActive: (id, active) => request<UserRow>("PATCH", `/api/admin/users/${id}`, { active }),
      resetPassword: (id, pw) => request("POST", `/api/admin/users/${id}/reset-password`, pw ? { new_password: pw } : {}),
      addRole: (id, role, school_id) => request("POST", `/api/admin/users/${id}/memberships`, { role, school_id }),
      removeRole: (id, mid) => request("DELETE", `/api/admin/users/${id}/memberships/${mid}`),
      classPlaces: (id, sid) => request("GET", `/api/admin/users/${id}/class-places${qs({ school_id: sid })}`),
      passwordHistory: (id) => request("GET", `/api/admin/users/${id}/password-history`),
    };
  }
  const base = `/api/schools/${schoolId}`;
  return {
    list: (q = "", role = "") => request<UserRow[]>("GET", `${base}/users${qs({ q, role })}`),
    create: (u) => request("POST", `${base}/users`, u),
    setActive: (id, active) => request<UserRow>("PATCH", `${base}/users/${id}`, { active }),
    resetPassword: (id, pw) => request("POST", `${base}/users/${id}/reset-password`, pw ? { new_password: pw } : {}),
    listChildren: (pid) => request<ChildRow[]>("GET", `${base}/parent-links${qs({ parent_id: pid })}`),
    linkChild: (parent_id, child_id) => request("POST", `${base}/parent-links`, { parent_id, child_id }),
    unlinkChild: (parent_id, child_id) => request("DELETE", `${base}/parent-links`, { parent_id, child_id }),
    addRole: (id, role) => request("POST", `${base}/users/${id}/roles`, { role }),
    removeRole: (id, mid) => request("DELETE", `${base}/users/${id}/roles/${mid}`),
    classPlaces: (id) => request("GET", `${base}/users/${id}/class-places`),
    passwordHistory: (id) => request("GET", `${base}/users/${id}/password-history`),
    listTeachers: (id) => request<TeacherRow[]>("GET", `${base}/users/${id}/teachers`),
    setTeachers: (id, teacher_ids) => request<TeacherRow[]>("PUT", `${base}/users/${id}/teachers`, { teacher_ids }),
  };
}

export const api = {
  async login(ident: string, password: string, rememberMe: boolean): Promise<void> {
    takeToken(await request<TokenOut>("POST", "/api/auth/login", { email: ident, password, remember_me: rememberMe }));
  },
  async logout(): Promise<void> {
    try {
      await request<{ ok: boolean }>("POST", "/api/auth/logout");
    } finally {
      accessToken = null;
    }
  },
  me: () => request<Me>("GET", "/api/auth/me"),
  changePassword: (current_password: string, new_password: string) =>
    request<{ ok: boolean }>("POST", "/api/auth/change-password", { current_password, new_password }),
  /** Save the interface language on the account (so another device shows it too). */
  setLanguage: (language: string) => request<Me>("PATCH", "/api/auth/me/language", { language }),
  updateName: (first_name: string, last_name: string) =>
    request<Me>("PATCH", "/api/auth/me/name", { first_name, last_name }),
  /** A coordinator's own list: the teachers assigned to them in a school. */
  myTeachers: (schoolId: string) => request<TeacherRow[]>("GET", `/api/schools/${schoolId}/my-teachers`),
  classes: {
    list: (schoolId: string, opts: { archived?: boolean; teacherId?: string } = {}) =>
      request<ClassRow[]>("GET", `/api/schools/${schoolId}/classes${qs({
        include_archived: opts.archived ? "true" : "", teacher_id: opts.teacherId ?? "" })}`),
    get: (schoolId: string, id: string) => request<ClassDetail>("GET", `/api/schools/${schoolId}/classes/${id}`),
    progress: (schoolId: string, id: string) => request<ClassProgress>("GET", `/api/schools/${schoolId}/classes/${id}/progress`),
    create: (schoolId: string, body: ClassInput) => request<ClassDetail>("POST", `/api/schools/${schoolId}/classes`, body),
    edit: (schoolId: string, id: string, patch: { name?: string; grade?: string | null; subject?: string | null; archived?: boolean }) =>
      request<ClassDetail>("PATCH", `/api/schools/${schoolId}/classes/${id}`, patch),
    setTeachers: (schoolId: string, id: string, teacher_ids: string[]) =>
      request<ClassDetail>("PUT", `/api/schools/${schoolId}/classes/${id}/teachers`, { teacher_ids }),
    findStudents: (schoolId: string, id: string, q: string) =>
      request<StudentChoice[]>("GET", `/api/schools/${schoolId}/classes/${id}/addable-students${qs({ q })}`),
    addStudents: (schoolId: string, id: string, student_ids: string[]) =>
      request<ClassDetail>("POST", `/api/schools/${schoolId}/classes/${id}/students`, { student_ids }),
    removeStudent: (schoolId: string, id: string, studentId: string) =>
      request<ClassDetail>("DELETE", `/api/schools/${schoolId}/classes/${id}/students/${studentId}`),
    resetPassword: (schoolId: string, id: string, studentId: string, pw?: string) =>
      request<{ temporary_password: string }>("POST", `/api/schools/${schoolId}/classes/${id}/students/${studentId}/reset-password`,
        pw ? { new_password: pw } : {}),
  },
  /** Join codes and requests (group 4b). The code is only ever sent in the request body, never in an address. */
  joins: {
    codes: (schoolId: string, classId: string) => request<CodeRow[]>("GET", `/api/schools/${schoolId}/classes/${classId}/codes`),
    makeCode: (schoolId: string, classId: string, body: { expires_in_days: number; max_uses: number | null }) =>
      request<CodeRow>("POST", `/api/schools/${schoolId}/classes/${classId}/codes`, body),
    revokeCode: (schoolId: string, classId: string, codeId: string) =>
      request<CodeRow>("DELETE", `/api/schools/${schoolId}/classes/${classId}/codes/${codeId}`),
    requests: (schoolId: string, classId: string) =>
      request<JoinRequest[]>("GET", `/api/schools/${schoolId}/classes/${classId}/requests`),
    decide: (schoolId: string, classId: string, studentId: string, approve: boolean) =>
      request<{ result: string; class_name: string }>("POST",
        `/api/schools/${schoolId}/classes/${classId}/requests/${studentId}/${approve ? "approve" : "refuse"}`),
    /** Not school-scoped: the CODE decides the school (the student must be a student there). */
    redeem: (code: string) =>
      request<{ result: "waiting" | "already_asked" | "already_in"; class_name: string }>("POST", "/api/join", { code }),
    /** The student's own requests in every school where they are a student. */
    mine: () => request<MyJoin[]>("GET", "/api/join-requests"),
    withdraw: (classId: string) => request<MyJoin[]>("DELETE", `/api/join-requests/${classId}`),
  },
  /** Course packages (group 5a, platform owner only). Nothing is published by `upload`: the package waits for `publish`. */
  content: {
    upload: async (file: File) => {
      const form = new FormData();
      form.append("file", file, file.name);
      return (await (await send("POST", "/api/admin/content/uploads", undefined, form)).json()) as PackageReport;
    },
    publish: (uploadId: string, publish: boolean) =>
      request<ContentVersion>("POST", `/api/admin/content/uploads/${uploadId}/publish`, { publish }),
    discard: async (uploadId: string) => {
      await send("DELETE", `/api/admin/content/uploads/${uploadId}`);
    },
    courses: () => request<ContentCourse[]>("GET", "/api/admin/content/courses"),
    /** Group 5b: one course, its versions, grants and history. Every change returns the course again. */
    course: (id: string) => request<ContentCourseDetail>("GET", `/api/admin/content/courses/${id}`),
    editCourse: (id: string, patch: CoursePatch) => request<ContentCourseDetail>("PATCH", `/api/admin/content/courses/${id}`, patch),
    publishVersion: (versionId: string) => request<ContentCourseDetail>("POST", `/api/admin/content/versions/${versionId}/publish`),
    withdrawVersion: (versionId: string) => request<ContentCourseDetail>("POST", `/api/admin/content/versions/${versionId}/withdraw`),
    grant: (courseId: string, body: { school_id: string; starts_at: string; ends_at: string | null } & SeatsBody) =>
      request<ContentCourseDetail>("POST", `/api/admin/content/courses/${courseId}/grants`, body),
    /** Send the dates, the seats, or both (a seat number that is sent replaces the old one; null = unlimited). */
    changeGrant: (grantId: string, body: { starts_at: string; ends_at: string | null } | SeatsBody) =>
      request<ContentCourseDetail>("PATCH", `/api/admin/content/grants/${grantId}`, body),
    revokeGrant: (grantId: string) => request<ContentCourseDetail>("POST", `/api/admin/content/grants/${grantId}/revoke`),
    /** Group 5c previews: the owner, any version; a school, a course it may use now. `au` = activity position. */
    previewVersion: (versionId: string, au?: number) =>
      request<PreviewLink>("POST", `/api/admin/content/versions/${versionId}/preview${au ? `?au=${au}` : ""}`),
    previewForSchool: (schoolId: string, courseId: string, au?: number) =>
      request<PreviewLink>("POST", `/api/schools/${schoolId}/content/${courseId}/preview${au ? `?au=${au}` : ""}`),
    /** Group 6a: TRACKED test launches (same link shape as a preview), the caller's own test, "start again", refusals. */
    testVersion: (versionId: string, au?: number) =>
      request<PreviewLink>("POST", `/api/admin/content/versions/${versionId}/test-launch${au ? `?au=${au}` : ""}`),
    testForSchool: (schoolId: string, courseId: string, au?: number) =>
      request<PreviewLink>("POST", `/api/schools/${schoolId}/content/${courseId}/test-launch${au ? `?au=${au}` : ""}`),
    myTests: (schoolId: string) => request<MyTest[]>("GET", `/api/schools/${schoolId}/content/my-tests`),
    myTestOwner: (courseId: string) => request<MyTest | null>("GET", `/api/admin/content/courses/${courseId}/my-test`),
    restartTestForSchool: async (schoolId: string, courseId: string) => {
      await send("POST", `/api/schools/${schoolId}/content/${courseId}/my-test/restart`);
    },
    restartTestOwner: async (courseId: string) => {
      await send("POST", `/api/admin/content/courses/${courseId}/my-test/restart`);
    },
    refusals: (courseId: string) => request<Refusal[]>("GET", `/api/admin/content/courses/${courseId}/refusals`),
    /** What one school may use now (school admins and teachers; the owner too). */
    ours: (schoolId: string) => request<SchoolCourse[]>("GET", `/api/schools/${schoolId}/content`),
  },
  /** Group 7a: the course builder (teachers, school admins; coordinators read). Every change returns the course. */
  teaching: {
    list: (schoolId: string) => request<TeachingCourseRow[]>("GET", `/api/schools/${schoolId}/teaching/courses`),
    create: (schoolId: string, body: { title: string; description?: string | null; language: PageLanguage }) =>
      request<TeachingCourse>("POST", `/api/schools/${schoolId}/teaching/courses`, body),
    get: (schoolId: string, id: string) => request<TeachingCourse>("GET", `/api/schools/${schoolId}/teaching/courses/${id}`),
    patch: (schoolId: string, id: string, body: { title?: string; description?: string | null; language?: PageLanguage; state?: TeachingState }) =>
      request<TeachingCourse>("PATCH", `/api/schools/${schoolId}/teaching/courses/${id}`, body),
    remove: async (schoolId: string, id: string) => {
      await send("DELETE", `/api/schools/${schoolId}/teaching/courses/${id}`);
    },
    copy: (schoolId: string, id: string, title: string) =>
      request<TeachingCourse>("POST", `/api/schools/${schoolId}/teaching/courses/${id}/copy`, { title }),
    setEditors: (schoolId: string, id: string, teacher_ids: string[]) =>
      request<TeachingCourse>("PUT", `/api/schools/${schoolId}/teaching/courses/${id}/editors`, { teacher_ids }),
    teachers: (schoolId: string) => request<{ id: string; display_name: string }[]>("GET", `/api/schools/${schoolId}/teaching/teachers`),
    lessons: (schoolId: string) => request<LessonChoice[]>("GET", `/api/schools/${schoolId}/teaching/lessons`),
    order: (schoolId: string, id: string, sections: { id: string; items: string[] }[]) =>
      request<TeachingCourse>("PUT", `/api/schools/${schoolId}/teaching/courses/${id}/order`, { sections }),
    addSection: (schoolId: string, id: string, title: string) =>
      request<TeachingCourse>("POST", `/api/schools/${schoolId}/teaching/courses/${id}/sections`, { title }),
    patchSection: (schoolId: string, id: string, sectionId: string, body: SectionChanges) =>
      request<TeachingCourse>("PATCH", `/api/schools/${schoolId}/teaching/courses/${id}/sections/${sectionId}`, body),
    deleteSection: (schoolId: string, id: string, sectionId: string) =>
      request<TeachingCourse>("DELETE", `/api/schools/${schoolId}/teaching/courses/${id}/sections/${sectionId}`),
    addItem: (schoolId: string, id: string, body: { section_id: string; kind: TeachingKind; title: string; payload: Record<string, unknown> }) =>
      request<TeachingItem>("POST", `/api/schools/${schoolId}/teaching/courses/${id}/items`, body),
    patchItem: (schoolId: string, id: string, itemId: string, body: ItemChanges) =>
      request<TeachingItem>("PATCH", `/api/schools/${schoolId}/teaching/courses/${id}/items/${itemId}`, body),
    deleteItem: async (schoolId: string, id: string, itemId: string) => {
      await send("DELETE", `/api/schools/${schoolId}/teaching/courses/${id}/items/${itemId}`);
    },
    page: (schoolId: string, id: string, itemId: string) =>
      request<TeachingPage>("GET", `/api/schools/${schoolId}/teaching/courses/${id}/items/${itemId}/page`),
    upload: async (schoolId: string, id: string, file: File, kind: "file" | "image") => {
      const form = new FormData();
      form.append("file", file);
      form.append("kind", kind);
      return (await (await send("POST", `/api/schools/${schoolId}/teaching/courses/${id}/files`, undefined, form)).json()) as TeachingUpload;
    },
    open: (schoolId: string, id: string, itemId: string) =>
      request<TeachingOpen>("POST", `/api/schools/${schoolId}/teaching/courses/${id}/items/${itemId}/open`),
    // 7b: giving the course
    given: (schoolId: string, id: string) => request<Given>("GET", `/api/schools/${schoolId}/teaching/courses/${id}/given`),
    giveClasses: (schoolId: string, id: string) =>
      request<{ id: string; name: string }[]>("GET", `/api/schools/${schoolId}/teaching/courses/${id}/give-classes`),
    give: (schoolId: string, id: string, body: GiveBody) =>
      request<Given>("POST", `/api/schools/${schoolId}/teaching/courses/${id}/given`, body),
    changeGiven: (schoolId: string, id: string, assignmentId: string, body: GiveWindow) =>
      request<Given>("PATCH", `/api/schools/${schoolId}/teaching/courses/${id}/given/${assignmentId}`, body),
    takeBack: (schoolId: string, id: string, assignmentId: string) =>
      request<Given>("DELETE", `/api/schools/${schoolId}/teaching/courses/${id}/given/${assignmentId}`),
    /** 7c: the grid of one class (the first class when none is given) and the teacher's overrides. */
    grid: (schoolId: string, id: string, classId?: string | null) =>
      request<Grid>("GET", `/api/schools/${schoolId}/teaching/courses/${id}/grid${classId ? `?class_id=${encodeURIComponent(classId)}` : ""}`),
    override: (schoolId: string, id: string, body: { class_id: string; student_id: string; item_id: string; override: "complete" | "excused" | null }) =>
      request<Grid>("PUT", `/api/schools/${schoolId}/teaching/courses/${id}/grid/override`, body),
  },
  /** Group 7b: groups inside a class. Every change returns the class's groups. */
  groups: {
    list: (schoolId: string, classId: string, archived = false) =>
      request<ClassGroup[]>("GET", `/api/schools/${schoolId}/classes/${classId}/groups${archived ? "?include_archived=true" : ""}`),
    create: (schoolId: string, classId: string, body: { name: string; student_ids: string[]; visible_to_members: boolean }, archived = false) =>
      request<ClassGroup[]>("POST", `/api/schools/${schoolId}/classes/${classId}/groups${archived ? "?include_archived=true" : ""}`, body),
    change: (schoolId: string, classId: string, groupId: string, body: GroupChanges, archived = false) =>
      request<ClassGroup[]>("PATCH", `/api/schools/${schoolId}/classes/${classId}/groups/${groupId}${archived ? "?include_archived=true" : ""}`, body),
    split: (schoolId: string, classId: string, count: number, prefix: string, archived = false) =>
      request<ClassGroup[]>("POST", `/api/schools/${schoolId}/classes/${classId}/groups/split${archived ? "?include_archived=true" : ""}`, { count, prefix }),
    copy: (schoolId: string, classId: string, fromClassId: string, archived = false) =>
      request<ClassGroup[]>("POST", `/api/schools/${schoolId}/classes/${classId}/groups/copy${archived ? "?include_archived=true" : ""}`, { from_class_id: fromClassId }),
  },
  /** Group 7b: the teachers' courses given to a student (viewed / done are recorded by the server). */
  myTeaching: {
    list: (schoolId: string) => request<MyTeachingRow[]>("GET", `/api/schools/${schoolId}/my-courses/teaching`),
    get: (schoolId: string, id: string) => request<MyTeachingCourse>("GET", `/api/schools/${schoolId}/my-courses/teaching/${id}`),
    page: (schoolId: string, id: string, itemId: string) =>
      request<MyPage>("GET", `/api/schools/${schoolId}/my-courses/teaching/${id}/items/${itemId}/page`),
    open: (schoolId: string, id: string, itemId: string) =>
      request<TeachingOpen>("POST", `/api/schools/${schoolId}/my-courses/teaching/${id}/items/${itemId}/open`),
    viewed: async (schoolId: string, id: string, itemId: string) => {
      await send("POST", `/api/schools/${schoolId}/my-courses/teaching/${id}/items/${itemId}/viewed`);
    },
    done: (schoolId: string, id: string, itemId: string) =>
      request<MyTeachingCourse>("POST", `/api/schools/${schoolId}/my-courses/teaching/${id}/items/${itemId}/done`),
  },
  /** Group 6b: a student's own courses; Open / Continue is a REAL (counted) launch, same link shape as a preview. */
  myCourses: {
    list: (schoolId: string) => request<MyCourse[]>("GET", `/api/schools/${schoolId}/my-courses`),
    open: (schoolId: string, courseId: string, au?: number) =>
      request<PreviewLink>("POST", `/api/schools/${schoolId}/my-courses/${courseId}/open${au ? `?au=${au}` : ""}`),
  },
  /** Licences of one school (group 5d, school admins only; the owner sees numbers only). Every change returns the course. */
  licences: {
    get: (schoolId: string, courseId: string) =>
      request<CourseLicences>("GET", `/api/schools/${schoolId}/content/${courseId}/licences`),
    give: (schoolId: string, courseId: string, user_id: string, role: "student" | "teacher") =>
      request<CourseLicences>("POST", `/api/schools/${schoolId}/content/${courseId}/licences`, { user_id, role }),
    end: (schoolId: string, licenceId: string) =>
      request<CourseLicences>("POST", `/api/schools/${schoolId}/licences/${licenceId}/end`),
    classOn: (schoolId: string, courseId: string, class_id: string) =>
      request<CourseLicences>("POST", `/api/schools/${schoolId}/content/${courseId}/class-licences`, { class_id }),
    classOff: (schoolId: string, classLicenceId: string) =>
      request<CourseLicences>("POST", `/api/schools/${schoolId}/class-licences/${classLicenceId}/end`),
    notices: (schoolId: string) => request<LicenceNotice[]>("GET", `/api/schools/${schoolId}/licence-notices`),
    dismiss: (schoolId: string, noticeId: string) =>
      request<LicenceNotice[]>("POST", `/api/schools/${schoolId}/licence-notices/${noticeId}/dismiss`),
  },
  /** Excel / CSV import (group 4c, school admin and owner). Nothing is written by `preview`. */
  importer: {
    template: async (schoolId: string, lang: "en" | "fr") =>
      (await send("GET", `/api/schools/${schoolId}/import/template?lang=${lang}`)).blob(),
    preview: async (schoolId: string, file: File) => {
      const form = new FormData();
      form.append("file", file, file.name);
      return (await (await send("POST", `/api/schools/${schoolId}/import/preview`, undefined, form)).json()) as ImportPreview;
    },
    confirm: async (schoolId: string, file: File, lang: "en" | "fr", duplicatesOk = false): Promise<ImportDone> => {
      const form = new FormData();
      form.append("file", file, file.name);
      const res = await send("POST", `/api/schools/${schoolId}/import/confirm?lang=${lang}${duplicatesOk ? "&duplicates_ok=true" : ""}`, undefined, form);
      const n = (h: string) => Number(res.headers.get(h) ?? 0);
      return { file: await res.blob(), students: n("X-Import-Students"), teachers: n("X-Import-Teachers"), classes: n("X-Import-Classes") };
    },
  },
  schools: {
    /** Owner: every school. */
    listAll: () => request<SchoolRow[]>("GET", "/api/admin/schools"),
    create: (name: string, slug: string) =>
      request<SchoolRow>("POST", "/api/admin/schools", { name, ...(slug.trim() ? { slug: slug.trim() } : {}) }),
    ownerEdit: (id: string, patch: { name?: string; slug?: string | null; active?: boolean }) =>
      request<SchoolRow>("PATCH", `/api/admin/schools/${id}`, patch),
    get: (id: string) => request<SchoolRow>("GET", `/api/schools/${id}`),
    saveSettings: (id: string, s: SchoolSettings) => request<SchoolRow>("PATCH", `/api/schools/${id}/settings`, s),
    uploadAsset: async (id: string, kind: AssetKind, file: Blob) =>
      (await (await send("PUT", `/api/schools/${id}/assets/${kind}`, undefined, file)).json()) as SchoolRow,
    deleteAsset: (id: string, kind: AssetKind) => request<SchoolRow>("DELETE", `/api/schools/${id}/assets/${kind}`),
    /** The image needs the bearer token, so it is fetched and shown from a local blob URL (revoke it when done). */
    assetUrl: async (id: string, kind: AssetKind): Promise<string> =>
      URL.createObjectURL(await (await send("GET", `/api/schools/${id}/assets/${kind}`)).blob()),
  },
};
