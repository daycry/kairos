import sys
import time
import unittest

from memory_platform.privacy import _assignments, _sanitize_text
from memory_platform.tests.measure_redaction import CURRENT_COST_SAMPLES, cost_input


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

    def test_sanitizer_scales_with_document_size(self):
        # Windows accounts CPU in coarse ticks. Use a monotonic wall clock
        # there and thread CPU time elsewhere to ignore scheduler preemption.
        clock = time.perf_counter if sys.platform == 'win32' else time.thread_time
        sizes = (65536, 262144)

        def elapsed_per_call(value, repeats):
            started = clock()
            for _ in range(repeats):
                _sanitize_text(value)
            return (clock() - started) / repeats

        for name, sample in CURRENT_COST_SAMPLES.items():
            inputs = [cost_input(sample, size) for size in sizes]
            repeats = [sizes[-1] // size for size in sizes]
            for size, value, count in zip(sizes, inputs, repeats):
                self.assertEqual(len(value), size)
                elapsed_per_call(value, 4 * count)
            ratios = []
            for _ in range(3):
                small, large = (elapsed_per_call(value, count) for value, count in zip(inputs, repeats))
                ratios.append(large / small)
            top_wall = []
            for _ in range(3):
                started = time.perf_counter()
                _sanitize_text(inputs[-1])
                top_wall.append(time.perf_counter() - started)
            with self.subTest(family=name):
                self.assertLessEqual(min(ratios), 8, ratios)
                # Keep the original escape limit if the wider sweep raises CA-27.
                wall_limit = 2.0 if name.startswith('unicode_escapes') else 4.25
                self.assertLess(min(top_wall), wall_limit, top_wall)
