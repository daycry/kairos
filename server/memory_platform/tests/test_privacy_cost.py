import difflib
import gzip
import hashlib
import inspect
import json
import random
import re
import sys
import time
import types
import unittest
import unittest.mock
from pathlib import Path
from statistics import median
from unittest.mock import patch

from memory_platform.errors import MemoryError
from memory_platform import privacy
from memory_platform.privacy import (
    _assignments, _curl_password_spans, _prefix_spans, _sanitize_text, has_sensitive, sanitize_payload,
)
from memory_platform.tests.measure_redaction import (
    CURRENT_COST_SAMPLES, ESCAPED_NAME_STRESS, FIX5_LARGE, FIX5_STRESS, NAMED_FORM_STRESS, PHASE_8_PATTERN_STRESS,
    TEXT_ERRORS, TEXT_STRESS, cost_input, distinct_names, filled, random_cost_texts, RANDOM_GATES,
)

RANDOM_COST_SEED = 20261218
RANDOM_COST_COUNT = 460


def quoted_field_names(quote, names):
    """Names that open quoted fields with distinct escaping (1, 2, ...), each with a short
    block, and then quotes of the field character up to the size (half the size of names
    if names is 0, with escaped quotes after them)."""
    def make(size):
        parts, total, count = ['x\n'], 2, 1
        while (count <= names) if names else total < size // 2:
            unit = '\\' * count + quote + 'token:\n- a\nx\n'
            parts.append(unit)
            total += len(unit)
            count += 1
        filler = quote if names else '\\' + quote
        return ''.join(parts) + filler * ((size - total) // len(filler))
    return make


def assert_ratio_within(test, measure, bound, *, samples=5, retry_samples=9):
    """Assert that the median of `samples` ratios from `measure` stays within `bound`. A loaded host can push one
    measure above it; a real growth repeats. So a median above the bound is measured once more, with more samples,
    and only that second median decides. The bound itself never moves."""
    ratios = [measure() for _ in range(samples)]
    if median(ratios) <= bound:
        return
    again = [measure() for _ in range(retry_samples)]
    test.assertLessEqual(median(again), bound, (ratios, again))


class RatioOracleTests(unittest.TestCase):
    """The oracle of the CPU ratios: a spike of a loaded host is measured again, a real growth fails twice."""

    def measured(self, values):
        values = iter(values)
        calls = []

        def measure():
            calls.append(None)
            return next(values)
        return measure, calls

    def test_a_ratio_within_the_bound_is_measured_once(self):
        measure, calls = self.measured([4.0] * 5)
        assert_ratio_within(self, measure, 6)
        self.assertEqual(len(calls), 5)

    def test_a_spike_above_the_bound_is_measured_again_and_passes(self):
        # The samples of the failed suite of the fix1 of phase 10, then a quiet host.
        measure, calls = self.measured([3.18, 7.79, 6.0015, 2.54, 6.28] + [4.1] * 9)
        assert_ratio_within(self, measure, 6)
        self.assertEqual(len(calls), 14)

    def test_a_quadratic_growth_fails_both_measures(self):
        measure, calls = self.measured([16.0] * 14)
        with self.assertRaises(self.failureException):
            assert_ratio_within(self, measure, 6)
        self.assertEqual(len(calls), 14)

    def test_the_second_measure_alone_decides(self):
        measure, _ = self.measured([4.0, 7.0, 7.0, 7.0, 4.0] + [6.5] * 5 + [4.0] * 4)
        with self.assertRaises(self.failureException):
            assert_ratio_within(self, measure, 6)


class PrivacyCostTests(unittest.TestCase):
    def test_assignment_scanner_does_not_copy_the_unread_suffix(self):
        class TrackedText(str):
            copied = 0

            def __getitem__(self, index):
                value = super().__getitem__(index)
                if isinstance(index, slice):
                    self.copied += len(value)
                return value

        text = TrackedText('FIXTURE_TOKEN="example-placeholder-value"\n' * 64)
        self.assertEqual(_assignments(text), (text, False))
        self.assertLessEqual(text.copied, 4 * len(text))

    def test_escape_boundary_checks_do_not_walk_plain_names(self):
        from memory_platform import privacy

        for value in ('%' + ('a' * 126 + 'b=') * 24,
                      '%20' + ('a' * 120 + '=') * 24):
            with patch.object(privacy, '_left_boundary', wraps=privacy._left_boundary) as boundary:
                self.assertEqual(_assignments(value), (value, False))
            self.assertLessEqual(boundary.call_count, 24)

    def test_repeated_public_names_reuse_normalization(self):
        from memory_platform import privacy

        fixture = 'public_fixture=value ' * 128
        with patch.object(privacy, '_normalize_name', wraps=privacy._normalize_name) as normalize:
            self.assertEqual(_assignments(fixture), (fixture, False))
        self.assertEqual(normalize.call_count, 1)

    def test_basic_triple_quotes_and_pass_do_not_copy_growing_ranges(self):
        class TrackedText(str):
            copied = 0

            def __getitem__(self, index):
                value = super().__getitem__(index)
                if isinstance(index, slice):
                    self.copied += len(value)
                return value

        examples = (
            ('Authorization: Basic Wm9yNG9u\n  YnByM2Q=\n', 'Wm9yNG9u'),
            ('password="""first\nsecond"""\n', 'second'),
            ('first_pass: true\npassword=example-value\n', 'example-value'),
        )
        for sample, removed in examples:
            with self.subTest(sample=sample):
                text = TrackedText(sample * 256)
                clean, changed = _assignments(text)
                self.assertTrue(changed)
                self.assertNotIn(removed, clean)
                self.assertLessEqual(text.copied, 4 * len(text))

    def test_normalization_uses_compiled_camel_case(self):
        from memory_platform import privacy

        with patch.object(privacy.re, 'sub', wraps=privacy.re.sub) as substitute:
            self.assertTrue(privacy.secret_name('fixtureAccessKey'))
        substitute.assert_not_called()

    def test_boundary_and_curl_do_not_copy_growing_prefixes(self):
        class TrackedText(str):
            copied = 0

            def __getitem__(self, index):
                value = super().__getitem__(index)
                if isinstance(index, slice):
                    self.copied += len(value)
                return value

        examples = (
            (_prefix_spans, r'entry\n' + 'mp_' + 'F' * 43 + '\n'),
            (_curl_password_spans, 'curl -JLOuuser:fixture\n'),
        )
        for scan, sample in examples:
            with self.subTest(scan=scan.__name__):
                text = TrackedText(sample * 512)
                self.assertEqual(len(list(scan(text))), 512)
                self.assertLessEqual(text.copied, 4 * len(text))

    def test_redaction_preserves_match_boundaries(self):
        cases = (
            ('mongodb+srv://:s@host/path?q=1', '[REDACTADO]'),
            ('9a.b://u:p:x@host@domain/path', '9a.[REDACTADO]'),
            ('éa://u:p@host', 'éa://u:p@host'),
            ('ordinary https://u@host/path https://u:p@', 'ordinary https://u@host/path https://u:p@'),
            ('https://host/path?next=https://u:p@host', 'https://host/path?next=[REDACTADO]'),
            ('<  private >hidden< / private > ok', '[PRIVADO] ok'),
            ('-----BEGIN RSA PRIVATE KEY-----fixture-----END EC PRIVATE KEY----- tail', '[REDACTADO] tail'),
            (r'prefix {\"APP_\u0054OKEN\":\"fixture\"}', r'prefix {\"APP_\u0054OKEN\":\"[REDACTADO]\"}'),
            ('FIXTURE_TOKEN="example-placeholder-value"', 'FIXTURE_TOKEN="example-placeholder-value"'),
            ('password=changeme123', 'password=[REDACTADO]'),
        )
        for before, after in cases:
            with self.subTest(before=before):
                self.assertEqual(_sanitize_text(before), (after, after != before))

    def test_credential_redaction_preserves_quote_crlf_name_and_dsn_boundaries(self):
        name128 = r'9\u0041' + 'a' * 117 + '_TOKEN'
        name129 = r'9\u0041' + 'a' * 118 + '_TOKEN'
        cases = (
            # An escaped quote that never closes ends an outer string: the backslashes stay outside the value.
            (r'password=x:\"token="fixture"', r'password=[REDACTADO]\"token="[REDACTADO]"'),
            ('password=fixture\r\nordinary', 'password=[REDACTADO]\r\nordinary'),
            ('token=${FIXTURE}\r\nordinary', 'token=${FIXTURE}\r\nordinary'),
            ('prefix ' + name128 + '=fixture', 'prefix ' + name128 + '=[REDACTADO]'),
            ('prefix ' + name129 + '=fixture', 'prefix ' + name129 + '=fixture'),
            ('mongodb://u:p@one.invalid,two.invalid:27017/db?next=amqp://v:q@three.invalid tail', '[REDACTADO] tail'),
        )
        for before, after in cases:
            with self.subTest(before=before):
                self.assertEqual(_sanitize_text(before), (after, after != before))

    def test_escaped_names_preserve_recognition_and_the_128_token_limit(self):
        cases = (
            ('pw', False),
            ('pwd', True),
            ('dsn', True),
            (r'\u0070\u0061\u0073\u0073\u0077\u006f\u0072\u0064', True),
            (r'9\u0070assword', False),
            (r'9\\u0070assword', True),
            (r'\U0070assword', False),
            (r'\u00z0assword', False),
            (r'a_\u0070assword', True),
            (r'\"a_\u0070assword\"', True),
            ('a' * 122 + '_TOKEN', True),
            ('a' * 123 + '_TOKEN', False),
            (r'\u0041' * 127 + r'\u0041', False),
            (r'\u0041' * 128 + '_TOKEN', True),
        )
        for name, redacted in cases:
            with self.subTest(name=name):
                before = 'prefix ' + name + '=fixture'
                after = 'prefix ' + name + '=[REDACTADO]' if redacted else before
                self.assertEqual(_sanitize_text(before), (after, redacted))

    def test_embedded_json_has_a_shared_scan_budget(self):
        content = 'ordinary public text ' * 1000
        for _ in range(8):
            content = json.dumps(content)
        for scan in (sanitize_payload, has_sensitive):
            with self.subTest(scan=scan.__name__):
                with self.assertRaises(MemoryError) as caught:
                    scan({'content': content})
                self.assertEqual((caught.exception.code, caught.exception.status), ('invalid_capture_text', 422))
                self.assertNotIn('ordinary public text', str(caught.exception))

    def test_request_privacy_stays_within_the_measured_cpu_budget(self):
        def nested(value):
            for _ in range(4):
                value = json.dumps(value)
            return value

        sample = TEXT_STRESS['dsn_pairs']
        content = nested(cost_input(sample, 100000 - len(nested(''))))
        evidence = nested(cost_input(sample, 4000 - len(nested(''))))
        payload = {'title': 'Fixture', 'content': content, 'evidence': [evidence] * 20,
                   'facts': [{'subject': 'fixture', 'predicate': 'records', 'object': 'fixture',
                              'evidence_quote': evidence} for _ in range(19)]}
        self.assertEqual(len(content), 100000)
        # Allow room for the event envelope within the 262,144-byte body.
        body_bytes = len(json.dumps(payload, separators=(',', ':')).encode())
        self.assertTrue(250000 <= body_bytes <= 262144 - 512, body_bytes)
        # Process CPU time: a loaded host must not decide the bound.
        for _ in range(3):
            start = time.process_time()
            clean, _ = sanitize_payload(payload)
            self.assertFalse(has_sensitive(clean))
            elapsed = time.process_time() - start
            if elapsed <= 10:
                break
        self.assertLessEqual(elapsed, 10)

    def test_quoted_field_names_stay_within_the_request_cpu_budget(self):
        # Each name opens a field with its own escaping; the search for the
        # field's closer must not walk the quotes that follow every name.
        for quote in ('"', "'"):
            with self.subTest(quote=quote):
                content = quoted_field_names(quote, 258)(100000)
                self.assertEqual(len(content), 100000)
                payload = {'title': 'Fixture', 'content': content}
                for _ in range(3):
                    start = time.process_time()
                    clean, changed = sanitize_payload(payload)
                    has_sensitive(clean)
                    elapsed = time.process_time() - start
                    if elapsed <= 10:
                        break
                self.assertTrue(changed)
                self.assertLessEqual(elapsed, 10)

    @staticmethod
    def _request_payload(sample, level, depth=4):
        """A 262,144-byte capture body: content, 20 evidence and 19 quotes, each nested `depth` times."""
        def encoded(value):
            return json.dumps(value, separators=(',', ':'))

        def nested(value):
            for _ in range(depth):
                value = level(value)
            return value

        def fitted(sample, maximum, suffix=''):
            low, high = 0, maximum
            while low < high:
                middle = (low + high + 1) // 2
                if len(nested(cost_input(sample, middle) + suffix)) <= maximum:
                    low = middle
                else:
                    high = middle - 1
            return cost_input(sample, low)

        def event_with_payload(payload):
            return {'event_id': '6b2a1c87-5da9-4e15-ab18-e3d704987cc5',
                    'item_id': '6b2a1c87-5da9-4e15-ab18-e3d704987cc6', 'event_type': 'note',
                    'project_id': 'fixture', 'session_id': 'fixture', 'agent_id': 'fixture', 'version': 1,
                    'occurred_at': '2026-12-10T00:00:00Z', 'payload': payload}

        content_cap, evidence_cap = 100000, 4000
        while True:
            content = nested(fitted(sample, content_cap))
            evidence = fitted(sample, evidence_cap, ' q0000')
            quotes = [nested(evidence + f' q{index:04d}') for index in range(39)]
            assert len(set(quotes)) == 39
            payload = {'title': 'Fixture', 'content': content, 'evidence': quotes[:20],
                       'problem': '', 'facts': [
                           {'subject': 'fixture', 'predicate': 'records', 'object': 'fixture',
                            'evidence_quote': quote} for quote in quotes[20:]
                       ]}
            event = event_with_payload(payload)
            size = len(encoded(event).encode())
            if size <= 262144:
                break
            ratio = 262144 / size * .995
            content_cap, evidence_cap = int(content_cap * ratio), int(evidence_cap * ratio)
        padding = 262144 - size
        assert padding <= 10000, padding
        payload['problem'] = ' ' * padding
        assert len(encoded(event).encode()) == 262144
        return payload

    def test_negative_redaction_families_at_the_request_size_limit(self):
        samples = {
            'short_names': 'abc=',
            'distinct_names': distinct_names(False),
            'distinct_empty_names': distinct_names(True),
            'entropy_repeated_context': PHASE_8_PATTERN_STRESS['entropy_repeated_context'],
            'dsn_pairs': TEXT_STRESS['dsn_pairs'],
            **ESCAPED_NAME_STRESS,
        }
        costs = []
        for name, sample in samples.items():
            with self.subTest(family=name):
                payload = self._request_payload(sample, lambda value: json.dumps(value, separators=(',', ':')))
                # Process CPU time: a loaded host must not decide the bound.
                for _ in range(3):
                    start = time.process_time()
                    scanned = set()
                    try:
                        clean, changed = sanitize_payload(payload, scanned=scanned)
                        sensitive = has_sensitive(clean, scanned=scanned)
                    except MemoryError as error:
                        # fix 14: a turn of a loop costs 150 units, and 4 levels of JSON in JSON of a text with a name for each 4
                        # characters cost 300 for each of them: refused, in time. The result below is checked when it is not.
                        self.assertEqual(error.code, 'redaction_budget_exceeded')
                        elapsed = time.process_time() - start
                        if elapsed <= 10:
                            break
                        continue
                    elapsed = time.process_time() - start
                    self.assertFalse(changed, 'every nesting level must run without an early positive')
                    self.assertEqual(clean, payload)
                    self.assertFalse(sensitive)
                    if elapsed <= 10:
                        break
                self.assertLessEqual(elapsed, 10)
                costs.append(elapsed)
        # The suite log keeps the container's maximum for the declared margin.
        print(f'KAIROS_COST negative_families max_cpu={max(costs):.3f}s', file=sys.stderr)

    def test_redacted_json_levels_at_the_request_size_limit(self):
        # Each level hides a Kairos key behind a duplicate member, so it changes
        # without a marker; "trigger" adds a member that the raw rules misread.
        token = 'mp_' + 'F' * 43

        def level(trigger):
            def wrap(value):
                inner = json.dumps(value, separators=(',', ':'))
                extra = '"t":"{\\"token\\":null}",' if trigger else ''
                return '{"c":%s,%s"p":"%s","p":0}' % (inner, extra, token)
            return wrap

        def distinct_pipe(size):
            names, total, index = [], 1, 0
            while total < size:
                names.append(f'n{index}=|')
                total += len(names[-1])
                index += 1
            return ('-' + ''.join(names))[:size]

        # The heaviest accepted shapes and the deepest ones, which the budget rejects.
        shapes = ((1, True, 'accepted'), (2, False, 'accepted'),
                  (4, True, 'invalid_capture_text'), (4, False, 'invalid_capture_text'))
        costs = []
        for name, sample in (('distinct_pipe', distinct_pipe), ('distinct_names', distinct_names(False))):
            for depth, trigger, expected in shapes:
                with self.subTest(family=name, depth=depth, trigger=trigger):
                    payload = self._request_payload(sample, level(trigger), depth)
                    for _ in range(3):
                        start = time.process_time()
                        try:
                            scanned = set()
                            clean, changed = sanitize_payload(payload, scanned=scanned)
                            has_sensitive(clean, scanned=scanned)
                        except MemoryError as error:
                            outcome = error.code
                        else:
                            self.assertTrue(changed)
                            self.assertNotIn(token, json.dumps(clean))
                            outcome = 'accepted'
                        elapsed = time.process_time() - start
                        if elapsed <= 10:
                            break
                    # The rescans of the stable text spend the shared 4x budget.
                    self.assertEqual(outcome, expected)
                    self.assertLessEqual(elapsed, 10)
                    costs.append(elapsed)
        print(f'KAIROS_COST redacted_json_levels max_cpu={max(costs):.3f}s', file=sys.stderr)

    def _assert_scaling(self, name, sample, *, scan=_sanitize_text, sizes=(16384, 65536),
                        summarize=min, repetitions=3, limit=8):

        def elapsed(value, repeats):
            # Batch fast calls so Windows' CPU accounting ticks cannot round to zero.
            total = 0.0
            attempts = 0
            while total < .045:
                started = time.thread_time()
                for _ in range(repeats):
                    try:
                        scan(value)
                    except MemoryError as error:
                        self.assertEqual(error.code, TEXT_ERRORS.get(name))
                    else:
                        self.assertNotIn(name, TEXT_ERRORS)
                total += time.thread_time() - started
                attempts += repeats
            return total / attempts

        small, large = (cost_input(sample, size) for size in sizes)
        self.assertEqual((len(small), len(large)), sizes)
        ratios = []
        for _ in range(repetitions):
            small_time = elapsed(small, 4)
            ratios.append(elapsed(large, 1) / small_time)
        self.assertLessEqual(summarize(ratios), limit, ratios)

    def test_token_property_detection_scales_on_long_near_misses(self):
        def scan(key):
            self.assertFalse(privacy._key_has_token(key))

        self._assert_scaling('property key', 'xeyJ', scan=scan, sizes=(16384, 65536),
                             summarize=median, repetitions=5, limit=7.5)

    def test_json_key_suffix_search_scales_with_collisions(self):
        def probes(count):
            checks = 0

            class CountedKeys(set):
                def __contains__(self, key):
                    nonlocal checks
                    checks += 1
                    return super().__contains__(key)

                def __iter__(self):
                    nonlocal checks
                    for key in super().__iter__():
                        checks += 1
                        yield key

            values = {'mp_' + str(index).zfill(43): index for index in range(count)}
            values[privacy.REDACTED] = -1
            with patch.object(privacy, 'set', CountedKeys, create=True):
                clean, changed = privacy._json_clean(values, 1, privacy._ScanBudget(count * 50), False,
                                                     redact_keys=True)
            self.assertTrue(changed)
            self.assertEqual(len(clean), len(values))
            self.assertEqual(clean[f'{privacy.REDACTED}#{count + 1}'], count - 1)
            return checks

        small, large = probes(128), probes(512)
        self.assertGreater(small, 0)
        self.assertLessEqual(large, 5 * small)
        self.assertLessEqual(large, 4 * 512)

    def test_json_key_suffix_search_does_not_walk_output(self):
        def scan(values):
            return privacy._json_clean(values, 1, privacy._ScanBudget(len(values)), False, redact_keys=True)

        def elapsed(values):
            started = time.thread_time()
            count = 0
            while time.thread_time() - started < .06:
                scan(values)
                count += 1
            return (time.thread_time() - started) / count

        small, large = ({f'field{index}': index for index in range(size)} for size in (512, 4096))
        # Isolate suffix work so credential scanning cannot hide a quadratic output walk.
        with patch.object(privacy, '_sanitize_key', lambda *_: (privacy.REDACTED, True)):
            ratios = [elapsed(large) / elapsed(small) for _ in range(5)]
        self.assertLessEqual(median(ratios), 15, ratios)

    def test_json_duplicate_detection_scales_with_object_members(self):
        def probes(count):
            operations = 0

            class Key(str):
                def __hash__(self):
                    nonlocal operations
                    operations += 1
                    return super().__hash__()

                def __eq__(self, other):
                    nonlocal operations
                    operations += 1
                    return super().__eq__(other)

            pairs = [(Key(f'field{index}'), index) for index in range(count)]
            pairs.append((Key('field0'), -1))
            result = privacy._json_object(pairs)
            self.assertEqual(len(result), count)
            self.assertEqual(result['field0'], -1)
            self.assertEqual(len(result.pairs), count + 1)
            self.assertEqual(result.pairs[0], ('field0', 0))
            return operations

        small, large = probes(128), probes(512)
        self.assertGreater(small, 0)
        self.assertLessEqual(large, 5 * small, (small, large))
        self.assertLessEqual(large, 6 * 512)

    def test_container_scan_stops_at_its_closer(self):
        # Count the reads of the container scanner, not CPU time.
        def reads(text):
            calls = 0
            pattern = privacy._CONTAINER_TOKEN

            class Counted:
                def search(self, value, position):
                    nonlocal calls
                    calls += 1
                    return pattern.search(value, position)

            with patch.object(privacy, '_CONTAINER_TOKEN', Counted()):
                _sanitize_text(text)
            return calls

        for shape in ('token:[] ', 'token:{} ', "token:['a'] ", 'token:[[x]] ', 'token:[ ', 'token:["] '):
            with self.subTest(shape=shape):
                small, large = reads(shape * 500), reads(shape * 2000)
                self.assertGreater(small, 0)
                self.assertLessEqual(large, 5 * small, (small, large))
                self.assertLessEqual(large, 8 * 2000, (small, large))

    def test_container_and_yaml_scans_scale_with_process_cpu(self):
        # The read counter above cannot see a scan that rereads the text with
        # another pattern or a backward search. Process CPU can: from n to 4n
        # characters a linear scan grows about 4 times and a quadratic one 16.
        def shape(unit, head='', tail=''):
            return lambda size: head + unit * ((size - len(head) - len(tail)) // len(unit)) + tail

        shapes = {
            # Names that open quoted fields with distinct escaping, then escaped quotes.
            'field_counts': (quoted_field_names('"', 0), 16384),
            'field_quoted_items': (shape('  - "a" b\n', 'msg="token:\n', '" next=x'), 16384),
            'comment_names_one_line': (shape('# token: ', 'token: ', '\n- a\n'), 16384),
            # Many names on one deeply indented line ask for the column of that line.
            'indented_comment_names': (lambda size: ' ' * (size // 2) + 'token: '
                                       + '# token: ' * ((size // 2 - 12) // 9) + '\n- a\n', 16384),
            # Backward searches and slices run at C speed: longer texts let them stand out.
            'long_yaml_sequences': (shape('token:\n  - a\n'), 65536),
            'long_yaml_items': (shape('  - a\n', 'token:\n'), 65536),
            'long_quoted_elements': (shape("'a',", 'token:[', ']'), 65536),
            'quoted_elements': (shape("'a',", 'token:[', ']'), 16384),
            'double_quoted_elements': (shape('"a",', 'token:[', ']'), 16384),
            'quoted_containers': (shape("token:['a','b'] "), 16384),
            'escaped_elements': (shape('\\"a\\",', '"\\"token\\":[', ']"'), 16384),
            'prefixed_elements': (shape("b'a', f(x),", 'token:[', ']'), 16384),
            # A quadratic search per name needs a larger text to stand out.
            'dash_values': (shape('token: -a '), 65536),
            'yaml_items': (shape('  - a\n', 'token:\n'), 8192),
            'yaml_sequences': (shape('token:\n  - a\n'), 8192),
            'yaml_comment_names': (shape('# token: # token:\n', '', '- a\n'), 8192),
            'yaml_field_items': (shape('  - a\n', 'msg="token:\n', '" next=x'), 8192),
        }

        def cpu(text):
            total, calls = 0.0, 0
            # Windows counts process CPU in 15.6 ms ticks.
            while total < .05:
                started = time.process_time()
                _sanitize_text(text)
                total += time.process_time() - started
                calls += 1
            return total / calls

        for name, (make, size) in shapes.items():
            with self.subTest(shape=name):
                small, large = make(size), make(4 * size)
                self.assertTrue(_sanitize_text(small)[1])
                assert_ratio_within(self, lambda: cpu(large) / cpu(small), 6)

    def test_text_scan_checks_type_and_length_before_parsing(self):
        self.assertEqual(_sanitize_text(''), ('', False))
        for value in (None, 'x' * (privacy.MAX_TEXT + 1)):
            with self.subTest(kind=type(value)):
                with self.assertRaises(MemoryError) as error:
                    _sanitize_text(value)
                self.assertEqual(error.exception.code, 'invalid_capture_text')

    def test_sanitizing_long_clear_keys_does_not_recheck_token_text(self):
        key = 'xeyJ' * 4096
        with patch.object(privacy, '_redact_tokens', wraps=privacy._redact_tokens) as tokens:
            self.assertEqual(privacy._sanitize_key(key), (key, False))
        tokens.assert_not_called()

    def test_log_property_redaction_scales_on_long_near_misses(self):
        def scan(key):
            self.assertNotIn(privacy.REDACTED, privacy.redact_log(json.dumps({key: 1})))

        self._assert_scaling('log property', 'xeyJ', scan=scan, sizes=(800, 3200))

    def test_scaling_uses_cpu_time_when_windows_wall_time_is_noisy(self):
        with patch('sys.platform', 'win32'), patch.object(
            time, 'perf_counter', side_effect=AssertionError('scaling must use CPU time'),
        ):
            self._assert_scaling('ordinary', 'public search fixture ')

    def test_sanitizer_scales_with_document_size(self):
        stress_families = (
            'jwt_dash', 'dsn_colons', 'dsn_pairs', 'pem_nested_openers',
            'private_open_spacing', 'backslashes_assignment', 'dsn_host_chain',
            'private_candidate_near_miss', 'dotted_names',
            'bearer_jwt_fallback', 'provider_long', 'openai_long',
        )
        samples = {**CURRENT_COST_SAMPLES, **PHASE_8_PATTERN_STRESS, **ESCAPED_NAME_STRESS, **NAMED_FORM_STRESS,
                   **{name: TEXT_STRESS[name] for name in stress_families}}
        for name, sample in samples.items():
            with self.subTest(family=name):
                self._assert_scaling(name, sample)

    def test_every_form_of_fixes_3_to_5_grows_linearly_with_sixteen_times_the_text(self):
        # A scan that reads the rest of the text after each match grows with the square of the size: sixteen times
        # the text costs about 256 times. A linear one costs about 16 times (up to 25 measured on a quiet host).
        def cpu(text):
            total, calls = 0.0, 0
            # Windows counts process CPU in 15.6 ms ticks.
            while total < .05:
                started = time.process_time()
                try:
                    _sanitize_text(text)
                except MemoryError:
                    pass  # an unbalanced quote is an error that costs what a scan costs
                total += time.process_time() - started
                calls += 1
            return total / calls

        for name, make in FIX5_STRESS.items():
            with self.subTest(family=name):
                size = FIX5_LARGE.get(name, 65536)
                small, large = make(size // 16), make(size)
                self.assertEqual((len(small), len(large)), (size // 16, size))
                assert_ratio_within(self, lambda: cpu(large) / cpu(small), 40, samples=3, retry_samples=5)

    def test_random_texts_of_every_rule_grow_linearly_with_sixteen_times_the_text(self):
        # 460 texts, always the same ones (seed 20261218): the first 448 are each of 28 heads (what a rule starts on) with
        # each of 16 openers (two of them long runs of blanks) (what leaves a string, a word or a line open) repeated, and the rest are random. Each text is
        # measured at 1,024 characters and at 16,384 (16 times more). A scan that reads the rest of the text from each match
        # costs about 256 times more, a linear one about 16 (up to 55 measured: the scan repeats a few times). A text over
        # the bound is measured again with more samples, and only that decides.
        # The window is 64 here: a search bounded by the window costs the window squared for each match, which is a
        # quadratic growth up to the window and a linear one after it, so the texts are many windows long.
        small_size, large_size, bound, floor = 1024, 16384, 100, .001

        def best(text, samples):
            times = []
            for _ in range(samples):
                started = time.perf_counter()
                try:
                    _sanitize_text(text)
                except MemoryError:
                    pass  # an unbalanced quote is an error that costs what a scan costs
                times.append(time.perf_counter() - started)
            return min(times)

        smalls = random_cost_texts(RANDOM_COST_SEED, RANDOM_COST_COUNT, small_size)
        larges = random_cost_texts(RANDOM_COST_SEED, RANDOM_COST_COUNT, large_size)
        self.assertEqual(len(set(larges)), RANDOM_COST_COUNT)
        slow = []
        with patch.object(privacy, '_WINDOW', 64, create=True):
            for index, (small, large) in enumerate(zip(smalls, larges)):
                if best(large, 1) / max(best(small, 3), floor) > bound:
                    again = best(large, 3) / max(best(small, 5), floor)
                    if again > bound:
                        slow.append((index, round(again), large[len(RANDOM_GATES):][:60]))
        self.assertEqual(slow, [])

    def test_wrapped_curl_argv_and_java_properties_scale_with_document_size(self):
        # One long wrapper list, with and without curl, raw and decoded; items whose
        # brackets could start other lists; and many Java properties.
        samples = {
            'argv_wrapper_chain': (filled("['sudo',", "'-E',", "'curl','-u','fixture:example-value']"), True),
            'argv_wrapper_chain_without_curl': (filled("['sudo',", "'-E',", "'x']"), False),
            'argv_wrapper_bracket_items': (filled("['sudo',", "'[ [ [',", "'x']"), False),
            'argv_wrapper_starts': (filled('', "['sudo','-E',"), False),
            'argv_wrapper_paths': (filled("['", '/', "sudo','curl','-u','fixture:example-value']"), True),
            'argv_json_wrapper_chain': (
                filled('["sudo",', '"-E",', '"curl","-u","fixture:example-value"]'), True),
            'java_properties': (filled('java ', '-Dpassword=fixture '), True),
            'java_property_near_misses': (filled('java ', '-Dfixture=x '), False),
        }
        for name, (sample, redacted) in samples.items():
            with self.subTest(family=name):
                self.assertEqual(_sanitize_text(sample(16384))[1], redacted)
                self._assert_scaling(name, sample)


def compiled_patterns(module):
    """Every compiled regular expression that a module holds: in a name, a dict, a tuple, a list or a set."""
    found, seen = [], set()

    def visit(value, depth=0):
        if isinstance(value, re.Pattern):
            if id(value) not in seen:
                seen.add(id(value))
                found.append(value)
        elif depth < 3 and isinstance(value, dict):
            for item in value.values():
                visit(item, depth + 1)
        elif depth < 3 and isinstance(value, (tuple, list, set, frozenset)):
            for item in value:
                visit(item, depth + 1)

    for value in vars(module).values():
        visit(value)
    return found


def anchored_patterns(module):
    """The patterns of a module that its source only ever applies at a position (`.match`, `.fullmatch`): searched
    for, they would be quadratic by their nature (`(?:[^"\\\\]|\\\\.)*"` fails from every start), so they are read where the
    code reads them."""
    source = inspect.getsource(module)
    anchored = set()
    for name, value in vars(module).items():
        patterns = compiled_patterns(types.SimpleNamespace(**{name: value}))
        if not patterns:
            continue
        mentions = len(re.findall(r'\b%s\b' % re.escape(name), source)) - 1  # the line that defines it
        reads = len(re.findall(r'\b%s\b(?:\[[^\n]*?\])?\.(?:match|fullmatch)\(' % re.escape(name), source))
        if mentions and reads == mentions:
            anchored.update(id(pattern) for pattern in patterns)
    return anchored


def pattern_literals(pattern):
    """The words that a pattern is made of (`timeout`, `sudo`, `mysql`, `Set-Item`, `export`...): what its source holds outside
    escapes, groups, classes and counts."""
    joined = {first + '-' + second
              for found in re.finditer(r'\(\?:([A-Za-z|]+)\)-\(\?:([A-Za-z|]+)\)', pattern.pattern)
              for first in found[1].split('|') for second in found[2].split('|')}  # (?:Set|New)-(?:Item|Content)
    source = re.sub(r'\\.', ' ', pattern.pattern)
    source = re.sub(r'\(\?P<[^>]*>|\(\?P=[^)]*\)|\(\?[a-zA-Z]*[:)]|\(\?<?[=!]', ' ', source)
    source = re.sub(r'\[\^?[^\]]*\]|\{[0-9,]*\}', ' ', source)
    return sorted(joined | set(re.findall(r'[A-Za-z][A-Za-z0-9_-]{2,}', source)))


def collection_words(module):
    """The words of the sets and tuples of strings of a module (the wrappers of a command, the schemes of a header...): a
    word that a rule reads from a set is as much a keyword as one that a pattern holds."""
    found = set()
    for value in vars(module).values():
        if isinstance(value, (frozenset, set, tuple)) and 0 < len(value) <= 200 and all(isinstance(item, str) for item in value):
            found.update(item for item in value if re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{2,}', item))
    return found


SEPARATORS = (';', ' ', '(', '"', '\n')
TAILS = ('', ' -x ', ' a ')


class LiteralGuardTests(unittest.TestCase):
    """T-107 fix8: the quadratic growth that a keyword makes: `;timeout -x` repeated, whose pattern took the next command for its
    own words, was in no text of the guard of the patterns. The words of every pattern are the units here, with the
    separators of a shell, for each pattern and for the whole of `_sanitize_text` and `has_sensitive` (a loop that calls a
    pattern is quadratic with a linear pattern too)."""
    SMALL, MIDDLE, LARGE, BOUND, FLOOR = 512, 2048, 16384, 150, .0005

    def literals(self):
        found = collection_words(privacy)
        for pattern in compiled_patterns(privacy):
            found.update(pattern_literals(pattern))
        return sorted(found)

    def growth_is_linear(self, function, unit, suffix='', prefix=''):
        texts = [(prefix + (unit * (size // len(unit) + 1))[:size] + suffix) for size in (self.SMALL, self.MIDDLE, self.LARGE)]

        def seconds(text):
            started = time.perf_counter()
            try:
                function(text)
            except MemoryError:
                pass
            return time.perf_counter() - started

        small = max(min(seconds(texts[0]) for _ in range(3)), self.FLOOR)
        # Four times the text costs about 4 times as much, or 16 if the cost is quadratic.
        middle = seconds(texts[1])
        if middle / small < 6:
            return True
        large = seconds(texts[2])
        if large / small <= self.BOUND:
            return True

        # Interleave sizes only for suspects. Take minima separately so a delayed small
        # sample cannot hide quadratic work (32 times the text costs 1024 times as much).
        for _ in range(4):
            small = max(min(small, seconds(texts[0])), self.FLOOR)
            middle = min(middle, seconds(texts[1]))
            large = min(large, seconds(texts[2]))
        return middle / small < 6 or large / small <= self.BOUND

    def test_literal_guard_rechecks_spikes_but_rejects_quadratic_work(self):
        elapsed = 0
        spikes = iter([True, True])

        def noisy_linear(text):
            nonlocal elapsed
            elapsed += len(text) / self.SMALL
            if len(text) == self.MIDDLE or (len(text) == self.LARGE and next(spikes, False)):
                elapsed += 200

        def quadratic(text):
            nonlocal elapsed
            elapsed += (len(text) / self.SMALL) ** 2

        with patch.object(time, 'perf_counter', side_effect=lambda: elapsed):
            self.assertTrue(self.growth_is_linear(noisy_linear, ' sshpass'))
            self.assertFalse(self.growth_is_linear(quadratic, ' sshpass'))

    def test_the_words_of_the_patterns_are_found(self):
        literals = self.literals()
        self.assertGreater(len(literals), 100)
        for word in ('timeout', 'sudo', 'mysql', 'Set-Item', 'nohup', 'password', 'docker', 'machine', 'Digest'):
            self.assertIn(word, literals)

    def test_every_pattern_grows_linearly_on_its_own_words_between_separators(self):
        anchored = anchored_patterns(privacy)
        slow = []
        for pattern in compiled_patterns(privacy):
            here = id(pattern) in anchored
            for word in pattern_literals(pattern):
                for separator in SEPARATORS:
                    for tail in TAILS:
                        def read(text):
                            if here:
                                pattern.match(text, 0)
                            else:
                                for _ in pattern.finditer(text):
                                    pass
                        if not self.growth_is_linear(read, separator + word + tail, ' -pS'):
                            slow.append((pattern.pattern[:60], separator + word + tail))
                            break
                    else:
                        continue
                    break
                else:
                    continue
                break
        self.assertEqual(slow, [])

    def test_sanitize_and_has_sensitive_grow_linearly_on_every_word_of_every_pattern(self):
        slow = []
        with patch.object(privacy, '_WINDOW', 64, create=True):
            for word in self.literals():
                for separator, tail in ((';', ' -x'), (' ', ''), ('"', ' a'), ('\n', ' -x ')):
                    unit = separator + word + tail
                    for name, function in (('sanitize', _sanitize_text), ('has_sensitive', has_sensitive)):
                        if not self.growth_is_linear(function, unit, ' -pS'):
                            slow.append((name, unit))
            # what a quote, a `$(` or a `${` that does not close does after a secret, in a setter and in a command string
            for opener in ('$(', '${', '"', "'", '`', '\\', '$(echo ', '\\"', "'\\''"):
                for prefix in ('password="x"', 'export A_TOKEN=x', 'bash -c "mysql -p', "sh -c 'mysql -u r -p", 'Set-Item -Path Env:A_TOKEN -Value ',
                               'set -x A_TOKEN '):
                    for name, function in (('sanitize', _sanitize_text), ('has_sensitive', has_sensitive)):
                        if not self.growth_is_linear(function, opener, '', prefix):
                            slow.append((name, prefix + opener))
        self.assertEqual(slow, [])


class PatternGuardTests(unittest.TestCase):
    """T-107 fix7: no regular expression of privacy.py may backtrack over a run (CWE-1333). Three fixes in a row each added
    a quadratic search through a pattern; this reads every pattern, not the rules that someone thought of."""

    UNITS = (' ', '\t', 'a', '"', "'", '\\', '`', '=', ':', '$(', '<a ', '\n', ' \t', 'a ', 'a=', '="', ',', ';', '|', '-',
             '<', '>', '(', '[', '{', '/', '.', '\u00a0', '\r\n', '</a>', '${', '\\"')
    PREFIXES = ('', 'password=', 'Set-Item Env:API_TOKEN ', 'set -x API_TOKEN ', 'mysql ')
    SMALL, MIDDLE, LARGE, BOUND, FLOOR, SLOW = 2048, 8192, 32768, 64, .0005, .05

    @staticmethod
    def seconds(pattern, text, samples, anchored=False, position=0):
        times = []
        for _ in range(samples):
            started = time.perf_counter()
            if anchored:
                pattern.match(text, position)
            else:
                for _ in pattern.finditer(text):
                    pass
            times.append(time.perf_counter() - started)
        return min(times)

    def test_the_module_holds_patterns_and_they_are_found_by_introspection(self):
        patterns = compiled_patterns(privacy)
        self.assertGreater(len(patterns), 100)
        self.assertIn(privacy._FIELD_END, patterns)
        self.assertIn(privacy._QUOTE_STOPS['qc'], patterns)

    def test_every_pattern_grows_linearly_on_runs_of_one_unit_with_sixteen_times_the_text(self):
        patterns, anchored = compiled_patterns(privacy), anchored_patterns(privacy)
        self.assertGreater(len(anchored), 5)
        slow = []
        for pattern in patterns:
            here = id(pattern) in anchored
            for prefix in self.PREFIXES:
                for unit in self.UNITS:
                    texts = [(prefix + unit * size)[:size] for size in (self.SMALL, self.MIDDLE, self.LARGE)]
                    start = len(prefix) if here else 0
                    small = max(self.seconds(pattern, texts[0], 3, here, start), self.FLOOR)
                    # Four times the text costs about 4 times as much, or 16 times if the cost is quadratic: only what
                    # grows faster than 10 is measured at 16 times the text.
                    if self.seconds(pattern, texts[1], 1, here, start) / small < 10:
                        continue
                    if self.seconds(pattern, texts[2], 1, here, start) / small > self.BOUND:
                        slow.append((pattern.pattern[:70], prefix, unit))
                        break
                else:
                    continue
                break
        self.assertEqual(slow, [])


class ShellWordPropertyTests(unittest.TestCase):
    """T-107 fix12: the value of a password is a whole shell word. A secret split in 2 or 3 pieces that the shell glues (an
    escaped blank or tab, empty quotes, quoted pieces next to each other, `$(...)`, `${...}`) is placed in each command and
    setter of the corpus, bare and inside the quotes of a `bash -c`, `sh -c`, `ssh db`, `docker exec ... sh -c` or a backtick,
    with a prefix and a suffix drawn with a fixed seed. No piece of 4 or more characters may be left in the output, and the
    output is the same on a second pass. The declared limits are the two that `variants` skips (a Dockerfile instruction
    inside a string, PowerShell and a backslash): nothing else is allowed. Besides, the oracle of `5e49eab`
    (shell_word_oracle.py) lists the variants that version redacted: the code under test may not leave a piece of any of them,
    declared limits included."""

    SEED = 20261218
    JOINERS = {
        'escaped blank': lambda ps: '\\ '.join(ps), 'escaped tab': lambda ps: '\\\t'.join(ps),
        'empty dq': lambda ps: '""'.join(ps), 'empty sq': lambda ps: "''".join(ps),
        'dq then sq': lambda ps: ''.join(['"%s"' % ps[0]] + ["'%s'" % p for p in ps[1:]]),
        'sq then dq': lambda ps: ''.join(["'%s'" % ps[0]] + ['"%s"' % p for p in ps[1:]]),
        'sq sq': lambda ps: ''.join("'%s'" % p for p in ps), 'dq dq': lambda ps: ''.join('"%s"' % p for p in ps),
        'subst': lambda ps: ''.join(['$(echo %s)' % ps[0]] + ps[1:]), 'param': lambda ps: '${X}'.join(ps),
        'one dq': lambda ps: '"%s"' % ' '.join(ps), 'one sq': lambda ps: "'%s'" % ' '.join(ps),
        'plain+dq': lambda ps: ps[0] + ''.join('"%s"' % p for p in ps[1:]),
        'plain+sq': lambda ps: ps[0] + ''.join("'%s'" % p for p in ps[1:]), 'plain': lambda ps: ''.join(ps),
        # what the parser does not know where it ends (fix 13): the value goes to the end of the line, never short of it
        'unclosed dq': lambda ps: '"' + ' '.join(ps), 'unclosed sq': lambda ps: "'" + ' '.join(ps),
        'plain then dq': lambda ps: ps[0] + '"' + ''.join(ps[1:]), 'plain then sq': lambda ps: ps[0] + "'" + ''.join(ps[1:]),
        'unclosed subst': lambda ps: '$(echo ' + ' '.join(ps), 'unclosed param': lambda ps: ps[0] + '${X' + ''.join(ps[1:]),
        'trailing escape': lambda ps: ''.join(ps) + '\\',
        'dq then unclosed sq': lambda ps: '"%s"' % ps[0] + "'" + ''.join(ps[1:]),
    }
    OUTER = ('', '"', "'", '`', '``', '```')  # the last two are code spans of 2 and 3 backticks (CommonMark)
    WRAPS = ('', 'bash -c ', 'sh -c ', 'ssh db ', 'docker exec db sh -c ', 'echo ')
    MYSQL = ('mysql -p{w}', 'mysql -u root -p{w}', 'mysql -p{w} app', 'mysql -h db -p{w} -e x', 'mysqldump -u r -p{w} db > d.sql')
    SETTERS = {
        'export': 'export API_TOKEN={w}', 'set -x': 'set -x API_TOKEN {w}', 'ENV': 'ENV API_TOKEN {w}',
        'Set-Item': 'Set-Item -Path Env:API_TOKEN -Value {w}', '--password': 'tool --password={w}',
        'PGPASSWORD': 'PGPASSWORD={w} psql', 'Authorization': 'Authorization: Bearer {w}', 'assignment': 'password={w}',
    }
    PREFIXES = ('', 'cd /tmp; ', 'echo start\n', 'x=1 && ')
    SUFFIXES = ('', ' && echo done', '\nnext line', ' # note')
    ALPHABET = 'QWERTYUPASDFGHJKLZXCVBNMqwertyupasdfghjkzxcvbnm23456789'

    def variants(self, declared=False):
        """The variants; with `declared`, also the ones that the declared limits skip (the oracle reads them all)."""
        generator = random.Random(self.SEED)
        for count in (2, 3):
            for joiner_name, joiner in self.JOINERS.items():
                for outer in self.OUTER:
                    for wrap in self.WRAPS:
                        pieces = [''.join(generator.choice(self.ALPHABET) for _ in range(generator.randint(4, 7))) for _ in range(count)]
                        word = joiner(pieces)
                        if wrap and not outer:
                            continue  # `bash -c mysql ...` is not a command string
                        context = (generator.choice(self.PREFIXES), generator.choice(self.SUFFIXES))
                        for body in self.MYSQL if outer not in ('``', '```') else ():  # declared (4): mysql in a span of 2 or 3 ticks
                            yield ('mysql', joiner_name, outer, wrap), pieces, context[0] + wrap + outer + body.format(w=word) + outer + context[1]
                        for name, setter in self.SETTERS.items():
                            if wrap and not outer:
                                continue
                            if outer[:1] == '`' and wrap:
                                continue  # a code span is not the argument of a command
                            if name == 'ENV' and (outer or wrap or context[0] not in ('', 'echo start\n')) and not declared:
                                continue  # declared (2): a Dockerfile instruction starts a line, it is not part of a command string
                            if name == 'Set-Item' and joiner_name in ('escaped blank', 'escaped tab') and not declared:
                                continue  # declared (3): a backslash does not escape in PowerShell
                            yield (name, joiner_name, outer, wrap), pieces, context[0] + wrap + outer + setter.format(w=word) + outer + context[1]

    def test_no_piece_of_a_secret_that_the_shell_glues_is_left(self):
        count, leaks, unstable = 0, [], []
        for key, pieces, text in self.variants():
            count += 1
            try:
                output = _sanitize_text(text)[0]
            except MemoryError:
                continue  # a refusal leaves nothing
            if any(piece in output for piece in pieces):
                leaks.append((key, text, output))
            elif output != _sanitize_text(output)[0]:
                unstable.append((text, output))
        self.assertGreater(count, 5000)
        self.assertEqual(leaks[:5], [])
        self.assertEqual(unstable[:5], [])

    def test_the_code_redacts_every_variant_that_5e49eab_redacted(self):
        oracle = set((Path(__file__).parent / 'shell_word_oracle.txt').read_text(encoding='utf-8').split())
        self.assertGreater(len(oracle), 6000)
        regressions, seen = [], 0
        for key, pieces, text in self.variants(declared=True):
            if hashlib.sha1(text.encode('utf-8')).hexdigest()[:10] not in oracle:
                continue
            seen += 1
            try:
                output = _sanitize_text(text)[0]
            except MemoryError:
                continue
            if any(piece in output for piece in pieces):
                regressions.append((key, text, output))
        self.assertEqual(seen, len(oracle))
        self.assertEqual(regressions[:5], [])

    def test_the_word_pasted_after_the_closing_quote_is_redacted_with_what_the_quote_closes(self):
        # `bash -c "mysql -p"Qx7a Wv8b""`: 5e49eab took `"Qx7a Wv8b"` for a quoted password, and so does this
        for text in ('bash -c "mysql -p"Qx7a Wv8b""', "sh -c 'mysql -p'Qx7a Wv8b''"):
            output = _sanitize_text(text)[0]
            self.assertNotIn('Qx7a', output)
            self.assertNotIn('Wv8b', output)

    def test_a_markdown_note_keeps_its_text_after_the_closing_quote(self):
        for text in ('`mysql -pS`"keep me visible"', 'say "set -x DB_PASS S3cr3tX" and "keep this text"', '"mysql -p" and "x"'):
            output = _sanitize_text(text)[0]
            self.assertNotIn('S3cr3tX', output)
            for kept in ('keep me visible', 'keep this text', 'and "x"'):
                if kept in text:
                    self.assertIn(kept, output)


class PunctuationJoinTests(unittest.TestCase):
    """T-107 fix16: a word of a list of `set`, `setx` or `ENV` ends where the first word of the list ends (and where `NAME=` ends), in the
    three paths (the first word, the run of plain words, `KEY=value`). Two secret pieces joined by each printable ASCII character that is
    not a letter or a digit, and by some Unicode (a no-break space, a line separator, an ideographic space, a zero-width space, an
    accented letter), at each of the three positions, in each setter and inside each quote or backtick: no piece may survive.
    The declared limits, each with the shell that justifies it:
      - `;` and `&` end a command in the shell: `set -x K a;b` is the setter and then the command `b` (the same as `5e49eab`); not in `ENV`.
      - for `export` only the first word is a value (the next words are names, not values), and `, ) } ]` end an assignment value in
        structured text (`{"k": a}`, `(k=a)`), the generic end of every version.
      - `ENV` is a Dockerfile instruction: inside a quote it is text, and the only way it is read is bare. It is not shell: `;` and `&` do
        not end its words (fix 17)."""

    PUNCTUATION = tuple('|%#!~@&*+,./:;<=>?[]^{}-_()$') + ('\u00e9', '\u00b7', '\u00a0', '\u2028', '\u3000', '\u200b')
    SETTERS = ('set -x API_TOKEN {w}', 'set -gx API_TOKEN {w}', 'setx API_TOKEN {w}', 'ENV API_TOKEN {w}', 'export API_TOKEN={w}')
    OUTER = ('', '"', "'", '`', '``')
    POSITIONS = {'first': '{p}', 'run word': 'a {p}', 'KEY=': 'a K={p}'}
    A, B = 'Qx7a', 'Wv8b'

    def declared(self, char, setter, outer, position):
        if char in ';&' and setter.split()[0] in ('set', 'setx'):
            return True
        if setter.startswith('export') and (position != 'first' or char in ';&,)}]'):
            return True
        return setter.startswith('ENV') and bool(outer)

    def test_no_piece_survives_whatever_joins_two_pieces(self):
        leaks, count = [], 0
        for char in self.PUNCTUATION:
            for outer in self.OUTER:
                for setter in self.SETTERS:
                    for position, shape in self.POSITIONS.items():
                        if self.declared(char, setter, outer, position):
                            continue
                        word = shape.format(p=self.A + char + self.B)
                        text = outer + setter.format(w=word) + outer
                        count += 1
                        try:
                            output = _sanitize_text(text)[0]
                        except MemoryError:
                            continue
                        if self.A in output or self.B in output:
                            leaks.append((text, output))
                        elif _sanitize_text(output)[0] != output:
                            leaks.append((text, output, 'second pass'))
        self.assertGreater(count, 1000)
        self.assertEqual(leaks[:5], [])

    def test_the_words_of_a_span_of_two_or_three_backticks_do_not_eat_its_closer(self):
        for ticks in ('``', '```'):
            text = ticks + 'set -x API_TOKEN Qx7a` Wv8b' + ticks + ' Kj9c'
            output = _sanitize_text(text)[0]
            self.assertEqual(output, ticks + 'set -x API_TOKEN [REDACTADO] [REDACTADO]' + ticks + ' Kj9c')
            self.assertEqual(_sanitize_text(output)[0], output)

    def test_a_value_that_starts_with_a_backtick_in_a_span_is_redacted_whole(self):
        for text, expected in (('` password=`Qx7a`Wv8b `', '` password=[REDACTADO] `'), ('`password=`Qx7a`Wv8b`', '`password=[REDACTADO]`'),
                               ('a `password=`Qx7a`Wv8b` b', 'a `password=[REDACTADO]` b')):
            self.assertEqual(_sanitize_text(text)[0], expected)


class PublicBorderTests(unittest.TestCase):
    """T-107 fix16: no exception that nobody foresaw leaves a public function of privacy.py. A common border (`_fail_closed`) answers it
    with the closed failure of its path: the 422 for a payload, `True` for a predicate, the marker for a line of log. And the log
    formatter never emits the original text, not even when the redaction itself fails (`logging.handleError` prints the raw record)."""

    MEASUREMENT = {'work_units'}  # the calibration of the cost reads it; no text of a request goes through it
    SEED = 20261219
    SPECIAL = '\\\'"`$(){}[]=:;|&# \t\n<>-,.%'
    PIECES = ('mysql -p', 'mysqldump -u root -p', 'set -x API_TOKEN ', 'setx ', 'ENV API_TOKEN ', 'export API_TOKEN=', 'password=', 'token: ',
              'Set-Item -Path Env:API_TOKEN -Value ', 'Authorization: Bearer ', '--password=', 'bash -c ', '$(echo ', '${X', 'a:b:c:d:e',
              '{"password": "', '[', '<token>', '</token>', '<<EOF\n', '```', '``', '`', '"', "'", '\\', '\\ ', 'Qx7a', 'Wv8b')

    def texts(self, count):
        generator = random.Random(self.SEED)
        for _ in range(count):
            text = ''.join(generator.choice(self.PIECES) if generator.random() < .6 else generator.choice(self.SPECIAL)
                           for _ in range(generator.randint(1, 14)))
            yield text
            for index, char in enumerate(text):
                if char in self.SPECIAL:
                    yield text[:index + 1]  # cut right after each special character

    def test_every_public_function_wears_the_border(self):
        public = [name for name, member in vars(privacy).items()
                  if inspect.isfunction(member) and member.__module__ == privacy.__name__ and not name.startswith('_')]
        self.assertIn('sanitize_payload', public)
        self.assertEqual([name for name in public if name not in self.MEASUREMENT and not hasattr(getattr(privacy, name), 'fail_closed')], [])
        for name in ('_entropy_member', '_secret_member'):  # the ones that other modules import
            self.assertTrue(hasattr(getattr(privacy, name), 'fail_closed'), name)

    def test_a_trailing_escape_after_a_mysql_password_flag_does_not_raise(self):
        for text in ('"mysql -p\\', "'mysql -p\\", '`mysql -p\\', 'mysql -p\\', '"mysqldump -u r -p\\'):
            _sanitize_text(text)  # an IndexError here was caught by nobody
            self.assertNotIn('Qx7a', _sanitize_text(text + 'Qx7a')[0])

    def test_an_unforeseen_exception_is_a_closed_failure_in_each_public_function(self):
        with patch.object(privacy, '_scan_text', side_effect=IndexError('boom Qx7a')), patch.object(privacy, '_sanitize_text', side_effect=IndexError('boom Qx7a')):
            before = privacy.UNEXPECTED_ERRORS
            with self.assertRaises(MemoryError) as raised:
                sanitize_payload({'content': 'x'})
            self.assertEqual((raised.exception.status, raised.exception.code), (422, 'invalid_capture_text'))
            self.assertNotIn('Qx7a', str(raised.exception))
            self.assertIs(has_sensitive({'content': 'x'}), True)
            self.assertEqual(privacy.redact_log('line Qx7a'), privacy.REDACTED)
            self.assertGreater(privacy.UNEXPECTED_ERRORS, before)

    def test_the_domain_refusals_go_through_the_border_untouched(self):
        with patch.object(privacy, '_sanitize_text', side_effect=MemoryError('redaction_budget_exceeded', 'x', 422)):
            with self.assertRaises(MemoryError) as raised:
                sanitize_payload({'content': 'x'})
            self.assertEqual(raised.exception.code, 'redaction_budget_exceeded')

    def test_fuzz_of_the_public_functions_gives_a_result_or_a_closed_failure(self):
        count, escaped = 0, []
        for text in self.texts(400):
            count += 1
            try:
                _sanitize_text(text)  # the inside: only a result or the 422 of a domain refusal, never an unforeseen exception
            except MemoryError:
                pass
            except Exception as error:
                escaped.append((text, type(error).__name__))
            for call in (lambda: sanitize_payload({'content': text, 'meta': [text, {'k': text}]}), lambda: has_sensitive(text),
                         lambda: privacy.redact_log(text), lambda: privacy.strip_private(text), lambda: privacy.secret_name(text)):
                try:
                    call()
                except MemoryError:
                    pass
        self.assertGreater(count, 1500)
        self.assertEqual(escaped[:5], [])

    def test_the_log_formatter_never_prints_the_original_text_when_the_redaction_fails(self):
        import io
        import logging
        from memory_platform.observability import JsonFormatter
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(JsonFormatter())
        logger = logging.Logger('foreign.unit')
        logger.addHandler(handler)
        stderr = io.StringIO()
        with patch('memory_platform.observability.redact_log', side_effect=IndexError('Qx7a')), patch.object(sys, 'stderr', stderr):
            logger.warning('connect password=Qx7aWv8bKj9c failed')
        self.assertNotIn('Qx7a', stderr.getvalue())
        self.assertNotIn('Qx7a', stream.getvalue())
        lines = stream.getvalue().splitlines()
        self.assertTrue(lines)
        for line in lines:  # the record, and the trace that the formatter leaves of its own failure (its type, no text)
            self.assertEqual(json.loads(line)['msg'], '[REDACTADO]')
        self.assertNotIn('boom', stream.getvalue())


class PositionEquivalenceTests(unittest.TestCase):
    """T-107 fix17: where a value that is a shell word ends does not depend on the position of the word. The same secret, joined by each
    form of ShellWordPropertyTests and by each sign of PunctuationJoinTests, is put in each position (the first word of `set`, the second,
    the last of a list, `NAME=` inside the list, `setx`, `export`, the `-p` of mysql, the `-Value` of Set-Item, a plain `password=`), bare
    and inside a string of `"` or `'` with a word glued after its closing quote (`fish -c "set -x K a Qx7a"Wv8b`). All of them redact the
    same: no piece survives, in any position. The path of the first word, the one of the words after it (also in runs) and `NAME=` share
    `_word_limit` and `_shell_word_end`; a position that does its own end is a hole that this test finds.
    Declared limits, each with its justification:
      - a backtick span is Markdown, not shell: what is glued after its closing is text and stays (`mysql -pS` + backtick + `"keep"`);
      - a joiner that holds the quote of the string closes the string (in the shell the rest is another word): not read as a command inside;
      - a backslash at the end escapes the closing quote of the string: it does not close;
      - PowerShell does not escape a blank with a backslash (`Set-Item -Value a\\ b`);
      - mysql: a bare `(`, `<` and `>` end a word in the shell, and a Unicode blank separates the arguments of a mysql command (it is prose around it)."""

    POSITIONS = {
        'first': 'set -x API_TOKEN {w}', 'second': 'set -x API_TOKEN a {w}', 'last': 'set -x API_TOKEN a b c {w}', 'KEY=': 'set -x API_TOKEN a K={w}',
        'setx': 'setx API_TOKEN a {w}', 'export': 'export API_TOKEN={w}', 'mysql': 'mysql -u r -p{w}',
        'Set-Item': 'Set-Item -Path Env:API_TOKEN -Value {w}', 'assign': 'password={w}',
    }
    A, B, TAIL = 'Qx7a', 'Zk3m', 'Wv8b'

    def declared(self, joiner, word, outer, position):
        if outer and (outer in word or joiner == 'trailing escape'):
            return True
        return position == 'Set-Item' and joiner in ('escaped blank', 'escaped tab')

    def test_the_same_secret_is_redacted_in_every_position(self):
        leaks, count = [], 0
        for joiner, join in ShellWordPropertyTests.JOINERS.items():
            word = join([self.A, self.B])
            for outer in ('', '"', "'"):
                for tail in ('', self.TAIL) if outer else ('',):
                    for position, shape in self.POSITIONS.items():
                        if self.declared(joiner, word, outer, position):
                            continue
                        text = outer + shape.format(w=word) + outer + tail
                        count += 1
                        try:
                            output = _sanitize_text(text)[0]
                        except MemoryError:
                            continue
                        left = [piece for piece in (self.A, self.B, self.TAIL) if piece in output]
                        if left:
                            leaks.append((position, joiner, text, output))
        self.assertGreater(count, 600)
        self.assertEqual(leaks[:5], [])

    def test_a_sign_that_joins_two_pieces_is_the_same_in_every_position(self):
        leaks, count = [], 0
        for char in PunctuationJoinTests.PUNCTUATION:
            for outer in ('', '"', "'"):
                for position, shape in self.POSITIONS.items():
                    word = self.A + char + self.B
                    declared = ((char in ';&' and position in ('first', 'second', 'last', 'KEY=', 'setx'))
                                or (position in ('export', 'assign', 'mysql', 'Set-Item') and char in ';&,)}]|')
                                or (position == 'mysql' and (char in '<>(' or char in privacy._MYSQL_BLANKS))
                                or (position == 'Set-Item' and char in '()'))
                    if declared:
                        continue
                    text = outer + shape.format(w=word) + outer
                    count += 1
                    try:
                        output = _sanitize_text(text)[0]
                    except MemoryError:
                        continue
                    if self.A in output or self.B in output:
                        leaks.append((position, char, text, output))
        self.assertGreater(count, 700)
        self.assertEqual(leaks[:8], [])

    def test_the_word_glued_after_the_closing_quote_of_the_list_is_part_of_the_last_word(self):
        for text in ('fish -c "set -x API_TOKEN a Qx7a"Wv8b', "fish -c 'set -x API_TOKEN a Qx7a'Wv8b",
                     'fish -c "set -x API_TOKEN a K=Qx7a"Wv8b', 'fish -c "set -x API_TOKEN a b c Qx7a"Wv8b'):
            output = _sanitize_text(text)[0]
            self.assertNotIn('Qx7a', output)
            self.assertNotIn('Wv8b', output)
        # a closing quote that nothing is glued to ends the word, and the text after it stays
        self.assertEqual(_sanitize_text('say "set -x API_TOKEN a Qx7a" and more')[0], 'say "set -x API_TOKEN [REDACTADO] [REDACTADO]" and more')


class LineContextTests(unittest.TestCase):
    """T-107 fix17: the end of a value depends on what it is in, not only on the characters. `ENV` of a Dockerfile is not shell (`;` and `&`
    do not end it); the first thing on a line (.env, ini, `ENV KEY=VALUE`, YAML) is not inline structured text (`,` does not end it)."""

    def test_dockerfile_env_is_not_shell(self):
        for text, expected in (('ENV API_TOKEN Qx7a;Wv8b', 'ENV API_TOKEN [REDACTADO]'), ('ENV API_TOKEN Qx7a&Wv8b', 'ENV API_TOKEN [REDACTADO]'),
                               ('ENV API_TOKEN a Qx7a;Wv8b', 'ENV API_TOKEN [REDACTADO] [REDACTADO]'),
                               ('ENV API_TOKEN Qx7a;Wv8b\nRUN echo hi', 'ENV API_TOKEN [REDACTADO]\nRUN echo hi'),
                               ('ENV API_TOKEN=Qx7a;Wv8b B=2', 'ENV API_TOKEN=[REDACTADO] B=2')):
            self.assertEqual(_sanitize_text(text)[0], expected)

    def test_the_first_assignment_of_a_line_is_a_dotenv_value(self):
        for text, expected in (('API_TOKEN=Qx7a,Wv8b', 'API_TOKEN=[REDACTADO]'), ('export API_TOKEN=Qx7a,Wv8b x', 'export API_TOKEN=[REDACTADO] x'),
                               ('first\n  API_TOKEN=Qx7a;Wv8b\nnext', 'first\n  API_TOKEN=[REDACTADO]\nnext'),
                               ('password=abc, then restart', 'password=[REDACTADO], then restart'),
                               ('password=abc;user=bob', 'password=[REDACTADO];user=bob')):
            self.assertEqual(_sanitize_text(text)[0], expected)
        # inline (a JSON, an argument list, the middle of a line) the delimiters still end it
        self.assertEqual(_sanitize_text('{"a": 1, password=Qx7a,Wv8b}')[0], '{"a": 1, password=[REDACTADO],Wv8b}')
        self.assertEqual(_sanitize_text('x token=Qx7a)password="Kj9c"')[0], 'x token=[REDACTADO])password="[REDACTADO]"')

    def test_a_yaml_plain_value_goes_through_semicolon_and_ampersand(self):
        self.assertEqual(_sanitize_text('password: Qx7a;Wv8b')[0], 'password: [REDACTADO]')
        self.assertEqual(_sanitize_text('  - password: Qx7a&Wv8b # keep')[0], '  - password: [REDACTADO] # keep')

    def test_a_value_glued_to_the_closing_of_an_empty_name_is_redacted_whatever_its_first_character(self):
        # fix 18: only a blank or a closer after the run means no value. A value that starts with a sign is a value.
        for lead in ('/', '-', '_', '+', '$', '@', '#', '%', '~', '*', '=', '^', '|', '\\', '<'):
            for text in ('Use `API_TOKEN=`%saB3xYz9Qx7a in the env' % lead, '`token=`%sQx7aWv8b`' % lead):
                output = _sanitize_text(text)[0]
                self.assertNotIn('Qx7a', output, text)
                self.assertEqual(_sanitize_text(output)[0], output)
        self.assertEqual(_sanitize_text('`password=`Qx7a`Wv8b`')[0], '`password=[REDACTADO]`')


class SignatureErrorsAreNotRefusalsTests(unittest.TestCase):
    """T-107 fix17: the border answers closed what is born inside the analysis, not the bugs of the caller: an argument that does not exist or
    a payload that is not a dict is a TypeError (it is seen and fixed), not a 422 that refunds the quota. And the counters are in /metrics."""

    def test_errors_of_signature_propagate(self):
        with self.assertRaises(TypeError):
            sanitize_payload({}, bogus=1)
        with self.assertRaises(TypeError):
            sanitize_payload(None)
        with self.assertRaises(TypeError):
            has_sensitive()
        with self.assertRaises(TypeError):
            privacy.redact_log('a', 'b')

    def test_the_counters_of_the_redaction_are_served_by_metrics(self):
        from memory_platform import observability
        text = observability.render_metrics().decode('utf-8')
        self.assertIn('kairos_redaction_unexpected_errors_total', text)
        self.assertIn('kairos_redaction_budget_exceeded_total', text)
        before = privacy.UNEXPECTED_ERRORS
        with patch.object(privacy, '_sanitize_text', side_effect=IndexError('x')):
            self.assertIs(has_sensitive({'content': 'x'}), True)
        self.assertEqual(privacy.UNEXPECTED_ERRORS, before + 1)
        self.assertIn('kairos_redaction_unexpected_errors_total %s' % float(before + 1), observability.render_metrics().decode('utf-8'))


def kept_characters(original, output):
    """The indexes of the characters of `original` that `output` keeps: the blocks of three characters or more that the two have in
    common, aligned with difflib (a marker that the redaction writes shares at most a letter or two with what it replaces)."""
    kept = set()
    for block in difflib.SequenceMatcher(None, original, output, autojunk=False).get_matching_blocks():
        if block.size >= 3:
            kept.update(range(block.a, block.a + block.size))
    return kept


class MarkdownOracleTests(unittest.TestCase):
    """T-107 fixes 14 and 15: the redaction does not eat the text of the documents. markdown_oracle.json.gz holds the sections of the
    .md files of the repository (made by shell_word_oracle.py) and what `5e49eab` did to each. Self-contained: it does not read the
    documents (a test image does not have them, and they change). Every character that `5e49eab` kept has to be kept now (the text
    that is kept, not its length: `token=abc def` that becomes two markers grows). Fix 13 read a backtick after a closing quote as a
    piece pasted to the string and a `password="x"` in a code span took the rest of the line, a table row, a paragraph. (The variants
    of ShellWordPropertyTests are the other oracle: not less.)"""

    # The sections that lose text that 5e49eab kept and are right to: digest of the section -> why. A section is skipped (and counted).
    IMPROVEMENTS = {
        # token: [a]b -> [REDACTADO]b before, which a second scan took for a value and changed again: the word glued to the list is
        # part of it now (fix 14). The section of the documentation that shows the case loses the `b`.
        '719b6b1c36': 'a word glued to a redacted list is part of the value',
        # DB_PASS=${X}valor left `}valor` in clear (a placeholder and a word after it): the value is all of it now (fix 7)
        '3b846e5333': 'a placeholder followed by a word is a value',
        # The paragraph of configuration.md that lists the forms that the redaction reads, with its own examples: a line of 14 KB with
        # unclosed quotes (`"<entry key=\\"password\\">valor</entry>"`) that both versions redact at length. The new one reads a quote
        # that does not close to the end of the line (fix 13: the value is never cut short of what is not understood).
        # (It is found by its first words, not by its digest: the paragraph is edited with every rule that is added.)
        'paragraph of configuration.md': 'a line of 14 KB of examples of unclosed strings: read to its end',
        # A name with Markdown format has a value, as the plain name does (`token`: word, **Token**: word): the word after it is hidden.
        **dict.fromkeys((
            '38ff82afbf 7471844b41 5b2be8a3af f710ffdd24 bc4015484f 36944cf0d8 a44e97ff0b 4997157e6d d9830cc7ce '
            'ef7630924d fd7d7e6da5 4aaf3d7abc d1b581c9e4 8c1486fcd1 d4e7113bfe 7374bfe589'
        ).split(), 'the word after a name with Markdown format is its value'),
    }
    PARAGRAPH = '- **Asignaciones y miembros JSON.** Reconocen nombres como'

    def improvement(self, section):
        from memory_platform.tests.shell_word_oracle import digest
        if section.startswith(self.PARAGRAPH):
            return 'paragraph of configuration.md'
        return digest(section) if digest(section) in self.IMPROVEMENTS else None

    def test_no_section_of_the_markdown_of_the_repository_loses_text_that_5e49eab_kept(self):
        from memory_platform.tests.shell_word_oracle import digest
        entries = json.loads(gzip.decompress((Path(__file__).parent / 'markdown_oracle.json.gz').read_bytes()).decode('utf-8'))
        skipped = [entry for entry in entries if self.improvement(entry[0])]
        self.assertEqual(len(skipped), len(self.IMPROVEMENTS))  # every improvement is in the oracle, and none is listed twice
        compared, lost = 0, []
        for entry in entries:
            if self.improvement(entry[0]):
                continue
            compared += 1
            section, before = entry[0], entry[1] if len(entry) == 2 else entry[0]
            try:
                output = _sanitize_text(section)[0]
            except MemoryError:
                output = '[refused]'
            if output == before:
                continue
            if output == '[refused]' or before == '[refused]':
                if output != before:
                    lost.append((digest(section), section[:80], output[:80]))
                continue
            old = kept_characters(section, before)
            new = kept_characters(section, output)
            gone = [index for index in sorted(old - new) if not section[index].isspace()]
            if gone:
                lost.append((digest(section), section[max(0, gone[0] - 30):gone[0] + 30], len(gone)))
        self.assertEqual(compared, len(entries) - len(skipped))
        self.assertGreater(compared, 8000)
        self.assertEqual(lost[:5], [])

    def test_the_kept_characters_are_the_text_that_is_not_in_a_marker(self):
        self.assertEqual(sorted(kept_characters('token=abc def', 'token=[REDACTADO] [REDACTADO]')), [0, 1, 2, 3, 4, 5])
        self.assertEqual(sorted(kept_characters('a password=hunter2 tail text', 'a password=[REDACTADO] tail text')), list(range(11)) + list(range(18, 28)))
        self.assertEqual(sorted(kept_characters('x', '[REDACTADO]')), [])


class BudgetNeverEscapesTests(unittest.TestCase):
    """fix 15: the end of the budget comes out of every public function of privacy.py as the domain error (422), whatever scan it
    happens in. `_WorkExceeded` is a MemoryError with its code: a private exception outside the try of the assignments (a scan of
    tokens, the key of a JSON member) came out of sanitize_payload and the API answered 503, with no refund of the quota."""

    KNOWN = ('redaction_budget_exceeded', 'invalid_capture_text', 'capture_tree_too_large', 'invalid_private_block',
             'invalid_private_key_block', 'invalid_secret_assignment')

    @staticmethod
    def texts():
        fake = 'xghp_' + 'A' * 20 + ' '
        value = 'password=x\n' + "Set-Item '\\u0041:" * (4000 // 17)
        wexc = '{' + json.dumps('a') + ':' + json.dumps(value) + ',' + json.dumps(fake * 101) + ':1}'  # 6.9 KB
        return {'json with a key of tokens': wexc, 'set list': 'set -x API_TOKEN ' + 'a ' * 800, 'quotes': 'password="x"' + '$(' * 400,
                'mysql': 'bash -c "mysql -p' + "'" * 300 + '"', 'plain': 'token=abc def', 'tokens': ('ghp_' + 'A' * 36 + ' ') * 50}

    def calls(self, text):
        payload = {'title': 't', 'content': text, 'tags': [text], 'facts': [{'subject': text}], 'structured': {text: text}}
        return {'_sanitize_text': lambda: _sanitize_text(text), 'sanitize_payload': lambda: sanitize_payload(payload),
                'sanitize_payload keys': lambda: sanitize_payload({'content': 'x', 'structured': {text: 1}}),
                'has_sensitive text': lambda: has_sensitive(text), 'has_sensitive payload': lambda: has_sensitive(payload),
                'redact_log': lambda: privacy.redact_log(text), 'strip_private': lambda: privacy.strip_private(text)}

    def test_only_a_result_or_a_422_of_the_domain_comes_out(self):
        escaped, checked = [], 0
        for name, text in self.texts().items():
            for base in (0, 50, 500, 3000, 12000, 40000, 160000, 600000):
                with patch.object(privacy, '_WORK_FACTOR', 0), patch.object(privacy, '_WORK_BASE', base):
                    for function, call in self.calls(text).items():
                        checked += 1
                        try:
                            call()
                        except MemoryError as error:
                            if error.code not in self.KNOWN or error.status_code != 422:
                                escaped.append((name, base, function, error.code))
                        except Exception as error:  # nothing else may come out
                            escaped.append((name, base, function, type(error).__name__))
        self.assertGreater(checked, 300)
        self.assertEqual(escaped, [])

    def test_the_exhausted_budget_is_the_error_of_the_domain_and_is_counted(self):
        before = privacy.WORK_LIMIT_HITS
        with patch.object(privacy, '_WORK_FACTOR', 0), patch.object(privacy, '_WORK_BASE', 0):
            with self.assertRaises(MemoryError) as caught:
                sanitize_payload({'content': 'token=abc def'})
        self.assertEqual((caught.exception.code, caught.exception.status_code), ('redaction_budget_exceeded', 422))
        self.assertGreater(privacy.WORK_LIMIT_HITS, before)

    def test_the_json_of_the_report_is_accepted_with_the_budget_of_a_text(self):
        # fix 15 (c): 6.9 KB of JSON (a key with 101 tokens, a value with 235 `Set-Item` commands) was accepted before the cost of
        # the turns of the words and is accepted now: 43% of the budget, not the 101% that the turn of 150 units gave it.
        text = self.texts()['json with a key of tokens']
        self.assertTrue(sanitize_payload({'title': 't', 'content': text})[1])


class WorkBudgetTests(unittest.TestCase):
    """T-107 fix9: the loops of a scan count what they read, and a text that costs more than 256 units for each character plus
    20,000 is refused (`redaction_budget_exceeded`, 422): nothing is stored, nothing is left in clear. There is no coarser
    reading to fall back to (it let through what the fine rules redact: CWE-200)."""

    TEXT = 'user=bob\npassword=a"b c\nplain line\nAPI_TOKEN=x y\r\nmysql -pS\nlast'
    LEGIT = ('Deploy notes\nDB_PASS=Hunter2aaa\nSTRIPE_KEY: Hunter2bbb\ndb.example.com:5432:prod:admin:Hunter2ccc\n'
             '<connection>\n  <password>\n    Hunter2ddd\n  </password>\n</connection>\nFetched page follows:\n')

    def tight(self):
        return patch.object(privacy, '_WORK_FACTOR', 0), patch.object(privacy, '_WORK_BASE', 0)

    def test_a_text_over_the_budget_is_refused_with_a_422(self):
        before = privacy.WORK_LIMIT_HITS
        factor, base = self.tight()
        with factor, base, self.assertLogs('memory_platform.privacy', 'WARNING') as logged:
            with self.assertRaises(MemoryError) as caught:
                _sanitize_text(self.TEXT)
        self.assertEqual((caught.exception.code, caught.exception.status_code), ('redaction_budget_exceeded', 422))
        self.assertEqual(privacy.WORK_LIMIT_HITS, before + 1)
        self.assertNotIn('password', ''.join(logged.output))  # the log has no text in it

    def test_has_sensitive_says_yes_to_a_text_over_the_budget_and_does_not_remember_it(self):
        factor, base = self.tight()
        scanned = set()
        with factor, base:
            self.assertTrue(has_sensitive(self.TEXT, scanned=scanned))
            self.assertTrue(has_sensitive({'a': ['plain', self.TEXT]}, scanned=scanned))
        self.assertNotIn(self.TEXT, scanned)
        self.assertFalse(has_sensitive('plain words'))

    def test_a_log_line_over_the_budget_is_hidden_and_a_payload_is_refused(self):
        factor, base = self.tight()
        with factor, base:
            self.assertEqual(privacy.redact_log(self.TEXT), privacy.REDACTED)
            with self.assertRaises(MemoryError) as caught:
                sanitize_payload({'content': self.TEXT})
        self.assertEqual(caught.exception.code, 'redaction_budget_exceeded')

    def test_the_scan_stops_as_soon_as_the_budget_is_over(self):
        spent = []
        real = privacy._spend

        def counting(amount=1):
            spent.append(amount)
            real(amount)

        text = 'password=x ' * 20000
        with patch.object(privacy, '_WORK_FACTOR', 0), patch.object(privacy, '_WORK_BASE', 1000), patch.object(privacy, '_spend', counting):
            with self.assertRaises(MemoryError):
                _sanitize_text(text)
        self.assertLessEqual(sum(spent), 1000 + privacy._WINDOW + 1)  # the last count, at most one window

    def test_the_budget_is_the_texts_and_the_stabilization_shares_it(self):
        # fix 10: each pass had its own, so a text that was accepted cost about three times the budget.
        text = 'password=x\nplain line\n' * 200
        total, real = [0], privacy._spend

        def counting(amount=1):
            total[0] += amount
            real(amount)

        with patch.object(privacy, '_spend', counting):
            _sanitize_text(text)
        first = privacy.work_units(text)
        self.assertGreater(total[0], first)  # the pass over the output costs something too
        with patch.object(privacy, '_WORK_FACTOR', 0), patch.object(privacy, '_WORK_BASE', total[0] - 1):
            with self.assertRaises(MemoryError) as caught:  # the first pass fits in it by itself, the two do not
                _sanitize_text(text)
        self.assertEqual(caught.exception.code, 'redaction_budget_exceeded')
        with patch.object(privacy, '_WORK_FACTOR', 0), patch.object(privacy, '_WORK_BASE', total[0]):
            self.assertTrue(_sanitize_text(text)[1])

    def test_sanitize_payload_opens_one_budget_for_each_string_and_its_passes(self):
        # fix 11: sanitize_payload sets its own scope, so `_scan_text` used to return before it opened a budget and every pass and
        # every JSON string opened one of its own.
        text = 'password=x\nplain line\n' * 200
        nested = json.dumps({'note': text, 'other': 'password=y\nz\n' * 50})
        for content in (text, nested):
            with self.subTest(content=content[:20]):
                total, real = [0], privacy._spend

                def counting(amount=1):
                    total[0] += amount
                    real(amount)

                with patch.object(privacy, '_spend', counting):
                    sanitize_payload({'content': content})
                with patch.object(privacy, '_WORK_FACTOR', 0), patch.object(privacy, '_WORK_BASE', total[0] - 1):
                    with self.assertRaises(MemoryError):
                        sanitize_payload({'content': content})
                with patch.object(privacy, '_WORK_FACTOR', 0), patch.object(privacy, '_WORK_BASE', total[0]):
                    sanitize_payload({'content': content})

    def test_the_ingestion_does_not_scan_again_what_sanitize_payload_produced(self):
        scanned, scanned_keys = set(), {}
        payload = {'title': 't', 'content': 'a\npassword=Hunter2 x\nb', 'facts': []}
        cleaned, changed = sanitize_payload(payload, scanned=scanned, scanned_keys=scanned_keys)
        self.assertTrue(changed)
        calls = []
        real = privacy._sanitize_text
        with patch.object(privacy, '_sanitize_text', lambda *args, **kwargs: calls.append(args[0]) or real(*args, **kwargs)):
            self.assertFalse(has_sensitive(cleaned, scanned=scanned, scanned_keys=scanned_keys))
        self.assertNotIn(cleaned['content'], calls)
        self.assertNotIn('t', calls)
        self.assertNotIn('Hunter2', cleaned['content'])

    def test_the_same_text_ends_the_same_way_every_time(self):
        with patch.object(privacy, '_WORK_FACTOR', 0), patch.object(privacy, '_WORK_BASE', 50):
            for _ in range(2):
                with self.assertRaises(MemoryError):
                    _sanitize_text('set -x API_TOKEN a\n' * 40)

    def test_a_text_that_forces_the_most_work_does_not_make_the_rules_fall_back_to_less(self):
        # fix 9: `Set-Item "':` repeated costs 72 units for each character; at 64 it went over the budget and the coarser reading let
        # DB_PASS, STRIPE_KEY, .pgpass and XML through. Now the budget is 256 and the fine rules read all of it.
        for size in (2048, 8192, 32768):
            with self.subTest(size=size):
                try:
                    output, changed = _sanitize_text(self.LEGIT + ('Set-Item "\':' * (size // 12 + 1))[:size])
                except MemoryError as error:
                    self.assertEqual(error.code, 'redaction_budget_exceeded')  # refused: nothing stored (fail closed)
                    continue
                self.assertTrue(changed)
                for secret in ('aaa', 'bbb', 'ccc', 'ddd'):
                    self.assertNotIn('Hunter2' + secret, output)

    def test_a_text_of_the_corpus_stays_far_from_the_budget(self):
        before = privacy.WORK_LIMIT_HITS
        for text in ('password=x ' * 2000, 'Set-Item Env:API_TOKEN a ' * 500, 'mysql -h a -u b ' * 500, TEXT_WITH_KEYS):
            _sanitize_text(text)
        self.assertEqual(privacy.WORK_LIMIT_HITS, before)

    def test_a_scan_that_has_lost_its_window_goes_over_the_budget(self):
        # The word and the window of fix 5 (a backtick did not escape a quote, nothing stopped a word): every Set-Item reads the
        # line to its end.
        old_word = re.compile(r'''(?:"(?:[^"`\r\n]|`.)*"?|'[^'\r\n]*'?|[^ \t\r\n;&|"'])+''')
        with patch.object(privacy, '_WINDOW', 1 << 30), patch.object(privacy, '_PS_WORD', old_word):
            with self.assertRaises(MemoryError) as caught:
                _sanitize_text('Set-Item `"' * 3000 + ':')
        self.assertEqual(caught.exception.code, 'redaction_budget_exceeded')

    def test_a_mysql_command_inside_the_words_of_another_is_not_read_again(self):
        started = time.perf_counter()
        _sanitize_text('-p\n' + '(mysql -h ' * 20000)
        self.assertLess(time.perf_counter() - started, 3)
        self.assertEqual(_sanitize_text('(mysql -h db -pHunter2)')[0], '(mysql -h db -p[REDACTADO])')

    def test_the_wrappers_of_mysql_are_not_cut_at_ten_words(self):
        for text in ('sudo ' * 12 + 'mysql -pHunter2', 'sudo nice nohup env A=1 time command watch xargs stdbuf setsid mysql -pHunter2'):
            with self.subTest(text=text[:30]):
                self.assertNotIn('Hunter2', _sanitize_text(text)[0])


class FailClosedCallersTests(unittest.TestCase):
    """Every place that scans a text answers a text over the budget with a refusal, never with the text: ingestion and extraction
    (422 `redaction_budget_exceeded`), a published document, the text of agent state, the metadata of auth, the evidence and the
    answers of a corpus, and a log line."""

    TEXT = 'password=a b'

    def tight(self):
        stack = unittest.mock.patch.object(privacy, '_WORK_FACTOR', 0), unittest.mock.patch.object(privacy, '_WORK_BASE', 0)
        for patcher in stack:
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_an_event_payload_and_an_extraction_are_refused_with_the_code(self):
        from memory_platform.store_ingest import _prepare_extract
        self.tight()
        for call in (lambda: sanitize_payload({'content': self.TEXT}),
                     lambda: _prepare_extract({'payload': {'title': 't', 'content': self.TEXT}})):
            with self.assertRaises(MemoryError) as caught:
                call()
            self.assertEqual((caught.exception.code, caught.exception.status_code), ('redaction_budget_exceeded', 422))

    def test_a_document_is_sent_to_review_and_agent_state_and_auth_metadata_are_refused(self):
        from unittest.mock import Mock
        from memory_platform import agent_store, store_auth
        from memory_platform.store_documents import DocumentsMixin
        self.tight()
        with self.assertRaises(MemoryError) as caught:
            DocumentsMixin.publish_document(Mock(), {'id': 'a'}, 'p', {'content': self.TEXT})
        self.assertEqual(caught.exception.code, 'sensitive_source_requires_review')
        with self.assertRaises(MemoryError) as caught:
            agent_store.text(self.TEXT, 'label')
        self.assertEqual(caught.exception.code, 'invalid_agent_input')
        with self.assertRaises(MemoryError) as caught:
            store_auth._require_public_metadata(self.TEXT)
        self.assertEqual(caught.exception.code, 'invalid_request')

    def test_corpus_text_and_log_lines_are_taken_for_sensitive(self):
        from memory_platform import corpus_answers
        self.tight()
        self.assertTrue(corpus_answers._unsafe_text(self.TEXT))
        self.assertEqual(privacy.redact_log(self.TEXT), privacy.REDACTED)


class UnitCoherenceTests(unittest.TestCase):
    """fixes 11 and 13: a unit has to measure real cost, and the test of that is relative, in one process and in one run. The
    time of each family is measured in turns with the time of a reference that is linear and cheap (prose without a word of a
    secret), the least of several rounds each, so that a loaded host moves them together: it passes with 12 busy loops and it
    fails if a weight is halved or quartered. (An absolute bound of 6 us failed 5 times of 5 with 12 busy loops.)"""

    BLOCK = ':\n' + ("Set-Item `''" * 400)[:4000]  # 24 words of a line that fill the window, for each Set-Item of it
    PROSE = 'the quick brown fox jumps over the lazy dog and walks home. ' * 300
    ROUNDS = 6
    # What the budget admits of a family whose cost is all counted work, for each character, in times the time of a character of
    # prose, on a quiet host (the same under 12 busy loops to within 27%): a weight of a half gives twice and one of a quarter four
    # times, so a family is out at 1.7 times its own value (a loaded host moves it 1.5 at most), and none may pass 70. (The extreme one, a list of words of 1 to 3
    # characters, is 50: its words are cheap in units, 85 and 50, and a megabyte of it at the full budget takes 10 s.)
    EXPECTED = {'block': 18, 'set after a quote': 18, 'set after a quote, many words': 24, 'plain set': 50}
    ADMITTED = 70
    TIMES = 1.7

    def families(self):
        for index, (name, make) in enumerate(FIX5_STRESS.items()):
            if index % 2 == 0:
                yield 'stress:' + name, make(16384)
        for index, text in enumerate(random_cost_texts(RANDOM_COST_SEED, RANDOM_COST_COUNT, 16384)):
            if index % 16 == 0:
                yield 'random:%d' % index, text
        for unit in ('Set-Item "\':', 'Set-Item `"', ';timeout -x', 'Set-Item \\"{'):
            yield 'worst:' + unit, (unit * 20000)[:16384]
        # a quote, a $( or a ${ that never closes, after a secret: what a scan reads past each of them, as many times as there are
        yield 'unclosed $( after an assignment', (('password="x"' + '$(' * 2040) * 5)[:16384]
        yield 'unclosed ${ after an assignment', (('password="x"' + '${' * 2040) * 5)[:16384]
        yield 'unclosed $( in mysql', (('bash -c "mysql -p' + '$(' * 2040 + '"\n') * 5)[:16384]
        yield 'unclosed quotes in mysql', (('bash -c "mysql -p' + "'" * 2040 + '"\n') * 5)[:16384]
        yield 'block', self.BLOCK * 4
        # a `set` after a quote on lines of 2000 characters (fix 14: each one read the words of the line again)
        for name, unit in (('set after a quote', '\\"set -x API_TOKEN a '), ('set after a quote, many words', '\\"set -x API_TOKEN a b c d e f g h ')):
            line = (unit * (2000 // len(unit) + 1))[:2000] + '\n'
            yield name, (line * 9)[:16384]
        yield 'plain set', ('set -x API_TOKEN a ' * 1000)[:16384]

    @staticmethod
    def units(text):
        total, real = [0], privacy._spend

        def counting(amount=1):
            total[0] += amount
            real(amount)

        with patch.object(privacy, '_spend', counting):
            try:
                _sanitize_text(text)
            except MemoryError:
                pass
        return total[0] / len(text)

    def rates(self, families, rounds=None):
        """For each family, units for each character and seconds for each character: the least of the rounds, in turns."""
        best = {name: float('inf') for name in families}
        for _ in range(rounds or self.ROUNDS):
            for name, text in families.items():
                started = time.perf_counter()
                try:
                    _sanitize_text(text)
                except MemoryError:
                    pass
                best[name] = min(best[name], time.perf_counter() - started)
        return {name: (self.units(text), best[name] / len(text)) for name, text in families.items()}

    def test_the_long_word_family_is_dense(self):
        self.assertGreater(self.units(self.BLOCK * 4), 100)  # at 150 units a turn it is over the budget, and refused

    def test_the_time_of_every_family_is_in_step_with_its_units_and_the_budget_bounds_it(self):
        families = dict(self.families())
        families['prose'] = self.PROSE
        rates = self.rates(families)
        reference = rates.pop('prose')[1]
        per_unit = {name: seconds / units / reference for name, (units, seconds) in rates.items() if units >= 0.5}
        self.assertGreaterEqual(len(per_unit), 20)
        median = sorted(per_unit.values())[len(per_unit) // 2]
        # A family whose time for each unit is far above the others has work that nobody counts: the first scan of a `$(` that
        # never closes (60 us for each character, 1 unit) was 90 times the median. Seen after the fix: 2.5 to 4.5 times, always
        # a random text, whose cost is mostly what the loops do not count.
        self.assertEqual({name: round(value / median, 1) for name, value in per_unit.items() if value > 8 * median}, {})
        dense = {name: per_unit[name] * privacy._WORK_FACTOR for name in self.EXPECTED}
        self.assertEqual(len(dense), 4)
        self.assertEqual({name: round(value) for name, value in dense.items()
                          if value > self.ADMITTED or value > self.TIMES * self.EXPECTED[name]}, {})

    def test_a_weight_of_a_half_or_a_quarter_is_seen(self):
        # The same measure on the `set` family with every unit weighing a half and a quarter: out of the bound.
        text = dict(self.families())['set after a quote']
        real = privacy._spend
        for divisor in (2, 4):
            weighted = [0]

            def weighed(amount=1, divisor=divisor):
                weighted[0] += amount / divisor  # every unit weighing that, exactly (the integer part would drop the small ones)
                real(max(1, amount // divisor))

            with self.subTest(weight='1/%d' % divisor):
                with patch.object(privacy, '_spend', weighed):
                    try:
                        _sanitize_text(text)
                    except MemoryError:
                        pass  # the text ends in an assignment with a quote that does not close: refused, after the work
                units = weighted[0] / len(text)  # what the budget counts with every unit weighing that
                seconds = {'set': float('inf'), 'prose': float('inf')}
                for _ in range(2 * self.ROUNDS):  # in turns, as `rates`: one after the other, a loaded host moved only one of them
                    for name, value in (('set', text), ('prose', self.PROSE)):
                        seconds[name] = min(seconds[name], self.seconds(value) / len(value))
                admitted = seconds['set'] / units / seconds['prose'] * privacy._WORK_FACTOR
                self.assertGreater(admitted, self.TIMES * self.EXPECTED['set after a quote'])

    @staticmethod
    def seconds(text):
        started = time.perf_counter()
        try:
            _sanitize_text(text)
        except MemoryError:
            pass
        return time.perf_counter() - started


class ScannedCharactersAreChargedTests(unittest.TestCase):
    """fix 13: every primitive that reads ahead charges what it reads, found or not. Each is wrapped here, and the units spent while
    it ran have to cover the characters between where it started and where it left."""

    TEXTS = (
        'password="x"' + '$(' * 400, 'password="x"' + '${' * 400, 'password="x"' + '"' * 400 + "'" * 400,
        'bash -c "mysql -p$(echo ' + 'a' * 300 + '"\nnext', 'bash -c "mysql -p\'' + 'x' * 300, '`mysql -pQx7a"Wv8b` ' * 50,
        'export A_TOKEN="a"$X"b"\'c\'' * 40, 'say "set -x DB_PASS ' + 'w ' * 300 + '" and "text"',
        ('password="x" ' + '\\"' * 50 + "'\\''" * 50 + '\n') * 5, '"mysql -pQx7a""' * 100,
    )

    def test_every_turn_of_a_loop_is_charged_a_step(self):
        # fix 14: a loop that turns over the words of a line charges the characters of each word and a step for each turn. The words
        # are read by `_word_at`: each call is a turn of the loops of the set lists and of Set-Item.
        spent, turns, real, word_at = [0], [0], privacy._spend, privacy._word_at

        def counting(amount=1):
            spent[0] += amount
            real(amount)

        def turning(*args):
            turns[0] += 1
            return word_at(*args)

        texts = ('set -x API_TOKEN ' + 'a ' * 400, 'Set-Item -Path Env:API_TOKEN a b c d e f g h i j k l m n o p q r s t u v w x y z ' * 20,
                 ('\\"set -x API_TOKEN a ' * 80 + '\n') * 5)
        with patch.object(privacy, '_spend', counting), patch.object(privacy, '_word_at', turning):
            for text in texts:
                try:
                    _sanitize_text(text)
                except MemoryError:
                    pass
        self.assertGreater(turns[0], 1000)
        self.assertGreaterEqual(spent[0], privacy._STEP * turns[0])

    def test_a_line_is_read_once_as_a_set_list(self):
        # fix 14: a `set` that is inside the words of a list that was read is not read again: one call for each line, not for each set
        calls, real = [], privacy._set_list_items

        def counting(text, position, *args):
            calls.append(position)
            return real(text, position, *args)

        lines = 10
        text = ('\\"set -x API_TOKEN a ' * 100 + '\n') * lines
        with patch.object(privacy, '_set_list_items', counting):
            try:
                _sanitize_text(text)
            except MemoryError:
                pass
        self.assertLessEqual(len(calls), lines)

    def test_the_units_spent_by_a_primitive_cover_what_it_read(self):
        spent, real = [0], privacy._spend
        short = []

        def counting(amount=1):
            spent[0] += amount
            real(amount)

        def wrap(name, scanned):
            original = getattr(privacy, name)

            def wrapper(*args, **kwargs):
                before = spent[0]
                result = original(*args, **kwargs)
                read = scanned(args, result)
                if spent[0] - before < read:
                    short.append((name, read, spent[0] - before))
                return result
            return wrapper

        patches = [
            patch.object(privacy, '_spend', counting),
            patch.object(privacy, '_shell_word_end', wrap('_shell_word_end', lambda args, result: result - args[1])),
            patch.object(privacy, '_find', wrap('_find', lambda args, result: (result if result >= 0 else min(args[3], len(args[0]))) - args[2])),
            patch.object(privacy, '_line_end', wrap('_line_end', lambda args, result: result - args[1])),
            patch.object(privacy, '_quoted_end', wrap('_quoted_end', lambda args, result: max(result - args[1] - 1, 0))),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        for text in self.TEXTS:
            try:
                _sanitize_text(text)
            except MemoryError:
                pass
        self.assertGreater(spent[0], 1000)
        self.assertEqual(short, [])


class UnitsPerCharacterTests(unittest.TestCase):
    """The work that the loops count, for each character, of the families that the tests use. A turn of a loop costs 150 units
    (fix 14: it is the time of a turn over the time of a unit), so a family of one-character words after a secret name is dense by
    construction: those of the stress families that are not adversarial stay under 95% of the budget (they are accepted), the
    words of the patterns under half of it, and a text that someone builds to be as costly as it can be is accepted or refused
    with `redaction_budget_exceeded`, never anything else."""

    ADVERSARIAL = ('ps_unclosed_backtick',)  # 339 units for each character: refused above 256 and a text of 16 KB is

    def units(self, text):
        total = [0]
        real = privacy._spend

        def counting(amount=1):
            total[0] += amount
            real(amount)

        with patch.object(privacy, '_spend', counting):
            try:
                _sanitize_text(text)
            except MemoryError as error:
                self.assertIn(error.code, ('redaction_budget_exceeded', 'invalid_secret_assignment'))
        return total[0] / max(1, len(text))

    def assert_below(self, name, texts, fraction):
        limit = privacy._WORK_FACTOR * fraction
        for label, text in texts:
            with self.subTest(family=name, text=str(label)[:40]):
                self.assertLessEqual(self.units(text), limit)

    def test_the_stress_families(self):
        self.assert_below('stress', ((name, make(16384)) for name, make in FIX5_STRESS.items() if name not in self.ADVERSARIAL), .95)

    def test_the_random_and_the_worst_known_texts_are_accepted_or_refused_with_the_code_of_the_budget(self):
        for _, text in enumerate(random_cost_texts(RANDOM_COST_SEED, RANDOM_COST_COUNT, 16384)):
            self.units(text)
        units = ('Set-Item "\':', '"a"\'b\'', '"a"\'b\'c"d"\'e\'', 'Set-Item `"', ';timeout -x', "x\"'y:", "'\"", 'password="\'a',
                 "a'\"b:", "$('\"", '`"\'', 'Set-Item \\"{')
        for unit in units:
            self.units((unit * 20000)[:16384])
        for name in self.ADVERSARIAL:
            self.units(FIX5_STRESS[name](16384))

    def test_the_realistic_texts_stay_under_half_of_the_budget(self):
        # fix 15: `set -gx GITHUB_TOKEN` and 30 words of 1 or 2 characters on each line cost 248 units for each character (97% of
        # the budget); lists of `set`, ENV, XML, JSON, logs, YAML, .env and PowerShell are written and pasted all day.
        from memory_platform.tests.measure_redaction import realistic_texts
        texts = realistic_texts()
        self.assertGreaterEqual(len(texts), 15)
        self.assert_below('realistic', texts.items(), .5)

    def test_the_words_of_the_patterns(self):
        words = LiteralGuardTests('test_the_words_of_the_patterns_are_found').literals()
        forms = ((';', ' -x'), (' ', ''), ('"', ' a'), ('\n', ' -x '))
        self.assert_below('words', (((s + w + t), ((s + w + t) * 2048)[:2048]) for w in words for s, t in forms), .5)


TEXT_WITH_KEYS = 'token=abc password: "x y" Authorization: Bearer abcdefghijklmnop\n' * 300


class WindowTests(unittest.TestCase):
    """T-107 fix6: what a search reads from its start stops at the window, and what goes past it is redacted all the same."""

    def redacted(self, text, *secrets):
        output, changed = _sanitize_text(text)
        self.assertTrue(changed)
        for secret in secrets:
            self.assertNotIn(secret, output)
        self.assertEqual(_sanitize_text(output)[0], output)  # the second pass leaves it as it is
        return output

    def test_a_value_longer_than_the_window_is_redacted_whole(self):
        output = self.redacted('token=' + 'A' * 10000 + ' next', 'AAAA')
        self.assertEqual(output, 'token=[REDACTADO] next')

    def test_a_pasted_string_that_does_not_close_is_redacted_up_to_the_field_end_inside_the_window(self):
        output = self.redacted('password=a"' + 'x' * 3000 + ', user=bob', 'xxxx')
        self.assertEqual(output, 'password=[REDACTADO], user=bob')

    def test_a_pasted_string_whose_separator_is_past_the_window_is_redacted_to_the_end_of_the_line(self):
        output = self.redacted('password=a"' + 'w' * 4200 + ',S"\nuser=bob', 'S"', 'wwww')
        self.assertEqual(output, 'password=[REDACTADO]\nuser=bob')

    def test_a_long_run_of_blanks_after_an_unclosed_string_costs_what_a_scan_costs(self):
        for blanks in (' ', ' \t'):
            started = time.perf_counter()
            _sanitize_text('password=a"x' + blanks * 32768 + '\n')
            self.assertLess(time.perf_counter() - started, 2, repr(blanks))

    def test_a_gap_of_blanks_longer_than_the_window_does_not_end_a_command(self):
        self.redacted('Set-Item Env:API_TOKEN' + ' ' * 4200 + 'Hunter2', 'Hunter2')
        self.redacted('set -x API_TOKEN a' + ' ' * 4200 + 'Hunter2', 'Hunter2')

    def test_the_first_word_of_a_set_command_is_all_of_it_with_its_escapes(self):
        for command in ('set -x API_TOKEN', 'set -gx API_TOKEN', 'setx API_TOKEN', 'SET API_TOKEN', 'ENV API_TOKEN'):
            with self.subTest(command=command):
                self.assertEqual(self.redacted(command + ' a\\ Hunter2', 'Hunter2'), command + ' [REDACTADO]')

    def test_mysql_finds_its_password_after_many_options_and_after_a_long_value(self):
        self.redacted('mysql ' + '--opt ' * 11 + '-pHunter2', 'Hunter2')
        self.redacted('mysql -e "' + 'x' * 1030 + '" -pHunter2', 'Hunter2')
        self.redacted('mysql ' + '--opt ' * 2000 + '-pHunter2', 'Hunter2')

    def test_mysql_arguments_past_the_window_redact_every_attached_password_of_the_line(self):
        output = self.redacted('mysql -e "' + 'x' * 5000 + '" ' + 'a ' * 3 + '-pHunter2 next\nmysql docs mention -pedantic', 'Hunter2')
        self.assertTrue(output.endswith('\nmysql docs mention -pedantic'))

    def test_a_powershell_value_longer_than_the_window_takes_the_rest_of_the_line(self):
        output = self.redacted('Set-Item -Path Env:API_TOKEN -Value "' + 'a' * 6000 + '" ; echo ok\nnext', 'aaaa')
        self.assertTrue(output.endswith('\nnext'))

    def test_a_word_of_a_fish_list_longer_than_the_window_does_not_end_the_list(self):
        output = self.redacted('set -x API_TOKEN a ' + 'b' * 5000 + ' hunter2xyz', 'bbbb', 'hunter2xyz')
        self.assertEqual(output, 'set -x API_TOKEN [REDACTADO] [REDACTADO] [REDACTADO]')

    def test_a_command_that_starts_inside_a_word_that_fills_the_window_is_skipped(self):
        started = time.perf_counter()
        try:
            _sanitize_text('Set-Item `"' * 6000 + ':')
        except MemoryError as error:
            self.assertEqual(error.code, 'redaction_budget_exceeded')
        self.assertLess(time.perf_counter() - started, 5)

    def test_the_names_of_one_line_share_the_block_after_it(self):
        for text in ('pwd: > #; ' * 6000, 'pwd: | #; ' * 6000, 'key: > #; ' * 6000, 'key: |2 #; ' * 6000, '&pwd: ' * 10000,
                     '!pwd: ' * 10000, '&pwd:' * 10000, 'pwd:&' * 10000, '&pwd:' * 10000 + ' ', ':pwd: &' * 10000 + '"',
                     'pwd: > # ' * 3000 + '\n' + '  \n' * 20000):
            with self.subTest(text=text[:10]):
                started = time.perf_counter()
                _sanitize_text(text)
                self.assertLess(time.perf_counter() - started, 10)

    def test_the_lines_and_the_properties_that_names_share_are_those_of_each_name(self):
        text = 'a: |\n  b\n  pwd: > # pwd: |2\n    c\n   d\n&x !y&z pwd: &a !b&c  &d\n& ![a] &q'
        for order in (range(len(text)), reversed(range(len(text)))):
            blocks = privacy._YamlBlocks(text, privacy._Finder(privacy._LINE_END_CHARS, text))
            scan, lines = privacy._Scan(text), privacy._YamlLines(text)
            for name in order:
                for start in range(name, len(text)):
                    fresh = privacy._YamlBlocks(text, privacy._Finder(privacy._LINE_END_CHARS, text))
                    self.assertEqual(blocks(name, start), fresh(name, start), (name, start))
                run = privacy._YAML_PROPERTIES.match(text, name)
                self.assertEqual(scan.yaml_properties(name), run and run.end(), name)
                if text[name] in '&!':
                    one = re.compile(r'[&!][^ \t\r\n\f\v,\[\]{}]+[ \t]*').match(text, name)
                    self.assertEqual(lines.property_end(name), one and one.end(), name)

    def test_two_names_with_the_same_block_keep_the_indentation_of_their_own_line(self):
        self.assertEqual(self.redacted('  pwd:\n> # pwd: > # x\n Hunter2\nnext', 'Hunter2'),
                         '  pwd:\n[REDACTADO] # pwd: > # x\n [REDACTADO]\nnext')

    def test_the_names_that_share_a_placeholder_or_a_gap_read_it_once(self):
        for name, make in {
            'a placeholder after the properties': lambda size: '&pwd:' * (size // 10) + ' ${' + 'A' * (size // 2) + '}',
            'a block that is a placeholder': lambda size: 'pwd:|#' * (size // 12) + '\n  ${' + 'A' * (size // 2) + '}',
            'the blanks after the sign of a block': lambda size: '&pwd:' * (size // 10) + ' |' + ' ' * (size // 2) + '\n  changeme',
            'the blanks after a dash': lambda size: '&pwd:' * (size // 10) + ' -' + ' ' * (size // 2) + 'changeme',
            'a placeholder after the properties and a dash': lambda size: '!pwd:' * (size // 10) + ' - ${' + 'A' * (size // 2) + '}',
            'a placeholder in quotes': lambda size: '&pwd:' * (size // 10) + ' "${' + 'A' * (size // 2) + '}"',
        }.items():
            with self.subTest(name=name):
                text = make(120000)
                self.assertEqual(_sanitize_text(text), (text, False))
                started = time.process_time()
                _sanitize_text(text)
                self.assertLess(time.process_time() - started, 4)  # 5 s to 28 s when each name reads it

    def test_the_block_of_another_header_is_not_the_one_before(self):
        self.assertEqual(self.redacted('pwd: |\n  changeme\ntoken: |\n  Hunter2\n', 'Hunter2'), 'pwd: |\n  changeme\ntoken: |\n  [REDACTADO]\n')

    def test_the_window_is_4096(self):
        self.assertEqual(privacy._WINDOW, 4096)
