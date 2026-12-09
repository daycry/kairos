"""Measure conservative redaction candidates without changing the product rules."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import statistics
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[3]
DATASET = Path(__file__).with_name('retrieval_eval') / 'dataset-v1.jsonl'
THRESHOLDS = (3.8, 4.0, 4.2, 4.4, 4.6, 4.7)
MINIMUM_LENGTHS = (16, 24, 28, 32)
CONTEXT = re.compile(r'''(?<![\w.-])(?P<name>[A-Za-z][A-Za-z0-9_]{0,63})["']?[ \t]{0,16}[:=][ \t]{0,16}["']?(?P<value>[^ \t\r\n"'\x60,;<>]+)''')
SECRET_CONTEXT = re.compile(r'(?:^|_)(?:password|passwd|passphrase|secret|token|key|credential)$', re.I)
OPAQUE = re.compile(r'[A-Za-z0-9_-]+={0,2}')
PROTECTED = {
    'sha256': re.compile(r'\b[0-9a-f]{64}\b', re.I),
    'uuid': re.compile(r'\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b', re.I),
    'commit_sha': re.compile(r'\b[0-9a-f]{7,40}\b', re.I),
    'path': re.compile(r'(?<![\w.-])(?:[A-Za-z][A-Za-z0-9+.-]*://|[A-Za-z]:[\\/]|(?:[\w.-]+)?[\\/])[\w./\\%-]+'),
}
REQUIRED = {
    'sha256': 'ad3cbe4deec20b1a2bee5b7792a45e56eff77dc84eaa9b0f725b49fabcc107e7',
    'uuid': '6b2a1c87-5da9-4e15-ab18-e3d704987cc5',
    'commit_sha': '2cb058034901dd9aa0edd3da9c82ecb95534deaa',
    'path': 'server/memory_platform/tests/retrieval_eval/dataset-v1.jsonl',
}
POSITIVE = 'rG7k9Mo4Wq2Xh6Ts8Zb3Jf5Ln1Pv'
DEFAULT_THRESHOLD = 4.7
DEFAULT_LENGTH = 24


def entropy(value):
    length = len(value)
    return math.log2(length) - sum(count * math.log2(count) for count in Counter(value).values()) / length


def candidates(line):
    for match in CONTEXT.finditer(line):
        if not SECRET_CONTEXT.search(match['name']):
            continue
        value = match['value']
        if not OPAQUE.fullmatch(value) or any(pattern.fullmatch(value) for pattern in PROTECTED.values()):
            continue
        yield match['name'], match.start('value'), value, entropy(value)


def text_files(corpus):
    if corpus.is_relative_to(ROOT) and (ROOT / '.git').exists():
        paths = subprocess.run(['git', 'ls-files', '-z', '--', corpus.relative_to(ROOT).as_posix()],
                               cwd=ROOT, capture_output=True, check=True).stdout
        return [ROOT / Path(filename) for filename in paths.decode('utf-8').split('\0') if filename]
    return sorted(path for path in corpus.rglob('*') if path.is_file() and not path.is_symlink())


def measure_entropy(corpus, dataset):
    context_samples = []
    protected = Counter({kind: 0 for kind in PROTECTED})
    file_count = line_count = corpus_bytes = 0
    for filename in [*text_files(corpus), dataset]:
        raw = filename.read_bytes()
        if b'\0' in raw:
            continue
        try:
            content = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            continue
        file_count += 1
        corpus_bytes += len(raw)
        display = filename.relative_to(ROOT).as_posix() if filename.is_relative_to(ROOT) else filename.name
        for line_number, line in enumerate(content.splitlines(), 1):
            line_count += 1
            protected.update({kind: sum(1 for _ in pattern.finditer(line)) for kind, pattern in PROTECTED.items()})
            for _, offset, token, score in candidates(line):
                # Include source coordinates, never the candidate text.
                context_samples.append((display, line_number, offset, len(token), score))
    checks = {kind: not list(candidates('api_token="' + value + '"')) for kind, value in REQUIRED.items()}
    checks['bare_high_entropy'] = not list(candidates(POSITIVE))
    checks['named_high_entropy'] = any(score >= max(THRESHOLDS) for _, _, _, score in candidates('api_token=' + POSITIVE))
    if not all(checks.values()) or not all(protected.values()):
        raise RuntimeError('The corpus and the controls must exercise the entropy detector and every exemption')
    rows = []
    for threshold in THRESHOLDS:
        for length in MINIMUM_LENGTHS:
            affected = [{'file': source, 'line': line, 'column': offset + 1, 'length': size,
                         'entropy': round(score, 4), 'fragment': '[REDACTED]'}
                        for source, line, offset, size, score in context_samples if size >= length and score >= threshold]
            rows.append({'threshold': threshold, 'minimum_length': length, 'redacted': len(affected),
                         'redactions_per_thousand_lines': round(1000 * len(affected) / line_count, 6), 'affected': affected})
    return {'mode': 'entropy', 'corpus': {'files': file_count, 'lines': line_count, 'bytes': corpus_bytes},
            'protected_occurrences': dict(protected), 'controls': checks, 'rows': rows}


def measure_cost():
    # Direct execution and `python -m` exercise the same implementation.
    if not __package__:
        sys.path.insert(0, str(ROOT / 'server'))
    from memory_platform import privacy
    from memory_platform.config import Settings

    maximum = Settings('measurement').max_body_bytes
    public = 'fixture content without credentials '
    opaque = POSITIVE
    current = {
        'private_blocks': '<private>synthetic fixture</private> ',
        'pem': '-----BEGIN PRIVATE KEY-----\nZml4dHVyZQ==\n-----END PRIVATE KEY-----\n',
        'token_formats': f'sk-proj-{opaque}{opaque} ghp_{opaque} AKIA1234567890ABCDEF ',
        'bearer_and_jwt': f'Bearer eyJ{opaque}.{opaque}.{opaque}\n',
        'dsn': 'postgresql://fixture:synthetic@service.invalid/app\n',
        'assignment': 'FIXTURE_TOKEN="example-placeholder-value"\n',
    }
    candidates_to_time = {
        'assignment_names': (re.compile(r'(?<![\w.-])[A-Za-z][A-Za-z0-9_]{0,63}[ \t]{0,16}[:=][ \t]{0,16}["\x27]?[A-Za-z0-9_-]+'),
                             f'FIXTURE_KEY={opaque}\nFIXTURE_PASS={opaque}\n'),
        'provider_prefixes': (re.compile(r'\b(?:sk_live_|sk_test_|rk_live_|glpat-|hf_|npm_|mp_)[A-Za-z0-9_-]{16,}'),
                              ' '.join(prefix + opaque for prefix in ('sk_live_', 'sk_test_', 'rk_live_', 'glpat-', 'hf_', 'npm_', 'mp_')) + ' '),
        'curl_user': (re.compile(r'\bcurl(?=[ \t])[^\r\n]{0,256}?[ \t](?:-u|--user)(?:[ \t]{1,16}|=)["\x27]?[^\s"\'<>]+'),
                      'curl --silent --user fixture:synthetic https://service.invalid\n'),
        'basic_auth': (re.compile(r'\bAuthorization[ \t]{0,16}:[ \t]{0,16}Basic[ \t]{1,16}[A-Za-z0-9+/]+={0,2}', re.I),
                       'Authorization: Basic Zml4dHVyZTpzeW50aGV0aWM=\n'),
    }
    rows = []

    def time_rule(group, pattern, rule, sample):
        for size in (maximum // 64, maximum // 8, maximum // 2, maximum):
            # Keep complete fixtures at the boundary, with non-matching filler.
            count, rest = divmod(size, len(sample))
            text = sample * count + (public * (1 + rest // len(public)))[:rest]
            measurements = []
            for _ in range(3):
                started = time.perf_counter()
                rule(text)
                measurements.append(time.perf_counter() - started)
            rows.append({'group': group, 'pattern': pattern, 'bytes': size,
                         'seconds': round(statistics.median(measurements), 6),
                         'worst_seconds': round(max(measurements), 6)})

    for name, sample in current.items():
        time_rule('current', name, privacy._sanitize_text, sample)
    for name, (pattern, sample) in candidates_to_time.items():
        assert pattern.search(sample), name
        time_rule('candidate', name, lambda text: sum(1 for _ in pattern.finditer(text)), sample)

    def detect(text):
        return sum(len(value) >= DEFAULT_LENGTH and score >= DEFAULT_THRESHOLD
                   for _, _, value, score in candidates(text))

    assert detect('API_TOKEN=' + opaque) == 1
    time_rule('candidate', 'entropy', detect, f'path=/srv/fixture/reference API_TOKEN={opaque}\n')
    return {'mode': 'cost', 'runtime': 'python', 'version': sys.version.split()[0], 'maximum_bytes': maximum, 'rows': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=['entropy', 'cost'], required=True)
    parser.add_argument('--corpus', type=Path, default=ROOT / 'docs')
    parser.add_argument('--dataset', type=Path, default=DATASET)
    args = parser.parse_args()
    result = measure_cost() if args.mode == 'cost' else measure_entropy(args.corpus.resolve(), args.dataset.resolve())
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    sys.exit(main())
