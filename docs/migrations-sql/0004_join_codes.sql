BEGIN;

-- Running upgrade 0003 -> 0004

CREATE TABLE class_codes (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    class_id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    code TEXT NOT NULL, 
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    max_uses INTEGER, 
    uses INTEGER DEFAULT 0 NOT NULL, 
    status TEXT DEFAULT 'active' NOT NULL, 
    created_by UUID, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_class_codes PRIMARY KEY (id), 
    CONSTRAINT ck_class_codes_status CHECK (status IN ('active', 'revoked')), 
    CONSTRAINT ck_class_codes_code_format CHECK (code ~ '^[ABCDEFGHJKMNPQRSTUVWXYZ23456789]{8}$'), 
    CONSTRAINT ck_class_codes_max_uses CHECK (max_uses IS NULL OR max_uses BETWEEN 1 AND 1000), 
    CONSTRAINT ck_class_codes_uses CHECK (uses >= 0), 
    CONSTRAINT fk_class_codes_class_school FOREIGN KEY(class_id, school_id) REFERENCES classes (id, school_id) ON DELETE CASCADE, 
    CONSTRAINT fk_class_codes_created_by_users FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT uq_class_codes_code UNIQUE (code)
);

CREATE INDEX ix_class_codes_class ON class_codes (class_id);

CREATE TABLE join_events (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    class_id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    student_id UUID NOT NULL, 
    code_id UUID, 
    action TEXT NOT NULL, 
    actor_id UUID, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_join_events PRIMARY KEY (id), 
    CONSTRAINT ck_join_events_action CHECK (action IN ('requested', 'approved', 'refused', 'withdrawn')), 
    CONSTRAINT fk_join_events_actor_id_users FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_join_events_class_school FOREIGN KEY(class_id, school_id) REFERENCES classes (id, school_id) ON DELETE RESTRICT, 
    CONSTRAINT fk_join_events_code_id_class_codes FOREIGN KEY(code_id) REFERENCES class_codes (id) ON DELETE SET NULL, 
    CONSTRAINT fk_join_events_student_id_users FOREIGN KEY(student_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_join_events_class ON join_events (class_id);

CREATE INDEX ix_join_events_student ON join_events (school_id, student_id);

UPDATE alembic_version SET version_num='0004' WHERE alembic_version.version_num = '0003';

COMMIT;

