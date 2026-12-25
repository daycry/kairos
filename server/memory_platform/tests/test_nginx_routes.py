"""T-52 (CA-27, CA-28, P-07): the proxy routes `/mcp` to kairos-mcp (`memory-mcp:8791`) and Compose orders and connects the services for it.

Checked as text, without Docker; `nginx -t` runs in the `test` target of `web/Dockerfile`. The internal MCP stays reachable at `memory-api:8790/mcp` for
the compatibility version and, through the generic `/memory-api/` prefix of the proxy, at `/memory-api/mcp/` while `MEMORY_MOUNT_MCP=1`.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[3]
CONF = (ROOT / 'web' / 'nginx.conf').read_text(encoding='utf-8')
WEB = (ROOT / 'web' / 'Dockerfile').read_text(encoding='utf-8')
WELL_KNOWN = tuple('location = /.well-known/%s {' % name for name in ('oauth-protected-resource', 'oauth-protected-resource/mcp', 'oauth-authorization-server'))


def block(header, text=CONF):
    start = text.index(header)
    opened = text.index('{', start)
    depth, end = 0, opened
    for end in range(opened, len(text)):
        depth += {'{': 1, '}': -1}.get(text[end], 0)
        if depth == 0:
            break
    return text[opened + 1:end]


def directives(location):
    return [line.strip() for line in location.splitlines() if line.strip() and not line.strip().startswith('#')]


class McpRouteTests(unittest.TestCase):
    def test_mcp_goes_to_kairos_mcp_not_to_the_api(self):
        mcp = directives(block('location /mcp {'))
        self.assertIn('proxy_pass http://memory_mcp;', mcp)
        self.assertFalse([line for line in mcp if '8790' in line or 'memory-api' in line])

    def test_nginx_asks_again_for_the_address_of_kairos_mcp_and_never_for_the_one_of_the_api(self):
        # Docker may give memory-mcp another address when it restarts: with the one of the start, `/mcp` answered 502 until nginx restarted (T-109). The API has a fixed one.
        self.assertIn('upstream memory_mcp { zone memory_mcp 64k; server memory-mcp:8791 resolve; }', CONF)
        self.assertRegex(CONF, r'\n    resolver 127\.0\.0\.11 valid=\d+s ipv6=off;')
        self.assertNotRegex(CONF, r'memory-api:8790 resolve')

    def test_mcp_keeps_its_timeouts_buffers_and_host(self):
        mcp = directives(block('location /mcp {'))
        for line in ('proxy_set_header Host $http_host;', 'proxy_read_timeout 45s;', 'proxy_buffering off;'):
            self.assertIn(line, mcp)

    def test_the_portal_session_cookie_is_not_forwarded_to_kairos_mcp(self):
        self.assertIn('proxy_set_header Cookie "";', directives(block('location /mcp {')))

    def test_the_rest_of_the_routes_still_reach_the_api(self):
        self.assertIn('proxy_pass http://memory-api:8790;', directives(block('location /v1/ {')))
        self.assertIn('upstream memory_api { server memory-api:8790; }', CONF)

    def test_t27_every_route_to_the_api_sends_the_address_of_the_client(self):
        # CA-14: `$proxy_add_x_forwarded_for` (the peer of nginx appended to what came), in every block that reaches memory-api; `/mcp` goes to kairos-mcp, which does not use it
        header = 'proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;'
        for location in ('location /memory-api/ {', 'location /v1/ {', 'location = /oauth/google/callback {', 'location /oauth/ {', 'location = /health/ready {', *WELL_KNOWN):
            with self.subTest(location=location):
                self.assertIn(header, block(location))
        to_api = [line for line in CONF.splitlines() if 'proxy_pass http://memory-api' in line or 'proxy_pass http://memory_api' in line]
        self.assertEqual(len(to_api), 8)
        self.assertEqual(CONF.count('X-Forwarded-For'), 8, 'no other route sets it, and none sets it to a fixed value')

    def test_the_callback_of_google_leaves_its_code_in_no_log_and_no_referrer(self):
        callback = directives(block('location = /oauth/google/callback {'))
        for line in ('proxy_pass http://memory-api:8790;', 'error_log /dev/null;', 'add_header Referrer-Policy no-referrer always;'):
            self.assertIn(line, callback)
        self.assertFalse([line for line in callback if line.startswith('access_log')], 'the access log of the server has no query')

    def test_t55_the_oauth_metadata_and_routes_reach_the_api_and_no_other_well_known_path_does(self):
        for location in (*WELL_KNOWN, 'location /oauth/ {'):
            with self.subTest(location=location):
                for line in ('proxy_pass http://memory-api:8790;', 'proxy_set_header Host $http_host;', 'proxy_set_header X-Forwarded-Proto $scheme;'):
                    self.assertIn(line, block(location))
        # exact matches only: the rest of `/.well-known/` falls to `location /`, which is a 404
        self.assertEqual(tuple(re.findall(r'location = [^{]*well-known[^{]*\{', CONF)), WELL_KNOWN)
        self.assertEqual(directives(block(r'location ~ ^/(memory-api|mcp)/+\.well-known(/|$) {')), ['return 404;'])
        self.assertIn('return 404;', block('location / {'))

    def test_t64_the_policies_of_the_portal_and_of_the_error_page_both_reach_the_browser(self):
        # A location without `add_header` inherits the ones of the server, and nothing takes away the policy that the API sends with its page: the browser obeys both.
        oauth = '\n'.join(directives(block('location /oauth/ {')))
        self.assertNotIn('add_header', oauth)
        self.assertNotIn('proxy_hide_header', oauth)
        self.assertRegex(CONF, r"\n        add_header Content-Security-Policy \"[^\"]*frame-ancestors 'none'[^\"]*\" always;")

    def test_t55_the_entry_pages_are_the_portal(self):
        for path in ('/app/invite', '/app/connect', '/app/device'):
            with self.subTest(path=path):
                self.assertIn('try_files /portal.html =404;', block('location = %s {' % path))

    def test_the_test_target_replaces_both_upstreams_for_nginx_t(self):
        self.assertIn('memory-api:8790/127.0.0.1:8790', WEB)
        self.assertIn('memory-mcp:8791/127.0.0.1:8791', WEB)


class ComposeRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import yaml
        cls.compose = yaml.safe_load((ROOT / 'docker-compose.yml').read_text(encoding='utf-8'))
        cls.web = cls.compose['services']['memory-web']

    def test_web_waits_for_kairos_mcp_and_the_api(self):
        self.assertEqual(self.web['depends_on']['memory-mcp']['condition'], 'service_healthy')
        self.assertEqual(self.web['depends_on']['memory-api']['condition'], 'service_healthy')

    def test_web_reaches_kairos_mcp_over_the_internal_network_and_keeps_its_own(self):
        self.assertEqual(set(self.web['networks']), {'portal-edge', 'mcp', 'portal-api'})
        self.assertIs(self.compose['networks']['mcp']['internal'], True)
        self.assertNotIn('ports', self.compose['services']['memory-mcp'])  # still not published: the proxy is the only way in

    def test_the_published_port_of_the_proxy_is_unchanged(self):
        self.assertEqual(self.web['ports'], ['127.0.0.1:5173:8080'])
