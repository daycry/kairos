"""T-73 (CA-42; decision 6): who may call the new administration routes, and the CSRF of every state-changing request of a session.

The administration of other users (disable and enable, replace grants, list or close their sessions) and the list of users belong to the global administrator WITH A
SESSION: a project administrator, a user and any key (also the key of the global administrator) get 403, and nothing changes. Every route that changes state with a
session refuses a request without the CSRF token, with a wrong token, or from an origin that is not allowed, before it changes anything. `POST /v1/users` keeps the
delegation of decision 6 (`test_api_limits.py:147-149` passes untouched).
"""
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform import config, limits
from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.errors import Forbidden, NotFound
from memory_platform.store import Store
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.test_access_users import ORIGIN
from memory_platform.tests.test_capabilities import ALL_SCOPES, CapabilitiesFixture, access_routes, application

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
        sign_in(self.auth, 'cai', '198.51.100.200')  # a live session of the target: closing it would show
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
        for method, route in ADMIN_ROUTES:  # `POST /v1/projects` is open to any session since T-14 (CA-10): see `ProjectOwnerTests`
            with self.subTest(route=(method, route)):
                response = self.admin_call(client, headers, method, route)
                self.assertEqual(response.status_code, 403, response.text)


class DiagnosticsRoutesTests(AccessAuthzFixture):
    """T-88 (CA-60): what the portal reads in «Diagnóstico». Hiding the entry protects nothing: each route is asked by hand, by every profile."""
    ONLY_ADMINISTRATOR = ('/v1/users', '/v1/users/directory', '/v1/invitations', '/v1/queue')
    LISTINGS = ('/v1/jobs', '/v1/activity-log', '/v1/history')

    def test_the_routes_of_the_instance_answer_403_to_whoever_is_not_the_global_administrator_with_a_session(self):
        for name in DENIED_PROFILES:
            client, headers, _ = self.profile(name)
            for route in self.ONLY_ADMINISTRATOR:
                with self.subTest(profile=name, route=route):
                    self.assertEqual(client.get(route, headers=headers).status_code, 403)
        client, headers, _ = self.profile('global administrator')
        for route in self.ONLY_ADMINISTRATOR:
            with self.subTest(profile='global administrator', route=route):
                self.assertEqual(client.get(route, headers=headers).status_code, 200)

    def test_the_listings_of_a_project_keep_their_permission_and_never_cross_to_another_project(self):
        """They are not of the instance: whoever reads the project reads them through the API, as before (DC-11, «El de hoy»)."""
        client, headers = self.session('ana')
        for route in self.LISTINGS:
            for extra in ('', '&order=recent'):  # the two readers of the collections
                with self.subTest(route=route, extra=extra):
                    self.assertEqual(client.get(f'{route}?project_id=p1{extra}', headers=headers).status_code, 200)
                    self.assertEqual(client.get(f'{route}?project_id=p2{extra}', headers=headers).status_code, 404)


class DelegationTests(AccessAuthzFixture):
    def test_a_project_administrator_creates_users_only_for_its_projects_and_never_lists_them(self):
        client, headers = self.session('bea')
        actor = sign_in(self.auth, 'bea')['actor']
        self.assertTrue(self.store.create_user(actor, {'username': 'delegated', 'project_ids': ['p1'], 'scopes': ['read', 'write']})['id'])
        with self.assertRaises(NotFound):
            self.store.create_user(actor, {'username': 'elsewhere', 'project_ids': ['p2'], 'scopes': ['read']})
        self.assertEqual(client.get('/v1/users', headers=headers).status_code, 403, 'the delegation creates; the list stays with the global administrator')


class CsrfTests(AccessAuthzFixture):
    """Every state-changing access route, with the session of the global administrator (who may call all of them): no token, a wrong token or an origin that is not
    allowed is 403 before anything changes."""

    # The routes that take no session, one by one: whatever is not here has to refuse a session without its CSRF token.
    NO_SESSION = {
        ('POST', '/v1/auth/login'): 'answers 410 to everybody',
        ('POST', '/v1/auth/google/start'): 'there is no session yet; it checks the origin by itself',
        ('POST', '/oauth/register'): 'a program registers itself, without a browser; it gives no access',
        ('POST', '/oauth/token'): 'a program exchanges its code; the code and its verifier are the credential',
        ('POST', '/oauth/revoke'): 'a program ends its own token; the token is the credential',
        ('POST', '/oauth/device_authorization'): 'a program without a browser asks for a code; it gives no access',
    }

    def state_changing_routes(self):
        return sorted((method, path) for method, path in access_routes(self.app) if method not in ('GET', 'HEAD', 'OPTIONS') and (method, path) not in self.NO_SESSION)

    def test_the_oauth_routes_without_a_session_ignore_its_cookie(self):
        app = create_app(Settings(self.dsn, allowed_origins=(ORIGIN,), mount_mcp=False, public_url='https://kairos.example.com'), store=self.store, auth=self.auth)
        good = {'client_name': 'Fixture', 'redirect_uris': ['http://127.0.0.1/callback'], 'token_endpoint_auth_method': 'none'}
        requests = {('POST', '/oauth/register'): (({'json': good}, 201), ({'json': {}}, 400)),
                    ('POST', '/oauth/token'): (({'data': {'grant_type': 'authorization_code', 'client_id': 'kairos-mem', 'code': 'x', 'redirect_uri': 'http://127.0.0.1/callback', 'code_verifier': 'v' * 43}}, 400), ({'data': {}}, 400)),  # one that is good: test_oauth_token
                    ('POST', '/oauth/revoke'): (({'data': {'token': 'x', 'client_id': 'kairos-mem'}}, 200), ({'data': {}}, 200)),
                    ('POST', '/oauth/device_authorization'): (({'data': {'client_id': 'kairos-mem'}}, 200), ({'data': {}}, 400))}
        self.assertEqual(set(requests), {route for route in self.NO_SESSION if route[1].startswith('/oauth/')}, 'the request of a new route goes here')
        made = 'client_id', 'client_id_issued_at', 'device_code', 'user_code', 'verification_uri_complete'  # another one each time
        bare = TestClient(app)
        signed, headers = TestClient(app), {'Origin': 'https://attacker.example'}
        signed.cookies.set('memory_session', sign_in(self.auth, 'root-user', '198.51.100.202')['session_token'])
        self.assertEqual(signed.get('/v1/auth/me').status_code, 200, 'the session is good')
        for (method, path), cases in requests.items():
            for sent, status in cases:
                with self.subTest(path=path, status=status):
                    answers = [client.request(method, path, headers=headers, **sent) for client in (bare, signed)]
                    self.assertEqual([answer.status_code for answer in answers], [status] * 2, answers[1].text)
                    self.assertEqual(*({name: value for name, value in answer.json().items() if name not in made} for answer in answers))
                    self.assertNotIn('set-cookie', answers[1].headers)

    def test_the_walk_covers_the_administration_account_key_and_project_routes(self):
        self.assertLessEqual({('PATCH', '/v1/users/{user_id}'), ('PUT', '/v1/users/{user_id}/grants'), ('POST', '/v1/users/{user_id}/sessions/revoke'), ('POST', '/v1/users'),
                              ('POST', '/v1/auth/password'), ('POST', '/v1/auth/sessions/revoke-others'), ('POST', '/v1/keys'), ('POST', '/v1/keys/{key_id}/rotate'),
                              ('DELETE', '/v1/keys/{key_id}'), ('POST', '/v1/projects'), ('PUT', '/v1/projects/{project_id}/owner'), ('POST', '/v1/auth/logout')}, set(self.state_changing_routes()))

    def test_each_state_changing_route_refuses_a_session_without_csrf_or_from_another_origin(self):
        key = self.store.create_key(self.admin, {'name': 'target', 'project_ids': ['p1'], 'scopes': ['read']})
        sign_in(self.auth, 'cai', '198.51.100.201')
        client, good = self.root()
        bodies = {('PATCH', '/v1/users/{user_id}'): {'disabled': True}, ('PUT', '/v1/users/{user_id}/grants'): {'grants': []},
                  ('POST', '/v1/users'): {'username': 'csrf-made', 'password': 'x', 'project_ids': ['p1'], 'scopes': ['read']},
                  ('POST', '/v1/auth/password'): {'current_password': 'x', 'new_password': 'y'},
                  ('POST', '/v1/keys'): {'name': 'csrf-made', 'project_ids': ['p1'], 'scopes': ['read'], 'ttl_days': 90}, ('POST', '/v1/projects'): {'id': 'csrf-made', 'title': 'CSRF'},
                  ('PUT', '/v1/projects/{project_id}/owner'): {'actor_id': self.cai}}
        variants = {'no token': {'Origin': good['Origin']}, 'wrong token': {'Origin': good['Origin'], 'X-CSRF-Token': 'not-the-token'},
                    'other origin': {'Origin': 'https://attacker.example', 'X-CSRF-Token': good['X-CSRF-Token']}, 'no origin': {'X-CSRF-Token': good['X-CSRF-Token']}}
        counted = 'SELECT (SELECT count(*) FROM memory.actors) + (SELECT count(*) FROM memory.api_keys WHERE revoked_at IS NULL) + (SELECT count(*) FROM memory.projects)' \
                  ' + (SELECT count(*) FROM memory.web_sessions WHERE revoked_at IS NULL) + (SELECT count(*) FROM memory.project_grants) + (SELECT count(*) FROM memory.actors WHERE disabled)'
        before, hashes = self.count(counted), self.observer.execute('SELECT password_hash FROM memory.actors ORDER BY id').fetchall()
        routes = self.state_changing_routes()
        for method, path in routes:
            for variant, headers in variants.items():
                with self.subTest(route=(method, path), variant=variant):
                    url = path.replace('{user_id}', self.cai).replace('{key_id}', key['id']).replace('{project_id}', 'p1')
                    response = client.request(method, url, json=bodies.get((method, path)), headers=headers)
                    self.assertEqual(response.status_code, 403, response.text)
                    self.assertIn('CSRF', response.json()['error']['message'])
        self.assertEqual((self.count(counted), self.observer.execute('SELECT password_hash FROM memory.actors ORDER BY id').fetchall()), (before, hashes), 'nothing changed')
        self.assertEqual(client.get('/v1/auth/me').status_code, 200, 'the session is still alive: logout was refused too')
        self.assertGreaterEqual(len(routes), 11)


class ProjectOwnerSurfaceTests(unittest.TestCase):
    """T-14 (DC-04): the surface of the owner and of the quota, without a database."""

    def test_the_transfer_route_is_a_write_with_its_errors_published(self):
        schema = application().openapi()
        operation = schema['paths']['/v1/projects/{project_id}/owner']['put']
        self.assertEqual(limits.ROUTE_CLASSES[operation['operationId']], 'write')
        self.assertLessEqual({'202', '401', '403', '404'}, set(operation['responses']))
        body = operation['requestBody']['content']['application/json']['schema']
        self.assertEqual(schema['components']['schemas'][body['$ref'].rsplit('/', 1)[1]]['required'], ['actor_id'])
        self.assertIn('409', operation['responses'])
        self.assertIn('personal_project_not_transferable', operation['responses']['409']['description'])
        self.assertIn('offer_to_owner', operation['responses']['409']['description'])
        self.assertIn('409', schema['paths']['/v1/projects']['post']['responses'], 'the quota is published: 409 project_quota_exceeded')
        self.assertIn('project_quota_exceeded', schema['paths']['/v1/projects']['post']['responses']['409']['description'])

    def test_the_quota_per_user_is_a_whole_number_with_a_default_of_ten(self):
        self.assertEqual(config.projects_per_user_setting({}), 10)
        self.assertEqual(config.projects_per_user_setting({'MEMORY_PROJECTS_PER_USER': '3'}), 3)
        self.assertEqual(config.projects_per_user_setting({'MEMORY_PROJECTS_PER_USER': '0'}), 0, '0 switches the quota off, as every limit')
        for bad in ('-1', 'ten', '1.5', '', '10001'):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                config.projects_per_user_setting({'MEMORY_PROJECTS_PER_USER': bad})
        self.assertEqual(config.Settings('unused').projects_per_user, 10)
        with self.assertRaises(ValueError):
            config.Settings('unused', projects_per_user=-1)


class OwnerHelpers:
    """What the tests of the owner and of the members need from the fixture (no tests of its own)."""

    def ids(self, username):
        return self.observer.execute('SELECT id FROM memory.actors WHERE username=%s', (username,)).fetchone()[0]

    def owner(self, project):
        return self.observer.execute('SELECT owner_actor_id FROM memory.projects WHERE id=%s', (project,)).fetchone()[0]

    def grants(self, user_id, project):
        return sorted(r[0] for r in self.observer.execute('SELECT permission FROM memory.project_grants WHERE actor_id=%s AND project_id=%s', (user_id, project)).fetchall())

    def create(self, client, headers, project, title='Mine'):
        return client.post('/v1/projects', json={'id': project, 'title': title}, headers=headers)

    def transfer(self, client, headers, project, actor_id):
        return client.put('/v1/projects/%s/owner' % project, json={'actor_id': actor_id}, headers=headers)

    def seed_legacy(self, project='legacy'):
        """A project as 0.4.2 left it: no owner, not personal, with a read grant of ana (rows written below the API, as the migration found them)."""
        self.observer.execute("INSERT INTO memory.projects(id,title,policy,mapping) VALUES(%s,'Legacy','{\"capture_mode\":\"off\",\"temporal_projection\":false}'::jsonb,'{}'::jsonb)", (project,))
        self.observer.execute("INSERT INTO memory.project_grants VALUES(%s,%s,'read')", (self.ids('ana'), project))


class ProjectOwnerTests(OwnerHelpers, AccessAuthzFixture):
    """CA-10, CA-12 and CA-14 (DC-04): who creates a project, the quota, the transfer and the projects of 0.4.2. Needs PostgreSQL."""

    def test_a_user_without_is_admin_creates_a_project_and_owns_it_with_the_five_permissions(self):
        client, headers = self.session('ana')
        self.assertIn('projects.create', self.me(client, headers, 'ana')['capabilities']['actions'])
        made = self.create(client, headers, 'mine')
        self.assertEqual(made.status_code, 200, made.text)
        ana = self.ids('ana')
        self.assertEqual(self.owner('mine'), ana)
        self.assertEqual(self.grants(ana, 'mine'), ['admin', 'publish', 'read', 'validate', 'write'])
        self.assertEqual(self.count("SELECT count(*) FROM memory.audit_events WHERE action='project.created' AND project_id='mine' AND actor_id=%s", ana), 1)
        self.assertIn('mine', [p['id'] for p in client.get('/v1/projects').json()['projects']])
        self.assertEqual(client.get('/v1/projects/mine/policy').status_code, 200)
        self.assertEqual(self.create(client, headers, 'mine').status_code, 409, 'an id that exists is a conflict, not a second owner')
        self.assertEqual(self.owner('mine'), ana)

    def test_a_project_is_born_with_the_capture_off_and_the_answer_says_what_it_did_not_apply(self):
        client, headers = self.session('ana')
        for number, (sent, ignored) in enumerate((({}, None), ({'capture_mode': 'off', 'temporal_projection': False}, None), ({'capture_mode': None, 'temporal_projection': None}, None),
                                                  ({'capture_mode': 'full'}, ['capture_mode']), ({'capture_mode': 'summary', 'temporal_projection': True}, ['capture_mode', 'temporal_projection']))):
            with self.subTest(sent=sent):
                project = f'born-{number}'
                made = client.post('/v1/projects', json={'id': project, 'title': 'Born', **sent}, headers=headers)
                self.assertEqual(made.status_code, 200, made.text)
                off = {'capture_mode': 'off', 'temporal_projection': False}
                self.assertEqual(made.json(), {'id': project, 'title': 'Born', **off, **({'ignored': ignored} if ignored else {})})
                self.assertEqual(client.get(f'/v1/projects/{project}/policy').json(), off, 'nobody chose to store what people write')
        wanted = {'capture_mode': 'summary', 'temporal_projection': True}
        self.assertEqual(client.put('/v1/projects/born-4/policy', json=wanted, headers=headers).status_code, 200)
        self.assertEqual(client.get('/v1/projects/born-4/policy').json(), wanted, 'the route of the policy is the one that opens it')

    def test_a_key_or_a_token_never_creates_a_project(self):
        for name in ('key of the global administrator', 'key of a project administrator'):
            with self.subTest(profile=name):
                client, headers, _ = self.profile(name)
                before = self.count('SELECT count(*) FROM memory.projects')
                self.assertEqual(self.create(client, headers, 'by-key').status_code, 403)
                self.assertEqual(self.count('SELECT count(*) FROM memory.projects'), before)

    def test_the_quota_counts_the_projects_the_user_owns_except_the_personal_one_and_the_global_administrator_has_none(self):
        self.store.projects_per_user = 2
        client, headers = self.session('ana')
        for project in ('q1', 'q2'):
            self.assertEqual(self.create(client, headers, project).status_code, 200)
        refused = self.create(client, headers, 'q3')
        self.assertEqual((refused.status_code, refused.json()['error']['code']), (409, 'project_quota_exceeded'), refused.text)
        self.assertEqual(self.count("SELECT count(*) FROM memory.projects WHERE id='q3'"), 0)
        self.observer.execute("UPDATE memory.projects SET personal=true WHERE id='q1'")  # the personal project does not count
        self.assertEqual(self.create(client, headers, 'q3').status_code, 200)
        self.assertEqual(self.create(client, headers, 'q4').status_code, 409)
        root, root_headers = self.root()
        for project in ('r1', 'r2', 'r3'):
            self.assertEqual(self.create(root, root_headers, project).status_code, 200, 'the global administrator has no quota')
        bea, bea_headers = self.session('bea')
        self.assertEqual(self.create(bea, bea_headers, 'b1').status_code, 200, 'the quota is per user')

    def test_two_creations_at_once_of_a_user_at_the_edge_of_the_quota_make_one(self):
        self.store.projects_per_user = 1
        ana = sign_in(self.auth, 'ana', '198.51.100.230')['actor']
        waited, first, second = self.run_pair(lambda: self.store.create_project(ana, {'id': 'race-a', 'title': 'A'}),
                                              lambda: self.store.create_project(ana, {'id': 'race-b', 'title': 'B'}), 'project.created')
        self.assertTrue(waited, 'the second creation waits for the lock of the user')
        self.assertEqual(first['id'], 'race-a')
        self.assertEqual(getattr(second, 'code', None), 'project_quota_exceeded', repr(second))
        self.assertEqual(self.count('SELECT count(*) FROM memory.projects WHERE owner_actor_id=%s', self.ids('ana')), 1)

    def test_the_owner_transfers_the_project_and_the_new_owner_gets_admin_while_the_old_one_keeps_what_it_had(self):
        client, headers = self.session('ana')
        self.create(client, headers, 'mine')
        ana, cai = self.ids('ana'), self.ids('cai')
        offered = self.transfer(client, headers, 'mine', cai)
        self.assertEqual(offered.status_code, 202, offered.text)
        self.assertEqual(self.owner('mine'), ana)
        cai_client, cai_headers = self.session('cai')
        entry = self.me(cai_client, cai_headers, 'cai')['capabilities']['projects']['mine']
        self.assertEqual(entry['owner_offer'], offered.json()['owner_offer'])
        self.assertEqual(entry['permissions'], [])
        self.assertTrue(entry['can_accept_owner_offer'])
        done = cai_client.post('/v1/projects/mine/owner/accept', headers=cai_headers)
        self.assertEqual(done.status_code, 200, done.text)
        self.assertEqual((done.json()['project_id'], done.json()['owner_actor_id']), ('mine', cai))
        self.assertEqual(self.owner('mine'), cai)
        self.assertIn('admin', self.grants(cai, 'mine'))
        self.assertEqual(self.grants(ana, 'mine'), ['admin', 'publish', 'read', 'validate', 'write'])
        self.assertEqual(self.count("SELECT count(*) FROM memory.audit_events WHERE action='project.transferred' AND project_id='mine' AND actor_id=%s", cai), 1)
        self.assertEqual(self.transfer(client, headers, 'mine', ana).status_code, 403, 'ana is no longer the owner, though she keeps `admin`')
        cai_client, cai_headers = self.session('cai')
        self.assertEqual(self.transfer(cai_client, cai_headers, 'mine', ana).status_code, 202)
        self.assertEqual(client.post('/v1/projects/mine/owner/accept', headers=headers).status_code, 200)
        self.assertEqual(self.owner('mine'), ana)

    def test_who_may_transfer_and_to_whom(self):
        client, headers = self.session('ana')
        self.create(client, headers, 'mine')
        cai = self.ids('cai')
        self.observer.execute("INSERT INTO memory.project_grants VALUES(%s,'mine','admin')", (self.bea,))  # an administrator of the project that is not its owner
        bea, bea_headers = self.session('bea')
        self.assertEqual(self.transfer(bea, bea_headers, 'mine', cai).status_code, 403)
        outsider, outsider_headers = self.session('cai')
        self.assertEqual(self.transfer(outsider, outsider_headers, 'mine', cai).status_code, 404, 'a project the caller does not see is a project that does not exist')
        key_client, key_headers, _ = self.profile('key of a project administrator')
        self.assertEqual(self.transfer(key_client, key_headers, 'p1', cai).status_code, 403, 'a key never transfers')
        missing = self.transfer(client, headers, 'mine', 'no-such-actor')
        self.assertEqual((missing.status_code, missing.json()['error']['code']), (404, 'user_not_found'))
        self.observer.execute('UPDATE memory.actors SET disabled=true WHERE id=%s', (cai,))
        self.assertEqual(self.transfer(client, headers, 'mine', cai).status_code, 404, 'a disabled user cannot receive a project')
        self.assertEqual(self.transfer(client, headers, 'nothing-here', cai).status_code, 404)
        self.assertEqual(self.owner('mine'), self.ids('ana'), 'every refusal left the owner as it was')

    def test_the_global_administrator_assigns_an_owner_to_any_project(self):
        self.seed_legacy()
        root, headers = self.root()
        cai = self.ids('cai')
        self.assertEqual(self.transfer(root, headers, 'legacy', cai).status_code, 202)
        receiver, csrf = self.session('cai')
        done = receiver.post('/v1/projects/legacy/owner/accept', headers=csrf)
        self.assertEqual(done.status_code, 200, done.text)
        self.assertEqual((self.owner('legacy'), 'admin' in self.grants(cai, 'legacy')), (cai, True))
        self.assertEqual(self.count("SELECT count(*) FROM memory.audit_events WHERE action='project.transferred' AND project_id='legacy'"), 1)

    def test_a_transfer_does_not_dodge_the_quota_of_the_giver_nor_overfill_the_receiver(self):
        self.store.projects_per_user = 2
        client, headers = self.session('ana')
        for project in ('t1', 't2'):
            self.assertEqual(self.create(client, headers, project).status_code, 200)
        cai = self.ids('cai')
        for project in ('t1', 't2'):
            self.assertEqual(self.transfer(client, headers, project, cai).status_code, 202)
        self.assertEqual(self.create(client, headers, 't3').status_code, 409)
        receiver, csrf = self.session('cai')
        self.assertEqual(self.me(receiver, csrf, 'cai')['capabilities']['project_quota']['used'], 0)
        self.assertEqual(receiver.post('/v1/projects/t1/owner/accept', headers=csrf).status_code, 200)
        self.assertEqual(self.create(client, headers, 't3').status_code, 200)
        self.assertEqual(self.create(receiver, csrf, 'c1').status_code, 200)
        full_entry = self.me(receiver, csrf, 'cai')['capabilities']['projects']['t2']
        self.assertIn('owner_offer', full_entry)
        self.assertFalse(full_entry.get('can_accept_owner_offer'))
        for sender, token in ((client, headers), self.root()):
            self.assertEqual(self.transfer(sender, token, 't2', cai).status_code, 202)
            full = receiver.post('/v1/projects/t2/owner/accept', headers=csrf)
            self.assertEqual((full.status_code, full.json()['error']['code']), (409, 'project_quota_exceeded'))
            self.assertEqual(self.owner('t2'), self.ids('ana'))

    def test_only_the_current_receiver_can_answer_and_withdrawal_cancels(self):
        client, headers = self.session('ana')
        self.create(client, headers, 'mine')
        receiver, csrf = self.session('cai')
        path = '/v1/projects/mine/owner/'
        self.assertEqual(self.transfer(client, headers, 'mine', self.ids('cai')).status_code, 202)
        self.assertEqual(self.transfer(client, headers, 'mine', self.bea).status_code, 202)
        for action in ('accept', 'decline'):
            self.assertEqual(receiver.post(path + action, headers=csrf).status_code, 409)
        key, token, _ = self.profile('key of a project administrator')
        self.assertEqual(key.post(path + 'accept', headers=token).status_code, 403)
        bea, token = self.session('bea')
        self.assertEqual(bea.post(path + 'decline', headers=token).status_code, 204)
        self.assertEqual(bea.post(path + 'accept', headers=token).status_code, 409)
        self.assertEqual(self.transfer(client, headers, 'mine', self.bea).status_code, 202)
        self.assertEqual(client.delete(path + 'offer', headers=headers).status_code, 204)
        self.assertEqual(bea.post(path + 'accept', headers=token).status_code, 409)
        self.assertEqual(self.owner('mine'), self.ids('ana'))

    def test_only_a_different_owner_can_receive_the_project(self):
        client, headers = self.session('ana')
        self.create(client, headers, 'mine')
        root, token = self.root()
        for sender, csrf in ((client, headers), (root, token)):
            response = self.transfer(sender, csrf, 'mine', self.ids('ana'))
            self.assertEqual((response.status_code, response.json()['error']['code']), (409, 'offer_to_owner'))
        self.assertEqual(self.count("SELECT count(*) FROM memory.audit_events WHERE project_id='mine' AND action='project.offered'"), 0)
        self.store.set_user_disabled(self.admin, self.ids('ana'), True)
        self.assertEqual(self.transfer(root, token, 'mine', self.ids('root-user')).status_code, 202)
        self.assertEqual(root.post('/v1/projects/mine/owner/accept', headers=token).status_code, 200)
        self.assertEqual(self.owner('mine'), self.ids('root-user'))

    def test_disabled_receiver_loses_pending_offers_even_after_reactivation(self):
        client, headers = self.session('ana')
        for project in ('mine', 'second'):
            self.create(client, headers, project)
            self.assertEqual(self.transfer(client, headers, project, self.cai).status_code, 202)
        self.observer.execute('UPDATE memory.actors SET disabled=true WHERE id=%s', (self.cai,))
        with self.store.transaction() as c:
            self.assertFalse(self.store._received_offers(c, {'id': self.cai}, 'mine')['valid'])
        self.observer.execute('UPDATE memory.actors SET disabled=false WHERE id=%s', (self.cai,))
        self.store.set_user_disabled(self.admin, self.cai, True)
        self.assertEqual(self.count("SELECT count(*) FROM memory.audit_events WHERE action='project.offer_withdrawn' AND resource_id=%s AND actor_id=%s",
                                    self.cai, self.admin['id']), 2)
        self.store.set_user_disabled(self.admin, self.cai, False)
        receiver, csrf = self.session('cai')
        for project in ('mine', 'second'):
            self.assertEqual(receiver.post(f'/v1/projects/{project}/owner/accept', headers=csrf).status_code, 409)

    def test_disabled_sender_invalidates_offer(self):
        client, headers = self.session('ana')
        self.create(client, headers, 'mine')
        self.assertEqual(self.transfer(client, headers, 'mine', self.ids('cai')).status_code, 202)
        self.store.set_user_disabled(self.admin, self.ids('ana'), True)
        receiver, csrf = self.session('cai')
        self.assertNotIn('mine', self.me(receiver, csrf, 'cai')['capabilities']['projects'])
        response = receiver.post('/v1/projects/mine/owner/accept', headers=csrf)
        self.assertEqual((response.status_code, response.json()['error']['code']), (409, 'invalid_owner_offer'))
        self.assertEqual(self.owner('mine'), self.ids('ana'))

    def test_whoever_receives_an_offer_sees_who_makes_it(self):
        client, headers = self.session('ana')
        self.create(client, headers, 'mine')
        offered = self.transfer(client, headers, 'mine', self.cai).json()['owner_offer']
        receiver, csrf = self.session('cai')
        shown = self.me(receiver, csrf, 'cai')['capabilities']['projects']['mine']['owner_offer']
        self.assertEqual((shown, shown['by_username']), (offered, 'ana'))

    def test_taking_the_access_away_withdraws_the_offer_so_nobody_comes_back_as_the_owner(self):
        client, headers = self.session('ana')
        root, token = self.root()
        receiver, csrf = self.session('cai')
        everything = [{'project_id': 'mine', 'permissions': ['read']}]
        for way, take in (('member', lambda: client.delete('/v1/projects/mine/members/' + self.cai, headers=headers)),
                          ('grants', lambda: root.put('/v1/users/%s/grants' % self.cai, json={'grants': []}, headers=token)),
                          ('itself', lambda: receiver.delete('/v1/projects/mine/members/' + self.cai, headers=csrf))):
            with self.subTest(way=way):
                self.create(client, headers, 'mine')  # the second time it is there already
                self.assertEqual(client.put('/v1/projects/mine/members/' + self.cai, json={'level': 'read'}, headers=headers).status_code, 200)
                self.assertEqual(self.transfer(client, headers, 'mine', self.cai).status_code, 202)
                # A lower level or a replacement that keeps the project leaves the offer as it was.
                self.assertEqual(client.put('/v1/projects/mine/members/' + self.cai, json={'level': 'write'}, headers=headers).status_code, 200)
                self.assertEqual(root.put('/v1/users/%s/grants' % self.cai, json={'grants': everything}, headers=token).status_code, 200)
                self.assertIn('owner_offer', self.me(receiver, csrf, 'cai')['capabilities']['projects']['mine'])
                before = self.count("SELECT count(*) FROM memory.audit_events WHERE action='project.offer_withdrawn' AND project_id='mine' AND resource_id=%s", self.cai)
                done = take()
                self.assertEqual(done.status_code, 200, done.text)
                self.assertEqual(self.count("SELECT count(*) FROM memory.audit_events WHERE action='project.offer_withdrawn' AND project_id='mine' AND resource_id=%s", self.cai), before + 1)
                self.assertNotIn('mine', self.me(receiver, csrf, 'cai')['capabilities']['projects'])
                refused = receiver.post('/v1/projects/mine/owner/accept', headers=csrf)
                self.assertEqual((refused.status_code, refused.json()['error']['code']), (409, 'invalid_owner_offer'))
                self.assertEqual(self.owner('mine'), self.ids('ana'))

    def test_grant_replacement_is_atomic_for_owner(self):
        client, headers = self.session('ana')
        self.create(client, headers, 'mine')
        root, token = self.root()
        ana = self.ids('ana')
        before = self.grants(ana, 'mine')
        for grants in ([], [{'project_id': 'mine', 'permissions': ['admin']}]):
            response = root.put('/v1/users/%s/grants' % ana, headers=token, json={'grants': grants})
            self.assertEqual((response.status_code, response.json()['error']['code']), (409, 'project_owner'))
            self.assertEqual(self.grants(ana, 'mine'), before)
            self.assertEqual(self.grants(ana, 'p1'), ['read'])

    def test_a_personal_project_is_not_transferable(self):
        client, headers = self.session('ana')
        self.create(client, headers, 'mine')
        self.observer.execute("UPDATE memory.projects SET personal=true WHERE id='mine'")
        refused = self.transfer(client, headers, 'mine', self.ids('cai'))
        self.assertEqual((refused.status_code, refused.json()['error']['code']), (409, 'personal_project_not_transferable'), refused.text)
        root, root_headers = self.root()
        self.assertEqual(self.transfer(root, root_headers, 'mine', self.ids('cai')).status_code, 409, 'nor by the global administrator')
        self.assertEqual(self.owner('mine'), self.ids('ana'))

    def test_acceptance_serializes_with_withdrawal(self):
        client, headers = self.session('ana')
        self.create(client, headers, 'mine')
        ana = sign_in(self.auth, 'ana', '198.51.100.231')['actor']
        cai = self.ids('cai')
        self.store.offer_project(ana, 'mine', cai)
        receiver = sign_in(self.auth, 'cai', '198.51.100.232')['actor']
        waited, first, second = self.run_pair(lambda: self.store.transfer_project(receiver, 'mine'),
                                              lambda: self.store.withdraw_project_offer(ana, 'mine'), 'project.transferred')
        self.assertTrue(waited, 'withdrawal waits for acceptance on the project row')
        self.assertEqual(first['owner_actor_id'], cai)
        self.assertIsInstance(second, Forbidden, repr(second))
        self.assertEqual(self.owner('mine'), cai)
        self.assertEqual(self.count("SELECT count(*) FROM memory.audit_events WHERE action='project.transferred' AND project_id='mine'"), 1)

    def test_the_projects_of_0_4_2_have_no_owner_and_the_global_administrator_manages_them_as_before(self):
        self.seed_legacy()
        self.assertEqual((self.owner('legacy'), self.owner('p1'), self.owner('p2')), (None, None, None), 'created by the administrator or seeded: no owner')
        self.assertEqual(self.count('SELECT count(*) FROM memory.projects WHERE owner_actor_id IS NULL AND NOT personal'), 3)
        root, headers = self.root()
        self.assertIn('legacy', [p['id'] for p in root.get('/v1/projects').json()['projects']])
        self.assertEqual(root.get('/v1/projects/legacy/policy').status_code, 200)
        self.assertEqual(root.put('/v1/projects/legacy/policy', json={'capture_mode': 'summary', 'temporal_projection': False}, headers=headers).status_code, 200)
        grants = root.put('/v1/users/%s/grants' % self.cai, json={'grants': [{'project_id': 'legacy', 'permissions': ['read', 'write']}]}, headers=headers)
        self.assertEqual(grants.status_code, 200, grants.text)
        ana, ana_headers = self.session('ana')  # a reader of a project without owner: no owner to act as, nothing she may transfer
        self.assertEqual(self.transfer(ana, ana_headers, 'legacy', self.ids('ana')).status_code, 403)
        self.assertEqual(self.owner('legacy'), None)
        bea, bea_headers = self.session('bea')  # `admin` on p1 only: still no owner there, so the transfer stays with the global administrator
        self.assertEqual(self.transfer(bea, bea_headers, 'p1', self.bea).status_code, 403)
        self.assertEqual(self.owner('p1'), None)
        self.assertEqual(self.count('SELECT count(*) FROM memory.projects WHERE owner_actor_id IS NOT NULL'), 0, 'nothing of 0.4.2 got an owner by itself')


LEVELS = {'read': ['read'], 'write': ['publish', 'validate', 'write'], 'read_write': ['publish', 'read', 'validate', 'write']}


class MemberResponseTests(unittest.TestCase):
    def test_replacement_cannot_remove_an_owner_grant(self):
        from memory_platform.errors import MemoryError
        store = MagicMock()
        c = store.transaction.return_value.__enter__.return_value
        def query(sql, *args):
            result = MagicMock()
            result.fetchall.return_value = ([{'id': 'ana', 'username': 'ana'}] if 'memory.actors' in sql else
                                            [{'project_id': 'mine', 'permission': 'admin'}] if 'FROM memory.project_grants' in sql else
                                            [{'id': 'mine'}] if 'owner_actor_id' in sql else [])
            return result
        c.execute.side_effect = query
        with self.assertRaises(MemoryError) as error:
            Store.replace_grants(store, {'id': 'root'}, 'ana', [])
        self.assertEqual(error.exception.code, 'project_owner')
        self.assertFalse(any('DELETE' in call.args[0] for call in c.execute.call_args_list))

    def test_put_keeps_admin_visible_when_changing_the_level(self):
        store = MagicMock()
        store.set_member.side_effect = lambda *args: Store.set_member(store, *args)
        store._lock_member.return_value = {'username': 'bea', 'disabled': False}
        cursor = store.transaction.return_value.__enter__.return_value.execute.return_value
        cursor.fetchone.return_value = {'owner_actor_id': 'ana'}
        cursor.fetchall.return_value = [{'permission': 'admin'}, {'permission': 'write'}]
        auth = MagicMock()
        auth.authenticate_session.return_value = {'id': 'ana', 'credential_type': 'session'}
        client = TestClient(create_app(config.Settings('unused', mount_mcp=False), store=store, auth=auth))
        response = client.put('/v1/projects/mine/members/bea', json={'level': 'read'})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['level'], 'read')
        self.assertIs(response.json().get('admin'), True)


class MemberTests(OwnerHelpers, AccessAuthzFixture):
    """CA-11 and CA-12 (T-16, DC-04): who shares a project, with what, and what taking the access away does. Needs PostgreSQL."""

    def member_url(self, project, user):
        return '/v1/projects/%s/members/%s' % (project, user)

    def share(self, client, headers, project, user, level):
        return client.put(self.member_url(project, user), json={'level': level}, headers=headers)

    def unshare(self, client, headers, project, user):
        return client.delete(self.member_url(project, user), headers=headers)

    def owned(self, project='mine'):
        client, headers = self.session('ana')
        self.assertEqual(self.create(client, headers, project).status_code, 200)
        return client, headers

    def test_the_owner_shares_with_each_level_and_the_member_gets_exactly_its_permissions_and_never_admin(self):
        client, headers = self.owned()
        cai = self.ids('cai')
        cai_client, _ = self.session('cai')
        self.assertNotIn('mine', [p['id'] for p in cai_client.get('/v1/projects').json()['projects']])
        for level, permissions in LEVELS.items():
            with self.subTest(level=level):
                done = self.share(client, headers, 'mine', cai, level)
                self.assertEqual(done.status_code, 200, done.text)
                self.assertEqual((done.json()['actor_id'], done.json()['level'], done.json()['permissions'], done.json()['owner']), (cai, level, permissions, False))
                self.assertEqual(self.grants(cai, 'mine'), permissions)
                self.assertIn('mine', [p['id'] for p in cai_client.get('/v1/projects').json()['projects']], 'the member sees it in /v1/projects')
        self.assertEqual(self.count("SELECT count(*) FROM memory.project_grants WHERE project_id='mine' AND permission='admin'"), 1, 'only the owner has admin')
        self.assertEqual(self.count("SELECT count(*) FROM memory.audit_events WHERE action='member.set' AND project_id='mine' AND actor_id=%s", self.ids('ana')), 3)

    def test_no_route_gives_admin_by_sharing_whatever_the_body_says(self):
        client, headers = self.owned()
        cai = self.ids('cai')
        for body in ({'level': 'admin'}, {'level': 'read', 'permissions': ['admin']}, {'permissions': ['admin']}, {'level': ['admin']}, {'level': 'ADMIN'}, {}):
            with self.subTest(body=body):
                self.assertEqual(client.put(self.member_url('mine', cai), json=body, headers=headers).status_code, 422)
        self.assertEqual(self.grants(cai, 'mine'), [])
        self.assertEqual(self.count("SELECT count(*) FROM memory.project_grants WHERE project_id='mine' AND permission='admin'"), 1)

    def test_a_new_level_replaces_the_old_permissions_and_keeps_an_admin_the_member_already_had(self):
        client, headers = self.owned()
        cai, bea = self.ids('cai'), self.ids('bea')
        self.share(client, headers, 'mine', cai, 'read_write')
        self.share(client, headers, 'mine', cai, 'read')
        self.assertEqual(self.grants(cai, 'mine'), ['read'])
        self.observer.execute("INSERT INTO memory.project_grants VALUES(%s,'mine','admin'),(%s,'mine','read')", (bea, bea))  # an administrator that is not the owner
        done = self.share(client, headers, 'mine', bea, 'write')
        self.assertEqual(done.status_code, 200, done.text)
        self.assertIs(done.json()['admin'], True)
        self.assertEqual(done.json()['level'], 'write')
        self.assertEqual(self.grants(bea, 'mine'), ['admin', 'publish', 'validate', 'write'], 'the admin of a member is not touched by a level; the old `read` went')

    def test_who_may_share_and_with_what_nobody_grants_more_than_it_has(self):
        client, headers = self.owned()
        cai, ana = self.ids('cai'), self.ids('ana')
        self.share(client, headers, 'mine', cai, 'read_write')
        member, member_headers = self.session('cai')
        for call in (lambda: self.share(member, member_headers, 'mine', ana, 'read'), lambda: self.unshare(member, member_headers, 'mine', ana), lambda: member.get('/v1/projects/mine/members')):
            self.assertEqual(call().status_code, 403, 'four permissions but not `admin`: no sharing')
        outsider, outsider_headers = self.session('bea')
        for call in (lambda: self.share(outsider, outsider_headers, 'mine', ana, 'read'), lambda: self.unshare(outsider, outsider_headers, 'mine', ana), lambda: outsider.get('/v1/projects/mine/members')):
            self.assertEqual(call().status_code, 404, 'a project the caller does not see is a project that does not exist')
        self.assertEqual(self.share(client, headers, 'nothing-here', cai, 'read').status_code, 404)
        self.assertEqual(self.grants(ana, 'mine'), ['admin', 'publish', 'read', 'validate', 'write'])
        for name in ('key of the global administrator', 'key of a project administrator'):
            key_client, key_headers, _ = self.profile(name)
            for call in (lambda: self.share(key_client, key_headers, 'p1', ana, 'read'), lambda: self.unshare(key_client, key_headers, 'p1', cai),
                         lambda: key_client.get('/v1/projects/p1/members', headers=key_headers)):
                self.assertEqual(call().status_code, 403, 'a key never shares, whatever it carries (%s)' % name)
        self.assertEqual(self.grants(self.ids('ana'), 'p1'), ['read'], 'no key changed a grant of p1')

    def test_every_share_goes_through_delegate_with_the_permissions_of_the_level(self):
        client, headers = self.owned()
        asked = []
        real = type(self.store)._delegate

        def spy(store, c, actor, projects, scopes, **kwargs):
            asked.append((tuple(projects), tuple(sorted(scopes))))
            return real(store, c, actor, projects, scopes, **kwargs)
        with patch.object(type(self.store), '_delegate', spy):
            self.share(client, headers, 'mine', self.ids('cai'), 'write')
            self.unshare(client, headers, 'mine', self.ids('cai'))
            client.get('/v1/projects/mine/members')
        self.assertIn((('mine',), ('publish', 'validate', 'write')), asked)
        self.assertIn((('mine',), ('admin',)), asked)
        self.assertTrue(asked, 'the routes asked `_delegate`')

    def test_removing_the_access_closes_the_session_and_the_keys_of_the_member_on_the_next_request(self):
        client, headers = self.owned()
        cai = self.ids('cai')
        self.share(client, headers, 'mine', cai, 'read_write')
        member, member_headers = self.session('cai')
        actor = sign_in(self.auth, 'cai', '198.51.100.232')['actor']
        self.observer.execute("INSERT INTO memory.project_grants VALUES(%s,'mine','admin')", (cai,))  # a key is issued by an administrator: cai is one for a moment, then it is a member again
        key = self.store.create_key(actor, {'name': 'k', 'project_ids': ['mine'], 'scopes': ['read', 'write']})
        self.observer.execute("DELETE FROM memory.project_grants WHERE actor_id=%s AND project_id='mine' AND permission='admin'", (cai,))
        key_headers = {'Authorization': 'Bearer ' + key['token']}
        keyed = self.client()
        self.assertEqual((member.get('/v1/projects/mine/policy').status_code, keyed.get('/v1/projects/mine/policy', headers=key_headers).status_code), (200, 200))
        holder = self.auth.authenticate_bearer(key['token'])
        self.store.require_permission(holder, 'mine', 'write')
        self.share(client, headers, 'mine', cai, 'read')  # down to `read`: the key keeps what is left of it
        with self.assertRaises(Forbidden):
            self.store.require_permission(holder, 'mine', 'write')
        self.assertEqual(keyed.get('/v1/projects/mine/policy', headers=key_headers).status_code, 200)
        removed = self.unshare(client, headers, 'mine', cai)
        self.assertEqual((removed.status_code, removed.json()), (200, {'project_id': 'mine', 'actor_id': cai, 'removed': True}), removed.text)
        for who, call in (('session', lambda: member.get('/v1/projects/mine/policy')), ('key', lambda: keyed.get('/v1/projects/mine/policy', headers=key_headers))):
            self.assertIn(call().status_code, (403, 404), who)
        self.assertEqual(self.grants(cai, 'mine'), [])
        self.assertNotIn('mine', [p['id'] for p in member.get('/v1/projects').json()['projects']])
        self.assertEqual(self.count("SELECT count(*) FROM memory.audit_events WHERE action='member.removed' AND project_id='mine' AND actor_id=%s", self.ids('ana')), 1)

    def test_a_member_leaves_with_its_session_and_only_the_member(self):
        client, headers = self.owned()
        ana, cai = self.ids('ana'), self.ids('cai')
        self.share(client, headers, 'mine', cai, 'read')
        member, csrf = self.session('cai')
        shown = self.me(member, csrf, 'cai')['capabilities']['projects']
        self.assertIs(shown['mine'].get('leave'), True)
        self.assertNotIn('leave', self.me(client, headers, 'ana')['capabilities']['projects']['mine'], 'the owner hands the project on first')
        root, root_headers = self.root()
        self.assertNotIn('leave', self.me(root, root_headers, 'root-user')['capabilities']['projects']['mine'], 'no access of its own there')
        self.assertEqual(self.unshare(member, csrf, 'mine', ana).status_code, 403, 'nobody else')
        self.assertEqual(self.unshare(client, headers, 'mine', ana).status_code, 409)
        left = self.unshare(member, csrf, 'mine', cai)
        self.assertEqual((left.status_code, left.json()), (200, {'project_id': 'mine', 'actor_id': cai, 'removed': True}), left.text)
        self.assertEqual(self.grants(cai, 'mine'), [])
        self.assertEqual(self.count("SELECT count(*) FROM memory.audit_events WHERE action='member.removed' AND project_id='mine' AND actor_id=%s", cai), 1)
        self.assertEqual(self.unshare(member, csrf, 'mine', cai).status_code, 404, 'and once out, it sees nothing')

    def test_a_key_never_leaves_for_its_owner(self):
        key, token, who = self.profile('key of a project administrator')
        answer = key.delete('/v1/projects/p1/members/' + self.bea, headers=token)
        self.assertEqual(answer.status_code, 403, answer.text)

    def test_the_owner_cannot_be_removed_or_changed_and_an_unknown_or_disabled_user_is_404(self):
        client, headers = self.owned()
        ana, cai = self.ids('ana'), self.ids('cai')
        self.share(client, headers, 'mine', cai, 'read_write')
        self.observer.execute("INSERT INTO memory.project_grants VALUES(%s,'mine','admin')", (cai,))  # an administrator of the project that is not its owner
        admin, admin_headers = self.session('cai')
        for who, call in (('owner by owner', lambda: self.unshare(client, headers, 'mine', ana)), ('owner by administrator', lambda: self.unshare(admin, admin_headers, 'mine', ana))):
            refused = call()
            self.assertEqual((refused.status_code, refused.json()['error']['code']), (409, 'project_owner'), (who, refused.text))
        self.assertEqual(self.share(admin, admin_headers, 'mine', ana, 'read').status_code, 409)
        self.assertEqual(self.grants(ana, 'mine'), ['admin', 'publish', 'read', 'validate', 'write'])
        self.assertEqual(self.unshare(client, headers, 'mine', self.ids('bea')).status_code, 404, 'bea has nothing here to take away')
        missing = self.share(client, headers, 'mine', 'no-such-actor', 'read')
        self.assertEqual((missing.status_code, missing.json()['error']['code']), (404, 'user_not_found'))
        self.observer.execute('UPDATE memory.actors SET disabled=true WHERE id=%s', (self.ids('bea'),))
        self.assertEqual(self.share(client, headers, 'mine', self.ids('bea'), 'read').status_code, 404, 'a disabled user cannot be shared with')
        self.assertEqual(self.grants(self.ids('bea'), 'mine'), [])
        self.assertEqual(self.unshare(admin, admin_headers, 'mine', ana).status_code, 409)

    def test_the_global_administrator_and_a_project_administrator_of_a_legacy_project_share_it(self):
        self.seed_legacy()
        root, root_headers = self.root()
        cai = self.ids('cai')
        self.assertEqual(self.share(root, root_headers, 'legacy', cai, 'write').status_code, 200)
        self.assertEqual(self.grants(cai, 'legacy'), ['publish', 'validate', 'write'])
        bea, bea_headers = self.session('bea')  # `admin` on p1, a project with no owner
        self.assertEqual(self.share(bea, bea_headers, 'p1', cai, 'read').status_code, 200)
        listed = bea.get('/v1/projects/p1/members')
        self.assertEqual(listed.status_code, 200, listed.text)
        self.assertEqual({(m['username'], m['owner']) for m in listed.json()['items']}, {('ana', False), ('bea', False), ('cai', False)})
        self.assertEqual(self.unshare(root, root_headers, 'legacy', cai).status_code, 200)

    def test_the_list_of_members_says_who_is_the_owner_and_each_level_and_has_no_other_field(self):
        client, headers = self.owned()
        self.share(client, headers, 'mine', self.ids('cai'), 'write')
        listed = client.get('/v1/projects/mine/members')
        self.assertEqual(listed.status_code, 200, listed.text)
        items = {m['username']: m for m in listed.json()['items']}
        self.assertEqual(sorted(items), ['ana', 'cai'])
        self.assertEqual(sorted(items['ana']), ['actor_id', 'admin', 'level', 'owner', 'permissions', 'username'])
        self.assertIs(items['ana']['admin'], True)
        self.assertIs(items['cai']['admin'], False)
        self.assertEqual((items['ana']['owner'], items['ana']['level'], items['ana']['permissions']), (True, 'read_write', ['admin', 'publish', 'read', 'validate', 'write']), 'the level is that of the non-admin permissions')
        self.assertEqual((items['cai']['owner'], items['cai']['level'], items['cai']['permissions']), (False, 'write', LEVELS['write']))

    def test_two_changes_of_one_member_at_once_leave_the_one_that_ran_last_whole(self):
        client, headers = self.owned()
        ana = sign_in(self.auth, 'ana', '198.51.100.233')['actor']
        cai = self.ids('cai')
        waited, first, second = self.run_pair(lambda: self.store.set_member(ana, 'mine', cai, 'read_write'), lambda: self.store.set_member(ana, 'mine', cai, 'read'), 'member.set')
        self.assertTrue(waited, 'the second change waits for the row of the project')
        self.assertNotIsInstance(first, BaseException, first)
        self.assertNotIsInstance(second, BaseException, second)
        self.assertEqual(self.grants(cai, 'mine'), ['read'], 'the second change ran after the first and replaced all of it: never a mix')


if __name__ == '__main__':
    unittest.main()
