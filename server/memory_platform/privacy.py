"""Bounded, deterministic capture redaction; not a universal secret detector.

Only explicit private blocks and recognizable credential formats are covered.
Approved sources are reviewed, never silently rewritten by this module.
"""
import copy
from collections import Counter
from itertools import islice
from bisect import bisect_left
from heapq import merge
from operator import itemgetter
import re
import json
from contextvars import ContextVar
from math import log2

from .errors import MemoryError

MAX_TEXT=1_048_576
PRIVATE='[PRIVADO]'
REDACTED='[REDACTADO]'
_CANDIDATE=re.compile(r'<[ \t\r\n\f\v]*(?:/[ \t\r\n\f\v]*)?private\b',re.IGNORECASE | re.ASCII)
_TAG=re.compile(r'<[ \t\r\n\f\v]*(?:(/)[ \t\r\n\f\v]*)?private[ \t\r\n\f\v]*>',re.IGNORECASE | re.ASCII)
_CLOSER=re.compile(r'<[ \t\r\n\f\v]*/',re.ASCII)
# A tag cut by the end of the text: nothing after `private` but the end, or white space and the start of its attributes.
_CUT_TAG=re.compile(r'<[ \t\r\n\f\v]*(?:/[ \t\r\n\f\v]*)?private(?:[ \t\r\n\f\v][^<>]*)?\Z',re.IGNORECASE | re.ASCII)
_PEM_BEGIN=re.compile(r'-----BEGIN (?:(?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY|PGP PRIVATE KEY BLOCK)-----')
_PEM_END=re.compile(r'-----END (?:(?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY|PGP PRIVATE KEY BLOCK)-----')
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
_CURL_WRAPPERS = frozenset(('sudo', 'env'))
_CURL_LONG = r'--(?:proxy-)?user'
_CURL_SHORT = r'-[A-Za-z0-9#]*?[uU]'
_CURL_MARKER = re.compile(
    r'(?P<command>(?i:curl(?:\.exe)?))(?=[ \t\f\v\\\x60^])'
    r'|(?:^|(?<=[ \t\r\n\f\v]))(?P<option>' + _CURL_LONG + r'(?:[ \t]+|=)|' + _CURL_SHORT + r'[ \t]*)'
    r'''|(?:^|(?<=[ \t\r\n\f\v]))(?:-d[ \t]*|--data(?:-[a-z]+)?(?:[ \t]+|=))(?P<data>["'])'''
    r'''|(?P<continued>[\\\x60^]\r?\n)|[\r\n;&|]''', re.ASCII,
)
_CURL_USER = re.compile(r'''(?P<quote>["']?)[^ \t\r\n\f\v:'";&|<>]*:''')
# After sudo or env, wrapper options, assignments and values can precede curl.
# A list that starts inside a quoted item fails at its first item, so scans do not overlap.
_CURL_ARGV = re.compile(
    r"""\[[ \t\r\n]*(?:(?P<wrapper>["'])(?i:(?:[^"'\r\n]*[/\\])?(?:sudo|env))(?P=wrapper)[ \t\r\n]*,[ \t\r\n]*"""
    r"""(?:(?P<item>["'])[^"'\r\n]*(?P=item)[ \t\r\n]*,[ \t\r\n]*)*?)?"""
    r"""(?P<quote>["'])(?i:(?:[^"'\r\n]*[/\\])?curl(?:\.exe)?)(?P=quote)(?=[ \t\r\n]*,)""",
    re.ASCII,
)
_CURL_SPLIT_USER = re.compile(r"""(?P<quote>["'])[^ \t\r\n\f\v'";&|<>]*(?P=quote):""")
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
_CURL_CLEAN_PASSWORD = re.compile(
    r'''\[(?:REDACTED|REDACTADO)\](?=\\|$|[ \t\r\n\f\v"';&|<>])''', re.IGNORECASE | re.ASCII,
)
_NUMERIC_USER = re.compile(r'[0-9]+:[0-9]+\Z')
_BASIC_SCHEME = re.compile(r'(?:Basic|Bearer|Token)[ \t]+', re.IGNORECASE | re.ASCII)
_BASIC_VALUE = re.compile(r'''[A-Za-z0-9+/]+={0,2}(?=$|[ \t\r\n\f\v,;&}\]"'])''')
# A continuation has a full base64 quantum and an indentation or padding signal.
_BASIC_CONTINUATION = re.compile(r'(?:\r\n|[\r\n])([ \t]*)([A-Za-z0-9+/]{8,}={0,2})(?=[ \t]*(?:[\r\n]|$))')
_JWT_PREFIX = re.compile('eyJ')
_JWT_RUN = re.compile(r'[A-Za-z0-9_-]*')
_JWT_TAIL = re.compile(r'\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}')
_SECRET_NAME=re.compile(r'^_auth$|(?:^|_)(?:password|passwd|pwd|passphrase|secret|token|credentials?|api_?key|access_?key(?:_id)?|secret_access_key|access_token|client_secret|private_key|connection_string|authorization|cookie|dsn)$|^pgpassword$',re.IGNORECASE | re.ASCII)
_NAME_INITIAL = frozenset(_SCHEME_LETTERS + '_')
_NAME_CHARS = _NAME_INITIAL | frozenset('0123456789.-')
_FLAG_ASSIGNMENT = re.compile(
    r'(?<![^ \t\r\n\f\v"\';({=])(?P<dash>--?)(?P<name>[A-Za-z_][A-Za-z0-9_.-]{2,127})'
    r'(?:(?P<equals>=)|[ \t]+(?=[^=\s]))', re.ASCII,
)
_DEFAULT_ASSIGNMENT = re.compile(r'\$\{[A-Za-z_][A-Za-z0-9_]*:-(?P<name>[A-Za-z_][A-Za-z0-9_.-]{2,127})=')
_NAME_QUOTES = frozenset(('"', "'"))
_HEX_CHARS = frozenset('0123456789abcdefABCDEF')
# A no-break space (U+00A0, U+202F) or an ideographic space (U+3000) can
# surround the separator. The full-width equals sign and colon (U+FF1D,
# U+FF1A) and the small equals sign (U+FE66) act as a plain equals sign, and
# += appends a value as = assigns it.
_ASSIGNMENT_SEPARATOR = re.compile(
    r'''[A-Za-z0-9_.'"-][ \t\r\n\f\v\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]*(?:\+(?==))?(=>|[=:\uff1d\uff1a\ufe66])'''
    r'''[ \t\r\n\f\v\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]*''')
_WIDE_SEPARATORS = {'\uff1d': '=', '\uff1a': '=', '\ufe66': '='}
# Named forms without a separator after the name. Each one yields the same
# tuple as an assignment, so the value rules (quotes, placeholders) still apply.
_FORM_NAME = r'(?P<name>[A-Za-z_][A-Za-z0-9_.-]{2,127})'
# os.environ['NAME'] = v, process.env["NAME"] = v, ENV['NAME'] = v, and += v.
_INDEXED_ASSIGNMENT = re.compile(
    r'''\[[ \t]*(?P<quote>["'])''' + _FORM_NAME + r'''(?P=quote)[ \t]*\][ \t\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]*(?:\+|\|\||&&)?[=\uff1d\ufe66](?![=~])[ \t\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]*''')
# setenv('NAME', 'v'), os.Setenv, putenv, env::set_var, SetEnvironmentVariable,
# setdefault and System.setProperty.
_SETTER_CALL = re.compile(
    r'''(?<![A-Za-z0-9_])(?:ENV\.(?:store|fetch)|environ\.get|getenv|setenv|putenv|set_var|SetEnvironmentVariable|setdefault|setProperty)[ \t]*\([ \t]*'''
    r'''(?P<quote>["'])''' + _FORM_NAME + r'''(?P=quote)[ \t]*,[ \t]*(?=["'])''',
    re.IGNORECASE | re.ASCII,
)
# set NAME v (cmd, fish with short or long flags), SET NAME v (cmd) and setenv NAME v (csh) at the start of a
# command. `set` takes only an upper-case environment name without a flag, so that prose keeps its words.
_SHELL_SET = re.compile(
    r'(?:^|(?<=[\r\n;&|(]))[ \t]*(?P<command>set|setenv|setx|SET|SETENV|SETX)(?P<flags>(?:[ \t]+--?[A-Za-z][A-Za-z-]*)*)[ \t]+'
    r'(?P<name>[A-Za-z_][A-Za-z0-9_]{2,127})[ \t]+(?=[^ \t\r\n=])'
)
# SET NAME=a b (cmd): the value is the rest of the line, or up to & or |.
_CMD_SET = re.compile(
    r'(?:^|(?<=[\r\n&(]))[ \t]*(?:set|SET)[ \t]+(?:/[Aa][ \t]+)?(?P<name>[A-Za-z_][A-Za-z0-9_]{2,127})=(?=[^\r\n])'
)
_CMD_END = re.compile(r'[\r\n&|]')
_LINE_END_CHARS = re.compile(r'[\r\n]')
# A .pgpass line, host:port:database:user:password, whose password is the rest of the line.
_PGPASS = re.compile(
    r'(?:^|(?<=[\r\n]))[ \t]*(?P<name>(?=[^:\s]*[A-Za-z*.])[^:\s]+:(?:[0-9]+|\*):[^:\s]+:[^:\s]+):(?=[^\r\n])'
)
# A .netrc entry: machine HOST or default, with login, account and port, and its password.
_NETRC = re.compile(
    r'(?:^|(?<=[ \t\r\n]))(?:machine[ \t]+\S+|default(?=[ \t\r\n]+(?:login|account)\b))'
    r'(?:[ \t\r\n]+(?:login|account|port)[ \t\r\n]+\S+)*[ \t\r\n]+(?P<name>password)[ \t\r\n]+(?=\S)'
)
# npm config set //registry/:_authToken v, yarn config set npmAuthToken v and aws configure set aws_secret_access_key v.
_CONFIG_SET = re.compile(
    r'(?<![A-Za-z0-9_-])(?:(?:npm|yarn|pnpm)[ \t]+config|aws[ \t]+configure)[ \t]+set[ \t]+(?:--?[A-Za-z-]+[ \t]+)*'
    r'(?:[^\s=]*[:/])?(?P<name>[A-Za-z_][A-Za-z0-9_.-]{2,127})[ \t]+(?=[^ \t\r\n=])'
)
# openssl -pass pass:v, -passin pass:v and -passout pass:v.
_OPENSSL_PASS = re.compile(r'''(?<![A-Za-z0-9_-])(?P<name>-pass(?:in|out)?)[ \t]+["']?pass:''')
# Commands that take the password in a flag: sshpass -p v, docker login -p v and mysql -pv.
_PASSWORD_FLAG = re.compile(
    r'''(?<![A-Za-z0-9_-])(?:sshpass|(?:docker|podman)[ \t]+login)(?![A-Za-z0-9_-])[^\r\n;&|]{0,512}?(?P<name>[ \t]-p)[ \t]+(?=[^ \t\r\n-])'''
    r'''|(?<![A-Za-z0-9_-])mysql(?:admin|dump)?(?![A-Za-z0-9_-])[^\r\n;&|]{0,512}?(?P<name2>[ \t]-p)(?=[^ \t\r\n])''',
)
# ENV NAME value and ARG NAME value (Dockerfile): the rest of the line is the value.
_DOCKER_ENV = re.compile(
    r'(?:^|(?<=[\r\n]))[ \t]*(?i:ENV|ARG)[ \t]+(?P<name>[A-Za-z_][A-Za-z0-9_]{2,127})[ \t]+(?=[^= \t\r\n])'
)
# ENV.fetch("NAME") { "v" } and ENV.fetch('NAME') do "v" end (Ruby): the default is a value.
_ENV_FETCH_BLOCK = re.compile(
    r'''(?<![A-Za-z0-9_])ENV\.fetch[ \t]*\([ \t]*(?P<quote>["'])''' + _FORM_NAME
    + r'''(?P=quote)[ \t]*\)[ \t]*(?:\{|do\b)[ \t\r\n]*(?:\|[^|\r\n]*\|[ \t\r\n]*)?(?=["'])''',
    re.ASCII,
)
# A command substitution inside an unquoted value.
_SUBSTITUTION = re.compile(r'\$\(|`')
_SUBSTITUTION_TOKEN = re.compile(r'''"(?:[^"\\]|\\.)*"|'[^']*'|\\.|[()]''', re.DOTALL)
# Set-Item -Path Env:NAME -Value v and New-Item Env:NAME v (PowerShell).
_ENV_ITEM = re.compile(
    r'''(?<![A-Za-z0-9_-])(?:Set|New|Add)-(?:Item|Content)[ \t]+(?:-(?:Path|LiteralPath)[ \t]+)?(?P<quote>["']?)Env:[\\/]?'''
    + _FORM_NAME + r'''(?P=quote)[ \t]+(?:-Value[ \t]+)?(?=[^ \t\r\n])''',
    re.IGNORECASE | re.ASCII,
)
# Set-Item -Value v -Path Env:NAME: the value comes first, and the match ends where it begins.
_ENV_ITEM_VALUE_FIRST = re.compile(
    r'''(?<![A-Za-z0-9_-])(?:Set|New|Add)-(?:Item|Content)[ \t]+(?:-Force[ \t]+)*-Value[ \t]+'''
    r'''(?=(?:"[^"\r\n]*"|'[^'\r\n]*'|[^ \t\r\n"']+)[ \t]+-(?:Path|LiteralPath)[ \t]+["']?Env:[\\/]?'''
    + _FORM_NAME + r''')''',
    re.IGNORECASE | re.ASCII,
)
# ${env:NAME} = v (PowerShell).
_BRACED_ENV = re.compile(
    r'''\$\{env:''' + _FORM_NAME + r'''\}[ \t\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]*\+?=(?![=~])'''
    r'''[ \t\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]*''',
    re.IGNORECASE | re.ASCII,
)
# The words of a fish list after `set -x NAME`: every one is an element.
_SET_WORD = re.compile(r'''"(?:[^"\\\r\n]|\\.)*"?|'[^'\r\n]*'?|[^ \t\r\n;&|"']+''')
_SET_GAP = re.compile(r'[ \t]+')
# <add key="NAME" value="v"/> and <param name="NAME" value="v"/>.
_XML_SETTING = re.compile(
    r'''(?<![A-Za-z0-9_:.-])(?:key|name)[ \t\r\n]*=[ \t\r\n]*(?P<quote>["'])''' + _FORM_NAME
    + r'''(?P=quote)(?:[ \t\r\n]+[A-Za-z_][A-Za-z0-9_:.-]*[ \t\r\n]*=[ \t\r\n]*(?:"[^"<>]*"|'[^'<>]*')){0,16}'''
    + r'''[ \t\r\n]+value[ \t\r\n]*=[ \t\r\n]*(?=["'])''',
    re.IGNORECASE | re.ASCII,
)
# Comments between a start tag and its text.
_XML_COMMENTS = r'(?:[ \t\r\n]*<!--[^<>]{0,256}-->)*'
_XML_COMMENTS_RUN = re.compile(r'(?:[ \t\r\n]*<!--[^<>]{0,256}-->)+')
# <NAME>v</NAME> and <ns:NAME>v</ns:NAME>: an element whose text runs straight
# to its own closing tag.
_XML_ELEMENT = re.compile(
    r'<(?P<prefix>(?:[A-Za-z_][A-Za-z0-9_.-]{0,63}:)?)' + _FORM_NAME
    + r'(?:[ \t\r\n][^<>]*)?(?<!/)>(?=' + _XML_COMMENTS + r'[ \t\r\n]*<!\[CDATA\[|' + _XML_COMMENTS
    + r'[^<]*(?:<!--[^<>]{0,256}-->[^<]*)*</(?P=prefix)(?P=name)[ \t\r\n]*>)')
# <property name="NAME">v</property>, <entry key="NAME">v</entry> and
# <add value="v" key="NAME"/>: a start tag with attributes, read one tag at a time.
_XML_START_TAG = re.compile(r'<(?P<tag>[A-Za-z_][A-Za-z0-9_.:-]{0,127})[ \t\r\n](?P<attributes>[^<>]*)>')
_XML_KEY_HINT = re.compile(r'(?:key|name|property)[ \t\r\n]*=', re.IGNORECASE | re.ASCII)
_XML_KEY_VALUE = re.compile(r'(?:[A-Za-z_][A-Za-z0-9_.-]*:)?' + _FORM_NAME, re.ASCII)
# One attribute of a start tag: its name and its value, quoted or not (up to white space or the end of the tag).
_XML_ATTRIBUTE = re.compile(
    r'''(?P<name>[A-Za-z_][A-Za-z0-9_:.-]*)(?:[ \t\r\n]*=[ \t\r\n]*(?P<value>"[^"]*"|'[^']*'|[^ \t\r\n"']+?(?=/?(?:[ \t\r\n]|\Z))))?''',
    re.ASCII,
)
# An unquoted attribute value in the text: up to white space, or the > of the tag with its / before it.
_XML_UNQUOTED = re.compile(r'''[^ \t\r\n"'<>]+?(?=/?(?:[ \t\r\n>]|\Z))''')
# The next piece of markup inside an element: a closing tag, a start tag (maybe self-closing), a comment or CDATA.
_XML_TOKEN = re.compile(
    r'<(?:/[ \t\r\n]*(?P<closing>[A-Za-z_][A-Za-z0-9_.:-]{0,127})[ \t\r\n]*>'
    r'|(?P<opening>[A-Za-z_][A-Za-z0-9_.:-]{0,127})(?:[ \t\r\n][^<>]*|/)?>'
    r'|(?P<comment>!--)|!\[CDATA\[)')
_XML_SPACE = re.compile(r'[ \t\r\n]*')
_NOT_BLANK = re.compile(r'[^ \t\r\n]')
# HTML elements without content: a start tag with a key attribute does not open a text of its own, and the next
# element is its sibling. (A closing tag of the same name right after the text still counts, as in <param name=x>v</param>.)
_HTML_VOID = frozenset(('area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'))
_XML_WALK = 12  # tokens read inside an element named by an attribute
_NAMED_SECRET_SUFFIX = re.compile(r'_(?:key|pass)\Z', re.IGNORECASE | re.ASCII)
_NON_SECRET_KEYS = frozenset(name + '_key' for name in (
    'public', 'cache', 'partition', 'foreign', 'idempotency', 'primary',
    'sort', 'hash', 'range', 'row', 'cluster',
))
_ASCII_SPACE = ' \t\r\n\f\v'
_PASS_SUFFIX = re.compile(r'_pass\Z', re.IGNORECASE | re.ASCII)
_PASS_BOOLEAN = re.compile(r'(?:true|false)(?=\Z|[ \t\r\n\f\v;,)}\]&])', re.IGNORECASE | re.ASCII)
_SAFE_VALUE=re.compile(r'^(?:\[(?:REDACTED|REDACTADO)\]|REDACTED|REDACTADO|changeme|replace[_ -]?me|example-placeholder-value|<(?:REDACTED|SECRET|PASSWORD|TOKEN|API_KEY|YOUR_[A-Z_]+)>|\$\{[A-Za-z_][A-Za-z0-9_]*\})$',re.IGNORECASE | re.ASCII)
# A placeholder is the whole value: the end of the text, a separator or a closing quote follows it. Text after it
# belongs to the value, so `[REDACTED]hunter2xyz` is a value.
_ASSIGNMENT_PLACEHOLDER = re.compile(
    r"""(?:\[(?:REDACTED|REDACTADO)\]|\$\{[A-Za-z_][A-Za-z0-9_]*\})(?=$|[ \t\r\n\f\v,;)&}\]<>"']|\\+["']|\\[nrtfv])""",
    re.IGNORECASE | re.ASCII,
)
_ASSIGNMENT_QUOTE = re.compile(r"""(\\*)(["'])""")
_MARKER_OPEN = re.compile(r'\[(?:REDACTED|REDACTADO)', re.IGNORECASE | re.ASCII)
# What can follow a quote that closes an outer string. Any other character means that the quote opens a string
# glued to the value, after a prefix, a placeholder or text: `f"x"`, `${X}"x"`, `abc"x"`.
_QUOTE_CLOSERS = frozenset(_ASCII_SPACE + ',;&}])>|:<\\')
_PLACEHOLDER_OPEN = re.compile(r'\$\{[A-Za-z_][A-Za-z0-9_]*')
_ASSIGNMENT_END = re.compile(r"""[ \t\r\n\f\v;,)&}\]"']""")
_QUOTED_NAME_AHEAD = re.compile(
    r'''["'](?:[A-Za-z0-9_.-]|\\+u[0-9a-fA-F]{4}){3,128}\\*["'][ \t\r\n\f\v]*(?:=>|[=:])'''
)
_JSON_SCALAR = re.compile(r'(?:-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?|true|false|null)(?=[ \t\r\n]*[,}])')
ENTROPY_FRACTION = 0.84
ENTROPY_MIN_LENGTH = 24
_ENTROPY_CONTEXT = r'key|auth|sig|signature|hmac|pat|credential'
_ENTROPY_NAME = re.compile(_ENTROPY_CONTEXT, re.IGNORECASE | re.ASCII)
_ENTROPY_ASSIGNMENT = re.compile(
    r'''(?P<namequote>\\["']|["'\x60]|)(?:'''
    + _ENTROPY_CONTEXT + r''')(?P=namequote)[ \t\f\v]*(?:(?:=>?|%3d)[ \t\f\v]*|(?P<colon>:)[ \t\f\v]*(?P<fold>\r?\n[ \t]+)?)''',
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
_YAML_PROPERTY = re.compile(r'(?:[&!][^ \t\r\n\f\v,\[\]{}]+[ \t]+)+')
_YAML_BLOCK = re.compile(r'[|>](?:([1-9])[+-]?|[+-]([1-9])?)?[ \t]*(?:#[^\r\n]*)?\r?\n')
_LINE_END = re.compile(r'\r?\n')
_YAML_BREAK = re.compile(r'[\r\n]')
_YAML_LINE_INDENT = re.compile(r'[ \t]*')
_YAML_ITEM = re.compile(r'-(?=[ \t\r\n]|\Z)')
_YAML_SAME_LINE_ITEM = re.compile(r'-[ \t]+(?=[^ \t\r\n])')
_YAML_TAIL_PROPERTY = re.compile(r'[&!][^ \t\r\n\f\v,\[\]{}]+[ \t]*')
_YAML_EMPHASIS = re.compile(r'\*+[ \t]*')
_YAML_FIELD_QUOTE = re.compile(r'''(?<!\\)\\*["']''')
_YAML_VALUE_OPENERS = re.compile(r'(?:-[ \t]+)*[\[{ \t]*')
_CSI_ESCAPES = r'\x1b|\\(?:u001[bB]|x1[bB]|e|033)'
_ESCAPED_CSI = re.compile(r'(?:(?:' + _CSI_ESCAPES + r')\[|\x9b)[ -?]*[@-~]')
_ENCODED_BOUNDARIES = re.compile(
    r'[%](?:25(?=[0-9a-fA-F]{2})|[0-9a-fA-F]{2}|[uU][0-9a-fA-F]{4})'
    r'|\\(?:[abfnrtv"]|x[0-9a-fA-F]{2}|u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8})'
)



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


def _escaped_name(text, starts, end):
    """Classify suffixes of one decoded name without normalizing growing substrings."""
    tail = ''
    following = end
    for start in reversed(starts):
        # Candidates start outside Unicode escapes, so each chunk decodes on its own.
        part = _NAME_ESCAPES.sub(lambda m: chr(int(m[1], 16)), text[start:following])
        following = start
        camel = tail and 'A' <= tail[0] <= 'Z' and (
            'a' <= part[-1] <= 'z' or '0' <= part[-1] <= '9'
        )
        normalized = _CAMEL_CASE.sub(r'\1_\2', part).replace('.', '_').replace('-', '_')
        tail = (normalized + ('_' if camel else '') + tail).rstrip()
        # Every secret name ends in one of these ASCII letters.
        if not tail or tail[-1].lower() not in 'delgnsty':
            break
        if _secret_name(tail):
            return start, tail
        # The longest secret name and non-secret exception are shorter than this tail.
        if len(tail) >= 32:
            break
    return None


def _flag_names(text, pattern):
    if '-' not in text:
        return
    for match in pattern.finditer(text):
        equals = pattern is _DEFAULT_ASSIGNMENT or match['equals']
        if not equals and match['dash'] != '--':
            continue
        name_start, end = match.span('name')
        name = text[name_start:end]
        if pattern is _FLAG_ASSIGNMENT and match['dash'] == '-' and name.startswith('D') and (
                '.' in name or secret_name(name[1:])):
            # A Java property name can be a secret name with or without dotted segments.
            name_start += 1
        yield match.start(), name_start, end, match.end(), '=', None


def _name_boundaries(text):
    if not any(c in text for c in ('\\', '%', '\x1b', '\x9b')):
        return set()
    ends = set()
    for match in _ENCODED_BOUNDARIES.finditer(text):
        ends.add(match.end())
        if match[0] == '%25':
            digits = text[match.end():match.end() + 2]
            if len(digits) == 2 and all(character in _HEX_CHARS for character in digits):
                ends.add(match.end() + 2)
    ends.update(match.end() for match in _ESCAPED_CSI.finditer(text))
    return ends


def _assignment_names(text):
    boundaries = _name_boundaries(text)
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
        escaped_starts = []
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
                elif (start in boundaries and not (
                    start >= 6 and text.startswith('\\u', start - 6)
                    and all(character in _HEX_CHARS for character in text[start - 4:start])
                    and chr(int(text[start - 4:start], 16)) in _NAME_CHARS
                )):
                    escaped_starts.append(start)

        normalized = None
        if escaped_starts and (escaped := _escaped_name(text, escaped_starts[::-1], end)):
            name_start, normalized = escaped
        if name_start is None:
            continue
        match_start = name_start
        if name_start and text[name_start - 1] in _NAME_QUOTES:
            match_start = _backslash_start(text, name_start - 1)
            if match_start and text[match_start - 1] in _NAME_CHARS:
                match_start += 1
        yield (match_start, name_start, end, separator.end(),
               _WIDE_SEPARATORS.get(separator[1], separator[1]), normalized)


def _named_forms(text):
    """Names whose value follows a call, an index, a shell command or XML."""
    forms = []
    patterns = []
    if '[' in text:
        patterns.append((_INDEXED_ASSIGNMENT, '='))
    if '(' in text:
        patterns.append((_SETTER_CALL, '='))
    if '=' in text:
        patterns.append((_XML_SETTING, '='))
    for pattern, separator in patterns:
        for match in pattern.finditer(text):
            forms.append((match.start('quote'), match.start('name'), match.end('name'),
                          match.end(), separator, None))
    if 'set' in text or 'SET' in text:
        for match in _SHELL_SET.finditer(text):
            if (not match['flags'] and not match['name'].isupper()
                    and match['command'] not in ('setenv', 'SETENV', 'setx', 'SETX', 'SET')):
                continue  # without a flag only an upper-case name, so that prose keeps its words
            forms.extend(_word_list_forms(text, match))
    if 'SET' in text or 'set' in text:
        for match in _CMD_SET.finditer(text):
            if _secret_name(_normalize_name(match['name'])):
                forms.append((match.start('name') - 1, match.start('name'), match.end('name'), match.end(), 'm', None))
    if text.count(':') >= 4:
        for match in _PGPASS.finditer(text):
            forms.append((match.start('name'), match.start('name'), match.end('name'), match.end(), 'l', 'password'))
    if 'password' in text:
        for match in _NETRC.finditer(text):
            forms.append((match.start('name'), match.start('name'), match.end('name'), match.end(), '=', None))
    if 'set' in text:
        for match in _CONFIG_SET.finditer(text):
            forms.append((match.start('name'), match.start('name'), match.end('name'), match.end(), '=', None))
    if '-pass' in text:
        for match in _OPENSSL_PASS.finditer(text):
            forms.append((match.start('name'), match.start('name'), match.end('name'), match.end(), '=', 'password'))
    if '-p' in text:
        for match in _PASSWORD_FLAG.finditer(text):
            span = match.span('name') if match['name'] else match.span('name2')
            forms.append((span[0], span[0], span[1], match.end(), '=', 'password'))
    if 'ENV' in text or 'ARG' in text or 'env' in text or 'arg' in text:
        for match in _DOCKER_ENV.finditer(text):
            forms.extend(_word_list_forms(text, match))
    if 'fetch' in text:
        for match in _ENV_FETCH_BLOCK.finditer(text):
            forms.append((match.start('quote'), match.start('name'), match.end('name'), match.end(), '=', None))
    if ':' in text:
        for match in _ENV_ITEM.finditer(text):
            forms.append((match.start('name'), match.start('name'), match.end('name'),
                          match.end(), '=', None))
        for match in _ENV_ITEM_VALUE_FIRST.finditer(text):
            forms.append((match.end(), match.start('name'), match.end('name'), match.end(), '=', None))
    if '${' in text:
        for match in _BRACED_ENV.finditer(text):
            forms.append((match.start(), match.start('name'), match.end('name'), match.end(), '=', None))
    if '</' in text or '<![CDATA[' in text:
        for match in _XML_ELEMENT.finditer(text):
            forms.append((match.start(), match.start('name'), match.end('name'),
                          match.end(), '>', None))
    if '<' in text and '=' in text:
        forms.extend(_xml_attribute_forms(text))
    forms.sort(key=itemgetter(0))
    return forms


def _find_once(text, needle, start, missing):
    """text.find that remembers where a needle is missing from, so that unclosed markup is searched for once."""
    if start >= missing.get(needle, len(text) + 1):
        return -1
    index = text.find(needle, start)
    if index < 0:
        missing[needle] = start
    return index


def _xml_content_texts(text, position, name, missing, require_close=False):
    """Where the pieces of text begin inside the element whose start tag ends at position.

    They are its own text and the text of what it holds (elements, CDATA), read up to its closing tag or the end of
    the text, so a text that is only the next sibling is not inside. A closing tag of a name that is not open here
    means that the start tag held nothing, and the result is empty. The first _XML_WALK tokens are read. With
    require_close (a self-closed or empty tag, whose text can only be what precedes its closing tag) the element has to
    close.
    """
    if require_close and _find_once(text, '</' + name, position, missing) < 0:
        return []
    found = []
    closed = False
    names = [name]
    for _ in range(_XML_WALK):
        mark = text.find('<', position)
        if _NOT_BLANK.search(text, position, mark if mark >= 0 else len(text)):
            found.append(position)
        if mark < 0:
            break
        token = _XML_TOKEN.match(text, mark)
        if not token:
            break
        if token['closing'] is not None:
            index = len(names) - 1
            while index >= 0 and names[index] != token['closing']:
                index -= 1
            if index < 0:
                return []
            del names[index:]
            if not names:
                closed = True
                break
        elif token['opening']:
            if not token[0].endswith('/>') and token['opening'].lower() not in _HTML_VOID:
                names.append(token['opening'])
        elif token['comment']:
            close = _find_once(text, '-->', token.end(), missing)
            if close < 0:
                break
            position = close + 3
            continue
        else:
            found.append(mark)
            close = _find_once(text, ']]>', token.end(), missing)
            if close < 0:
                break
            position = close + 3
            continue
        position = token.end()
    return found if closed or not require_close else []


def _word_list_forms(text, match):
    """The forms of `set NAME a b`: the first word, and the others when the name is secret (fish lists, Dockerfile ENV)."""
    name_start, name_end = match.span('name')
    yield name_start, name_start, name_end, match.end(), '=', None
    if _secret_name(_normalize_name(match['name'])):
        for item in _set_list_items(text, match.end()):
            yield item, name_start, name_end, item, '=', None


def _substitution_end(text, substitution, missing):
    """Where the command substitution that starts at the match ends, or -1 if it never closes."""
    start = substitution.end()
    if start >= missing.get(substitution[0], len(text) + 1):
        return -1
    if substitution[0] == '`':
        end = text.find('`', start)
        end = end + 1 if end >= 0 else -1
    else:
        depth = 1
        end = -1
        for token in _SUBSTITUTION_TOKEN.finditer(text, start):
            if token[0] in '()':
                depth += 1 if token[0] == '(' else -1
                if not depth:
                    end = token.end()
                    break
    if end < 0:
        missing[substitution[0]] = start
    return end


def _set_list_items(text, position):
    """Where the words after the first one of a `set` command begin, up to the end of the command."""
    word = _SET_WORD.match(text, position)
    while word:
        gap = _SET_GAP.match(text, word.end())
        word = _SET_WORD.match(text, gap.end()) if gap else None
        if word and not text.startswith('#', word.start()):
            yield word.start()
        else:
            return


def _xml_attribute_forms(text):
    """The text of an element named by its key, name or property attribute, and its value attributes."""
    missing = {}
    for tag in _XML_START_TAG.finditer(text):
        attributes = tag['attributes']
        if not _XML_KEY_HINT.search(attributes):
            continue
        # Tags do not overlap, so each attribute list is read once.
        offset = tag.start('attributes')
        name = tag['tag']
        meta = name.lower() == 'meta'
        tokens = list(islice(_XML_ATTRIBUTE.finditer(attributes), 64))
        # The value attributes, before or after the key: value=, and content= of a <meta>.
        values = [token for token in tokens if token['value'] is not None and (
            token['name'].lower() == 'value' or (meta and token['name'].lower() == 'content'))]
        texts = None
        for token in tokens:
            attribute = token['name'].lower()
            raw = token['value']
            if raw is None or attribute not in ('key', 'name', 'property') or (attribute == 'property' and not meta):
                continue
            quoted = raw[0] in _NAME_QUOTES
            key = _XML_KEY_VALUE.fullmatch(raw[1:-1] if quoted else raw)
            if not key:
                continue
            base = token.start('value') + offset + quoted
            name_start, name_end = base + key.start('name'), base + key.end('name')
            if texts is None:
                if attributes.endswith('/') or name.lower() in _HTML_VOID:
                    # No content of its own: the text up to a closing tag of its name, or the text that touches a
                    # self-closed tag.
                    texts = _xml_content_texts(text, tag.end(), name, missing, True)
                    if (not texts and attributes.endswith('/') and tag.end() < len(text)
                            and text[tag.end()] not in ' \t\r\n<'):
                        texts = [tag.end()]
                else:
                    # <entry key="NAME">v</entry>, <property name="NAME"><value>v</value></property>, CDATA, a list of values.
                    texts = _xml_content_texts(text, tag.end(), name, missing)
            for value in values:
                begin = value.start('value') + offset
                yield begin, name_start, name_end, begin, '=' if text[begin] in _NAME_QUOTES else 'a', None
            for begin in texts:
                yield begin, name_start, name_end, begin, '>', None


def _is_json_member(text, match_start, name_start, name_end, separator):
    if (separator != ':' or name_start != match_start + 1
            or text[match_start] != '"' or text[name_end:name_end + 1] != '"'):
        return False
    index = match_start - 1
    while index >= 0 and text[index] in _ASCII_SPACE:
        index -= 1
    return index >= 0 and (text[index] in '{,' or text.endswith((REDACTED, '[REDACTED]'), 0, index + 1))


_CONTAINER_TOKEN = re.compile(r'''[\[\]{}"'`\\]''')
_BACKSLASH_RUN = re.compile(r'\\+')
_ESCAPED_SPACE = re.compile(r'(?:\\+[nrt][ \t]*)+')
_CONTAINER_OPENER = {']': '[', '}': '{'}


def _element_start(text, index, start):
    """Whether index begins a list or object element: after the opener, a comma, a colon or an equals sign.

    Spaces before it may be raw or escaped (\\n, \\r, \\t) as inside a JSON string.
    """
    index -= 1
    while index > start:
        if text[index] in _ASCII_SPACE:
            index -= 1
        elif text[index] in 'nrt' and text[index - 1] == '\\':
            index = _backslash_start(text, index) - 1
        else:
            break
    return index >= start and text[index] in '[{,:='


_STRING_PREFIXES = frozenset(('br', 'rb', 'fr', 'rf'))


def _string_opens(text, index, start, character):
    """Whether a quote at index, or at the end of the backslash run at index, opens a string.

    A double quote opens one where an element begins. A single quote or a
    backtick also opens one after a character that is not a word character,
    or after a string prefix (b, f, r, u, br, rb, fr, rf) that does not follow
    one, so an apostrophe between two words or after a word is text.
    """
    if character != '"':
        # Before the start of the text there is no word character.
        if index < 1 or not _UNICODE_WORD.match(text[index - 1]):
            return True
        if text[index - 1] in 'bfruBFRU' and (index < 2 or not _UNICODE_WORD.match(text[index - 2])):
            return True
        if (index >= 2 and text[index - 2:index].lower() in _STRING_PREFIXES
                and (index < 3 or not _UNICODE_WORD.match(text[index - 3]))):
            return True
    return _element_start(text, index, start)


def _container_end(text, start, level=0):
    """End of the list or object that opens at start, or of the text if it never closes.

    A double quote opens a string anywhere; a single quote or a backtick where
    _string_opens says so, so an apostrophe inside or after a word is text. A
    quote after an odd run of backslashes (JSON inside a string) also opens a
    string there, and only a quote with the same escaping closes it.
    That escaping, or the one of the name (level), is the escaping of the
    enclosing string: other quotes count their backslashes at that level, and
    an unescaped double quote that does not begin an element ends the
    enclosing string, so the container does not close. Inside a string only
    its own quote closes it, and a closer of the other type closes nothing.
    """
    stack = []
    quote = None
    position = start
    while match := _CONTAINER_TOKEN.search(text, position):
        at = match.start()
        character = match[0]
        position = match.end()
        count = 0
        if character == '\\':
            run = _BACKSLASH_RUN.match(text, at).end()
            if run == len(text):
                break
            count = run - at
            character = text[run]
            position = run + 1
            if character not in '"\'`' and (count % 2 or character not in '[]{}'):
                # An odd run escapes the next character, inside or outside a string.
                continue
        if character in '"\'`':
            if quote:
                closing, width, period = quote
                if character == closing and count >= width and not (count - width) % period:
                    quote = None
            elif count % 2:
                if _string_opens(text, at, start, character):
                    quote = character, count, 2 * count + 2
                    level = level or count
            elif count % (2 * level + 2):
                continue
            elif _string_opens(text, at, start, character):
                quote = character, 0, 2 * level + 2
            elif character == '"':
                if level:
                    break
                quote = character, 0, 2
        elif quote:
            continue
        elif character in '[{':
            stack.append(character)
        elif stack[-1] == _CONTAINER_OPENER[character]:
            stack.pop()
            if not stack:
                return position
    return len(text)


class _YamlLines:
    """Line bounds that several names can ask about, each region read once."""

    def __init__(self, text):
        self.text = text
        self.end = (-1, -1)
        self.start = (0, 0)
        self.content = (-1, -1, None)
        self.column = (-1, 0)
        self.quotes = None

    def line_end(self, position):
        start, end = self.end
        if not start <= position <= end:
            found = _YAML_BREAK.search(self.text, position)
            end = found.start() if found else len(self.text)
            self.end = position, end
        return end

    def line_start(self, position):
        text = self.text
        start, checked = self.start
        if position < start:
            start, checked = 0, 0
        if position > checked:
            start = max(start, text.rfind('\n', checked, position) + 1, text.rfind('\r', checked, position) + 1)
            checked = position
        self.start = start, checked
        return start

    def name_column(self, start):
        """Indentation of the content of the line at start, past its leading dashes."""
        line, column = self.column
        if line != start:
            text = self.text
            position = _YAML_LINE_INDENT.match(text, start).end()
            while text.startswith('-', position) and text[position + 1:position + 2] in (' ', '\t'):
                position = _YAML_LINE_INDENT.match(text, position + 1).end()
            column = position - start
            self.column = start, column
        return column

    def field_quotes(self, character, count, start, end):
        """Quotes of character after exactly count backslashes in [start, end), from an index built once."""
        if self.quotes is None:
            self.quotes = {}
            for found in _YAML_FIELD_QUOTE.finditer(self.text):
                self.quotes.setdefault((found[0][-1], len(found[0]) - 1), []).append(found.end() - 1)
        positions = self.quotes.get((character, count), ())
        index = bisect_left(positions, start)
        while index < len(positions) and positions[index] < end:
            yield positions[index]
            index += 1

    def first_content(self, position):
        """First line after the break at position that is not blank or a comment.

        Returns its start, its content and the least indentation of the
        comment lines before it (None without comments). A later position in
        the same region reuses the result: its comments are a subset, so the
        indentation can only be lower, which widens the block.
        """
        start, line, result = self.content
        if start <= position < line:
            return result
        text = self.text
        origin = position
        lowest = None
        while True:
            position += 2 if text.startswith('\r\n', position) else 1
            line = position
            content = _YAML_LINE_INDENT.match(text, position).end()
            if content == len(text):
                result = None
                break
            if text[content] in '\r\n':
                position = content
            elif text[content] == '#':
                if lowest is None or content - line < lowest:
                    lowest = content - line
                position = self.line_end(content)
                if position == len(text):
                    result = None
                    break
            else:
                result = line, content, lowest
                break
        self.content = origin, line if result else len(text) + 1, result
        return result


def _yaml_field_stop(text, lines, field, start, stop):
    """Where the quoted field closes in [start, stop), at its backslashes, or -1.

    Its closer has the escaping of its opener and no word character after it
    (an apostrophe in a word is text). Two unescaped quotes in a row are an
    escaped quote, as in CSV, and close nothing.
    """
    character, count = field
    doubled = -1
    for index in lines.field_quotes(character, count, start, stop):
        if index == doubled:
            continue
        following = text[index + 1:index + 2]
        if not count and following == character:
            doubled = index + 1
        elif not following or not _UNICODE_WORD.match(following):
            return index - count
    return -1


def _yaml_value_quote(text, lines, field, value, stop):
    """Where the field closer may start on a line whose content begins at value.

    Content that opens with the quote of the field, after any dashes of nested
    items and any brackets, pairs that quote on its line: the closer comes
    after its pair, or not on this line if it has none.
    """
    character = field[0]
    position = _YAML_VALUE_OPENERS.match(text, value, stop).end()
    quote = _BACKSLASH_RUN.match(text, position, stop)
    quote = quote.end() if quote else position
    if quote >= stop or text[quote] != character:
        return value
    # A doubled quote pairs with itself, as an escaped quote of the field.
    for index in lines.field_quotes(character, quote - position, quote + 1, stop):
        return index + 1
    return stop


def _yaml_sequence(text, lines, match_start, name_start, name_end, begin):
    """A block sequence after a secret name with no value on its line.

    Returns the first item line, the item spans and the end of the last
    content line. The block ends at the first content line that is less
    indented than the name, or as indented without a dash. The column of the
    name is the indentation of its line past leading dashes. A name that opens
    a quoted field starts at column 0 and its block ends at the closing quote,
    which the walk looks for only on the lines of the block.
    """
    if _YAML_BREAK.search(text, name_end, begin):
        # The separator crossed the line break, so begin starts a later line.
        line = max(text.rfind('\n', name_end, begin), text.rfind('\r', name_end, begin)) + 1
        if _YAML_LINE_INDENT.match(text, line).end() != begin:
            return None
        first = (line, begin, None)
        if text[begin] == '#':
            first = lines.first_content(lines.line_end(begin))
            if first is not None and (first[2] is None or begin - line < first[2]):
                first = first[0], first[1], begin - line
    else:
        # Only a property, a Markdown emphasis closer or a comment may follow the name on its line.
        position = begin
        if text[position] in '&!':
            prop = _YAML_TAIL_PROPERTY.match(text, position)
            if not prop:
                return None
            position = prop.end()
        elif text[position] == '*':
            position = _YAML_EMPHASIS.match(text, position).end()
        if position < len(text) and text[position] == '#' and text[position - 1] in ' \t':
            position = lines.line_end(position)
        if position == len(text) or text[position] not in '\r\n':
            return None
        first = lines.first_content(position)
    if first is None or not _YAML_ITEM.match(text, first[1]):
        return None
    line, content, comment_indent = first
    field = None
    if name_start and text[name_start - 1] in _NAME_QUOTES and text[name_end:name_end + 1] not in ('"', "'", '\\'):
        field = text[name_start - 1], name_start - 1 - _backslash_start(text, name_start - 1)
        column = 0
        if next(lines.field_quotes(*field, name_end, line), None) is not None:
            # The field closes before the first item.
            return None
    else:
        line_start = lines.line_start(match_start)
        column = lines.name_column(line_start)
        if comment_indent is not None and comment_indent < column:
            # A comment less indented than the name before the first item
            # widens the block, as one between items does.
            column = comment_indent
    sequence_indent = content - line
    if sequence_indent < column:
        return None
    items = []
    body = item_end = block_end = None
    position = line
    while True:
        indent_end = _YAML_LINE_INDENT.match(text, position).end()
        found = _YAML_BREAK.search(text, indent_end)
        stop = found.start() if found else len(text)
        closed = False
        if indent_end < stop:
            indent = indent_end - position
            comment = text[indent_end] == '#'
            item = not comment and _YAML_ITEM.match(text, indent_end)
            if not comment and (indent < column or (indent == column and not item)):
                break
            if comment and indent < column:
                # A comment less indented than the name widens the block, so
                # a name in it cannot leave the items after it outside.
                column = indent
            new_item = item and indent <= sequence_indent
            value = None
            if new_item:
                value = _YAML_LINE_INDENT.match(text, item.end()).end()
            elif body is None and not comment:
                value = indent_end
            if field:
                start = indent_end if value is None or value >= stop else value
                scan = indent_end if comment else _yaml_value_quote(text, lines, field, start, stop)
                closer = _yaml_field_stop(text, lines, field, scan, stop)
                if closer >= 0:
                    stop = closer
                    closed = True
            if indent_end < stop:
                last = stop
                while text[last - 1] in ' \t':
                    last -= 1
                if new_item:
                    if body is not None:
                        items.append((body, item_end))
                    body = value if value < stop else None
                elif body is None:
                    body = indent_end
                if body is not None:
                    item_end = last
                if not comment:
                    block_end = last
        if closed or stop == len(text):
            break
        position = stop + (2 if text.startswith('\r\n', stop) else 1)
    if body is not None:
        items.append((body, min(item_end, block_end)))
    return line, items, block_end


def _assignments(text):
    position=0; parts=[]; changed=False
    public_names = set()
    unclosed = set()
    substitution_missing = {}
    cdata_missing = False
    plain = (0, 0)  # the span of the last unquoted value this scan redacted
    lines = _YamlLines(text)
    names = _assignment_names(text)
    if '-' in text:
        names = merge(names, _flag_names(text, _FLAG_ASSIGNMENT), _flag_names(text, _DEFAULT_ASSIGNMENT))
    forms = _named_forms(text)
    if forms:
        names = merge(names, forms, key=itemgetter(0))
    for match_start, name_start, name_end, begin, separator, normalized in names:
        # Even the shortest secret names (pwd and dsn) need three raw characters.
        if name_end - name_start < 3:
            continue
        if match_start < position and not (plain[0] <= name_start < plain[1] and begin >= position):
            # An unquoted value that ran over the header of another assignment does not hide it: that one is read too.
            continue
        name = text[name_start:name_end]
        if name in public_names:
            continue
        if normalized is None:
            normalized = _normalize_name(name)
        if not _secret_name(normalized):
            if len(public_names) < 128:
                public_names.add(name)
            continue
        pass_name = _PASS_SUFFIX.search(normalized)
        end = begin
        replacement = REDACTED
        if separator in ('l', 'm'):
            # The rest of the line (a .pgpass password, a cmd SET value, which also ends at & or |).
            stop = (_LINE_END_CHARS if separator == 'l' else _CMD_END).search(text, begin)
            end = stop.start() if stop else len(text)
            while end > begin and text[end - 1] in ' \t':
                end -= 1
            if end > begin and not _SAFE_VALUE.fullmatch(text[begin:end]):
                parts.extend([text[position:begin], REDACTED])
                position = end
                changed = True
            continue
        if separator == 'a':
            # An unquoted attribute value, up to white space or the end of the tag.
            found = _XML_UNQUOTED.match(text, begin)
            end = found.end() if found else begin
            value = text[begin:end]
            if value and not _SAFE_VALUE.fullmatch(value) and not (pass_name and value.lower() in ('true', 'false')):
                parts.extend([text[position:begin], REDACTED])
                position = end
                changed = True
            continue
        if separator == '>':
            # The text of an XML element with a secret name, up to its closing
            # tag. Only a placeholder for the whole text keeps it.
            comments = _XML_COMMENTS_RUN.match(text, begin)
            if comments:
                begin = comments.end()
            cdata = _XML_SPACE.match(text, begin).end()
            if cdata < len(text) and text[cdata] != '<':
                begin = cdata
            if text.startswith('<![CDATA[', cdata):
                begin = cdata + 9
                end = -1 if cdata_missing else text.find(']]>', begin)
                cdata_missing = end < 0
            else:
                end = text.find('<', begin)
            if end < 0:
                end = text.find('<', begin)
            if end < 0:
                end = len(text)
            value = text[begin:end]
            if (value.strip(_ASCII_SPACE) and not _SAFE_VALUE.fullmatch(value)
                    and not (pass_name and value.lower() in ('true', 'false'))):
                parts.extend([text[position:begin], REDACTED])
                position = end
                changed = True
            continue
        if _clean_placeholder(text, begin):
            continue
        basic_password = None
        if separator in ':=' and name.lower() == 'authorization':
            scheme = _BASIC_SCHEME.match(text, begin)
            if scheme and _clean_placeholder(text, scheme.end()):
                continue
            credentials = (_BASIC_VALUE.match(text, scheme.end())
                           if scheme and separator == ':' and scheme[0][:5].lower() == 'basic' else None)
            if credentials:
                parts.extend([text[position:credentials.start()], REDACTED])
                position = _basic_end(text, credentials)
                changed = True
                continue
            if scheme:
                # The scheme and its credential are a single value even with an invalid Basic boundary.
                basic_password = scheme.end()
        yaml = separator == ':'
        if yaml and (property_prefix := _YAML_PROPERTY.match(text, begin)):
            begin = property_prefix.end()
            if _clean_placeholder(text, begin):
                continue
        block = _yaml_secret_block(text, match_start, begin) if yaml else None
        if block:
            body, end = block
            if not _SAFE_VALUE.fullmatch(text[body:end]):
                parts.extend([text[position:body], REDACTED])
                position = end
                changed = True
            continue
        sequence = (_yaml_sequence(text, lines, match_start, name_start, name_end, begin)
                    if yaml and begin < len(text) and text[begin] in '-#&!*\r\n' else None)
        if sequence:
            # Each item of a block sequence after a secret name is a value with
            # its continuation lines. Comments before the first item are text.
            line, items, block_end = sequence
            if begin < line:
                try:
                    head, head_changed = _assignments(text[begin:line])
                except MemoryError as error:
                    if error.code != 'invalid_secret_assignment':
                        raise
                    # An unbalanced quote in the comments before the items
                    # leaves no reliable bound: the rest of the text is the value.
                    parts.extend([text[position:begin], REDACTED])
                    position = len(text)
                    changed = True
                    break
                parts.extend([text[position:begin], head])
                position = line
                changed = changed or head_changed
            for body, end in items:
                if body < end and not _SAFE_VALUE.fullmatch(text[body:end]):
                    parts.extend([text[position:body], REDACTED])
                    position = end
                    changed = True
            parts.append(text[position:block_end])
            position = block_end
            continue
        if yaml and (dash := _YAML_SAME_LINE_ITEM.match(text, begin)) and not _YAML_BREAK.search(text, name_end, begin):
            # A dash and a space after the name start an item value on the same line.
            begin = dash.end()
            if _clean_placeholder(text, begin):
                continue
        quote = _ASSIGNMENT_QUOTE.match(text, begin)
        if quote:
            end = _assignment_quote_end(text, quote, unclosed)
            if end < 0:
                if separator != '=>':
                    raise MemoryError('invalid_secret_assignment','Secret assignments must have balanced quotes',422)
                begin = quote.end()
                quote = None
                if _clean_placeholder(text, begin):
                    continue
            else:
                begin = quote.end() + (2 if not quote[1] and text.startswith(quote[2] * 2, quote.end()) else 0)
        container = False
        if not quote:
            if pass_name and _PASS_BOOLEAN.match(text, begin):
                continue
            scalar = None
            if _is_json_member(text, match_start, name_start, name_end, separator):
                scalar = _JSON_SCALAR.match(text, begin)
            escaped_space = _ESCAPED_SPACE.match(text, begin)
            if escaped_space and text.startswith(('[', '{'), escaped_space.end()):
                # Inside a string, escaped line breaks can separate a name from its list or object.
                begin = escaped_space.end()
                if _clean_placeholder(text, begin):
                    continue
            if text.startswith(('[', '{'), begin) and not _MARKER_OPEN.match(text, begin):
                # A list or object value is redacted whole, up to its balanced closer.
                container = True
                level = name_start - 1 - _backslash_start(text, name_start - 1) if text[name_start - 1:name_start] == '"' else 0
                end = _container_end(text, begin, level if level % 2 else 0)
            elif scalar:
                if scalar[0] == 'null' or (pass_name and scalar[0] in ('true', 'false')):
                    continue
                end = scalar.end()
                replacement = '"' + REDACTED + '"'
            else:
                search = basic_password if basic_password is not None else begin
                while True:
                    stop = _ASSIGNMENT_END.search(text, search)
                    end = stop.start() if stop else len(text)
                    substitution = _SUBSTITUTION.search(text, search, end)
                    if substitution:
                        closed = _substitution_end(text, substitution, substitution_missing)
                        if closed >= 0:
                            # $(cat file) and `cat file` are part of the value, with the text glued after them.
                            search = closed
                            continue
                        # A substitution that never closes runs to the end of the line.
                        line = _YAML_BREAK.search(text, substitution.end())
                        end = line.start() if line else len(text)
                        break
                    if stop and stop[0] in '}]':
                        # The closing brace of a ${NAME} placeholder or the bracket of a marker inside the value does not end it.
                        opener = text.rfind('${' if stop[0] == '}' else '[', search, end)
                        if opener >= 0 and (_PLACEHOLDER_OPEN if stop[0] == '}' else _MARKER_OPEN).fullmatch(text, opener, end):
                            search = end + 1
                            continue
                    elif stop and stop[0] in _NAME_QUOTES:
                        if _QUOTED_NAME_AHEAD.match(text, end):
                            key_start = _backslash_start(text, end)
                            if key_start > begin and text[key_start - 1] in '{[':
                                key_start -= 1
                            end = max(begin, key_start)
                        elif end + 1 == len(text) or text[end + 1] in _QUOTE_CLOSERS:
                            end = max(begin, _backslash_start(text, end))
                        else:
                            # A string glued to the value, after a prefix, a placeholder or text: the value runs to its closing quote.
                            pasted = _pasted_string_end(text, begin, end, unclosed)
                            if pasted is not None:
                                search = end = pasted
                                continue
                    break
                plain = (begin, end)
        if end <= begin or _SAFE_VALUE.fullmatch(text[begin:end]):
            continue
        if quote and pass_name and text[begin:end].lower() in ('true', 'false'):
            continue
        parts.extend([text[position:begin],replacement]); position=end; changed=True
        if yaml and not quote and not scalar and not container:
            continuation = _yaml_plain_continuation(text, match_start, end)
            if continuation:
                body, position = continuation
                if _SAFE_VALUE.fullmatch(text[body:position]):
                    position = end
                else:
                    parts.extend([text[end:body], REDACTED])
    return ''.join(parts)+text[position:],changed


def _assignment_quote_end(text, opener, unclosed):
    slashes, quote = opener.groups()
    start = opener.end()
    triple = not slashes and text.startswith(quote * 2, start)
    delimiter = quote * (3 if triple else 1)
    key = slashes, delimiter
    if key not in unclosed:
        for closing in _quote_positions(text, delimiter, start + (2 if triple else 0)):
            if triple:
                return closing
            count = closing - max(start, _backslash_start(text, closing))
            width = len(slashes)
            if count >= width and (count - width) % (2 * (width + 1)) == 0:
                return closing - width
        unclosed.add(key)
    return -1


def _opens_pasted_string(text, position):
    """Whether position holds a quote, with its backslashes, that opens a string glued to what precedes it."""
    quote = _ASSIGNMENT_QUOTE.match(text, position)
    return bool(quote) and quote.end() < len(text) and text[quote.end()] not in _QUOTE_CLOSERS


def _clean_placeholder(text, position):
    """A placeholder that is the whole value: no string follows it glued to it.

    A quote after our own marker is where an earlier redaction of the same text stopped (the value ended at an
    escaped quote), so the rescan of that text does not read it as a string glued to the marker.
    """
    match = _ASSIGNMENT_PLACEHOLDER.match(text, position)
    if match and match[0].upper() != REDACTED.upper() and _opens_pasted_string(text, match.end()):
        return None
    return match


def _pasted_string_end(text, begin, end, unclosed):
    """Where the string glued to an unquoted value ends, for the quote at end (its backslashes start after begin).

    The value goes up to the closing quote. A plain quote that never closes leaves the value to the next separator.
    An escaped quote that never closes is the end of an outer string, not the start of one: None, the value stops there.
    """
    opener = _ASSIGNMENT_QUOTE.match(text, max(begin, _backslash_start(text, end)))
    closing = _assignment_quote_end(text, opener, unclosed)
    if closing >= 0:
        slashes, quote = opener.groups()
        return closing + (3 if not slashes and text.startswith(quote * 2, opener.end()) else len(slashes) + 1)
    if opener[1]:
        return None
    stop = _ASSIGNMENT_END.search(text, opener.end())
    return stop.start() if stop else len(text)


def _quote_positions(text, delimiter, start):
    while (position := text.find(delimiter, start)) >= 0:
        yield position
        start = position + 1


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
        if start >= 5 and text[start - 5:start - 2] == '%25' and text[start - 2] in _HEX_CHARS:
            return True
        for width, escape in ((2, '\\x'), (4, '\\u'), (4, '%u'), (4, '%U'), (8, '\\U')):
            if (start >= width + 2 and text.startswith(escape, start - width - 2)
                    and all(c in _HEX_CHARS for c in text[start - width:start])):
                return True
    if '@' <= previous <= '~':
        # The final byte of a CSI follows parameters/intermediates, never letters.
        at = start - 2
        while at >= 0 and ' ' <= text[at] <= '?':
            at -= 1
        if at >= 0 and text[at] == '\x9b':
            return True
        if at >= 0 and text[at] == '[':
            return text.endswith(('\x1b', r'\u001b', r'\u001B', r'\x1b', r'\x1B', r'\e', r'\033'), 0, at)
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
    return _yaml_indented_lines(text, block.end(), parent_indent, required)


def _yaml_indented_lines(text, position, parent_indent, required):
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


def _yaml_plain_continuation(text, name, end):
    line = name
    while line and text[line - 1] == ' ':
        line -= 1
    if line and text[line - 1] != '\n':
        return None
    newline = _LINE_END.search(text, end)
    if not newline or text[newline.end():newline.end() + 1] != ' ':
        return None
    return _yaml_indented_lines(text, newline.end(), name - line, None)


def _curl_argument_start(arguments):
    wrapped = False
    for index, value in enumerate(arguments):
        if not isinstance(value, str):
            break
        basename = re.split(r'[/\\]', value)[-1]
        if _CURL_COMMAND.fullmatch(basename):
            return index + 1
        if basename.lower() in _CURL_WRAPPERS:
            wrapped = True
        elif not wrapped:
            # Wrapper options, assignments and values can follow sudo or env.
            break
    return None


def _prefix_spans(text):
    for match in _TOKEN_PREFIX.finditer(text):
        start, end = match.span()
        after = text[end] if end < len(text) else ''
        if _left_boundary(text, start) and not (after.isalnum() or after in ('_', '-')):
            yield start, end


def _curl_arg_passwords(arguments):
    consumes_next = False
    for index, arg in arguments:
        if not isinstance(arg, str):
            consumes_next = False
            continue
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
        split_user = _CURL_SPLIT_USER.match(text, position) if curl and not user else None
        user = user or split_user
        if not user:
            continue
        begin = user.end()
        quote = '' if split_user else user['quote']
        if not quote and text[begin:begin + 1] in _NAME_QUOTES:
            quote = text[begin]
            begin += 1
        if clean := _CURL_CLEAN_PASSWORD.match(text, begin):
            position = clean.end()
            continue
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
            position = match.end()
            continue
        position = match.end()
        if match['colon'] and not match['fold']:
            block = _yaml_secret_block(text, match.start(), position)
            if block:
                start, end = block
                scores = (_entropy_score(line.strip(' \t')) for line in _LINE_END.split(text[start:end]))
                score = max((value for value in scores if value is not None), default=None)
                if score is not None:
                    yield start, end, score
                position = end
                continue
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


_MIN_TOKEN_LENGTH = 20  # AKIA plus 16 characters is the shortest supported token.
_TOKEN_PATTERNS = ((_OPENAI, _SK_WORD), (_AWS, _AWS_WORD), (_BEARER, _WORD), (_PROVIDER, _UNICODE_WORD))


def _redact_tokens(text):
    text = _redact_spans(text, _prefix_spans(text))
    for pattern, word in _TOKEN_PATTERNS:
        text = _redact_spans(text, _pattern_spans(text, pattern, word))
    return _redact_spans(text, _jwt_spans(text))


def _key_has_token(name):
    return len(name) >= _MIN_TOKEN_LENGTH and (
        next(_prefix_spans(name), None) is not None
        or any(next(_pattern_spans(name, pattern, word), None) is not None for pattern, word in _TOKEN_PATTERNS)
        or next(_jwt_spans(name), None) is not None
    )


def _redact_spans(text, spans):
    parts = []
    position = 0
    for start, end in spans:
        parts.extend((text[position:start], REDACTED))
        position = end
    return ''.join(parts) + text[position:] if parts else text


class _PrivateScope:
    """What one payload (or one decoded JSON document) knows about its open private block.

    A block opened without its closing tag hides everything that follows it, not only the rest of its own
    string: the later strings of the same payload are visited in this order, and none of them is known to be public.
    """

    def __init__(self):
        self.hidden = False    # an earlier string ended inside a private block
        self.stripped = False  # some private text has been removed


_SCOPE = ContextVar('private_scope', default=None)  # None: the next scan opens its own; False: rescans of clean text, no carry


def _rescan(function, *args, **kwargs):
    """Rescan text that this scan already produced: its private blocks are gone and must not inherit the carry."""
    token = _SCOPE.set(False)
    try:
        return function(*args, **kwargs)
    finally:
        _SCOPE.reset(token)


def strip_private(text):
    if not isinstance(text,str) or len(text)>MAX_TEXT:
        raise MemoryError('invalid_capture_text','Capture text exceeds its supported bound',422)
    scope=_SCOPE.get() or None
    if scope is not None and scope.hidden and text:
        scope.stripped=True
        return PRIVATE,True
    text,changed,opened=_strip_private(text)
    if scope is not None:
        scope.stripped=scope.stripped or changed
        scope.hidden=scope.hidden or opened
    return text,changed


def _strip_private(text):
    parts=[]
    position=0
    depth=0
    changed=False
    for candidate in _CANDIDATE.finditer(text):
        tag=_TAG.match(text,candidate.start())
        if not tag and _CUT_TAG.match(text,candidate.start()):
            # The text ends inside the tag (a tool output cut in the middle of it): an opener opens a block, a closer
            # outside any block is as stray as a whole one. A malformed tag with more text after it is rejected below.
            if _CLOSER.match(text,candidate.start()):
                if depth==0:
                    raise MemoryError('invalid_private_block','Private blocks must use balanced private tags',422)
                continue
            if depth==0:
                parts.append(text[position:candidate.start()])
            depth+=1
            continue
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
        # A block without its closing tag hides the text up to the end: what follows it is not known to be public.
        parts.append(PRIVATE)
        return ''.join(parts),True,True
    parts.append(text[position:])
    return ''.join(parts),changed,False


class _ScanBudget:
    """One allowance for the decoded descendants of an original string."""

    def __init__(self, length):
        self.remaining = 4 * length

    def spend(self, length):
        self.remaining -= length
        if self.remaining < 0:
            raise MemoryError('invalid_capture_text', 'Serialized privacy input exceeds its scan budget', 422)


def _sanitize_key(key, nesting=0, budget=None):
    if _key_has_token(key):
        # Token-bearing property names lose the entire name. Still check the
        # decoded scan budget, including any serialized descendants of the key.
        _sanitize_text(key, nesting, budget, budget_only=True)
        # A `<private>` left open inside the name hides what follows it, as in a redacted value.
        _open_in_redacted(key)
        return REDACTED, True
    return _sanitize_text(key, nesting, budget, tokens_checked=True)


def _json_index(key):
    # JSON.stringify emits array-index property names first, in numeric order.
    return (0 < len(key) <= 10 and key[0] in '0123456789' and key.isascii()
            and key.isdecimal() and (len(key) == 1 or key[0] != '0') and int(key) < 2**32 - 1)


class _JsonObject(dict):
    def __init__(self, pairs):
        super().__init__()
        self.pairs = list(pairs)  # every member, in document order
        for key, value in self.pairs:
            self[key] = value


def _json_object(pairs):
    value = dict(pairs)
    return value if len(value) == len(pairs) else _JsonObject(pairs)


def _open_in_redacted(value):
    """A value replaced whole by a marker is still read: a `<private>` left open inside it opens the block."""
    scope = _SCOPE.get() or None
    if scope is None:
        return
    pending = [(value, 0)]
    while pending and not scope.hidden:
        current, depth = pending.pop()
        if depth > 16:
            raise MemoryError('invalid_capture_text', 'Privacy input exceeds its supported bound', 422)
        if isinstance(current, str):
            if '<' in current:
                _, _, opened = _strip_private(current)
                if opened:
                    scope.hidden = scope.stripped = True
            if _JSON_TEXT_START.match(current):
                # A string that holds JSON: its own strings escape what the raw text does not show (\u003c).
                try:
                    pending.append((json.loads(current, parse_int=_json_integer), depth + 1))
                except (ValueError, RecursionError):
                    pass
        elif isinstance(current, dict):
            members = [part for pair in current.items() for part in pair]
            pending.extend((child, depth + 1) for child in reversed(members))
        elif isinstance(current, list):
            pending.extend((child, depth + 1) for child in reversed(current))


def _json_clean(value, nesting, budget, budget_only, *, redact_keys=False):
    nodes=0; changed=False

    def visit_member(key, child, depth):
        nonlocal changed
        if _secret_member(key, child) or (not budget_only and _entropy_member(key, child)):
            changed = True
            _open_in_redacted(child)
            return REDACTED
        return visit(child, depth + 1)

    def visit(item,depth=0,secret_after=None):
        nonlocal nodes,changed
        nodes+=1
        if nodes>10000 or depth>16:
            raise MemoryError('invalid_capture_text','Privacy input exceeds its supported bound',422)
        if isinstance(item,str):
            if secret_after is not None:
                _sanitize_text(item, nesting, budget, budget_only=True)
                changed = True
                clean = _sanitize_text(item[:secret_after] + REDACTED)[0]
                _open_in_redacted(item[secret_after:])
                return clean
            clean, redacted = _sanitize_text(item, nesting, budget, budget_only=budget_only, redact_keys=redact_keys)
            changed |= redacted
            return clean
        if isinstance(item,list):
            start = None if budget_only else _curl_argument_start(item)
            if start is not None:
                secrets = {index: begin for index, begin, _ in _curl_arg_passwords(enumerate(item[start:], start))}
                return [visit(child, depth + 1, secrets.get(index)) for index, child in enumerate(item)]
            return [visit(child,depth+1) for child in item]
        if isinstance(item,dict):
            output = {}
            indexes = []
            suffix = 1
            reserved = None
            members = {}
            pairs = item.pairs if isinstance(item, _JsonObject) else list(item.items())
            last = {key: index for index, (key, _) in enumerate(pairs)}
            for position, (key, child) in enumerate(pairs):
                if last[key] != position:
                    # A shadowed member is visited where the document has it; if any value changes, the emitted
                    # object uses the last value of each name. Its name is read as the last one is, so a `<private>`
                    # left open there opens the block at the first member.
                    if redact_keys and not budget_only:
                        _sanitize_key(key, nesting, budget)
                    else:
                        _sanitize_text(key, nesting, budget, budget_only=True)
                    visit_member(key, child, depth)
                    continue
                if redact_keys and not budget_only:
                    public_key, redacted = _sanitize_key(key, nesting, budget)
                else:
                    public_key, redacted = _sanitize_text(key, nesting, budget, budget_only=True)
                if redacted:
                    changed = True
                    if reserved is None:
                        reserved = set(name.replace(REDACTED, '[REDACTED]') for name in item)
                    identity = public_key.replace(REDACTED, '[REDACTED]')
                    while identity in reserved:
                        suffix += 1
                        public_key = f'{REDACTED}#{suffix}'
                        identity = f'[REDACTED]#{suffix}'
                    reserved.add(identity)
                elif not budget_only and _json_index(key):
                    indexes.append(key)
                members[key] = (public_key, visit_member(key, child, depth))
            for key in item:
                public_key, value = members[key]
                output[public_key] = value
            if indexes:
                ordered = {key: output[key] for key in sorted(indexes, key=int)}
                ordered.update(output)
                return ordered
            return output
        return item
    return visit(value),changed

_JSON_TEXT_START = re.compile(r'^[ \t\r\n\f\v]*[{[\"]')
_JSON_ESCAPED_QUOTE = re.compile(r'\\(?:\\|")')
_JSON_MARKERS = (REDACTED, PRIVATE, '[REDACTED]', '[PRIVATE]')


def _json_integer(value):
    # Reject consistently even when the process disables its int digit limit.
    if len(value) - value.startswith('-') > 4300:
        raise ValueError('JSON integer exceeds the supported digit count')
    return int(value)


def _utf8_length(text):
    # The client bounds serialized text in UTF-8 bytes.
    return len(text.encode('utf-8', 'surrogatepass'))


def _stable_json_text(text, original_bytes, budget):
    # Shadowed members can change the tree without leaving a marker. Raw
    # assignment rules can then mistake escaped JSON punctuation for syntax.
    if any(marker in text for marker in _JSON_MARKERS):
        return text
    escaped = _JSON_ESCAPED_QUOTE.sub(lambda match: r'\u0022' if match[0] == r'\"' else match[0], text)
    for candidate in dict.fromkeys((text, escaped)):
        if _utf8_length(candidate) > original_bytes:
            continue
        # Each rescan is decoded work: it spends the allowance of the original text.
        budget.spend(len(candidate))
        try:
            if not _rescan(_scan_plain_text, candidate)[1]:
                return candidate
        except MemoryError:
            continue
    return json.dumps(REDACTED)


_JOINED_QUOTE = re.compile(r"""\[(?:REDACTADO|REDACTED|PRIVADO)\]["'`]+(?=[^ \t\r\n\f\v,;&|}\]])""")


def _sanitize_text(text, nesting=0, budget=None, *, budget_only=False, redact_keys=True, tokens_checked=False):
    return _scan_text(text, nesting, budget, budget_only, stabilize=True, redact_keys=redact_keys,
                      tokens_checked=tokens_checked)


def _scan_text(text, nesting, budget, budget_only, **options):
    if _SCOPE.get() is not None:
        return _scan_text_in_scope(text, nesting, budget, budget_only, **options)
    token = _SCOPE.set(_PrivateScope())  # a bare string carries a block across the values of its own JSON
    try:
        return _scan_text_in_scope(text, nesting, budget, budget_only, **options)
    finally:
        _SCOPE.reset(token)


def _scan_text_in_scope(text, nesting, budget, budget_only, *, stabilize=False, redact_keys=False, tokens_checked=False):
    if nesting>8:
        raise MemoryError('invalid_capture_text','Serialized privacy input is too deeply nested',422)
    if not isinstance(text, str) or len(text) > MAX_TEXT:
        raise MemoryError('invalid_capture_text', 'Capture text exceeds its supported bound', 422)
    if nesting and budget is not None:
        budget.spend(len(text))
    scope = _SCOPE.get() or None
    if scope is not None and scope.hidden and text and not budget_only:
        # An earlier string ended inside a private block: whatever this one is, JSON or not, it is hidden whole.
        scope.stripped = True
        return PRIVATE, True
    if _JSON_TEXT_START.match(text):
        try:
            decoded = json.loads(text, object_pairs_hook=_json_object, parse_int=_json_integer)
        except json.JSONDecodeError:
            pass
        except RecursionError:
            raise MemoryError('capture_tree_too_large', 'Serialized privacy input is too deeply nested', 422) from None
        except ValueError:
            raise MemoryError('invalid_capture_text', 'Serialized privacy input exceeds its supported bound', 422) from None
        else:
            allowance = budget if budget is not None else _ScanBudget(len(text))
            clean,redacted=_json_clean(decoded, nesting + 1, allowance, budget_only, redact_keys=redact_keys)
            if redacted and not budget_only:
                encoded = json.dumps(clean, ensure_ascii=False, separators=(',', ':'))
                return _stable_json_text(encoded, _utf8_length(text), allowance), True
            # The decoded walk has also checked shadowed members. Reapplying
            # raw assignment rules to validated markers can reinterpret them.
            if budget_only or any(marker in text for marker in _JSON_MARKERS):
                return text, False
    if budget_only:
        return text, False
    updated, redacted = _scan_plain_text(text, tokens_checked=tokens_checked)
    if stabilize and redacted and (_JOINED_QUOTE.search(updated) or '\n' in updated or '\r' in updated):
        updated = _stabilize_text(updated, nesting, redact_keys, budget)
    return updated, redacted


def _scan_plain_text(text, *, tokens_checked=False):
    original = text
    text, changed = strip_private(text)
    updated = _redact_spans(text, _pem_spans(text))
    changed = changed or updated != text
    text = updated
    updated = _redact_spans(text, _curl_argv_spans(text)) if '-' in text else text
    changed = changed or updated != text
    text = updated
    updated = _redact_spans(text, _curl_password_spans(text))
    changed = changed or updated != text
    text = updated
    # The key scanner already checked the original text. Earlier replacements
    # can expose a token boundary, so scan again if they changed the text.
    updated = _redact_tokens(text) if not tokens_checked or text != original else text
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


def _stabilize_text(text, nesting, redact_keys, budget):
    # A redacted quoted or multiline fragment can expose an adjacent assignment.
    # This bounded pass applies only to changed raw text; decoded JSON validates its own strings.
    # Each pass of decoded text spends the allowance of its original string.
    for _ in range(2):
        try:
            text, changed = _rescan(_scan_text, text, nesting, budget, False, redact_keys=redact_keys)
        except MemoryError as error:
            if error.code != 'invalid_secret_assignment':
                raise
            return REDACTED
        if not changed:
            return text
    # Keep a canonical marker if the altered fragments still lack a stable parse.
    return REDACTED



def _hide_strings(value, depth=0):
    """The strings of a value that follows an open private block, in the shape they had: only the strings change."""
    if depth > 16:
        raise MemoryError('invalid_capture_text', 'Privacy input exceeds its supported bound', 422)
    if isinstance(value, str):
        return PRIVATE if value else value
    if isinstance(value, dict):
        return {key: _hide_strings(child, depth + 1) for key, child in value.items()}
    if isinstance(value, (list, tuple)):
        return [_hide_strings(child, depth + 1) for child in value]
    return value


def sanitize_payload(payload, *, scanned=None, scanned_keys=None, report=None):
    """Reuse and retain clear strings within the same request.

    The text fields are scanned in one order: title, content, problem, correction, evidence, tags and facts (subject,
    predicate, object, evidence_quote), and inside a string that holds JSON, in document order. A private block left
    open hides everything after it in that order, up to the strings of `structured` (after the facts); the
    classification and the source are not rewritten. `report`, if given, receives `private: True` when any private text
    was removed.
    """
    result=copy.deepcopy(payload)
    changed=False
    scope=_PrivateScope()
    token=_SCOPE.set(scope)

    def scan(value):
        if scanned is not None and value in scanned and not scope.hidden:
            return value, False
        updated, redacted = _sanitize_text(value)
        if scanned is not None and not redacted:
            scanned.add(value)
        return updated, redacted

    def sanitize(value):
        nonlocal changed
        if isinstance(value,str):
            updated, redacted = scan(value)
            changed = changed or redacted
            return updated
        return value
    try:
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
                        cleaned, redacted = scan(fact[key])
                        drop = drop or redacted
                        fact[key]=cleaned
            if drop:
                changed=True
                continue
            facts.append(fact)
        if 'facts' in result:
            result['facts']=facts
    finally:
        _SCOPE.reset(token)  # the source and the metadata are rejected, never rewritten: they carry no block of their own
    if report is not None and scope.stripped:
        report['private']=True
    if scope.hidden and result.get('structured') is not None:
        result['structured']=_hide_strings(result['structured'])
        changed=True
    if result.get('source') is not None:
        try:
            sensitive=has_sensitive(result['source'], scanned=scanned, scanned_keys=scanned_keys)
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
        # The answer is not used on purpose: these values are kept as they come (a sensitive string in `structured` is
        # not an error). The walk is for what it raises: the bounds of the tree and of the scan, and a malformed or
        # stray private tag, which rejects the capture.
        has_sensitive(metadata, scanned=scanned, scanned_keys=scanned_keys)
    return result,changed


def _truncate_log(text, limit):
    if len(text) > limit:
        while limit and not text[limit - 1].isspace():
            limit -= 1
    return text[:limit]


def redact_log(text):
    """Apply the capture rules to a bounded log line. Hide text that cannot be parsed."""
    try:
        line = str(text)
        prefix = _truncate_log(line, 4096)
        # Truncation breaks JSON before the decoder sees its members, escaped or not.
        if len(prefix) < len(line) and _JSON_TEXT_START.match(prefix):
            return REDACTED
        scanned = _sanitize_text(prefix, redact_keys=True)[0]
        return _truncate_log(scanned, 2000)
    except (MemoryError, RecursionError, ValueError):
        return REDACTED


def has_sensitive(value, *, scanned=None, scanned_keys=None):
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
                if scanned_keys is not None and name in scanned_keys:
                    sensitive_key = scanned_keys[name]
                else:
                    _, sensitive_key = _sanitize_key(name)
                    if scanned_keys is not None:
                        scanned_keys[name] = sensitive_key
                sensitive |= sensitive_key
                if (_secret_member(name, item)
                        or _entropy_member(name, item)):
                    sensitive = True
                else:
                    pending.append((item,depth+1))
        elif isinstance(current,(list,tuple)):
            pending.extend((item,depth+1) for item in current)
    return sensitive
