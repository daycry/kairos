"""Schema version 22 (T-03 of memory-learning): the use of each memory per day and the receipts of the batches that bring it. `usage.py` is the only module that writes in them.
And the index of the validated memories that `context` reads with `max_tokens` (T-04, `context_budget.py`)."""

SCHEMA = """
-- item-usage (schema version 22)
-- Additive: an index of `memory_items` and two empty tables that a previous release ignores. No actor and no text: identifiers, days and counts.
-- ON DELETE CASCADE because release 0.10.0 deletes rows of `memory_items` and `projects` (its probe): without it, that would fail after going back.
-- The index goes first: its build is the only slow part, and the foreign keys of the tables block the writes to `projects` until the COMMIT.
-- Skipped once applied: a repeated `admin migrate` takes no lock.
SET LOCAL lock_timeout = '5s';
DO $itemusage$
BEGIN
    IF EXISTS (SELECT 1 FROM memory.schema_versions WHERE version = 22)
       AND to_regclass('memory.memory_items_validated') IS NOT NULL
       AND to_regclass('memory.item_usage') IS NOT NULL
       AND to_regclass('memory.item_usage_measured') IS NOT NULL
       AND to_regclass('memory.usage_batches') IS NOT NULL THEN
        RETURN;
    END IF;
    CREATE INDEX IF NOT EXISTS memory_items_validated ON memory.memory_items(project_id, occurred_at DESC, id DESC)
        WHERE NOT deleted AND superseded_by IS NULL AND payload->>'validation_status' = 'validated';
    CREATE TABLE IF NOT EXISTS memory.item_usage(
        project_id text NOT NULL, item_id text NOT NULL, day date NOT NULL,
        injected integer NOT NULL DEFAULT 0, cited integer NOT NULL DEFAULT 0, opened integer NOT NULL DEFAULT 0,
        PRIMARY KEY(project_id, item_id, day),
        FOREIGN KEY(project_id, item_id) REFERENCES memory.memory_items(project_id, id) ON DELETE CASCADE,
        CHECK(injected >= 0 AND cited >= 0 AND opened >= 0));
    CREATE INDEX IF NOT EXISTS item_usage_measured ON memory.item_usage(project_id, day) WHERE injected > 0 OR cited > 0;
    CREATE TABLE IF NOT EXISTS memory.usage_batches(
        project_id text NOT NULL REFERENCES memory.projects(id) ON DELETE CASCADE,
        event_id uuid NOT NULL, received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        PRIMARY KEY(project_id, event_id));
    INSERT INTO memory.schema_versions(version) VALUES (22) ON CONFLICT (version) DO NOTHING;
END
$itemusage$;
"""


def migrate_usage(connection):
    """Version 22, after every other one. The caller owns the transaction and the advisory lock of the migration."""
    connection.execute(SCHEMA)
