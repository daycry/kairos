"""T-59 (CA-30, DC-06, DC-15): the client of Kairos, the registration of the others (RFC 7591) and the redirect URI each may use (RFC 8252)."""
from datetime import datetime, timedelta, timezone
import json
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from psycopg.errors import QueryCanceled

from memory_platform import limits, store_oauth
from memory_platform.admin import prune_tables
from memory_platform.app import create_app
from memory_platform.config import RETENTION_DEFAULTS, Settings
from memory_platform.errors import StoreBusy
from memory_platform.oauth_clients import FIRST_PARTY, Client, redirect_allowed
from memory_platform.tests.test_access_users import ORIGIN, UsersFixture

URL = 'https://kairos.example.com'
HOSTS = ('app.example.com',)
DEVICE = 'urn:ietf:params:oauth:grant-type:device_code'
# What Claude Code, Codex and OpenCode send (T-54)
SENT = {'client_name': 'Claude Code (kairos)', 'redirect_uris': ['http://localhost:53682/callback'], 'grant_types': ['authorization_code', 'refresh_token'], 'response_types': ['code'],
        'token_endpoint_auth_method': 'none', 'scope': 'read write', 'application_type': 'native', 'client_uri': 'https://client.example.com'}
BAD_REDIRECTS = (
    'http://localhost.evil.example/callback', 'http://127.0.0.1.evil.example/callback', 'http://user@127.0.0.1/callback', 'http://127.0.0.1:80@evil.example/callback', 'http://127.0.0.1/callback#x',
    'http://127.0.0.1/callback#', 'https://127.0.0.1/callback', 'https://localhost/callback', 'http://127.0.0.2/callback', 'http://127.1/callback', 'http://2130706433/callback', 'http://0.0.0.0/callback',
    'http://[::1/callback', 'http://[::2]/callback', 'http://[::ffff:127.0.0.1]/callback', 'http://127.0.0.1:0/callback', 'http://127.0.0.1:65536/callback', 'http://127.0.0.1:/callback',
    'http://127.0.0.1:+80/callback', 'http://127.0.0.1\\@evil.example/callback', 'http://127.0.0.1/call back', 'http://127.0.0.1/callback\n', 'http://127.0.0.1/callback\x00', 'http://127.0.0.1/%zz',
    'http://127.0.0.1/ca\u00f1a', ' http://127.0.0.1/callback', 'HTTP://127.0.0.1/callback', '//127.0.0.1/callback', '/callback', '', 'javascript:alert(1)', 'data:text/html,x', 'cursor://callback',
    'com.example.app:/callback', 'urn:ietf:wg:oauth:2.0:oob', 'file:///callback', 'https://evil.example/callback', 'https://app.example.com.evil.example/callback', 'https://evil.example/app.example.com',
    'https://x.app.example.com/callback', 'https://user@app.example.com/callback', 'https://app.example.com:8443/callback', 'https://app.example.com/callback#x', 'https://app.example.com',
    'http://app.example.com/callback', 'https://App.example.com/callback', 'http://127.0.0.1/' + 'a' * 600,
    # what the answer of the authorization adds: a second one would be read instead of ours
    *('http://127.0.0.1/callback?' + query for query in ('code=x', 'state=x', 'iss=x', 'error=x', 'error_description=x', 'error_uri=x', 'a=b&code=x', 'code', 'code=', '%63ode=x', 'st%61te=x')), 'https://app.example.com/callback?a=b&iss=x',
    None, 7, ['http://127.0.0.1/callback'], {})


class RedirectTests(unittest.TestCase):
    def test_which_ones_a_client_may_register(self):
        for uri in ('http://127.0.0.1/callback', 'http://127.0.0.1:53682/callback', 'http://[::1]:53682/callback', 'http://localhost:19876/mcp/oauth/callback', 'http://localhost/',
                    'http://127.0.0.1:65535/a?b=c%20d', 'http://127.0.0.1/a?codes=x&Code=x&b=code', 'https://app.example.com/callback', 'https://app.example.com/a/b?c=d'):
            with self.subTest(uri=uri):
                self.assertTrue(redirect_allowed(uri, HOSTS))
        for uri in BAD_REDIRECTS:
            with self.subTest(uri=uri):
                self.assertFalse(redirect_allowed(uri, HOSTS))
        self.assertFalse(redirect_allowed('https://app.example.com/callback', ()), 'the list is empty by default')

    def accepts(self, registered, asked, hosts=HOSTS):
        return Client('c', 'C', (registered,), ('authorization_code',), 'dcr').accepts(asked, hosts)

    def test_only_the_port_of_the_loopback_is_free(self):
        for registered, asked in (('http://127.0.0.1/callback', 'http://127.0.0.1:53682/callback'), ('http://127.0.0.1:1/callback', 'http://127.0.0.1:2/callback'),
                                  ('http://localhost:1/callback', 'http://localhost/callback'), ('http://[::1]:1/callback', 'http://[::1]:2/callback'), ('http://127.0.0.1/a?b=c', 'http://127.0.0.1:9/a?b=c')):
            with self.subTest(registered=registered, asked=asked):
                self.assertTrue(self.accepts(registered, asked))
        for asked in ('http://127.0.0.1:1/callback/', 'http://127.0.0.1:1/cb', 'http://127.0.0.1:1/Callback', 'http://127.0.0.1:1/callback?x=1', 'http://127.0.0.1:1/', 'http://127.0.0.1:1/x/../callback',
                      'http://127.0.0.1:1/%63allback', 'http://localhost:1/callback', 'http://[::1]:1/callback', *BAD_REDIRECTS):
            with self.subTest(asked=asked):
                self.assertFalse(self.accepts('http://127.0.0.1:1/callback', asked))

    def test_any_other_one_is_compared_whole_and_its_host_is_still_on_the_list(self):
        uri = 'https://app.example.com/callback'
        self.assertTrue(self.accepts(uri, uri))
        for asked in (uri + '/', uri + '?x=1', 'https://app.example.com:443/callback', 'http://app.example.com/callback'):
            with self.subTest(asked=asked):
                self.assertFalse(self.accepts(uri, asked))
        self.assertFalse(self.accepts(uri, uri, ()), 'a host taken off the list')


class FirstPartyTests(unittest.TestCase):
    def test_kairos_mem_is_the_only_one(self):
        self.assertEqual(list(FIRST_PARTY), ['kairos-mem'])
        client = FIRST_PARTY['kairos-mem']
        self.assertEqual((client.client_id, client.name, client.kind, client.grant_types), ('kairos-mem', 'Kairos Mem', 'first_party', ('authorization_code', DEVICE)))
        for asked, good in (('http://127.0.0.1:53682/callback', True), ('http://[::1]:53682/callback', True), ('http://localhost:53682/callback', False), ('http://127.0.0.1:53682/cb', False),
                            ('http://127.0.0.1:53682/callback/', False)):
            with self.subTest(asked=asked):
                self.assertEqual(client.accepts(asked, HOSTS), good)


class SettingsTests(unittest.TestCase):
    def test_the_switch_and_the_hosts(self):
        with patch.dict('os.environ', {'MEMORY_DSN': 'postgresql://x'}, clear=True):
            settings = Settings.from_env()
            self.assertEqual((settings.oauth_dcr, settings.oauth_redirect_hosts), (True, ()))
        with patch.dict('os.environ', {'MEMORY_DSN': 'postgresql://x', 'MEMORY_OAUTH_DCR': '0', 'MEMORY_OAUTH_REDIRECT_HOSTS': ' App.example.com, b.example.com '}, clear=True):
            settings = Settings.from_env()
            self.assertEqual((settings.oauth_dcr, settings.oauth_redirect_hosts), (False, ('app.example.com', 'b.example.com')))
        for bad in ('*', '*.example.com', 'https://app.example.com', 'app.example.com:443', 'app.example.com/x', '127.0.0.1', 'localhost', 'a.example.com,', 'a..example.com', '[::1]'):
            with self.subTest(bad=bad), patch.dict('os.environ', {'MEMORY_DSN': 'postgresql://x', 'MEMORY_OAUTH_REDIRECT_HOSTS': bad}, clear=True), \
                    self.assertRaisesRegex(ValueError, 'MEMORY_OAUTH_REDIRECT_HOSTS'):
                Settings.from_env()


class RegisterTests(UsersFixture):
    now = 1000.0

    def setUp(self):
        super().setUp()
        self.web = self.server()

    def server(self, **given):
        settings = Settings(self.dsn, allowed_origins=(ORIGIN,), mount_mcp=False, **{'public_url': URL, 'oauth_redirect_hosts': HOSTS, **given})
        client = TestClient(create_app(settings, store=self.store, auth=self.auth))
        client.app.state.ip_window.clock = lambda: self.now
        return client

    def register(self, web=None, headers=None, **changed):
        """`...` takes a field away."""
        return (web or self.web).post('/oauth/register', json={name: value for name, value in {**SENT, **changed}.items() if value is not ...}, headers=headers)

    def refused(self, answer, code):
        self.assertEqual((answer.status_code, answer.json()['error']), (400, code), answer.text)
        self.assertEqual(set(answer.json()), {'error', 'error_description'})
        self.assertEqual(answer.headers['cache-control'], 'no-store')
        self.now += 3600  # another window: these tests are about the answer
        self.assertEqual(self.count('SELECT count(*) FROM memory.oauth_clients'), 0)

    def test_a_client_is_registered_with_what_the_server_admits(self):
        answer = self.register()
        self.assertEqual(answer.status_code, 201, answer.text)
        body = answer.json()
        self.assertRegex(body.pop('client_id'), r'^dcr_[A-Za-z0-9_-]{32}$')
        self.assertAlmostEqual(body.pop('client_id_issued_at'), datetime.now(timezone.utc).timestamp(), delta=120)
        self.assertEqual(body, {'client_name': SENT['client_name'], 'redirect_uris': SENT['redirect_uris'], 'grant_types': ['authorization_code'], 'response_types': ['code'],
                                'token_endpoint_auth_method': 'none'})
        self.assertEqual(answer.headers['cache-control'], 'no-store')
        row = self.observer.execute('SELECT kind,client_name,redirect_uris,grant_types,metadata,registered_ip,last_token_at FROM memory.oauth_clients WHERE client_id=%s',
                                    (answer.json()['client_id'],)).fetchone()
        self.assertEqual(row, ('dcr', SENT['client_name'], SENT['redirect_uris'], ['authorization_code'], None, 'testclient', None))
        self.assertNotEqual(self.register().json()['client_id'], answer.json()['client_id'])

    def test_it_is_found_again_by_its_id(self):
        made = self.register(redirect_uris=['http://127.0.0.1/callback', 'https://app.example.com/callback']).json()
        self.assertEqual(made['grant_types'], ['authorization_code'])
        self.assertEqual(self.store.oauth_client(made['client_id'], 'dcr'),
                         {'client_name': SENT['client_name'], 'redirect_uris': made['redirect_uris'], 'grant_types': made['grant_types']})
        self.assertIsNone(self.store.oauth_client('dcr_unknown', 'dcr'))
        self.assertIsNone(self.store.oauth_client(made['client_id'], 'cimd'))

    def test_the_defaults_of_the_rfc(self):
        answer = self.register(client_name=..., grant_types=..., response_types=..., scope=...)
        self.assertEqual(answer.status_code, 201, answer.text)
        self.assertEqual((answer.json()['grant_types'], answer.json()['response_types']), (['authorization_code'], ['code']))
        self.assertNotIn('client_name', answer.json())

    def test_a_redirect_uri_that_is_not_allowed(self):
        for uris in (*([uri] for uri in BAD_REDIRECTS), ..., [], None, 'http://127.0.0.1/callback', {}, ['http://127.0.0.1/callback', 'https://evil.example/callback'], ['http://127.0.0.1/callback'] * 11):
            with self.subTest(uris=uris):
                self.refused(self.register(redirect_uris=uris), 'invalid_redirect_uri')

    def test_cursor_registers_the_loopback_and_its_own_page_and_the_host_of_the_page_has_to_be_allowed(self):
        """As its documentation says: both addresses in one registration. One that is not allowed refuses it whole, so without its host Cursor does not connect to this computer either."""
        uris = ['http://localhost:8787/callback', 'https://www.cursor.com/agents/mcp/oauth/callback']
        for hosts in ((), ('cursor.com',), ('app.example.com',)):
            with self.subTest(hosts=hosts):
                self.refused(self.register(self.server(oauth_redirect_hosts=hosts), redirect_uris=uris), 'invalid_redirect_uri')
        answer = self.register(self.server(oauth_redirect_hosts=('www.cursor.com',)), redirect_uris=uris)
        self.assertEqual((answer.status_code, answer.json()['redirect_uris']), (201, uris), answer.text)

    def test_a_client_that_is_not_public_or_asks_for_nothing_we_give(self):
        for name, values in (('token_endpoint_auth_method', ('client_secret_basic', 'client_secret_post', 'private_key_jwt', ..., None, ['none'])),
                             ('grant_types', ([], ['refresh_token'], [DEVICE], ['client_credentials', 'password', 'implicit'], 'authorization_code', [['authorization_code']], None, {})),
                             ('response_types', (['token'], 'code', [{}], []))):
            for value in values:
                with self.subTest(name=name, value=value):
                    self.refused(self.register(**{name: value}), 'invalid_client_metadata')

    def test_the_name_is_bounded_and_has_nothing_that_hides(self):
        for name in ('', '   ', 'a' * 121, 'a\nb', 'a\x00b', 'a\x1b[31m', 'a\u202egnp', 'a\u200bb', 'a\u2028b', '\ud800', 7, ['a'], None,
                     # nothing to see, or something hidden between letters
                     '\u3164', '\u2800', '\u115f', '\uffa0', '\u0301', '...', '\U0001f512', 'Kairos\u034f Mem', 'Kairos\ufe0f Mem', 'Kairos\u3164Mem', 'Kairos\u2800Mem', 'Kairos Mem\u180b', 'Kairos Mem\U000e0100', 'Kairos\u17b4Mem',
                     'password=synthetic-secret-1234567890'):
            with self.subTest(name=ascii(name)):
                self.refused(self.web.post('/oauth/register', content=json.dumps({**SENT, 'client_name': name}), headers={'Content-Type': 'application/json'}), 'invalid_client_metadata')
        for name in ('a' * 120, 'Agente de Ana (\u00f1, \u65e5\u672c)', '<b>x</b>', '7', 'Cafe\u0301'):  # text, not HTML: who shows it escapes it
            with self.subTest(name=ascii(name)):
                self.assertEqual(self.register(client_name=name).json()['client_name'], name)

    def test_what_is_not_a_json_object(self):
        good, kind = json.dumps(SENT).encode(), 'application/json'
        for content, sent in ((b'', kind), (b'[]', kind), (b'"x"', kind), (b'{', kind), (b'\xff', kind), (b'[' * 9000, kind), (json.dumps({**SENT, 'x': 'a' * 16384}).encode(), kind),
                              (good, 'text/plain'), (good, 'application/x-www-form-urlencoded')):
            with self.subTest(content=content[:20], sent=sent):
                self.refused(self.web.post('/oauth/register', content=content, headers={'Content-Type': sent}), 'invalid_client_metadata')
        self.assertEqual(self.web.post('/oauth/register', content=good, headers={'Content-Type': 'Application/JSON; charset=utf-8'}).status_code, 201)

    def test_nothing_of_the_request_is_in_the_refusal(self):
        for changed in ({'client_name': 'canary\n'}, {'redirect_uris': ['http://canary.example/']}, {'token_endpoint_auth_method': 'canary'}, {'grant_types': ['canary']}):
            with self.subTest(changed=changed):
                answer = self.register(**changed)
                self.assertEqual(answer.status_code, 400)
                self.assertNotIn('canary', answer.text + str(answer.headers))

    def test_thirty_an_hour_for_each_ip(self):
        self.assertEqual(limits.IP_WINDOWS['register'], (30, 3600))
        for _ in range(30):
            self.assertEqual(self.register().status_code, 201)
        self.now += 60
        answer = self.register()
        self.assertEqual((answer.status_code, answer.json()['error'], answer.headers['retry-after']), (429, 'rate_limited', '3540'))
        self.assertEqual(self.count('SELECT count(*) FROM memory.oauth_clients'), 30)
        self.assertEqual(self.register(redirect_uris=['x']).status_code, 429, 'refused before the body is read')
        with patch('memory_platform.app.client_address', return_value='198.51.100.2'):
            self.assertEqual(self.register().status_code, 201, 'another IP has its own count')
        self.now += 3540
        self.assertEqual(self.register().status_code, 201)

    def test_switched_off_there_is_no_route_and_no_announcement(self):
        for given, announced in (({'oauth_dcr': False}, False), ({'public_url': ''}, False), ({}, True)):
            web = self.server(**given)
            with self.subTest(given=given):
                self.assertEqual(self.register(web).status_code, 201 if announced else 404)
                self.assertEqual(web.get('/.well-known/oauth-authorization-server').json().get('registration_endpoint'), URL + '/oauth/register' if announced else None)
        self.assertEqual(self.count('SELECT count(*) FROM memory.oauth_clients'), 1)

    def test_the_ones_that_never_got_a_token_are_purged_after_thirty_days(self):
        ids = {name: self.register().json()['client_id'] for name in ('new', 'old', 'used', 'signing in')}
        now = datetime.now(timezone.utc)
        for name, days in (('new', 29), ('old', 31), ('used', 400), ('signing in', 400)):
            self.observer.execute('UPDATE memory.oauth_clients SET created_at=%s WHERE client_id=%s', (now - timedelta(days=days), ids[name]))
        self.observer.execute('UPDATE memory.oauth_clients SET last_token_at=%s WHERE client_id=%s', (now - timedelta(days=300), ids['used']))
        self.observer.execute("INSERT INTO memory.oauth_grants(id,flow,client_id,expires_at) VALUES('g1','code',%s,clock_timestamp()+interval '5 minutes')", (ids['signing in'],))
        self.assertEqual(prune_tables(self.store, RETENTION_DEFAULTS, dry_run=True)['tables']['oauth_clients']['would_delete'], 1)
        report = prune_tables(self.store, RETENTION_DEFAULTS, batch=1)['tables']['oauth_clients']
        self.assertEqual((report['deleted'], report['window_days']), (1, 30))
        self.assertEqual({row[0] for row in self.observer.execute('SELECT client_id FROM memory.oauth_clients').fetchall()}, set(ids.values()) - {ids['old']})
        self.assertEqual(prune_tables(self.store, RETENTION_DEFAULTS)['tables']['oauth_clients']['deleted'], 0)

    def test_a_registration_takes_away_twenty_that_never_got_a_token(self):
        self.observer.execute("INSERT INTO memory.oauth_clients(client_id,kind,created_at,last_token_at) SELECT 'old-'||n,'dcr',clock_timestamp()-interval '31 days',NULL FROM generate_series(1,25) n")
        self.observer.execute("INSERT INTO memory.oauth_clients(client_id,kind,created_at,last_token_at) VALUES('used','dcr',clock_timestamp()-interval '400 days',clock_timestamp()-interval '300 days'),"
                              "('recent','dcr',clock_timestamp()-interval '29 days',NULL),('document','cimd',clock_timestamp()-interval '400 days',NULL),('signing in','dcr',clock_timestamp()-interval '400 days',NULL)")
        self.observer.execute("INSERT INTO memory.oauth_grants(id,flow,client_id,expires_at) VALUES('g1','code','signing in',clock_timestamp()+interval '5 minutes')")
        self.assertEqual(self.register().status_code, 201)
        self.assertEqual(self.count("SELECT count(*) FROM memory.oauth_clients WHERE client_id LIKE 'old-%%'"), 5)
        self.assertEqual(self.register().status_code, 201)
        self.assertEqual({row[0] for row in self.observer.execute("SELECT client_id FROM memory.oauth_clients WHERE client_id NOT LIKE 'dcr!_%' ESCAPE '!'").fetchall()}, {'used', 'recent', 'document', 'signing in'})

    def test_there_is_a_maximum_of_clients_without_a_token(self):
        self.assertEqual(store_oauth.UNUSED_CLIENTS_MAX, 10_000)
        self.observer.execute("INSERT INTO memory.oauth_clients(client_id,kind,last_token_at) VALUES('used','dcr',clock_timestamp()),('document','cimd',NULL)")
        with patch.object(store_oauth, 'UNUSED_CLIENTS_MAX', 2):
            self.assertEqual([self.register().status_code for _ in range(2)], [201, 201])
            answer = self.register()
            self.assertEqual((answer.status_code, answer.json()['error'], answer.headers['retry-after']), (503, 'temporarily_unavailable', '3600'))
            self.assertEqual(self.count('SELECT count(*) FROM memory.oauth_clients'), 4)
            self.observer.execute("UPDATE memory.oauth_clients SET last_token_at=clock_timestamp() WHERE client_id=(SELECT client_id FROM memory.oauth_clients WHERE client_id LIKE 'dcr%%' LIMIT 1)")
            self.assertEqual(self.register().status_code, 201, 'one that got a token does not count')

    def seed(self, **clients):
        """Registered clients: identifier -> (hours since then, IP)."""
        for name, (hours, ip) in clients.items():
            self.observer.execute("INSERT INTO memory.oauth_clients(client_id,kind,created_at,registered_ip) VALUES(%s,'dcr',clock_timestamp()-%s*interval '1 hour',%s)", (name, hours, ip))

    def come(self, ip):
        with patch('memory_platform.app.client_address', return_value=ip):
            return self.register()

    def left(self):
        return {row[0] for row in self.observer.execute("SELECT client_id FROM memory.oauth_clients WHERE client_id NOT LIKE 'dcr!_%' ESCAPE '!'").fetchall()}

    def test_with_the_maximum_the_oldest_one_makes_room_after_a_day(self):
        self.seed(older=(26, 'a'), old=(25, 'b'), signing_in=(30, 'c'), used=(500, 'd'), new=(23, 'e'))
        self.observer.execute("INSERT INTO memory.oauth_grants(id,flow,client_id,expires_at) VALUES('g1','code','signing_in',clock_timestamp()+interval '5 minutes')")
        self.observer.execute("UPDATE memory.oauth_clients SET last_token_at=created_at WHERE client_id='used'")
        self.observer.execute("INSERT INTO memory.oauth_clients(client_id,kind,created_at,fetched_at) VALUES('document','cimd',clock_timestamp()-interval '40 hours',clock_timestamp())")
        with patch.object(store_oauth, 'UNUSED_CLIENTS_MAX', 4):
            for gone in ('older', 'old'):
                before = self.left()
                self.assertEqual(self.come('198.51.100.1').status_code, 201)
                self.assertEqual(before - self.left(), {gone})
            answer = self.come('198.51.100.1')
            self.assertEqual((answer.status_code, answer.json()['error'], answer.headers['retry-after']), (503, 'temporarily_unavailable', '3600'))
            self.assertEqual(self.left(), {'signing_in', 'used', 'new', 'document'})
            self.assertEqual(self.count("SELECT count(*) FROM memory.oauth_clients WHERE kind='dcr' AND last_token_at IS NULL"), 4)

    def test_a_hundred_without_a_token_for_each_ip(self):
        self.assertEqual(store_oauth.UNUSED_CLIENTS_PER_IP, 100)
        for ip, network, other in (('198.51.100.1', '198.51.100.1', '198.51.100.2'), ('2001:db8:1:2::7', '2001:db8:1:2::/64', '2001:db8:1:3::7')):
            with self.subTest(ip=ip):
                self.observer.execute('DELETE FROM memory.oauth_clients')
                self.observer.execute("INSERT INTO memory.oauth_clients(client_id,kind,registered_ip) SELECT 'n'||n,'dcr',%s FROM generate_series(1,99) n", (network,))
                self.assertEqual(self.come(ip).status_code, 201)
                answer = self.come(ip)
                self.assertEqual((answer.status_code, set(answer.json()), answer.json()['error'], answer.headers['retry-after']), (429, {'error', 'error_description'}, 'rate_limited', '3600'))
                self.assertEqual(self.count('SELECT count(*) FROM memory.oauth_clients'), 100)
                self.assertEqual(self.come(other).status_code, 201, 'another IP registers')
                self.observer.execute("UPDATE memory.oauth_clients SET created_at=clock_timestamp()-interval '25 hours' WHERE client_id IN ('n7','n8')")
                self.seed(elsewhere=(90, 'x'))
                self.assertEqual(self.come(ip).status_code, 201, 'one of its own, of more than a day, makes room')
                self.assertEqual((len(self.left() & {'n7', 'n8'}), 'elsewhere' in self.left()), (1, True))
                self.observer.execute("UPDATE memory.oauth_clients SET last_token_at=clock_timestamp() WHERE client_id='n9'")
                self.assertEqual([self.come(ip).status_code for _ in range(3)], [201, 201, 429], 'one that got a token does not count')

    def test_of_two_registrations_at_once_the_second_counts_the_first(self):
        for name, limit in (('UNUSED_CLIENTS_MAX', 1), ('UNUSED_CLIENTS_PER_IP', 1)):
            with self.subTest(name=name), patch.object(store_oauth, name, limit):
                self.observer.execute('DELETE FROM memory.oauth_clients')
                one, two = (Client('dcr_' + letter * 32, None, ('http://127.0.0.1/callback',), ('authorization_code',), 'dcr') for letter in 'ab')
                # the first stops with its transaction open, about to insert (`canonical`), and the second is seen waiting
                waited, first, second = self.run_held(lambda: self.store.register_client(one, '198.51.100.1'), lambda: self.store.register_client(two, '198.51.100.1'), store_oauth, 'canonical')
                self.assertTrue(waited)
                self.assertIsInstance(first, int)
                self.assertEqual(getattr(second, 'code', second), 'temporarily_unavailable' if name == 'UNUSED_CLIENTS_MAX' else 'rate_limited')
                self.assertEqual(self.count('SELECT count(*) FROM memory.oauth_clients'), 1)

    def test_the_redirect_uris_have_a_size_for_all_of_them(self):
        def uris(total):
            return ['http://127.0.0.1/%d' % n + 'a' * (400 - 18) for n in range(5)] + ['http://127.0.0.1/' + 'b' * (total - 5 * 400 - 17)]
        self.assertEqual([len(''.join(uris(total))) for total in (2048, 2049)], [2048, 2049])
        self.refused(self.register(redirect_uris=uris(2049)), 'invalid_redirect_uri')
        self.assertEqual(self.register(redirect_uris=uris(2048)).status_code, 201)


class AnswerTests(unittest.TestCase):
    FORM = {'error', 'error_description'}

    def test_every_error_of_oauth_has_the_form_of_the_rfcs(self):
        store = Mock()
        web = TestClient(create_app(Settings('unused', public_url=URL, mount_mcp=False), store, Mock(), Mock()), raise_server_exceptions=False)
        found = {}
        for name, failure in (('store_busy', StoreBusy()), ('store_timeout', QueryCanceled('canary')), ('service_unavailable', RuntimeError('canary'))):
            store.register_client.side_effect = failure
            found[name] = web.post('/oauth/register', json=SENT)
        found['body_too_large'] = web.post('/oauth/register', content=b'x' * 2_000_000)
        found['not_found'] = web.get('/oauth/unknown')
        found['method_not_allowed'] = web.delete('/oauth/register')
        with patch.dict(limits.IP_WINDOWS, register=(0, 60)):
            found['rate_limited'] = web.post('/oauth/register', json=SENT)
        for code, answer in found.items():
            with self.subTest(code=code):
                self.assertEqual((set(answer.json()), answer.json()['error']), (self.FORM, code))
                self.assertIsInstance(answer.json()['error_description'], str)
                self.assertNotIn('canary', answer.text)
        self.assertEqual([answer.status_code for answer in found.values()], [503, 503, 503, 413, 404, 405, 429])
        self.assertRegex(found['rate_limited'].headers['retry-after'], '^[1-9][0-9]*$')
        self.assertEqual(found['method_not_allowed'].headers['allow'], 'POST')

    def test_no_answer_is_kept_not_even_the_one_of_a_failure_nobody_foresaw(self):
        store, auth = Mock(), Mock()
        store.register_client.side_effect = store.exchange_code.side_effect = auth.authenticate_session.side_effect = auth.authenticate_bearer.side_effect = RuntimeError('canary')
        web = TestClient(create_app(Settings('unused', public_url=URL, mount_mcp=False), store, auth, Mock()), raise_server_exceptions=False)
        sent = {'grant_type': 'authorization_code', 'client_id': 'kairos-mem', 'code': 'x', 'redirect_uri': 'http://127.0.0.1/callback', 'code_verifier': 'v' * 43}
        for answer in (web.post('/oauth/register', json=SENT), web.post('/oauth/token', data=sent), web.get('/v1/projects'), web.get('/v1/auth/me', headers={'Authorization': 'Bearer mp_x'})):
            with self.subTest(path=answer.request.url.path):
                self.assertEqual((answer.status_code, answer.headers.get('cache-control')), (503, 'no-store'))
                self.assertNotIn('canary', answer.text)

    def test_the_errors_of_the_rest_do_not_change(self):
        web = TestClient(create_app(Settings('unused', public_url=URL, mount_mcp=False), Mock(), Mock(), Mock()), raise_server_exceptions=False)
        self.assertEqual(web.get('/unknown').json(), {'detail': 'Not Found'})
        self.assertEqual(web.post('/v1/events', content=b'x' * 2_000_000).json()['error'], {'code': 'body_too_large', 'message': 'Request body exceeds limit'})

    def test_a_database_that_fails_is_not_an_error_of_the_client(self):
        store = Mock()
        store.register_client.side_effect = RuntimeError('canary')
        web = TestClient(create_app(Settings('unused', public_url=URL, mount_mcp=False), store, Mock(), Mock()), raise_server_exceptions=False)
        answer = web.post('/oauth/register', json=SENT)
        self.assertEqual(answer.status_code, 503)
        self.assertNotIn('canary', answer.text)


if __name__ == '__main__':
    unittest.main()
