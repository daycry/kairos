"""Limits of the service (DC-2): the one constructor of every 429, and the block of the login by the IP of the client (CA-12, CA-13, P-05).

Born in milestone A with the login block; milestone B adds here the route classes, the bucket per credential, the daily quota and the streams.

Every 429 of a limit comes out of `too_many`: status 429, a whole number of seconds of at least 1 in `retry_after` (the `Retry-After` header and the `retry_after` of the body,
`app.error`) and a fixed, complete message per code that carries the same number, because `kairos-mcp` drops the headers and passes the message through untouched.

The login is blocked by the IP of the client only, never by the name (P-05: a block by name lets anyone lock `admin` out from outside): `LOGIN.max_failures` failures of
an IP within `LOGIN.window` seconds (MEMORY_LOGIN_MAX_FAILURES, MEMORY_LOGIN_WINDOW; 10 in 15 minutes) answer 429 `rate_limited` until the oldest of the failures that make
the block leaves the window. IPv6 uses a prefix bucket. Only failures are kept in `login_attempts`: the refused callbacks of Google (`store_identity.record_google_failure`).
"""
import asyncio
from collections import OrderedDict
from datetime import datetime, time as day_start, timedelta, timezone
from ipaddress import IPv6Address, IPv6Network
import math
import threading
import time
from dataclasses import dataclass

from .config import (
    DEFAULT_LOGIN_IPV6_PREFIX,
    DEFAULT_LOGIN_MAX_FAILURES as DEFAULT_MAX_FAILURES,
    DEFAULT_LOGIN_WINDOW as DEFAULT_WINDOW,
    LOGIN_USERNAME_MAX_LENGTH,
    check_login_failures,
    check_login_ipv6_prefix,
)
from starlette.responses import StreamingResponse

from .errors import MemoryError
from .observability import log_event, log_failure

# The fixed message of each code. The number of seconds goes at the end, in the brackets, and is the one of the header.
MESSAGES = {'rate_limited': 'Rate limit exceeded', 'quota_exceeded': 'Daily write quota exceeded',
            'too_many_streams': 'Too many activity streams', 'too_many_codes': 'Too many wrong codes'}
# The refusals counted in `/metrics` (`kairos_limit_rejections`, by class of operation and reason; CA-21) and logged as `limit_rejected`.
LIMIT_REASONS = ('rate_limited', 'quota_exceeded', 'too_many_streams')

# ---- the classes of the operations (DC-3, T-54) ----
# Every operation of the application (its `operation_id`) and every tool of the internal MCP has ONE class, written here by hand: never derived from the HTTP method (`POST /v1/search`
# and `POST /v1/context` read; `DELETE .../documents/{id}` writes). `test_limits.RouteClassTableTests` walks the application and the MCP: an operation or a tool without a class, or a
# name here that no longer exists, is red.
#   exempt    no bucket, no quota: the health probes, `/metrics`, the login (it has its own block by IP, CA-13) and the logout.
#   identity  `GET /v1/auth/me`, the validation of `kairos-mcp`: a bucket of its own per credential (MEMORY_RATE_LIMIT_AUTH_ME_*), so it never spends the bucket of the work (DC-3).
#   read      the bucket of the credential.
#   write     the bucket of the credential and, for a key, its daily quota of writes (CA-18).
#   stream    the bucket of the credential and a lease of a stream (CA-19).
CLASSES = ('exempt', 'identity', 'read', 'write', 'stream')
ROUTE_CLASSES = {
    'memory_liveness': 'exempt', 'memory_readiness': 'exempt', 'memory_metrics': 'exempt', 'memory_login': 'exempt', 'memory_logout': 'exempt',
    'oauth_register': 'exempt', 'oauth_authorize': 'exempt', 'oauth_token': 'exempt', 'oauth_revoke': 'exempt', 'oauth_device_authorization': 'exempt',  # no credential: `IpWindow`
    'memory_google_start': 'exempt', 'memory_google_callback': 'exempt',  # no credential yet: `IpWindow` and the block by IP of the login
    'oauth_protected_resource': 'exempt', 'oauth_protected_resource_mcp': 'exempt', 'oauth_authorization_server': 'exempt',  # fixed text of the settings, read before there is a credential
    'memory_identity': 'identity',
    'memory_activity': 'stream',
    # reads (some of them POST: a query in a body)
    'memory_oauth_request': 'read',
    'memory_own_sessions': 'read', 'memory_own_identities': 'read', 'memory_projects': 'read', 'memory_get_policy': 'read', 'kairos_capture_policy': 'read', 'memory_keys': 'read',
    'kairos_work_state_read': 'read', 'kairos_team_work_read': 'read', 'kairos_team_search': 'read', 'kairos_team_brief': 'read', 'kairos_get_observations': 'read',
    'kairos_observation_search': 'read', 'kairos_observation_context': 'read', 'kairos_tool_uses': 'read', 'kairos_corpora': 'read', 'kairos_corpus': 'read',
    'kairos_query_corpus': 'read', 'kairos_corpus_answer_status': 'read', 'memory_users': 'read', 'memory_user_directory': 'read', 'memory_invitations': 'read', 'memory_user_sessions': 'read', 'memory_project_members': 'read', 'memory_user_lookup': 'read', 'memory_event_receipt': 'read',
    'kairos_event_status': 'read', 'memory_job': 'read', 'memory_document_status': 'read', 'memory_document_manifest': 'read', 'memory_search': 'read', 'memory_details': 'read',
    'memory_context': 'read', 'memory_graph': 'read', 'memory_timeline': 'read', 'memory_sessions': 'read', 'memory_notes': 'read', 'memory_jobs': 'read', 'memory_history': 'read',
    'kairos_observations': 'read', 'kairos_rules': 'read', 'kairos_activity_log': 'read', 'memory_stats': 'read',
    'kairos_overview': 'read', 'kairos_session_summary': 'read', 'kairos_note_versions': 'read', 'kairos_queue': 'read', 'kairos_generation': 'read',
    'kairos_project_usage': 'read', 'kairos_note_usage': 'read', 'kairos_review': 'read', 'kairos_trash': 'read',
    # writes: they store something (memory, documents, work, corpora, jobs) or change who may do what
    'memory_oauth_decision': 'write', 'memory_oauth_device_verify': 'write',
    'memory_ingest_event': 'write', 'kairos_observation_add': 'write', 'kairos_observation_event': 'write', 'memory_publish_document': 'write', 'memory_delete_document': 'write',
    'kairos_work_state_write': 'write', 'kairos_team_work_write': 'write', 'kairos_work_state_archive': 'write', 'kairos_team_work_archive': 'write', 'kairos_build_corpus': 'write', 'kairos_prime_corpus': 'write', 'kairos_rebuild_corpus': 'write',
    'kairos_corpus_answer': 'write', 'memory_retry_job': 'write', 'memory_retry_jobs': 'write', 'memory_create_project': 'write', 'memory_put_policy': 'write', 'kairos_extraction_reprocess': 'write', 'memory_create_key': 'write',
    'memory_rotate_key': 'write', 'memory_revoke_key': 'write', 'memory_create_user': 'write', 'memory_update_user': 'write', 'memory_replace_grants': 'write',
    'memory_revoke_user_sessions': 'write', 'memory_revoke_other_sessions': 'write', 'memory_change_password': 'write', 'memory_transfer_project': 'write',
    'memory_accept_owner': 'write', 'memory_decline_owner': 'write', 'memory_withdraw_owner': 'write',
    'memory_set_member': 'write', 'memory_remove_member': 'write', 'memory_create_invitation': 'write', 'memory_revoke_invitation': 'write',
    'kairos_generation_request': 'write', 'kairos_generation_cancel': 'write',
    'kairos_usage_record': 'write', 'kairos_review_decide': 'write', 'kairos_note_archive': 'write', 'kairos_note_unarchive': 'write', 'kairos_trash_restore': 'write',
}
# The tools of the internal MCP: the class of the route that does the same work (the MCP is not a cheaper door to it).
MCP_TOOL_CLASSES = {
    'projects': 'read', 'capture_policy': 'read', 'event_status': 'read', 'document_status': 'read', 'document_manifest': 'read', 'search': 'read', 'details': 'read',
    'context': 'read', 'timeline': 'read', 'work_state_read': 'read', 'list_corpora': 'read', 'query_corpus': 'read', 'get_observations': 'read', 'observation_search': 'read',
    'observation_context': 'read', 'observation_generation_status': 'read', 'important_workflow': 'read', 'get_tool_uses': 'read', 'team_work_read': 'read', 'team_search': 'read',
    'team_brief': 'read', 'corpus_answer_status': 'read',
    'remember': 'write', 'publish_document': 'write', 'revoke_document': 'write', 'work_state_write': 'write', 'build_corpus': 'write', 'rebuild_corpus': 'write',
    'prime_corpus': 'write', 'reprime_corpus': 'write', 'observation_add': 'write', 'observation_record_event': 'write', 'team_work_write': 'write', 'corpus_answer': 'write',
}
# A request of the internal MCP that calls no tool (`initialize`, `tools/list`, a notification, `ping`) spends the bucket like a read.
MCP_PROTOCOL_CLASS = 'read'


def unclassified(operations, tools=()):
    """(operations and tools without a class, names of the tables that are not among them): what the walk of the tables reports."""
    operations, tools = set(operations), set(tools)
    missing = sorted(operations - set(ROUTE_CLASSES)) + sorted(tools - set(MCP_TOOL_CLASSES))
    stale = sorted(set(ROUTE_CLASSES) - operations) + sorted(set(MCP_TOOL_CLASSES) - tools)
    return missing, stale


# The 429 each class may answer, published in the OpenAPI of every operation that does not declare its own (additive: the body is the error envelope of the API, `Error`).
LIMIT_CODES = {
    'rate_limited': 'rate_limited: the credential spent its bucket of requests (MEMORY_RATE_LIMIT_*)',
    'quota_exceeded': 'quota_exceeded: the key spent its daily quota of writes (MEMORY_WRITE_QUOTA_PER_DAY); reads go on',
    'too_many_streams': 'too_many_streams: too many activity streams open for the credential or in total (MEMORY_STREAMS_*)',
}
CLASS_CODES = {'identity': ('rate_limited',), 'read': ('rate_limited',), 'write': ('rate_limited', 'quota_exceeded'), 'stream': ('rate_limited', 'too_many_streams')}


def limit_response(kind):
    """The OpenAPI response 429 of an operation of class `kind`, or None for `exempt`."""
    codes = CLASS_CODES.get(kind)
    if not codes:
        return None
    return {'description': '. '.join(LIMIT_CODES[code] for code in codes),
            'headers': {'Retry-After': {'description': 'Seconds until the client can retry', 'schema': {'type': 'integer', 'minimum': 1}}},
            'content': {'application/json': {'schema': {'$ref': '#/components/schemas/Error'}}}}


def route_class(operation_id):
    """The class of an operation; one that is not in the table (only a route added outside `create_app`, the walk keeps the table complete) is charged as a read."""
    return ROUTE_CLASSES.get(operation_id, 'read')


def mcp_class(message):
    """The class of one request of the internal MCP from its JSON-RPC body (already parsed, or None): the tool of a `tools/call`, else MCP_PROTOCOL_CLASS. A tool that does not exist
    is charged as a read (the MCP answers it with an error of its own)."""
    if isinstance(message, dict) and message.get('method') == 'tools/call' and isinstance(message.get('params'), dict):
        name = message['params'].get('name')
        if isinstance(name, str):
            return MCP_TOOL_CLASSES.get(name, MCP_PROTOCOL_CLASS)
    return MCP_PROTOCOL_CLASS


def credential_of(actor):
    """The identifier the bucket and the streams count by: the quota family of a key (`key_quota.root`, the key itself when it has none: T-100, so a key that issues keys
    or is rotated shares one bucket with them), or the web session; an actor without either (a test double, the operator) by its id."""
    if actor.get('key_id'):
        return 'key:' + str((actor.get('key_quota') or {}).get('root') or actor['key_id'])
    if actor.get('session_id'):
        return 'session:' + str(actor['session_id'])
    return 'actor:' + str(actor.get('id'))


# ---- the bucket of tokens per credential (CA-17, T-55) ----
# In memory of the process (design.md O2: one replica of `memory-api`). Each credential (`credential_of`: for a key, its whole quota family) has the bucket of the work (classes read, write and stream) and the bucket of `identity`; each
# starts full (the burst) and gets back `per_minute` tokens a minute, never above the burst. A request takes one token, a write one more per block of its body (`Limits.cost`);
# without them it is 429 `rate_limited` with the seconds until there are enough, rounded up. Remove refilled buckets before evicting an in-use bucket in LRU order. The refill index advances with the clock, so a full map of live buckets does not
# require a scan. Only an authenticated request reaches `charge`.
MAX_BUCKETS = 10000
SWEEP_EVERY = 60.0


class RateLimiter:
    def __init__(self, per_minute, burst, identity_per_minute=0, identity_burst=0, *, clock=time.monotonic, max_entries=MAX_BUCKETS):
        self.limits = {'work': (per_minute, burst), 'identity': (identity_per_minute, identity_burst)}
        self.clock = clock
        self.max_entries = max_entries
        self._buckets = OrderedDict()  # (credential, bucket) -> [tokens, time of the tokens, per_minute, burst]
        self._lock = threading.Lock()
        self._swept = None
        self._refill_cursor = 0
        self._refills = {}  # bit length -> {bucket name: refill deadline in monotonic nanoseconds}

    def _values(self, bucket, overrides):
        per_minute, burst = self.limits[bucket]
        if bucket == 'work' and overrides:
            per_minute, burst = overrides.get('rate_per_minute', per_minute), overrides.get('rate_burst', burst)
        return per_minute, burst

    @staticmethod
    def _level(entry, now):
        tokens, stamp, per_minute, burst = entry
        return min(float(burst), tokens + max(0.0, now - stamp) * per_minute / 60.0)

    @staticmethod
    def _refill_deadline(entry):
        tokens, stamp, per_minute, burst = entry
        return math.ceil((stamp + (burst - tokens) * 60.0 / per_minute) * 1_000_000_000)

    def _remove_refill(self, name, entry):
        group = (self._refill_deadline(entry) ^ self._refill_cursor).bit_length()
        del self._refills[group][name]

    def _sweep(self, now):
        cutoff = int(now * 1_000_000_000)
        if cutoff > self._refill_cursor:
            # Higher groups keep the same prefix; lower groups are wholly due. A future deadline in the changed group moves
            # to a strictly lower group. Each deadline moves at most the number of bits in a monotonic timestamp.
            changed = (cutoff ^ self._refill_cursor).bit_length()
            self._refill_cursor = cutoff
            for group in range(changed + 1):
                for name, deadline in self._refills.pop(group, {}).items():
                    if deadline <= cutoff:
                        del self._buckets[name]
                    else:
                        earlier = (deadline ^ cutoff).bit_length()
                        self._refills.setdefault(earlier, {})[name] = deadline
        self._swept = now

    def charge(self, credential, bucket='work', overrides=None, cost=1):
        """Take `cost` tokens (at most the burst, so a full bucket always admits a request) of the bucket of `credential`, or raise 429 `rate_limited` with the seconds until
        there are that many. A bucket whose rate or burst is 0 is off: nothing is kept."""
        per_minute, burst = self._values(bucket, overrides)
        if not per_minute or not burst:
            return
        cost = max(1, min(cost, burst))
        name = (credential, bucket)
        with self._lock:
            now = self.clock()
            if self._swept is None or now - self._swept >= SWEEP_EVERY:
                self._sweep(now)
            entry = self._buckets.get(name)
            if entry is None:
                if len(self._buckets) >= self.max_entries:
                    self._sweep(now)
                    while len(self._buckets) >= self.max_entries:
                        oldest, expired = self._buckets.popitem(last=False)
                        self._remove_refill(oldest, expired)
                tokens = float(burst)
            else:
                self._remove_refill(name, entry)
                entry[2:] = [per_minute, burst]  # an override changed since: the bucket refills at the new rate and up to the new burst from now on
                tokens = self._level(entry, now)
                self._buckets.move_to_end(name)
            admitted = tokens >= cost
            updated = self._buckets[name] = [tokens - cost if admitted else tokens, now, per_minute, burst]
            deadline = self._refill_deadline(updated)
            self._refills.setdefault((deadline ^ self._refill_cursor).bit_length(), {})[name] = deadline
            if admitted:
                return
        raise too_many('rate_limited', (cost - tokens) * 60.0 / per_minute)

    def tokens(self, credential, bucket='work'):
        """Whole tokens left in a bucket right now (tests), or None when the credential has none."""
        with self._lock:
            entry = self._buckets.get((credential, bucket))
            return None if entry is None else math.floor(self._level(entry, self.clock()))

    def size(self):
        with self._lock:
            return len(self._buckets)


# ---- the daily quota of writes per key (CA-18, D-03, T-56) ----
# A counter per key rotation family, backed by the original key's row. Charge before running a write and persist on a full batch, quota exhaustion,
# the periodic flush or shutdown. Saved counters can be evicted immediately; a pending count keeps its slot until saved or its UTC day ends.
QUOTA_SAVE_EVERY = 60.0
QUOTA_SAVE_RETRY = 5.0
QUOTA_SAVE_WAIT = 0.1  # auth.save_write_quota budgets 50 ms for the pool and 50 ms for the row lock
QUOTA_SAVE_LOG_EVERY = 60.0
QUOTA_EVICTION_CANDIDATES = 4
MAX_QUOTAS = 10000


def utc_day(moment):
    return moment.astimezone(timezone.utc).date()


def until_midnight(moment):
    moment = moment.astimezone(timezone.utc)
    return (datetime.combine(moment.date() + timedelta(days=1), day_start(0), tzinfo=timezone.utc) - moment).total_seconds()


class QuotaCounter:
    def __init__(self, per_day, batch, *, save=None, wall=None, clock=time.monotonic, max_entries=MAX_QUOTAS):
        self.per_day, self.batch, self.save = per_day, batch, save
        self.wall = wall or (lambda: datetime.now(timezone.utc))
        self.clock = clock
        self.max_entries = max_entries
        self._counts = {}  # key id -> [day, used, saved, time of the last save, earliest next attempt, a save in flight]
        self._lock = threading.Lock()
        self._clean = OrderedDict()  # key ids with no writes to save, in LRU order
        self._dirty = OrderedDict()  # key ids with writes to save, in LRU order
        self._deferred_logs = OrderedDict()  # family id -> last warning, including across UTC rollover
        self._day = None

    def _rollover(self, today):
        if self._day != today:
            self._counts.clear()
            self._clean.clear()
            self._dirty.clear()
            self._day = today

    def _write(self, key_id, day, used, entry):
        finished = entry[5]
        try:
            if self.save is not None:
                self.save(key_id, day, used)
        except Exception as exc:
            with self._lock:
                now = self.clock()
                entry[4], entry[5] = now + QUOTA_SAVE_RETRY, None
                last = self._deferred_logs.get(key_id)
                warn = last is None or now - last >= QUOTA_SAVE_LOG_EVERY
                if warn:
                    self._deferred_logs[key_id] = now
                    self._deferred_logs.move_to_end(key_id)
                    if len(self._deferred_logs) > MAX_QUOTAS:
                        self._deferred_logs.popitem(last=False)
            if warn:
                log_failure('quota_save_deferred', exc, 'warning', key_id=key_id)
        else:
            with self._lock:
                entry[5] = None
                if self._counts.get(key_id) is entry and entry[0] == day:
                    entry[2], entry[3] = max(entry[2], used), self.clock()
                    if entry[1] == entry[2]:
                        self._dirty.pop(key_id, None)
                        self._clean[key_id] = None
        finally:
            finished.set()

    def _reserve_save(self, key_id, entry, now, *, force=False):
        if entry[1] > entry[2] and not entry[5] and (force or now >= entry[4]):
            entry[5] = threading.Event()
            return key_id, entry[0], entry[1], entry
        return None

    def charge(self, key_id, stored=None, overrides=None):
        """Count one write of the family. Zero disables its quota. A full table with unsaved counts defers new families."""
        quota = overrides['write_quota_per_day'] if overrides and 'write_quota_per_day' in overrides else self.per_day
        if not quota:
            return

        candidates_left = QUOTA_EVICTION_CANDIDATES
        wait_deadline = None
        while True:
            wait = None
            eviction = None
            with self._lock:
                moment = self.wall()
                today = utc_day(moment)
                self._rollover(today)
                now = self.clock()
                entry = self._counts.get(key_id)
                if entry is None and len(self._counts) >= self.max_entries:
                    if self._clean:
                        oldest, _ = self._clean.popitem(last=False)
                        del self._counts[oldest]
                    else:
                        while candidates_left and eviction is None:
                            oldest = next(iter(self._dirty))
                            candidates_left -= 1
                            eviction = self._reserve_save(oldest, self._counts[oldest], now)
                            # Leave unavailable families in the map and give other families a turn under pressure.
                            self._dirty.move_to_end(oldest)
                        if eviction is None:
                            raise too_many('rate_limited', QUOTA_SAVE_RETRY)
                if entry is not None or len(self._counts) < self.max_entries:
                    if entry is None:
                        day, used = stored or (None, 0)
                        base = int(used or 0) if day == today else 0
                        entry = self._counts[key_id] = [today, base, base, now, now, None]
                        self._clean[key_id] = None
                    if entry[5] and (entry[1] - entry[2] >= self.batch or entry[1] + 1 >= quota):
                        wait = entry[5]
                    else:
                        refused = entry[1] >= quota
                        if not refused:
                            entry[1] += 1
                            self._clean.pop(key_id, None)
                            self._dirty[key_id] = None
                        lru = self._dirty if entry[1] > entry[2] else self._clean
                        lru.move_to_end(key_id)
                        due = (entry[1] - entry[2] >= self.batch or entry[1] >= quota or now - entry[3] >= QUOTA_SAVE_EVERY)
                        snapshot = self._reserve_save(key_id, entry, now) if due else None
                        break
            if wait is not None:
                started = time.monotonic()
                if wait_deadline is None:
                    wait_deadline = started + QUOTA_SAVE_WAIT
                remaining = wait_deadline - started
                if remaining <= 0 or not wait.wait(remaining):
                    raise too_many('rate_limited', QUOTA_SAVE_WAIT)
            else:
                self._write(*eviction)
        if snapshot:
            self._write(*snapshot)
        if refused:
            raise too_many('quota_exceeded', until_midnight(moment))
        return key_id, today

    def refund(self, key_id, day):
        """Give back one write counted by `charge` on `day` (fix1 of T-68, H12: a write that the redaction refused stores nothing). Nothing once the UTC day changed. A count
        already saved stays in the database (the save keeps the larger number): after a restart the family may count one refunded write per refund made since its last save."""
        with self._lock:
            entry = self._counts.get(key_id)
            if entry is None or entry[0] != day or entry[1] <= 0:
                return
            entry[1] -= 1
            entry[2] = min(entry[2], entry[1])
            if entry[1] == entry[2]:
                self._dirty.pop(key_id, None)
                self._clean[key_id] = None

    def flush(self, *, force=False):
        """Persist due counts, including those of idle keys. Shutdown makes one final attempt."""
        with self._lock:
            self._rollover(utc_day(self.wall()))
            keys = tuple(self._dirty)
        for key in keys:
            with self._lock:
                entry = self._counts.get(key)
                now = self.clock()
                due = entry and (force or entry[4] > entry[3] or entry[1] - entry[2] >= self.batch or now - entry[3] >= QUOTA_SAVE_EVERY)
                snapshot = self._reserve_save(key, entry, now, force=force) if due else None
            if snapshot:
                self._write(*snapshot)

    def close(self):
        self.flush(force=True)

    def used(self, key_id):
        with self._lock:
            entry = self._counts.get(key_id)
            return None if entry is None else entry[1]

    def size(self):
        with self._lock:
            return len(self._counts)


# ---- the limits of one key (CA-18, T-57; design.md §7) ----
# `api_keys.limits` is NULL (the global values) or an object with some of these names, each a whole number from 0 to its highest (0 switches that limit off for the key). Only
# `admin set-key-limits` writes it (`store_access.set_key_limits`, which refuses any other shape with 422 `invalid_key_limits`); there is no route of `/v1` and no control in the
# portal for it (a declared exception, decision 9.2). A value that is already in the database and is not of this shape (written by hand) is ignored: the key authenticates and
# gets the global values, and `key_limits_invalid` is logged with the id of the key, at most once every KEY_LIMITS_WARN_EVERY seconds per key.
KEY_LIMITS = {'rate_per_minute': 1_000_000, 'rate_burst': 1_000_000, 'write_quota_per_day': 2_147_483_647, 'streams_per_credential': 10_000}
KEY_LIMITS_WARN_EVERY = 300.0
REFUSAL_LOG_EVERY = 60.0


def check_key_limits(value):
    """None, or the limits of a key as a new dict of the closed shape; ValueError for anything else (an empty object too: «no limits of its own» is None)."""
    if value is None:
        return None
    if not isinstance(value, dict) or not value:
        raise ValueError('The limits of a key are an object with at least one of: ' + ', '.join(KEY_LIMITS))
    checked = {}
    for name, number in value.items():
        if name not in KEY_LIMITS:
            raise ValueError('Unknown limit of a key: use ' + ', '.join(KEY_LIMITS))
        if type(number) is not int or not 0 <= number <= KEY_LIMITS[name]:
            raise ValueError('%s must be a whole number between 0 and %d' % (name, KEY_LIMITS[name]))
        checked[name] = number
    return checked


# ---- the streams of activity (CA-19, T-58) ----
# Each open stream of `GET /v1/activity` holds a lease in memory that expires STREAM_LEASE seconds after it was taken: the 25 s a stream lasts at most (`activity.py`) and a margin.
# It is given back in the `finally` of the generator of the stream (`leased`) and when the response ends (`LeasedStreamingResponse`), also when the client cuts the connection; a
# lease that is lost anyway expires by itself. A credential holds at most `per_credential` leases (MEMORY_STREAMS_PER_CREDENTIAL, or `streams_per_credential` of its key), a user
# at most `per_user` with all its credentials (MEMORY_STREAMS_PER_USER) and the process at most `maximum` (MEMORY_STREAMS_MAX); above any of them, 429 `too_many_streams` with the
# seconds until the oldest lease that blocks expires. 0 switches a cap off. Every lease has the same lifetime, so the leases in order of taking are in order of expiry: expiring them
# costs the ones that expired.
STREAM_LEASE = 30.0


class Lease:
    """One slot of a stream; `release` gives it back, once (a second call does nothing)."""

    def __init__(self, owner=None, ident=None, expiry=None):
        self.owner, self.ident, self.expiry = owner, ident, expiry

    def remaining(self):
        return STREAM_LEASE if self.owner is None else max(0.0, self.expiry - self.owner.clock())

    def release(self):
        owner, ident, self.owner, self.ident = self.owner, self.ident, None, None
        if owner is not None:
            owner._release(ident)


class StreamLeases:
    def __init__(self, per_credential, maximum, *, per_user=0, clock=time.monotonic, lease=STREAM_LEASE):
        self.per_credential, self.maximum, self.per_user, self.lease = per_credential, maximum, per_user, lease
        self.clock = clock
        self._leases = OrderedDict()  # lease id -> ((credential, user), expiry), in order of taking
        self._count = {}  # credential or user -> leases held
        self._next = 0
        self._lock = threading.Lock()

    def _drop(self, ident):
        holders, _ = self._leases.pop(ident)
        for holder in holders:
            left = self._count[holder] - 1
            if left:
                self._count[holder] = left
            else:
                del self._count[holder]

    def _release(self, ident):
        with self._lock:
            if ident in self._leases:
                self._drop(ident)

    def open(self, credential, overrides=None, user=None):
        """A lease for one more stream of `credential`, which is of `user`, or 429 `too_many_streams`."""
        per_credential = overrides['streams_per_credential'] if overrides and 'streams_per_credential' in overrides else self.per_credential
        if not per_credential and not self.per_user and not self.maximum:
            return Lease()
        holders = (credential,) if user is None else (credential, ('user', user))
        with self._lock:
            now = self.clock()
            while self._leases:
                ident, (_, expiry) = next(iter(self._leases.items()))
                if expiry > now:
                    break
                self._drop(ident)
            full = next((holder for holder, cap in zip(holders, (per_credential, self.per_user)) if cap and self._count.get(holder, 0) >= cap), None)
            if full is not None:
                wait = next(expiry for owners, expiry in self._leases.values() if full in owners) - now
            elif self.maximum and len(self._leases) >= self.maximum:
                wait = next(iter(self._leases.values()))[1] - now
            else:
                self._next += 1
                expiry = now + self.lease
                self._leases[self._next] = (holders, expiry)
                for holder in holders:
                    self._count[holder] = self._count.get(holder, 0) + 1
                return Lease(self, self._next, expiry)
        raise too_many('too_many_streams', wait)

    def size(self):
        with self._lock:
            return len(self._leases)


async def leased(stream, lease):
    """The chunks of `stream`; the lease goes back when it ends, fails or is closed (the `finally` of the generator)."""
    try:
        async for chunk in stream:
            yield chunk
    finally:
        lease.release()
        close = getattr(stream, 'aclose', None)
        if close is not None:
            await close()


class LeasedStreamingResponse(StreamingResponse):
    """A streaming response that gives its lease back when it ends, whatever the way: the body ran out, it failed, the client went away (a disconnect that cancels it, or
    an `OSError` of the server's send) or the task was cancelled. It also closes its body, so the `finally` of a generator runs now and not when it is collected."""

    def __init__(self, content, lease, **options):
        super().__init__(content, **options)
        self.lease = lease

    async def __call__(self, scope, receive, send):
        deadline = asyncio.timeout(self.lease.remaining())
        try:
            async with deadline:
                await super().__call__(scope, receive, send)
        except TimeoutError:
            if not deadline.expired():
                raise
        finally:
            self.lease.release()
            close = getattr(self.body_iterator, 'aclose', None)
            if close is not None:
                try:
                    await close()
                except Exception as exc:  # a body that fails while closing must not hide why the response ended
                    log_failure('activity_stream_close_failed', exc, 'warning')


# ---- the requests with a large body (fix1 of T-68, H1) ----
# The redaction of a body runs in the thread of a sync route and holds the GIL, so with one process a few large bodies at once leave the other requests, the event loop and the
# health probes without CPU (T-68: 44 writes of 262,144 bytes kept a no-op route waiting 49.6 s). At most `slots` requests with a body of LARGE_BODY_BYTES or more run at once
# (MEMORY_LARGE_BODY_CONCURRENCY; 0 switches the gate off). One more waits on the event loop, without a thread of the pool, up to LARGE_BODY_WAIT seconds, and is then refused
# with 429 `rate_limited` and LARGE_BODY_RETRY seconds (the code a client already obeys).
# Fix2 of T-68 (J1): only a write takes a slot, and only once it is proven. The slot is taken where the request is charged, after the credential and the CSRF (`identity()` of
# app.py, `AuthenticatedMCP` of mcp.py), for a method that changes state (STATE_CHANGING) of an operation of class `write`, and it is held for the work of that request only and
# given back in a `finally`. A request without a credential, a read, a stream or a health probe never waits for it nor holds it, whatever the size of its body.
LARGE_BODY_BYTES = 32768
LARGE_BODY_WAIT = 1.0
LARGE_BODY_RETRY = 2
STATE_CHANGING = frozenset(('POST', 'PUT', 'PATCH', 'DELETE'))
# The codes of a write that the redaction refused (`privacy.py`, `store_ingest.py`, `store_documents.py`): nothing was stored, so its write goes back to the quota (`Limits.refund`).
# `invalid_capture_text` is raised by `privacy.py` only (a test keeps it so): the redaction could not scan the text. `invalid_agent_input` also answers bounds and shapes, so only
# the one the redaction raised (a secret in `work-state`, `team-work` or a corpus, `agent_store.refused`) carries the mark `redaction` and is given back (fix2 of T-68, J5).
REDACTION_REFUSALS = frozenset(('sensitive_source_requires_review', 'capture_tree_too_large', 'invalid_private_block', 'invalid_private_key_block', 'invalid_secret_assignment',
                                'invalid_capture_text', 'redaction_budget_exceeded'))


def redaction_refusal(error):
    """Whether a refusal (a `MemoryError`, or its code alone) is one of the redaction: a code of REDACTION_REFUSALS, or an error marked `redaction` where it was raised."""
    return getattr(error, 'code', error) in REDACTION_REFUSALS or getattr(error, 'redaction', False) is True


class LargeBodyGate:
    def __init__(self, slots, *, threshold=LARGE_BODY_BYTES, wait=LARGE_BODY_WAIT):
        self.slots, self.threshold, self.wait = slots, threshold, wait
        self._loop = self._semaphore = None

    def applies(self, method, kind, size):
        """Whether a request takes a slot: a method that changes state, of class `write`, with a body of `threshold` bytes or more, and the gate on."""
        return bool(self.slots) and method in STATE_CHANGING and kind == 'write' and size >= self.threshold

    async def acquire(self):
        """A slot (the callable that gives it back), or 429 `rate_limited` after LARGE_BODY_WAIT seconds. The semaphore belongs to the running loop (a test client runs one per client)."""
        loop = asyncio.get_running_loop()
        if self._loop is not loop:
            self._loop, self._semaphore = loop, asyncio.Semaphore(self.slots)
        semaphore = self._semaphore
        try:
            async with asyncio.timeout(self.wait):
                await semaphore.acquire()
        except TimeoutError:
            raise too_many('rate_limited', LARGE_BODY_RETRY) from None
        return semaphore.release


# ---- the reads of one user at once ----
# A read holds connections of the pool while the database answers, so slow reads of one user, whatever the number of its credentials, must not take the whole pool: at most `slots` reads
# of a user run at once (MEMORY_READS_PER_USER; 0 switches the gate off), and never more than what leaves one connection free if each is a search. One more waits its turn on the event
# loop, without a thread or a connection, up to READ_WAIT seconds; then it is 429 `rate_limited` with READ_RETRY seconds. A search keeps its turn while the provider of embeddings answers, so
# that wait is longer than the default of MEMORY_EMBED_QUERY_TIMEOUT (10 s), and it leaves room for the read itself in the 30 s that kairos-mcp waits. It is
# charged to the bucket before it waits, so the burst of a credential also bounds how many wait.
SEARCH_CONNECTIONS = 3  # the most that one search takes at once, and `Retrieval.search` holds it to that; any other read takes one
READ_WAIT = 12.0
READ_RETRY = 2


class UserReads:
    def __init__(self, slots, *, wait=READ_WAIT):
        self.slots, self.wait = slots, wait
        self._loop, self._users = None, {}  # user -> [semaphore, reads that hold it or wait for it]

    async def acquire(self, user):
        """A slot of `user` (the callable that gives it back), or 429 `rate_limited`. The semaphores belong to the running loop, as the one of `LargeBodyGate`."""
        loop = asyncio.get_running_loop()
        if self._loop is not loop:
            self._loop, self._users = loop, {}
        users = self._users
        entry = users.setdefault(user, [asyncio.Semaphore(self.slots), 0])
        entry[1] += 1

        def leave():
            entry[1] -= 1
            if not entry[1]:
                del users[user]
        try:
            async with asyncio.timeout(self.wait):
                await entry[0].acquire()
        except BaseException as exc:
            leave()
            if isinstance(exc, TimeoutError):
                raise too_many('rate_limited', READ_RETRY) from None
            raise

        def release():
            entry[0].release()
            leave()
        return release


class Limits:
    """The limits of one application (`create_app` makes one and keeps it in `app.state.limits`): `/v1` (`identity()`) and the internal MCP (`AuthenticatedMCP`) charge the same one,
    so a credential has a single bucket and a key a single quota for both."""

    def __init__(self, settings, *, clock=time.monotonic, save=None, wall=None):
        self.rate = RateLimiter(settings.rate_limit_per_minute, settings.rate_limit_burst, settings.rate_limit_identity_per_minute,
                                settings.rate_limit_identity_burst, clock=clock)
        self.quota = QuotaCounter(settings.write_quota_per_day, settings.write_quota_batch, save=save, wall=wall, clock=clock)
        self.streams = StreamLeases(settings.streams_per_credential, settings.streams_max, per_user=getattr(settings, 'streams_per_user', 0), clock=clock)
        self.reads = UserReads(min(getattr(settings, 'reads_per_user', 0), max(1, (getattr(settings, 'pool_max', 10) - 1) // SEARCH_CONNECTIONS)))
        self.write_block = getattr(settings, 'rate_limit_write_block_bytes', 0)
        self.large_bodies = LargeBodyGate(getattr(settings, 'large_body_concurrency', 0))
        self.clock = clock
        self._warned = OrderedDict()  # key id -> clock of its last `key_limits_invalid` (bounded like the buckets)
        self._warned_lock = threading.Lock()
        self._refusals = OrderedDict()  # (credential, code) -> clock of its last `limit_rejected` (bounded like the buckets)

    def refused(self, actor, kind, code):
        """The log line of a refusal (CA-21): the code, the class and the id of the key (of the user for a session), never a token; one per credential and code every
        REFUSAL_LOG_EVERY seconds, so that a client hammering a limit does not fill the log. The count is `/metrics` (`kairos_limit_rejections`), kept by the boundary."""
        name, now = ('key:' + str(actor['key_id']) if actor.get('key_id') else credential_of(actor), code), self.clock()  # per key, not per family: the log names the key
        with self._warned_lock:
            last = self._refusals.get(name)
            if last is not None and now - last < REFUSAL_LOG_EVERY:
                return
            self._refusals[name] = now
            self._refusals.move_to_end(name)
            while len(self._refusals) > MAX_BUCKETS:
                self._refusals.popitem(last=False)
        who = {'key_id': str(actor['key_id'])} if actor.get('key_id') else {'user_id': actor.get('id')}
        log_event('limit_rejected', 'info', code=code, kind=kind, **who)

    def open_stream(self, actor):
        """A lease for one activity stream of the actor, or 429 `too_many_streams`."""
        try:
            return self.streams.open(credential_of(actor), self.key_limits(actor), actor.get('id'))
        except MemoryError as exc:
            self.refused(actor, 'stream', exc.code)
            raise

    async def read_slot(self, actor, kind):
        """The slot of `UserReads` for a request of class `kind`, already charged: the callable that gives it back, which does nothing for what is not a read."""
        if kind != 'read' or not self.reads.slots:
            return lambda: None
        try:
            return await self.reads.acquire(actor.get('id'))
        except MemoryError as exc:
            self.refused(actor, kind, exc.code)
            raise

    def key_limits(self, actor):
        """The limits of the key of the request, or None (the global values): a session, a key without limits of its own, or one whose stored value is malformed (logged)."""
        value = actor.get('key_limits')
        if value is None or not actor.get('key_id'):
            return None
        try:
            return check_key_limits(value)
        except ValueError:
            key_id, now = str(actor['key_id']), self.clock()
            with self._warned_lock:
                last = self._warned.get(key_id)
                due = last is None or now - last >= KEY_LIMITS_WARN_EVERY
                if due:
                    self._warned[key_id] = now
                    self._warned.move_to_end(key_id)
                    while len(self._warned) > MAX_BUCKETS:
                        self._warned.popitem(last=False)
            if due:
                log_event('key_limits_invalid', 'warning', key_id=key_id)  # the id of the key only; the request goes on with the global values
            return None

    def cost(self, kind, size):
        """Tokens a request of class `kind` with a body of `size` bytes takes from the bucket: one, and for a write one more per whole MEMORY_RATE_LIMIT_WRITE_BLOCK_BYTES of
        body (fix1 of T-68, H1: the redaction of a write costs CPU in proportion to its body; a block of 0 charges one token for every request)."""
        if kind != 'write' or not self.write_block or not size:
            return 1
        return 1 + int(size) // self.write_block

    def admit(self, actor, kind, size=0):
        """Charge one request of class `kind` of an authenticated actor, whose body has `size` bytes: nothing for `exempt`, the bucket of `identity` for `identity`, the bucket
        of the work for the rest (`cost` tokens), and a write of a key to its daily quota. Returns what `refund` gives back (the family and the day of the quota charged), or
        None. May write the count of the quota (`QuotaCounter`): call it off the event loop."""
        if kind == 'exempt':
            return None
        overrides = self.key_limits(actor)
        try:
            self.rate.charge(credential_of(actor), 'identity' if kind == 'identity' else 'work', overrides, self.cost(kind, size))
            if kind == 'write' and actor.get('key_id'):
                stored = actor.get('key_quota') or {}
                return self.quota.charge(str(stored.get('root') or actor['key_id']), (stored.get('day'), stored.get('used') or 0), overrides)
        except MemoryError as exc:
            self.refused(actor, kind, exc.code)
            raise
        return None

    def refund(self, charged, refusal):
        """Give back the write of the quota that `admit` charged (`charged`) when the request ended in `refusal` (the `MemoryError`, or its code) and `redaction_refusal` says
        the redaction refused it: nothing was stored (fix1 of T-68, H12; fix2, J5). The token of the bucket is not given back: the work of the redaction was done."""
        if charged and redaction_refusal(refusal):
            self.quota.refund(*charged)

    def close(self):
        self.quota.close()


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


LOGIN = LoginLimit()  # the one of the process; `create_app` sets it from the settings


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
# The questions of `check_lookups`, kept under a key of the user.
USER_WAIT = (f"SELECT {_WAIT} AS wait FROM memory.login_attempts WHERE username=%(user)s "
             f"AND happened_at > {_CUTOFF} ORDER BY happened_at DESC OFFSET %(skip)s LIMIT 1")


def _wait(c, sql, **params):
    limit = LOGIN
    row = c.execute(sql, {**params, 'window': limit.window, 'skip': limit.max_failures - 1}).fetchone()
    return int(row['wait']) if row else None


def check_ip(c, client_ip):
    """429 `rate_limited` when the IP already has `max_failures` failures in the window."""
    wait = _wait(c, IP_WAIT, ip=client_ip)
    if wait is not None:
        raise too_many('rate_limited', wait)


def record_failure(c, name, client_ip):
    """One more failure of the IP (`ip_bucket`), under the `h1:` digest of a name."""
    c.execute('INSERT INTO memory.login_attempts(username,client_ip) VALUES(%s,%s)', (name, client_ip))


# ---- the routes without a credential (DC-15) ----
# class -> requests of an IP in any window of so many seconds. `client_document` is of everybody together (`oauth_clients.Clients`): each one is a request that this server sends out.
# `client_document_ip` is charged first, so that one IP does not spend the ones of everybody. `device_poll` is the question of a device to `/oauth/token`: several of them behind one address
# ask all the time, and must not stop the exchanges of the others.
IP_WINDOWS = {'google_start': (30, 60), 'register': (30, 3600), 'authorize': (30, 60), 'token': (60, 60), 'revoke': (60, 60), 'client_document': (30, 60), 'client_document_ip': (5, 60),
              'device_authorization': (30, 60), 'device_poll': (300, 60)}


class IpWindow:
    """At most IP_WINDOWS[kind] requests of an IP (`ip_bucket`) per class, in memory of the process like the buckets: 429 `rate_limited`. A refused request does not count.
    Above `max_entries` the IP that asked longest ago is forgotten."""

    def __init__(self, *, clock=time.monotonic, max_entries=MAX_BUCKETS):
        self.clock, self.max_entries = clock, max_entries
        self._lock, self._entries = threading.Lock(), OrderedDict()

    def charge(self, kind, client_ip):
        maximum, window = IP_WINDOWS[kind]
        key, now = (kind, ip_bucket(client_ip)), self.clock()
        with self._lock:
            times = [moment for moment in self._entries.pop(key, ()) if moment > now - window]
            wait = times[0] + window - now if len(times) >= maximum else None
            if wait is None:
                times.append(now)
            self._entries[key] = times
            if len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)
        if wait is not None:
            raise too_many('rate_limited', wait)


# `GET /v1/users/lookup` (T-16, CA-13): a session may ask this many times per window (the one of the login, `LOGIN.window`) whether an e-mail or a username exists. A miss counts like a hit:
# what the route gives is an oracle of existence, and what bounds it is the number of questions, not the number of answers. The count lives in `login_attempts` (it survives a restart and
# `admin prune` clears it with the rest) under a key of its own that no login name can have (`lookup_key`: longer than any username).
USER_LOOKUPS_PER_WINDOW = 30
LOOKUP_IP = 'lookup'  # the `client_ip` of those rows: not an address, so the limit by IP of the login never counts them


def lookup_key(user_id):
    return 'user-lookup:'.ljust(LOGIN_USERNAME_MAX_LENGTH, ':') + ':' + user_id


def check_lookups(c, user_id):
    """429 `rate_limited` (with the seconds until the oldest question leaves the window) when the user already asked `USER_LOOKUPS_PER_WINDOW` times in the window; otherwise this question is recorded.
    The caller holds the advisory lock of `lookup_key(user_id)`, so two questions at once see each other."""
    row = c.execute(USER_WAIT, {'user': lookup_key(user_id), 'window': LOGIN.window, 'skip': USER_LOOKUPS_PER_WINDOW - 1}).fetchone()
    if row:
        raise too_many('rate_limited', int(row['wait']))
    c.execute('INSERT INTO memory.login_attempts(username,client_ip) VALUES(%s,%s)', (lookup_key(user_id), LOOKUP_IP))


# `POST /v1/oauth/device/verify` (T-68, R18): this many wrong codes of a user in the window, whatever its session, and the next one is 429, also with a good code. Kept as the lookups above, but only
# the wrong ones. Its code is its own: with `rate_limited` the portal would stop altogether until the window ends.
WRONG_CODES, WRONG_CODES_WINDOW = 5, 900  # seconds; not to be configured
CODE_IP = 'device-code'


def code_key(user_id):
    return 'device-code:'.ljust(LOGIN_USERNAME_MAX_LENGTH, ':') + ':' + user_id


def check_device_codes(c, user_id):
    """429 `too_many_codes` when the user already wrote WRONG_CODES wrong codes in the window. The caller holds the advisory lock of `code_key(user_id)`, so guesses at once see each other."""
    row = c.execute(USER_WAIT, {'user': code_key(user_id), 'window': WRONG_CODES_WINDOW, 'skip': WRONG_CODES - 1}).fetchone()
    if row:
        raise too_many('too_many_codes', int(row['wait']))


def record_device_code(c, user_id):
    c.execute('INSERT INTO memory.login_attempts(username,client_ip) VALUES(%s,%s)', (code_key(user_id), CODE_IP))
