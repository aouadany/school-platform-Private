BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 0001

CREATE TABLE auth_rate_limits (
    bucket TEXT NOT NULL, 
    key_hash TEXT NOT NULL, 
    window_start TIMESTAMP WITH TIME ZONE NOT NULL, 
    count INTEGER NOT NULL, 
    CONSTRAINT pk_auth_rate_limits PRIMARY KEY (bucket, key_hash, window_start)
);

CREATE INDEX ix_auth_rate_limits_window_start ON auth_rate_limits (window_start);

CREATE TABLE users (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    email TEXT, 
    username TEXT, 
    password_hash TEXT, 
    role TEXT NOT NULL, 
    display_name TEXT NOT NULL, 
    first_name TEXT, 
    last_name TEXT, 
    email_unverified BOOLEAN DEFAULT false NOT NULL, 
    active BOOLEAN DEFAULT true NOT NULL, 
    created_by UUID, 
    must_change_password BOOLEAN DEFAULT false NOT NULL, 
    temp_password_expires_at TIMESTAMP WITH TIME ZONE, 
    temp_password_used_at TIMESTAMP WITH TIME ZONE, 
    temp_password_issued_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_users PRIMARY KEY (id), 
    CONSTRAINT ck_users_role CHECK (role IN ('owner', 'user')), 
    CONSTRAINT ck_users_email_or_username CHECK (email IS NOT NULL OR username IS NOT NULL), 
    CONSTRAINT fk_users_created_by_users FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);

CREATE UNIQUE INDEX uq_users_email_lower ON users (lower(email));

CREATE UNIQUE INDEX uq_users_username_lower ON users (lower(username)) WHERE username IS NOT NULL;

CREATE TABLE memberships (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    user_id UUID NOT NULL, 
    school_id UUID, 
    role TEXT NOT NULL, 
    created_by UUID, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_memberships PRIMARY KEY (id), 
    CONSTRAINT ck_memberships_role CHECK (role IN ('school_admin', 'coordinator', 'teacher', 'student')), 
    CONSTRAINT fk_memberships_created_by_users FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_memberships_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
    CONSTRAINT uq_memberships_user_school_role UNIQUE NULLS NOT DISTINCT (user_id, school_id, role)
);

CREATE INDEX ix_memberships_user_id ON memberships (user_id);

CREATE TABLE parent_links (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    parent_id UUID NOT NULL, 
    child_id UUID NOT NULL, 
    created_by UUID, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_parent_links PRIMARY KEY (id), 
    CONSTRAINT ck_parent_links_not_self CHECK (parent_id <> child_id), 
    CONSTRAINT fk_parent_links_child_id_users FOREIGN KEY(child_id) REFERENCES users (id) ON DELETE CASCADE, 
    CONSTRAINT fk_parent_links_created_by_users FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_parent_links_parent_id_users FOREIGN KEY(parent_id) REFERENCES users (id) ON DELETE CASCADE, 
    CONSTRAINT uq_parent_links_parent_child UNIQUE (parent_id, child_id)
);

CREATE INDEX ix_parent_links_child_id ON parent_links (child_id);

CREATE INDEX ix_parent_links_parent_id ON parent_links (parent_id);

CREATE TABLE password_events (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    user_id UUID NOT NULL, 
    actor_id UUID, 
    kind TEXT NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_password_events PRIMARY KEY (id), 
    CONSTRAINT ck_password_events_kind CHECK (kind IN ('account_created', 'admin_reset', 'own_change', 'first_sign_in_change')), 
    CONSTRAINT fk_password_events_actor_id_users FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_password_events_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_password_events_user_id ON password_events (user_id);

CREATE TABLE sessions (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    user_id UUID NOT NULL, 
    secret_hash TEXT NOT NULL, 
    prev_secret_hash TEXT, 
    rotated_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    last_used_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    revoked_at TIMESTAMP WITH TIME ZONE, 
    revoked_reason TEXT, 
    user_agent TEXT, 
    ip TEXT, 
    CONSTRAINT pk_sessions PRIMARY KEY (id), 
    CONSTRAINT fk_sessions_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_sessions_expires_at ON sessions (expires_at);

CREATE INDEX ix_sessions_user_id ON sessions (user_id);

INSERT INTO alembic_version (version_num) VALUES ('0001') RETURNING alembic_version.version_num;

COMMIT;

