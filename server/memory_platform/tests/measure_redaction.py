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


COST_SIZES = (16384, 32768, 65536, 262144)
COST_TIMEOUT = 5
COST_FILLER = 'fixture content without credentials '
CURRENT_COST_SAMPLES = {
    'private_blocks': 'public < private><private>fixture</private>< / private> visible\n',
    'pem': '-----BEGIN RSA PRIVATE KEY-----\nZml4dHVyZQ==\n-----END RSA PRIVATE KEY-----\n',
    'openai': f'sk-proj-{POSITIVE}{POSITIVE}\n',
    'aws': 'AKIA1234567890ABCDEF\n',
    'provider': f'ghp_{POSITIVE} github_pat_{POSITIVE} AIza{POSITIVE}{POSITIVE} xoxb-{POSITIVE}\n',
    'bearer': f'Authorization: Bearer {POSITIVE}{POSITIVE}\n',
    'bearer_jwt': f'Authorization: Bearer eyJ{POSITIVE}.{POSITIVE}.{POSITIVE}\n',
    'jwt': f'id eyJ{POSITIVE}.{POSITIVE}.{POSITIVE}\n',
    'dsn': 'postgresql://fixture:synthetic@service.invalid/app\n',
    'public_url': 'https://service.invalid/guide-v1/reference.html email@example.invalid\n',
    'nested_url': 'https://service.invalid/?next=amqp://fixture:demo@broker.invalid/app\n',
    'assignment': 'FIXTURE_TOKEN="example-placeholder-value"\nfixture_token=local-value\n',
    'placeholder': 'FIXTURE_TOKEN="example-placeholder-value"\n',
    'escaped_assignment': r'entry {\"APP_\u0054OKEN\":\"fixture\"}' + '\n',
    'structured_text': '{"fixture_token":"synthetic credential","note":"public fixture"}',
    'plain_text': 'Public docs for version 2.1: // alpha-beta; group=users, path=C:\\fixture\\docs\n',
}


def cost_input(sample, size):
    if sample == CURRENT_COST_SAMPLES['structured_text']:
        entry = sample + ','
        count, rest = divmod(size - 1, len(entry))
        return '[' + entry * (count - 1) + sample + ']' + ' ' * rest
    count, rest = divmod(size, len(sample))
    return sample * count + (COST_FILLER * (1 + rest // len(COST_FILLER)))[:rest]


def cost_cases():
    # Direct execution and "python -m" exercise the same implementation.
    if not __package__:
        sys.path.insert(0, str(ROOT / 'server'))
    from memory_platform import privacy

    opaque = POSITIVE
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
    cases = {('current', name): (privacy._sanitize_text, sample)
             for name, sample in CURRENT_COST_SAMPLES.items()}
    for name, (pattern, sample) in candidates_to_time.items():
        assert pattern.search(sample), name
        cases['candidate', name] = (lambda text, regex=pattern: sum(1 for _ in regex.finditer(text)), sample)

    def detect(text):
        return sum(len(value) >= DEFAULT_LENGTH and score >= DEFAULT_THRESHOLD
                   for _, _, value, score in candidates(text))

    assert detect('API_TOKEN=' + opaque) == 1
    cases['candidate', 'entropy'] = (detect, f'path=/srv/fixture/reference API_TOKEN={opaque}\n')
    return cases


def cost_sample(group, name, size):
    rule, sample = cost_cases()[group, name]
    text = cost_input(sample, size)
    rule(text)
    measurements = []
    for _ in range(3):
        started = time.perf_counter()
        rule(text)
        measurements.append(time.perf_counter() - started)
    return {'seconds': statistics.median(measurements), 'worst_seconds': max(measurements)}


def measure_cost():
    sizes = COST_SIZES
    rows, families = [], []
    for group, name in cost_cases():
        points = []
        for size in sizes:
            row = {'group': group, 'pattern': name, 'bytes': size}
            try:
                worker = subprocess.run(
                    [sys.executable, __file__, '--mode', 'cost', '--cost-sample', group, name, str(size)],
                    capture_output=True, check=True, timeout=COST_TIMEOUT,
                )
            except subprocess.TimeoutExpired:
                row['timeout'] = True
            else:
                row.update(json.loads(worker.stdout))
                points.append((math.log(size), math.log(row['seconds'])))
            rows.append(row)
        slope = statistics.linear_regression(*zip(*points)).slope if len(points) == len(sizes) else None
        families.append({'group': group, 'pattern': name, 'slope': slope,
                         'classification': ('timeout' if slope is None
                                             else 'superlinear' if slope > 1.3 else 'at_most_linear')})
    return {'mode': 'cost', 'runtime': 'python', 'version': sys.version.split()[0],
            'maximum_bytes': sizes[-1], 'timeout_seconds': COST_TIMEOUT, 'families': families, 'rows': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=['entropy', 'cost'], required=True)
    parser.add_argument('--corpus', type=Path, default=ROOT / 'docs')
    parser.add_argument('--dataset', type=Path, default=DATASET)
    parser.add_argument('--cost-sample', nargs=3, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.cost_sample:
        group, name, size = args.cost_sample
        print(json.dumps(cost_sample(group, name, int(size))))
        return
    result = measure_cost() if args.mode == 'cost' else measure_entropy(args.corpus.resolve(), args.dataset.resolve())
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    sys.exit(main())
