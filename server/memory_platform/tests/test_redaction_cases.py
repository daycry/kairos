import json
from pathlib import Path
import logging
import unittest
from unittest.mock import patch

from memory_platform import privacy
from memory_platform.observability import JsonFormatter, redact_log
from memory_platform.privacy import REDACTED, _sanitize_text, has_sensitive, sanitize_payload


CONTRACT = Path(__file__).resolve().parents[3] / 'docs/contracts/redaction-cases.json'


class RedactionCasesTests(unittest.TestCase):
    def test_log_formats_with_escaped_newlines(self):
        token = 'mp_' + 'F' * 43
        message = 'first line\n' + token
        for fmt, args in (
            ('value=%r', (message,)),
            ('entry=%s', ({'note': message},)),
            ('%s', (json.dumps({'note': message}) + '\n' + json.dumps({'note': 'next'}),)),
        ):
            with self.subTest(fmt=fmt):
                record = logging.LogRecord('fixture', logging.INFO, '', 0, fmt, args, None)
                self.assertEqual(redact_log(record.getMessage()), record.getMessage().replace(token, REDACTED))
                self.assertEqual(json.loads(JsonFormatter().format(record))['msg'], redact_log(record.getMessage()))

    def test_log_redacts_before_truncating_and_bounds_the_scan(self):
        token = 'mp_' + 'F' * 43
        prefix = 'x' * 1960 + ' '
        text = prefix + token + ' ' + 'y' * 100000
        with patch.object(privacy, '_sanitize_text', wraps=_sanitize_text) as scan:
            result = redact_log(text)
        self.assertEqual(result, (prefix + REDACTED + ' ' + 'y' * 100)[:2000])
        self.assertLessEqual(len(scan.call_args.args[0]), 8192)

    def test_log_hides_text_when_privacy_rejects_it(self):
        self.assertEqual(redact_log('fixture <private>hidden'), REDACTED)

    def test_source_accepts_idempotency_metadata(self):
        source = {'idempotency_key': 'curator:operation:' + 'ab' * 32, 'first_pass': False}
        self.assertEqual(sanitize_payload({'source': source}), ({'source': source}, False))

    def test_provider_prefix_boundaries_and_newline(self):
        token = 'hf_' + 'F' * 30
        for suffix in ('-', '𐐀'):
            value = token + suffix
            self.assertEqual(_sanitize_text(value), (value, False))
        token = 'sk_' + 'live_' + 'F' * 24
        self.assertEqual(_sanitize_text(token + '\npublic'), (REDACTED + '\npublic', True))

    def test_entropy_threshold_includes_equality(self):
        token = 'Ab3dE6gH9jK2mN5pQ8sT1vW4'
        with patch.object(privacy, 'ENTROPY_FRACTION', 1):
            self.assertEqual(_sanitize_text(f'key={token}'), (f'key={REDACTED}', True))
            self.assertTrue(has_sensitive({'key': token}))

    def test_entropy_protected_forms_are_excluded_before_scoring(self):
        for value in ('0123456789ABCDEFabcdef01', '6b2a1c87-5da9-4e15-ab18-e3d704987cc5',
                      '01k742sg00p7v9nbqx4fwe9j2f'):
            with self.subTest(value=value):
                self.assertIsNone(privacy._entropy_score(value))

    def test_budget_only_still_visits_entropy_values(self):
        with self.assertRaises(privacy.MemoryError) as caught:
            privacy._json_clean({'key': 'Ab3dE6gH9jK2mN5pQ8sT1vW4'}, 1, privacy._ScanBudget(1), True)
        self.assertEqual(caught.exception.code, 'invalid_capture_text')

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
