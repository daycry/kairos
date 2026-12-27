"""Schema version 24 (T-13 of memory-learning): the index of the trash and two corrections of rows. `trash.py` reads it; there is no new table."""

SCHEMA = """
-- trash (schema version 24)
-- Additive: one partial index of `memory_items` that a previous release ignores.
-- Skipped once applied: a repeated `admin migrate` takes no lock for it.
SET LOCAL lock_timeout = '5s';
DO $trash$
BEGIN
    IF EXISTS (SELECT 1 FROM memory.schema_versions WHERE version = 24) AND to_regclass('memory.memory_items_trash') IS NOT NULL THEN
        RETURN;
    END IF;
    CREATE INDEX IF NOT EXISTS memory_items_trash ON memory.memory_items(project_id, occurred_at DESC, id DESC)
        WHERE deleted AND event_type = 'delete' AND superseded_by IS NULL AND version > 1 AND NOT payload ? 'erased';
    INSERT INTO memory.schema_versions(version) VALUES (24) ON CONFLICT (version) DO NOTHING;
END
$trash$;

-- The two corrections run in every migration, outside the guard: going back to 0.11.0 may leave such rows again. Repeated, they change nothing.
-- 1. Extracted memories that were extracted again after somebody withdrew them kept the type `delete`.
UPDATE memory.memory_items i SET event_type = v.body->>'event_type' FROM memory.item_versions v
    WHERE i.parent_item_id IS NOT NULL AND i.event_type = 'delete' AND v.project_id = i.project_id AND v.item_id = i.id AND v.version = i.version
      AND i.event_type <> v.body->>'event_type';
-- 2. Withdrawn memories whose text was erased by a previous release, which did not mark the withdrawal.
UPDATE memory.memory_items i SET payload = i.payload || '{"erased": true}' FROM memory.item_versions v
    WHERE i.deleted AND i.event_type = 'delete' AND i.superseded_by IS NULL AND i.version > 1 AND NOT i.payload ? 'erased'
      AND v.project_id = i.project_id AND v.item_id = i.id AND v.version = i.version - 1 AND v.body->'payload' ? 'erased';
"""


def migrate_trash(connection):
    """Version 24, after every other one. The caller owns the transaction and the advisory lock of the migration."""
    connection.execute(SCHEMA)
