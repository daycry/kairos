"""T-73 (CA-42; decision 6): who may call the new administration routes, and the CSRF of every state-changing request of a session.

The administration of other users (disable and enable, replace grants, list or close their sessions) and the list of users belong to the global administrator WITH A
SESSION: a project administrator, a user and any key (also the key of the global administrator) get 403, and nothing changes. Every route that changes state with a
session refuses a request without the CSRF token, with a wrong token, or from an origin that is not allowed, before it changes anything. `POST /v1/users` keeps the
delegation of decision 6 (`test_api_limits.py:147-149` passes untouched).
"""
import unittest

from memory_platform.tests import test_passwords as pw
from memory_platform.tests.test_capabilities import ALL_SCOPES, CapabilitiesFixture, access_routes

# The administration routes of CA-42, with a body that would change something if it were admitted.
ADMIN_ROUTES = [('GET', '/v1/users'), ('GET', '/v1/users/directory'), ('PATCH', '/v1/users/{user_id}'), ('PATCH', '/v1/users/{user_id}#enable'), ('PUT', '/v1/users/{user_id}/grants'),
                ('GET', '/v1/users/{user_id}/sessions'), ('POST', '/v1/users/{user_id}/sessions/revoke')]
DENIED_PROFILES = ('project administrator', 'user', 'key of the global administrator', 'key of a project administrator', 'read key of a project administrator')


class AccessAuthzFixture(CapabilitiesFixture):
    def admin_call(self, client, headers, method, route):
        path = route.split('#')[0].replace('{user_id}', self.cai)
        body = {'/v1/users/{user_id}': {'disabled': True}, '/v1/users/{user_id}#enable': {'disabled': False},
                '/v1/users/{user_id}/grants': {'grants': [{'project_id': 'p2', 'permissions': ['admin']}]}}.get(route)
        return client.request(method, path, json=body, headers=headers)

    def state_of_cai(self):
        """What the administration routes would change: disabled, grants and live sessions of the target."""
        return (self.count('SELECT disabled::int FROM memory.actors WHERE id=%s', self.cai),
                self.observer.execute('SELECT project_id, permission FROM memory.project_grants WHERE actor_id=%s ORDER BY 1, 2', (self.cai,)).fetchall(),
                self.count('SELECT count(*) FROM memory.web_sessions WHERE actor_id=%s AND revoked_at IS NULL', self.cai))


class AdministrationMatrixTests(AccessAuthzFixture):
    def test_only_the_global_administrator_with_a_session_reaches_the_administration_routes(self):
        self.auth.login('cai', pw.PASSWORD, '198.51.100.200')  # a live session of the target: closing it would show
        before = self.state_of_cai()
        for name in DENIED_PROFILES:
            client, headers, username = self.profile(name)
            for method, route in ADMIN_ROUTES:
                with self.subTest(profile=name, route=(method, route)):
                    response = self.admin_call(client, headers, method, route)
                    self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(self.state_of_cai(), before, 'a refused request changed nothing')
        client, headers, _ = self.profile('global administrator')
        for method, route in ADMIN_ROUTES:
            with self.subTest(profile='global administrator', route=(method, route)):
                self.assertEqual(self.admin_call(client, headers, method, route).status_code, 200)

    def test_the_global_administrator_key_is_refused_even_with_every_permission(self):
        token = self.key('root-user', ALL_SCOPES, ('p1', 'p2'))
        client = self.client()
        for method, route in ADMIN_ROUTES:
            with self.subTest(route=(method, route)):
                self.assertEqual(self.admin_call(client, {'Authorization': 'Bearer ' + token}, method, route).status_code, 403)

    def test_a_user_without_admin_anywhere_gets_403_on_every_administration_route_by_hand(self):
        client, headers = self.session('ana')
        for method, route in ADMIN_ROUTES + [('POST', '/v1/users'), ('POST', '/v1/projects')]:
            with self.subTest(route=(method, route)):
                body = {'username': 'by-hand', 'password': pw.PASSWORD, 'project_ids': ['p1'], 'scopes': ['read']} if route == '/v1/users' and method == 'POST' else \
                    {'id': 'by-hand', 'title': 'By hand'} if route == '/v1/projects' else None
                response = client.request(method, route.split('#')[0].replace('{user_id}', self.cai), json=body, headers=headers) if body else self.admin_call(client, headers, method, route)
                self.assertEqual(response.status_code, 403, response.text)


class DelegationTests(AccessAuthzFixture):
    def test_a_project_administrator_still_creates_users_for_their_projects_with_their_permissions(self):
        client, headers = self.session('bea')
        made = client.post('/v1/users', json={'username': 'delegated', 'password': pw.PASSWORD, 'project_ids': ['p1'], 'scopes': ['read', 'write']}, headers=headers)
        self.assertEqual(made.status_code, 200, made.text)
        self.assertEqual(client.post('/v1/users', json={'username': 'elsewhere', 'password': pw.PASSWORD, 'project_ids': ['p2'], 'scopes': ['read']}, headers=headers).status_code, 404)
        self.assertEqual(client.get('/v1/users', headers=headers).status_code, 403, 'the delegation creates; the list stays with the global administrator')


class CsrfTests(AccessAuthzFixture):
    """Every state-changing access route, with the session of the global administrator (who may call all of them): no token, a wrong token or an origin that is not
    allowed is 403 before anything changes."""

    def state_changing_routes(self):
        return sorted((method, path) for method, path in access_routes(self.app) if method not in ('GET', 'HEAD', 'OPTIONS') and path != '/v1/auth/login')

    def test_the_walk_covers_the_administration_account_key_and_project_routes(self):
        self.assertLessEqual({('PATCH', '/v1/users/{user_id}'), ('PUT', '/v1/users/{user_id}/grants'), ('POST', '/v1/users/{user_id}/sessions/revoke'), ('POST', '/v1/users'),
                              ('POST', '/v1/auth/password'), ('POST', '/v1/auth/sessions/revoke-others'), ('POST', '/v1/keys'), ('POST', '/v1/keys/{key_id}/rotate'),
                              ('DELETE', '/v1/keys/{key_id}'), ('POST', '/v1/projects'), ('POST', '/v1/auth/logout')}, set(self.state_changing_routes()))

    def test_each_state_changing_route_refuses_a_session_without_csrf_or_from_another_origin(self):
        key = self.store.create_key(self.admin, {'name': 'target', 'project_ids': ['p1'], 'scopes': ['read']})
        self.auth.login('cai', pw.PASSWORD, '198.51.100.201')
        client, good = self.root()
        bodies = {('PATCH', '/v1/users/{user_id}'): {'disabled': True}, ('PUT', '/v1/users/{user_id}/grants'): {'grants': []},
                  ('POST', '/v1/users'): {'username': 'csrf-made', 'password': pw.PASSWORD, 'project_ids': ['p1'], 'scopes': ['read']},
                  ('POST', '/v1/auth/password'): {'current_password': 'root-password-123', 'new_password': 'synthetic-password-456'},
                  ('POST', '/v1/keys'): {'name': 'csrf-made', 'project_ids': ['p1'], 'scopes': ['read']}, ('POST', '/v1/projects'): {'id': 'csrf-made', 'title': 'CSRF'}}
        variants = {'no token': {'Origin': good['Origin']}, 'wrong token': {'Origin': good['Origin'], 'X-CSRF-Token': 'not-the-token'},
                    'other origin': {'Origin': 'https://attacker.example', 'X-CSRF-Token': good['X-CSRF-Token']}, 'no origin': {'X-CSRF-Token': good['X-CSRF-Token']}}
        counted = 'SELECT (SELECT count(*) FROM memory.actors) + (SELECT count(*) FROM memory.api_keys WHERE revoked_at IS NULL) + (SELECT count(*) FROM memory.projects)' \
                  ' + (SELECT count(*) FROM memory.web_sessions WHERE revoked_at IS NULL) + (SELECT count(*) FROM memory.project_grants) + (SELECT count(*) FROM memory.actors WHERE disabled)'
        before, hashes = self.count(counted), self.observer.execute('SELECT password_hash FROM memory.actors ORDER BY id').fetchall()
        routes = self.state_changing_routes()
        for method, path in routes:
            for variant, headers in variants.items():
                with self.subTest(route=(method, path), variant=variant):
                    url = path.replace('{user_id}', self.cai).replace('{key_id}', key['id'])
                    response = client.request(method, url, json=bodies.get((method, path)), headers=headers)
                    self.assertEqual(response.status_code, 403, response.text)
                    self.assertIn('CSRF', response.json()['error']['message'])
        self.assertEqual((self.count(counted), self.observer.execute('SELECT password_hash FROM memory.actors ORDER BY id').fetchall()), (before, hashes), 'nothing changed')
        self.assertEqual(client.get('/v1/auth/me').status_code, 200, 'the session is still alive: logout was refused too')
        self.assertGreaterEqual(len(routes), 11)


if __name__ == '__main__':
    unittest.main()
