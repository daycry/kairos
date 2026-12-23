"""`store.create_user` (no route calls it until the invitations of T-47): who may create an account, and two creations of one name at once."""
from unittest.mock import patch

from memory_platform import store_auth
from memory_platform.errors import Conflict, Forbidden, Unauthorized
from memory_platform.tests import accounts


class CreateUserTests(accounts.Fixture):
    USER = {'username': 'newbie', 'project_ids': ['p1'], 'scopes': ['read']}

    def bearer(self, *scopes):
        key = self.store.create_key(self.admin, {'name': 'k', 'project_ids': ['p1'], 'scopes': list(scopes)})
        return self.auth.authenticate_bearer(key['token']), key['id']

    def rows(self, query, *args):
        with self.psycopg.connect(self.dsn) as c:
            return [row[0] for row in c.execute(query, args)]

    def created(self):
        return self.rows("SELECT id FROM memory.actors WHERE username='newbie'"), self.rows("SELECT resource_id FROM memory.audit_events WHERE action='user.created' AND resource_id<>%s", self.ana)

    def setUp(self):
        super().setUp()
        self.ana = self.rows("SELECT id FROM memory.actors WHERE username='ana'")[0]

    def test_who_may(self):
        with self.assertRaises(Forbidden):
            self.store.create_user(self.bearer('read')[0], self.USER)
        actor, key = self.bearer('read', 'admin')
        with self.assertRaises(Conflict):
            self.store.create_user(actor, {**self.USER, 'username': 'ana'})
        self.store.revoke_key(self.admin, key)
        with self.assertRaises(Unauthorized):
            self.store.create_user(actor, self.USER)
        self.assertEqual(self.created(), ([], []))
        made = self.store.create_user(self.bearer('read', 'admin')[0], self.USER)['id']
        self.assertEqual(self.created(), ([made], [made]))

    def test_a_username_taken_between_the_check_and_the_insert_is_a_conflict(self):
        real, landed = store_auth.new_id, []

        def rival():
            if not landed:
                landed.append(True)
                with self.psycopg.connect(self.dsn) as c:
                    c.execute("INSERT INTO memory.actors(id,username,password_hash) VALUES('u-rival','newbie','!')")
            return real()
        with patch.object(store_auth, 'new_id', rival), self.assertRaises(Conflict):
            self.store.create_user(self.admin, self.USER)
        self.assertEqual(self.created(), (['u-rival'], []), 'the rival stays and the creation that lost writes nothing')


class AccessChangedTests(accounts.Fixture):
    """`_access_changed` audits and empties the permission cache of the transaction that changed access: by construction, for every writer that ends in it."""
    def test_it_writes_the_event_and_empties_the_cache(self):
        with self.store.transaction() as c:
            self.store._active(c, self.admin)
            self.assertTrue(getattr(c, '_kairos_auth'), 'the permission cache holds what was resolved')
            self.store._access_changed(c, self.admin, 'access.tested', project_id='p1', resource_id='r1')
            self.assertEqual(getattr(c, '_kairos_auth'), {}, 'emptied after the change')
        with self.psycopg.connect(self.dsn) as c:
            row = c.execute("SELECT project_id,resource_id FROM memory.audit_events WHERE action='access.tested'").fetchone()
        self.assertEqual(row, ('p1', 'r1'))
