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
COST_TIMEOUT = 30
COST_FILLER = 'fixture content without credentials '


def filled(prefix, unit, suffix=''):
    def build(size):
        length = size - len(prefix) - len(suffix)
        return prefix + (unit * (1 + length // len(unit)))[:length] + suffix
    return build


def json_array(sample, prefix="[", suffix="]"):
    def build(size):
        entry = sample + ','
        count, rest = divmod(size - len(prefix) - len(suffix) + 1, len(entry))
        return prefix + entry * (count - 1) + sample + suffix + ' ' * rest
    return build


def escape_chain_assignment(size):
    count, padding = divmod(size - 2, 6)
    return ' ' * padding + r'\u0041' * count + '=x'


CURRENT_COST_SAMPLES = {
    'unicode_escapes': filled('', r'\u0041'),
    'unicode_escapes_assignment': escape_chain_assignment,
    'private_blocks': 'public < private><private>fixture</private>< / private> visible\n',
    'pem': ''.join(f'-----BEGIN {kind}PRIVATE KEY-----\nfixture\n-----END {kind}PRIVATE KEY-----\n'
                   for kind in ('', 'RSA ', 'EC ', 'DSA ', 'OPENSSH ', 'ENCRYPTED ')),
    'openai': ''.join(f'sk-{kind}{POSITIVE}{POSITIVE}\n' for kind in ('', 'proj-', 'svcacct-')),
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
    'structured_text': json_array('{"fixture_token":"synthetic credential","note":"public fixture"}'),
    'plain_text': 'Public docs for version 2.1: // alpha-beta; group=users, path=C:\\fixture\\docs\n',
}


# Dense near-misses complement the successful current cases above. Long
# single fields cover unbounded quantifiers without reducing them to short
# repeated matches. These families are measured in isolated workers.
TEXT_STRESS = {
    # Orchestrator probes, plus the two Unicode escape probes above.
    'dotted_names': filled('', 'a.'),
    'dsn_colons': filled('x://', ':'),
    'dsn_repeated': filled('', 'a://u:p'),
    'dsn_pairs': filled('x://', 'a:'),
    'userinfo_without_scheme': filled('', 'a:b@'),
    'assignment_chain': filled('', 'token='),
    'pem_missing_end': filled('-----BEGIN PRIVATE KEY-----\n', 'a'),
    'private_unclosed': filled('', '<private>'),
    'backslashes': filled('', '\\'),
    'backslashes_assignment': filled('', '\\', 'password=x'),
    'quote_unclosed': filled('password="', '\\'),
    # Private candidate/tag, PEM end search and scheme/userinfo/host scanning.
    'private_open_spacing': filled('<', ' ', 'private'),
    'private_candidate_near_miss': filled('<', ' ', 'public'),
    'private_close_spacing': filled('<private>< /', '\t', 'private>'),
    'private_tail_spacing': filled('<private', ' ', 'x'),
    'pem_nested_openers': filled('', '-----BEGIN ENCRYPTED PRIVATE KEY-----\n'),
    'dsn_long_scheme': filled('', 'a.+-1', '://user:fixture@host'),
    'dsn_long_host': filled('x://u:p@', 'h'),
    'dsn_host_chain': filled('', 'h://u:p@', 'h'),
    'jwt_dash': filled('', 'eyJ-'),
    # Long token bodies, Bearer whitespace, JWT segments and failed JWT arm.
    'openai_long': filled('sk-svcacct-', 'A'),
    'aws_near_misses': 'AKIA' + 'A' * 15 + ' AKIA' + 'B' * 17 + ' ',
    'provider_long': filled('github_pat_', 'A_'),
    'bearer_spacing': filled('Bearer ', ' \t', POSITIVE),
    'bearer_jwt_fallback': filled('Bearer eyJ', 'A', '.abcdefgh.i'),
    'jwt_long': filled('eyJabcdefgh.', 'A', '.abcdefgh'),
    # Name width, escape and quote arms, safe-prefix boundary and fullmatch.
    'name_width': ('a' * 122 + '_TOKEN=x\n' + 'a' * 123 + '_TOKEN=x\n'
                   + r'entry {\\"APP_\u0054OKEN\\"=x}' + '\n'),
    'name_spacing': filled('FIXTURE_TOKEN', ' ', '=value'),
    'name_quote_run': filled('prefix ', '\\', '"FIXTURE_TOKEN"=value'),
    'name_close_quote_run': filled('prefix "FIXTURE_TOKEN', '\\', '"=value'),
    'escape_assignments_dense': r'\u0041' * 128 + '=x\n',
    'assignment_spacing': filled('token:', ' ', 'value'),
    'assignment_quote_run': filled('token=', '\\', "'value'"),
    'assignment_quote_parity': filled('token="', '\\"', 'finish"'),
    'assignment_close_slashes': filled('token="', '\\', '"'),
    'assignment_unquoted_long': filled('token=', 'a', '&}\r\n]"\''),
    'placeholder_forms': ('token="[REDACTED]"\ntoken="[REDACTADO]"\ntoken=REDACTED\n'
                          'token=REDACTADO\ntoken=changeme\ntoken=replace-me\n'
                          'token=replace_me\ntoken=replace me\ntoken=example-placeholder-value\n'
                          'token=<REDACTED>\ntoken=<SECRET>\ntoken=<PASSWORD>\ntoken=<TOKEN>\n'
                          'token=<API_KEY>\ntoken=<YOUR_TOKEN>\ntoken=${VALUE},\ntoken=${VALUE};\n'
                          'token=${VALUE}&\ntoken=${VALUE}}\ntoken=${VALUE}]\ntoken=${VALUE}"\n'
                          "token=${VALUE}'\ntoken=${VALUE}x\n"),
    'placeholder_prefix_long': filled('token=${', 'A', '}x'),
    'placeholder_variable_long': filled('token="${', 'A', '}"'),
    'placeholder_angle_long': filled('token="<YOUR_', 'A_', '>"'),
    # JSON detection, recursive lists and dictionaries, and node/depth guards.
    'json_prefix_spacing': filled('', ' ', '{'),
    'json_depth': filled('[' * 17 + '{"token":"fixture"}' + ']' * 17, ' '),
    'json_nodes': lambda size: '[' + '0,' * ((size - 3) // 2) + '0]' + ' ' * ((size - 3) % 2),
}
TEXT_ERRORS = {
    'pem_missing_end': 'invalid_private_key_block',
    'private_unclosed': 'invalid_private_block',
    'quote_unclosed': 'invalid_secret_assignment',
    'private_open_spacing': 'invalid_private_block',
    'private_tail_spacing': 'invalid_private_block',
    'pem_nested_openers': 'invalid_private_key_block',
    'json_depth': 'invalid_capture_text',
    'assignment_quote_run': 'invalid_secret_assignment',
}

PHASE_8_PATTERN_STRESS = {
    **{f'prefix_{prefix.rstrip("_-")}': filled(prefix, 'F', '_fixture')
       for prefix in ('sk_live_', 'sk_test_', 'rk_live_', 'glpat-', 'hf_', 'npm_', 'mp_')},
    **{f'name_{suffix.lower()}': f'FIXTURE_{suffix}="example-placeholder-value"\n'
       for suffix in ('KEY', 'PASS', 'PASSWD', 'PWD', 'SECRET', 'TOKEN')},
    'curl_short': filled('curl -u fixture:', 'F'),
    'curl_long': filled('curl --user fixture:', 'F'),
    'curl_equals': filled('curl --user=fixture:', 'F'),
    'curl_many_flags': filled('curl ', '--user=fixture '),
    'basic_header': filled('Authorization: Basic ', 'F', '%%%'),
    'embedded_json_scalar': filled('prefix {"token":', '7', ',"x":1}'),
    'trailing_escaped_assignment': filled('token=', 'F', '\\"'),
}

SECRET_NAMES = ('password passwd pwd passphrase secret token credential credentials apiKey api_key '
                'accessKey accessKeyId access_key_id secret-access-key access.token clientSecret private_key '
                'connection_string authorization cookie dsn pgpassword')



def cost_input(sample, size):
    if callable(sample):
        return sample(size)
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
    def text_rule(expected_code):
        if expected_code is None:
            return privacy._sanitize_text

        def run(text):
            expected = expected_code(text) if callable(expected_code) else expected_code
            if expected is None:
                return privacy._sanitize_text(text)
            try:
                privacy._sanitize_text(text)
            except privacy.MemoryError as error:
                if error.code == expected:
                    return
                raise
            raise AssertionError(f'Expected {expected}')
        return run

    error_codes = {**TEXT_ERRORS, 'json_nodes': lambda text: 'invalid_capture_text' if len(text) >= 20001 else None}
    cases.update({('current', name): (text_rule(error_codes.get(name)), sample)
                  for name, sample in TEXT_STRESS.items()})
    cases['current', 'secret_name_normalization'] = (
        lambda text: [privacy.secret_name(key) for key in text.split()],
        filled('', SECRET_NAMES + r' aB.c-D a\\u0054OKEN \u0054OKEN \U0054OKEN '),
    )
    cases['current', 'secret_name_long_escape'] = (privacy.secret_name, filled('', '\\', 'u0054OKEN'))
    cases['current', 'secret_name_suffix'] = (privacy.secret_name, filled('', 'a_bC.', '_token'))
    cases['current', 'payload_walk'] = (
        lambda text: privacy.sanitize_payload(json.loads(text)),
        json_array('{"subject":"token=x","predicate":"p","object":"o","evidence_quote":"fixture"}',
                   prefix='{"title":"fixture","evidence":["fixture"],"tags":["fixture"],"facts":[',
                   suffix='],"source":{"label":"fixture"}}'),
    )
    cases['current', 'sensitivity_walk'] = (
        lambda text: privacy.has_sensitive(json.loads(text)),
        json_array('{"nested":[{"apiKey":"REDACTED","label":"' + 'ordinary content ' * 6 + '"}]}'),
    )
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
    assert len(text.encode('utf-8')) == size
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
