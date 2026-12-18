"""T-14 fix2: the quota of the receiver of a transfer is decided by the SECOND authorization, after the waits, and is counted under its lock.

A global administrator that loses the role between the two checks is a plain owner by the second one: its transfer counts the quota, and so it takes the lock first.
T-14 fix3 (CWE-367): that late lock is one more wait, so the cache is emptied and the caller authorized once more after it: a caller revoked during the wait does not transfer.
No database: the statements are recorded, and the authorization answers are the ones of the case."""
import unittest
from contextlib import contextmanager
from unittest.mock import patch

from memory_platform.errors import Forbidden
from memory_platform.store_access import AccessMixin


class Result:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class Connection:
    def __init__(self):
        self.statements = []

    def execute(self, sql, params=None):
        self.statements.append(sql)
        if 'FROM memory.actors' in sql:
            return Result({'id': 'receiver', 'disabled': False})
        if 'SELECT owner_actor_id FROM' in sql:
            return Result({'owner_actor_id': 'owner'})
        if 'SELECT owner_actor_id,personal' in sql:
            return Result({'owner_actor_id': 'old', 'personal': False})
        if 'SELECT count(*)' in sql:
            return Result({'n': 0})
        return Result(None)


class Store(AccessMixin):
    projects_per_user = 5

    def __init__(self, administrator, delegate=()):
        self.administrator = iter(administrator)
        self.delegate = iter(delegate)
        self.connection = Connection()

    @contextmanager
    def transaction(self):
        yield self.connection

    def _active(self, c, actor):
        return None, None

    def _delegate(self, c, actor, project_ids, permissions):
        if not next(self.delegate, True):
            raise Forbidden('revoked')

    def _global_admin(self, c, actor):
        if not next(self.administrator):
            raise Forbidden('no')

    def _access_changed(self, *args, **kwargs):
        return None


class TransferQuotaLockTests(unittest.TestCase):
    def transfer(self, administrator, delegate=()):
        store = Store(administrator, delegate)
        with patch('memory_platform.store_access.invalidate_auth',
                   side_effect=lambda c: store.connection.statements.append('INVALIDATE')):
            store.transfer_project({'id': 'owner', 'credential_type': 'session'}, 'p', 'receiver')
        return store.connection.statements

    @staticmethod
    def index(statements, text):
        return next(i for i, sql in enumerate(statements) if text in sql)

    def test_an_administrator_that_loses_the_role_during_the_waits_counts_the_quota_under_its_lock(self):
        statements = self.transfer([True, False, False])
        self.assertEqual(sum('pg_advisory_xact_lock' in sql for sql in statements), 1)
        self.assertLess(self.index(statements, 'pg_advisory_xact_lock'), self.index(statements, 'SELECT count(*)'))
        self.assertLess(self.index(statements, 'FOR NO KEY UPDATE'), self.index(statements, 'pg_advisory_xact_lock'))

    def test_an_owner_takes_the_lock_once_before_the_waits(self):
        statements = self.transfer([False, False])
        self.assertEqual(sum('pg_advisory_xact_lock' in sql for sql in statements), 1)
        self.assertLess(self.index(statements, 'pg_advisory_xact_lock'), self.index(statements, 'SELECT count(*)'))

    def test_an_administrator_counts_no_quota_and_takes_no_lock(self):
        statements = self.transfer([True, True])
        self.assertFalse(any('pg_advisory_xact_lock' in sql or 'SELECT count(*)' in sql for sql in statements))

    def test_an_owner_that_becomes_the_administrator_during_the_waits_counts_no_quota(self):
        statements = self.transfer([False, True])
        self.assertFalse(any('SELECT count(*)' in sql for sql in statements))

    def test_the_late_lock_is_followed_by_an_empty_cache_and_a_new_authorization(self):
        statements = self.transfer([True, False, False])
        lock = self.index(statements, 'pg_advisory_xact_lock')
        self.assertEqual(statements[lock + 1], 'INVALIDATE')
        self.assertEqual(statements.count('INVALIDATE'), 2)
        self.assertLess(lock + 1, self.index(statements, 'SELECT count(*)'))

    def test_a_caller_revoked_during_the_wait_for_the_late_lock_does_not_transfer(self):
        store = Store([True, False, False], [True, True, False])
        with patch('memory_platform.store_access.invalidate_auth'), self.assertRaises(Forbidden):
            store.transfer_project({'id': 'owner', 'credential_type': 'session'}, 'p', 'receiver')
        self.assertFalse(any('UPDATE memory.projects' in sql or 'INSERT INTO' in sql for sql in store.connection.statements))

    def test_an_owner_that_took_the_lock_early_is_authorized_twice(self):
        statements = self.transfer([False, False])
        self.assertEqual(statements.count('INVALIDATE'), 1)


if __name__ == '__main__':
    unittest.main()
