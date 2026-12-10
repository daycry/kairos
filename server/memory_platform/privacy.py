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
_OPENAI=re.compile(r'(?<![A-Za-z0-9_-])sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}(?![A-Za-z0-9_-])')
_AWS=re.compile(r'(?<![A-Z0-9])AKIA[A-Z0-9]{16}(?![A-Z0-9])')
_BEARER=re.compile(r'\bBearer[ \t]+(?:eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}|[A-Za-z0-9._~+/=-]{16,})',re.IGNORECASE | re.ASCII)
_PROVIDER=re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[baprs]-[A-Za-z0-9-]{16,}|AIza[A-Za-z0-9_-]{30,})')
_TOKEN_PREFIX = re.compile(
    r'(?:sk_live_[A-Za-z0-9]{24,}|sk_test_[A-Za-z0-9]{24,}|rk_live_[A-Za-z0-9]{24,}'
    r'|glpat-[A-Za-z0-9_-]{20,}|hf_[A-Za-z0-9]{30,}|npm_[A-Za-z0-9]{36,}|mp_[A-Za-z0-9_-]{43,})'
)
_CURL_MARKER = re.compile(
    r'(?P<command>(?i:curl(?:\.exe)?))(?=[ \t\f\v\\])|(?:^|(?<=[ \t\r\n\f\v]))(?P<option>--user(?:[ \t]+|=)|-[sSvqfkiILgGNnROWZ#]*u[ \t]*)|\\\r?\n|[\r\n;&|]',
    re.ASCII,
)
_CURL_USER = re.compile(r'''(?P<quote>["']?)[^ \t\r\n\f\v:'"\\;&|<>]+:''')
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
_JWT_PREFIX = re.compile(r'\beyJ')
_JWT_RUN = re.compile(r'[A-Za-z0-9_-]*')
_JWT_TAIL = re.compile(r'\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}')
_SECRET_NAME=re.compile(r'(?:^|_)(?:password|passwd|pwd|passphrase|secret|token|credentials?|api_?key|access_?key(?:_id)?|secret_access_key|access_token|client_secret|private_key|connection_string|authorization|cookie|dsn)$|^pgpassword$',re.IGNORECASE | re.ASCII)
_NAME_INITIAL = frozenset(_SCHEME_LETTERS + '_')
_NAME_CHARS = _NAME_INITIAL | frozenset('0123456789.-')
_NAME_QUOTES = frozenset(('"', "'"))
_HEX_CHARS = frozenset('0123456789abcdefABCDEF')
_ASSIGNMENT_SEPARATOR = re.compile(r'''[A-Za-z0-9_.'"-][ \t\r\n\f\v]*([:=])[ \t\r\n\f\v]*''')
_NAMED_SECRET_SUFFIX = re.compile(r'_(?:key|pass)\Z', re.IGNORECASE | re.ASCII)
_NON_SECRET_KEYS = frozenset(name + '_key' for name in (
    'public', 'cache', 'partition', 'foreign', 'idempotency', 'primary',
    'sort', 'hash', 'range', 'row', 'cluster',
))
_ASCII_SPACE = ' \t\r\n\f\v'
_PASS_SUFFIX = re.compile(r'_pass\Z', re.IGNORECASE | re.ASCII)
_PASS_BOOLEAN = re.compile(r'(?:true|false)(?=[ \t\f\v]*(?:\Z|[\r\n,;&}\]]))', re.IGNORECASE | re.ASCII)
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
    r'''(?<![A-Za-z0-9_./\\-])(?P<namequote>\\["']|["'\x60]|)(?:'''
    + _ENTROPY_CONTEXT + r''')(?P=namequote)[ \t\f\v]*(?:=>?[ \t\f\v]*|:[ \t\f\v]*(?P<fold>\r?\n[ \t]+)?)'''
    r'''(?P<quote>\\["']|["'\x60]|)(?P<value>[^ \t\r\n\f\v"'\x60,;<>}\]&]+)''',
    re.IGNORECASE | re.ASCII,
)
_ENTROPY_ALPHABET = re.compile(r'[A-Za-z0-9+/_=-]+')
_ENTROPY_PATH = re.compile(r'^(?:/|\./|~/|(?:[a-z][a-z0-9_-]{2,}/){2})|//|/\.|(?:^|/)[^/]+\.[A-Za-z0-9]+(?:/|$)')
_ENTROPY_PROTECTED = re.compile(
    r'[0-9a-f]+|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}|[0-9A-HJKMNP-TV-Z]{26}', re.IGNORECASE | re.ASCII,
)
_ENTROPY_CLASSES = tuple(map(re.compile, ('[A-Z]', '[a-z]', '[0-9]')))


def _normalize_name(key):
    key = re.sub(r'(?<!\\)\\+u([0-9a-fA-F]{4})', lambda m: chr(int(m[1], 16)), key)
    return re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', key).replace('.', '_').replace('-', '_')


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
                if text[start] in _NAME_INITIAL and (not start or text[start - 1] not in _NAME_CHARS):
                    name_start = start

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
        if separator == '=' and normalized.lower() == 'credential' and text[begin:begin + 1] == '>':
            begin += 1
            while begin < len(text) and text[begin] in ' \t\f\v':
                begin += 1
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
                if scalar[0] == 'null':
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
        if pass_name and text[begin:end].lower() in ('true', 'false'):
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


def _left_boundary(text, start, extra=''):
    if not start:
        return True
    previous = text[start - 1]
    if not (previous.isalnum() or previous in '_-' + extra):
        return True
    return (
        (start >= 2 and text[start - 2] == '\\' and previous in 'ntr"\\')
        or text[max(0, start - 3):start] in ('%22', '%27')
        or (start >= 2 and text[start - 2:start] == ':-')
    )


def _prefix_spans(text):
    for match in _TOKEN_PREFIX.finditer(text):
        start, end = match.span()
        after = text[end] if end < len(text) else ''
        if _left_boundary(text, start) and not (after.isalnum() or after in ('_', '-')):
            yield start, end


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
            if not marker[0].startswith('\\'):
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
        if not curl and _NUMERIC_USER.fullmatch(user[0][len(user['quote']):] + value[0]):
            continue
        if value[0] and not _SAFE_VALUE.fullmatch(value[0]):
            yield value.span()


def _entropy_score(value):
    length = len(value)
    if (length < ENTROPY_MIN_LENGTH or not _ENTROPY_ALPHABET.fullmatch(value)
            or _ENTROPY_PATH.search(value) or _ENTROPY_PROTECTED.fullmatch(value)
            or sum(bool(pattern.search(value)) for pattern in _ENTROPY_CLASSES) < 2):
        return None
    repeated = sum(count * log2(count) for count in Counter(value).values())
    return (log2(length) - repeated / length) / log2(min(length, 64))


def _entropy_candidates(text):
    # Consume rejected candidates as well, so key=key=... is scanned once.
    for match in _ENTROPY_ASSIGNMENT.finditer(text):
        start, end = match.span('value')
        quote = match['quote']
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
    if isinstance(value, str) and _ENTROPY_NAME.fullmatch(key):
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
    def visit(item,depth=0):
        nonlocal nodes,changed
        nodes+=1
        if nodes>10000 or depth>16:
            raise MemoryError('invalid_capture_text','Privacy input exceeds its supported bound',422)
        if isinstance(item,str):
            clean,redacted=_sanitize_text(item,nesting,budget,budget_only=budget_only); changed|=redacted; return clean
        if isinstance(item,list): return [visit(child,depth+1) for child in item]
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
    updated = _redact_spans(text, _curl_password_spans(text))
    changed = changed or updated != text
    text = updated
    updated = _redact_spans(text, _prefix_spans(text))
    changed = changed or updated != text
    text = updated
    for pattern in (_OPENAI, _AWS, _BEARER, _PROVIDER):
        updated = pattern.sub(REDACTED, text)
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


def sanitize_payload(payload):
    result=copy.deepcopy(payload)
    changed=False
    def sanitize(value):
        nonlocal changed
        if isinstance(value,str):
            updated,redacted=_sanitize_text(value)
            changed=changed or redacted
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
                    fact[key]=cleaned
        if drop:
            changed=True
            continue
        facts.append(fact)
    if 'facts' in result:
        result['facts']=facts
    if result.get('source') is not None:
        try:
            sensitive=has_sensitive(result['source'])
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
        has_sensitive(metadata)
    return result,changed


def redact_log(text):
    """One string for a log line, with the capture rules applied. Never raises: text the rules cannot parse is hidden whole."""
    try:
        return _sanitize_text(str(text)[:8192])[0][:2000]
    except (MemoryError,RecursionError):
        return REDACTED


def has_sensitive(value):
    pending=[(value,0)]
    visited=0
    sensitive=False
    while pending:
        current,depth=pending.pop()
        visited+=1
        if visited>10000 or depth>16:
            raise MemoryError('invalid_capture_text','Privacy input exceeds its supported bound',422)
        if isinstance(current,str):
            sensitive |= _sanitize_text(current)[1]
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
