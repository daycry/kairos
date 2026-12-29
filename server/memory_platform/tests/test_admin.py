"""Native operator safety and full PostgreSQL backup/restore checks."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
import uuid

from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform import passwords
from memory_platform.admin import backfill_chunks, main, pg_environment, store_fingerprints, content_manifest
from memory_platform.auth import Auth, token_hash
from memory_platform.errors import Conflict, MemoryError, Unauthorized
from memory_platform.store_jobs import stored_item_vector
from memory_platform.tests import accounts
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.test_access_users import UsersFixture
from memory_platform.tests.test_store import create_core, event


@contextlib.contextmanager
def workspace():
    parent = Path(tempfile.gettempdir()).resolve()
    root = parent / ('kairos-admin-test-' + uuid.uuid4().hex)
    root.mkdir(mode=0o777)
    try:
        yield root
    finally:
        if root.resolve().parent != parent or not root.name.startswith('kairos-admin-test-'):
            raise RuntimeError('Unsafe owned test cleanup')
        shutil.rmtree(root)


class OperatorSafetyTests(unittest.TestCase):
    def setUp(self):
        self.settings = Mock(dsn='postgresql://fixture@127.0.0.1/fixture', project_maps={})

    def test_retire_requires_an_operator_and_reports_closed_errors(self):
        with patch('memory_platform.admin.Settings.from_env', return_value=self.settings), \
                patch('memory_platform.admin.Store') as store, patch('memory_platform.admin.round_trip.admin_actor') as admin, \
                patch('memory_platform.admin.retire_it_service') as retire, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            main(['kairos-it-retire', '--project', 'kairos-ci'])
            retire.assert_called_once_with(store.return_value, admin.return_value, 'kairos-ci')
            self.assertEqual(json.loads(out.getvalue())['status'], 'retired')
            retire.side_effect = ValueError('sensitive')
            with self.assertRaisesRegex(SystemExit, '^kairos_it_retire_failed$'):
                main(['kairos-it-retire', '--project', 'kairos-ci'])

    def test_it_provision_exclusive_private_file_and_closed_errors(self):
        token = 'mp_synthetic-private-value'
        def issue(store, operator, project, destination):
            destination.write(token + '\n')
            if project == 'broken':
                raise RuntimeError(token)
            return 'synthetic-expiry'

        with workspace() as root, patch('memory_platform.admin.Settings.from_env', return_value=self.settings), \
                patch('memory_platform.admin.Store'), patch('memory_platform.admin.round_trip.admin_actor'), \
                patch('memory_platform.admin.provision_it_service', side_effect=issue) as provision, \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            path = root / 'service.key'
            args = ['kairos-it-provision', '--credential-file', str(path), '--project']
            main([*args, 'kairos-ci'])
            self.assertEqual(path.read_text().strip(), token)
            if os.name != 'nt':
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(SystemExit):
                main([*args, 'kairos-ci'])
            self.assertEqual(provision.call_count, 1)
            self.assertEqual(path.read_text().strip(), token)
            path.unlink()
            with self.assertRaises(SystemExit) as failure:
                main([*args, 'broken'])
            self.assertFalse(path.exists())
            self.assertNotIn(token, out.getvalue() + err.getvalue() + str(failure.exception))

    def test_inspection_has_no_write_or_provider_side_effect(self):
        store = Mock()
        with patch('memory_platform.admin.Settings.from_env', return_value=self.settings), patch('memory_platform.admin.Store', return_value=store), patch('memory_platform.admin.inspect_store', return_value={'actors': 1}), contextlib.redirect_stdout(io.StringIO()) as output:
            main(['inspect'])
        self.assertEqual(json.loads(output.getvalue()), {'tables': {'actors': 1}})
        store.migrate.assert_not_called()
        store.bootstrap_user.assert_not_called()

    def test_backup_rejects_existing_destination_before_subprocess(self):
        with workspace() as root:
            target = root/'existing.dump'; target.write_bytes(b'original')
            with patch('memory_platform.admin.Settings.from_env', return_value=self.settings), patch('memory_platform.admin.Store'), patch('memory_platform.admin.subprocess.run') as run, contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(['backup', '--output', str(target)])
            self.assertEqual(target.read_bytes(), b'original')
            run.assert_not_called()

    def test_restore_rejects_source_database_before_subprocess(self):
        with workspace() as root:
            target = root/'target.dsn'; target.write_text(self.settings.dsn, encoding='utf-8')
            with patch('memory_platform.admin.Settings.from_env', return_value=self.settings), patch('memory_platform.admin.Store'), patch('memory_platform.admin.subprocess.run') as run, contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(['restore-check', '--backup', str(root/'unused.dump'), '--target-dsn-file', str(target)])
            run.assert_not_called()


class AdminPostgresTests(unittest.TestCase):
    def setUp(self):
        self.store, self.actor, self.project = create_core()

    def test_it_retire_removes_only_the_provisioned_project(self):
        project = 'it-' + uuid.uuid4().hex[:12]
        with workspace() as root, patch('memory_platform.admin.Settings.from_env', return_value=Mock(dsn=self.store.dsn, project_maps={})), \
                patch('memory_platform.admin.Store', return_value=self.store), contextlib.redirect_stdout(io.StringIO()):
            path = root / 'service.key'
            main(['kairos-it-provision', '--project', project, '--credential-file', str(path)])
            auth = Auth(self.store, record_use=False)
            token = path.read_text().strip()
            actor = auth.authenticate_bearer(token)
            self.store.ingest_event(actor, event(project, agent_id='kairos-it', generate=False,
                                                payload={'title': 'synthetic', 'content': 'sample', 'source': {'uri': 'fixture://kairos-it'}}))
            with self.assertRaises(SystemExit):
                main(['kairos-it-retire', '--project', self.project])
            main(['kairos-it-retire', '--project', project])
            with self.assertRaises(Unauthorized):
                auth.authenticate_bearer(token)
            with self.store.transaction() as c:
                self.assertIsNone(c.execute('SELECT id FROM memory.actors WHERE id=%s', (actor['id'],)).fetchone())
                self.assertIsNotNone(c.execute('SELECT id FROM memory.projects WHERE id=%s', (self.project,)).fetchone())
                self.assertIsNone(c.execute('SELECT id FROM memory.projects WHERE id=%s', (project,)).fetchone())
                self.assertIsNone(c.execute('SELECT item_id FROM memory.item_versions WHERE project_id=%s', (project,)).fetchone())
                self.assertIsNotNone(c.execute("SELECT id FROM memory.audit_events WHERE action='kairos-it.retired' AND project_id=%s", (project,)).fetchone())

    def test_it_retire_refuses_unrelated_observations(self):
        project = 'it-' + uuid.uuid4().hex[:12]
        with workspace() as root, patch('memory_platform.admin.Settings.from_env', return_value=Mock(dsn=self.store.dsn, project_maps={})), \
                patch('memory_platform.admin.Store', return_value=self.store), contextlib.redirect_stdout(io.StringIO()):
            path = root / 'service.key'
            main(['kairos-it-provision', '--project', project, '--credential-file', str(path)])
            receipt = self.store.ingest_event(self.actor, event(project, generate=False))
            with self.assertRaisesRegex(SystemExit, 'kairos_it_retire_failed'):
                main(['kairos-it-retire', '--project', project])
            self.assertEqual(self.store.get_event_receipt(self.actor, receipt['event_id']), receipt)
            self.assertEqual(Auth(self.store, record_use=False).authenticate_bearer(path.read_text().strip())['project_ids'], [project])

    def test_it_service_has_only_read_write_on_a_new_project_and_expires(self):
        project = 'it-' + uuid.uuid4().hex[:12]
        with workspace() as root, patch('memory_platform.admin.Settings.from_env', return_value=Mock(dsn=os.environ['MEMORY_TEST_DSN'], project_maps={})), \
                patch('memory_platform.admin.Store', return_value=self.store), contextlib.redirect_stdout(io.StringIO()) as out, \
                contextlib.redirect_stderr(io.StringIO()) as err:
            path = root / 'service.key'
            args = ['kairos-it-provision', '--credential-file', str(path), '--project']
            with self.assertRaises(SystemExit):
                main([*args, self.project])
            self.assertFalse(path.exists())
            main([*args, project])
            token = path.read_text().strip()
            self.assertTrue(token)
            self.assertNotIn(token, out.getvalue() + err.getvalue())
        auth = Auth(self.store, record_use=False)
        actor = auth.authenticate_bearer(token)
        self.assertEqual(actor['project_ids'], [project])
        self.assertEqual(sorted(actor['scopes']), ['read', 'write'])
        for permission in ('read', 'write'):
            auth.require_permission(actor, project, permission)
        with self.store.transaction() as c:
            key = c.execute("SELECT k.kind,k.expires_at-clock_timestamp() AS ttl,a.is_admin,a.password_hash "
                            "FROM memory.api_keys k JOIN memory.actors a ON a.id=k.actor_id WHERE k.token_hash=%s", (token_hash(token),)).fetchone()
            self.assertEqual(key['kind'], 'service')
            self.assertTrue(7100 < key['ttl'].total_seconds() <= 7200)
            self.assertFalse(key['is_admin'])
            self.assertEqual(key['password_hash'], passwords.SERVICE_PASSWORD_HASH)
            grants = c.execute('SELECT project_id,permission FROM memory.project_grants WHERE actor_id=%s', (actor['id'],)).fetchall()
            self.assertEqual(sorted((g['project_id'], g['permission']) for g in grants), [(project, 'read'), (project, 'write')])
            c.execute('UPDATE memory.api_keys SET expires_at=clock_timestamp() WHERE id=%s', (actor['key_id'],))
        with self.assertRaises(Unauthorized):
            auth.authenticate_bearer(token)

    def test_content_manifest_verifies_exact_hash_tags_and_detects_tampering(self):
        content = 'Fuente: "\u00c1rbol", decisi\u00f3n \U0001f333'
        document = {'document_id': str(uuid.uuid4()), 'version': 1,
                    'title': '\u00cdndice: "\u00c1rbol" \U0001f333', 'content': content,
                    'tags': ['area:despliegue', 'nota:uno,dos', '"\u00c1rbol"'],
                    'source': {'uri': 'fixture://approved', 'sha256': hashlib.sha256(content.encode()).hexdigest()},
                    'validation': {'status': 'validated', 'validated_by': 'fixture', 'evidence': ['Synthetic approval']}}
        self.store.publish_document(self.actor, self.project, document)
        import psycopg
        with patch.object(psycopg.Connection, 'cursor', autospec=True, side_effect=psycopg.Connection.cursor) as cursors:
            manifest = content_manifest(self.store)
        self.assertIn('kairos_manifest', [call.kwargs.get('name') for call in cursors.call_args_list], 'the texts come a few at a time')
        row = next(d for d in manifest['documents'] if d['id'] == document['document_id'])
        self.assertEqual(row['tags'], document['tags'])
        self.assertEqual(row['title'], document['title'])
        self.assertEqual(row['source_sha256'], document['source']['sha256'])
        self.assertNotIn('content', row)
        self.assertEqual(content_manifest(self.store)['sha256'], manifest['sha256'])
        with self.store.transaction() as c:
            c.execute("UPDATE memory.documents SET body=jsonb_set(body,'{content}','\"tampered\"') WHERE id=%s", (document['document_id'],))
        try:
            with self.assertRaises(RuntimeError):
                content_manifest(self.store)
        finally:
            with self.store.transaction() as c:
                c.execute("UPDATE memory.documents SET body=jsonb_set(body,'{content}',%s::jsonb) WHERE id=%s", (json.dumps(content), document['document_id']))

    def test_pg_dump_restore_preserves_documents_grants_versions_and_tombstones(self):
        if not shutil.which('pg_dump') or not shutil.which('pg_restore'):
            self.skipTest('PostgreSQL client tools are required')
        import psycopg
        from psycopg import sql
        from psycopg.conninfo import conninfo_to_dict, make_conninfo
        self.store.ingest_event(self.actor, event(self.project))
        self.store.create_user(self.actor, {'username': 'grant-' + uuid.uuid4().hex[:14], 'project_ids': [self.project], 'scopes': ['read']})
        content = 'An approved synthetic source.'
        document = {'document_id': str(uuid.uuid4()), 'version': 1, 'title': 'Source', 'content': content, 'tags': ['note:one,two'],
                    'source': {'uri': 'fixture://approved', 'sha256': hashlib.sha256(content.encode()).hexdigest()},
                    'validation': {'status': 'validated', 'validated_by': 'fixture', 'evidence': ['Synthetic approval']}}
        self.store.publish_document(self.actor, self.project, document)
        self.store.publish_document(self.actor, self.project, dict(document, version=2, title='Revised source'))
        self.store.delete_document(self.actor, self.project, document['document_id'], 3)
        values = conninfo_to_dict(self.store.dsn)
        target_name = 'memory_restore_' + uuid.uuid4().hex[:16]
        maintenance = make_conninfo(**dict(values, dbname='postgres'))
        target = make_conninfo(**dict(values, dbname=target_name))
        with psycopg.connect(maintenance, autocommit=True) as connection:
            connection.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(target_name)))
        try:
            with workspace() as root:
                target_file = root/'target.dsn'; target_file.write_text(target, encoding='utf-8')
                backup = root/'synthetic.dump'
                with patch.dict(os.environ, {'MEMORY_DSN': self.store.dsn, 'MEMORY_DSN_FILE': ''}), contextlib.redirect_stdout(io.StringIO()):
                    main(['backup', '--output', str(backup)])
                    with patch('subprocess.run', side_effect=subprocess.run) as commands:
                        main(['restore-check', '--backup', str(backup), '--target-dsn-file', str(target_file)])
                options = next(call.kwargs['env']['PGOPTIONS'] for call in commands.call_args_list if call.args[0][0] == 'pg_restore')
                self.assertEqual(options, '-c maintenance_work_mem=256MB -c max_parallel_maintenance_workers=0', 'the indexes of the vectors, as in the migration')
                with pg_environment(target) as environment:
                    shown = subprocess.run(['psql', '-Atc', 'SHOW maintenance_work_mem'], env=dict(environment, PGOPTIONS=options), capture_output=True, text=True, check=True).stdout
                self.assertEqual(shown.strip(), '256MB', 'with the file of the service as well')
                from memory_platform.store import Store
                self.assertEqual(store_fingerprints(self.store), store_fingerprints(Store(target)))
                with Store(target).transaction() as c:
                    self.assertGreaterEqual(c.execute("SELECT reltuples FROM pg_class WHERE oid='memory.events'::regclass").fetchone()['reltuples'], 0, 'it has statistics')
        finally:
            if not target_name.startswith('memory_restore_') or len(target_name) != 31:
                raise RuntimeError('Unsafe restore target')
            with psycopg.connect(maintenance, autocommit=True) as connection:
                connection.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(target_name)))


class BackfillChunksTests(unittest.TestCase):
    """`admin backfill-chunks`: queue `embed` jobs for current resources that have no fragments (CA-28), idempotent, resumable, bounded."""
    MODEL = 'nomic-embed-text'

    def setUp(self):
        self.store, self.actor, self.project = create_core()

    LONG = 'palabra ' * 400  # more than one fragment: such a resource needs a job; a short one is completed from its item vector

    def resource(self, kind='document', *, embedded=True, job_state='succeeded', chunks=False, deleted=False, superseded=False, text=None):
        """A resource as the previous release left it: a job and an item-level embedding, no fragments (unless `chunks`)."""
        item_id = str(uuid.uuid4())
        resource_type = 'item' if kind == 'item' else 'document'
        with self.store.transaction() as c:
            if kind == 'document':
                c.execute("INSERT INTO memory.documents(project_id,id,version,canonical_hash,body,deleted) VALUES(%s,%s,1,repeat('a',64),%s::jsonb,%s)",
                          (self.project, item_id, json.dumps({'title': 'T', 'content': self.LONG if text is None else text}), deleted))
            else:
                c.execute("""INSERT INTO memory.memory_items(project_id,id,version,canonical_hash,event_type,payload,session_id,agent_id,occurred_at,search_vector,deleted,superseded_by)
                             VALUES(%s,%s,1,repeat('a',64),'note',%s::jsonb,'s','a',clock_timestamp(),to_tsvector('simple','x'),%s,%s)""",
                          (self.project, item_id, json.dumps({'title': 'T', 'content': self.LONG if text is None else text}), deleted, 'newer' if superseded else None))
            if job_state:
                c.execute("INSERT INTO memory.jobs(id,project_id,item_id,version,canonical_hash,resource_type,destination,operation,state) VALUES(%s,%s,%s,1,repeat('a',64),%s,'embed','upsert',%s)",
                          (str(uuid.uuid4()), self.project, item_id, resource_type, job_state))
            if embedded:
                c.execute("INSERT INTO memory.embeddings(project_id,item_id,resource_type,version,canonical_hash,model,vector) VALUES(%s,%s,%s,1,repeat('a',64),%s,%s)",
                          (self.project, item_id, resource_type, self.MODEL, [1.0, 0.5]))
            if chunks:
                c.execute("INSERT INTO memory.embedding_chunks(project_id,item_id,resource_type,version,canonical_hash,model,ordinal,char_start,char_end,embedding) VALUES(%s,%s,%s,1,repeat('a',64),%s,0,0,10,'[1,0.5]'::vector)",
                          (self.project, item_id, resource_type, self.MODEL))
        return item_id

    def jobs(self, ids):
        with self.store.transaction() as c:
            return {r['item_id']: r for r in c.execute("SELECT * FROM memory.jobs WHERE project_id=%s AND item_id=ANY(%s) AND destination='embed'", (self.project, list(ids))).fetchall()}

    def run_backfill(self, **options):
        return backfill_chunks(self.store, self.MODEL, project=self.project, **options)

    def test_only_current_resources_without_fragments_are_queued_and_a_second_run_queues_none(self):
        """CA-28."""
        wanted = [self.resource('document'), self.resource('item')]
        skipped = {'has fragments': self.resource('document', chunks=True), 'deleted': self.resource('document', deleted=True),
                   'superseded item': self.resource('item', superseded=True),
                   'technical item': self.resource('item', embedded=False, job_state=None),
                   'already queued': self.resource('document', job_state='pending')}
        first = self.run_backfill()
        self.assertEqual((first['enqueued'], first['remaining']), (2, 0))
        queued = self.jobs(wanted)
        self.assertEqual({row['state'] for row in queued.values()}, {'pending'})
        untouched = self.jobs(skipped.values())
        self.assertEqual(untouched[skipped['already queued']]['state'], 'pending')
        self.assertEqual({untouched[skipped[name]]['state'] for name in ('has fragments', 'deleted', 'superseded item')}, {'succeeded'})
        self.assertNotIn(skipped['technical item'], untouched)  # never meant to be embedded: no job, no embedding, none created
        second = self.run_backfill()
        self.assertEqual((second['enqueued'], second['remaining']), (0, 0))
        self.assertEqual({row['id'] for row in self.jobs(wanted).values()}, {row['id'] for row in queued.values()})

    def test_the_run_is_bounded_and_resumable(self):
        resources = [self.resource('document') for _ in range(5)]
        first = self.run_backfill(batch=2, max_jobs=3)
        self.assertEqual((first['enqueued'], first['remaining'], first['batches']), (3, 2, 2))
        self.assertEqual(sum(row['state'] == 'pending' for row in self.jobs(resources).values()), 3)
        second = self.run_backfill(batch=2)
        self.assertEqual((second['enqueued'], second['remaining']), (2, 0))
        self.assertEqual(self.run_backfill()['enqueued'], 0)

    def test_a_failed_job_is_queued_again_with_a_fresh_attempt_budget_and_an_active_one_is_left_alone(self):
        failed, running = self.resource('document', job_state='failed'), self.resource('document', job_state='running')
        with self.store.transaction() as c:
            c.execute("UPDATE memory.jobs SET attempts=3,error_code='provider_unavailable' WHERE project_id=%s AND item_id=%s", (self.project, failed))
        before = self.jobs([failed, running])
        self.assertEqual(self.run_backfill()['enqueued'], 0)  # gap 10: a failed job is not queued again on every run...
        self.assertEqual(self.jobs([failed])[failed]['state'], 'failed')
        counted = self.run_backfill()
        self.assertEqual((counted['failed'], counted['remaining']), (1, 0))  # ...it is counted, so nobody reads it as done
        self.assertEqual(self.run_backfill(retry_failed=True)['enqueued'], 1)  # ...until the operator asks
        after = self.jobs([failed, running])
        self.assertEqual((after[failed]['state'], after[failed]['attempts'], after[failed]['error_code']), ('pending', 0, None))
        self.assertEqual(after[failed]['id'], before[failed]['id'])
        self.assertEqual(after[running]['state'], 'running')

    def test_backfill_jobs_are_queued_behind_every_live_write(self):
        """Gap 2: priority 1, also when a finished job is put back in the queue."""
        queued, again = self.resource('document'), self.resource('document', job_state='failed')
        self.assertEqual(self.run_backfill()['enqueued'], 1)
        self.assertEqual(self.run_backfill(retry_failed=True)['enqueued'], 1)
        self.assertEqual({row['priority'] for row in self.jobs([queued, again]).values()}, {1})
        self.assertEqual(self.run_backfill()['pending'], 2)

    def test_a_resource_that_is_one_fragment_with_its_item_vector_needs_no_provider_call(self):
        """Gap 6: its only fragment is the vector the previous worker already computed for exactly that text."""
        short = self.resource('document', text='texto corto')
        shorter_item = self.resource('item', text='nota corta')
        without_vector = self.resource('document', embedded=False, text='sin vector', job_state='succeeded')
        result = self.run_backfill()
        self.assertEqual((result['derived'], result['enqueued']), (2, 1))
        with self.store.transaction() as c:
            rows = c.execute("SELECT item_id,ordinal,char_start,char_end,vector_dims(embedding) AS dims FROM memory.embedding_chunks WHERE project_id=%s ORDER BY item_id", (self.project,)).fetchall()
            flags = {r['item_id']: r['chunked'] for r in c.execute('SELECT item_id,chunked FROM memory.embeddings WHERE project_id=%s', (self.project,)).fetchall()}
        self.assertEqual({r['item_id']: (r['ordinal'], r['char_start'], r['char_end'], r['dims']) for r in rows},
                         {short: (0, 0, len('T\ntexto corto'), 2), shorter_item: (0, 0, len('T\nnota corta'), 2)})
        self.assertTrue(flags[short] and flags[shorter_item])
        self.assertEqual(self.jobs([short])[short]['state'], 'succeeded')  # no new job
        self.assertEqual(self.jobs([without_vector])[without_vector]['state'], 'pending')  # no vector to derive from: the provider is needed
        self.assertEqual(self.run_backfill()['derived'], 0)

    def test_a_resource_with_an_embedding_but_no_job_record_is_queued(self):
        legacy = self.resource('document', job_state=None)
        self.assertEqual(self.run_backfill()['enqueued'], 1)
        self.assertEqual(self.jobs([legacy])[legacy]['state'], 'pending')

    def test_the_other_projects_are_not_touched(self):
        other = 'o-' + uuid.uuid4().hex[:10]
        self.store.create_project(self.actor, {'id': other, 'title': 'Other'})
        with self.store.transaction() as c:
            c.execute("INSERT INTO memory.documents(project_id,id,version,canonical_hash,body) VALUES(%s,'foreign',1,repeat('a',64),%s::jsonb)", (other, json.dumps({'title': 'T', 'content': 'x'})))
            c.execute("INSERT INTO memory.embeddings(project_id,item_id,resource_type,version,canonical_hash,model,vector) VALUES(%s,'foreign','document',1,repeat('a',64),%s,%s)", (other, self.MODEL, [1.0, 0.5]))
        self.resource('document')
        self.assertEqual(self.run_backfill()['enqueued'], 1)
        with self.store.transaction() as c:
            self.assertEqual(c.execute("SELECT count(*) AS n FROM memory.jobs WHERE project_id=%s", (other,)).fetchone()['n'], 0)

    def test_a_completed_job_takes_the_resource_out_of_the_backfill(self):
        item_id = self.resource('document')
        self.assertEqual(self.run_backfill()['enqueued'], 1)
        with self.store.transaction() as c:
            c.execute("UPDATE memory.jobs SET state='running',fence=9,lease_until=clock_timestamp()+interval '1 minute' WHERE project_id=%s AND item_id=%s", (self.project, item_id))
            job = c.execute("SELECT * FROM memory.jobs WHERE project_id=%s AND item_id=%s", (self.project, item_id)).fetchone()
        self.assertTrue(self.store.complete_job(job['id'], 9, {'vector': [1.0, 0.5], 'model': self.MODEL, 'canonical_hash': job['canonical_hash'], 'verified': True}))
        self.assertEqual(self.run_backfill()['enqueued'], 0)

    def unchunked_rows(self):
        with self.store.transaction() as c:
            return {(r['item_id'], r['version']) for r in c.execute('SELECT item_id,version FROM memory.embeddings WHERE project_id=%s AND NOT chunked', (self.project,)).fetchall()}

    def test_item_vectors_of_non_current_resources_leave_the_unchunked_index_and_none_is_deleted(self):
        """Attempt 2, gap 1: rows of old versions, deleted and superseded resources stay out of `memory_embeddings_unchunked` after the backfill."""
        live = self.resource('document')
        gone, replaced = self.resource('document', deleted=True), self.resource('item', superseded=True)
        old = self.resource('document', chunks=True)
        with self.store.transaction() as c:
            c.execute("INSERT INTO memory.embeddings(project_id,item_id,resource_type,version,canonical_hash,model,vector) VALUES(%s,%s,'document',0,repeat('b',64),%s,%s)", (self.project, old, self.MODEL, [1.0, 0.5]))
            c.execute('UPDATE memory.embeddings SET chunked=true WHERE project_id=%s AND item_id=%s AND version=1', (self.project, old))
            total = c.execute('SELECT count(*) AS n FROM memory.embeddings WHERE project_id=%s', (self.project,)).fetchone()['n']
        self.assertEqual(self.unchunked_rows(), {(live, 1), (gone, 1), (replaced, 1), (old, 0)})
        result = self.run_backfill(batch=1)  # batch 1: the key order is walked across several transactions
        self.assertEqual(result['stale_marked'], 3)
        self.assertEqual(self.unchunked_rows(), {(live, 1)})  # only live work is left in the partial index
        with self.store.transaction() as c:
            self.assertEqual(c.execute('SELECT count(*) AS n FROM memory.embeddings WHERE project_id=%s', (self.project,)).fetchone()['n'], total)
        self.assertEqual(self.run_backfill()['stale_marked'], 0)

    def test_completing_a_job_flags_the_item_vectors_of_older_versions(self):
        """Attempt 2, gap 1: a resource updated before its backfill must not leave its old version in the unchunked index."""
        item_id = self.resource('document', job_state='pending')  # no backfill run here: only complete_job may flag the old version
        with self.store.transaction() as c:
            c.execute("INSERT INTO memory.embeddings(project_id,item_id,resource_type,version,canonical_hash,model,vector) VALUES(%s,%s,'document',0,repeat('b',64),%s,%s)", (self.project, item_id, self.MODEL, [1.0, 0.5]))
        self.assertEqual(self.unchunked_rows(), {(item_id, 0), (item_id, 1)})
        with self.store.transaction() as c:
            c.execute("UPDATE memory.jobs SET state='running',fence=9,lease_until=clock_timestamp()+interval '1 minute' WHERE project_id=%s AND item_id=%s", (self.project, item_id))
            job = c.execute("SELECT * FROM memory.jobs WHERE project_id=%s AND item_id=%s", (self.project, item_id)).fetchone()
            before = c.execute('SELECT created_at,embedding::text AS e FROM memory.embeddings WHERE project_id=%s AND item_id=%s AND version=1', (self.project, item_id)).fetchone()
        self.assertTrue(self.store.complete_job(job['id'], 9, {'vector': [1.0, 0.5], 'model': self.MODEL, 'canonical_hash': job['canonical_hash'], 'verified': True}))
        self.assertEqual(self.unchunked_rows(), set())
        with self.store.transaction() as c:
            after = c.execute('SELECT created_at,embedding::text AS e FROM memory.embeddings WHERE project_id=%s AND item_id=%s AND version=1', (self.project, item_id)).fetchone()
        self.assertEqual(after, before)  # gap 3: an identical item vector is not rewritten (not even its timestamp)
        self.assertEqual(stored_item_vector(self.store, self.project, item_id, 'document', 1, 'a' * 64, self.MODEL), [1.0, 0.5])
        self.assertIsNone(stored_item_vector(self.store, self.project, item_id, 'document', 1, 'b' * 64, self.MODEL))

    def test_item_vectors_missing_their_pgvector_column_are_filled_in_batches(self):
        item_id = self.resource('document')
        with self.store.transaction() as c:
            c.execute('ALTER TABLE memory.embeddings DISABLE TRIGGER embedding_sync')
            try:
                c.execute('UPDATE memory.embeddings SET embedding=NULL WHERE project_id=%s AND item_id=%s', (self.project, item_id))
            finally:
                c.execute('ALTER TABLE memory.embeddings ENABLE TRIGGER embedding_sync')
        filled = self.run_backfill(batch=1)['embedding_filled']
        self.assertGreaterEqual(filled, 1)  # the whole table is filled: other fixtures of the shared test database may also be pending
        with self.store.transaction() as c:
            self.assertEqual(c.execute('SELECT vector_dims(embedding) AS n FROM memory.embeddings WHERE project_id=%s AND item_id=%s', (self.project, item_id)).fetchone()['n'], 2)
        self.assertEqual(self.run_backfill()['embedding_filled'], 0)

    def test_the_command_prints_counts_only(self):
        settings = Mock(dsn='postgresql://fixture@127.0.0.1/fixture', project_maps={}, embedding_model=self.MODEL)
        store = Mock()
        result = {'enqueued': 3, 'remaining': 0, 'batches': 1, 'embedding_filled': 0}
        with patch('memory_platform.admin.Settings.from_env', return_value=settings), patch('memory_platform.admin.Store', return_value=store), \
                patch('memory_platform.admin.backfill_chunks', return_value=result) as run, contextlib.redirect_stdout(io.StringIO()) as output:
            main(['backfill-chunks', '--batch', '50', '--max-jobs', '1000'])
        self.assertEqual(json.loads(output.getvalue()), dict(result, status='backfilled'))
        run.assert_called_once_with(store, self.MODEL, batch=50, max_jobs=1000, project=None, retry_failed=False)
        self.assertNotIn('postgresql://', output.getvalue())

    def test_the_command_runs_end_to_end_against_the_database_and_a_second_run_queues_none(self):
        item_id = self.resource('document')
        outputs = []
        for _ in range(2):
            with patch.dict(os.environ, {'MEMORY_DSN': self.store.dsn, 'MEMORY_DSN_FILE': ''}), contextlib.redirect_stdout(io.StringIO()) as output:
                main(['backfill-chunks', '--project', self.project, '--batch', '10'])
            outputs.append(json.loads(output.getvalue()))
        self.assertEqual([(o['status'], o['enqueued'], o['remaining']) for o in outputs], [('backfilled', 1, 0), ('backfilled', 0, 0)])
        self.assertEqual(self.jobs([item_id])[item_id]['state'], 'pending')

    def test_a_disabled_embedding_service_queues_nothing_and_says_so(self):
        settings = Mock(dsn='postgresql://fixture@127.0.0.1/fixture', project_maps={}, embedding_model=self.MODEL, embed_enabled=False)
        with patch('memory_platform.admin.Settings.from_env', return_value=settings), patch('memory_platform.admin.Store'),                 patch('memory_platform.admin.backfill_chunks') as run, contextlib.redirect_stdout(io.StringIO()) as output:
            main(['backfill-chunks'])
        run.assert_not_called()
        self.assertEqual(json.loads(output.getvalue()), {'status': 'skipped', 'reason': 'embeddings_disabled', 'enqueued': 0})


class DisableUserCommandTests(accounts.Fixture):
    """CA-03 (T-13): `admin disable-user` and `admin enable-user` on the writer of the store (DC-10): the same effect and audit as `PATCH /v1/users/{id}`, no SQL of their own."""

    def run_command(self, command, username='ana'):
        settings = Mock(dsn=self.dsn, project_maps={})
        out, err = io.StringIO(), io.StringIO()
        with patch('memory_platform.admin.Settings.from_env', return_value=settings), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                main([command, '--username', username])
                status = 0
            except SystemExit as exit:
                status = exit.code
        return status, out.getvalue(), err.getvalue()

    def events(self):
        with self.psycopg.connect(self.dsn) as c:
            return c.execute("SELECT action,actor_id,resource_id FROM memory.audit_events WHERE action LIKE 'user.%abled' ORDER BY id").fetchall()

    def test_disable_closes_the_sessions_and_the_keys_and_enable_brings_back_only_the_keys(self):
        from memory_platform.auth import Auth
        auth = Auth(self.store, ['https://memory.example'])
        self.store.create_user(self.admin, {'username': 'kim', 'project_ids': ['p1'], 'scopes': ['read', 'admin']})
        session = sign_in(auth, 'kim', '192.0.2.30')
        token = self.store.create_key(session['actor'], {'name': 'k', 'project_ids': ['p1'], 'scopes': ['read']})['token']
        status, out, err = self.run_command('disable-user', 'kim')
        self.assertEqual(status, 0, err)
        result = json.loads(out)
        self.assertEqual((result['status'], result['username'], result['disabled'], result['sessions_revoked']), ('user_disabled', 'kim', True, 1))
        for check in (lambda: auth.authenticate_session(session['session_token']), lambda: auth.authenticate_bearer(token), lambda: sign_in(auth, 'kim', '192.0.2.31')):
            with self.assertRaises(MemoryError) as refused:
                check()
            self.assertEqual(refused.exception.status_code, 401)
        status, out, err = self.run_command('enable-user', 'kim')
        self.assertEqual(status, 0, err)
        self.assertEqual((json.loads(out)['status'], json.loads(out)['disabled']), ('user_enabled', False))
        self.assertEqual(auth.authenticate_bearer(token)['username'], 'kim', 'the key comes back')
        with self.assertRaises(MemoryError):
            auth.authenticate_session(session['session_token'])
        kim = sign_in(auth, 'kim', '192.0.2.32')['actor']['id']
        self.assertEqual(self.events(), [('user.disabled', None, kim), ('user.enabled', None, kim)], 'the same events as the route, with no actor (the operator is not an actor of the service)')

    def test_the_last_active_administrator_and_an_unknown_user_exit_non_zero_and_change_nothing(self):
        status, out, err = self.run_command('disable-user', 'root-user')
        self.assertNotEqual(status, 0)
        self.assertEqual(status, 'disable_user_failed: conflict')
        self.assertEqual(out, '')
        status, _, _ = self.run_command('enable-user', 'nobody')
        self.assertEqual(status, 'enable_user_failed: not_found')
        self.assertEqual(self.events(), [])

    def test_the_operator_may_disable_any_user_also_an_administrator_that_is_not_the_last(self):
        with self.psycopg.connect(self.dsn) as c:
            c.execute("UPDATE memory.actors SET is_admin=true WHERE username='ana'")
        self.assertEqual(self.run_command('disable-user', 'root-user')[0], 0, 'the operator is no actor: «never oneself» does not apply to it')

    def test_admin_py_has_no_sql_of_its_own_for_them(self):
        import ast
        source = (Path(__file__).parents[1] / 'admin.py').read_text(encoding='utf-8')
        branch = next(node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.If) and 'disable-user' in ast.dump(node.test))
        body = [node for statement in branch.body for node in ast.walk(statement)]
        for node in body:
            self.assertFalse(isinstance(node, ast.Call) and getattr(node.func, 'attr', '') == 'execute', 'the branch runs SQL itself')
            self.assertFalse(isinstance(node, ast.Constant) and isinstance(node.value, str) and 'memory.' in node.value, 'the branch names a table')
        self.assertTrue(any(isinstance(n, ast.Attribute) and n.attr == 'operator_set_disabled' for n in body), 'it calls the writer of the store')


class IdentityCommandTests(accounts.Fixture):
    """CA-26 (T-48): the commands of the operator on the Google accounts, the role and the keys of a user. `root-user` is the only administrator."""

    def run_command(self, *argv, invite_ttl=259200):
        settings = Mock(dsn=self.dsn, project_maps={}, invite_ttl=invite_ttl)
        out = io.StringIO()
        with patch('memory_platform.admin.Settings.from_env', return_value=settings), contextlib.redirect_stdout(out):
            try:
                main(list(argv))
            except SystemExit as exit:
                self.assertEqual(out.getvalue(), '')
                return exit.code
        return json.loads(out.getvalue())

    def sql(self, query, *args):
        with self.psycopg.connect(self.dsn) as c:
            cursor = c.execute(query, args)
            return cursor.fetchall() if cursor.description else None

    def google(self, sub, email):
        return self.auth.google_login({'sub': sub, 'email': email}, '192.0.2.9')

    def content(self):
        return [self.sql(f'SELECT jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text) FROM memory.{table} t') for table in ('actors', 'actor_identities', 'pending_links', 'web_sessions', 'api_keys', 'audit_events')]

    def events(self):
        self.assertEqual(self.sql("SELECT count(*) FROM memory.audit_events WHERE actor_id IS NOT NULL AND (action LIKE 'user.admin%%' OR action LIKE 'identity.un%%')"), [(0,)], 'the operator is no actor')
        return [row[0] for row in self.sql("SELECT action FROM memory.audit_events WHERE action LIKE 'identit%%' OR action LIKE 'user.admin%%' OR action='keys.revoked' ORDER BY id")]

    def test_link_lets_the_account_enter_once_and_says_no_secret(self):
        made = self.run_command('link-identity', '--username', 'ana', '--email', 'Ana@Example.com', invite_ttl=3600)
        self.assertEqual({k: made[k] for k in ('status', 'username', 'email')}, {'status': 'identity_link_pending', 'username': 'ana', 'email': 'ana@example.com'})
        self.assertEqual(set(made), {'status', 'username', 'email', 'expires_at'})
        self.assertAlmostEqual(float(self.sql('SELECT extract(epoch FROM expires_at-created_at) FROM memory.pending_links')[0][0]), 3600, delta=2)
        self.assertTrue(self.google('ana-google', 'ana@example.com'))
        self.assertIsNone(self.google('second', 'ana@example.com'), 'it is spent')
        self.assertEqual(self.events(), ['identity.link_promised', 'identity.linked'])

    def test_a_new_link_replaces_the_one_of_the_address_and_the_ones_of_the_user(self):
        self.run_command('link-identity', '--username', 'ana', '--email', 'mistyped@example.com')
        self.run_command('link-identity', '--username', 'ana', '--email', 'shared@example.com')
        self.assertIsNone(self.google('stranger', 'mistyped@example.com'))
        self.run_command('link-identity', '--username', 'root-user', '--email', 'shared@example.com')
        token = self.google('someone', 'shared@example.com')
        self.assertEqual(self.auth.authenticate_session(token)['username'], 'root-user', 'the last order of the operator')
        self.assertEqual(self.sql('SELECT count(*) FROM memory.pending_links WHERE consumed_at IS NULL AND revoked_at IS NULL'), [(0,)])

    def test_two_orders_for_one_address_at_once_leave_one_link(self):
        order = lambda username: lambda: self.store.operator_link_identity(username, 'shared@example.com')['username']
        with self.psycopg.connect(self.dsn, autocommit=True) as self.observer:
            self.someone_waits_for_a_lock = lambda: UsersFixture.someone_waits_for_a_lock(self)
            out = UsersFixture.run_held(self, order('ana'), order('root-user'), self.store, '_access_changed')
        self.assertEqual(out, (True, 'ana', 'root-user'))
        self.assertEqual(self.sql('SELECT a.username FROM memory.pending_links l JOIN memory.actors a ON a.id=l.actor_id WHERE l.consumed_at IS NULL AND l.revoked_at IS NULL'), [('root-user',)], 'the last order')

    def test_what_is_refused_changes_nothing(self):
        self.sql("INSERT INTO memory.actors(id,username,password_hash,disabled) VALUES('off','off','!external',true)")
        sign_in(self.auth, 'root-user')
        before = self.content()
        for argv, message in ((['link-identity', '--username', 'nobody', '--email', 'a@example.com'], 'link_identity_failed: not_found'),
                              (['link-identity', '--username', 'off', '--email', 'a@example.com'], 'link_identity_failed: conflict'),
                              (['link-identity', '--username', 'ana', '--email', 'ana'], 'link_identity_failed: invalid_email'),
                              (['link-identity', '--username', 'ana', '--email', '\u212aim@example.com'], 'link_identity_failed: invalid_email'),
                              (['set-admin', '--username', 'nobody'], 'set_admin_failed: not_found'), (['set-admin', '--username', 'root-user', '--off'], 'set_admin_failed: conflict'),
                              (['unlink-identity', '--username', 'root-user', '--all'], 'unlink_identity_failed: conflict'),
                              (['unlink-identity', '--username', 'ana', '--all'], 'unlink_identity_failed: not_found'),
                              (['revoke-keys', '--username', 'nobody'], 'revoke_keys_failed: not_found'), (['list-identities', '--username', 'nobody'], 'list_identities_failed: not_found')):
            with self.subTest(argv):
                self.assertEqual(self.run_command(*argv), message)
        self.assertEqual(self.content(), before)

    def test_the_last_administrator_that_can_enter_keeps_the_role_and_an_identity(self):
        sign_in(self.auth, 'root-user')
        self.run_command('set-admin', '--username', 'ana')
        for argv in (['set-admin', '--username', 'root-user', '--off'], ['unlink-identity', '--username', 'root-user', '--all']):
            self.assertRegex(self.run_command(*argv), 'conflict$', 'ana administers but has no account of Google to enter with')
        sign_in(self.auth, 'ana')
        self.sql("UPDATE memory.actors SET disabled=true WHERE username='ana'")
        self.assertRegex(self.run_command('set-admin', '--username', 'root-user', '--off'), 'conflict$', 'nor a disabled one')
        self.sql("UPDATE memory.actors SET disabled=false WHERE username='ana'")
        self.assertEqual(self.run_command('set-admin', '--username', 'root-user', '--off'), {'status': 'admin_set', 'username': 'root-user', 'administrator': False})
        self.assertEqual(self.run_command('set-admin', '--username', 'root-user', '--off')['administrator'], False, 'again: nothing to do')
        self.assertEqual(self.events(), ['user.admin_granted', 'user.admin_withdrawn'])

    def test_disabling_keeps_an_administrator_that_can_enter(self):
        """T-50 (M-3)."""
        sign_in(self.auth, 'root-user')
        self.run_command('set-admin', '--username', 'ana')
        self.assertEqual(self.run_command('disable-user', '--username', 'root-user'), 'disable_user_failed: conflict', 'ana has no account of Google to enter with')
        sign_in(self.auth, 'ana')
        self.assertEqual(self.run_command('disable-user', '--username', 'root-user')['disabled'], True)

    def test_the_role_takes_effect_on_the_next_request(self):
        actor = sign_in(self.auth, 'ana')['actor']
        self.run_command('set-admin', '--username', 'ana')
        self.assertTrue(self.store.list_users(actor))
        sign_in(self.auth, 'root-user')
        self.run_command('set-admin', '--username', 'ana', '--off')
        with self.assertRaises(MemoryError) as refused:
            self.store.list_users(actor)
        self.assertEqual(refused.exception.status_code, 403)

    def test_unlink_closes_the_sessions_and_the_pending_links(self):
        self.run_command('link-identity', '--username', 'root-user', '--email', 'new@example.com')
        old, new = sign_in(self.auth, 'root-user')['session_token'], self.google('new', 'new@example.com')
        self.run_command('link-identity', '--username', 'root-user', '--email', 'third@example.com')
        self.sql("UPDATE memory.actor_identities SET email='old@example.com' WHERE subject='subject-of-root-user'")
        self.assertEqual(self.run_command('unlink-identity', '--username', 'root-user', '--email', 'OLD@example.com'),
                         {'status': 'identity_unlinked', 'username': 'root-user', 'identities_removed': 1, 'links_revoked': 0, 'sessions_revoked': 2}, 'the administrator keeps the new one')
        for token in (old, new):
            with self.assertRaises(MemoryError):
                self.auth.authenticate_session(token)
        self.assertIsNone(self.google('subject-of-root-user', 'old@example.com'))
        self.assertTrue(self.google('new', 'new@example.com'))
        self.assertRegex(self.run_command('unlink-identity', '--username', 'root-user', '--email', 'new@example.com'), 'conflict$')
        self.assertEqual(self.run_command('unlink-identity', '--username', 'root-user', '--email', 'third@example.com')['links_revoked'], 1)
        self.assertIsNone(self.google('third', 'third@example.com'))

    def test_two_administrators_do_not_lose_the_way_in_at_once(self):
        for name in ('root-user', 'ana'):
            sign_in(self.auth, name)
        self.run_command('set-admin', '--username', 'ana')
        with self.psycopg.connect(self.dsn, autocommit=True) as self.observer:
            self.someone_waits_for_a_lock = lambda: UsersFixture.someone_waits_for_a_lock(self)
            waited, first, second = UsersFixture.run_held(self, lambda: self.store.operator_set_admin('ana', False), lambda: self.store.operator_unlink_identities('root-user'), self.store, '_access_changed')
        self.assertEqual((waited, first['administrator'], type(second)), (True, False, Conflict))

    def test_list_shows_who_can_enter_without_the_subject(self):
        sign_in(self.auth, 'root-user')
        self.run_command('link-identity', '--username', 'ana', '--email', 'ana@example.com')
        listed = self.run_command('list-identities')
        self.assertNotIn('subject-of', json.dumps(listed))
        ana, root = listed['users']
        self.assertEqual((ana['username'], ana['identities'], [p['email'] for p in ana['pending']]), ('ana', [], ['ana@example.com']))
        self.assertEqual((root['username'], root['administrator'], root['disabled'], len(root['identities']), root['pending']), ('root-user', True, False, 1, []))
        self.assertEqual([u['username'] for u in self.run_command('list-identities', '--username', 'ana')['users']], ['ana'])
        self.assertEqual(self.events().count('identities.listed'), 2)
        self.sql("UPDATE memory.pending_links SET created_at=created_at-interval '1 day',expires_at=clock_timestamp()")
        self.assertEqual(self.run_command('list-identities', '--username', 'ana')['users'][0]['pending'], [], 'an expired link opens nothing')

    def test_revoke_keys_revokes_every_key_of_the_user_and_of_nobody_else(self):
        self.store.create_user(self.admin, {'username': 'kim', 'project_ids': ['p1'], 'scopes': ['read', 'admin']})
        actor = sign_in(self.auth, 'kim')['actor']

        def make(who):
            return self.store.create_key(who, {'name': 'k', 'project_ids': ['p1'], 'scopes': ['read']})
        first, other = make(actor), make(self.admin)
        rotated = self.store.rotate_key(actor, first['id'], 3600)
        self.assertEqual(self.run_command('revoke-keys', '--username', 'kim'), {'status': 'keys_revoked', 'username': 'kim', 'keys_revoked': 2})
        for token in (first['token'], rotated['token']):
            with self.assertRaises(MemoryError):
                self.auth.authenticate_bearer(token)
        self.assertTrue(self.auth.authenticate_bearer(other['token']))
        self.assertEqual(self.events(), ['keys.revoked'])


class SetKeyLimitsCommandTests(accounts.Fixture):
    """CA-18 (T-57): `admin set-key-limits` is the only way to give a key limits of its own (no route of `/v1`, no control in the portal): it writes `api_keys.limits` through the
    writer of the store, audited, and `--clear` takes the key back to the global values. The shape is closed: whole numbers of 0 or more, known names only."""

    def setUp(self):
        super().setUp()
        created = self.store.create_key(self.admin, {'name': 'probe', 'project_ids': ['p1'], 'scopes': ['read', 'write']})
        self.token, self.key_id = created['token'], created['id']

    def run_command(self, *arguments):
        settings = Mock(dsn=self.dsn, project_maps={})
        out, err = io.StringIO(), io.StringIO()
        with patch('memory_platform.admin.Settings.from_env', return_value=settings), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                main(['set-key-limits', *arguments])
                status = 0
            except SystemExit as exit:
                status = exit.code
        return status, out.getvalue(), err.getvalue()

    def stored(self):
        with self.psycopg.connect(self.dsn) as c:
            return c.execute('SELECT limits FROM memory.api_keys WHERE id=%s', (self.key_id,)).fetchone()[0]

    def events(self):
        with self.psycopg.connect(self.dsn) as c:
            return c.execute("SELECT action,actor_id,resource_id FROM memory.audit_events WHERE action LIKE 'key.limits%%' ORDER BY id").fetchall()

    def test_the_limits_of_a_key_are_set_audited_seen_by_the_authentication_and_cleared(self):
        status, out, err = self.run_command('--key-id', self.key_id, '--rate-per-minute', '600', '--rate-burst', '100', '--write-quota-per-day', '20000', '--streams-per-credential', '1')
        self.assertEqual(status, 0, err)
        expected = {'rate_per_minute': 600, 'rate_burst': 100, 'write_quota_per_day': 20000, 'streams_per_credential': 1}
        self.assertEqual(json.loads(out), {'status': 'key_limits_set', 'key_id': self.key_id, 'limits': expected})
        self.assertEqual(self.stored(), expected)
        self.assertEqual(self.auth.authenticate_bearer(self.token)['key_limits'], expected)
        self.assertNotIn(self.token, out + err)
        status, out, err = self.run_command('--key-id', self.key_id, '--write-quota-per-day', '0')  # replaces the whole object: only the quota (off) stays
        self.assertEqual((status, self.stored()), (0, {'write_quota_per_day': 0}))
        status, out, err = self.run_command('--key-id', self.key_id, '--clear')
        self.assertEqual(status, 0, err)
        self.assertEqual(json.loads(out), {'status': 'key_limits_cleared', 'key_id': self.key_id, 'limits': None})
        self.assertIsNone(self.stored())
        self.assertIsNone(self.auth.authenticate_bearer(self.token)['key_limits'])
        self.assertEqual(self.events(), [('key.limits_set', None, self.key_id), ('key.limits_set', None, self.key_id), ('key.limits_cleared', None, self.key_id)])

    def test_a_bad_call_changes_nothing(self):
        for arguments in (('--key-id', self.key_id), ('--key-id', self.key_id, '--rate-burst', '-1'), ('--key-id', self.key_id, '--rate-burst', 'x'),
                          ('--key-id', self.key_id, '--clear', '--rate-burst', '1'), ('--key-id', self.key_id, '--rate-burst', '1000001')):
            with self.subTest(arguments=arguments):
                status, out, _ = self.run_command(*arguments)
                self.assertNotEqual(status, 0)
                self.assertEqual(out, '')
        status, out, _ = self.run_command('--key-id', 'no-such-key', '--rate-burst', '1')
        self.assertEqual((status, out), ('set_key_limits_failed: not_found', ''))
        self.assertIsNone(self.stored())
        self.assertEqual(self.events(), [])

    def test_the_store_refuses_a_shape_that_is_not_the_closed_one(self):
        for value in ({}, {'rate_burst': -1}, {'rate_burst': True}, {'rate_burst': 1.5}, {'rate_burst': '1'}, {'unknown': 1}, ['rate_burst'], {'write_quota_per_day': 2 ** 31}):
            with self.subTest(value=value):
                with self.assertRaises(MemoryError) as refused:
                    self.store.set_key_limits(self.key_id, value)
                self.assertEqual((refused.exception.status_code, refused.exception.code), (422, 'invalid_key_limits'))
        self.assertIsNone(self.stored())

    def test_a_malformed_value_already_stored_does_not_stop_the_authentication(self):
        with self.psycopg.connect(self.dsn) as c:
            c.execute('''UPDATE memory.api_keys SET limits='{"rate_burst": "lots", "bogus": 1}'::jsonb WHERE id=%s''', (self.key_id,))
        actor = self.auth.authenticate_bearer(self.token)
        self.assertEqual(actor['key_id'], self.key_id)
        from memory_platform import limits
        from memory_platform.config import Settings
        process = limits.Limits(Settings(self.dsn, rate_limit_per_minute=60, rate_limit_burst=2))
        process.admit(actor, 'read'), process.admit(actor, 'read')
        with self.assertRaises(MemoryError):
            process.admit(actor, 'read')  # the global values rule

    def test_admin_py_has_no_sql_of_its_own_for_it_and_v1_has_no_route_for_it(self):
        import ast
        source = (Path(__file__).parents[1] / 'admin.py').read_text(encoding='utf-8')
        branch = next(node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.If) and 'set-key-limits' in ast.dump(node.test))
        body = [node for statement in branch.body for node in ast.walk(statement)]
        for node in body:
            self.assertFalse(isinstance(node, ast.Call) and getattr(node.func, 'attr', '') == 'execute', 'the branch runs SQL itself')
            self.assertFalse(isinstance(node, ast.Constant) and isinstance(node.value, str) and 'memory.' in node.value, 'the branch names a table')
        self.assertTrue(any(isinstance(n, ast.Attribute) and n.attr == 'set_key_limits' for n in body), 'it calls the writer of the store')
        from memory_platform.app import create_app
        from memory_platform.config import Settings
        document = create_app(Settings('unused'), Mock(), Mock(), Mock()).openapi()
        self.assertFalse([path for path in document['paths'] if 'limit' in path], 'no route of /v1 sets the limits of a key (a declared exception, CA-18)')
