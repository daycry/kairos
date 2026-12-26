"""Schema version 23 (T-11 of memory-learning): the queue of memories to review, the last maintenance of each project and the date a memory was archived. `review.py` is the only module that writes in them."""

SCHEMA = """
-- review-queue (schema version 23)
-- Additive: two empty tables that a previous release ignores, and a column of `memory_items` without a default, so no row is rewritten. No actor and no text: the audit says who decided.
-- ON DELETE CASCADE, as in version 22, because a previous release deletes rows of `memory_items` and `projects`.
-- The CHECKs give the form of `kind`, `status` and `error_code` and not their list, which an additive migration could not extend: the code has the list.
-- `review_queue_item` is partial so that a kind that comes in pairs (two memories that contradict each other) may use this table later.
-- Skipped once applied: a repeated `admin migrate` takes no lock.
SET LOCAL lock_timeout = '5s';
DO $reviewqueue$
BEGIN
    IF EXISTS (SELECT 1 FROM memory.schema_versions WHERE version = 23)
       AND EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'memory' AND table_name = 'memory_items' AND column_name = 'archived_at')
       AND to_regclass('memory.memory_items_archived') IS NOT NULL
       AND to_regclass('memory.review_queue') IS NOT NULL
       AND to_regclass('memory.review_queue_item') IS NOT NULL
       AND to_regclass('memory.review_queue_page') IS NOT NULL
       AND to_regclass('memory.review_runs') IS NOT NULL THEN
        RETURN;
    END IF;
    ALTER TABLE memory.memory_items ADD COLUMN IF NOT EXISTS archived_at timestamptz;
    CREATE INDEX IF NOT EXISTS memory_items_archived ON memory.memory_items(project_id, occurred_at DESC, id DESC) WHERE archived_at IS NOT NULL;
    CREATE TABLE IF NOT EXISTS memory.review_queue(
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id text NOT NULL, item_id text NOT NULL,
        kind text NOT NULL CHECK(kind ~ '^[a-z_]{1,40}$'),
        status text NOT NULL DEFAULT 'open' CHECK(status ~ '^[a-z_]{1,40}$'),
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(), decided_at timestamptz, quiet_until timestamptz,
        FOREIGN KEY(project_id, item_id) REFERENCES memory.memory_items(project_id, id) ON DELETE CASCADE);
    CREATE UNIQUE INDEX IF NOT EXISTS review_queue_item ON memory.review_queue(project_id, item_id) WHERE kind IN ('archive', 'review');
    CREATE INDEX IF NOT EXISTS review_queue_page ON memory.review_queue(project_id, status, created_at, id);
    CREATE TABLE IF NOT EXISTS memory.review_runs(
        project_id text PRIMARY KEY REFERENCES memory.projects(id) ON DELETE CASCADE,
        ran_at timestamptz NOT NULL, duration_ms integer, proposed integer,
        error_code text CHECK(error_code ~ '^[a-z_]{1,40}$'));
    INSERT INTO memory.schema_versions(version) VALUES (23) ON CONFLICT (version) DO NOTHING;
END
$reviewqueue$;
"""


def migrate_review(connection):
    """Version 23, after every other one. The caller owns the transaction and the advisory lock of the migration."""
    connection.execute(SCHEMA)
