"""Independent review scenarios, with production embedding scheduling enabled."""
import asyncio
import hashlib
import json
import threading
import unittest
from contextlib import contextmanager
from datetime import datetime, timezone
from unittest.mock import AsyncMock, Mock, patch
from memory_platform import models as m, passwords
from memory_platform.auth import Auth
from memory_platform.config import Settings
from memory_platform.errors import Forbidden, MemoryError, Unauthorized
from memory_platform.mcp import AuthenticatedMCP
from memory_platform.retrieval import Retrieval
from memory_platform.store_access import AccessMixin
from memory_platform.store_auth import AuthMixin
from memory_platform.store import digest
from memory_platform.tests.test_store import create_core, event
from memory_platform.worker import Worker


class ActivityIndexRegression(unittest.TestCase):
    def test_large_project_cursor_feed_uses_project_indexes(self):
        store,actor,pid=create_core()
        with store.transaction() as c:
            c.execute("""INSERT INTO memory.events(id,project_id,canonical_hash,body,receipt,created_at)
                SELECT md5(%s||n)::uuid::text,%s,repeat('a',64),'{}','{}',
                timestamptz '2026-01-01'+n*interval '1 second' FROM generate_series(1,100000) n""",(pid,pid))
            c.execute('ANALYZE memory.events')
            reports=[]
            for name,query,args,index in [
                ('activity','SELECT id,created_at FROM memory.events WHERE project_id=%s AND (created_at,id)>(%s::timestamptz,%s) ORDER BY created_at,id LIMIT 51',(pid,'2026-01-01 12:00:00+00',''), 'memory_events_activity'),
                ('history','SELECT id,body,created_at FROM memory.events WHERE project_id=%s AND id>%s ORDER BY id LIMIT 20',(pid,'8'), 'memory_events_history')]:
                row=c.execute('EXPLAIN (ANALYZE,BUFFERS,FORMAT JSON) '+query,args).fetchone()
                plan=row['QUERY PLAN'][0]
                self.assertIn(index,json.dumps(plan))
                reports.append({'query':name,'execution_ms':plan['Execution Time'],'index':index})
        print('KAIROS_QUERY_PLAN_RESULT '+json.dumps({'events':100000,'queries':reports,'synthetic':True}),flush=True)


def automatic(pid, mode='summary', content=None):
    value=event(pid,generate=False,agent_id='codex')
    value['payload']={'title':'read: completed','content':json.dumps(content or {'tool':'read','status':'completed'},ensure_ascii=False),
                      'category':'agent-activity','tags':['runtime:codex','capture:'+mode],
                      'source':{'uri':'agent://codex/synthetic'},'validation_status':'observed'}
    fingerprint=digest({'project':pid,'runtime':'codex','session':value['session_id'],'event':'PostToolUse','payload':value['payload']})
    value['capture']={'mode':mode,'hook_event':'PostToolUse','fingerprint':fingerprint}
    return value


class ReviewPostgresTests(unittest.TestCase):
    def test_technical_capture_has_no_provider_work_with_embeddings_enabled_and_manual_control_does(self):
        store,actor,pid=create_core(); store.embedding_enabled=True
        received=store.ingest_event(actor,automatic(pid))
        self.assertEqual(received['jobs'],[])
        # The shared test database contains jobs of other fixtures. Assert this
        # project's queue directly; the dedicated lifecycle harness instruments
        # provider calls in a fresh database without consuming other fixtures.
        with store.transaction() as c:
            self.assertEqual(c.execute('SELECT count(*) AS n FROM memory.jobs WHERE project_id=%s',(pid,)).fetchone()['n'],0)
        control=store.ingest_event(actor,event(pid,generate=False))
        self.assertEqual(len(control['jobs']),1)
        self.assertEqual(store.get_job(actor,control['jobs'][0])['destination'],'embed')

    def test_live_policy_ceiling_fingerprint_and_exact_retry(self):
        store,actor,pid=create_core()
        value=automatic(pid,'full',{'tool':'read','input':{'file':'fixture'},'result':'public data'})
        with self.assertRaises(Forbidden): store.ingest_event(actor,value)
        store.set_policy(actor,pid,{'capture_mode':'full','temporal_projection':False})
        receipt=store.ingest_event(actor,m.Event.model_validate(value))
        self.assertEqual(receipt['capture_hash'],value['capture']['fingerprint'])
        store.set_policy(actor,pid,{'capture_mode':'off','temporal_projection':False})
        self.assertEqual(store.ingest_event(actor,value),receipt)
        with self.assertRaises(MemoryError): store.ingest_event(actor,automatic(pid,'summary',{'tool':'read','input':'not summary metadata'}))

    def test_prefixed_secrets_never_reach_current_or_immutable_event_bodies(self):
        store,actor,pid=create_core(); secret='V7m9R2t5N8q3C6b1K4w0Z9s2D5h8J6p3'
        value=event(pid,generate=False,payload={'title':'Safe','content':json.dumps({'text':json.dumps({'DB_PASSWORD':secret})}),'tags':['nota:uno,dos']})
        receipt=store.ingest_event(actor,value); self.assertTrue(receipt['redacted'])
        self.assertNotIn(secret,json.dumps(store.get_item(actor,pid,value['item_id'])))
        with store.transaction() as c:
            for table,column in [('events','body'),('item_versions','body'),('memory_items','payload')]:
                rows=c.execute(f'SELECT {column} FROM memory.{table} WHERE project_id=%s',(pid,)).fetchall()
                self.assertNotIn(secret,json.dumps(rows))

    def test_any_context_finds_partial_terms_and_excludes_technical_noise_before_limit(self):
        store,actor,pid=create_core()
        useful=event(pid,generate=False,payload={'title':'Proyección: "Árbol" 🌳','content':'Use fencing before projection','tags':['nota:uno,dos']})
        store.ingest_event(actor,useful)
        for _ in range(8): store.ingest_event(actor,automatic(pid))
        query='necesito revisar errores de deployment projection y workers desconocidos'
        self.assertEqual(store.search_items(actor,[pid],query),[])
        retrieval=Retrieval(store,Settings('unused'))
        context=asyncio.run(retrieval.context(actor,m.Context(project_ids=[pid],q=query,semantic=False,match_mode='any',exclude_categories=['agent-activity'],limit=5)))
        self.assertEqual([row['item_id'] for row in context['items']],[useful['item_id']])
        self.assertIn('Árbol',context['context'])
        self.assertEqual(context['items'][0]['tags'],['nota:uno,dos'])
        with self.assertRaises(MemoryError): store.search_items(actor,[pid],query,match_mode='invalid')


class MiddlewareConcurrencyTests(unittest.IsolatedAsyncioTestCase):
    async def test_slow_authentication_does_not_block_an_independent_coroutine(self):
        entered,release=threading.Event(),threading.Event()
        class Auth:
            def authenticate_bearer(self,token):
                entered.set(); release.wait(1); return {'id':'fixture'}
        async def app(scope,receive,send): pass
        async def receive(): return {'type':'http.request','body':b''}
        async def send(message): pass
        middleware=AuthenticatedMCP(app,Auth())
        scope={'type':'http','method':'GET','path':'/mcp/','headers':[(b'authorization',b'Bearer synthetic')]}
        task=asyncio.create_task(middleware(scope,receive,send))
        try:
            await asyncio.sleep(0.05)
            self.assertTrue(entered.is_set()); self.assertFalse(task.done())
        finally:
            release.set(); await task

    async def test_worker_retains_domain_error_code_without_retrying_deterministic_failure(self):
        job={'id':'job','fence':1,'destination':'extract','attempts':1,'payload':{'content':'public source'}}
        store=Mock(claim_job=Mock(return_value=job))
        store.complete_job.side_effect=MemoryError('invalid_evidence','Untrusted detail')
        provider=Mock(extract=AsyncMock(return_value={'payload':{}}))
        await Worker(store,Settings('unused'),{'extract':provider}).run_once()
        self.assertEqual(store.fail_job.call_args.args,('job',1,'invalid_evidence'))


# T-101 (CA-36): PostgreSQL-free tests of the controls of S-02 and S-03. A scripted connection answers each statement by its text and records it, so the
# test fails when the control is taken out of the code (the matrix is in review.md); the PostgreSQL suites of the same controls stay the end-to-end proof.
class Result:
    def __init__(self, rows=(), rowcount=0):
        self.rows, self.rowcount = list(rows), rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class ScriptedStore(AuthMixin, AccessMixin):
    def __init__(self, answer):
        self.answer, self.executed = answer, []
        outer = self

        class Connection:
            def execute(self, sql, params=()):
                outer.executed.append((' '.join(sql.split()), params))
                return outer.answer(' '.join(sql.split()), params) or Result()
        self.connection = Connection()

    @contextmanager
    def transaction(self):
        yield self.connection

    def _audit(self, c, actor, action, project_id=None, resource_id=None):
        self.executed.append(('AUDIT ' + action, resource_id))

    def _global_admin(self, c, actor):
        pass

    def _describe(self, c, row, credential_type, credential_id=None):
        return {'id': row['id'], 'credential_type': credential_type, 'credential_id': credential_id}

    def statements(self, needle):
        return [sql for sql, _ in self.executed if needle in sql]


class LoginBlockTests(unittest.TestCase):
    """S-02: only the IP of the client blocks a login, never the name; a blocked IP is refused before anything is derived or written."""
    USER = {'id': 'u1', 'username': 'ana', 'disabled': False}

    def store(self, ip_blocked):
        self.user = {**self.USER, 'password_hash': passwords.hash_password('synthetic-password-123')}

        def answer(sql, params):
            if 'count(*) AS n FROM memory.login_attempts' in sql:
                return Result([{'n': 99}])  # the name has many failures in the window
            if 'FROM memory.login_attempts WHERE client_ip=' in sql:
                return Result([{'wait': 30}] if ip_blocked else [])
            if 'FROM memory.login_attempts WHERE username=' in sql:
                return Result([{'wait': 900}])  # anything that blocks by name gets this
            if 'INSERT INTO memory.login_attempts' in sql:
                return Result([{'id': 7}])
            if 'FROM memory.actors WHERE username=' in sql or 'FROM memory.actors WHERE id=' in sql:
                return Result([self.user])
            if 'INSERT INTO memory.web_sessions' in sql:
                return Result([{'expires_at': datetime(2030, 1, 1, tzinfo=timezone.utc)}])
        return ScriptedStore(answer)

    def test_s02_many_failures_of_the_name_do_not_block_a_correct_login_from_a_clean_ip(self):
        store = self.store(ip_blocked=False)
        opened = Auth(store).login('ana', 'synthetic-password-123', '192.0.2.20')
        self.assertTrue(opened['session_token'])
        self.assertEqual([p for sql, p in store.executed if 'FROM memory.login_attempts WHERE' in sql and 'OFFSET' in sql and 'client_ip=' not in sql], [],
                         'no statement may ask for the wait of a name')

    def test_s02_a_blocked_ip_is_refused_with_429_before_any_attempt_is_written_or_derived(self):
        store = self.store(ip_blocked=True)
        with patch('memory_platform.passwords._derive') as derive:
            with self.assertRaises(MemoryError) as raised:
                Auth(store).login('ana', 'synthetic-password-123', '192.0.2.20')
        self.assertEqual((raised.exception.status_code, raised.exception.code), (429, 'rate_limited'))
        self.assertEqual(store.statements('INSERT INTO memory.login_attempts'), [])
        derive.assert_not_called()


class CredentialLifecycleTests(unittest.TestCase):
    """S-03: expiry, disabling and revocation are enforced by the statements that authenticate and by the writers of the lifecycle."""
    def test_s03_a_key_and_a_session_authenticate_only_when_live_and_their_owner_is_enabled(self):
        store = ScriptedStore(lambda sql, params: None)
        for method, table in (('authenticate_bearer', 'api_keys k'), ('authenticate_session', 'web_sessions s')):
            with self.assertRaises(Unauthorized):
                getattr(Auth(store, record_use=False), method)('synthetic-token')
            sql = store.statements(table)[-1]
            for guard in ('revoked_at IS NULL', 'NOT a.disabled', 'expires_at>clock_timestamp()'):
                self.assertIn(guard, sql, method)

    def test_s03_a_key_created_with_an_expiry_in_the_past_is_422_and_nothing_is_inserted(self):
        store = ScriptedStore(lambda sql, params: Result([{'past': True, 'late': False}]) if '<=clock_timestamp() AS past' in sql else None)
        store._delegate = lambda *args, **kwargs: None
        with self.assertRaises(MemoryError) as raised:
            store.create_key({'id': 'u1'}, {'name': 'k', 'project_ids': ['p'], 'scopes': ['read'], 'expires_at': '2000-01-01T00:00:00+00:00'})
        self.assertEqual((raised.exception.status_code, raised.exception.code), (422, 'invalid_key_expiry'))
        self.assertEqual(store.statements('INSERT INTO memory.api_keys'), [])

    def test_s03_disabling_a_user_closes_its_live_sessions_in_the_same_transaction(self):
        def answer(sql, params):
            if 'SELECT id,username,is_admin,disabled' in sql:
                return Result([{'id': 'u2', 'username': 'bo', 'is_admin': False, 'disabled': False}])
            if 'UPDATE memory.web_sessions SET revoked_at' in sql:
                return Result(rowcount=3)
        store = ScriptedStore(answer)
        done = store._set_disabled(store.connection, None, 'u2', True)
        self.assertEqual((done['disabled'], done['sessions_revoked']), (True, 3))
        self.assertTrue(store.statements('UPDATE memory.actors SET disabled'))

    def test_s03_the_administrator_revokes_every_live_session_of_a_user(self):
        def answer(sql, params):
            if 'FOR NO KEY UPDATE' in sql:
                return Result([{'id': 'u2'}, {'id': 'u1'}])
            if 'UPDATE memory.web_sessions SET revoked_at' in sql:
                return Result(rowcount=2)
        store = ScriptedStore(answer)
        self.assertEqual(store.revoke_user_sessions({'id': 'u1'}, 'u2'), {'id': 'u2', 'revoked': 2})
        self.assertIn('AUDIT sessions.revoked', [sql for sql, _ in store.executed])
