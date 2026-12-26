// K-09: the context is made to be taken to an agent, and the category is one of those that exist.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { portal, session } from './portal-fixture.mjs';

const text = 'Usar <b>una cola</b>.\n\nFuente: PR 12 · «ñ»';
const context = async (options = {}) => {
  const app = await portal({ route: '?view=search&tab=context&project=alpha', ...options, handler: async (path, ...rest) => await options.handler?.(path, ...rest) ?? (path === '/v1/context' ? { items: [], context: text, backends: {}, partial: false } : undefined) });
  app.named('q').value = 'preparar tarea'; await app.click('Preparar contexto para la tarea'); return app;
};
const said = app => app.find(node => node.className === 'context-text panel').querySelector('.form-status');

test('the context is copied whole with one button, which says so', async () => {
  const app = await context(); const copied = []; app.context.navigator.clipboard.writeText = async value => { copied.push(value); };
  await app.click('Copiar'); assert.deepEqual(copied, [text]); assert.match(said(app).textContent, /Contexto copiado/); assert.equal(said(app).getAttribute('role'), 'status');
});

test('without the clipboard, or when it refuses, the text is left selected and the page says how to go on', async () => {
  for (const clipboard of [undefined, { async writeText() { throw new Error('denied'); } }]) {
    const app = await context(); app.context.navigator.clipboard = clipboard; let selected; app.context.getSelection = () => ({ selectAllChildren: node => { selected = node; } });
    await app.click('Copiar'); assert.equal(selected.textContent, text); assert.match(said(app).textContent, /seleccionado.*Copiar/);
  }
});

test('the category is chosen from the ones of the projects in view, once each', async () => {
  const projects = [{ id: 'alpha', title: 'Alfa', categories: ['Diseño', 'API'] }, { id: 'beta', title: 'Beta', categories: ['API', 'Datos'] }];
  const open = route => portal({ route, capabilities: { ...session, projects: { alpha: { permissions: ['read'] }, beta: { permissions: ['read'] } } }, handler: path => path === '/v1/projects' ? { projects } : undefined });
  const offered = app => app.named('category').querySelectorAll('option').map(option => option.value);
  assert.deepEqual(offered(await open('?view=search&tab=context')), ['', 'API', 'Datos', 'Diseño']); assert.deepEqual(offered(await open('?view=search&tab=context&project=alpha')), ['', 'API', 'Diseño']);
  // One that the address or the draft brings and is not there any more is still what is asked for.
  const old = await open('?view=search&project=alpha&category=Antigua'); assert.ok(offered(old).includes('Antigua')); assert.equal(old.named('category').value, 'Antigua');
  await old.fill('q', 'algo'); await old.submit('q'); assert.deepEqual(old.calls.find(call => call.path === '/v1/search').body.categories, ['Antigua']);
  await old.click('Limpiar filtros'); await old.fill('q', 'algo'); await old.submit('q'); assert.deepEqual(old.calls.filter(call => call.path === '/v1/search').at(-1).body.categories, []);
});

const measuring = { ...session, features: { observation_state: true, usage: true } };
const index = '[episodic:alpha:1:1] <i>Cola</i> · 2026-12-20 · validated · ~120 tokens\n  Usa "leases"…\n';
const answer = (more = {}) => ({ items: [], backends: { episodic: { status: 'ok' } }, partial: false, context: index, warnings: [], truncated: false,
  budget: { max_tokens: 1000, estimated_tokens: 640, chars_per_token: 2, split: { recent: { items: 1, tokens: 60 }, validated: { items: 3, tokens: 210 }, relevant: { items: 0, tokens: 0 } } }, ...more });
const budgeted = async (more, budget = '1000') => {
  const app = await portal({ route: '?view=search&tab=context&project=alpha', capabilities: measuring, handler: path => path === '/v1/context' ? answer(more) : undefined });
  app.named('budget').value = budget; await app.fill('q', 'preparar tarea'); await app.submit('q'); return app;
};
const words = node => node.textContent.replace(/\s+/g, ' ');

test('with a budget the page says what the text takes and how it is shared out, and copies that same text', async () => {
  const app = await budgeted(); const { body } = app.calls.find(call => call.path === '/v1/context');
  assert.equal(body.max_tokens, 1000); assert.equal('max_chars' in body, false, 'the default of the server holds any budget');
  assert.match(words(app.mount), /la respuesta entera ocupa unos 640 tokens de los 1000.*Lo que copias aquí son unos 270/); assert.match(words(app.mount), /Reciente: 1 \(unos 60 tokens\)/); assert.match(words(app.mount), /Validado: 3 \(unos 210 tokens\)/); assert.match(words(app.mount), /Relevante para tu tarea: nada/);
  assert.doesNotMatch(words(app.mount), /0 resultados|No hay coincidencias|No ha cabido todo/); assert.equal(app.mount.querySelectorAll('i').length, 0);
  const copied = []; app.context.navigator.clipboard.writeText = async value => { copied.push(value); }; await app.click('Copiar'); assert.deepEqual(copied, [index]);
});

test('what did not fit is said, and an empty context is not a text to copy', async () => {
  assert.match(words((await budgeted({ truncated: true })).mount), /No ha cabido todo/);
  const app = await budgeted({ context: '' }); assert.match(words(app.mount), /No hay coincidencias/); assert.equal(app.find(node => node.textContent === 'Copiar'), undefined);
});

test('without a limit the request is the one of always, and a server that does not know the budget is not asked for it', async () => {
  const app = await budgeted({}, ''); const { body } = app.calls.find(call => call.path === '/v1/context'); assert.equal('max_tokens' in body, false); assert.equal(body.max_chars, 12000);
  const old = await context(); assert.equal(old.named('budget'), undefined); assert.equal('max_tokens' in old.calls.find(call => call.path === '/v1/context').body, false);
  assert.equal((await portal({ route: '?view=search', capabilities: measuring })).named('budget'), undefined, 'it is of the context, not of the search');
});

test('Limpiar filtros also takes the budget back to the whole texts', async () => {
  const app = await budgeted(); await app.click('Limpiar filtros'); assert.equal(app.named('budget').value, '');
});

test('the budget chosen is still there after a look at Buscar', async () => {
  const app = await budgeted(); await app.click('Buscar'); await app.click('Contexto'); assert.equal(app.named('budget').value, '1000');
});
