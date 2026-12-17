BEGIN;

-- Running upgrade 0006 -> 0007

ALTER TABLE users ADD COLUMN tracking_id UUID DEFAULT gen_random_uuid() NOT NULL;

ALTER TABLE users ADD CONSTRAINT uq_users_tracking_id UNIQUE (tracking_id);

ALTER TABLE content_events DROP CONSTRAINT ck_content_events_action;

ALTER TABLE content_events ADD CONSTRAINT ck_content_events_action CHECK (action IN ('uploaded', 'published', 'withdrawn', 'granted', 'grant_changed', 'revoked', 'preview_opened', 'seats_changed', 'licences_changed', 'test_launched'));

CREATE TABLE cmi5_registrations (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    user_id UUID NOT NULL, 
    course_id UUID NOT NULL, 
    school_id UUID, 
    is_test BOOLEAN NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    ended_at TIMESTAMP WITH TIME ZONE, 
    CONSTRAINT pk_cmi5_registrations PRIMARY KEY (id), 
    CONSTRAINT ck_cmi5_registrations_real_has_school CHECK (is_test OR school_id IS NOT NULL), 
    CONSTRAINT ck_cmi5_registrations_only_tests_end CHECK (ended_at IS NULL OR is_test), 
    CONSTRAINT ck_cmi5_registrations_period CHECK (ended_at IS NULL OR ended_at >= created_at), 
    CONSTRAINT fk_cmi5_registrations_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_cmi5_registrations_course_id_content_courses FOREIGN KEY(course_id) REFERENCES content_courses (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_cmi5_registrations_school_id_schools FOREIGN KEY(school_id) REFERENCES schools (id) ON DELETE RESTRICT
);

CREATE INDEX ix_cmi5_registrations_course_school ON cmi5_registrations (course_id, school_id);

CREATE UNIQUE INDEX uq_cmi5_registrations_real ON cmi5_registrations (user_id, course_id) WHERE NOT is_test;

CREATE UNIQUE INDEX uq_cmi5_registrations_open_test ON cmi5_registrations (user_id, course_id) WHERE is_test AND ended_at IS NULL;

CREATE TABLE cmi5_launches (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    registration_id UUID NOT NULL, 
    version_id UUID NOT NULL, 
    au_row_id UUID NOT NULL, 
    launch_mode TEXT NOT NULL, 
    fetch_hash TEXT NOT NULL, 
    token_hash TEXT, 
    fetch_used_at TIMESTAMP WITH TIME ZONE, 
    launched_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    initialized_at TIMESTAMP WITH TIME ZONE, 
    terminated_at TIMESTAMP WITH TIME ZONE, 
    abandoned_at TIMESTAMP WITH TIME ZONE, 
    CONSTRAINT pk_cmi5_launches PRIMARY KEY (id), 
    CONSTRAINT ck_cmi5_launches_launch_mode CHECK (launch_mode IN ('Normal', 'Browse', 'Review')), 
    CONSTRAINT ck_cmi5_launches_expiry CHECK (expires_at > launched_at), 
    CONSTRAINT ck_cmi5_launches_token_after_fetch CHECK ((fetch_used_at IS NULL) = (token_hash IS NULL)), 
    CONSTRAINT ck_cmi5_launches_initialized_after_fetch CHECK (initialized_at IS NULL OR fetch_used_at IS NOT NULL), 
    CONSTRAINT ck_cmi5_launches_terminated_after_initialized CHECK (terminated_at IS NULL OR initialized_at IS NOT NULL), 
    CONSTRAINT ck_cmi5_launches_one_ending CHECK (terminated_at IS NULL OR abandoned_at IS NULL), 
    CONSTRAINT fk_cmi5_launches_registration_id_cmi5_registrations FOREIGN KEY(registration_id) REFERENCES cmi5_registrations (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_cmi5_launches_version_id_content_versions FOREIGN KEY(version_id) REFERENCES content_versions (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_cmi5_launches_au_row_id_content_aus FOREIGN KEY(au_row_id) REFERENCES content_aus (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_cmi5_launches_fetch_hash UNIQUE (fetch_hash), 
    CONSTRAINT uq_cmi5_launches_token_hash UNIQUE (token_hash)
);

CREATE INDEX ix_cmi5_launches_registration ON cmi5_launches (registration_id, launched_at);

CREATE TABLE progress_aus (
    registration_id UUID NOT NULL, 
    au_iri TEXT NOT NULL, 
    first_launched_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    last_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    completed_at TIMESTAMP WITH TIME ZONE, 
    passed_at TIMESTAMP WITH TIME ZONE, 
    failed_at TIMESTAMP WITH TIME ZONE, 
    satisfied_at TIMESTAMP WITH TIME ZONE, 
    score_scaled NUMERIC(5, 4), 
    seconds_spent INTEGER DEFAULT 0 NOT NULL, 
    CONSTRAINT pk_progress_aus PRIMARY KEY (registration_id, au_iri), 
    CONSTRAINT ck_progress_aus_score CHECK (score_scaled IS NULL OR score_scaled BETWEEN -1 AND 1), 
    CONSTRAINT ck_progress_aus_seconds CHECK (seconds_spent >= 0), 
    CONSTRAINT ck_progress_aus_satisfied_after_launch CHECK (satisfied_at IS NULL OR satisfied_at >= first_launched_at), 
    CONSTRAINT fk_progress_aus_registration_id_cmi5_registrations FOREIGN KEY(registration_id) REFERENCES cmi5_registrations (id) ON DELETE RESTRICT
);

CREATE TABLE progress_courses (
    registration_id UUID NOT NULL, 
    status TEXT DEFAULT 'not_started' NOT NULL, 
    satisfied_at TIMESTAMP WITH TIME ZONE, 
    aus_satisfied INTEGER DEFAULT 0 NOT NULL, 
    aus_counted INTEGER DEFAULT 0 NOT NULL, 
    seconds_spent INTEGER DEFAULT 0 NOT NULL, 
    last_at TIMESTAMP WITH TIME ZONE, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_progress_courses PRIMARY KEY (registration_id), 
    CONSTRAINT ck_progress_courses_status CHECK (status IN ('not_started', 'in_progress', 'completed', 'passed', 'failed')), 
    CONSTRAINT ck_progress_courses_counts CHECK (aus_satisfied >= 0 AND aus_counted >= 0 AND aus_satisfied <= aus_counted), 
    CONSTRAINT ck_progress_courses_seconds CHECK (seconds_spent >= 0), 
    CONSTRAINT ck_progress_courses_satisfied_status CHECK ((satisfied_at IS NULL) OR status IN ('completed', 'passed')), 
    CONSTRAINT fk_progress_courses_registration_id_cmi5_registrations FOREIGN KEY(registration_id) REFERENCES cmi5_registrations (id) ON DELETE RESTRICT
);

CREATE TABLE cmi5_refusals (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    version_id UUID NOT NULL, 
    au_iri TEXT NOT NULL, 
    rule TEXT NOT NULL, 
    count INTEGER DEFAULT 1 NOT NULL, 
    first_seen_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    last_seen_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_cmi5_refusals PRIMARY KEY (id), 
    CONSTRAINT ck_cmi5_refusals_rule CHECK (rule ~ '^[a-z][a-z0-9_]{0,39}$'), 
    CONSTRAINT ck_cmi5_refusals_count CHECK (count >= 1), 
    CONSTRAINT ck_cmi5_refusals_seen CHECK (last_seen_at >= first_seen_at), 
    CONSTRAINT fk_cmi5_refusals_version_id_content_versions FOREIGN KEY(version_id) REFERENCES content_versions (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_cmi5_refusals_version_au_rule UNIQUE (version_id, au_iri, rule)
);

UPDATE alembic_version SET version_num='0007' WHERE alembic_version.version_num = '0006';

COMMIT;

