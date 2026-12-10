"""Bounded, deterministic capture redaction; not a universal secret detector.

Only explicit private blocks and recognizable credential formats are covered.
Approved sources are reviewed, never silently rewritten by this module.
"""
import copy
from collections import Counter
import re
import json
from math import log2

from .errors import MemoryError

MAX_TEXT=1_048_576
PRIVATE='[PRIVADO]'
REDACTED='[REDACTADO]'
_CANDIDATE=re.compile(r'<[ \t\r\n\f\v]*(?:/[ \t\r\n\f\v]*)?private\b',re.IGNORECASE | re.ASCII)
_TAG=re.compile(r'<[ \t\r\n\f\v]*(?:(/)[ \t\r\n\f\v]*)?private[ \t\r\n\f\v]*>',re.IGNORECASE | re.ASCII)
_PEM_BEGIN=re.compile(r'-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----')
_PEM_END=re.compile(r'-----END (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----')
_SCHEME_LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
_SCHEME_CHARS = frozenset(_SCHEME_LETTERS + '0123456789+.-')
_DSN_USERINFO = re.compile(r'''[^ \t\r\n\f\v/@"'<>]*''')
_DSN_HOST = re.compile(r'''[^ \t\r\n\f\v"'<>]+''')
_OPENAI=re.compile(r'sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}(?![A-Za-z0-9_-])')
_AWS=re.compile(r'AKIA[A-Z0-9]{16}(?![A-Z0-9])')
_BEARER=re.compile(r'Bearer[ \t]+(?:eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}|[A-Za-z0-9._~+/=-]{16,})',re.IGNORECASE | re.ASCII)
_PROVIDER=re.compile(r'(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[baprs]-[A-Za-z0-9-]{16,}|AIza[A-Za-z0-9_-]{30,})')
_TOKEN_PREFIX = re.compile(
    r'(?:sk_live_[A-Za-z0-9]{24,}|sk_test_[A-Za-z0-9]{24,}|rk_live_[A-Za-z0-9]{24,}'
    r'|glpat-[A-Za-z0-9_-]{20,}|hf_[A-Za-z0-9]{30,}|npm_[A-Za-z0-9]{36,}|mp_[A-Za-z0-9_-]{43,})'
)
_CURL_COMMAND = re.compile(r'curl(?:\.exe)?', re.IGNORECASE | re.ASCII)
_CURL_LONG = r'--(?:proxy-)?user'
_CURL_SHORT = r'-[A-Za-z0-9#]*?[uU]'
_CURL_MARKER = re.compile(
    r'(?P<command>(?i:curl(?:\.exe)?))(?=[ \t\f\v\\\x60^])'
    r'|(?:^|(?<=[ \t\r\n\f\v]))(?P<option>' + _CURL_LONG + r'(?:[ \t]+|=)|' + _CURL_SHORT + r'[ \t]*)'
    r'''|(?:^|(?<=[ \t\r\n\f\v]))(?:-d[ \t]*|--data(?:-[a-z]+)?(?:[ \t]+|=))(?P<data>["'])'''
    r'''|(?P<continued>[\\\x60^]\r?\n)|[\r\n;&|]''', re.ASCII,
)
_CURL_USER = re.compile(r'''(?P<quote>["']?)[^ \t\r\n\f\v:'";&|<>]*:''')
_CURL_ARGV = re.compile(r'''\[[ \t\r\n]*(?P<quote>["'])(?i:curl(?:\.exe)?)(?P=quote)(?=[ \t\r\n]*,)''', re.ASCII)
_CURL_ARG = re.compile(r'''[ \t\r\n]*,[ \t\r\n]*(?P<quote>["'])(?P<arg>(?:\\[\s\S]|(?!(?P=quote))[^\\])*)(?P=quote)''')
_CURL_ARG_OPTION = re.compile(r'(?:' + _CURL_LONG + r'(?==|\Z)=?|' + _CURL_SHORT + r')', re.ASCII)
_CURL_ARG_USER = re.compile(r'[^:]*:')
_CURL_QUOTED_ARG = {
    '"': re.compile(r'(?:[^"\\]|\\[\s\S])*"'),
    "'": re.compile(r"[^']*'"),
}
_CURL_VALUE = {
    '': re.compile(r'''(?:[^ \t\r\n\f\v"'\\;&|<>]|\\[^\r\n])*'''),
    '"': re.compile(r'(?:[^"\\\r\n]|\\[^\r\n])*'),
    "'": re.compile(r"[^'\r\n]*"),
}
_NUMERIC_USER = re.compile(r'[0-9]+:[0-9]+\Z')
_BASIC_SCHEME = re.compile(r'Basic[ \t]+', re.IGNORECASE | re.ASCII)
_BASIC_VALUE = re.compile(r'''[A-Za-z0-9+/]+={0,2}(?=$|[ \t\r\n\f\v,;&}\]"'])''')
# A continuation has a full base64 quantum and an indentation or padding signal.
_BASIC_CONTINUATION = re.compile(r'(?:\r\n|[\r\n])([ \t]*)([A-Za-z0-9+/]{8,}={0,2})(?=[ \t]*(?:[\r\n]|$))')
_JWT_PREFIX = re.compile('eyJ')
_JWT_RUN = re.compile(r'[A-Za-z0-9_-]*')
_JWT_TAIL = re.compile(r'\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}')
_SECRET_NAME=re.compile(r'(?:^|_)(?:password|passwd|pwd|passphrase|secret|token|credentials?|api_?key|access_?key(?:_id)?|secret_access_key|access_token|client_secret|private_key|connection_string|authorization|cookie|dsn)$|^pgpassword$',re.IGNORECASE | re.ASCII)
_NAME_INITIAL = frozenset(_SCHEME_LETTERS + '_')
_NAME_CHARS = _NAME_INITIAL | frozenset('0123456789.-')
_NAME_QUOTES = frozenset(('"', "'"))
_HEX_CHARS = frozenset('0123456789abcdefABCDEF')
_ASSIGNMENT_SEPARATOR = re.compile(r'''[A-Za-z0-9_.'"-][ \t\r\n\f\v]*(=>|[=:])[ \t\r\n\f\v]*''')
_NAMED_SECRET_SUFFIX = re.compile(r'_(?:key|pass)\Z', re.IGNORECASE | re.ASCII)
_NON_SECRET_KEYS = frozenset(name + '_key' for name in (
    'public', 'cache', 'partition', 'foreign', 'idempotency', 'primary',
    'sort', 'hash', 'range', 'row', 'cluster',
))
_ASCII_SPACE = ' \t\r\n\f\v'
_PASS_SUFFIX = re.compile(r'_pass\Z', re.IGNORECASE | re.ASCII)
_PASS_BOOLEAN = re.compile(r'(?:true|false)(?=\Z|[ \t\r\n\f\v])', re.IGNORECASE | re.ASCII)
_SAFE_VALUE=re.compile(r'^(?:\[(?:REDACTED|REDACTADO)\]|REDACTED|REDACTADO|changeme|replace[_ -]?me|example-placeholder-value|<(?:REDACTED|SECRET|PASSWORD|TOKEN|API_KEY|YOUR_[A-Z_]+)>|\$\{[A-Za-z_][A-Za-z0-9_]*\})$',re.IGNORECASE | re.ASCII)
_ASSIGNMENT_PLACEHOLDER = re.compile(
    r'''(?:\[(?:REDACTED|REDACTADO)\]|\$\{[A-Za-z_][A-Za-z0-9_]*\})(?=$|[ \t\r\n\f\v,;&}\]"']|\\+["'](?=$|[ \t\r\n\f\v,;&}\]]))''',
    re.IGNORECASE | re.ASCII,
)
_ASSIGNMENT_QUOTE = re.compile(r'''(\\*)(["'])''')
_ASSIGNMENT_END = re.compile(r'''[\r\n&}\]"']''')
_JSON_SCALAR = re.compile(r'(?:-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?|true|false|null)(?=[ \t\r\n]*[,}])')
ENTROPY_FRACTION = 0.84
ENTROPY_MIN_LENGTH = 24
_ENTROPY_CONTEXT = r'key|auth|sig|signature|hmac|pat|credential'
_ENTROPY_NAME = re.compile(_ENTROPY_CONTEXT, re.IGNORECASE | re.ASCII)
_ENTROPY_ASSIGNMENT = re.compile(
    r'''(?P<namequote>\\["']|["'\x60]|)(?:'''
    + _ENTROPY_CONTEXT + r''')(?P=namequote)[ \t\f\v]*(?:=>?[ \t\f\v]*|:[ \t\f\v]*(?P<fold>\r?\n[ \t]+)?)''',
    re.IGNORECASE | re.ASCII,
)
_ENTROPY_VALUE = re.compile(r'''(?P<quote>\\["']|["'\x60]|)(?P<value>[^ \t\r\n\f\v"'\x60,;<>}\]&]+)''')
_ENTROPY_ALPHABET = re.compile(r'[A-Za-z0-9+/_=-]+')
_ENTROPY_PATH = re.compile(r'^(?:/|(?:[a-z][a-z0-9_-]{2,}/){2})|//')
_ENTROPY_PROTECTED = re.compile(
    r'[0-9a-f]+|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', re.IGNORECASE | re.ASCII,
)
_ENTROPY_CLASSES = tuple(map(re.compile, ('[A-Z]', '[a-z]', '[0-9]')))


_NAME_ESCAPES = re.compile(r'(?<!\\)\\+u([0-9a-fA-F]{4})')
_CAMEL_CASE = re.compile(r'([a-z0-9])([A-Z])')
_ULID = re.compile(r'[0-7][0-9A-HJKMNP-TV-Z]{25}')
_WORD_SEGMENT = re.compile(r'[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|[^A-Za-z]|\Z)')
_WORD_VOWEL = re.compile('[AEIOUaeiou]')
_WORD_CONSONANTS = re.compile('[^AEIOUYaeiouy]{4}')
_PERCENT_ESCAPE = re.compile(r'%([0-9A-Fa-f]{2})')
_WORD = re.compile(r'[A-Za-z0-9_]')
_UNICODE_WORD = re.compile(r'\w')
_AWS_WORD = re.compile(r'[A-Z0-9]')
_SK_WORD = re.compile(r'[A-Za-z0-9_-]')
_YAML_INDENT = re.compile(r'[ ]*')
_YAML_BLOCK = re.compile(r'[|>](?:([1-9])[+-]?|[+-]([1-9])?)?[ \t]*(?:#[^\r\n]*)?\r?\n')
_LINE_END = re.compile(r'\r?\n')
_LOG_TOKEN_CHARACTERS = _SCHEME_LETTERS + '0123456789._~+/%=-'
_LOG_TOKEN_CHARACTER = re.compile(r'[A-Za-z0-9._~+/%=-]')


def _normalize_name(key):
    if '\\' in key:
        key = _NAME_ESCAPES.sub(lambda m: chr(int(m[1], 16)), key)
    return _CAMEL_CASE.sub(r'\1_\2', key.strip()).replace('.', '_').replace('-', '_')


def _secret_name(name):
    return bool(_SECRET_NAME.search(name) or (
        _NAMED_SECRET_SUFFIX.search(name) and name.lower() not in _NON_SECRET_KEYS
    ))


def secret_name(key):
    return _secret_name(_normalize_name(key))


def _secret_member(key, value):
    if value is None or value == '':
        return False
    name = _normalize_name(key)
    if not _secret_name(name):
        return False
    if isinstance(value, str) and _SAFE_VALUE.fullmatch(value):
        return False
    return not (_PASS_SUFFIX.search(name) and (
        isinstance(value, bool) or (isinstance(value, str) and value.lower() in ('true', 'false'))
    ))


def _backslash_start(text, end):
    while end and text[end - 1] == '\\':
        end -= 1
    return end


def _assignment_names(text):
    escaped_boundaries = any(c in text for c in ('\\', '%', '\x1b', '\x9b'))
    # A name cannot cross a separator. Walk back from each separator once,
    # counting a Unicode escape as one name character without decoding it.
    for separator in _ASSIGNMENT_SEPARATOR.finditer(text):
        end = separator.start() + 1
        if end and text[end - 1] in _NAME_QUOTES:
            end = _backslash_start(text, end - 1)
        # Even an escaped secret name needs three raw characters. Its last
        # three cannot contain a backslash because a Unicode escape ends in hex.
        if end < 3 or text[end - 2] not in _NAME_CHARS or text[end - 3] not in _NAME_CHARS:
            continue

        start = end
        name_start = None
        for length in range(1, 129):
            if (start >= 6 and text.startswith('\\u', start - 6)
                    and all(text[index] in _HEX_CHARS for index in range(start - 4, start))):
                # The 'u' can start a literal five-character name suffix.
                # After a name character, only the second slash can start
                # a match. The rest of the run would repeat the same escape.
                if length + 4 <= 128:
                    name_start = start - 5
                start = _backslash_start(text, start - 5)
                first_allowed = start
                if start and text[start - 1] in _NAME_CHARS:
                    first_allowed += 1
                if text[first_allowed] == '\\':
                    name_start = first_allowed
            else:
                if not start or text[start - 1] not in _NAME_CHARS:
                    break
                start -= 1
                if text[start] not in _NAME_INITIAL:
                    continue
                if not start or text[start - 1] not in _NAME_CHARS:
                    name_start = start
                elif (escaped_boundaries and text[start - 1] != '-'
                      and _left_boundary(text, start, extra='.') and not (
                    start >= 6 and text.startswith('\\u', start - 6)
                    and all(character in _HEX_CHARS for character in text[start - 4:start])
                    and chr(int(text[start - 4:start], 16)) in _NAME_CHARS
                ) and _secret_name(_normalize_name(text[start:end]))):
                    name_start = start
                    break

        if name_start is None:
            continue
        match_start = name_start
        if name_start and text[name_start - 1] in _NAME_QUOTES:
            match_start = _backslash_start(text, name_start - 1)
            if match_start and text[match_start - 1] in _NAME_CHARS:
                match_start += 1
        yield match_start, name_start, end, separator.end(), separator[1]


def _is_json_member(text, match_start, name_start, name_end, separator):
    if (separator != ':' or name_start != match_start + 1
            or text[match_start] != '"' or text[name_end:name_end + 1] != '"'):
        return False
    index = match_start - 1
    while index >= 0 and text[index] in _ASCII_SPACE:
        index -= 1
    return index >= 0 and text[index] in '{,'


def _assignments(text):
    position=0; parts=[]; changed=False
    public_names = set()
    for match_start, name_start, name_end, begin, separator in _assignment_names(text):
        # Even the shortest secret names (pwd and dsn) need three raw characters.
        if match_start < position or name_end - name_start < 3:
            continue
        name = text[name_start:name_end]
        if name in public_names:
            continue
        normalized = _normalize_name(name)
        if not _secret_name(normalized):
            if len(public_names) < 128:
                public_names.add(name)
            continue
        pass_name = _PASS_SUFFIX.search(normalized)
        end = begin
        replacement = REDACTED
        if _ASSIGNMENT_PLACEHOLDER.match(text, begin):
            continue
        if match_start == name_start and separator == ':' and name.lower() == 'authorization':
            scheme = _BASIC_SCHEME.match(text, begin)
            if scheme and _ASSIGNMENT_PLACEHOLDER.match(text, scheme.end()):
                continue
            credentials = _BASIC_VALUE.match(text, scheme.end()) if scheme else None
            if credentials:
                parts.extend([text[position:credentials.start()], REDACTED])
                position = _basic_end(text, credentials)
                changed = True
                continue
        block = _yaml_secret_block(text, match_start, begin) if separator == ':' else None
        if block:
            body, end = block
            if not _SAFE_VALUE.fullmatch(text[body:end]):
                parts.extend([text[position:body], REDACTED])
                position = end
                changed = True
            continue
        quote = _ASSIGNMENT_QUOTE.match(text, begin)
        if quote and not quote[1] and text.startswith(quote[2] * 3, begin):
            delimiter = quote[2] * 3
            begin += 3
            end = text.find(delimiter, begin)
            if end < 0:
                raise MemoryError('invalid_secret_assignment','Secret assignments must have balanced quotes',422)
        elif quote:
            begin+=len(quote[0]); end=begin
            while end<len(text):
                if text[end]==quote[2]:
                    slashes=0; at=end-1
                    while at>=begin and text[at]=='\\': slashes+=1; at-=1
                    if slashes>=len(quote[1]) and (slashes-len(quote[1]))%(2*(len(quote[1])+1))==0:
                        break
                end+=1
            if end==len(text):
                raise MemoryError('invalid_secret_assignment','Secret assignments must have balanced quotes',422)
            end-=len(quote[1])
        else:
            if pass_name and _PASS_BOOLEAN.match(text, begin):
                continue
            scalar = None
            if _is_json_member(text, match_start, name_start, name_end, separator):
                scalar = _JSON_SCALAR.match(text, begin)
            if scalar:
                if scalar[0] == 'null' or (pass_name and scalar[0] in ('true', 'false')):
                    continue
                end = scalar.end()
                replacement = '"' + REDACTED + '"'
            else:
                stop = _ASSIGNMENT_END.search(text, begin)
                end = stop.start() if stop else len(text)
                if stop and stop[0] in _NAME_QUOTES and (
                    end + 1 == len(text) or text[end + 1] in _ASCII_SPACE or text[end + 1] in ',;&}]'
                ):
                    end = max(begin, _backslash_start(text, end))
        if end <= begin or _SAFE_VALUE.fullmatch(text[begin:end]):
            continue
        if quote and pass_name and text[begin:end].lower() in ('true', 'false'):
            continue
        parts.extend([text[position:begin],replacement]); position=end; changed=True
    return ''.join(parts)+text[position:],changed


def _basic_end(text, credentials):
    end = credentials.end()
    while text[end - 1] != '=' and (match := _BASIC_CONTINUATION.match(text, end)):
        body = match[2]
        if len(body) % 4 or (not match[1] and not body.endswith('=')):
            break
        end = match.end()
    return end


def _left_boundary(text, start, extra='', word=None):
    if not start:
        return True
    previous = text[start - 1]
    if previous not in extra and not (word.fullmatch(previous) if word else
                                      previous.isalnum() or previous in '_-'):
        return True
    if start >= 2 and text[start - 2] == '\\' and previous in 'abfnrtv"\\':
        return True
    if previous == '-' and text[start - 2:start] == ':-':
        return True
    if previous in _HEX_CHARS:
        if start >= 3 and text[start - 3] == '%' and text[start - 2] in _HEX_CHARS:
            return True
        for width, escape in ((2, '\\x'), (4, '\\u')):
            if (start >= width + 2 and text.startswith(escape, start - width - 2)
                    and all(c in _HEX_CHARS for c in text[start - width:start])):
                return True
    if '@' <= previous <= '~':
        # The final byte of a CSI follows parameters/intermediates, never letters.
        at = start - 2
        while at >= 0 and ' ' <= text[at] <= '?':
            at -= 1
        return text[at:at + 1] == '\x9b' or (at > 0 and text[at - 1:at + 1] == '\x1b[')
    return False


def _pattern_spans(text, pattern, word):
    for match in pattern.finditer(text):
        if _left_boundary(text, match.start(), word=word):
            yield match.span()


def _yaml_secret_block(text, name, start):
    block = _YAML_BLOCK.match(text, start)
    if not block:
        return None
    line = text.rfind('\n', 0, name) + 1
    parent_indent = _YAML_INDENT.match(text, line).end() - line
    explicit = block[1] or block[2]
    required = parent_indent + int(explicit) if explicit else None
    position = block.end()
    body = end = None
    while position < len(text):
        content = _YAML_INDENT.match(text, position).end()
        newline = _LINE_END.search(text, content)
        line_end = newline.start() if newline else len(text)
        if content < line_end:
            indent = content - position
            if indent <= parent_indent or (required is not None and indent < required):
                break
            if body is None:
                body = content
                required = indent if required is None else required
            end = line_end
        position = newline.end() if newline else len(text)
    return (body, end) if body is not None else None


def _prefix_spans(text):
    for match in _TOKEN_PREFIX.finditer(text):
        start, end = match.span()
        after = text[end] if end < len(text) else ''
        if _left_boundary(text, start) and not (after.isalnum() or after in ('_', '-')):
            yield start, end


def _curl_arg_passwords(arguments):
    consumes_next = False
    for index, arg in arguments:
        if consumes_next:
            consumes_next = False
            begin = 0
        else:
            option = _CURL_ARG_OPTION.match(arg)
            if not option:
                continue
            begin = option.end()
            if begin == len(arg):
                consumes_next = not arg.endswith('=')
                continue
        user = _CURL_ARG_USER.match(arg, begin)
        if user and user.end() < len(arg) and not _SAFE_VALUE.fullmatch(arg[user.end():]):
            yield index, user.end(), len(arg)


def _curl_argv_spans(text):
    position = 0
    while command := _CURL_ARGV.search(text, position):
        position = command.end()

        def arguments():
            nonlocal position
            while argument := _CURL_ARG.match(text, position):
                position = argument.end()
                yield argument.start('arg'), argument['arg']

        for index, begin, end in _curl_arg_passwords(arguments()):
            yield index + begin, index + end


def _curl_password_spans(text):
    if '-' not in text:
        return
    curl = False
    position = 0
    while marker := _CURL_MARKER.search(text, position):
        position = marker.end()
        if marker['command']:
            if _left_boundary(text, marker.start(), extra='.'):
                curl = True
            continue
        option = marker['option']
        if not option:
            if marker['data']:
                if curl:
                    quoted = _CURL_QUOTED_ARG[marker['data']].match(text, position)
                    if quoted:
                        position = quoted.end()
            elif not marker['continued']:
                curl = False
            continue
        if not curl and not option.startswith('--'):
            continue
        user = _CURL_USER.match(text, position)
        if not user:
            continue
        begin = user.end()
        quote = user['quote']
        if not quote and text[begin:begin + 1] in _NAME_QUOTES:
            quote = text[begin]
            begin += 1
        value = _CURL_VALUE[quote].match(text, begin)
        position = value.end()
        if not curl:
            username = user[0][len(user['quote']):]
            if username == ':' or '\\' in username or _NUMERIC_USER.fullmatch(username + value[0]):
                continue
        if value[0] and not _SAFE_VALUE.fullmatch(value[0]):
            yield value.span()


def _entropy_score(value):
    if '%' in value:
        value = _PERCENT_ESCAPE.sub(lambda match: chr(int(match[1], 16)), value)
    length = len(value)
    if (length < ENTROPY_MIN_LENGTH or not _ENTROPY_ALPHABET.fullmatch(value)
            or _ENTROPY_PATH.search(value) or _ENTROPY_PROTECTED.fullmatch(value) or _ULID.fullmatch(value)
            or sum(bool(pattern.search(value)) for pattern in _ENTROPY_CLASSES) < 2):
        return None
    word_letters = sum(len(segment[0]) for segment in _WORD_SEGMENT.finditer(value)
                       if len(segment[0]) >= 3 and _WORD_VOWEL.search(segment[0]) and not _WORD_CONSONANTS.search(segment[0]))
    if 5 * word_letters >= 3 * length:
        return None
    repeated = sum(count * log2(count) for count in Counter(value).values())
    return (log2(length) - repeated / length) / log2(min(length, 64))


def _entropy_candidates(text):
    # Consume rejected candidates as well, so key=key=... is scanned once.
    position = 0
    while match := _ENTROPY_ASSIGNMENT.search(text, position):
        if not _left_boundary(text, match.start(), extra='./\\', word=_SK_WORD):
            position = match.start() + 1
            continue
        position = match.end()
        value = _ENTROPY_VALUE.match(text, position)
        if not value:
            continue
        position = value.end()
        start, end = value.span('value')
        quote = value['quote']
        if quote:
            if quote.startswith('\\'):
                end -= 1
            if end <= start or not text.startswith(quote, end):
                continue
        else:
            while end > start and (text[end - 1] == ')' or (
                text[end - 1] == '.' and (end < start + 2 or text[end - 2] != '/')
            )):
                end -= 1
        candidate = text[start:end]
        if match['fold'] and '=' in candidate.rstrip('='):
            continue
        score = _entropy_score(candidate)
        if score is not None:
            yield start, end, score


def _entropy_spans(text):
    for start, end, score in _entropy_candidates(text):
        if score >= ENTROPY_FRACTION:
            yield start, end


def _entropy_member(key, value):
    if isinstance(value, str) and _ENTROPY_NAME.fullmatch(key.strip()):
        score = _entropy_score(value)
        return score is not None and score >= ENTROPY_FRACTION
    return False


def _pem_spans(text):
    position = 0
    while begin := _PEM_BEGIN.search(text, position):
        end = _PEM_END.search(text, begin.end())
        if not end:
            break
        position = end.end()
        yield begin.start(), position


def _dsn_spans(text):
    position = 0
    while (separator := text.find('://', position)) >= 0:
        # Scheme runs cannot cross a separator. Userinfo stops at the first
        # slash, so it cannot rescan the userinfo of the next separator.
        start = None
        for index in range(separator - 1, position - 1, -1):
            character = text[index]
            if character not in _SCHEME_CHARS:
                break
            if character in _SCHEME_LETTERS:
                previous = text[index - 1] if index else ''
                if not (previous.isalnum() or previous == '_'):
                    start = index
        position = separator + 3
        if start is None:
            continue
        userinfo_end = _DSN_USERINFO.match(text, position).end()
        if text[userinfo_end:userinfo_end + 1] != '@' or text.find(':', position, userinfo_end) < 0:
            continue
        host = _DSN_HOST.match(text, userinfo_end + 1)
        if host:
            position = host.end()
            yield start, position


def _jwt_spans(text):
    position = 0
    while prefix := _JWT_PREFIX.search(text, position):
        if not _left_boundary(text, prefix.start(), word=_UNICODE_WORD):
            position = prefix.end()
            continue
        # A later prefix in the same run has the same tail and fewer characters.
        # Searching for the first prefix also preserves Python's Unicode boundary.
        position = _JWT_RUN.match(text, prefix.end()).end()
        if position - prefix.end() >= 8 and (tail := _JWT_TAIL.match(text, position)):
            position = tail.end()
            yield prefix.start(), position


def _redact_spans(text, spans):
    parts = []
    position = 0
    for start, end in spans:
        parts.extend((text[position:start], REDACTED))
        position = end
    return ''.join(parts) + text[position:] if parts else text


def strip_private(text):
    if not isinstance(text,str) or len(text)>MAX_TEXT:
        raise MemoryError('invalid_capture_text','Capture text exceeds its supported bound',422)
    parts=[]
    position=0
    depth=0
    changed=False
    for candidate in _CANDIDATE.finditer(text):
        tag=_TAG.match(text,candidate.start())
        if not tag:
            raise MemoryError('invalid_private_block','Private blocks must use balanced private tags',422)
        if not tag.group(1):
            if depth==0:
                parts.append(text[position:tag.start()])
            depth+=1
        else:
            if depth==0:
                raise MemoryError('invalid_private_block','Private blocks must use balanced private tags',422)
            depth-=1
            if depth==0:
                parts.append(PRIVATE)
                position=tag.end()
                changed=True
    if depth:
        raise MemoryError('invalid_private_block','Private blocks must use balanced private tags',422)
    parts.append(text[position:])
    return ''.join(parts),changed


class _ScanBudget:
    """One allowance for the decoded descendants of an original string."""

    def __init__(self, length):
        self.remaining = 4 * length

    def spend(self, length):
        self.remaining -= length
        if self.remaining < 0:
            raise MemoryError('invalid_capture_text', 'Serialized privacy input exceeds its scan budget', 422)


def _json_clean(value, nesting, budget, budget_only):
    nodes=0; changed=False
    def visit(item,depth=0,secret_after=None):
        nonlocal nodes,changed
        nodes+=1
        if nodes>10000 or depth>16:
            raise MemoryError('invalid_capture_text','Privacy input exceeds its supported bound',422)
        if isinstance(item,str):
            if secret_after is not None:
                _sanitize_text(item, nesting, budget, budget_only=True)
                changed = True
                return _sanitize_text(item[:secret_after] + REDACTED)[0]
            clean,redacted=_sanitize_text(item,nesting,budget,budget_only=budget_only); changed|=redacted; return clean
        if isinstance(item,list):
            if (not budget_only and item and isinstance(item[0], str)
                    and _CURL_COMMAND.fullmatch(item[0]) and all(isinstance(arg, str) for arg in item)):
                secrets = {index: begin for index, begin, _ in _curl_arg_passwords(enumerate(item[1:], 1))}
                return [visit(child, depth + 1, secrets.get(index)) for index, child in enumerate(item)]
            return [visit(child,depth+1) for child in item]
        if isinstance(item,dict):
            output={}
            for key,child in item.items():
                _sanitize_text(key, nesting, budget, budget_only=True)
                if (_secret_member(key, child)
                        or (not budget_only and _entropy_member(key, child))):
                    output[key]=REDACTED; changed=True
                else: output[key]=visit(child,depth+1)
            return output
        return item
    return visit(value),changed

def _sanitize_text(text, nesting=0, budget=None, *, budget_only=False):
    if nesting>8:
        raise MemoryError('invalid_capture_text','Serialized privacy input is too deeply nested',422)
    if nesting and budget is not None:
        budget.spend(len(text))
    original = text
    if budget_only:
        if len(text) > MAX_TEXT:
            raise MemoryError('invalid_capture_text', 'Capture text exceeds its supported bound', 422)
        changed = False
    else:
        text,changed=strip_private(text)
    if re.match(r'^[ \t\r\n\f\v]*[{[\"]',text):
        try: decoded=json.loads(text)
        except (ValueError,RecursionError): pass
        else:
            allowance = budget if budget is not None else _ScanBudget(len(original))
            clean,redacted=_json_clean(decoded,nesting+1,allowance,budget_only)
            if redacted and not budget_only: return json.dumps(clean,ensure_ascii=False,separators=(',',':')),True
    if budget_only:
        return text, False
    updated = _redact_spans(text, _pem_spans(text))
    changed = changed or updated != text
    text = updated
    updated = _redact_spans(text, _curl_argv_spans(text)) if '-' in text else text
    changed = changed or updated != text
    text = updated
    updated = _redact_spans(text, _curl_password_spans(text))
    changed = changed or updated != text
    text = updated
    updated = _redact_spans(text, _prefix_spans(text))
    changed = changed or updated != text
    text = updated
    for pattern, word in ((_OPENAI, _SK_WORD), (_AWS, _AWS_WORD), (_BEARER, _WORD), (_PROVIDER, _UNICODE_WORD)):
        updated = _redact_spans(text, _pattern_spans(text, pattern, word))
        changed = changed or updated != text
        text = updated
    updated = _redact_spans(text, _jwt_spans(text))
    changed = changed or updated != text
    text = updated
    updated = _redact_spans(text, _dsn_spans(text))
    changed = changed or updated != text
    text = updated
    if _PEM_BEGIN.search(text):
        raise MemoryError('invalid_private_key_block','Private key blocks must be complete before redaction',422)
    assigned_text, assigned = _assignments(text)
    updated = _redact_spans(assigned_text, _entropy_spans(assigned_text))
    return updated, changed or assigned or updated != assigned_text


def sanitize_payload(payload, *, scanned=None):
    """Optionally retain clear strings for a subsequent has_sensitive traversal."""
    result=copy.deepcopy(payload)
    changed=False
    def sanitize(value):
        nonlocal changed
        if isinstance(value,str):
            updated,redacted=_sanitize_text(value)
            changed=changed or redacted
            if scanned is not None and not redacted:
                scanned.add(value)
            return updated
        return value
    text_fields = ('title', 'content', 'problem', 'correction')
    list_fields = ('evidence', 'tags')
    for key in text_fields:
        if key in result:
            result[key]=sanitize(result[key])
    for key in list_fields:
        if isinstance(result.get(key),list):
            result[key]=[sanitize(value) for value in result[key]]
    facts=[]
    for fact in result.get('facts',[]) or []:
        drop=False
        if isinstance(fact,dict):
            for key in ('subject','predicate','object','evidence_quote'):
                if isinstance(fact.get(key),str):
                    cleaned,redacted=_sanitize_text(fact[key])
                    drop=drop or redacted
                    if scanned is not None and not redacted:
                        scanned.add(fact[key])
                    fact[key]=cleaned
        if drop:
            changed=True
            continue
        facts.append(fact)
    if 'facts' in result:
        result['facts']=facts
    if result.get('source') is not None:
        try:
            sensitive=has_sensitive(result['source'], scanned=scanned)
        except MemoryError as exc:
            if exc.code not in {'invalid_private_block','invalid_private_key_block'}:
                raise
            sensitive=True
        if sensitive:
            raise MemoryError('sensitive_source_requires_review','Sensitive source metadata requires privacy review',422)
    # Classification and structured metadata keep their values. Their keys and
    # strings still need the same scan bounds as the redacted fields.
    metadata = {key: value for key, value in result.items()
                if key not in (*text_fields, *list_fields, 'facts', 'source')}
    if metadata:
        has_sensitive(metadata, scanned=scanned)
    return result,changed


def redact_log(text):
    """One string for a log line, with the capture rules applied. Never raises: text the rules cannot parse is hidden whole."""
    try:
        original = str(text)
        scanned = _sanitize_text(original[:4096])[0]
        if _LOG_TOKEN_CHARACTER.match(original, 4096):
            scanned = scanned.rstrip(_LOG_TOKEN_CHARACTERS)
        if _LOG_TOKEN_CHARACTER.match(scanned, 2000):
            return scanned[:2000].rstrip(_LOG_TOKEN_CHARACTERS)
        return scanned[:2000]
    except (MemoryError,RecursionError):
        return REDACTED


def has_sensitive(value, *, scanned=None):
    """Always validate the tree and named members. Reuse completed text scans."""
    pending=[(value,0)]
    visited=0
    sensitive=False
    while pending:
        current,depth=pending.pop()
        visited+=1
        if visited>10000 or depth>16:
            raise MemoryError('invalid_capture_text','Privacy input exceeds its supported bound',422)
        if isinstance(current,str):
            if scanned is None or current not in scanned:
                redacted = _sanitize_text(current)[1]
                sensitive |= redacted
                if scanned is not None and not redacted:
                    scanned.add(current)
        elif isinstance(current,dict):
            for key,item in current.items():
                name = str(key)
                _sanitize_text(name, budget_only=True)
                if (_secret_member(name, item)
                        or _entropy_member(name, item)):
                    sensitive = True
                else:
                    pending.append((item,depth+1))
        elif isinstance(current,(list,tuple)):
            pending.extend((item,depth+1) for item in current)
    return sensitive
