"""Measure the shipped redaction rules with public text and synthetic fixtures."""
import argparse
import base64
from bisect import bisect_right
from collections import Counter
import json
import math
from pathlib import Path
import random
import re
import statistics
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[3]
if not __package__:
    sys.path.insert(0, str(ROOT / 'server'))

from memory_platform import privacy

DATASET = Path(__file__).with_name('retrieval_eval') / 'dataset-v1.jsonl'
SECRET_FIXTURE = ROOT / 'docs/contracts/redaction-cases.json'
FRACTIONS = (0.50, 0.80, 0.84, 0.88, 0.92, 0.95, 0.969, 1.0)
PROTECTED = {
    'sha256': re.compile(r'\b[0-9a-f]{64}\b', re.I),
    'uuid': re.compile(r'\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b', re.I),
    'commit_sha': re.compile(r'\b[0-9a-f]{7,40}\b', re.I),
    'path': re.compile(r'(?<![\w.-])(?:[A-Za-z][A-Za-z0-9+.-]*://|[A-Za-z]:[\\/]|(?:[\w.-]+)?[\\/])[\w./\\%-]+'),
}
REQUIRED = {
    'sha256': 'ad3cbe4deec20b1a2bee5b7792a45e56eff77dc84eaa9b0f725b49fabcc107e7',
    'uuid': '6b2a1c87-5da9-4e15-ab18-e3d704987cc5',
    'ulid': '01K742SG00P7V9NBQX4FWE9J2F',
    'commit_sha': '2cb058034901dd9aa0edd3da9c82ecb95534deaa',
    'path': 'server/memory_platform/tests/retrieval_eval/dataset-v1.jsonl',
}
POSITIVE = 'rG7k9Mo4Wq2Xh6Ts8Zb3Jf5Ln1Pv'


def text_files(corpus):
    if corpus.is_relative_to(ROOT) and (ROOT / '.git').exists():
        paths = subprocess.run(['git', 'ls-files', '-z', '--', corpus.relative_to(ROOT).as_posix()],
                               cwd=ROOT, capture_output=True, check=True).stdout
        return [ROOT / Path(filename) for filename in paths.decode('utf-8').split('\0') if filename]
    return sorted(path for path in corpus.rglob('*') if path.is_file() and not path.is_symlink())


def difficult_samples():
    # Keep the identifiers shared with the two redaction runners.
    cases = json.loads(SECRET_FIXTURE.read_text(encoding='utf-8'))['cases']
    excluded = Counter()
    scored = {}
    for case in cases:
        if not case['id'].startswith(('entropy-benign-', 'entropy-ambiguous-')):
            continue
        kind = case['id'].split('-', 2)[2].rsplit('-', 1)[0]
        candidates = list(privacy._entropy_candidates(case['input']))
        if candidates:
            scored.setdefault(kind, []).append(candidates[0][2])
        else:
            excluded[kind] += 1
    return excluded, scored


def recall_samples():
    rng = random.Random(20261210)
    samples = {}
    for kind, encode in (('base64url', base64.urlsafe_b64encode), ('base64', base64.b64encode)):
        by_length = {}
        for length in range(24, 129):
            block, remainder = divmod(length, 4)
            if remainder == 1:  # no encoded byte sequence has this unpadded length
                continue
            scores = []
            shipped = 0
            for index in range(512):
                if remainder:
                    token = encode(rng.randbytes(3 * block + remainder - 1)).decode('ascii').rstrip('=')
                else:
                    # Cover no padding, and both legal padding widths.
                    token = encode(rng.randbytes(3 * block - index % 3)).decode('ascii')
                assert len(token) == length
                score = privacy._entropy_score(token)
                scores.append(score if score is not None else -1)
                # Measure the entropy rule independently of the provider patterns.
                shipped += any(privacy._entropy_spans(f'key="{token}"'))
            if shipped != sum(score >= privacy.ENTROPY_FRACTION for score in scores):
                raise RuntimeError(f'Predicted recall differs from text scanner for {kind}, length {length}')
            by_length[length] = scores
        samples[kind] = by_length
    return samples


def measure_entropy(corpus, dataset):
    context_samples = []
    protected = Counter({kind: 0 for kind in PROTECTED})
    file_count = line_count = corpus_bytes = 0
    public_files = [filename for filename in text_files(corpus) if filename != SECRET_FIXTURE]
    for filename in [*public_files, dataset]:
        raw = filename.read_bytes()
        if b'\0' in raw:
            continue
        try:
            content = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            continue
        file_count += 1
        corpus_bytes += len(raw)
        line_count += len(content.splitlines())
        display = filename.relative_to(ROOT).as_posix() if filename.is_relative_to(ROOT) else filename.name
        protected.update({kind: sum(1 for _ in pattern.finditer(content)) for kind, pattern in PROTECTED.items()})
        starts = [0, *(match.end() for match in re.finditer('\n', content))]
        for start, end, score in privacy._entropy_candidates(content):
            # Include source coordinates, never the candidate text.
            line = bisect_right(starts, start)
            context_samples.append((display, line, start - starts[line - 1], end - start, score))
    controls = {kind: not privacy._sanitize_text(f'key="{value}"')[1] for kind, value in REQUIRED.items()}
    controls['bare_high_entropy'] = not privacy._sanitize_text(POSITIVE)[1]
    controls['named_high_entropy'] = privacy._sanitize_text('key=' + POSITIVE)[1]
    if not all(controls.values()) or not all(protected.values()):
        raise RuntimeError('The corpus and the controls must exercise the entropy detector and every exemption')
    excluded, difficult_scores = difficult_samples()
    if not excluded or not difficult_scores:
        raise RuntimeError('The difficult set must exercise exclusions and contextual scoring')
    samples = recall_samples()
    rows = []
    for fraction in sorted({*FRACTIONS, privacy.ENTROPY_FRACTION}):
        affected = [{'file': source, 'line': line, 'column': offset + 1, 'length': size,
                     'normalized_entropy': round(score, 6), 'fragment': '[REDACTED]'}
                    for source, line, offset, size, score in context_samples if score >= fraction]
        recall = {}
        for kind, by_length in samples.items():
            detected = {length: sum(score >= fraction for score in scores) for length, scores in by_length.items()}
            rates = {length: count / len(by_length[length]) for length, count in detected.items()}
            total = sum(map(len, by_length.values()))
            recall[kind] = {'detected': sum(detected.values()), 'total': total, 'recall': sum(detected.values()) / total,
                            'minimum_length_recall': min(rates.values()), 'recall_by_length': rates}
        difficult_redacted = {kind: sum(score >= fraction for score in scores)
                              for kind, scores in difficult_scores.items()}
        rows.append({'fraction': fraction, 'redacted': len(affected), 'affected': affected,
                     'difficult_redacted_in_context': difficult_redacted, 'recall': recall})
    return {'mode': 'entropy', 'corpus': {'files': file_count, 'lines': line_count, 'bytes': corpus_bytes},
            'protected_occurrences': dict(protected), 'controls': controls, 'difficult_excluded': dict(excluded),
            'difficult_scored': {kind: len(scores) for kind, scores in difficult_scores.items()},
            'excluded_secret_fixture': SECRET_FIXTURE.relative_to(ROOT).as_posix(),
            'shipped_fraction': privacy.ENTROPY_FRACTION, 'rows': rows}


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
    # `private_open_spacing` and `private_tail_spacing` end inside the tag, with no `>`: a tag cut at the end opens a block (fix1, B7), it is not an error.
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
    'curl_combined': 'curl -JLOu fixture:example-value --verbose\n',
    'curl_attached': 'curl -4juuser:example-value --verbose\n',
    'encoded_token_boundaries': r'entry\n' + 'mp_' + 'F' * 43 + '\n',
    'basic_multiline': 'Authorization: Basic Wm9yNG9u\n  YnByM2Q=\n',
    'triple_quoted_secret': 'password="""fixture\nexample-value"""\n',
    'yaml_block_secret': 'password: |-\n  fixture\n  example-value\nnext: public\n',
    'arrow_assignment': "'password' => 'example-value'\n",
    'entropy_contexts': ''.join(f'{name}="{POSITIVE}"\n' for name in ('key', 'auth', 'sig', 'hmac', 'pat')),
    'curl_many_flags': filled('curl ', '--user=fixture '),
    'basic_header': filled('Authorization: Basic ', 'F', '%%%'),
    'embedded_json_scalar': filled('prefix {"token":', '7', ',"x":1}'),
    'trailing_escaped_assignment': filled('token=', 'F', '\\"'),
    'entropy_long_candidate': filled('key=', 'aB2_'),
    'entropy_dense_candidates': 'key=' + POSITIVE + '\n',
    'entropy_repeated_context': filled('', 'key='),
}

ESCAPED_NAME_STRESS = {
    'u20_names': filled('', r'\u0020a' * 64 + '='),
    'pct_names_long': filled('', '%20' + 'a' * 120 + '='),
    'esc_names_long': filled('%', 'a' * 126 + 'b='),
}

# Named secret forms without a separator after the name: environment
# setters, indexed assignments, shell set commands and XML settings.
NAMED_FORM_STRESS = {
    'named_index_chain': filled('', "['DB_PASS']=x\n"),
    'named_index_near_misses': filled('', "[ 'DB_PASS' ] "),
    'named_setter_chain': filled('', "setenv('DB_PASS','x')\n"),
    'named_setter_open': filled('', 'setenv( '),
    'named_shell_set_flags': filled('set', ' -x'),
    'named_shell_set_lines': filled('', '\nset DB_PASS x;set '),
    'named_xml_element_chain': filled('', '<password>x</password>'),
    'named_xml_element_open': filled('', '<password>'),
    'named_xml_element_text': filled('<password>', 'a', '</passwor>'),
    'named_xml_element_attributes': filled('<password ', 'a=1 '),
    'named_xml_setting_chain': filled('', 'key="DB_PASS" value='),
    'named_shell_set_long_flags': filled('set', ' --export'),
    'named_env_item_chain': filled('', 'Set-Item Env:DB_PASS x\n'),
    'named_env_item_open': filled('', 'Set-Item -Path '),
    'named_xml_namespaced_chain': filled('', '<db:password>x</db:password>'),
    'named_xml_namespaced_open': filled('', '<db:password>'),
    'named_xml_prefix_near_misses': filled('', '<aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'),
    'named_xml_attribute_chain': filled('', '<property name="password">x</property>'),
    'named_xml_attribute_open': filled('', '<entry key="db.password">'),
    'named_xml_attribute_keys': filled('<a ', 'key="password" ', '>x</a>'),
    'named_xml_attribute_unclosed': filled('<a ', 'name="password" '),
    'named_xml_value_before_key_chain': filled('', '<add value="x" key="DB_PASS"/>'),
    'named_xml_value_attributes': filled('<a ', 'value="x" ', 'key="password">'),
    'named_append_chain': filled('', 'DB_PASS+=x '),
    'named_placeholder_chain': filled('DB_PASS=', '${A}'),
    'named_placeholder_values': filled('', 'DB_PASS=a${A}} '),
    'named_brace_values': filled('', 'DB_PASS=a} '),
    'named_narrow_space_chain': filled('', 'DB_PASS\u202f=\u202fx '),
}

def repeated(unit, head=''):
    """A text of `size` characters made of a head and the unit repeated, cut at the size."""
    return lambda size: (head + unit * (size // len(unit) + 1))[:size]


# Forms whose cost grew with the number of distinct names, or with the rest of the text after each match, and every
# rule added by fixes 3 to 5. Each text is measured at 4,096 and 65,536 characters (16 times more).
FIX5_STRESS = {
    'glued_substitutions': repeated('`a`', 'password='),
    'glued_dollar_substitutions': repeated('$(a)', 'password='),
    'glued_substitutions_with_spaces': repeated('password=`a` '),
    'self_closed_distinct_names': lambda size: ''.join('<t%d key="password"/>x ' % index for index in range(size))[:size],
    'void_distinct_names': lambda size: ''.join('<meta name="token" content=a%d>' % index for index in range(size))[:size],
    'self_closed_same_name': repeated('<t key="password"/>x '),
    'self_closed_distinct_gt_attribute': lambda size: ''.join(
        '<t%d key="password" a=">"/>x ' % index for index in range(size))[:size],
    'elements_open': repeated('<p name="token">x '),
    'elements_unclosed': repeated('<a>', '<entry key="password">'),
    'xml_text_elements': repeated('a<!--x-->', '<password>'),
    'xml_text_elements_open': repeated('<password>a'),
    'xml_cdata': repeated('<password> <![CDATA[x]]>'),
    'xml_attribute_lists': repeated('a="x" ', 'key="password" '),
    'sshpass': repeated('sshpass '),
    'sshpass_attached': repeated('sshpass -pa '),
    'mysql': repeated('mysql x '),
    'mysql_options': repeated('mysql -h a -u b '),
    'docker_login': repeated('docker login '),
    'netrc_logins': repeated('login a ', 'machine h '),
    'netrc_machines': repeated('machine h login a '),
    'netrc_prose': repeated('machine a '),
    'pgpass_empty': repeated('a:1:b:c:\n'),
    'pgpass_long_password': repeated('c', 'a:1:b:'),
    'pgpass_lines': repeated('host.example:5432:db:user:pass\n'),
    'pgpass_six_fields': repeated('a:1:b:c:d:e\n'),
    'pgpass_long_fields': repeated('a', 'a:1:b:c:d' + ':'),
    'cmd_set_words': repeated('a ', 'SET API_TOKEN='),
    'cmd_set_lines': repeated('SET API_TOKEN=a\n'),
    'cmd_set_quoted': repeated('set "API_TOKEN=a b\n'),
    'cmd_set_quoted_closed': repeated('set "API_TOKEN=a b" & '),
    'substitution_unclosed': repeated('password=$(a "b '),
    'substitution_nested': lambda size: ('password=$(' + '(' * size + ')' * size)[:size],
    'substitution_closed': repeated('password=$(x)y '),
    'backticks_open': repeated('password=`'),
    'fish_list': repeated(' a', 'set -x API_TOKEN'),
    'dockerfile_env_list': repeated(' a', 'ENV API_TOKEN'),
    'dockerfile_env_lowercase': repeated('env token a\n'),
    'pasted_strings': repeated('password=a"b'),
    'pasted_strings_with_words': repeated('password=a" x x x x x x x x x x x x x x x x x x x x'),
    'pasted_strings_single': repeated("password=a'b ", ""),
    'pasted_strings_lines': repeated('password=a"b\n'),
    'pasted_strings_heredoc': repeated('cat <<EOF\npassword=a"b\n'),
    'pasted_strings_unclosed_heredoc': repeated('<<EOF\npassword=a"b\n'),
    'env_item_value_first': repeated('x ', 'Set-Item -Value '),
    'env_item_values': repeated('Set-Item -Value x '),
    'env_item_parameters': repeated('-Force ', 'Set-Item -Path Env:API_TOKEN '),
    'env_item_repeated': repeated('Set-Item -Path Env:API_TOKEN -Force -Value x\n'),
    'config_set_flags': repeated('-a ', 'npm config set '),
    'config_set_path': repeated('a/', 'npm config set '),
    'openssl_pass': repeated('-pass '),
    'openssl_pass_quoted': repeated('-pass "pass:a '),
    'authorization_schemes': repeated('Proxy-Authorization: Digest a=b, c="d"\n'),
    'authorization_scheme_words': repeated('X-Api-Authorization: ApiKey '),
    'env_fetch': repeated('ENV.fetch("API_TOKEN") '),
    'braced_env': repeated('${env:API_TOKEN} '),
    'wide_spaces': lambda size: ('password' + '\u2003' * size + 'x')[:size],
    'wide_spaces_names': repeated('password\u2003', ''),
    'wide_spaces_set': repeated('ENV API_TOKEN\u00a0a\n'),
    # Fix 6: a word, a glued string or a line end that is searched for from each match must stop at the window.
    'ps_unclosed_backtick': repeated('Set-Item `"', ':'),
    'ps_unclosed_backtick_env': repeated('Set-Item -Path Env:API_TOKEN -Value `"', ':'),
    'ps_value_backtick_quotes': repeated('Set-Item Env:API_TOKEN "a `"b" '),
    'fish_unclosed_escaped_quote': repeated(';set -x FOO \\"'),
    'fish_unclosed_escaped_quote_secret': repeated(';set -x API_TOKEN a \\"'),
    'setx_unclosed_escaped_quote': repeated(';setx API_TOKEN a \\"'),
    'cmd_upper_set_unclosed_escaped_quote': repeated(';SET API_TOKEN a \\"'),
    'placeholder_escaped_pairs': repeated('password=${X}\\"x ', ':'),
    'placeholder_escaped_unclosed': repeated('password=${X}\\"x '),
    'placeholder_changeme_escaped': repeated('password=changeme\\"x '),
    'unclosed_pasted_strings': repeated('password=a"b '),
    'unclosed_pasted_strings_fields': repeated('password=a"b, '),
    'mysql_paths': repeated('/usr/bin/mysql -h a -u b -e "x" '),
    'mysql_quoted_values': repeated('mysql -u "a b" -e "'),
    'mysql_wrappers': repeated('sudo -u a env X=1 nohup '),
    'mysqldump_words': repeated('mysqldump -h a -u b x y z '),
    'pgpass_prose': repeated('TODO:1:fix:this:later\n'),
    'pgpass_files': repeated('build.log:2026:12:18:ok\n'),
    'authorization_aws4': repeated('X-A-Authorization: AWS4-HMAC-SHA256 Credential=a, Signature=b\n'),
    'authorization_sharedkeylite': repeated('X-A-Authorization: SharedKeyLite a:b '),
}

# The size of the long text (the short one is a sixteenth of it) where it is not 65,536: a search for each distinct
# name over the rest of the text runs at C speed and only stands out on a long text.
FIX5_LARGE = {'self_closed_distinct_names': 262144, 'self_closed_distinct_gt_attribute': 262144}

SECRET_NAMES = ('password passwd pwd passphrase secret token credential credentials apiKey api_key '
                'accessKey accessKeyId access_key_id secret-access-key access.token clientSecret private_key '
                'connection_string authorization cookie dsn pgpassword')



def distinct_names(separated):
    def build(size):
        names = []
        remaining = size
        for index in range(size):
            name = f'n{index}=' + ('&' if separated else '')
            if len(name) > remaining:
                break
            names.append(name)
            remaining -= len(name)
        return ''.join(names) + ' ' * remaining
    return build


def cost_input(sample, size):
    if callable(sample):
        return sample(size)
    count, rest = divmod(size, len(sample))
    return sample * count + (COST_FILLER * (1 + rest // len(COST_FILLER)))[:rest]


def cost_cases():
    cases = {('current', name): (privacy._sanitize_text, sample)
             for name, sample in {**CURRENT_COST_SAMPLES, **PHASE_8_PATTERN_STRESS}.items()}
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


# Fix 6: random texts built from the pieces of every rule. A text repeats a short unit made of a head (what a rule starts
# on), openers (what leaves a word, a string or a line open) and filler, with a piece of the whole pool now and then.
RANDOM_HEADS = (
    'password=', 'password: ', 'token=', 'API_TOKEN=', 'api_key="', "secret='", 'passwd = ', 'Set-Item ',
    'Set-Item -Path Env:API_TOKEN -Value ', 'Set-Content Env:DB_PASS ', 'New-Item -Path Env: -Name DB_PASS -Value ',
    ';set -x API_TOKEN ', ';setx API_TOKEN ', ';SET API_TOKEN ', 'set "API_TOKEN=', 'set API_TOKEN=', 'ENV API_TOKEN ',
    'ARG DB_PASS ', 'export DB_PASS=', 'setenv API_TOKEN ', '<password>', '<entry key="password">',
    '<add key="DB_PASS" value="', '<property name="token">', 'key="password" ', 'mysql -h a -u b ', 'mysql db -p',
    '/usr/bin/mysql -e "x" -p', 'sshpass -p', 'docker login -p', 'machine h login ', 'Authorization: Digest ',
    'Authorization: Basic ', 'Authorization: AWS4-HMAC-SHA256 ', 'Authorization: SharedKeyLite ', '-pass pass:',
    'curl -u a:', 'localhost:5432:db:user:', 'a:1:b:c:', 'TODO:1:fix:', 'os.environ["DB_PASS"] = ',
    "setenv('DB_PASS', ", 'ENV.fetch("API_TOKEN") ', '${env:API_TOKEN} = ', '--password ', '-Dpassword=', '<<EOF\n',
    '"password": ', '- token: ', 'token:\n  ', 'secret: |\n  ', 'postgres://u:', 'Bearer ', 'eyJ', 'AKIA', '<private>',
    '[REDACTED]', '${X}',
)
RANDOM_OPENERS = (
    '"', "'", '`', '`"', "`'", '\\"', "\\'", '\\\\"', '"""', '$(', '${', '$(cat f)', '`a`', '<a>', '</a>', '<a/>', '<!--',
    '-->', '<![CDATA[', ']]>', '/>', '>', '<', '=', ':', ',', ';', '|', '&', '\u00a0', '\u3000', '\u2003', '\n', '\r\n',
    '\t', '\\n', '{', '}', '[', ']', '(', ')', '-x ', '-Value ', '-Value:', 'Env:', '/M ', ' ', '  ', '<<A\n', 'A\n', '\t' * 64, ' ' * 200,
)
RANDOM_FILLERS = ('a', 'x ', 'abc', '12', 'word ', 'foo=bar ', '_', '.', 'name=', 'Secret ', 'hunter2 ')
# One head of every family of rules, and the openers that leave something open: the first texts are every head with every
# one of them, so that no rule is left out by chance.
RANDOM_CORE_HEADS = (
    'password=', 'password: ', 'api_key="', 'Set-Item -Path Env:API_TOKEN -Value ', 'Set-Item ', ';set -x API_TOKEN ',
    ';setx API_TOKEN ', ';SET API_TOKEN ', 'set "API_TOKEN=', 'ENV API_TOKEN ', 'password=${X}', '<password>',
    '<entry key="password">', '<add key="DB_PASS" value="', 'mysql db -p', 'sshpass -p', 'machine h login ',
    'Authorization: Digest ', 'Authorization: Basic ', '-pass pass:', 'curl -u a:', 'localhost:5432:db:user:',
    'os.environ["DB_PASS"] = ', "setenv('DB_PASS', ", 'token:\n  ', '<<EOF\n', 'postgres://u:', 'Bearer ',
)
RANDOM_HOT_OPENERS = (
    '"', "'", '`', '`"', '\\"', '\\\\"', '$(', '${', '$(cat f)', '<a>', '<!--', '<![CDATA[', '\n', '\u2003',
    '"' + ' ' * 64, "'" + ' \t' * 32,
)


# Runs of blanks as long as the text: after a head and an open string (CWE-1333: a pattern that backtracks over a run).
RANDOM_RUNS = (' ', '\t', ' \t', '\u00a0', '\r\n ')

# Characters and words that switch rules on (a rule is not tried on a text without them): every text starts with them,
# so that a short text does not skip a rule that a long one runs.
RANDOM_GATES = ':=<[(${</ -p -pass password set SET ENV ARG fetch -\n'


def random_cost_texts(seed, count, size):
    """`count` texts of `size` characters, the same ones for the same seed."""
    pool = RANDOM_HEADS + RANDOM_OPENERS + RANDOM_FILLERS
    texts = []
    core = len(RANDOM_CORE_HEADS)
    for index in range(count):
        # Each text has its own generator, so that the text of a size starts as the text of another size does.
        generator = random.Random(seed * 1000003 + index)
        if index < core * len(RANDOM_HOT_OPENERS):
            unit = (RANDOM_CORE_HEADS[index % core] + RANDOM_HOT_OPENERS[index // core]
                    + ''.join([generator.choice(RANDOM_OPENERS)] * (generator.random() < .5))
                    + ''.join([generator.choice(RANDOM_FILLERS)] * (generator.random() < .5)))
        elif index < core * len(RANDOM_HOT_OPENERS) + len(RANDOM_RUNS):
            run = RANDOM_RUNS[index - core * len(RANDOM_HOT_OPENERS)]
            unit = RANDOM_CORE_HEADS[generator.randrange(core)] + generator.choice('"\'`') + 'x' + run * size
        else:
            unit = ''.join(
                [generator.choice(RANDOM_HEADS)] * (generator.random() < .8)
                + [generator.choice(RANDOM_OPENERS) for _ in range(generator.randint(1, 3))]
                + [generator.choice(RANDOM_FILLERS)] * generator.randint(0, 1))
        parts, total = [], 0
        while total < size:
            piece = generator.choice(pool) if generator.random() < .01 else unit
            parts.append(piece)
            total += len(piece)
        texts.append((RANDOM_GATES + ''.join(parts))[:size])
    return texts


def realistic_texts(size=16384, seed=7):
    """Texts of the kinds that people write and paste (fix 15): lists of `set` with short words, `ENV k=v`, XML, JSON, logs, YAML,
    .env and PowerShell. None of them may cost more than half of the work budget."""
    generator = random.Random(seed)

    def words(count, low, high):
        return ' '.join(''.join(generator.choice('abcdefgh') for _ in range(generator.randint(low, high))) for _ in range(count))

    def lines(make):
        out, total = [], 0
        while total < size:
            line = make()
            out.append(line)
            total += len(line) + 1
        return '\n'.join(out)[:size]

    return {
        'set secret, 30 words of 1-2': lines(lambda: 'set -gx GITHUB_TOKEN ' + words(30, 1, 2)),
        'set secret, 30 words of 1': lines(lambda: 'set -gx GITHUB_TOKEN ' + words(30, 1, 1)),
        'set secret, words of 3-8': lines(lambda: 'set -gx API_TOKENS ' + words(12, 3, 8)),
        'set path': lines(lambda: 'set -gx PATH ' + words(30, 1, 2)),
        'dockerfile ENV pairs': lines(lambda: 'ENV A_TOKEN=x B=y C=zz D=w E=vv'),
        'dockerfile ENV list': lines(lambda: 'ENV API_KEY ' + words(10, 2, 6)),
        'xml config': lines(lambda: '<add key="%s" value="%s"/>' % (words(1, 3, 8), words(1, 3, 8))),
        'xml password elements': lines(lambda: '<password>%s</password><name>%s</name>' % (words(1, 5, 9), words(1, 3, 6))),
        'json': lines(lambda: json.dumps({words(1, 3, 6): [generator.randint(1, 99), words(1, 2, 5)], words(1, 3, 6): {'x': generator.randint(1, 9)}})),
        'log k=v': lines(lambda: ' '.join('%s=%s' % (words(1, 3, 6), words(1, 1, 5)) for _ in range(5))),
        'log k=v with token': lines(lambda: 'level=info token=%s msg=%s user=%s' % (words(1, 8, 12), words(1, 3, 6), words(1, 3, 6))),
        'yaml': lines(lambda: '%s:\n  %s: %s\n  %s: [%s, %s]' % (words(1, 3, 6), words(1, 3, 6), words(1, 2, 8), words(1, 3, 6), words(1, 1, 4), words(1, 1, 4))),
        'yaml secrets': lines(lambda: 'db:\n  password: %s\n  user: %s' % (words(1, 6, 10), words(1, 3, 6))),
        '.env': lines(lambda: '%s=%s' % (words(1, 3, 8).upper(), words(1, 2, 9))),
        '.env secrets': lines(lambda: 'API_TOKEN_%s=%s' % (words(1, 2, 4).upper(), words(1, 8, 20))),
        'powershell env': lines(lambda: 'Set-Item -Path Env:API_TOKEN -Value %s' % words(1, 6, 12)),
        'powershell words': lines(lambda: 'Set-Item Env:API_TOKEN ' + words(10, 1, 3)),
        'prose': lines(lambda: 'Then run the command and check the output for the token value, it is a good idea'),
    }
