"""The database schema as past releases left it, frozen (I3 / CA-36).

The migration tests need "a database exactly as the previous release left it" and then run the current migration over it. They used to
cut the current `schema.sql` at a text marker, so adding a version (an index, a table) moved the cut and could break them. History does
not change: the first constants are the text of `schema.sql` up to each release, copied once, and the tests check with the catalog
(`information_schema`, `to_regclass`) that the database they build really is that version. Nothing here reads `schema.sql`.

* `SCHEMA_V5`: up to and including version 5, the last one before pgvector (the domain migrations register 6 and 7).
* `SCHEMA_V8`: up to version 8 (pgvector); the next release added the FTS block (version 9).
* `SCHEMA_V9`: up to version 9 (FTS); the next release added the fragment table (version 10).
* `SCHEMA_V12`: the whole `schema.sql` of release 0.4.1 (versions 1 to 12), as a raw string; the next release adds the access columns and indexes (version 13, T-06 of the access-control initiative), the next ones add versions 14 and 15 and the identity-oauth initiative adds version 16 (T-13, DC-05).
* `SCHEMA_V21`: the whole database of release 0.10.0 (versions 1 to 21). Those versions live in several modules, so this one is what `pg_dump --schema-only` writes of a database that
  release migrated, without its comments and settings; the next release adds the use of the memories (version 22, T-03 of the memory-learning initiative).
* `SCHEMA_V22`: release 0.11.0, which is the previous one and the statements of version 22; the next release adds the queue and the archived (version 23, T-11).
"""

SCHEMA_V5 = """\
CREATE SCHEMA IF NOT EXISTS memory;
CREATE TABLE IF NOT EXISTS memory.schema_versions(version integer PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE IF NOT EXISTS memory.actors(id text PRIMARY KEY, username text UNIQUE NOT NULL, password_hash text NOT NULL, is_admin boolean NOT NULL DEFAULT false, disabled boolean NOT NULL DEFAULT false);
CREATE TABLE IF NOT EXISTS memory.projects(id text PRIMARY KEY, title text NOT NULL, policy jsonb NOT NULL DEFAULT '{"capture_mode":"off","temporal_projection":false}', mapping jsonb NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS memory.project_grants(actor_id text NOT NULL REFERENCES memory.actors(id), project_id text NOT NULL REFERENCES memory.projects(id), permission text NOT NULL CHECK(permission IN ('read','write','publish','validate','admin')), PRIMARY KEY(actor_id,project_id,permission));
CREATE TABLE IF NOT EXISTS memory.api_keys(id text PRIMARY KEY, actor_id text NOT NULL REFERENCES memory.actors(id), name text NOT NULL, token_hash text UNIQUE NOT NULL, prefix text NOT NULL, project_ids jsonb NOT NULL, scopes jsonb NOT NULL, expires_at timestamptz, revoked_at timestamptz, created_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE IF NOT EXISTS memory.web_sessions(id text PRIMARY KEY, actor_id text NOT NULL REFERENCES memory.actors(id), token_hash text UNIQUE NOT NULL, csrf_hash text NOT NULL, expires_at timestamptz NOT NULL, revoked_at timestamptz);
CREATE TABLE IF NOT EXISTS memory.login_attempts(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, username text NOT NULL, client_ip text NOT NULL, happened_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE INDEX IF NOT EXISTS login_attempt_time ON memory.login_attempts(happened_at);
CREATE TABLE IF NOT EXISTS memory.audit_events(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, actor_id text, action text NOT NULL, project_id text, resource_id text, happened_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE IF NOT EXISTS memory.events(id text PRIMARY KEY, project_id text NOT NULL REFERENCES memory.projects(id), canonical_hash text NOT NULL, body jsonb NOT NULL, receipt jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE IF NOT EXISTS memory.sessions(project_id text NOT NULL REFERENCES memory.projects(id), id text NOT NULL, agent_id text NOT NULL, started_at timestamptz NOT NULL, ended_at timestamptz, PRIMARY KEY(project_id,id));
CREATE TABLE IF NOT EXISTS memory.memory_items(project_id text NOT NULL REFERENCES memory.projects(id), id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, event_type text NOT NULL, payload jsonb NOT NULL, session_id text NOT NULL, agent_id text NOT NULL, occurred_at timestamptz NOT NULL, deleted boolean NOT NULL DEFAULT false, superseded_by text, search_vector tsvector NOT NULL, PRIMARY KEY(project_id,id));
CREATE INDEX IF NOT EXISTS memory_item_search ON memory.memory_items USING gin(search_vector);
CREATE TABLE IF NOT EXISTS memory.item_versions(project_id text NOT NULL, item_id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, body jsonb NOT NULL, PRIMARY KEY(project_id,item_id,version));
CREATE TABLE IF NOT EXISTS memory.documents(project_id text NOT NULL REFERENCES memory.projects(id), id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, body jsonb NOT NULL, deleted boolean NOT NULL DEFAULT false, PRIMARY KEY(project_id,id));
CREATE TABLE IF NOT EXISTS memory.document_versions(project_id text NOT NULL, document_id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, body jsonb NOT NULL, PRIMARY KEY(project_id,document_id,version));
CREATE TABLE IF NOT EXISTS memory.jobs(id text PRIMARY KEY, project_id text NOT NULL REFERENCES memory.projects(id), item_id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, resource_type text NOT NULL, destination text NOT NULL, operation text NOT NULL, state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','running','succeeded','failed','unknown')), attempts integer NOT NULL DEFAULT 0, available_at timestamptz NOT NULL DEFAULT clock_timestamp(), lease_until timestamptz, worker_id text, fence bigint NOT NULL DEFAULT 0, error_code text, created_at timestamptz NOT NULL DEFAULT clock_timestamp(), UNIQUE(project_id,item_id,version,resource_type,destination,operation));
CREATE INDEX IF NOT EXISTS memory_job_queue ON memory.jobs(state,available_at);
CREATE TABLE IF NOT EXISTS memory.projection_receipts(job_id text PRIMARY KEY REFERENCES memory.jobs(id), project_id text NOT NULL, item_id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, destination text NOT NULL, receipt jsonb NOT NULL, recorded_at timestamptz NOT NULL DEFAULT clock_timestamp());
INSERT INTO memory.schema_versions(version) VALUES (1) ON CONFLICT DO NOTHING;
ALTER TABLE memory.memory_items ADD COLUMN IF NOT EXISTS parent_item_id text;
ALTER TABLE memory.memory_items ADD COLUMN IF NOT EXISTS parent_version integer;
ALTER TABLE memory.memory_items ADD COLUMN IF NOT EXISTS parent_hash text;
CREATE INDEX IF NOT EXISTS memory_item_parent ON memory.memory_items(project_id,parent_item_id);
INSERT INTO memory.schema_versions(version) VALUES (2) ON CONFLICT DO NOTHING;
ALTER TABLE memory.documents ADD COLUMN IF NOT EXISTS search_vector tsvector GENERATED ALWAYS AS (
    setweight(to_tsvector('simple'::regconfig,COALESCE(body->>'title','')),'A') ||
    setweight(to_tsvector('simple'::regconfig,COALESCE(body->>'tags','')),'B') ||
    setweight(to_tsvector('simple'::regconfig,COALESCE(body->>'content','')),'C')
) STORED;
CREATE INDEX IF NOT EXISTS memory_document_search ON memory.documents USING gin(search_vector) WHERE NOT deleted;
INSERT INTO memory.schema_versions(version) VALUES (3) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS memory.embeddings(
    project_id text NOT NULL REFERENCES memory.projects(id),
    item_id text NOT NULL,
    resource_type text NOT NULL CHECK(resource_type IN ('item','document')),
    version integer NOT NULL,
    canonical_hash text NOT NULL,
    model text NOT NULL,
    vector double precision[] NOT NULL CHECK(array_ndims(vector)=1 AND array_length(vector,1) BETWEEN 1 AND 4096),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(project_id,item_id,resource_type,version,model)
);
CREATE INDEX IF NOT EXISTS memory_embedding_scope ON memory.embeddings(project_id,model,resource_type,item_id,version);
INSERT INTO memory.schema_versions(version) VALUES (4) ON CONFLICT DO NOTHING;

-- Project-scoped cursor feeds and current projection lookup. Additive only.
SET LOCAL lock_timeout = '5s';
CREATE INDEX IF NOT EXISTS memory_events_activity ON memory.events(project_id,created_at,id);
CREATE INDEX IF NOT EXISTS memory_events_history ON memory.events(project_id,id);
CREATE INDEX IF NOT EXISTS memory_receipts_current ON memory.projection_receipts(project_id,item_id,version,canonical_hash,destination);
CREATE INDEX IF NOT EXISTS memory_items_recent ON memory.memory_items(project_id,
    (event_type='correction' AND payload->>'validation_status'='validated') DESC,occurred_at DESC,id)
    WHERE NOT deleted AND superseded_by IS NULL;
INSERT INTO memory.schema_versions(version) VALUES (5) ON CONFLICT DO NOTHING;
"""

SCHEMA_V8 = """\
CREATE SCHEMA IF NOT EXISTS memory;
CREATE TABLE IF NOT EXISTS memory.schema_versions(version integer PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE IF NOT EXISTS memory.actors(id text PRIMARY KEY, username text UNIQUE NOT NULL, password_hash text NOT NULL, is_admin boolean NOT NULL DEFAULT false, disabled boolean NOT NULL DEFAULT false);
CREATE TABLE IF NOT EXISTS memory.projects(id text PRIMARY KEY, title text NOT NULL, policy jsonb NOT NULL DEFAULT '{"capture_mode":"off","temporal_projection":false}', mapping jsonb NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS memory.project_grants(actor_id text NOT NULL REFERENCES memory.actors(id), project_id text NOT NULL REFERENCES memory.projects(id), permission text NOT NULL CHECK(permission IN ('read','write','publish','validate','admin')), PRIMARY KEY(actor_id,project_id,permission));
CREATE TABLE IF NOT EXISTS memory.api_keys(id text PRIMARY KEY, actor_id text NOT NULL REFERENCES memory.actors(id), name text NOT NULL, token_hash text UNIQUE NOT NULL, prefix text NOT NULL, project_ids jsonb NOT NULL, scopes jsonb NOT NULL, expires_at timestamptz, revoked_at timestamptz, created_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE IF NOT EXISTS memory.web_sessions(id text PRIMARY KEY, actor_id text NOT NULL REFERENCES memory.actors(id), token_hash text UNIQUE NOT NULL, csrf_hash text NOT NULL, expires_at timestamptz NOT NULL, revoked_at timestamptz);
CREATE TABLE IF NOT EXISTS memory.login_attempts(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, username text NOT NULL, client_ip text NOT NULL, happened_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE INDEX IF NOT EXISTS login_attempt_time ON memory.login_attempts(happened_at);
CREATE TABLE IF NOT EXISTS memory.audit_events(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, actor_id text, action text NOT NULL, project_id text, resource_id text, happened_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE IF NOT EXISTS memory.events(id text PRIMARY KEY, project_id text NOT NULL REFERENCES memory.projects(id), canonical_hash text NOT NULL, body jsonb NOT NULL, receipt jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE IF NOT EXISTS memory.sessions(project_id text NOT NULL REFERENCES memory.projects(id), id text NOT NULL, agent_id text NOT NULL, started_at timestamptz NOT NULL, ended_at timestamptz, PRIMARY KEY(project_id,id));
CREATE TABLE IF NOT EXISTS memory.memory_items(project_id text NOT NULL REFERENCES memory.projects(id), id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, event_type text NOT NULL, payload jsonb NOT NULL, session_id text NOT NULL, agent_id text NOT NULL, occurred_at timestamptz NOT NULL, deleted boolean NOT NULL DEFAULT false, superseded_by text, search_vector tsvector NOT NULL, PRIMARY KEY(project_id,id));
CREATE INDEX IF NOT EXISTS memory_item_search ON memory.memory_items USING gin(search_vector);
CREATE TABLE IF NOT EXISTS memory.item_versions(project_id text NOT NULL, item_id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, body jsonb NOT NULL, PRIMARY KEY(project_id,item_id,version));
CREATE TABLE IF NOT EXISTS memory.documents(project_id text NOT NULL REFERENCES memory.projects(id), id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, body jsonb NOT NULL, deleted boolean NOT NULL DEFAULT false, PRIMARY KEY(project_id,id));
CREATE TABLE IF NOT EXISTS memory.document_versions(project_id text NOT NULL, document_id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, body jsonb NOT NULL, PRIMARY KEY(project_id,document_id,version));
CREATE TABLE IF NOT EXISTS memory.jobs(id text PRIMARY KEY, project_id text NOT NULL REFERENCES memory.projects(id), item_id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, resource_type text NOT NULL, destination text NOT NULL, operation text NOT NULL, state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','running','succeeded','failed','unknown')), attempts integer NOT NULL DEFAULT 0, available_at timestamptz NOT NULL DEFAULT clock_timestamp(), lease_until timestamptz, worker_id text, fence bigint NOT NULL DEFAULT 0, error_code text, created_at timestamptz NOT NULL DEFAULT clock_timestamp(), UNIQUE(project_id,item_id,version,resource_type,destination,operation));
CREATE INDEX IF NOT EXISTS memory_job_queue ON memory.jobs(state,available_at);
CREATE TABLE IF NOT EXISTS memory.projection_receipts(job_id text PRIMARY KEY REFERENCES memory.jobs(id), project_id text NOT NULL, item_id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, destination text NOT NULL, receipt jsonb NOT NULL, recorded_at timestamptz NOT NULL DEFAULT clock_timestamp());
INSERT INTO memory.schema_versions(version) VALUES (1) ON CONFLICT DO NOTHING;
ALTER TABLE memory.memory_items ADD COLUMN IF NOT EXISTS parent_item_id text;
ALTER TABLE memory.memory_items ADD COLUMN IF NOT EXISTS parent_version integer;
ALTER TABLE memory.memory_items ADD COLUMN IF NOT EXISTS parent_hash text;
CREATE INDEX IF NOT EXISTS memory_item_parent ON memory.memory_items(project_id,parent_item_id);
INSERT INTO memory.schema_versions(version) VALUES (2) ON CONFLICT DO NOTHING;
ALTER TABLE memory.documents ADD COLUMN IF NOT EXISTS search_vector tsvector GENERATED ALWAYS AS (
    setweight(to_tsvector('simple'::regconfig,COALESCE(body->>'title','')),'A') ||
    setweight(to_tsvector('simple'::regconfig,COALESCE(body->>'tags','')),'B') ||
    setweight(to_tsvector('simple'::regconfig,COALESCE(body->>'content','')),'C')
) STORED;
CREATE INDEX IF NOT EXISTS memory_document_search ON memory.documents USING gin(search_vector) WHERE NOT deleted;
INSERT INTO memory.schema_versions(version) VALUES (3) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS memory.embeddings(
    project_id text NOT NULL REFERENCES memory.projects(id),
    item_id text NOT NULL,
    resource_type text NOT NULL CHECK(resource_type IN ('item','document')),
    version integer NOT NULL,
    canonical_hash text NOT NULL,
    model text NOT NULL,
    vector double precision[] NOT NULL CHECK(array_ndims(vector)=1 AND array_length(vector,1) BETWEEN 1 AND 4096),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(project_id,item_id,resource_type,version,model)
);
CREATE INDEX IF NOT EXISTS memory_embedding_scope ON memory.embeddings(project_id,model,resource_type,item_id,version);
INSERT INTO memory.schema_versions(version) VALUES (4) ON CONFLICT DO NOTHING;

-- Project-scoped cursor feeds and current projection lookup. Additive only.
SET LOCAL lock_timeout = '5s';
CREATE INDEX IF NOT EXISTS memory_events_activity ON memory.events(project_id,created_at,id);
CREATE INDEX IF NOT EXISTS memory_events_history ON memory.events(project_id,id);
CREATE INDEX IF NOT EXISTS memory_receipts_current ON memory.projection_receipts(project_id,item_id,version,canonical_hash,destination);
CREATE INDEX IF NOT EXISTS memory_items_recent ON memory.memory_items(project_id,
    (event_type='correction' AND payload->>'validation_status'='validated') DESC,occurred_at DESC,id)
    WHERE NOT deleted AND superseded_by IS NULL;
INSERT INTO memory.schema_versions(version) VALUES (5) ON CONFLICT DO NOTHING;

-- pgvector (schema version 8; 6 and 7 are taken by the extended and corpus-answer migrations). Additive: `vector double precision[]` stays authoritative so a previous release keeps working.
-- The extension lives in `public` on purpose: without WITH SCHEMA it would land in the first schema of the search path,
-- which for the role `memory` is the schema `memory` itself. Needs a role allowed to create the extension (the bootstrap superuser of the PostgreSQL image). The partial
-- HNSW indexes are created by Store.migrate() because the indexed model/dimensions come from MEMORY_VECTOR_INDEXES.
SET LOCAL lock_timeout = '5s';
-- The whole block is skipped once version 8 is registered and its columns exist: a repeated `admin migrate` takes
-- no ACCESS EXCLUSIVE lock and does not walk the table. The first run rewrites the table (generated `dims`),
-- backfills `embedding` and builds the HNSW indexes; see docs/operations.md for cost and lock window.
DO $pgvector$
BEGIN
    IF EXISTS (SELECT 1 FROM memory.schema_versions WHERE version = 8)
       AND (SELECT count(*) FROM information_schema.columns WHERE table_schema = 'memory' AND table_name = 'embeddings' AND column_name IN ('embedding', 'dims')) = 2 THEN
        RETURN;
    END IF;
    CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
    ALTER TABLE memory.embeddings ADD COLUMN IF NOT EXISTS embedding vector;
    ALTER TABLE memory.embeddings ADD COLUMN IF NOT EXISTS dims integer GENERATED ALWAYS AS (array_length(vector,1)) STORED;
    CREATE OR REPLACE FUNCTION memory.embedding_sync() RETURNS trigger LANGUAGE plpgsql AS $function$
    BEGIN
        -- Rows written by code that only knows `vector` (a previous release, direct SQL) get their `embedding`.
        IF NEW.embedding IS NULL OR (TG_OP = 'UPDATE' AND NEW.vector IS DISTINCT FROM OLD.vector AND NEW.embedding IS NOT DISTINCT FROM OLD.embedding) THEN
            NEW.embedding := NEW.vector::vector;
        END IF;
        RETURN NEW;
    END
    $function$;
    CREATE OR REPLACE TRIGGER embedding_sync BEFORE INSERT OR UPDATE ON memory.embeddings
        FOR EACH ROW EXECUTE FUNCTION memory.embedding_sync();
    UPDATE memory.embeddings SET embedding = vector::vector WHERE embedding IS NULL;
    INSERT INTO memory.schema_versions(version) VALUES (8) ON CONFLICT DO NOTHING;
END
$pgvector$;

"""

SCHEMA_V9 = """\
CREATE SCHEMA IF NOT EXISTS memory;
CREATE TABLE IF NOT EXISTS memory.schema_versions(version integer PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE IF NOT EXISTS memory.actors(id text PRIMARY KEY, username text UNIQUE NOT NULL, password_hash text NOT NULL, is_admin boolean NOT NULL DEFAULT false, disabled boolean NOT NULL DEFAULT false);
CREATE TABLE IF NOT EXISTS memory.projects(id text PRIMARY KEY, title text NOT NULL, policy jsonb NOT NULL DEFAULT '{"capture_mode":"off","temporal_projection":false}', mapping jsonb NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS memory.project_grants(actor_id text NOT NULL REFERENCES memory.actors(id), project_id text NOT NULL REFERENCES memory.projects(id), permission text NOT NULL CHECK(permission IN ('read','write','publish','validate','admin')), PRIMARY KEY(actor_id,project_id,permission));
CREATE TABLE IF NOT EXISTS memory.api_keys(id text PRIMARY KEY, actor_id text NOT NULL REFERENCES memory.actors(id), name text NOT NULL, token_hash text UNIQUE NOT NULL, prefix text NOT NULL, project_ids jsonb NOT NULL, scopes jsonb NOT NULL, expires_at timestamptz, revoked_at timestamptz, created_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE IF NOT EXISTS memory.web_sessions(id text PRIMARY KEY, actor_id text NOT NULL REFERENCES memory.actors(id), token_hash text UNIQUE NOT NULL, csrf_hash text NOT NULL, expires_at timestamptz NOT NULL, revoked_at timestamptz);
CREATE TABLE IF NOT EXISTS memory.login_attempts(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, username text NOT NULL, client_ip text NOT NULL, happened_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE INDEX IF NOT EXISTS login_attempt_time ON memory.login_attempts(happened_at);
CREATE TABLE IF NOT EXISTS memory.audit_events(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, actor_id text, action text NOT NULL, project_id text, resource_id text, happened_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE IF NOT EXISTS memory.events(id text PRIMARY KEY, project_id text NOT NULL REFERENCES memory.projects(id), canonical_hash text NOT NULL, body jsonb NOT NULL, receipt jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE IF NOT EXISTS memory.sessions(project_id text NOT NULL REFERENCES memory.projects(id), id text NOT NULL, agent_id text NOT NULL, started_at timestamptz NOT NULL, ended_at timestamptz, PRIMARY KEY(project_id,id));
CREATE TABLE IF NOT EXISTS memory.memory_items(project_id text NOT NULL REFERENCES memory.projects(id), id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, event_type text NOT NULL, payload jsonb NOT NULL, session_id text NOT NULL, agent_id text NOT NULL, occurred_at timestamptz NOT NULL, deleted boolean NOT NULL DEFAULT false, superseded_by text, search_vector tsvector NOT NULL, PRIMARY KEY(project_id,id));
CREATE INDEX IF NOT EXISTS memory_item_search ON memory.memory_items USING gin(search_vector);
CREATE TABLE IF NOT EXISTS memory.item_versions(project_id text NOT NULL, item_id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, body jsonb NOT NULL, PRIMARY KEY(project_id,item_id,version));
CREATE TABLE IF NOT EXISTS memory.documents(project_id text NOT NULL REFERENCES memory.projects(id), id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, body jsonb NOT NULL, deleted boolean NOT NULL DEFAULT false, PRIMARY KEY(project_id,id));
CREATE TABLE IF NOT EXISTS memory.document_versions(project_id text NOT NULL, document_id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, body jsonb NOT NULL, PRIMARY KEY(project_id,document_id,version));
CREATE TABLE IF NOT EXISTS memory.jobs(id text PRIMARY KEY, project_id text NOT NULL REFERENCES memory.projects(id), item_id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, resource_type text NOT NULL, destination text NOT NULL, operation text NOT NULL, state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','running','succeeded','failed','unknown')), attempts integer NOT NULL DEFAULT 0, available_at timestamptz NOT NULL DEFAULT clock_timestamp(), lease_until timestamptz, worker_id text, fence bigint NOT NULL DEFAULT 0, error_code text, created_at timestamptz NOT NULL DEFAULT clock_timestamp(), UNIQUE(project_id,item_id,version,resource_type,destination,operation));
CREATE INDEX IF NOT EXISTS memory_job_queue ON memory.jobs(state,available_at);
CREATE TABLE IF NOT EXISTS memory.projection_receipts(job_id text PRIMARY KEY REFERENCES memory.jobs(id), project_id text NOT NULL, item_id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, destination text NOT NULL, receipt jsonb NOT NULL, recorded_at timestamptz NOT NULL DEFAULT clock_timestamp());
INSERT INTO memory.schema_versions(version) VALUES (1) ON CONFLICT DO NOTHING;
ALTER TABLE memory.memory_items ADD COLUMN IF NOT EXISTS parent_item_id text;
ALTER TABLE memory.memory_items ADD COLUMN IF NOT EXISTS parent_version integer;
ALTER TABLE memory.memory_items ADD COLUMN IF NOT EXISTS parent_hash text;
CREATE INDEX IF NOT EXISTS memory_item_parent ON memory.memory_items(project_id,parent_item_id);
INSERT INTO memory.schema_versions(version) VALUES (2) ON CONFLICT DO NOTHING;
ALTER TABLE memory.documents ADD COLUMN IF NOT EXISTS search_vector tsvector GENERATED ALWAYS AS (
    setweight(to_tsvector('simple'::regconfig,COALESCE(body->>'title','')),'A') ||
    setweight(to_tsvector('simple'::regconfig,COALESCE(body->>'tags','')),'B') ||
    setweight(to_tsvector('simple'::regconfig,COALESCE(body->>'content','')),'C')
) STORED;
CREATE INDEX IF NOT EXISTS memory_document_search ON memory.documents USING gin(search_vector) WHERE NOT deleted;
INSERT INTO memory.schema_versions(version) VALUES (3) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS memory.embeddings(
    project_id text NOT NULL REFERENCES memory.projects(id),
    item_id text NOT NULL,
    resource_type text NOT NULL CHECK(resource_type IN ('item','document')),
    version integer NOT NULL,
    canonical_hash text NOT NULL,
    model text NOT NULL,
    vector double precision[] NOT NULL CHECK(array_ndims(vector)=1 AND array_length(vector,1) BETWEEN 1 AND 4096),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(project_id,item_id,resource_type,version,model)
);
CREATE INDEX IF NOT EXISTS memory_embedding_scope ON memory.embeddings(project_id,model,resource_type,item_id,version);
INSERT INTO memory.schema_versions(version) VALUES (4) ON CONFLICT DO NOTHING;

-- Project-scoped cursor feeds and current projection lookup. Additive only.
SET LOCAL lock_timeout = '5s';
CREATE INDEX IF NOT EXISTS memory_events_activity ON memory.events(project_id,created_at,id);
CREATE INDEX IF NOT EXISTS memory_events_history ON memory.events(project_id,id);
CREATE INDEX IF NOT EXISTS memory_receipts_current ON memory.projection_receipts(project_id,item_id,version,canonical_hash,destination);
CREATE INDEX IF NOT EXISTS memory_items_recent ON memory.memory_items(project_id,
    (event_type='correction' AND payload->>'validation_status'='validated') DESC,occurred_at DESC,id)
    WHERE NOT deleted AND superseded_by IS NULL;
INSERT INTO memory.schema_versions(version) VALUES (5) ON CONFLICT DO NOTHING;

-- pgvector (schema version 8; 6 and 7 are taken by the extended and corpus-answer migrations). Additive: `vector double precision[]` stays authoritative so a previous release keeps working.
-- The extension lives in `public` on purpose: without WITH SCHEMA it would land in the first schema of the search path,
-- which for the role `memory` is the schema `memory` itself. Needs a role allowed to create the extension (the bootstrap superuser of the PostgreSQL image). The partial
-- HNSW indexes are created by Store.migrate() because the indexed model/dimensions come from MEMORY_VECTOR_INDEXES.
SET LOCAL lock_timeout = '5s';
-- The whole block is skipped once version 8 is registered and its columns exist: a repeated `admin migrate` takes
-- no ACCESS EXCLUSIVE lock and does not walk the table. The first run rewrites the table (generated `dims`),
-- backfills `embedding` and builds the HNSW indexes; see docs/operations.md for cost and lock window.
DO $pgvector$
BEGIN
    IF EXISTS (SELECT 1 FROM memory.schema_versions WHERE version = 8)
       AND (SELECT count(*) FROM information_schema.columns WHERE table_schema = 'memory' AND table_name = 'embeddings' AND column_name IN ('embedding', 'dims')) = 2 THEN
        RETURN;
    END IF;
    CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
    ALTER TABLE memory.embeddings ADD COLUMN IF NOT EXISTS embedding vector;
    ALTER TABLE memory.embeddings ADD COLUMN IF NOT EXISTS dims integer GENERATED ALWAYS AS (array_length(vector,1)) STORED;
    CREATE OR REPLACE FUNCTION memory.embedding_sync() RETURNS trigger LANGUAGE plpgsql AS $function$
    BEGIN
        -- Rows written by code that only knows `vector` (a previous release, direct SQL) get their `embedding`.
        IF NEW.embedding IS NULL OR (TG_OP = 'UPDATE' AND NEW.vector IS DISTINCT FROM OLD.vector AND NEW.embedding IS NOT DISTINCT FROM OLD.embedding) THEN
            NEW.embedding := NEW.vector::vector;
        END IF;
        RETURN NEW;
    END
    $function$;
    CREATE OR REPLACE TRIGGER embedding_sync BEFORE INSERT OR UPDATE ON memory.embeddings
        FOR EACH ROW EXECUTE FUNCTION memory.embedding_sync();
    UPDATE memory.embeddings SET embedding = vector::vector WHERE embedding IS NULL;
    INSERT INTO memory.schema_versions(version) VALUES (8) ON CONFLICT DO NOTHING;
END
$pgvector$;

-- fts-language (schema version 9)
-- Spanish and English full-text vectors with `unaccent`, plus `pg_trgm` for typo/identifier fallback. Additive: the `simple`
-- `search_vector` columns and their indexes stay, and a previous release keeps working (documents: generated columns;
-- memory_items: a trigger completes rows written by code that only knows `search_vector`).
-- Extensions live in `public` (see the pgvector note above). `unaccent` and `pg_trgm` are trusted extensions.
-- The block is skipped once version 9 is registered and its columns exist, so a repeated `admin migrate` takes no
-- ACCESS EXCLUSIVE/SHARE lock and does not walk the tables. The first run rewrites `documents` (generated columns),
-- adds columns to `memory_items`, backfills it, creates a trigger and builds six indexes. Store.migrate() runs ALL of schema.sql in ONE
-- transaction, so the strongest lock taken on each table (ACCESS EXCLUSIVE from the ALTER TABLEs, on BOTH `documents` and
-- `memory_items`) is held until the COMMIT of the whole migration: reads and writes of those two tables by other sessions
-- wait for the entire run, not only for the statement that took the lock. Cost, window and mitigation: docs/operations.md.
-- The new indexes are not partial on purpose: they cover every row, so no predicate has to be kept in step with the queries.
SET LOCAL lock_timeout = '5s';
DO $fts$
BEGIN
    IF EXISTS (SELECT 1 FROM memory.schema_versions WHERE version = 9)
       AND (SELECT count(*) FROM information_schema.columns WHERE table_schema = 'memory'
            AND table_name IN ('documents', 'memory_items') AND column_name IN ('search_vector_es', 'search_vector_en')) = 4 THEN
        RETURN;
    END IF;
    CREATE EXTENSION IF NOT EXISTS unaccent WITH SCHEMA public;
    CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;
    -- `unaccent` is only STABLE; the wrapper pins the dictionary so generated columns and indexes may use it.
    CREATE OR REPLACE FUNCTION memory.kairos_unaccent(text) RETURNS text LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
        AS $f$ SELECT public.unaccent('public.unaccent'::regdictionary, $1) $f$;
    -- Heading text weighs A, body text B (same weights as the `simple` vectors of memory_items).
    CREATE OR REPLACE FUNCTION memory.item_fts(config regconfig, heading text, body text) RETURNS tsvector LANGUAGE sql IMMUTABLE PARALLEL SAFE
        AS $f$ SELECT setweight(to_tsvector(config, memory.kairos_unaccent(COALESCE(heading, ''))), 'A')
                   || setweight(to_tsvector(config, memory.kairos_unaccent(COALESCE(body, ''))), 'B') $f$;
    -- Trigram keys: words (lowercase, no accents) and the same string without separators for identifiers (ERR-4471 / err4471).
    CREATE OR REPLACE FUNCTION memory.trigram_words(text) RETURNS text LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
        AS $f$ SELECT lower(memory.kairos_unaccent($1)) $f$;
    CREATE OR REPLACE FUNCTION memory.trigram_compact(text) RETURNS text LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
        AS $f$ SELECT regexp_replace(lower(memory.kairos_unaccent($1)), '[^[:alnum:]]', '', 'g') $f$;
    CREATE OR REPLACE FUNCTION memory.trigram_key(text) RETURNS text LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
        AS $f$ SELECT memory.trigram_words($1) || ' ' || memory.trigram_compact($1) $f$;
    ALTER TABLE memory.documents
        ADD COLUMN IF NOT EXISTS search_vector_es tsvector GENERATED ALWAYS AS (
            setweight(to_tsvector('spanish'::regconfig, memory.kairos_unaccent(COALESCE(body->>'title', ''))), 'A') ||
            setweight(to_tsvector('spanish'::regconfig, memory.kairos_unaccent(COALESCE(body->>'tags', ''))), 'B') ||
            setweight(to_tsvector('spanish'::regconfig, memory.kairos_unaccent(COALESCE(body->>'content', ''))), 'C')) STORED,
        ADD COLUMN IF NOT EXISTS search_vector_en tsvector GENERATED ALWAYS AS (
            setweight(to_tsvector('english'::regconfig, memory.kairos_unaccent(COALESCE(body->>'title', ''))), 'A') ||
            setweight(to_tsvector('english'::regconfig, memory.kairos_unaccent(COALESCE(body->>'tags', ''))), 'B') ||
            setweight(to_tsvector('english'::regconfig, memory.kairos_unaccent(COALESCE(body->>'content', ''))), 'C')) STORED;
    ALTER TABLE memory.memory_items ADD COLUMN IF NOT EXISTS search_vector_es tsvector, ADD COLUMN IF NOT EXISTS search_vector_en tsvector;
    UPDATE memory.memory_items SET
        search_vector_es = memory.item_fts('spanish', concat_ws(' ', payload->>'title', payload->>'problem', payload->>'correction'), payload->>'content'),
        search_vector_en = memory.item_fts('english', concat_ws(' ', payload->>'title', payload->>'problem', payload->>'correction'), payload->>'content')
        WHERE search_vector_es IS NULL OR search_vector_en IS NULL;
    CREATE OR REPLACE FUNCTION memory.item_fts_sync() RETURNS trigger LANGUAGE plpgsql AS $function$
    BEGIN
        -- Rows written by code that only knows `search_vector` (a previous release, direct SQL) get the language vectors.
        IF NEW.search_vector_es IS NULL OR NEW.search_vector_en IS NULL
           OR (TG_OP = 'UPDATE' AND NEW.search_vector IS DISTINCT FROM OLD.search_vector
               AND NEW.search_vector_es IS NOT DISTINCT FROM OLD.search_vector_es AND NEW.search_vector_en IS NOT DISTINCT FROM OLD.search_vector_en) THEN
            NEW.search_vector_es := memory.item_fts('spanish', concat_ws(' ', NEW.payload->>'title', NEW.payload->>'problem', NEW.payload->>'correction'), NEW.payload->>'content');
            NEW.search_vector_en := memory.item_fts('english', concat_ws(' ', NEW.payload->>'title', NEW.payload->>'problem', NEW.payload->>'correction'), NEW.payload->>'content');
        END IF;
        RETURN NEW;
    END
    $function$;
    CREATE OR REPLACE TRIGGER item_fts_sync BEFORE INSERT OR UPDATE ON memory.memory_items
        FOR EACH ROW EXECUTE FUNCTION memory.item_fts_sync();
    CREATE INDEX IF NOT EXISTS memory_item_search_es ON memory.memory_items USING gin(search_vector_es);
    CREATE INDEX IF NOT EXISTS memory_item_search_en ON memory.memory_items USING gin(search_vector_en);
    CREATE INDEX IF NOT EXISTS memory_document_search_es ON memory.documents USING gin(search_vector_es);
    CREATE INDEX IF NOT EXISTS memory_document_search_en ON memory.documents USING gin(search_vector_en);
    CREATE INDEX IF NOT EXISTS memory_item_title_trgm ON memory.memory_items USING gin(memory.trigram_key(payload->>'title') public.gin_trgm_ops);
    CREATE INDEX IF NOT EXISTS memory_document_title_trgm ON memory.documents USING gin(memory.trigram_key(body->>'title') public.gin_trgm_ops);
    INSERT INTO memory.schema_versions(version) VALUES (9) ON CONFLICT DO NOTHING;
END
$fts$;

"""

SCHEMA_V12 = r"""CREATE SCHEMA IF NOT EXISTS memory;
CREATE TABLE IF NOT EXISTS memory.schema_versions(version integer PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE IF NOT EXISTS memory.actors(id text PRIMARY KEY, username text UNIQUE NOT NULL, password_hash text NOT NULL, is_admin boolean NOT NULL DEFAULT false, disabled boolean NOT NULL DEFAULT false);
CREATE TABLE IF NOT EXISTS memory.projects(id text PRIMARY KEY, title text NOT NULL, policy jsonb NOT NULL DEFAULT '{"capture_mode":"off","temporal_projection":false}', mapping jsonb NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS memory.project_grants(actor_id text NOT NULL REFERENCES memory.actors(id), project_id text NOT NULL REFERENCES memory.projects(id), permission text NOT NULL CHECK(permission IN ('read','write','publish','validate','admin')), PRIMARY KEY(actor_id,project_id,permission));
CREATE TABLE IF NOT EXISTS memory.api_keys(id text PRIMARY KEY, actor_id text NOT NULL REFERENCES memory.actors(id), name text NOT NULL, token_hash text UNIQUE NOT NULL, prefix text NOT NULL, project_ids jsonb NOT NULL, scopes jsonb NOT NULL, expires_at timestamptz, revoked_at timestamptz, created_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE IF NOT EXISTS memory.web_sessions(id text PRIMARY KEY, actor_id text NOT NULL REFERENCES memory.actors(id), token_hash text UNIQUE NOT NULL, csrf_hash text NOT NULL, expires_at timestamptz NOT NULL, revoked_at timestamptz);
CREATE TABLE IF NOT EXISTS memory.login_attempts(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, username text NOT NULL, client_ip text NOT NULL, happened_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE INDEX IF NOT EXISTS login_attempt_time ON memory.login_attempts(happened_at);
CREATE TABLE IF NOT EXISTS memory.audit_events(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, actor_id text, action text NOT NULL, project_id text, resource_id text, happened_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE IF NOT EXISTS memory.events(id text PRIMARY KEY, project_id text NOT NULL REFERENCES memory.projects(id), canonical_hash text NOT NULL, body jsonb NOT NULL, receipt jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE IF NOT EXISTS memory.sessions(project_id text NOT NULL REFERENCES memory.projects(id), id text NOT NULL, agent_id text NOT NULL, started_at timestamptz NOT NULL, ended_at timestamptz, PRIMARY KEY(project_id,id));
CREATE TABLE IF NOT EXISTS memory.memory_items(project_id text NOT NULL REFERENCES memory.projects(id), id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, event_type text NOT NULL, payload jsonb NOT NULL, session_id text NOT NULL, agent_id text NOT NULL, occurred_at timestamptz NOT NULL, deleted boolean NOT NULL DEFAULT false, superseded_by text, search_vector tsvector NOT NULL, PRIMARY KEY(project_id,id));
CREATE INDEX IF NOT EXISTS memory_item_search ON memory.memory_items USING gin(search_vector);
CREATE TABLE IF NOT EXISTS memory.item_versions(project_id text NOT NULL, item_id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, body jsonb NOT NULL, PRIMARY KEY(project_id,item_id,version));
CREATE TABLE IF NOT EXISTS memory.documents(project_id text NOT NULL REFERENCES memory.projects(id), id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, body jsonb NOT NULL, deleted boolean NOT NULL DEFAULT false, PRIMARY KEY(project_id,id));
CREATE TABLE IF NOT EXISTS memory.document_versions(project_id text NOT NULL, document_id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, body jsonb NOT NULL, PRIMARY KEY(project_id,document_id,version));
CREATE TABLE IF NOT EXISTS memory.jobs(id text PRIMARY KEY, project_id text NOT NULL REFERENCES memory.projects(id), item_id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, resource_type text NOT NULL, destination text NOT NULL, operation text NOT NULL, state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','running','succeeded','failed','unknown')), attempts integer NOT NULL DEFAULT 0, available_at timestamptz NOT NULL DEFAULT clock_timestamp(), lease_until timestamptz, worker_id text, fence bigint NOT NULL DEFAULT 0, error_code text, created_at timestamptz NOT NULL DEFAULT clock_timestamp(), UNIQUE(project_id,item_id,version,resource_type,destination,operation));
-- Guarded like every later section: `CREATE INDEX IF NOT EXISTS` takes SHARE on `memory.jobs` even when the index exists, so a repeated `admin migrate` would block the writers of jobs.
DO $jobqueue$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'memory' AND indexname = 'memory_job_queue') THEN
        RETURN;
    END IF;
    CREATE INDEX IF NOT EXISTS memory_job_queue ON memory.jobs(state,available_at);
END
$jobqueue$;
CREATE TABLE IF NOT EXISTS memory.projection_receipts(job_id text PRIMARY KEY REFERENCES memory.jobs(id), project_id text NOT NULL, item_id text NOT NULL, version integer NOT NULL, canonical_hash text NOT NULL, destination text NOT NULL, receipt jsonb NOT NULL, recorded_at timestamptz NOT NULL DEFAULT clock_timestamp());
INSERT INTO memory.schema_versions(version) VALUES (1) ON CONFLICT DO NOTHING;
ALTER TABLE memory.memory_items ADD COLUMN IF NOT EXISTS parent_item_id text;
ALTER TABLE memory.memory_items ADD COLUMN IF NOT EXISTS parent_version integer;
ALTER TABLE memory.memory_items ADD COLUMN IF NOT EXISTS parent_hash text;
CREATE INDEX IF NOT EXISTS memory_item_parent ON memory.memory_items(project_id,parent_item_id);
INSERT INTO memory.schema_versions(version) VALUES (2) ON CONFLICT DO NOTHING;
ALTER TABLE memory.documents ADD COLUMN IF NOT EXISTS search_vector tsvector GENERATED ALWAYS AS (
    setweight(to_tsvector('simple'::regconfig,COALESCE(body->>'title','')),'A') ||
    setweight(to_tsvector('simple'::regconfig,COALESCE(body->>'tags','')),'B') ||
    setweight(to_tsvector('simple'::regconfig,COALESCE(body->>'content','')),'C')
) STORED;
CREATE INDEX IF NOT EXISTS memory_document_search ON memory.documents USING gin(search_vector) WHERE NOT deleted;
INSERT INTO memory.schema_versions(version) VALUES (3) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS memory.embeddings(
    project_id text NOT NULL REFERENCES memory.projects(id),
    item_id text NOT NULL,
    resource_type text NOT NULL CHECK(resource_type IN ('item','document')),
    version integer NOT NULL,
    canonical_hash text NOT NULL,
    model text NOT NULL,
    vector double precision[] NOT NULL CHECK(array_ndims(vector)=1 AND array_length(vector,1) BETWEEN 1 AND 4096),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(project_id,item_id,resource_type,version,model)
);
CREATE INDEX IF NOT EXISTS memory_embedding_scope ON memory.embeddings(project_id,model,resource_type,item_id,version);
INSERT INTO memory.schema_versions(version) VALUES (4) ON CONFLICT DO NOTHING;

-- Project-scoped cursor feeds and current projection lookup. Additive only.
SET LOCAL lock_timeout = '5s';
CREATE INDEX IF NOT EXISTS memory_events_activity ON memory.events(project_id,created_at,id);
CREATE INDEX IF NOT EXISTS memory_events_history ON memory.events(project_id,id);
CREATE INDEX IF NOT EXISTS memory_receipts_current ON memory.projection_receipts(project_id,item_id,version,canonical_hash,destination);
CREATE INDEX IF NOT EXISTS memory_items_recent ON memory.memory_items(project_id,
    (event_type='correction' AND payload->>'validation_status'='validated') DESC,occurred_at DESC,id)
    WHERE NOT deleted AND superseded_by IS NULL;
INSERT INTO memory.schema_versions(version) VALUES (5) ON CONFLICT DO NOTHING;

-- pgvector (schema version 8; 6 and 7 are taken by the extended and corpus-answer migrations). Additive: `vector double precision[]` stays authoritative so a previous release keeps working.
-- The extension lives in `public` on purpose: without WITH SCHEMA it would land in the first schema of the search path,
-- which for the role `memory` is the schema `memory` itself. Needs a role allowed to create the extension (the bootstrap superuser of the PostgreSQL image). The partial
-- HNSW indexes are created by Store.migrate() because the indexed model/dimensions come from MEMORY_VECTOR_INDEXES.
SET LOCAL lock_timeout = '5s';
-- The whole block is skipped once version 8 is registered and its columns exist: a repeated `admin migrate` takes
-- no ACCESS EXCLUSIVE lock and does not walk the table. The first run rewrites the table (generated `dims`),
-- backfills `embedding` and builds the HNSW indexes; see docs/operations.md for cost and lock window.
DO $pgvector$
BEGIN
    IF EXISTS (SELECT 1 FROM memory.schema_versions WHERE version = 8)
       AND (SELECT count(*) FROM information_schema.columns WHERE table_schema = 'memory' AND table_name = 'embeddings' AND column_name IN ('embedding', 'dims')) = 2 THEN
        RETURN;
    END IF;
    CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
    ALTER TABLE memory.embeddings ADD COLUMN IF NOT EXISTS embedding vector;
    ALTER TABLE memory.embeddings ADD COLUMN IF NOT EXISTS dims integer GENERATED ALWAYS AS (array_length(vector,1)) STORED;
    CREATE OR REPLACE FUNCTION memory.embedding_sync() RETURNS trigger LANGUAGE plpgsql AS $function$
    BEGIN
        -- Rows written by code that only knows `vector` (a previous release, direct SQL) get their `embedding`.
        IF NEW.embedding IS NULL OR (TG_OP = 'UPDATE' AND NEW.vector IS DISTINCT FROM OLD.vector AND NEW.embedding IS NOT DISTINCT FROM OLD.embedding) THEN
            NEW.embedding := NEW.vector::vector;
        END IF;
        RETURN NEW;
    END
    $function$;
    CREATE OR REPLACE TRIGGER embedding_sync BEFORE INSERT OR UPDATE ON memory.embeddings
        FOR EACH ROW EXECUTE FUNCTION memory.embedding_sync();
    UPDATE memory.embeddings SET embedding = vector::vector WHERE embedding IS NULL;
    INSERT INTO memory.schema_versions(version) VALUES (8) ON CONFLICT DO NOTHING;
END
$pgvector$;

-- fts-language (schema version 9)
-- Spanish and English full-text vectors with `unaccent`, plus `pg_trgm` for typo/identifier fallback. Additive: the `simple`
-- `search_vector` columns and their indexes stay, and a previous release keeps working (documents: generated columns;
-- memory_items: a trigger completes rows written by code that only knows `search_vector`).
-- Extensions live in `public` (see the pgvector note above). `unaccent` and `pg_trgm` are trusted extensions.
-- The block is skipped once version 9 is registered and its columns exist, so a repeated `admin migrate` takes no
-- ACCESS EXCLUSIVE/SHARE lock and does not walk the tables. The first run rewrites `documents` (generated columns),
-- adds columns to `memory_items`, backfills it, creates a trigger and builds six indexes. Store.migrate() runs ALL of schema.sql in ONE
-- transaction, so the strongest lock taken on each table (ACCESS EXCLUSIVE from the ALTER TABLEs, on BOTH `documents` and
-- `memory_items`) is held until the COMMIT of the whole migration: reads and writes of those two tables by other sessions
-- wait for the entire run, not only for the statement that took the lock. Cost, window and mitigation: docs/operations.md.
-- The new indexes are not partial on purpose: they cover every row, so no predicate has to be kept in step with the queries.
SET LOCAL lock_timeout = '5s';
DO $fts$
BEGIN
    IF EXISTS (SELECT 1 FROM memory.schema_versions WHERE version = 9)
       AND (SELECT count(*) FROM information_schema.columns WHERE table_schema = 'memory'
            AND table_name IN ('documents', 'memory_items') AND column_name IN ('search_vector_es', 'search_vector_en')) = 4 THEN
        RETURN;
    END IF;
    CREATE EXTENSION IF NOT EXISTS unaccent WITH SCHEMA public;
    CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;
    -- `unaccent` is only STABLE; the wrapper pins the dictionary so generated columns and indexes may use it.
    CREATE OR REPLACE FUNCTION memory.kairos_unaccent(text) RETURNS text LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
        AS $f$ SELECT public.unaccent('public.unaccent'::regdictionary, $1) $f$;
    -- Heading text weighs A, body text B (same weights as the `simple` vectors of memory_items).
    CREATE OR REPLACE FUNCTION memory.item_fts(config regconfig, heading text, body text) RETURNS tsvector LANGUAGE sql IMMUTABLE PARALLEL SAFE
        AS $f$ SELECT setweight(to_tsvector(config, memory.kairos_unaccent(COALESCE(heading, ''))), 'A')
                   || setweight(to_tsvector(config, memory.kairos_unaccent(COALESCE(body, ''))), 'B') $f$;
    -- Trigram keys: words (lowercase, no accents) and the same string without separators for identifiers (ERR-4471 / err4471).
    CREATE OR REPLACE FUNCTION memory.trigram_words(text) RETURNS text LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
        AS $f$ SELECT lower(memory.kairos_unaccent($1)) $f$;
    CREATE OR REPLACE FUNCTION memory.trigram_compact(text) RETURNS text LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
        AS $f$ SELECT regexp_replace(lower(memory.kairos_unaccent($1)), '[^[:alnum:]]', '', 'g') $f$;
    CREATE OR REPLACE FUNCTION memory.trigram_key(text) RETURNS text LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
        AS $f$ SELECT memory.trigram_words($1) || ' ' || memory.trigram_compact($1) $f$;
    ALTER TABLE memory.documents
        ADD COLUMN IF NOT EXISTS search_vector_es tsvector GENERATED ALWAYS AS (
            setweight(to_tsvector('spanish'::regconfig, memory.kairos_unaccent(COALESCE(body->>'title', ''))), 'A') ||
            setweight(to_tsvector('spanish'::regconfig, memory.kairos_unaccent(COALESCE(body->>'tags', ''))), 'B') ||
            setweight(to_tsvector('spanish'::regconfig, memory.kairos_unaccent(COALESCE(body->>'content', ''))), 'C')) STORED,
        ADD COLUMN IF NOT EXISTS search_vector_en tsvector GENERATED ALWAYS AS (
            setweight(to_tsvector('english'::regconfig, memory.kairos_unaccent(COALESCE(body->>'title', ''))), 'A') ||
            setweight(to_tsvector('english'::regconfig, memory.kairos_unaccent(COALESCE(body->>'tags', ''))), 'B') ||
            setweight(to_tsvector('english'::regconfig, memory.kairos_unaccent(COALESCE(body->>'content', ''))), 'C')) STORED;
    ALTER TABLE memory.memory_items ADD COLUMN IF NOT EXISTS search_vector_es tsvector, ADD COLUMN IF NOT EXISTS search_vector_en tsvector;
    UPDATE memory.memory_items SET
        search_vector_es = memory.item_fts('spanish', concat_ws(' ', payload->>'title', payload->>'problem', payload->>'correction'), payload->>'content'),
        search_vector_en = memory.item_fts('english', concat_ws(' ', payload->>'title', payload->>'problem', payload->>'correction'), payload->>'content')
        WHERE search_vector_es IS NULL OR search_vector_en IS NULL;
    CREATE OR REPLACE FUNCTION memory.item_fts_sync() RETURNS trigger LANGUAGE plpgsql AS $function$
    BEGIN
        -- Rows written by code that only knows `search_vector` (a previous release, direct SQL) get the language vectors.
        IF NEW.search_vector_es IS NULL OR NEW.search_vector_en IS NULL
           OR (TG_OP = 'UPDATE' AND NEW.search_vector IS DISTINCT FROM OLD.search_vector
               AND NEW.search_vector_es IS NOT DISTINCT FROM OLD.search_vector_es AND NEW.search_vector_en IS NOT DISTINCT FROM OLD.search_vector_en) THEN
            NEW.search_vector_es := memory.item_fts('spanish', concat_ws(' ', NEW.payload->>'title', NEW.payload->>'problem', NEW.payload->>'correction'), NEW.payload->>'content');
            NEW.search_vector_en := memory.item_fts('english', concat_ws(' ', NEW.payload->>'title', NEW.payload->>'problem', NEW.payload->>'correction'), NEW.payload->>'content');
        END IF;
        RETURN NEW;
    END
    $function$;
    CREATE OR REPLACE TRIGGER item_fts_sync BEFORE INSERT OR UPDATE ON memory.memory_items
        FOR EACH ROW EXECUTE FUNCTION memory.item_fts_sync();
    CREATE INDEX IF NOT EXISTS memory_item_search_es ON memory.memory_items USING gin(search_vector_es);
    CREATE INDEX IF NOT EXISTS memory_item_search_en ON memory.memory_items USING gin(search_vector_en);
    CREATE INDEX IF NOT EXISTS memory_document_search_es ON memory.documents USING gin(search_vector_es);
    CREATE INDEX IF NOT EXISTS memory_document_search_en ON memory.documents USING gin(search_vector_en);
    CREATE INDEX IF NOT EXISTS memory_item_title_trgm ON memory.memory_items USING gin(memory.trigram_key(payload->>'title') public.gin_trgm_ops);
    CREATE INDEX IF NOT EXISTS memory_document_title_trgm ON memory.documents USING gin(memory.trigram_key(body->>'title') public.gin_trgm_ops);
    INSERT INTO memory.schema_versions(version) VALUES (9) ON CONFLICT DO NOTHING;
END
$fts$;

-- embedding-chunks (schema version 10)
-- Fragments of long documents and notes for semantic search (decision P-07: 1,500 characters, 200 of overlap). Additive: one new
-- table plus two columns with constant defaults (no table rewrite): `memory.embeddings.chunked` (true when the row was written
-- together with its fragments; a previous release writes false, which is how search finds what still needs the item vector) and
-- `memory.jobs.priority` (0 for live writes, 1 for the `admin backfill-chunks` jobs, which must not delay them). `memory.embeddings`
-- (one row per resource version, the vector of the item) keeps its primary key and its meaning, so a previous release keeps working
-- and ignores the table and both columns. A fragment is the interval
-- [char_start, char_end) of `title || E'\n' || content` of its resource version; the text itself is not stored (it is
-- recomputed from the current resource). `embedding` is `vector` (pgvector, created by version 8); `dims` is generated like in
-- `memory.embeddings`. The partial HNSW indexes per (model, dimensions) are created by Store.migrate() from MEMORY_VECTOR_INDEXES.
-- The block is skipped once version 10 is registered and the table exists: a repeated `admin migrate` creates and locks nothing.
-- The first run only creates an empty table; the foreign key to `memory.projects` takes SHARE ROW EXCLUSIVE on that tiny table until
-- the COMMIT of the whole migration (writes to projects wait, reads do not). Rows arrive through the worker or `admin backfill-chunks`.
SET LOCAL lock_timeout = '5s';
DO $chunks$
BEGIN
    IF EXISTS (SELECT 1 FROM memory.schema_versions WHERE version = 10)
       AND to_regclass('memory.embedding_chunks') IS NOT NULL
       AND EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'memory' AND table_name = 'jobs' AND column_name = 'priority') THEN
        RETURN;
    END IF;
    CREATE TABLE IF NOT EXISTS memory.embedding_chunks(
        project_id text NOT NULL REFERENCES memory.projects(id),
        item_id text NOT NULL,
        resource_type text NOT NULL CHECK(resource_type IN ('item','document')),
        version integer NOT NULL,
        canonical_hash text NOT NULL,
        model text NOT NULL,
        ordinal integer NOT NULL CHECK(ordinal >= 0),
        char_start integer NOT NULL CHECK(char_start >= 0),
        char_end integer NOT NULL,
        embedding vector NOT NULL CHECK(vector_dims(embedding) BETWEEN 1 AND 4096),
        dims integer GENERATED ALWAYS AS (vector_dims(embedding)) STORED,
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        CHECK(char_end > char_start),
        PRIMARY KEY(project_id, item_id, resource_type, version, model, ordinal)
    );
    ALTER TABLE memory.jobs ADD COLUMN IF NOT EXISTS priority smallint NOT NULL DEFAULT 0;
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'memory' AND table_name = 'embeddings' AND column_name = 'chunked') THEN
        ALTER TABLE memory.embeddings ADD COLUMN chunked boolean NOT NULL DEFAULT false;
        UPDATE memory.embeddings e SET chunked = true WHERE EXISTS (SELECT 1 FROM memory.embedding_chunks k
            WHERE k.project_id = e.project_id AND k.item_id = e.item_id AND k.resource_type = e.resource_type AND k.version = e.version AND k.model = e.model);
    END IF;
    -- Empty once every row is chunked: the probe "is any embedding still unchunked in scope" is then an index lookup, not a scan.
    CREATE INDEX IF NOT EXISTS memory_embeddings_unchunked ON memory.embeddings(project_id, model, dims) WHERE NOT chunked;
    INSERT INTO memory.schema_versions(version) VALUES (10) ON CONFLICT DO NOTHING;
END
$chunks$;

-- jobs-failed-index (schema version 11)
-- Partial index for the `failed` jobs by destination and error code that GET /metrics counts at every scrape (kairos_jobs_failed): without
-- it that count reads every historical `failed` row. Additive and tiny (only the failed jobs); nothing existing is touched and a previous
-- release ignores it. The block is skipped once version 11 is registered and the index exists, so a repeated `admin migrate` takes no
-- lock on `memory.jobs`; the first run takes SHARE on it (writes to jobs wait) only while the index is built, until the COMMIT of the whole migration.
SET LOCAL lock_timeout = '5s';
DO $failedjobs$
BEGIN
    IF EXISTS (SELECT 1 FROM memory.schema_versions WHERE version = 11) AND to_regclass('memory.memory_jobs_failed_code') IS NOT NULL THEN
        RETURN;
    END IF;
    CREATE INDEX IF NOT EXISTS memory_jobs_failed_code ON memory.jobs(destination, error_code) WHERE state = 'failed';
    INSERT INTO memory.schema_versions(version) VALUES (11) ON CONFLICT DO NOTHING;
END
$failedjobs$;

-- queue-indexes (schema version 12)
-- Two partial indexes so that `claim_job` reads the live part of the queue, not the table: `memory_jobs_claim` holds the jobs that wait
-- (`pending`, `unknown`) in the exact order of the claim (priority, available_at, created_at, id) and `memory_jobs_running_lease` holds the `running`
-- ones by `lease_until`, for the expired leases. The terminal rows (`succeeded`, `failed`), the great majority of a long-lived queue, are in neither.
-- Additive: no row, column or existing index is touched (`memory_job_queue` stays) and a previous release ignores them. They are not built with
-- CONCURRENTLY on purpose: `Store.migrate()` runs ALL of schema.sql in ONE transaction, where it is not allowed (as for version 11). The first run therefore takes
-- SHARE on `memory.jobs` (writes to jobs wait, reads do not) while the two partial indexes are built, until the COMMIT of the whole migration; `lock_timeout` makes
-- it fail whole, and repeatable, instead of waiting for ever. The block is skipped once version 12 is registered and both indexes exist, so a repeated
-- `admin migrate` takes no lock on `memory.jobs`. Window measured and mitigation: docs/operations.md.
SET LOCAL lock_timeout = '5s';
DO $queueindexes$
BEGIN
    IF EXISTS (SELECT 1 FROM memory.schema_versions WHERE version = 12)
       AND to_regclass('memory.memory_jobs_claim') IS NOT NULL
       AND to_regclass('memory.memory_jobs_running_lease') IS NOT NULL THEN
        RETURN;
    END IF;
    CREATE INDEX IF NOT EXISTS memory_jobs_claim ON memory.jobs(priority, available_at, created_at, id) WHERE state IN ('pending','unknown');
    CREATE INDEX IF NOT EXISTS memory_jobs_running_lease ON memory.jobs(lease_until) WHERE state = 'running';
    INSERT INTO memory.schema_versions(version) VALUES (12) ON CONFLICT (version) DO NOTHING;
END
$queueindexes$;
"""

SCHEMA_V21 = r"""SET LOCAL check_function_bodies = false;
CREATE SCHEMA memory;
CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;
CREATE EXTENSION IF NOT EXISTS unaccent WITH SCHEMA public;
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
CREATE FUNCTION memory.embedding_sync() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
    BEGIN
        -- Rows written by code that only knows `vector` (a previous release, direct SQL) get their `embedding`.
        IF NEW.embedding IS NULL OR (TG_OP = 'UPDATE' AND NEW.vector IS DISTINCT FROM OLD.vector AND NEW.embedding IS NOT DISTINCT FROM OLD.embedding) THEN
            NEW.embedding := NEW.vector::vector;
        END IF;
        RETURN NEW;
    END
    $$;
CREATE FUNCTION memory.item_fts(config regconfig, heading text, body text) RETURNS tsvector
    LANGUAGE sql IMMUTABLE PARALLEL SAFE
    AS $$ SELECT setweight(to_tsvector(config, memory.kairos_unaccent(COALESCE(heading, ''))), 'A')
                   || setweight(to_tsvector(config, memory.kairos_unaccent(COALESCE(body, ''))), 'B') $$;
CREATE FUNCTION memory.item_fts_sync() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
    BEGIN
        -- Rows written by code that only knows `search_vector` (a previous release, direct SQL) get the language vectors.
        IF NEW.search_vector_es IS NULL OR NEW.search_vector_en IS NULL
           OR (TG_OP = 'UPDATE' AND NEW.search_vector IS DISTINCT FROM OLD.search_vector
               AND NEW.search_vector_es IS NOT DISTINCT FROM OLD.search_vector_es AND NEW.search_vector_en IS NOT DISTINCT FROM OLD.search_vector_en) THEN
            NEW.search_vector_es := memory.item_fts('spanish', concat_ws(' ', NEW.payload->>'title', NEW.payload->>'problem', NEW.payload->>'correction'), NEW.payload->>'content');
            NEW.search_vector_en := memory.item_fts('english', concat_ws(' ', NEW.payload->>'title', NEW.payload->>'problem', NEW.payload->>'correction'), NEW.payload->>'content');
        END IF;
        RETURN NEW;
    END
    $$;
CREATE FUNCTION memory.kairos_unaccent(text) RETURNS text
    LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
    AS $_$ SELECT public.unaccent('public.unaccent'::regdictionary, $1) $_$;
CREATE FUNCTION memory.trigram_compact(text) RETURNS text
    LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
    AS $_$ SELECT regexp_replace(lower(memory.kairos_unaccent($1)), '[^[:alnum:]]', '', 'g') $_$;
CREATE FUNCTION memory.trigram_key(text) RETURNS text
    LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
    AS $_$ SELECT memory.trigram_words($1) || ' ' || memory.trigram_compact($1) $_$;
CREATE FUNCTION memory.trigram_words(text) RETURNS text
    LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
    AS $_$ SELECT lower(memory.kairos_unaccent($1)) $_$;
CREATE TABLE memory.actor_identities (
    issuer text NOT NULL,
    subject text NOT NULL,
    actor_id text NOT NULL,
    email text,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    last_login_at timestamp with time zone
);
CREATE TABLE memory.actors (
    id text NOT NULL,
    username text NOT NULL,
    password_hash text NOT NULL,
    is_admin boolean DEFAULT false NOT NULL,
    disabled boolean DEFAULT false NOT NULL
);
CREATE TABLE memory.agent_corpora (
    id text NOT NULL,
    project_id text NOT NULL,
    actor_id text NOT NULL,
    name text NOT NULL,
    description text NOT NULL,
    filters jsonb NOT NULL,
    version integer NOT NULL,
    canonical_hash text NOT NULL,
    primed_version integer,
    primed_hash text,
    session_id text,
    updated_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL
);
CREATE TABLE memory.agent_corpus_entries (
    corpus_id text NOT NULL,
    item_id text NOT NULL,
    version integer NOT NULL,
    canonical_hash text NOT NULL
);
CREATE TABLE memory.agent_corpus_queries (
    corpus_id text NOT NULL,
    session_id text NOT NULL,
    question_hash text NOT NULL,
    result jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL
);
CREATE TABLE memory.agent_work_entries (
    project_id text NOT NULL,
    actor_id text NOT NULL,
    list_name text NOT NULL,
    request_id text NOT NULL,
    request_hash text NOT NULL,
    fields jsonb NOT NULL,
    receipt jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL
);
CREATE TABLE memory.agent_work_lists (
    project_id text NOT NULL,
    actor_id text NOT NULL,
    name text NOT NULL,
    version integer NOT NULL,
    canonical_hash text NOT NULL,
    state jsonb NOT NULL,
    updated_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    archived_at timestamp with time zone
);
CREATE TABLE memory.api_keys (
    id text NOT NULL,
    actor_id text NOT NULL,
    name text NOT NULL,
    token_hash text NOT NULL,
    prefix text NOT NULL,
    project_ids jsonb NOT NULL,
    scopes jsonb NOT NULL,
    expires_at timestamp with time zone,
    revoked_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    last_used_at timestamp with time zone,
    replaced_by text,
    limits jsonb,
    write_quota_day date,
    write_quota_used integer DEFAULT 0 NOT NULL,
    quota_root_id text,
    kind text DEFAULT 'legacy'::text NOT NULL,
    client_id text,
    client_name text,
    resource text,
    grant_id text,
    CONSTRAINT api_keys_kind_check CHECK ((kind = ANY (ARRAY['legacy'::text, 'oauth'::text, 'ci'::text, 'service'::text])))
);
CREATE TABLE memory.audit_events (
    id bigint NOT NULL,
    actor_id text,
    action text NOT NULL,
    project_id text,
    resource_id text,
    happened_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL
);
ALTER TABLE memory.audit_events ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME memory.audit_events_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE memory.corpus_answers (
    corpus_id text NOT NULL,
    project_id text NOT NULL,
    actor_id text NOT NULL,
    request_id text NOT NULL,
    request_hash text NOT NULL,
    session_id text NOT NULL,
    generation integer NOT NULL,
    generation_hash text NOT NULL,
    state text NOT NULL,
    question text NOT NULL,
    model text NOT NULL,
    reservation integer NOT NULL,
    input_tokens integer,
    output_tokens integer,
    result jsonb,
    error_code text,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    finished_at timestamp with time zone,
    CONSTRAINT corpus_answers_state_check CHECK ((state = ANY (ARRAY['pending'::text, 'completed'::text, 'unknown'::text, 'failed'::text, 'invalidated'::text, 'no_evidence'::text])))
);
CREATE TABLE memory.document_versions (
    project_id text NOT NULL,
    document_id text NOT NULL,
    version integer NOT NULL,
    canonical_hash text NOT NULL,
    body jsonb NOT NULL
);
CREATE TABLE memory.documents (
    project_id text NOT NULL,
    id text NOT NULL,
    version integer NOT NULL,
    canonical_hash text NOT NULL,
    body jsonb NOT NULL,
    deleted boolean DEFAULT false NOT NULL,
    search_vector tsvector GENERATED ALWAYS AS (((setweight(to_tsvector('simple'::regconfig, COALESCE((body ->> 'title'::text), ''::text)), 'A'::"char") || setweight(to_tsvector('simple'::regconfig, COALESCE((body ->> 'tags'::text), ''::text)), 'B'::"char")) || setweight(to_tsvector('simple'::regconfig, COALESCE((body ->> 'content'::text), ''::text)), 'C'::"char"))) STORED,
    search_vector_es tsvector GENERATED ALWAYS AS (((setweight(to_tsvector('spanish'::regconfig, memory.kairos_unaccent(COALESCE((body ->> 'title'::text), ''::text))), 'A'::"char") || setweight(to_tsvector('spanish'::regconfig, memory.kairos_unaccent(COALESCE((body ->> 'tags'::text), ''::text))), 'B'::"char")) || setweight(to_tsvector('spanish'::regconfig, memory.kairos_unaccent(COALESCE((body ->> 'content'::text), ''::text))), 'C'::"char"))) STORED,
    search_vector_en tsvector GENERATED ALWAYS AS (((setweight(to_tsvector('english'::regconfig, memory.kairos_unaccent(COALESCE((body ->> 'title'::text), ''::text))), 'A'::"char") || setweight(to_tsvector('english'::regconfig, memory.kairos_unaccent(COALESCE((body ->> 'tags'::text), ''::text))), 'B'::"char")) || setweight(to_tsvector('english'::regconfig, memory.kairos_unaccent(COALESCE((body ->> 'content'::text), ''::text))), 'C'::"char"))) STORED,
    erased_at timestamp with time zone
);
CREATE TABLE memory.embedding_chunks (
    project_id text NOT NULL,
    item_id text NOT NULL,
    resource_type text NOT NULL,
    version integer NOT NULL,
    canonical_hash text NOT NULL,
    model text NOT NULL,
    ordinal integer NOT NULL,
    char_start integer NOT NULL,
    char_end integer NOT NULL,
    embedding public.vector NOT NULL,
    dims integer GENERATED ALWAYS AS (public.vector_dims(embedding)) STORED,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    CONSTRAINT embedding_chunks_char_start_check CHECK ((char_start >= 0)),
    CONSTRAINT embedding_chunks_check CHECK ((char_end > char_start)),
    CONSTRAINT embedding_chunks_embedding_check CHECK (((public.vector_dims(embedding) >= 1) AND (public.vector_dims(embedding) <= 4096))),
    CONSTRAINT embedding_chunks_ordinal_check CHECK ((ordinal >= 0)),
    CONSTRAINT embedding_chunks_resource_type_check CHECK ((resource_type = ANY (ARRAY['item'::text, 'document'::text])))
);
CREATE TABLE memory.embeddings (
    project_id text NOT NULL,
    item_id text NOT NULL,
    resource_type text NOT NULL,
    version integer NOT NULL,
    canonical_hash text NOT NULL,
    model text NOT NULL,
    vector double precision[] NOT NULL,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    embedding public.vector,
    dims integer GENERATED ALWAYS AS (array_length(vector, 1)) STORED,
    chunked boolean DEFAULT false NOT NULL,
    CONSTRAINT embeddings_resource_type_check CHECK ((resource_type = ANY (ARRAY['item'::text, 'document'::text]))),
    CONSTRAINT embeddings_vector_check CHECK (((array_ndims(vector) = 1) AND ((array_length(vector, 1) >= 1) AND (array_length(vector, 1) <= 4096))))
);
CREATE TABLE memory.events (
    id text NOT NULL,
    project_id text NOT NULL,
    canonical_hash text NOT NULL,
    body jsonb NOT NULL,
    receipt jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    erased_at timestamp with time zone
);
CREATE TABLE memory.invitations (
    id text NOT NULL,
    token_hash text NOT NULL,
    created_by text NOT NULL,
    email text,
    grants jsonb DEFAULT '[]'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    used_at timestamp with time zone,
    used_by text,
    revoked_at timestamp with time zone
);
CREATE TABLE memory.item_versions (
    project_id text NOT NULL,
    item_id text NOT NULL,
    version integer NOT NULL,
    canonical_hash text NOT NULL,
    body jsonb NOT NULL
);
CREATE TABLE memory.jobs (
    id text NOT NULL,
    project_id text NOT NULL,
    item_id text NOT NULL,
    version integer NOT NULL,
    canonical_hash text NOT NULL,
    resource_type text NOT NULL,
    destination text NOT NULL,
    operation text NOT NULL,
    state text DEFAULT 'pending'::text NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    available_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    lease_until timestamp with time zone,
    worker_id text,
    fence bigint DEFAULT 0 NOT NULL,
    error_code text,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    priority smallint DEFAULT 0 NOT NULL,
    CONSTRAINT jobs_state_check CHECK ((state = ANY (ARRAY['pending'::text, 'running'::text, 'succeeded'::text, 'failed'::text, 'unknown'::text])))
);
CREATE TABLE memory.login_attempts (
    id bigint NOT NULL,
    username text NOT NULL,
    client_ip text NOT NULL,
    happened_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL
);
ALTER TABLE memory.login_attempts ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME memory.login_attempts_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE memory.memory_items (
    project_id text NOT NULL,
    id text NOT NULL,
    version integer NOT NULL,
    canonical_hash text NOT NULL,
    event_type text NOT NULL,
    payload jsonb NOT NULL,
    session_id text NOT NULL,
    agent_id text NOT NULL,
    occurred_at timestamp with time zone NOT NULL,
    deleted boolean DEFAULT false NOT NULL,
    superseded_by text,
    search_vector tsvector NOT NULL,
    parent_item_id text,
    parent_version integer,
    parent_hash text,
    search_vector_es tsvector,
    search_vector_en tsvector,
    erased_at timestamp with time zone
);
CREATE TABLE memory.oauth_clients (
    client_id text NOT NULL,
    kind text NOT NULL,
    client_name text,
    redirect_uris jsonb DEFAULT '[]'::jsonb NOT NULL,
    grant_types jsonb DEFAULT '[]'::jsonb NOT NULL,
    metadata jsonb,
    registered_ip text,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    fetched_at timestamp with time zone,
    fresh_until timestamp with time zone,
    last_token_at timestamp with time zone,
    CONSTRAINT oauth_clients_kind_check CHECK ((kind = ANY (ARRAY['dcr'::text, 'cimd'::text])))
);
CREATE TABLE memory.oauth_grants (
    id text NOT NULL,
    flow text NOT NULL,
    client_id text NOT NULL,
    client_name text,
    redirect_uri text,
    client_state text,
    code_challenge text,
    resource text,
    requested_scope text,
    status text DEFAULT 'pending'::text NOT NULL,
    actor_id text,
    project_ids jsonb DEFAULT '[]'::jsonb NOT NULL,
    scopes jsonb DEFAULT '[]'::jsonb NOT NULL,
    ttl_days integer,
    code_hash text,
    device_code_hash text,
    user_code_hash text,
    interval_seconds integer,
    last_poll_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    decided_at timestamp with time zone,
    exchanged_at timestamp with time zone,
    key_id text,
    CONSTRAINT oauth_grants_flow_check CHECK ((flow = ANY (ARRAY['code'::text, 'device'::text]))),
    CONSTRAINT oauth_grants_status_check CHECK ((status = ANY (ARRAY['pending'::text, 'approved'::text, 'denied'::text, 'exchanged'::text])))
);
CREATE TABLE memory.oidc_states (
    id text NOT NULL,
    state_hash text NOT NULL,
    binding_hash text NOT NULL,
    nonce text NOT NULL,
    code_verifier text NOT NULL,
    purpose text NOT NULL,
    invitation_id text,
    return_to text,
    client_ip text,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    consumed_at timestamp with time zone,
    CONSTRAINT oidc_states_purpose_check CHECK ((purpose = ANY (ARRAY['login'::text, 'invitation'::text])))
);
CREATE TABLE memory.pending_links (
    id text NOT NULL,
    actor_id text NOT NULL,
    email text NOT NULL,
    created_by text NOT NULL,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    consumed_at timestamp with time zone,
    consumed_subject text,
    revoked_at timestamp with time zone
);
CREATE TABLE memory.project_grants (
    actor_id text NOT NULL,
    project_id text NOT NULL,
    permission text NOT NULL,
    CONSTRAINT project_grants_permission_check CHECK ((permission = ANY (ARRAY['read'::text, 'write'::text, 'publish'::text, 'validate'::text, 'admin'::text])))
);
CREATE TABLE memory.projection_receipts (
    job_id text NOT NULL,
    project_id text NOT NULL,
    item_id text NOT NULL,
    version integer NOT NULL,
    canonical_hash text NOT NULL,
    destination text NOT NULL,
    receipt jsonb NOT NULL,
    recorded_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL
);
CREATE TABLE memory.projects (
    id text NOT NULL,
    title text NOT NULL,
    policy jsonb DEFAULT '{"capture_mode": "off", "temporal_projection": false}'::jsonb NOT NULL,
    mapping jsonb DEFAULT '{}'::jsonb NOT NULL,
    owner_actor_id text,
    personal boolean DEFAULT false NOT NULL,
    offer_to text,
    offer_by text,
    offer_at timestamp with time zone
);
CREATE TABLE memory.schema_versions (
    version integer NOT NULL,
    applied_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL
);
CREATE TABLE memory.sessions (
    project_id text NOT NULL,
    id text NOT NULL,
    agent_id text NOT NULL,
    started_at timestamp with time zone NOT NULL,
    ended_at timestamp with time zone
);
CREATE TABLE memory.team_work_entries (
    project_id text NOT NULL,
    actor_id text NOT NULL,
    list_name text NOT NULL,
    request_id text NOT NULL,
    request_hash text NOT NULL,
    fields jsonb NOT NULL,
    receipt jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL
);
CREATE TABLE memory.team_work_lists (
    project_id text NOT NULL,
    name text NOT NULL,
    version integer NOT NULL,
    canonical_hash text NOT NULL,
    state jsonb NOT NULL,
    updated_by text NOT NULL,
    updated_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    archived_at timestamp with time zone,
    updated_credential jsonb
);
CREATE TABLE memory.web_sessions (
    id text NOT NULL,
    actor_id text NOT NULL,
    token_hash text NOT NULL,
    csrf_hash text NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    revoked_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT clock_timestamp(),
    client_ip text
);
ALTER TABLE ONLY memory.actor_identities
    ADD CONSTRAINT actor_identities_pkey PRIMARY KEY (issuer, subject);
ALTER TABLE ONLY memory.actors
    ADD CONSTRAINT actors_pkey PRIMARY KEY (id);
ALTER TABLE ONLY memory.actors
    ADD CONSTRAINT actors_username_key UNIQUE (username);
ALTER TABLE ONLY memory.agent_corpora
    ADD CONSTRAINT agent_corpora_pkey PRIMARY KEY (id);
ALTER TABLE ONLY memory.agent_corpora
    ADD CONSTRAINT agent_corpora_project_id_actor_id_name_key UNIQUE (project_id, actor_id, name);
ALTER TABLE ONLY memory.agent_corpus_entries
    ADD CONSTRAINT agent_corpus_entries_pkey PRIMARY KEY (corpus_id, item_id);
ALTER TABLE ONLY memory.agent_corpus_queries
    ADD CONSTRAINT agent_corpus_queries_pkey PRIMARY KEY (corpus_id, session_id, question_hash);
ALTER TABLE ONLY memory.agent_work_entries
    ADD CONSTRAINT agent_work_entries_pkey PRIMARY KEY (project_id, actor_id, request_id);
ALTER TABLE ONLY memory.agent_work_lists
    ADD CONSTRAINT agent_work_lists_pkey PRIMARY KEY (project_id, actor_id, name);
ALTER TABLE ONLY memory.api_keys
    ADD CONSTRAINT api_keys_pkey PRIMARY KEY (id);
ALTER TABLE ONLY memory.api_keys
    ADD CONSTRAINT api_keys_token_hash_key UNIQUE (token_hash);
ALTER TABLE ONLY memory.audit_events
    ADD CONSTRAINT audit_events_pkey PRIMARY KEY (id);
ALTER TABLE ONLY memory.corpus_answers
    ADD CONSTRAINT corpus_answers_pkey PRIMARY KEY (project_id, actor_id, request_id);
ALTER TABLE ONLY memory.document_versions
    ADD CONSTRAINT document_versions_pkey PRIMARY KEY (project_id, document_id, version);
ALTER TABLE ONLY memory.documents
    ADD CONSTRAINT documents_pkey PRIMARY KEY (project_id, id);
ALTER TABLE ONLY memory.embedding_chunks
    ADD CONSTRAINT embedding_chunks_pkey PRIMARY KEY (project_id, item_id, resource_type, version, model, ordinal);
ALTER TABLE ONLY memory.embeddings
    ADD CONSTRAINT embeddings_pkey PRIMARY KEY (project_id, item_id, resource_type, version, model);
ALTER TABLE ONLY memory.events
    ADD CONSTRAINT events_pkey PRIMARY KEY (id);
ALTER TABLE ONLY memory.invitations
    ADD CONSTRAINT invitations_pkey PRIMARY KEY (id);
ALTER TABLE ONLY memory.invitations
    ADD CONSTRAINT invitations_token_hash_key UNIQUE (token_hash);
ALTER TABLE ONLY memory.item_versions
    ADD CONSTRAINT item_versions_pkey PRIMARY KEY (project_id, item_id, version);
ALTER TABLE ONLY memory.jobs
    ADD CONSTRAINT jobs_pkey PRIMARY KEY (id);
ALTER TABLE ONLY memory.jobs
    ADD CONSTRAINT jobs_project_id_item_id_version_resource_type_destination_o_key UNIQUE (project_id, item_id, version, resource_type, destination, operation);
ALTER TABLE ONLY memory.login_attempts
    ADD CONSTRAINT login_attempts_pkey PRIMARY KEY (id);
ALTER TABLE ONLY memory.memory_items
    ADD CONSTRAINT memory_items_pkey PRIMARY KEY (project_id, id);
ALTER TABLE ONLY memory.oauth_clients
    ADD CONSTRAINT oauth_clients_pkey PRIMARY KEY (client_id);
ALTER TABLE ONLY memory.oauth_grants
    ADD CONSTRAINT oauth_grants_code_hash_key UNIQUE (code_hash);
ALTER TABLE ONLY memory.oauth_grants
    ADD CONSTRAINT oauth_grants_device_code_hash_key UNIQUE (device_code_hash);
ALTER TABLE ONLY memory.oauth_grants
    ADD CONSTRAINT oauth_grants_pkey PRIMARY KEY (id);
ALTER TABLE ONLY memory.oauth_grants
    ADD CONSTRAINT oauth_grants_user_code_hash_key UNIQUE (user_code_hash);
ALTER TABLE ONLY memory.oidc_states
    ADD CONSTRAINT oidc_states_pkey PRIMARY KEY (id);
ALTER TABLE ONLY memory.oidc_states
    ADD CONSTRAINT oidc_states_state_hash_key UNIQUE (state_hash);
ALTER TABLE ONLY memory.pending_links
    ADD CONSTRAINT pending_links_pkey PRIMARY KEY (id);
ALTER TABLE ONLY memory.project_grants
    ADD CONSTRAINT project_grants_pkey PRIMARY KEY (actor_id, project_id, permission);
ALTER TABLE ONLY memory.projection_receipts
    ADD CONSTRAINT projection_receipts_pkey PRIMARY KEY (job_id);
ALTER TABLE ONLY memory.projects
    ADD CONSTRAINT projects_pkey PRIMARY KEY (id);
ALTER TABLE ONLY memory.schema_versions
    ADD CONSTRAINT schema_versions_pkey PRIMARY KEY (version);
ALTER TABLE ONLY memory.sessions
    ADD CONSTRAINT sessions_pkey PRIMARY KEY (project_id, id);
ALTER TABLE ONLY memory.team_work_entries
    ADD CONSTRAINT team_work_entries_pkey PRIMARY KEY (project_id, actor_id, request_id);
ALTER TABLE ONLY memory.team_work_lists
    ADD CONSTRAINT team_work_lists_pkey PRIMARY KEY (project_id, name);
ALTER TABLE ONLY memory.web_sessions
    ADD CONSTRAINT web_sessions_pkey PRIMARY KEY (id);
ALTER TABLE ONLY memory.web_sessions
    ADD CONSTRAINT web_sessions_token_hash_key UNIQUE (token_hash);
CREATE INDEX actor_identities_actor ON memory.actor_identities USING btree (actor_id);
CREATE INDEX actor_identities_email ON memory.actor_identities USING btree (lower(email));
CREATE INDEX corpus_answers_generation ON memory.corpus_answers USING btree (corpus_id, session_id, created_at);
CREATE INDEX jobs_created ON memory.jobs USING btree (project_id, created_at, id);
CREATE INDEX jobs_failed_retryable ON memory.jobs USING btree (project_id, created_at, id) WHERE ((state = 'failed'::text) AND (COALESCE(error_code, ''::text) <> ALL (ARRAY['destination_retired'::text, 'extraction_disabled'::text, 'superseded'::text])));
CREATE INDEX jobs_state_created ON memory.jobs USING btree (project_id, state, created_at, id);
CREATE INDEX login_attempt_ip_time ON memory.login_attempts USING btree (client_ip, happened_at);
CREATE INDEX login_attempt_time ON memory.login_attempts USING btree (happened_at);
CREATE INDEX memory_chunk_hnsw_d8113c0d26a9b5c0 ON memory.embedding_chunks USING hnsw (((embedding)::public.vector(768)) public.vector_cosine_ops) WHERE ((model = 'nomic-embed-text'::text) AND (dims = 768));
CREATE INDEX memory_document_search ON memory.documents USING gin (search_vector) WHERE (NOT deleted);
CREATE INDEX memory_document_search_en ON memory.documents USING gin (search_vector_en);
CREATE INDEX memory_document_search_es ON memory.documents USING gin (search_vector_es);
CREATE INDEX memory_document_title_trgm ON memory.documents USING gin (memory.trigram_key((body ->> 'title'::text)) public.gin_trgm_ops);
CREATE INDEX memory_embedding_hnsw_d8113c0d26a9b5c0 ON memory.embeddings USING hnsw (((embedding)::public.vector(768)) public.vector_cosine_ops) WHERE ((model = 'nomic-embed-text'::text) AND (dims = 768));
CREATE INDEX memory_embedding_scope ON memory.embeddings USING btree (project_id, model, resource_type, item_id, version);
CREATE INDEX memory_embeddings_unchunked ON memory.embeddings USING btree (project_id, model, dims) WHERE (NOT chunked);
CREATE INDEX memory_events_activity ON memory.events USING btree (project_id, created_at, id);
CREATE INDEX memory_events_history ON memory.events USING btree (project_id, id);
CREATE INDEX memory_item_parent ON memory.memory_items USING btree (project_id, parent_item_id);
CREATE INDEX memory_item_search ON memory.memory_items USING gin (search_vector);
CREATE INDEX memory_item_search_en ON memory.memory_items USING gin (search_vector_en);
CREATE INDEX memory_item_search_es ON memory.memory_items USING gin (search_vector_es);
CREATE INDEX memory_item_title_trgm ON memory.memory_items USING gin (memory.trigram_key((payload ->> 'title'::text)) public.gin_trgm_ops);
CREATE INDEX memory_items_occurred ON memory.memory_items USING btree (project_id, occurred_at, id) WHERE ((NOT deleted) AND (superseded_by IS NULL));
CREATE INDEX memory_items_recent ON memory.memory_items USING btree (project_id, (((event_type = 'correction'::text) AND ((payload ->> 'validation_status'::text) = 'validated'::text))) DESC, occurred_at DESC, id) WHERE ((NOT deleted) AND (superseded_by IS NULL));
CREATE INDEX memory_items_session ON memory.memory_items USING btree (project_id, session_id, occurred_at, id) WHERE ((NOT deleted) AND (superseded_by IS NULL));
CREATE INDEX memory_items_superseded ON memory.memory_items USING btree (project_id, superseded_by) WHERE (superseded_by IS NOT NULL);
CREATE INDEX memory_job_queue ON memory.jobs USING btree (state, available_at);
CREATE INDEX memory_jobs_claim ON memory.jobs USING btree (priority, available_at, created_at, id) WHERE (state = ANY (ARRAY['pending'::text, 'unknown'::text]));
CREATE INDEX memory_jobs_failed_code ON memory.jobs USING btree (destination, error_code) WHERE (state = 'failed'::text);
CREATE INDEX memory_jobs_running_lease ON memory.jobs USING btree (lease_until) WHERE (state = 'running'::text);
CREATE INDEX memory_receipts_current ON memory.projection_receipts USING btree (project_id, item_id, version, canonical_hash, destination);
CREATE INDEX oauth_grants_status_expiry ON memory.oauth_grants USING btree (status, expires_at);
CREATE INDEX oidc_states_expiry ON memory.oidc_states USING btree (expires_at);
CREATE UNIQUE INDEX pending_links_open_email ON memory.pending_links USING btree (lower(email)) WHERE ((consumed_at IS NULL) AND (revoked_at IS NULL));
CREATE INDEX projects_offer_receiver ON memory.projects USING btree (offer_to) WHERE (offer_to IS NOT NULL);
CREATE INDEX projects_owner ON memory.projects USING btree (owner_actor_id) WHERE (owner_actor_id IS NOT NULL);
CREATE INDEX team_work_recent ON memory.team_work_lists USING btree (project_id, updated_at DESC, name);
CREATE INDEX web_session_actor ON memory.web_sessions USING btree (actor_id) WHERE (revoked_at IS NULL);
CREATE TRIGGER embedding_sync BEFORE INSERT OR UPDATE ON memory.embeddings FOR EACH ROW EXECUTE FUNCTION memory.embedding_sync();
CREATE TRIGGER item_fts_sync BEFORE INSERT OR UPDATE ON memory.memory_items FOR EACH ROW EXECUTE FUNCTION memory.item_fts_sync();
ALTER TABLE ONLY memory.actor_identities
    ADD CONSTRAINT actor_identities_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES memory.actors(id);
ALTER TABLE ONLY memory.agent_corpora
    ADD CONSTRAINT agent_corpora_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES memory.actors(id);
ALTER TABLE ONLY memory.agent_corpora
    ADD CONSTRAINT agent_corpora_project_id_fkey FOREIGN KEY (project_id) REFERENCES memory.projects(id);
ALTER TABLE ONLY memory.agent_corpus_entries
    ADD CONSTRAINT agent_corpus_entries_corpus_id_fkey FOREIGN KEY (corpus_id) REFERENCES memory.agent_corpora(id);
ALTER TABLE ONLY memory.agent_corpus_queries
    ADD CONSTRAINT agent_corpus_queries_corpus_id_fkey FOREIGN KEY (corpus_id) REFERENCES memory.agent_corpora(id);
ALTER TABLE ONLY memory.agent_work_entries
    ADD CONSTRAINT agent_work_entries_project_id_actor_id_list_name_fkey FOREIGN KEY (project_id, actor_id, list_name) REFERENCES memory.agent_work_lists(project_id, actor_id, name);
ALTER TABLE ONLY memory.agent_work_lists
    ADD CONSTRAINT agent_work_lists_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES memory.actors(id);
ALTER TABLE ONLY memory.agent_work_lists
    ADD CONSTRAINT agent_work_lists_project_id_fkey FOREIGN KEY (project_id) REFERENCES memory.projects(id);
ALTER TABLE ONLY memory.api_keys
    ADD CONSTRAINT api_keys_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES memory.actors(id);
ALTER TABLE ONLY memory.corpus_answers
    ADD CONSTRAINT corpus_answers_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES memory.actors(id);
ALTER TABLE ONLY memory.corpus_answers
    ADD CONSTRAINT corpus_answers_corpus_id_fkey FOREIGN KEY (corpus_id) REFERENCES memory.agent_corpora(id);
ALTER TABLE ONLY memory.corpus_answers
    ADD CONSTRAINT corpus_answers_project_id_fkey FOREIGN KEY (project_id) REFERENCES memory.projects(id);
ALTER TABLE ONLY memory.documents
    ADD CONSTRAINT documents_project_id_fkey FOREIGN KEY (project_id) REFERENCES memory.projects(id);
ALTER TABLE ONLY memory.embedding_chunks
    ADD CONSTRAINT embedding_chunks_project_id_fkey FOREIGN KEY (project_id) REFERENCES memory.projects(id);
ALTER TABLE ONLY memory.embeddings
    ADD CONSTRAINT embeddings_project_id_fkey FOREIGN KEY (project_id) REFERENCES memory.projects(id);
ALTER TABLE ONLY memory.events
    ADD CONSTRAINT events_project_id_fkey FOREIGN KEY (project_id) REFERENCES memory.projects(id);
ALTER TABLE ONLY memory.invitations
    ADD CONSTRAINT invitations_created_by_fkey FOREIGN KEY (created_by) REFERENCES memory.actors(id);
ALTER TABLE ONLY memory.invitations
    ADD CONSTRAINT invitations_used_by_fkey FOREIGN KEY (used_by) REFERENCES memory.actors(id);
ALTER TABLE ONLY memory.jobs
    ADD CONSTRAINT jobs_project_id_fkey FOREIGN KEY (project_id) REFERENCES memory.projects(id);
ALTER TABLE ONLY memory.memory_items
    ADD CONSTRAINT memory_items_project_id_fkey FOREIGN KEY (project_id) REFERENCES memory.projects(id);
ALTER TABLE ONLY memory.oauth_grants
    ADD CONSTRAINT oauth_grants_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES memory.actors(id);
ALTER TABLE ONLY memory.oidc_states
    ADD CONSTRAINT oidc_states_invitation_id_fkey FOREIGN KEY (invitation_id) REFERENCES memory.invitations(id);
ALTER TABLE ONLY memory.pending_links
    ADD CONSTRAINT pending_links_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES memory.actors(id);
ALTER TABLE ONLY memory.pending_links
    ADD CONSTRAINT pending_links_created_by_fkey FOREIGN KEY (created_by) REFERENCES memory.actors(id);
ALTER TABLE ONLY memory.project_grants
    ADD CONSTRAINT project_grants_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES memory.actors(id);
ALTER TABLE ONLY memory.project_grants
    ADD CONSTRAINT project_grants_project_id_fkey FOREIGN KEY (project_id) REFERENCES memory.projects(id);
ALTER TABLE ONLY memory.projection_receipts
    ADD CONSTRAINT projection_receipts_job_id_fkey FOREIGN KEY (job_id) REFERENCES memory.jobs(id);
ALTER TABLE ONLY memory.projects
    ADD CONSTRAINT projects_offer_by_fkey FOREIGN KEY (offer_by) REFERENCES memory.actors(id);
ALTER TABLE ONLY memory.projects
    ADD CONSTRAINT projects_offer_to_fkey FOREIGN KEY (offer_to) REFERENCES memory.actors(id);
ALTER TABLE ONLY memory.projects
    ADD CONSTRAINT projects_owner_actor_id_fkey FOREIGN KEY (owner_actor_id) REFERENCES memory.actors(id);
ALTER TABLE ONLY memory.sessions
    ADD CONSTRAINT sessions_project_id_fkey FOREIGN KEY (project_id) REFERENCES memory.projects(id);
ALTER TABLE ONLY memory.team_work_entries
    ADD CONSTRAINT team_work_entries_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES memory.actors(id);
ALTER TABLE ONLY memory.team_work_entries
    ADD CONSTRAINT team_work_entries_project_id_list_name_fkey FOREIGN KEY (project_id, list_name) REFERENCES memory.team_work_lists(project_id, name);
ALTER TABLE ONLY memory.team_work_lists
    ADD CONSTRAINT team_work_lists_project_id_fkey FOREIGN KEY (project_id) REFERENCES memory.projects(id);
ALTER TABLE ONLY memory.team_work_lists
    ADD CONSTRAINT team_work_lists_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES memory.actors(id);
ALTER TABLE ONLY memory.web_sessions
    ADD CONSTRAINT web_sessions_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES memory.actors(id);
INSERT INTO memory.schema_versions(version) SELECT generate_series(1, 21);
"""

SCHEMA_V22 = SCHEMA_V21 + r"""SET LOCAL lock_timeout = '5s';
DO $itemusage$
BEGIN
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
