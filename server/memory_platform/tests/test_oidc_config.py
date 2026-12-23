import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from memory_platform import config
from memory_platform.errors import DomainError


class GoogleConfigTests(unittest.TestCase):
    def setUp(self):
        private = tempfile.TemporaryDirectory()
        self.addCleanup(private.cleanup)
        self.path = Path(private.name) / 'google_client_secret'
        self.path.write_bytes(b'synthetic-secret\r\n')
        self.env = dict(MEMORY_DSN='synthetic', MEMORY_PUBLIC_URL='https://kairos.example.com/',
                        MEMORY_OIDC_GOOGLE_CLIENT_ID='123-abc.apps.googleusercontent.com',
                        MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE=str(self.path))

    def settings(self):
        with patch.dict(os.environ, self.env, clear=True):
            return config.Settings.from_env()

    def test_missing_settings_never_use_plaintext(self):
        self.env['MEMORY_OIDC_GOOGLE_CLIENT_SECRET'] = 'ignored'
        for key in ('MEMORY_PUBLIC_URL', 'MEMORY_OIDC_GOOGLE_CLIENT_ID', 'MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE'):
            with self.subTest(key=key), patch.dict(self.env, {key: ' '}):
                settings = self.settings()
                with self.assertRaises(DomainError) as caught:
                    settings.require_google_oidc()
                self.assertEqual(caught.exception.code, 'oidc_not_configured')
                self.assertEqual(caught.exception.status_code, 503)

    def test_origin_and_file_only(self):
        for origin in ('https://kairos.example.com', 'https://a2.example:8443', 'http://localhost:8790', 'http://127.0.0.1:8000'):
            self.env['MEMORY_PUBLIC_URL'] = origin + '/'
            settings = self.settings()
            self.assertEqual(settings.public_url, origin)
            self.assertEqual(settings.oidc_google_client_id, self.env['MEMORY_OIDC_GOOGLE_CLIENT_ID'])
            with self.assertNoLogs():
                self.assertEqual(settings.require_google_oidc(), 'synthetic-secret')
            self.assertNotIn('synthetic-secret', repr(settings))

    def test_default_https_port_is_removed(self):
        self.env['MEMORY_PUBLIC_URL'] = 'https://Kairos.example.com:443/'
        self.assertEqual(self.settings().public_url, 'https://kairos.example.com')

    def test_numeric_and_non_http_local_hosts(self):
        for host in ('0x7f000001', '127.1', '[::ffff:127.0.0.1]', '2130706433', '0177.0.0.1',
                     '0x7f.0.0.1', '127.0.0.1', 'localhost', '192.0.2.1', '[::1]'):
            with self.subTest(host=host), self.assertRaisesRegex(ValueError, 'MEMORY_PUBLIC_URL'):
                self.env['MEMORY_PUBLIC_URL'] = 'https://' + host
                self.settings()

    def test_bad_origin(self):
        for url in ('http://kairos.example.com', 'http://localhost.example.com', 'https://', 'https://a/b',
                    'https://a?', 'https://a#x', 'https://user@a', 'https://a:70000', 'https://a b',
                    'https://a\\b', 'https://[bad', 'https://a:'):
            with self.subTest(url=url), self.assertRaisesRegex(ValueError, 'MEMORY_PUBLIC_URL'):
                self.env['MEMORY_PUBLIC_URL'] = url
                self.settings()

    def test_unavailable_or_invalid_secret_is_safe(self):
        settings = self.settings()
        for data in (None, b' ', b'synthetic-secret\xff', b'synthetic-secret\nsecond'):
            if data is None:
                self.path.unlink()
            else:
                self.path.write_bytes(data)
            with self.assertNoLogs(), self.assertRaises(DomainError) as caught:
                settings.require_google_oidc()
            self.assertEqual(caught.exception.code, 'oidc_not_configured')
            self.assertNotIn('synthetic-secret', str(caught.exception))
