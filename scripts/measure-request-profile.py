#!/usr/bin/env python3
"""Measure four workloads against one disposable Kairos deployment, using API access logs."""
import argparse
from collections import Counter, deque
from datetime import datetime, timezone
from hashlib import sha256
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

os.environ.setdefault('NoDefaultCurrentDirectoryInExePath', '1')  # the programs this script starts are looked for only in the PATH


ROOT = Path(__file__).resolve().parents[1]
PROJECT = 'kairos-acc-m'
READ_WRITE = ['publish', 'read', 'validate', 'write']  # the level `read_write`: a token carries exactly the permissions of one
DATA_PROJECT = 'profile'
BASE = '/v1/projects/' + DATA_PROJECT
IDENTITY = '/v1/auth/me'
RATE, BURST = 160, 60
IDENTITY_RATE, IDENTITY_BURST = 12, 12
WRITES = {'/v1/events', '/v1/projects/{project_id}/documents', '/v1/projects/{project_id}/corpora',
          '/v1/projects/{project_id}/corpora/{name:path}/rebuild'}
spec = importlib.util.spec_from_file_location('access_rehearsal', ROOT / 'scripts/rehearse-access-control.py')
access = importlib.util.module_from_spec(spec)
spec.loader.exec_module(access)
deployment = access.deployment
RehearsalError = access.RehearsalError


def peak(timestamps, seconds):
    window = deque()
    maximum = 0
    for timestamp in sorted(timestamps):
        while window and timestamp - window[0] >= seconds:
            window.popleft()
        window.append(timestamp)
        maximum = max(maximum, len(window))
    return maximum


def simulate_bucket(timestamps, *, per_minute, burst):
    """Replay request timestamps against a full token bucket."""
    tokens = minimum = float(burst)
    limited = 0
    previous = None
    for timestamp in sorted(timestamps):
        if previous is not None:
            tokens = min(burst, tokens + (timestamp - previous) * per_minute / 60)
        previous = timestamp
        if tokens < 1:
            limited += 1
        else:
            tokens -= 1
        minimum = min(minimum, tokens)
    return {'rate_limited': limited, 'minimum_tokens': round(minimum, 3)}


def measure(action, read_log, period, *, now, repeats=1, clock_uncertainty=lambda: 0):
    started = now()
    tolerance = clock_uncertainty()
    evidence = action() or {}
    ended = now()
    rows = []
    for line in read_log(started - tolerance).splitlines():
        _, separator, payload = line.partition('{')
        if not separator:
            continue
        try:
            row = json.loads(separator + payload)
        except ValueError:
            continue
        if row.get('event') != 'http_request' or not row['route'].startswith('/v1/'):
            continue
        timestamp = datetime.fromisoformat(row['ts']).timestamp()
        if started - tolerance <= timestamp <= ended + tolerance:
            rows.append((timestamp, row))
    if not rows:
        raise RehearsalError('The scenario produced no API access records')
    writes = sum(row['method'] == 'POST' and row['route'] in WRITES and 200 <= row['status'] < 300
                 for _, row in rows)
    streams = sum(row['route'] == '/v1/activity' and row['status'] == 200 for _, row in rows)
    duration = max(ended - started, 0.001)
    if 'probe_cycle_seconds' in evidence:
        period += evidence['probe_cycle_seconds']

    def rates(timestamps, rate, burst, copies=1):
        times = sorted(timestamps)
        replay = [timestamp + index * duration for index in range(copies) for timestamp in times]
        return {'requests': len(times), 'timestamps': times, 'peak_per_minute': peak(times, 60),
                'bucket': {'per_minute': rate, 'burst': burst, 'scenarios': copies,
                           **simulate_bucket(replay, per_minute=rate, burst=burst)},
                'peak_per_second': peak(timestamps, 1),
                'mean_per_minute': round(60 * len(timestamps) / duration, 3)}

    return {**rates([ts for ts, row in rows if row['route'] != IDENTITY], RATE, BURST, repeats),
            'identity': rates([ts for ts, row in rows if row['route'] == IDENTITY], IDENTITY_RATE, IDENTITY_BURST, repeats),
            'seconds': round(duration, 3), 'extrapolation_period_seconds': round(period, 3),
            'writes': writes, 'writes_per_day': math.ceil(writes * 86400 / period),
            'open_streams': streams,
            'routes': dict(Counter(f"{row['method']} {row['route']} {row['status']}" for _, row in rows)),
            **evidence}


class Profile(access.AccessRehearsal):
    def __init__(self, args, *, rehearsal=None):
        if rehearsal is None:
            if args.project_name != PROJECT or not args.embed_stub:
                raise RehearsalError(f'Use --project-name {PROJECT} --embed-stub')
            self.root, self.project = ROOT, PROJECT
            self.private = ROOT / '.private' / f'rehearsal-{PROJECT}'
            self.work = None
            self.run_command = self.subprocess_run
            self.names, self.steps = [], []
            self.report = {'project': PROJECT, 'steps': self.steps, 'scenarios': {}}
        else:
            super().__init__(args, root=rehearsal.root, run=rehearsal.run_command, portal=rehearsal.portal_factory)
            self.work, self.web_origin, self.web_port = rehearsal.work, rehearsal.web_origin, rehearsal.web_port
            self.steps, self.report = rehearsal.steps, rehearsal.report
            self.web = self.portal_factory(self.web_origin)
        self.key_ids = []
        self.sleep, self.clock = time.sleep, time.monotonic
        self._server_clock_offset = None
        self._server_clock_uncertainty = 0

    def cleanup(self):
        problems = []
        try:
            for key_id in self.key_ids:
                try:
                    self.web.request('/v1/keys/' + key_id, method='DELETE')
                except Exception as error:
                    problems.append(f'key revocation failed ({type(error).__name__})')
            try:
                # Compose owns these resources. Use the same files that created them.
                if all((self.private / name).is_file() for name in ('memory-platform.env', 'compose.override.yml')):
                    self.compose_run('down', '--volumes', '--remove-orphans', timeout=180, check=False)
                for reference in self.image_references():
                    self.run(['docker', 'image', 'rm', reference], check=False)
                remaining = self.remaining()
                if remaining:
                    problems.extend(remaining)
                elif self.private.is_dir() and self.private.resolve() == self.private:
                    shutil.rmtree(self.private)
            except Exception as error:
                problems.append(f'Docker cleanup stopped ({type(error).__name__})')
        finally:
            if self.work:
                try:
                    shutil.rmtree(self.work)
                except OSError as error:
                    problems.append(f'temporary directory cleanup failed ({type(error).__name__})')
        return 'incomplete: ' + ', '.join(problems) if problems else 'complete'

    def rehearse(self):
        if self.private.resolve() != self.private or self.private.exists() or self.remaining():
            raise RehearsalError('The measurement requires an unused project')
        self.step('preflight')
        self.api_port, self.web_port = self.select_ports()
        self.report['ports'] = {'api': self.api_port, 'web': self.web_port}
        self.check_subnet()
        self.web_origin = f'http://127.0.0.1:{self.web_port}'
        self.web = access.Portal(self.web_origin)
        if not shutil.which('node'):
            raise RehearsalError('Node.js is required for the real Kairos client')
        reserved = False
        try:
            with deployment.ignoring_signals():
                self.private.mkdir(parents=True, exist_ok=False)
                reserved = True
                self.work = Path(tempfile.mkdtemp(prefix='kairos-request-profile-')).resolve()
            self.step('deploy')
            self.deploy()
            failures = self.measure_scenarios()
        finally:
            if reserved:
                try:
                    with deployment.ignoring_signals():
                        self.report['cleanup'] = self.cleanup()
                except BaseException as error:
                    self.report['cleanup'] = f'incomplete: cleanup stopped ({type(error).__name__})'
        if failures:
            raise RehearsalError('One or more scenarios failed')
        if self.report['cleanup'] != 'complete':
            raise RehearsalError(self.report['cleanup'])
        return self.report

    def measure_scenarios(self):
        self.step('profile_fixtures' if getattr(self, 'stage', None) in ('b', 'all') else 'fixtures')
        self.fixtures()
        failures = self.report['scenario_failures'] = {}
        scenarios = self.report['scenarios'] = {}
        for name, scenario, period in (
            ('hooks', self.hooks, 300),
            ('reindex', self.reindex, 86400),
            ('memory_probe', self.probe, 300),
            ('publication', self.publish, 86400),
        ):
            self.step(name)
            try:
                scenarios[name] = measure(scenario, self.read_log, period, now=self.server_time,
                                          clock_uncertainty=lambda: self._server_clock_uncertainty,
                                          repeats=3 if name == 'publication' else 1)
            except Exception as error:
                failures[name] = str(error) if isinstance(error, RehearsalError) else type(error).__name__
        return failures

    def server_time(self):
        if self._server_clock_offset is None:
            samples = []
            for _ in range(3):
                sent = self.clock()
                output = self.compose_run('exec', '-T', 'memory-api', 'python', '-c', 'import time; print(time.time())')
                received = self.clock()
                half_rtt = (received - sent) / 2
                samples.append((half_rtt, float(output.strip()) - (sent + half_rtt)))
            self._server_clock_uncertainty, self._server_clock_offset = min(samples, key=lambda sample: sample[0])
        return self.clock() + self._server_clock_offset

    def read_log(self, started):
        since = datetime.fromtimestamp(started - 1, timezone.utc).isoformat()
        return self.compose_run('logs', '--no-color', '--since', since, 'memory-api')

    def fixtures(self):
        self.sign_in(self.web)
        self.web.request('/v1/projects', {'id': DATA_PROJECT, 'title': 'Request profile'})
        self.web.request(BASE + '/policy', {'capture_mode': 'full', 'temporal_projection': False}, method='PUT')
        self.keys = {}
        self.key_files = {}
        self.key_ids = []
        for name in ('hooks', 'reindex', 'publication'):
            key_record = self.web.request('/v1/keys', {'name': name, 'project_ids': [DATA_PROJECT], 'scopes': READ_WRITE, 'ttl_days': 90})
            self.key_ids.append(key_record['id'])
            token = key_record['token']
            self.keys[name] = token
            key = self.work / f'{name}.key'
            with os.fdopen(os.open(key, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w') as stream:
                stream.write(token + '\n')
            self.key_files[name] = key
        probe = self.probe_provision()
        if probe.get('key') == 'created':
            self.key_ids.append(probe['key_id'])

    def client_command(self, command, *args):
        return ['node', str(self.root / 'client/bin/kairos.mjs'), command, '--root', str(self.work / 'client'), *args]

    def client(self, command, *args, data=None, check=True):
        completed = subprocess.run(self.client_command(command, *args), cwd=self.root, input=data or '',
                                   capture_output=True, encoding='utf-8', timeout=30)
        if check and (completed.returncode or completed.stderr.strip()):
            diagnostic = re.findall(r'kairos: ([a-z_]+)', completed.stderr)
            raise RehearsalError(f'Client {command} failed ({completed.returncode}, {diagnostic})')
        return completed

    def hooks(self):
        consumer = self.work / 'client'
        consumer.mkdir()
        self.client('install', '--client', 'claude', '--url', self.web_origin,
                    '--project', DATA_PROJECT, '--key-file', str(self.key_files['hooks']),
                    '--state-dir', str(self.work / 'state'), '--capture', 'full', '--context', 'auto', '--yes')
        events = [('SessionStart', {}), ('UserPromptSubmit', {'prompt': 'How should I measure fencing?'})]
        events += [('PostToolUse', {'tool_name': 'Bash', 'tool_input': {'command': 'git status'},
                                   'tool_response': {'exit_code': 0}}) for _ in range(6)]
        events += [('Stop', {}), ('SessionEnd', {})]
        diagnostics = Counter()
        daemon_log = self.work / 'dispatcher.log'
        with daemon_log.open('wb') as errors:
            daemon = subprocess.Popen(self.client_command('daemon'), cwd=self.root, stdout=subprocess.DEVNULL,
                                      stderr=errors)
        def read_status():
            if daemon.poll() is not None:
                raise RehearsalError('The fixture dispatcher exited during the hook session')
            result = self.client('status', check=False)
            if result.returncode == 0:
                return json.loads(result.stdout)
            diagnostics.update(re.findall(r'kairos: ([a-z_]+)', result.stderr))
            return None

        try:
            self.wait_for('client dispatcher', read_status, 15, 0.2)
            session = str(uuid4())
            for count, (event, fields) in enumerate(events, 1):
                identity = str(uuid4())
                data = {'cwd': str(consumer), 'session_id': session, 'event_id': identity, 'tool_use_id': identity, **fields}
                for _ in range(3):
                    hook = self.client('hook', '--runtime', 'claude', '--event', event, data=json.dumps(data), check=False)
                    diagnostics.update(re.findall(r'kairos: ([a-z_]+)', hook.stderr))
                    if self.wait_for('dispatcher status', read_status, 12, 0.3)['records'] == count:
                        break
                else:
                    raise RehearsalError(f'The dispatcher did not admit hook {count} ({event})')

            def receipts_complete():
                status = read_status()
                return status and status['phases']['complete'] == len(events)

            # The dispatcher delivers on its own timer, as it does for a normal session.
            self.wait_for('hook capture receipts', receipts_complete, 70, 0.4)
        finally:
            daemon.terminate()
            try:
                daemon.wait(timeout=10)
            except subprocess.TimeoutExpired:
                daemon.kill()
                daemon.wait()
            diagnostics.update(re.findall(r'kairos: ([a-z_]+)', daemon_log.read_text(encoding='utf-8', errors='replace')))
            self.report['hook_diagnostics'] = dict(diagnostics)
        return {'hooks': len(events)}

    def reindex(self):
        token = self.keys['reindex']
        created = self.web.request(BASE + '/corpora', {'name': 'request-profile', 'limit': 100}, bearer=token)
        self.web.request('/v1/events', {'event_id': str(uuid4()), 'item_id': str(uuid4()), 'project_id': DATA_PROJECT,
                        'agent_id': 'request-profile', 'session_id': 'reindex', 'event_type': 'note', 'version': 1,
                        'occurred_at': datetime.now(timezone.utc).isoformat(),
                        'payload': {'title': 'New reference', 'content': 'One source for the rebuilt index.',
                                    'source': {'uri': 'fixture://reindex'}}}, bearer=token)
        rebuilt = self.web.request(BASE + '/corpora/request-profile/rebuild',
                                   {'force': True, 'expected_version': created['version']}, bearer=token)
        if rebuilt['version'] <= created['version']:
            raise RehearsalError('The persisted corpus index did not advance')
        return {'corpus_version': rebuilt['version']}

    def probe(self):
        code, result, _ = self.probe_run('profile-probe', 90)
        if code or result.get('status') != 'probe_ok':
            raise RehearsalError(f'Memory probe failed ({code}, {result.get("stage")}, {result.get("code")})')
        return {'probe_cycle_seconds': result['total_seconds']}

    def publish(self):
        bridge = deployment.CliBridge(self.root, self.web_origin, self.key_files['publication'])
        try:
            bridge.send('initialize', {'protocolVersion': '2025-03-26', 'capabilities': {},
                                       'clientInfo': {'name': 'request-profile', 'version': '1'}})
            bridge.send('notifications/initialized', notification=True)
            bridge.send('tools/list')
            bridge.tool('projects', {})
            bridge.tool('capture_policy', {'project_id': DATA_PROJECT})
            bridge.tool('document_manifest', {'project_id': DATA_PROJECT})
            for index in range(10):
                title = f'Approved synthetic document {index + 1}'
                content = f'# {title}\n\nUse a fencing token before publishing a version.\n'
                document = {'document_id': str(uuid4()), 'version': 1, 'title': title, 'content': content,
                            'source': {'uri': f'file://docs/knowledge/approved/document-{index + 1}.md',
                                       'sha256': sha256(content.encode()).hexdigest()},
                            'validation': {'status': 'validated', 'evidence': ['Synthetic Curator decision'],
                                           'validated_by': 'fixture-curator'}}
                bridge.tool('publish_document', {'project_id': DATA_PROJECT, 'document': document})
                def indexed():
                    receipt = bridge.tool('document_status', {'project_id': DATA_PROJECT, 'document_id': document['document_id']})
                    if receipt['source_sha256'] != document['source']['sha256'] or receipt['version'] != 1:
                        raise RehearsalError('The indexed document differs from the approved fixture')
                    return all(job['state'] == 'succeeded' for job in receipt['jobs'])

                self.wait_for('published document indexing', indexed, 45, 0.3)
            manifest = bridge.tool('document_manifest', {'project_id': DATA_PROJECT})
            if len(manifest['items']) != 10:
                raise RehearsalError('The manifest does not confirm the ten published documents')
        finally:
            bridge.close()
        return {'documents': 10}


def measure_deployed(rehearsal):
    """Measure the four workloads on the caller's deployment; return the failed scenarios."""
    args = argparse.Namespace(stage=rehearsal.stage, project_name=rehearsal.project, embed_stub=True)
    return Profile(args, rehearsal=rehearsal).measure_scenarios()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-name', required=True, choices=[PROJECT])
    parser.add_argument('--embed-stub', required=True, action='store_true')
    profile = Profile(parser.parse_args(argv))
    try:
        profile.apply()
    except (Exception, KeyboardInterrupt, SystemExit) as error:
        detail = str(error) if isinstance(error, RehearsalError) else type(error).__name__
        print(f'measurement_failed: {detail}', file=sys.stderr)
        print(json.dumps(profile.report, sort_keys=True))
        return 1
    print(json.dumps(profile.report, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
