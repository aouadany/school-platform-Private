# PR: Group 7a, the course builder

Branch: `work/group-7a-builder` (on top of main after 6c, PR 14, with the approved plan docs/GROUP-7-PLAN.md). **Migration 0009** (five new tables, additive). New npm packages: TipTap and pragmatic-drag-and-drop (DECISIONS "7a LIBRARIES"). No new service, no new `.env` line.

## What it does
- **Courses** (menu for teachers, school admins, coordinators): the courses of the chosen school. A teacher sees their own and those they co-edit; the school admin sees and edits all; a coordinator reads those of their teachers.
- **Builder**: sections and items, each **Draft / Published / Hidden** with optional opening and closing dates. Items: **page** (written here), **file** (PDF, pictures, sound, video, text in the viewer; office files downloaded; 50 MB), **link** (https only, new tab), **lesson** from Our content (licence still needed).
- Reorder by drag and drop, or with **Move up / Move down / Move to <section>** in each row's menu (keyboard and screen readers).
- **Co-editors** (teachers of the school), **Make a copy** (new draft), **Delete** only while never published, **See it as a student**.
- **Page editor** (TipTap): headings, bold / italic / underline / strike, lists, quote, link, picture with a required text alternative, table, line, undo / redo. Saved as JSON (never HTML) and shown by our own renderer. The page language sets the direction (Arabic right to left).

## Code
- Backend: `app/models/teaching.py`, migration `0009_teaching_courses.py`, `app/teaching.py` (rules), `app/teaching_page.py` (the page whitelist), `app/api/school_teaching.py` (`/api/schools/{id}/teaching/...`). Content server: teacher files under `schools/<school>/tcourses/<course>`; office files served as attachment, and only from a school's own folder.
- Frontend: `src/teaching/` (CoursesPage, CourseBuilderPage, PageEditorPage, PageView, OpenItem, StudentView, builderOrder, teaching.css); `api.teaching` in `shared/api.ts`; routes `/courses`, `/courses/:id`, `/courses/:id/pages/:itemId`; EN/FR `teaching` texts.

## Checked
- Backend: **387 passed**, 1 skipped (real-LRS run, on demand). New tests/test_teaching.py (8): who sees and changes, co-editors, sections/items/states/delete, page whitelist (10 bad documents refused), order, files (type checks, content server, docx attachment, deleted with the item), page pictures and copy, lessons and licences, another school never reaches a course.
- Frontend: **257 passed** (teaching/teaching-ui.test.tsx, 11 new); tsc and eslint clean.
- Rules I chose: DECISIONS "7a course builder".
- Tester run 2026-12-18 (docs/test-lists/2026-12-18-course-builder.md): items 3, 5-14, 17-25 OK; 4 and 15 fixed; retest R1-R5 all OK (a text file can still show blank inside the window; its new-tab link works); 16 is 7b.

## Fixed after the tester's run (2026-12-18)
- A PDF stayed blank in the viewer (Chrome shows no PDF in a sandboxed frame): a PDF now opens in a new tab, from the content server.
- Every file shown in the viewer has "Not showing? Open it in a new tab" (the tester saw a text file blank). New-tab and download links are fresh one-time links (renewed every 50 s and after each click).
- A half-typed date was saved as "no date" with "Saved.": the dialogs now refuse it, and a closing date before the opening date is refused in the dialog.

## Not in this PR
- Groups inside a class, giving a course to a class / groups / students, the students' view: 7b (its own migration).
- Completion rules, conditions, locks, the teacher's grid: 7c.

## Migration 0009, offline SQL (`alembic upgrade 0008:0009 --sql`)
```sql
BEGIN;

-- Running upgrade 0008 -> 0009

CREATE TABLE teaching_courses (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    school_id UUID NOT NULL, 
    title TEXT NOT NULL, 
    description TEXT, 
    language TEXT DEFAULT 'en' NOT NULL, 
    state TEXT DEFAULT 'draft' NOT NULL, 
    first_published_at TIMESTAMP WITH TIME ZONE, 
    author_id UUID, 
    copied_from UUID, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_teaching_courses PRIMARY KEY (id), 
    CONSTRAINT ck_teaching_courses_language CHECK (language IN ('en', 'fr', 'ar')), 
    CONSTRAINT ck_teaching_courses_state CHECK (state IN ('draft', 'published', 'hidden')), 
    CONSTRAINT ck_teaching_courses_description CHECK (description IS NULL OR length(description) <= 2000), 
    CONSTRAINT ck_teaching_courses_title CHECK (length(btrim(title)) BETWEEN 1 AND 200), 
    CONSTRAINT fk_teaching_courses_author_id_users FOREIGN KEY(author_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_teaching_courses_copied_from_teaching_courses FOREIGN KEY(copied_from) REFERENCES teaching_courses (id) ON DELETE SET NULL, 
    CONSTRAINT fk_teaching_courses_school_id_schools FOREIGN KEY(school_id) REFERENCES schools (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_teaching_courses_id_school UNIQUE (id, school_id)
);

CREATE INDEX ix_teaching_courses_school ON teaching_courses (school_id);

CREATE TABLE teaching_course_editors (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    course_id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    teacher_id UUID NOT NULL, 
    teacher_role TEXT DEFAULT 'teacher' NOT NULL, 
    created_by UUID, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_teaching_course_editors PRIMARY KEY (id), 
    CONSTRAINT ck_teaching_course_editors_teacher_role CHECK (teacher_role = 'teacher'), 
    CONSTRAINT fk_teaching_course_editors_course_school FOREIGN KEY(course_id, school_id) REFERENCES teaching_courses (id, school_id) ON DELETE CASCADE, 
    CONSTRAINT fk_teaching_course_editors_created_by_users FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_teaching_course_editors_teacher_membership FOREIGN KEY(teacher_id, school_id, teacher_role) REFERENCES memberships (user_id, school_id, role) ON DELETE CASCADE, 
    CONSTRAINT uq_teaching_course_editors_pair UNIQUE (course_id, teacher_id)
);

CREATE INDEX ix_teaching_course_editors_teacher ON teaching_course_editors (school_id, teacher_id);

CREATE TABLE teaching_files (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    course_id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    kind TEXT NOT NULL, 
    name TEXT NOT NULL, 
    storage_key TEXT NOT NULL, 
    ext TEXT NOT NULL, 
    size BIGINT NOT NULL, 
    created_by UUID, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_teaching_files PRIMARY KEY (id), 
    CONSTRAINT ck_teaching_files_kind CHECK (kind IN ('file', 'image')), 
    CONSTRAINT ck_teaching_files_name CHECK (length(name) BETWEEN 1 AND 200), 
    CONSTRAINT ck_teaching_files_size CHECK (size > 0), 
    CONSTRAINT fk_teaching_files_course_school FOREIGN KEY(course_id, school_id) REFERENCES teaching_courses (id, school_id) ON DELETE CASCADE, 
    CONSTRAINT fk_teaching_files_created_by_users FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT uq_teaching_files_storage_key UNIQUE (storage_key)
);

CREATE INDEX ix_teaching_files_course ON teaching_files (course_id);

CREATE TABLE teaching_sections (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    course_id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    position INTEGER NOT NULL, 
    title TEXT NOT NULL, 
    state TEXT DEFAULT 'draft' NOT NULL, 
    available_from TIMESTAMP WITH TIME ZONE, 
    available_until TIMESTAMP WITH TIME ZONE, 
    in_order BOOLEAN DEFAULT false NOT NULL, 
    conditions JSONB DEFAULT '{}'::jsonb NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_teaching_sections PRIMARY KEY (id), 
    CONSTRAINT ck_teaching_sections_state CHECK (state IN ('draft', 'published', 'hidden')), 
    CONSTRAINT ck_teaching_sections_dates CHECK (available_from IS NULL OR available_until IS NULL OR available_from < available_until), 
    CONSTRAINT ck_teaching_sections_title CHECK (length(btrim(title)) BETWEEN 1 AND 200), 
    CONSTRAINT ck_teaching_sections_position CHECK (position >= 0), 
    CONSTRAINT fk_teaching_sections_course_school FOREIGN KEY(course_id, school_id) REFERENCES teaching_courses (id, school_id) ON DELETE CASCADE, 
    CONSTRAINT uq_teaching_sections_id_course_school UNIQUE (id, course_id, school_id)
);

CREATE INDEX ix_teaching_sections_course ON teaching_sections (course_id, position);

CREATE TABLE teaching_items (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    section_id UUID NOT NULL, 
    course_id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    position INTEGER NOT NULL, 
    kind TEXT NOT NULL, 
    title TEXT NOT NULL, 
    state TEXT DEFAULT 'draft' NOT NULL, 
    available_from TIMESTAMP WITH TIME ZONE, 
    available_until TIMESTAMP WITH TIME ZONE, 
    completion_rule TEXT, 
    conditions JSONB DEFAULT '{}'::jsonb NOT NULL, 
    hide_when_locked BOOLEAN DEFAULT false NOT NULL, 
    payload JSONB DEFAULT '{}'::jsonb NOT NULL, 
    created_by UUID, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_teaching_items PRIMARY KEY (id), 
    CONSTRAINT ck_teaching_items_kind CHECK (kind IN ('page', 'file', 'link', 'lesson')), 
    CONSTRAINT ck_teaching_items_state CHECK (state IN ('draft', 'published', 'hidden')), 
    CONSTRAINT ck_teaching_items_dates CHECK (available_from IS NULL OR available_until IS NULL OR available_from < available_until), 
    CONSTRAINT ck_teaching_items_title CHECK (length(btrim(title)) BETWEEN 1 AND 200), 
    CONSTRAINT ck_teaching_items_position CHECK (position >= 0), 
    CONSTRAINT fk_teaching_items_created_by_users FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_teaching_items_section_course_school FOREIGN KEY(section_id, course_id, school_id) REFERENCES teaching_sections (id, course_id, school_id) ON DELETE CASCADE
);

CREATE INDEX ix_teaching_items_course ON teaching_items (course_id);

CREATE INDEX ix_teaching_items_section ON teaching_items (section_id, position);

UPDATE alembic_version SET version_num='0009' WHERE alembic_version.version_num = '0008';

COMMIT;

```

🤖 Generated with [Claude Code](https://claude.com/claude-code)
