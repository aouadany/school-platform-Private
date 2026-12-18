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

