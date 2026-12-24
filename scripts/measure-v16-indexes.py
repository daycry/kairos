#!/usr/bin/env python3
"""Measure the index candidates of schema version 16 (identity-oauth DC-05, T-02): p95 of A1-A3 and CREATE INDEX time.

Starts ONE disposable PostgreSQL container `kairos-oauth-idx-<suffix>` (the `postgres-pgvector` target of server/memory_platform/Dockerfile, the
image memory-postgres uses; `--network=none`, no volumes, trust auth inside the container), applies schema.sql, seeds synthetic data (one big
project plus 20 small ones) and, for each candidate, measures the p95 of its queries without the index, builds it (timed) and measures again.
It refuses any name that is not `kairos-oauth-idx-*` and never touches `knowledge-graphs-*` containers, volumes or networks. The container is
always removed, also on failure. Prints one JSON document with the decision per candidate.

    python scripts/measure-v16-indexes.py [--memories 1000000 --jobs 2000000 --sessions 200000 --events N --span-days 730] [--reps 30] [--suffix abc123] [--image TAG] [--keep-image]

A repeated `--suffix` is refused while its container or image still exists. The queries mirror DC-11 (A1 from jobs, memories and events; A2 recent and since; A3 filters);
the counts of /v1/overview and the activity per agent are informative (CA-67), they do not decide. The rows are spread over --span-days and the seed ends in VACUUM ANALYZE.

Entry rule: every query of the candidate goes from > 50 ms to < 10 ms p95 AND the index builds in <= 60 s. Seed with defaults needs several GB of disk
and a long time (GIN indexes of memory_items are maintained while seeding): run it on a quiet host.
"""
import argparse
import json
import math
import os
import re
import secrets
import subprocess
import sys
import time
from pathlib import Path

os.environ.setdefault('NoDefaultCurrentDirectoryInExePath', '1')  # the programs this script starts are looked for only in the PATH

ROOT = Path(__file__).resolve().parent.parent
PREFIX = 'kairos-oauth-idx-'
IMAGE_REPO = 'kairos-oauth-idx'
OVER_MS, UNDER_MS, BUILD_MAX_S = 50.0, 10.0, 60.0
PROJECT = 'big'
SMALL_PROJECTS = 20

# name -> SQL. All against the big project; `memory.` is the schema of schema.sql. They mirror what the portal and the API of DC-11 will run (A1 overview,
# A2 `order=recent` + `since=`, A3 `validation_status=` / `state=`): `since` is 30 days back, the page size is 50, ties break on the id like the v2 cursor.
SINCE = "now() - interval '30 days'"
LIVE = "NOT deleted AND superseded_by IS NULL"
QUERIES = {
    # A1: oldest pending job (decision query) and the counts of /v1/overview (informative, see INFORMATIVE).
    'A1_oldest_pending': f"SELECT min(created_at) FROM memory.jobs WHERE project_id='{PROJECT}' AND state='pending'",
    'A1_jobs_by_state': f"SELECT state, count(*), min(created_at) FROM memory.jobs WHERE project_id='{PROJECT}' GROUP BY state",
    'A1_validation_counts': f"SELECT coalesce(payload->>'validation_status', 'observed') AS status, count(*) FROM memory.memory_items WHERE project_id='{PROJECT}' AND {LIVE} GROUP BY 1",
    # A1: what happened since `since`, per agent. DC-11 reads it from `events`, which already has memory_events_activity (project_id, created_at, id).
    'A1_activity_since_by_agent': f"SELECT body->>'agent_id' AS agent, count(*) FROM memory.events WHERE project_id='{PROJECT}' AND created_at >= {SINCE} GROUP BY 1",
    # A2: `order=recent`, with and without `since=`.
    'A2_notes_recent': f"SELECT id, occurred_at FROM memory.memory_items WHERE project_id='{PROJECT}' AND {LIVE} ORDER BY occurred_at DESC, id DESC LIMIT 50",
    'A2_notes_since': f"SELECT id, occurred_at FROM memory.memory_items WHERE project_id='{PROJECT}' AND {LIVE} AND occurred_at >= {SINCE} ORDER BY occurred_at DESC, id DESC LIMIT 50",
    'A2_sessions_recent': f"SELECT id, started_at FROM memory.sessions WHERE project_id='{PROJECT}' ORDER BY started_at DESC, id DESC LIMIT 50",
    'A2_sessions_since': f"SELECT id, started_at FROM memory.sessions WHERE project_id='{PROJECT}' AND started_at >= {SINCE} ORDER BY started_at DESC, id DESC LIMIT 50",
    'A2_jobs_recent': f"SELECT id, created_at FROM memory.jobs WHERE project_id='{PROJECT}' ORDER BY created_at DESC, id DESC LIMIT 50",
    'A2_jobs_since': f"SELECT id, created_at FROM memory.jobs WHERE project_id='{PROJECT}' AND created_at >= {SINCE} ORDER BY created_at DESC, id DESC LIMIT 50",
    # A3: server-side filters over the recent order.
    'A3_notes_by_validation': f"SELECT id, occurred_at FROM memory.memory_items WHERE project_id='{PROJECT}' AND {LIVE} AND payload->>'validation_status'='validated' ORDER BY occurred_at DESC, id DESC LIMIT 50",
    'A3_jobs_by_state': f"SELECT id, created_at FROM memory.jobs WHERE project_id='{PROJECT}' AND state='pending' ORDER BY created_at DESC, id DESC LIMIT 50",
    # DC-12: the one query of the map by superseded ids.
    'MAP_supersedes': f"SELECT id, superseded_by FROM memory.memory_items WHERE project_id='{PROJECT}' AND superseded_by = ANY(ARRAY(SELECT 'm' || g FROM generate_series(21, 2001, 20) g))",
}
# name -> (index name, CREATE INDEX statement, the DECISION queries DC-05 assigns to it)
CANDIDATES = {
    'memory_items_superseded': ('kairos_oauth_idx_superseded', 'CREATE INDEX kairos_oauth_idx_superseded ON memory.memory_items (project_id, superseded_by) WHERE superseded_by IS NOT NULL', ('MAP_supersedes',)),
    'memory_items_recent_at': ('kairos_oauth_idx_notes_at', 'CREATE INDEX kairos_oauth_idx_notes_at ON memory.memory_items (project_id, occurred_at, id) WHERE NOT deleted AND superseded_by IS NULL', ('A2_notes_recent', 'A2_notes_since', 'A3_notes_by_validation')),
    'sessions_started_at': ('kairos_oauth_idx_sessions_at', 'CREATE INDEX kairos_oauth_idx_sessions_at ON memory.sessions (project_id, started_at, id)', ('A2_sessions_recent', 'A2_sessions_since')),
    'jobs_created_at': ('kairos_oauth_idx_jobs_at', 'CREATE INDEX kairos_oauth_idx_jobs_at ON memory.jobs (project_id, created_at, id)', ('A2_jobs_recent', 'A2_jobs_since')),
    'jobs_state_created_at': ('kairos_oauth_idx_jobs_state', 'CREATE INDEX kairos_oauth_idx_jobs_state ON memory.jobs (project_id, state, created_at, id)', ('A1_oldest_pending', 'A3_jobs_by_state')),
}
# Informative queries (CA-67 asks for their cost, they do not decide): name -> (best candidate or None, note when there is none).
INFORMATIVE = {
    'A1_jobs_by_state': ('jobs_state_created_at', None),
    'A1_validation_counts': (None, 'no candidate in DC-05 covers it: it counts every live memory of the project grouped by a payload field'),
    'A1_activity_since_by_agent': (None, 'read from events, served by the existing memory_events_activity (project_id, created_at, id): the baseline already includes it'),
}
SEED_NOTE = 'one event per memory, rows spread evenly over --span-days; VACUUM ANALYZE after seeding'


def p95(samples):
    """Nearest-rank 95th percentile."""
    if not samples:
        raise ValueError('p95 of no samples')
    ordered = sorted(samples)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


def execution_times(output):
    return [float(m) for m in re.findall(r'Execution Time: ([0-9.]+) ms', output)]


def decide(baseline, with_index, build_seconds):
    """`baseline` and `with_index`: query -> p95 ms. Enters only if EVERY query drops from > 50 ms to < 10 ms and the build takes <= 60 s."""
    reasons = []
    if not baseline:
        reasons.append('no queries measured')
    for q in baseline:
        before, after = baseline[q], with_index.get(q)
        if not before > OVER_MS:
            reasons.append(f'{q}: p95 without index {before:.1f} ms is not over {OVER_MS:.0f} ms')
        if after is None or not after < UNDER_MS:
            reasons.append(f'{q}: p95 with index {"missing" if after is None else format(after, ".1f") + " ms"} is not under {UNDER_MS:.0f} ms')
    if not build_seconds <= BUILD_MAX_S:
        reasons.append(f'CREATE INDEX took {build_seconds:.1f} s, over {BUILD_MAX_S:.0f} s')
    return {'enters': not reasons, 'reasons': reasons}


def resource_name(suffix):
    if not re.fullmatch(r'[a-z0-9]{1,24}', suffix or ''):
        raise ValueError(f'unsafe suffix {suffix!r}: use 1-24 chars of [a-z0-9]')
    return PREFIX + suffix


def assert_own(name):
    if not isinstance(name, str) or name.startswith('knowledge-graphs') or not re.fullmatch(re.escape(PREFIX) + r'[a-z0-9]{1,24}', name):
        raise ValueError(f'refusing to touch {name!r}: only {PREFIX}* disposable resources')
    return name


def docker(*args, **kw):
    return subprocess.run(['docker', *args], capture_output=True, text=True, **kw)


def remove_container(name):
    assert_own(name)
    docker('rm', '-f', '-v', name)
    listed = docker('ps', '-a', '--format', '{{.Names}}').stdout.split()
    if name in listed:
        raise RuntimeError(f'container {name} is still present after removal')


def remove_image(tag):
    if not tag.startswith(IMAGE_REPO + ':'):
        raise ValueError(f'refusing to remove image {tag!r}: only {IMAGE_REPO}:* images built here')
    r = docker('rmi', tag)
    if r.returncode:
        raise RuntimeError(f'image {tag} was not removed: {r.stderr.strip()[-300:]}')


def in_use(name, tag, check_image):
    """What of this run is already on the host: a repeated `--suffix` would otherwise delete the container or the image of another run."""
    found = []
    if name in docker('ps', '-a', '--format', '{{.Names}}').stdout.split():
        found.append(f'container {name}')
    if check_image and docker('image', 'inspect', tag).returncode == 0:
        found.append(f'image {tag}')
    return found


def build_image(tag):
    b = subprocess.run(['docker', 'build', '-f', 'server/memory_platform/Dockerfile', '--target', 'postgres-pgvector', '-t', tag, '.'],
                       cwd=ROOT, stdout=sys.stderr, stderr=sys.stderr)
    if b.returncode:
        raise RuntimeError('docker build failed')


def wait_ready(name, seconds=90):
    deadline = time.time() + seconds
    while time.time() < deadline:
        # 127.0.0.1: the temporary server of the image entrypoint listens on the socket only, so this waits for the final one.
        if docker('exec', name, 'pg_isready', '-h', '127.0.0.1', '-U', 'memory', '-d', 'agent_memory').returncode == 0:
            return
        time.sleep(1)
    raise RuntimeError(f'{name} did not become ready in {seconds} s')


def start_server(name, image):
    assert_own(name)
    c = docker('run', '-d', '--name', name, '--network=none', '--security-opt', 'no-new-privileges:true', '--shm-size=256m',
               '-e', 'POSTGRES_DB=agent_memory', '-e', 'POSTGRES_USER=memory', '-e', 'POSTGRES_HOST_AUTH_METHOD=trust', image)
    if c.returncode:
        raise RuntimeError(f'docker run failed: {c.stderr.strip()[-300:]}')
    wait_ready(name)


def psql(name, sql, check=True):
    assert_own(name)
    c = docker('exec', '-i', name, 'psql', '-U', 'memory', '-d', 'agent_memory', '-v', 'ON_ERROR_STOP=1', '-X', '-q', '-f', '-', input=sql)
    if check and c.returncode:
        raise RuntimeError(f'psql failed: {c.stderr.strip()[-500:]}')
    return c.stdout


def seed_sql(memories, jobs, sessions, events=None, span_days=730):
    """Synthetic rows only. The big project gets the requested counts, each of the 20 small ones a thousandth (at least 1); the rows of every project are spread
    evenly over the last `span_days` days, so the density is what a real project has (1 M memories over two years is one every ~63 s), not a burst.
    One event per memory by default (`events` overrides it): the portal reads the activity since a date from there."""
    events = memories if events is None else events
    span = int(span_days)
    if span < 1:
        raise ValueError('span_days must be at least 1')

    def rows(total):
        return f"(SELECT '{PROJECT}' AS pid, {int(total)} AS n UNION ALL SELECT 'small-' || g, {max(1, int(total) // 1000)} FROM generate_series(1, {SMALL_PROJECTS}) g) p"

    def ago(n_col='p.n'):
        return f"now() - (i::float8 / {n_col}) * {span} * interval '1 day'"
    return f"""
INSERT INTO memory.projects(id, title) SELECT '{PROJECT}', 'big' UNION ALL SELECT 'small-' || g, 'small ' || g FROM generate_series(1, {SMALL_PROJECTS}) g;
INSERT INTO memory.sessions(project_id, id, agent_id, started_at, ended_at)
  SELECT p.pid, 's' || i, 'agent', {ago()}, NULL FROM {rows(sessions)}, LATERAL generate_series(1, p.n) i;
INSERT INTO memory.memory_items(project_id, id, version, canonical_hash, event_type, payload, session_id, agent_id, occurred_at, deleted, superseded_by, search_vector)
  SELECT p.pid, 'm' || i, 1, 'h' || i, CASE WHEN i % 10 = 0 THEN 'correction' ELSE 'note' END,
         jsonb_build_object('title', 't' || i, 'validation_status', CASE WHEN i % 3 = 0 THEN 'validated' ELSE 'pending' END),
         's' || (i % 1000 + 1), 'agent', {ago()}, i % 50 = 0, CASE WHEN i % 20 = 0 THEN 'm' || (i + 1) END,
         to_tsvector('simple', 't' || i)
  FROM {rows(memories)}, LATERAL generate_series(1, p.n) i;
INSERT INTO memory.jobs(id, project_id, item_id, version, canonical_hash, resource_type, destination, operation, state, created_at)
  SELECT 'j-' || p.pid || '-' || i, p.pid, 'm' || i, 1, 'h' || i, 'resource', 'destination', 'upsert',
         CASE WHEN i % 10 = 0 THEN 'pending' WHEN i % 40 = 1 THEN 'failed' WHEN i % 100 = 2 THEN 'running' ELSE 'succeeded' END,
         {ago()}
  FROM {rows(jobs)}, LATERAL generate_series(1, p.n) i;
INSERT INTO memory.events(id, project_id, canonical_hash, body, receipt, created_at)
  SELECT 'e-' || p.pid || '-' || i, p.pid, 'h' || i,
         jsonb_build_object('event_type', 'note', 'item_id', 'm' || i, 'version', 1, 'agent_id', 'agent-' || (i % 5)), '{{}}'::jsonb, {ago()}
  FROM {rows(events)}, LATERAL generate_series(1, p.n) i;
"""


def measure_query(name, sql, reps, warmup=3):
    script = ''.join(f'EXPLAIN (ANALYZE, COSTS OFF) {sql};\n' for _ in range(warmup + reps))
    times = execution_times(psql(name, script))
    if len(times) != warmup + reps:
        raise RuntimeError(f'expected {warmup + reps} timings, got {len(times)}')
    return times[warmup:]


def measure_all(name, queries, reps):
    return {q: p95(measure_query(name, QUERIES[q], reps)) for q in queries}


def run(args):
    name = resource_name(args.suffix)
    tag = args.image or f'{IMAGE_REPO}:{args.suffix}'
    busy = in_use(name, tag, check_image=not args.image)
    if busy:
        raise RuntimeError(f'refusing to run: {" and ".join(busy)} already exist; pick another --suffix (nothing was touched)')
    built = False
    report = {'container': name, 'image': tag, 'sizes': {'memories': args.memories, 'jobs': args.jobs, 'sessions': args.sessions, 'events': args.events if args.events is not None else args.memories},
              'span_days': args.span_days, 'seed': SEED_NOTE, 'reps': args.reps,
              'thresholds': {'over_ms': OVER_MS, 'under_ms': UNDER_MS, 'build_max_seconds': BUILD_MAX_S}, 'candidates': {}, 'informative': {}}
    try:
        if not args.image:
            build_image(tag)
            built = True
        start_server(name, tag)
        psql(name, 'BEGIN;\n' + (ROOT / 'server/memory_platform/schema.sql').read_text(encoding='utf-8') + '\nCOMMIT;\n')
        psql(name, seed_sql(args.memories, args.jobs, args.sessions, args.events, args.span_days))
        psql(name, 'VACUUM ANALYZE;\n')  # visibility map and statistics as a live database would have them (separate call: VACUUM cannot run in a transaction)
        baseline = measure_all(name, list(QUERIES), args.reps)
        report['baseline_p95_ms'] = {q: round(v, 2) for q, v in baseline.items()}
        for q, (best, note) in INFORMATIVE.items():
            report['informative'][q] = {'baseline_p95_ms': round(baseline[q], 2), 'best_candidate': best, 'with_candidate_p95_ms': None,
                                        'note': note or 'informative: CA-67 asks for its cost, it does not decide an index'}
        for cand, (index, ddl, queries) in CANDIDATES.items():
            print(f'candidate {cand}', file=sys.stderr)
            t0 = time.perf_counter()
            psql(name, "SET maintenance_work_mem='256MB'; SET max_parallel_maintenance_workers=0;\n" + ddl + ';\n')
            build_seconds = time.perf_counter() - t0
            extra = [q for q, (best, _) in INFORMATIVE.items() if best == cand]
            try:
                psql(name, 'ANALYZE;\n')
                after = measure_all(name, [*queries, *extra], args.reps)
            finally:
                psql(name, f'DROP INDEX IF EXISTS memory.{index};\n', check=False)
            for q in extra:
                report['informative'][q]['with_candidate_p95_ms'] = round(after[q], 2)
            after = {q: after[q] for q in queries}
            decision = decide({q: baseline[q] for q in queries}, after, build_seconds)
            report['candidates'][cand] = {'ddl': ddl, 'build_seconds': round(build_seconds, 2), 'baseline_p95_ms': {q: round(baseline[q], 2) for q in queries},
                                          'with_index_p95_ms': {q: round(v, 2) for q, v in after.items()}, **decision}
    finally:
        try:
            remove_container(name)
        finally:
            if built and not args.keep_image:
                remove_image(tag)
    return report


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--memories', type=int, default=1_000_000)
    ap.add_argument('--jobs', type=int, default=2_000_000)
    ap.add_argument('--sessions', type=int, default=200_000)
    ap.add_argument('--events', type=int, default=None, help='events of the big project; default: as many as memories')
    ap.add_argument('--span-days', type=int, default=730, help='the rows are spread evenly over this many days back from now (default two years)')
    ap.add_argument('--reps', type=int, default=30)
    ap.add_argument('--suffix', default=None, help='container suffix, [a-z0-9]{1,24}; default random')
    ap.add_argument('--image', default=None, help='use an existing postgres+pgvector image instead of building one (never removed)')
    ap.add_argument('--keep-image', action='store_true')
    args = ap.parse_args(argv)
    if args.span_days < 1:
        ap.error('--span-days must be at least 1')
    args.suffix = args.suffix if args.suffix is not None else secrets.token_hex(4)
    return args


def main(argv=None):
    print(json.dumps(run(parse_args(argv)), indent=2))


if __name__ == '__main__':
    main()
