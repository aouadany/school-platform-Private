BEGIN;

-- Running upgrade 0010 -> 0011

ALTER TABLE schools ADD COLUMN html_blocks_enabled BOOLEAN DEFAULT true NOT NULL;

UPDATE alembic_version SET version_num='0011' WHERE alembic_version.version_num = '0010';

COMMIT;

