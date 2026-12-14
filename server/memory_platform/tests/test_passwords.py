"""CA-09 (T-07): scrypt at the measured cost, the dummy hash, the ceiling and the transparent rehash.

Derivations are counted (`passwords._derive` is the only call to `hashlib.scrypt`), never timed. The suite runs at a lower cost (`tests/__init__.py`);
the tests marked REAL run `passwords.DEFAULT_PARAMS`.
"""
import ast
import contextlib
import hashlib
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

from memory_platform import passwords
from memory_platform.auth import Auth
from memory_platform.errors import MemoryError, Unauthorized
from memory_platform.store import Store

PASSWORD = 'synthetic-password-123'
OLD = (2 ** 10, 8, 1)  # a cost below the target of every configuration of the suite: "the hash of an earlier release"


class Derivations:
    """Counts the calls of `passwords._derive` and keeps their parameters; the derivation itself still runs."""
    def __init__(self):
        self.calls = []
        self._real = passwords._derive

    def __enter__(self):
        def counted(password, salt, params):
            self.calls.append(params)
            return self._real(password, salt, params)
        self._patch = patch.object(passwords, '_derive', counted)
        self._patch.start()
        return self

    def __exit__(self, *exc):
        self._patch.stop()


def old_hash(password=PASSWORD, params=OLD):
    salt = bytes(range(16))
    return passwords._encode(salt, params, passwords._derive(password, salt, params))


class PasswordFunctionTests(unittest.TestCase):
    def test_the_default_cost_is_the_one_measured_in_t01(self):
        self.assertEqual(passwords.DEFAULT_PARAMS, (2 ** 17, 8, 1))

    def test_REAL_cost_hashes_and_verifies_with_an_explicit_maxmem(self):
        with patch.object(passwords, 'TARGET', passwords.DEFAULT_PARAMS):
            encoded = passwords.hash_password(PASSWORD)
            data = json.loads(encoded)
            self.assertEqual((data['v'], data['n'], data['r'], data['p']), (1, 2 ** 17, 8, 1))
            self.assertTrue(passwords.verify_password(PASSWORD, encoded))
            self.assertFalse(passwords.verify_password(PASSWORD + 'x', encoded))
        with self.assertRaises(ValueError):  # what T-01 found: the default `maxmem` (32 MiB) rejects the target cost
            hashlib.scrypt(b'x', salt=bytes(16), n=2 ** 17, r=8, p=1)

    def test_a_new_hash_uses_the_target_parameters_and_a_fresh_salt(self):
        first, second = passwords.hash_password(PASSWORD), passwords.hash_password(PASSWORD)
        self.assertNotEqual(first, second)
        for encoded in (first, second):
            data = json.loads(encoded)
            self.assertEqual((data['n'], data['r'], data['p']), passwords.TARGET)
            self.assertTrue(passwords.verify_password(PASSWORD, encoded))

    def test_the_length_rule_is_checked_before_deriving(self):
        with Derivations() as spy:
            for bad in ('short', 'x' * 11, 'x' * 1025, None, 12345678901234):
                with self.assertRaises(MemoryError) as raised:
                    passwords.hash_password(bad)
                self.assertEqual((raised.exception.code, raised.exception.status_code), ('invalid_password', 422))
        self.assertEqual(spy.calls, [])

    def test_stored_parameters_above_the_target_are_rejected_without_deriving(self):
        n, r, p = passwords.TARGET
        for params in ((n * 2, r, p), (n, r * 2, p), (n, r, p + 1), (n * 2, r * 2, p * 2)):
            encoded = json.dumps({'v': 1, 'n': params[0], 'r': params[1], 'p': params[2], 'salt': '00' * 16, 'hash': '00' * 64})
            with Derivations() as spy:
                self.assertFalse(passwords.verify_password(PASSWORD, encoded), params)
            self.assertEqual(spy.calls, [], params)

    def test_a_hash_that_is_not_ours_never_verifies_and_never_derives(self):
        for encoded in ('!service-account', '', 'null', '[]', '{}', '{"v":2,"n":1024,"r":8,"p":1,"salt":"00","hash":"00"}', '{"v":1,"n":1000,"r":8,"p":1,"salt":"00","hash":"00"}',
                        '{"v":1,"n":true,"r":8,"p":1,"salt":"00","hash":"00"}', '{"v":1,"n":1024,"r":8,"p":1,"salt":"zz","hash":"00"}', None):
            with Derivations() as spy:
                self.assertFalse(passwords.verify_password(PASSWORD, encoded), encoded)
            self.assertEqual(spy.calls, [], encoded)

    def test_an_old_hash_still_verifies_at_its_own_cost(self):
        encoded = old_hash()
        self.assertTrue(passwords.needs_rehash(encoded))
        self.assertFalse(passwords.needs_rehash(passwords.hash_password(PASSWORD)))
        with Derivations() as spy:
            self.assertTrue(passwords.verify_password(PASSWORD, encoded))
        self.assertEqual(spy.calls, [OLD])


class ProductionCostTests(unittest.TestCase):
    """The suite lowers `passwords.TARGET` (`tests/__init__.py`), so nothing in it would notice a production module that pays less. These two read the module as production loads it
    (fix1 of the review of phase 2, gap 4): in a process that never imports the tests package, and from its source."""
    SERVER = Path(__file__).parents[2]

    def test_a_process_without_the_tests_package_pays_the_measured_cost(self):
        code = chr(10).join(["import json, sys", "from memory_platform import passwords",
                          "assert 'memory_platform.tests' not in sys.modules, 'the lowered cost of the suite was loaded'",
                          "print(json.dumps([list(passwords.TARGET), list(passwords.DEFAULT_PARAMS)]))"])
        done = subprocess.run([sys.executable, '-c', code], cwd=self.SERVER, env={**os.environ, 'PYTHONPATH': str(self.SERVER)}, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), [[2 ** 17, 8, 1], [2 ** 17, 8, 1]])

    def test_the_source_assigns_the_target_from_the_default_and_the_default_is_the_measured_cost(self):
        tree = ast.parse((self.SERVER / 'memory_platform' / 'passwords.py').read_text(encoding='utf-8'))
        assigned = {target.id: node.value for node in tree.body if isinstance(node, ast.Assign) for target in node.targets if isinstance(target, ast.Name)}
        self.assertEqual(ast.unparse(assigned['TARGET']), 'DEFAULT_PARAMS')
        self.assertEqual(eval(compile(ast.Expression(assigned['DEFAULT_PARAMS']), 'passwords.py', 'eval'), {'__builtins__': {}}), (2 ** 17, 8, 1))
        others = [path.name for path in (self.SERVER / 'memory_platform').glob('*.py') if path.name != 'passwords.py' and re.search(r'\bTARGET\s*=[^=]', path.read_text(encoding='utf-8'))]
        self.assertEqual(others, [], 'the production code never rebinds the cost: only the tests package does')


class CheckLoginTests(unittest.TestCase):
    """One derivation at the target cost per attempt, in every case (DC-5): counted, not timed."""
    def count(self, password, encoded):
        with Derivations() as spy:
            result = passwords.check_login(password, encoded)
        return result, spy.calls

    def test_a_current_hash_costs_one_target_derivation_right_or_wrong(self):
        encoded = passwords.hash_password(PASSWORD)
        for password, expected in ((PASSWORD, True), ('another-password-123', False)):
            (right, rehash), calls = self.count(password, encoded)
            self.assertEqual((right, rehash, calls), (expected, None, [passwords.TARGET]))

    def test_an_unknown_or_disabled_user_costs_the_same_single_derivation(self):
        (right, rehash), calls = self.count(PASSWORD, None)  # the row of a missing or disabled user is None
        self.assertEqual((right, rehash, calls), (False, None, [passwords.TARGET]))

    def test_a_dummy_hash_has_the_target_cost_and_nobody_matches_it(self):
        data = json.loads(passwords.dummy_hash())
        self.assertEqual((data['n'], data['r'], data['p']), passwords.TARGET)
        self.assertFalse(passwords.verify_password(PASSWORD, passwords.dummy_hash()))
        self.assertFalse(passwords.needs_rehash(passwords.dummy_hash()))

    def test_an_old_hash_costs_its_own_cheap_check_plus_one_target_derivation(self):
        encoded = old_hash()
        (right, rehash), calls = self.count(PASSWORD, encoded)
        self.assertEqual((right, calls), (True, [OLD, passwords.TARGET]))
        self.assertEqual(json.loads(rehash)['n'], passwords.TARGET[0])
        self.assertTrue(passwords.verify_password(PASSWORD, rehash))
        (right, rehash), calls = self.count('another-password-123', encoded)
        self.assertEqual((right, rehash, calls), (False, None, [OLD, passwords.TARGET]), 'a wrong password costs the same and yields no hash')

    def test_unreadable_or_above_target_hashes_cost_one_target_derivation_and_never_verify(self):
        n, r, p = passwords.TARGET
        above = json.dumps({'v': 1, 'n': n * 2, 'r': r, 'p': p, 'salt': '00' * 16, 'hash': '00' * 64})
        for encoded in ('!service-account', 'not json', above):
            (right, rehash), calls = self.count(PASSWORD, encoded)
            self.assertEqual((right, rehash, calls), (False, None, [passwords.TARGET]), encoded)


class Fixture(unittest.TestCase):
    """A database of its own (a trigger or a changed hash must not touch the shared one)."""
    def setUp(self):
        dsn = os.getenv('MEMORY_TEST_DSN')
        if not dsn:
            raise unittest.SkipTest('MEMORY_TEST_DSN must point to an isolated PostgreSQL test database')
        import psycopg
        from psycopg.conninfo import make_conninfo
        self.psycopg, self.base_dsn = psycopg, dsn
        self.name = 'pwd_' + uuid.uuid4().hex[:12]
        with psycopg.connect(dsn, autocommit=True) as admin:
            admin.execute(f'CREATE DATABASE {self.name}')
        self.dsn = make_conninfo(dsn, dbname=self.name)
        self.addCleanup(self.drop_database)
        self.store = Store(self.dsn)
        self.store.migrate()
        self.auth = Auth(self.store, ['https://memory.example'])
        self.admin = self.store.bootstrap_user('root-user', 'root-password-123')
        self.store.create_project(self.admin, {'id': 'p1', 'title': 'Project 1'})
        self.store.create_user(self.admin, {'username': 'ana', 'password': PASSWORD, 'project_ids': ['p1'], 'scopes': ['read']})

    def drop_database(self):
        with self.psycopg.connect(self.base_dsn, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS {self.name} WITH (FORCE)')

    def stored_hash(self, username='ana'):
        with self.psycopg.connect(self.dsn) as c:
            return c.execute('SELECT password_hash FROM memory.actors WHERE username=%s', (username,)).fetchone()[0]

    def set_hash(self, encoded, username='ana'):
        with self.psycopg.connect(self.dsn) as c:
            c.execute('UPDATE memory.actors SET password_hash=%s WHERE username=%s', (encoded, username))


class LoginTests(Fixture):
    def test_an_old_hash_is_replaced_after_the_first_correct_login_and_only_then(self):
        self.set_hash(old_hash())
        with self.assertRaises(Unauthorized):
            self.auth.login('ana', 'another-password-123', '192.0.2.1')
        self.assertEqual(json.loads(self.stored_hash())['n'], OLD[0], 'a wrong password does not replace the hash')
        with Derivations() as spy:
            session = self.auth.login('ana', PASSWORD, '192.0.2.1')
        self.assertEqual(spy.calls, [OLD, passwords.TARGET])
        self.assertEqual(session['actor']['username'], 'ana')
        data = json.loads(self.stored_hash())
        self.assertEqual((data['n'], data['r'], data['p']), passwords.TARGET)
        self.assertTrue(passwords.verify_password(PASSWORD, self.stored_hash()))
        with Derivations() as spy:  # the second login verifies the new hash: one derivation, nothing to replace
            self.auth.login('ana', PASSWORD, '192.0.2.1')
        self.assertEqual(spy.calls, [passwords.TARGET])
        self.assertEqual(self.stored_hash(), json.dumps(data))

    def test_unknown_disabled_and_wrong_password_cost_one_target_derivation_each(self):
        with self.psycopg.connect(self.dsn) as c:
            c.execute("INSERT INTO memory.actors(id,username,password_hash,disabled) VALUES('u9','off',%s,true)", (passwords.hash_password(PASSWORD),))
        for username, password in (('nobody', PASSWORD), ('off', PASSWORD), ('ana', 'another-password-123')):
            with Derivations() as spy:
                with self.assertRaises(Unauthorized):
                    self.auth.login(username, password, '192.0.2.2')
            self.assertEqual(spy.calls, [passwords.TARGET], username)

    def test_a_password_changed_while_the_login_derived_is_not_overwritten(self):
        self.set_hash(old_hash())
        real = passwords.check_login

        def changed_meanwhile(password, encoded):
            result = real(password, encoded)
            self.set_hash(old_hash('the-new-password-456'), 'ana')  # another request changed the password after this one read the hash
            return result
        with patch('memory_platform.auth.check_login', changed_meanwhile), self.assertRaises(Unauthorized):  # fix1 (gap 3): no session is opened for a password that is no longer the stored one
            self.auth.login('ana', PASSWORD, '192.0.2.3')
        self.assertTrue(passwords.verify_password('the-new-password-456', self.stored_hash()), 'the hash that was written meanwhile is not overwritten by the rehash')
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(c.execute("SELECT count(*) FROM memory.web_sessions").fetchone()[0], 0)

    def test_a_failed_replacement_does_not_stop_the_login(self):
        self.set_hash(old_hash())
        with self.psycopg.connect(self.dsn) as c:
            c.execute("CREATE FUNCTION memory.refuse_rehash() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'refused'; END $$")
            c.execute('CREATE TRIGGER refuse_rehash BEFORE UPDATE OF password_hash ON memory.actors FOR EACH ROW EXECUTE FUNCTION memory.refuse_rehash()')
        with patch('memory_platform.auth.observability.log_failure') as logged:
            session = self.auth.login('ana', PASSWORD, '192.0.2.4')
        self.assertEqual([call.args[0] for call in logged.call_args_list], ['password_rehash_failed'], 'the failure leaves a trace (B-01)')
        self.assertEqual(session['actor']['username'], 'ana')
        self.assertEqual(json.loads(self.stored_hash())['n'], OLD[0], 'the old hash stays: the write failed')
        self.assertEqual(self.auth.authenticate_session(session['session_token'])['username'], 'ana', 'the session works')


class BootstrapTests(Fixture):
    def test_the_bootstrap_derives_once(self):
        """`memory-bootstrap` has 256 MB (T-01): one derivation at a time. The call is synchronous: it derives once and returns before anything else starts."""
        with self.psycopg.connect(self.dsn) as c:
            c.execute('DELETE FROM memory.project_grants')
            c.execute('DELETE FROM memory.api_keys')
            c.execute('DELETE FROM memory.web_sessions')
            c.execute('DELETE FROM memory.actors')
        with Derivations() as spy:
            self.store.bootstrap_user('first-admin', 'first-password-123')
        self.assertEqual(spy.calls, [passwords.TARGET])
        self.assertTrue(passwords.verify_password('first-password-123', self.stored_hash('first-admin')))

class Clock:
    """A clock that only moves when the test says so (the gate is never timed in these tests)."""
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def no_wait(cond, timeout):
    """`wait_on` of a gate whose waiters never get to wait: the time passes at once."""


class GateTests(unittest.TestCase):
    """CA-09 / DC-5: at most `slots` derivations at once, one slot per IP (in use or waiting), a bounded wait, and 503 `login_busy` with `Retry-After` when it is full."""
    def test_with_slots_plus_five_attempts_never_more_derivations_than_slots_and_the_rest_get_login_busy(self):
        import queue
        import threading
        slots, count = 2, 2 + 5
        waiting, announce = [], threading.Condition()

        def wait_on(cond, timeout):  # a waiter announces itself and then waits to be notified (the clock never moves, so it is never timed out)
            with announce:
                waiting.append(1)
                announce.notify_all()
            cond.wait()
        gate = passwords.LoginGate(slots, wait=2.0, clock=Clock(), wait_on=wait_on)
        outcomes, release, lock, state = queue.Queue(), threading.Event(), threading.Lock(), {'now': 0, 'peak': 0}

        def attempt(ip):
            try:
                with gate.hold(ip):
                    with lock:
                        state['now'] += 1
                        state['peak'] = max(state['peak'], state['now'])
                    release.wait(10)
                    with lock:
                        state['now'] -= 1
                outcomes.put('ok')
            except MemoryError as exc:
                outcomes.put(exc.code)
        threads = [threading.Thread(target=attempt, args=('192.0.2.%d' % n,)) for n in range(count)]
        for thread in threads:
            thread.start()
        # `slots` attempts hold a slot, `slots` more wait for one, and the other `count - 2 * slots` are refused at once: nothing has been released yet
        refused = [outcomes.get(timeout=10) for _ in range(count - 2 * slots)]
        self.assertEqual(refused, ['login_busy'] * (count - 2 * slots))
        with announce:
            self.assertTrue(announce.wait_for(lambda: len(waiting) == slots, timeout=10))
        release.set()
        for thread in threads:
            thread.join(10)
        served = [outcomes.get(timeout=10) for _ in range(2 * slots)]
        self.assertEqual(served, ['ok'] * (2 * slots), 'the ones that waited get their turn once a slot is free')
        self.assertEqual(state['peak'], slots, 'never more derivations at once than slots, and the slots were used')

    def test_one_ip_never_holds_two_slots_in_use_or_waiting(self):
        gate = passwords.LoginGate(3, wait=2.0, clock=Clock(), wait_on=no_wait)
        with gate.hold('198.51.100.7'):
            with self.assertRaises(MemoryError) as raised:
                with gate.hold('198.51.100.7'):
                    self.fail('a second slot for the same IP')
            self.assertEqual(raised.exception.code, 'login_busy')
            with gate.hold('198.51.100.8'):  # another IP is not affected
                pass
        with gate.hold('198.51.100.7'):  # released: the IP can take one again
            pass

    def test_an_ip_that_waits_for_a_slot_is_refused_a_second_one(self):
        clock, seen = Clock(), []

        def wait_on(cond, timeout):
            try:
                with gate.hold('203.0.113.1'):  # the IP of the waiting attempt asks again while it waits
                    seen.append('served')
            except MemoryError as exc:
                seen.append(exc.code)
            clock.now += 10  # and the wait of the first one expires
        gate = passwords.LoginGate(1, wait=2.0, clock=clock, wait_on=wait_on)
        with gate.hold('203.0.113.9'):
            with self.assertRaises(MemoryError) as raised:
                with gate.hold('203.0.113.1'):
                    self.fail('no slot was free')
        self.assertEqual((seen, raised.exception.code), (['login_busy'], 'login_busy'))

    def test_the_wait_is_bounded_in_time_and_the_ip_is_not_left_registered(self):
        clock, seen = Clock(), []

        def wait_on(cond, timeout):
            seen.append(timeout)
            clock.now += timeout  # the whole remaining wait passes
        gate = passwords.LoginGate(1, wait=2.0, clock=clock, wait_on=wait_on)
        with gate.hold('192.0.2.1'):
            with self.assertRaises(MemoryError):
                with gate.hold('192.0.2.2'):
                    self.fail('no slot was free')
            self.assertEqual(seen, [2.0])
        with gate.hold('192.0.2.2'):  # the refused IP was forgotten
            pass

    def test_a_global_wait_timeout_releases_the_account_and_ip(self):
        gate = passwords.LoginGate(1, wait=0, clock=Clock(), wait_on=no_wait)
        with gate.hold('192.0.2.1', ('username', 'alba')):
            with self.assertRaises(MemoryError) as raised:
                with gate.hold('192.0.2.2', ('username', 'ana')):
                    self.fail('no global slot was free')
            self.assertEqual(raised.exception.code, 'login_busy')
        with gate.hold('192.0.2.3', ('username', 'ana')):
            pass
        with gate.hold('192.0.2.2'):
            pass

    def test_aliases_wait_in_arrival_order_without_using_the_other_slot(self):
        from concurrent.futures import ThreadPoolExecutor

        waiting = threading.Condition()
        arrivals, entered = set(), []
        owners = ('username', 'ana'), ('actor', 'ana-id')

        def wait_on(cond, timeout):
            with waiting:
                arrivals.add(threading.get_ident())
                waiting.notify_all()
            cond.wait(timeout)

        gate = passwords.LoginGate(2, clock=Clock(), wait_on=wait_on)

        def attempt(number, *accounts):
            with gate.hold(f'192.0.2.{number}', *accounts):
                entered.append(number)

        with ThreadPoolExecutor(max_workers=3) as threads:
            with gate.hold('192.0.2.1', owners[0]):
                futures = []
                for number, accounts in ((2, owners), (3, owners[:1]), (4, owners[1:])):
                    futures.append(threads.submit(attempt, number, *accounts))
                    with waiting:
                        self.assertTrue(waiting.wait_for(lambda: len(arrivals) == number - 1, timeout=2))
                self.assertEqual(entered, [])
                self.assertEqual(gate._waiting, 0)
                attempt(5, ('username', 'bea'))
            for future in futures:
                future.result(timeout=5)
        self.assertEqual(entered[0:2], [5, 2])
        self.assertCountEqual(entered[2:], [3, 4])

    def test_account_and_global_waits_share_a_deadline(self):
        clock, waits = Clock(), []

        def wait_on(cond, timeout):
            waits.append(timeout)
            if len(waits) == 1:
                clock.now += 1
                held.close()
                cleanup.enter_context(replacement)
            else:
                clock.now += timeout

        gate = passwords.LoginGate(1, wait=2, clock=clock, wait_on=wait_on)
        account = ('username', 'ana')
        current = gate.hold('192.0.2.1', account)
        replacement = gate.hold('192.0.2.2', ('username', 'bea'))
        with contextlib.ExitStack() as cleanup:
            held = cleanup.enter_context(contextlib.ExitStack())
            held.enter_context(current)
            with self.assertRaises(MemoryError) as raised:
                with gate.hold('192.0.2.3', account):
                    self.fail('no global slot was free')
            self.assertEqual(raised.exception.code, 'login_busy')
            self.assertEqual(waits, [2, 1])
        with gate.hold('192.0.2.3', account):
            pass

    def test_a_slot_is_given_back_when_the_work_inside_fails(self):
        gate = passwords.LoginGate(1, wait=0.0, clock=Clock(), wait_on=no_wait)
        with self.assertRaises(RuntimeError):
            with gate.hold('192.0.2.1'):
                raise RuntimeError('boom')
        with gate.hold('192.0.2.1'):
            pass

    def test_login_busy_is_a_503_with_retry_after_and_a_fixed_message(self):
        gate = passwords.LoginGate(1, wait=0.0, clock=Clock(), wait_on=no_wait)
        with gate.hold('192.0.2.1'):
            with self.assertRaises(MemoryError) as raised:
                with gate.hold('192.0.2.2'):
                    pass
        error = raised.exception
        self.assertEqual((error.code, error.status_code, error.retry_after), ('login_busy', 503, 2))
        self.assertNotIn('192.0.2', error.message)

    def test_the_slots_come_from_settings_and_default_to_two(self):
        from memory_platform.config import DEFAULT_LOGIN_CONCURRENCY, Settings, login_concurrency
        self.assertEqual((DEFAULT_LOGIN_CONCURRENCY, Settings('unused').login_concurrency, login_concurrency({})), (2, 2, 2))
        self.assertEqual(login_concurrency({'MEMORY_LOGIN_CONCURRENCY': '3'}), 3)
        for bad in ('0', '-1', 'two', '', '2.5', '33', ' '):
            with self.assertRaises(ValueError, msg=repr(bad)):
                login_concurrency({'MEMORY_LOGIN_CONCURRENCY': bad})
        with self.assertRaises(ValueError):
            Settings('unused', login_concurrency=0)

    def test_the_app_builds_the_gate_with_the_slots_of_settings(self):
        from memory_platform.app import create_app
        from memory_platform.config import Settings
        from unittest.mock import Mock
        with patch.object(passwords, 'GATE', passwords.GATE):  # restored afterwards: create_app rebinds it
            create_app(Settings('unused', login_concurrency=3), Mock(), Mock(), Mock())
            self.assertEqual(passwords.GATE.slots, 3)
            create_app(Settings('unused'), Mock(), Mock(), Mock())
            self.assertEqual(passwords.GATE.slots, 2)


class GateSchedule:
    """Observe when real contenders sleep or enter, and control specific wakeups."""
    def __init__(self, case, slots, *, clock=time.monotonic):
        self.case = case
        self.local = threading.local()
        self.events = {}
        self.before_wait = {}
        self.after_wait = {}
        self.workers = ThreadPoolExecutor(max_workers=20)
        case.addCleanup(self.workers.shutdown)
        self.gate = passwords.LoginGate(slots, wait=2.0, clock=clock, wait_on=self.wait)

    @staticmethod
    def pause(condition, until):
        condition.release()
        try:
            if not until.wait(5):
                raise AssertionError('test did not release a paused contender')
        finally:
            condition.acquire()

    def wait(self, condition, timeout):
        name = self.local.name
        self.events[name].put('waiting')
        if name in self.before_wait:
            self.pause(condition, self.before_wait.pop(name))
        else:
            condition.wait(timeout)
        if name in self.after_wait:
            self.pause(condition, self.after_wait.pop(name))

    def start(self, name, *accounts):
        self.events[name] = queue.Queue()

        def run():
            self.local.name = name
            try:
                with self.gate.hold(name, *accounts):
                    self.events[name].put('entered')
            except MemoryError as error:
                self.events[name].put((error.status_code, error.code))
        return self.workers.submit(run)

    def expect(self, name, event, timeout=1, *, rewakes=False):
        try:
            deadline = time.monotonic() + timeout
            seen = self.events[name].get(timeout=timeout)
            while rewakes and seen == 'waiting':
                seen = self.events[name].get(timeout=max(0, deadline - time.monotonic()))
        except queue.Empty:
            self.case.fail(f'{name} did not report {event!r} within {timeout}s')
        self.case.assertEqual(seen, event, name)


class GateQueueTests(unittest.TestCase):
    BUSY = (503, 'login_busy')
    NAME = ('username', 'ana')
    ACTOR = ('actor', 'ana-id')
    OTHER = ('username', 'zoe')

    def test_account_waiters_hold_at_most_four_times_slots_in_addition_to_global_capacity(self):
        slots = 2
        schedule = GateSchedule(self, slots)
        gate = schedule.gate
        with gate.hold('holder-a', self.NAME), gate.hold('holder-b', self.OTHER):
            for i in range(4 * slots):
                name = f'account-{i}'
                schedule.start(name, self.NAME if i % 2 else self.OTHER)
                schedule.expect(name, 'waiting')
            for i in range(slots):
                name = f'global-{i}'
                schedule.start(name, ('username', name))
                schedule.expect(name, 'waiting')
            extra = [f'excess-{i}' for i in range(4)]
            for name in extra:
                schedule.start(name, self.NAME, self.ACTOR)
            for name in extra:
                schedule.expect(name, self.BUSY, timeout=0.5)
            with gate._cond:
                self.assertEqual(len(gate._ips), 6 * slots)
                self.assertEqual((gate._using, gate._waiting), (slots, slots))
                self.assertTrue(gate._ips.isdisjoint(extra))

    def test_releasing_a_slot_wakes_the_global_waiter_behind_an_account_waiter(self):
        schedule = GateSchedule(self, 2)
        with schedule.gate.hold('holder-x', self.NAME):
            with schedule.gate.hold('holder-y', self.OTHER):
                schedule.start('account', self.NAME)
                schedule.expect('account', 'waiting')
                schedule.start('global', ('username', 'other'))
                schedule.expect('global', 'waiting')
            schedule.expect('global', 'entered', timeout=0.5)
        schedule.expect('account', 'entered', rewakes=True)

    def test_expired_ticket_wakes_the_next_contender_for_its_free_alias(self):
        clock = Clock()
        schedule = GateSchedule(self, 2, clock=clock)
        expire = schedule.before_wait['early'] = threading.Event()
        with schedule.gate.hold('holder', self.ACTOR):
            schedule.start('early', self.ACTOR, self.NAME)
            try:
                schedule.expect('early', 'waiting')
                clock.now = 1.0
                schedule.start('next', self.NAME)
                schedule.expect('next', 'waiting')
                clock.now = 2.0
            finally:
                expire.set()
            schedule.expect('early', self.BUSY)
            schedule.expect('next', 'entered', timeout=0.5)

    def test_expiring_the_last_ticket_removes_all_empty_account_queues(self):
        gate = passwords.LoginGate(2, wait=0.0, clock=Clock(), wait_on=no_wait)
        with gate.hold('holder', self.NAME):
            with self.assertRaises(MemoryError) as raised:
                with gate.hold('queued', self.ACTOR, self.NAME):
                    self.fail('expired ticket entered')
            self.assertEqual(raised.exception.code, 'login_busy')
            self.assertEqual(gate._account_queues, {})

    def test_global_rejection_wakes_the_next_account_contender(self):
        schedule = GateSchedule(self, 1)
        resume_global = schedule.after_wait['global'] = threading.Event()
        resume_first = schedule.after_wait['first'] = threading.Event()
        try:
            with schedule.gate.hold('holder', self.NAME):
                schedule.start('global', self.OTHER)
                schedule.expect('global', 'waiting')
                schedule.start('first', self.NAME)
                schedule.expect('first', 'waiting')
                schedule.start('next', self.NAME)
                schedule.expect('next', 'waiting')
            schedule.expect('next', 'waiting')
            resume_first.set()
            schedule.expect('first', self.BUSY)
            schedule.expect('next', self.BUSY, timeout=0.5)
        finally:
            resume_first.set()
            resume_global.set()
        schedule.expect('global', 'entered')

    def test_later_password_change_cannot_overtake_a_login_with_only_the_name(self):
        schedule = GateSchedule(self, 2)
        resume_login = schedule.after_wait['login'] = threading.Event()
        try:
            with schedule.gate.hold('holder', self.NAME):
                schedule.start('login', self.NAME)
                schedule.expect('login', 'waiting')
                schedule.start('change', self.ACTOR, self.NAME)
                schedule.expect('change', 'waiting')
            # The later request reacquires the lock first, but needs both aliases.
            schedule.expect('change', 'waiting')
        finally:
            resume_login.set()
        schedule.expect('login', 'entered')
        schedule.expect('change', 'entered')


class LoginPoolTests(unittest.TestCase):
    def test_same_account_waiters_leave_workers_for_health_and_authenticated_get(self):
        from anyio.to_thread import current_default_thread_limiter
        from fastapi.testclient import TestClient
        from memory_platform.app import create_app
        from memory_platform.config import Settings

        async def pool_size():
            return current_default_thread_limiter().total_tokens

        origin = 'http://127.0.0.1:5173'
        conn = Mock()
        conn.execute.side_effect = lambda sql, *args: Mock(fetchone=lambda: {'id': 'attempt'} if sql.startswith('INSERT') else None)
        store = Mock()
        store.transaction.side_effect = lambda: contextlib.nullcontext(conn)
        store.capabilities.return_value = {'actions': [], 'delegate': {}}  # what `/v1/auth/me` publishes (T-72)
        auth = Auth(store, (origin,))
        deriving, release = threading.Event(), threading.Event()

        def slow_derivation(*args):
            deriving.set()
            if not release.wait(10):
                raise AssertionError('test did not release the derivation')
            return b''

        def timed_get(path):
            start = time.monotonic()
            response = client.get(path, headers={'Authorization': 'Bearer pool-test'})
            return path, response.status_code, time.monotonic() - start

        settings = Settings('', allowed_origins=(origin,), trusted_proxies=('127.0.0.1/32',), mount_mcp=False)
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(passwords, 'GATE', passwords.GATE))
            app = create_app(settings, store=store, auth=auth)
            stack.enter_context(patch('memory_platform.auth.limits.check_ip', return_value=None))
            stack.enter_context(patch('memory_platform.auth.limits.user_failures', return_value=0))
            stack.enter_context(patch.object(passwords, '_derive', side_effect=slow_derivation))
            bearer = stack.enter_context(patch.object(auth, 'authenticate_bearer', return_value={'id': 'reader', 'credential_type': 'bearer'}))
            client = stack.enter_context(TestClient(app, client=('127.0.0.1', 12345)))
            count = client.portal.call(pool_size)
            workers = stack.enter_context(ThreadPoolExecutor(max_workers=count + 2))
            reached = threading.Condition()
            buckets = set()
            real_enter = passwords.GATE._enter

            def enter(ip, accounts):
                with reached:
                    buckets.add(ip)
                    reached.notify_all()
                return real_enter(ip, accounts)

            def login(i):
                return client.post('/v1/auth/login', json={'username': 'ana', 'password': PASSWORD},
                                   headers={'Origin': origin, 'X-Forwarded-For': f'2001:db8:0:{i:x}::1'})

            stack.enter_context(patch.object(passwords.GATE, '_enter', side_effect=enter))
            try:
                logins = [workers.submit(login, i) for i in range(1, count + 1)]
                self.assertTrue(deriving.wait(5))
                with reached:
                    self.assertTrue(reached.wait_for(lambda: len(buckets) == count, timeout=5))
                checks = [workers.submit(timed_get, path) for path in ('/health/live', '/v1/auth/me')]
                timings = [check.result(timeout=5) for check in checks]
            finally:
                release.set()
            statuses = [request.result(timeout=10).status_code for request in logins]
        print('Login pool probe:', ', '.join(f'{path} {elapsed:.3f}s' for path, _, elapsed in timings), flush=True)
        for path, status, elapsed in timings:
            with self.subTest(path=path):
                self.assertEqual(status, 200)
                self.assertLess(elapsed, 0.5)
        bearer.assert_called_once_with('pool-test')
        self.assertIn(503, statuses)


class BusyLoginTests(Fixture):
    """Through `Auth.login` and the HTTP routes: a full gate answers 503 and writes nothing in `login_attempts`."""
    def busy_gate(self):
        gate = passwords.LoginGate(1, wait=0.0, clock=Clock(), wait_on=no_wait)
        taken = gate.hold('198.51.100.99')
        taken.__enter__()
        self.addCleanup(taken.__exit__, None, None, None)
        return gate

    def attempts(self):
        with self.psycopg.connect(self.dsn) as c:
            return c.execute('SELECT count(*) FROM memory.login_attempts').fetchone()[0]

    def test_four_client_ips_using_one_valid_account_leave_a_slot_for_another_account(self):
        from concurrent.futures import ThreadPoolExecutor
        from memory_platform import auth as auth_module

        gate = passwords.LoginGate(2, wait=0.25)
        first = threading.Event()
        second = threading.Event()
        release = threading.Event()
        check = auth_module.check_login
        entered = []

        def verify(password, encoded):
            if password == PASSWORD:
                entered.append(encoded)
                (first if len(entered) == 1 else second).set()
                if not release.wait(10):
                    raise AssertionError('The fixture did not release its login')
            return check(password, encoded)

        def login(number):
            results = []
            for _ in range(1 if number == 1 else 3):
                try:
                    results.append(self.auth.login('ana', PASSWORD, f'192.0.2.{number}')['actor']['username'])
                except MemoryError as error:
                    results.append(error.code)
            return results

        with patch.object(passwords, 'TARGET', passwords.DEFAULT_PARAMS):
            self.set_hash(passwords.hash_password(PASSWORD))
            self.set_hash(passwords.hash_password('root-password-123'), 'root-user')
            with patch.object(passwords, 'GATE', gate), patch.object(auth_module, 'check_login', verify), ThreadPoolExecutor(max_workers=4) as threads:
                held = threads.submit(login, 1)
                try:
                    self.assertTrue(first.wait(5))
                    contenders = [threads.submit(login, number) for number in range(2, 5)]
                    # With the regression, a second same-account login holds the other slot.
                    for future in contenders:
                        if second.is_set():
                            break
                        try:
                            future.result(timeout=0.5)
                        except TimeoutError:
                            break
                    try:
                        other = self.auth.login('root-user', 'root-password-123', '198.51.100.1')
                    except MemoryError as error:
                        self.fail(f'A different account received {error.code}')
                    self.assertEqual(other['actor']['username'], 'root-user')
                    self.assertEqual([future.result(timeout=5) for future in contenders], [['login_busy'] * 3] * 3)
                finally:
                    release.set()
                self.assertEqual(held.result(timeout=5), ['ana'])
        self.assertEqual(len(entered), 1)

    def test_a_busy_login_is_a_503_that_does_not_count_as_a_failure_and_derives_nothing(self):
        with patch.object(passwords, 'GATE', self.busy_gate()), Derivations() as spy:
            with self.assertRaises(MemoryError) as raised:
                self.auth.login('ana', 'another-password-123', '192.0.2.50')
        self.assertEqual((raised.exception.code, raised.exception.status_code), ('login_busy', 503))
        self.assertEqual((self.attempts(), spy.calls), (0, []))

    def test_an_ip_blocked_by_failures_gets_429_without_touching_the_gate(self):
        with self.psycopg.connect(self.dsn) as c:
            for _ in range(10):
                c.execute("INSERT INTO memory.login_attempts(username,client_ip) VALUES('ana','192.0.2.60')")
        with patch.object(passwords, 'GATE', self.busy_gate()), Derivations() as spy:
            with self.assertRaises(MemoryError) as raised:
                self.auth.login('ana', PASSWORD, '192.0.2.60')
        self.assertEqual((raised.exception.code, raised.exception.status_code, spy.calls), ('rate_limited', 429, []))

    def test_the_http_login_and_user_creation_answer_503_with_the_header(self):
        from fastapi.testclient import TestClient
        from memory_platform.app import create_app
        from memory_platform.config import Settings
        origin = 'http://127.0.0.1:5173'
        key = self.store.create_key(self.admin, {'name': 'admin', 'project_ids': ['p1'], 'scopes': ['read', 'admin']})
        body = {'username': 'new-user', 'password': 'another-password-123', 'project_ids': ['p1'], 'scopes': ['read']}
        with patch.object(passwords, 'GATE', passwords.GATE):  # create_app rebinds the gate: the busy one is put after it
            app = create_app(Settings(self.dsn, allowed_origins=(origin,), mount_mcp=False), store=self.store, auth=self.auth)
        with patch.object(passwords, 'GATE', self.busy_gate()), TestClient(app) as client:
            login = client.post('/v1/auth/login', json={'username': 'ana', 'password': PASSWORD}, headers={'Origin': origin})
            self.assertEqual((login.status_code, login.json()['error']['code'], login.headers['Retry-After']), (503, 'login_busy', '2'))
            created = client.post('/v1/users', json=body, headers={'Authorization': 'Bearer ' + key['token']})
            self.assertEqual((created.status_code, created.json()['error']['code'], created.headers['Retry-After']), (503, 'login_busy', '2'))
        self.assertEqual(self.attempts(), 0)
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(c.execute("SELECT count(*) FROM memory.actors WHERE username='new-user'").fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()
