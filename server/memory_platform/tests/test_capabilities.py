"""T-72 (CA-38 b; design.md O2 and section 6; D-05, D-06): `/v1/auth/me` publishes `capabilities`, computed by the resolver.

`capabilities` = {`actions`: the instance actions the credential may run, `delegate`: per project, the permissions it may delegate (to a new user or a new key)}.
The portal shows controls only from it; the server still decides each request. The closed table below ties each capability to its routes: an absent capability is
403 on every one of them, for every profile; a present one is not; every access route of the API is under some capability or on the reviewed list of routes that
need none; and a capability published by mistake opens nothing.
"""
import unittest
from unittest.mock import patch

from fastapi.routing import APIRoute

from memory_platform import store_auth
from memory_platform.auth import SCOPES
from memory_platform.store import Store
from memory_platform.tests import test_passwords as pw
from memory_platform.tests.test_access_users import ORIGIN, UsersFixture

ACTIONS = ('account.password', 'account.sessions', 'projects.create', 'users.list', 'users.manage')
ALL_SCOPES = sorted(SCOPES)
# The closed table capability -> routes. `{user_id}` is another user (the target), never the caller.
ACTION_ROUTES = {
    'users.list': [('GET', '/v1/users')],
    'users.manage': [('PATCH', '/v1/users/{user_id}'), ('PUT', '/v1/users/{user_id}/grants'), ('GET', '/v1/users/{user_id}/sessions'), ('POST', '/v1/users/{user_id}/sessions/revoke')],
    'projects.create': [('POST', '/v1/projects')],
    'account.sessions': [('GET', '/v1/auth/sessions'), ('POST', '/v1/auth/sessions/revoke-others')],
    'account.password': [('POST', '/v1/auth/password')],
}
# The routes that issue a credential for a project: allowed only with each permission asked under `delegate[project]`.
DELEGATE_ROUTES = [('POST', '/v1/users'), ('POST', '/v1/keys')]
# The access routes that need no capability, and why (reviewed list: a new access route must be added to a table above or here, with its reason).
NO_CAPABILITY = {
    ('POST', '/v1/auth/login'): 'proves a password; no credential yet',
    ('GET', '/v1/auth/me'): 'any live credential reads itself (and its capabilities)',
    ('POST', '/v1/auth/logout'): 'any session closes itself',
    ('GET', '/v1/keys'): 'the caller lists its own keys (the global administrator every key); decided per key, not per capability',
    ('POST', '/v1/keys/{key_id}/rotate'): 'the owner of the key or the global administrator; decided per key (404 for anyone else)',
    ('DELETE', '/v1/keys/{key_id}'): 'the owner of the key or an administrator of each of its projects; decided per key',
}


def access_routes(app):
    """Every (method, path) of the API that reads or changes access: users, sessions, passwords, keys, the identity, and the creation of projects."""
    found = set()
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        for method in route.methods - {'HEAD', 'OPTIONS'}:
            if route.path.startswith(('/v1/users', '/v1/auth/', '/v1/keys')) or (route.path == '/v1/projects' and method == 'POST'):
                found.add((method, route.path))
    return found


def unmapped(app):
    mapped = {route for routes in ACTION_ROUTES.values() for route in routes} | set(DELEGATE_ROUTES) | set(NO_CAPABILITY)
    return sorted(access_routes(app) - mapped), sorted(mapped - access_routes(app))


class CapabilitiesFixture(UsersFixture):
    """root: global administrator. bea: `read` + `admin` on p1 (project administrator). ana: `read` on p1. cai: the target of the administration routes."""
    def setUp(self):
        super().setUp()
        self.store.create_project(self.admin, {'id': 'p2', 'title': 'Project 2'})
        self.cai = self.store.create_user(self.admin, {'username': 'cai', 'password': pw.PASSWORD, 'project_ids': ['p1'], 'scopes': ['read']})['id']
        self.passwords = {'root-user': 'root-password-123', 'bea': pw.PASSWORD, 'ana': pw.PASSWORD}

    def key(self, username, scopes, project_ids=('p1',)):
        self.logins = getattr(self, 'logins', 0) + 1
        actor = self.auth.login(username, self.passwords[username], '198.51.100.%d' % self.logins)['actor']
        return self.store.create_key(actor, {'name': 'k', 'project_ids': list(project_ids), 'scopes': list(scopes)})['token']

    def profile(self, name):
        """(client, headers for a state-changing request, password of the caller or None for a key)."""
        if name == 'global administrator':
            client, headers = self.root()
            return client, headers, 'root-user'
        if name in ('project administrator', 'user'):
            username = 'bea' if name == 'project administrator' else 'ana'
            client, headers = self.session(username)
            return client, headers, username
        token = {'key of the global administrator': lambda: self.key('root-user', ALL_SCOPES), 'key of a project administrator': lambda: self.key('bea', ['read', 'admin']),
                 'read key of a project administrator': lambda: self.key('bea', ['read'])}[name]()  # a user without `admin` anywhere cannot make a key at all
        return self.client(), {'Authorization': 'Bearer ' + token}, None

    def me(self, client, headers, username):
        """`GET /v1/auth/me` as the profile; it gives a session a new CSRF token, which the state-changing requests that follow must send."""
        response = client.get('/v1/auth/me', headers=headers if username is None else None)
        self.assertEqual(response.status_code, 200, response.text)
        if username is not None:
            headers['X-CSRF-Token'] = response.json()['csrf_token']
        return response.json()

    def call(self, client, headers, method, path, username=None, project='p1', scope='read', serial=[0]):
        serial[0] += 1
        path = path.replace('{user_id}', self.cai)
        body = {('PATCH', '/v1/users/%s' % self.cai): {'disabled': True},
                ('PUT', '/v1/users/%s/grants' % self.cai): {'grants': [{'project_id': 'p1', 'permissions': ['read']}]},
                ('POST', '/v1/projects'): {'id': 'made%d' % serial[0], 'title': 'Made'},
                ('POST', '/v1/auth/password'): {'current_password': self.passwords.get(username, pw.PASSWORD), 'new_password': 'synthetic-password-456'},
                ('POST', '/v1/users'): {'username': 'new%d' % serial[0], 'password': pw.PASSWORD, 'project_ids': [project], 'scopes': [scope]},
                ('POST', '/v1/keys'): {'name': 'made', 'project_ids': [project], 'scopes': [scope]}}.get((method, path))
        response = client.request(method, path, json=body, headers=headers)
        if path == '/v1/auth/password' and response.status_code == 200:
            self.passwords[username] = body['new_password']  # the next login of this user (a key of the profile) uses the new one
        return response


PROFILES = ('global administrator', 'project administrator', 'user', 'key of the global administrator', 'key of a project administrator', 'read key of a project administrator')
EXPECTED = {
    'global administrator': (list(ACTIONS), {'p1': ALL_SCOPES, 'p2': ALL_SCOPES}),
    'project administrator': (['account.password', 'account.sessions'], {'p1': ALL_SCOPES}),  # `admin` on a project implies every permission there
    'user': (['account.password', 'account.sessions'], {}),
    'key of the global administrator': ([], {'p1': ALL_SCOPES}),  # bounded by its projects; a key never manages users nor its account
    'key of a project administrator': ([], {'p1': ['admin', 'read']}),  # bounded by its permissions
    'read key of a project administrator': ([], {}),  # no `admin` in the key: nothing to delegate
}


class CapabilitiesTests(CapabilitiesFixture):
    def test_each_profile_receives_its_capabilities_and_a_key_never_users_or_account(self):
        for name in PROFILES:
            with self.subTest(profile=name):
                client, headers, username = self.profile(name)
                capabilities = self.me(client, headers, username)['capabilities']
                actions, delegate = EXPECTED[name]
                self.assertEqual(capabilities, {'actions': actions, 'delegate': delegate})
                if username is None:
                    self.assertFalse({'users.list', 'users.manage', 'account.password', 'account.sessions'} & set(capabilities['actions']))

    def test_an_absent_action_is_403_on_each_of_its_routes_and_a_present_one_is_not(self):
        order = ('users.list', 'users.manage', 'projects.create', 'account.sessions', 'account.password')  # the change of password last: it closes nothing of this session
        for name in PROFILES:
            client, headers, username = self.profile(name)
            published = set(self.me(client, headers, username)['capabilities']['actions'])
            for action in sorted(set(ACTIONS) - published) + [a for a in order if a in published]:
                for method, path in ACTION_ROUTES[action]:
                    with self.subTest(profile=name, action=action, route=(method, path)):
                        response = self.call(client, headers, method, path, username)
                        if action in published:
                            self.assertNotIn(response.status_code, (401, 403, 404), response.text)
                        else:
                            self.assertEqual(response.status_code, 403, response.text)

    def test_the_published_delegation_is_what_the_server_allows_for_keys_and_users(self):
        for name in PROFILES:
            client, headers, username = self.profile(name)
            delegate = self.me(client, headers, username)['capabilities']['delegate']
            for project in ('p1', 'p2'):
                for scope in ALL_SCOPES:
                    allowed = scope in delegate.get(project, [])
                    with self.subTest(profile=name, project=project, scope=scope):
                        key = self.call(client, headers, 'POST', '/v1/keys', username, project, scope)
                        if allowed:
                            self.assertEqual(key.status_code, 200, key.text)
                        else:
                            self.assertIn(key.status_code, (403, 404), key.text)
                            self.assertIn(self.call(client, headers, 'POST', '/v1/users', username, project, scope).status_code, (403, 404))
            if delegate:  # one delegated user per profile that may delegate (a derivation each)
                project, scopes = sorted(delegate.items())[0]
                with self.subTest(profile=name, user=True):
                    self.assertEqual(self.call(client, headers, 'POST', '/v1/users', username, project, scopes[0]).status_code, 200)

    def test_a_capability_published_by_mistake_opens_no_route(self):
        # The mutant of the table: the resolver publishes every action and every delegation; the routes still answer 403 (or the 404 of a project not seen).
        everything = {'actions': list(ACTIONS), 'delegate': {'p1': ALL_SCOPES, 'p2': ALL_SCOPES}}
        with patch.object(Store, '_capabilities', lambda self, c, actor: everything):
            for name in ('user', 'read key of a project administrator', 'key of a project administrator'):
                client, headers, username = self.profile(name)
                self.assertEqual(self.me(client, headers, username)['capabilities'], everything)
                truly = EXPECTED[name][0]
                for action in sorted(set(ACTIONS) - set(truly)):
                    for method, path in ACTION_ROUTES[action]:
                        with self.subTest(profile=name, route=(method, path)):
                            self.assertEqual(self.call(client, headers, method, path, username).status_code, 403)
                for method, path in DELEGATE_ROUTES:
                    with self.subTest(profile=name, route=(method, path)):
                        self.assertIn(self.call(client, headers, method, path, username, 'p2', 'write').status_code, (403, 404))

    def test_the_calculation_lives_in_the_resolver_and_the_route_only_publishes_it(self):
        self.assertIn('_capabilities', vars(store_auth.AuthMixin), 'the resolver (`store_auth.AuthMixin`) computes the capabilities')
        calls = []
        real = Store._capabilities

        def spy(store, c, actor):
            calls.append(actor['id'])
            return real(store, c, actor)
        with patch.object(Store, '_capabilities', spy):
            client, _ = self.session('ana')
            self.assertEqual(client.get('/v1/auth/me').status_code, 200)
        self.assertEqual(len(calls), 1)

    def test_a_disabled_or_revoked_credential_gets_no_capabilities_but_401(self):
        client, _ = self.session('ana')
        self.observer.execute("UPDATE memory.actors SET disabled=true WHERE username='ana'")
        self.assertEqual(client.get('/v1/auth/me').status_code, 401)


class CapabilityTableTests(CapabilitiesFixture):
    def test_every_access_route_is_under_a_capability_or_on_the_reviewed_list(self):
        missing, stale = unmapped(self.app)
        self.assertEqual(missing, [], 'an access route with no capability: add it to ACTION_ROUTES, DELEGATE_ROUTES or NO_CAPABILITY (with its reason)')
        self.assertEqual(stale, [], 'a route of the table that the API no longer has')
        self.assertEqual(sorted(ACTION_ROUTES), sorted(ACTIONS), 'the closed vocabulary of actions')

    def test_a_new_access_route_without_a_capability_turns_the_table_red(self):
        self.app.add_api_route('/v1/users/{user_id}/roles', lambda user_id: {}, methods=['PUT'])
        self.assertEqual(unmapped(self.app)[0], [('PUT', '/v1/users/{user_id}/roles')])

    def test_capabilities_are_an_optional_field_of_the_identity_in_the_openapi(self):
        schema = self.app.openapi()
        identity = schema['paths']['/v1/auth/me']['get']['responses']['200']['content']['application/json']['schema']
        name = identity['$ref'].rsplit('/', 1)[1]
        model = schema['components']['schemas'][name]
        self.assertIn('capabilities', model['properties'])
        self.assertNotIn('capabilities', model.get('required', []))
        capabilities = schema['components']['schemas']['Capabilities']
        self.assertEqual(sorted(capabilities['properties']), ['actions', 'delegate'])
        self.assertEqual(sorted(capabilities['properties']['actions']['items']['enum']), sorted(ACTIONS))


if __name__ == '__main__':
    unittest.main()
