"""CA-13, CA-15 (T-26, T-43): the login counts only failures (the refused callbacks of Google) and blocks only by the IP of the client, with a 429 `rate_limited` and `Retry-After`
from the one constructor of DC-2. The route itself is `test_oidc_negative.py`; the address of the client behind a proxy, `test_client_ip.py` and `test_login_proxy.py`.
"""
import unittest
from unittest.mock import patch

from memory_platform import config, limits
from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.errors import MemoryError
from memory_platform.tests import accounts
from memory_platform.tests.limit_messages import limit_message


class Fixture(accounts.Fixture):
    def setUp(self):
        super().setUp()
        self.addCleanup(limits.configure_login, limits.DEFAULT_MAX_FAILURES, limits.DEFAULT_WINDOW)

    def rows(self, query='SELECT count(*) FROM memory.login_attempts', *args):
        with self.psycopg.connect(self.dsn) as c:
            return c.execute(query, args).fetchone()[0]

    def fail_login(self, ip, times=1):
        for _ in range(times):
            self.store.record_google_failure(ip)

    def passes(self, ip):
        self.assertIsNone(self.store.consume_oidc_state('unknown', 'unknown', ip))

    def blocked(self, ip):
        with self.assertRaises(MemoryError) as raised:
            self.store.consume_oidc_state('unknown', 'unknown', ip)
        return raised.exception


class FailuresOnlyTests(Fixture):
    def test_ca12_thirty_correct_logins_in_a_row_from_one_ip_leave_no_row(self):
        for _ in range(30):
            self.assertEqual(accounts.sign_in(self.auth, 'ana', '192.0.2.10')['actor']['username'], 'ana')
        self.assertEqual(self.rows(), 0, 'a correct login is not a failure: it leaves nothing in login_attempts')

    def test_ca13_ten_failures_block_their_ip_with_retry_after_and_no_other(self):
        self.fail_login('192.0.2.11', 9)
        self.passes('192.0.2.11')
        self.fail_login('192.0.2.11')
        self.passes('192.0.2.12')
        error = self.blocked('192.0.2.11')
        self.assertEqual((error.code, error.status_code), ('rate_limited', 429))
        self.assertTrue(1 <= error.retry_after <= limits.DEFAULT_WINDOW, error.retry_after)
        self.assertEqual(error.message, limit_message('rate_limited', error.retry_after), 'the wait travels in the fixed message too (DC-2)')
        self.assertEqual(self.rows(), 10, 'the refused attempt is not written')

    def test_a_correct_login_does_not_clear_the_failures_of_its_ip(self):
        self.fail_login('192.0.2.13', 9)
        accounts.sign_in(self.auth, 'ana', '192.0.2.13')
        self.fail_login('192.0.2.13')
        self.assertEqual(self.blocked('192.0.2.13').code, 'rate_limited', 'an attacker with an account of its own does not clear its counter')

    def test_the_window_ends_the_block_and_retry_after_says_when(self):
        with self.psycopg.connect(self.dsn) as c:  # nine failures of an hour ago (outside the window) and ten of 14 min 50 s ago (inside)
            c.execute("INSERT INTO memory.login_attempts(username,client_ip,happened_at) SELECT 'x','192.0.2.14',clock_timestamp()-interval '1 hour' FROM generate_series(1,9)")
            c.execute("INSERT INTO memory.login_attempts(username,client_ip,happened_at) SELECT 'x','192.0.2.14',clock_timestamp()-interval '890 seconds' FROM generate_series(1,10)")
        error = self.blocked('192.0.2.14')
        self.assertTrue(1 <= error.retry_after <= 11, error.retry_after)
        with self.psycopg.connect(self.dsn) as c:
            c.execute("UPDATE memory.login_attempts SET happened_at=happened_at-interval '11 seconds' WHERE client_ip='192.0.2.14'")
        self.passes('192.0.2.14')

    def test_retry_after_rounds_up_the_fractional_sql_wait(self):
        limits.configure_login(1, 900)
        with self.psycopg.connect(self.dsn) as c:
            c.execute("INSERT INTO memory.login_attempts(username,client_ip,happened_at) VALUES ('x','192.0.2.15',clock_timestamp()-interval '889.2 seconds')")
        self.assertEqual(self.blocked('192.0.2.15').retry_after, 11)

    def test_an_ipv6_prefix_is_one_bucket_and_the_session_keeps_the_full_address(self):
        for suffix in range(1, 11):
            self.fail_login(f'2001:db8:0:1::{suffix}')
        self.assertEqual(self.blocked('2001:db8:0:1::ff').code, 'rate_limited')
        self.passes('2001:db8:0:2::1')
        self.assertEqual(self.rows('SELECT array_agg(DISTINCT client_ip) FROM memory.login_attempts'), ['2001:db8:0:1::/64'])
        accounts.sign_in(self.auth, 'ana', '2001:db8:0:2::11')
        self.assertEqual(self.rows('SELECT client_ip FROM memory.web_sessions'), '2001:db8:0:2::11')

    def test_the_ip_wait_uses_the_time_bound_as_an_index_condition(self):
        with self.psycopg.connect(self.dsn) as c:
            c.execute("INSERT INTO memory.login_attempts(username,client_ip,happened_at) SELECT 'ana', '10.1.1.1', now()-interval '2 days' FROM generate_series(1,20000)")
            # Include recent activity from other IPs as well as a large expired history for this IP.
            c.execute("INSERT INTO memory.login_attempts(username,client_ip) SELECT 'other', '192.0.2.'||(g%250+1) FROM generate_series(1,10000) g")
            c.execute('ANALYZE memory.login_attempts')
            plan = '\n'.join(row[0] for row in c.execute('EXPLAIN ' + limits.IP_WAIT, {'ip': '10.1.1.1', 'window': 900, 'skip': 9}).fetchall())
        self.assertRegex(plan, r'Index Scan[^\n]*login_attempt_(ip_)?time')
        self.assertRegex(plan, r'Index Cond: [^\n]*happened_at >')


class SettingsTests(unittest.TestCase):
    def test_ipv6_prefix_accepts_both_integer_endpoints(self):
        for value in (32, 128):
            with self.subTest(value=value):
                self.assertEqual(config.login_ipv6_prefix_setting({'MEMORY_LOGIN_IPV6_PREFIX': str(value)}), value)
                self.assertEqual(Settings('unused', login_ipv6_prefix=value).login_ipv6_prefix, value)

    def test_ipv6_prefix_requires_an_integer_in_settings(self):
        for value in (64.0, '64', True):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'MEMORY_LOGIN_IPV6_PREFIX'):
                Settings('unused', login_ipv6_prefix=value)

    def test_the_variables_and_their_refusals(self):
        self.assertEqual(config.login_failure_settings({}), (10, 900))
        self.assertEqual(config.login_failure_settings({'MEMORY_LOGIN_MAX_FAILURES': '5', 'MEMORY_LOGIN_WINDOW': '600'}), (5, 600))
        for env in ({'MEMORY_LOGIN_MAX_FAILURES': '0'}, {'MEMORY_LOGIN_MAX_FAILURES': 'ten'}, {'MEMORY_LOGIN_MAX_FAILURES': '1001'},
                    {'MEMORY_LOGIN_WINDOW': '59'}, {'MEMORY_LOGIN_WINDOW': '86401'}, {'MEMORY_LOGIN_WINDOW': '15m'}):
            with self.subTest(env=env), self.assertRaises(ValueError):
                config.login_failure_settings(env)
        with self.assertRaises(ValueError):
            Settings('unused', login_max_failures=0)


class ConfiguredLimitsTests(Fixture):
    def test_the_ipv6_prefix_is_loaded_at_start_and_validated(self):
        with patch.dict('os.environ', {'MEMORY_DSN': 'postgresql://unused', 'MEMORY_LOGIN_IPV6_PREFIX': '56'}):
            settings = Settings.from_env()
        create_app(settings, store=self.store, auth=self.auth)
        self.fail_login('2001:db8:0:1::1', 10)
        self.assertEqual(self.blocked('2001:db8:0:2::1').code, 'rate_limited')
        for value in ('0', '31', '129', '/64'):
            with self.subTest(value=value), patch.dict('os.environ', {'MEMORY_DSN': 'postgresql://unused', 'MEMORY_LOGIN_IPV6_PREFIX': value}):
                with self.assertRaisesRegex(ValueError, 'MEMORY_LOGIN_IPV6_PREFIX'):
                    Settings.from_env()

    def test_the_limits_come_from_the_settings(self):
        create_app(Settings(self.dsn, login_max_failures=3, login_window=60, mount_mcp=False), store=self.store, auth=self.auth)
        self.fail_login('192.0.2.30', 3)
        error = self.blocked('192.0.2.30')
        self.assertEqual(error.code, 'rate_limited')
        self.assertTrue(1 <= error.retry_after <= 60, error.retry_after)
        create_app(Settings(self.dsn, mount_mcp=False), store=self.store, auth=self.auth)
        self.assertEqual((limits.LOGIN.max_failures, limits.LOGIN.window), (10, 900))


class ConstructorTests(unittest.TestCase):
    def test_one_shape_for_every_429(self):
        for asked, seconds in ((0, 1), (0.2, 1), (16.2, 17), (17, 17)):
            with self.subTest(asked=asked):
                error = limits.too_many('rate_limited', asked)
                self.assertEqual((error.status_code, error.code, error.retry_after, error.message), (429, 'rate_limited', seconds, limit_message('rate_limited', seconds)))
        with self.assertRaises(KeyError):
            limits.too_many('made_up', 3)


if __name__ == '__main__':
    unittest.main()
