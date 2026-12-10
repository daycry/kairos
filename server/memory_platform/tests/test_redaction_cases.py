import json
from pathlib import Path
import logging
import unittest

from memory_platform.observability import JsonFormatter, redact_log
from memory_platform.privacy import REDACTED, _sanitize_text, has_sensitive, sanitize_payload


CONTRACT = Path(__file__).resolve().parents[3] / 'docs/contracts/redaction-cases.json'


class RedactionCasesTests(unittest.TestCase):
    def test_entropy_key_alongside_an_existing_json_secret(self):
        token = 'Ab3dE6gH9jK2mN5pQ8sT1vW4'
        value = {'key': token, 'token': 'synthetic fixture', 'reference': token}
        self.assertTrue(has_sensitive({'key': token}))
        output, changed = _sanitize_text(json.dumps(value))
        self.assertTrue(changed)
        self.assertEqual(json.loads(output), {'key': REDACTED, 'token': REDACTED, 'reference': token})

    def test_kairos_key_is_removed_from_capture_and_log(self):
        value = 'before mp_' + 'F' * 43 + ' after'
        expected = f'before {REDACTED} after'
        clean, changed = sanitize_payload({'content': value})
        self.assertEqual((clean['content'], changed), (expected, True))
        self.assertEqual(redact_log(value), expected)
        record = logging.LogRecord('fixture', logging.INFO, '', 0, '%s', (value,), None)
        self.assertEqual(json.loads(JsonFormatter().format(record))['msg'], expected)

    def test_shared_redaction_cases(self):
        contract = json.loads(CONTRACT.read_text(encoding='utf-8'))
        self.assertEqual(set(contract), {'schema', 'cases'})
        self.assertEqual(contract['schema'], 'kairos/redaction-cases/v1')
        cases = contract['cases']
        self.assertIsInstance(cases, list)
        self.assertGreaterEqual(len(cases), 40)
        seen = set()
        unchanged = 0
        required = {'id', 'input', 'must_remove', 'must_keep'}
        for case in cases:
            self.assertIsInstance(case, dict)
            self.assertIn(set(case), (required, required | {'expect'}))
            self.assertIsInstance(case['id'], str)
            self.assertTrue(case['id'] and case['id'] not in seen)
            seen.add(case['id'])
            self.assertIsInstance(case['input'], str)
            self.assertTrue(case['input'])
            for key in ('must_remove', 'must_keep'):
                self.assertIsInstance(case[key], list)
                for part in case[key]:
                    self.assertIsInstance(part, str)
                    self.assertTrue(part)
                    self.assertIn(part, case['input'])
            if 'expect' in case:
                self.assertIsInstance(case['expect'], str)
            if not case['must_remove']:
                self.assertEqual(case.get('expect'), case['input'])
                unchanged += 1
            with self.subTest(case=case['id']):
                output, changed = _sanitize_text(case['input'])
                self.assertEqual(changed, bool(case['must_remove']))
                for part in case['must_remove']:
                    self.assertNotIn(part, output)
                for part in case['must_keep']:
                    self.assertIn(part, output)
                if 'expect' in case:
                    # The contract spells replacement markers as the client does.
                    expected = case['expect'] if not changed else case['expect'].replace('[REDACTED]', REDACTED)
                    self.assertEqual(output, expected)
        self.assertGreaterEqual(unchanged, 15)
