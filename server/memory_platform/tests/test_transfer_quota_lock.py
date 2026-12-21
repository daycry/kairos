"""Ownership acceptance must recheck the session and sender after all waits."""
import unittest
from contextlib import nullcontext
from unittest.mock import MagicMock, patch

from memory_platform.errors import Forbidden, MemoryError, Unauthorized
from memory_platform.store_access import AccessMixin
from memory_platform.store_auth import AuthMixin


class Store(AccessMixin, AuthMixin):
    pass


class TransferQuotaLockTests(unittest.TestCase):
    def setUp(self):
        self.store = Store()
        self.c = MagicMock()
        self.store.transaction = lambda: nullcontext(self.c)
        self.actor = {'id': 'receiver', 'credential_type': 'session'}
        self.store._active = MagicMock(return_value=({'is_admin': False}, None))
        self.store._received_offers = MagicMock(return_value={'valid': True})
        self.store._access_changed = MagicMock()
        self.store.projects_per_user = 5
        self.used = 0
        self.statements = []

        def execute(sql, params):
            self.statements.append(sql)
            cursor = MagicMock()
            cursor.fetchone.return_value = {'owner_actor_id': 'owner', 'offer_by': 'owner', 'n': self.used}
            return cursor

        self.c.execute.side_effect = execute
        invalidate = patch('memory_platform.store_access.invalidate_auth', side_effect=lambda c: self.statements.append('INVALIDATE'))
        invalidate.start()
        self.addCleanup(invalidate.stop)

    def accept(self):
        return self.store.transfer_project(self.actor, 'p')

    def test_offer_to_current_owner_writes_nothing(self):
        self.store._transfer_authorize = MagicMock()
        self.store._lock_member = MagicMock(return_value={'disabled': False})
        self.c.execute.side_effect = None
        self.c.execute.return_value.fetchone.return_value = {
            'personal': False, 'owner_actor_id': 'owner'}
        self.store._offer_info = MagicMock()
        for sender in ('owner', 'global-admin'):
            with self.subTest(sender=sender), self.assertRaises(MemoryError) as error:
                self.store.offer_project({'id': sender}, 'p', 'owner')
            self.assertEqual((error.exception.status_code, error.exception.code), (409, 'offer_to_owner'))
        self.store._access_changed.assert_not_called()
        self.assertFalse(any(call.args[0].startswith('UPDATE') for call in self.c.execute.call_args_list))

    def test_disable_withdraws_each_received_offer_as_operator(self):
        self.c.execute.side_effect = None
        cursor = self.c.execute.return_value
        cursor.fetchone.return_value = {'username': 'bea', 'is_admin': False}
        cursor.fetchall.return_value = [{'id': 'p'}, {'id': 'q'}]
        self.store._set_disabled(self.c, None, 'receiver', True)
        for project in ('p', 'q'):
            self.store._access_changed.assert_any_call(
                self.c, {'id': None}, 'project.offer_withdrawn', project, 'receiver')

    def test_invalid_offer_does_not_add_a_project_to_capabilities(self):
        self.store._global_admin = self.store._issue_users = MagicMock()
        self.store._visible_projects = MagicMock(return_value=[])
        self.store._project_quota = MagicMock(return_value=None)
        self.store._received_offers.return_value = [
            {'id': 'p', 'valid': False, 'offer_to': 'receiver', 'offer_by': 'owner', 'offer_at': MagicMock()}]
        self.assertNotIn('p', self.store._capabilities(self.c, self.actor)['projects'])

    def test_project_then_ordered_actors_then_quota_then_reauthorization(self):
        self.assertEqual(self.accept()['owner_actor_id'], 'receiver')
        for sql, part in zip(self.statements, ('FOR NO KEY UPDATE', 'ORDER BY id FOR NO KEY UPDATE', 'pg_advisory_xact_lock',
                                               'INVALIDATE', 'SELECT count(*)', 'UPDATE memory.projects', 'INSERT INTO')):
            self.assertIn(part, sql)
        self.assertEqual(len(self.statements), 7)
        self.assertEqual(self.store._active.call_count, 4)
        self.store._access_changed.assert_called_once()

    def test_receiver_admin_status_after_waits_decides_quota(self):
        for before in (True, False):
            with self.subTest(before=before):
                self.used = 5
                self.store._active.side_effect = [({'is_admin': before}, None)] + [({'is_admin': not before}, None)] * 3
                if before:
                    with self.assertRaises(MemoryError) as error:
                        self.accept()
                    self.assertEqual(error.exception.code, 'project_quota_exceeded')
                    self.store._access_changed.assert_not_called()
                else:
                    self.assertEqual(self.accept()['owner_actor_id'], 'receiver')

    def test_revocation_during_wait_cannot_transfer(self):
        self.store._active.side_effect = [({}, None), Unauthorized()]
        with self.assertRaises(Unauthorized):
            self.accept()
        self.assertEqual(self.statements[-1], 'INVALIDATE')
        self.store._access_changed.assert_not_called()

    def test_invalid_sender_cannot_transfer(self):
        self.store._received_offers.return_value = {'valid': False}
        with self.assertRaises(MemoryError) as error:
            self.accept()
        self.assertEqual(error.exception.code, 'invalid_owner_offer')
        self.store._access_changed.assert_not_called()

    def test_keys_and_bootstrap_never_answer(self):
        for kind in ('bootstrap', 'bearer'):
            self.actor['credential_type'] = kind
            for reply in (self.store.transfer_project, self.store.decline_project):
                with self.assertRaises(Forbidden):
                    reply(self.actor, 'p')
        self.assertEqual(self.statements, [])
