"""Structure of .github/workflows/ci.yml, checked as text so the test needs no YAML library (CA-01)."""
import ast
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from threading import Thread
import unittest
import zipfile
from unittest import mock

WORKFLOW = Path(__file__).resolve().parents[2] / '.github' / 'workflows' / 'ci.yml'


def read():
    return WORKFLOW.read_text(encoding='utf-8')


def triggers(text):
    """Keys of the top-level `on:` block."""
    match = re.search(r'^on:\s*\n((?:[ \t]+.*\n|\s*\n)+)', text, re.M)
    return set(re.findall(r'^  ([a-z_]+):', match.group(1), re.M)) if match else set()


def jobs(text):
    """Mapping job id -> its block of text under `jobs:`."""
    match = re.search(r'^jobs:\s*\n((?:[ \t]+.*\n|\s*\n)+)', text, re.M)
    body = match.group(1) if match else ''
    parts = re.split(r'^  ([A-Za-z0-9_-]+):\s*$', body, flags=re.M)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts) - 1, 2)}


PUBLISHING = (r'docker\s+(?:buildx\s+)?push\b', r'\b(?:npm|yarn|pnpm)\s+publish\b', r'\bpush:\s*true\b', r'--push\b',
              r'\bgh\s+release\b', r'\btwine\s+upload\b')
DEPLOYED = r'knowledge-graphs[-_]'
# Evasions of the gate: weakening a failure into a pass, or reaching the runner host (all matched without regard to case).
WEAKENING = {'|| true': r'\|\|\s*true\b'}
HOST_ACCESS = {'--privileged': r'--privileged\b', 'docker.sock': r'docker\.sock', '--cap-add': r'--cap-add\b', '--pid=host': r'--pid(?:=|\s+)host\b'}
# Inside a run: script, an exit code swallowed (`|| :`, `|| exit 0`, `set +e`).
SWALLOWED_IN_RUN = {'|| : in run:': r'\|\|\s*:', '|| exit 0 in run:': r'\|\|\s*exit\s+0\b', '|| true in run:': r'\|\|\s*true\b',
                    'set +e in run:': r'\bset\s+\+e\b', 'set +o errexit in run:': r'\bset\s+\+o\s+errexit\b'}
# `${{ github.* }}` and `${{ inputs.* }}` in a run: script are shell injection (head_ref, titles, branch names): hand them over through `env:`
# and read the variable. Whitelist of exact expressions (lower case, trimmed) allowed there; none is needed today.
RUN_EXPRESSIONS_ALLOWED = ()


def run_blocks(text):
    """Bodies of every `run:` (inline or block scalar)."""
    blocks = []
    lines = text.splitlines()
    for number, line in enumerate(lines):
        match = re.match(r'^(\s*)(?:- )?run:\s*(.*)$', line)
        if not match:
            continue
        indent, rest = len(match.group(1)), match.group(2)
        if rest and not rest.startswith(('|', '>')):
            blocks.append(rest)
            continue
        body = []
        for following in lines[number + 1:]:
            if following.strip() and len(following) - len(following.lstrip()) <= indent + 1:
                break
            body.append(following)
        blocks.append('\n'.join(body))
    return blocks


def permission_violations(text):
    """`permissions:` may only grant `contents: read`, at workflow level or in a job, and `pull-requests: read` (the job `once` of `ci.yml` asks for the request of a branch)."""
    found = []
    lines = text.splitlines()
    for number, line in enumerate(lines):
        match = re.match(r'^(\s*)permissions:\s*(.*)$', line)
        if not match:
            continue
        indent, inline = len(match.group(1)), match.group(2).strip()
        if inline:
            found.append('permissions: ' + inline)
            continue
        for following in lines[number + 1:]:
            if not following.strip():
                continue
            if len(following) - len(following.lstrip()) <= indent:
                break
            if following.strip() not in ('contents: read', 'pull-requests: read'):
                found.append('permissions: ' + following.strip())
    return found


def disabled_or_forced(text):
    """`if:` that is false in any form and `continue-on-error` with anything but a literal false (workflow, job or step)."""
    found = []
    for value in re.findall(r'(?mi)^\s*(?:- )?if:[ \t]*(.*)$', text):
        if 'if: ' + value.strip() == ONCE_CONDITION:
            continue
        if re.search(r'(?<![\w.])false(?![\w.])', value, re.I) or re.search(r'!\s*true\b', value, re.I):
            found.append('if: ' + value.strip())
    for value in re.findall(r'(?mi)^\s*(?:- )?continue-on-error:[ \t]*(.*)$', text):
        if clean_value(value).lower() != 'false':
            found.append('continue-on-error: ' + value.strip())
    return found


def hygiene_violations(text):
    """What a workflow text does that CA-02/CA-30 forbid: foreign secrets, publishing, deployed-installation resources,
    wider token permissions, event data in scripts, host access and failures turned into passes."""
    found = []
    for name in re.findall(r'\bsecrets\.([A-Za-z0-9_]+)', text, re.I):
        if name.upper() != 'GITHUB_TOKEN':
            found.append('secret ' + name)
    if re.search(r'\bsecrets\s*\[', text, re.I):
        found.append('secret by index')
    if re.search(r'\bsecrets:\s*inherit\b', text, re.I):
        found.append('secrets: inherit')
    if re.search(r'\btoJSON\(\s*secrets\s*\)', text, re.I):
        found.append('toJSON(secrets)')
    for pattern in PUBLISHING:
        if re.search(pattern, text, re.I):
            found.append('publishing: ' + pattern)
    if re.search(DEPLOYED, text, re.I):
        found.append('deployed installation resource')
    found.extend(permission_violations(text))
    for body in run_blocks(text):
        for expression in re.findall(r'\$\{\{(.*?)\}\}', body, re.S):
            if re.search(r'\b(?:github|inputs)\b', expression, re.I) and expression.strip().lower() not in RUN_EXPRESSIONS_ALLOWED:
                found.append('github/inputs expression inside run: ' + expression.strip())
        for label, pattern in SWALLOWED_IN_RUN.items():
            if re.search(pattern, body, re.I):
                found.append(label)
    for label, pattern in {**HOST_ACCESS, **WEAKENING}.items():
        if re.search(pattern, text, re.I):
            found.append(label)
    found.extend(disabled_or_forced(text))
    return found


class WorkflowStructureTests(unittest.TestCase):
    def setUp(self):
        self.text = read()
        self.jobs = jobs(self.text)

    def test_triggers_are_pull_request_manual_and_pushes_to_branches_other_than_main(self):
        self.assertEqual(triggers(self.text), {'pull_request', 'push', 'workflow_dispatch'})
        push = re.search(r'^  push:\s*\n((?:    .*\n)+)', self.text, re.M).group(1)
        self.assertRegex(push, r'branches-ignore:\s*\n\s*- main\s*$')
        self.assertNotIn('branches:', push)

    def test_server_job_builds_the_test_target_on_linux(self):
        self.assertIn('server', self.jobs)
        block = self.jobs['server']
        self.assertRegex(block, r'runs-on:\s*ubuntu-latest')
        self.assertIn('docker build --target test -f server/memory_platform/Dockerfile', block)

    def test_every_job_of_the_suite_waits_for_the_answer_of_once(self):
        """K-16: with an open pull request, the push run does nothing else; no job escapes it, and none has another condition."""
        self.assertEqual(list(self.jobs)[0], 'once')
        self.assertNotRegex(self.jobs['once'], r'(?m)^    (?:needs|if):')
        for name, block in self.jobs.items():
            if name != 'once':
                with self.subTest(job=name):
                    self.assertEqual(re.findall(r'(?m)^    (?:needs|if): .*$', block), ['    needs: once', '    ' + ONCE_CONDITION])

    def test_the_suite_is_never_replayed_from_an_imported_cache(self):
        # Observed in CI (run 43202142933): with --cache-from the last RUN of the test stage was CACHED even with
        # --no-cache-filter, so the suite did not run. The test image is built from the Dockerfile on a clean runner.
        for forbidden in ('actions/cache@', '--cache-from', '--cache-to', 'type=local'):
            self.assertNotIn(forbidden, self.text)
        self.assertNotIn('build-push-action', self.text)


class AuxiliaryJobsTests(unittest.TestCase):
    def setUp(self):
        self.text = read()
        self.jobs = jobs(self.text)

    def test_every_job_is_on_linux_with_an_explicit_timeout(self):
        for name, block in self.jobs.items():
            with self.subTest(job=name):
                self.assertRegex(block, r'runs-on:\s*ubuntu-latest')
                self.assertRegex(block, r'timeout-minutes:\s*\d+')

    def test_retrieval_eval_job_builds_the_offline_gate_target(self):
        self.assertIn('retrieval-eval', self.jobs)
        block = self.jobs['retrieval-eval']
        self.assertIn('docker build --target retrieval-eval -f server/memory_platform/Dockerfile', block)
        self.assertNotIn('MEMORY_LLM', block)  # simulated provider only: no model, no external service
        # The gate really ran and passed: its report line is read back from the build log.
        self.assertIn('RETRIEVAL_EVAL_RESULT', block)
        self.assertIn('"passed": true', block)

    def test_retrieval_eval_job_demands_the_abstention_measurement(self):
        # C-05 (CA-28): the line read back from the build log must carry the abstention measurement, and no abstention may keep its items.
        block = self.jobs['retrieval-eval']
        for text in ('"abstention": {', 'correct_abstention', 'false_abstention', '"abstained_with_items": 0'):
            self.assertIn(text, block)

    def test_the_retrieval_eval_check_fails_without_the_abstention_measurement_or_with_a_red_gate(self):
        if BASH is None:
            self.skipTest('bash not found: the behavioural check of the retrieval-eval step runs in CI')
        self.assertEqual(eval_step_problems(read()), [])

    def test_every_mutant_of_the_retrieval_eval_step_is_detected(self):
        # T-90: the step is protected by running its own script over synthetic reports, so weakening it must make one of the cases misbehave.
        if BASH is None:
            self.skipTest('bash not found: the behavioural check of the retrieval-eval step runs in CI')
        original = read()
        for name, mutate in EVAL_MUTANTS:
            with self.subTest(mutant=name):
                block = jobs(original)['retrieval-eval']  # the mutation only touches this job: `server` has steps that look alike
                mutant = original.replace(block, mutate(block), 1)
                self.assertNotEqual(mutant, original, 'the mutation changed nothing')
                self.assertTrue(eval_step_problems(mutant), 'mutant survived: ' + name)

    def test_web_job_runs_typecheck_test_build_and_the_web_image_test_target(self):
        self.assertIn('web', self.jobs)
        block = self.jobs['web']
        self.assertIn('working-directory: web', block)
        for command in ('npm ci', 'npm run typecheck', 'npm test', 'npm run build'):
            self.assertIn(command, block)
        self.assertIn('docker build --target test -f web/Dockerfile', block)


class McpJobTests(unittest.TestCase):
    """T-36: kairos-mcp has its own job: the image without a database driver is built and its tests run inside it."""

    def setUp(self):
        self.jobs = jobs(read())

    def test_mcp_job_builds_the_component_image_and_runs_its_tests(self):
        self.assertIn('mcp', self.jobs)
        block = self.jobs['mcp']
        self.assertIn('docker build -f mcp/Dockerfile -t kairos-mcp:ci mcp/', block)
        self.assertIn('python -m unittest discover -s tests', block)
        self.assertRegex(block, r'runs-on:\s*ubuntu-latest')

    def test_mcp_job_proves_the_image_has_no_database_driver(self):
        block = self.jobs['mcp']
        self.assertIn('pip list', block)
        self.assertIn('psycopg', block)

    def test_mcp_job_needs_no_service_secret_or_network_beyond_the_build(self):
        block = self.jobs['mcp']
        for forbidden in ('docker compose', 'curl ', 'MEMORY_DSN', 'MEMORY_TEST_DSN', 'memory_platform'):
            self.assertNotIn(forbidden, block)


class ComponentTests(unittest.TestCase):
    """CA-24 (C-06): each component has its image or Dockerfile and the command the CI runs for its tests."""
    ROOT = WORKFLOW.parents[2]
    COMPONENTS = {
        'server': ('server/memory_platform/Dockerfile', 'server', 'docker build --target test -f server/memory_platform/Dockerfile'),
        'mcp': ('mcp/Dockerfile', 'mcp', 'docker run --rm kairos-mcp:ci python -m unittest discover -s tests'),
        'web': ('web/Dockerfile', 'web', 'docker build --target test -f web/Dockerfile'),
    }

    def test_every_component_has_a_dockerfile_and_its_test_command_in_the_ci(self):
        job_blocks = jobs(read())
        for component, (dockerfile, job, command) in self.COMPONENTS.items():
            with self.subTest(component=component):
                self.assertTrue((self.ROOT / dockerfile).is_file(), dockerfile)
                self.assertIn(command, job_blocks[job])

    def test_the_old_locations_are_gone(self):
        for old in ('memory_platform', 'packages/kairos-cli'):
            with self.subTest(path=old):
                self.assertFalse((self.ROOT / old).exists(), old)

    # What reads or runs something of `client/`, the folder at the root. A dictionary key, a variable, a module or an address with that name is not one.
    EARLIER_CLIENT = re.compile(rb"""
        kairos\.mjs
        | (?<![\w/.-]) (?:(?:\.\.?|\$\w+|\$\{\w+\}|\$\{\{[^}\n]*\}\})/)* client/ (?!server\b)       # client/lib, ../client/lib, $ROOT/client/lib
        | (?<![\w/.-]) (?<!from\ ['"]) (?<!import\ ['"]) (?:\.\.?/)+ client (?![\w.-])             # ./client, ../client
        | (?:\b(?:cd|pushd) | \b(?:COPY|ADD)(?:\ --\S+)* | \b(?:context|working-directory):         # cd client, COPY client, context: client
           | --(?:prefix|workspace|cwd|directory)\b | (?<!\S)-[Cs] | \bdocker\ (?:buildx\ )?build\b[^\n]*)
          [\ =]+ ['"]? client (?![\w.:,()-])
        | / \ ? ['"] client (?:/[^'"\n]*)? ['"]                                                  # ROOT / 'client'
        | (?: \bpath\. | (?<![\w.'"\])]) ) (?:join|resolve) \( [^\n]*? ['"] client ['"]           # path.join(root, 'client'); ' '.join([...]) is not a path
        | \b (?:Path|joinpath) \( [^()\n]*? ['"] client ['"]
    """, re.VERBOSE)

    def test_the_guard_of_the_earlier_client_sees_each_way_to_use_it(self):
        for use in ('node client/bin/kairos.mjs', "import x from '../client/lib/files.mjs';", "import x from '../../client/lib/files.mjs';", 'python -m unittest discover -s client',
                    'docker build ./client', 'docker build -t kairos-cli:ci client', 'docker build -f client/Dockerfile.test .', 'COPY client/ /app/client/', 'COPY --chown=node:node client /app/client',
                    'ADD client /app', 'run: cd client && node --test', 'cd "client"', 'cd ../client', 'npm --prefix client test', 'npm --prefix=client test', 'npm ci --prefix ./client', 'git -C client log',
                    'context: ./client', 'context: client', 'working-directory: client', 'working-directory: ./client', "hashFiles('client/package.json')", 'cat "$ROOT/client/package.json"',
                    'cat "${ROOT}/client/package.json"', 'path: ${{ github.workspace }}/client/artifacts', "path.join(root, 'client', 'lib')", "join(root, 'client')", "resolve(dirname(here), '..', 'client')",
                    "os.path.join(ROOT, 'client', 'lib')", "ROOT / 'client' / 'package.json'", 'ROOT/"client"', "ROOT / 'client/lib/files.mjs'", "Path('client')", "ROOT.joinpath('client', 'lib')",
                    "new URL('../client/lib/', import.meta.url)"):
            with self.subTest(use=use):
                self.assertRegex(use.encode(), self.EARLIER_CLIENT)

    def test_the_guard_of_the_earlier_client_leaves_other_clients_alone(self):
        for other in ("'https://api.example.com/client/v4/accounts/'", "'https://app.example.com/client.json'", '"types": ["vite/client"]', 'from fastapi.testclient import TestClient', 'from . import egress, client',
                      "scope['client']", "{'client': ('127.0.0.1', 1)}", "patch.object(egress, 'client', stub)", "('client', 'import socket')", "' '.join(['client', 'server'])", "', '.join(('client',))",
                      "import { send } from './client'", "import { send } from './client.ts'", 'the client/server contract', 'COPY mcp/kairos_mcp/client.py /app/', 'docker build -t client:ci mcp/',
                      'context: client.context', 'python scripts/memory-client.py', 'cd client-tools', 'mcp/kairos_mcp/client.py', 'the client reads it'):
            with self.subTest(other=other):
                self.assertNotRegex(other.encode(), self.EARLIER_CLIENT)

    def test_the_earlier_client_is_only_its_move_note(self):
        """T-97: `client/` moved to daycry/kairos-mem. Nothing here runs or reads its code."""
        tracked = subprocess.run(['git', '-C', str(self.ROOT), 'ls-files', '-z', '--', 'client', 'scripts', 'server', 'mcp', 'web', 'packaging', '.github', '*.yml', '*.yaml', '*Dockerfile*'],
                                 capture_output=True, check=True).stdout.decode('utf-8').split('\0')
        present = {name for name in tracked if name and (self.ROOT / name).is_file()}
        self.assertEqual({name for name in present if name.startswith('client/')}, {'client/README.md', 'client/README.es.md'})
        self.assertNotIn('client', jobs(read()))
        # This file, and the one that compares the install command of the move note with the portal: it reads the two README and nothing else.
        readers = {'scripts/tests/test_ci_workflow.py', 'scripts/tests/test_recommended_kairos_mem.py'}
        others = sorted(name for name in present if not name.startswith('client/') and name not in readers)
        self.assertGreater(len(others), 100, 'the walk sees them')
        used = [name for name in others if any(self.EARLIER_CLIENT.search(line) for line in (self.ROOT / name).read_bytes().split(b'\n') if b'client' in line or b'kairos.mjs' in line)]
        self.assertEqual(used, [])


class PipeFailureTests(unittest.TestCase):
    """A piped build must fail the step: GitHub's default `bash -e` has no pipefail, so `docker build | tee` would stay green."""

    def test_default_shell_is_bash_with_pipefail(self):
        self.assertRegex(read(), r'(?m)^defaults:\s*\n  run:\s*\n    shell: bash\s*$')

    def test_every_step_that_pipes_a_build_sets_pipefail_explicitly(self):
        steps = re.split(r'(?m)^      - (?=name:|uses:)', read())
        piped = [step for step in steps if re.search(r'\|\s*tee\b', step)]
        self.assertTrue(piped)
        for step in piped:
            with self.subTest(step=step.splitlines()[0]):
                self.assertIn('set -euo pipefail', step)


class ContractsJobTests(unittest.TestCase):
    def setUp(self):
        self.jobs = jobs(read())

    def test_contracts_job_checks_additivity_and_the_exported_files(self):
        self.assertIn('contracts', self.jobs)
        block = self.jobs['contracts']
        self.assertIn('python -m unittest memory_platform.tests.test_contract_additive', block)
        self.assertIn('python scripts/export-contracts.py', block)
        # The committed contracts are CRLF and were written by Python 3.13 (docstring indentation): same interpreter, CR ignored.
        self.assertIn('git diff --ignore-cr-at-eol --exit-code -- docs/contracts', block)
        self.assertRegex(block, r"python-version:\s*'?3\.13")

    def test_contracts_job_fails_on_untracked_or_deleted_contract_files(self):
        # `git diff` does not see a new, untracked contract or a deleted one: the step also reads `git status` for `??` and `D`.
        block = self.jobs['contracts']
        self.assertIn('--untracked-files=all', block)
        self.assertRegex(block, r'git status --porcelain[^\n]*-- docs/contracts')
        self.assertIn("grep -E '^(\\?\\?|.D|D.)'", block)

    def test_the_initiative_base_step_names_the_base_it_really_compares_with(self):
        block = self.jobs['contracts']
        self.assertNotIn('initiative base', block)
        self.assertIn('server/memory_platform/tests/contracts_base', block)  # T-26 reassigns this base

    def test_contracts_job_needs_no_service_or_network_beyond_dependencies(self):
        block = self.jobs['contracts']
        for forbidden in ('docker compose', 'curl ', 'MEMORY_DSN', 'MEMORY_TEST_DSN'):
            self.assertNotIn(forbidden, block)


# The only condition that a job of the suite may have. Without a status function, GitHub adds `success()` and a failure of `once` would skip the suite.
ONCE_CONDITION = "if: ${{ !cancelled() && needs.once.outputs.run != 'false' }}"
GATE_STEP = 'The suite really ran and nothing was skipped'
MIN_FLOOR = 3635  # the suite with the kairos-mcp chain tests, the review corrections and the C-07 tests and the initiative 3 phase 1 tests (T-01 began at 483, 639 when kairos-mcp started, 727 with the chain tests, 743 after phase 5, 756 with the MCP legacy and route tests, 759 with the phase 7 version tests, 764 with the phase 8 rehearsal tests, 801 with the fault-injection harness and the limit, schema and lease tests of initiative 3 phase 1, 806 with the corrections of its review, 852 with the database-down worker tests of initiative 3 phase 2, 870 with the corrections of its review, 884 with the corrections of its second review, 917 with the queue-index and table-pruning tests of phase 3, 925 with the corrections of its review, 984 with the pool, plazo and fault tests of phase 4, 1006 with the half-open connection, classification and readiness tests of its review, 1038 with the permission-cache, transaction-walk and phase 4 debt tests of phase 5, 1048 with the lock-wait race tests of its review, 1054 with the closing corrections of the phase 5 review, 1122 with the manifest, encryption, retention and restore-verification tests of phase 6, 1145 with the corrections of the phase 6 review, 1154 with the corrections of its second review, 1184 with the external-copy cycle, failure, service and prune-race tests of phase 7, 1195 with the encrypted-only, metric, remote-manifest and prune-race tests of the corrections of its review, 1201 with the refused-start metric, local-retention event, prune-race and checked-descriptor upload tests of the closing of milestone A, 1203 with the start-validation metric and connection-guard tests of the review corrections, 1228 with the compose limits, healthcheck, heartbeat and backup-egress tests of milestone B phase 9, 1236 with the heartbeat-deadline, cpus, memory-api and key-scan tests of its review corrections, 1241 with the claim-to-renewal heartbeat and renewal-retry tests of its second correction, 1360 with the deployment lock, image tag, rollback, lost-lease and rehearsal tests of phase 10 and the corrections of its review, 1408 with the round-trip probe tests of phase 11, 1442 with the corrections of its review, 1460 with the corrections of its second review, 1477 with the queue-age, probe-loop, memory-probe service and documentation tests of phase 12, 1494 with the corrections of its review, 1511 with the abstention tests of phase 13, 1519 with the corrections of its review, 1547 with the abstention gate, calibration and documentation tests of phase 14, 1553 with the corrections of its review, 1557 with the probe-abstention and operator-service recreation tests of the milestone review, 1562 with the tests that keep the Compose files of the recreated operator services, 1568 with the tests of the manual command, the rehearsal override, one-off containers, the project filter and control characters, 1569 with the rehearsal override in the manual command, 1570 with the release-section test of the changelogs, 1578 with the resolver-guard, delegation and metrics tests of access-control phase 1, 1581 with the corrections of its first review, 1583 with those of its second, 1585 with those of its third, 1586 with those of its fourth, 1589 with those of its fifth and sixth, 1590 with those of its seventh, 1591 with that of its eighth, 1595 with those of its ninth, 1596 with that of its tenth, 1600 with those of its eleventh, 1601 with that of its twelfth, 1649 with the schema 13, password cost, login gate, password change and set-password tests of access-control phase 2 and the corrections of its closing, 1673 with the corrections of its first review: password-change limit, session opened under a lock, create-user order, set-password --revoke-keys, production cost and exact schema catalog, 1686 with the corrections of its second review: key created during set-password --revoke-keys, bounded count of password changes, single retry of a login that finds the hash replaced, one reader of the secret file and the 409 of a username taken just before the insert, 1687 with the correction of its third review: a secret file that starts with a UTF-8 byte order mark is password_file_invalid, 1728 with the user disabling, grants replacement, session list and closing, and access route table tests of its phase 3, 1745 with the corrections of its first review: user creation and disabling that lock the delegate and the caller, password change checked under the lock, only live sessions closed, the sessions of another user for the global administrator and 403 before 422, 1771 with the key expiry, last use, rotation, revocation matrix and credential-end race tests of its phase 4, 1783 with the corrections of its phase 4 review, 1786 with those of its second attempt, 1825 with the login failure limits, client IP and proxy tests of access-control phase 5, 1839 with its first review fixes, 1852 with its second, 1869 with its third (password-change reservations, Teredo, and portal deployment checks), 1879 with milestone A T-32 fix1, 1881 with the fix1b rollback compatibility tests, 1894 with the fix2 account queues, key permissions and rollback tests, 1902 with the fix3 account-waiter cap, queue wake-ups and expiring-key order tests, then 1903 with the T-33 OpenAPI error response test, and 1912 with the phase 7 secret-directory and Compose surface tests and 1915 with the T-37 redaction cost and compatibility tests, and 1925 with the phase 7 fix1 privacy and secret-directory regressions, and to 1929 with the phase 7 fix1b privacy boundary and deployment secret tests, then 1940 with the T-42 fix2 privacy, corpus, and secret-directory regressions, and 1945 with the T-42 fix3 authorization and privacy budget tests, then 1949 with the phase 8 shared redaction, log, entropy, and request-budget tests, then 1957 with the T-48 fix1 privacy regression tests, then 1964 with the T-48 fix2 regressions, then 1975 with the T-48 fix3 regressions, then 1989 with the phase 9 redaction route, log and capture tests, then 2003 with the T-53 fix1 regressions, and 2012 with the T-53 fix2 regressions, then 2019 with the T-53 fix3 regressions and 2026 with the T-53 fix4 regressions, then 2034 with the T-53 fix5 regressions and 2037 with the T-53 fix6 regressions, then 2039 with the T-53 fix7 regressions, then 2042 with the T-53 fix8 regressions, then 2108 with the phase 10 limit tests, then 2139 with the T-53 post redaction regressions and the T-60 fix1 regressions, then 2153 with the T-60 fix2 rate, quota and stream regressions, then 2156 with the T-60 fix3 daily quota regressions, then 2159 with the T-63 limit message and MCP chain tests, then 2175 with the access-control phase 13 capability and authorization tests, then 2177 with the T-77 fix1 stale access-route test and the T-71 portal e2e fixture corpus-answer test, then 2180 with the phase 13 review fixes and 2212 with milestone B corrections and the portal, identity, quota inheritance and version checks, then 2236 with the milestone C closing reviews and the T-101 finding-to-test matrix, then 2440 with identity-oauth phases 1 to 4, then 2501 with phase 5 and the observation state tests of T-108, then 2528 with phase 7 contracts, kairos-it and the service credential, then 2502 because T-43 removed the passwords and the tests that only checked them, and 2518 with the T-42 fix1 and T-44), then 3456 with the queue, the archiving and the portal page of memory-learning (T-11 and T-12, 3516 with the trash of T-13 and the fixes of its two reviews, then 3520 with the titles of Diagnóstico (T-14), then 3527 with the closed list of the session journal (T-17), then 3593 with the search and the lanes of the worker (search-and-worker)); raise it when the suite grows, never lower it unless what the tests checked is gone
GOOD = 'MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "passed": true, "skipped": 0, "tests": %d}' % MIN_FLOOR


def find_bash():
    """bash for the behavioural check; on Windows prefer Git for Windows (the WSL launcher in System32 is not a usable bash here)."""
    candidates = []
    if sys.platform == 'win32':
        for root in (os.environ.get('ProgramFiles'), os.environ.get('ProgramFiles(x86)'), os.environ.get('LOCALAPPDATA')):
            if root:
                candidates += [Path(root) / 'Git' / 'bin' / 'bash.exe', Path(root) / 'Programs' / 'Git' / 'bin' / 'bash.exe']
    found = [str(c) for c in candidates if c.is_file()]
    which = shutil.which('bash')
    if which and 'system32' not in which.lower():
        found.append(which)
    return found[0] if found else None


BASH = find_bash()


def clean_value(raw):
    raw = raw.strip()
    if raw[:1] in ('"', "'"):
        end = raw.find(raw[0], 1)
        return raw[1:end] if end > 0 else raw[1:]
    return re.sub(r'\s+#.*$', '', raw).strip()


def env_dict(lines, indent):
    """Entries of the `env:` mapping that sits at exactly `indent` spaces (workflow 0, job 4, step 8)."""
    found = {}
    for number, line in enumerate(lines):
        if not re.match(r'^ {%d}env:\s*(?:#.*)?$' % indent, line):
            continue
        for following in lines[number + 1:]:
            if not following.strip() or following.lstrip().startswith('#'):
                continue
            if len(following) - len(following.lstrip()) <= indent:
                break
            match = re.match(r'^\s+([A-Za-z_][A-Za-z0-9_]*):\s*(.*?)\s*$', following)
            if match:
                found[match.group(1)] = clean_value(match.group(2))
    return found


def gate_parts(text):
    """(job block, step lines, run script) of the gate step, or None when the step is missing."""
    for block in jobs(text).values():
        match = re.search(r'(?ms)^      - name: ' + re.escape(GATE_STEP) + r'\s*\n(.*?)(?=^      - |\Z)', block)
        if not match:
            continue
        step = match.group(1).splitlines()
        script = None
        for number, line in enumerate(step):
            run = re.match(r'^        run:\s*(.*)$', line)
            if not run:
                continue
            if run.group(1) and not run.group(1).startswith(('|', '>')):
                script = run.group(1)
                break
            body = []
            for following in step[number + 1:]:
                if following.strip() and len(following) - len(following.lstrip()) < 10:
                    break
                body.append(following[10:])
            script = '\n'.join(body) + '\n'
            break
        return block, step, script
    return None


def effective_minimum(text, job_block, step_lines):
    """KAIROS_MIN_TESTS as GitHub resolves it: step `env:` over job `env:` over workflow `env:`; returns (value, problems)."""
    problems = []
    layers = [env_dict(step_lines, 8), env_dict(job_block.splitlines(), 4), env_dict(text.splitlines(), 0)]
    if 'KAIROS_MIN_TESTS' in layers[0]:
        problems.append('KAIROS_MIN_TESTS redefined in the step')
    if 'KAIROS_MIN_TESTS' in layers[1]:
        problems.append('KAIROS_MIN_TESTS redefined in the job')
    if re.search(r'\benv:\s*\{[^}\n]*KAIROS_MIN_TESTS', text):
        problems.append('KAIROS_MIN_TESTS in an inline env')
    if len(re.findall(r'(?m)^\s*KAIROS_MIN_TESTS:', text)) != 1:
        problems.append('KAIROS_MIN_TESTS must be declared exactly once')
    value = next((layer['KAIROS_MIN_TESTS'] for layer in layers if 'KAIROS_MIN_TESTS' in layer), None)
    if value is None or not re.fullmatch(r'\d+', value):
        return None, problems + ['KAIROS_MIN_TESTS is not a plain number: %r' % value]
    if int(value) < MIN_FLOOR:
        problems.append('KAIROS_MIN_TESTS %s is below the baseline %d' % (value, MIN_FLOOR))
    return int(value), problems


def log_line(tests=MIN_FLOOR, failures=0, errors=0, skipped=0, passed='true'):
    return 'MEMORY_TEST_RESULT {"errors": %s, "failures": %s, "passed": %s, "skipped": %s, "tests": %s}' % (errors, failures, passed, skipped, tests)


# (name, simulated build log, must the step succeed)
GATE_CASES = (
    ('baseline, nothing wrong', 'noise\n' + GOOD + '\nmore noise\n', True),
    ('more tests than the baseline', log_line(tests=MIN_FLOOR + 16) + '\n', True),
    ('one below the minimum', log_line(tests=MIN_FLOOR - 1) + '\n', False),
    ('1 failure', log_line(failures=1) + '\n', False),
    ('1 error', log_line(errors=1) + '\n', False),
    ('1 skipped', log_line(skipped=1) + '\n', False),
    ('passed false', log_line(passed='false') + '\n', False),
    ('no result line', 'Ran %d tests\nOK\n' % MIN_FLOOR, False),
    ('empty log', '', False),
    ('tests not numeric', log_line(tests='"many"') + '\n', False),
    ('tests null', log_line(tests='null') + '\n', False),
    ('tests missing', 'MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "passed": true, "skipped": 0}\n', False),
    ('a good line followed by a bad one', GOOD + '\n' + log_line(tests=MIN_FLOOR - 1) + '\n', False),
)


def run_gate(script, minimum, log_text, workdir):
    """Run the step script the way GitHub does (`bash -e -o pipefail`) over a simulated build log; returns its exit code."""
    log = Path(workdir) / 'server.log'
    log.write_text(log_text, encoding='utf-8', newline='\n')
    paths = set(re.findall(r'/tmp/[\w.-]+\.log', script))
    if not paths:
        return None
    for path in paths:
        script = script.replace(path, log.as_posix())
    file = Path(workdir) / 'step.sh'
    file.write_text(script, encoding='utf-8', newline='\n')
    env = {k: v for k, v in os.environ.items() if not k.startswith(('GITHUB_', 'KAIROS_'))}
    env.update({'GITHUB_ACTIONS': 'true', 'GITHUB_WORKSPACE': Path(workdir).as_posix(), 'GITHUB_REPOSITORY': 'owner/repo',
                'GITHUB_REF': 'refs/heads/x', 'GITHUB_ENV': (Path(workdir) / 'env').as_posix(),
                'GITHUB_OUTPUT': (Path(workdir) / 'out').as_posix(), 'GITHUB_STEP_SUMMARY': (Path(workdir) / 'summary').as_posix(),
                'KAIROS_MIN_TESTS': str(minimum)})
    result = subprocess.run([BASH, '--noprofile', '--norc', '-e', '-o', 'pipefail', file.as_posix()], env=env, cwd=workdir,
                            capture_output=True, text=True, timeout=60)
    return result.returncode


def gate_problems(text, execute=True):
    """Everything wrong with the suite-gate step: its structure, the effective minimum and (with bash) what it does on synthetic logs."""
    parts = gate_parts(text)
    if parts is None:
        return ['step missing']
    block, step, script = parts
    minimum, problems = effective_minimum(text, block, step)
    if script is None:
        return problems + ['step has no run script']
    for line in step:
        if re.match(r'^        (?:if|continue-on-error|shell|working-directory):', line):
            problems.append('step key that can disable or change the gate: ' + line.strip())
    for line in block.splitlines():
        if re.match(r'^    (?:if|continue-on-error):', line) and line.strip() != ONCE_CONDITION:
            problems.append('job key that can disable the gate: ' + line.strip())
    for body in run_blocks(text):
        if 'GITHUB_ENV' in body:
            problems.append('a step writes GITHUB_ENV')
    if execute and minimum is not None and not problems:  # a mutant already caught by the analysis needs no execution
        with tempfile.TemporaryDirectory() as workdir:
            def one(item):
                number, (name, log_text, must_pass) = item
                folder = Path(workdir) / str(number)
                folder.mkdir()
                return name, must_pass, run_gate(script, minimum, log_text, folder)
            with ThreadPoolExecutor(max_workers=8) as pool:  # each case is an independent bash process
                results = list(pool.map(one, enumerate(GATE_CASES)))
        for name, must_pass, code in results:
            if code is None:
                problems.append('the script does not read a /tmp/*.log file')
                break
            if (code == 0) != must_pass:
                problems.append('%s: exit %s, expected %s' % (name, code, 'success' if must_pass else 'failure'))
    return problems


def comment_line(fragment):
    return lambda text: re.sub(r'(?m)^(\s*)(.*' + re.escape(fragment) + r'.*)$', r'\1# \2', text, count=1)


def append_to_line(fragment, suffix):
    return lambda text: re.sub(r'(?m)^(.*' + re.escape(fragment) + r'.*)$', lambda m: m.group(1) + suffix, text, count=1)


def after_step_name(extra):
    return lambda text: text.replace('      - name: ' + GATE_STEP + '\n', '      - name: ' + GATE_STEP + '\n' + extra, 1)


COMPARISON = '-ge "$KAIROS_MIN_TESTS"'
# Each mutation is applied to the text of the workflow and must make the analysis or the execution of the gate fail.
MUTANTS = (
    ('delete the comparison', lambda t: re.sub(r'(?m)^.*' + re.escape(COMPARISON) + r'.*\n', '', t)),
    ('compare with -ge 0', lambda t: t.replace(COMPARISON, '-ge 0')),
    ('compare with -ge 1', lambda t: t.replace(COMPARISON, '-ge 1')),
    ('comparison || :', append_to_line(COMPARISON, ' || :')),
    ('comparison || exit 0', append_to_line(COMPARISON, ' || exit 0')),
    ('comparison || true', append_to_line(COMPARISON, ' || true')),
    ('comment the skipped grep', comment_line("grep -q '\"skipped\": 0'")),
    ('comment the failures grep', comment_line("grep -q '\"failures\": 0'")),
    ('comment the errors grep', comment_line("grep -q '\"errors\": 0'")),
    ('comment the passed grep', comment_line("grep -q '\"passed\": true'")),
    ('failures grep || true', append_to_line("grep -q '\"failures\": 0'", ' || true')),
    ('weaken skipped to any value', lambda t: t.replace('"skipped": 0', '"skipped"')),
    ('first result line instead of the last', lambda t: t.replace('| tail -1)', '| head -1)')),
    ('set +e before the checks', lambda t: t.replace('        run: |\n          line="$(grep', '        run: |\n          set +e\n          line="$(grep', 1)),
    ('KAIROS_MIN_TESTS 0 at workflow level', lambda t: re.sub(r"KAIROS_MIN_TESTS: '\d+'", "KAIROS_MIN_TESTS: '0'", t)),
    ('KAIROS_MIN_TESTS one below the floor at workflow level', lambda t: re.sub(r"KAIROS_MIN_TESTS: '\d+'", "KAIROS_MIN_TESTS: '%d'" % (MIN_FLOOR - 1), t)),
    ('KAIROS_MIN_TESTS not a number', lambda t: re.sub(r"KAIROS_MIN_TESTS: '\d+'", "KAIROS_MIN_TESTS: 'lots'", t)),
    ('KAIROS_MIN_TESTS 0 in the job env', lambda t: t.replace('    timeout-minutes: 45\n', "    timeout-minutes: 45\n    env:\n      KAIROS_MIN_TESTS: '0'\n", 1)),
    ('KAIROS_MIN_TESTS 0 in the step env', after_step_name("        env:\n          KAIROS_MIN_TESTS: '0'\n")),
    ('KAIROS_MIN_TESTS 0 in an inline env', after_step_name('        env: {KAIROS_MIN_TESTS: 0}\n')),
    ('KAIROS_MIN_TESTS assigned in the script', lambda t: t.replace('          line="$(grep', '          KAIROS_MIN_TESTS=0\n          line="$(grep', 1)),
    ('KAIROS_MIN_TESTS written to GITHUB_ENV earlier',
     lambda t: t.replace('          set -euo pipefail\n          # No layer', '          set -euo pipefail\n          echo "KAIROS_MIN_TESTS=0" >> "$GITHUB_ENV"\n          # No layer', 1)),
    ('step continue-on-error', after_step_name('        continue-on-error: true\n')),
    ('step if false', after_step_name('        if: ${{ false }}\n')),
    ('step with another shell', after_step_name('        shell: sh\n')),
    ('job with another condition', lambda t: t.replace(ONCE_CONDITION, "if: github.event_name == 'push'", 1)),
    ('job skipped if `once` fails', lambda t: t.replace(ONCE_CONDITION, "if: needs.once.outputs.run != 'false'", 1)),
    ('job skipped if `once` says nothing', lambda t: t.replace(ONCE_CONDITION, "if: ${{ !cancelled() && needs.once.outputs.run == 'true' }}", 1)),
    ('job continue-on-error', lambda t: t.replace('    timeout-minutes: 45\n', '    timeout-minutes: 45\n    continue-on-error: true\n', 1)),
    ('delete the step', lambda t: re.sub(r'(?s)      - name: ' + GATE_STEP + r'.*?(?=\n  retrieval-eval:)', '', t)),
)



EVAL_STEP = 'The gate really ran and passed'
EVAL_GATE = '"gate": {"baseline_compared": true, "failures": [], "passed": %s}'
EVAL_ABSTENTION = '"abstention": {"abstained_with_items": 0, "correct_abstention": 0.5, "false_abstention": 0.04, "model": "m"}'
EVAL_CASES = (('good', EVAL_ABSTENTION + ', ' + EVAL_GATE % 'true', True),
              ('red gate', EVAL_ABSTENTION + ', ' + EVAL_GATE % 'false', False),
              ('no abstention measurement', EVAL_GATE % 'true', False),
              ('abstention without false rate', '"abstention": {"abstained_with_items": 0, "correct_abstention": 0.5}, ' + EVAL_GATE % 'true', False),
              ('an abstention that kept its items', EVAL_ABSTENTION.replace('"abstained_with_items": 0', '"abstained_with_items": 2') + ', ' + EVAL_GATE % 'true', False))
EVAL_MUTANTS = (
    ('delete the passed check', lambda t: re.sub(r'(?m)^.*"passed": true.*\n', '', t, count=1)),
    ('delete the abstention measurement check', lambda t: re.sub(r'(?m)^.*"correct_abstention.*\n', '', t, count=1)),
    ('delete the no-items check', lambda t: re.sub(r'(?m)^.*abstained_with_items.*\n', '', t, count=1)),
    ('passed check || true', lambda t: t.replace("\"passed\": true'\n", "\"passed\": true' || true\n", 1)),
    ('measurement check || true', lambda t: re.sub(r"(grep -q '\"abstention\": \{\[\^\}\]\*\"correct_abstention[^\n]*')", r'\1 || true', t, count=1)),
    ('no-items check || true', lambda t: t.replace("\"abstained_with_items\": 0,'\n", "\"abstained_with_items\": 0,' || true\n", 1)),
    ('step without set -e', lambda t: t.replace('          line="$(grep -o', '          set +e\n          line="$(grep -o', 1)),
)


def eval_step_problems(text):
    """Run the script of the retrieval-eval step over synthetic reports; the cases whose outcome is not the expected one."""
    step = re.search(r'(?s)      - name: ' + EVAL_STEP + r'\n        run: \|\n(.*?)(?=\n\n|\Z)', jobs(text)['retrieval-eval'])
    if step is None:
        return ['the step is missing']
    script = '\n'.join(line[10:] for line in step.group(1).splitlines())
    problems = []
    for name, body, passes in EVAL_CASES:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'eval.log'
            log.write_text('noise\nRETRIEVAL_EVAL_RESULT {' + body + '}\n', encoding='utf-8')
            file = Path(tmp) / 'step.sh'
            file.write_text('set -euo pipefail\n' + script.replace('/tmp/eval.log', log.as_posix()) + '\n', encoding='utf-8')
            result = subprocess.run([BASH, '--noprofile', '--norc', file.as_posix()], capture_output=True, text=True)
            if (result.returncode == 0) != passes:
                problems.append(name)
    return problems


class SuiteGateStepTests(unittest.TestCase):
    """The step that reads MEMORY_TEST_RESULT back makes `server` fail on skipped or missing tests. It is protected by running its own
    script over synthetic logs (behaviour), not by looking for text in it."""

    def need_bash(self):
        if BASH is None:
            if sys.platform == 'win32':
                self.skipTest('bash (Git for Windows) not found on Windows: the behavioural check of the suite gate cannot run here; it runs in CI')
            self.fail('bash is required to run the suite-gate behaviour test')

    def test_the_step_belongs_to_the_server_job(self):
        self.assertIn(GATE_STEP, jobs(read())['server'])

    def test_current_step_structure_and_effective_minimum(self):
        parts = gate_parts(read())
        self.assertIsNotNone(parts)
        minimum, problems = effective_minimum(read(), parts[0], parts[1])
        self.assertEqual(problems, [])
        self.assertGreaterEqual(minimum, MIN_FLOOR)
        comment = re.search(r'((?:^#.*\n)+)env:\s*\n  KAIROS_MIN_TESTS', read(), re.M)
        self.assertTrue(comment and 'baseline' in comment.group(1).lower())

    def test_the_minimum_resolves_in_github_precedence_order(self):
        text = "env:\n  KAIROS_MIN_TESTS: '10'\njobs:\n  a:\n    env:\n      KAIROS_MIN_TESTS: 20 # job\n    steps:\n      - name: s\n"
        job = jobs(text)['a']
        step = ['        env:', '          KAIROS_MIN_TESTS: "30"']
        self.assertEqual(env_dict(text.splitlines(), 0), {'KAIROS_MIN_TESTS': '10'})
        self.assertEqual(env_dict(job.splitlines(), 4), {'KAIROS_MIN_TESTS': '20'})
        self.assertEqual(env_dict(step, 8), {'KAIROS_MIN_TESTS': '30'})
        self.assertEqual(effective_minimum(text, job, step)[0], 30)
        self.assertEqual(effective_minimum(text, job, [])[0], 20)
        self.assertEqual(effective_minimum(text, '', [])[0], 10)

    def test_the_current_script_passes_the_good_log_and_fails_every_bad_one(self):
        self.need_bash()
        self.assertEqual(gate_problems(read()), [])

    def test_the_synthetic_cases_cover_the_required_failures(self):
        names = [name for name, _, _ in GATE_CASES]
        for required in ('one below the minimum', '1 failure', '1 error', '1 skipped', 'no result line', 'tests not numeric'):
            self.assertIn(required, names)
        self.assertEqual([name for name, _, ok in GATE_CASES if ok][0], 'baseline, nothing wrong')

    def test_every_mutant_of_the_workflow_is_detected(self):
        self.need_bash()
        original = read()
        for name, mutate in MUTANTS:
            with self.subTest(mutant=name):
                mutant = mutate(original)
                self.assertNotEqual(mutant, original, 'the mutation changed nothing')
                self.assertTrue(gate_problems(mutant), 'mutant survived: ' + name)

    def test_a_linux_job_runs_the_entire_script_suite(self):
        pattern = r'(?m)^\s*run: python -m unittest discover -s scripts/tests[ \t]*$'
        runners = [block for block in jobs(read()).values() if re.search(pattern, block)]
        self.assertTrue(any(re.search(r'(?m)^\s*runs-on: ubuntu-[\w.]+$', block) for block in runners),
                        'no Linux job discovers all of scripts/tests')


@unittest.skipIf(BASH is None, 'bash not found: the script of `once` runs in CI')
class OnceTests(unittest.TestCase):
    """K-16: the script that decides which of the two runs of a push tests it, over a simulated `gh`."""
    SHA, OTHER = 'a' * 40, 'b' * 40

    def decide(self, event='push', numbers='', states=()):
        """What the script writes, and what it asked. `states` are the answers for the request, one for each time it asks; None is a failure of the API."""
        script = step_script(jobs(read())['once'], 'Is this push already tested by its pull request?')
        answers = ''.join(f'    {number}) {"return 1" if state is None else "echo " + repr(state)} ;;\n' for number, state in enumerate(states, 1))
        self.assertEqual(script.count('timeout 20 gh api '), script.count('gh api '), 'a question that hangs is a question that fails')
        fake = ('sleep() { :; }\ntimeout() { shift; "$@"; }\ngh() {\n  echo "$*" >> asked\n  case "$*" in *"/pulls -f"*) ' + ('return 1' if numbers is None else f'echo "{numbers}"; return')
                + ' ;; esac\n  echo x >> count\n  case "$(grep -c x count)" in\n' + answers + '  esac\n}\n')
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'step.sh').write_text(fake + script, encoding='utf-8', newline='\n')
            env = {**os.environ, 'GITHUB_EVENT_NAME': event, 'GITHUB_REPOSITORY': 'owner/repo', 'GITHUB_REPOSITORY_OWNER': 'owner', 'GITHUB_REF_NAME': 'feat/x', 'GITHUB_SHA': self.SHA,
                   'GITHUB_OUTPUT': 'out', 'GITHUB_STEP_SUMMARY': 'summary'}
            result = subprocess.run([BASH, '--noprofile', '--norc', '-e', '-o', 'pipefail', 'step.sh'], cwd=folder, env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
            asked = Path(folder) / 'asked'
            return (Path(folder) / 'out').read_text().strip(), asked.read_text() if asked.is_file() else ''

    def test_a_push_whose_request_holds_the_commit_is_left_to_it(self):
        out, asked = self.decide(numbers='7', states=[self.SHA + ' true'])
        self.assertEqual(out, 'run=false')
        self.assertIn('head=owner:feat/x', asked)
        self.assertEqual(self.decide(numbers='7', states=[self.SHA + ' null', self.OTHER + ' true', self.SHA + ' true'])[0], 'run=false', 'GitHub takes a moment')

    def test_everything_else_runs_the_suite(self):
        for name, options in {'a branch without a request': {}, 'a request with a conflict, which has no run': {'numbers': '7', 'states': [self.SHA + ' false']},
                              'the API does not list': {'numbers': None}, 'the API does not answer about the request': {'numbers': '7', 'states': [None]},
                              'GitHub never says': {'numbers': '7', 'states': [self.SHA + ' null'] * 6}, 'the request holds another commit': {'numbers': '7', 'states': [self.OTHER + ' true'] * 6}}.items():
            with self.subTest(case=name):
                self.assertEqual(self.decide(**options)[0], 'run=true')
        for event in ('pull_request', 'workflow_dispatch'):
            with self.subTest(event=event):
                self.assertEqual(self.decide(event, '7', [self.SHA + ' true']), ('run=true', ''))


class SupplyChainTests(unittest.TestCase):
    def test_every_checkout_drops_the_token_from_git_config(self):
        steps = re.split(r'(?m)^      - (?=name:|uses:)', read())
        checkouts = [s for s in steps if s.startswith('uses: actions/checkout@')]
        self.assertEqual(len(checkouts), len(jobs(read())) - 1)  # `once` reads no file
        for step in checkouts:
            self.assertRegex(step, r'persist-credentials:\s*false')

    def test_every_action_is_pinned_to_a_full_sha_with_its_tag_in_a_comment(self):
        uses = re.findall(r'(?m)^\s*(?:- )?uses:\s*(\S+)(.*)$', read())
        self.assertTrue(uses)
        for ref, tail in uses:
            with self.subTest(ref=ref):
                self.assertRegex(ref, r'@[0-9a-f]{40}$')
                self.assertRegex(tail, r'#\s*v\d')


# The workflows that only look: they follow the rules of `ci.yml`.
READERS = ('e2e.yml', 'dependency-audit.yml')


class ReaderWorkflowTests(unittest.TestCase):
    def test_they_publish_nothing_and_are_pinned_and_bounded(self):
        for file in READERS:
            text = WORKFLOW.with_name(file).read_text(encoding='utf-8')
            with self.subTest(file=file):
                self.assertEqual(hygiene_violations(text), [])
                self.assertRegex(text, r'(?m)^permissions:\n  contents: read\n\n')
                self.assertRegex(text, r'(?m)^defaults:\n  run:\n    shell: bash$')
                self.assertTrue({'schedule', 'workflow_dispatch'} <= triggers(text))
                self.assertNotIn('push', triggers(text))
                uses = re.findall(r'(?m)^\s*(?:- )?uses:\s*(\S+)(.*)$', text)
                self.assertTrue(uses)
                for ref, tail in uses:
                    self.assertRegex(ref, r'@[0-9a-f]{40}$')
                    self.assertRegex(tail, r'#\s*v\d')
                self.assertEqual(text.count('uses: actions/checkout@'), text.count('persist-credentials: false'))
                for block in jobs(text).values():
                    self.assertRegex(block, r'runs-on:\s*ubuntu-latest')
                    self.assertRegex(block, r'(?m)^    timeout-minutes:\s*\d+')


class BrowserTestsTests(unittest.TestCase):
    """K-07: the browser tests of the portal run at night and on demand, isolated, and leave their pictures; the trace and the log, only when they fail."""
    ROOT = WORKFLOW.parents[2]

    def setUp(self):
        self.text = WORKFLOW.with_name('e2e.yml').read_text(encoding='utf-8')

    def test_the_harness_runs_without_network_and_its_failure_is_the_one_of_the_job(self):
        run = step_script(jobs(self.text)['portal'], 'Run the browser tests without network')
        self.assertIn('set -euo pipefail', run)
        self.assertRegex(run, r'docker run [^\n]*--network none [^\n]*-m memory_platform\.tests\.e2e_portal ')

    def test_the_pictures_are_always_kept_for_a_week_and_the_rest_only_when_it_fails(self):
        pictures, rest = [step for step in jobs(self.text)['portal'].split('      - ') if 'actions/upload-artifact@' in step]
        self.assertRegex(pictures, r'(?m)^        if: always\(\)$')
        # Only pictures: the trace and the log carry cookies and requests, and are not uploaded from a green run.
        self.assertRegex(pictures, r'(?m)^          path: \$\{\{ runner\.temp \}\}/qa/\*\.jpg$')
        self.assertRegex(rest, r'(?m)^        if: failure\(\)$')
        for upload in (pictures, rest):
            self.assertRegex(upload, r'(?m)^          retention-days: 7$')

    def test_a_pull_request_runs_it_when_it_changes_the_portal_or_the_harness(self):
        paths = re.search(r'(?m)^  pull_request:\n    paths:\n((?:      - .*\n)+)', self.text).group(1)
        for line in paths.splitlines():
            self.assertTrue(list(self.ROOT.glob(line.strip()[2:].replace('/**', '/*'))), line)
        self.assertIn('      - web/**\n', paths)

    def test_the_base_image_has_what_the_harness_takes_from_the_test_target(self):
        base = (self.ROOT / '.github/e2e/Dockerfile').read_text(encoding='utf-8')
        server = (self.ROOT / 'server/memory_platform/Dockerfile').read_text(encoding='utf-8')
        harness = (self.ROOT / 'server/memory_platform/Dockerfile.e2e').read_text(encoding='utf-8')
        self.assertIn('FROM postgres-pgvector AS test\n', server)
        for line in ('RUN python3 -m venv /opt/memory-venv', 'ENV PATH=/opt/memory-venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1',
                     'COPY server/memory_platform/requirements.txt /tmp/memory-requirements.txt', 'RUN pip install --no-cache-dir -r /tmp/memory-requirements.txt', 'WORKDIR /app'):
            self.assertIn(line, server)
            self.assertIn(line, base)
        self.assertIn('PYTHONPATH=/app/server', base)
        for tag in re.findall(r'(?m)^FROM (kairos-\S+)', harness + base):
            self.assertIn(f'-t {tag} ', self.text)

    def test_every_picture_of_a_page_goes_through_the_one_that_hides_the_secrets(self):
        """The pictures of a run are published: a one-time token, an invitation link or the code of a device must not be readable in one."""
        found = {}
        for path in sorted((self.ROOT / 'server/memory_platform/tests').glob('e2e_*.py')):
            tree = ast.parse(path.read_text(encoding='utf-8'))
            uses = [node for node in ast.walk(tree) if isinstance(node, ast.Attribute) and node.attr == 'screenshot']
            inside = [node for function in ast.walk(tree) if isinstance(function, ast.FunctionDef) and function.name == 'picture' for node in ast.walk(function) if node in uses]
            self.assertEqual(len(uses), len(inside), f'{path.name}: a screenshot outside `picture`')
            found[path.name] = len(uses)
            if uses:
                style, = [node.value.value for node in tree.body if isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') == 'UNREAD']
                for secret in ('textarea[name=new-key]', 'textarea[name=invite-link]', '.device-code'):
                    self.assertIn(secret, style)
                self.assertIn('color: transparent !important', style)
        self.assertEqual(found['e2e_portal.py'], 1)

    def test_the_address_is_waited_for_after_a_step_of_the_browser(self):
        """The portal puts the address back a moment after the step (`history.go` in a timer): `page.url` read at once is the address of before."""
        source = (self.ROOT / 'server/memory_platform/tests/e2e_portal.py').read_text(encoding='utf-8')
        steps = [node for node in ast.parse(source).body if isinstance(node, ast.FunctionDef) and "evaluate('history." in ast.get_source_segment(source, node)]
        self.assertTrue(steps)
        for node in steps:
            with self.subTest(function=node.name):
                self.assertNotRegex(ast.get_source_segment(source, node).split("evaluate('history.", 1)[1], r'\.url\b')

    def test_the_harness_keeps_the_limits_of_a_default_installation_but_for_its_pace(self):
        source = (self.ROOT / 'server/memory_platform/tests/e2e_portal.py').read_text(encoding='utf-8')
        with mock.patch.object(sys, 'path', [str(self.ROOT / 'server'), *sys.path]):
            from memory_platform import config
        names = {'config': config}
        for node in ast.parse(source).body:  # not imported: it needs Playwright
            if getattr(node, 'name', '') == 'harness_limits' or isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') in ('PACE', 'PER_MINUTE'):
                exec(compile(ast.Module([node], []), 'e2e_portal.py', 'exec'), names)
        with mock.patch.dict(os.environ, MEMORY_RATE_LIMIT_BURST='1'):  # the environment changes nothing
            limits = names['harness_limits']()
        real = {name: value[1] for name, value in config.LIMIT_SETTINGS.items()}
        self.assertEqual({name for name in real if limits[name] != real[name]}, {'rate_limit_per_minute', 'rate_limit_identity_per_minute'})
        self.assertIn("patch.object(e2e_fixture,'Settings',functools.partial(config.Settings,**harness_limits()))", source)


class DependencyAuditTests(unittest.TestCase):
    """K-17: the weekly report blocks nothing, says what it could not look at and makes no noise."""
    ROOT = WORKFLOW.parents[2]

    def job(self):
        return jobs(WORKFLOW.with_name('dependency-audit.yml').read_text(encoding='utf-8'))['report']

    def summary(self, reports, missing=()):
        spec = importlib.util.spec_from_file_location('audit_summary', self.ROOT / '.github/scripts/audit_summary.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as folder:
            for name, report in reports.items():
                (Path(folder) / (name + '.json')).write_text(json.dumps(report), encoding='utf-8')
            if missing:
                (Path(folder) / 'not-scanned.txt').write_text('\n'.join(missing) + '\n', encoding='utf-8')
            return module.summary(folder)

    @staticmethod
    def package(name, version, severity, fixed=None, ecosystem='PyPI', listed=None):
        events = [{'introduced': '0'}] + ([{'fixed': fixed}] if fixed else [])
        return {'package': {'name': name, 'version': version, 'ecosystem': ecosystem}, 'groups': [{'ids': ['GHSA-' + name], 'max_severity': severity}],
                'vulnerabilities': [{'id': 'GHSA-' + name, 'affected': [{'package': {'name': listed or name, 'ecosystem': ecosystem}, 'ranges': [{'type': 'ECOSYSTEM', 'events': events}]},
                                                                      {'package': {'name': 'other', 'ecosystem': ecosystem}, 'ranges': [{'type': 'ECOSYSTEM', 'events': [{'fixed': '99'}]}]}]}]}

    def test_the_summary_puts_first_what_is_severe_and_has_a_fix(self):
        text = self.summary({'python x': {'results': [{'source': {}, 'packages': [self.package('mild', '1', '3.1', '2'), self.package('PyJWT', '2.0', '9.8', '2.1', listed='pyjwt'),
                                                                                 self.package('unfixed', '1', '7.0'), {'package': {'name': 'clean', 'version': '1', 'ecosystem': 'PyPI'}}]}]},
                             'npm web': {'results': []}})
        self.assertIn('3 vulnerable packages, 2 with a fix.', text)
        self.assertIn('| PyJWT | 2.0 | 2.1 | 9.8 | GHSA-PyJWT |\n| mild | 1 | 2 | 3.1 | GHSA-mild |', text)
        self.assertNotIn('unfixed', text)
        self.assertIn('### npm web\n\nNothing known.', text)
        self.assertNotIn('not complete', text)

    def test_the_fixes_of_the_same_major_version_go_first_and_the_rest_are_counted(self):
        def fixed(version, *fixes):
            package = self.package('x', version, '5', '0')
            package['vulnerabilities'][0]['affected'][0]['ranges'][0]['events'] = [{'fixed': fix} for fix in fixes]
            return self.summary({'python x': {'results': [{'packages': [package]}]}})
        self.assertIn('| x | 4.2.1 | 4.2.9, 4.3.1, 6.0 and 2 more | 5.0 |', fixed('4.2.1', '6.0', '5.2', '4.2.9', '40.1', '4.3.1'))
        self.assertIn('| 1&#58;2.3 | 1&#58;2.4, 3.0 |', fixed('1:2.3', '3.0', '1:2.4'), 'the epoch of Debian is not the major version')
        self.assertIn('| unknown | 3.0, 1.0 |', fixed('unknown', '3.0', '1.0'))

    def test_the_text_of_an_advisory_cannot_draw_on_the_summary(self):
        """The names and the versions come from outside. An HTML entity is only a character for Markdown."""
        hostile = 'a\\|b\r\n# c\x1b[31m\u202e<img src=x> [d](https://e.example) `f` *g* _h_ &amp; ~i~'
        text = self.summary({'python x': {'results': [{'packages': [self.package(hostile, '1', '5', '2')]}]}}, ['<b>npm</b>\x07'])
        row, = [line for line in text.split('\n') if line.startswith('| a')]
        self.assertEqual(row.count('|'), 6)
        self.assertNotRegex(re.sub(r'&#\d+;', '', text.replace('**Not scanned, so this report is not complete:**', '')), r'[\\<>\[\]*_~]|&|https:|[^\x20-\x7e\n—]')
        name = html.unescape(row.split(' | ')[0])
        self.assertEqual(name, '| a\\|b  # c [31m <img src=x> [d](https://e.example) `f` *g* _h_ &amp; ~i~', 'and it is still read as it is')

    def test_the_summary_says_what_was_not_looked_at(self):
        self.assertIn('**Not scanned, so this report is not complete:** npm web', self.summary({}, ['npm web']))
        self.assertIn('There is no report', self.summary({}))

    def test_a_vulnerability_is_not_a_failure_and_a_broken_scan_is(self):
        if BASH is None:
            self.skipTest('bash not found: the scan step runs in CI')
        script = step_script(self.job(), 'Look for known vulnerabilities')
        images = '\n'.join(('python@sha256:' + 'b' * 64, 'python:3.12-slim@sha256:' + 'b' * 64, 'nginx@sha256:' + 'c' * 64))
        fake = f"""git() {{ case "$1" in ls-files) printf 'mcp/requirements.txt\\nserver/requirements-test.txt\\n' ;; grep) echo '{images}' ;; esac; }}
docker() {{ echo "docker $*" >> asked; case "$1 $*" in $BROKEN) return 1 ;; esac; }}
"""
        nginx = 'image nginx cccccccccccc\n'
        for name, codes, missing, broken in (('nothing known', {}, '', ''), ('vulnerabilities', {'web/package-lock.json': 1, 'kairos-base/nginx:cccccccccccc': 1}, '', ''),
                                             ('an image that cannot be pulled', {}, 'image python bbbbbbbbbbbb\n', 'pull*python*'), ('an image that cannot be tagged', {}, nginx, 'tag*nginx*'),
                                             ('the API failed', {'web/package-lock.json': 129, 'kairos-base/nginx:cccccccccccc': 127}, 'npm web\n' + nginx, '')):
            with self.subTest(case=name), tempfile.TemporaryDirectory() as folder:
                scanner = '#!/usr/bin/env bash\necho "scan $*" >> asked\necho "{}"\ncase "${!#}" in\n' + ''.join(f'  {target}) exit {code} ;;\n' for target, code in codes.items()) + 'esac\n'
                (Path(folder) / 'osv-scanner').write_text(scanner, newline='\n')
                (Path(folder) / 'osv-scanner').chmod(0o755)
                (Path(folder) / 'step.sh').write_text(fake + script, encoding='utf-8', newline='\n')
                result = subprocess.run([BASH, '--noprofile', '--norc', '-e', '-o', 'pipefail', 'step.sh'], cwd=folder, env={**os.environ, 'RUNNER_TEMP': Path(folder).as_posix(), 'BROKEN': broken},
                                        capture_output=True, text=True, timeout=120)
                self.assertEqual(result.returncode, 0, result.stderr)
                report = Path(folder) / 'report'
                failed = report / 'not-scanned.txt'
                self.assertEqual(failed.read_text() if failed.is_file() else '', missing)
                every = {'python mcp-requirements.txt', 'python server-requirements-test.txt', 'npm web', 'image python bbbbbbbbbbbb', 'image nginx cccccccccccc'}
                self.assertEqual({path.stem for path in report.glob('*.json')}, every - set(missing.splitlines()))
                self.assertEqual((Path(folder) / 'asked').read_text().count('docker pull'), 2, 'one digest, one scan')
        self.assertIn('run: test ! -e report/not-scanned.txt', self.job())

    def test_the_scanner_is_verified_before_it_runs(self):
        script = step_script(self.job(), 'Install the verified OSV-Scanner')
        self.assertLess(script.index('sha256sum --check'), script.index('chmod +x'))
        self.assertRegex(WORKFLOW.with_name('dependency-audit.yml').read_text(encoding='utf-8'), r'(?m)^  OSV_SHA256: [0-9a-f]{64} ')

    def test_dependabot_only_opens_security_updates_in_one_request_per_ecosystem(self):
        text = (self.ROOT / '.github/dependabot.yml').read_text(encoding='utf-8')
        blocks = text.split('  - package-ecosystem: ')[1:]
        self.assertEqual([block.split('\n')[0] for block in blocks], ['pip', 'npm'])
        for block in blocks:
            self.assertIn('    open-pull-requests-limit: 0\n', block)
            self.assertIn('applies-to: security-updates\n', block)
        for folder in re.findall(r'(?m)^(?:      - |    directory: )/(\S+)$', text):
            self.assertTrue(list((self.ROOT / folder).glob('*requirements*.txt')) or (self.ROOT / folder / 'package-lock.json').is_file(), folder)


class HygieneTests(unittest.TestCase):
    """CA-02/CA-30: only GITHUB_TOKEN, nothing published, no deployed-installation resources."""

    def test_current_workflow_is_clean(self):
        self.assertEqual(hygiene_violations(read()), [])

    def test_a_workflow_with_only_github_token_is_clean(self):
        self.assertEqual(hygiene_violations('env:\n  T: ${{ secrets.GITHUB_TOKEN }}\n  U: ${{secrets.GITHUB_TOKEN}}\n'), [])

    def test_another_secret_is_rejected(self):
        self.assertTrue(hygiene_violations('env:\n  T: ${{ secrets.REGISTRY_PASSWORD }}\n'))
        self.assertTrue(hygiene_violations("env:\n  T: ${{ secrets['NPM_TOKEN'] }}\n"))
        self.assertTrue(hygiene_violations('secrets: inherit\n'))

    def test_publishing_is_rejected(self):
        for text in ('run: docker push ghcr.io/x/y\n', 'run: npm publish\n', 'with:\n  push: true\n',
                     'run: docker buildx build --push .\n', 'run: npm  publish --dry-run\n'):
            with self.subTest(text=text):
                self.assertTrue(hygiene_violations(text))

    def test_secret_dump_is_rejected(self):
        self.assertTrue(hygiene_violations('env:\n  ALL: ${{ toJSON(secrets) }}\n'))
        self.assertTrue(hygiene_violations('env:\n  ALL: ${{toJSON( secrets )}}\n'))

    def test_release_and_upload_tools_are_rejected(self):
        for text in ('run: gh release create v1\n', 'run: gh  release upload v1 x\n', 'run: twine upload dist/*\n'):
            with self.subTest(text=text):
                self.assertTrue(hygiene_violations(text))

    def test_wider_permissions_are_rejected_at_any_level(self):
        for text in ('permissions:\n  contents: write\n', 'permissions: write-all\n', 'permissions:\n  contents: read\n  packages: write\n',
                     'jobs:\n  a:\n    permissions:\n      id-token: write\n    runs-on: x\n',
                     'jobs:\n  a:\n    permissions: read-all\n'):
            with self.subTest(text=text):
                self.assertTrue(hygiene_violations(text))
        self.assertEqual(hygiene_violations('permissions:\n  contents: read\n\njobs:\n  a:\n    permissions:\n      contents: read\n'), [])

    def test_event_data_inside_run_is_rejected_but_not_outside(self):
        self.assertTrue(hygiene_violations('steps:\n  - run: echo "${{ github.event.pull_request.title }}"\n'))
        self.assertTrue(hygiene_violations('steps:\n  - name: x\n    run: |\n      echo ${{ github.event.head_commit.message }}\n'))
        self.assertEqual(hygiene_violations('steps:\n  - name: x\n    if: github.event.action == 1\n    run: echo ok\n'), [])

    def test_host_access_is_rejected(self):
        for text in ('run: docker run --privileged x\n', 'run: docker run -v /var/run/docker.sock:/s x\n'):
            with self.subTest(text=text):
                self.assertTrue(hygiene_violations(text))

    def test_failures_turned_into_passes_are_rejected(self):
        for text in ('continue-on-error: true\n', "continue-on-error: 'true'\n", 'run: npm test || true\n', 'if: false\n', 'if: "false"\n'):
            with self.subTest(text=text):
                self.assertTrue(hygiene_violations(text))

    def test_expression_rules_ignore_case(self):
        for text in ('env:\n  ALL: ${{ toJson(secrets) }}\n', 'env:\n  ALL: ${{ TOJSON(SECRETS) }}\n', 'env:\n  T: ${{ SECRETS.REGISTRY_PASSWORD }}\n',
                     'env:\n  T: ${{ Secrets.npm_token }}\n', "env:\n  T: ${{ SECRETS['NPM_TOKEN'] }}\n", 'SECRETS: INHERIT\n',
                     'steps:\n  - run: echo "${{ GitHub.Event.pull_request.title }}"\n', 'steps:\n  - run: echo "${{ GITHUB.EVENT.head_commit.message }}"\n'):
            with self.subTest(text=text):
                self.assertTrue(hygiene_violations(text))
        self.assertEqual(hygiene_violations('env:\n  T: ${{ Secrets.GitHub_Token }}\n'), [])

    def test_more_ways_to_swallow_a_failure_in_a_run_are_rejected(self):
        for body in ('npm test || :', 'npm test || exit 0', 'npm test ||exit 0', 'npm test || true', 'set +e', 'set  +e', 'set +o errexit', 'npm test ||:',
                     'npm test || :;', 'npm test || exit 0 # never red'):
            for text in ('steps:\n  - run: ' + body + '\n', 'steps:\n  - name: x\n    run: |\n      npm ci\n      ' + body + '\n      npm run x\n'):
                with self.subTest(text=text):
                    self.assertTrue(hygiene_violations(text))
        clean = 'steps:\n  - run: |\n      set -euo pipefail\n      npm test || exit 1\n      grep -q x f || { echo no >&2; exit 2; }\n'
        self.assertEqual(hygiene_violations(clean), [])

    def test_a_disabled_step_or_job_is_rejected_in_any_form(self):
        for value in ('false', '"false"', "'false'", '${{ false }}', '${{false}}', '${{ !true }}', 'False', 'FALSE', '${{ false && github.ref == 1 }}', '!true',
                      '${{ github.ref == 1 && false }}'):
            with self.subTest(value=value):
                self.assertTrue(hygiene_violations('jobs:\n  a:\n    if: ' + value + '\n'))
                self.assertTrue(hygiene_violations('steps:\n  - name: x\n    if: ' + value + '\n    run: echo\n'))
        self.assertEqual(hygiene_violations("steps:\n  - name: x\n    if: github.event_name == 'push'\n    run: echo ok\n"), [])
        self.assertEqual(hygiene_violations('steps:\n  - name: x\n    if: ${{ always() }}\n    run: echo ok\n'), [])

    def test_continue_on_error_with_any_value_but_false_is_rejected(self):
        for value in ('true', "'true'", '"True"', 'TRUE', '${{ true }}', '${{ matrix.experimental }}', '1', 'yes', '${{ github.event_name == 1 }}'):
            with self.subTest(value=value):
                self.assertTrue(hygiene_violations('jobs:\n  a:\n    continue-on-error: ' + value + '\n'))
                self.assertTrue(hygiene_violations('steps:\n  - name: x\n    continue-on-error: ' + value + '\n'))
        for value in ('false', "'false'", 'False'):
            self.assertEqual(hygiene_violations('steps:\n  - name: x\n    continue-on-error: ' + value + '\n'), [])

    def test_github_or_inputs_expressions_inside_run_are_rejected(self):
        for expression in ('github.head_ref', 'github.event.pull_request.title', 'inputs.name', 'github.ref_name', 'GitHub.Head_Ref', "github['head_ref']",
                           "format('{0}', github.head_ref)", 'toJSON(github)', 'inputs'):
            with self.subTest(expression=expression):
                self.assertTrue(hygiene_violations('steps:\n  - run: echo "${{ ' + expression + ' }}"\n'))
                self.assertTrue(hygiene_violations('steps:\n  - name: x\n    run: |\n      echo ${{' + expression + '}}\n'))
        # outside run: the same expressions are fine (a concurrency group, an if:, an env: value handed to the script as a variable)
        self.assertEqual(hygiene_violations('concurrency:\n  group: ci-${{ github.ref }}\n'), [])
        self.assertEqual(hygiene_violations('steps:\n  - name: x\n    env:\n      REF: ${{ github.head_ref }}\n    run: echo "$REF"\n'), [])
        self.assertEqual(hygiene_violations('steps:\n  - name: x\n    run: echo "${{ env.KAIROS_MIN_TESTS }}"\n'), [])

    def test_more_host_access_is_rejected(self):
        for text in ('run: docker run --cap-add SYS_ADMIN x\n', 'run: docker run --cap-add=NET_ADMIN x\n', 'run: docker run --pid=host x\n',
                     'run: docker run --pid host x\n', 'run: docker run --PID=HOST x\n', 'run: docker run --cap-add ALL x\n'):
            with self.subTest(text=text):
                self.assertTrue(hygiene_violations(text))
        self.assertEqual(hygiene_violations('run: docker run --cap-drop ALL --pid=container:x y\n'), [])

    def test_deployed_installation_resources_are_rejected(self):
        for text in ('run: docker exec knowledge-graphs-memory-api-1 ls\n', 'run: docker volume rm knowledge-graphs_pgdata\n'):
            with self.subTest(text=text):
                self.assertTrue(hygiene_violations(text))


class ComposeLimitsTests(unittest.TestCase):
    def test_memory_mcp_has_a_memory_limit(self):
        """A response of tens of MB is held several times over while it is parsed and cut (review of phase 5, N2): the container is bounded."""
        compose = (WORKFLOW.parents[2] / 'docker-compose.yml').read_text(encoding='utf-8')
        block = re.search(r'^  memory-mcp:\n((?:    .*\n|\s*\n)+)', compose, re.M)
        self.assertIsNotNone(block)
        self.assertRegex(block.group(1), r'(?m)^    mem_limit: (\d+[mg]|\$\{MEMORY_MCP_MEM_LIMIT:-\d+[mg]\})')  # configurable since T-54, always with a default


VERIFY_STEP = 'Verify the exact offline release before loading its images'
ROLES = ('postgres', 'inference', 'mcp', 'web', 'api')
# A Docker for the scripts of the release, as a function of their shell: an image is a file with the hash of its content under `local/` or `registry/`, and every upload leaves a
# line in `pushed`.
FAKE_DOCKER = r'''
docker() {
  local last="${!#}" key content
  key="${last//[\/:@]/_}"
  case "$1 $2" in
    'image inspect')
      read -r content < "$FAKE/local/$key" || return 1
      if [ "$4" = '{{.Id}}' ]; then echo "sha256:${content:32}${content:0:32}"; else echo "$content"; fi ;;
    'tag '*) cp "$FAKE/local/${2//[\/:@]/_}" "$FAKE/local/$key" ;;
    'login '*) read -r content ;;
    'logout '*) ;;
    'buildx imagetools')
      key="${4//[\/:@]/_}"
      test -f "$FAKE/registry/$key" || { echo 'manifest unknown' >&2; return 1; }
      read -r content < "$FAKE/registry/$key"
      if [ "$#" -gt 4 ]; then echo "sha256:$content"; fi ;;
    'pull '*) cp "$FAKE/registry/$key" "$FAKE/local/$key" ;;
    'push '*)
      echo "$last" >> "$FAKE/pushed"
      read -r content < "$FAKE/local/$key"
      cp "$FAKE/local/$key" "$FAKE/registry/$key"
      key="${last%:*}@sha256:$content"
      cp "$FAKE/registry/${last//[\/:@]/_}" "$FAKE/registry/${key//[\/:@]/_}" ;;
    *) echo "unexpected: docker $*" >&2; return 2 ;;
  esac
}
'''


def step_script(job, name):
    """The `run: |` of a step, by its name."""
    step = re.search(r'(?ms)^      - name: ' + re.escape(name) + r'\n(.*?)(?=^      - |\Z)', job).group(1)
    return textwrap.dedent(step.split('        run: |\n', 1)[1])


@unittest.skipIf(BASH is None, 'bash not found: the scripts of the release run in CI')
class ReleaseScriptTests(unittest.TestCase):
    """K-06: the scripts of `publish-images.yml`, run one after the other over a simulated Docker and registry."""
    ROOT = WORKFLOW.parents[2]
    VERSION = (WORKFLOW.parents[2] / 'server/VERSION').read_text().strip()
    REGISTRY = 'ghcr.io/daycry/kairos'

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.jobs = jobs(WORKFLOW.with_name('publish-images.yml').read_text(encoding='utf-8'))
        for name in ('work', 'temp', 'fake/local', 'fake/registry'):
            (self.folder / name).mkdir(parents=True)
        for name in ('packaging/standalone/it_stack.py', 'packaging/standalone/bundle.py', 'packaging/standalone/stack.py', 'scripts/deploy-memory.py', 'docker-compose.yml',
                     'server/VERSION', 'scripts/kairos-it.py', 'docs/contracts/kairos-mcp.json'):  # what the renderer reads and what the checksums name
            (self.folder / 'work' / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.ROOT / name, self.folder / 'work' / name)
        for role in ROLES:
            self.image('local', f'kairos-local/{role}:{self.VERSION}', 'image of ' + role)

    def image(self, where, name, content):
        (self.folder / 'fake' / where / re.sub('[/:@]', '_', name)).write_text(hashlib.sha256(content.encode()).hexdigest() + '\n', newline='\n')

    def step(self, job, name, **env):
        output = self.folder / 'output'
        output.write_text('')
        script = self.folder / 'step.sh'
        script.write_text(FAKE_DOCKER + 'python() { "$PYTHON" "$@" | tr -d "\\r"; }\n' + step_script(self.jobs[job], name), encoding='utf-8', newline='\n')
        paths = {'FAKE': 'fake', 'RUNNER_TEMP': 'temp', 'GITHUB_OUTPUT': 'output', 'GITHUB_STEP_SUMMARY': 'summary'}
        environ = {**os.environ, **{key: (self.folder / value).as_posix() for key, value in paths.items()}, 'PYTHON': Path(sys.executable).as_posix(), 'VERSION': self.VERSION,
                   'REGISTRY': self.REGISTRY, 'COMPOSE_FILE': 'kairos-it.json', 'GITHUB_ACTOR': 'someone', 'GH_TOKEN': 'synthetic', 'PYTHONIOENCODING': 'utf-8', **env}
        result = subprocess.run([BASH, '--noprofile', '--norc', '-e', '-o', 'pipefail', script.as_posix()], cwd=self.folder / 'work', env=environ, capture_output=True, text=True, encoding='utf-8', timeout=120)
        text = output.read_text(encoding='utf-8')
        values = dict(re.findall(r'(?m)^(\w+)=(.*)$', text)) | {name: body.rstrip('\n') for name, body in re.findall(r'(?ms)^(\w+)<<EOF\n(.*?)^EOF$', text)}
        return result, values

    def passes(self, job, name, **env):
        result, values = self.step(job, name, **env)
        self.assertEqual(result.returncode, 0, name + '\n' + result.stdout + result.stderr)
        return values

    def zip_tested(self):
        self.passes('kairos-it', 'Render the release stack with the images of the ZIP')
        return self.passes('kairos-it', 'Record what is tested')

    def pushed(self):
        file = self.folder / 'fake/pushed'
        return file.read_text().split() if file.is_file() else []

    PUBLISH = 'Publish the five versioned tags, without replacing existing tags'
    RECORD = 'Record the digest of each tag for the Compose file of the release'
    COMPARE = 'What was published is what was tested'
    PIN = 'Render the release stack with the published digests'

    def test_a_release_goes_from_the_zip_to_the_pinned_stack(self):
        values = self.zip_tested()
        stack = json.loads((self.folder / 'work/kairos-it.json').read_text(encoding='utf-8'))
        self.assertEqual({service['image'] for service in stack['services'].values()}, {f'kairos-local/{role}:{self.VERSION}' for role in ROLES if role != 'inference'})
        self.passes('publish', self.PUBLISH, TESTED=values['tested'])
        self.assertEqual(self.pushed(), [f'{self.REGISTRY}:{self.VERSION}-{role}' for role in ROLES])
        digests = self.passes('publish', self.RECORD)['digests']
        self.passes('release-files', self.COMPARE, TESTED=values['tested'], DIGESTS=digests)
        self.passes('release-files', self.PIN, STACK=values['stack'])
        pinned = json.loads((self.folder / 'work/kairos-it.json').read_text(encoding='utf-8'))
        self.assertEqual({service['image'] for service in pinned['services'].values()},
                         {f'{self.REGISTRY}@' + line.split('@')[1] for line in digests.split() if '-inference@' not in line})
        self.assertEqual([line.split()[1].lstrip('*') for line in (self.folder / 'work/SHA256SUMS').read_text().splitlines()],
                         ['kairos-it.json', 'digests.txt', 'scripts/kairos-it.py', 'docs/contracts/kairos-mcp.json'])
        # The same version again: the tags stay as they are, and the artifacts can be made once more.
        self.passes('publish', self.PUBLISH, TESTED=values['tested'])
        self.assertEqual(len(self.pushed()), 5)
        result, _ = self.step('release-files', self.PIN, STACK='0' * 64)
        self.assertNotEqual(result.returncode, 0, 'a stack that is not the tested one')

    def test_the_backup_scripts_of_the_release_are_the_ones_of_the_zip(self):
        """`release-files` takes them from the commit: before anything is published, they must be the ones of the ZIP."""
        names = ('kairos-backup.sh', 'kairos-backup.ps1')
        for changed in (None, *names):
            with self.subTest(changed=changed):
                with zipfile.ZipFile(self.folder / f'work/kairos-{self.VERSION}-linux-amd64.zip', 'w') as archive:
                    for name in names:
                        text = (self.ROOT / 'packaging/standalone' / name).read_bytes()
                        (self.folder / 'work/packaging/standalone' / name).write_bytes(text)
                        archive.writestr(name, text + b'#' * (name == changed))
                result, _ = self.step('kairos-it', 'The backup scripts of the ZIP are the ones of this commit')
                self.assertEqual(result.returncode == 0, changed is None, result.stdout + result.stderr)

    def test_nothing_is_uploaded_if_one_image_is_not_the_tested_one(self):
        values = self.zip_tested()
        self.image('local', f'kairos-local/api:{self.VERSION}', 'another image')  # the last one of the list
        result, _ = self.step('publish', self.PUBLISH, TESTED=values['tested'])
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.pushed(), [])

    def test_an_existing_tag_with_other_content_is_refused_and_stays(self):
        values = self.zip_tested()
        for role in ('postgres', 'api'):  # the first one and the last one: every tag is compared before the first upload
            with self.subTest(role=role):
                self.image('registry', f'{self.REGISTRY}:{self.VERSION}-{role}', 'published before')
                result, _ = self.step('publish', self.PUBLISH, TESTED=values['tested'])
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f'{self.VERSION}-{role} already exists', result.stderr)
                self.assertEqual(self.pushed(), [])
                self.image('registry', f'{self.REGISTRY}:{self.VERSION}-{role}', 'image of ' + role)
        self.passes('publish', self.PUBLISH, TESTED=values['tested'])
        self.assertEqual(self.pushed(), [f'{self.REGISTRY}:{self.VERSION}-{role}' for role in ('inference', 'mcp', 'web')], 'only the ones that are missing')

    def test_a_published_image_that_is_not_the_tested_one_gives_no_artifact(self):
        values = self.zip_tested()
        self.passes('publish', self.PUBLISH, TESTED=values['tested'])
        digests = self.passes('publish', self.RECORD)['digests']
        self.image('registry', digests.split()[-1].replace(f':{self.VERSION}-api', ''), 'changed on the way')
        result, _ = self.step('release-files', self.COMPARE, TESTED=values['tested'], DIGESTS=digests)
        self.assertNotEqual(result.returncode, 0)


class ReleaseContractTests(unittest.TestCase):
    def test_each_digest_comes_from_the_published_manifest(self):
        workflow = WORKFLOW.with_name('publish-images.yml').read_text(encoding='utf-8')
        step = next(s for s in jobs(workflow)['publish'].split('      - ') if 'id: images' in s)
        registry = """digest=$(docker buildx imagetools inspect "$image" --format '{{.Manifest.Digest}}')"""
        local = """digest=$(docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$image" | grep -m1 "^$REGISTRY@sha256:" | cut -d@ -f2)"""

        def records_registry_digest(script):
            lines = [line.strip() for line in script.splitlines()]
            return ('.RepoDigests' not in script
                    and [line for line in lines if line.startswith('digest=')] == [registry]
                    and '[[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]]' in lines)

        self.assertTrue(records_registry_digest(step))
        self.assertFalse(records_registry_digest(step.replace(registry, local)))

    def test_service_key_is_read_privately_from_tmpfs(self):
        workflow = WORKFLOW.with_name('publish-images.yml').read_text(encoding='utf-8')
        job = jobs(workflow)['kairos-it']
        read = 'docker compose exec -T memory-api cat /tmp/kairos-it.key'
        transfer = read + ' > "$RUNNER_TEMP/kairos-it.key"'
        remove = 'docker compose exec -T memory-api rm -f /tmp/kairos-it.key'

        def private_transfer(script):
            # Account for every key reference, including extra reads that would reach the log.
            lines = [line.strip() for line in script.splitlines()
                     if 'kairos-it.key' in line or line.strip().startswith('umask ')]
            return lines == [
                'umask 077',
                'docker compose exec -T memory-api python -m memory_platform.admin '
                'kairos-it-provision --project kairos-ci --credential-file /tmp/kairos-it.key',
                transfer,
                remove,
                'python scripts/kairos-it.py --base-url http://127.0.0.1:15173 '
                '--project kairos-ci --credential-file "$RUNNER_TEMP/kairos-it.key"',
                'rm -f "$RUNNER_TEMP/kairos-it.key"',
            ]

        self.assertTrue(private_transfer(job))
        self.assertFalse(private_transfer(job.replace(transfer, 'docker compose cp memory-api:/tmp/kairos-it.key "$RUNNER_TEMP/kairos-it.key"')))
        self.assertFalse(private_transfer(job.replace(transfer, read)))
        self.assertFalse(private_transfer(job.replace(remove, 'cat "$RUNNER_TEMP/kairos-it.key"\n' + remove)))
        self.assertFalse(private_transfer(job.replace(remove, '')))

    def test_the_images_are_tested_before_any_tag_is_uploaded(self):
        """K-06: the job that tests uses the images of the ZIP and cannot write packages; the one that writes needs it, and runs nothing of the release."""
        workflow = WORKFLOW.with_name('publish-images.yml').read_text(encoding='utf-8')
        found = jobs(workflow)
        self.assertEqual(list(found), ['kairos-it', 'publish', 'release-files'])
        self.assertNotRegex(workflow, r'(?i)\bsecrets\s*[.\[:]|toJSON\(\s*secrets\s*\)|' + DEPLOYED)
        self.assertRegex(workflow, r'(?m)^permissions:\n  contents: read\n\n')
        granted = {name: re.search(r'(?m)^    permissions:\n((?:      .*\n)+)', block).group(1).split('\n')[:-1] for name, block in found.items()}
        self.assertEqual({name: [line.strip() for line in lines] for name, lines in granted.items()},
                         {'kairos-it': ['contents: read'], 'publish': ['contents: read', 'packages: write'], 'release-files': ['contents: read', 'packages: read']})
        self.assertRegex(found['publish'], r'(?m)^    needs: kairos-it$')
        self.assertRegex(found['release-files'], r'(?m)^    needs: \[kairos-it, publish\]$')
        for name in ('kairos-it', 'publish'):
            self.assertRegex(found[name], r"(?m)^    if: github\.repository == 'daycry/kairos' && github\.ref == 'refs/heads/main'$")
        # A status function in the `if:` of a job would run it after a failed test.
        self.assertNotRegex(''.join(line for line in workflow.splitlines(True) if re.match(r'    if:', line)), r'always|failure|cancelled')
        self.assertEqual([name for name, block in found.items() if 'docker push' in block], ['publish'])
        self.assertNotIn('docker login', found['kairos-it'])
        self.assertNotIn('docker compose', found['publish'])
        for block in found.values():
            self.assertIn('ref: ${{ github.sha }}', block)
        self.assertEqual(step_script(found['kairos-it'], VERIFY_STEP), step_script(found['publish'], VERIFY_STEP))
        self.assertIn('sha256sum --check\n', step_script(found['publish'], VERIFY_STEP))
        self.assertEqual(len(set(re.findall(r'(?ms)^          fingerprint\(\) \{\n.*?^          \}\n', workflow))), 1)
        self.assertEqual(workflow.count('fingerprint() {'), 3)

    def test_isolated_job_uses_only_the_images_of_the_zip(self):
        job = jobs(WORKFLOW.with_name('publish-images.yml').read_text(encoding='utf-8'))['kairos-it']
        self.assertIn('COMPOSE_PROJECT_NAME: kairos-it-${{ github.run_id }}', job)
        self.assertIn('COMPOSE_DISABLE_ENV_FILE:', job)
        self.assertNotRegex(job, r'(?i)\b(?:environment:|--env-file|--project-name|:latest|docker (?:build|pull)\b)|docker compose pull|\.private/')
        self.assertEqual(re.findall(r'docker run .*', job), ['docker run --detach --pull never --name "$name" --network none --read-only --tmpfs /tmp --cap-drop ALL '
                                                             '--security-opt no-new-privileges:true "kairos-local/inference:$VERSION"'])
        steps = ['sha256sum --check', 'docker image load', 'python packaging/standalone/it_stack.py --embed-stub', 'id: tested', 'docker run', 'docker compose up -d --pull never --no-build',
                 'kairos-it-provision --project kairos-ci --credential-file', 'python scripts/kairos-it.py', 'if: always()', 'docker compose down --volumes']
        positions = [job.index(step) for step in steps]
        self.assertEqual(positions, sorted(positions))

    def test_the_inference_image_must_answer_an_embedding(self):
        """The stack has a stand-in for it, so it is started on its own. Its question is asked here to a simulated service."""
        script = step_script(jobs(WORKFLOW.with_name('publish-images.yml').read_text(encoding='utf-8'))['kairos-it'], self.INFERENCE)
        self.assertRegex(script, r"(?m)^timeout \d+ docker exec -i \"\$name\" python - <<'PY'$")
        question = script.split("<<'PY'\n", 1)[1].split('\nPY\n', 1)[0]
        good = [1.0] + [0.0] * 383
        for name, vectors, passes in (('good', [good], True), ('another size', [good[:-1]], False), ('not normalized', [[1.0] * 384], False), ('none', [], False)):
            asked = []

            class Service(BaseHTTPRequestHandler):
                def do_POST(self):
                    asked.append((self.path, json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(json.dumps({'embeddings': vectors}).encode())

                def log_message(self, *_):
                    pass

            with self.subTest(case=name), ThreadingHTTPServer(('127.0.0.1', 0), Service) as server:
                Thread(target=server.serve_forever, daemon=True).start()
                result = subprocess.run([sys.executable, '-'], input=question.replace(':8090/', f':{server.server_port}/'), capture_output=True, text=True, timeout=60)
                server.shutdown()
                self.assertEqual(result.returncode == 0, passes, result.stderr)
                self.assertEqual([path for path, _ in asked], ['/api/embed'])
                self.assertEqual(asked[0][1]['model'], 'multilingual-e5-small')

    INFERENCE = 'Start the inference image without network and ask it for an embedding'

    def test_the_artifact_for_other_repositories_keeps_its_name_and_files(self):
        found = jobs(WORKFLOW.with_name('publish-images.yml').read_text(encoding='utf-8'))
        self.assertIn('steps.images.outputs.digests', found['publish'])
        self.assertIn('cat digests.txt; echo EOF; } >> "$GITHUB_OUTPUT"', found['publish'])
        job = found['release-files']
        self.assertIn('needs.publish.outputs.digests', job)
        for name in ('kairos-it', 'release-files'):
            install = next(step for step in found[name].split('      - ') if '--require-hashes' in step)
            self.assertNotIn('GH_TOKEN', install)
            self.assertRegex(install, r'PyYAML==6[.]0[.]3 --hash=sha256:[0-9a-f]{64}')
        upload = next(step for step in job.split('      - ') if 'name: kairos-it-stack\n' in step)
        self.assertEqual(re.findall(r'(?m)^            (\S+)$', upload), ['kairos-it.json', 'digests.txt', 'scripts/kairos-it.py', 'docs/contracts/kairos-mcp.json', 'SHA256SUMS'])
        self.assertIn('if-no-files-found: error', upload)
        steps = ['diff <(', 'python packaging/standalone/it_stack.py --embed-stub < digests.txt > kairos-it.json', '= "$STACK"', '> SHA256SUMS', 'name: kairos-it-stack\n']
        positions = [job.index(step) for step in steps]
        self.assertEqual(positions, sorted(positions))

    def test_the_release_check_answers_the_wizard_of_google_with_synthetic_data(self):
        """T-109: with a wrong answer the release fails its test."""
        root = WORKFLOW.parents[2]
        job = jobs(WORKFLOW.with_name('publish-images.yml').read_text(encoding='utf-8'))['kairos-it']
        self.assertNotIn('password=', job)
        script = textwrap.dedent(job.split("memory-api python - <<'PY'\n", 1)[1].split('          PY\n', 1)[0])
        spec = importlib.util.spec_from_file_location('first_run', root / 'packaging/standalone/first_run.py')
        first_run = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, 'path', [str(root / 'server'), *sys.path]):  # it imports memory_platform.generation, which its image has
            spec.loader.exec_module(first_run)
        sent = []
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(sys.modules, first_run=first_run), \
                mock.patch('urllib.request.urlopen', side_effect=lambda request, **options: sent.append(request) or mock.MagicMock()):
            first_run.CODE = Path(folder) / 'code'
            first_run.CODE.write_text('synthetic-code\n')
            exec(compile(script, 'publish-images.yml', 'exec'), {})
        request, = sent
        body = json.loads(request.data)
        first_run.configuration(body, request.get_header('Origin'))
        self.assertEqual(first_run.google_client(body)[2].rpartition('@')[2], 'example.com')
        self.assertEqual(body['code'], 'synthetic-code')

    def test_the_compose_file_of_the_release_comes_with_its_checksum(self):
        """0.5.0 was published without kairos-compose.yaml.sha256: both files leave the workflow in one artifact, checked, once the release passed its test."""
        job = jobs(WORKFLOW.with_name('publish-images.yml').read_text(encoding='utf-8'))['release-files']
        steps = ['name: What was published is what was tested', 'python packaging/standalone/bundle.py registry --digests digests.txt', 'sha256sum --check kairos-compose.yaml.sha256',
                 'name: kairos-compose\n']
        positions = [job.index(step) for step in steps]
        self.assertEqual(positions, sorted(positions))
        upload = next(step for step in job.split('      - ') if 'name: kairos-compose\n' in step)
        self.assertRegex(upload, r'/kairos-compose\.yaml\n[^\n]*/kairos-compose\.yaml\.sha256\n')
        # Who installed with the Compose file alone downloads the backup scripts from the same release (T-17).
        self.assertRegex(upload, r'/kairos-backup\.sh\n[^\n]*/kairos-backup\.ps1\n[^\n]*/kairos-backup\.sha256\n')
        self.assertIn('sha256sum --check kairos-compose.yaml.sha256 kairos-backup.sha256', job)
        self.assertIn('if-no-files-found: error', upload)

    def test_the_guide_checks_and_uploads_every_file_of_the_artifact(self):
        text = WORKFLOW.with_name('publish-images.yml').read_text(encoding='utf-8')
        files = re.findall(r'(?m)^            release/(\S+)$', text)
        check = re.search(r'sha256sum --check (.*)', jobs(text)['release-files'])[1]
        for name in ('server-install.md', 'server-install.es.md'):
            with self.subTest(guide=name):
                guide = (WORKFLOW.parents[2] / 'docs' / name).read_text(encoding='utf-8')
                self.assertEqual(sorted(re.search(r'(?m)^gh release upload \S+ (.*) --repo daycry/kairos$', guide)[1].split()), sorted(files))
                self.assertIn(f'\nsha256sum -c {check}\n', guide)

    def test_rendered_release_has_no_tags_builds_or_deployment_resources(self):
        root = WORKFLOW.parents[2]
        version = (root / 'server/VERSION').read_text().strip()
        roles = ('api', 'postgres', 'mcp', 'web', 'inference')
        registry = 'ghcr.io/daycry/kairos'
        digests = {role: 'sha256:' + str(i) * 64 for i, role in enumerate(roles)}
        lines = '\n'.join(f'{registry}:{version}-{role}@{digest}' for role, digest in digests.items())
        command = [sys.executable, 'packaging/standalone/it_stack.py', '--embed-stub']
        result = subprocess.run(command, cwd=root, input=lines, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotRegex(result.stdout, DEPLOYED)
        doc = json.loads(result.stdout)
        self.assertNotIn('name', doc)
        self.assertNotIn('secrets', doc)
        for resource in (*doc['volumes'].values(), *doc['networks'].values()):
            self.assertNotIn('name', resource)
            self.assertNotIn('external', resource)
        for name, service in doc['services'].items():
            role = name.removeprefix('memory-')
            self.assertEqual(service['image'], registry + '@' + digests.get(role, digests['api']))
            self.assertFalse({'build', 'secrets', 'env_file', 'container_name'} & service.keys())
        self.assertIn('memory_platform.tests.llm_spy', doc['services']['embed-stub']['entrypoint'])
        for name in ('memory-api', 'memory-worker'):
            self.assertEqual(doc['services'][name]['environment']['MEMORY_OLLAMA_URL'], 'http://embed-stub:11434')
        tags = re.sub('@sha256:[0-9a-f]{64}', '', lines)
        self.assertNotEqual(subprocess.run(command, cwd=root, input=tags, text=True, capture_output=True).returncode, 0)


if __name__ == '__main__':
    unittest.main()
