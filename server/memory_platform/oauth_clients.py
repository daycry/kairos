"""The clients of the authorization server (design.md DC-06): `kairos-mem`, which is a constant; the ones whose identifier is the address of their own document (CIMD), and the ones that register
themselves (DCR, RFC 7591). All of them are public: there is no secret.

What a client writes about itself is checked here and nowhere else: a redirect URI has one of two closed forms, and a name is short text without anything that hides. No refusal repeats it.

SSRF: whoever asks writes the address of a document. It is downloaded only when it has the closed form of `_DOCUMENT` and its host is on the list of the administrator, and always through
`memory-egress`, which has the same list, refuses a name with an address of the inside and connects to the address it checked."""
import asyncio
from dataclasses import dataclass
import json
import re
import secrets
import unicodedata
from urllib.parse import parse_qsl, urlsplit

from starlette.concurrency import run_in_threadpool

from . import egress, limits, observability, oidc
from .errors import MemoryError
from .store_auth import _require_public_metadata

DEVICE = 'urn:ietf:params:oauth:grant-type:device_code'
GRANT_TYPES = ('authorization_code', DEVICE)  # of this server; only a client of FIRST_PARTY gets the second one (R15)
MAX_DOCUMENT = 16384  # bytes of a registration
MAX_NAME = 120
MAX_REDIRECT_URIS = 10
MAX_REDIRECT_URI = 512
MAX_REDIRECT_URIS_SIZE = 2048  # characters of all the ones a client registers
ANSWER_PARAMETERS = frozenset({'code', 'state', 'iss', 'error', 'error_description', 'error_uri'})  # what the answer of the authorization adds to a redirect URI (RFC 6749, RFC 9207)
# Characters that show nothing: Default_Ignorable_Code_Point of the Unicode Character Database (DerivedCoreProperties.txt, 16.0), which `unicodedata` does not have, and U+2800, the empty braille cell.
_INVISIBLE = re.compile('[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u206f\u2800\u3164\ufe00-\ufe0f\ufeff\uffa0\ufff0-\ufff8'
                        '\U0001bca0-\U0001bca3\U0001d173-\U0001d17a\U000e0000-\U000e0fff]')
CIMD_BYTES, CIMD_SECONDS, CIMD_DOWNLOADS = 5120, 5, 4  # of a document: its size, the time for all of it, and how many at once (Google shares the tunnels of the proxy)
KNOWN_HOSTS = ('claude.ai', 'chatgpt.com')  # where Claude Code and Codex have their documents
CIMD_RETRY = 60  # seconds, for whoever finds that a document cannot be downloaded now
_REST = r"(?:[A-Za-z0-9._~!$&'()*+,;=:@/?-]|%[0-9A-Fa-f]{2})*"  # no fragment, backslash, space or control character
_LOOPBACK = re.compile(r'http://(?P<host>127\.0\.0\.1|\[::1\]|localhost)(?::(?P<port>[1-9][0-9]{0,4}))?(?P<rest>(?:/%s)?)' % _REST)
_HTTPS = re.compile(r'https://(?P<host>[a-z0-9.-]+)/' + _REST)
_DOCUMENT = re.compile(r'https://(?P<host>[a-z0-9.-]+)(?:/(?!\.{1,2}(?:/|$))[A-Za-z0-9._~-]+)+')  # no user, port, query, fragment, escape or dot segment
_REGISTERED = re.compile('dcr_[A-Za-z0-9_-]{32}')


class OAuthError(MemoryError):
    """An error in the form of the RFCs (`{"error", "error_description"}`), with a fixed description."""


def _loopback(uri):
    """`(host, path and query)` of a loopback redirect URI (RFC 8252 section 7.3), or None. The port says nothing: the client takes a free one each time."""
    found = _LOOPBACK.fullmatch(uri)
    return (found['host'], found['rest']) if found and int(found['port'] or 80) < 65536 else None


def redirect_allowed(uri, hosts):
    """Whether a client may use this redirect URI at all: the loopback with `http`, or `https` on the default port of one of `hosts` (MEMORY_OAUTH_REDIRECT_HOSTS); and none that already has a
    parameter of our answer, which the client could read instead of ours."""
    if not isinstance(uri, str) or len(uri) > MAX_REDIRECT_URI:
        return False
    found = _HTTPS.fullmatch(uri)
    if not (_loopback(uri) or (found and found['host'] in hosts)):
        return False
    return ANSWER_PARAMETERS.isdisjoint(name for name, _ in parse_qsl(urlsplit(uri).query, keep_blank_values=True))


@dataclass(frozen=True)
class Client:
    client_id: str
    name: str | None
    redirect_uris: tuple
    grant_types: tuple
    kind: str  # `first_party`, `dcr` or `cimd`: who shows a client says which, because only the first one is ours

    def accepts(self, uri, hosts):
        """Whether `uri` is one of the registered ones: identical, but for the port of the loopback. It is checked against `hosts` again: a host taken off the list stops at once."""
        if not redirect_allowed(uri, hosts):
            return False
        place = _loopback(uri)
        return any(place == _loopback(registered) if place else uri == registered for registered in self.redirect_uris)


FIRST_PARTY = {'kairos-mem': Client('kairos-mem', 'Kairos Mem', ('http://127.0.0.1/callback', 'http://[::1]/callback'), GRANT_TYPES, 'first_party')}


def well_formed(client_id):
    """Whether it looks like the identifier of a client, without asking anybody."""
    return client_id in FIRST_PARTY or (len(client_id) <= MAX_REDIRECT_URI and bool(_REGISTERED.fullmatch(client_id) or _DOCUMENT.fullmatch(client_id)))


def host_not_allowed(client_id, settings):
    """Whether it is the address of a document whose host only the administrator can allow. With CIMD off and the registration open it is not: the program that connects again registers itself."""
    address = _DOCUMENT.fullmatch(client_id or '')
    return bool(address and len(client_id) <= MAX_REDIRECT_URI and address['host'] not in settings.oauth_cimd_hosts and (settings.oauth_cimd_hosts or not settings.oauth_dcr))


def warn_of_missing_hosts(settings):
    """The announcement of CIMD is for every program: with the host of only one of these two, the ones of the other come with their document too and do not get in."""
    missing = [host for host in KNOWN_HOSTS if host not in settings.oauth_cimd_hosts]
    if len(missing) == 1:
        observability.log_event('oauth_cimd_host_missing', 'warning', code=missing[0])


def may_use_a_device(client_id):
    """Whether it is one of ours with that grant: the only ones that get a token without the browser of the user in between (R15)."""
    return client_id in FIRST_PARTY and DEVICE in FIRST_PARTY[client_id].grant_types


def shown(client_id, name):
    """Who asks, for the page of the consent: its name is what it says of itself, so the page also gets what it cannot choose. `host` is the one of a document."""
    kind = 'first_party' if client_id in FIRST_PARTY else 'cimd' if client_id.startswith('https://') else 'dcr'
    return {'name': name, 'kind': kind, 'host': urlsplit(client_id).hostname if kind == 'cimd' else None}


def _metadata_error(message):
    return OAuthError('invalid_client_metadata', message, 400)


def _no_secret(*texts):
    """What a client says is stored and shown, and its name goes on its tokens (`issue_token` refuses one with a secret in it)."""
    try:
        _require_public_metadata(*texts)
    except MemoryError:
        raise _metadata_error('The metadata look like they hold a secret') from None


def _name(value):
    if (not isinstance(value, str) or len(value) > MAX_NAME or not value.isprintable() or _INVISIBLE.search(value)
            or not any(unicodedata.category(char)[0] in 'LN' for char in value)):
        raise _metadata_error('client_name must be 1 to %d printable characters, with a letter or a digit' % MAX_NAME)
    _no_secret(value)
    return value


def _grant_types(document):
    """The one this server gives to a client that is not ours, which must be among those it asks for: the clients ask for `refresh_token` too, and a refusal would leave them all out (T-54).
    Never the device code: with a browser, an application nobody checked gets its answer on the computer of the user or on a host of the list; a device may be any machine."""
    asked = document.get('grant_types', ['authorization_code'])
    if not isinstance(asked, list) or 'authorization_code' not in asked:
        raise _metadata_error('grant_types must include authorization_code')
    return ('authorization_code',)


def registration(content_type, body, hosts):
    """A client from the body of `POST /oauth/register`, with an identifier of its own; else the error of the RFC."""
    document = None
    if content_type.partition(';')[0].strip().lower() == 'application/json' and len(body) <= MAX_DOCUMENT:
        try:
            document = json.loads(body)
        except (ValueError, RecursionError):
            pass
    if not isinstance(document, dict):
        raise _metadata_error('The registration must be a JSON object of at most %d bytes' % MAX_DOCUMENT)
    if document.get('token_endpoint_auth_method') != 'none':  # absent means `client_secret_basic` (RFC 7591 section 2)
        raise _metadata_error('Only public clients: token_endpoint_auth_method must be none')
    grants = _grant_types(document)
    responses = document.get('response_types', ['code'])
    if not isinstance(responses, list) or 'code' not in responses:
        raise _metadata_error('response_types must include code')
    uris = document.get('redirect_uris')
    if not isinstance(uris, list) or not 1 <= len(uris) <= MAX_REDIRECT_URIS or not all(redirect_allowed(uri, hosts) for uri in uris):
        raise OAuthError('invalid_redirect_uri', 'redirect_uris must be 1 to %d addresses: http on the loopback, or https on a host that this server allows' % MAX_REDIRECT_URIS, 400)
    if sum(map(len, uris)) > MAX_REDIRECT_URIS_SIZE:
        raise OAuthError('invalid_redirect_uri', 'redirect_uris must have at most %d characters in total' % MAX_REDIRECT_URIS_SIZE, 400)
    _no_secret(*uris)
    name = _name(document['client_name']) if 'client_name' in document else None
    return Client('dcr_' + secrets.token_urlsafe(24), name, tuple(uris), grants, 'dcr')


def _from_document(url, document):
    if not isinstance(document, dict) or document.get('client_id') != url or document.get('token_endpoint_auth_method', 'none') != 'none':
        raise ValueError
    uris = document['redirect_uris']
    # One that `accepts` would refuse does no harm in the list: a client may have others for other servers.
    if not isinstance(uris, list) or not uris or not all(isinstance(uri, str) and uri.isascii() and uri.isprintable() for uri in uris):
        raise ValueError
    _no_secret(*uris)
    return Client(url, _name(document['client_name']), tuple(uris), _grant_types(document), 'cimd')


def _life(cache_control):
    """Seconds a document is kept: what its host says, between five minutes and a day."""
    return oidc.MIN_TTL if re.search(r'\bno-(?:store|cache)\b', cache_control, re.I) else oidc._ttl(cache_control)


class Clients:
    """Who a `client_id` is. One per application."""

    def __init__(self, store, settings):
        self.store, self.hosts = store, settings.oauth_cimd_hosts
        self.downloads, self.window = asyncio.Semaphore(CIMD_DOWNLOADS), limits.IpWindow()

    def _kind(self, client_id):
        """Where to look for it, or None: nowhere. A document of a host that is not on the list is neither downloaded nor read from the copies."""
        if not isinstance(client_id, str) or len(client_id) > MAX_REDIRECT_URI:
            return None
        address = _DOCUMENT.fullmatch(client_id)
        return 'first_party' if client_id in FIRST_PARTY else 'cimd' if address and address['host'] in self.hosts else 'dcr' if _REGISTERED.fullmatch(client_id) else None

    async def known(self, client_id, stale=False):
        """The client as this server has it, or None: nothing is downloaded. `stale`: also from the copy of a document that expired, for a day since it was downloaded."""
        kind = self._kind(client_id)
        if kind == 'first_party':
            return FIRST_PARTY[client_id]
        row = kind and await run_in_threadpool(self.store.oauth_client, client_id, kind, stale)
        return Client(client_id, row['client_name'], tuple(row['redirect_uris']), tuple(row['grant_types']), kind) if row else None

    async def resolve(self, client_id, client_ip):
        """The client, or 401 `invalid_client`: unknown, or its document is not good. While its document cannot be downloaded, the copy that expired is good for a day, so that who spends the
        downloads does not leave the others out; without one, 503 `temporarily_unavailable`, or 429 `rate_limited` if it is this IP that asked for too many."""
        client = await self.known(client_id)
        if not client and self._kind(client_id) == 'cimd':
            try:
                client = await self._download(client_id, client_ip)
            except MemoryError as exc:
                client = await self.known(client_id, stale=True) if exc.code in ('rate_limited', 'temporarily_unavailable') else None
                if not client:
                    raise
        if not client:
            raise OAuthError('invalid_client', 'Unknown client, or its metadata document cannot be used', 401)
        return client

    async def _download(self, url, client_ip):
        """The client, or None: whoever publishes the document took it away (404, 410) or published one that is not good, so its copy is of no use either. Any other answer says nothing of the
        document: a firewall in front of its host may refuse this server (401, 403) or send it to a page of its own, and that must not leave out the ones that already use it."""
        self.window.charge('client_document_ip', client_ip)
        try:
            self.window.charge('client_document', '')  # of everybody: the addresses are chosen by whoever asks
        except MemoryError as exc:
            raise MemoryError('temporarily_unavailable', 'Too many client documents were asked for; try again later', 503, retry_after=exc.retry_after) from None
        answer = None
        try:
            async with asyncio.timeout(CIMD_SECONDS), self.downloads, egress.client(CIMD_BYTES) as http:
                answer = await http.get(url, headers={'Accept': 'application/json'})
            if answer.status_code != 200:  # a redirect is not followed
                raise ValueError
            client, seconds = _from_document(url, answer.json()), _life(answer.headers.get('cache-control', ''))
        except Exception as exc:  # only its type is told: the address and the document are text of the client
            observability.log_failure('oauth_client_document_failed', exc, 'warning')
            status = answer.status_code if answer is not None else getattr(exc, 'status', 0)  # 0: nobody answered
            if status not in (200, 404, 410):
                raise MemoryError('temporarily_unavailable', 'The document of the client cannot be downloaded now; try again later', 503, retry_after=CIMD_RETRY) from None
            await run_in_threadpool(self.store.forget_client_document, url)
            return None
        return client if await run_in_threadpool(self.store.save_client_document, client, seconds) else None
