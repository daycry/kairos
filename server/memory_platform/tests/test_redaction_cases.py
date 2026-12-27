import json
from pathlib import Path
import logging
import sys
import unittest
from unittest.mock import patch

from memory_platform import privacy
from memory_platform.errors import MemoryError
from memory_platform.observability import JsonFormatter, redact_log
from memory_platform.privacy import REDACTED, _sanitize_text, has_sensitive, sanitize_payload


CONTRACT = Path(__file__).resolve().parents[3] / 'docs/contracts/redaction-cases.json'


def validate_contract_metadata(contract):
    if (set(contract) - {'payload_cases'} != {'schema', 'cases', 'token_boundaries', 'notes'}
            or contract['schema'] != 'kairos/redaction-cases/v2'
            or not isinstance(contract['notes'], str) or not contract['notes']):
        raise ValueError('Expected the redaction-cases v2 schema')
    boundaries = contract['token_boundaries']
    if (not isinstance(boundaries, dict) or set(boundaries) != {'separators', 'tokens'}
            or not isinstance(boundaries['separators'], list) or not boundaries['separators']
            or not all(isinstance(item, str) and item for item in boundaries['separators'])
            or not isinstance(boundaries['tokens'], list) or not boundaries['tokens']):
        raise ValueError('Expected token boundaries with separators and token families')
    for family in boundaries['tokens']:
        if (not isinstance(family, list) or len(family) != 2 or not isinstance(family[0], str)
                or not isinstance(family[1], list) or not family[1]
                or not all(isinstance(part, str) and part for part in family[1])):
            raise ValueError('Expected each token family to contain a prefix and nonempty parts')
    return boundaries


class RedactionCasesTests(unittest.TestCase):
    def test_shared_token_boundaries(self):
        boundary = validate_contract_metadata(json.loads(CONTRACT.read_text(encoding='utf-8')))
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

    def test_sensitive_property_token_families_on_host(self):
        cases = {
            'AKIA length 20': 'AKIA' + 'X' * 16,
            'AKIA length 21': ' ' + 'AKIA' + 'X' * 16,
            'sk': 'sk-' + 'F' * 32,
            'sk-proj': 'sk-proj-' + 'F' * 32,
            'Bearer': 'Bearer ' + 'F' * 16,
            'GitHub': 'gh' + 'p_' + 'F' * 20,
            'Slack': 'xox' + 'b-' + 'F' * 16,
            'Google': 'AIza' + 'F' * 30,
        }
        for family, token in cases.items():
            with self.subTest(family=family):
                self.assertTrue(has_sensitive({token: 1}))
        self.assertFalse(has_sensitive({'AKIA' + 'X' * 15: 1}))
        self.assertFalse(has_sensitive({'AKIA' + 'X' * 17: 1}))

    def test_embedded_token_keys_are_sensitive_even_with_a_marker(self):
        token = 'mp_' + 'F' * 43
        escaped = json.dumps({token: 1, 'note': REDACTED}).replace('m', r'\u006d', 1)
        for text in (escaped, json.dumps({'nested': escaped})):
            with self.subTest(nested=text != escaped):
                self.assertTrue(has_sensitive(text))
                cleaned, changed = sanitize_payload({'content': text})
                self.assertTrue(changed)
                self.assertNotIn(token[1:], cleaned['content'])
                self.assertFalse(has_sensitive(cleaned))

    def test_log_token_keys_without_an_unrelated_secret(self):
        token = 'mp_' + 'F' * 43
        escaped = json.dumps({token: 1}).replace('m', r'\u006d', 1)
        joined = json.dumps({token + ' _token': 'synthetic-value'})
        self.assertEqual(json.loads(redact_log(escaped)), {REDACTED: 1})
        self.assertEqual(json.loads(json.loads(redact_log(json.dumps(escaped)))), {REDACTED: 1})
        self.assertEqual(json.loads(redact_log(joined)), {REDACTED: REDACTED})

    def test_recheck_tokens_exposed_by_pem_redaction_in_json_keys(self):
        pem = '-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----'
        token = 'mp_' + 'F' * 43
        source = json.dumps({pem + token: 1})
        expected = {REDACTED * 2: 1}
        cleaned, changed = sanitize_payload({'content': source})
        self.assertTrue(changed)
        self.assertEqual(json.loads(cleaned['content']), expected)
        self.assertEqual(json.loads(redact_log(source)), expected)

    def test_token_keys_spend_the_decoded_budget(self):
        token = 'mp_' + 'F' * 43
        source = json.dumps({token: 1})
        with self.assertRaises(privacy.MemoryError) as caught:
            _sanitize_text(source, budget=privacy._ScanBudget((len(token) - 1) // 4))
        self.assertEqual(caught.exception.code, 'invalid_capture_text')

    def test_log_key_collisions_preserve_every_member(self):
        token = 'mp_' + 'F' * 43
        second = 'mp_' + 'G' * 43
        text = json.dumps({token: 1, REDACTED: 2, second: 3, REDACTED + '#2': 4})
        self.assertEqual(json.loads(redact_log(text)), {
            REDACTED + '#3': 1, REDACTED: 2, REDACTED + '#4': 3, REDACTED + '#2': 4,
        })

    def test_work_fields_preserve_non_text_controls(self):
        from memory_platform.agent_store import fields

        values = {'max_token': 4000, 'api_key': True, 'secret': 12.5, 'first_pass': False, 'count': 2}
        self.assertEqual(fields(values), dict(values, max_token=REDACTED, api_key=REDACTED, secret=REDACTED))
        token = 'mp_' + 'F' * 43
        escaped = json.dumps({token: 1}).replace('m', r'\u006d', 1)
        for item in ({'token': 'done'}, {'note': escaped}):
            with self.subTest(field=next(iter(item))):
                with self.assertRaises(privacy.MemoryError) as caught:
                    fields(item)
                self.assertEqual(caught.exception.code, 'invalid_agent_input')

    def test_work_fields_size_limit_counts_the_sanitized_utf8(self):
        from memory_platform.agent_store import canonical, fields

        values = {'api_key': True, 'a': 'a' * 8000, 'b': 'b' * 8000, 'c': ''}
        sanitized = dict(values, api_key=REDACTED)
        remaining = 16384 - len(canonical(sanitized).encode('utf-8'))
        values['c'] = chr(0xe9) * (remaining // 2) + 'x' * (remaining % 2)
        sanitized['c'] = values['c']
        self.assertEqual(len(canonical(sanitized).encode('utf-8')), 16384)
        self.assertEqual(fields(values), sanitized)

        values['c'] += 'x'
        self.assertLess(len(canonical(values).encode('utf-8')), 16384)
        with self.assertRaises(privacy.MemoryError) as caught:
            fields(values)
        self.assertEqual(caught.exception.code, 'invalid_agent_input')

    def test_non_token_json_keys_are_sensitive_in_every_privacy_path(self):
        from memory_platform.agent_store import fields

        for key in ('password=synthetic-assignment', 'postgres://u:synthetic-dsn@fixture.invalid/db',
                    'curl -u fixture:synthetic-curl', 'key=Ab3dE6gH9jK2mN5pQ8sT1vW4'):
            with self.subTest(key=key):
                text = json.dumps({key: 1, 'token': 'synthetic-member'})
                self.assertTrue(has_sensitive({'structured': {key: 1}}))
                self.assertNotIn(key, sanitize_payload({'content': text})[0]['content'])
                self.assertNotIn(key, redact_log(text))
                with self.assertRaises(privacy.MemoryError) as caught:
                    fields({'note': json.dumps({key: 1})})
                self.assertEqual((caught.exception.code, caught.exception.status), ('invalid_agent_input', 422))

    def test_aws_key_length_boundary_in_json_text_and_structured(self):
        for size in (19, 20, 21):
            key = 'AKIA' + 'F' * (size - 4)
            wire = json.dumps({key: 1, 'token': 'synthetic-member'})
            with self.subTest(size=size):
                self.assertEqual(has_sensitive({'structured': {key: 1}}), size == 20)
                for output in (_sanitize_text(wire)[0], redact_log(wire)):
                    self.assertEqual(key in json.loads(output), size != 20)

    def test_explicit_token_prefixes_as_property_names_on_host(self):
        for prefix, body, length in (
            ('sk_' + 'live_', 'F', 24), ('sk_' + 'test_', 'F', 24),
            ('rk_' + 'live_', 'F', 24), ('glpat' + '-', 'F', 20),
            ('hf' + '_', 'F', 30), ('npm' + '_', 'F', 36), ('mp_', 'F', 43), ('mpo_', 'F', 43), ('kinv_', 'F', 43),
        ):
            with self.subTest(prefix=prefix):
                key = prefix + body * length
                self.assertTrue(privacy._key_has_token(key))
                self.assertTrue(has_sensitive({'structured': {key: 1}}))
                self.assertFalse(has_sensitive({'structured': {key[:-1]: 1}}))

    def test_log_assignment_in_message_and_dict_repr(self):
        message = 'public\npassword=example-value'
        for shown in ('%r' % message, repr({'note': message})):
            self.assertEqual(redact_log(shown), shown.replace('example-value', REDACTED))

    def test_log_drops_partial_token_after_scan_cap(self):
        for limit in (4095, 4096, 4097):
            complete = 'ordinary' + ' ' * (limit - 11) + '\n a'
            with patch.object(privacy, '_sanitize_text', wraps=_sanitize_text) as scan:
                redact_log(complete)
            expected = complete if limit <= 4096 else complete[:4096]
            self.assertEqual(scan.call_args.args[0], expected)
        prefix = 'fixture\n'
        one_past = prefix + 'x' * (4097 - len(prefix))
        with patch.object(privacy, '_sanitize_text', wraps=_sanitize_text) as scan:
            redact_log(one_past)
        self.assertEqual(scan.call_args.args[0], prefix)
        for offset in (4095, 4096, 4097):
            for tail in ('-tail', '.tail', '%20', '123', '@db.invalid/app', '"', '!*'):
                fragment = 'postgres://app:synthetic!*pass'
                if tail == '"':
                    fragment = '["curl", "-u", "alice:synthetic!*pass'
                filler = 'api_key=' + 'z' * 3000 + '\n'
                value = filler + ' ' * (offset - len(filler) - len(fragment)) + fragment + tail + ' end'
                with self.subTest(offset=offset, tail=tail):
                    self.assertLessEqual(len(redact_log(value)), 2000)
                    # Ensure input truncation does not leave even the beginning of a cut token.
                    with patch.object(privacy, '_sanitize_text', wraps=_sanitize_text) as scan:
                        redact_log(value)
                    self.assertLessEqual(len(scan.call_args.args[0]), 4096)
                    self.assertNotIn('synthetic', scan.call_args.args[0])

    def test_log_drops_token_run_at_final_output_cap(self):
        full = 'safe\n' + 'x' * 1995
        self.assertEqual(redact_log(full), full)
        self.assertEqual(redact_log(full + '!'), 'safe\n')
        for offset in (2000, 2001):
            for punctuation in '-.%123@"!*':
                prefix = 'fixture\n' + 'x' * 1900 + ' '
                text = prefix + 'y' * (offset - len(prefix) - 1) + '!' + punctuation + 'tail'
                with self.subTest(offset=offset, punctuation=punctuation):
                    self.assertEqual(redact_log(text), prefix)

    def test_escaped_assignment_is_idempotent(self):
        raw = json.dumps('"password=x n0=n1="')
        clean, changed = _sanitize_text(raw)
        self.assertTrue(changed)
        self.assertEqual(_sanitize_text(clean), (clean, False))
        self.assertFalse(has_sensitive(clean))

    def test_ingest_scans_each_metadata_property_name_once(self):
        from memory_platform.store import Store
        from memory_platform.tests.test_store import event

        store = Store('unused')
        item = event('fixture', generate=False, payload={
            'title': 'public title', 'content': 'public content', 'source': {'uri': 'fixture://public'},
        })
        with patch.object(store, 'require_permission'), \
                patch.object(store, 'transaction', side_effect=RuntimeError('persistence reached')), \
                patch.object(privacy, '_sanitize_key', wraps=privacy._sanitize_key) as scan:
            with self.assertRaisesRegex(RuntimeError, 'persistence reached'):
                store.ingest_event({}, item)
        self.assertEqual(sum(call.args == ('uri',) for call in scan.call_args_list), 1)

    def test_complete_extract_scans_each_property_name_once(self):
        from unittest.mock import Mock
        from memory_platform.store import Store

        store = Store('unused')
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = None
        name = 'public reference'
        receipt = {'payload': {'title': 'public title', 'content': 'public content',
                               'structured': {name: 1}}}
        row = {'destination': 'extract', 'project_id': 'p', 'item_id': 'i'}
        with patch.object(store, 'transaction') as transaction, patch.object(store, '_current_job', return_value=row):
            transaction.return_value.__enter__.return_value = connection
            with patch.object(privacy, '_key_has_token', wraps=privacy._key_has_token) as scan:
                self.assertFalse(store.complete_job('job', 1, receipt))
        self.assertEqual(sum(call.args == (name,) for call in scan.call_args_list), 1)

    def test_complete_extract_reuses_the_positive_key_scan(self):
        from unittest.mock import Mock
        from memory_platform.store import Store

        store = Store('unused')
        name = 'password=synthetic-fixture'
        receipt = {'payload': {'title': 'public title', 'content': 'public content',
                               'structured': {name: 1}}}
        row = {'destination': 'extract', 'project_id': 'p', 'item_id': 'i'}
        with patch.object(store, 'transaction'), patch.object(store, '_current_job', return_value=row), \
                patch.object(store, '_materialize_extract', return_value=None) as materialize, \
                patch.object(privacy, '_sanitize_key', wraps=privacy._sanitize_key) as scan:
            with self.assertRaises(privacy.MemoryError) as caught:
                store.complete_job('job', 1, receipt)
        self.assertEqual((caught.exception.code, caught.exception.status), ('sensitive_source_requires_review', 422))
        self.assertEqual(sum(call.args == (name,) for call in scan.call_args_list), 1)
        materialize.assert_not_called()

    def test_materialize_extract_sanitizes_direct_input_before_persistence(self):
        from datetime import datetime, timezone
        from unittest.mock import Mock
        from memory_platform.store import Store

        store = Store('unused')
        connection = Mock()
        parent = {'version': 1, 'canonical_hash': 'hash', 'deleted': False, 'superseded_by': None, 'archived_at': None, 'payload': {'content': 'public'},
                  'session_id': 's', 'agent_id': 'a', 'occurred_at': datetime.now(timezone.utc)}
        connection.execute.return_value.fetchone.side_effect = [parent, None]
        row = {'project_id': 'p', 'item_id': 'i', 'version': 1, 'canonical_hash': 'hash'}
        receipt = {'payload': {'title': 'public title', 'content': 'password=synthetic-fixture'}}
        with patch.object(store, '_jobs', return_value=[]):
            store._materialize_extract(connection, row, receipt)
        item = next(call.args[1] for call in connection.execute.call_args_list
                    if call.args[0].startswith('INSERT INTO memory.memory_items'))
        self.assertEqual(json.loads(item[4])['content'], 'password=' + REDACTED)

    def test_extract_only_rescans_changed_text(self):
        from unittest.mock import Mock
        from memory_platform.store_ingest import IngestMixin, _prepare_extract

        receipt = {'payload': {'title': 'public title', 'content': 'password=example-value',
                               'evidence': ['public evidence'], 'source': {'uri': 'memory://fixture'}}}
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = None
        with patch.object(privacy, '_sanitize_text', wraps=_sanitize_text) as scan:
            ingest = IngestMixin()
            scanned, scanned_keys = set(), {}
            prepared = _prepare_extract(receipt, scanned=scanned, scanned_keys=scanned_keys)
            ingest._materialize_extract(connection, {'project_id': 'p', 'item_id': 'i'}, prepared,
                                        scanned=scanned, scanned_keys=scanned_keys)
        calls = [call.args[0] for call in scan.call_args_list if not call.kwargs.get('budget_only')]
        for once in ('public title', 'public evidence', 'memory://fixture', 'password=example-value'):
            self.assertEqual(calls.count(once), 1, once)
        # What the scan of the content returned is not scanned again (fix 10): it is a text that a second scan leaves as it is.
        self.assertEqual(calls.count('password=' + REDACTED), 0)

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

    def test_oversized_json_integer_cannot_fall_back_to_raw_capture(self):
        escaped = r'\u006d' + 'p_' + 'F' * 43
        text = f' {{"note":"{escaped}","number":' + '9' * 5000 + '}'
        for field in ('content', 'structured'):
            with self.subTest(field=field):
                with self.assertRaises(MemoryError) as error:
                    sanitize_payload({field: text if field == 'content' else {'note': text}})
                self.assertEqual(error.exception.code, 'invalid_capture_text')

    def test_json_integer_bound_does_not_depend_on_the_process_limit(self):
        text = '{"number":' + '9' * 5000 + '}'
        previous = sys.get_int_max_str_digits()
        sys.set_int_max_str_digits(0)
        try:
            with self.assertRaises(MemoryError) as error:
                _sanitize_text(text)
        finally:
            sys.set_int_max_str_digits(previous)
        self.assertEqual(error.exception.code, 'invalid_capture_text')

    def test_deep_json_cannot_fall_back_to_raw_capture(self):
        escaped = r'\u006d' + 'p_' + 'F' * 43
        text = ' ' + '[' * 6000 + '"' + escaped + '"' + ']' * 6000
        for field in ('content', 'structured'):
            with self.subTest(field=field):
                with self.assertRaises(MemoryError) as error:
                    sanitize_payload({field: text if field == 'content' else {'note': text}})
                self.assertEqual(error.exception.code, 'capture_tree_too_large')

    def test_log_does_not_emit_an_unscanned_prefix_of_large_json(self):
        escaped = r'\u006d' + 'p_' + 'F' * 43
        for tail in ('9' * 5000, '[' * 6000 + '0' + ']' * 6000):
            text = f' {{"note":"{escaped}", "number": ' + tail + '}'
            with self.subTest(length=len(text)):
                self.assertEqual(redact_log(text), REDACTED)

    def test_log_hides_text_when_privacy_rejects_it(self):
        self.assertEqual(redact_log('fixture <private data-x>hidden'), REDACTED)
        self.assertEqual(redact_log('fixture <private>hidden'), 'fixture ' + privacy.PRIVATE)

    def test_log_hides_every_truncated_json_line_and_scans_plain_text(self):
        # A long client-library line, built at run time: JSON without any backslash.
        secrets = ('synthetic-pass', 'synthetic-list-value')
        body = {'request': 'POST https://fixture.invalid/v1', 'credentials': {'user': 'fixture', 'pass': secrets[0]},
                'token': [secrets[1]], 'padding': 'b ' * 3700}
        line = json.dumps(body, separators=(',', ':'))
        self.assertGreater(len(line), 7000)
        self.assertNotIn('\\', line)
        record = logging.LogRecord('httpx', logging.INFO, '', 0, '%s', (line,), None)
        self.assertEqual(json.loads(JsonFormatter().format(record))['msg'], REDACTED)
        for shaped in (line, json.dumps([body]), json.dumps(line)):
            with self.subTest(start=shaped[0]):
                self.assertEqual(redact_log(shaped), REDACTED)
        # Content text applies the same list and object rule to the cut line.
        clean = _sanitize_text(line[:4096])[0]
        for secret in secrets:
            self.assertNotIn(secret, clean)
        plain = 'C:\\fixture\\path password=synthetic-plain ' + 'w ' * 3000
        output = redact_log(plain)
        self.assertTrue(output.startswith('C:\\fixture\\path password=' + REDACTED + ' w'), output[:60])
        self.assertNotIn('synthetic-plain', output)

    def test_stable_text_rescans_spend_the_decoded_budget(self):
        token = 'mp_' + 'F' * 43

        def level(inner):
            return '{"c":%s,"t":"{\\"token\\":null}","p":"%s","p":0}' % (json.dumps(inner), token)

        text = level('public fixture ' * 400)
        clean, changed = _sanitize_text(text)
        self.assertTrue(changed)
        self.assertNotIn(token, clean)
        self.assertEqual(_sanitize_text(clean), (clean, False))
        for _ in range(3):
            text = level(text)
        with patch.object(privacy, '_scan_plain_text', wraps=privacy._scan_plain_text) as scan:
            with self.assertRaises(MemoryError) as caught:
                _sanitize_text(text)
        self.assertEqual(caught.exception.code, 'invalid_capture_text')
        self.assertLessEqual(sum(len(call.args[0]) for call in scan.call_args_list), 4 * len(text))

    def test_duplicate_keys_spend_the_decoded_budget(self):
        # Without the three shadowed keys this text would fit its 4x allowance.
        key = 'k' * 400
        text = '{' + ','.join(f'"{key}":{index}' for index in range(4)) + ',"f":""}'
        for _ in range(4):
            text = json.dumps(text)
        with self.assertRaises(MemoryError) as caught:
            _sanitize_text(text)
        self.assertEqual(caught.exception.code, 'invalid_capture_text')

    def test_stable_text_spends_each_rescanned_candidate(self):
        # Two levels: the raw and the escaped candidate of each level spend
        # their full length, so this shape needs a padding of 959 characters to fit.
        token = 'mp_' + 'F' * 43

        def level(inner, pad):
            return '{"c":%s,"t":"{\\"token\\":null}","p":"%s","p":0,"pad":"%s"}' % (json.dumps(inner), token, 'q' * pad)

        def text(pad):
            return level(level('public fixture ' * 40, 0), pad)

        with self.assertRaises(MemoryError) as caught:
            _sanitize_text(text(950))
        self.assertEqual(caught.exception.code, 'invalid_capture_text')
        clean, changed = _sanitize_text(text(970))
        self.assertTrue(changed)
        self.assertNotIn(token, clean)

    def test_stabilizing_passes_spend_the_decoded_budget(self):
        token = '\\u006dp_' + 'F' * 43

        def stabilized(inner):
            # Invalid JSON with a newline: the redacted text gets stabilizing passes.
            return '{"password":"a\\x","c":%s}\n' % json.dumps(inner)

        def shadowed(inner, pad=0):
            return '{"c":%s,"p":"%s","p":0,"pad":"%s"}' % (json.dumps(inner), token, 'q' * pad)

        def text(pad):
            return shadowed(stabilized(shadowed(stabilized('public fixture ' * 40))), pad)

        with self.assertRaises(MemoryError) as caught:
            _sanitize_text(text(850))
        self.assertEqual(caught.exception.code, 'invalid_capture_text')
        clean, changed = _sanitize_text(text(900))
        self.assertTrue(changed)
        self.assertNotIn('p_' + 'F' * 43, clean)

    def test_json_integer_digit_bound_is_exact(self):
        previous = sys.get_int_max_str_digits()
        sys.set_int_max_str_digits(0)
        try:
            for sign in ('', '-'):
                accepted = '{"n":' + sign + '9' * 4300 + '}'
                with self.subTest(sign=sign):
                    self.assertEqual(_sanitize_text(accepted), (accepted, False))
                    with self.assertRaises(MemoryError) as caught:
                        _sanitize_text('{"n":' + sign + '9' * 4301 + '}')
                    self.assertEqual(caught.exception.code, 'invalid_capture_text')
        finally:
            sys.set_int_max_str_digits(previous)

    def test_stable_text_measures_lone_surrogates(self):
        token = 'mp_' + 'F' * 43
        text = '{"a":"\\ud800","t":"' + token + '","t":0}'
        self.assertEqual(_sanitize_text(text), ('{"a":"\ud800","t":0}', True))

    def test_log_hides_values_that_cannot_become_text(self):
        previous = sys.get_int_max_str_digits()
        sys.set_int_max_str_digits(4300)
        try:
            self.assertEqual(redact_log(10 ** 5000), REDACTED)
        finally:
            sys.set_int_max_str_digits(previous)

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

    def test_entropy_word_segments_and_ulid_exclusions(self):
        # A nonzero score at f=0 isolates the exclusions from the entropy threshold.
        cases = (
            ('AbcDefGhiJakMno1X2Z3Q4V5B6W7D8', True),
            ('AbcDefGhiJakMnoPaq1X2Z3Q4V5B6W', False),
            ('AbcDefGhiJakMnoPaqRtu1X2Z3Q4V', False),
            ('AbEcIdOfUgAyEzIxOvUy1X2Z3Q4V5B', True),
            ('BydFyhJylMypQysTyv1X2Z3Q4V5B6W', True),
            ('AQRSTuHmacGenDefBCDE1X2Z3Q', False),
            ('AeioBCDEJklBYdXMLBCDEBCDE1X2Z3Q', True),
            ('RADARAeioOpqrsEdghjDefEdghjBASeBCDEDef123456789', True),
            ('TvyUtuvwAyxyzBYdAbcBCDE1234', False),
            ('01k742sg00p7v9nbqx4fwe9j2f', True),
            ('91K742SG00P7V9NBQX4FWE9J2F', True),
        )
        for value, scored in cases:
            with self.subTest(value=value):
                self.assertEqual(privacy._entropy_score(value) is not None, scored)

    def test_budget_only_still_visits_entropy_values(self):
        with self.assertRaises(privacy.MemoryError) as caught:
            privacy._json_clean({'key': 'Ab3dE6gH9jK2mN5pQ8sT1vW4'}, 1, privacy._ScanBudget(1), True)
        self.assertEqual(caught.exception.code, 'invalid_capture_text')

    def test_budget_only_validates_argv_without_redacting_its_password(self):
        wire = json.dumps(['curl', '-u', 'password=":fixture'])
        self.assertEqual(_sanitize_text(wire, budget_only=True), (wire, False))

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

    def test_yaml_sequences_redact_the_same_in_decoded_json_and_logs(self):
        cases = [case for case in json.loads(CONTRACT.read_text(encoding='utf-8'))['cases']
                 if case['id'].startswith('yaml-sequence-') and case['must_remove']]
        self.assertGreaterEqual(len(cases), 20)
        for case in cases:
            with self.subTest(case=case['id']):
                output = _sanitize_text(case['input'])[0]
                self.assertTrue(has_sensitive(case['input']))
                self.assertEqual(redact_log(case['input']), output)
                wire = json.dumps({'config': case['input'], 'n': 'keep-json'})
                clean, changed = _sanitize_text(wire)
                self.assertTrue(changed)
                self.assertEqual(json.loads(clean), {'config': output, 'n': 'keep-json'})
                self.assertEqual(redact_log(wire), clean)

    def test_yaml_sequences_make_published_documents_sensitive(self):
        # Documents, work state and corpora reject what has_sensitive flags,
        # so a value the walk would miss is stored in clear.
        cases = [case for case in json.loads(CONTRACT.read_text(encoding='utf-8'))['cases']
                 if case['id'].startswith('yaml-sequence-') and case['must_remove']]
        for case in cases:
            with self.subTest(case=case['id']):
                document = {'document_id': 'fixture', 'version': 1, 'title': 'Fixture',
                            'content': case['input'], 'source': {'uri': 'fixture://public'}}
                self.assertTrue(has_sensitive(document))
                self.assertTrue(has_sensitive(json.dumps(document)))
                clean, changed = sanitize_payload({'content': case['input']})
                self.assertTrue(changed)
                for part in case['must_remove']:
                    self.assertNotIn(part, clean['content'])
                self.assertFalse(has_sensitive(clean))

    def test_string_opens_at_the_edge_of_the_text(self):
        # Nothing before the start of the text is a word character: the
        # checks must not wrap around to its end.
        self.assertTrue(privacy._string_opens("'a x", 0, 0, "'"))
        self.assertTrue(privacy._string_opens("b'a z", 1, 0, "'"))
        self.assertTrue(privacy._string_opens("rb'a z", 2, 0, "'"))
        self.assertFalse(privacy._string_opens("xb'a ", 2, 0, "'"))

    def test_shared_payload_cases(self):
        # Whole captures: the fields are scanned in one order, title, content, problem, correction, evidence, tags,
        # facts and structured, and a private block left open hides everything after it.
        contract = json.loads(CONTRACT.read_text(encoding='utf-8'))
        validate_contract_metadata(contract)
        cases = contract['payload_cases']
        self.assertGreaterEqual(len(cases), 10)
        fields = {'title', 'content', 'problem', 'correction', 'evidence', 'tags', 'facts', 'structured', 'category'}
        seen = set()
        errors = 0

        def marked(value):
            if isinstance(value, str):
                return value.replace('[REDACTED]', REDACTED).replace('[PRIVATE]', privacy.PRIVATE)
            if isinstance(value, list):
                return [marked(item) for item in value]
            if isinstance(value, dict):
                return {key: marked(item) for key, item in value.items()}
            return value

        for case in cases:
            self.assertIn(set(case) - {'client_pending'}, ({'id', 'payload', 'must_remove', 'expect', 'private'},
                                                           {'id', 'payload', 'must_remove', 'error'}))
            if 'client_pending' in case:
                self.assertEqual(case['client_pending'], 'kairos-mem')
            self.assertTrue(isinstance(case['id'], str) and case['id'] and case['id'] not in seen)
            seen.add(case['id'])
            self.assertTrue(case['payload'] and set(case['payload']) <= fields, case['id'])
            serialized = json.dumps(case['payload'], ensure_ascii=False)
            for part in case['must_remove']:
                self.assertIn(part, serialized)
            with self.subTest(case=case['id']):
                report = {}
                if 'error' in case:
                    errors += 1
                    with self.assertRaises(MemoryError) as error:
                        sanitize_payload(case['payload'], report=report)
                    self.assertEqual(error.exception.code, case['error'])
                    continue
                self.assertEqual(list(case['expect']), [key for key in case['payload'] if key in case['expect']])
                output, changed = sanitize_payload(case['payload'], report=report)
                self.assertEqual(output, marked(case['expect']))
                self.assertEqual(report.get('private', False), case['private'])
                for part in case['must_remove']:
                    self.assertNotIn(part, json.dumps(output, ensure_ascii=False))
                # What the capture leaves is stable: a second pass changes nothing.
                self.assertEqual(sanitize_payload(output), (output, False))
        self.assertGreaterEqual(errors, 2)

    def test_shared_redaction_cases(self):
        contract = json.loads(CONTRACT.read_text(encoding='utf-8'))
        validate_contract_metadata(contract)
        with self.assertRaises(ValueError):
            validate_contract_metadata({**contract, 'schema': 'kairos/redaction-cases/v1'})
        cases = contract['cases']
        self.assertIsInstance(cases, list)
        self.assertGreaterEqual(len(cases), 40)
        seen = set()
        unchanged = 0
        required = {'id', 'input', 'must_remove', 'must_keep'}
        for case in cases:
            self.assertIsInstance(case, dict)
            self.assertIn(set(case) - {'client_pending'}, (required, required | {'expect'}, required | {'expect', 'expect_server'},
                                      required | {'error'}))
            if 'client_pending' in case:
                self.assertEqual(case['client_pending'], 'kairos-mem')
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
            if 'expect_server' in case:
                self.assertEqual(case['expect_server'].replace(REDACTED, '[REDACTED]'),
                                 case['expect'].replace(REDACTED, '[REDACTED]'), case['id'])
            if 'error' in case:
                with self.subTest(case=case['id']):
                    with self.assertRaises(MemoryError) as error:
                        _sanitize_text(case['input'])
                    self.assertEqual(error.exception.code, case['error'])
                    self.assertEqual(redact_log(case['input']), REDACTED)
                continue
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
                    expected = case['expect'] if not changed else case['expect'].replace('[REDACTED]', REDACTED).replace('[PRIVATE]', privacy.PRIVATE)
                    self.assertEqual(output, case.get('expect_server', expected))
                self.assertEqual(_sanitize_text(output), (output, False))
        self.assertGreaterEqual(unchanged, 15)
