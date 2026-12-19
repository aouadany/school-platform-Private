# PR: Group 7b, groups and giving a course

Branch: `work/group-7b-groups` (on top of main after 7a, PR 15). **Migration 0010** (four new tables and one extra key on `teaching_items`, additive). No new package, no new service, no new `.env` line.

## What it does
- **Groups** on the class page (class's teachers and school admin; the coordinator reads): **New group** (tick students), **Split at random** (2-20 groups, sizes differ by one at most), **Copy groups from another class** (names only), rename, change students, **Show the name to its students** (off by default), **Archive / Restore** (never deleted). A student who leaves the class leaves its groups. A student sees only "Your groups: ..." for their visible groups.
- **Given to** on the course page: **Give to a class** = the whole class (live), groups (live) and / or chosen students, with "available from / until" and what happens after "until" (read only by default, or closed). Rows show who, dates and the state now (Open / Opens later / Read only / Closed, icon and word). **Change the dates**, **Take back**. A teacher gives to the classes they teach; a school admin to any class. A teacher of a class the course is given to sees it read only. Warning: "12 of 25 students have no licence for <course>" (giving gives no licence).
- **Courses** list: new column "Given to".
- **Students**: "From your teachers" on My courses; the course page (published sections and items open now), status per item (Not opened / Opened / Done, or the lesson's own status), **Mark as done** (page, file, link; once). A lesson from Our content is a real launch and needs the student's licence. After "until": read only, nothing recorded.
- **Tracking**: "viewed" and "done" are kept in `item_progress` and sent to the LRS by the platform (experienced / completed, TRACKING-SPEC "The teacher's own items"). An item a student opened can no longer be deleted ("Hide it instead").

## Code
- Backend: `app/models/giving.py`, migration `0010_groups_and_giving_courses.py`, `app/class_groups.py` (group rules), `app/teaching_give.py` (giving and who a course reaches), `app/my_teaching.py` (the student's side and statements); routes in `app/api/school_classes.py` (`/classes/{id}/groups...`), `app/api/school_teaching.py` (`/courses/{id}/given`, `/give-classes`), `app/api/my_courses.py` (`/my-courses/teaching/...`). `app/teaching.py`: co-teachers read, "given to" names, delete refused when students opened an item. `docs/TRACKING-SPEC.md`: new section.
- Frontend: `admin/ClassGroups.tsx` (on the class page), `teaching/GivePanel.tsx` (on the course page), `student/MyTeachingCoursePage.tsx` (route `/my-courses/t/:id`), "From your teachers" in `student/MyCoursesPage.tsx`, `teaching/OpenItem.tsx` now shared (ItemViewer) by the builder and the student page, `teaching/dates.ts`, `shared/CheckLine.tsx`; `api.groups`, `api.myTeaching`, giving calls in `api.teaching`; EN/FR texts `groups`, `myTeaching`, `teaching.give`.

## Checked
- Backend: **395 passed**, 1 skipped (real-LRS run, on demand). New tests/test_giving.py (8): who makes and sees groups, split / copy / archive / leaving the class, visible group names, who gives to which class (and co-teachers read only), whole class + groups + chosen students add up and follow the roster, draft / dates / read only / closed, the student course page with viewed / done / statements / LRS down / delete refused, lessons need the student's licence and the warning counts.
- Frontend: **264 passed** (teaching/giving-ui.test.tsx, 7 new); tsc and eslint clean.
- Rules I chose: DECISIONS "7b groups and giving a course". Test list: docs/test-lists/2026-12-18-groups-giving.md.
- Tester run 2026-12-19: items 3-27, 29, 30 OK; 28 and 31 partly, no bug (28: the tester used a co-editor; 31: phone width out of the tool's reach). Retest R1 (a non-editor co-teacher sees it read only) and R2 (phone width, owner) OK on 2026-12-19.

## Not in this PR
- Completion rules, conditions, locks with a reason, the teacher's grid (students x items), overrides: 7c.

## Migration 0010, offline SQL (`alembic upgrade 0009:0010 --sql`)
```sql
BEGIN;

-- Running upgrade 0009 -> 0010

ALTER TABLE teaching_items ADD CONSTRAINT uq_teaching_items_id_course_school UNIQUE (id, course_id, school_id);

CREATE TABLE class_groups (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    class_id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    name TEXT NOT NULL, 
    visible_to_members BOOLEAN DEFAULT false NOT NULL, 
    archived_at TIMESTAMP WITH TIME ZONE, 
    created_by UUID, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_class_groups PRIMARY KEY (id), 
    CONSTRAINT ck_class_groups_name CHECK (length(btrim(name)) BETWEEN 1 AND 80), 
    CONSTRAINT fk_class_groups_class_school FOREIGN KEY(class_id, school_id) REFERENCES classes (id, school_id) ON DELETE RESTRICT, 
    CONSTRAINT fk_class_groups_created_by_users FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT uq_class_groups_id_class_school UNIQUE (id, class_id, school_id)
);

CREATE INDEX ix_class_groups_class ON class_groups (class_id);

CREATE UNIQUE INDEX uq_class_groups_class_name_live ON class_groups (class_id, lower(name)) WHERE archived_at IS NULL;

CREATE TABLE class_group_members (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    group_id UUID NOT NULL, 
    class_id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    student_id UUID NOT NULL, 
    added_by UUID, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_class_group_members PRIMARY KEY (id), 
    CONSTRAINT fk_class_group_members_added_by_users FOREIGN KEY(added_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_class_group_members_class_student FOREIGN KEY(class_id, student_id) REFERENCES class_students (class_id, student_id) ON DELETE CASCADE, 
    CONSTRAINT fk_class_group_members_group FOREIGN KEY(group_id, class_id, school_id) REFERENCES class_groups (id, class_id, school_id) ON DELETE CASCADE, 
    CONSTRAINT uq_class_group_members_pair UNIQUE (group_id, student_id)
);

CREATE INDEX ix_class_group_members_student ON class_group_members (school_id, student_id);

CREATE TABLE course_assignments (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    course_id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    class_id UUID NOT NULL, 
    target TEXT NOT NULL, 
    group_id UUID, 
    student_id UUID, 
    available_from TIMESTAMP WITH TIME ZONE, 
    available_until TIMESTAMP WITH TIME ZONE, 
    after_until TEXT DEFAULT 'read_only' NOT NULL, 
    created_by UUID, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_course_assignments PRIMARY KEY (id), 
    CONSTRAINT ck_course_assignments_target_fields CHECK ((target = 'class' AND group_id IS NULL AND student_id IS NULL) OR (target = 'group' AND group_id IS NOT NULL AND student_id IS NULL) OR (target = 'student' AND student_id IS NOT NULL AND group_id IS NULL)), 
    CONSTRAINT ck_course_assignments_after_until CHECK (after_until IN ('read_only', 'closed')), 
    CONSTRAINT ck_course_assignments_target CHECK (target IN ('class', 'group', 'student')), 
    CONSTRAINT ck_course_assignments_dates CHECK (available_from IS NULL OR available_until IS NULL OR available_from < available_until), 
    CONSTRAINT fk_course_assignments_class_school FOREIGN KEY(class_id, school_id) REFERENCES classes (id, school_id) ON DELETE RESTRICT, 
    CONSTRAINT fk_course_assignments_class_student FOREIGN KEY(class_id, student_id) REFERENCES class_students (class_id, student_id) ON DELETE CASCADE, 
    CONSTRAINT fk_course_assignments_course_school FOREIGN KEY(course_id, school_id) REFERENCES teaching_courses (id, school_id) ON DELETE CASCADE, 
    CONSTRAINT fk_course_assignments_created_by_users FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_course_assignments_group FOREIGN KEY(group_id, class_id, school_id) REFERENCES class_groups (id, class_id, school_id) ON DELETE RESTRICT
);

CREATE INDEX ix_course_assignments_class ON course_assignments (school_id, class_id);

CREATE UNIQUE INDEX uq_course_assignments_class ON course_assignments (course_id, class_id) WHERE target = 'class';

CREATE UNIQUE INDEX uq_course_assignments_group ON course_assignments (course_id, group_id) WHERE target = 'group';

CREATE UNIQUE INDEX uq_course_assignments_student ON course_assignments (course_id, class_id, student_id) WHERE target = 'student';

CREATE TABLE item_progress (
    student_id UUID NOT NULL, 
    item_id UUID NOT NULL, 
    course_id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    viewed_at TIMESTAMP WITH TIME ZONE, 
    done_at TIMESTAMP WITH TIME ZONE, 
    override TEXT, 
    override_by UUID, 
    override_at TIMESTAMP WITH TIME ZONE, 
    CONSTRAINT pk_item_progress PRIMARY KEY (student_id, item_id), 
    CONSTRAINT ck_item_progress_override CHECK (override IS NULL OR override IN ('complete', 'excused')), 
    CONSTRAINT ck_item_progress_override_at CHECK ((override IS NULL) = (override_at IS NULL)), 
    CONSTRAINT ck_item_progress_done_after_viewed CHECK (done_at IS NULL OR viewed_at IS NOT NULL), 
    CONSTRAINT fk_item_progress_item FOREIGN KEY(item_id, course_id, school_id) REFERENCES teaching_items (id, course_id, school_id) ON DELETE RESTRICT, 
    CONSTRAINT fk_item_progress_override_by_users FOREIGN KEY(override_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_item_progress_student_id_users FOREIGN KEY(student_id) REFERENCES users (id) ON DELETE RESTRICT
);

CREATE INDEX ix_item_progress_course ON item_progress (course_id, student_id);

UPDATE alembic_version SET version_num='0010' WHERE alembic_version.version_num = '0009';

COMMIT;

```

🤖 Generated with [Claude Code](https://claude.com/claude-code)
