"""Limits of the service in milestone B (DC-2, DC-3; CA-17): the closed table `operation -> class` and the bucket per credential.

T-54: every operation of the application (`/v1`, `/health/*`, `/metrics`) and every tool of the internal MCP has a class in `limits.py`, and the table names nothing that is gone.
The class is never derived from the HTTP method (`POST /v1/search` and `POST /v1/context` read)."""
import asyncio
import unittest
from unittest.mock import Mock

from fastapi.routing import APIRoute

from memory_platform import limits
from memory_platform.app import create_app
from memory_platform.config import Settings


def application(**settings):
    # A store (a Mock) so that the agent, extended and corpus-answer tools of the internal MCP are registered too.
    return create_app(Settings('unused', **settings), Mock(), Mock(), Mock())


def operations(app):
    return {route.operation_id for route in app.routes if isinstance(route, APIRoute)}


def tools(app):
    return {tool.name for tool in asyncio.run(app.state.mcp.list_tools())}


class RouteClassTableTests(unittest.TestCase):
    """The walk of `RouteTableTests` (test_auth_cache.py), for the classes of the limits."""

    def test_every_operation_of_the_application_has_a_class_and_the_table_names_no_stale_one(self):
        seen = set()
        for mode in ('internal', 'admin'):
            app = application(metrics_mode=mode)
            routes = [route for route in app.routes if isinstance(route, APIRoute)]
            self.assertGreaterEqual(len(routes), 65)
            for route in routes:
                with self.subTest(mode=mode, route=route.path):
                    self.assertIsNotNone(route.operation_id, 'a route without operation_id cannot be classified: give it one')
                    self.assertIn(route.operation_id, limits.ROUTE_CLASSES, 'route %s %s has no class in limits.ROUTE_CLASSES' % (sorted(route.methods), route.path))
            seen |= operations(app)
        self.assertEqual(sorted(set(limits.ROUTE_CLASSES) - seen), [], 'limits.ROUTE_CLASSES names operations the application no longer has')

    def test_every_tool_of_the_internal_mcp_has_a_class_and_the_table_names_no_stale_one(self):
        found = tools(application())
        self.assertGreaterEqual(len(found), 30)
        self.assertEqual(sorted(found - set(limits.MCP_TOOL_CLASSES)), [], 'tools of the internal MCP without a class in limits.MCP_TOOL_CLASSES')
        self.assertEqual(sorted(set(limits.MCP_TOOL_CLASSES) - found), [], 'limits.MCP_TOOL_CLASSES names tools the internal MCP no longer has')

    def test_a_new_route_or_tool_without_a_class_is_reported(self):
        app = application()
        app.add_api_route('/v1/unclassified', lambda: {}, methods=['GET'], operation_id='memory_unclassified')
        self.assertEqual(limits.unclassified(operations(app), tools(app)), (['memory_unclassified'], []))
        self.assertEqual(limits.unclassified(operations(app) - {'memory_unclassified', 'memory_search'}, tools(app) - {'remember'}), ([], ['memory_search', 'remember']))
        self.assertEqual(limits.unclassified(operations(application()), tools(app)), ([], []))

    def test_only_the_five_classes_exist(self):
        self.assertEqual(set(limits.CLASSES), {'exempt', 'identity', 'read', 'write', 'stream'})
        self.assertLessEqual(set(limits.ROUTE_CLASSES.values()) | set(limits.MCP_TOOL_CLASSES.values()), set(limits.CLASSES))

    def test_the_classes_of_design_dc3(self):
        classes = limits.ROUTE_CLASSES
        self.assertEqual(classes['memory_identity'], 'identity')
        for operation in ('memory_liveness', 'memory_readiness', 'memory_metrics', 'memory_login', 'memory_logout'):
            self.assertEqual(classes[operation], 'exempt', operation)
        self.assertEqual([op for op, kind in classes.items() if kind == 'exempt'], ['memory_liveness', 'memory_readiness', 'memory_metrics', 'memory_login', 'memory_logout'])
        self.assertEqual([op for op, kind in classes.items() if kind == 'identity'], ['memory_identity'])
        self.assertEqual([op for op, kind in classes.items() if kind == 'stream'], ['memory_activity'])
        # Not by method: two POST that read, and a DELETE and a POST that write.
        for operation in ('memory_search', 'memory_context', 'memory_details', 'memory_timeline', 'memory_graph', 'kairos_get_observations', 'kairos_query_corpus'):
            self.assertEqual(classes[operation], 'read', operation)
        for operation in ('memory_ingest_event', 'memory_publish_document', 'memory_delete_document', 'kairos_work_state_write', 'kairos_team_work_write',
                          'kairos_observation_add', 'kairos_observation_event', 'kairos_build_corpus', 'kairos_rebuild_corpus'):
            self.assertEqual(classes[operation], 'write', operation)

    def test_the_tools_that_write_are_the_ones_whose_route_writes(self):
        # A tool and the route that does the same thing have the same class: the MCP is not a cheaper door to the same work.
        pairs = {'remember': 'memory_ingest_event', 'publish_document': 'memory_publish_document', 'revoke_document': 'memory_delete_document', 'search': 'memory_search',
                 'context': 'memory_context', 'details': 'memory_details', 'timeline': 'memory_timeline', 'projects': 'memory_projects', 'capture_policy': 'kairos_capture_policy',
                 'work_state_write': 'kairos_work_state_write', 'work_state_read': 'kairos_work_state_read', 'team_work_write': 'kairos_team_work_write',
                 'observation_add': 'kairos_observation_add', 'observation_record_event': 'kairos_observation_event', 'build_corpus': 'kairos_build_corpus',
                 'rebuild_corpus': 'kairos_rebuild_corpus', 'prime_corpus': 'kairos_prime_corpus', 'query_corpus': 'kairos_query_corpus', 'corpus_answer': 'kairos_corpus_answer',
                 'corpus_answer_status': 'kairos_corpus_answer_status', 'get_tool_uses': 'kairos_tool_uses', 'document_manifest': 'memory_document_manifest'}
        for tool, operation in pairs.items():
            self.assertEqual(limits.MCP_TOOL_CLASSES[tool], limits.ROUTE_CLASSES[operation], tool)
        self.assertNotIn('exempt', limits.MCP_TOOL_CLASSES.values())


if __name__ == '__main__':
    unittest.main()
