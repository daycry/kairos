// T-89 (CA-61, E2E-09): the only card of a memory. The whole portal runs, so each case opens it the way a person does.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import { all, createDom, moduleLoader, tick } from './boundary-dom.mjs';
import { leaving, portal, session } from './portal-fixture.mjs';

const id = '11111111-1111-4111-8111-111111111111';
const facts = [{ subject: 'cola', predicate: 'usa', object: 'leases', evidence_quote: 'usa leases' }];
const stored = { title: 'La cola usa leases', content: 'La cola usa leases con fencing.', problem: 'Dos procesos a la vez', correction: 'Usar fencing', evidence: ['PR 12'], category: 'Arquitectura',
  tags: ['capture:summary', 'uno,dos'], source: { uri: 'https://example.com/pr/12' }, facts, validation_status: 'unverified', validated_by: 'someone', provenance: { model: 'x' } };
/** The server with one memory of three versions; `POST /v1/events` writes the next one. */
function memory({ item = {}, chain = [], reply, derived } = {}) {
  let version = 3; let current = { ...stored, ...item }; const sent = [];
  /** Somebody else writes the next version meanwhile. */
  const overtake = more => { version++; current = { ...current, ...more }; };
  const version_of = (v, now) => ({ version: v, current: v === now, event_type: 'learning', agent_id: v === 1 ? 'codex' : 'claude-code', session_id: 'sesión/7', occurred_at: `2026-12-0${v}T10:00:00Z`,
    title: v === now ? current.title : `Título de v${v}`, content: v === now ? current.content : `Contenido de v${v}`, category: null, tags: [], validation_status: v === now ? current.validation_status : 'observed' });
  const row = () => ({ ...current, project_id: 'alpha', item_id: id, version, event_type: 'learning', agent_id: 'claude-code', session_id: 'sesión/7', occurred_at: '2026-12-03T10:00:00Z', ref: `episodic:alpha:${id}:${version}`, layer: 'episodic' });
  return { sent, overtake, handler: async (path, body, options) => {
    const route = path.split('?')[0];
    if (route === '/v1/notes' || route === '/v1/rules') return { items: [row()], has_more: false };
    if (route === '/v1/search') return { items: [{ ...row(), excerpt: 'La cola', validation_status: current.validation_status }], backends: {}, partial: false };
    if (route === '/v1/sessions') return { items: [{ session_id: 'sesión/7', project_id: 'alpha', agent_id: 'codex' }] };
    if (route === '/v1/graph') return { nodes: [{ id: row().ref, ref: row().ref, name: current.title, type: 'memory', project_id: 'alpha' }], links: [], stats: { nodes: 1, links: 0, memories: 1, documents: 0, entities: 0 } };
    if (route === `/v1/notes/${id}/versions`) return { project_id: 'alpha', item_id: id, superseded_by: null, has_more: false, chain, derived, versions: Array.from({ length: version }, (_, i) => version_of(version - i, version)) };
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

test('a validation stored without an answer ends by itself when the live activity brings it', async () => {
  const server = memory({ reply: (_, times) => { if (times === 1) throw new TypeError('lost'); } }); const app = await openFrom('?view=memory&project=alpha', server);
  const leaving = () => { const event = Object.defineProperty(new Event('beforeunload', { cancelable: true }), 'returnValue', { writable: true, value: true }); app.context.window.dispatchEvent(event); return event.defaultPrevented; };
  await app.confirm('Validar'); await app.confirm('Confirmar validación'); assert.equal(leaving(), true); app.streams.at(-1).emit('activity', { event_id: server.sent[0].event_id, project_id: 'alpha' }, 'c1'); await tick(); await tick();
  assert.equal(server.sent.length, 1); assert.equal(labels(app.dialog()).includes('Reintentar el mismo envío'), false); assert.equal(leaving(), false); assert.doesNotMatch(app.mount.textContent, /actividad nueva/i);
});
test('a lost answer is retried with the same event; a refusal lets the person start again', async () => {
  const lost = memory({ reply: (_, times) => { if (times === 1) throw new TypeError('lost'); } }); let app = await openFrom('?view=memory', lost);
  await app.confirm('Validar'); await app.confirm('Confirmar validación'); await app.confirm('Reintentar el mismo envío');
  assert.equal(lost.sent.length, 2); assert.deepEqual(lost.sent[0], lost.sent[1]);
  const refused = memory({ reply: (_, times) => times === 1 ? Response.json({ error: { code: 'validation_error' } }, { status: 422 }) : undefined }); app = await openFrom('?view=memory', refused);
  await app.confirm('Validar'); await app.confirm('Confirmar validación');
  assert.match(app.dialog().textContent, /Revisa los campos/); await app.confirm('Confirmar validación');
  assert.notEqual(refused.sent[0].event_id, refused.sent[1].event_id);
});

// T-90: somebody else wrote first.
const conflict = () => Response.json({ error: { code: 'conflict' } }, { status: 409 });
test('a conflict after a lost answer says that nothing was saved, and leaves nothing to ask about', async () => {
  const server = memory({ reply: (_, times) => times === 1 ? new Response('{}', { status: 503 }) : conflict() }); const app = await openFrom('?view=memory&project=alpha', server); let asked = 0; app.context.confirm = () => { asked++; return true; };
  await app.confirm('Retirar'); await app.confirm('Confirmar retirada'); assert.equal(leaving(app), true); await app.confirm('Reintentar el mismo envío'); assert.match(app.dialog().textContent, /No se ha guardado nada/); assert.equal(leaving(app), false); await app.confirm('Cerrar'); assert.equal(asked, 0);
});
test('the late news of a first try does not send again the one that came after a refusal', async () => {
  const server = memory({ reply: (_, times) => new Response('{}', { status: times === 2 ? 422 : 503 }) }); const app = await openFrom('?view=memory&project=alpha', server);
  await app.confirm('Retirar'); await app.confirm('Confirmar retirada'); await app.confirm('Reintentar el mismo envío'); await app.click(labels(app.dialog()).find(label => /retirada|Reintentar/.test(label))); assert.equal(server.sent.length, 3); assert.notEqual(server.sent[2].event_id, server.sent[0].event_id);
  app.streams.at(-1).emit('activity', { event_id: server.sent[0].event_id, project_id: 'alpha' }, 'c1'); await tick(); await tick(); assert.equal(server.sent.length, 3);
});
test('Validar over a version somebody else replaced leads to the new one, and keeps the evidence that was typed', async () => {
  const server = memory({ reply: (_, times) => times === 1 ? (server.overtake({ content: 'Texto de otra persona' }), conflict()) : undefined }); const app = await openFrom('?view=memory', server);
  await app.confirm('Validar'); await app.fill('evidence', 'Prueba 9'); await app.confirm('Confirmar validación');
  assert.equal(labels(app.dialog()).includes('Confirmar validación'), false, 'the same press would be refused for ever'); assert.match(app.dialog().textContent, /cambió/);
  await app.confirm('Ver la versión nueva'); assert.match(app.dialog().textContent, /Texto de otra persona/);
  await app.confirm('Validar'); assert.equal(app.named('evidence').value, 'Prueba 9'); await app.confirm('Confirmar validación');
  assert.deepEqual(server.sent.map(e => e.version), [4, 5]); assert.equal(server.sent[1].payload.content, 'Texto de otra persona'); assert.deepEqual(server.sent[1].payload.evidence, ['PR 12', 'Prueba 9']);
});

test('Corregir over a version somebody else replaced keeps what was written, shows theirs and saves over it', async () => {
  const server = memory({ reply: (_, times) => times === 1 ? (server.overtake({ content: 'Texto <b>ajeno</b>' }), conflict()) : undefined }); const app = await openFrom('?view=memory', server);
  await app.confirm('Corregir'); app.named('content').value = 'Lo mío'; await app.submit('title'); const form = app.body.querySelectorAll('dialog').at(-1);
  assert.equal(form.querySelector('fieldset').disabled, false); assert.equal(app.named('content').value, 'Lo mío'); assert.match(form.textContent, /versión 4 mientras/); assert.equal(app.document.activeElement?.textContent, 'Ver la versión nueva', 'the button that was pressed lost the focus while it was disabled'); assert.equal(form.querySelector('.memory-text').hidden, true);
  await app.click('Ver la versión nueva'); assert.equal(form.querySelector('.memory-text').hidden, false); assert.match(form.textContent, /Texto <b>ajeno<\/b>/); assert.equal(all(form).some(n => n.tagName === 'b'), false);
  await app.fill('content', 'Lo mío y lo suyo'); await app.submit('title');
  assert.deepEqual(server.sent.map(e => [e.version, e.payload.content]), [[4, 'Lo mío'], [5, 'Lo mío y lo suyo']]); assert.notEqual(server.sent[0].event_id, server.sent[1].event_id);
});

test('a refusal leaves Corregir open to change; only a lost answer keeps the same event', async () => {
  const server = memory({ reply: (_, times) => times === 1 ? Response.json({ error: { code: 'sensitive_source_requires_review' } }, { status: 422 }) : times === 2 ? new Response('{}', { status: 503 }) : undefined }); const app = await openFrom('?view=memory', server);
  await app.confirm('Corregir'); await app.fill('content', 'uno'); await app.submit('title'); const fields = () => app.named('content').parent.parent;
  assert.equal(fields().disabled, false); assert.equal(app.document.activeElement?.textContent, 'Guardar siguiente versión'); await app.fill('content', 'dos'); await app.submit('title'); assert.equal(fields().disabled, true); assert.match(app.body.textContent, /Se conserva el envío/);
  await app.click('Reintentar el mismo envío'); assert.deepEqual(server.sent.map(e => e.payload.content), ['uno', 'dos', 'dos']); assert.equal(server.sent[1].event_id, server.sent[2].event_id);
});

test('what was extracted from a memory is said before it goes: in Retirar, and in Corregir when the text changes', async () => {
  const opened = async (derived, press) => { const app = await openFrom('?view=memory', memory({ derived })); await app.confirm(press); return app; };
  assert.match((await opened({ total: 1, validated: 1 }, 'Retirar')).dialog().textContent, /También se retira la memoria que Kairos extrajo de ella, que ya está validada/);
  assert.match((await opened({ total: 3, validated: 2 }, 'Retirar')).dialog().textContent, /También se retiran 3 memorias que Kairos extrajo de ella: 2 ya están validadas/);
  assert.doesNotMatch((await opened({ total: 0, validated: 0 }, 'Retirar')).dialog().textContent, /extrajo/); assert.doesNotMatch((await opened(undefined, 'Retirar')).dialog().textContent, /extrajo/, 'an older server does not say');
  assert.doesNotMatch((await opened({ total: 1, validated: 1 }, 'Validar')).dialog().textContent, /extrajo/, 'the same text keeps them');
  const app = await opened({ total: 1, validated: 1 }, 'Corregir'); const warning = () => app.mount.parent.querySelector('.text-change'); assert.equal(warning().textContent, '');
  await app.fill('evidence', 'PR 12\notra'); assert.equal(warning().textContent, '');
  await app.fill('content', 'Otro texto'); assert.match(warning().textContent, /Al cambiar el texto se retira la memoria que Kairos extrajo de ella, que ya está validada/); assert.equal(warning().getAttribute('role'), 'status');
  await app.fill('content', stored.content); assert.equal(warning().textContent, '');
});

test('Corregir keeps what the form does not show', async () => {
  const structured = { schema_version: 'observation.v1', title: 'x' }; const source = { uri: 'https://example.com/pr/12', label: 'PR', sha256: 'a'.repeat(64) };
  const save = async (edit, item = {}) => { const server = memory({ item: { structured, source, ...item } }); const app = await openFrom('?view=memory', server); await app.confirm('Corregir'); await edit(app); await app.submit('title'); return [server.sent[0].payload, app]; };
  let [sent] = await save(app => app.fill('evidence', 'otra')); assert.deepEqual(sent.source, source); assert.deepEqual(sent.structured, structured);
  [sent] = await save(app => app.fill('source_uri', 'https://example.com/pr/13')); assert.deepEqual(sent.source, { uri: 'https://example.com/pr/13' }, 'the mark is of the other source');
  let app; [sent, app] = await save(async app => { await app.fill('content', 'Otro'); assert.match(app.mount.parent.querySelector('.text-change').textContent, /ficha estructurada/); }); assert.equal(sent.structured, undefined, 'it describes the text of before');
  // A text area gives back its line breaks in another form: that is not a change of the text.
  [sent] = await save(app => app.fill('content', 'uno\ndos'), { content: 'uno\r\ndos' }); assert.equal(sent.content, 'uno\r\ndos'); assert.deepEqual(sent.structured, structured);
});

// T-90, second review: the notice and the server follow one rule.
const rule = JSON.parse(readFileSync(new URL('../../docs/contracts/fixtures/extracted-memory.json', import.meta.url), 'utf8'));
test('the portal answers the shared cases as the server: what goes away with each field', async () => {
  const load = moduleLoader(vm.createContext({ document: createDom().document, crypto: globalThis.crypto })); const card = await load(new URL('../src/memory-card.ts', import.meta.url)); await card.evaluate();
  for (const { name, change = {}, drop = [], kept } of rule.cases) {
    const after = { ...rule.before, ...change }; for (const field of drop) delete after[field];
    assert.equal(card.namespace.keepsExtracted({ ...rule.before, id, version: 3, provenance: {} }, after), kept, name);
  }
});

test('Corregir says that what was extracted goes away for anything that is removed, and not for what is added', async () => {
  const structured = { schema_version: 'observation.v1', title: 'x' }; const app = await openFrom('?view=memory', memory({ derived: { total: 1, validated: 0 }, item: { structured, evidence: ['PR 12', ' con  espacios '] } })); await app.confirm('Corregir');
  const warning = () => app.mount.parent.querySelector('.text-change').textContent; assert.equal(warning(), '', 'nothing was touched, however it is written');
  for (const [name, same, removed] of [['evidence', 'PR 12\ncon  espacios\nPrueba 9', 'PR 12'], ['tags', 'uno,dos\nnueva', 'nueva'], ['source_uri', stored.source.uri, 'https://example.com/otra'], ['supersedes', '', '22222222-2222-4222-8222-222222222222']]) {
    if (name !== 'evidence') { await app.fill(name, same); assert.equal(warning(), '', name); }
    await app.fill(name, removed); assert.match(warning(), /Con este cambio se retira la memoria que Kairos extrajo de ella/, name); assert.ok(app.find(n => n.textContent === 'Guardar y retirar lo extraído'));
    await app.fill(name, name === 'evidence' ? 'PR 12\n con  espacios ' : same); assert.equal(warning(), '', name);
  }
  await app.fill('category', 'Otra'); assert.equal(warning(), '');
});

test('Validar keeps what was extracted: it sends all there was, and says it when it cannot', async () => {
  const structured = { schema_version: 'observation.v1', nested: { b: 1, a: [2] } }; const item = { structured, supersedes: '22222222-2222-4222-8222-222222222222' }; const older = [{ item_id: item.supersedes, title: 'La vieja', relation: 'older', distance: 1, version: 1, validation_status: 'observed' }];
  const load = moduleLoader(vm.createContext({ document: createDom().document, crypto: globalThis.crypto })); const card = await load(new URL('../src/memory-card.ts', import.meta.url)); await card.evaluate();
  let server = memory({ item, chain: older, derived: { total: 1, validated: 1 } }); let app = await openFrom('?view=memory', server); await app.confirm('Validar'); assert.doesNotMatch(app.dialog().textContent, /extrajo/);
  await app.fill('evidence', 'Prueba 9'); await app.confirm('Confirmar validación'); assert.equal(card.namespace.keepsExtracted({ ...stored, ...item }, server.sent[0].payload), true);
  // The memory it replaced is gone, and the server refuses to name it: the new version is another one.
  server = memory({ item, derived: { total: 1, validated: 1 } }); app = await openFrom('?view=memory', server); await app.confirm('Validar'); assert.match(app.dialog().textContent, /También se retira la memoria que Kairos extrajo de ella/);
});

const overtaken = more => { const server = memory({ derived: { total: 1, validated: 0 }, item: { evidence: ['PR 12'], ...more.item }, reply: (_, times) => times === 1 ? (server.overtake(more.theirs), conflict()) : undefined }); return server; };
test('over a newer version, what the person did not touch takes the new value', async () => {
  const theirs = { validation_status: 'validated', evidence: ['PR 12', 'Prueba 9'], category: 'Datos', tags: ['uno,dos', 'nueva'], title: 'Título de ella', source: { uri: 'https://example.com/pr/12', label: 'PR' }, facts: [{ ...facts[0], object: 'fencing' }], structured: { schema_version: 'observation.v1', title: 'suya' } };
  const server = overtaken({ theirs }); const app = await openFrom('?view=memory', server); await app.confirm('Corregir'); await app.fill('problem', 'Lo mío'); await app.submit('title');
  const form = app.body.querySelectorAll('dialog').at(-1);
  assert.deepEqual(['title', 'validation_status', 'evidence', 'category', 'tags', 'problem'].map(name => app.named(name).value), ['Título de ella', 'validated', 'PR 12\nPrueba 9', 'Datos', 'uno,dos\nnueva', 'Lo mío']);
  assert.match(words(form), /puesto al día: Título, Evidencia, Estado de validación \(Validado\), Categoría, Etiquetas/); assert.equal(form.querySelector('.their-values'), null, 'nobody wrote the same field');
  await app.submit('title'); const sent = server.sent[1].payload; assert.equal(server.sent[1].version, 5); assert.equal(sent.problem, 'Lo mío');
  for (const key of ['validation_status', 'evidence', 'category', 'tags', 'title', 'source', 'facts']) assert.deepEqual(sent[key], theirs[key], key);
  assert.equal(sent.structured, undefined, 'it described the text of before');
});

test('over a newer version, what both changed is named with its new value before saving', async () => {
  const server = overtaken({ theirs: { evidence: ['PR 12', '<b>Prueba</b> 9'], category: 'Datos', correction: '', tags: ['mía'], validation_status: 'validated' } }); const app = await openFrom('?view=memory', server); await app.confirm('Corregir');
  await app.fill('evidence', 'PR 13'); await app.fill('correction', 'Otra'); await app.fill('tags', 'mía'); await app.fill('validation_status', 'observed'); await app.submit('title');
  const form = app.body.querySelectorAll('dialog').at(-1); const values = form.querySelector('.their-values'); const pairs = values.children.map(n => n.textContent);
  assert.deepEqual(pairs, ['Corrección o decisión', 'Sin valor', 'Evidencia', 'PR 12\n<b>Prueba</b> 9', 'Estado de validación', 'Validado'], 'the same tags on both sides are no conflict'); assert.equal(all(values).some(n => n.tagName === 'b'), false);
  assert.match(words(form.querySelector('.their-version')), /también.*Si guardas, queda lo tuyo/i); assert.equal(app.named('evidence').value, 'PR 13'); assert.equal(server.sent.length, 1);
  await app.submit('title'); assert.deepEqual([server.sent[1].version, server.sent[1].payload.evidence, server.sent[1].payload.validation_status, server.sent[1].payload.category], [5, ['PR 13'], 'observed', 'Datos']);
});

test('a newer version that cannot be read is not written over', async () => {
  let down = false; const server = overtaken({ theirs: { content: 'Ajeno' } }); const app = await portal({ route: '?view=memory', handler: async (path, ...rest) => down && path.endsWith('/observations/get') ? new Response('{}', { status: 503 }) : server.handler(path, ...rest) });
  await app.click(stored.title); await app.confirm('Corregir'); await app.fill('problem', 'Lo mío'); down = true; await app.submit('title');
  assert.match(app.body.querySelectorAll('dialog').at(-1).textContent, /no se pudo leer la versión nueva/); assert.match(app.body.textContent, /Versión actual 3/); assert.equal(app.named('content').value, stored.content);
});

test('after a conflict, the notice compares with the version that was just read', async () => {
  const warning = app => app.mount.parent.querySelector('.text-change').textContent;
  let server = overtaken({ theirs: { evidence: ['PR 12', 'Prueba 9'] } }); let app = await openFrom('?view=memory', server); await app.confirm('Corregir'); await app.fill('evidence', 'PR 12\nLa mía'); assert.equal(warning(app), ''); await app.submit('title');
  assert.match(warning(app), /Con este cambio se retira/, 'what I wrote drops the evidence that somebody else has just added'); await app.fill('evidence', 'PR 12\nLa mía\nPrueba 9'); assert.equal(warning(app), '');
  server = overtaken({ theirs: { content: 'Siempre usa leases' } }); app = await openFrom('?view=memory', server); await app.confirm('Corregir'); await app.fill('content', 'Siempre usa leases'); assert.match(warning(app), /Al cambiar el texto se retira/); await app.submit('title');
  assert.equal(warning(app), '', 'both wrote the same text');
});

test('a write that fails after the card is closed is said in the page', async () => {
  let free; const wait = new Promise(resolve => { free = resolve; }); const server = memory({ reply: async () => { await wait; return new Response('{}', { status: 503 }); } }); const app = await openFrom('?view=memory', server);
  await app.confirm('Validar'); app.find(n => n.tagName === 'button' && n.textContent === 'Confirmar validación').dispatchEvent(new Event('click')); app.dialog().close(); await tick(); free(); await app.fill('list-filter', '');
  assert.match(app.mount.querySelector('.live-status').textContent, /«La cola usa leases».*no está disponible/);
});

test('the focus is never left on something that is gone', async () => {
  const other = '33333333-3333-4333-8333-333333333333'; const server = memory({ chain: [{ item_id: other, title: 'La vieja', relation: 'older', distance: 1, version: 1, validation_status: 'observed' }] }); let app = await openFrom('?view=memory', server);
  const heading = () => app.body.querySelectorAll('.memory-title').at(-1);
  app.find(n => n.textContent === 'La vieja').focus(); await app.confirm('La vieja'); assert.equal(app.document.activeElement, heading(), 'another memory of the chain');
  app = await openFrom('?view=memory', memory()); app.find(n => n.textContent === 'Corregir').focus(); await app.confirm('Corregir'); await app.fill('content', 'Otro'); await app.submit('title');
  assert.equal(app.body.querySelectorAll('dialog').length, 1, 'saved: the form closes'); assert.equal(app.document.activeElement, heading()); assert.match(app.dialog().textContent, /Corrección guardada/);
});

test('a refused answer keeps the focus on what the person pressed: the button was disabled while it was sent', async () => {
  for (const [status, label] of [[403, 'Confirmar retirada'], [503, 'Reintentar el mismo envío']]) {
    const server = memory(); const app = await portal({ route: '?view=memory', handler: (path, body, options) => path === '/v1/events' ? Response.json({ error: { code: 'x' } }, { status }) : server.handler(path, body, options) });
    await app.click(stored.title); await app.confirm('Retirar'); app.find(n => n.textContent === 'Confirmar retirada').focus(); await app.confirm('Confirmar retirada');
    assert.equal(app.document.activeElement?.textContent, label);
  }
});

test('after Corregir the focus is in the card, also when the network is slower than the closing of the form', async () => {
  const server = memory(); const app = await portal({ route: '?view=memory', handler: async (path, ...rest) => { if (server.sent.length && path !== '/v1/events') await tick(3); return server.handler(path, ...rest); } });
  await app.click(stored.title); app.find(n => n.textContent === 'Corregir').focus(); await app.confirm('Corregir'); await app.fill('content', 'Otro'); await app.submit('title'); await tick(20);
  assert.match(app.dialog().textContent, /Corrección guardada/); assert.match(app.dialog().textContent, /Versión 4/); assert.equal(app.document.activeElement, app.body.querySelectorAll('.memory-title').at(-1));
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
  await app.confirm('Retirar'); assert.equal(app.dialog().querySelector('.memory-ask').scrolled, true, 'its buttons are in sight on a phone'); await app.confirm('Confirmar retirada');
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

const measuring = { ...permissions('read', 'write', 'validate'), features: { observation_state: true, usage: true } };
/** The card with this use of the memory, or with what the server answers instead. */
const withUse = async (found, capabilities = measuring) => {
  const server = memory(); const used = /^\/v1\/notes\/[^/]+\/usage\?project_id=alpha$/;
  const app = await openFrom('?view=memory', { handler: (path, ...rest) => used.test(path) ? found instanceof Response || found instanceof Promise ? found : { item_id: id, ...found } : server.handler(path, ...rest) }, { capabilities });
  return { app, asked: app.calls.filter(call => used.test(call.path)).length, said: () => words(app.dialog()) };
};

test('the card says how much a memory is used, and that cited is the least it can be', async () => {
  const { said } = await withUse({ measured_since: '2026-12-03', injected: 12, cited: 1, opened: 0, last_used_at: '2026-12-20' });
  assert.match(said(), /Entregada 12 veces\./); assert.match(said(), /Citada 1 vez\..*Es un mínimo/); assert.match(said(), /Abierta: ninguna vez\./);
  assert.match(said(), /Se mide desde el 3 dic 2026\. Último uso: 20 dic 2026\./); assert.doesNotMatch(said(), /sin medir/);
  assert.match((await withUse({ measured_since: '2026-12-03', injected: 2, cited: 0, opened: 0, last_used_at: null })).said(), /Citada: ninguna vez\..*Nadie la ha citado ni abierto todavía\./);
});

test('without measures the card says so and gives no zero; what Kairos counts by itself is still said', async () => {
  const none = (await withUse({ measured_since: null, injected: 0, cited: 0, opened: 0, last_used_at: null })).said();
  assert.match(none, /Aún sin medir/); assert.doesNotMatch(none, /0 %|0 veces|ninguna vez|Citada|Abierta/);
  const opened = (await withUse({ measured_since: null, injected: 0, cited: 0, opened: 3, last_used_at: '2026-12-20' })).said();
  assert.match(opened, /Aún sin medir/); assert.match(opened, /Abierta 3 veces\./); assert.doesNotMatch(opened, /Citada|Entregada/);
});

test('the card is whole before its use arrives, and also when it cannot be read', async () => {
  let give; const slow = await withUse(new Promise(resolve => { give = resolve; }));
  assert.match(slow.said(), /con fencing.*Historial/); assert.ok(labels(slow.app.dialog()).includes('Validar')); assert.doesNotMatch(slow.said(), /Entregada/);
  give({ item_id: id, measured_since: '2026-12-03', injected: 12, cited: 1, opened: 0, last_used_at: '2026-12-20' }); await tick(); assert.match(slow.said(), /Entregada 12 veces/);
  const { app, said } = await withUse(Response.json({ error: { code: 'internal_error' } }, { status: 500 }));
  assert.match(said(), /El uso no se ha podido cargar\./); assert.match(said(), /con fencing.*Origen.*Historial/); assert.ok(labels(app.dialog()).includes('Validar')); assert.doesNotMatch(said(), /Falta una parte/);
});

test('the use comes after everything that is pressed, also in a review, and goes away with its memory', async () => {
  const after = (app, label) => { const nodes = all(app.dialog()); return nodes.findIndex(n => n.tagName === 'h3' && n.textContent === 'Uso') > nodes.findIndex(n => n.tagName === 'button' && n.textContent === label); };
  const { app, said } = await withUse({ measured_since: null, injected: 0, cited: 0, opened: 0, last_used_at: null });
  for (const label of ['Validar', 'Corregir', 'Retirar', 'Siguiente']) assert.ok(after(app, label), label);
  await app.confirm('Retirar'); await app.confirm('Confirmar retirada'); assert.match(said(), /Ya no sale en las listas/); assert.doesNotMatch(said(), /Uso|sin medir/);
});

test('a server that does not measure is not asked, and the card has nothing new', async () => {
  const { asked, said } = await withUse({}, permissions('read', 'write', 'validate')); assert.equal(asked, 0); assert.doesNotMatch(said(), /Uso|sin medir/);
});
