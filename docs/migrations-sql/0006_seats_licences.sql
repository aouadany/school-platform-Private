BEGIN;

-- Running upgrade 0005 -> 0006

ALTER TABLE content_grants ADD COLUMN student_seats INTEGER;

ALTER TABLE content_grants ADD COLUMN teacher_seats INTEGER;

ALTER TABLE content_grants ADD CONSTRAINT ck_content_grants_student_seats CHECK (student_seats IS NULL OR student_seats BETWEEN 0 AND 100000);

ALTER TABLE content_grants ADD CONSTRAINT ck_content_grants_teacher_seats CHECK (teacher_seats IS NULL OR teacher_seats BETWEEN 0 AND 100000);

ALTER TABLE content_grants ADD CONSTRAINT uq_content_grants_id_school UNIQUE (id, school_id);

ALTER TABLE content_events DROP CONSTRAINT ck_content_events_action;

ALTER TABLE content_events ADD CONSTRAINT ck_content_events_action CHECK (action IN ('uploaded', 'published', 'withdrawn', 'granted', 'grant_changed', 'revoked', 'preview_opened', 'seats_changed', 'licences_changed'));

CREATE TABLE content_class_licences (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    grant_id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    class_id UUID NOT NULL, 
    started_by UUID, 
    started_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    ended_by UUID, 
    ended_at TIMESTAMP WITH TIME ZONE, 
    CONSTRAINT pk_content_class_licences PRIMARY KEY (id), 
    CONSTRAINT ck_content_class_licences_period CHECK (ended_at IS NULL OR ended_at >= started_at), 
    CONSTRAINT fk_content_class_licences_grant_school FOREIGN KEY(grant_id, school_id) REFERENCES content_grants (id, school_id) ON DELETE RESTRICT, 
    CONSTRAINT fk_content_class_licences_class_school FOREIGN KEY(class_id, school_id) REFERENCES classes (id, school_id) ON DELETE RESTRICT, 
    CONSTRAINT fk_content_class_licences_started_by_users FOREIGN KEY(started_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_content_class_licences_ended_by_users FOREIGN KEY(ended_by) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_content_class_licences_class ON content_class_licences (class_id);

CREATE UNIQUE INDEX uq_content_class_licences_one_on ON content_class_licences (grant_id, class_id) WHERE ended_at IS NULL;

CREATE TABLE content_licence_notices (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    grant_id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    kind TEXT DEFAULT 'seats_reduced' NOT NULL, 
    student_count INTEGER NOT NULL, 
    teacher_count INTEGER NOT NULL, 
    created_by UUID, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    dismissed_by UUID, 
    dismissed_at TIMESTAMP WITH TIME ZONE, 
    CONSTRAINT pk_content_licence_notices PRIMARY KEY (id), 
    CONSTRAINT ck_content_licence_notices_kind CHECK (kind IN ('seats_reduced')), 
    CONSTRAINT ck_content_licence_notices_counts CHECK (student_count >= 0 AND teacher_count >= 0), 
    CONSTRAINT fk_content_licence_notices_grant_school FOREIGN KEY(grant_id, school_id) REFERENCES content_grants (id, school_id) ON DELETE RESTRICT, 
    CONSTRAINT fk_content_licence_notices_created_by_users FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_content_licence_notices_dismissed_by_users FOREIGN KEY(dismissed_by) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_content_licence_notices_open ON content_licence_notices (school_id) WHERE dismissed_at IS NULL;

CREATE TABLE content_licences (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    grant_id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    user_id UUID NOT NULL, 
    role TEXT NOT NULL, 
    source TEXT NOT NULL, 
    class_licence_id UUID, 
    state TEXT NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    given_by UUID, 
    started_at TIMESTAMP WITH TIME ZONE, 
    ended_at TIMESTAMP WITH TIME ZONE, 
    ended_reason TEXT, 
    ended_by UUID, 
    notice_id UUID, 
    CONSTRAINT pk_content_licences PRIMARY KEY (id), 
    CONSTRAINT ck_content_licences_role CHECK (role IN ('student', 'teacher')), 
    CONSTRAINT ck_content_licences_source CHECK (source IN ('person', 'class')), 
    CONSTRAINT ck_content_licences_state CHECK (state IN ('live', 'waiting', 'ended')), 
    CONSTRAINT ck_content_licences_ended_reason CHECK (ended_reason IS NULL OR ended_reason IN ('revoked', 'left_class', 'class_licence_off', 'grant_revoked', 'seats_reduced', 'replaced')), 
    CONSTRAINT ck_content_licences_class_source CHECK ((source = 'class') = (class_licence_id IS NOT NULL)), 
    CONSTRAINT ck_content_licences_teacher_by_hand CHECK (role = 'student' OR source = 'person'), 
    CONSTRAINT ck_content_licences_state_fields CHECK ((state = 'live' AND started_at IS NOT NULL AND ended_at IS NULL AND ended_reason IS NULL) OR (state = 'waiting' AND source = 'class' AND started_at IS NULL AND ended_at IS NULL AND ended_reason IS NULL) OR (state = 'ended' AND ended_at IS NOT NULL AND ended_reason IS NOT NULL)), 
    CONSTRAINT fk_content_licences_grant_school FOREIGN KEY(grant_id, school_id) REFERENCES content_grants (id, school_id) ON DELETE RESTRICT, 
    CONSTRAINT fk_content_licences_user_membership FOREIGN KEY(user_id, school_id, role) REFERENCES memberships (user_id, school_id, role) ON DELETE CASCADE, 
    CONSTRAINT fk_content_licences_class_licence_id_content_class_licences FOREIGN KEY(class_licence_id) REFERENCES content_class_licences (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_content_licences_notice_id_content_licence_notices FOREIGN KEY(notice_id) REFERENCES content_licence_notices (id) ON DELETE SET NULL, 
    CONSTRAINT fk_content_licences_given_by_users FOREIGN KEY(given_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_content_licences_ended_by_users FOREIGN KEY(ended_by) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_content_licences_grant_state ON content_licences (grant_id, state, created_at);

CREATE INDEX ix_content_licences_person ON content_licences (school_id, user_id);

CREATE INDEX ix_content_licences_class_licence ON content_licences (class_licence_id);

CREATE INDEX ix_content_licences_notice ON content_licences (notice_id);

CREATE UNIQUE INDEX uq_content_licences_one_open ON content_licences (grant_id, user_id) WHERE state <> 'ended';

UPDATE alembic_version SET version_num='0006' WHERE alembic_version.version_num = '0005';

COMMIT;

