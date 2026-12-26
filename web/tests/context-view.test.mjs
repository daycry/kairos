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
