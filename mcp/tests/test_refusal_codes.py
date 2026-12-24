"""A refused call says why with a stable code (T-92): `_meta["kairos/code"]` of the result, the `error.code` of the HTTP API. The text of a refusal does not change."""
import unittest

from kairos_mcp.errors import CODE_KEY
from support import PROJECT, Harness

SEARCH = ('POST', '/v1/search')
GOOD = {'project_ids': [PROJECT], 'q': 'x'}


def refusal(status, code, message='No'):
    return status, {'error': {'code': code, 'message': message}, 'request_id': 'r'}


class RefusalCodeTests(unittest.TestCase):
    def test_the_name_is_the_one_the_plugins_read(self):
        self.assertEqual(CODE_KEY, 'kairos/code')

    def test_a_refusal_of_the_server_carries_its_code_and_keeps_its_text(self):
        for status, code in ((403, 'forbidden'), (403, 'capture_disabled'), (404, 'not_found'), (409, 'conflict'), (429, 'rate_limited'), (503, 'store_busy'), (422, 'a_code_of_tomorrow')):
            with self.subTest(code=code), Harness({SEARCH: refusal(status, code)}) as harness:
                result = harness.call('search', GOOD)
                self.assertTrue(result.error)
                self.assertEqual(result.raw['_meta'], {CODE_KEY: code})
                self.assertEqual(result.text, 'Error executing tool search: No' + (' [code=capture_disabled]' if code == 'capture_disabled' else ''))

    def test_the_code_of_the_api_for_arguments_that_do_not_fit_is_the_one_of_the_tools(self):
        with Harness({SEARCH: refusal(422, 'invalid_agent_input', 'q must be bounded UTF-8 text')}) as harness:
            result = harness.call('search', GOOD)
        self.assertEqual((result.raw['_meta'], result.text), ({CODE_KEY: 'invalid_request'}, 'Error executing tool search: q must be bounded UTF-8 text'))

    def test_a_missing_permission_is_forbidden_whatever_else_the_text_says(self):
        me = 200, {'actor': {'id': 'a', 'scopes': ['write'], 'project_ids': [PROJECT]}, 'key': {'id': 'k', 'kind': 'oauth', 'scopes': ['write'], 'project_ids': [PROJECT]}}
        with Harness({SEARCH: refusal(403, 'forbidden'), ('GET', '/v1/auth/me'): me}) as harness:
            result = harness.call('search', GOOD)
        self.assertIn('does not have the "read" permission', result.text)
        self.assertEqual(result.raw['_meta'], {CODE_KEY: 'forbidden'})

    def test_what_never_reaches_the_server_has_a_code_too(self):
        with Harness({SEARCH: (500, None)}) as harness:
            for tool, arguments, code in (('nothing_like_it', {}, 'unknown_tool'), ('search', {'project_ids': [PROJECT], 'q': 7}, 'invalid_request'), ('event_status', {'event_id': 'x'}, 'invalid_request'),
                                          ('search', GOOD, 'service_unavailable')):
                with self.subTest(tool=tool, code=code):
                    self.assertEqual(harness.call(tool, arguments).raw['_meta'], {CODE_KEY: code})

    def test_an_answer_that_works_has_no_code(self):
        with Harness({SEARCH: (200, {'items': []})}) as harness:
            result = harness.call('search', GOOD)
        self.assertFalse(result.error)
        self.assertNotIn('_meta', result.raw)


if __name__ == '__main__':
    unittest.main()
