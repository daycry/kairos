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

    def test_sanitizer_scales_with_document_size(self):
        # Windows accounts CPU in coarse ticks. Batch equal byte volumes there
        # and use a monotonic wall clock. Elsewhere ignore scheduler preemption.
        windows = sys.platform == 'win32'
        clock = time.perf_counter if windows else time.thread_time
        sizes = (16384, 65536, 262144)
        for name, sample in CURRENT_COST_SAMPLES.items():
            inputs = [cost_input(sample, size) for size in sizes]
            for size, value in zip(sizes, inputs):
                self.assertEqual(len(value), size)
                _sanitize_text(value)
            timings = [[], [], []]
            top_wall = []
            for _ in range(3):
                for size, value, durations in zip(sizes, inputs, timings):
                    repeats = sizes[-1] // size if windows else 1
                    wall_started = time.perf_counter()
                    started = clock()
                    for _ in range(repeats):
                        _sanitize_text(value)
                    durations.append((clock() - started) / repeats)
                    if size == sizes[-1]:
                        top_wall.append(time.perf_counter() - wall_started)
            best = [min(durations) for durations in timings]
            with self.subTest(family=name):
                self.assertLessEqual(best[1], 8 * best[0], best)
                self.assertLessEqual(best[2], 8 * best[1], best)
                self.assertLess(min(top_wall), 2.0, top_wall)
