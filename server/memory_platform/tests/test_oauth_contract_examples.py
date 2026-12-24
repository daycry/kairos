"""CA-48 (T-71): every example of `docs/contracts/kairos-oauth-clients.examples.json` against the answer of this server, which is the contract that `kairos-mem` implements.

Each example is asked for in its own server, with the address of the examples, after what it needs has happened (`EXAMPLES`)."""
import copy
import json
import re
import unittest
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from memory_platform.app import create_app
from memory_platform.auth import token_hash
from memory_platform.config import Settings
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.chain_harness import ChainClient
from memory_platform.tests.test_access_users import UsersFixture
from memory_platform.tests.test_store import event

CONTRACT = json.loads((Path(__file__).resolve().parents[3] / 'docs' / 'contracts' / 'kairos-oauth-clients.examples.json').read_text(encoding='utf-8'))
BY_ID = {example['id']: example for example in CONTRACT['examples']}
URL = CONTRACT['base_url']
ACCEPT = {'Accept': 'application/json, text/event-stream'}
CALL = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'projects', 'arguments': {}}}
MISSING = object()


# ---- the comparison, with the rules of `notes` in the file ----
def at(answer, path):
    for step in path.split('.'):
        if not isinstance(answer, dict) or step not in answer:
            return MISSING
        answer = answer[step]
    return answer


def same(expected, found, path, variable, subset):
    """The differences of a body. A key that varies has to be there, with the type of the example."""
    if path in variable:
        return [] if type(found) is type(expected) and found not in ('', None) else ['%s: %r is not a value of the server' % (path, found)]
    if isinstance(expected, dict) and isinstance(found, dict):
        lost = ['%s.%s is not in the answer' % (path, key) for key in expected if key not in found]
        extra = [] if subset else ['%s.%s is not in the example' % (path, key) for key in found if key not in expected]
        return lost + extra + [problem for key in expected if key in found for problem in same(expected[key], found[key], path + '.' + key, variable, subset)]
    if isinstance(expected, list) and isinstance(found, list):  # sets of names: the contract gives them no order
        expected, found = sorted(expected), sorted(found)
    return [] if type(expected) is type(found) and expected == found else ['%s: %r is not %r' % (path, found, expected)]


def filled(text, found):
    """Whether `text`, with its `{holes}`, is `found`."""
    return found is not MISSING and re.fullmatch('[^&#]+'.join(re.escape(part) for part in re.split(r'\{[a-z_]+\}', text)), found) is not None


def same_address(expected, found, query_subset=False):
    if found is MISSING:
        return ['no address']
    if not query_subset:
        return [] if filled(expected, found) else ['%s is not %s' % (found, expected)]
    one, other = urlsplit(expected), urlsplit(found)
    asked, given = parse_qsl(one.query), parse_qsl(other.query)
    return [] if one[:3] == other[:3] and set(asked) <= set(given) else ['%s is not %s' % (found, expected)]


def compare(example, status, headers, body):
    """The differences between an example and an answer; [] when it is what the contract says."""
    expected = example['response']
    whole = {'headers': dict(headers), 'body': body}
    problems = [] if status == expected['status'] else ['status %d is not %d' % (status, expected['status'])]
    for name, value in expected.get('headers', {}).items():
        found = at(whole, 'headers.' + name)
        if name == 'Location':
            problems += same_address(value, found, expected.get('query_subset'))
        elif not filled(value, found):
            problems.append('%s: %r is not %r' % (name, None if found is MISSING else found, value))
    if 'body' in expected:
        problems += same(expected['body'], body, 'body', expected.get('variable', ()), expected.get('body_subset', False))
    for path, pattern in expected.get('match', {}).items():
        if not re.search(pattern, str(at(whole, path))):
            problems.append('%s does not match %s' % (path, pattern))
    problems += ['%s is in the answer' % path for path in expected.get('absent', ()) if at(whole, path) is not MISSING]
    return problems


def altered(example):
    """`(what, example)`: copies of an example that say something else, each in one place."""
    def change(what, edit):
        other = copy.deepcopy(example)
        edit(other['response'])
        return what, other

    def leaves(value, path=()):
        if isinstance(value, dict) and value:
            for key in value:
                yield from leaves(value[key], (*path, key))
        else:
            yield path

    expected = example['response']
    yield change('status', lambda r: r.update(status=r['status'] + 1))
    for name in expected.get('headers', {}):
        yield change('header ' + name, lambda r: r['headers'].update({name: 'https://elsewhere.example.test/?other=1'}))
        yield change('no header', lambda r: r['headers'].update({'X-Absent': '1'}))
    for path in leaves(expected['body']) if expected.get('body') else ():
        dotted = '.'.join(('body', *path))
        if dotted not in expected.get('variable', ()):
            def replace(response):
                holder = response['body']
                for step in path[:-1]:
                    holder = holder[step]
                holder[path[-1]] = {'other': 1}
            yield change(dotted, replace)
        yield change('absent ' + dotted, lambda r: r.setdefault('absent', []).append(dotted))
    for path in expected.get('match', {}):
        yield change('match ' + path, lambda r: r['match'].update({path: '^another$'}))
    for path in expected.get('variable', ()):
        if path.startswith('body.'):
            yield change('missing ' + path, lambda r: r['body'].update(never_there=1))


class Examples(UsersFixture):
    """`ana@ejemplo.org` reads and writes the project `kairos`, as in the examples, and `other`."""
    USER, PROJECT = 'ana@ejemplo.org', 'kairos'
    ALL = ['read', 'write', 'publish', 'validate']

    def setUp(self):
        super().setUp()
        for project in (self.PROJECT, 'other'):
            self.store.create_project(self.admin, {'id': project, 'title': project})
        self.reader = self.store.create_user(self.admin, {'username': self.USER, 'project_ids': [self.PROJECT, 'other'], 'scopes': self.ALL})['id']

    # ---- the server and who talks to it ----
    def serve(self):
        """A server of its own: the limits per minute are of each one."""
        self.app = create_app(Settings(self.dsn, allowed_origins=(URL,), public_url=URL), store=self.store)
        self.http = self.enterContext(ChainClient(self.app, base_url=URL, public_url=URL, allowed_origins=(URL,)))
        login = sign_in(self.auth, self.USER, '198.51.100.77')
        self.browser = {'Cookie': 'memory_session=' + login['session_token'], 'Origin': URL}
        self.csrf = self.http.get('/v1/auth/me', headers=self.browser).json()['csrf_token']

    def ask(self, example, headers=None, json=None, **holes):
        """The request of an example, with its `{holes}` filled."""
        def fill(value):
            for hole, given in holes.items():
                value = value.replace('{%s}' % hole, given)
            return value
        request = example['request']
        sent = {name: fill(value) for name, value in request.get('headers', {}).items()}
        fields = {'data': {name: fill(value) for name, value in request['form'].items()}} if 'form' in request else {'json': json} if json is not None else {}
        return self.http.request(request['method'], fill(request['path']), params=request.get('query'), headers={**sent, **(headers or {})}, follow_redirects=False, **fields)

    def decide(self, approve=True, level='read_write', days=90, projects=(PROJECT,)):
        """The user answers the request of `authorize-redirects-to-consent`: the address that the browser opens."""
        started = self.ask(BY_ID['authorize-redirects-to-consent'], headers=self.browser)
        request_id = started.headers['location'].partition('?request=')[2]
        answer = {'approve': True, 'project_ids': list(projects), 'level': level, 'ttl_days': days} if approve else {'approve': False}
        decided = self.http.post('/v1/oauth/requests/%s/decision' % request_id, json=answer, headers={**self.browser, 'X-CSRF-Token': self.csrf})
        self.assertEqual(decided.status_code, 200, decided.text)
        return decided.json()['redirect_to']

    def code(self, **given):
        return dict(parse_qsl(urlsplit(self.decide(**given)).query))['code']

    def exchange(self, code, example='token-authorization-code'):
        return self.ask(BY_ID[example], code=code)

    def token(self, **given):
        return self.exchange(self.code(**given)).json()['access_token']

    # ---- what happens before each example ----
    def plain(self, example):
        return self.ask(example, headers=self.browser if example['request']['path'] == '/oauth/authorize' else None)

    def approved(self, example, **given):
        return self.ask(example, code=self.code(**given)) if 'request' in example else self.exchange(self.code(**given))

    def reused(self, example):
        code = self.code()
        first = self.exchange(code).json()['access_token']
        again = self.ask(example, code=code)
        self.assertEqual(self.http.get('/v1/auth/me', headers={'Authorization': 'Bearer ' + first}).status_code, 401, 'the token of the first exchange is revoked')
        return again

    def as_token(self, example, projection=False, **given):
        self.store.set_policy(self.admin, self.PROJECT, {'capture_mode': 'summary', 'temporal_projection': projection})
        return self.ask(example, access_token=self.token(**given))

    def lost(self, example):
        token = self.token(projects=(self.PROJECT, 'other'))
        self.store.replace_grants(self.admin, self.reader, [{'project_id': self.PROJECT, 'permissions': self.ALL}])
        answer = self.ask(example, access_token=token, lost_project_id='other')
        self.assertEqual(self.http.get('/v1/projects/kairos/capture-policy', headers={'Authorization': 'Bearer ' + token}).status_code, 200, 'the token is still valid for its other projects')
        return answer

    def lowered(self, example):
        token = self.token()
        self.store.set_policy(self.admin, self.PROJECT, {'capture_mode': 'summary', 'temporal_projection': False})
        self.store.replace_grants(self.admin, self.reader, [{'project_id': self.PROJECT, 'permissions': ['read']}])
        return self.ask(example, access_token=token, json=event(self.PROJECT, generate=False))

    def rotated(self, example):
        with self.store.transaction() as c:
            made = self.store.issue_token(c, sign_in(self.auth, self.USER, '198.51.100.78')['actor'], 'oauth', 'Kairos Mem', [self.PROJECT], ['read'], 90, client_id='kairos-mem', client_name='Kairos Mem', resource=URL)
        cookie = self.browser['Cookie']
        return self.ask(example, headers={'Origin': URL}, key_id=made['id'], session=cookie, csrf_token=self.csrf)

    # ---- a program without a browser ----
    def device(self, decision=None):
        """The `device_code` of a request of the example, which the user decided if there is a `decision`."""
        started = self.ask(BY_ID['device-authorization'])
        self.assertEqual(started.status_code, 200, started.text)
        if decision is not None:
            headers = {**self.browser, 'X-CSRF-Token': self.csrf}
            verified = self.http.post('/v1/oauth/device/verify', json={'user_code': started.json()['user_code']}, headers=headers)
            self.assertEqual(verified.status_code, 200, verified.text)
            decided = self.http.post('/v1/oauth/requests/%s/decision' % verified.json()['request_id'], json=decision, headers=headers)
            self.assertEqual(decided.status_code, 200, decided.text)
        return started.json()['device_code']

    def polled(self, example, decision=None, before=()):
        """The question of the example, after others: `before` are the errors they got, None for a token."""
        code = self.device(decision)
        for error in before:
            self.assertEqual(self.ask(example, device_code=code).json().get('error'), error)
        return self.ask(example, device_code=code)

    def expired(self, example):
        code = self.device()
        self.observer.execute("UPDATE memory.oauth_grants SET created_at=created_at-interval '601 seconds',expires_at=expires_at-interval '601 seconds' WHERE device_code_hash=%s", (token_hash(code),))
        return self.ask(example, device_code=code)

    def limited(self, example):
        """The one after as many as the description says."""
        for _ in range(int(re.match(r'The (\d+)', example['description']).group(1)) - 1):
            self.assertNotEqual(self.ask(example).status_code, 429)
        return self.ask(example)


ALLOW = {'approve': True, 'project_ids': [Examples.PROJECT], 'level': 'read_write', 'ttl_days': 90}
EXAMPLES = {
    **dict.fromkeys(('as-metadata', 'protected-resource-v1', 'protected-resource-mcp', 'authorize-redirects-to-consent', 'authorize-plain-refused', 'authorize-foreign-resource',
                     'authorize-custom-agents-refused', 'authorize-redirect-other-path-refused', 'token-unknown-client', 'token-custom-agents-refused', 'token-missing-grant-type', 'v1-without-token',
                     'v1-revoked-or-expired-token', 'revoke-unknown-token'), Examples.plain),
    **dict.fromkeys(('token-authorization-code', 'token-wrong-verifier', 'token-foreign-resource'), Examples.approved),
    'token-scope-reduced': lambda test, example: test.approved(example, level='read'),
    'token-validity-180': lambda test, example: test.approved(example, days=180),
    'token-validity-365': lambda test, example: test.approved(example, days=365),
    'token-code-reused': Examples.reused,
    'auth-me-oauth-token': lambda test, example: test.as_token(example, projection=True),
    'auth-me-read-only-token': lambda test, example: test.as_token(example, level='read'),
    'auth-me-no-temporal-projection': Examples.as_token,
    'project-access-lost-not-found': Examples.lost,
    'project-access-lost-forbidden': Examples.lowered,
    'rotate-oauth-token': Examples.rotated,
    # A message that the server reads: one that is not of MCP is a 400 whoever sends it.
    'mcp-revoked-or-expired-token': lambda test, example: test.ask(example, headers=ACCEPT, json=CALL),
    'token-rate-limited': Examples.limited,
    **dict.fromkeys(('device-authorization', 'device-authorization-foreign-resource', 'device-custom-agents-refused'), Examples.plain),
    'device-authorization-rate-limited': Examples.limited,
    'device-token-pending': Examples.polled,
    'device-token-slow-down': lambda test, example: test.polled(example, before=('authorization_pending',)),
    'device-token-approved': lambda test, example: test.polled(example, ALLOW),
    'device-token-reused': lambda test, example: test.polled(example, ALLOW, before=(None,)),
    'device-token-expired': Examples.expired,
    'device-token-denied': lambda test, example: test.polled(example, {'approve': False}),
}
# What the browser takes back to the client: an address, and no answer of the server to compare.
REDIRECTS = {'callback-approved': lambda test: test.decide(), 'callback-declined': lambda test: test.decide(approve=False)}


class ContractTests(Examples):
    def answer(self, name):
        self.serve()
        found = EXAMPLES[name](self, BY_ID[name])
        try:
            body = found.json()
        except ValueError:
            body = None
        names = {header.lower(): header for header in BY_ID[name]['response'].get('headers', {})}
        names.setdefault('location', 'Location')
        return found.status_code, {names.get(header, header): value for header, value in found.headers.items()}, body

    def test_every_example_is_what_this_server_answers_and_one_that_says_something_else_is_red(self):
        for name in EXAMPLES:
            with self.subTest(example=name):
                answer = self.answer(name)
                self.assertEqual(compare(BY_ID[name], *answer), [])
                for what, other in altered(BY_ID[name]):
                    with self.subTest(altered=what):
                        self.assertNotEqual(compare(other, *answer), [])
                self.doCleanups_of_the_server()

    def test_the_addresses_that_the_browser_takes_back(self):
        for name, happen in REDIRECTS.items():
            with self.subTest(example=name):
                self.serve()
                address = happen(self)
                self.assertEqual(same_address(BY_ID[name]['redirect'], address), [])
                self.assertNotEqual(same_address(BY_ID[name]['redirect'].replace('state=synthetic-state-0001', 'state=another'), address), [])
                self.doCleanups_of_the_server()

    def doCleanups_of_the_server(self):
        """The grants of the user as they were; the server itself goes at the end of the test."""
        self.store.replace_grants(self.admin, self.reader, [{'project_id': project, 'permissions': self.ALL} for project in (self.PROJECT, 'other')])


class CoverageTests(unittest.TestCase):
    def test_no_example_is_left_without_a_test(self):
        self.assertEqual(len(BY_ID), len(CONTRACT['examples']), 'an id that repeats')
        tables = (EXAMPLES, REDIRECTS)
        self.assertEqual(sorted(name for table in tables for name in table), sorted(BY_ID), 'each example is in one table, and only in one')
        self.assertEqual((CONTRACT['contract_version'], CONTRACT['status']), (1, 'stable'))


if __name__ == '__main__':
    unittest.main()
