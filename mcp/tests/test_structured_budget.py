import unittest

from kairos_mcp.budget import DETAIL_BYTES, TEXT
from kairos_mcp.translate import shape_result


class StructuredBudgetTests(unittest.TestCase):
    def test_structure_fits_at_half_the_budget(self):
        for extra in (0, 1):
            value = {'x': 'a' * (DETAIL_BYTES // 2 - 8 + extra)}
            data = shape_result(TEXT, DETAIL_BYTES, value).structuredContent
            self.assertEqual('x' in data, not extra)
            self.assertEqual(data.get('structured_omitted', False), bool(extra))

    def test_full_detail_keeps_only_the_text(self):
        value = {'x': 'é' * ((DETAIL_BYTES - 8) // 2)}
        answer = shape_result(TEXT, DETAIL_BYTES, value)
        text = answer.content[0].text
        self.assertEqual(len(text.encode()), DETAIL_BYTES)
        self.assertIs(answer.structuredContent.get('structured_omitted'), True)
        self.assertEqual(answer.structuredContent, {'result': text, 'structured_omitted': True})
