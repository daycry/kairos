// T-89: the three tabs of Memoria and the filter an address carries, so that a number of Inicio leads to the rows it counted.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { portal, session, admin } from './portal-fixture.mjs';

const reads = (app, start) => app.calls.filter(c => c.path.startsWith(start)).map(c => new URL(c.path, 'http://fixture').searchParams);
const asked = app => new URLSearchParams(app.location.search);
const documents = [{ document_id: 'd2', version: 3, title: 'Zeta <b>guía</b>', category: 'API', source: { uri: 'https://example.com/z' }, deleted: false },
  { document_id: 'd1', version: 1, title: 'Alfa', category: null, source: { uri: 'docs/alfa.md' }, deleted: false }, { document_id: 'd0', version: 2, title: null, category: null, source: {}, deleted: true }];
const manifest = (path, body) => path.startsWith('/v1/projects/alpha/manifest') ? { items: documents, has_more: false, next_cursor: null }
  : path === '/v1/details' ? { items: [{ ref: body.refs[0], content: 'Texto de la guía', title: 'x' }] } : undefined;

test('Memoria has three tabs: memories, rules and documents', async () => {
  const app = await portal({ route: '?view=memory', handler: manifest });
  assert.deepEqual(app.tabs(), ['Memorias', 'Reglas', 'Documentos']);
  await app.click('Documentos'); assert.equal(asked(app).get('tab'), 'documents'); assert.equal(app.document.title, 'Documentos · Memoria · Kairos');
});

test('Documentos lists the ones in force by title, as text, and opens each one', async () => {
  const app = await portal({ route: '?view=memory&tab=documents', handler: manifest });
  const [read] = reads(app, '/v1/projects/alpha/manifest?'); assert.deepEqual([...read.keys()], ['limit']);
  const cards = app.mount.querySelectorAll('.result-card'); assert.deepEqual(cards.map(c => c.querySelector('h3').textContent), ['Alfa', 'Zeta <b>guía</b>'], 'a retired one is not here');
  assert.match(cards[1].textContent, /Versión 3/); assert.match(cards[1].textContent, /https:\/\/example\.com\/z/); assert.equal(cards[1].querySelector('a'), null);
  await app.click('Zeta <b>guía</b>'); assert.match(app.dialog().textContent, /Texto de la guía/);
  assert.deepEqual(app.calls.find(c => c.path === '/v1/details').body.refs, ['documental:alpha:d2:3']);
});

test('a document, always validated, is only retired by whoever may also validate', async () => {
  for (const [permissions, offered] of [[['read', 'publish'], false], [['read', 'publish', 'validate'], true]]) {
    const app = await portal({ route: '?view=memory&tab=documents', capabilities: { ...admin, projects: { alpha: { permissions } } }, handler: manifest });
    await app.click('Zeta <b>guía</b>'); assert.equal(/Retirar este documento/.test(app.dialog().textContent), offered, permissions.join());
  }
});

test('Documentos looks in the chosen category, and a page of retired documents is not an empty project', async () => {
  const app = await portal({ route: '?view=memory&tab=documents&project=alpha&category=API', handler: manifest });
  assert.deepEqual(app.mount.querySelectorAll('.result-card').map(c => c.querySelector('h3').textContent), ['Zeta <b>guía</b>']);
  const pages = await portal({ route: '?view=memory&tab=documents', handler: path => path.includes('cursor=') ? { items: documents, has_more: false } : path.includes('/manifest') ? { items: [documents[2]], has_more: true, next_cursor: 'd0' } : undefined });
  assert.doesNotMatch(pages.mount.textContent, /Todavía no hay documentos/); await pages.click('Cargar más'); assert.equal(pages.mount.querySelectorAll('.result-card').length, 2);
  assert.match((await portal({ route: '?view=memory&tab=documents' })).mount.textContent, /Todavía no hay documentos/);
});

test('each thing is created in its tab', async () => {
  const buttons = async route => (await portal({ route })).mount.querySelectorAll('.heading-actions')[0]?.textContent ?? '';
  assert.match(await buttons('?view=memory'), /Nueva memoria/); assert.doesNotMatch(await buttons('?view=memory'), /Publicar/);
  assert.match(await buttons('?view=memory&tab=rules'), /Nueva regla/); assert.match(await buttons('?view=memory&tab=documents'), /Publicar documento/);
  assert.doesNotMatch(await buttons('?view=memory&tab=documents'), /Nueva/);
});

test('the memories and the rules are filtered by their validation in the server, and the address remembers it', async () => {
  for (const [route, start] of [['?view=memory', '/v1/notes?'], ['?view=memory&tab=rules', '/v1/rules?']]) {
    const app = await portal({ route: `${route}&filter=unverified` });
    assert.equal(app.named('validation').value, 'unverified'); assert.equal(reads(app, start).at(-1).get('validation_status'), 'unverified'); assert.match(app.mount.textContent, /Nada sin validar/);
    app.named('validation').value = 'validated'; app.named('validation').dispatchEvent(new Event('change')); await app.fill('list-filter', '');
    assert.equal(reads(app, start).at(-1).get('validation_status'), 'validated'); assert.equal(asked(app).get('filter'), 'validated'); assert.equal(app.pushed(), 0, 'choosing a state is not a step back');
    await app.travel(route); assert.equal(app.named('validation').value, ''); assert.equal(reads(app, start).at(-1).get('validation_status'), null);
  }
});

test('a filter of another view, or an invented one, changes nothing', async () => {
  const app = await portal({ route: '?view=memory&filter=needs_input' }); assert.equal(reads(app, '/v1/notes?').at(-1).get('validation_status'), null);
  const moved = await portal({ route: '?view=memory&filter=unverified' }); await moved.click('Reglas'); assert.equal(asked(moved).get('filter'), null);
});

test('Operaciones opens in the state of its address', async () => {
  const app = await portal({ route: '?view=diagnostics&filter=failed' });
  assert.equal(app.named('job-state').value, 'failed'); assert.equal(reads(app, '/v1/jobs?').at(-1).get('state'), 'failed');
});

test('Sesiones can open in one agent', async () => {
  const app = await portal({ route: '?view=sessions&filter=agent%3Acodex', handler: path => path.startsWith('/v1/sessions?') ? { items: [{ session_id: 's1', agent_id: 'codex' }] } : undefined });
  assert.equal(reads(app, '/v1/sessions?').at(-1).get('agent_id'), 'codex', 'the server filters, in every page'); assert.match(app.mount.textContent, /Solo las sesiones de\s+codex/); assert.match(app.mount.textContent, /1 elementos visibles · 1 cargados/);
});

test('Trabajo opens in a state or in a list; an open task that waits for a person counts', async () => {
  const list = (name, fields, tasks) => ({ list: name, version: 1, hash: 'h', updated_at: '2026-12-01T10:00:00Z', state: { fields, tasks } });
  const handler = path => path.startsWith('/v1/projects/alpha/team-work') ? { project: 'alpha', lists: [list('Portal', {}, { t1: { status: 'doing', needs_input: true } }), list('API', { status: 'doing' }, {}), list('Vieja', {}, { t1: { status: 'done', needs_input: true } })] } : undefined;
  const names = app => app.mount.querySelectorAll('.work-card').map(card => card.querySelector('h2').textContent);
  assert.deepEqual(names(await portal({ route: '?view=work&filter=needs_input', handler })), ['Portal']);
  assert.deepEqual(names(await portal({ route: '?view=work&filter=doing', handler })), ['Portal', 'API'], 'a list that also needs an answer is still in progress, as Inicio counts it');
  const one = await portal({ route: '?view=work&filter=list%3AAPI', handler }); assert.deepEqual(names(one), ['API']);
  assert.equal(names(await portal({ route: '?view=work&filter=otra', handler })).length, 3);
});

test('Claves opens in one credential, without the form of a new one, and leads back to all', async () => {
  const key = (id, name) => ({ id, name, kind: 'ci', project_ids: ['alpha'], scopes: ['read'], owner: { id: 'ana-id', username: 'Ana' }, expires_at: '2027-01-01T00:00:00Z' });
  const app = await portal({ route: '?view=project&tab=keys&filter=k2', capabilities: { ...admin, ...session, delegate_keys: admin.delegate_keys }, handler: path => path === '/v1/keys' ? { keys: [key('k1', 'Primera'), key('k2', 'Segunda')], items: [key('k1', 'Primera'), key('k2', 'Segunda')] } : undefined });
  assert.deepEqual(app.mount.querySelectorAll('.access-row').map(row => row.querySelector('h3').textContent), ['Segunda']); assert.equal(app.body.querySelector('#create-key'), null);
  await app.click('Ver todas las claves'); assert.equal(app.mount.querySelectorAll('.access-row').length, 2); assert.ok(app.body.querySelector('#create-key'));
  const gone = await portal({ route: '?view=project&tab=keys&filter=k9', handler: path => path === '/v1/keys' ? { keys: [], items: [] } : undefined }); assert.match(gone.mount.textContent, /ya no está/);
});
