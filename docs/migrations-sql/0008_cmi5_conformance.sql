BEGIN;

-- Running upgrade 0007 -> 0008

ALTER TABLE content_versions ADD COLUMN blocks JSONB DEFAULT '[]'::jsonb NOT NULL;

ALTER TABLE cmi5_launches ADD COLUMN prefs_read_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE cmi5_launches ADD COLUMN defined_verbs TEXT[] DEFAULT '{}'::text[] NOT NULL;

ALTER TABLE progress_courses ADD COLUMN blocks_satisfied TEXT[] DEFAULT '{}'::text[] NOT NULL;

UPDATE alembic_version SET version_num='0008' WHERE alembic_version.version_num = '0007';

COMMIT;

