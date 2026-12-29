"""Checks for the standalone distribution, without connecting to any services."""
from pathlib import Path
import importlib.util
import json
import re
import sys
import unittest
import tempfile
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'server'))  # first_run.py and inference.py import memory_platform.generation, which their images have


def module(name):
    file = ROOT/'packaging'/'standalone'/(name + '.py')
    spec = importlib.util.spec_from_file_location('standalone_'+name, file)
    target = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(target)
    return target


def location(config, path):
    """The body of the location that nginx chooses for a path: the exact one, else the first regular expression, else the longest prefix. This file has no `^~`."""
    found = [(match[1] or '', match[2], config[match.end():]) for match in re.finditer(r'\blocation (?:(=|~\*|~|\^~) )?(\S+) \{', config)]
    assert not any(kind == '^~' for kind, _, _ in found)
    bodies = ([body for kind, name, body in found if kind == '=' and name == path]
              or [body for kind, name, body in found if kind in ('~', '~*') and re.search(name, path, re.I if kind == '~*' else 0)]
              or [max((name, body) for kind, name, body in found if not kind and path.startswith(name))[1]])
    end = depth = 0
    while depth >= 0:
        depth += {'{': 1, '}': -1}.get(bodies[0][end], 0)
        end += 1
    return bodies[0][:end - 1].strip()


class StandaloneTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.setup = module('first_run')
        cls.stack = module('stack')
        cls.inference = module('inference')

    def test_egress_uses_the_api_image_and_a_private_oidc_network(self):
        stack = self.stack.stack('multilingual-e5-small', 384)
        services = stack['services']
        self.assertIn('memory-egress', services['memory-api']['depends_on'])
        self.assertEqual(services['memory-egress']['image'], services['memory-api']['image'])
        self.assertTrue(stack['networks']['oidc-egress']['internal'])
        self.assertEqual({name for name, service in services.items() if 'oidc-egress' in service.get('networks', {})},
                         {'memory-api', 'memory-egress'})

    def test_docker_stop_ends_the_proxy_at_once(self):
        # As PID 1, python ignores the SIGTERM of `docker stop`, so every stop used up its grace period and ended with a SIGKILL.
        source = self.stack.yaml.safe_load((ROOT/'docker-compose.yml').read_text(encoding='utf-8'))
        for name, services in (('repository', source['services']), ('package', self.stack.stack('multilingual-e5-small', 384)['services']),
                               ('registry', self.stack.registry_stack('multilingual-e5-small', 384)['services'])):
            with self.subTest(stack=name):
                self.assertIs(services['memory-egress'].get('init'), True)
                self.assertIs(services['memory-postgres'].get('init'), True, 'as PID 1 it restarts when a health check that ran out of time ends')

    def test_isolated_volume_names_and_one_port(self):
        stack = self.stack.stack('multilingual-e5-small',384)
        self.assertNotIn('knowledge-graphs', str(stack))
        self.assertTrue(all('name' not in volume for volume in stack['volumes'].values()))
        services = stack['services']
        self.assertEqual([k for k,s in services.items() if s.get('ports')], ['memory-web'])
        self.assertIn('127.0.0.1',services['memory-web']['ports'][0])
        self.assertEqual(services['prepare']['network_mode'], 'none')
        self.assertNotIn('ollama', services)
        for name, service in services.items():
            self.assertFalse({'build','secrets'} & set(service))
            self.assertEqual('profiles' in service, name in ('configure-google', 'reconfigure'))
            self.assertEqual(service['pull_policy'], 'never')
            self.assertTrue(all(v.split(':')[0] in stack['volumes'] for v in service.get('volumes', [])))
        for role in ('worker','api','migrate'):
            env = services['memory-'+role]['environment']
            self.assertEqual(env['MEMORY_VECTOR_INDEXES'],env['MEMORY_EMBEDDING_MODEL']+':384')
            self.assertEqual(env['MEMORY_EMBED_BATCH'],'4')

    def test_registry_only_changes_image_sources_and_pull_policy(self):
        local = self.stack.stack('multilingual-e5-small', 384)
        online = self.stack.registry_stack('multilingual-e5-small', 384)
        images = set()
        for name, service in online['services'].items():
            offline = local['services'][name]
            role = offline['image'].split('/')[1].split(':')[0]
            self.assertEqual(service['image'], f'ghcr.io/daycry/kairos:{self.stack.VERSION}-{role}')
            images.add(service['image'])
            self.assertNotIn('pull_policy', service)
            offline.pop('pull_policy')
            offline['image'] = service['image']
        self.assertEqual(len(images), 5)
        self.assertEqual(online, local)

    def test_kairos_mcp_takes_the_public_url_of_the_installation(self):
        # T-56: from the settings the setup wrote. An installation that never configured Google has none, and its MCP starts all the same.
        import json, os
        mcp = self.stack.stack('multilingual-e5-small', 384)['services']['memory-mcp']
        self.assertNotIn('KAIROS_PUBLIC_URL', mcp['environment'])
        for settings, expected in (({'MEMORY_PUBLIC_URL':'https://kairos.example.com'},'https://kairos.example.com'), ({'MEMORY_COOKIE_SECURE':'0'},'')):
            with self.subTest(settings=settings), tempfile.TemporaryDirectory() as state, patch.dict('os.environ'), patch('os.execvp') as run:
                (Path(state)/'installed.json').write_text(json.dumps(settings))
                (Path(state)/'origin').write_text('http://127.0.0.1:5173\n')
                exec(mcp['entrypoint'][2].replace('/state/', Path(state).as_posix()+'/'), {})
                self.assertEqual((os.environ['KAIROS_PUBLIC_URL'], os.environ['KAIROS_ALLOWED_ORIGINS']), (expected, 'http://127.0.0.1:5173'))
                run.assert_called_once_with('python',['python','-m','kairos_mcp.app'])

    def test_nginx_routes(self):
        config = self.stack.nginx()
        self.assertIn('location = /setup/finish',config)
        self.assertIn('location = / { if (!-f /state/installed.json)',config)
        self.assertIn('location /mcp',config)
        source = (ROOT/'web/nginx.conf').read_text(encoding='utf-8')
        for path in ('= /.well-known/oauth-protected-resource', '= /.well-known/oauth-protected-resource/mcp', '= /.well-known/oauth-authorization-server', '/oauth/'):
            with self.subTest(path=path):  # as in the repository: neither the assistant nor its redirection to /setup/ touches what the OAuth clients read
                [line] = [line for line in source.splitlines() if line.strip().startswith('location %s {' % path)]
                self.assertIn(line, config.splitlines())

    def test_only_the_three_oauth_documents_of_well_known_leave_the_server(self):
        documents = ('/.well-known/oauth-protected-resource', '/.well-known/oauth-protected-resource/mcp', '/.well-known/oauth-authorization-server')
        for name, config in (('repository', (ROOT/'web/nginx.conf').read_text(encoding='utf-8')), ('package', self.stack.nginx())):
            for path in documents:
                with self.subTest(nginx=name, path=path):
                    self.assertIn('proxy_pass http://memory-api:8790;', location(config, path))
            for path in ('/.well-known', '/.well-known/', '/.well-known/openid-configuration', '/.well-known/jwks.json', '/.well-known/security.txt', '/.well-known/mcp',
                         '/.well-known/acme-challenge/token', *(path + rest for path in documents for rest in ('/', '/other', '.json')),
                         *(prefix + path for prefix in ('/memory-api', '/mcp', '/memory-api/', '/mcp/') for path in (*documents, '/.well-known', '/.well-known/', '/.well-known/openid-configuration'))):
                with self.subTest(nginx=name, path=path):
                    self.assertEqual(location(config, path), 'return 404;')
            for path, service in (('/mcp', 'memory_mcp'), ('/mcp/', 'memory_mcp'), ('/memory-api/mcp/', 'memory_api$uri'), ('/memory-api/v1/projects', 'memory_api$uri'), ('/oauth/token', 'memory-api:8790')):
                with self.subTest(nginx=name, path=path):
                    self.assertIn(f'proxy_pass http://{service};', location(config, path))

    def test_the_options_of_the_service_come_from_env_with_the_names_and_defaults_of_the_advanced_deployment(self):
        """T-96: they are written in `.env`, so the package cannot carry the value already decided. Every other `MEMORY_*` of `.env` is in the README, and only those."""
        source = self.stack.yaml.safe_load((ROOT/'docker-compose.yml').read_text(encoding='utf-8'))['services']
        services = self.stack.stack('multilingual-e5-small', 384)['services']
        seen = set()
        for name in ('memory-api', 'memory-worker'):
            for variable in self.stack.OPTIONS:
                with self.subTest(service=name, variable=variable):
                    self.assertEqual(services[name]['environment'].get(variable), source[name]['environment'].get(variable))
                    seen |= {variable} & set(services[name]['environment'])
        self.assertEqual(seen, set(self.stack.OPTIONS), 'each one reaches the service that reads it')
        self.assertEqual(services['memory-worker']['environment']['MEMORY_LEASE_SECONDS'], '${MEMORY_LEASE_SECONDS:-240}')
        for file in ('README.md', 'README.es.md'):
            with self.subTest(file=file):
                text = (ROOT/'packaging/standalone'/file).read_text(encoding='utf-8')
                table = {variable for line in text.splitlines() if line.startswith('| `MEMORY_') for variable in re.findall('`(MEMORY_[A-Z0-9_]+)`', line.split('|')[1])}
                self.assertEqual(table, set(re.findall(r'\$\{(MEMORY_[A-Z0-9_]+):', json.dumps(services))))

    def test_local_default(self):
        visible, private = self.setup.configuration({'provider':'off','key':'ignored','model':'unused','answers':'on'},
                                                     'http://127.0.0.1:5173')
        self.assertEqual(visible['MEMORY_CORPUS_ANSWER'],'off')
        self.assertEqual(visible['MEMORY_EXTRACT_ENABLED'],'0')
        self.assertEqual(visible['MEMORY_LLM_MODEL'],'')
        self.assertEqual(private['key'],'')
        self.assertEqual(visible['MEMORY_COOKIE_SECURE'],'0')

    def test_optional_providers(self):
        for kind in ('openai','anthropic','opencode','local'):
            data={'provider':kind, 'model':'example','key':'fixture','answers':'on','endpoint':'https://example.invalid/v1'}
            visible,private = self.setup.configuration(data, 'https://kairos.example')
            self.assertNotIn('fixture',str(visible))
            self.assertEqual(visible['MEMORY_COOKIE_SECURE'],'1')
            self.assertEqual(visible['MEMORY_CORPUS_ANSWER'],'on')
            body={'model':'example','messages':[{'role':'system','content':'Schema'},{'role':'user','content':'Sample'}],
                  'format':{'type':'object','properties':{}}}
            url,headers,payload=self.inference.generation_request(body, private)
            self.assertEqual(url,{'openai':'https://api.openai.com/v1/chat/completions',
                                  'anthropic':'https://api.anthropic.com/v1/messages',
                                  'opencode':'https://opencode.ai/inference/openai/v1/chat/completions',
                                  'local':'https://example.invalid/v1/chat/completions'}[kind])
            self.assertNotIn('fixture',str(payload))
            if kind == 'opencode':
                self.assertEqual(headers['Authorization'], 'Bearer fixture')
                self.assertEqual(payload['response_format']['json_schema']['schema'], body['format'])
                self.assertNotIn('store', payload)
            self.assertTrue(headers)
            self.assertEqual(payload['model'],'example')

    def test_config_validation(self):
        for data,origin in [({'provider':'off'}, 'http://remote.invalid'),
                            ({'provider':'opencode','model':'m','answers':'on'}, 'https://portal.invalid'),
                            ({'provider':'opencode','model':'m-free','key':'fixture','answers':'on'}, 'https://portal.invalid'),
                            ({'provider':'anthropic','model':'m','answers':'on'}, 'https://portal.invalid'),
                            ({'provider':'local','model':'m','answers':'on','endpoint':'file:///data'}, 'http://localhost:9000')]:
            with self.assertRaises(ValueError):
                self.setup.configuration(data,origin)

    def test_interrupted_settings_write(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)/'generation.json'
            tmp = target.with_suffix('.tmp')
            tmp.write_text('partial')
            # Keep a reference to the old inode so reuse is observable even as root.
            old = Path(folder)/'previous'
            old.hardlink_to(tmp)
            with patch.object(self.setup.os, 'fchmod', create=True):
                self.setup.atomic(target, 'complete', 0o400)
            self.assertEqual(target.read_text(), 'complete')
            self.assertEqual(old.read_text(), 'partial')
            self.assertFalse(tmp.exists())

    def test_opencode_proxy(self):
        client = TestClient(self.inference.app)
        body = {'model': 'kimi-k3', 'format': {'type': 'object'},
                'messages': [{'role': 'user', 'content': 'Fixture'}]}
        settings = '{"model":"kimi-k3","provider":"opencode","key":"fixture"}'
        response = {'choices': [{'finish_reason': 'stop', 'message': {'content': '{}'}}]}
        with (patch.object(Path, 'exists', return_value=True),
              patch.object(Path, 'read_text', return_value=settings),
              patch.object(httpx.AsyncClient, 'post') as post):
            post.return_value = httpx.Response(200, json=response)
            self.assertEqual(client.post('/api/chat', json=body).json()['message']['content'], '{}')
            self.assertEqual(post.await_args.args[0], 'https://opencode.ai/inference/openai/v1/chat/completions')
            post.return_value = httpx.Response(429, text='private response', headers={'Retry-After': '60'})
            error = client.post('/api/chat', json=body)
            self.assertEqual(error.status_code, 429)
            self.assertEqual(error.headers['Retry-After'], '60')
            self.assertNotIn('private response', error.text)
            self.assertEqual(client.post('/api/chat', json=dict(body, model='another')).status_code, 503, 'a worker that has not restarted yet after `reconfigure` tries its job again')
            self.assertEqual(post.await_count, 2)

    def test_inference_takes_the_provider_that_the_settings_name(self):
        # CA-76: while `reconfigure` writes, generation.json holds the provider in use and the next one; the rename of installed.json changes from one to the other.
        old = {'model': 'old', 'provider': 'openai', 'key': 'fixture-old', 'endpoint': ''}
        new = {'model': 'new', 'provider': 'local', 'key': '', 'endpoint': 'http://llm.example.com/v1', 'id': 'g2'}
        for settings, model, url, other in (({}, 'old', 'https://api.openai.com/v1/chat/completions', 'new'), ({'MEMORY_GENERATION': 'g2'}, 'new', 'http://llm.example.com/v1/chat/completions', 'old')):
            files = {'installed.json': json.dumps(settings), 'generation.json': json.dumps({**old, 'next': new})}
            with (self.subTest(model=model), patch.object(Path, 'exists', return_value=True), patch.object(Path, 'read_text', lambda path, **_: files[path.name]),
                  patch.object(httpx.AsyncClient, 'post') as post):
                post.return_value = httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': '{}'}}]})
                client = TestClient(self.inference.app)
                body = {'format': {'type': 'object'}, 'messages': [{'role': 'user', 'content': 'Fixture'}]}
                self.assertEqual(client.post('/api/chat', json={**body, 'model': other}).status_code, 503)
                post.assert_not_awaited()
                self.assertEqual(client.post('/api/chat', json={**body, 'model': model}).status_code, 200)
                self.assertEqual(post.await_args.args[0], url)
                self.assertEqual('fixture-old' in str(post.await_args), model == 'old', 'the key never goes to the other provider')

    def test_generation_contract(self):
        anthropic={'stop_reason':'tool_use','content':[{'type':'tool_use','name':'submit_result','input':{'answer':'ok'}}],
                   'usage':{'input_tokens':7,'output_tokens':3}}
        openai={'choices':[{'finish_reason':'stop','message':{'content':'{"answer": "ok"}'}}],
                'usage':{'prompt_tokens':7,'completion_tokens':3}}
        a=self.inference.generation_result(anthropic,'anthropic')
        b=self.inference.generation_result(openai,'openai')
        self.assertEqual(a,b)
        self.assertEqual(self.inference.generation_result(openai,'opencode'),b)
        self.assertTrue(a['done'])
        self.assertEqual(a['prompt_eval_count'],7)
        openai['choices'][0]['finish_reason']='length'
        with self.assertRaises(ValueError):
            self.inference.generation_result(openai,'openai')


if __name__ == '__main__':
    unittest.main()
