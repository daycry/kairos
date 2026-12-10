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
    def test_shared_token_boundaries(self):
        boundary = json.loads(CONTRACT.read_text(encoding='utf-8'))['token_boundaries']
        for prefix, parts in boundary['tokens']:
            token = ''.join(parts)
            for separator in boundary['separators']:
                with self.subTest(prefix=prefix, family=parts[0][:6], separator=separator):
                    value = 'line' + separator + prefix + token
                    self.assertEqual(_sanitize_text(value), ('line' + separator + prefix + REDACTED, True))
            value = 'insideWordX' + prefix + token
            self.assertEqual(_sanitize_text(value), (value, False))
            if parts[0] == 'ghp_':
                value = '\u00e9' + token
                self.assertEqual(_sanitize_text(value), (value, False))
            if parts[0] == 'AKIA':
                self.assertEqual(_sanitize_text('x' + token), ('x' + REDACTED, True))

    def test_log_assignment_in_message_and_dict_repr(self):
        message = 'public\npassword=example-value'
        for shown in ('%r' % message, repr({'note': message})):
            self.assertEqual(redact_log(shown), shown.replace('example-value', REDACTED))

    def test_log_drops_partial_token_after_scan_cap(self):
        token = 'mp_' + 'F' * 43
        for cap in (4096, 4096):
            prefix = 'password=' + 'x' * (cap - 60) + '\\n' + 'y' * 30 + ' '
            with patch.object(privacy, '_sanitize_text', wraps=_sanitize_text) as scan:
                self.assertNotIn('mp_', redact_log(prefix + token + ' closed'))
                self.assertLessEqual(len(scan.call_args.args[0]), 4096)

    def test_log_drops_token_run_at_final_output_cap(self):
        text = 'fixture ' + 'x' * 1980 + ' publicwordthatiscut'
        self.assertEqual(redact_log(text), text[:1989])

    def test_extract_only_rescans_changed_text(self):
        from unittest.mock import Mock
        from memory_platform.store_ingest import IngestMixin

        receipt = {'payload': {'title': 'public title', 'content': 'password=example-value',
                               'evidence': ['public evidence'], 'source': {'uri': 'memory://fixture'}}}
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = None
        with patch.object(privacy, '_sanitize_text', wraps=_sanitize_text) as scan:
            IngestMixin()._materialize_extract(connection, {'project_id': 'p', 'item_id': 'i'}, receipt)
        calls = [call.args[0] for call in scan.call_args_list if not call.kwargs.get('budget_only')]
        for once in ('public title', 'public evidence', 'memory://fixture', 'password=example-value',
                     'password=' + REDACTED):
            self.assertEqual(calls.count(once), 1, once)

    def test_rejects_unclosed_triple_and_escaped_assignments(self):
        for value in ('password="""example-value', r'password=\"""', '<private\u00a0>hidden</private>'):
            with self.subTest(value=value), self.assertRaises(privacy.MemoryError) as caught:
                _sanitize_text(value)
            self.assertEqual(caught.exception.code,
                             'invalid_private_block' if value.startswith('<') else 'invalid_secret_assignment')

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
        self.assertEqual(result, prefix + REDACTED + ' ')
        self.assertLessEqual(len(scan.call_args.args[0]), 4096)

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
                      '01K742SG00P7V9NBQX4FWE9J2F'):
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
        self.assertEqual(set(contract), {'schema', 'cases', 'token_boundaries'})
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
