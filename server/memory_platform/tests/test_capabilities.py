"""T-72 (CA-38 b; design.md O2 and section 6; D-05, D-06): `/v1/auth/me` publishes `capabilities`, computed by the resolver.

`capabilities` = {`actions`: the instance actions the credential may run, `delegate`: per project, the permissions it may delegate to a new user, `delegate_keys`:
those it may delegate to a new key}. The two maps are the same except for a key with an expiry, which may issue keys but never users (fix1 of the review of phase 13).
The portal shows controls only from it; the server still decides each request. The closed table below ties each capability to its routes: an absent capability is
403 on every one of them, for every profile; a present one is not; every access route of the API (every route of the application that is not on the reviewed list
of project data) is under some capability or on the reviewed list of routes that need none; and a capability published by mistake opens nothing.
"""
import ast
import collections
import inspect
import re
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.routing import APIRoute

from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
import memory_platform
from memory_platform import store_auth
from memory_platform.app import create_app
from memory_platform.auth import SCOPES
from memory_platform.config import Settings
from memory_platform.errors import Forbidden, NotFound
from memory_platform.store import Store
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.test_access_users import ORIGIN, UsersFixture

ACTIONS = ('account.sessions', 'apps.manage', 'invites.manage', 'projects.create', 'tokens.ci', 'users.list', 'users.manage')
RETIRED_ACTIONS = ('account.password',)  # T-43: still a value of the contract, which only grows; never published
NOT_YET_PUBLISHED = {}
VOCABULARY = ('account.password', 'account.sessions', 'projects.create', 'users.list', 'users.manage', 'apps.manage', 'invites.manage', 'tokens.ci')
PROJECT_PERMISSIONS = ['publish', 'read', 'validate', 'write']  # what `projects.<id>.permissions` may hold, sorted
LEVELS = ['read', 'read_write', 'write']  # what `projects.<id>.share` may hold, sorted
ALL_SCOPES = sorted(SCOPES)
ISSUER_EXPIRY = '2999-01-01T00:00:00+00:00'  # of the expiring keys of the profiles
TOKEN_LEVEL = ['publish', 'read', 'validate', 'write']  # the permissions of `read_write`: what the calls below ask a token for
# The closed table capability -> routes. `{user_id}` is another user (the target), never the caller.
ACTION_ROUTES = {
    'users.list': [('GET', '/v1/users'), ('GET', '/v1/users/directory')],
    'users.manage': [('PATCH', '/v1/users/{user_id}'), ('PUT', '/v1/users/{user_id}/grants'), ('GET', '/v1/users/{user_id}/sessions'), ('POST', '/v1/users/{user_id}/sessions/revoke')],
    'invites.manage': [('GET', '/v1/invitations'), ('POST', '/v1/invitations'), ('DELETE', '/v1/invitations/{invitation_id}')],
    'projects.create': [('POST', '/v1/projects')],
    'tokens.ci': [('POST', '/v1/keys')],
    'apps.manage': [],  # `GET /v1/keys` and `DELETE /v1/keys/{key_id}`, which a key with `admin` also calls: decided key by key (NO_CAPABILITY)
    'account.sessions': [('GET', '/v1/auth/identities'), ('GET', '/v1/auth/sessions'), ('POST', '/v1/auth/sessions/revoke-others')],
}
# The routes that issue a credential for a project: allowed only with each permission asked under `delegate[project]`.
DELEGATE_ROUTES = [('POST', '/v1/keys')]
# The routes of the members of a project (T-16, CA-12): decided per project by `_delegate` (an administrator of the project, with a session, never a key). The capability is the `share` of
# `projects.<id>` (the levels it may hand on there), checked against these routes in `SharedTests`.
SHARE_ROUTES = [('GET', '/v1/projects/{project_id}/members'), ('PUT', '/v1/projects/{project_id}/members/{actor_id}'), ('DELETE', '/v1/projects/{project_id}/members/{actor_id}')]
# The access routes that need no capability, and why (reviewed list: a new access route must be added to a table above or here, with its reason).
NO_CAPABILITY = {
    ('POST', '/v1/auth/login'): '410 `password_auth_removed`, for anyone (T-43)',
    ('POST', '/v1/auth/password'): '410 `password_auth_removed`, for any credential (T-43)',
    ('POST', '/v1/users'): '410 `use_invitation`, for any credential (T-43); `delegate` is checked against `store.create_user`',
    ('POST', '/v1/auth/google/start'): 'starts a login with Google; no credential yet (T-40)',
    ('GET', '/oauth/google/callback'): 'ends a login with Google; no credential yet (T-40)',
    ('POST', '/oauth/register'): 'an OAuth client registers itself; it gives no access: a user still has to approve it (T-59)',
    ('GET', '/oauth/authorize'): 'a client starts; it gives no access: a user still has to approve it (T-62)',
    ('POST', '/oauth/token'): 'the code that a user approved, once, for a token of that user; what it may do is decided by the resolver (T-63)',
    ('POST', '/oauth/revoke'): 'whoever has a token may end it (T-64)',
    ('POST', '/oauth/device_authorization'): 'our own client starts on a device; it gives no access: a user still has to write its code and approve it (T-68)',
    ('POST', '/v1/oauth/device/verify'): 'any session, never a key: finds the request of the code it writes, and gives no access (T-68)',
    ('GET', '/v1/oauth/requests/{request_id}'): 'any session, never a key: what an application asks for and what this user may give it (T-62)',
    ('POST', '/v1/oauth/requests/{request_id}/decision'): 'any session, never a key; decided per project by the resolver: nobody gives more than it has (T-62)',
    ('GET', '/.well-known/oauth-protected-resource'): 'public metadata, the same for everybody (T-55)',
    ('GET', '/.well-known/oauth-protected-resource/mcp'): 'public metadata, the same for everybody (T-55)',
    ('GET', '/.well-known/oauth-authorization-server'): 'public metadata, the same for everybody (T-55)',
    ('GET', '/v1/auth/me'): 'any live credential reads itself (and its capabilities)',
    ('POST', '/v1/auth/logout'): 'any session closes itself',
    ('GET', '/v1/keys'): 'the caller lists its own keys (the global administrator every key); decided per key, not per capability',
    ('POST', '/v1/keys/{key_id}/rotate'): 'the owner of the key or the global administrator; decided per key (404 for anyone else)',
    ('DELETE', '/v1/keys/{key_id}'): 'the owner of the key or an administrator of each of its projects; decided per key',
    ('GET', '/v1/users/lookup'): 'any session asks for one user by an exact e-mail or username; a key is 403; limited per user (T-16, CA-13); never a list',
    ('POST', '/v1/projects/{project_id}/owner/accept'): 'receiving session with a valid offer and room in its quota',
    ('POST', '/v1/projects/{project_id}/owner/decline'): 'receiving session only',
    ('DELETE', '/v1/projects/{project_id}/owner/offer'): 'same per-project authorization as PUT owner',
    ('PUT', '/v1/projects/{project_id}/owner'): 'the owner of the project or the global administrator, with a session; decided per project (T-14; T-17 publishes `owner` under `projects.<id>`)',
}


# The routes of the application that are NOT access routes, by operation id, and why (reviewed list). Every other route of the application IS an access route
# and must be in a table above: the access routes are derived from the route table of the application, not from a few path prefixes, so a new route of any path
# (`PUT /v1/projects/{project_id}/members`, `/grants`) turns the table red until it is classified (fix1 of the review of phase 13, D2).
NOT_ACCESS = {
    'health and metrics: no credential, or the metrics mode decides': ('memory_liveness', 'memory_readiness', 'memory_metrics'),
    'the activity stream and the reads of memory, decided per project by the resolver (`_require`); they change no access': (
        'memory_activity', 'kairos_activity_log', 'memory_context', 'memory_details', 'memory_event_receipt', 'memory_graph', 'memory_history', 'memory_jobs',
        'memory_job', 'memory_notes', 'kairos_observations', 'memory_projects', 'kairos_capture_policy', 'kairos_corpora', 'kairos_corpus_answer_status',
        'kairos_query_corpus', 'kairos_corpus', 'memory_document_status', 'kairos_event_status', 'memory_document_manifest', 'kairos_observation_context',
        'kairos_get_observations', 'kairos_observation_search', 'memory_get_policy', 'kairos_team_brief', 'kairos_team_search', 'kairos_team_work_read',
        'kairos_work_state_read', 'kairos_rules', 'memory_search', 'memory_sessions', 'memory_stats', 'memory_timeline', 'kairos_tool_uses',
        'kairos_overview', 'kairos_session_summary', 'kairos_note_versions', 'kairos_queue', 'kairos_project_usage', 'kairos_note_usage', 'kairos_review', 'kairos_trash', 'kairos_trash_restore'),
    'the writes of memory and of the capture policy of a project, decided per project by the resolver (`_require`); they change no access': (
        'memory_ingest_event', 'memory_retry_job', 'memory_retry_jobs', 'kairos_observation_add', 'kairos_observation_event', 'kairos_build_corpus', 'kairos_corpus_answer',
        'kairos_prime_corpus', 'kairos_rebuild_corpus', 'memory_publish_document', 'memory_delete_document', 'memory_put_policy', 'kairos_extraction_reprocess', 'kairos_team_work_write',
        'kairos_work_state_write', 'kairos_work_state_archive', 'kairos_team_work_archive', 'kairos_usage_record',
        'kairos_review_decide', 'kairos_note_archive', 'kairos_note_unarchive'),
    'the text generation of the instance: only the global administrator with a session (`_global_admin`); it changes no access (CA-76)': (
        'kairos_generation', 'kairos_generation_request', 'kairos_generation_cancel'),
}
NOT_ACCESS_IDS = {operation for operations in NOT_ACCESS.values() for operation in operations}
# Two guards of `NOT_ACCESS` that do not trust the two lists (fix2 of the review of phase 13, mutant N2: an access route moved to `NOT_ACCESS` and taken out of its table).
# By path: no operation of `NOT_ACCESS` lives under the paths of users, keys or the identity. By code: no endpoint of `NOT_ACCESS` calls a writer of the access tables.
# An exception of either goes here, one by one and with its reason (none today).
ACCESS_PATHS = ('/v1/users', '/v1/keys', '/v1/auth', '/v1/invitations')
ACCESS_PATH_EXCEPTIONS = {}
ACCESS_TABLES = re.compile(r'\b(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM)\s+memory\.(?:actors|api_keys|web_sessions|project_grants|invitations|pending_links|actor_identities)\b', re.IGNORECASE)
ACCESS_WRITER_EXCEPTIONS = {}


def application():
    """The application of the API, without a database: enough for the route table and the OpenAPI."""
    return create_app(Settings('unused', allowed_origins=(ORIGIN,), mount_mcp=False), store=Store('unused'))


def access_routes(app):
    """Every (method, path) of the application that reads or changes access: every route whose operation is not on the reviewed list of `NOT_ACCESS`."""
    found = set()
    for route in app.routes:
        if not isinstance(route, APIRoute) or route.operation_id in NOT_ACCESS_IDS:
            continue
        for method in route.methods - {'HEAD', 'OPTIONS'}:
            found.add((method, route.path))
    return found


def unmapped(app):
    """(access routes under no table, routes of the tables the application no longer has); a stale operation of `NOT_ACCESS` counts as a stale route."""
    mapped = {route for routes in ACTION_ROUTES.values() for route in routes} | set(DELEGATE_ROUTES) | set(SHARE_ROUTES) | set(NO_CAPABILITY)
    operations = {route.operation_id for route in app.routes if isinstance(route, APIRoute)}
    return sorted(access_routes(app) - mapped), sorted(mapped - access_routes(app)) + sorted(NOT_ACCESS_IDS - operations)


def called_names(tree):
    """The names a piece of code calls, as `name(...)` or `something.name(...)`."""
    return {node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id
            for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, (ast.Attribute, ast.Name))}


def access_writers():
    """The names of the functions of the package that write `actors`, `api_keys`, `web_sessions`, `project_grants`, the invitations or the identities: those with such SQL (inline or in a constant of
    their module) and, transitively, those that call one of them. Only module functions and methods of classes, read from the source: no database needed."""
    direct, calls = set(), {}
    for path in sorted(Path(memory_platform.__file__).parent.glob('*.py')):
        tree = ast.parse(path.read_text(encoding='utf-8'))
        constants = {target.id for node in tree.body if isinstance(node, ast.Assign) for target in node.targets if isinstance(target, ast.Name)
                     and any(isinstance(part, ast.Constant) and isinstance(part.value, str) and ACCESS_TABLES.search(part.value) for part in ast.walk(node.value))}
        functions = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
        functions += [item for node in tree.body if isinstance(node, ast.ClassDef) for item in node.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))]
        for function in functions:
            calls.setdefault(function.name, set()).update(called_names(function))
            if any(isinstance(node, ast.Constant) and isinstance(node.value, str) and ACCESS_TABLES.search(node.value) or isinstance(node, ast.Name) and node.id in constants
                   for node in ast.walk(function)):
                direct.add(function.name)
    writers = set(direct)
    while True:
        more = {name for name, called in calls.items() if called & writers} - writers
        if not more:
            return writers
        writers |= more


def endpoint_writers(route, writers):
    """The writers of the access tables that the endpoint of a route calls."""
    return sorted(called_names(ast.parse(textwrap.dedent(inspect.getsource(route.endpoint)))) & writers)


class CapabilitiesFixture(UsersFixture):
    """root: global administrator. bea: `read` + `admin` on p1 (project administrator). ana: `read` on p1. cai: the target of the administration routes."""
    def setUp(self):
        super().setUp()
        self.store.create_project(self.admin, {'id': 'p2', 'title': 'Project 2'})
        self.cai = self.store.create_user(self.admin, {'username': 'cai', 'project_ids': ['p1'], 'scopes': ['read']})['id']
        self.invitation = self.store.create_invitation({'id': self.admin['id'], 'credential_type': 'bootstrap'})[0]['id']

    def key(self, username, scopes, project_ids=('p1',), expires_at=None, field='token'):
        self.logins = getattr(self, 'logins', 0) + 1
        actor = sign_in(self.auth, username, '198.51.100.%d' % self.logins)['actor']
        made = self.store.create_key(actor, {'name': 'k', 'project_ids': list(project_ids), 'scopes': list(scopes), **({'expires_at': expires_at} if expires_at else {})})
        return made if field is None else made[field]

    def profile(self, name):
        """(client, headers for a state-changing request, username of the caller or None for a key)."""
        if name == 'global administrator':
            client, headers = self.root()
            return client, headers, 'root-user'
        if name in ('project administrator', 'user'):
            username = 'bea' if name == 'project administrator' else 'ana'
            client, headers = self.session(username)
            return client, headers, username
        token = {'key of the global administrator': lambda: self.key('root-user', ALL_SCOPES), 'key of a project administrator': lambda: self.key('bea', ['read', 'admin']),
                 'read key of a project administrator': lambda: self.key('bea', ['read']),  # a user without `admin` anywhere cannot make a key at all
                 'expiring key of a project administrator': lambda: self.key('bea', ['read', 'admin'], expires_at=ISSUER_EXPIRY),
                 'expiring read key of a project administrator': lambda: self.key('bea', ['read'], expires_at=ISSUER_EXPIRY)}[name]()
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
        path = path.replace('{user_id}', self.cai).replace('{invitation_id}', self.invitation)
        body = {('PATCH', '/v1/users/%s' % self.cai): {'disabled': True},
                ('PUT', '/v1/users/%s/grants' % self.cai): {'grants': [{'project_id': 'p1', 'permissions': ['read']}]},
                ('POST', '/v1/invitations'): {},
                ('POST', '/v1/projects'): {'id': 'made%d' % serial[0], 'title': 'Made'},
                ('POST', '/v1/keys'): {'name': 'made', 'project_ids': [project], 'scopes': TOKEN_LEVEL, 'ttl_days': 90}}.get((method, path))
        return client.request(method, path, json=body, headers=headers)

    def creates_user(self, headers, username, project, scope, serial=[0]):
        """Whether `store.create_user`, which no route calls until the invitations of phase 13, admits the credential of the profile."""
        serial[0] += 1
        actor = sign_in(self.auth, username)['actor'] if username else self.auth.authenticate_bearer(headers['Authorization'].split(' ', 1)[1])
        try:
            return bool(self.store.create_user(actor, {'username': 'new%d' % serial[0], 'project_ids': [project], 'scopes': [scope]})['id'])
        except (Forbidden, NotFound):
            return False


PROFILES = ('global administrator', 'project administrator', 'user', 'key of the global administrator', 'key of a project administrator', 'read key of a project administrator',
            'expiring key of a project administrator', 'expiring read key of a project administrator')
# (actions, delegate to a new user, delegate to a new key)
EXPECTED = {
    'global administrator': (list(ACTIONS), {'p1': ALL_SCOPES, 'p2': ALL_SCOPES}, {'p1': ALL_SCOPES, 'p2': ALL_SCOPES}),
    'project administrator': (['account.sessions', 'apps.manage', 'projects.create', 'tokens.ci'], {'p1': ALL_SCOPES}, {'p1': ALL_SCOPES}),  # `admin` on a project implies every permission there
    'user': (['account.sessions', 'apps.manage', 'projects.create'], {}, {}),  # any session creates projects (T-14, CA-10); a key never does
    'key of the global administrator': ([], {}, {}),  # R25: a key hands out nothing, whatever it carries
    'key of a project administrator': ([], {}, {}),  # R25: a key hands out nothing, whatever it carries
    'read key of a project administrator': ([], {}, {}),
    'expiring key of a project administrator': ([], {}, {}),  # R25: a key hands out nothing, whatever it carries
    'expiring read key of a project administrator': ([], {}, {}),
}


# `projects` of each profile (T-17): the permissions of THIS credential per visible project, and for a session `share` (the levels it may hand on) and `owner` (it may transfer the project). p1 and
# p2 are projects of the administrator: no owner. A user that is neither the administrator nor owner of the project has neither of the two, and the key of the administrator has no session.
ALL_FOUR = PROJECT_PERMISSIONS
PROJECTS = {
    'global administrator': {'p1': {'permissions': ALL_FOUR, 'share': LEVELS, 'owner': True}, 'p2': {'permissions': ALL_FOUR, 'share': LEVELS, 'owner': True}},
    'project administrator': {'p1': {'permissions': ALL_FOUR, 'share': LEVELS, 'leave': True}},  # a session that is not the owner may leave (T-92)
    'user': {'p1': {'permissions': ['read'], 'leave': True}},
    'key of the global administrator': {'p1': {'permissions': ALL_FOUR}},
    'key of a project administrator': {'p1': {'permissions': ALL_FOUR}},  # `admin` in the key implies every permission there
    'read key of a project administrator': {'p1': {'permissions': ['read']}},
    'expiring key of a project administrator': {'p1': {'permissions': ALL_FOUR}},
    'expiring read key of a project administrator': {'p1': {'permissions': ['read']}},
}
QUOTA = {'project administrator': {'used': 0, 'limit': 10}, 'user': {'used': 0, 'limit': 10}}  # the administrator has no quota and a key creates no project

FEATURES = {'observation_state': True, 'tool_profiles': ['agent'], 'version': 1, 'server_extraction': False, 'fact_predicates': 1, 'usage': True, 'review': True, 'trash': True, 'search_dates': True, 'search_highlight': True}  # T-86 (CA-71): the same for everyone; `projects` only has the ones of the credential


class CapabilitiesTests(CapabilitiesFixture):
    def test_each_profile_receives_its_capabilities_and_a_key_never_users_or_account(self):
        for name in PROFILES:
            with self.subTest(profile=name):
                client, headers, username = self.profile(name)
                capabilities = self.me(client, headers, username)['capabilities']
                actions, delegate, delegate_keys = EXPECTED[name]
                self.assertEqual(capabilities, {'features': {**FEATURES, 'projects': {project: {'temporal_projection': False} for project in PROJECTS[name]}}, 'actions': actions, 'delegate': delegate, 'delegate_keys': delegate_keys, 'projects': PROJECTS[name],
                                                **({'project_quota': QUOTA[name]} if name in QUOTA else {})})
                self.assertFalse(set(NOT_YET_PUBLISHED) & set(capabilities['actions']))
                if username is None:
                    self.assertFalse({'invites.manage', 'users.list', 'users.manage', 'account.sessions', 'apps.manage', 'tokens.ci'} & set(capabilities['actions']))
                    self.assertFalse([p for p in capabilities['projects'].values() if {'share', 'owner', 'leave'} & set(p)], 'a key never shares, transfers nor leaves')

    def test_an_absent_action_is_403_on_each_of_its_routes_and_a_present_one_is_not(self):
        order = ('tokens.ci', 'invites.manage', 'users.list', 'users.manage', 'projects.create', 'account.sessions', 'apps.manage')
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
        # `delegate_keys` against POST /v1/keys and `delegate` against `create_user`, separately.
        for name in PROFILES:
            client, headers, username = self.profile(name)
            capabilities = self.me(client, headers, username)['capabilities']
            delegate, delegate_keys = capabilities['delegate'], capabilities['delegate_keys']
            for project in ('p1', 'p2'):
                with self.subTest(profile=name, project=project):
                    key = self.call(client, headers, 'POST', '/v1/keys', username, project)
                    if delegate_keys.get(project):
                        self.assertEqual(key.status_code, 200, key.text)
                    else:
                        self.assertIn(key.status_code, (403, 404), key.text)
                for scope in ALL_SCOPES:
                    with self.subTest(profile=name, project=project, scope=scope):
                        self.assertEqual(self.creates_user(headers, username, project, scope), scope in delegate.get(project, []))

    def test_a_capability_published_by_mistake_opens_no_route(self):
        # The mutant of the table: the resolver publishes every action and every delegation; the routes still answer 403 (or the 404 of a project not seen).
        everything = {'actions': list(VOCABULARY), 'delegate': {'p1': ALL_SCOPES, 'p2': ALL_SCOPES}, 'delegate_keys': {'p1': ALL_SCOPES, 'p2': ALL_SCOPES},
                      'projects': {'p1': {'permissions': ALL_FOUR, 'share': LEVELS, 'owner': True}, 'p2': {'permissions': ALL_FOUR, 'share': LEVELS, 'owner': True}}, 'project_quota': {'used': 0, 'limit': 10}}

        def check_published(client, headers, username):
            published = self.me(client, headers, username)['capabilities']
            self.assertEqual({key: published[key] for key in everything}, everything)

        with patch.object(Store, '_capabilities', lambda self, c, actor: everything):
            client, headers, username = self.profile('expiring key of a project administrator')
            check_published(client, headers, username)
            self.assertFalse(self.creates_user(headers, username, 'p1', 'read'), 'a key creates no user')
            for name in ('user', 'read key of a project administrator', 'key of a project administrator'):
                client, headers, username = self.profile(name)
                check_published(client, headers, username)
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
        # Each credential first reads its capabilities, then is disabled or revoked: the next `/v1/auth/me` is 401, with no capabilities.
        # The session is revoked on the server (`Auth.logout`) and still sent, as a stolen cookie would be; the key is revoked by the global administrator.
        disabled = {'cookies': {'memory_session': sign_in(self.auth, 'ana', '198.51.100.250')['session_token']}}
        session_token = sign_in(self.auth, 'bea', '198.51.100.251')['session_token']
        revoked_session = {'cookies': {'memory_session': session_token}}
        key = self.key('bea', ['read', 'admin'], field=None)
        revoked_key = {'headers': {'Authorization': 'Bearer ' + key['token']}}
        credentials = (('disabled user', disabled), ('revoked session', revoked_session), ('revoked key', revoked_key))
        for credential, sent in credentials:
            with self.subTest(credential=credential, alive=True):
                self.assertIn('capabilities', self.client().get('/v1/auth/me', **sent).json())
        self.observer.execute("UPDATE memory.actors SET disabled=true WHERE username='ana'")
        self.auth.logout(session_token)
        self.store.revoke_key(self.admin, key['id'])
        for credential, sent in credentials:
            with self.subTest(credential=credential):
                response = self.client().get('/v1/auth/me', **sent)
                self.assertEqual(response.status_code, 401, response.text)
                self.assertNotIn('capabilities', response.text)


class ProjectCapabilitiesTests(CapabilitiesFixture):
    """T-17 (CA-15, DC-04): `capabilities.projects.<id>` and `project_quota` say what the server does, and the server does it. Needs PostgreSQL."""

    def ids(self, username):
        return self.observer.execute('SELECT id FROM memory.actors WHERE username=%s', (username,)).fetchone()[0]

    def projects(self, client, headers, username):
        return self.me(client, headers, username)['capabilities'].get('projects', {})

    def test_with_write_in_one_project_and_read_in_another_the_second_has_no_publish_or_validate(self):
        # the union of the scopes of the user (`actor.scopes`) says write, publish and validate everywhere; the project says otherwise
        self.store.replace_grants(self.admin, self.cai, [{'project_id': 'p1', 'permissions': ['read', 'write', 'publish', 'validate']}, {'project_id': 'p2', 'permissions': ['read']}])
        client, headers = self.session('cai')
        me = self.me(client, headers, 'cai')
        self.assertEqual(me['actor']['scopes'], ['publish', 'read', 'validate', 'write'], 'the union misleads: that is what `projects` is for')
        projects = me['capabilities']['projects']
        self.assertEqual(projects['p1']['permissions'], PROJECT_PERMISSIONS)
        self.assertEqual(projects['p2']['permissions'], ['read'])
        actor = sign_in(self.auth, 'cai', '198.51.100.240')['actor']
        for permission in PROJECT_PERMISSIONS:  # what the resolver itself says, permission by permission
            self.store.require_permission(actor, 'p1', permission)
            if permission == 'read':
                self.store.require_permission(actor, 'p2', permission)
            else:
                with self.assertRaises(Forbidden, msg=permission):
                    self.store.require_permission(actor, 'p2', permission)

    def test_the_permissions_of_a_key_are_those_of_the_key_in_the_project_and_not_the_ones_of_its_owner(self):
        self.store.replace_grants(self.admin, self.cai, [{'project_id': 'p1', 'permissions': ['read', 'write', 'publish', 'validate', 'admin']}, {'project_id': 'p2', 'permissions': ['read', 'write', 'admin']}])
        token = self.key('cai', ['read', 'write'], ['p1', 'p2'])
        client = self.client()
        projects = self.me(client, {'Authorization': 'Bearer ' + token}, None)['capabilities']['projects']
        self.assertEqual({k: v['permissions'] for k, v in projects.items()}, {'p1': ['read', 'write'], 'p2': ['read', 'write']}, 'neither publish nor validate: the key carries neither')

    def test_every_published_permission_is_allowed_by_the_server_and_every_absent_one_is_not(self):
        for name in PROFILES:
            client, headers, username = self.profile(name)
            published = self.projects(client, headers, username)
            actor = sign_in(self.auth, username, '198.51.100.241')['actor'] if username else None
            for project in ('p1', 'p2'):
                for permission in PROJECT_PERMISSIONS:
                    with self.subTest(profile=name, project=project, permission=permission):
                        if actor is None:
                            continue
                        try:
                            self.store.require_permission(actor, project, permission)
                            allowed = True
                        except (Forbidden, NotFound):
                            allowed = False
                        self.assertEqual(permission in published.get(project, {}).get('permissions', []), allowed)

    def test_a_key_is_checked_by_the_resolver_as_well(self):
        for name in ('key of the global administrator', 'key of a project administrator', 'read key of a project administrator'):
            client, headers, _ = self.profile(name)
            published = self.projects(client, headers, None)
            actor = self.auth.authenticate_bearer(headers['Authorization'].split(' ', 1)[1])
            for project in ('p1', 'p2'):
                for permission in PROJECT_PERMISSIONS:
                    with self.subTest(profile=name, project=project, permission=permission):
                        try:
                            self.store.require_permission(actor, project, permission)
                            allowed = True
                        except (Forbidden, NotFound):
                            allowed = False
                        self.assertEqual(permission in published.get(project, {}).get('permissions', []), allowed)

    def test_share_and_owner_are_published_exactly_where_the_routes_of_the_members_and_the_transfer_allow_them(self):
        # an owner, an administrator of the project that is not its owner, a member with every permission but `admin`, and a reader; each asks the real routes with a user that does not exist:
        # authorized, the answer is the 404 `user_not_found`; not authorized, a 403 or the 404 `not_found` of a project it does not see
        self.store.create_user(self.admin, {'username': 'dan', 'project_ids': ['p1'], 'scopes': ['read']})
        owner, owner_headers = self.session('ana')
        self.assertEqual(owner.post('/v1/projects', json={'id': 'mine', 'title': 'Mine'}, headers=owner_headers).status_code, 200)
        for user, level in (('bea', 'admin'), ('cai', 'read_write'), ('dan', 'read')):
            if level == 'admin':
                self.observer.execute("INSERT INTO memory.project_grants VALUES(%s,'mine','admin')", (self.ids(user),))
            else:
                self.assertEqual(owner.put('/v1/projects/mine/members/%s' % self.ids(user), json={'level': level}, headers=owner_headers).status_code, 200)
        expected = {'ana': {'share': LEVELS, 'owner': True}, 'bea': {'share': LEVELS}, 'cai': {}, 'dan': {}, 'root-user': {'share': LEVELS, 'owner': True}}
        for username, want in expected.items():
            client, headers = self.session(username)
            shown = self.projects(client, headers, username).get('mine', {})
            with self.subTest(user=username):
                self.assertEqual({k: v for k, v in shown.items() if k in ('share', 'owner')}, want)
            for level in LEVELS:
                with self.subTest(user=username, share=level):
                    response = client.put('/v1/projects/mine/members/no-such-user', json={'level': level}, headers=headers)
                    if level in want.get('share', []):
                        self.assertEqual((response.status_code, response.json()['error']['code']), (404, 'user_not_found'), response.text)
                    else:
                        self.assertIn(response.status_code, (403, 404))
                        self.assertNotEqual(response.json()['error']['code'], 'user_not_found')
            with self.subTest(user=username, owner=True):
                response = client.put('/v1/projects/mine/owner', json={'actor_id': 'no-such-user'}, headers=headers)
                if want.get('owner'):
                    self.assertEqual((response.status_code, response.json()['error']['code']), (404, 'user_not_found'), response.text)
                else:
                    self.assertIn(response.status_code, (403, 404))
                    self.assertNotEqual(response.json()['error']['code'], 'user_not_found')

    def test_a_personal_project_is_not_published_as_transferable(self):
        client, headers = self.session('ana')
        client.post('/v1/projects', json={'id': 'mine', 'title': 'Mine'}, headers=headers)
        self.assertTrue(self.projects(client, headers, 'ana')['mine']['owner'])
        self.observer.execute("UPDATE memory.projects SET personal=true WHERE id='mine'")
        shown = self.projects(client, headers, 'ana')['mine']
        self.assertNotIn('owner', shown)
        self.assertEqual(client.put('/v1/projects/mine/owner', json={'actor_id': self.ids('cai')}, headers=headers).status_code, 409, 'the route refuses it as well')

    def test_a_permission_taken_away_leaves_the_next_capabilities_at_once(self):
        client, headers = self.session('ana')
        self.assertEqual(self.projects(client, headers, 'ana')['p1']['permissions'], ['read'])
        self.store.replace_grants(self.admin, self.ids('ana'), [])
        self.assertEqual(self.projects(client, headers, 'ana'), {})

    def test_the_features_say_the_projection_of_the_projects_of_the_credential_and_only_of_those(self):
        """T-86 (CA-71): the figure of a project the credential does not see is a leak, however small."""
        self.store.set_policy(self.admin, 'p1', {'capture_mode': 'summary', 'temporal_projection': True})
        client, headers = self.session('ana')  # `read` on p1 only
        self.assertEqual(self.me(client, headers, 'ana')['capabilities']['features']['projects'], {'p1': {'temporal_projection': True}})
        self.store.replace_grants(self.admin, self.ids('ana'), [])
        features = self.me(client, headers, 'ana')['capabilities']['features']
        self.assertEqual(features, {**FEATURES, 'projects': {}})
        self.store.extraction_enabled = True
        self.assertTrue(self.me(client, headers, 'ana')['capabilities']['features']['server_extraction'])

    def test_the_quota_is_the_projects_owned_without_the_personal_one_and_only_a_user_with_a_session_has_it(self):
        self.store.projects_per_user = 3
        client, headers = self.session('ana')
        self.assertEqual(self.me(client, headers, 'ana')['capabilities']['project_quota'], {'used': 0, 'limit': 3})
        for project in ('q1', 'q2'):
            self.assertEqual(client.post('/v1/projects', json={'id': project, 'title': 'Q'}, headers=headers).status_code, 200)
        self.assertEqual(self.me(client, headers, 'ana')['capabilities']['project_quota'], {'used': 2, 'limit': 3})
        self.observer.execute("UPDATE memory.projects SET personal=true WHERE id='q1'")
        self.assertEqual(self.me(client, headers, 'ana')['capabilities']['project_quota'], {'used': 1, 'limit': 3})
        self.store.projects_per_user = 0
        self.assertNotIn('project_quota', self.me(client, headers, 'ana')['capabilities'], 'no quota: nothing to show')
        self.store.projects_per_user = 3
        root, root_headers = self.root()
        self.assertNotIn('project_quota', self.me(root, root_headers, 'root-user')['capabilities'])


class CapabilityTableTests(unittest.TestCase):
    """The table against the route table of the application and its OpenAPI: no database needed."""

    def setUp(self):
        self.app = application()

    def test_every_access_route_is_under_a_capability_or_on_the_reviewed_list(self):
        missing, stale = unmapped(self.app)
        self.assertEqual(missing, [], 'an access route with no capability: add it to ACTION_ROUTES, DELEGATE_ROUTES or NO_CAPABILITY (with its reason)')
        self.assertEqual(stale, [], 'a route of the table that the API no longer has')
        self.assertEqual(sorted(ACTION_ROUTES), sorted(ACTIONS), 'the closed vocabulary of actions')

    def test_a_new_access_route_without_a_capability_turns_the_table_red(self):
        # Any path, not only those of users, keys and the identity: the members or grants of a project are access routes too (mutant S11 of the review of phase 13).
        for path in ('/v1/users/{user_id}/roles', '/v1/projects/{project_id}/members', '/v1/projects/{project_id}/grants', '/v1/roles'):
            with self.subTest(path=path):
                app = application()
                app.add_api_route(path, lambda: {}, methods=['PUT'])
                self.assertEqual(unmapped(app), ([('PUT', path)], []))

    def test_a_route_of_the_reviewed_lists_that_the_application_no_longer_has_is_stale(self):
        app = application()
        app.router.routes = [route for route in app.router.routes if getattr(route, 'operation_id', None) not in ('memory_search', 'memory_rotate_key')]
        self.assertEqual(unmapped(app), ([], [('POST', '/v1/keys/{key_id}/rotate'), 'memory_search']))

    def test_the_operation_ids_of_the_application_are_unique(self):
        # `NOT_ACCESS` names operations: a new access route that reused the id of one of them would leave every table unseen (mutant N3 of the review of phase 13).
        counted = collections.Counter(route.operation_id for route in self.app.routes if isinstance(route, APIRoute))
        self.assertEqual(sorted(operation for operation, count in counted.items() if count > 1), [])

    def test_no_route_of_the_reviewed_list_of_project_data_is_under_the_paths_of_access(self):
        found = sorted((route.operation_id, route.path) for route in self.app.routes if isinstance(route, APIRoute) and route.operation_id in NOT_ACCESS_IDS
                       and route.operation_id not in ACCESS_PATH_EXCEPTIONS and any(route.path == root or route.path.startswith(root + '/') for root in ACCESS_PATHS))
        self.assertEqual(found, [], 'an access route on the reviewed list of project data: put it back in its table (or, with its reason, in ACCESS_PATH_EXCEPTIONS)')

    def test_no_route_of_the_reviewed_list_of_project_data_writes_the_access_tables(self):
        writers = access_writers()
        routes = {route.operation_id: route for route in self.app.routes if isinstance(route, APIRoute)}
        # The detector sees the writers of the access routes, so an empty answer below means something (one per table).
        for operation, writer in (('memory_replace_grants', 'replace_grants'), ('memory_update_user', 'set_user_disabled'), ('memory_rotate_key', 'rotate_key'),
                                  ('memory_revoke_other_sessions', 'revoke_other_sessions')):
            self.assertIn(writer, endpoint_writers(routes[operation], writers), operation)
        found = {operation: endpoint_writers(routes[operation], writers) for operation in sorted(NOT_ACCESS_IDS - set(ACCESS_WRITER_EXCEPTIONS)) if operation in routes}
        self.assertEqual({operation: called for operation, called in found.items() if called}, {},
                         'a route of the reviewed list of project data writes actors, api_keys, web_sessions or project_grants: it is an access route')

    def test_capabilities_are_an_optional_field_of_the_identity_in_the_openapi(self):
        schema = self.app.openapi()
        identity = schema['paths']['/v1/auth/me']['get']['responses']['200']['content']['application/json']['schema']
        name = identity['$ref'].rsplit('/', 1)[1]
        model = schema['components']['schemas'][name]
        self.assertIn('capabilities', model['properties'])
        self.assertNotIn('capabilities', model.get('required', []))
        capabilities = schema['components']['schemas']['Capabilities']
        self.assertEqual(sorted(capabilities['properties']), ['actions', 'delegate', 'delegate_keys', 'features', 'project_quota', 'projects'])
        self.assertEqual(sorted(capabilities['required']), ['actions', 'delegate', 'delegate_keys'], 'the new fields are optional (G4)')
        actions = capabilities['properties']['actions']['items']
        self.assertEqual(actions['enum'], list(VOCABULARY), 'the new values go at the end of the list (G5)')
        self.assertIs(actions.get('x-kairos-open-enum'), True, 'an output enum that grows is open (G5): the client ignores the values it does not know')
        self.assertIn('ignore', actions['description'].lower())
        self.assertEqual(sorted(set(VOCABULARY) - set(ACTIONS)), sorted(set(RETIRED_ACTIONS) | set(NOT_YET_PUBLISHED)), 'every value outside the published ones is retired or waits for its route')
        project = schema['components']['schemas']['ProjectCapabilities']
        self.assertEqual(sorted(project['properties']), ['can_accept_owner_offer', 'leave', 'owner', 'owner_offer', 'permissions', 'share'])
        self.assertEqual(project['required'], ['permissions'])
        self.assertEqual(sorted(project['properties']['permissions']['items']['enum']), PROJECT_PERMISSIONS)
        self.assertEqual(sorted(project['properties']['share']['items']['enum']), LEVELS)
        self.assertEqual(sorted(schema['components']['schemas']['ProjectQuota']['properties']), ['limit', 'used'])


if __name__ == '__main__':
    unittest.main()
