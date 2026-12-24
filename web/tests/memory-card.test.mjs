// T-89 (CA-61, E2E-09): the only card of a memory. The whole portal runs, so each case opens it the way a person does.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { all } from './boundary-dom.mjs';
import { portal, session } from './portal-fixture.mjs';

const id = '11111111-1111-4111-8111-111111111111';
const facts = [{ subject: 'cola', predicate: 'usa', object: 'leases', evidence_quote: 'usa leases' }];
const stored = { title: 'La cola usa leases', content: 'La cola usa leases con fencing.', problem: 'Dos procesos a la vez', correction: 'Usar fencing', evidence: ['PR 12'], category: 'Arquitectura',
  tags: ['capture:summary', 'uno,dos'], source: { uri: 'https://example.com/pr/12' }, facts, validation_status: 'unverified', validated_by: 'someone', provenance: { model: 'x' } };
/** The server with one memory of three versions; `POST /v1/events` writes the next one. */
function memory({ item = {}, chain = [], reply } = {}) {
  let version = 3; let current = { ...stored, ...item }; const sent = [];
  const version_of = (v, now) => ({ version: v, current: v === now, event_type: 'learning', agent_id: v === 1 ? 'codex' : 'claude-code', session_id: 'sesión/7', occurred_at: `2026-12-0${v}T10:00:00Z`,
    title: v === now ? current.title : `Título de v${v}`, content: v === now ? current.content : `Contenido de v${v}`, category: null, tags: [], validation_status: v === now ? current.validation_status : 'observed' });
  const row = () => ({ ...current, project_id: 'alpha', item_id: id, version, event_type: 'learning', agent_id: 'claude-code', session_id: 'sesión/7', occurred_at: '2026-12-03T10:00:00Z', ref: `episodic:alpha:${id}:${version}`, layer: 'episodic' });
  return { sent, handler: async (path, body, options) => {
    const route = path.split('?')[0];
    if (route === '/v1/notes' || route === '/v1/rules') return { items: [row()], has_more: false };
    if (route === '/v1/search') return { items: [{ ...row(), excerpt: 'La cola', validation_status: current.validation_status }], backends: {}, partial: false };
    if (route === '/v1/sessions') return { items: [{ session_id: 'sesión/7', project_id: 'alpha', agent_id: 'codex' }] };
    if (route === '/v1/graph') return { nodes: [{ id: row().ref, ref: row().ref, name: current.title, type: 'memory', project_id: 'alpha' }], links: [], stats: { nodes: 1, links: 0, memories: 1, documents: 0, entities: 0 } };
    if (route === `/v1/notes/${id}/versions`) return { project_id: 'alpha', item_id: id, superseded_by: null, has_more: false, chain, versions: Array.from({ length: version }, (_, i) => version_of(version - i, version)) };
    if (route === '/v1/projects/alpha/observations/get') return { items: [{ ...current, id, version, type: 'learning', session_id: 'sesión/7', occurred_at: '2026-12-03T10:00:00Z' }], states: [{ id, state: 'live' }] };
    if (route === '/v1/events') {
      sent.push(body); const answer = await reply?.(body, sent.length); if (answer) return answer;
      version = body.version; current = { ...body.payload }; return { event_id: body.event_id, item_id: body.item_id, version, status: 'accepted', jobs: [] };
    }
  } };
}
const words = node => node.textContent.replace(/\s+/g, ' ');
const visible = node => !node || !node.hidden && visible(node.parent);
const labels = scope => all(scope).filter(n => n.tagName === 'button' && visible(n)).map(n => n.textContent);
const permissions = (...list) => ({ ...session, projects: { alpha: { permissions: list } } });
const openFrom = async (route, server, options = {}) => { const app = await portal({ route, handler: server.handler, ...options }); await app.click(stored.title); return app; };

test('the same card opens from Memoria, Reglas, Buscar, Sesiones and the map', async () => {
  const seen = new Map();
  for (const [name, route, before] of [['memoria', '?view=memory'], ['reglas', '?view=memory&tab=rules'], ['buscar', '?view=search', async app => { app.named('q').value = 'cola'; await app.submit('q'); }],
    ['sesiones', '?view=sessions', app => app.click('Ver memoria de esta sesión')], ['mapa', '?view=search&tab=map']]) {
    const server = memory(); const app = await portal({ route, handler: server.handler }); await before?.(app); await app.click(stored.title);
    const card = app.body.querySelectorAll('.memory-card').at(-1); assert.ok(card, name); seen.set(name, words(card));
  }
  assert.equal(new Set(seen.values()).size, 1, JSON.stringify([...seen]));
  const card = seen.get('memoria');
  for (const said of ['Sin validar', 'Versión 3', 'Dos procesos a la vez', 'Usar fencing', 'con fencing', 'PR 12', 'codex', 'sesión/7', 'v3', 'v2', 'v1', 'Validar', 'Corregir', 'Retirar']) assert.ok(card.includes(said), said);
});

test('the list says little of each memory, and what it says is text', async () => {
  const server = memory({ item: { title: '<img src=x onerror=alert(1)>', content: '<b>uno</b> '.repeat(400) } });
  const app = await portal({ route: '?view=memory', handler: server.handler });
  const row = app.mount.querySelectorAll('.memory-row')[0];
  assert.ok(row.textContent.length < 700, 'a list is not the place of the whole text'); assert.match(row.textContent, /<b>uno<\/b>/);
  assert.equal(all(row).some(n => ['b', 'img', 'a'].includes(n.tagName)), false);
  assert.deepEqual(labels(row), ['<img src=x onerror=alert(1)>'], 'the actions are in the card, once');
});

test('nothing a memory says is a link, also when its source is an address', async () => {
  const app = await openFrom('?view=memory', memory({ item: { evidence: ['https://example.com/evidencia'], content: 'https://example.com/contenido' } }));
  assert.match(app.dialog().textContent, /https:\/\/example\.com\/pr\/12/); assert.match(app.dialog().textContent, /https:\/\/example\.com\/evidencia/);
  assert.equal(all(app.dialog()).some(n => n.tagName === 'a'), false);
});

test('the history shows the text of each version and says which one is in force; an old one has no actions', async () => {
  const app = await openFrom('?view=memory', memory());
  const press = async name => { await app.confirm(name); return app.dialog(); };
  assert.match((await press('v1')).textContent, /Contenido de v1/); assert.match(app.dialog().textContent, /versión 1.*vigente es la 3/i);
  assert.doesNotMatch(app.dialog().textContent, /con fencing/);
  assert.equal(labels(app.dialog()).some(text => ['Validar', 'Corregir', 'Retirar'].includes(text)), false);
  assert.equal(app.find(n => n.textContent === 'v1' && n.tagName === 'button').getAttribute('aria-pressed'), 'true');
  assert.match((await press('v3')).textContent, /con fencing/); assert.ok(labels(app.dialog()).includes('Validar'));
});

test('Validar writes the next version with the whole memory and without the form', async () => {
  const server = memory(); const app = await openFrom('?view=memory', server);
  await app.confirm('Validar'); assert.equal(server.sent.length, 0, 'it asks before'); assert.match(app.dialog().textContent, /versión 4/);
  assert.equal(app.named('title'), undefined); assert.equal(app.named('content'), undefined);
  await app.confirm('Confirmar validación');
  assert.equal(server.sent.length, 1); const [event] = server.sent;
  assert.equal(event.item_id, id); assert.equal(event.version, 4); assert.equal(event.event_type, 'learning'); assert.equal(event.session_id, 'sesión/7'); assert.equal(event.agent_id, 'Ana');
  const { validated_by, provenance, ...kept } = stored;
  assert.deepEqual(event.payload, { ...kept, tags: ['uno,dos'], validation_status: 'validated' }, 'nothing is lost; what only the server writes is not sent, nor the mark of an automatic capture');
  assert.match(app.dialog().textContent, /Validada/); assert.match(words(app.dialog()), /v4.*v3.*v2.*v1/); assert.equal(labels(app.dialog()).includes('Validar'), false);
  assert.match(app.mount.querySelectorAll('.memory-row')[0].textContent, /Validado/, 'the list behind is read again');
});

test('after a change made from Buscar the results are asked again, and the live activity does not throw them away', async () => {
  const server = memory(); const app = await portal({ route: '?view=search&project=alpha', handler: server.handler }); const asked = () => app.calls.filter(c => c.path === '/v1/search').length;
  app.named('q').value = 'cola'; await app.submit('q'); await app.click(stored.title); await app.confirm('Validar'); await app.confirm('Confirmar validación'); await app.confirm('Cerrar');
  assert.equal(asked(), 2); assert.match(app.mount.querySelectorAll('.result-card')[0].textContent, /Validado/);
  app.streams[0].emit('activity', { event_id: 'e1', project_id: 'alpha' }, 'c1'); await app.fill('q', 'cola'); assert.equal(asked(), 2, 'it waits for the person');
  await app.click('Actualizar vista'); assert.equal(asked(), 3); assert.equal(app.named('q').value, 'cola'); await app.click('Salir');
});

test('a memory without evidence asks for it, and for nothing else', async () => {
  const server = memory({ item: { evidence: undefined } }); const app = await openFrom('?view=memory', server);
  await app.confirm('Validar'); await app.confirm('Confirmar validación');
  assert.equal(server.sent.length, 0); assert.match(app.dialog().textContent, /Indica en qué te basas/);
  await app.fill('evidence', 'Prueba 7\n\nPrueba 8'); await app.confirm('Confirmar validación');
  assert.deepEqual(server.sent[0].payload.evidence, ['Prueba 7', 'Prueba 8']);
});

test('a lost answer is retried with the same event; a refusal lets the person start again', async () => {
  const lost = memory({ reply: (_, times) => { if (times === 1) throw new TypeError('lost'); } }); let app = await openFrom('?view=memory', lost);
  await app.confirm('Validar'); await app.confirm('Confirmar validación'); await app.confirm('Reintentar el mismo envío');
  assert.equal(lost.sent.length, 2); assert.deepEqual(lost.sent[0], lost.sent[1]);
  const stale = memory({ reply: (_, times) => times === 1 ? Response.json({ error: { code: 'conflict' } }, { status: 409 }) : undefined }); app = await openFrom('?view=memory', stale);
  await app.confirm('Validar'); await app.confirm('Confirmar validación');
  assert.match(app.dialog().textContent, /ya cambió/); await app.confirm('Confirmar validación');
  assert.notEqual(stale.sent[0].event_id, stale.sent[1].event_id);
});

test('each action is offered only to whoever may do it', async () => {
  const offered = async (capabilities, item, more) => labels((await openFrom('?view=memory', memory({ item }), { capabilities, ...more })).dialog()).filter(text => ['Validar', 'Corregir', 'Retirar'].includes(text));
  assert.deepEqual(await offered(permissions('read')), []);
  assert.deepEqual(await offered(permissions('read', 'validate')), []);
  assert.deepEqual(await offered(permissions('read', 'write')), ['Corregir', 'Retirar']);
  assert.deepEqual(await offered(permissions('read', 'write', 'validate')), ['Validar', 'Corregir', 'Retirar']);
  assert.deepEqual(await offered(permissions('read', 'write'), { validation_status: 'validated' }), [], 'the server asks `validate` to change a validated memory');
  assert.deepEqual(await offered(permissions('read', 'write', 'validate'), { validation_status: 'validated' }), ['Corregir', 'Retirar']);
});

test('with the capture off only Retirar is left, and the card says why', async () => {
  const server = memory(); const app = await portal({ route: '?view=memory', handler: (path, ...rest) => path === '/v1/projects' ? { projects: [{ id: 'alpha', title: 'Alfa', capture_mode: 'off' }] } : server.handler(path, ...rest) });
  await app.click(stored.title);
  assert.deepEqual(labels(app.dialog()).filter(text => ['Validar', 'Corregir', 'Retirar'].includes(text)), ['Retirar']); assert.match(app.dialog().textContent, /captura está desactivada/);
});

test('Retirar asks first and sends only a withdrawal', async () => {
  const server = memory(); const app = await openFrom('?view=memory', server);
  await app.confirm('Retirar'); assert.equal(server.sent.length, 0); await app.confirm('Cancelar'); assert.equal(labels(app.dialog()).includes('Confirmar retirada'), false);
  await app.confirm('Retirar'); await app.confirm('Confirmar retirada');
  assert.equal(server.sent[0].event_type, 'delete'); assert.equal(server.sent[0].version, 4); assert.equal(server.sent[0].payload.content, '');
  assert.match(app.dialog().textContent, /Retirada recibida/); assert.equal(labels(app.dialog()).some(text => ['Validar', 'Corregir', 'Retirar'].includes(text)), false);
});

test('Corregir opens the form with what is stored, keeps the facts whose quote is still there and drops the rest', async () => {
  const server = memory({ item: { facts: [...facts, { subject: 'a', predicate: 'b', object: 'c', evidence_quote: 'con fencing' }] } }); const app = await openFrom('?view=memory', server);
  await app.confirm('Corregir'); assert.equal(app.named('title').value, stored.title); assert.equal(app.named('evidence').value, 'PR 12');
  app.named('content').value = 'La cola usa leases.'; await app.submit('title');
  assert.equal(server.sent[0].version, 4); assert.deepEqual(server.sent[0].payload.facts, facts); assert.deepEqual(server.sent[0].payload.tags, ['uno,dos']);
});

test('the session is a way to Sesiones, asked by its identifier to the server', async () => {
  const app = await openFrom('?view=memory', memory());
  await app.confirm('sesión/7'); assert.equal(app.dialog(), undefined); assert.equal(app.document.title, 'Sesiones · Kairos');
  const read = new URL(app.calls.filter(c => c.path.startsWith('/v1/sessions?')).at(-1).path, 'http://fixture').searchParams;
  assert.equal(read.get('session_id'), 'sesión/7'); assert.equal(read.get('project_id'), 'alpha');
  await app.click('Ver todas las sesiones'); assert.equal(new URL(app.calls.at(-1).path, 'http://fixture').searchParams.get('session_id'), null);
});

test('a memory another one replaced says so, leads to it and offers nothing', async () => {
  const next = '22222222-2222-4222-8222-222222222222';
  const server = memory(); const app = await portal({ route: '?view=memory', handler: (path, ...rest) => path.includes('/observations/get') ? { items: [], states: [{ id, state: 'superseded', superseded_by: next }] }
    : path.startsWith(`/v1/notes/${id}/versions`) ? server.handler(path).then(answer => ({ ...answer, superseded_by: next, chain: [{ item_id: next, title: 'La nueva', relation: 'newer', distance: 1, version: 1, validation_status: 'observed' }] })) : server.handler(path, ...rest) });
  await app.click(stored.title);
  assert.match(app.dialog().textContent, /Otra memoria la sustituye/); assert.equal(labels(app.dialog()).some(text => ['Validar', 'Corregir', 'Retirar'].includes(text)), false);
  await app.confirm('La nueva'); assert.ok(app.calls.some(c => c.path.startsWith(`/v1/notes/${next}/versions?`)));
});

test('a part that fails says so and leaves the other; a memory that is gone is not an error of the portal', async () => {
  const server = memory(); const broken = part => portal({ route: '?view=memory', handler: (path, ...rest) => path.includes(part) ? new Response('{}', { status: 503 }) : server.handler(path, ...rest) });
  let app = await broken('/versions'); await app.click(stored.title);
  assert.match(app.dialog().textContent, /con fencing/); assert.match(app.dialog().textContent, /historial no se pudo cargar/i); assert.ok(labels(app.dialog()).includes('Validar'));
  app = await broken('/observations/get'); await app.click(stored.title);
  assert.match(app.dialog().textContent, /con fencing/); assert.equal(labels(app.dialog()).includes('Validar'), false, 'without the whole memory the next version would lose a part of it'); assert.ok(labels(app.dialog()).includes('Volver a intentar'));
  app = await portal({ route: '?view=memory', handler: (path, ...rest) => /versions|observations/.test(path) ? Response.json({ error: { code: 'not_found' } }, { status: 404 }) : server.handler(path, ...rest) });
  await app.click(stored.title); assert.match(app.dialog().textContent, /ya no está/);
});
