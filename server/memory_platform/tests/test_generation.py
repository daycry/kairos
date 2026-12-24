"""CA-76 (T-106): the text generation of the instance. `generation.py` checks a choice (the setup, the job `reconfigure`, the API and the console share it), says what is in use and keeps the change
that an administrator asked for until the job applies it. The API never writes the two volumes and never answers, logs or audits the key."""
import contextlib
import io
import json
import os
from pathlib import Path
import signal
import tempfile
import threading
import unittest
from unittest.mock import patch

from memory_platform import generation
from memory_platform.errors import Forbidden
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.test_access_users import UsersFixture

KEY = 'synthetic-provider-key-0123456789'
LOCAL = {'provider': 'local', 'model': 'qwen3:8b', 'endpoint': 'http://host.docker.internal:8080/v1', 'extraction': True, 'answers': False}
ASKED = {'provider': 'openai', 'model': 'model-x', 'endpoint': '', 'extraction': True, 'answers': True}


class ChoiceTests(unittest.TestCase):
    def refused(self, field, **change):
        with self.assertRaises(ValueError) as wrong:
            generation.choice(**{**LOCAL, **change})
        self.assertEqual(str(wrong.exception), field)

    def test_a_good_choice_is_normalized_and_off_carries_nothing_else(self):
        self.assertEqual(generation.choice(**{**LOCAL, 'model': ' qwen3:8b ', 'endpoint': LOCAL['endpoint'] + '/'}), LOCAL)
        self.assertEqual(generation.choice(**ASKED), ASKED)
        self.assertEqual(generation.choice(**{**ASKED, 'endpoint': 'https://unused.example.com'})['endpoint'], '', 'only `local` has an address of its own')
        self.assertEqual(generation.choice('off', 'x', 'http://unused.example.com', True, True), generation.OFF)

    def test_what_is_wrong_is_named_by_its_field_never_by_its_value(self):
        self.refused('provider', provider='other')
        for model in ('', ' ', '-x', 'a b', 'm\n', 'x' * 161, '\x1b[2J'):
            self.refused('model', model=model)
        for model in ('m-free', 'opencode/m'):
            self.refused('model', provider='opencode', model=model)
        self.refused('functions', extraction=False, answers=False)

    def test_the_address_of_a_server_never_reaches_the_host_itself_the_metadata_of_a_cloud_or_our_own_services(self):
        """The endpoint is the only one an administrator writes, and `inference` calls it from inside the stack (SSRF)."""
        for good in ('http://host.docker.internal:8080/v1', 'http://192.168.1.20:11434/v1', 'http://10.0.0.5/v1', 'https://llm.example.com/v1', 'http://[fd12:3456::1]:8080/v1', 'http://gpu-box:8000'):
            with self.subTest(good=good):
                self.assertEqual(generation.check_endpoint(good), good)
        for bad in ('', 'file:///data', 'ftp://llm.example.com', 'http://', 'http://user:pass@llm.example.com', 'https://llm.example.com/v1?key=x', 'https://llm.example.com/v1#x', 'http://llm.example.com:0',
                    'http://llm.example.com:99999', 'http://llm.example.com/\x1b[2J', 'http://llm.example.com/a b', 'http://[::1', 'http://llm.example.com/' + 'a' * 500,
                    'http://localhost:8790', 'http://LOCALHOST.:8790', 'http://a.localhost', 'http://127.0.0.1:8090', 'http://127.1:8090', 'http://0.0.0.0:8790', 'http://[::1]:8790', 'http://[::]:8790',
                    'http://169.254.169.254/latest', 'http://2852039166/latest', 'http://0xa9fea9fe/latest', 'http://169.254.43518', 'http://[::ffff:169.254.169.254]/', 'http://[fe80::1]/',
                    'http://[fd00:ec2::254]/', 'http://100.100.100.200/', 'http://168.63.129.16/', 'http://metadata.google.internal/', 'http://224.0.0.1/',
                    'http://memory-api:8790', 'http://memory-postgres:5432', 'http://memory-egress.', 'http://inference:8090'):
            with self.subTest(bad=bad), self.assertRaises(ValueError) as wrong:
                generation.check_endpoint(bad)
            self.assertEqual(str(wrong.exception), 'endpoint')

    def test_another_name_or_form_of_our_own_services_is_refused_and_a_machine_of_yours_is_not(self):
        for bad in ('memory-api.kairos_inference:8790', 'kairos-memory-api-1:8790', 'kairos_memory-api_1:8790', 'other-memory-postgres-1.other_memory-data', 'kairos-inference-1:8090', 'oidc-listener:8080', '0123456789ab:8790',
                    'ip6-localhost:8090', 'ip6-loopback', 'localhost.localdomain', 'instance-data', 'instance-data.ec2.internal', 'metadata.goog', '192.0.0.192',
                    '[64:ff9b::a9fe:a9fe]', '[64:ff9b:1::7f00:1]', '[::7f00:1]', '[::169.254.169.254]', '[2002:a9fe:a9fe::1]', '[::ffff:0:7f00:1]', '[::ffff:7f00:1]'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                generation.check_endpoint('http://' + bad)
        for good in ('memory-box:11434/v1', 'memory-server.lan:11434', 'memory-api.example.com', 'gpu_box:8000', 'gpu-inference-1:8000', 'inference.lan:8000', '[64:ff9b::c0a8:114]:8000', '[2001:db8::7f00:1]:8000'):
            with self.subTest(good=good):
                self.assertEqual(generation.check_endpoint('http://' + good), 'http://' + good)

    def test_a_key_pasted_as_the_model_or_in_the_path_is_refused_and_real_names_are_not(self):
        run = 'a1B2c3D4' * 8
        for key in ('gsk_' + run[:52], 'xai-' + run + run[:16], 'nvapi-' + 'aB3-x_9Q' * 8, 'sk-live-abc123def456', 'csk-' + run[:48], run[:32], '0123456789abcdef' * 4, 'openai/' + run[:40]):
            with self.subTest(key=key[:8]):
                self.refused('model', model=key)
        for path in ('sk-live-abc123def456', 'gsk_' + run[:52], 'sk%2Dlive%2Dabc123def456'):
            with self.subTest(path=path[:8]):
                self.refused('endpoint', endpoint='https://llm.example.com/' + path)
        for model in ('gpt-4o-mini', 'gpt-4.1-2025-04-14', 'claude-sonnet-4-5-20250929', 'anthropic/claude-3.7-sonnet:thinking', 'qwen2.5:14b-instruct-q4_K_M', 'meta-llama/Llama-4-Maverick-17B-128E-Instruct-FP8',
                      'deepseek-ai/DeepSeek-R1-Distill-Qwen-32B', 'hf.co/bartowski/Llama-3.2-3B-Instruct-GGUF:Q4_K_M', 'ft:gpt-4o-mini-2024-07-18:my-org:custom-suffix:AbCd1234', 'accounts/fireworks/models/llama-v3p1-405b-instruct',
                      'pplx-70b-online', 'xai/grok-4-fast-reasoning', 'mistralai/Mixtral-8x22B-Instruct-v0.1', 'nvidia/llama-3.1-nemotron-ultra-253b-v1', 'us.anthropic.claude-sonnet-4-20250514-v1:0', '3f2504e0-4f89-41d3-9a0c-0305e82c3301'):
            with self.subTest(model=model):
                self.assertEqual(generation.choice(**{**ASKED, 'model': model})['model'], model)
        account = 'https://api.example.com/client/v4/accounts/' + '0123456789abcdef' * 2 + '/ai/v1'
        self.assertEqual(generation.check_endpoint(account), account, 'the identifier of an account in an address is not a key')

    def test_an_event_closes_only_the_requests_that_it_saw(self):
        asked = {'id': 'B', **ASKED}
        for action, details, expected in (('applied', {'id': 'A', 'seen': 4}, False), ('applied', {'id': 'other', 'seen': 5}, True), ('applied', {'id': 'other', 'seen': 6}, True), ('applied', {'id': 'B', 'seen': 0}, True),
                                          ('applied', {'id': 'other'}, False), ('cancelled', {'id': 'A', 'seen': 4}, False), ('cancelled', {'id': 'invalid', 'seen': 5}, True)):
            with self.subTest(action=action, details=details):
                self.assertIs(generation.closed(5, asked, [json.dumps(details)]), expected)
        for text in ('', None, '[]', 'x', '{"seen": "5"}', '{"seen": null}'):
            self.assertFalse(generation.closed(5, asked, [text]))
            self.assertFalse(generation.closed(5, {'id': None}, [text]), 'one that somebody changed, without an identifier')

    def test_the_key_is_required_where_it_is_and_never_travels_in_the_clear(self):
        for provider in generation.CLOUD:
            choice = {**ASKED, 'provider': provider}
            self.assertEqual(generation.check_key(choice, f' {KEY} '), KEY)
            for key in ('', 'a b', 'x' * 2049, 'ñ'):
                with self.subTest(provider=provider, key=key[:5]), self.assertRaises(ValueError) as wrong:
                    generation.check_key(choice, key)
                self.assertEqual(str(wrong.exception), 'key')
        self.assertEqual(generation.check_key(LOCAL, ''), '')
        self.assertEqual(generation.check_key({**LOCAL, 'endpoint': 'https://llm.example.com'}, KEY), KEY)
        with self.assertRaises(ValueError) as wrong:
            generation.check_key(LOCAL, KEY)
        self.assertEqual(str(wrong.exception), 'key_http')
        self.assertEqual(generation.check_key(generation.OFF, KEY), '')

    def test_a_kept_key_never_goes_to_another_destination(self):
        """A change that a stolen session asks for must not take the key in use to an address of its choice."""
        private = {'provider': 'local', 'endpoint': 'https://llm.example.com', 'key': KEY, 'model': 'a'}
        self.assertTrue(generation.same_destination(private, {**LOCAL, 'endpoint': 'https://llm.example.com', 'model': 'b'}))
        self.assertFalse(generation.same_destination(private, {**LOCAL, 'endpoint': 'https://evil.example.com'}))
        self.assertFalse(generation.same_destination(private, ASKED))
        self.assertTrue(generation.same_destination({'provider': 'openai', 'key': KEY}, ASKED))


class InUseTests(unittest.TestCase):
    def test_the_settings_say_which_of_the_two_providers_is_in_use(self):
        old, new = {'provider': 'openai', 'key': 'old'}, {'provider': 'anthropic', 'key': 'new', 'id': 'g2'}
        for private, installed, expected in ((old, {}, old), ({**old, 'next': new}, {}, old), ({**old, 'id': 'g1', 'next': new}, {'MEMORY_GENERATION': 'g1'}, {**old, 'id': 'g1'}),
                                             ({**old, 'next': new}, {'MEMORY_GENERATION': 'g2'}, new), (new, {'MEMORY_GENERATION': 'g2'}, new)):
            with self.subTest(private=private, installed=installed):
                self.assertEqual(generation.in_use(private, installed), expected)


class Files(unittest.TestCase):
    """The two files of the package in a temporary folder."""

    def package(self, provider='openai', key=KEY, **settings):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        (root/'installed.json').write_text(json.dumps({'MEMORY_LLM_MODEL': 'model-0', 'MEMORY_EXTRACT_ENABLED': '1', 'MEMORY_CORPUS_ANSWER': 'off', **settings}))
        (root/'generation.json').write_text(json.dumps({'provider': provider, 'key': key, 'endpoint': '', 'model': 'model-0'}))
        for name, value in (('INSTALLED', root/'installed.json'), ('PROVIDER', root/'generation.json')):
            patcher = patch.object(generation, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        return root


class WatchTests(Files):
    """`reconfigure` has no Docker socket: API and worker see that the settings changed and end; their restart policy starts them with the new ones."""

    def test_nothing_is_watched_outside_the_package(self):
        self.assertIsNone(generation.watch())

    def test_the_process_ends_once_when_the_generation_changes_and_not_for_another_setting(self):
        root = self.package(MEMORY_GENERATION='g1')
        ends, turns = [], []

        def write(**settings):
            (root/'installed.json').write_text(json.dumps(settings))

        def wait(_):
            turns.append(len(turns))
            {0: lambda: write(MEMORY_GENERATION='g1', MEMORY_PUBLIC_URL='https://other.example.com'), 1: lambda: (root/'installed.json').write_text('{'),
             2: lambda: write(MEMORY_GENERATION='g2')}[turns[-1]]()
        with patch.dict(os.environ, {'MEMORY_GENERATION': 'g1'}):
            thread = generation.watch(wait=wait, end=lambda: ends.append(True))
            thread.join(10)
        self.assertFalse(thread.is_alive())
        self.assertEqual((ends, turns), ([True], [0, 1, 2]))
        self.assertTrue(thread.daemon)

    def test_the_end_is_the_one_of_docker_stop(self):
        with patch.object(os, 'kill') as kill:
            generation.end_process()
        kill.assert_called_once_with(os.getpid(), signal.SIGTERM)
        with patch.object(os, 'kill') as kill, patch.object(os, '_exit') as leave:
            generation.end_process(grace=1, wait=lambda seconds: self.assertEqual(seconds, 1))  # the API may hold an open activity stream
        kill.assert_called_once()
        leave.assert_called_once_with(0)


class GenerationRoutes(Files, UsersFixture):
    def ask(self, body, who='root-user', status=202):
        client, headers = self.session(who)
        answer = client.post('/v1/generation/requests', json=body, headers=headers)
        self.assertEqual(answer.status_code, status, answer.text)
        return answer.json()

    def state(self, who='root-user', status=200):
        client, headers = self.session(who)
        answer = client.get('/v1/generation', headers=headers)
        self.assertEqual(answer.status_code, status, answer.text)
        self.assertNotIn(KEY[:12], answer.text)
        return answer.json()

    def audited(self):
        rows = self.observer.execute("SELECT action,actor_id,resource_id FROM memory.audit_events WHERE action LIKE 'generation.%' ORDER BY id").fetchall()
        self.assertNotIn(KEY[:12], str(rows))
        return rows

    def test_the_panel_sees_what_is_in_use_and_whether_there_is_a_key_never_the_key(self):
        self.package()
        self.assertEqual(self.state(), {'managed': 'package', 'provider': 'openai', 'model': 'model-0', 'endpoint': None, 'extraction': True, 'answers': False, 'key_configured': True,
                                        'applied': True, 'pending': None, 'command': generation.COMMAND})
        self.package(provider='off', key='', MEMORY_LLM_MODEL='', MEMORY_EXTRACT_ENABLED='0')
        found = self.state()
        self.assertEqual((found['provider'], found['model'], found['key_configured'], found['extraction']), ('off', None, False, False))

    def test_only_the_global_administrator_with_a_session_reads_asks_or_cancels(self):
        self.package()
        pending = self.ask(ASKED)['pending']['id']
        token = self.store.create_key({**self.admin, 'credential_type': 'bootstrap'}, {'name': 'k', 'project_ids': ['p1'], 'scopes': ['read', 'admin']})['token']
        client, headers = self.session('bea')
        for caller, sent in ((client, headers), (self.client(), {'Authorization': 'Bearer ' + token})):
            for answer in (caller.get('/v1/generation', headers=sent), caller.post('/v1/generation/requests', json=ASKED, headers=sent),
                           caller.delete('/v1/generation/requests/' + pending, headers=sent)):
                self.assertEqual(answer.status_code, 403, answer.text)
                self.assertNotIn('model-', answer.text)
        self.assertEqual(self.client().get('/v1/generation').status_code, 401)
        root, headers = self.root()
        self.assertEqual(root.post('/v1/generation/requests', json=ASKED, headers={'Origin': headers['Origin']}).status_code, 403, 'without the CSRF token')
        self.assertEqual([row[0] for row in self.audited()], ['generation.requested'])

    def test_a_change_waits_for_the_job_and_the_api_writes_neither_volume(self):
        root = self.package()
        before = {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in root.iterdir()}
        pending = self.ask(ASKED)['pending']
        self.assertEqual({key: pending[key] for key in ASKED}, {**ASKED, 'endpoint': None})
        self.assertEqual(pending['requested_by'], 'root-user')
        found = self.state()
        self.assertEqual((found['pending'], found['model']), (pending, 'model-0'), 'what is in use has not changed')
        newer = self.ask({**LOCAL})['pending']
        self.assertEqual(self.state()['pending'], newer, 'the last one replaces the one before')
        client, headers = self.root()
        self.assertEqual(client.delete('/v1/generation/requests/' + pending['id'], headers=headers).status_code, 404, 'it is no longer the one that waits')
        self.assertIsNone(client.delete('/v1/generation/requests/' + newer['id'], headers=headers).json()['pending'])
        self.assertIsNone(self.state()['pending'])
        self.assertEqual({path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in root.iterdir()}, before)
        self.assertEqual([(row[0], row[1]) for row in self.audited()], [('generation.requested', self.admin['id'])] * 2 + [('generation.cancelled', self.admin['id'])])

    def test_a_change_that_is_applied_no_longer_waits_and_the_panel_knows_when_the_process_has_it(self):
        self.package()
        pending = self.ask(ASKED)['pending']
        self.package(MEMORY_GENERATION=pending['id'])  # cut before the job could note it: the settings say so
        found = self.state()
        self.assertEqual((found['pending'], found['applied']), (None, False), 'this process still runs with the earlier settings')
        with patch.dict(os.environ, {'MEMORY_GENERATION': pending['id']}):
            self.assertIs(self.state()['applied'], True)
        generation.applied(self.store, 'g9', generation.OFF, False, generation.last_request(self.store))
        self.package()
        self.assertIsNone(self.state()['pending'], 'the operator applied another one afterwards')
        self.assertEqual(json.loads(self.audited()[-1][2]), {'id': 'g9', 'new_key': False, 'seen': generation.last_request(self.store), **generation.OFF})

    def test_a_wrong_change_is_refused_and_a_key_is_never_accepted_nor_kept(self):
        self.package()
        with contextlib.redirect_stderr(io.StringIO()) as errors, contextlib.redirect_stdout(io.StringIO()) as output:
            for change, code in (({'provider': 'other'}, 'invalid_request'), ({'key': KEY}, 'invalid_request'), ({'model': ''}, 'invalid_generation_model'),
                                 ({'extraction': False, 'answers': False}, 'invalid_generation_functions'),
                                 ({'provider': 'local', 'endpoint': 'http://169.254.169.254/'}, 'invalid_generation_endpoint'),
                                 ({'model': 'sk-proj-' + 'a1B2' * 12}, 'invalid_generation_model')):  # a key pasted in the wrong field
                with self.subTest(change=list(change)):
                    answer = self.ask({**ASKED, **change}, status=422)
                    self.assertEqual(answer['error']['code'], code)
                    self.assertNotIn(KEY, json.dumps(answer))
        self.assertNotIn(KEY, errors.getvalue() + output.getvalue())
        self.assertEqual(self.audited(), [])

    def test_whoever_asks_or_withdraws_loses_the_role_at_the_same_time(self):
        self.package()
        pending = self.ask(ASKED)['pending']['id']
        self.make_admin('bea')
        sign_in(self.auth, 'bea', '198.51.100.72')  # another administrator that can enter: without one the role is not taken away (409)
        actor = sign_in(self.auth, 'root-user', '198.51.100.71')['actor']
        withdraw = lambda: self.store.operator_set_admin('root-user', False)['administrator']
        for name, change in (('asking', lambda: generation.request(self.store, None, actor, LOCAL)), ('withdrawing', lambda: generation.cancel(self.store, None, actor, pending))):
            with self.subTest(name):
                waited, withdrawn, refused = self.run_pair(withdraw, change, 'user.admin_withdrawn')
                self.assertEqual((waited, withdrawn, type(refused)), (True, False, Forbidden))
                self.store.operator_set_admin('root-user', True)
        self.assertEqual([row[0] for row in self.audited()], ['generation.requested'], 'neither asked nor withdrawn')

    def test_no_actor_is_never_the_console(self):
        self.package()
        for call in (lambda: generation.state(self.store, None, None), lambda: generation.request(self.store, None, None, ASKED), lambda: generation.cancel(self.store, None, None, 'x')):
            with self.assertRaises(Exception):
                call()
        self.assertEqual(self.audited(), [])

    def test_the_form_of_the_identifier_is_checked_after_the_role_and_before_the_deployment(self):
        root, headers = self.root()
        bea, theirs = self.session('bea')
        for package in (False, True):
            if package:
                self.package()
            for spoiled in ('a%00b', 'not-an-id'):
                with self.subTest(package=package, spoiled=spoiled):
                    answer = root.delete('/v1/generation/requests/' + spoiled, headers=headers)
                    self.assertEqual((answer.status_code, answer.json()['error']['code']), (422, 'invalid_id'), answer.text)
                    self.assertEqual(bea.delete('/v1/generation/requests/' + spoiled, headers=theirs).status_code, 403)

    def test_a_request_made_while_the_job_applies_another_one_still_waits(self):
        self.package()
        self.ask(ASKED)
        shown = generation.waiting(self.store)
        newer = self.ask(LOCAL)['pending']['id']
        self.package(MEMORY_GENERATION=shown['id'])
        generation.applied(self.store, shown['id'], ASKED, True, shown['seen'])
        self.assertEqual(self.state()['pending']['id'], newer)
        self.assertNotIn('seen', self.state()['pending'])
        generation.applied(self.store, 'typed', generation.OFF, False, generation.last_request(self.store))
        self.assertIsNone(self.state()['pending'], 'one typed in the terminal replaces the one that waited when it started')

    def test_a_change_in_use_without_its_event_is_noted_once(self):
        self.package()
        generation.note_in_use(self.store)
        self.assertEqual(self.audited(), [], 'the choice of the setup is not a change')
        asked = self.ask(ASKED)['pending']['id']
        self.package(MEMORY_GENERATION=asked)
        for _ in range(2):
            generation.note_in_use(self.store)
        rows = [json.loads(row[2]) for row in self.audited() if row[0] == 'generation.applied']
        self.assertEqual([(row['id'], row['new_key'], row['provider'], row['model']) for row in rows], [(asked, None, 'openai', 'model-0')], 'once, with what is in use; whether the key changed is not known')
        generation.applied(self.store, asked, ASKED, True, 0)
        self.assertEqual(len([row for row in self.audited() if row[0] == 'generation.applied']), 1)

    def test_the_advanced_deployment_is_read_only(self):
        found = self.state()
        self.assertEqual({key: found[key] for key in ('managed', 'provider', 'model', 'extraction', 'answers', 'key_configured', 'pending', 'command')},
                         {'managed': 'environment', 'provider': None, 'model': None, 'extraction': False, 'answers': False, 'key_configured': None, 'pending': None, 'command': None})
        self.assertEqual(self.ask(ASKED, status=409)['error']['code'], 'generation_managed_by_environment')
        self.assertEqual(self.audited(), [])

    def console(self, *arguments):
        from memory_platform import admin
        with patch.dict(os.environ, {'MEMORY_DSN': self.dsn}), contextlib.redirect_stdout(io.StringIO()) as output:
            admin.main(list(arguments))
        self.assertNotIn(KEY[:12], output.getvalue())
        return json.loads(output.getvalue())

    def test_the_console_shows_asks_and_cancels_like_the_panel(self):
        self.package()
        asked = self.console('generation-request', '--provider', 'openai', '--model', 'model-x', '--extraction')
        self.assertEqual((asked['status'], asked['pending']['model'], asked['pending']['answers'], asked['pending']['requested_by']), ('generation_requested', 'model-x', False, None))
        shown = self.console('generation-status')
        self.assertEqual(shown['pending'], asked['pending'])
        self.assertNotIn('applied', shown, 'a command does not run with the settings of the service')
        self.assertEqual(self.state()['pending']['id'], asked['pending']['id'])
        self.assertIsNone(self.console('generation-cancel')['pending'])
        for arguments, code in ((['generation-cancel'], 'not_found'), (['generation-request', '--provider', 'openai', '--extraction'], 'invalid_generation_model')):
            with self.subTest(arguments=arguments), self.assertRaises(SystemExit) as stop:
                self.console(*arguments)
            self.assertIn(code, str(stop.exception))

    def test_a_request_that_somebody_changed_in_the_database_is_checked_again_by_whoever_applies_it(self):
        self.package()
        self.observer.execute("INSERT INTO memory.audit_events(action,resource_id) VALUES('generation.requested',%s)", (json.dumps({'id': 'x', **LOCAL, 'endpoint': 'http://169.254.169.254'}),))
        with self.assertRaises(ValueError):
            generation.waiting(self.store)
        self.assertIsNone(self.state()['pending'])


if __name__ == '__main__':
    unittest.main()
