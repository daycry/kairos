import { test } from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import { webcrypto } from 'node:crypto';
import { createDom, fixtureApi, moduleLoader } from './boundary-dom.mjs';

const command = 'docker compose -p kairos -f kairos-compose.yaml run --rm reconfigure';
const current = { managed: 'package', provider: 'openai', model: 'model-a', endpoint: null, extraction: false, answers: true, key_configured: true, applied: true, pending: null, command };
const off = { ...current, provider: 'off', model: null, answers: false, key_configured: false };
const pending = { id: 'g/7', provider: 'local', model: 'qwen3:8b', endpoint: 'http://host.docker.internal:8080/v1', extraction: true, answers: false, requested_by: 'ana', requested_at: '2026-12-24T10:00:00Z' };
const environment = { managed: 'environment', provider: null, model: 'llm-x', endpoint: null, extraction: true, answers: false, key_configured: null, applied: true, pending: null, command: null };

/** The panel by itself, as Diagnóstico will mount it. */
async function open(state, handler) {
  const { document, body, globals } = createDom(); const calls = []; const copied = [];
  const fetch = async (url, options) => {
    const call = { path: url.replace('/memory-api', ''), method: options.method, body: options.body && JSON.parse(options.body) }; calls.push(call);
    const answer = await handler?.(call) ?? state;
    return answer instanceof Response ? answer : new Response(JSON.stringify(answer));
  };
  const context = vm.createContext({ document, ...globals, Event, setTimeout, clearTimeout, fetch, Response, URL, URLSearchParams, AbortController, Intl, crypto: webcrypto, console,
    navigator: { clipboard: { async writeText(text) { copied.push(text); } } } });
  const load = moduleLoader(context);
  const panel = await load(new URL('../src/generation-panel.ts', import.meta.url)); await panel.evaluate();
  const { losesOnLeave } = (await load(new URL('../src/portal-ui.ts', import.meta.url))).namespace; const { MemoryApi } = (await load(new URL('../src/memory-api.ts', import.meta.url))).namespace;
  const target = document.createElement('div'); body.append(target); const controller = new AbortController();
  panel.namespace.mountGenerationPanel({ target, api: new MemoryApi(fetch), signal: controller.signal }); await load.settle();
  return { target, calls, copied, controller, losesOnLeave, body, ...fixtureApi(body, { settle: load.settle }), text: () => target.textContent };
}
const refused = (status, code) => new Response(JSON.stringify({ error: { code } }), { status });
const writes = app => app.calls.filter(call => call.method !== 'GET');

test('a change without an answer asks before leaving the portal, until it is read again', async () => {
  let status = 503; const app = await open(off, call => call.method === 'POST' ? refused(status, 'x') : undefined);
  await app.click('Pedir el cambio'); assert.equal(app.losesOnLeave(), true); status = 422; await app.click('Pedir el cambio'); assert.equal(app.losesOnLeave(), false);
  status = 503; await app.click('Pedir el cambio'); assert.equal(app.losesOnLeave(), true); await app.click('Actualizar'); assert.equal(app.losesOnLeave(), false);
});

test('it says what is in use and whether there is a key, and has no field for one', async () => {
  const app = await open(current);
  for (const text of ['OpenAI', 'model-a', 'Extracción: no', 'Respuestas: sí', 'Clave de API: guardada']) assert.match(app.text(), new RegExp(text));
  assert.doesNotMatch(app.text(), /Pendiente|reconfigure/);
  assert.equal(app.find(n => n.type === 'password'), undefined);
  assert.equal(app.find(n => /key|clave/i.test(n.name ?? '')), undefined);
  const without = await open(off);
  assert.match(without.text(), /Apagada/); assert.doesNotMatch(without.text(), /Clave de API: guardada/);
});

test('a change is asked for, and waits with the exact command until somebody applies it', async () => {
  let asked = false;
  const app = await open(off, call => call.method === 'POST' || asked ? (asked = true, { ...off, pending }) : undefined);
  await app.fill('generation-provider', 'local'); app.named('generation-provider').dispatchEvent(new Event('change'));
  await app.fill('generation-endpoint', ' http://host.docker.internal:8080/v1 '); await app.fill('generation-model', ' qwen3:8b ');
  await app.check('generation-extraction');
  await app.click('Pedir el cambio');
  assert.deepEqual(writes(app), [{ path: '/v1/generation/requests', method: 'POST',
    body: { provider: 'local', model: 'qwen3:8b', endpoint: 'http://host.docker.internal:8080/v1', extraction: true, answers: false } }]);
  assert.match(app.text(), /Pendiente/); assert.match(app.text(), /ana/); assert.match(app.text(), /Apagada/, 'what is in use is still there');
  assert.equal(app.named('generation-command').value, command); assert.equal(app.named('generation-command').readOnly, true);
  await app.click('Copiar orden'); assert.deepEqual(app.copied, [command]);
  assert.match(app.text(), /clave[^.]*terminal|terminal[^.]*clave/i);
});

test('only a server of one\'s own asks for its address, and turning it off asks for nothing', async () => {
  const app = await open(current);
  const choose = async value => { await app.fill('generation-provider', value); app.named('generation-provider').dispatchEvent(new Event('change')); };
  const hidden = name => { let node = app.named(name); while (node) { if (node.hidden) return true; node = node.parent; } return false; };
  assert.deepEqual(['generation-endpoint', 'generation-model'].map(hidden), [true, false]);
  await choose('local'); assert.deepEqual(['generation-endpoint', 'generation-model'].map(hidden), [false, false]);
  await choose('off'); assert.deepEqual(['generation-endpoint', 'generation-model', 'generation-answers'].map(hidden), [true, true, true]);
  await app.click('Pedir el cambio');
  assert.deepEqual(writes(app)[0].body, { provider: 'off', model: '', endpoint: '', extraction: false, answers: false });
});

test('a refused change keeps what was typed and says which field is wrong', async () => {
  const app = await open(current, call => call.method === 'POST' ? refused(422, 'invalid_generation_model') : undefined);
  await app.fill('generation-model', 'bad model');
  await app.click('Pedir el cambio');
  assert.match(app.text(), /modelo/); assert.equal(app.named('generation-model').value, 'bad model');
  assert.equal(app.find(n => n.tagName === 'button' && n.textContent === 'Pedir el cambio').disabled, false);
});

test('the change that waits is withdrawn after a confirmation', async () => {
  const app = await open({ ...current, pending }, call => call.method === 'DELETE' ? current : undefined);
  await app.click('Retirar el cambio'); assert.deepEqual(writes(app), []);
  await app.confirm('Confirmar');
  assert.deepEqual(writes(app).map(call => [call.method, call.path]), [['DELETE', '/v1/generation/requests/g%2F7']]);
  assert.doesNotMatch(app.text(), /Pendiente/);
});

test('an applied change says that Kairos restarts, and Actualizar reads again', async () => {
  let state = { ...current, applied: false };
  const app = await open(current, () => state);
  assert.match(app.text(), /reinici/);
  state = current; await app.click('Actualizar');
  assert.doesNotMatch(app.text(), /reinici/);
});

test('the advanced deployment is read only and says where it is changed', async () => {
  const app = await open(environment);
  for (const text of ['llm-x', 'MEMORY_LLM_MODEL', 'MEMORY_EXTRACT_ENABLED', 'MEMORY_CORPUS_ANSWER', 'OLLAMA_ALLOW_CHAT']) assert.match(app.text(), new RegExp(text));
  assert.equal(app.named('generation-provider'), undefined);
  assert.equal(app.find(n => n.textContent === 'Pedir el cambio'), undefined);
  assert.doesNotMatch(app.text(), /Clave de API/, 'this server does not know');
});

test('without permission it shows the refusal and no form, and after leaving nothing is painted', async () => {
  const app = await open(current, () => refused(403, 'forbidden'));
  assert.match(app.text(), /no permite/); assert.equal(app.named('generation-provider'), undefined);
  assert.match(app.find(n => n.attributes?.role === 'status').textContent, /no permite/, 'in the region that a screen reader announces');
  let answer; const late = await open(current, () => new Promise(resolve => { answer = resolve; }));
  late.controller.abort(); answer(new Response(JSON.stringify(current))); await new Promise(resolve => setImmediate(resolve));
  assert.doesNotMatch(late.text(), /model-a/);
});
