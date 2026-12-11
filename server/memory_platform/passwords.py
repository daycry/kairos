"""Passwords: every scrypt derivation of the service lives here (CA-09, DC-5).

The cost is the one measured in T-01 (`improvement-plan.md`, «Valores medidos»): `n=2^17, r=8, p=1`, about 128 MB and 0.5 to 0.9 s per derivation.
Three rules keep that cost from being a weapon against the service:

* A login makes ONE derivation at the target cost whatever happens (right password, wrong password, unknown or disabled user, an old hash): `check_login`.
* A stored hash whose parameters are ABOVE the target is rejected without deriving it (`verify_password`): nobody can store a hash that costs more than the service pays.
* A hash made with a lower cost (an earlier release) is verified at its own cost and replaced by one at the target cost after the first correct login (`check_login` returns it).

`hashlib.scrypt` releases the GIL (measured in T-01), so a derivation does not stop the other requests of the process; what bounds the memory of the API is the
semaphore of `LoginGate` (below), not this module's functions.
"""
import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import deque
from contextlib import contextmanager

from .config import DEFAULT_LOGIN_CONCURRENCY
from .errors import MemoryError

MIN_LENGTH, MAX_LENGTH = 12, 1024
# (n, r, p) measured in T-01. `TARGET` is what the service uses; it is a module attribute only so the test suite can lower it for its hundreds of fixtures
# (`tests/__init__.py`), and `tests/test_passwords.py` runs the real one. `DEFAULT_PARAMS` is never rebound.
DEFAULT_PARAMS = (2 ** 17, 8, 1)
TARGET = DEFAULT_PARAMS
LEGACY_PARAMS = (16384, 8, 1)
LEGACY_MAXMEM = 32 * (1 << 20)  # OpenSSL's default used by Kairos 0.4.1.
SERVICE_PASSWORD_HASH = '!service-account'  # marker for an account with no password login
SALT_BYTES = 16
_DUMMY_SALT = bytes(SALT_BYTES)
_DUMMY_DIGEST = bytes(64)


def _scrypt_memory(n, r, p):
    return 128 * r * (n + p + 2)


def _maxmem(n, r, p):
    """What OpenSSL needs for these parameters, with a megabyte of margin."""
    return _scrypt_memory(n, r, p) + (1 << 20)


def _derive(password, salt, params):
    """THE derivation: the only call to `hashlib.scrypt` of the service (a test counts the calls here)."""
    n, r, p = params
    return hashlib.scrypt(password.encode('utf-8'), salt=salt, n=n, r=r, p=p, maxmem=_maxmem(n, r, p))


def _encode(salt, params, digest):
    n, r, p = params
    return json.dumps({'v': 1, 'n': n, 'r': r, 'p': p, 'salt': salt.hex(), 'hash': digest.hex()})


def _parse(encoded):
    """(params, salt, digest) of a stored hash; ValueError, KeyError or TypeError when it is not one of ours or its numbers make no sense."""
    data = json.loads(encoded)
    if not isinstance(data, dict) or data['v'] != 1:
        raise ValueError('hash version')
    params = tuple(data[key] for key in ('n', 'r', 'p'))
    if any(type(value) is not int or value < 1 for value in params) or params[0] < 2 or params[0] & (params[0] - 1):
        raise ValueError('hash parameters')
    return params, bytes.fromhex(data['salt']), bytes.fromhex(data['hash'])


def above_target(params):
    """A stored cost the service would not pay today: any of n, r or p over the target."""
    return any(have > want for have, want in zip(params, TARGET))


def check_length(password):
    if not isinstance(password, str) or len(password) < MIN_LENGTH or len(password) > MAX_LENGTH:
        raise MemoryError('invalid_password', 'Password must contain 12 to 1024 characters', 422)


def hash_password(password, *, legacy_cost=False):
    """Derive a new hash at the target cost, or at the fixed 0.4.1 cost for operator recovery."""
    check_length(password)
    params = LEGACY_PARAMS if legacy_cost else TARGET
    salt = secrets.token_bytes(SALT_BYTES)
    return _encode(salt, params, _derive(password, salt, params))


def legacy_hash_compatible(encoded):
    """Check the format and the old verifier's scrypt memory limit without deriving a password."""
    try:
        (n, r, p), _, digest = _parse(encoded)
    except (ValueError, KeyError, TypeError):
        return False
    return len(digest) == 64 and n.bit_length() <= 16 * r and _scrypt_memory(n, r, p) <= LEGACY_MAXMEM


def verify_password(password, encoded):
    """Whether `password` is the one behind `encoded`. A hash that is not ours, or whose parameters are above the target, is False without deriving anything."""
    try:
        params, salt, expected = _parse(encoded)
    except (ValueError, KeyError, TypeError):
        return False
    if above_target(params):
        return False
    return hmac.compare_digest(_derive(password, salt, params), expected)


def needs_rehash(encoded):
    """True for a readable hash whose parameters are not the target ones (an earlier release's)."""
    try:
        params = _parse(encoded)[0]
    except (ValueError, KeyError, TypeError):
        return False
    return params != TARGET


def dummy_hash():
    """The hash that stands for an unknown or disabled user: the target cost, no password behind it."""
    return _encode(_DUMMY_SALT, TARGET, _DUMMY_DIGEST)


def check_login(password, encoded):
    """(ok, new_hash) for a login attempt, with exactly one derivation at the target cost in every case.

    `encoded` is the stored hash of the user, or None when there is no such enabled user. `new_hash` is a hash at the target cost to store when the password was right and the stored
    one was made with a lower cost; otherwise None. An unreadable stored hash or one above the target costs the same single derivation (against the dummy) and never verifies."""
    try:
        params, salt, expected = _parse(encoded) if encoded is not None else (None, None, None)
    except (ValueError, KeyError, TypeError):
        params = None
    if params is None or above_target(params):
        _derive(password, _DUMMY_SALT, TARGET)
        return False, None
    right = hmac.compare_digest(_derive(password, salt, params), expected)
    if params == TARGET:
        return right, None
    fresh = secrets.token_bytes(SALT_BYTES)  # an old hash: the cheap check above plus one derivation at the target cost, the one that becomes the new hash
    digest = _derive(password, fresh, TARGET)
    return right, _encode(fresh, TARGET, digest) if right else None


class LoginGate:
    """The semaphore of every derivation of the API (login, change of password, creation of a user): `slots` derivations at a time (about 128 MB each), CA-09 / DC-5.

    Order of the checks of an attempt (the 429 of an IP blocked by failures comes BEFORE this, in `Auth.login`, and never gets here):
    1. an IP holds at most one reservation, including while it waits: a second attempt is refused at once;
    2. an account reserves at most one global slot, in use or waiting. Contenders queue in arrival order for each account alias, with at most `4 * slots` account waiters in total;
    3. at most `slots` account-ready attempts wait for global slots. The account and global waits share one `wait` deadline;
    4. refused = 503 `login_busy` with `Retry-After`, which is not a failed login (nothing is written).
    Thread based (the routes of the API are synchronous and run in a thread pool). `clock` and `wait_on(condition, timeout)` are injectable so a test needs no real time."""

    def __init__(self, slots, wait=2.0, clock=time.monotonic, wait_on=None, retry_after=2):
        self.slots, self.wait, self.retry_after = slots, wait, retry_after
        self._clock = clock
        self._wait_on = wait_on or (lambda cond, timeout: cond.wait(timeout))
        self._cond = threading.Condition()
        self._using, self._waiting = 0, 0
        self._account_waiting = 0
        self._ips, self._accounts = set(), set()
        self._account_queues = {}

    def _busy(self):
        return MemoryError('login_busy', 'Too many password checks at once; retry shortly', 503, retry_after=self.retry_after)

    def _wait_for_change(self, deadline):
        left = deadline - self._clock()
        if left <= 0:
            raise self._busy()
        self._wait_on(self._cond, left)
        if self._clock() >= deadline:
            raise self._busy()

    def _reserve_accounts(self, accounts, deadline):
        if self._accounts.isdisjoint(accounts) and accounts.isdisjoint(self._account_queues):
            self._accounts.update(accounts)
            return
        # Account waiters share the API's worker pool, but do not use the global derivation queue.
        if self._account_waiting >= 4 * self.slots:
            raise self._busy()
        ticket = object()
        queues = {account: self._account_queues.setdefault(account, deque()) for account in accounts}
        for queue in queues.values():
            queue.append(ticket)
        self._account_waiting += 1
        admitted = False
        try:
            while not self._accounts.isdisjoint(accounts) or any(queue[0] is not ticket for queue in queues.values()):
                self._wait_for_change(deadline)
            self._accounts.update(accounts)
            admitted = True
        finally:
            self._account_waiting -= 1
            for account, queue in queues.items():
                queue.remove(ticket)
                if not queue:
                    del self._account_queues[account]
            # A timeout can make the next ticket eligible, even if nobody releases a derivation.
            if not admitted:
                self._cond.notify_all()

    def _enter(self, ip, accounts):
        with self._cond:
            if ip in self._ips:
                raise self._busy()
            deadline = self._clock() + self.wait
            self._ips.add(ip)
            reserved = False
            try:
                self._reserve_accounts(accounts, deadline)
                reserved = True
                if self._waiting >= self.slots:
                    raise self._busy()
                if self._using >= self.slots:
                    self._waiting += 1
                    try:
                        while self._using >= self.slots:
                            self._wait_for_change(deadline)
                    finally:
                        self._waiting -= 1
                self._using += 1
            except BaseException:
                self._ips.discard(ip)
                if reserved:
                    self._accounts.difference_update(accounts)
                    if not accounts.isdisjoint(self._account_queues):
                        self._cond.notify_all()
                raise

    def _leave(self, ip, accounts):
        with self._cond:
            self._using -= 1
            self._ips.discard(ip)
            self._accounts.difference_update(accounts)
            self._cond.notify_all()

    @contextmanager
    def hold(self, ip, *accounts):
        """Hold both the IP and account reservations, or raise 503 `login_busy`."""
        accounts = frozenset(accounts)
        self._enter(ip, accounts)
        try:
            yield
        finally:
            self._leave(ip, accounts)


GATE = LoginGate(DEFAULT_LOGIN_CONCURRENCY)  # the one of the process: memory is per process, so is the gate. `create_app` sets its slots from the settings.


def configure_gate(slots):
    global GATE
    GATE = LoginGate(slots)
