"""Limits of the service (DC-2): the one constructor of every 429, and the block of the login by the IP of the client (CA-12, CA-13, P-05).

Born in milestone A with the login block; milestone B adds here the route classes, the bucket per credential, the daily quota and the streams.

Every 429 of a limit comes out of `too_many`: status 429, a whole number of seconds of at least 1 in `retry_after` (the `Retry-After` header and the `retry_after` of the body,
`app.error`) and a fixed, complete message per code that carries the same number, because `kairos-mcp` drops the headers and passes the message through untouched.

The login is blocked by the IP of the client only, never by the name (P-05: a block by name lets anyone lock `admin` out from outside): `LOGIN.max_failures` failures of
an IP within `LOGIN.window` seconds (MEMORY_LOGIN_MAX_FAILURES, MEMORY_LOGIN_WINDOW; 10 in 15 minutes) answer 429 `rate_limited` until the oldest of the failures that make
the block leaves the window. IPv6 uses a prefix bucket. Only failures are kept in `login_attempts` (`auth.Auth.login`); the failures of a name are published (`login_user_failures`), they block nothing.
"""
from ipaddress import IPv6Address, IPv6Network
import math
from dataclasses import dataclass

from .config import (
    DEFAULT_LOGIN_IPV6_PREFIX,
    DEFAULT_LOGIN_MAX_FAILURES as DEFAULT_MAX_FAILURES,
    DEFAULT_LOGIN_WINDOW as DEFAULT_WINDOW,
    LOGIN_USERNAME_MAX_LENGTH,
    check_login_failures,
    check_login_ipv6_prefix,
)
from .errors import MemoryError

# The fixed message of each code. The number of seconds goes at the end, in the brackets, and is the one of the header.
MESSAGES = {'rate_limited': 'Rate limit exceeded', 'too_many_attempts': 'Too many password changes'}


def too_many(code, retry_after):
    """THE 429 of a limit: `MemoryError` with status 429, `retry_after` rounded up to whole seconds (at least 1) and the fixed message of `code` (KeyError for an unknown one)."""
    message = MESSAGES[code]
    seconds = max(1, math.ceil(retry_after)) if isinstance(retry_after, (int, float)) and math.isfinite(retry_after) else 1
    return MemoryError(code, f'{message} [code={code} retry_after={seconds}]', 429, retry_after=seconds)


@dataclass(frozen=True)
class LoginLimit:
    max_failures: int = DEFAULT_MAX_FAILURES
    window: int = DEFAULT_WINDOW  # seconds
    ipv6_prefix: int = DEFAULT_LOGIN_IPV6_PREFIX


LOGIN = LoginLimit()  # the one of the process; `create_app` sets it from the settings, as it sets the gate of `passwords`


def configure_login(max_failures, window, ipv6_prefix=DEFAULT_LOGIN_IPV6_PREFIX):
    global LOGIN
    LOGIN = LoginLimit(*check_login_failures(max_failures, window), check_login_ipv6_prefix(ipv6_prefix))


def ip_bucket(client_ip):
    """Bucket IPv4 and its tunnelling forms by address, other IPv6 by prefix, and non-IP peers by name."""
    if ':' not in client_ip:
        return client_ip
    try:
        address = IPv6Address(client_ip)
    except ValueError:
        return client_ip
    if address.ipv4_mapped is not None:
        return str(address.ipv4_mapped)
    if address.sixtofour is not None:
        return str(address.sixtofour)
    if (teredo := address.teredo) is not None:
        return str(teredo[1])
    return str(IPv6Network((int(address), LOGIN.ipv6_prefix), strict=False))


# The statement's start gives the index a stable cutoff and makes the window and the remaining time use the same instant.
_WINDOW = "make_interval(secs => %(window)s)"
_CUTOFF = f"statement_timestamp() - {_WINDOW}"
_WAIT = f"ceil(extract(epoch FROM happened_at + {_WINDOW} - statement_timestamp()))::bigint"
# The composite index can seek to the IP and time range. A time-only index scan still stays within the window.
IP_WAIT = (f"SELECT {_WAIT} AS wait FROM memory.login_attempts WHERE client_ip=%(ip)s "
           f"AND happened_at > {_CUTOFF} ORDER BY happened_at DESC OFFSET %(skip)s LIMIT 1")
# Password changes and anonymous logins share the IP index, but have different user keys.
USER_WAIT = (f"SELECT {_WAIT} AS wait FROM memory.login_attempts WHERE username=%(user)s "
             f"AND happened_at > {_CUTOFF} ORDER BY happened_at DESC OFFSET %(skip)s LIMIT 1")
# The time index bounds the scan; the username filter is applied only within the window. Used for telemetry.
USER_FAILURES = f"SELECT count(*) AS n FROM memory.login_attempts WHERE username=%(user)s AND happened_at > {_CUTOFF}"

def _wait(c, sql, **params):
    limit = LOGIN
    row = c.execute(sql, {**params, 'window': limit.window, 'skip': limit.max_failures - 1}).fetchone()
    return int(row['wait']) if row else None


def check_ip(c, client_ip):
    """429 `rate_limited` when the IP already has `max_failures` failures in the window."""
    wait = _wait(c, IP_WAIT, ip=client_ip)
    if wait is not None:
        raise too_many('rate_limited', wait)


def password_change_key(user_id):
    """The key is longer than any login username, including failures saved by older releases."""
    return 'password-change:'.ljust(LOGIN_USERNAME_MAX_LENGTH, ':') + ':' + user_id


def check_user_or_ip(c, user_id, client_ip):
    """429 `rate_limited` when the user has too many failed password changes or the IP has too many failures. Use the longer wait."""
    waits = [w for w in (_wait(c, USER_WAIT, user=password_change_key(user_id)), _wait(c, IP_WAIT, ip=client_ip)) if w is not None]
    if waits:
        raise too_many('rate_limited', max(waits))


def user_failures(c, username):
    return c.execute(USER_FAILURES, {'user': username, 'window': LOGIN.window}).fetchone()['n']
