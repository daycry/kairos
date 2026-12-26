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
import sys
import json
import functools
import inspect
import logging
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
    r'|glpat-[A-Za-z0-9_-]{20,}|hf_[A-Za-z0-9]{30,}|npm_[A-Za-z0-9]{36,}|mpo?_[A-Za-z0-9_-]{43,}|kinv_[A-Za-z0-9_-]{43,}|GOCSPX-[A-Za-z0-9_-]{20,})'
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
# The schemes of an Authorization header, Proxy-Authorization and X-*-Authorization; the credential is what follows.
_BASIC_SCHEME = re.compile(
    r'(?:Basic|Bearer|Token|Digest|ApiKey|Negotiate|NTLM|Bot|Hawk|OAuth|SharedKeyLite|SharedKey|AWS4-HMAC-SHA256)[ \t]+',
    re.IGNORECASE | re.ASCII)
_AUTHORIZATION_NAME = re.compile(r'(?:^|[-_])authorization\Z', re.IGNORECASE | re.ASCII)
# Their credentials are a list of parameters: all of the line.
_LINE_SCHEMES = frozenset(('digest', 'hawk', 'oauth', 'aws4-hmac-sha256'))
_BASIC_VALUE = re.compile(r'''[A-Za-z0-9+/]+={0,2}(?=$|[ \t\r\n\f\v,;&}\]"'])''')
# A continuation has a full base64 quantum and an indentation or padding signal.
_BASIC_CONTINUATION = re.compile(r'(?:\r\n|[\r\n])([ \t]*)([A-Za-z0-9+/]{8,}={0,2})(?=[ \t]*(?:[\r\n]|$))')
_JWT_PREFIX = re.compile('eyJ')
_JWT_RUN = re.compile(r'[A-Za-z0-9_-]*')
_JWT_TAIL = re.compile(r'\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}')
# ASCII white space and the Unicode spaces (no-break, en and em, ideographic) that separate the words of a command.
_SP = r' \t   -   　'
_SPN = _SP + r'\r\n'
_SECRET_NAME=re.compile(r'^_auth$|(?:^|_)(?:password|passwd|pwd|passphrase|secret|token|credentials?|api_?key|access_?key(?:_id)?|secret_access_key|access_token|client_secret|private_key|connection_string|authorization|cookie|dsn)$|^pgpassword$',re.IGNORECASE | re.ASCII)
_NAME_INITIAL = frozenset(_SCHEME_LETTERS + '_')
_NAME_CHARS = _NAME_INITIAL | frozenset('0123456789.-')
_NAME_LETTERS = ''.join(sorted(_NAME_CHARS))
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
    r'(?:^|(?<=[\r\n;&|(\x22\x27\x60]))[ \t]*(?P<command>set|setenv|setx|SET|SETENV|SETX)(?P<flags>(?:[' + _SP + r']+--?[A-Za-z][A-Za-z-]*)*)[' + _SP + r']+'
    r'(?P<name>[A-Za-z_][A-Za-z0-9_]{2,127})[' + _SP + r']+(?=[^' + _SPN + r'=])'
)
# SET NAME=a b (cmd): the value is the rest of the line, or up to & or |.
_CMD_SET = re.compile(
    r'(?:^|(?<=[\r\n&(]))[ \t]*(?:set|SET)[ \t]+(?:/[Aa][ \t]+)?(?P<quote>")?(?P<name>[A-Za-z_][A-Za-z0-9_]{2,127})=(?=[^\r\n])'
)
_CMD_END = re.compile(r'[\r\n&|]')
# Where a value read up to its closing quote ends: the quote of set "NAME=a b" (followed by the end of the command),
# and the quote of -pass "pass:a b" or 'pass:a b'.
_QUOTE_STOPS = {
    'qc': re.compile(r'"(?=[ \t]*(?:[&|\r\n)<>]|\Z))'),
    'qd': re.compile(r'(?<!\\)"'),
    'qs': re.compile(r"'"),
}
_LINE_END_CHARS = re.compile(r'[\r\n]')
# The window: the most that a search which can extend itself (a word, glued pieces, a string glued to a value, the end of a
# line, a closer) reads from where it starts. What goes past it is not read for more structure: a string that has not
# closed by then is taken as unclosed, so that the value is redacted up to the next field separator or the end of the line
# and the scan goes on from there. The longest word of the corpus is 215 characters (its longest text 246) and a JWT, a SAS token
# or an Authorization header is under 2 KiB, so 4 KiB leaves the real values whole, and a scan costs at most the window squared
# for each match.
_WINDOW = 4096
# Where an unclosed string glued to a value ends: a field separator (, ; |), the name= that follows white space (the match
# starts at the name; _pasted_string_end gives back the white space before it) or the end of the line. No run of white
# space is read by it: a pattern that did backtracked over every run (CWE-1333).
_FIELD_END = re.compile(r'[,;|\r\n]|(?<=[ \t])[A-Za-z_][A-Za-z0-9_.-]*=')
# The work budget, independent of the rules: the loops of the scan of a text count what they read (an iteration, the
# characters of a word or a token), and a text that costs more than _WORK_FACTOR units for each of its characters plus
# _WORK_BASE is refused: `redaction_budget_exceeded`, a 422 like `invalid_private_block`, so nothing is stored and nothing is
# left in clear (has_sensitive says True, redact_log hides the line). It does not fall back to a coarser reading: a coarser
# rule that lets through what the fine ones redact is a way out for whoever builds a text that costs enough (CWE-200).
# It is a count, not a clock, so the same text always ends the same way, and the scan stops as soon as it is over. The
# patterns themselves are not counted: the pattern guards of the tests read them.
# The budget is the text's: its strings, its stabilization and its rescans share it, whoever opens the scope (sanitize_payload
# too). What the texts of the tests cost, in units for each character (all the passes of a text): the corpus 1.4, the stress
# families 3.2, the words of the patterns 1, the random texts 9.6, `Set-Item "':` repeated 4.9, and the most, 24 long words for
# each Set-Item of a line, 163 (a word of PowerShell counts one unit for each character that it reads: a quarter of it hid
# the real cost, 3 times the time that the budget said). A denser text of that family is refused, not slow. A unit measures
# time: UnitCoherenceTests keeps every family within 8 times the median and what the budget admits of a family within 12 us for
# each character; UnitsPerCharacterTests keeps every other family under half of the budget.
_WORK_FACTOR = 256
_WORK_BASE = 20000
# What each turn of a loop of the analyzers costs on top of the characters that it reads: a Python step is some 100 times a
# character of a pattern run (fix 14: a `set` after a quote read the words of the line again, 2 characters and 3 us each, at 2
# units a turn: 125 times the time of prose for 256 units of budget). The value is the time of a turn over the time of a unit.
_STEP = 150
# The turn of a loop over the words of a line (a regex, a few tests): a third of a turn of the analysis. And what the tight loop of a
# run of plain words of a list costs for each word.
_STEP_WORD = 50
_STEP_ITEM = 85
# What a word of a list goes on to after its own end: a value ends at a blank or at one of ; , ) & } ] and a quote, and a pipe is none of
# them (`a|b` is one value, the one that the generic path gives it), so the first word, the words of a list and `NAME=` end alike.
_ITEM_TAIL = re.compile(r'[^ \t\r\n\f\v;,)&}\]"\']*')
_PLAIN_WORD = re.compile(r'[^"\'`\\$]+')
# ENV and ARG of a Dockerfile are not shell: no command ends at ; or &, no structure at , ) } ]. A word ends at a blank outside the quotes.
_DOCKER_WORD = re.compile(r'''(?:"(?:[^"\\\r\n]|\\.)*"?|'[^'\r\n]*'?|\\[^\r\n]|[^ \t\r\n"'\\])+''')
_DOCKER_TAIL = re.compile(r'[^ \t\r\n\f\v"\']*')
# The value of an assignment that is the first thing on its line (.env, ini, YAML, ENV KEY=VALUE of a Dockerfile) is not inline structured text:
# its plain word goes on through `;`, `,` and `&` (unless the next field, `name=`, follows) up to a blank, a quote, a backslash or a `) } ]`
# (the paths that read those keep them). Where the line starts is looked for within 200 characters.
_LINE_HEAD = re.compile(r'[ \t]*(?:export[ \t]+)?\Z')
_DOCKER_HEAD = re.compile(r'[ \t]*(?:ENV|ARG)[ \t]+(?:[A-Za-z_][A-Za-z0-9_.-]*=[^ \t\r\n"\']*[ \t]+)*\Z')
_YAML_HEAD = re.compile(r'[ \t]*(?:-[ \t]+)*\Z')
_LINE_VALUE = re.compile(r'''(?:[^ \t\r\n"'\\)}\];,&]|[;,&](?![A-Za-z_][A-Za-z0-9_.-]*=))+''')
_WORK = ContextVar('privacy_work', default=None)
_LOG = logging.getLogger(__name__)
WORK_LIMIT_HITS = 0  # how many texts went over the budget since the start (a metric: no text in it)


class _WorkExceeded(MemoryError):
    """The budget is over. It is the domain error itself (422 `redaction_budget_exceeded`), not a private exception that each
    border has to convert: whatever scan raises it, from wherever it is called, it comes out as what the API answers (fix 15: a
    scan of tokens and keys, outside the try of the assignments, let a private one out as a 503)."""

    def __init__(self):
        super().__init__('redaction_budget_exceeded', 'The text costs too much to redact; it cannot be stored', 422)


def _spend(amount=1):
    work = _WORK.get()
    if work is not None:
        work[0] -= amount
        if work[0] < 0:
            global WORK_LIMIT_HITS
            WORK_LIMIT_HITS += 1
            _LOG.warning('privacy work budget exceeded')  # no text in the log
            raise _WorkExceeded()


UNEXPECTED_ERRORS = 0  # how many times a public function met an exception that nobody foresaw (a metric: no text in it)


def _fail_closed(closed, log=True, types=None):
    """The border of a public function of this module (fix 16). The errors of the domain (MemoryError, the 422 of the redaction) go
    through as they are. Any other exception, one that nobody foresaw (an IndexError at the end of a text), is the end of a scan that
    cannot say what a text holds, so it is answered as a text that was not scanned is: `'refuse'` raises the 422 `invalid_capture_text`
    (a write: nothing is stored and the quota goes back); any other value is what the function answers instead (`True` for a
    predicate that asks if a text is sensitive, the marker for a line of log). It is counted and logged by type, never with text.
    Whoever adds a public function decorates it: tests/test_privacy_cost.py walks them all."""
    def decorate(function):
        signature = inspect.signature(function)
        expected = types or {}

        @functools.wraps(function)
        def guarded(*args, **kwargs):
            bound = signature.bind(*args, **kwargs)  # an error of the caller (an argument that does not exist, a payload that is no dict)
            for name, kind in expected.items():      # is a TypeError, not a refusal of the text
                if not isinstance(bound.arguments.get(name), kind):
                    raise TypeError('%s takes %s' % (name, kind.__name__))
            try:
                return function(*args, **kwargs)
            except MemoryError:
                raise
            except Exception as error:
                global UNEXPECTED_ERRORS
                UNEXPECTED_ERRORS += 1
                if log:
                    _LOG.warning('privacy scan failed: %s', type(error).__name__)
                if closed == 'refuse':
                    raise MemoryError('invalid_capture_text', 'Privacy input cannot be scanned', 422) from None
                return closed
        guarded.fail_closed = True
        return guarded
    return decorate


def work_units(text):
    """The units of work that the loops of the assignment scan count for a text (the calibration and the tests read it)."""
    work = _WORK.set([1 << 60])
    try:
        _assignments(text)
    except MemoryError:
        pass
    finally:
        spent = (1 << 60) - _WORK.get()[0]
        _WORK.reset(work)
    return spent
# A .pgpass line: exactly five fields, host:port:database:user:password, whose password may hold escaped colons.
# The host is a name with a letter, an IPv4 address or *, the port is 1-65535 or *, and a line of hexadecimal groups
# (an IPv6 address, a MAC address) or a time stamp is not one (_pgpass_line).
_PGPASS = re.compile(
    r'(?:^|(?<=[\r\n]))[ \t]*(?P<name>(?P<host>[^:\s]+):(?P<port>[^:\s]+):(?P<database>[^:\s]+):(?P<user>[^:\s]+)):'
    r'(?P<password>(?:\\.|[^:\r\n\\])+)(?=\r|\n|\Z)'
)
_PGPASS_HOST = re.compile(
    r'\*|(?:[0-9]{1,3}\.){3}[0-9]{1,3}'
    r'|(?![0-9]{4}-[0-9]{2}-[0-9]{2})(?=[^A-Za-z]*[A-Za-z])[A-Za-z0-9_](?:[A-Za-z0-9_-]*[A-Za-z0-9_])?'
    r'(?:\.[A-Za-z0-9_](?:[A-Za-z0-9_-]*[A-Za-z0-9_])?)*')
# A version (v1) or a word of prose in a field is not a host, a database or a user.
# The output of grep -n (`compose.yaml:7:image:redis:7`): a file name, a line number below 1024 and two more fields.
# Code and text only: a script, an environment or a configuration file (sh, bash, zsh, ps1, env, ini, cfg, conf, toml, yaml,
# json, properties) can hold a pasted .pgpass line, so a host with one of those is a host (`backup.sh:22:prod:admin:pw`).
_PGPASS_FILES = frozenset((
    'xml', 'md', 'txt', 'html', 'htm', 'js', 'mjs', 'cjs', 'ts', 'tsx', 'jsx', 'py', 'go', 'rs', 'java', 'kt', 'c', 'h', 'cpp',
    'hpp', 'cc', 'cs', 'php', 'rb', 'sql', 'css', 'scss', 'log', 'csv', 'lock', 'gradle', 'tf', 'proto', 'vue', 'swift', 'pl',
    'lua', 'rst', 'tex',
))
_PGPASS_VERSION = re.compile(r'[vV][0-9]+(?:\.[0-9]+)*\Z')
_PGPASS_WORDS = frozenset((
    'fix', 'fixme', 'todo', 'this', 'that', 'these', 'those', 'later', 'soon', 'here', 'there', 'now', 'then', 'done', 'ok',
    'note', 'notes', 'release', 'release-notes', 'releases', 'changelog', 'bug', 'bugs', 'issue', 'issues', 'see', 'and',
    'the', 'for', 'with', 'wip', 'tbd', 'tba', 'next', 'step', 'steps', 'later', 'hack', 'xxx', 'warn', 'warning', 'error',
    'info', 'debug', 'ticket', 'item', 'line', 'page', 'section', 'chapter', 'version',
))
_PGPASS_PORT = re.compile(r'\*|[1-9][0-9]{0,4}')
_PGPASS_HEX = re.compile(r'[0-9A-Fa-f]{1,4}')
# A .netrc entry: machine HOST or default, with login, account and port, and its password.
# Without login, account or port the host has to look like one (a dot): `machine learning password reset` is prose.
_NETRC = re.compile(
    r'(?:^|(?<=[' + _SPN + r']))(?:machine[' + _SPN + r']+\S+(?:[' + _SPN + r']+(?:login|account|port)[' + _SPN + r']+\S+)+'
    r'|machine[' + _SPN + r']+(?=\S*\.)\S+'
    r'|default(?=[' + _SPN + r']+(?:login|account)\b)(?:[' + _SPN + r']+(?:login|account|port)[' + _SPN + r']+\S+)*)'
    r'[' + _SPN + r']+(?P<name>password)[' + _SPN + r']+(?=\S)'
)
# npm config set //registry/:_authToken v, yarn config set npmAuthToken v and aws configure set aws_secret_access_key v.
_CONFIG_SET = re.compile(
    r'(?<![A-Za-z0-9_-])(?:(?:npm|yarn|pnpm)[ \t]+config|aws[ \t]+configure)[ \t]+set[ \t]+(?:--?[A-Za-z-]+[ \t]+)*'
    r'(?:[^\s=]*[:/])?(?P<name>[A-Za-z_][A-Za-z0-9_.-]{2,127})[ \t]+(?=[^ \t\r\n=])'
)
# openssl -pass pass:v, -passin pass:v and -passout pass:v.
_OPENSSL_PASS = re.compile(r'''(?<![A-Za-z0-9_-])(?P<name>-pass(?:in|out)?)[''' + _SP + r''']+(?P<quote>["']?)pass:''')
# Commands that take the password in a flag: sshpass -p v, sshpass -pv and docker login -p v.
_PASSWORD_FLAG = re.compile(
    r'''(?<![A-Za-z0-9_-])(?:sshpass|(?:docker|podman)[''' + _SP + r''']+login)(?![A-Za-z0-9_-])[^\r\n;&|]{0,512}?'''
    r'''(?P<name>[''' + _SP + r''']-p)(?:[''' + _SP + r''']+(?=[^''' + _SPN + r'''-])|(?=[^''' + _SPN + r''']))''',
)
# mysql -pv, mysqladmin and mysqldump: a command (at the start of a line, after a separator or a quote, behind sudo or
# docker exec) whose words before -p are options and the values of -h, -u, -P, -D, -S and -e. Prose that mentions
# mysql and then -pedantic is not one.
# The command: at any path (/usr/bin/mysql, "C:\Program Files\MySQL\bin\mysql.exe") with or without .exe, behind the wrappers
# that run it (sudo -u mysql, env X=1, nohup, timeout 5) or docker exec. A command starts at the beginning of the text, of a
# line, or after ; & | ( or a quote; the wrappers and its arguments are read word by word (_mysql_command_at,
# _mysql_password_forms), never with a pattern that can take the next command's words for its own.
_MYSQL_START = re.compile(r"""(?:^|(?<=[\r\n;&|("'`]))[ \t]*""")
_MYSQL_WORD = re.compile(
    r"""(?:(?<=["'])[^"'\r\n]{0,260}?[/\\]|[^\s;&|"'<>()=`]*[/\\])?"""
    r"""(?:(?P<dump>mysql(?:dump|check|import|show)|mariadb-(?:dump|check|import|show))"""
    r"""|mysql(?:admin|slap|pump|binlog)?|mariadb(?:-(?:admin|slap|binlog))?)(?:\.exe)?["']?(?![A-Za-z0-9_.-])""")
_SHELL_TOKEN = re.compile(r"""[^\s;&|()<>"'`]+""")
_MYSQL_WRAPPERS = frozenset(('sudo', 'doas', 'env', 'exec', 'time', 'nohup', 'command', 'nice', 'watch', 'xargs', 'stdbuf',
                             'setsid', 'timeout'))
_MYSQL_RUNNERS = frozenset(('docker', 'podman', 'kubectl'))
_MYSQL_ASSIGNMENT = re.compile(r'[A-Za-z_][A-Za-z0-9_]*=')
_MYSQL_DURATION = re.compile(r'[0-9][0-9.]*[smhd]?\Z')
_BLANK_RUN = re.compile(r'[ \t]+')
_COMMAND_STOP = re.compile(r'[\r\n;&|]')
# The blanks between the arguments: ASCII and the Unicode spaces that separate words.
_MYSQL_BLANKS = ' \t\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u202f\u205f\u3000'
_MYSQL_ARGUMENT = re.compile(r"""\"[^\"\r\n]*\"|'[^'\r\n]*'|[^\s;&|\"']+""")
_MYSQL_TAKES_VALUE = re.compile(r'-[huPDSe]\Z')
_MYSQL_ANY_PASSWORD = re.compile('[' + _MYSQL_BLANKS + ']-p(?=[^' + _MYSQL_BLANKS + r'\r\n])')
# ENV NAME value and ARG NAME value (Dockerfile): the rest of the line is the value.
# In upper case it is the instruction; in lower case only a name in upper case counts (`env token rotation` is prose).
_DOCKER_ENV = re.compile(
    r'(?:^|(?<=[\r\n]))[ \t]*(?P<command>(?i:ENV|ARG))[' + _SP + r']+(?P<name>[A-Za-z_][A-Za-z0-9_]{2,127})[' + _SP
    + r']+(?=[^=' + _SPN + r'])'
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
# Set-Item -Path Env:NAME -Force -Value v, Set-Item -Value v -Path Env:NAME, New-Item -Path Env: -Name NAME -Value v and
# Set-Item Env:NAME v (PowerShell): the command is read word by word (_env_item_forms), so that the parameters can come
# in any order and -Value:v attaches its value.
_PS_COMMAND = re.compile(r'(?<![A-Za-z0-9_-])(?:Set|New|Add)-(?:Item|Content)(?=[ \t])', re.IGNORECASE | re.ASCII)
_PS_NEXT_COMMAND = re.compile(r'(?:Set|New|Add)-(?:Item|Content)\Z', re.IGNORECASE | re.ASCII)
# A word is its pieces glued together; a backtick escapes the character after it (a quote outside a string too).
_PS_WORD = re.compile(r'''(?:"(?:[^"`\r\n]|`.)*"?|'[^'\r\n]*'?|`[^\r\n]|\$\([^)\r\n]{0,256}\)?|[^ \t\r\n;&|"'`])+''')
_PS_GAP = re.compile(r'[' + _SP + r']+')
_PS_PARAMETER = re.compile(r'-(?P<name>[A-Za-z]+)(?P<colon>:)?', re.ASCII)
_PS_TAKES_ARGUMENT = frozenset((
    'path', 'literalpath', 'name', 'value', 'itemtype', 'type', 'encoding', 'filter', 'include', 'exclude', 'credential',
    'stream', 'delimiter',
))
_PS_PATH = re.compile(r'''(?P<quote>["']?)Env:[\\/]?(?:''' + _FORM_NAME + r''')?(?P=quote)''', re.IGNORECASE | re.ASCII)
_PS_NAME = re.compile(r'''(?P<quote>["']?)''' + _FORM_NAME + r'''(?P=quote)''', re.ASCII)
# ${env:NAME} = v (PowerShell).
_BRACED_ENV = re.compile(
    r'''\$\{env:''' + _FORM_NAME + r'''\}[ \t\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]*\+?=(?![=~])'''
    r'''[ \t\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]*''',
    re.IGNORECASE | re.ASCII,
)
# The words of a fish list after `set -x NAME`: every one is an element.
# A word is its pieces glued together: `abc"x"` is one word, so that the redaction of a first word with a glued string
# leaves the same text for the second pass.
_SET_WORD = re.compile(r'''(?:"(?:[^"\\\r\n]|\\.)*"?|'[^'\r\n]*'?|\\[^\r\n]|[^ \t\r\n;&|"'\\])+''')
_SETX_OPTION = re.compile(r'/[A-Za-z]\Z')
_SET_GAP = re.compile(r'[' + _SP + r']+')
_SET_REST = re.compile(r'[^' + _SPN + r';&|]*')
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
# The attributes of a start tag up to its > : a quoted value can hold a >.
_XML_ATTRIBUTES = r'''(?:"[^"<]*"|'[^'<]*'|[^<>"'])*'''
_XML_CLOSING = re.compile(r'</[ \t\r\n]*([A-Za-z_][A-Za-z0-9_.:-]{0,127})[ \t\r\n]*>')
# <NAME>v</NAME> and <ns:NAME>v</ns:NAME>: an element whose text runs straight
# to its own closing tag.
_XML_ELEMENT = re.compile(
    r'<(?P<prefix>(?:[A-Za-z_][A-Za-z0-9_.-]{0,63}:)?)' + _FORM_NAME
    + r'(?:[ \t\r\n]' + _XML_ATTRIBUTES + r')?(?<!/)>(?=' + _XML_COMMENTS + r'[ \t\r\n]*<!\[CDATA\[|' + _XML_COMMENTS
    + r'[^<]*(?:<!--[^<>]{0,256}-->[^<]*)*</(?P=prefix)(?P=name)[ \t\r\n]*>)')
# <property name="NAME">v</property>, <entry key="NAME">v</entry> and
# <add value="v" key="NAME"/>: a start tag with attributes, read one tag at a time.
_XML_START_TAG = re.compile(
    r'<(?P<tag>[A-Za-z_][A-Za-z0-9_.:-]{0,127})[ \t\r\n](?P<attributes>' + _XML_ATTRIBUTES + r')>')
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
    r'|(?P<opening>[A-Za-z_][A-Za-z0-9_.:-]{0,127})(?:[ \t\r\n]' + _XML_ATTRIBUTES + r'|/)?>'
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
_YAML_PROPERTIES = re.compile(r'(?:[&!][^ \t\r\n\f\v,\[\]{}]+[ \t]+)+')
_YAML_BLOCK = re.compile(r'[|>](?:([1-9])[+-]?|[+-]([1-9])?)?[ \t]*(?:#|\r?\n)')
_LINE_END = re.compile(r'\r?\n')
_YAML_BREAK = re.compile(r'[\r\n]')
_YAML_LINE_INDENT = re.compile(r'[ \t]*')
_YAML_ITEM = re.compile(r'-(?=[ \t\r\n]|\Z)')
_YAML_SAME_LINE_ITEM = re.compile(r'-[ \t]+(?=[^ \t\r\n])')
_YAML_WORD_END = re.compile(r'[ \t\r\n\f\v,\[\]{}]')  # what ends an anchor or a tag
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


@_fail_closed(True)
def secret_name(key):
    return _secret_name(_normalize_name(key))


@_fail_closed(True)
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
    for match in _matches(pattern, text):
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
        _spend(_STEP)  # a separator that may have a name before it: up to 128 steps back from it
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
        for match in _matches(pattern, text):
            forms.append((match.start('quote'), match.start('name'), match.end('name'),
                          match.end(), separator, None))
    if 'set' in text or 'SET' in text:
        reach = 0
        for match in _matches(_SHELL_SET, text):
            if (not match['flags'] and not match['name'].isupper()
                    and match['command'] not in ('setenv', 'SETENV', 'setx', 'SETX', 'SET')):
                continue  # without a flag only an upper-case name, so that prose keeps its words
            if match.start() < reach:
                continue  # inside a word that filled the window: it is not read for more commands
            # The words after the value of setx are options (/M, /S server) as soon as one starts with a slash and a letter.
            opener = text[match.start() - 1] if match.start() and text[match.start() - 1] in '"\'`' else ''
            if opener == '`':
                opener = '`' * _tick_run(text, match.start() - 1)[1]  # a code span of two or three backticks
            found, reach = _word_list_forms(text, match, match['command'] in ('setx', 'SETX'), opener)
            forms.extend(found)
    if 'SET' in text or 'set' in text:
        for match in _matches(_CMD_SET, text):
            if _secret_name(_normalize_name(match['name'])):
                forms.append((match.start('name') - (2 if match['quote'] else 1), match.start('name'), match.end('name'),
                              match.end(), 'qc' if match['quote'] else 'm', None))
    if text.count(':') >= 4:
        for match in _matches(_PGPASS, text):
            if _pgpass_line(match):
                forms.append((match.start('name'), match.start('name'), match.end('name'), match.start('password'),
                              'l', 'password'))
    if 'password' in text:
        for match in _matches(_NETRC, text):
            forms.append((match.start('name'), match.start('name'), match.end('name'), match.end(), '=', None))
    if 'set' in text:
        for match in _matches(_CONFIG_SET, text):
            forms.append((match.start('name'), match.start('name'), match.end('name'), match.end(), '=', None))
    if '-pass' in text:
        for match in _matches(_OPENSSL_PASS, text):
            forms.append((match.start('name'), match.start('name'), match.end('name'), match.end(),
                          {'"': 'qd', "'": 'qs'}.get(match['quote'], '='), 'password'))
    if '-p' in text:
        for match in _matches(_PASSWORD_FLAG, text):
            forms.append((match.start('name'), match.start('name'), match.end('name'), match.end(), '=', 'password'))
        reach = 0
        for begin in _matches(_MYSQL_START, text):
            if begin.end() >= reach:
                command = _mysql_command_at(text, begin.end())
                if command:
                    # Inside a quoted stretch (a Markdown code span, a bash -c string) its closing quote ends the command.
                    opener = text[begin.start() - 1] if begin.start() and text[begin.start() - 1] in '"\'`' else ''
                    found, reach = _mysql_password_forms(text, *command, opener)
                    for start, end, value in found:
                        # `"mysql -p"S3cr3t X"`: the value starts after the closing quote that follows -p ('mq'), and it is the
                        # shell word or up to the next quote of the stretch, as when the quote opened the value
                        pasted = bool(opener) and value == end + 1 and text[end] == opener
                        separator = ('mq' if pasted else 'mp') + opener if opener else '='
                        forms.extend([(start, start, end, value, separator, 'password')])
    if 'ENV' in text or 'ARG' in text or 'env' in text or 'arg' in text:
        reach = 0
        for match in _matches(_DOCKER_ENV, text):
            if (match['command'].isupper() or match['name'].isupper()) and match.start() >= reach:
                found, reach = _word_list_forms(text, match, docker=True)
                forms.extend(found)
    if 'fetch' in text:
        for match in _matches(_ENV_FETCH_BLOCK, text):
            forms.append((match.start('quote'), match.start('name'), match.end('name'), match.end(), '=', None))
    if ':' in text:
        forms.extend(_env_item_forms(text))
    if '${' in text:
        for match in _matches(_BRACED_ENV, text):
            forms.append((match.start(), match.start('name'), match.end('name'), match.end(), '=', None))
    if '</' in text or '<![CDATA[' in text:
        for match in _matches(_XML_ELEMENT, text):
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


def _has_closer(text, name, position, missing):
    """Whether a closing tag of the name starts at or after position. The closing tags are indexed once, by name."""
    index = missing.get('</')
    if index is None:
        index = missing['</'] = {}
        for closing in _XML_CLOSING.finditer(text):
            index.setdefault(closing[1], []).append(closing.start())
    positions = index.get(name)
    return bool(positions) and bisect_left(positions, position) < len(positions)


def _xml_content_texts(text, position, name, missing, require_close=False):
    """Where the pieces of text begin inside the element whose start tag ends at position.

    They are its own text and the text of what it holds (elements, CDATA), read up to its closing tag or the end of
    the text, so a text that is only the next sibling is not inside. A closing tag of a name that is not open here
    means that the start tag held nothing, and the result is empty. The first _XML_WALK tokens are read. With
    require_close (a self-closed or empty tag, whose text can only be what precedes its closing tag) the element has to
    close.
    """
    if require_close and not _has_closer(text, name, position, missing):
        return []
    found = []
    closed = False
    names = [name]
    for _ in range(_XML_WALK):
        _spend(_STEP)
        mark = text.find('<', position)
        if _NOT_BLANK.search(text, position, mark if mark >= 0 else len(text)):
            found.append(position)
        if mark < 0:
            break
        token = _XML_TOKEN.match(text, mark, mark + _WINDOW)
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


def _pgpass_line(match):
    """Whether a line of five fields is a .pgpass entry: a host (a DNS name, an IPv4 address or *, not a version), a port,
    a database and a user that are names (with a letter, or *), and not a time stamp or a hexadecimal sequence. A host
    with a dot (or an IP) is a host as it stands, so its database and user can be any names (`notes`, `todo`, `prod.log`
    as a host: the numeric fields of a log line, `build.log:2026:12:18:ok`, are not names); a host without one is read as
    prose when its database or user is a word of prose (`TODO:1:fix:this:later`)."""
    host = match['host']
    if (not _PGPASS_HOST.fullmatch(host) or not _PGPASS_PORT.fullmatch(match['port'])
            or (match['port'] != '*' and int(match['port']) > 65535)):
        return False
    if _PGPASS_VERSION.match(host):
        return False
    if host.rpartition('.')[2].lower() in _PGPASS_FILES and '.' in host and match['port'] != '*' and int(match['port']) < 1024:
        return False  # grep -n output; a file name host with a real port (prod.log:5432) is still a host
    dotted = '.' in host
    for field in (match['database'], match['user']):
        if field != '*' and (not any(character.isalpha() for character in field)
                             or (not dotted and field.lower() in _PGPASS_WORDS)):
            return False
    fields = (match['host'], match['port'], match['database'], match['user'], match['password'])
    return not all(_PGPASS_HEX.fullmatch(field) for field in fields)


def _ps_argument_kind(name):
    if len(name) >= 3 and 'value'.startswith(name):
        return 'value'
    if name in ('path', 'literalpath', 'pspath', 'lp'):
        return 'path'
    return name


def _env_item_forms(text):
    """Set-Item, New-Item, Set-Content and Add-Content on an environment variable: the name, and the value where it is.

    The words of the command are read up to its end, parameters in any order, with -Value:v attached or apart. A word reads
    no further than the window, and the commands inside one that fills it are not read. (A command inside a shorter word,
    as in `Set-Content setup.ps1 'Set-Item Env:API_TOKEN x'`, is read: its value is a secret all the same.)
    """
    reach = 0
    read = {}  # the word that follows a position, read once for every command that gets there
    for command in _PS_COMMAND.finditer(text):
        if command.start() < reach:
            continue
        position = command.end()
        words = []
        _spend(_STEP)
        while len(words) < 24:
            if position in read:
                _spend(_STEP_WORD)
                entry = read[position]
            else:
                gap = _PS_GAP.match(text, position)
                word = _word_at(_PS_WORD, text, gap.end()) if gap else None
                entry = read[position] = (word.span(), bool(_PS_NEXT_COMMAND.match(text, word.start(), word.end()))) if word else None
                if word:
                    _spend(word.end() - word.start() + 1 + _STEP_WORD)
            if not entry or entry[1]:
                break
            words.append(entry[0])
            position = entry[0][1]
            if position - entry[0][0] >= _WINDOW:
                reach = position
                break
        path = name = value = None
        positional = []
        index = 0
        while index < len(words):
            start, end = words[index]
            index += 1
            parameter = _PS_PARAMETER.match(text, start, end)
            if not parameter:
                positional.append((start, end))
                continue
            kind = _ps_argument_kind(parameter['name'].lower())
            argument = None
            if parameter['colon']:
                if parameter.end() < end:
                    argument = (parameter.end(), end)
                elif index < len(words):
                    argument = words[index]
                    index += 1
            elif kind in _PS_TAKES_ARGUMENT and index < len(words):
                argument = words[index]
                index += 1
            if argument and kind == 'value':
                value = argument
            elif argument and kind == 'path':
                path = argument
            elif argument and kind == 'name':
                name = argument
        if path is None and positional:
            path = positional.pop(0)
        if value is None and positional:
            value = positional[0]
        found = _PS_PATH.fullmatch(text, *path) if path else None
        if not found or not value:
            continue
        if found['name']:
            name_start, name_end = found.span('name')
        elif name:
            named = _PS_NAME.fullmatch(text, *name)
            if not named:
                continue
            name_start, name_end = named.span('name')
        else:
            continue
        if value[0] >= name_end:
            yield name_start, name_start, name_end, value[0], 'ps', None
        else:
            yield value[0], name_start, name_end, value[0], 'ps', None


def _mysql_command_at(text, position):
    """Where the name of the mysql command that starts at position ends, and whether it is mysqldump or its kind; None if
    the words from position are not a mysql command. Before it can come wrappers (sudo -u mysql, env X=1, timeout -k 1 5s,
    nohup...) with their options, assignments and numbers, or `docker exec ...`, as many as fit in the window."""
    value_next = False
    origin = position
    step = -1
    while position - origin < _WINDOW:
        step += 1
        found = _MYSQL_WORD.match(text, position)
        if found:
            return found.end(), bool(found['dump'])
        token = _SHELL_TOKEN.match(text, position)
        if not token:
            return None
        _spend(len(token[0]) + 1 + _STEP_WORD)
        word = token[0]
        if not step and word not in _MYSQL_WRAPPERS and word not in _MYSQL_RUNNERS:
            return None
        gap = _BLANK_RUN.match(text, token.end())
        if not gap:
            return None
        if word in _MYSQL_RUNNERS and text.startswith('exec', gap.end()) and not _SHELL_TOKEN.match(text, gap.end() + 4):
            # docker exec -i name mysql: any words up to 200 characters on the line, then the command
            limit = min(len(text), gap.end() + 200)
            stop = _COMMAND_STOP.search(text, gap.end(), limit)
            limit = stop.start() if stop else limit
            blank = _BLANK_RUN.search(text, gap.end(), limit)
            while blank:
                found = _MYSQL_WORD.match(text, blank.end())
                if found:
                    return found.end(), bool(found['dump'])
                blank = _BLANK_RUN.search(text, blank.end(), limit)
            return None
        position = gap.end()
        # options, assignments, numbers and the value of an option are the wrapper's own words
        if word.startswith('-'):
            value_next = '=' not in word
        elif value_next:
            value_next = False
        elif not (_MYSQL_ASSIGNMENT.match(word) or _MYSQL_DURATION.match(word) or word in _MYSQL_WRAPPERS
                  or word in _MYSQL_RUNNERS):
            return None
    return None


def _closes(text, index, closer):
    """Whether the quote at index closes a stretch opened by `closer`: a backslash escapes a double quote and a backtick, and
    `'\''` (a quote, an escaped quote, a quote) goes on inside a single-quoted stretch."""
    if text[index:index + 1] != closer:
        return False
    if closer == "'":
        return not (text.startswith("'\\''", index) or (index >= 2 and text.startswith("\\''", index - 1)))
    slashes = index - _backslash_start(text, index)
    return slashes % 2 == 0


_PASTED_AFTER_TICK = frozenset(('',) + tuple(_MYSQL_BLANKS) + tuple('\r\n.,;:!?)]}>"\'`'))  # what follows a run of backticks without being a word glued to it
_PASTED_AFTER = frozenset(_MYSQL_BLANKS + '\r\n.,;:!?)]}>"\'`')  # what can follow a closing quote without being pasted to it


def _find(text, needle, start, end):
    """text.find, charged for the characters that it reads whether it finds the needle or not (the budget counts what the
    scans read: a primitive that searches ahead and is not charged is a way to a quadratic cost that nothing sees)."""
    found = text.find(needle, start, end)
    _spend((found if found >= 0 else min(end, len(text))) - start + 1)
    return found


def _line_end(text, start):
    """The index of the end of the line that holds start, charged for the characters that it reads."""
    match = _LINE_END_CHARS.search(text, start)
    end = match.start() if match else len(text)
    _spend(end - start + 1)
    return end


def _tick_run(text, index):
    """The (start, length) of the run of backticks that holds index."""
    start = index
    while start and text[start - 1] == '`':
        start -= 1
    end = index
    while end < len(text) and text[end] == '`':
        end += 1
    return start, end - start


def _open_ticks(text, position):
    """The length of the run of backticks that a code span has before position (one blank may follow it), or 0."""
    index = position
    if index and text[index - 1] in ' \t':
        index -= 1
    if index and text[index - 1] == '`':
        return _tick_run(text, index - 1)[1]
    return 0


def _tick_close(text, start, length):
    """The index of the run of exactly `length` backticks that closes a code span (CommonMark: a longer or shorter run inside is
    content), within the window and the line, or -1."""
    limit = min(len(text), start + _WINDOW)
    index = start
    while (found := _find(text, '`', index, limit)) >= 0:
        if _crosses_line(text, start, found):
            return -1
        first, run = _tick_run(text, found)
        if first >= found and run == length:
            return found
        index = found + max(1, first + run - found)
    return -1


def _closing_index(text, start, closer):
    """The index of the quote that closes a stretch opened with `closer` before start, or -1 (within the window and the line). A
    closer of backticks is a code span: the run of exactly that many closes it."""
    if closer[:1] == '`':
        return _tick_close(text, start, len(closer))
    limit = min(len(text), start + _WINDOW)
    index = start
    while (found := _find(text, closer, index, limit)) >= 0:
        if _crosses_line(text, start, found):
            return -1
        if _closes(text, found, closer):
            return found
        index = found + 1
    return -1


def _crosses_line(text, start, end):
    """Whether there is a line break in text[start:end], charged for the characters that it reads."""
    match = _LINE_END_CHARS.search(text, start, end)
    _spend((match.start() if match else max(end, start)) - start + 1)
    return match is not None


def _matches(pattern, text):
    """pattern.finditer, charged a turn for each match: what the loops do for each of them is Python."""
    for match in pattern.finditer(text):
        _spend(_STEP)
        yield match


def _quoted_end(text, start, quote, limit):
    """Where the stretch that opens at start (a quote) ends, just after its closing quote, or -1 if it does not close in the
    line: a backslash escapes a double quote and a backtick."""
    index = start + 1
    while index < limit:
        found = _find(text, quote, index, limit)
        if found < 0 or _crosses_line(text, index, found):
            return -1
        if quote == "'" or _closes(text, found, quote):
            return found + 1
        index = found + 1
    return -1


def _shell_word_end(text, begin, closer=''):
    """Where the shell word that starts at begin ends: at a blank that is not escaped, at the end of the line or at a separator
    (; & | < > and a bare parenthesis) outside quotes. Its parts can be glued, as the shell does: text, a backslash and a blank
    or a tab, a stretch in "double" or 'single' quotes or in backticks, $(...) and ${...}, an escaped quote that opens a nested
    stretch (backslash and quote, S3cr3t, backslash and quote) and a single quote, backslash, single quote, single quote.
    Inside a stretch quoted with `closer` (a command of `bash -c "..."`) the closing quote ends the word, unless a character
    of a word, or another quote that closes later in the line around a text without blanks, follows it: that is the shell
    gluing the next piece to the string (`"mysql -pQx7a"'Wv8b'`).

    What it does not know where it ends is read to the end of the line, once: a quote, a `$(` or a `${` that does not close
    in the line, a word that goes past the window. It never ends a value before what it does not understand.
    Every character that it reads is charged.
    """
    limit = min(len(text), begin + _WINDOW)
    position = begin
    while position < limit:
        character = text[position]
        if character in _MYSQL_BLANKS or character in '\r\n':
            break
        if character == '\\':
            slashes = 0
            while text.startswith('\\', position + slashes):
                slashes += 1
            quote = text[position + slashes:position + slashes + 1]
            if quote in ('"', "'", '`'):
                found = _find(text, '\\' * slashes + quote, position + slashes + 1, limit)
                if found >= 0 and not _crosses_line(text, position, found):
                    position = found + slashes + 1  # an escaped quote opens a nested stretch
                    continue
            position += 2  # an escaped blank, tab or character (or the end of the text: a backslash at the end ends the word)
            continue
        if closer == "'" and text.startswith("'\\''", position):
            position += 4
            continue
        if character == closer and _closes(text, position, closer):
            following = text[position + 1:position + 2]
            if following and following not in _PASTED_AFTER:
                position += 1  # a character of a word pasted after the closing quote: part of the value
                continue
            if following in ('"', "'", '`'):
                after = text[position + 2:position + 3]
                later = -1 if following == closer else _find(text, following, position + 2, limit)
                if following == closer:
                    if after and after not in _PASTED_AFTER:
                        position += 1  # the stretch closes and opens again around the next word: the same string
                        continue
                elif later >= 0:
                    between = text[position + 2:later]
                    if not any(blank in between for blank in _MYSQL_BLANKS + '\r\n'):
                        position += 1  # a stretch pasted after the closing quote, around a text without blanks
                        continue
                elif after and after not in _PASTED_AFTER:
                    position += 1  # a quote that opens a stretch of a word and never closes: read on, to the end of the line
                    continue
            break
        if character in ('"', "'", '`'):
            end = _quoted_end(text, position, character, limit)
            if end < 0:
                position = _line_end(text, position)  # does not close in the line: the value is the rest of it
                break
            position = end
            continue
        if character == '$' and text[position + 1:position + 2] in ('(', '{'):
            opening, closing = ('(', ')') if text[position + 1] == '(' else ('{', '}')
            depth, index = 1, position + 2
            while index < limit and depth and text[index] not in '\r\n':
                depth += (text[index] == opening) - (text[index] == closing)
                index += 1
            _spend(index - position)  # charged whether it closes or not
            if depth:
                position = _line_end(text, position)  # never closes in the line: the rest of it, and not read again
                break
            position = index
            continue
        if character in ';&|<>()':
            break
        position += 1
    _spend(position - begin + 1)
    if position >= limit and position < len(text) and text[position] not in _MYSQL_BLANKS + '\r\n':
        position = _line_end(text, position)  # past the window: the value is the rest of the line
    return min(position, len(text))  # an escape at the end of the text steps over its end


def _mysql_value_end(text, begin, closer):
    """Where the password of a mysql command inside a quoted stretch ends: its shell word (_shell_word_end)."""
    return _shell_word_end(text, begin, closer)


def _mysql_password_forms(text, position, dump, opener=''):
    """The -p of a mysql command whose name ends at position: its arguments are options (and the word after -h, -u, -P, -D,
    -S, -e), and one word that is not an option (a database; eight for mysqldump and its kind). The words are read up to the
    end of the command or the window. Past the window nothing is known of the line, so every -pVALUE of it is a password.

    A command inside a quoted stretch (`opener`: a quote or a backtick before it) is read as any other, so that nothing that
    is read without it is missed. The opener decides only two things: a -p that is followed by the closing quote has no value
    (`mysql -p` in a Markdown note) unless a word is pasted after that quote (`bash -c "mysql -p"S3cr3t`: the value is that
    word), and where the value ends (_mysql_value_end).

    With the (start, end, begin of the value) of each -p, and where the reading ended: the commands that start before it are
    inside it.
    """
    limit = position + _WINDOW
    allowed = 8 if dump else 1
    words = 0
    takes = False
    while True:
        start = position
        while start < len(text) and text[start] in _MYSQL_BLANKS:
            start += 1
        if start >= limit:
            break
        glued = start == position and text.startswith(('"', "'"), start)
        if start >= len(text) or (start == position and not glued):
            return [], position
        token = _MYSQL_ARGUMENT.match(text, start, limit)
        if not token:
            if text[start] in '"\'':
                break  # a string that does not close in the window or the line
            return [], position
        position = token.end()
        _spend(position - start + 1 + _STEP_WORD)
        word = token[0]
        if word.startswith('-p') and (len(word) > 2 or text.startswith(('"', "'"), position)):
            after = start + 2
            if opener and not glued and _closes(text, after, opener):
                following = text[after + 1:after + 2]
                if following and following not in _PASTED_AFTER:
                    return [(start - 1, start + 2, after + 1)], position
                return [], position
            return [(start - 1, start + 2, after)], position
        if glued:
            continue
        if takes and not word.startswith('-'):
            takes = False
        elif word.startswith('-'):
            takes = bool(_MYSQL_TAKES_VALUE.fullmatch(word))
        else:
            words += 1
            if words > allowed:
                return [], position
    end = _LINE_END_CHARS.search(text, position)
    end = end.start() if end else len(text)
    _spend(end - position + 1)
    return [(found.start(), found.start() + 3, found.start() + 3) for found in _MYSQL_ANY_PASSWORD.finditer(text, position, end)], end


def _word_at(pattern, text, position):
    """pattern.match from position, reading no further than the window."""
    return pattern.match(text, position, position + _WINDOW)


def _word_list_forms(text, match, options=False, closer='', docker=False):
    """The forms of `set NAME a b`: the first word, and the others when the name is secret (fish lists, Dockerfile ENV).

    The plain words of the list (no quote, backslash, `$` or backtick) go in runs, one form for each run: they are redacted
    in a tight loop of `_assignments`, and a list of a thousand short words costs what its characters and its words cost, not a
    turn of the whole analysis for each. A word with a quote or an escape keeps a form of its own, so that its quotes stay.

    With the position where the last word read ends: the commands that start before it are inside it.
    """
    name_start, name_end = match.span('name')
    forms = [(name_start, name_start, name_end, match.end(), ('sd' if docker else 'sw') + closer, None)]
    reach = 0
    if _secret_name(_normalize_name(match['name'])):
        spans, reach = _set_list_items(text, match.end(), options, closer, docker)
        run = []
        for start, end in spans:
            if _PLAIN_WORD.fullmatch(text, start, end):
                run.append((start, end))
                continue
            if run:
                forms.append((run[0][0], name_start, name_end, run[0][0], 'sl', tuple(run)))
                run = []
            forms.append((start, name_start, name_end, start, '=', None))
        if run:
            forms.append((run[0][0], name_start, name_end, run[0][0], 'sl', tuple(run)))
    return forms, reach


def _substitution_end(text, substitution, missing):
    """Where the command substitution that starts at the match ends, or -1 if it never closes."""
    start = substitution.end()
    if start >= missing.get(substitution[0], len(text) + 1):
        return -1
    if substitution[0] == '`':
        end = _find(text, '`', start, len(text))
        end = end + 1 if end >= 0 else -1
    else:
        depth = 1
        end = -1
        for token in _SUBSTITUTION_TOKEN.finditer(text, start):
            _spend(_STEP)
            if token[0] in '()':
                depth += 1 if token[0] == '(' else -1
                if not depth:
                    end = token.end()
                    break
    if end < 0:
        missing[substitution[0]] = start
    return end


def _line_value_end(text, name_start, begin, separator):
    """Where the value ends when the assignment is the first thing on its line (see _LINE_HEAD), or `begin` when it is not (the inline
    end of the other paths holds). `NAME=` of .env, ini and `ENV KEY=VALUE`, and `NAME:` of YAML: the plain word, through `;`, `,` and `&`
    (a plain scalar of YAML with blanks keeps its first-word rule and its continuation lines)."""
    if separator not in ('=', ':'):
        return begin
    low = max(0, name_start - 200)
    line = text.rfind('\n', low, name_start)
    if line < 0 and low:
        return begin
    head = text[line + 1:name_start]
    if separator == ':':
        if not _YAML_HEAD.match(head) or text[begin:begin + 1] in ('-', '#', '&', '!', '*', '[', '{', '|', '>'):
            return begin
    elif not (_LINE_HEAD.match(head) or _DOCKER_HEAD.match(head)):
        return begin
    word = _LINE_VALUE.match(text, begin, min(len(text), begin + _WINDOW))
    if not word:
        return begin
    end = word.end()
    if end - begin >= _WINDOW:
        end = _SET_REST.match(text, end).end()
    _spend(end - begin + 1)
    if end > begin + 1 and text[end - 1] in ',;&' and (end == len(text) or text[end] in _SPN + '\r\n'):
        end -= 1  # the punctuation that closes the word is not part of it
    return end


def _word_limit(text, start, end, stop, closer):
    """Where a word that starts at start and would end at end stops when it is inside a quoted stretch that closes at stop (-1: it
    does not close): the one place that decides how a word of a command meets the closing of its stretch, for the first word of `set`,
    for each word of its list (the run of plain words too) and for `NAME=`. The closing quote ends the word, unless the shell glues
    something to it (`fish -c "set -x K a Qx7a"Wv8b`): then the word goes on to the end of what is glued, as `_shell_word_end` says
    (the same rule as the `-p` of mysql). A code span (backticks) is Markdown, not shell: what follows its closing is text."""
    if not start < stop < end:
        return end
    if closer[:1] != '`':
        glued = _shell_word_end(text, start, closer)
        if glued > stop:
            return max(glued, stop)
    return stop


def _set_list_items(text, position, options=False, closer='', docker=False):
    """The words after the first one of a `set` command, as (start, end), up to the end of the command (or the first /X option).

    A word that fills the window is cut there and goes on to the next blank (a word of the list all the same). With the position
    where the last word read ends: the commands that start before it are inside it.
    """
    spans = []
    reach = 0
    stop = len(text)
    if closer:  # a command inside a quoted stretch (`say "set -x DB_PASS x" and "more"`): its words end with the stretch
        found = _closing_index(text, position, closer)
        if found >= 0:
            stop = found
    pattern, tail = (_DOCKER_WORD, _DOCKER_TAIL) if docker else (_SET_WORD, _ITEM_TAIL)
    word = _word_at(pattern, text, position)  # the first word is the value of the first form, not an item
    first = True
    while word:
        start, end = word.span()
        _spend(end - start + 1 + _STEP_WORD)
        if end - start >= _WINDOW:
            end = _SET_REST.match(text, end).end()
        end = tail.match(text, end, end + _WINDOW).end()
        end = _word_limit(text, start, end, stop, closer)  # the closing of the stretch is not part of the last word (unless something is glued to it)
        if not first:
            spans.append((start, end))
        first = False
        reach = max(reach, end)  # what is read of the line as a list is not read again for a `set` that is inside it
        gap = _SET_GAP.match(text, end)
        word = _word_at(pattern, text, gap.end()) if gap else None
        if not (word and word.start() < stop and not text.startswith('#', word.start())
                and not (options and _SETX_OPTION.match(text, word.start(), word.end()))):
            break
    return spans, reach


def _xml_attribute_forms(text):
    """The text of an element named by its key, name or property attribute, and its value attributes."""
    missing = {}
    for tag in _matches(_XML_START_TAG, text):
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
        self.words = _Finder(_YAML_WORD_END, text)
        self.word = (-1, 0)
        self.quotes = None

    def property_end(self, position):
        """Where the anchor or tag at position ends, with the blanks after it, or None if it is only its sign."""
        word = self.words(position + 1)
        stop = word.start() if word else len(self.text)
        if stop <= position + 1:
            return None
        if self.word[0] != stop:
            self.word = stop, _YAML_LINE_INDENT.match(self.text, stop).end()
        return self.word[1]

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


def _yaml_sequence(text, lines, match_start, name_start, name_end, begin, broken):
    """A block sequence after a secret name with no value on its line. broken: a line ends between the name and begin.

    Returns the first item line, the item spans and the end of the last
    content line. The block ends at the first content line that is less
    indented than the name, or as indented without a dash. The column of the
    name is the indentation of its line past leading dashes. A name that opens
    a quoted field starts at column 0 and its block ends at the closing quote,
    which the walk looks for only on the lines of the block.
    """
    if broken:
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
            position = lines.property_end(position)
            if position is None:
                return None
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


class _Finder:
    """pattern.search from a position, remembering the last result: scans that move forward share one search of the text.

    A result stays valid for a later position up to where it begins, and a miss for every position after it.
    """

    def __init__(self, pattern, text):
        self.pattern, self.text = pattern, text
        self.origin, self.match, self.missing = 0, None, len(text) + 1

    def __call__(self, position):
        if position >= self.missing:
            return None
        match = self.match
        if match is not None and self.origin <= position <= match.start():
            return match
        match = self.pattern.search(self.text, position)
        _spend((match.start() if match else len(self.text)) - position + 1)  # what a search reads, found or not
        if match is None:
            self.missing = position
        else:
            self.origin, self.match = position, match
        return match


_HEREDOC = re.compile(r'''<<-?[ \t]*(["']?)([A-Za-z_][A-Za-z0-9_]*)\1[^\r\n]*(?:\r?\n|\Z)''')


def _heredoc_spans(text):
    """The bodies of the here-documents (<<EOF ... EOF): a string there can run over lines. One that never ends, or whose
    end is past the window, is read to the window (a string after it is read within its line, and an unclosed one is
    redacted to its end)."""
    spans = []
    position = 0
    while match := _HEREDOC.search(text, position):
        word = match[2]
        search = match.end()
        limit = min(len(text), search + _WINDOW)
        end = limit
        while (index := text.find(word, search, limit)) >= 0:
            _spend(_STEP)
            search = index + len(word)
            start = index
            while start > match.end() and index - start < 256 and text[start - 1] in ' \t':
                start -= 1
            if ((start == match.end() or text[start - 1] == '\n')
                    and (search == len(text) or _LINE_END_CHARS.match(text, search))):
                end = index
                break
        spans.append((match.end(), end))
        position = max(end, match.end())
        if end == len(text):
            break
    return spans


class _Scan:
    """What the scan of one text shares: where the next separator and the next line end are, and the here-documents."""

    def __init__(self, text):
        self.text = text
        self.ends = _Finder(_ASSIGNMENT_END, text)
        self.eols = _Finder(_LINE_END_CHARS, text)
        self.fields = _Finder(_FIELD_END, text)
        self._heredocs = None
        self._words = _Finder(_YAML_WORD_END, text)
        self._properties = (0, 0)
        self._last = {}

    def last(self, function, *place):
        """function(text, *place), remembering its last answer: the names that share what follows them (`&pwd:&pwd: v`) read it once."""
        known = self._last.get(function)
        if known is None or known[0] != place:
            known = self._last[function] = place, function(self.text, *place)
        return known[1]

    def clean_placeholder(self, place, position, unclosed):
        """_clean_placeholder, remembering its last answer at each place that a value can start: after the properties, after a dash."""
        known = self._last.get(place)
        if known is None or known[0] != position:
            known = self._last[place] = position, _clean_placeholder(self.text, position, self, unclosed)
        return known[1]

    def quote_end(self, opener, unclosed):
        """_assignment_quote_end, remembering its last answer."""
        known = self._last.get('quote')
        if known is None or known[0] != opener.span():
            known = self._last['quote'] = opener.span(), _assignment_quote_end(self.text, opener, unclosed)
        return known[1]

    def line_limit(self, position):
        """Where the line that holds position ends, or the window after it if that is first."""
        line = self.eols(position)
        return min(line.start() if line else len(self.text), position + _WINDOW)

    def yaml_properties(self, position):
        """Where the anchors and tags that start at position end, or None. The names inside a run of them share its end."""
        if self.text[position:position + 1] not in ('&', '!'):
            return None
        word = self._words(position + 1)
        if not word or word.start() == position + 1 or word[0] not in ' \t':
            return None
        start, end = self._properties
        if not start <= position < end:
            end = _YAML_PROPERTIES.match(self.text, position).end()
            self._properties = position, end
            _spend(end - position)
        return end

    def in_heredoc(self, position):
        if self._heredocs is None:
            self._heredocs = _heredoc_spans(self.text) if '<<' in self.text else []
        index = bisect_left(self._heredocs, (position + 1,)) - 1
        return index >= 0 and self._heredocs[index][0] <= position < self._heredocs[index][1] + 1


def _safe_span(text, start, end):
    return bool(_SAFE_VALUE.fullmatch(text[start:end]))


def _same_line_item(text, position):
    return _YAML_SAME_LINE_ITEM.match(text, position)


def _value_quote(text, position):
    return _ASSIGNMENT_QUOTE.match(text, position)


def _assignments(text):
    position=0; parts=[]; changed=False
    scan = _Scan(text)
    public_names = set()
    unclosed = set()
    substitution_missing = {}
    cdata_missing = False
    plain = (0, 0)  # the span of the last unquoted value this scan redacted
    lines = _YamlLines(text)
    blocks = _YamlBlocks(text, scan.eols)
    names = _assignment_names(text)
    if '-' in text:
        names = merge(names, _flag_names(text, _FLAG_ASSIGNMENT), _flag_names(text, _DEFAULT_ASSIGNMENT))
    forms = _named_forms(text)
    if forms:
        names = merge(names, forms, key=itemgetter(0))
    for match_start, name_start, name_end, begin, separator, normalized in names:
        _spend(_STEP)
        # Even the shortest secret names (pwd and dsn) need three raw characters.
        if name_end - name_start < 3:
            continue
        if separator == 'sl':
            # A run of plain words of a list after a secret name: each is a value, redacted whole unless it is a placeholder (the
            # words that a value before the run has read are not read again: they are before `position`).
            for start, end in normalized:
                _spend(end - start + 1 + _STEP_ITEM)
                if (start >= position and not _SAFE_VALUE.fullmatch(text[start:end])
                        and not _ASSIGNMENT_PLACEHOLDER.match(text, start, end)):  # a marker with a `)` after it is the marker
                    parts.extend([text[position:start], REDACTED])
                    position = end
                    changed = True
            continue
        if match_start < position and not (plain[0] <= name_start < plain[1] and begin >= position):
            # An unquoted value that ran over the header of another assignment does not hide it: that one is read too.
            continue
        name = text[name_start:name_end]
        if name in public_names:
            continue
        word_value = separator[:2] in ('sw', 'sd')  # the first word of set, setx, SET, ENV: all of it, with its escapes
        docker = separator[:2] == 'sd'
        word_closer = ''
        if word_value:
            word_closer = separator[2:]  # the quote of the stretch that the command is in, if it is in one
            separator = '='
        # In a code span (a Markdown note: `password=x`, `set -x A_TOKEN x`) the backtick that follows closes the span: it is not
        # the start of a command substitution that runs to the end of the line.
        tick_run = len(word_closer) if word_closer[:1] == '`' else _open_ticks(text, match_start)
        if normalized is None:
            normalized = _normalize_name(name)
        if not _secret_name(normalized):
            if len(public_names) < 128:
                public_names.add(name)
            continue
        pass_name = _PASS_SUFFIX.search(normalized)
        end = begin
        replacement = REDACTED
        if separator in ('l', 'm', 'qc', 'qd', 'qs') or separator[:2] in ('mp', 'mq'):
            # The rest of the line (a .pgpass password, a cmd SET value, which also ends at & or |), or up to the
            # closing quote of a quoted one, and the end of the line if the quote never closes.
            if separator[:2] in ('mp', 'mq'):
                # The password of a mysql command inside a quoted stretch: its shell word (up to white space or the closing quote
                # of the stretch, separator[2:]); after a -p that is right before that quote ('mq') it is also, if the stretch
                # closes again on the line, everything up to that quote, the quoted value that a quote after -p opens.
                end = _mysql_value_end(text, begin, separator[2:])
                if separator[:2] == 'mq' and not _SAFE_VALUE.fullmatch(text[begin:end]):
                    closing = _find(text, separator[2:], begin, min(len(text), begin + _WINDOW))
                    if closing >= 0 and not _crosses_line(text, begin, closing):
                        end = max(end, closing)
            elif separator in _QUOTE_STOPS:
                line = scan.eols(begin)
                bound = line.start() if line else len(text)
                stop = _QUOTE_STOPS[separator].search(text, begin, bound)
                end = stop.start() if stop else bound
            else:
                stop = (_LINE_END_CHARS if separator == 'l' else _CMD_END).search(text, begin)
                end = stop.start() if stop else len(text)
            while end > begin and text[end - 1] in ' \t':
                end -= 1
            if end > begin and not _SAFE_VALUE.fullmatch(text[begin:end]):
                parts.extend([text[position:begin], REDACTED])
                position = end
                changed = True
            continue
        if separator == 'ps':
            # A PowerShell value: the word that the command read, without the quotes that wrap it (a quote escaped with a
            # backtick, or doubled, does not close it).
            word = _word_at(_PS_WORD, text, begin)
            if word:
                end = word.end()
                if end - word.start() >= _WINDOW:
                    line = scan.eols(end)  # cut by the window: the rest of the line is redacted with it
                    end = line.start() if line else len(text)
                lead = text[begin]
                if lead in _NAME_QUOTES and end - begin >= 2 and text[end - 1] == lead and text[end - 2] != '`':
                    begin += 1  # one stretch in quotes: the quotes stay
                    end -= 1
                # Anything else (`"a"'b'`, a quote that does not close) is redacted with its quotes: a quote left alone would
                # open a string that a second scan reads to the end of the line.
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
        if _clean_placeholder(text, begin, scan, unclosed):
            continue
        basic_password = None
        if separator in ':=' and _AUTHORIZATION_NAME.search(name):
            scheme = _BASIC_SCHEME.match(text, begin)
            if scheme and _clean_placeholder(text, scheme.end(), scan, unclosed):
                continue
            credentials = (_BASIC_VALUE.match(text, scheme.end())
                           if scheme and separator == ':' and scheme[0][:5].lower() == 'basic' else None)
            if credentials:
                parts.extend([text[position:credentials.start()], REDACTED])
                position = _basic_end(text, credentials)
                changed = True
                continue
            if scheme and scheme[0].split()[0].lower() in _LINE_SCHEMES:
                line = scan.eols(scheme.end())
                end = line.start() if line else len(text)
                while end > scheme.end() and text[end - 1] in ' \t':
                    end -= 1
                if end > scheme.end() and not _SAFE_VALUE.fullmatch(text[scheme.end():end]):
                    parts.extend([text[position:scheme.end()], REDACTED])
                    position = end
                    changed = True
                continue
            if scheme:
                # The scheme and its credential are a single value even with an invalid Basic boundary.
                basic_password = scheme.end()
        yaml = separator == ':'
        if yaml and (properties_end := scan.yaml_properties(begin)):
            begin = properties_end
            if scan.clean_placeholder('properties', begin, unclosed):
                continue
        block = blocks(match_start, begin) if yaml else None
        if block:
            body, end = block
            if not scan.last(_safe_span, body, end):
                parts.extend([text[position:body], REDACTED])
                position = end
                changed = True
            continue
        broken = yaml and (line := scan.eols(name_end)) is not None and line.start() < begin
        sequence = (_yaml_sequence(text, lines, match_start, name_start, name_end, begin, broken)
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
        if yaml and (dash := scan.last(_same_line_item, begin)) and not broken:
            # A dash and a space after the name start an item value on the same line.
            begin = dash.end()
            if scan.clean_placeholder('dash', begin, unclosed):
                continue
        quote = scan.last(_value_quote, begin)
        if quote:
            end = scan.quote_end(quote, unclosed)
            if end < 0:
                if separator != '=>':
                    raise MemoryError('invalid_secret_assignment','Secret assignments must have balanced quotes',422)
                begin = quote.end()
                quote = None
                if _clean_placeholder(text, begin, scan, unclosed):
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
                if _clean_placeholder(text, begin, scan, unclosed):
                    continue
            if text.startswith(('[', '{'), begin) and not _MARKER_OPEN.match(text, begin):
                # A list or object value is redacted whole, up to its balanced closer.
                container = True
                level = name_start - 1 - _backslash_start(text, name_start - 1) if text[name_start - 1:name_start] == '"' else 0
                end = _container_end(text, begin, level if level % 2 else 0)
                if end < len(text) and (text[end].isalnum() or text[end] in '_"\'$'):
                    end = _shell_word_end(text, end)  # `token: [a]b`: the word glued to the list is the value too (stable: fix 14)
            elif scalar:
                if scalar[0] == 'null' or (pass_name and scalar[0] in ('true', 'false')):
                    continue
                end = scalar.end()
                replacement = '"' + REDACTED + '"'
            else:
                search = basic_password if basic_password is not None else begin
                while True:
                    _spend(_STEP)
                    stop = scan.ends(search)
                    end = stop.start() if stop else len(text)
                    if stop and stop[0] in ' \t' and (end - _backslash_start(text, end)) % 2:
                        search = end + 1  # a space escaped with a backslash (`export X=a\\ b`) is part of the value
                        continue
                    substitution = _SUBSTITUTION.search(text, search, end)
                    if substitution and tick_run and substitution[0] == '`':
                        first, run = _tick_run(text, substitution.start())
                        content = (first == begin or text[begin] == '`') and text[first + run:first + run + 1] not in _PASTED_AFTER_TICK
                        if run == tick_run and not content:
                            end = first  # the run that closes the code span (but not a run with a word after it when the value itself starts with a backtick)
                            break
                        search = first + run  # any other run of backticks inside the span is part of the value
                        continue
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
                            pasted, final = _pasted_string_end(text, begin, end, unclosed, scan)
                            if pasted is not None:
                                search = end = pasted
                                if final:
                                    break
                                continue
                            # An escaped quote that never closes ends an outer string: the value stops before its
                            # backslashes, so that the output keeps no quote that a second pass reads as a string.
                            end = max(begin, _backslash_start(text, end))
                    break
                if not word_value:
                    end = max(end, _line_value_end(text, name_start, begin, separator))
                if word_value:
                    word = _word_at(_DOCKER_WORD if docker else _SET_WORD, text, begin)
                    if word and word.end() > end:
                        word_end = (_DOCKER_TAIL if docker else _ITEM_TAIL).match(text, word.end(), word.end() + _WINDOW).end()
                        if word_closer:  # `say "set -x A_TOKEN b" and "c"`: the word ends where the string ends
                            word_end = _word_limit(text, begin, word_end, _closing_index(text, begin, word_closer), word_closer)
                        end = max(end, word_end)
                        if end - begin >= _WINDOW:
                            end = _SET_REST.match(text, end).end()
                plain = (begin, end)
        if end <= begin or scan.last(_safe_span, begin, end):
            continue
        if quote and pass_name and text[begin:end].lower() in ('true', 'false'):
            continue
        parts.extend([text[position:begin],replacement]); position=end; changed=True
        if quote and not container and not yaml:
            # The shell glues what follows a closing quote to the string: "a"'b', 'a''b', "a"b, "a"$(b). That is still the value.
            close_end = end + (3 if (not quote[1] and text.startswith(quote[2] * 2, quote.end())) else len(quote[1]) + 1)
            following = text[close_end:close_end + 1]
            if following and (following.isalnum() or following in '_"\'$'):
                tail = _shell_word_end(text, close_end)
                if tail > close_end:
                    parts.append(text[end:close_end])
                    position = tail
        if yaml and not quote and not scalar and not container:
            continuation = _yaml_plain_continuation(text, match_start, end)
            if continuation:
                body, position = continuation
                if _SAFE_VALUE.fullmatch(text[body:position]):
                    position = end
                else:
                    parts.extend([text[end:body], REDACTED])
    return ''.join(parts)+text[position:],changed


def _assignment_quote_end(text, opener, unclosed, until=None):
    """Where the string that opens at opener closes, or -1. With until, a closing quote at or after it does not count
    (the string is searched for within one line); a miss is only remembered when no quote closes it in all the text."""
    slashes, quote = opener.groups()
    start = opener.end()
    triple = not slashes and text.startswith(quote * 2, start)
    delimiter = quote * (3 if triple else 1)
    key = slashes, delimiter
    if key not in unclosed:
        for closing in _quote_positions(text, delimiter, start + (2 if triple else 0)):
            _spend()
            if until is not None and closing >= until:
                return -1
            if triple:
                return closing
            count = closing - max(start, _backslash_start(text, closing))
            width = len(slashes)
            if count >= width and (count - width) % (2 * (width + 1)) == 0:
                return closing - width
        unclosed.add(key)
    return -1


def _opens_pasted_string(text, position, scan, unclosed):
    """Whether position holds a quote, with its backslashes, that opens a string glued to what precedes it.

    An escaped quote opens one only if it closes within the line (and the window): otherwise it ends an outer string.
    """
    quote = _ASSIGNMENT_QUOTE.match(text, position)
    if not quote or quote.end() >= len(text) or text[quote.end()] in _QUOTE_CLOSERS:
        return False
    if quote[1]:
        return _assignment_quote_end(text, quote, unclosed, scan.line_limit(quote.end())) >= 0
    return True


def _clean_placeholder(text, position, scan, unclosed):
    """A placeholder that is the whole value: no string follows it glued to it.

    A quote after our own marker is where an earlier redaction of the same text stopped (the value ended at an
    escaped quote), so the rescan of that text does not read it as a string glued to the marker.
    """
    match = _ASSIGNMENT_PLACEHOLDER.match(text, position)
    if match and match[0].upper() != REDACTED.upper() and _opens_pasted_string(text, match.end(), scan, unclosed):
        return None
    return match


def _pasted_string_end(text, begin, end, unclosed, scan):
    """Where the string glued to an unquoted value ends, for the quote at end (its backslashes start after begin), and
    whether that is the end of the value.

    The value goes up to the closing quote, in the same line (and the window) unless the string is a triple-quoted one or
    is in a here-document: then the value may go on. A plain quote that never closes ends the value at the first field
    separator (, ; |, white space before the next name=) or at the end of the line, whichever comes first (to the next
    separator if the string can run over lines). An escaped quote that never closes is the end of an outer string, not the
    start of one: None, and the value stops before its backslashes.
    """
    opener = _ASSIGNMENT_QUOTE.match(text, max(begin, _backslash_start(text, end)))
    slashes, quote = opener.groups()
    until = None
    if not (not slashes and text.startswith(quote * 2, opener.end())) and not scan.in_heredoc(opener.start()):
        until = scan.line_limit(opener.end())
    closing = _assignment_quote_end(text, opener, unclosed, until)
    if closing >= 0:
        return closing + (3 if not slashes and text.startswith(quote * 2, opener.end()) else len(slashes) + 1), False
    if slashes:
        return None, False
    if until is not None:
        field = scan.fields(opener.end())
        stop = field.start() if field else len(text)
        if stop - opener.end() > _WINDOW:
            line = scan.eols(opener.end())  # the separator is past the window: the rest of the line goes with it
            stop = line.start() if line else len(text)
        while stop > opener.end() and text[stop - 1] in ' \t':
            stop -= 1
        return stop, True
    stop = scan.ends(opener.end())
    return (stop.start() if stop else len(text)), False


def _quote_positions(text, delimiter, start):
    while (position := _find(text, delimiter, start, len(text))) >= 0:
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
    for match in _matches(pattern, text):
        if _left_boundary(text, match.start(), word=word):
            yield match.span()


class _YamlBlocks:
    """The block scalars (`name: |`) of a text. The names of one line share its start, its end and the lines of the block."""

    def __init__(self, text, eols):
        self.text, self.eols = text, eols
        self.name = self.line = 0  # the last name asked for, and where its line starts
        self.indent = _YAML_INDENT.match(text).end()  # of that line
        self.header, self.found = None, {}
        self.start, self.block = None, None  # the last position asked for, and its header

    def __call__(self, name, start):
        """The span of the block that opens at start for the name at name, or None."""
        text = self.text
        if start != self.start:
            self.start, self.block = start, _YAML_BLOCK.match(text, start)
        block = self.block
        if not block:
            return None
        header = block.end()
        if text[header - 1] == '#':  # a comment up to the end of the line
            line = self.eols(header)
            if not line or not text.startswith(('\n', '\r\n'), line.start()):
                return None
            header = line.start() + (2 if text[line.start()] == '\r' else 1)
        line = text.rfind('\n', self.name if self.name <= name else 0, name) + 1
        if line > self.line or name < self.name:
            self.line, self.indent = line, _YAML_INDENT.match(text, line).end() - line
        self.name = name
        if header != self.header:
            self.header, self.found = header, {}
        parent_indent = self.indent
        explicit = block[1] or block[2]
        required = parent_indent + int(explicit) if explicit else None
        key = parent_indent, required
        if key not in self.found:
            self.found[key] = _yaml_indented_lines(text, header, parent_indent, required)
        return self.found[key]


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
    blocks = _YamlBlocks(text, _Finder(_LINE_END_CHARS, text))
    while match := _ENTROPY_ASSIGNMENT.search(text, position):
        if not _left_boundary(text, match.start(), extra='./\\', word=_SK_WORD):
            position = match.end()
            continue
        position = match.end()
        if match['colon'] and not match['fold']:
            block = blocks(match.start(), position)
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


@_fail_closed(True)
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


@_fail_closed('refuse')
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
                clean = _scan_text(item[:secret_after] + REDACTED, 0, None, False, stabilize=True, redact_keys=True)[0]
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


# --- Names with Markdown format -------------------------------------------------------------------------------------------------
# `**password:** v`, `` `pwd`: v ``, a Markdown list under a name, and a value below the lines of its YAML anchors and tags are read by a
# pass of their own, after all the rules above are done with the text. It only replaces pieces of their output with the marker, so it
# cannot bring back anything that they removed: what it reads wrong is a marker too many or one missing. It never refuses a text.
_MARK_CHARS = frozenset('*_`')
# A name with what closes after it, its separator and the blanks after it: each run of letters is read once.
_MARKED_NAME = re.compile(
    r'(?<![' + re.escape(_NAME_LETTERS) + r'])(?P<name>[' + re.escape(_NAME_LETTERS) + r']{3,}+)(?P<close>[*_`"\']*+)[' + _SP
    + r']*+(?P<sign>=>|::?|\+?=(?!=)|[\uff1d\uff1a\ufe66])[' + _SP + r']*+')
_MARKS_AFTER = re.compile(r'[' + _SP + r''']*(?P<marks>["']?[*_`]{1,8})(?=''' + r'[' + _SPN + r']|\Z)')
# The first bullet or quote mark of the lines under a name. The rules above take it for the value.
_BULLET = r'(?:[-*+\u2022]|[0-9]{1,3}[.)])'
_LEAD_BELOW = re.compile(r'[' + _SP + r']*[\r\n][' + _SPN + r']*(?P<lead>>|' + _BULLET + r')(?=[' + _SP + r'])')
_MARKER_AHEAD = re.compile(r'[' + _SPN + r']*(?P<marker>' + re.escape(REDACTED) + r')\)?(?=[' + _SPN + r']|\Z)')
_MARK_OPENS = {'*': re.compile(r'(?<!\*)\*++(?=\S)'), '`': re.compile(r'(?<!`)`++(?=\S)'), '_': re.compile(r'(?<![A-Za-z0-9_])_++(?=\S)')}
_MARK_REACH = 200  # how far before a name, on its line, the marks that close after it can open: `**The admin password:** v`
_NAME_REACH = 128
_PLACE_REACH = 64
_LINE_ENDS = re.compile(r'\r\n?|\n')
_DELIMITER = re.compile(r'[<>()\[\]{}|\\`$\r\n]|---|\*/|/\*')  # what can open or close something many lines away
_LINES_NEAR = 12  # how many lines around a change are read again before the whole text
_MARKED_AHEAD = frozenset('*_`"\'\r\n')  # what a name without marks needs after it for this pass to read it; `&`, `!`, `#` and a marker too
_GAP = re.compile(r'[ \t\r\n]*')
_COMMENTS = re.compile(r'#[^\r\n]*+(?:[ \t\r\n]++(?:#[^\r\n]*+)?)*+')
_BLANKS = re.compile(r'[' + _SP + r']*')
_QUOTE_MARKS = re.compile(r'(?:[' + _SP + r']*+>)*+')
_LINES_BELOW = re.compile(r'(?:[' + _SP + r']*+(?:\r\n?|\n)(?:[' + _SP + r']*+>)*+)++[' + _SP + r']*+')
_ITEM_BULLET = re.compile(_BULLET + r'(?:[' + _SP + r']+|(?=[\r\n]|\Z))')
_FENCE = re.compile(r'(?:```+|~~~+)[^`\r\n]*(?=[\r\n]|\Z)')
_FENCE_END = re.compile(r'[\r\n][' + _SP + r'>]*(?:```|~~~)')
_BLOCK_SIGN = re.compile(r'[|>][0-9+-]{0,2}[' + _SP + r']*(?=[\r\n])')
# A line under a name that is itself a field (`user: bob`, `**API key:** v`, `KEY = v`, `DB_HOST=x`) is not the value of that name. Its
# words are plain ones: with a digit or mixed case they look more like a secret than like a name.
_FIELD_WORD = r'(?:[A-Z]{1,24}|[A-Z]?[a-z]{1,24})'
_FIELD_BELOW = re.compile(
    r'''[*_`"']{0,4}''' + _FIELD_WORD + r'(?:[_. -]' + _FIELD_WORD + r'''){0,4}(?:[*_`"']{0,4}[ \t]{0,4}(?:::?|\uff1a)(?=[\s*_`]|\Z)'''
    r'''|[*_`"']{0,4}[ \t]{1,4}=>?[ \t])|[A-Z]{1,24}(?:_[A-Z]{1,24}){0,4}=(?=[^\s=])''')
_FIELD_HERE = re.compile(r'''[*_`"']{0,4}(?P<name>[A-Za-z_][A-Za-z0-9_.-]{1,63})[*_`"']{0,4}[ \t]{0,4}(?:::?(?=[\s*_`]|\Z)|=(?=[^=]))''')
_MARKED_QUOTED = {'"': re.compile(r'"((?:[^"\\]|\\.){0,4096})"', re.DOTALL), "'": re.compile(r"'((?:[^'\\]|\\.){0,4096})'", re.DOTALL)}
_MARK_RUN = re.compile(r'[*_`]{1,8}')
# A word up to a blank, with the strings and the substitutions glued to it. A quote or a backtick that ends the word closes something outside.
_MARKED_WORD = re.compile(
    r'''(?:[^\s"'`\\$]+|\\[^\r\n]|\$\([^()\r\n]{0,256}\)|[$\\]|(?!["'`]{1,4}[*_]{0,3}[,;.:!?)\]}>]{0,4}(?:\s|\Z))'''
    r'''(?:"[^"\r\n]{0,4096}"|'[^'\r\n]{0,4096}'|`[^`\r\n]{0,4096}`|["'`]))++''')
_MARKED_TEXT = '*_`>+&!\u20220123456789'  # a text without any of these has nothing for this pass
_JSON_LITERAL = re.compile(r'(?<!\\)"[^"\\]*+(?:\\.[^"\\]*+)*+"')
_MARKER_FOLLOWS = frozenset(_ASCII_SPACE + ',;)&}]<>"\'')  # what _ASSIGNMENT_PLACEHOLDER takes after a marker
_MARKED_TAIL = ',;)]}*`'
_WORD_ENDS = re.compile(r'''[\s,;.:!?)\]}>"'*_`]|\Z''')
_ALPHANUMERIC = re.compile(r'[^\W_]')
# After a name that only calls for the entropy of its value: what Markdown puts before it, on the line of the name or on the next one with text.
_ENTROPY_VALUE_AHEAD = re.compile(  # possessive: a run of blanks is read once
    r'(?:[' + _SPN + r'>]*+(?:```+|~~~+)[^`\r\n]*[\r\n])?[' + _SPN + r'>]*+(?:(?:' + _BULLET + r'|[|>][0-9+-]{0,2})[' + _SPN + r']++)?'
    r'''[*_`"'(\[<]{0,8}+[''' + _SP + r''']*+(?P<value>[A-Za-z0-9+/_=%-]++)''')
_AUTH_SCHEMES = _LINE_SCHEMES | frozenset(('basic', 'bearer', 'token', 'negotiate', 'apikey'))
# `` `token`: the value that...``: a word that only joins others, with more text after it, starts a sentence.
_SENTENCE_WORDS = frozenset((
    'a an and any are as at be but by can credential each every followed for from has have how if in is it its may must never no not of '
    'on only or our returns same see session should signed stored that the these this those to was we were what when where which while '
    'who will with without you your '
    'al cada como con credencial cuando de debe del devuelve donde el en es esa ese eso esta estas este esto estos firmada firmado '
    'guardada guardado hay la las le les lo los ni nunca o para pero por porque puede que se seguida seguidas seguido seguidos sesi\u00f3n '
    'si sin solo son su sus un una unas unos y ya').split())
# `` `token`: string, required``: the type of a field, or whether it can be left out, is not its value.
_TYPE_WORD = (r'(?:string|str|text|integer|int|number|boolean|bool|object|array|uuid|date|datetime|null|none|required|optional|nullable'
              r'|cadena|texto|entero|n[u\u00fa]mero|booleano|objeto|lista|fecha|nulo|obligatori[oa]|opcional|requerid[oa])')
_TYPE_VALUE = re.compile(
    r'''[*_`"'(\[<]{0,3}''' + _TYPE_WORD + r'''(?:[*_`"' ,/|]{1,4}''' + _TYPE_WORD + r''')*+[*_`"')\]>]{0,3}(?=[''' + _SP
    + r''']*(?:[,;.:|)\]}]{1,3}(?:\s|\Z)|[\r\n]|\Z)|[''' + _SP + r''']+(?:\(|[\u2013\u2014-][''' + _SP + r''']))''', re.IGNORECASE)
# Under the title of a procedure (`**Create a token:**`, `How to rotate the token:`) come its steps: a line with three plain words or more,
# and nothing that looks like a value, is text. Any other words before the name are part of it (`New password:`), and all its lines are values.
_PROCEDURE = re.compile(
    r'(?:[' + _SP + r'>#*_`"\'(]++|' + _BULLET + r'(?=[' + _SP + r']))*+(?:(?:how|steps)[ ]to[ ][^\W\d_]+|(?:pasos[ ]para|c[o\u00f3]mo)[ ][^\W\d_]+'
    r'|create|creating|generate|generating|rotate|rotating|change|changing|renew|renewing|revoke|revoking|obtain|obtaining|request|requesting'
    r'|crear|creaci[o\u00f3]n|generar|rotar|cambiar|renovar|revocar|obtener|solicitar|pedir)'
    r'(?:[ ][*_`"\']{0,3}[^\W\d_]{1,24}){0,5}[ ][*_`"\']{0,4}', re.IGNORECASE)
_TEXT_WORD = re.compile(r'''["'(*_`]{0,3}(?:[^\W\d_][^\W\d_A-Z]{0,23}|[A-Z]{2,12})(?:['\u2019-][^\W\d_A-Z]{1,24}){0,3}["')*_`,;.:!?]{0,4}''')
_FENCE_LINE = re.compile(r'(?:```|~~~)[a-z]{0,12}')
_OPAQUE_WORD = re.compile(r'(?=[^\s/]{0,64}?[0-9])(?=[^\s/]{0,64}?[A-Za-z])[^\s/]{6}|(?=[A-Za-z]{0,64}?[a-z][A-Z])[A-Za-z]{8}')
_VALUE_WORD = re.compile(  # as above, or shorter, or a number, or with a sign that a word does not have
    _OPAQUE_WORD.pattern + r'|[0-9]{4}|(?=[^\s/]{0,64}?[0-9])(?=[^\s/]{0,64}?[A-Za-z])[^\s/]{5}|[^\W_][$!#%^&*~=+?]{1,8}[^\W_]'
    r'|(?=\S{0,64}?[0-9])(?=\S{0,64}?[a-z])(?=\S{0,64}?[A-Z])\S{5}')


@functools.lru_cache(maxsize=512)
def _marked_kind(name):
    """Whether the name is that of a secret (True), only calls for the entropy of its value (False) or neither (None)."""
    plain = name.strip('_')
    if (_secret_name(_normalize_name(name)) or _secret_name(_normalize_name(plain))
            or (name.startswith('__') and _secret_name('_' + plain))):  # `_` around `_auth`
        return True
    return False if _ENTROPY_NAME.fullmatch(plain) else None


class _MarkedLines(_YamlLines):
    """The bounds that the names of the pass share: those of the lines, the fences and the properties of YAML on the lines below a name."""

    def __init__(self, text):
        super().__init__(text)
        self.fences = _Finder(_FENCE_END, text)
        self.comment = (0, 0)
        self.runs = {}  # the last run of properties, read without leads and with them
        self.columns = {}
        self.title = (-1, False)
        self.breaks = [found.start() for found in _YAML_BREAK.finditer(text)]

    def line_start(self, position):
        index = bisect_left(self.breaks, position)
        return self.breaks[index - 1] + 1 if index else 0

    def line_end(self, position):
        index = bisect_left(self.breaks, position)
        return self.breaks[index] if index < len(self.breaks) else len(self.text)

    def after_gap(self, position):
        """Where the text after the blanks, the line breaks and the comments at position starts."""
        text = self.text
        content = _GAP.match(text, position).end()
        if text.startswith('#', content) and content and text[content - 1] in ' \t\r\n':
            if not self.comment[0] <= content < self.comment[1]:
                self.comment = content, _COMMENTS.match(text, content).end()
            return self.comment[1]
        return content

    def place(self, kind, start, position):
        """What stands at position (`&` a property, `#` a comment, `-` a dash) and what is before it, on its line and after start."""
        before = self.text[max(start, position - _PLACE_REACH):position]
        return kind + before[max(before.rfind('\n'), before.rfind('\r')) + 1:]

    def run_at(self, first, leads):
        """Where the run of anchors and tags from first on starts and ends."""
        run = self.runs.get(bool(leads))
        if run is not None and run[0] <= first < run[1]:
            return run
        text, end = self.text, first
        while end < len(text):
            if text[end] in '&!':
                word = self.words(end + 1)
                if not word or word[0] not in ' \t\r\n' or text[word.start() - 1] == ';':  # `&nbsp;` is an entity of HTML
                    break
                end = word.start()
            elif not leads or not text.startswith(REDACTED, end):
                break
            elif end == first or (place := self.place('&', first, end)) in leads and place[1:].strip():  # it follows another one
                end += len(REDACTED)
            elif self.place('#', first, end) in leads:
                end = self.line_end(end)
            else:
                break
            end = self.after_gap(end)
        run = self.runs[bool(leads)] = first, end
        return run

    def add_leads(self, first, value, leads):
        """What the rules above can take for the value in the run from first to value: a property, a comment or the dash of an item."""
        text, end = self.text, first
        while end < value:
            leads[self.place('&', first, end)] = '&'
            end = self.words(end + 1).start()
            content = _BLANKS.match(text, end).end()
            if text.startswith('#', content):
                leads[self.place('#', first, content)] = '#'
            end = self.after_gap(end)
        if _ITEM_BULLET.match(text, value):
            leads[self.place('-', first, value)] = '-'

    def properties(self, position, leads=()):
        """Where the value of a name is, after the anchors and tags that follow position, if a line ends before it.
        Otherwise None. In the output of the rules above, a marker can stand for one of them or for a comment (leads)."""
        first = self.after_gap(position)
        if not self.text.startswith(('&', '!'), first) and not (
                leads and self.text.startswith(REDACTED, first) and self.place('&', position, first) in leads):
            return None
        end = self.run_at(first, leads)[1]
        return end if first < end < len(self.text) and self.line_end(position) < end else None

    def indentation(self, position):
        """The indentation of the content of the line of position, which is not after it."""
        line = self.line_start(position)
        key = -position if self.text.startswith('>', position) else line  # the sign of a block, not a quote mark
        if key not in self.columns:
            self.columns[key] = _line_content(self.text, line, position)[1]
        return self.columns[key]

    def below(self, start, value):
        """Whether value, on a line below the name at start, can be its value: it is more indented, as in YAML, or an item of a list, or it
        does not look like a word of the next paragraph."""
        if _OPAQUE_WORD.match(self.text, value):
            return True
        head, column = self.indentation(start), self.indentation(value)
        return column > head or column == head and _ITEM_BULLET.match(self.text, value) is not None

    def step(self, start, first, last):
        """Whether the line is one of the steps under a title that ends in the name at start (`How to rotate the token:`)."""
        if not _plain_line(self.text, first, last):
            return False
        if self.title[0] != start:
            self.title = start, _titled(self.text, start, self)
        return self.title[1]


def _marked_names(text, lines, leads, wanted):
    """The names that the pass reads: (where the name starts, whether it is that of a secret or only calls for the entropy of the value,
    where its value starts, whether its marks are closed, where the value after its properties starts, the marker after it, whether a
    marker can stand for one of its properties). If they are wanted, it adds the leads of the text to leads."""
    marked = REDACTED in text
    known = None
    for found in _MARKED_NAME.finditer(text):
        name, close, sign = found.groups()
        begin = found.end()
        ahead = text[begin:begin + 1]
        if not ahead:
            continue
        if name[-1] == '_':
            name = name.rstrip('_')
            close = '_' + close
        marks = _MARK_CHARS.intersection(close) if close else ()
        marker = marked and (ahead == '[' or ahead in '\r\n') and _MARKER_AHEAD.match(text, begin) or None
        if not marks and ahead not in _MARKED_AHEAD and not marker and (ahead not in '&!#' or sign != ':'):
            continue
        name = name[-_NAME_REACH:]
        if len(name) < 3 or len(close) > 8 or (secret := _marked_kind(name)) is None:
            continue
        start = found.end('name') - len(name) - (len(found['name']) - len(found['name'].rstrip('_')) if close[:1] == '_' else 0)
        after = _MARKS_AFTER.match(text, begin) if ahead in '*_`"\'' else None
        if after and '`' in after['marks'] and sign[-1] == '=':
            after = None  # a code span that ends in `NAME=` names it, without a value
        value = None
        hidden = False  # whether a marker stands for one of the properties or for a comment after them
        if sign == ':' and (ahead in '&!#\r\n' or marker):
            value = lines.properties(begin)
            if marked:
                first = lines.after_gap(begin)
                hidden = text.startswith(REDACTED, lines.run_at(first, ())[1] if text[first:first + 1] in '&!' else first)
            if value and secret and not lines.below(start, value):
                value = None
        if marks or after:
            window = text[max(0, start - _MARK_REACH):start + len(name) - len(name.lstrip('_')) + 1]
            window = window[max(window.rfind('\n'), window.rfind('\r')) + 1:]
            opened = {mark for mark, pattern in _MARK_OPENS.items() if mark in window and pattern.search(window)}
            if after and not opened.issuperset(after['marks'].strip('"\'')):
                after = None
            marks = marks and opened.issuperset(marks)
        if wanted and value:
            run = lines.runs[False]
            leads[lines.place('&', begin, lines.after_gap(begin))] = '&'
            if run is not known:
                known = run
                lines.add_leads(run[0], value, leads)
        if wanted and after:
            leads.setdefault(text[start:after.start('marks')], after['marks'])
        elif wanted and ahead in '\r\n' and (below := _LEAD_BELOW.match(text, begin)):
            leads.setdefault(text[start:below.start('lead')], below['lead'])
        if marks or after or value or marker or hidden:
            yield start, secret, after.end() if after else begin, bool(marks or after), value, marker, hidden


def _line_after(text, start, position):
    """Where the line of position starts, for a position on a later line than start."""
    return max(text.rfind('\n', start, position), text.rfind('\r', start, position)) + 1


def _line_content(text, line, stop=sys.maxsize):
    """Where the content of the line starts, after its quote marks (`> `), and its indentation after them. It is not after stop."""
    quoted = _QUOTE_MARKS.match(text, line, stop).end()
    content = _BLANKS.match(text, quoted, stop).end()
    return content, content - quoted - (line < quoted < content)  # the blank after a quote mark is part of it


def _plain_line(text, start, end):
    """Whether the line is text: three plain words or more, and no word that looks like a value; or a fence."""
    if _FENCE_LINE.fullmatch(text, start, end):
        return True
    words = text[start:end].split()
    return (len(words) > 2 and sum(1 for word in words if _TEXT_WORD.fullmatch(word)) > 2
            and not any(len(word) > 64 or _VALUE_WORD.search(word) for word in words))


def _titled(text, start, lines):
    """Whether the name at start ends the title of a procedure, as in `How to rotate the token:`."""
    line = lines.line_start(start)
    return start - line <= _MARK_REACH and _PROCEDURE.fullmatch(text, line, start) is not None


def _marked_list(text, content, indent, least, kind, end_of_line, step):
    """The items of a Markdown list whose first item has its content at content: their spans, with their more indented lines. An item
    can be less indented than the first one, down to least."""
    spans = []
    skipped = 0
    field = None  # whether the current item is a field, not a value
    while True:
        line_end = end_of_line(content)
        if content < line_end:
            if field is None:
                field = bool(_FIELD_BELOW.match(text, content))
            if field:
                skipped += 1
            elif not _safe_span(text, content, line_end) and not step(content, line_end):
                spans.append((content, line_end))
        while True:
            if line_end >= len(text) or skipped > 64:
                return spans
            line = line_end + (2 if text.startswith('\r\n', line_end) else 1)
            content, column = _line_content(text, line)
            line_end = end_of_line(content)
            if content < line_end:
                break
        bullet = _ITEM_BULLET.match(text, content)
        if bullet and least <= column <= indent and bullet[0].strip()[-1] == kind:
            content, field = bullet.end(), None
        elif column <= indent:
            return spans


def _marked_block(text, line_end, indent, end_of_line):
    """The lines under line_end that are more indented than indent, as one span."""
    begin = end = None
    while line_end < len(text):
        line = line_end + (2 if text.startswith('\r\n', line_end) else 1)
        if begin is None and text[line:line + 1].isalnum():
            break  # without indentation
        content, column = _line_content(text, line)
        line_end = end_of_line(content)
        if content < line_end:
            if column <= indent:
                break
            begin, end = content if begin is None else begin, line_end
    return [(begin, end)] if begin is not None else []


def _starts_line(text, start):
    """Whether only blanks and marks come before the name at start on its line, as in a YAML text."""
    head = text[max(0, start - 72):start].rstrip('*_`"\'').rstrip(' \t')
    return head[-1:] in ('', '\r', '\n') and (bool(head) or start <= 72)


def _marked_value(text, start, position, lead, value, lines):
    """The spans of the value of a secret name with Markdown format, and where the first of them ends, with its quotes or marks. lead:
    what the marker before position stands for; value: where it is after its properties, on a line below."""
    end_of_line = lines.line_end
    content = _BLANKS.match(text, position).end()
    below = lead is not None and lead[0] not in '*_`' or lead in ('*',) and text[start:position].find('\n') >= 0
    if content == len(text):
        return [], content
    item = least = None
    if below:
        if lead != '>':
            item = lead[-1]
            indent = _line_content(text, _line_after(text, start, position))[1]
        elif bullet := _ITEM_BULLET.match(text, content):
            item, indent, content = bullet[0].strip()[-1], content - position, bullet.end()
    elif value or text[content] in '\r\n':
        head, head_indent = _line_content(text, lines.line_start(start))
        sign = _NOT_BLANK.search(text, value or content)
        if sign and _BLOCK_SIGN.match(text, sign.start()):
            if spans := _marked_block(text, end_of_line(sign.start()), head_indent, end_of_line):
                return spans, spans[0][1]
        content = value or _LINES_BELOW.match(text, content).end()
        if content == len(text):
            return [], content
        below = True
        indent = _line_content(text, _line_after(text, start, content))[1]
        if bullet := _ITEM_BULLET.match(text, content):
            least = head_indent + bool(_ITEM_BULLET.match(text, head))
            if indent < least:
                return [], content  # the next item of the list that the name is in
            item, content = bullet[0].strip()[-1], bullet.end()
    if item:
        step = functools.partial(lines.step, start)
        spans = _marked_list(text, content, indent, indent if least is None else least, item, end_of_line, step)
        return spans, spans[0][1] if spans else content
    if text[content] in '`~' and (fence := _FENCE.match(text, content)):
        closing = lines.fences(fence.end())
        end = closing.start() if closing else len(text)
        begin = _LINES_BELOW.match(text, fence.end())
        begin = begin.end() if begin else end
        if begin >= end or _FIELD_BELOW.match(text, begin):
            return [], fence.end()
        if _titled(text, start, lines):
            spans = []
            while begin < end:
                stop = min(end, end_of_line(begin))
                if begin < stop and not _safe_span(text, begin, stop) and not _plain_line(text, begin, stop):
                    spans.append((begin, stop))
                begin = _LINES_BELOW.match(text, stop).end() if stop < end else end
            return spans, end
        return ([] if _safe_span(text, begin, end) else [(begin, end)]), end
    if not below and _BLOCK_SIGN.match(text, content):
        spans = _marked_block(text, end_of_line(content), _line_content(text, lines.line_start(start))[1], end_of_line)
        return spans, spans[0][1] if spans else content
    if below:
        if _FIELD_BELOW.match(text, content) or lines.step(start, content, end_of_line(content)):
            return [], content
    elif (field := _FIELD_HERE.match(text, content)) and (
            _secret_name(_normalize_name(field['name'])) or _ENTROPY_NAME.fullmatch(field['name'])):
        return [], content
    for _ in range(3):
        first = text[content]
        if types := _TYPE_VALUE.match(text, content):
            return [], types.end()
        placeholder = _ASSIGNMENT_PLACEHOLDER.match(text, content) if first in '[$' else None
        if placeholder and text[placeholder.end():placeholder.end() + 1] not in ('"', "'"):
            return [], placeholder.end()
        begin = end = outer = None
        if first in _NAME_QUOTES:
            if quoted := _MARKED_QUOTED[first].match(text, content):
                begin, end, outer = *quoted.span(1), quoted.end()
            else:
                begin, outer = content, end_of_line(content)
                end = outer
        elif first in _MARK_CHARS:
            run = _MARK_RUN.match(text, content)[0]
            closing = text.find(run, content + len(run), min(end_of_line(content), content + _WINDOW))
            if closing > 0 and text[content + len(run):closing].strip():
                begin, end, outer = content + len(run), closing, closing + len(run)
        elif first in '[{' and not _MARKER_OPEN.match(text, content) and not text.startswith(PRIVATE, content):
            begin, end = content, _container_end(text, content)
            outer = end
            if glued := _MARKED_WORD.match(text, end):
                end = outer = glued.end()
        if begin is not None and _WORD_ENDS.match(text, outer):
            while begin < end and text[begin] in _ASCII_SPACE:
                begin += 1
            while begin < end and text[end - 1] in _ASCII_SPACE:
                end -= 1
        else:
            word = _MARKED_WORD.match(text, content)
            begin, end = word.span() if word else (content, content + 1)
            joined = first in '&!' or first in '0123456789' and _ITEM_BULLET.match(text, content)
            if joined and (named := _MARKED_WORD.match(text, _BLANKS.match(text, end).end())):
                end = named.end()  # an anchor or a tag of YAML, or a number (`1. v`), and the value
            if text[begin:end].lower() in _AUTH_SCHEMES:
                end = end_of_line(content)
            if _safe_span(text, begin, end):
                return [], end
            while end > begin and text[end - 1] in _MARKED_TAIL and not text.endswith((REDACTED, PRIVATE), begin, end):
                end -= 1
            outer = end
        if end > begin and (_ALPHANUMERIC.search(text, begin, end) or end - begin > 3):
            break
        # A sign alone (`**password:** - v`, `= v`, `-> v`) is not the value: what follows it is.
        following = _BLANKS.match(text, max(end, content + 1)).end()
        if below or following >= len(text) or text[following] in '\r\n':
            return [], content
        content = following
    else:
        return [], content
    value = text[begin:end]
    if _SAFE_VALUE.fullmatch(value) or value == PRIVATE:
        return [], outer
    if value.lower() in _SENTENCE_WORDS:
        more = _BLANKS.match(text, outer).end()
        if more > outer and more < len(text) and text[more] not in '\r\n':
            return [], outer
    spans = [(begin, end)]
    if _starts_line(text, start):
        # The lines under it that are more indented go on with the value, unless they hold a list or fields of their own.
        indent = _line_content(text, lines.line_start(start))[1]
        spans += [(first, last) for first, last in _marked_block(text, end_of_line(outer), indent, end_of_line)
                  if not _ITEM_BULLET.match(text, first) and not _FIELD_BELOW.match(text, first)
                  and not _safe_span(text, first, last)]
    return spans, outer


def _marked_spans(text, names, leads, lines):
    """What the names of the pass leave in text, the output of the other rules. leads: those of the text that they read."""
    position = 0
    shared = {}
    for start, secret, begin, marked, value, marker, hidden in names:
        if start < position:
            continue
        lead = leads.get(text[start:marker.start('marker')]) if marker and leads else None
        if hidden and leads and (value := lines.properties(begin, leads) or value) and secret and not lines.below(start, value):
            value = None
        if (value and leads and text.startswith(REDACTED, value)
                and lines.place('-', lines.run_at(lines.after_gap(begin), leads)[0], value) in leads):
            begin, marker, lead, value = value + len(REDACTED), value, '-', None
        elif lead:
            begin, marker = marker.end(), marker.start('marker')
            if (value := lines.properties(begin, leads)) and secret and not lines.below(start, value):
                value = None
        elif marker and not value:
            continue  # the value is a marker already
        elif marked or value:
            marker = None
        else:
            continue
        if shared.get(secret) == (value or begin):
            continue  # another name of the same line had the same value after its properties
        shared[secret] = value or begin
        if text.startswith(REDACTED, value or begin) and _ASSIGNMENT_PLACEHOLDER.match(text, value or begin):
            continue
        if not secret:
            token = _ENTROPY_VALUE_AHEAD.match(text, value or begin)
            if token and (_entropy_score(token['value']) or 0) >= ENTROPY_FRACTION:
                yield token.span('value')
                position = token.end()
            continue
        spans, end = _marked_value(text, start, begin, lead, value, lines)
        if (marker is not None and spans and lead[0] in '*_`' and not _YAML_BREAK.search(text, marker, spans[0][0])
                and (end == len(text) or text[end] in _MARKER_FOLLOWS)):
            spans[0] = marker, end  # the marks after the separator are already a marker: one is enough
        for span in spans:
            yield span
            position = span[1]


def _json_literals(text):
    """The strings of a JSON text, as they are written, or None if it is not one."""
    if not _JSON_TEXT_START.match(text):
        return None
    try:
        json.loads(text, parse_int=_json_integer)
    except (ValueError, RecursionError):
        return None
    return _JSON_LITERAL.finditer(text)


def _json_string(value):
    """The string of a JSON text, as it is or with escapes if it holds half of a surrogate pair, which UTF-8 cannot carry."""
    try:
        value.encode()
    except UnicodeEncodeError:
        return json.dumps(value)
    return json.dumps(value, ensure_ascii=False)


class _MarkedText:
    """A text with its names for the pass, read once, and its leads. The strings of a JSON text are read one by one, decoded, and one
    without a value to hide stays as it is written."""

    def __init__(self, text, wanted=True, leads=None, depth=0):
        self.text = text
        self.leads = {} if leads is None else leads
        self.changed = []  # where the markers of hide are in its result, for a text that is not JSON
        self.local = True  # whether what they replaced cannot delimit anything for the rules that read far from it
        literals = _json_literals(text) if depth < 8 else None
        self.strings = None
        if literals is None:
            self.lines = _MarkedLines(text)
            self.names = list(_marked_names(text, self.lines, self.leads, wanted))
        else:
            self.strings = [(literal.span(), _MarkedText(json.loads(literal[0]), wanted, self.leads, depth + 1)) for literal in literals]

    def hide(self, leads):
        """The text with the values of its names hidden. leads: those of the text that the rules above read."""
        text = self.text
        if self.strings is None:
            if not self.names:
                return text
            spans = list(_marked_spans(text, self.names, leads if REDACTED in text else (), self.lines))
            moved = 0
            self.changed = []
            self.local = '<<' not in text and all(_inert(text[start:end]) for start, end in spans)
            for start, end in spans:
                self.changed.append(start + moved)
                moved += len(REDACTED) - (end - start)
            return _redact_spans(text, spans)
        parts, position = [], 0
        for (start, end), string in self.strings:
            clean = string.hide(leads)
            if clean != string.text:
                parts.extend((text[position:start], _json_string(clean)))
                position = end
        return ''.join(parts) + text[position:] if parts else text


def _inert(piece):
    """Whether the piece opens or closes nothing: no bracket, no tag, no line, and its quotes in pairs."""
    piece = piece.replace(REDACTED, '')
    return (_DELIMITER.search(piece) is None and piece.count('"') % 2 == 0 and piece.count("'") % 2 == 0)


def _stable_near(text, places):
    """Whether the other rules leave the lines around the places as they are. False if those lines are most of the text."""
    chunks = []
    lines = [0, *(found.end() for found in _LINE_ENDS.finditer(text)), len(text)]
    for place in places:
        if chunks and place < chunks[-1][1]:
            continue
        line = bisect_left(lines, place + 1) - 1
        start, end = lines[max(0, line - _LINES_NEAR)], lines[min(line + _LINES_NEAR + 1, len(lines) - 1)]
        if chunks and start <= chunks[-1][1]:
            chunks[-1][1] = end
        else:
            chunks.append([start, end])
    if 2 * sum(end - start for start, end in chunks) > len(text):
        return False
    try:
        return not any(_rescan(_scan_text, text[start:end], 0, None, False, redact_keys=True)[1] for start, end in chunks)
    except MemoryError:
        return False


def _redact_marked(text, source, redact_keys):
    """The pass over text, what the other rules made of source, until a scan leaves it as it is."""
    if not any(mark in source for mark in _MARKED_TEXT):
        return text

    def hidden(text, source):
        read = _MarkedText(text, REDACTED in text)
        if REDACTED not in text or text == source:
            return read.hide(read.leads), read
        updated = read.hide(_MarkedText(source).leads)
        return updated if updated != text else read.hide(read.leads), read  # what a second scan of the output reads

    updated, read = hidden(text, source)
    if updated == text:
        return text
    work = _WORK.set(None)  # each scan of the output has the budget of a text: this pass does not take from the first scan
    try:
        for _ in range(3):
            previous = updated
            if read.strings is not None or not read.local or not _stable_near(previous, read.changed):
                try:
                    updated = _rescan(_scan_text, previous, 0, None, False, stabilize=True, redact_keys=redact_keys)[0]
                except MemoryError:
                    return REDACTED
            text = updated
            updated, read = hidden(text, previous)
            if updated == text:
                break
    finally:
        _WORK.reset(work)
    return updated  # after the last turn too: it only has more markers than a text that the other rules leave as it is


def _sanitize_text(text, nesting=0, budget=None, *, budget_only=False, redact_keys=True, tokens_checked=False):
    updated, redacted = _scan_text(text, nesting, budget, budget_only, stabilize=True, redact_keys=redact_keys,
                                   tokens_checked=tokens_checked)
    if nesting or budget_only:
        return updated, redacted  # a string of a JSON text: the pass of the names with Markdown format reads the whole of it at the end
    result = _redact_marked(updated, text, redact_keys)
    return result, redacted or result != updated


def _scan_text(text, nesting, budget, budget_only, **options):
    # The work budget is the text's, not each pass's: its own strings, its stabilization and its rescans share it. It is opened
    # here, whether or not the caller (sanitize_payload) has a scope of its own, by the first scan of a string.
    work = _WORK.set([_WORK_FACTOR * (len(text) if isinstance(text, str) else 0) + _WORK_BASE]) if _WORK.get() is None else None
    try:
        if _SCOPE.get() is not None:
            return _scan_text_in_scope(text, nesting, budget, budget_only, **options)
        token = _SCOPE.set(_PrivateScope())  # a bare string carries a block across the values of its own JSON
        try:
            return _scan_text_in_scope(text, nesting, budget, budget_only, **options)
        finally:
            _SCOPE.reset(token)
    finally:
        if work is not None:
            _WORK.reset(work)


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
    # Before the tokens: one glued in front, whose alphabet has the hyphen, would take the marker with it and leave the body of the key.
    if _PEM_BEGIN.search(text):
        raise MemoryError('invalid_private_key_block','Private key blocks must be complete before redaction',422)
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
    work = _WORK.set([_WORK_FACTOR * len(text) + _WORK_BASE]) if _WORK.get() is None else None
    try:
        assigned_text, assigned = _assignments(text)
    finally:
        if work is not None:
            _WORK.reset(work)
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


@_fail_closed('refuse', types={'payload': dict})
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
        if scanned is not None and not scope.hidden:
            # What a scan returns is what a second scan leaves as it is (the tests keep it so for the whole corpus): the
            # ingestion that goes on to has_sensitive does not read it again.
            scanned.add(value if not redacted else updated)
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


@_fail_closed(REDACTED, log=False)  # a line of log that cannot be scanned is replaced whole; no log from here: the log would come back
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


@_fail_closed(True)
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
                try:
                    redacted = _sanitize_text(current)[1]
                except MemoryError as error:
                    if error.code != 'redaction_budget_exceeded':
                        raise
                    redacted = True  # a text that costs too much is not given the benefit of the doubt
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
