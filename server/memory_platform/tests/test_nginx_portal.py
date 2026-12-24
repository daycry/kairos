"""The portal's nginx configuration (T-22), checked as text (no Docker): `/memory-api/` forwards the raw URI.

`proxy_pass http://host/;` (a URI) makes nginx decode `%2F` and resolve `//` and `..` before forwarding, so a corpus named `a/../b` would reach
the API as `b`. The location now rewrites the request URI itself and passes it unchanged, as `/v1/` does. `nginx_portal_probe.py` shows the
behaviour with a real nginx and a stub; this test keeps the rules from being edited away where Docker is not available.
"""
import re
from pathlib import Path
import unittest

CONF = (Path(__file__).parents[3] / 'web' / 'nginx.conf').read_text(encoding='utf-8')


def block(header):
    start = CONF.index(header)
    opened = CONF.index('{', start)
    depth, end = 0, opened
    for end in range(opened, len(CONF)):
        depth += {'{': 1, '}': -1}.get(CONF[end], 0)
        if depth == 0:
            break
    return CONF[opened + 1:end]


class PortalNginxTests(unittest.TestCase):
    def test_memory_api_forwards_the_uri_without_normalizing_it(self):
        location = block('location /memory-api/ {')
        directives = [line.strip() for line in location.splitlines() if line.strip() and not line.strip().startswith('#')]
        self.assertEqual(directives[:4], ['rewrite ^ $request_uri;', 'rewrite ^/memory-api/(.*)$ /$1 break;', 'return 400;', 'proxy_pass http://memory_api$uri;'])
        proxy = [line for line in directives if line.startswith('proxy_pass')]
        self.assertEqual(len(proxy), 1)
        self.assertNotRegex(proxy[0], r'proxy_pass http://[^$;]+/;', 'a proxy_pass with a literal URI normalizes the path')

    def test_the_access_log_leaves_the_query_string_out(self):
        self.assertIn("log_format safe '$request_method $safe_path $status';", CONF)
        self.assertIn('map $request_uri $safe_path { ~^(?<path>[^?]*) $path;', CONF)
        self.assertNotRegex(CONF, r"log_format[^;]*\$(uri|request_uri|args|query_string)[ ';]")

    def test_the_named_group_points_at_the_api(self):
        self.assertRegex(CONF, r'upstream memory_api \{ server memory-api:8790; \}')

    def test_metrics_stays_closed_under_every_prefix_and_comes_first(self):
        self.assertRegex(CONF, r'location ~\* \^\(/memory-api\)\?/\+metrics \{ return 404; \}')
        self.assertLess(CONF.index('+metrics'), CONF.index('location /memory-api/ {'))

    def test_the_other_routes_are_unchanged(self):
        self.assertIn('proxy_pass http://memory-api:8790;', block('location /v1/ {'))  # `/mcp` goes to kairos-mcp since T-52: see test_nginx_routes
        self.assertIn('location = /health/ready { proxy_pass http://memory-api:8790/health/ready; proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for; }', CONF)  # T-27: the address of the client
        self.assertIn('location /api/ { return 404; }', CONF)
        # Every location that forwards, by name: `= ` is an exact match, so the callback of Google (DC-02) opens that path only.
        forwarded = {header: re.findall(r'proxy_pass ([^;]+);', block(header)) for header in re.findall(r'^ *(location [^{]+\{)', CONF, re.M)}
        self.assertEqual({header: targets for header, targets in forwarded.items() if targets}, {
            'location /memory-api/ {': ['http://memory_api$uri'],
            'location /v1/ {': ['http://memory-api:8790'],
            'location = /oauth/google/callback {': ['http://memory-api:8790'],
            'location /oauth/ {': ['http://memory-api:8790'],  # the authorization server and its metadata (DC-07, T-55)
            'location = /.well-known/oauth-protected-resource {': ['http://memory-api:8790'],
            'location = /.well-known/oauth-protected-resource/mcp {': ['http://memory-api:8790'],
            'location = /.well-known/oauth-authorization-server {': ['http://memory-api:8790'],
            'location /mcp {': ['http://memory_mcp'],
            'location = /health/ready {': ['http://memory-api:8790/health/ready'],
        })
        self.assertEqual(len(re.findall(r'proxy_pass\s', re.sub(r'#.*', '', CONF))), 9, 'no proxy_pass outside those locations')

    def test_t28_the_probe_checks_the_header_and_the_login_through_the_real_nginx_in_isolation(self):
        # `nginx_portal_probe.py` (T-28, CA-13, CA-14) needs Docker, so the suite does not run it: its rules are kept from being edited away here
        probe = (Path(__file__).parent / 'nginx_portal_probe.py').read_text(encoding='utf-8')
        self.assertIn("seen['forwarded'] == '127.0.0.1' or not api", probe)
        self.assertIn("trusted_proxies=(os.environ['TRUSTED'],)", probe)
        self.assertTrue("'TRUSTED=' + nginx_ip" in probe and "'TRUSTED=' + subnet" not in probe,
                        'the login probe must trust the nginx host rather than the bridge subnet')
        self.assertIn('uvicorn.run(create_app(settings), **SERVER_OPTIONS)', probe)
        for check in ('B, from another IP, enters (303 and a session)', 'the session of B keeps the address of B, not the one of nginx', 'the eleventh of A is 429 with Retry-After',
                      'a header written by A does not dodge the block'):
            self.assertIn(check, probe)
        self.assertRegex(probe, r"PREFIX = os\.environ\.get\('KAIROS_PORTAL_PROBE_PREFIX', 'kairos-portal-probe-'\)")
        self.assertIn("assert not re.search('knowledge-graphs', PREFIX, re.I)", probe)


if __name__ == '__main__':
    unittest.main()
