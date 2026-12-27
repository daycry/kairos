"""CA-34: the migrations only ADD (no DROP, TRUNCATE, DELETE, RENAME, ALTER ... TYPE or SET NOT NULL), and the failed-jobs index of schema version 11 is additive and usable."""
import ast
import os
from pathlib import Path
import re
import threading
import time
import unittest
from unittest.mock import patch
import uuid

from memory_platform.store import Store
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.schema_history import SCHEMA_V12

PACKAGE = Path(__file__).parents[1]
DESTRUCTIVE = re.compile(r'\b(DROP|TRUNCATE|(?<!\bON )DELETE|RENAME)\b', re.IGNORECASE)  # `ON DELETE CASCADE` of a new foreign key deletes nothing
# Clauses of an `ALTER TABLE` that rewrite or tighten what exists, in ANY position of a multi-clause statement.
ALTER_UNSAFE = re.compile(r'\bALTER\s+(?:COLUMN\s+)?\S+\s+(?:SET\s+DATA\s+)?TYPE\b|\bSET\s+NOT\s+NULL\b', re.IGNORECASE)
# SQL kept in a literal (`EXECUTE 'DROP ...'`, `c.execute('DELETE FROM ...')`) is still SQL.
LITERAL_SQL = re.compile(r'(?:^|;)\s*TRUNCATE\b|\b(?:DROP\s+(?:TABLE|INDEX|COLUMN|SCHEMA|DATABASE|VIEW|CONSTRAINT|TYPE|EXTENSION|TRIGGER|FUNCTION)|DELETE\s+FROM|ALTER\s+TABLE)\b', re.IGNORECASE)
LITERAL = re.compile(r"'((?:[^']|'')*)'")
MIGRATION_SOURCES = ('schema.sql', 'agent_store.py', 'extended_store.py', 'corpus_answers.py', 'store_vectors.py', 'erasure_schema.py', 'usage_schema.py', 'review_schema.py', 'trash_schema.py')
# The only DELETEs allowed in the Python modules above: runtime replacement of the rows of ONE corpus (bounded by `corpus_id`), not a migration step.
ALLOWED_DELETES = {'agent_store.py': {'DELETE FROM memory.agent_corpus_entries WHERE corpus_id=%s', 'DELETE FROM memory.agent_corpus_queries WHERE corpus_id=%s'}}


def catalog_snapshot(c):
    """What a database holds, read from the catalog (not from SQL text): columns with type and nullability, indexes with their definition,
    constraints, functions, triggers, extensions and the registered schema versions. `c` is any psycopg connection (tuple or dict rows)."""
    def rows(query):
        return [tuple(row.values()) if isinstance(row, dict) else tuple(row) for row in c.execute(query).fetchall()]
    return {
        'columns': {(t, n): (d, nullable) for t, n, d, nullable in rows("SELECT table_name,column_name,data_type,is_nullable FROM information_schema.columns WHERE table_schema='memory'")},
        'indexes': {(t, n): d for t, n, d in rows("SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='memory'")},
        'constraints': {(t, n): k for t, n, k in rows("SELECT conrelid::regclass::text,conname,contype::text FROM pg_constraint WHERE connamespace='memory'::regnamespace")},
        'functions': {n for (n,) in rows("SELECT proname FROM pg_proc WHERE pronamespace='memory'::regnamespace")},
        'triggers': {(t, n) for t, n in rows("SELECT tgrelid::regclass::text,tgname FROM pg_trigger WHERE NOT tgisinternal AND tgrelid::regclass::text LIKE 'memory.%'")},
        'extensions': {n for (n,) in rows('SELECT extname FROM pg_extension')},
        'versions': {v for (v,) in rows('SELECT version FROM memory.schema_versions')},
    }


def additive_violations(before, after):
    """What a migration took away or changed: empty when `after` only adds to `before` (a column keeps its type and cannot become NOT NULL,
    an index keeps its definition, nothing else disappears)."""
    lost = []
    for key, (data_type, nullable) in before['columns'].items():
        now = after['columns'].get(key)
        if now is None:
            lost.append(('column removed', key))
        elif now[0] != data_type or (nullable == 'YES' and now[1] == 'NO'):
            lost.append(('column changed', key, (data_type, nullable), now))
    for key, definition in before['indexes'].items():
        if after['indexes'].get(key) != definition:
            lost.append(('index removed or redefined', key))
    for kind in ('constraints',):
        lost += [(kind + ' removed', key) for key in before[kind] if after[kind].get(key) != before[kind][key]]
    for kind in ('functions', 'triggers', 'extensions', 'versions'):
        lost += [(kind + ' removed', key) for key in before[kind] - after[kind]]
    return lost


def assert_contiguous_versions(test, c, at_least=11):
    """The registered schema versions are exactly 1..N with N at least `at_least`: a new version may follow, none may be missing or collide."""
    versions = {row[0] if not isinstance(row, dict) else row['version'] for row in c.execute('SELECT version FROM memory.schema_versions').fetchall()}
    test.assertEqual(versions, set(range(1, max(versions) + 1)), 'versions 1..N with no gap')
    test.assertGreaterEqual(max(versions), at_least)


STRONG = {'ShareLock', 'ShareRowExclusiveLock', 'ExclusiveLock', 'AccessExclusiveLock'}  # every mode that blocks a writer, a reader, or both


def sections():
    return ''.join((PACKAGE / name).read_text(encoding='utf-8') for name in ('schema.sql', 'erasure_schema.py', 'usage_schema.py', 'review_schema.py', 'trash_schema.py'))


def latest_version():
    """The last schema version that the migrations register, read from them: a test that means «the current one» does not write its number."""
    return max(int(version) for version in re.findall(r'INSERT INTO memory\.schema_versions\(version\) VALUES ?\((\d+)\)', sections()))


def section_tags():
    """The tag of every `DO $tag$ ... $tag$;` block of `sections()`, read from the files: a section added by a later version is measured without anybody listing it here."""
    tags = re.findall(r'^DO \$(\w+)\$', sections(), re.MULTILINE)
    assert len(tags) == len(set(tags)) and {'pgvector', 'fts', 'chunks', 'failedjobs', 'queueindexes', 'jobqueue'} <= set(tags), tags
    return tags


def schema_section(tag, guarded=True):
    """The `DO $tag$ ... $tag$;` block of `schema.sql` (one schema version), with the `SET LOCAL lock_timeout` that precedes it. `guarded=False` strips its
    `IF EXISTS ... END IF;` early return: the block as it would run without the guard (a positive control for the lock measurement)."""
    text = sections()
    block = re.search(r'DO \$%s\$.*?\$%s\$;' % (tag, tag), text, re.DOTALL).group(0)
    if not guarded:
        block = re.sub(r'IF EXISTS .*?END IF;', '', block, count=1, flags=re.DOTALL)
    return "SET LOCAL lock_timeout = '5s';\n" + block


def section_table_locks(psycopg, dsn, tag, guarded=True):
    """Run ONE section of `schema.sql` alone, on a database that is already migrated, and return {table: {lock modes}} held by its transaction before the COMMIT.
    Only tables are watched (an index is locked as a consequence of locking its table), every table of the schema `memory`: `documents`, `memory_items`, `embeddings`, `jobs`..."""
    with psycopg.connect(dsn) as c:
        c.execute(schema_section(tag, guarded))
        held = {}
        for name, mode in c.execute("SELECT r.relname, l.mode FROM pg_locks l JOIN pg_class r ON r.oid=l.relation WHERE l.pid=pg_backend_pid() AND l.locktype='relation' "
                                    "AND r.relnamespace='memory'::regnamespace AND r.relkind IN ('r','p')").fetchall():
            held.setdefault(name, set()).add(mode)
    return held


def statements(text):
    """The SQL of a file without `--` comments and without string literals (so a column named `deleted` or a quoted word never matches)."""
    text = re.sub(r'--[^\n]*', '', text)
    text = re.sub(r"'(?:[^']|'')*'", "''", text)
    return text


def destructive(sql):
    """What in a piece of SQL (comments and literals already removed) destroys or tightens: DROP/TRUNCATE/DELETE/RENAME anywhere, and the unsafe clauses of any ALTER TABLE."""
    found = [m.group(0) for m in DESTRUCTIVE.finditer(sql)]
    for statement in sql.split(';'):
        if re.search(r'\bALTER\s+TABLE\b', statement, re.IGNORECASE):
            found += [m.group(0) for m in ALTER_UNSAFE.finditer(statement)]
    return found


def sql_findings(text):
    """Findings of a SQL file: the code itself plus every string literal that is SQL (`EXECUTE 'DROP ...'`)."""
    text = re.sub(r'--[^\n]*', '', text)
    found = destructive(statements(text))
    for literal in LITERAL.findall(text):
        literal = literal.replace("''", "'")
        if LITERAL_SQL.search(literal):
            found += destructive(statements(literal))
            found += destructive(re.sub(r"'[^']*'", "''", literal))
    return found


def python_findings(source, allowed=frozenset()):
    """Findings of a Python module: every string constant that holds destructive SQL, except the explicit allow-list (whitespace normalised)."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and LITERAL_SQL.search(node.value):
            if ' '.join(node.value.split()) not in allowed:
                found += destructive(re.sub(r"'[^']*'", "''", node.value))
    return found


class StaticTests(unittest.TestCase):
    def test_the_rule_detects_destructive_statements(self):
        for sql in ('DROP TABLE memory.jobs;', 'drop index x;', 'TRUNCATE memory.jobs;', 'DELETE FROM memory.jobs;',
                    'ALTER TABLE memory.jobs ALTER COLUMN state TYPE text;', 'ALTER TABLE memory.jobs ALTER COLUMN state SET DATA TYPE text;',
                    'ALTER TABLE memory.jobs DROP COLUMN priority;', 'ALTER TABLE memory.jobs RENAME TO j;'):
            self.assertTrue(sql_findings(sql), sql)
        for sql in ('ALTER TABLE memory.jobs ADD COLUMN IF NOT EXISTS priority smallint NOT NULL DEFAULT 0;', 'CREATE INDEX IF NOT EXISTS x ON t(a) WHERE NOT deleted;',
                    'deleted boolean NOT NULL DEFAULT false', "SELECT 'the drop and truncate words' -- DROP TABLE",
                    'ALTER TABLE memory.jobs ADD COLUMN a text, ADD COLUMN b integer NOT NULL DEFAULT 0;'):
            self.assertEqual(sql_findings(sql), [], sql)

    def test_gap3_it_detects_what_used_to_slip_through(self):
        """Gap 3: each of these passed the previous rule."""
        for sql in ("DO $x$ BEGIN EXECUTE 'DROP TABLE memory.jobs'; END $x$;", "DO $x$ BEGIN EXECUTE format('DROP INDEX %I', 'a'); END $x$;",
                    "DO $x$ BEGIN EXECUTE 'DELETE FROM memory.jobs'; END $x$;", "DO $x$ BEGIN EXECUTE 'ALTER TABLE memory.jobs ALTER COLUMN state TYPE text'; END $x$;",
                    'ALTER TABLE memory.jobs ADD COLUMN IF NOT EXISTS a text, ALTER COLUMN state TYPE text;',
                    'ALTER TABLE memory.jobs ADD COLUMN IF NOT EXISTS a text,\n    ALTER COLUMN state SET DATA TYPE text;',
                    'ALTER TABLE memory.jobs ADD COLUMN a text, DROP COLUMN priority;', 'ALTER TABLE memory.jobs ADD COLUMN a text, RENAME COLUMN a TO b;',
                    'ALTER TABLE memory.jobs ADD COLUMN a text, ALTER COLUMN state SET NOT NULL;', 'ALTER TABLE memory.jobs ALTER state SET NOT NULL;',
                    'ALTER TABLE memory.jobs\n    ADD COLUMN a text,\n    ALTER COLUMN b SET NOT NULL;'):
            self.assertTrue(sql_findings(sql), sql)
        for source in ("c.execute('DELETE FROM memory.jobs')", 'c.execute("TRUNCATE memory.jobs")', "c.execute('truncate table memory.jobs')",
                       "c.execute('DELETE FROM memory.agent_corpus_entries WHERE corpus_id=%s', (1,))", "c.execute('ALTER TABLE memory.jobs ADD COLUMN a text, ALTER COLUMN b TYPE int')",
                       "c.execute('DROP TABLE x')", "SQL = ('ALTER TABLE memory.jobs '\n       'DROP COLUMN priority')"):
            self.assertTrue(python_findings(source), source)
        for source in ("c.execute('ALTER TABLE memory.jobs ADD COLUMN a text')", "c.execute('SELECT 1')", "'''Rows are truncated, never dropped.'''"):
            self.assertEqual(python_findings(source), [], source)
        allowed = {'DELETE FROM memory.agent_corpus_entries WHERE corpus_id=%s'}
        self.assertEqual(python_findings("c.execute('DELETE FROM  memory.agent_corpus_entries WHERE corpus_id=%s', (1,))", allowed), [])
        self.assertTrue(python_findings("c.execute('DELETE FROM memory.agent_corpus_entries')", allowed))  # the allow-list is the exact bounded statement

    def test_ca34_no_migration_statement_destroys_anything(self):
        for name in MIGRATION_SOURCES:
            text = (PACKAGE / name).read_text(encoding='utf-8')
            found = sql_findings(text) if name.endswith('.sql') else python_findings(text, ALLOWED_DELETES.get(name, frozenset()))
            self.assertEqual(found, [], name)


    def test_a_delete_in_any_migration_source_is_found_and_retention_is_not_a_migration_step(self):
        """Mutants over the real text of every migration source: one `DELETE` appended (a statement in `schema.sql`, a statement string in each Python module) must be found,
        so the rule cannot pass by looking at the wrong thing. The retention code (`admin prune-tables`) lives outside `MIGRATION_SOURCES` and nothing there refers to it."""
        for name in MIGRATION_SOURCES:
            text = (PACKAGE / name).read_text(encoding='utf-8')
            allowed = ALLOWED_DELETES.get(name, frozenset())
            if name.endswith('.sql'):
                self.assertEqual(sql_findings(text), [], name)
                self.assertTrue(sql_findings(text + "\nDELETE FROM memory.jobs WHERE state = 'failed';\n"), name)
                self.assertTrue(sql_findings(text + "\nDO $x$ BEGIN EXECUTE 'DELETE FROM memory.jobs'; END $x$;\n"), name)
            else:
                self.assertEqual(python_findings(text, allowed), [], name)
                self.assertTrue(python_findings(text + "\nc.execute('DELETE FROM memory.jobs WHERE state=%s', ('failed',))\n", allowed), name)
                self.assertTrue(python_findings(text + "\nc.execute('DELETE FROM memory.agent_corpus_entries')\n", allowed), name)  # the allow-list is the exact bounded statement
            self.assertNotIn('prune', text.lower(), name)
        # `Store.migrate()` itself (store_auth.py) is the entry of every migration: it never calls the retention code either.
        entry = (PACKAGE / 'store_auth.py').read_text(encoding='utf-8').lower()
        self.assertTrue('def migrate' in entry and 'prune' not in entry and 'retention' not in entry)
        self.assertNotIn('admin.py', MIGRATION_SOURCES)
        self.assertIn('DELETE FROM memory.', (PACKAGE / 'admin.py').read_text(encoding='utf-8'))  # the delete lives there, outside the migration sources

    def test_version_19_is_built_before_version_16_and_its_condition_is_the_one_the_portal_asks(self):
        """The planner uses a partial index only if the query says its condition: the list of codes of the schema and the one of the portal are the same."""
        from memory_platform.portal_store import RETRYABLE
        text = (PACKAGE / 'schema.sql').read_text(encoding='utf-8')
        self.assertRegex(text, r"SET LOCAL lock_timeout = '5s';\nDO \$retryablejobs\$")
        self.assertIn('jobs_failed_retryable ON memory.jobs(project_id, created_at, id) WHERE '+RETRYABLE.replace('j.', '')+';', text)
        self.assertLess(text.index('jobs_failed_retryable ON memory.jobs'), text.index('ALTER TABLE memory.projects ADD COLUMN IF NOT EXISTS owner_actor_id'))

    def test_every_registration_of_a_version_leaves_an_existing_one_alone(self):
        """Versions 8 to 12 register themselves inside `DO` blocks after a `RETURN` that a migrated database never passes, so no behavioural test reaches them
        on a repeated migrate: the statement itself is checked, in every migration source (a bare INSERT would collide, a DO UPDATE would rewrite the date)."""
        registered = set()
        for name in MIGRATION_SOURCES:
            text = statements((PACKAGE / name).read_text(encoding='utf-8')) if name.endswith('.sql') else '\n'.join(
                node.value for node in ast.walk(ast.parse((PACKAGE / name).read_text(encoding='utf-8'))) if isinstance(node, ast.Constant) and isinstance(node.value, str))
            for statement in re.findall(r'INSERT\s+INTO\s+memory\.schema_versions\b[^;]*;', text, re.IGNORECASE):
                self.assertRegex(statement, r'(?i)\bON\s+CONFLICT\s*(\(\s*version\s*\))?\s+DO\s+NOTHING\s*;$', statement)
                registered.add(int(re.search(r'VALUES\s*\(\s*(\d+)\s*\)', statement, re.IGNORECASE).group(1)))
        self.assertTrue(set(range(1, 13)) <= registered, registered)

    def test_version_16_takes_its_exclusive_locks_last(self):
        """Fix1 of phase 4: the lock of an `ALTER TABLE` is held to the COMMIT, so the ones of `api_keys` and `projects` (ACCESS EXCLUSIVE) go AFTER the four slow indexes of
        `memory_items` and `jobs`: the reads of those two tables are never blocked while an index is built."""
        text = (PACKAGE / 'schema.sql').read_text(encoding='utf-8')
        block = ' '.join(re.search(r"DO \$identityschema\$.*?\$identityschema\$;", text, re.DOTALL).group(0).split())
        slow = max(block.index(ddl) for ddl in ('CREATE INDEX IF NOT EXISTS memory_items_superseded', 'CREATE INDEX IF NOT EXISTS memory_items_occurred',
                                                'CREATE INDEX IF NOT EXISTS jobs_created', 'CREATE INDEX IF NOT EXISTS jobs_state_created'))
        for table in ('api_keys', 'projects'):
            self.assertGreater(block.index('ALTER TABLE memory.%s ' % table), slow, table)
        self.assertGreater(block.index('CREATE INDEX IF NOT EXISTS projects_owner'), block.index('ALTER TABLE memory.projects '), 'the index needs the column')

    def test_version_16_is_one_guarded_do_block_with_the_indexes_t02_admitted(self):
        """DC-05: the whole of version 16 in ONE `DO` block that no milestone reopens, `lock_timeout` before it, and exactly the four indexes T-02 admitted (not `sessions`)."""
        text = (PACKAGE / 'schema.sql').read_text(encoding='utf-8')
        block = re.search(r"SET LOCAL lock_timeout = '5s';\nDO \$identityschema\$.*?\$identityschema\$;", text, re.DOTALL)
        self.assertIsNotNone(block, 'version 16 has its own DO block, preceded by SET LOCAL lock_timeout')
        block = block.group(0)
        self.assertEqual(len(re.findall(r'schema_versions\(version\) VALUES \(16\)', block)), 1)
        flat = ' '.join(block.split())
        for ddl in ('CREATE INDEX IF NOT EXISTS memory_items_superseded ON memory.memory_items(project_id, superseded_by) WHERE superseded_by IS NOT NULL;',
                    'CREATE INDEX IF NOT EXISTS memory_items_occurred ON memory.memory_items(project_id, occurred_at, id) WHERE NOT deleted AND superseded_by IS NULL;',
                    'CREATE INDEX IF NOT EXISTS jobs_created ON memory.jobs(project_id, created_at, id);',
                    'CREATE INDEX IF NOT EXISTS jobs_state_created ON memory.jobs(project_id, state, created_at, id);'):
            self.assertIn(ddl, flat)
        self.assertNotRegex(block, r'(?i)ON memory\.sessions')
        self.assertEqual(len(re.findall(r'(?i)CREATE INDEX IF NOT EXISTS (?:memory_items_|jobs_)', block)), 4)
        for table in ('actor_identities', 'pending_links', 'invitations', 'oidc_states', 'oauth_clients', 'oauth_grants'):
            self.assertIn('CREATE TABLE IF NOT EXISTS memory.%s(' % table, block)
        self.assertRegex(flat, r"ADD COLUMN IF NOT EXISTS kind text NOT NULL DEFAULT 'legacy' CHECK \(kind IN \('legacy', 'oauth', 'ci', 'service'\)\)")
        self.assertEqual(sql_findings(block), [])
        self.assertNotIn('CONCURRENTLY', statements(block).upper())  # the whole migration is ONE transaction
        # the two work lists are created after schema.sql, so their column lives in their own SCHEMA
        for name in ('agent_store.py', 'extended_store.py'):
            self.assertRegex((PACKAGE / name).read_text(encoding='utf-8'), r'archived_at timestamptz')


class VersionRegistrationTests(unittest.TestCase):
    """Behaviour of the registration of versions (it used to be a regular expression over `schema.sql`)."""
    def setUp(self):
        dsn = os.getenv('MEMORY_TEST_DSN')
        if not dsn:
            raise unittest.SkipTest('MEMORY_TEST_DSN must point to an isolated PostgreSQL test database')
        import psycopg
        from psycopg.conninfo import make_conninfo
        self.psycopg, self.base_dsn = psycopg, dsn
        self.name = 'ver_' + uuid.uuid4().hex[:12]
        with psycopg.connect(dsn, autocommit=True) as admin:
            admin.execute(f'CREATE DATABASE {self.name}')
        self.dsn = make_conninfo(dsn, dbname=self.name)
        self.addCleanup(self.drop_database)

    def drop_database(self):
        with self.psycopg.connect(self.base_dsn, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS {self.name} WITH (FORCE)')

    def test_every_version_registers_itself_once_and_a_repeated_migrate_does_not_overwrite_it(self):
        store = Store(self.dsn)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            assert_contiguous_versions(self, c, 12)
            # Move every registration into the past: a migration that rewrote its row (instead of leaving it) would show the present.
            c.execute("UPDATE memory.schema_versions SET applied_at=timestamptz '2001-01-01 00:00:00+00'")
            before = c.execute('SELECT version,applied_at FROM memory.schema_versions ORDER BY version').fetchall()
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(c.execute('SELECT version,applied_at FROM memory.schema_versions ORDER BY version').fetchall(), before)

    def test_the_registrations_behind_the_guards_run_again_without_overwriting_one_that_exists(self):
        """Versions 8-10 are registered again when their row is gone (the block runs from the top); versions 11 and 12 are registered with their row ALREADY there when
        an index of theirs is missing: that is the only route that reaches an INSERT of a version with a conflict, and it must neither fail nor move the date."""
        store = Store(self.dsn)
        store.migrate()
        past = "timestamptz '2001-01-01 00:00:00+00'"
        with self.psycopg.connect(self.dsn) as c:
            c.execute(f'UPDATE memory.schema_versions SET applied_at={past}')
            c.execute('DELETE FROM memory.schema_versions WHERE version IN (8,9,10)')
            c.execute('DROP INDEX memory.memory_jobs_failed_code')
            c.execute('DROP INDEX memory.memory_jobs_claim')
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            assert_contiguous_versions(self, c, 12)
            rows = dict(c.execute(f'SELECT version,applied_at > {past} FROM memory.schema_versions').fetchall())
            self.assertEqual({v: rows[v] for v in (8, 9, 10)}, {8: True, 9: True, 10: True}, 'a deleted registration is written again')
            self.assertEqual({v: rows[v] for v in (1, 5, 11, 12)}, {1: False, 5: False, 11: False, 12: False}, 'a registration that existed keeps its date')
            for index in ('memory_jobs_failed_code', 'memory_jobs_claim'):
                self.assertIsNotNone(c.execute("SELECT to_regclass(%s)", ('memory.' + index,)).fetchone()[0])

    def test_every_section_is_a_no_op_on_a_migrated_database_and_the_measure_sees_it_when_it_is_not(self):
        """Behind its guard a section takes no strong lock on any table (the earlier `ADD COLUMN IF NOT EXISTS` of versions 2 and 3 live outside the sections and are not
        measured here). Control: the same sections without their guard DO, so the measurement can fail."""
        Store(self.dsn).migrate()
        for tag in section_tags():  # every section of schema.sql, as the file has them
            held = section_table_locks(self.psycopg, self.dsn, tag)
            self.assertEqual({table: modes & STRONG for table, modes in held.items() if modes & STRONG}, {}, tag)
            unguarded = section_table_locks(self.psycopg, self.dsn, tag, guarded=False)
            if tag == 'loginattemptdigests':
                # The data-only migration takes the ordinary UPDATE lock when it runs.
                self.assertNotIn('login_attempts', held)
                self.assertIn('RowExclusiveLock', unguarded.get('login_attempts', set()), unguarded)
            else:
                self.assertTrue(any(modes & STRONG for modes in unguarded.values()), (tag, 'the measure must see the lock of the section without its guard', unguarded))
        for tag, table in (('pgvector', 'embeddings'), ('fts', 'documents'), ('fts', 'memory_items'), ('chunks', 'jobs')):
            self.assertIn('AccessExclusiveLock', section_table_locks(self.psycopg, self.dsn, tag, guarded=False).get(table, set()), (tag, table))
        for tag in ('jobqueue', 'failedjobs', 'queueindexes'):  # a CREATE INDEX of a table that exists blocks its writers (SHARE), `IF NOT EXISTS` or not
            self.assertIn('ShareLock', section_table_locks(self.psycopg, self.dsn, tag, guarded=False).get('jobs', set()), tag)

    def test_a_repeated_run_of_the_whole_schema_takes_no_strong_lock_on_jobs(self):
        """The manual promises that a repeated `admin migrate` does not block the writers of `memory.jobs`: the whole file, run again as `Store.migrate()` runs it (one
        transaction), holds no SHARE or stronger lock on that table before the COMMIT. `CREATE INDEX IF NOT EXISTS memory_job_queue` used to take SHARE on it."""
        Store(self.dsn).migrate()
        with self.psycopg.connect(self.dsn) as c:
            c.execute((PACKAGE / 'schema.sql').read_text(encoding='utf-8'))
            held = {row[0] for row in c.execute("SELECT l.mode FROM pg_locks l JOIN pg_class r ON r.oid=l.relation WHERE l.pid=pg_backend_pid() AND l.locktype='relation' "
                                                "AND r.relname='jobs' AND r.relnamespace='memory'::regnamespace").fetchall()}
        self.assertEqual(held & STRONG, set(), held)

    def test_a_repeated_migrate_changes_nothing_in_the_catalog(self):
        store = Store(self.dsn)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            first = catalog_snapshot(c)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(catalog_snapshot(c), first)

    def test_the_additive_check_detects_what_a_destructive_migration_would_do(self):
        store = Store(self.dsn)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            before = catalog_snapshot(c)
            c.execute('ALTER TABLE memory.jobs DROP COLUMN priority')
            c.execute('DROP INDEX memory.memory_jobs_failed_code')
            c.execute("DELETE FROM memory.schema_versions WHERE version=11")
            after = catalog_snapshot(c)
        kinds = {item[0] for item in additive_violations(before, after)}
        self.assertEqual(kinds, {'column removed', 'index removed or redefined', 'versions removed'})
        self.assertEqual(additive_violations(before, before), [])


class VectorIndexGuardTests(unittest.TestCase):
    """`migrate_vector_indexes` (Python, not a section of `schema.sql`) skips an HNSW index that already exists BEFORE it asks for the table lock: a repeated
    `admin migrate` neither rebuilds an HNSW index nor blocks the writers of `embeddings` and `embedding_chunks`."""
    ENV = {'MEMORY_VECTOR_INDEXES': 'alpha-model:3,nomic-embed-text:768'}

    def setUp(self):
        dsn = os.getenv('MEMORY_TEST_DSN')
        if not dsn:
            raise unittest.SkipTest('MEMORY_TEST_DSN must point to an isolated PostgreSQL test database')
        import psycopg
        from psycopg.conninfo import make_conninfo
        self.psycopg, self.base_dsn = psycopg, dsn
        self.name = 'hnsw_' + uuid.uuid4().hex[:12]
        with psycopg.connect(dsn, autocommit=True) as admin:
            admin.execute(f'CREATE DATABASE {self.name}')
        self.dsn = make_conninfo(dsn, dbname=self.name)
        self.addCleanup(self.drop_database)

    def drop_database(self):
        with self.psycopg.connect(self.base_dsn, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS {self.name} WITH (FORCE)')

    def vector_index_locks(self):
        """Run ONLY `migrate_vector_indexes` on the migrated database and return {table: strong lock modes} held before the COMMIT."""
        from memory_platform.store_vectors import migrate_vector_indexes
        with self.psycopg.connect(self.dsn) as c:
            migrate_vector_indexes(c)
            held = {}
            for name, mode in c.execute("SELECT r.relname, l.mode FROM pg_locks l JOIN pg_class r ON r.oid=l.relation WHERE l.pid=pg_backend_pid() AND l.locktype='relation' "
                                        "AND r.relnamespace='memory'::regnamespace AND r.relkind IN ('r','p')").fetchall():
                if mode in STRONG:
                    held.setdefault(name, set()).add(mode)
        return held

    def hnsw_identity(self):
        with self.psycopg.connect(self.dsn) as c:
            return c.execute("SELECT relname,relfilenode::text,oid::text FROM pg_class WHERE relnamespace='memory'::regnamespace AND relname LIKE '%hnsw%' ORDER BY relname").fetchall()

    def test_a_repeated_migrate_takes_no_strong_lock_and_rebuilds_no_hnsw_index(self):
        with patch.dict(os.environ, self.ENV):
            Store(self.dsn).migrate()
            first = self.hnsw_identity()
            self.assertEqual(len(first), 4, first)  # two models x (embeddings, embedding_chunks)
            Store(self.dsn).migrate()
            self.assertEqual(self.hnsw_identity(), first, 'no HNSW index was rebuilt')
            self.assertEqual(self.vector_index_locks(), {}, 'the guard asks for no table lock')

    def test_the_measure_sees_the_lock_when_an_index_is_missing_and_only_that_one_is_built(self):
        """Control: with one index gone the same call takes SHARE on its table (the measure can fail) and builds that index alone."""
        with patch.dict(os.environ, self.ENV):
            Store(self.dsn).migrate()
            first = self.hnsw_identity()
            with self.psycopg.connect(self.dsn) as c:
                lost = c.execute("SELECT indexname FROM pg_indexes WHERE schemaname='memory' AND tablename='embedding_chunks' AND indexname LIKE 'memory_chunk_hnsw_%' ORDER BY 1 LIMIT 1").fetchone()[0]
                c.execute(f'DROP INDEX memory.{lost}')
            held = self.vector_index_locks()
            self.assertIn('ShareLock', held.get('embedding_chunks', set()))
            self.assertNotIn('embeddings', held, 'the indexes that exist do not lock their table')
            after = {row[0]: row[1:] for row in self.hnsw_identity()}
            self.assertEqual(set(after), {row[0] for row in first})
            self.assertEqual({k: v for k, v in after.items() if k != lost}, {row[0]: row[1:] for row in first if row[0] != lost}, 'the others were not rebuilt')


class AccessSchemaTests(unittest.TestCase):
    """Schema version 13 (CA-10, DC-6): the columns and indexes of the three milestones of the access-control initiative, added at once to a database that comes from release 0.4.1."""
    API_KEYS = {'last_used_at': ('timestamp with time zone', 'YES', None), 'replaced_by': ('text', 'YES', None), 'limits': ('jsonb', 'YES', None),
                'write_quota_day': ('date', 'YES', None), 'write_quota_used': ('integer', 'NO', '0')}
    WEB_SESSIONS = {'created_at': ('timestamp with time zone', 'YES', 'clock_timestamp()'), 'client_ip': ('text', 'YES', None)}
    INDEXES = {('login_attempts', 'login_attempt_ip_time'): '(client_ip, happened_at)', ('web_sessions', 'web_session_actor'): '(actor_id) WHERE (revoked_at IS NULL)'}

    def setUp(self):
        dsn = os.getenv('MEMORY_TEST_DSN')
        if not dsn:
            raise unittest.SkipTest('MEMORY_TEST_DSN must point to an isolated PostgreSQL test database')
        import psycopg
        from psycopg.conninfo import make_conninfo
        self.psycopg, self.base_dsn = psycopg, dsn
        self.name = 'acc_' + uuid.uuid4().hex[:12]
        with psycopg.connect(dsn, autocommit=True) as admin:
            admin.execute(f'CREATE DATABASE {self.name}')
        self.dsn = make_conninfo(dsn, dbname=self.name)
        self.addCleanup(self.drop_database)

    def drop_database(self):
        with self.psycopg.connect(self.base_dsn, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS {self.name} WITH (FORCE)')

    def columns(self, c, table):
        return {name: (kind, nullable, default) for name, kind, nullable, default in c.execute(
            "SELECT column_name,data_type,is_nullable,column_default FROM information_schema.columns WHERE table_schema='memory' AND table_name=%s", (table,)).fetchall()}

    def tables(self, c):
        return {row[0] for row in c.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='memory'").fetchall()}

    def seed_release_041(self):
        """A database as release 0.4.1 left it (SCHEMA_V12, frozen) with a user, a project, a grant, a key without expiry and a session."""
        from memory_platform.agent_store import migrate_agent_schema
        from memory_platform.auth import token_hash
        from memory_platform.passwords import EXTERNAL_PASSWORD_HASH
        from memory_platform.corpus_answers import migrate_corpus_answers
        from memory_platform.extended_store import migrate_extended_schema
        from memory_platform.store_vectors import migrate_vector_indexes
        with self.psycopg.connect(self.dsn) as c:
            c.execute(SCHEMA_V12)
            migrate_vector_indexes(c)
            migrate_agent_schema(c)
            migrate_extended_schema(c)
            migrate_corpus_answers(c)
            for table in ('agent_work_lists', 'team_work_lists'):  # the current stores add `archived_at` (version 16); release 0.4.1 did not have it
                c.execute(f'ALTER TABLE memory.{table} DROP COLUMN IF EXISTS archived_at')
            for table, names in (('api_keys', self.API_KEYS), ('web_sessions', self.WEB_SESSIONS)):
                self.assertEqual(set(names) & set(self.columns(c, table)), set(), 'the fixture must be the previous release')
            c.execute("INSERT INTO memory.projects(id,title) VALUES('p1','Project 1')")
            c.execute("INSERT INTO memory.actors(id,username,password_hash) VALUES('u1','ana',%s)", (EXTERNAL_PASSWORD_HASH,))
            c.execute("INSERT INTO memory.project_grants VALUES('u1','p1','read')")
            c.execute("INSERT INTO memory.api_keys(id,actor_id,name,token_hash,prefix,project_ids,scopes) VALUES('k1','u1','old',%s,'mp_old',%s::jsonb,%s::jsonb)", (token_hash('mp_old-key'), '["p1"]', '["read"]'))
            c.execute("INSERT INTO memory.web_sessions(id,actor_id,token_hash,csrf_hash,expires_at) VALUES('s1','u1',%s,%s,clock_timestamp()+interval '1 hour')", (token_hash('old-session'), token_hash('csrf')))

    def test_login_digest_migration_preserves_rows_and_password_change_buckets(self):
        import hashlib

        self.seed_release_041()
        username = 'mp_' + 'F' * 43
        # The old name can already resemble a digest. It must still be hashed once.
        digest_like_name = 'h1:' + 'f' * 64
        reserved = 'password-change:'.ljust(128, ':') + ':u1'  # what 0.5.0 wrote
        with self.psycopg.connect(self.dsn) as c:
            for name in (username, digest_like_name, 'x' * 128, reserved):
                c.execute('INSERT INTO memory.login_attempts(username,client_ip) VALUES(%s,%s)', (name, '192.0.2.9'))
            before = c.execute(
                'SELECT id, username, client_ip, happened_at FROM memory.login_attempts ORDER BY id',
            ).fetchall()
        store = Store(self.dsn)
        for _ in range(2):
            store.migrate()
            with self.psycopg.connect(self.dsn) as c:
                after = c.execute(
                    'SELECT id, username, client_ip, happened_at FROM memory.login_attempts ORDER BY id',
                ).fetchall()
            self.assertEqual(after, [
                (row_id, name if name == reserved else 'h1:' + hashlib.sha256(name.encode()).hexdigest(), ip, time)
                for row_id, name, ip, time in before
            ])

    def test_upgrade_from_release_041_keeps_users_sessions_and_keys_valid(self):
        from memory_platform.app import create_app
        from memory_platform.auth import Auth
        from memory_platform.config import Settings
        from memory_platform.tests.chain_harness import ChainClient
        from memory_platform.tests.test_identity_guide import health
        self.seed_release_041()
        store = Store(self.dsn)
        with self.psycopg.connect(self.dsn) as c:
            before = catalog_snapshot(c)
            tables_before = self.tables(c)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            after = catalog_snapshot(c)
            self.assertEqual(additive_violations(before, after), [])
            self.assertEqual(self.tables(c), tables_before | self.V16_TABLES | set(self.V22_COLUMNS) | set(self.V23_COLUMNS), 'versions 13 to 15 create no table; version 16 creates exactly the six of DC-05, version 22 its two and version 23 its two')
            assert_contiguous_versions(self, c, 18)
            self.assertEqual(c.execute('SELECT count(*) FROM memory.schema_versions WHERE version=13').fetchone()[0], 1)
            key = c.execute("SELECT expires_at,last_used_at,replaced_by,limits,write_quota_day,write_quota_used FROM memory.api_keys WHERE id='k1'").fetchone()
            self.assertEqual(key, (None, None, None, None, None, 0), 'an old key keeps "no expiry" and has no use, successor, limits or quota')
            self.assertEqual(c.execute("SELECT kind,client_id,client_name,resource,grant_id FROM memory.api_keys WHERE id='k1'").fetchone(), ('legacy', None, None, None, None))
            self.assertEqual(c.execute("SELECT owner_actor_id,personal FROM memory.projects WHERE id='p1'").fetchone(), (None, False), 'a project of 0.4.2 has no owner')
            session = c.execute("SELECT client_ip,created_at IS NOT NULL FROM memory.web_sessions WHERE id='s1'").fetchone()
            self.assertEqual(session, (None, True))
        auth = Auth(store)
        self.assertEqual(auth.authenticate_bearer('mp_old-key')['id'], 'u1')
        self.assertEqual(auth.authenticate_session('old-session')['id'], 'u1')
        self.assertEqual(sign_in(auth, 'ana', '192.0.2.9')['actor']['id'], 'u1')
        # A pre-13 client can still send exactly the same Bearer through the separate MCP service.
        with ChainClient(create_app(Settings(self.dsn, mount_mcp=False), store=store)) as api:
            health(self, api, {'Authorization': 'Bearer mp_old-key'}, 'p1')

    def test_ca44_a_key_of_that_release_goes_on_as_a_legacy_one_until_the_operator_ends_them(self):
        """CA-44, with the seeded data: listed as `legacy`, it enters, it may be changed for a token of a CI, and `revoke-legacy-keys` ends it."""
        from memory_platform.auth import Auth
        from memory_platform.errors import Unauthorized
        from memory_platform.tests.accounts import sign_in
        self.seed_release_041()
        store = Store(self.dsn)
        store.migrate()
        auth = Auth(store)
        owner = sign_in(auth, 'ana', '192.0.2.9')['actor']
        self.assertEqual([(key['id'], key['kind'], key['owner']['username'], key['expires_at']) for key in store.list_keys(owner)], [('k1', 'legacy', 'ana', None)])
        self.assertEqual(auth.authenticate_bearer('mp_old-key')['id'], 'u1')
        self.assertEqual(store.operator_revoke_legacy_keys(dry_run=True)['keys'], [{'id': 'k1', 'name': 'old', 'owner': 'ana'}])
        with self.psycopg.connect(self.dsn) as c:
            c.execute("INSERT INTO memory.project_grants VALUES('u1','p1','admin')")
        token = store.rotate_key(owner, 'k1')['token']
        self.assertEqual((token[:4], auth.authenticate_bearer(token)['id'], auth.authenticate_bearer('mp_old-key')['id']), ('mpo_', 'u1', 'u1'))
        self.assertEqual(store.operator_revoke_legacy_keys()['keys_revoked'], 1)
        with self.assertRaises(Unauthorized):
            auth.authenticate_bearer('mp_old-key')
        self.assertEqual(auth.authenticate_bearer(token)['id'], 'u1')

    def seed_release_042(self):
        """A database as release 0.4.2 left it, updated from 0.4.1: its `schema.sql` is today's up to version 15 (only the `lock_timeout` came later). With a key that was used and expires, and one
        rotated an hour ago with a day of grace, as its `rotate_key` wrote them."""
        from memory_platform.auth import token_hash
        self.seed_release_041()
        schema, separator, _ = Path(__file__).parents[1].joinpath('schema.sql').read_text(encoding='utf-8-sig').partition('-- session-index (schema version 18)')
        self.assertTrue(separator)
        with self.psycopg.connect(self.dsn) as c:
            c.execute(schema)
            self.assertEqual(c.execute('SELECT max(version) FROM memory.schema_versions').fetchone()[0], 15, 'the fixture must be release 0.4.2')
            self.assertEqual({'kind', 'client_id', 'resource'} & set(self.columns(c, 'api_keys')), set())
            for key, expires, successor in (('dated', '30 days', None), ('rotated', '23 hours', 'successor'), ('successor', None, None)):
                c.execute("INSERT INTO memory.api_keys(id,actor_id,name,token_hash,prefix,project_ids,scopes,expires_at,replaced_by,quota_root_id,last_used_at) VALUES(%s,'u1',%s,%s,'mp_0420000',%s::jsonb,%s::jsonb,"
                          'clock_timestamp()+%s::interval,%s,%s,clock_timestamp())', (key, key, token_hash('mp_' + key), '["p1"]', '["read"]', expires, successor, 'rotated' if key == 'successor' else None))

    def test_ca44_the_keys_of_release_042_go_on_until_the_operator_ends_them(self):
        """CA-44: with their dates, and also the one in the grace of a rotation."""
        from memory_platform.auth import Auth
        from memory_platform.errors import Unauthorized
        from memory_platform.tests.accounts import sign_in
        self.seed_release_042()
        kept = 'SELECT id,expires_at,last_used_at,replaced_by,quota_root_id,scopes FROM memory.api_keys ORDER BY id'
        with self.psycopg.connect(self.dsn) as c:
            before = c.execute(kept).fetchall()
        store = Store(self.dsn)
        store.migrate()
        auth, tokens = Auth(store), ('mp_old-key', 'mp_dated', 'mp_rotated', 'mp_successor')
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(c.execute(kept).fetchall(), before)
        self.assertEqual({key['id']: key['kind'] for key in store.list_keys(sign_in(auth, 'ana', '192.0.2.9')['actor'])}, dict.fromkeys(('k1', 'dated', 'rotated', 'successor'), 'legacy'))
        self.assertEqual({auth.authenticate_bearer(token)['id'] for token in tokens}, {'u1'})
        self.assertEqual(store.operator_revoke_legacy_keys(), {'keys_revoked': 4, 'service_keys_skipped': 0})
        for token in tokens:
            with self.subTest(token=token), self.assertRaises(Unauthorized):
                auth.authenticate_bearer(token)

    def test_quota_family_migration_combines_today_once_for_an_existing_rotation_chain(self):
        from memory_platform.auth import Auth, token_hash

        self.seed_release_041()
        store = Store(self.dsn)
        schema = Path(__file__).parents[1].joinpath('schema.sql').read_text(encoding='utf-8')
        before, separator, _ = schema.partition('DO $quota_family$')
        self.assertTrue(separator)
        token = 'mp_rotation-fixture'
        with self.psycopg.connect(self.dsn) as c:
            c.execute(before)
            c.execute("UPDATE memory.api_keys SET replaced_by='k2',write_quota_used=2,write_quota_day=(now() AT TIME ZONE 'UTC')::date-1 WHERE id='k1'")
            c.execute("""INSERT INTO memory.api_keys(id,actor_id,name,token_hash,prefix,project_ids,scopes,replaced_by,write_quota_day,write_quota_used)
                         SELECT 'k2',actor_id,name,%s,prefix,project_ids,scopes,'k3',(now() AT TIME ZONE 'UTC')::date,3 FROM memory.api_keys WHERE id='k1'
                         UNION ALL
                         SELECT 'k3',actor_id,name,%s,prefix,project_ids,scopes,NULL,(now() AT TIME ZONE 'UTC')::date,70 FROM memory.api_keys WHERE id='k1'""",
                      (token_hash('mp_prior-rotation-fixture'), token_hash(token)))
            today = c.execute("SELECT (now() AT TIME ZONE 'UTC')::date").fetchone()[0]
        for _ in range(2):
            store.migrate()
            with self.psycopg.connect(self.dsn) as c:
                self.assertEqual(c.execute('SELECT id,quota_root_id,write_quota_used FROM memory.api_keys ORDER BY id').fetchall(),
                                 [('k1', None, 73), ('k2', 'k1', 3), ('k3', 'k1', 70)])
            self.assertEqual(Auth(store, record_use=False).authenticate_bearer(token)['key_quota'],
                             {'root': 'k1', 'day': today, 'used': 73})

    V16_TABLES = {'actor_identities', 'pending_links', 'invitations', 'oidc_states', 'oauth_clients', 'oauth_grants'}
    V16_COLUMNS = {
        ('api_keys', 'kind'): ('text', 'NO', "'legacy'::text"), ('api_keys', 'client_id'): ('text', 'YES', None), ('api_keys', 'client_name'): ('text', 'YES', None),
        ('api_keys', 'resource'): ('text', 'YES', None), ('api_keys', 'grant_id'): ('text', 'YES', None),
        ('projects', 'owner_actor_id'): ('text', 'YES', None), ('projects', 'personal'): ('boolean', 'NO', 'false'),
        ('agent_work_lists', 'archived_at'): ('timestamp with time zone', 'YES', None), ('team_work_lists', 'archived_at'): ('timestamp with time zone', 'YES', None)}
    V16_INDEXES = {
        ('memory_items', 'memory_items_superseded'): 'CREATE INDEX memory_items_superseded ON memory.memory_items USING btree (project_id, superseded_by) WHERE (superseded_by IS NOT NULL)',
        ('memory_items', 'memory_items_occurred'): 'CREATE INDEX memory_items_occurred ON memory.memory_items USING btree (project_id, occurred_at, id) WHERE ((NOT deleted) AND (superseded_by IS NULL))',
        ('jobs', 'jobs_created'): 'CREATE INDEX jobs_created ON memory.jobs USING btree (project_id, created_at, id)',
        ('jobs', 'jobs_state_created'): 'CREATE INDEX jobs_state_created ON memory.jobs USING btree (project_id, state, created_at, id)',
        ('projects', 'projects_owner'): 'CREATE INDEX projects_owner ON memory.projects USING btree (owner_actor_id) WHERE (owner_actor_id IS NOT NULL)'}
    V16_NEW_TABLE_COLUMNS = {
        'actor_identities': {'issuer', 'subject', 'actor_id', 'email', 'created_at', 'last_login_at'},
        'pending_links': {'id', 'actor_id', 'email', 'created_by', 'created_at', 'expires_at', 'consumed_at', 'consumed_subject', 'revoked_at'},
        'invitations': {'id', 'token_hash', 'created_by', 'email', 'grants', 'created_at', 'expires_at', 'used_at', 'used_by', 'revoked_at'},
        'oidc_states': {'id', 'state_hash', 'binding_hash', 'nonce', 'code_verifier', 'purpose', 'invitation_id', 'return_to', 'client_ip', 'created_at', 'expires_at', 'consumed_at'},
        'oauth_clients': {'client_id', 'kind', 'client_name', 'redirect_uris', 'grant_types', 'metadata', 'registered_ip', 'created_at', 'fetched_at', 'fresh_until', 'last_token_at'},
        'oauth_grants': {'id', 'flow', 'client_id', 'client_name', 'redirect_uri', 'client_state', 'code_challenge', 'resource', 'requested_scope', 'status', 'actor_id', 'project_ids', 'scopes',
                         'ttl_days', 'code_hash', 'device_code_hash', 'user_code_hash', 'interval_seconds', 'last_poll_at', 'created_at', 'expires_at', 'decided_at', 'exchanged_at', 'key_id'}}
    V16_NEW_TABLE_INDEXES = {'actor_identities_pkey', 'actor_identities_actor', 'actor_identities_email', 'pending_links_pkey', 'pending_links_open_email', 'invitations_pkey', 'invitations_token_hash_key',
                             'oidc_states_pkey', 'oidc_states_state_hash_key', 'oidc_states_expiry', 'oauth_clients_pkey', 'oauth_grants_pkey', 'oauth_grants_code_hash_key',
                             'oauth_grants_device_code_hash_key', 'oauth_grants_user_code_hash_key', 'oauth_grants_status_expiry'}

    def test_version_16_registers_once_takes_no_strong_lock_behind_its_guard_and_rebuilds_a_missing_piece(self):
        store = Store(self.dsn)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            first = catalog_snapshot(c)
            self.assertEqual(c.execute('SELECT count(*) FROM memory.schema_versions WHERE version=16').fetchone()[0], 1)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(catalog_snapshot(c), first)
        self.assertIn('owneroffers', section_tags())
        self.assertFalse(section_table_locks(self.psycopg, self.dsn, 'owneroffers').get('projects', set()) & STRONG)
        self.assertIn('identityschema', section_tags())
        held = section_table_locks(self.psycopg, self.dsn, 'identityschema')
        self.assertEqual({t: m & STRONG for t, m in held.items() if m & STRONG}, {})
        unguarded = section_table_locks(self.psycopg, self.dsn, 'identityschema', guarded=False)
        for table in ('api_keys', 'projects', 'memory_items', 'jobs'):
            self.assertTrue(unguarded.get(table, set()) & STRONG, (table, 'the measure must see the lock of the section without its guard'))
        with self.psycopg.connect(self.dsn) as c:
            c.execute('DROP INDEX memory.jobs_state_created')
            c.execute('ALTER TABLE memory.projects DROP COLUMN personal')
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            self.assertIsNotNone(c.execute("SELECT to_regclass('memory.jobs_state_created')").fetchone()[0])
            self.assertIn('personal', self.columns(c, 'projects'))
            self.assertEqual(c.execute('SELECT count(*) FROM memory.schema_versions WHERE version=16').fetchone()[0], 1)

    V18_INDEX = 'CREATE INDEX memory_items_session ON memory.memory_items USING btree (project_id, session_id, occurred_at, id) WHERE ((NOT deleted) AND (superseded_by IS NULL))'

    def test_version_18_adds_one_index_once_and_takes_no_strong_lock_behind_its_guard(self):
        store = Store(self.dsn)
        store.migrate()
        definition = "SELECT indexdef FROM pg_indexes WHERE schemaname='memory' AND indexname='memory_items_session'"
        with self.psycopg.connect(self.dsn) as c:
            first = catalog_snapshot(c)
            self.assertEqual(c.execute(definition).fetchone()[0], self.V18_INDEX)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(catalog_snapshot(c), first)
            self.assertEqual(c.execute('SELECT count(*) FROM memory.schema_versions WHERE version=18').fetchone()[0], 1)
        self.assertEqual({t: m & STRONG for t, m in section_table_locks(self.psycopg, self.dsn, 'sessionindex').items() if m & STRONG}, {})
        self.assertTrue(section_table_locks(self.psycopg, self.dsn, 'sessionindex', guarded=False).get('memory_items', set()) & STRONG, 'the measure must see the lock of the section without its guard')
        with self.psycopg.connect(self.dsn) as c:
            c.execute('DROP INDEX memory.memory_items_session')
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(c.execute(definition).fetchone()[0], self.V18_INDEX)

    V19_INDEX = ("CREATE INDEX jobs_failed_retryable ON memory.jobs USING btree (project_id, created_at, id) WHERE ((state = 'failed'::text) AND "
                 "(COALESCE(error_code, ''::text) <> ALL (ARRAY['destination_retired'::text, 'extraction_disabled'::text, 'superseded'::text])))")

    def test_version_19_adds_one_index_once_and_takes_no_strong_lock_behind_its_guard(self):
        store = Store(self.dsn)
        store.migrate()
        definition = "SELECT indexdef FROM pg_indexes WHERE schemaname='memory' AND indexname='jobs_failed_retryable'"
        with self.psycopg.connect(self.dsn) as c:
            first = catalog_snapshot(c)
            self.assertEqual(c.execute(definition).fetchone()[0], self.V19_INDEX)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(catalog_snapshot(c), first)
            self.assertEqual(c.execute('SELECT count(*) FROM memory.schema_versions WHERE version=19').fetchone()[0], 1)
        self.assertEqual({t: m & STRONG for t, m in section_table_locks(self.psycopg, self.dsn, 'retryablejobs').items() if m & STRONG}, {})
        self.assertTrue(section_table_locks(self.psycopg, self.dsn, 'retryablejobs', guarded=False).get('jobs', set()) & STRONG, 'the measure must see the lock of the section without its guard')
        with self.psycopg.connect(self.dsn) as c:
            c.execute('DROP INDEX memory.jobs_failed_retryable')
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(c.execute(definition).fetchone()[0], self.V19_INDEX)

    def test_version_20_adds_one_nullable_column_once_and_keeps_every_list(self):
        self.seed_release_041()
        with self.psycopg.connect(self.dsn) as c:
            c.execute("INSERT INTO memory.team_work_lists(project_id,name,version,canonical_hash,state,updated_by) VALUES('p1','Release',3,'h','{}'::jsonb,'u1')")
        store = Store(self.dsn)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            first = catalog_snapshot(c)
            self.assertEqual(c.execute('SELECT name,version,updated_by,updated_credential FROM memory.team_work_lists').fetchall(), [('Release', 3, 'u1', None)])
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(catalog_snapshot(c), first)
            self.assertEqual(c.execute('SELECT count(*) FROM memory.schema_versions WHERE version=20').fetchone()[0], 1)

    def test_version_21_adds_three_nullable_columns_once_and_takes_no_strong_lock_behind_its_guard(self):
        self.seed_release_041()
        store = Store(self.dsn)
        store.migrate()
        marks = "SELECT table_name,data_type,is_nullable,column_default FROM information_schema.columns WHERE table_schema='memory' AND column_name='erased_at' ORDER BY 1"
        with self.psycopg.connect(self.dsn) as c:
            first = catalog_snapshot(c)
            self.assertEqual(c.execute(marks).fetchall(), [(table, 'timestamp with time zone', 'YES', None) for table in ('documents', 'events', 'memory_items')])
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(catalog_snapshot(c), first)
            self.assertEqual(c.execute('SELECT count(*) FROM memory.schema_versions WHERE version=21').fetchone()[0], 1)
        self.assertEqual({t: m & STRONG for t, m in section_table_locks(self.psycopg, self.dsn, 'erasedmarks').items() if m & STRONG}, {})
        self.assertTrue(section_table_locks(self.psycopg, self.dsn, 'erasedmarks', guarded=False).get('events', set()) & STRONG, 'the measure must see the lock of the section without its guard')
        with self.psycopg.connect(self.dsn) as c:
            c.execute('ALTER TABLE memory.documents DROP COLUMN erased_at')
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(len(c.execute(marks).fetchall()), 3)

    V22_COLUMNS = {'item_usage': {'project_id', 'item_id', 'day', 'injected', 'cited', 'opened'}, 'usage_batches': {'project_id', 'event_id', 'received_at'}}
    V22_INDEXES = {'item_usage_pkey', 'item_usage_measured', 'usage_batches_pkey'}
    V22_VALIDATED = ("CREATE INDEX memory_items_validated ON memory.memory_items USING btree (project_id, occurred_at DESC, id DESC) "
                     "WHERE ((NOT deleted) AND (superseded_by IS NULL) AND ((payload ->> 'validation_status'::text) = 'validated'::text))")

    def test_version_22_adds_two_tables_and_an_index_once_and_takes_no_strong_lock_behind_its_guard(self):
        self.seed_release_041()
        store = Store(self.dsn)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            first = catalog_snapshot(c)
            self.assertEqual({table: set(self.columns(c, table)) for table in self.V22_COLUMNS}, self.V22_COLUMNS)
            self.assertEqual(c.execute("SELECT count(*) FROM pg_constraint WHERE conrelid IN ('memory.item_usage'::regclass,'memory.usage_batches'::regclass) AND contype='f' AND confdeltype='c'").fetchone()[0], 2)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(catalog_snapshot(c), first)
            self.assertEqual(c.execute('SELECT count(*) FROM memory.schema_versions WHERE version=22').fetchone()[0], 1)
        self.assertEqual({t: m & STRONG for t, m in section_table_locks(self.psycopg, self.dsn, 'itemusage').items() if m & STRONG}, {})
        self.assertTrue(section_table_locks(self.psycopg, self.dsn, 'itemusage', guarded=False).get('item_usage', set()) & STRONG, 'the measure must see the lock of the section without its guard')
        for index in ('item_usage_measured', 'memory_items_validated'):
            with self.psycopg.connect(self.dsn) as c:
                c.execute('DROP INDEX memory.' + index)
            store.migrate()
            with self.psycopg.connect(self.dsn) as c:
                self.assertEqual(catalog_snapshot(c), first, index)

    V24_TRASH = ("CREATE INDEX memory_items_trash ON memory.memory_items USING btree (project_id, occurred_at DESC, id DESC) "
                 "WHERE (deleted AND (event_type = 'delete'::text) AND (superseded_by IS NULL) AND (version > 1) AND (NOT (payload ? 'erased'::text)))")
    V23_COLUMNS = {'review_queue': {'id', 'project_id', 'item_id', 'kind', 'status', 'created_at', 'decided_at', 'quiet_until'},
                   'review_runs': {'project_id', 'ran_at', 'duration_ms', 'proposed', 'error_code'}}
    V23_INDEXES = {'review_queue_pkey', 'review_queue_item', 'review_queue_page', 'review_runs_pkey'}
    V23_ARCHIVED = 'CREATE INDEX memory_items_archived ON memory.memory_items USING btree (project_id, occurred_at DESC, id DESC) WHERE (archived_at IS NOT NULL)'

    def test_version_23_adds_two_tables_a_column_and_its_index_once_and_takes_no_strong_lock_behind_its_guard(self):
        self.seed_release_041()
        store = Store(self.dsn)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            first = catalog_snapshot(c)
            self.assertEqual({table: set(self.columns(c, table)) for table in self.V23_COLUMNS}, self.V23_COLUMNS)
            self.assertEqual(c.execute("SELECT count(*) FROM pg_constraint WHERE conrelid IN ('memory.review_queue'::regclass,'memory.review_runs'::regclass) AND contype='f' AND confdeltype='c'").fetchone()[0], 2)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(catalog_snapshot(c), first)
        self.assertEqual({t: m & STRONG for t, m in section_table_locks(self.psycopg, self.dsn, 'reviewqueue').items() if m & STRONG}, {})
        self.assertTrue(section_table_locks(self.psycopg, self.dsn, 'reviewqueue', guarded=False).get('memory_items', set()) & STRONG, 'the measure must see the lock of the section without its guard')
        for index in ('memory_items_archived', 'review_queue_item', 'review_queue_page'):
            with self.psycopg.connect(self.dsn) as c:
                c.execute('DROP INDEX memory.' + index)
            store.migrate()
            with self.psycopg.connect(self.dsn) as c:
                self.assertEqual(catalog_snapshot(c), first, index)

    def test_a_database_at_version_19_with_data_reaches_version_20_and_keeps_every_row(self):
        store = Store(self.dsn)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:  # as version 19 left it
            c.execute('ALTER TABLE memory.team_work_lists DROP COLUMN updated_credential')
            c.execute('DELETE FROM memory.schema_versions WHERE version>=20')
            c.execute("INSERT INTO memory.actors(id,username,password_hash) VALUES('u1','ana','x')")
            c.execute("INSERT INTO memory.projects(id,title,owner_actor_id) VALUES('p1','P1','u1')")
            c.execute("INSERT INTO memory.project_grants(actor_id,project_id,permission) VALUES('u1','p1','read')")
            c.execute("INSERT INTO memory.team_work_lists(project_id,name,version,canonical_hash,state,updated_by,archived_at) VALUES"
                      "('p1','Closed',2,'h2','{\"fields\":{},\"tasks\":{}}','u1',now()),('p1','Release',3,'h3','{\"fields\":{\"status\":\"doing\"},\"tasks\":{}}','u1',NULL)")
            c.execute("INSERT INTO memory.team_work_entries(project_id,actor_id,list_name,request_id,request_hash,fields,receipt) VALUES('p1','u1','Release','r1','h','{}','{}')")
        with self.psycopg.connect(self.dsn) as c:
            assert_contiguous_versions(self, c, 19)
            before = self.full_catalog(c)
            kept = {table: c.execute(f'SELECT to_jsonb(t) FROM memory.{table} t ORDER BY 1').fetchall() for table in ('actors', 'projects', 'project_grants', 'team_work_lists', 'team_work_entries')}
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            assert_contiguous_versions(self, c, 20)
            before['columns'][('team_work_lists', 'updated_credential')] = ('jsonb', 'YES', None)
            before['versions'] = before['versions'] | set(range(20, latest_version() + 1))  # the ones after it find their pieces there and only register themselves
            self.assertEqual(self.full_catalog(c), before)
            for table, rows in kept.items():
                now = [row for (row,) in c.execute(f'SELECT to_jsonb(t) FROM memory.{table} t ORDER BY 1').fetchall()]
                if table == 'team_work_lists':
                    self.assertEqual([row.pop('updated_credential') for row in now], [None, None])
                self.assertCountEqual(now, [row for (row,) in rows], table)

    def test_a_migration_with_an_open_write_gives_up_in_seconds_leaves_nothing_and_can_be_repeated(self):
        """The first statements of `schema.sql` lock `memory_items` too (`CREATE INDEX IF NOT EXISTS`, `ADD COLUMN IF NOT EXISTS`): without a limit of their own they waited for ever."""
        store = Store(self.dsn)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:  # as version 17 left it
            c.execute("INSERT INTO memory.projects(id,title) VALUES('p1','P1')")
            c.execute("INSERT INTO memory.memory_items(project_id,id,version,canonical_hash,event_type,payload,session_id,agent_id,occurred_at,search_vector) "
                      "VALUES('p1','m1',1,'h','note','{\"title\":\"t\"}','s','a',now(),''::tsvector)")
            c.execute('DROP INDEX memory.memory_items_session')
            c.execute('DELETE FROM memory.schema_versions WHERE version=18')
        with self.psycopg.connect(self.dsn) as c:
            before = catalog_snapshot(c)
        failures = []

        def migrate():
            try:
                store.migrate()
            except Exception as failure:
                failures.append(failure)
        with self.psycopg.connect(self.dsn) as writer:
            writer.execute("UPDATE memory.memory_items SET version=1 WHERE id='m1'")
            started, attempt = time.monotonic(), threading.Thread(target=migrate)
            attempt.start()
            attempt.join(20)
            waited, gave_up = time.monotonic()-started, not attempt.is_alive()
            writer.rollback()
        attempt.join()
        self.assertTrue(gave_up, 'still waiting after %.0f s' % waited)
        self.assertEqual([type(failure).__name__ for failure in failures], ['LockNotAvailable'])
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(catalog_snapshot(c), before)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            assert_contiguous_versions(self, c, 18)

    def test_version_18_is_built_before_the_versions_that_lock_projects(self):
        """As the indexes of version 16: an upgrade over several versions never holds ACCESS EXCLUSIVE on `projects` while an index of `memory_items` is built."""
        text = (PACKAGE / 'schema.sql').read_text(encoding='utf-8')
        self.assertRegex(text, r"SET LOCAL lock_timeout = '5s';\nDO \$sessionindex\$")
        self.assertLess(text.index('ON memory.memory_items(project_id, session_id, occurred_at, id)'), text.index('ALTER TABLE memory.projects ADD COLUMN IF NOT EXISTS owner_actor_id'))

    def test_the_summary_of_a_session_reads_the_index_of_version_18(self):
        from memory_platform.routes_overview import SESSION_SQL, TOOL_CONTENT, TOOL_EVENTS
        Store(self.dsn).migrate()
        with self.psycopg.connect(self.dsn) as c:
            c.execute("INSERT INTO memory.projects(id,title) VALUES('p1','P1')")
            c.execute("INSERT INTO memory.memory_items(project_id,id,version,canonical_hash,event_type,payload,session_id,agent_id,occurred_at,search_vector) "
                      "SELECT 'p1','m'||g,1,'h','note','{\"title\":\"t\"}','s'||g%200,'a',now()-g*interval '1 minute',''::tsvector FROM generate_series(1,2000) g")
            c.execute('ANALYZE memory.memory_items')
            plan = '\n'.join(row[0] for row in c.execute('EXPLAIN '+SESSION_SQL, (list(TOOL_EVENTS), TOOL_CONTENT, 'p1', 's7', 2001)).fetchall())
        self.assertIn('memory_items_session', plan)
        self.assertNotIn('Seq Scan on memory_items', plan)

    def test_version_16_constraints_of_the_new_tables_reject_what_dc05_forbids(self):
        Store(self.dsn).migrate()
        with self.psycopg.connect(self.dsn, autocommit=True) as c:
            c.execute("INSERT INTO memory.actors(id,username,password_hash) VALUES('u1','ana','x')")
            c.execute("INSERT INTO memory.actor_identities(issuer,subject,actor_id,email) VALUES('https://accounts.google.com','s1','u1','Ana@Example.org')")
            for sql in ("INSERT INTO memory.actor_identities(issuer,subject,actor_id) VALUES('https://accounts.google.com','s1','u1')",
                        "INSERT INTO memory.oidc_states(id,state_hash,binding_hash,nonce,code_verifier,purpose,expires_at) VALUES('o1','h','b','n','v','other',now())",
                        "INSERT INTO memory.oauth_clients(client_id,kind) VALUES('c1','other')",
                        "INSERT INTO memory.oauth_grants(id,flow,client_id,status,expires_at) VALUES('g1','other','c1','pending',now())",
                        "INSERT INTO memory.oauth_grants(id,flow,client_id,status,expires_at) VALUES('g1','code','c1','other',now())",
                        "INSERT INTO memory.api_keys(id,actor_id,name,token_hash,prefix,project_ids,scopes,kind) VALUES('k9','u1','n','t9','p','[]','[]','other')"):
                with self.assertRaises(self.psycopg.errors.IntegrityError, msg=sql):
                    c.execute(sql)
            c.execute("INSERT INTO memory.oauth_grants(id,flow,client_id,expires_at) VALUES('g1','device','c1',now())")
            self.assertEqual(c.execute("SELECT status,project_ids,scopes FROM memory.oauth_grants WHERE id='g1'").fetchone(), ('pending', [], []))
            c.execute("INSERT INTO memory.pending_links(id,actor_id,email,created_by,expires_at) VALUES('l1','u1','Ana@Example.org','u1',now()+interval '1 day')")
            with self.assertRaises(self.psycopg.errors.UniqueViolation):  # one open link per address, whatever the case
                c.execute("INSERT INTO memory.pending_links(id,actor_id,email,created_by,expires_at) VALUES('l2','u1','ana@example.org','u1',now()+interval '1 day')")
            c.execute("UPDATE memory.pending_links SET revoked_at=now() WHERE id='l1'")
            c.execute("INSERT INTO memory.pending_links(id,actor_id,email,created_by,expires_at) VALUES('l2','u1','ana@example.org','u1',now()+interval '1 day')")

    INDEX_DEFINITIONS = {('login_attempts', 'login_attempt_ip_time'): 'CREATE INDEX login_attempt_ip_time ON memory.login_attempts USING btree (client_ip, happened_at)',
                         ('web_sessions', 'web_session_actor'): 'CREATE INDEX web_session_actor ON memory.web_sessions USING btree (actor_id) WHERE (revoked_at IS NULL)'}

    @staticmethod
    def full_catalog(c):
        """EVERY table of `memory`: the tables, each column with type, nullability and default, each index with its definition, each constraint with its definition, and what `catalog_snapshot` reads."""
        catalog = catalog_snapshot(c)
        catalog['tables'] = {t for (t,) in c.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='memory'").fetchall()}
        catalog['columns'] = {(t, n): (d, nullable, default) for t, n, d, nullable, default in c.execute(
            "SELECT table_name,column_name,data_type,is_nullable,column_default FROM information_schema.columns WHERE table_schema='memory'").fetchall()}
        catalog['constraints'] = {(t, n): (k, d) for t, n, k, d in c.execute(
            "SELECT conrelid::regclass::text,conname,contype::text,pg_get_constraintdef(oid) FROM pg_constraint WHERE connamespace='memory'::regnamespace").fetchall()}
        return catalog

    def test_the_upgrade_adds_exactly_what_dc6_lists_to_every_table_of_the_schema(self):
        """Check the exact catalog delta of DC-6 and the additive quota-family column.
        No other table, column, index, constraint, function, trigger or extension appears, changes or disappears, in ANY table of `memory`."""
        import copy
        self.seed_release_041()
        with self.psycopg.connect(self.dsn) as c:
            before = self.full_catalog(c)
            filenodes = dict(c.execute("SELECT relname,relfilenode FROM pg_class WHERE relnamespace='memory'::regnamespace AND relname IN ('api_keys','projects','jobs','memory_items')").fetchall())
        Store(self.dsn).migrate()
        with self.psycopg.connect(self.dsn) as c:
            after = self.full_catalog(c)
            self.assertEqual(dict(c.execute("SELECT relname,relfilenode FROM pg_class WHERE relnamespace='memory'::regnamespace AND relname IN ('api_keys','projects','jobs','memory_items')").fetchall()),
                             filenodes, 'no table is rewritten: the new columns of api_keys and projects have constant defaults')
        expected = copy.deepcopy(before)
        for table, wanted in (('api_keys', self.API_KEYS), ('web_sessions', self.WEB_SESSIONS)):
            for name, spec in wanted.items():
                self.assertNotIn((table, name), before['columns'], 'the fixture must be the previous release')
                expected['columns'][(table, name)] = spec
        for key, definition in self.INDEX_DEFINITIONS.items():
            self.assertNotIn(key, before['indexes'])
            expected['indexes'][key] = definition
        expected['columns'][('api_keys', 'quota_root_id')] = ('text', 'YES', None)
        expected['versions'] = before['versions'] | set(range(13, latest_version() + 1))  # version 14 only updates data
        for table in ('events', 'memory_items', 'documents'):
            expected['columns'][(table, 'erased_at')] = ('timestamp with time zone', 'YES', None)
        expected['columns'][('memory_items', 'archived_at')] = ('timestamp with time zone', 'YES', None)
        expected['columns'][('team_work_lists', 'updated_credential')] = ('jsonb', 'YES', None)
        expected['indexes'][('memory_items', 'memory_items_session')] = self.V18_INDEX
        expected['indexes'][('jobs', 'jobs_failed_retryable')] = self.V19_INDEX
        for column in ('offer_to', 'offer_by'):
            expected['columns'][('projects', column)] = ('text', 'YES', None)
        expected['columns'][('projects', 'offer_at')] = ('timestamp with time zone', 'YES', None)
        expected['indexes'][('projects', 'projects_offer_receiver')] = 'CREATE INDEX projects_offer_receiver ON memory.projects USING btree (offer_to) WHERE (offer_to IS NOT NULL)'
        # version 16 (DC-05): columns and indexes of existing tables, and six new tables whose columns and indexes are checked by name below
        for key, spec in self.V16_COLUMNS.items():
            self.assertNotIn(key, before['columns'], 'the fixture must be the previous release')
            expected['columns'][key] = spec
        for key, definition in self.V16_INDEXES.items():
            self.assertNotIn(key, before['indexes'])
            expected['indexes'][key] = definition
        expected['indexes'][('memory_items', 'memory_items_validated')] = self.V22_VALIDATED
        expected['indexes'][('memory_items', 'memory_items_archived')] = self.V23_ARCHIVED
        expected['indexes'][('memory_items', 'memory_items_trash')] = self.V24_TRASH
        added = {**self.V16_NEW_TABLE_COLUMNS, **self.V22_COLUMNS, **self.V23_COLUMNS}
        expected['tables'] = before['tables'] | set(added)
        new_columns = {k: v for k, v in after['columns'].items() if k[0] in added}
        new_indexes = {k: v for k, v in after['indexes'].items() if k[0] in added}
        new_constraints = {k: v for k, v in after['constraints'].items() if k[0].removeprefix('memory.') in added}
        old = copy.deepcopy(after)
        old['columns'] = {k: v for k, v in after['columns'].items() if k not in new_columns}
        old['indexes'] = {k: v for k, v in after['indexes'].items() if k not in new_indexes}
        old['constraints'] = {k: v for k, v in after['constraints'].items() if k not in new_constraints}
        for kind in expected:
            if kind != 'constraints':
                self.assertEqual(old[kind], expected[kind], kind)  # one assertion per kind so the failure names what is extra or missing
        for key, value in before['constraints'].items():
            self.assertEqual(old['constraints'].get(key), value, 'an existing constraint is not changed')
        self.assertEqual({k[1] for k in old['constraints'] if k not in before['constraints']}, {'api_keys_kind_check', 'projects_owner_actor_id_fkey', 'projects_offer_to_fkey', 'projects_offer_by_fkey'}, 'the only new constraints of old tables')
        self.assertEqual({t: {n for (tt, n) in new_columns if tt == t} for t in added}, added)
        self.assertEqual({k[1] for k in new_indexes}, self.V16_NEW_TABLE_INDEXES | self.V22_INDEXES | self.V23_INDEXES)
        self.assertFalse([k for k in after['indexes'] if k[0] == 'sessions' and k not in before['indexes']], 'T-02 did not admit the index of sessions')

    def test_the_catalog_has_exactly_the_columns_and_indexes_of_dc6(self):
        """By catalog, not by SQL text: type, nullability and default of each column, definition of each index."""
        Store(self.dsn).migrate()
        with self.psycopg.connect(self.dsn) as c:
            for table, wanted in (('api_keys', self.API_KEYS), ('web_sessions', self.WEB_SESSIONS)):
                have = self.columns(c, table)
                for name, spec in wanted.items():
                    self.assertEqual(have.get(name), spec, (table, name))
            indexes = {(t, n): d for t, n, d in c.execute("SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='memory' AND indexname IN ('login_attempt_ip_time','web_session_actor')").fetchall()}
            self.assertEqual(set(indexes), set(self.INDEXES))
            for key, tail in self.INDEXES.items():
                self.assertTrue(indexes[key].endswith(tail), (key, indexes[key]))

    def test_migrating_again_changes_nothing_and_the_section_takes_no_strong_lock(self):
        store = Store(self.dsn)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            first = catalog_snapshot(c)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(catalog_snapshot(c), first)
        self.assertIn('accessschema', section_tags())
        held = section_table_locks(self.psycopg, self.dsn, 'accessschema')
        self.assertEqual({t: m & STRONG for t, m in held.items() if m & STRONG}, {})
        unguarded = section_table_locks(self.psycopg, self.dsn, 'accessschema', guarded=False)
        self.assertIn('AccessExclusiveLock', unguarded.get('api_keys', set()), 'the measure must see the lock of the section without its guard')

    def test_a_missing_piece_is_rebuilt_without_touching_the_others(self):
        """The guard asks for every piece: a database with version 13 registered but one index and one column gone gets them back."""
        store = Store(self.dsn)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            c.execute('DROP INDEX memory.web_session_actor')
            c.execute('ALTER TABLE memory.api_keys DROP COLUMN limits')
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            self.assertIsNotNone(c.execute("SELECT to_regclass('memory.web_session_actor')").fetchone()[0])
            self.assertIn('limits', self.columns(c, 'api_keys'))
            self.assertEqual(c.execute('SELECT count(*) FROM memory.schema_versions WHERE version=13').fetchone()[0], 1)


class FailedJobsIndexTests(unittest.TestCase):
    def setUp(self):
        dsn = os.getenv('MEMORY_TEST_DSN')
        if not dsn:
            raise unittest.SkipTest('MEMORY_TEST_DSN must point to an isolated PostgreSQL test database')
        import psycopg
        from psycopg.conninfo import make_conninfo
        self.psycopg, self.base_dsn = psycopg, dsn
        self.name = 'fji_' + uuid.uuid4().hex[:12]
        with psycopg.connect(dsn, autocommit=True) as admin:
            admin.execute(f'CREATE DATABASE {self.name}')
        self.dsn = make_conninfo(dsn, dbname=self.name)
        self.addCleanup(self.drop_database)

    def drop_database(self):
        with self.psycopg.connect(self.base_dsn, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS {self.name} WITH (FORCE)')

    def test_version_11_adds_a_partial_index_on_failed_jobs_and_is_idempotent(self):
        store = Store(self.dsn)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            definition = c.execute("SELECT indexdef FROM pg_indexes WHERE schemaname='memory' AND indexname='memory_jobs_failed_code'").fetchone()[0]
            self.assertRegex(definition, r"\(destination, error_code\) WHERE \(state = 'failed'")
            self.assertEqual(c.execute('SELECT count(*) FROM memory.schema_versions WHERE version=11').fetchone()[0], 1)
            before = c.execute("SELECT relfilenode::text, oid::text FROM pg_class WHERE relname='memory_jobs_failed_code'").fetchone()
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(c.execute("SELECT relfilenode::text, oid::text FROM pg_class WHERE relname='memory_jobs_failed_code'").fetchone(), before)
            self.assertEqual(c.execute('SELECT count(*) FROM memory.schema_versions WHERE version=11').fetchone()[0], 1)

    def test_the_scrape_query_of_failed_jobs_can_use_the_index_and_only_failed_rows_are_indexed(self):
        store = Store(self.dsn)
        store.migrate()
        with self.psycopg.connect(self.dsn) as c:
            c.execute("INSERT INTO memory.projects(id,title) VALUES('p1','P1')")
            for index in range(300):
                c.execute("INSERT INTO memory.jobs(id,project_id,item_id,version,canonical_hash,resource_type,destination,operation,state,error_code) "
                          "VALUES(%s,'p1',%s,1,repeat('a',64),'item','embed','embed',%s,%s)", (f'j{index}', f'i{index}', 'failed' if index % 3 == 0 else 'succeeded', 'provider_timeout' if index % 3 == 0 else None))
            c.execute('ANALYZE memory.jobs')
            c.execute('SET LOCAL enable_seqscan = off')
            plan = '\n'.join(row[0] for row in c.execute("EXPLAIN SELECT destination, error_code, count(*) FROM memory.jobs WHERE state='failed' GROUP BY destination, error_code").fetchall())
        self.assertIn('memory_jobs_failed_code', plan)


if __name__ == '__main__':
    unittest.main()
