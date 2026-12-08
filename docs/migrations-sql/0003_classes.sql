BEGIN;

-- Running upgrade 0002 -> 0003

CREATE TABLE classes (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    school_id UUID NOT NULL, 
    name TEXT NOT NULL, 
    grade TEXT, 
    subject TEXT, 
    archived_at TIMESTAMP WITH TIME ZONE, 
    created_by UUID, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_classes PRIMARY KEY (id), 
    CONSTRAINT ck_classes_name CHECK (length(btrim(name)) BETWEEN 1 AND 120), 
    CONSTRAINT ck_classes_grade CHECK (grade IS NULL OR length(grade) BETWEEN 1 AND 20), 
    CONSTRAINT ck_classes_subject CHECK (subject IS NULL OR length(subject) BETWEEN 1 AND 120), 
    CONSTRAINT fk_classes_school_id_schools FOREIGN KEY(school_id) REFERENCES schools (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_classes_created_by_users FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT uq_classes_id_school UNIQUE (id, school_id)
);

CREATE INDEX ix_classes_school_id ON classes (school_id);

CREATE UNIQUE INDEX uq_classes_school_name_live ON classes (school_id, lower(name)) WHERE archived_at IS NULL;

CREATE TABLE class_teachers (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    class_id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    teacher_id UUID NOT NULL, 
    teacher_role TEXT DEFAULT 'teacher' NOT NULL, 
    created_by UUID, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_class_teachers PRIMARY KEY (id), 
    CONSTRAINT ck_class_teachers_teacher_role CHECK (teacher_role = 'teacher'), 
    CONSTRAINT fk_class_teachers_class_school FOREIGN KEY(class_id, school_id) REFERENCES classes (id, school_id) ON DELETE CASCADE, 
    CONSTRAINT fk_class_teachers_teacher_membership FOREIGN KEY(teacher_id, school_id, teacher_role) REFERENCES memberships (user_id, school_id, role) ON DELETE CASCADE, 
    CONSTRAINT fk_class_teachers_created_by_users FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT uq_class_teachers_pair UNIQUE (class_id, teacher_id)
);

CREATE INDEX ix_class_teachers_teacher ON class_teachers (school_id, teacher_id);

CREATE TABLE class_students (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    class_id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    student_id UUID NOT NULL, 
    student_role TEXT DEFAULT 'student' NOT NULL, 
    status TEXT DEFAULT 'active' NOT NULL, 
    requested_at TIMESTAMP WITH TIME ZONE, 
    decided_by UUID, 
    decided_at TIMESTAMP WITH TIME ZONE, 
    added_by UUID, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_class_students PRIMARY KEY (id), 
    CONSTRAINT ck_class_students_student_role CHECK (student_role = 'student'), 
    CONSTRAINT ck_class_students_status CHECK (status IN ('active', 'pending', 'refused', 'left')), 
    CONSTRAINT fk_class_students_class_school FOREIGN KEY(class_id, school_id) REFERENCES classes (id, school_id) ON DELETE RESTRICT, 
    CONSTRAINT fk_class_students_student_membership FOREIGN KEY(student_id, school_id, student_role) REFERENCES memberships (user_id, school_id, role) ON DELETE CASCADE, 
    CONSTRAINT fk_class_students_decided_by_users FOREIGN KEY(decided_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_class_students_added_by_users FOREIGN KEY(added_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT uq_class_students_pair UNIQUE (class_id, student_id)
);

CREATE INDEX ix_class_students_student ON class_students (school_id, student_id);

ALTER TABLE users ADD COLUMN language TEXT;

ALTER TABLE users ADD CONSTRAINT ck_users_language CHECK (language IS NULL OR language IN ('en', 'fr', 'ar'));

ALTER TABLE password_events DROP CONSTRAINT ck_password_events_kind;

ALTER TABLE password_events ADD CONSTRAINT ck_password_events_kind CHECK (kind IN ('account_created', 'admin_reset', 'staff_reset', 'own_change', 'first_sign_in_change'));

UPDATE alembic_version SET version_num='0003' WHERE alembic_version.version_num = '0002';

COMMIT;

