"""The clients of the authorization server (design.md DC-06): `kairos-mem`, which is a constant, and the ones that register themselves (DCR, RFC 7591). All of them are public: there is no secret.

What a client writes about itself is checked here and nowhere else: a redirect URI has one of two closed forms, and a name is short text without anything that hides. No refusal repeats it."""
from dataclasses import dataclass
import json
import re
import secrets

from .errors import MemoryError
from .store_auth import _require_public_metadata

DEVICE = 'urn:ietf:params:oauth:grant-type:device_code'
GRANT_TYPES = ('authorization_code', DEVICE)
MAX_DOCUMENT = 16384  # bytes of a registration
MAX_NAME = 120
MAX_REDIRECT_URIS = 10
MAX_REDIRECT_URI = 512
_REST = r"(?:[A-Za-z0-9._~!$&'()*+,;=:@/?-]|%[0-9A-Fa-f]{2})*"  # no fragment, backslash, space or control character
_LOOPBACK = re.compile(r'http://(?P<host>127\.0\.0\.1|\[::1\]|localhost)(?::(?P<port>[1-9][0-9]{0,4}))?(?P<rest>(?:/%s)?)' % _REST)
_HTTPS = re.compile(r'https://(?P<host>[a-z0-9.-]+)/' + _REST)


class OAuthError(MemoryError):
    """An error in the form of the RFCs (`{"error", "error_description"}`), with a fixed description."""


def _loopback(uri):
    """`(host, path and query)` of a loopback redirect URI (RFC 8252 section 7.3), or None. The port says nothing: the client takes a free one each time."""
    found = _LOOPBACK.fullmatch(uri)
    return (found['host'], found['rest']) if found and int(found['port'] or 80) < 65536 else None


def redirect_allowed(uri, hosts):
    """Whether a client may use this redirect URI at all: the loopback with `http`, or `https` on the default port of one of `hosts` (MEMORY_OAUTH_REDIRECT_HOSTS)."""
    if not isinstance(uri, str) or len(uri) > MAX_REDIRECT_URI:
        return False
    found = _HTTPS.fullmatch(uri)
    return bool(_loopback(uri) or (found and found['host'] in hosts))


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


def _metadata_error(message):
    return OAuthError('invalid_client_metadata', message, 400)


def _no_secret(*texts):
    """What a client says is stored and shown, and its name goes on its tokens (`issue_token` refuses one with a secret in it)."""
    try:
        _require_public_metadata(*texts)
    except MemoryError:
        raise _metadata_error('The metadata look like they hold a secret') from None


def _name(value):
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_NAME or not value.isprintable():
        raise _metadata_error('client_name must be 1 to %d printable characters' % MAX_NAME)
    _no_secret(value)
    return value


def _grant_types(document):
    """The ones this server gives, of those the client asks for: the clients ask for `refresh_token` too, and a refusal would leave them all out (T-54)."""
    asked = document.get('grant_types', ['authorization_code'])
    found = tuple(grant for grant in GRANT_TYPES if grant in asked) if isinstance(asked, list) else ()
    if not found:
        raise _metadata_error('grant_types must include authorization_code or the device code')
    return found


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
    _no_secret(*uris)
    name = _name(document['client_name']) if 'client_name' in document else None
    return Client('dcr_' + secrets.token_urlsafe(24), name, tuple(uris), grants, 'dcr')
