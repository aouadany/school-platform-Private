BEGIN;

-- Running upgrade 0001 -> 0002

CREATE TABLE schools (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    name TEXT NOT NULL, 
    slug TEXT, 
    active BOOLEAN DEFAULT true NOT NULL, 
    arabic_enabled BOOLEAN DEFAULT false NOT NULL, 
    brand_color TEXT, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_schools PRIMARY KEY (id), 
    CONSTRAINT ck_schools_brand_color CHECK (brand_color IS NULL OR brand_color ~ '^#[0-9a-f]{6}$'), 
    CONSTRAINT ck_schools_slug CHECK (slug IS NULL OR slug ~ '^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$')
);

CREATE UNIQUE INDEX uq_schools_slug_lower ON schools (lower(slug)) WHERE slug IS NOT NULL;

CREATE TABLE school_assets (
    school_id UUID NOT NULL, 
    kind TEXT NOT NULL, 
    content_type TEXT NOT NULL, 
    data BYTEA NOT NULL, 
    width INTEGER NOT NULL, 
    height INTEGER NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_school_assets PRIMARY KEY (school_id, kind), 
    CONSTRAINT ck_school_assets_kind CHECK (kind IN ('logo', 'favicon', 'sign_in_image')), 
    CONSTRAINT ck_school_assets_content_type CHECK (content_type IN ('image/png', 'image/webp')), 
    CONSTRAINT ck_school_assets_data_size CHECK (octet_length(data) <= 2097152), 
    CONSTRAINT fk_school_assets_school_id_schools FOREIGN KEY(school_id) REFERENCES schools (id) ON DELETE CASCADE
);

CREATE TABLE membership_events (
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    actor_id UUID, 
    user_id UUID, 
    school_id UUID, 
    role TEXT NOT NULL, 
    action TEXT NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_membership_events PRIMARY KEY (id), 
    CONSTRAINT ck_membership_events_action CHECK (action IN ('added', 'removed')), 
    CONSTRAINT ck_membership_events_role CHECK (role IN ('school_admin', 'coordinator', 'teacher', 'student')), 
    CONSTRAINT fk_membership_events_actor_id_users FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_membership_events_school_id_schools FOREIGN KEY(school_id) REFERENCES schools (id) ON DELETE SET NULL, 
    CONSTRAINT fk_membership_events_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_membership_events_school_id ON membership_events (school_id);

CREATE INDEX ix_membership_events_user_id ON membership_events (user_id);

ALTER TABLE users ADD COLUMN parent_account BOOLEAN DEFAULT false NOT NULL;

UPDATE users SET parent_account = true WHERE id IN (SELECT parent_id FROM parent_links);

ALTER TABLE users ADD COLUMN home_school_id UUID;

ALTER TABLE users ADD CONSTRAINT fk_users_home_school_id_schools FOREIGN KEY(home_school_id) REFERENCES schools (id) ON DELETE SET NULL;

CREATE INDEX ix_users_home_school_id ON users (home_school_id);

DELETE FROM memberships WHERE school_id IS NULL;

ALTER TABLE memberships ALTER COLUMN school_id SET NOT NULL;

ALTER TABLE memberships ADD CONSTRAINT fk_memberships_school_id_schools FOREIGN KEY(school_id) REFERENCES schools (id) ON DELETE RESTRICT;

ALTER TABLE memberships DROP CONSTRAINT uq_memberships_user_school_role;

ALTER TABLE memberships ADD CONSTRAINT uq_memberships_user_school_role UNIQUE (user_id, school_id, role);

CREATE INDEX ix_memberships_school_id ON memberships (school_id);

UPDATE alembic_version SET version_num='0002' WHERE alembic_version.version_num = '0001';

COMMIT;

