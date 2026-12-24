"""Taking the access of a person away withdraws the project it was offered, in the same transaction, and a member may leave on its own (T-92, CA-11, CA-12). Without a database: which statements the
writers run and in what order. `MemberTests` and `ProjectOwnerTests` (test_access_authz.py) prove the same with PostgreSQL."""
import unittest
from contextlib import nullcontext
from unittest.mock import patch

from memory_platform.errors import Forbidden, MemoryError, NotFound
from memory_platform.store_access import AccessMixin
from memory_platform.store_auth import AuthMixin


class Rows(list):
    def fetchall(self):
        return list(self)

    def fetchone(self):
        return self[0] if self else None

    rowcount = 0


class Database:
    """The little the writers of a member read: one project of Ana, its grants and its offer."""
    def __init__(self, grants, offered_to=None, admins=()):
        self.grants, self.offered_to, self.admins, self.seen = grants, offered_to, admins, []

    def execute(self, query, params=()):
        sql = ' '.join(query.split())
        self.seen.append((sql, params))
        if sql.startswith('UPDATE memory.projects SET offer_to=NULL'):
            found = Rows([{'id': 'p'}] if self.offered_to and self.offered_to == params[0] and (params[1] is None or 'p' in params[1]) else [])
            self.offered_to = None if found else self.offered_to
            return found
        if sql.startswith('DELETE FROM memory.project_grants'):
            self.grants.pop(params[0], None)
        elif 'FROM memory.project_grants g JOIN memory.projects p' in sql:
            return Rows([{'project_id': 'p'}] if self.grants.get(params[0]) and params[0] != 'ana' else [])
        elif 'FROM memory.project_grants' in sql:
            return Rows([{'project_id': 'p', 'permission': name} for name in self.grants.get(params[0], ())])
        elif 'WHERE offer_to=%s' in sql:
            return Rows([{'id': 'p'}] if self.offered_to == params[0] else [])
        elif sql.startswith('SELECT id FROM memory.projects WHERE owner_actor_id'):
            return Rows([{'id': 'p'}] if params[0] == 'ana' else [])
        elif 'FROM memory.projects' in sql:
            return Rows([{'id': 'p', 'owner_actor_id': 'ana', 'personal': False}])
        elif 'FROM memory.actors' in sql:
            return Rows([{'id': one, 'username': one, 'disabled': False} for one in sorted(set(params[0]))])
        return Rows()

    def at(self, text):
        return next(index for index, (sql, _) in enumerate(self.seen) if text in sql)


class Store(AccessMixin, AuthMixin):
    def __init__(self, database):
        self.database, self.events = database, []

    def transaction(self):
        return nullcontext(self.database)

    def _active(self, c, actor):
        return {'is_admin': actor['id'] in c.admins, 'disabled': False}, actor.get('key')

    def _access_changed(self, c, actor, action, project_id=None, resource_id=None):
        self.events.append((action, actor['id'], project_id, resource_id))


def cached(_c, _key, read):
    return read()


class MemberExitTests(unittest.TestCase):
    def setUp(self):
        for name, double in (('store_auth._cached', cached), ('store_access.invalidate_auth', lambda c: c.seen.append(('INVALIDATE', ())))):
            change = patch('memory_platform.' + name, double)
            change.start()
            self.addCleanup(change.stop)

    def store(self, grants=None, **more):
        return Store(Database({'ana': ['admin'], 'bea': ['read'], **(grants or {})}, **more))

    @staticmethod
    def session(name):
        return {'id': name, 'username': name, 'credential_type': 'session'}

    def test_removing_a_member_withdraws_the_offer_it_had_before_its_own_event(self):
        store = self.store(offered_to='bea')
        store.remove_member(self.session('ana'), 'p', 'bea')
        self.assertIsNone(store.database.offered_to)
        self.assertEqual([event[0] for event in store.events], ['project.offer_withdrawn', 'member.removed'])
        self.assertEqual(store.events[0], ('project.offer_withdrawn', 'ana', 'p', 'bea'))
        project, people = store.database.at('FROM memory.projects WHERE id=%s FOR NO KEY UPDATE'), store.database.at('FROM memory.actors WHERE id=ANY(%s) ORDER BY id FOR NO KEY UPDATE')
        self.assertLess(project, people)
        self.assertLess(people, store.database.at('UPDATE memory.projects SET offer_to=NULL'))

    def test_the_offer_of_another_person_stays(self):
        store = self.store({'cai': ['read']}, offered_to='cai')
        store.remove_member(self.session('ana'), 'p', 'bea')
        self.assertEqual((store.database.offered_to, [event[0] for event in store.events]), ('cai', ['member.removed']))

    def test_replacing_the_grants_withdraws_the_offers_of_the_projects_it_takes_away(self):
        store = self.store(offered_to='bea', admins=('root',))
        store.replace_grants(self.session('root'), 'bea', [])
        self.assertIsNone(store.database.offered_to)
        self.assertEqual([event[0] for event in store.events], ['project.offer_withdrawn', 'grants.replaced'])
        # The order of every writer of offers: the lock of the administrators, the projects, the people.
        order = [store.database.at(text) for text in ('pg_advisory_xact_lock(', 'WHERE offer_to=%s ORDER BY id FOR NO KEY UPDATE', 'FROM memory.actors WHERE id=ANY(%s) ORDER BY id FOR NO KEY UPDATE', 'INVALIDATE',
                                                      'UPDATE memory.projects SET offer_to=NULL')]
        self.assertEqual(order, sorted(order))

    def test_replacing_the_grants_keeps_the_offer_of_a_project_the_person_keeps_or_never_had(self):
        for grants, wanted in (({}, [{'project_id': 'p', 'permissions': ['write']}]), ({'bea': []}, [])):
            with self.subTest(grants=grants):
                store = self.store(grants, offered_to='bea', admins=('root',))
                store.replace_grants(self.session('root'), 'bea', wanted)
                self.assertEqual((store.database.offered_to, [event[0] for event in store.events]), ('bea', ['grants.replaced']))

    def test_a_member_that_does_not_administer_leaves_with_its_session(self):
        store = self.store()
        self.assertEqual(store.remove_member(self.session('bea'), 'p', 'bea'), {'project_id': 'p', 'actor_id': 'bea', 'removed': True})
        self.assertNotIn('bea', store.database.grants)
        self.assertEqual([event[:3] for event in store.events], [('member.removed', 'bea', 'p')])

    def test_leaving_is_only_for_oneself_with_a_session_and_never_for_the_owner(self):
        store = self.store({'cai': ['read']})
        with self.assertRaises(Forbidden):
            store.remove_member(self.session('bea'), 'p', 'cai')
        for credential in ('bearer', 'bootstrap'):
            with self.subTest(credential=credential), self.assertRaises(Forbidden):
                store.remove_member({**self.session('bea'), 'credential_type': credential, 'key': {'project_ids': ['p'], 'scopes': ['read']} if credential == 'bearer' else None}, 'p', 'bea')
        with self.assertRaises(MemoryError) as error:
            store.remove_member(self.session('ana'), 'p', 'ana')
        self.assertEqual((error.exception.status_code, error.exception.code), (409, 'project_owner'))
        with self.assertRaises(NotFound):
            store.remove_member(self.session('dan'), 'p', 'dan')
        self.assertEqual(store.events, [])

    def test_the_capabilities_publish_leave_exactly_where_the_route_admits_it(self):
        store = self.store(admins=('root',))
        self.assertTrue(store._may_leave(store.database, self.session('bea'), 'p'))
        for who in ({**self.session('bea'), 'credential_type': 'bearer', 'key': {'project_ids': ['p']}}, self.session('ana'), self.session('dan'), self.session('root')):
            self.assertFalse(store._may_leave(store.database, who, 'p'), who)


class OfferInfoTests(unittest.TestCase):
    def test_the_offer_says_who_makes_it_with_the_name_the_members_have(self):
        class At:
            @staticmethod
            def isoformat():
                return '2026-12-24T09:00:00+00:00'
        row = {'offer_to': 'bea', 'offer_by': 'ana', 'offer_at': At}
        self.assertEqual(AuthMixin._offer_info({**row, 'offer_by_username': 'ana@example.com'})['by_username'], 'ana@example.com')
        self.assertNotIn('by_username', AuthMixin._offer_info(row), 'whoever made the offer already knows')


if __name__ == '__main__':
    unittest.main()
