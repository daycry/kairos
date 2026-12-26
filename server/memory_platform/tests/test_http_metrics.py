"""K-15: latency and answers of the API in `/metrics`, by declared route, method and class of status. A URL as it was asked, with its ids and its query, is never a label."""
import asyncio
import io
import unittest
from unittest.mock import AsyncMock, MagicMock, Mock

from fastapi.testclient import TestClient

from memory_platform import observability
from memory_platform.app import MOUNT_ROUTES, create_app
from memory_platform.config import Settings

HEADERS = {'Authorization': 'Bearer fixture'}
SECRET = 'very-secret-project'


def fixture_app():
    store, auth = MagicMock(), Mock()
    auth.authenticate_bearer.return_value = {'id': 'actor', 'credential_type': 'bearer'}
    store.stats.return_value = {'items': 0}
    return create_app(Settings('unused', max_body_bytes=256), store, auth, Mock(search=AsyncMock())), store


def requests(route, method, status):
    return observability.REGISTRY.get_sample_value('kairos_http_requests_total', {'route': route, 'method': method, 'status': status}) or 0.0


def timed(route, method):
    return observability.REGISTRY.get_sample_value('kairos_http_request_seconds_count', {'route': route, 'method': method}) or 0.0


def labels():
    return [sample.labels for metric in observability.REGISTRY.collect() if metric.name.startswith('kairos_http_request') for sample in metric.samples]


class HttpMetricsTests(unittest.TestCase):
    def setUp(self):
        self.app, self.store = fixture_app()
        self.client = TestClient(self.app, headers=HEADERS, raise_server_exceptions=False)

    def grows(self, route, method, status, ask):
        before = requests(route, method, status), timed(route, method)
        answer = ask()
        self.assertEqual((requests(route, method, status), timed(route, method)), (before[0]+1, before[1]+1), answer.status_code)
        return answer

    def test_each_answer_is_counted_with_its_template_its_method_and_its_class(self):
        stats, job = '/v1/stats', '/v1/jobs/{job_id}'
        self.grows(stats, 'GET', '2xx', lambda: self.client.get(stats, params={'project_id': SECRET}))
        self.grows(stats, 'GET', '4xx', lambda: self.client.get(stats))
        self.store.stats.side_effect = RuntimeError('unforeseen')
        self.assertEqual(self.grows(stats, 'GET', '5xx', lambda: self.client.get(stats, params={'project_id': SECRET})).status_code, 503)
        self.store.get_job.return_value = {'id': 'x'}
        self.grows(job, 'GET', '2xx', lambda: self.client.get('/v1/jobs/' + SECRET))
        self.grows('unmatched', 'GET', '4xx', lambda: self.client.get('/v1/' + SECRET))
        self.grows('unmatched', 'POST', '4xx', lambda: self.client.post('/v1/events', content=b'x' * 300))  # over the maximum: refused before it is routed

    def test_the_labels_are_closed(self):
        for method, url in (('GET', '/v1/jobs/' + SECRET), ('GET', '/' + SECRET + '?q=' + SECRET), (SECRET.upper(), '/v1/stats'), ('DELETE', '/mcp/' + SECRET), ('GET', '/%2e%2e/' + SECRET),
                            ('GET', '/v1/projects/' + SECRET + '/manifest'), ('PROPFIND', '/' + SECRET)):
            self.client.request(method, url)
        declared = {route.path for route in self.app.routes} | set(MOUNT_ROUTES.values()) | {'unmatched'}
        seen = labels()
        self.assertTrue(seen)
        for found in seen:
            self.assertIn(found['route'], declared)
            self.assertIn(found['method'], (*observability.HTTP_METHODS, observability.OTHER))
            self.assertIn(found.get('status', '2xx'), observability.HTTP_CLASSES)
        self.assertGreater(requests('unmatched', observability.OTHER, '4xx'), 0, 'a method nobody knows is `other`')
        self.assertNotIn(SECRET, observability.render_metrics().decode().lower())

    def test_a_method_the_route_does_not_have_adds_no_series_of_its_own(self):
        """Nobody has to sign in to get a 405: with the template of the route, trying every method on every path would fill the registry."""
        before = {(found['route'], found['method']) for found in labels()}
        for route in [route for route in self.app.routes if route.path.startswith('/v1/')][::12]:
            for method in (*observability.HTTP_METHODS, 'PROPFIND'):
                if method not in route.methods:
                    self.client.request(method, route.path.replace('{', '').replace('}', ''))
        new = {(found['route'], found['method']) for found in labels()} - before
        served = {(route.path, method) for route in self.app.routes for method in getattr(route, 'methods', None) or ()}
        self.assertEqual({pair for pair in new if pair[0] != 'unmatched'} - served, set())
        self.grows('unmatched', 'POST', '4xx', lambda: self.client.post('/v1/stats'))

    def cut(self, *received):
        """A request whose client goes away: `received` is what the server gets from it before the end."""
        pending = [*received]

        async def receive():
            return pending.pop(0) if pending else {'type': 'http.disconnect'}

        async def send(message):
            pass
        scope = {'type': 'http', 'asgi': {'version': '3.0', 'spec_version': '2.0'}, 'http_version': '1.1', 'method': 'POST', 'scheme': 'http', 'path': '/v1/events', 'raw_path': b'/v1/events',
                 'query_string': b'', 'headers': [(b'host', b'localhost'), (b'authorization', b'Bearer fixture')], 'client': ('127.0.0.1', 12345), 'server': ('localhost', 8790)}
        asyncio.run(self.app(scope, receive, send))

    def test_a_client_that_goes_away_while_it_sends_is_not_a_failure(self):
        log = io.StringIO()
        observability.configure_logging(log)
        self.addCleanup(observability.remove_logging)
        for name, received in (('halfway', [{'type': 'http.request', 'body': b'{"event', 'more_body': True}]), ('already gone', [])):
            with self.subTest(name):
                before = requests('unmatched', 'POST', '5xx'), requests('unmatched', 'POST', 'aborted'), timed('unmatched', 'POST')
                self.cut(*received)
                after = requests('unmatched', 'POST', '5xx'), requests('unmatched', 'POST', 'aborted'), timed('unmatched', 'POST')
                self.assertEqual(after, (before[0], before[1]+1, before[2]), 'counted apart, and its time is not a latency of the API')
        self.assertNotIn('unhandled_exception', log.getvalue())
        self.assertEqual(log.getvalue().count('"status": 499') + log.getvalue().count('"status":499'), 2, log.getvalue())

    def test_a_failure_with_the_client_there_still_counts(self):
        self.store.stats.side_effect = RuntimeError('unforeseen')
        self.assertEqual(self.grows('/v1/stats', 'GET', '5xx', lambda: self.client.request('GET', '/v1/stats', params={'project_id': 'a'}, content=b'a body')).status_code, 503)

    def test_metrics_publishes_them(self):
        self.client.get('/health/live')
        text = self.client.get('/metrics').text
        self.assertIn('# TYPE kairos_http_request_seconds histogram', text)
        self.assertIn('kairos_http_request_seconds_bucket{le="0.005",method="GET",route="/health/live"}', text)
        self.assertIn('kairos_http_requests_total{method="GET",route="/health/live",status="2xx"}', text)


if __name__ == '__main__':
    unittest.main()
