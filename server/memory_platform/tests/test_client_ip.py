"""CA-14, CA-15 (T-27): the IP of the client behind the web proxy, `MEMORY_TRUSTED_PROXIES` and `X-Forwarded-For`.

The API takes the rightmost address of `X-Forwarded-For` that is not a trusted proxy, and only when the peer that connected is one; with no trusted proxy, the
header is ignored and the peer is the client, as before. The proxy is simulated at the ASGI boundary (the peer of the connection is set; the HTTP proxies are in
`test_login_proxy.py`).
"""
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from memory_platform import config, limits
from memory_platform.app import _address, client_address
from memory_platform.config import Settings
from memory_platform.tests.test_oidc_flow import GoogleFixture

ORIGIN = 'http://127.0.0.1:5173'
TRUSTED = config.trusted_proxies('10.0.0.0/24, 172.18.0.0/24')


def through(app, peer):
    """The app as a client at `peer` reaches it: the address of the connection is the peer, whatever the headers say."""
    async def asgi(scope, receive, send):
        if scope['type'] in ('http', 'websocket'):
            scope = {**scope, 'client': (peer, 40000)}
        await app(scope, receive, send)
    return asgi


class AddressTests(unittest.TestCase):
    def test_without_trusted_proxies_the_header_is_ignored(self):
        self.assertEqual(client_address('10.0.0.2', ['203.0.113.5'], ()), '10.0.0.2')

    def test_a_peer_that_is_not_trusted_is_the_client_whatever_it_sends(self):
        self.assertEqual(client_address('198.51.100.7', ['203.0.113.5'], TRUSTED), '198.51.100.7')
        self.assertEqual(client_address('testclient', ['203.0.113.5'], TRUSTED), 'testclient')

    def test_a_trusted_peer_gives_the_rightmost_address_that_is_not_trusted(self):
        self.assertEqual(client_address('10.0.0.2', ['203.0.113.5'], TRUSTED), '203.0.113.5')
        self.assertEqual(client_address('10.0.0.2', ['1.1.1.1, 203.0.113.5'], TRUSTED), '203.0.113.5', 'what the client wrote on the left is not believed')

    def test_two_trusted_proxies_chained(self):
        self.assertEqual(client_address('10.0.0.2', ['203.0.113.5, 172.18.0.3'], TRUSTED), '203.0.113.5')
        self.assertEqual(client_address('10.0.0.2', ['9.9.9.9, 203.0.113.5', '172.18.0.3'], TRUSTED), '203.0.113.5', 'several header lines are one list, in order')

    def test_a_malformed_header_falls_back_to_the_peer(self):
        for header in (['not-an-ip'], ['203.0.113.5:443'], ['203.0.113.5, , 172.18.0.3'], [''], ['[2001:db8::1]']):
            with self.subTest(header=header):
                self.assertEqual(client_address('10.0.0.2', header, TRUSTED), '10.0.0.2')
        self.assertEqual(client_address('10.0.0.2', ['garbage, 203.0.113.5'], TRUSTED), '203.0.113.5', 'only what is walked must parse: the left part is the client\'s')

    def test_no_header_is_the_peer_and_every_hop_trusted_is_the_leftmost(self):
        self.assertEqual(client_address('10.0.0.2', [], TRUSTED), '10.0.0.2')
        self.assertEqual(client_address('10.0.0.2', ['172.18.0.9, 10.0.0.3'], TRUSTED), '172.18.0.9')

    def test_an_ipv6_zone_in_a_forwarded_address_falls_back_to_the_peer(self):
        self.assertEqual(client_address('10.0.0.2', ['fe80::1%client-zone'], TRUSTED), '10.0.0.2')

    def test_the_forwarded_walk_is_bounded_across_header_lines(self):
        peer = '10.0.0.2'
        trusted_hops = ','.join(['10.0.0.3'] * 8)
        with patch('memory_platform.app._address', wraps=_address) as parse:
            self.assertEqual(client_address(peer, ['203.0.113.5', trusted_hops, trusted_hops], TRUSTED), peer)
            self.assertLessEqual(parse.call_count, 17)  # includes the peer
        self.assertEqual(client_address(peer, ['10.0.0.3,' * 200 + '203.0.113.5', trusted_hops], TRUSTED), '203.0.113.5')

    def test_the_forwarded_walk_is_bounded_within_a_single_header_line(self):
        peer = '10.0.0.2'
        hops = ',10.0.0.3'
        self.assertEqual(client_address(peer, ['203.0.113.5' + hops * 15], TRUSTED), '203.0.113.5')
        with patch('memory_platform.app._address', wraps=_address) as parse:
            self.assertEqual(client_address(peer, ['203.0.113.5' + hops * 16], TRUSTED), peer)
            self.assertEqual(parse.call_count, 17)  # includes the peer
        self.assertEqual(client_address(peer, ['10.0.0.3' + hops * 16], TRUSTED), peer)

    def test_mapped_ipv4_shares_its_ipv4_bucket(self):
        for ipv4 in ('192.0.2.1', '192.0.2.2'):
            with self.subTest(ipv4=ipv4):
                self.assertEqual(limits.ip_bucket('::ffff:' + ipv4), limits.ip_bucket(ipv4))

    def test_6to4_shares_its_embedded_ipv4_bucket(self):
        for ip in ('2002:c000:0201:1::1', '2002:c000:0201:ffff::1'):
            with self.subTest(ip=ip):
                self.assertEqual(limits.ip_bucket(ip), limits.ip_bucket('192.0.2.1'))
        self.assertEqual(limits.ip_bucket('2002:c000:0202::1'), limits.ip_bucket('192.0.2.2'))

    def test_teredo_shares_the_client_ipv4_bucket_independently_of_the_server(self):
        # The complement of c000:0201 (192.0.2.1) is 3fff:fdfe.
        for ip in ('2001:0:cb00:7101:0:ffff:3fff:fdfe', '2001:0:cb00:7102:8000:1234:3fff:fdfe'):
            with self.subTest(ip=ip):
                self.assertEqual(limits.ip_bucket(ip), limits.ip_bucket('192.0.2.1'))
        self.assertEqual(limits.ip_bucket('2001:0:cb00:7101:0:ffff:3fff:fdfd'), limits.ip_bucket('192.0.2.2'))

    def test_ipv6_and_mapped_ipv4(self):
        trusted = config.trusted_proxies('10.0.0.0/24,fd00::/64')
        self.assertEqual(client_address('::ffff:10.0.0.2', ['2001:db8::5'], trusted), '2001:db8::5')
        self.assertEqual(client_address('fd00::2', ['::ffff:203.0.113.5'], trusted), '203.0.113.5')


class SettingsTests(unittest.TestCase):
    def test_the_list_and_its_refusals(self):
        self.assertEqual(config.trusted_proxies(''), ())
        self.assertEqual([str(n) for n in config.trusted_proxies(' 10.0.0.0/24 , 172.18.0.5,fd00::/64 ')], ['10.0.0.0/24', '172.18.0.5/32', 'fd00::/64'])
        for raw in ('nonsense', '10.0.0.1/24', '0.0.0.0/0', '::/0', '10.0.0.0/24,,', '10.0.0.0/33'):
            with self.subTest(raw=raw), self.assertRaises(ValueError) as raised:
                config.trusted_proxies(raw)
            self.assertIn('MEMORY_TRUSTED_PROXIES', str(raised.exception))

    def test_a_trusted_proxy_cannot_have_an_ipv6_zone(self):
        for raw in ('fe80::1%eth0', '10.0.0.2, fe80::1%eth0/128'):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, 'MEMORY_TRUSTED_PROXIES'):
                config.trusted_proxies(raw)

    def test_broad_proxy_networks_stop_startup(self):
        for raw in ('0.0.0.0/1,128.0.0.0/1', '10.0.0.0/23', 'fd00::/63'):
            with self.subTest(raw=raw), patch.dict('os.environ', {'MEMORY_DSN': 'postgresql://unused', 'MEMORY_TRUSTED_PROXIES': raw}):
                with self.assertRaisesRegex(ValueError, 'MEMORY_TRUSTED_PROXIES'):
                    Settings.from_env()

    def test_an_invalid_list_stops_the_start(self):
        with patch.dict('os.environ', {'MEMORY_DSN': 'postgresql://unused', 'MEMORY_TRUSTED_PROXIES': '10.0.0.0/24,example.org'}), self.assertRaises(ValueError) as raised:
            Settings.from_env()
        self.assertIn('MEMORY_TRUSTED_PROXIES', str(raised.exception))
        with self.assertRaises(ValueError):
            Settings('unused', trusted_proxies=('bad',))
        with patch.dict('os.environ', {'MEMORY_DSN': 'postgresql://unused', 'MEMORY_TRUSTED_PROXIES': '172.18.0.0/24'}):
            self.assertEqual(Settings.from_env().trusted_proxies, ('172.18.0.0/24',))
        with patch.dict('os.environ', {'MEMORY_DSN': 'postgresql://unused'}):
            self.assertEqual(Settings.from_env().trusted_proxies, (), 'unset: no proxy is trusted, as before')


class HttpTests(GoogleFixture):
    def setUp(self):
        super().setUp()
        self.app = self.application(trusted_proxies=('10.0.0.0/24',))

    def through(self, peer, app=None):
        return self.client(through(app or self.app, peer))

    def fails(self, client, forwarded, times=1):
        """Logins that this client started and that Google refuses; where the last one ends."""
        client.headers['X-Forwarded-For'] = forwarded
        with patch.object(self.stub, 'token_status', 400):
            for _ in range(times):
                started = self.ask(client)
                state = parse_qs(urlsplit(started.json()['authorize_url']).query)['state'][0] if started.status_code == 200 else 'unknown'
                location = self.callback(state, client).headers['location']
        return location

    def enters(self, client, forwarded):
        client.headers['X-Forwarded-For'] = forwarded
        self.assertEqual(self.callback(self.start(client)['state'], client).headers['location'], '/app')

    def stored(self, table):
        with self.psycopg.connect(self.dsn) as c:
            return [row[0] for row in c.execute(f'SELECT DISTINCT client_ip FROM memory.{table}')]

    def test_ca13_through_the_proxy_a_fails_ten_times_b_enters_and_the_eleventh_of_a_is_refused(self):
        proxy = self.through('10.0.0.2')
        self.assertEqual(self.fails(proxy, '203.0.113.1', 10), '/login?error=access_denied')
        self.assertEqual(self.fails(proxy, '203.0.113.1'), '/login?error=rate_limited')
        blocked = self.ask(proxy)
        self.assertEqual((blocked.status_code, blocked.json()['error']['code']), (429, 'rate_limited'))
        self.assertGreaterEqual(int(blocked.headers['Retry-After']), 1)
        self.enters(proxy, '203.0.113.2')
        self.assertEqual((self.stored('login_attempts'), self.stored('web_sessions'), sorted(self.stored('oidc_states'))), (['203.0.113.1'], ['203.0.113.2'], ['203.0.113.1', '203.0.113.2']))
        self.assertEqual([s['client_ip'] for s in proxy.get('/v1/auth/sessions').json()['items']], ['203.0.113.2'])

    def test_a_header_from_a_peer_that_is_not_trusted_neither_dodges_the_block_nor_blocks_another_ip(self):
        attacker = self.through('198.51.100.7')
        for index in range(10):  # a new address each time: it is still the peer that is counted
            self.assertEqual(self.fails(attacker, f'203.0.113.{100 + index}'), '/login?error=access_denied')
        self.assertEqual(self.fails(attacker, '203.0.113.9'), '/login?error=rate_limited', 'the header does not dodge the block')
        self.enters(self.through('10.0.0.2'), '203.0.113.9')
        self.assertEqual(self.stored('login_attempts'), ['198.51.100.7'])

    def test_what_the_client_writes_in_the_header_is_not_believed_behind_the_proxy(self):
        # The proxy appends the address it saw: what is on its left came from the client, in the start and in the callback alike.
        proxy = self.through('10.0.0.2')
        for index in range(10):
            self.assertEqual(self.fails(proxy, f'198.51.100.{index}, 203.0.113.1'), '/login?error=access_denied')
        self.assertEqual((self.stored('login_attempts'), self.stored('oidc_states')), (['203.0.113.1'], ['203.0.113.1']))
        self.assertEqual(self.fails(proxy, '198.51.100.99, 203.0.113.1'), '/login?error=rate_limited')
        self.assertEqual(self.ask(proxy).status_code, 429)
        self.enters(proxy, '203.0.113.1, 198.51.100.0')  # one of the addresses A wrote is not blocked

    def test_an_ipv6_network_is_one_client_behind_the_proxy(self):
        proxy = self.through('10.0.0.2')
        for index in range(1, 11):
            self.assertEqual(self.fails(proxy, f'2001:db8:0:1::{index:x}'), '/login?error=access_denied')
        self.assertEqual(self.stored('login_attempts'), ['2001:db8:0:1::/64'])
        self.assertEqual(self.fails(proxy, '2001:db8:0:1::ff'), '/login?error=rate_limited')
        self.assertEqual(self.ask(proxy).status_code, 429)
        self.enters(proxy, '2001:db8:0:2::ff')
        self.assertEqual(self.stored('web_sessions'), ['2001:db8:0:2::ff'], 'the session keeps the full address')

    def test_metrics_in_internal_mode_is_still_404_through_the_proxy(self):
        proxy = self.through('10.0.0.2')
        self.assertEqual(proxy.get('/metrics', headers={'X-Forwarded-For': '203.0.113.30'}).status_code, 404)
        self.assertEqual(proxy.get('/metrics').status_code, 200, 'without the headers of a proxy, the internal network still reads it')

    def test_without_trusted_proxies_the_peer_is_the_client_as_before(self):
        self.fails(self.through('10.0.0.2', self.application()), '203.0.113.40')
        self.assertEqual(self.stored('login_attempts'), ['10.0.0.2'])


if __name__ == '__main__':
    unittest.main()
