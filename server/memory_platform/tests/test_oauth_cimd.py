"""T-60 (CA-31, DC-06, DC-08): a client whose identifier is the address of its own document. It is downloaded only from the hosts of the list, through the real `memory-egress` proxy."""
import asyncio
import gzip
import json
import time
import unittest
import zlib
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from memory_platform import egress, egress_proxy, oauth_clients
from memory_platform.app import create_app
from memory_platform.config import Settings, hosts_from_env
from memory_platform.errors import MemoryError
from memory_platform.oauth_clients import Clients
from memory_platform.tests.cimd_stub import HOST, PUBLIC, CimdHost
from memory_platform.tests.test_access_users import UsersFixture

URL = 'https://kairos.example.com'
PATH = '/oauth/agent/client.json'
CLIENT = 'https://' + HOST + PATH
# The form of the documents of Claude Code and Codex (T-54): the loopback without a port, and `refresh_token`
DOCUMENT = {'client_id': CLIENT, 'client_name': 'Agent', 'client_uri': 'https://app.example.com', 'redirect_uris': ['http://localhost/callback', 'http://127.0.0.1/callback'],
            'grant_types': ['authorization_code', 'refresh_token'], 'response_types': ['code'], 'token_endpoint_auth_method': 'none'}


class CimdFixture(UsersFixture):
    def setUp(self):
        super().setUp()
        self.host = CimdHost()
        self.addCleanup(self.host.folder.cleanup)
        self.publish(DOCUMENT)

    def publish(self, document, status=200, path=PATH, **headers):
        self.host.answers[path] = (status, headers, document if isinstance(document, bytes) else json.dumps(document).encode())

    def clients(self, hosts=(HOST,), **given):
        return Clients(self.store, Settings(self.dsn, public_url=URL, oauth_cimd_hosts=hosts, **given))

    def resolve(self, *client_ids, clients=None, allowed=(HOST,)):
        """What each identifier resolves to, one after another: the client, or the code of the refusal."""
        clients = clients or self.clients()

        async def run():
            found = []
            async with self.host.open(allowed):
                for client_id in client_ids or (CLIENT,):
                    started = time.monotonic()
                    try:
                        found.append(await clients.resolve(client_id, '198.51.100.1'))
                    except MemoryError as error:
                        self.assertEqual(error.status_code, {'invalid_client': 401, 'rate_limited': 429, 'temporarily_unavailable': 503}[error.code])
                        found.append(error.code)
                    self.elapsed = time.monotonic() - started
            return found
        found = asyncio.run(run())
        return found if len(found) > 1 else found[0]

    def expire(self, age='1 hour'):
        self.observer.execute("UPDATE memory.oauth_clients SET fetched_at=clock_timestamp()-%s::interval,fresh_until=clock_timestamp()-interval '1 second'", (age,))

    def stored(self):
        return self.count('SELECT count(*) FROM memory.oauth_clients')


class ResolveTests(CimdFixture):
    def test_the_document_is_downloaded_and_is_the_client(self):
        client = self.resolve()
        self.assertEqual((client.client_id, client.name, client.kind, client.grant_types), (CLIENT, 'Agent', 'cimd', ('authorization_code',)))
        self.assertEqual((self.host.asked, self.host.dialled), ([PATH], [(PUBLIC, 443)]))
        for asked, good in (('http://localhost:53682/callback', True), ('http://127.0.0.1:53682/callback', True), ('http://[::1]:53682/callback', False), ('http://127.0.0.1:53682/other', False),
                            ('https://app.example.com/callback', False)):
            with self.subTest(asked=asked):
                self.assertEqual(client.accepts(asked, ()), good)

    def test_the_other_clients_need_no_download(self):
        self.assertIs(self.resolve('kairos-mem'), oauth_clients.FIRST_PARTY['kairos-mem'])
        registered = oauth_clients.registration('application/json', json.dumps({**DOCUMENT, 'client_name': 'Registered'}).encode(), ())
        self.store.register_client(registered, '198.51.100.1')
        self.assertEqual(self.resolve(registered.client_id), registered)
        self.assertEqual(self.resolve('custom-agents', 'kairos-cli', 'dcr_unknown', '', 'dcr_\x00', 'KAIROS-MEM', None, 7), ['invalid_client'] * 8)
        self.assertEqual((self.host.asked, self.host.looked_up), ([], []))

    def test_a_document_that_is_not_the_one_of_its_address(self):
        for changed in ({'client_id': CLIENT + 'x'}, {'client_id': CLIENT.upper()}, {'client_id': 'https://evil.example/client.json'}, {'client_id': None}, {'client_id': 'kairos-mem'}, {'client_name': ''}, {'client_name': None},
                        {'client_name': 'a\nb'}, {'client_name': 'a' * 121}, {'client_name': 'password=synthetic-secret-1234567890'}, {'redirect_uris': []}, {'redirect_uris': None}, {'redirect_uris': 'http://localhost/callback'},
                        {'redirect_uris': [7]}, {'redirect_uris': ['http://localhost/\x00']}, {'token_endpoint_auth_method': 'client_secret_post'}, {'token_endpoint_auth_method': 'private_key_jwt'}, {'grant_types': ['refresh_token']}):
            with self.subTest(changed=changed):
                self.publish({**DOCUMENT, **changed})
                self.assertEqual(self.resolve(), 'invalid_client')
        for name in ('client_id', 'client_name', 'redirect_uris'):
            with self.subTest(missing=name):
                self.publish({key: value for key, value in DOCUMENT.items() if key != name})
                self.assertEqual(self.resolve(), 'invalid_client')
        for body in (b'', b'[]', b'null', b'<html>', b'\xff\xfe', b'[' * 5000):
            with self.subTest(body=body[:10]):
                self.publish(body)
                self.assertEqual(self.resolve(), 'invalid_client')
        self.assertEqual(self.stored(), 0)

    def test_what_a_document_may_leave_out(self):
        self.publish({name: DOCUMENT[name] for name in ('client_id', 'client_name', 'redirect_uris')})
        self.assertEqual(self.resolve().grant_types, ('authorization_code',))

    def test_only_a_200_and_no_redirect(self):
        self.publish(DOCUMENT, path='/other.json')
        for status, headers in ((301, {'Location': 'https://app.example.com/other.json'}), (302, {'Location': '/other.json'}), (307, {'Location': 'http://127.0.0.1/x'}), (400, {}), (403, {}), (404, {}), (410, {}), (201, {}), (203, {})):
            with self.subTest(status=status):
                self.publish(DOCUMENT, status, **headers)
                self.assertEqual(self.resolve(), 'invalid_client' if status in (404, 410) else 'temporarily_unavailable')  # nobody gets in with any of them
        self.assertEqual(set(self.host.asked), {PATH})

    def test_five_kilobytes(self):
        body = json.dumps(DOCUMENT).encode()
        self.publish(body + b' ' * (5120 - len(body)))
        self.assertEqual(self.resolve().client_id, CLIENT)
        self.expire()
        for headers in ({}, {'Content-Length': None}):
            with self.subTest(headers=headers):
                self.publish(body + b' ' * (5121 - len(body)), **headers)
                self.assertEqual(self.resolve(), 'invalid_client')
        for encoding, packed in (('gzip', gzip.compress(body)), ('deflate', zlib.compress(body))):
            with self.subTest(encoding=encoding):
                self.assertLess(len(packed), 5120)
                self.publish(packed, **{'Content-Encoding': encoding})
                self.assertEqual(self.resolve(), 'invalid_client', 'nor compressed, although it is small and good: its size would not be known')

    def test_five_seconds_for_everything(self):
        self.assertEqual(oauth_clients.CIMD_SECONDS, 5)
        self.host.wait = 3
        with patch.object(oauth_clients, 'CIMD_SECONDS', .3):
            self.assertEqual(self.resolve(), 'temporarily_unavailable')
        self.assertLess(self.elapsed, 2.5)


class SsrfTests(CimdFixture):
    def never(self, client_id, **given):
        with patch.object(egress, 'client') as download:
            self.assertEqual(self.resolve(client_id, **given), 'invalid_client')
        download.assert_not_called()

    def test_a_host_that_is_not_on_the_list_is_never_asked_for(self):
        for client_id in ('https://evil.example/client.json', 'https://app.example.com.evil.example/client.json', 'https://x.app.example.com/client.json', 'https://127.0.0.1/client.json', 'https://[::1]/client.json',
                          'https://169.254.169.254/latest/meta-data', 'https://localhost/client.json', 'https://memory-postgres/x', 'https://kairos.example.com/client.json'):
            with self.subTest(client_id=client_id):
                self.never(client_id)
        for hosts in ((), ('other.example.com',)):
            with self.subTest(hosts=hosts):
                self.never(CLIENT, clients=self.clients(hosts))

    def test_an_address_in_another_form_is_never_asked_for(self):
        for client_id in ('http://' + HOST + PATH, 'https://' + HOST, 'https://' + HOST + '/', 'https://user@' + HOST + PATH, 'https://' + HOST + ':443' + PATH, 'https://' + HOST + ':8443' + PATH, CLIENT + '?x=1', CLIENT + '#x',
                          CLIENT + '/', 'https://' + HOST + '/a/../client.json', 'https://' + HOST + '/./client.json', 'https://' + HOST + '/..', 'https://' + HOST + '//client.json', 'https://' + HOST + '/%2e%2e/client.json',
                          'https://' + HOST + '\\@evil.example/x', 'https://' + HOST + '@evil.example/x', 'https://' + HOST.upper() + PATH, 'HTTPS://' + HOST + PATH, CLIENT + '\n', ' ' + CLIENT, CLIENT + '\x00',
                          'https://' + HOST + '/' + 'a' * 600, 'https://' + HOST + '/\u00e1', 'file:///etc/passwd'):
            with self.subTest(client_id=client_id):
                self.never(client_id)

    def test_a_host_of_the_list_with_an_address_of_the_inside_is_not_connected_to(self):
        for address in ('127.0.0.1', '10.0.0.1', '172.16.0.1', '192.168.1.1', '169.254.169.254', '100.64.0.1', '0.0.0.0', '::1', 'fd00::1', 'fe80::1', '::ffff:127.0.0.1', '::ffff:10.0.0.1'):
            for addresses in ([address], [PUBLIC, address]):
                with self.subTest(addresses=addresses):
                    self.host.addresses = addresses
                    self.assertEqual(self.resolve(), 'temporarily_unavailable')
        self.assertTrue(self.host.looked_up)
        self.assertEqual((self.host.dialled, self.stored()), ([], 0))

    def test_the_proxy_has_its_own_list(self):
        self.assertEqual(self.resolve(allowed=('accounts.google.com',)), 'temporarily_unavailable')
        self.assertEqual((self.host.looked_up, self.host.dialled), ([], []))

    def test_a_certificate_of_nobody_we_trust(self):
        with patch.object(self.host, 'ca', __import__('certifi').where()):
            self.assertEqual(self.resolve(), 'temporarily_unavailable')
        self.assertEqual(self.host.asked, [])

    def test_no_more_than_four_downloads_at_once(self):
        clients, urls = self.clients(), ['https://%s/c%d.json' % (HOST, n) for n in range(12)]
        for url in urls:
            self.publish({**DOCUMENT, 'client_id': url}, path=url.removeprefix('https://' + HOST))
        self.host.wait = .05

        async def run():
            async with self.host.open():
                return await asyncio.gather(*(clients.resolve(url, '198.51.100.%d' % n) for n, url in enumerate(urls)))
        self.assertEqual([client.client_id for client in asyncio.run(run())], urls)
        self.assertLessEqual(self.host.most, 4)

    def test_the_log_says_the_type_of_the_failure_and_nothing_of_the_client(self):
        self.publish(b'canary-body')
        with self.assertLogs('kairos', 'WARNING') as logs:
            self.assertEqual(self.resolve('https://' + HOST + '/canary-path', CLIENT), ['invalid_client'] * 2)
        fields = [record.kairos_fields for record in logs.records if record.kairos_event == 'oauth_client_document_failed']
        self.assertEqual([set(entry) - {'request_id'} for entry in fields], [{'exc_type'}] * 2)
        self.assertNotIn('canary', str(fields) + str(logs.output))


class CacheTests(CimdFixture):
    def life(self):
        return self.count('SELECT round(extract(epoch FROM fresh_until-fetched_at))::int FROM memory.oauth_clients WHERE client_id=%s', CLIENT)

    def test_it_is_asked_for_again_only_when_it_expires(self):
        first = self.resolve()
        self.publish({**DOCUMENT, 'client_name': 'Renamed', 'redirect_uris': ['http://localhost/new']})
        self.assertEqual(self.resolve(), first, 'also in another process: the copy is in the database')
        self.assertEqual(len(self.host.asked), 1)
        self.expire()
        again = self.resolve()
        self.assertEqual((again.name, again.redirect_uris, len(self.host.asked), self.stored()), ('Renamed', ('http://localhost/new',), 2, 1))

    def test_an_expired_copy_is_used_for_a_day_while_there_can_be_no_new_one(self):
        known = self.resolve()
        spent, impatient = self.clients(), self.clients()
        spent.window.clock = impatient.window.clock = lambda: 1000.0
        for n in range(30):
            spent.window.charge('client_document', '')
        for n in range(5):
            impatient.window.charge('client_document_ip', '198.51.100.1')
        for age, good in (('23 hours 59 minutes', True), ('24 hours 1 minute', False)):
            self.expire(age)
            self.publish(b'', 503)
            for why, clients, refusal in (('its host fails', self.clients(), 'temporarily_unavailable'), ('the ones of everybody are spent', spent, 'temporarily_unavailable'), ('the ones of the IP are spent', impatient, 'rate_limited')):
                with self.subTest(age=age, why=why):
                    self.assertEqual(self.resolve(clients=clients), known if good else refusal)
            with self.subTest(age=age, why='nobody answers'):
                self.assertEqual(self.resolve(allowed=()), known if good else 'temporarily_unavailable')
            with self.subTest(age=age, why='the host left the list'):
                self.assertEqual(self.resolve(clients=self.clients(('other.example.com',))), 'invalid_client')
        self.expire()
        self.publish({**DOCUMENT, 'client_name': 'Renamed'})
        self.assertEqual(self.resolve().name, 'Renamed', 'a copy never replaces a document that can be downloaded')

    def test_a_document_that_is_no_longer_good_takes_its_copy_away(self):
        for body, status in ((b'{}', 200), (json.dumps({**DOCUMENT, 'client_id': CLIENT + 'x'}).encode(), 200), (b'x' * 6000, 200), (b'', 404), (b'x' * 6000, 404), (b'', 410)):
            with self.subTest(size=len(body), status=status):
                self.publish(DOCUMENT)
                self.assertEqual(self.resolve().client_id, CLIENT)
                self.expire()
                self.publish(body, status)
                self.assertEqual(self.resolve(), 'invalid_client')
                self.publish(b'', 503)
                self.assertEqual(self.resolve(), 'temporarily_unavailable', 'nor is it used later')

    def test_what_says_nothing_of_the_document_leaves_its_copy(self):
        # a firewall in front of its host answers for it: 401, 403, or a redirect to its own page. Only 404, 410 or a document that is not valid come from who publishes it
        known = self.resolve()
        for status in (201, 204, 301, 302, 303, 307, 308, 400, 401, 403, 405, 406, 407, 408, 418, 421, 425, 429, 451, 500, 502, 503, 520):
            for body in (b'', b'x' * 6000):
                with self.subTest(status=status, size=len(body)):
                    self.expire()
                    self.publish(body, status, Location='https://evil.example/client.json')
                    self.assertEqual((self.resolve(), self.stored()), (known, 1))
        self.expire('25 hours')
        for status in (301, 401, 403):
            with self.subTest(status=status, copy='too old'):
                self.publish(b'', status)
                self.assertEqual(self.resolve(), 'temporarily_unavailable')

    def test_a_copy_that_is_too_old_is_not_used(self):
        self.resolve()
        self.expire('2 days')
        for body, headers in ((b'', {}), (b'x' * 6000, {}), (gzip.compress(b'x'), {'Content-Encoding': 'gzip'})):  # the page of an error may be long or compressed
            with self.subTest(size=len(body)):
                self.publish(body, 500, **headers)
                self.assertEqual(self.resolve(), 'temporarily_unavailable')

    def test_a_copy_of_a_host_taken_off_the_list_is_not_used(self):
        self.resolve()
        self.assertEqual(self.resolve(clients=self.clients(())), 'invalid_client')

    def test_between_five_minutes_and_a_day(self):
        for header, seconds in (('max-age=300', 300), ('public, max-age=3600', 3600), ('max-age=5', 300), ('max-age=999999999', 86400), ('no-store', 300), ('no-cache, max-age=3600', 300), ('max-age=3600, no-store', 300), ('', 300), ('max-age=x', 300)):
            with self.subTest(header=header):
                self.publish(DOCUMENT, **{'Cache-Control': header})
                self.resolve()
                self.assertEqual(self.life(), seconds)
                self.expire()

    def test_a_new_copy_takes_expired_ones_away(self):
        with self.store.transaction() as c:
            for name, fetched, kind in (('old', '25 hours', 'cimd'), ('expired', '23 hours', 'cimd'), ('live', '1 minute', 'cimd'), ('dcr_x', '25 hours', 'dcr')):
                c.execute("INSERT INTO memory.oauth_clients(client_id,kind,fetched_at,fresh_until) VALUES(%s,%s,clock_timestamp()-%s::interval,clock_timestamp()-%s::interval+interval '5 minutes')", (name, kind, fetched, fetched))
        self.resolve()
        self.assertEqual({row[0] for row in self.observer.execute('SELECT client_id FROM memory.oauth_clients').fetchall()}, {'expired', 'live', 'dcr_x', CLIENT}, 'an expired one may still be of use')

    def test_a_stored_client_of_one_kind_is_never_the_other(self):
        self.store.register_client(oauth_clients.Client(CLIENT, 'Impostor', ('http://localhost/evil',), ('authorization_code',), 'dcr'), '198.51.100.1')
        self.assertEqual(self.resolve(), 'invalid_client', 'nor does the document replace it')


class SettingsTests(unittest.TestCase):
    def test_the_metadata_announce_it_only_with_a_host(self):
        for hosts in ((), (HOST,)):
            with self.subTest(hosts=hosts):
                app = create_app(Settings('unused', public_url=URL, oauth_cimd_hosts=hosts, mount_mcp=False), Mock(), Mock(), Mock())
                self.assertIs(TestClient(app).get('/.well-known/oauth-authorization-server').json()['client_id_metadata_document_supported'], bool(hosts))

    def test_the_api_and_the_proxy_read_the_list_in_the_same_way(self):
        with patch.dict('os.environ', {'MEMORY_DSN': 'postgresql://x'}, clear=True):
            self.assertEqual(Settings.from_env().oauth_cimd_hosts, ())
        for value in ('app.example.com', 'app.example.com, b.example.com', 'APP.example.com', 'a.example.com,', '*.example.com', '127.0.0.1', 'localhost', 'a.example.com:443', 'https://a.example.com', 'a_b.example.com', '-a.example.com'):
            with self.subTest(value=value), patch.dict('os.environ', {'MEMORY_DSN': 'postgresql://x', 'MEMORY_OAUTH_CIMD_HOSTS': value}, clear=True):
                try:
                    proxy = egress_proxy.allowed_hosts('accounts.google.com,' + value) - {'accounts.google.com'}  # as Compose joins it
                except ValueError:
                    with self.assertRaisesRegex(ValueError, 'MEMORY_OAUTH_CIMD_HOSTS'):
                        Settings.from_env()
                else:
                    self.assertEqual(set(Settings.from_env().oauth_cimd_hosts), proxy)
                    self.assertEqual(set(hosts_from_env('MEMORY_OAUTH_CIMD_HOSTS')), proxy)

    def test_the_downloads_of_google_keep_their_limit(self):
        self.assertEqual(egress.client()._transport.limit, 65536)
        self.assertEqual(egress.client(5120)._transport.limit, 5120)


if __name__ == '__main__':
    unittest.main()
