BEGIN;

-- Running upgrade 0004 -> 0005

CREATE TABLE content_courses (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    cmi5_course_id TEXT NOT NULL, 
    title TEXT NOT NULL, 
    language TEXT, 
    subject TEXT, 
    grade TEXT, 
    chapter TEXT, 
    status TEXT DEFAULT 'active' NOT NULL, 
    created_by UUID, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_content_courses PRIMARY KEY (id), 
    CONSTRAINT ck_content_courses_status CHECK (status IN ('active', 'retired')), 
    CONSTRAINT ck_content_courses_cmi5_course_id CHECK (length(cmi5_course_id) BETWEEN 1 AND 1000), 
    CONSTRAINT ck_content_courses_title CHECK (length(btrim(title)) BETWEEN 1 AND 300), 
    CONSTRAINT ck_content_courses_language CHECK (language IS NULL OR length(language) BETWEEN 1 AND 35), 
    CONSTRAINT ck_content_courses_subject CHECK (subject IS NULL OR length(subject) BETWEEN 1 AND 120), 
    CONSTRAINT ck_content_courses_grade CHECK (grade IS NULL OR length(grade) BETWEEN 1 AND 120), 
    CONSTRAINT ck_content_courses_chapter CHECK (chapter IS NULL OR length(chapter) BETWEEN 1 AND 120), 
    CONSTRAINT fk_content_courses_created_by_users FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT uq_content_courses_cmi5_course_id UNIQUE (cmi5_course_id)
);

CREATE TABLE content_versions (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    course_id UUID NOT NULL, 
    number INTEGER NOT NULL, 
    status TEXT DEFAULT 'draft' NOT NULL, 
    storage_prefix TEXT NOT NULL, 
    sha256 TEXT NOT NULL, 
    size_bytes BIGINT NOT NULL, 
    file_count INTEGER NOT NULL, 
    has_scorm BOOLEAN DEFAULT false NOT NULL, 
    scorm_version TEXT, 
    au_count INTEGER NOT NULL, 
    au_ids TEXT[] NOT NULL, 
    warnings JSONB DEFAULT '[]'::jsonb NOT NULL, 
    uploaded_by UUID, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    published_at TIMESTAMP WITH TIME ZONE, 
    CONSTRAINT pk_content_versions PRIMARY KEY (id), 
    CONSTRAINT ck_content_versions_number CHECK (number >= 1), 
    CONSTRAINT ck_content_versions_status CHECK (status IN ('draft', 'published', 'withdrawn')), 
    CONSTRAINT ck_content_versions_sha256 CHECK (sha256 ~ '^[0-9a-f]{64}$'), 
    CONSTRAINT ck_content_versions_size_bytes CHECK (size_bytes >= 0), 
    CONSTRAINT ck_content_versions_file_count CHECK (file_count >= 1), 
    CONSTRAINT ck_content_versions_au_count CHECK (au_count >= 1), 
    CONSTRAINT ck_content_versions_scorm_version CHECK (scorm_version IS NULL OR scorm_version IN ('1.2', '2004')), 
    CONSTRAINT ck_content_versions_au_ids_count CHECK (cardinality(au_ids) = au_count), 
    CONSTRAINT ck_content_versions_scorm_flag CHECK (has_scorm OR scorm_version IS NULL), 
    CONSTRAINT ck_content_versions_published_at CHECK ((published_at IS NULL OR status IN ('published', 'withdrawn')) AND (status <> 'published' OR published_at IS NOT NULL)), 
    CONSTRAINT fk_content_versions_course_id_content_courses FOREIGN KEY(course_id) REFERENCES content_courses (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_content_versions_uploaded_by_users FOREIGN KEY(uploaded_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT uq_content_versions_course_number UNIQUE (course_id, number), 
    CONSTRAINT uq_content_versions_storage_prefix UNIQUE (storage_prefix)
);

CREATE INDEX ix_content_versions_course ON content_versions (course_id);

CREATE UNIQUE INDEX uq_content_versions_one_published ON content_versions (course_id) WHERE status = 'published';

CREATE TABLE content_aus (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    version_id UUID NOT NULL, 
    au_id TEXT NOT NULL, 
    title TEXT NOT NULL, 
    launch_path TEXT NOT NULL, 
    launch_method TEXT NOT NULL, 
    move_on TEXT NOT NULL, 
    mastery_score NUMERIC(4, 3), 
    launch_parameters TEXT, 
    entitlement_key TEXT, 
    position INTEGER NOT NULL, 
    CONSTRAINT pk_content_aus PRIMARY KEY (id), 
    CONSTRAINT ck_content_aus_position CHECK (position >= 1), 
    CONSTRAINT ck_content_aus_au_id CHECK (length(au_id) BETWEEN 1 AND 1000), 
    CONSTRAINT ck_content_aus_title CHECK (length(btrim(title)) BETWEEN 1 AND 300), 
    CONSTRAINT ck_content_aus_launch_path CHECK (length(launch_path) BETWEEN 1 AND 1000), 
    CONSTRAINT ck_content_aus_launch_method CHECK (launch_method IN ('AnyWindow', 'OwnWindow')), 
    CONSTRAINT ck_content_aus_move_on CHECK (move_on IN ('NotApplicable', 'Passed', 'Completed', 'CompletedAndPassed', 'CompletedOrPassed')), 
    CONSTRAINT ck_content_aus_mastery_score CHECK (mastery_score IS NULL OR mastery_score BETWEEN 0 AND 1), 
    CONSTRAINT ck_content_aus_launch_parameters CHECK (launch_parameters IS NULL OR length(launch_parameters) BETWEEN 1 AND 4000), 
    CONSTRAINT ck_content_aus_entitlement_key CHECK (entitlement_key IS NULL OR length(entitlement_key) BETWEEN 1 AND 1000), 
    CONSTRAINT fk_content_aus_version_id_content_versions FOREIGN KEY(version_id) REFERENCES content_versions (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_content_aus_version_au UNIQUE (version_id, au_id), 
    CONSTRAINT uq_content_aus_version_position UNIQUE (version_id, position)
);

CREATE TABLE content_grants (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    course_id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    starts_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    ends_at TIMESTAMP WITH TIME ZONE, 
    status TEXT DEFAULT 'active' NOT NULL, 
    granted_by UUID, 
    revoked_by UUID, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    revoked_at TIMESTAMP WITH TIME ZONE, 
    CONSTRAINT pk_content_grants PRIMARY KEY (id), 
    CONSTRAINT ck_content_grants_status CHECK (status IN ('active', 'revoked')), 
    CONSTRAINT ck_content_grants_period CHECK (ends_at IS NULL OR ends_at > starts_at), 
    CONSTRAINT ck_content_grants_revoked_at CHECK ((status = 'active' AND revoked_at IS NULL) OR (status = 'revoked' AND revoked_at IS NOT NULL)), 
    CONSTRAINT fk_content_grants_course_id_content_courses FOREIGN KEY(course_id) REFERENCES content_courses (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_content_grants_granted_by_users FOREIGN KEY(granted_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_content_grants_revoked_by_users FOREIGN KEY(revoked_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_content_grants_school_id_schools FOREIGN KEY(school_id) REFERENCES schools (id) ON DELETE RESTRICT
);

CREATE INDEX ix_content_grants_school ON content_grants (school_id);

CREATE UNIQUE INDEX uq_content_grants_one_active ON content_grants (course_id, school_id) WHERE status = 'active';

CREATE TABLE content_events (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    course_id UUID NOT NULL, 
    version_id UUID, 
    school_id UUID, 
    actor_id UUID, 
    action TEXT NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_content_events PRIMARY KEY (id), 
    CONSTRAINT ck_content_events_action CHECK (action IN ('uploaded', 'published', 'withdrawn', 'granted', 'grant_changed', 'revoked', 'preview_opened')), 
    CONSTRAINT fk_content_events_actor_id_users FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_content_events_course_id_content_courses FOREIGN KEY(course_id) REFERENCES content_courses (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_content_events_school_id_schools FOREIGN KEY(school_id) REFERENCES schools (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_content_events_version_id_content_versions FOREIGN KEY(version_id) REFERENCES content_versions (id) ON DELETE RESTRICT
);

CREATE INDEX ix_content_events_course ON content_events (course_id, created_at);

UPDATE alembic_version SET version_num='0005' WHERE alembic_version.version_num = '0004';

COMMIT;

