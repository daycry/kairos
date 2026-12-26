// K-08: «Nueva memoria» asks for what a person knows. The rest is folded, with a value already in it, and the memory that is corrected is searched for.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { all, tick } from './boundary-dom.mjs';
import { portal, session } from './portal-fixture.mjs';

const receipt = event => ({ event_id: event.event_id, item_id: event.item_id, version: event.version, status: 'accepted', jobs: [] });
const id = number => `${String(number).repeat(8)}-1111-4111-8111-111111111111`;
const hit = (number, title, more = {}) => ({ ref: `episodic:alpha:${id(number)}:1`, item_id: id(number), project_id: 'alpha', layer: 'episodic', title, excerpt: '', version: 1, validation_status: 'observed', ...more });
const open = async ({ hits = [], ...options } = {}) => {
  const app = await portal({ route: '?view=memory&project=alpha', ...options, handler: (path, body, init) => path === '/v1/events' ? receipt(body) : path === '/v1/search' ? typeof hits === 'function' ? hits(body, init) : { items: hits, backends: {}, partial: false } : undefined });
  await app.click('+ Nueva memoria'); return app;
};
const sent = app => app.calls.filter(call => call.path === '/v1/events').map(call => call.body);
const searches = app => app.calls.filter(call => call.path === '/v1/search').map(call => call.body);
const within = (node, name) => { for (let at = node; at; at = at.parent) if (at.tagName === name) return at; return undefined; };
const look = async (app, words) => { await app.fill('supersedes-search', words); await app.confirm('Buscar memoria'); };

/** The session of what a person writes in the portal: one a day, as they see the day. */
const today = (who, now = new Date()) => `portal-${who}-${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;

test('each person has a session of their own each day', async () => {
  const time = at => ({ Date: class extends Date { constructor(...value) { super(...value.length ? value : [at]); } static now() { return at.getTime(); } }, setTimeout, clearTimeout }); const seen = [];
  for (const [username, at] of [['Ana', new Date(2026, 0, 5, 0, 10)], ['Ana', new Date(2026, 0, 5, 23, 50)], ['Ana', new Date(2026, 0, 6, 9)], ['Luis', new Date(2026, 0, 5, 9)], ['x'.repeat(128), new Date(2026, 0, 5, 9)]]) {
    const app = await open({ username, time: time(at) }); await app.fill('title', 'T'); await app.fill('content', 'C'); await app.submit('title'); seen.push(sent(app)[0].session_id); }
  assert.deepEqual(seen.slice(0, 4), ['portal-Ana-2026-01-05', 'portal-Ana-2026-01-05', 'portal-Ana-2026-01-06', 'portal-Luis-2026-01-05']); assert.ok(seen[4].length <= 200, 'what the server admits');
});

test('a memory is saved with a title and a text: the technical fields are folded and already have a value', async () => {
  const app = await open(); const folded = within(app.named('session_id'), 'details');
  assert.equal(folded.querySelector('summary').textContent, 'Avanzado'); assert.ok(!folded.open);
  for (const name of ['event_type', 'agent_id', 'problem', 'correction', 'evidence', 'validation_status', 'category', 'tags', 'source_uri', 'supersedes-search']) assert.equal(within(app.named(name), 'details'), folded, name);
  for (const name of ['project', 'title', 'content']) assert.equal(within(app.named(name), 'details'), undefined, name);
  assert.equal(all(folded).some(node => node.required), false, 'the browser cannot point at a field that is folded');
  await app.fill('title', 'Decisión'); await app.fill('content', 'Usar una cola'); await app.submit('title');
  const [event] = sent(app); assert.deepEqual([event.session_id, event.agent_id, event.event_type, event.payload.validation_status, event.payload.supersedes], [today('Ana'), 'Ana', 'note', 'unverified', undefined]);
  assert.match(app.dialog().textContent, /Recibido/);
});

test('a technical field left blank takes its value again, and what is written in it is kept', async () => {
  const app = await open(); await app.fill('title', 'T'); await app.fill('content', 'C'); await app.fill('session_id', '  '); await app.fill('agent_id', ''); await app.submit('title');
  assert.deepEqual([sent(app)[0].session_id, sent(app)[0].agent_id], [today('Ana'), 'Ana']);
  const own = await open(); await own.fill('title', 'T'); await own.fill('content', 'C'); await own.fill('session_id', 'reunión'); await own.submit('title'); assert.equal(sent(own)[0].session_id, 'reunión');
});

test('what a folded field lacks unfolds it and takes the person there', async () => {
  for (const [type, status, field, said] of [['learning', 'unverified', 'problem', /Indica el problema/], ['note', 'validated', 'evidence', /necesita evidencia/]]) {
    const app = await open(); await app.fill('title', 'T'); await app.fill('content', 'C'); await app.fill('event_type', type); await app.fill('validation_status', status); await app.submit('title');
    assert.deepEqual(sent(app), []); assert.match(app.dialog().textContent, said); assert.equal(within(app.named(field), 'details').open, true); assert.equal(app.document.activeElement, app.named(field));
  }
});

test('the memory that is corrected is found by its text and chosen by its title', async () => {
  const app = await open({ hits: [hit(1, 'Usar <b>Redis</b>'), hit(2, 'Ya sustituida', { superseded: true })] });
  await look(app, ' redis '); const [asked] = searches(app); assert.deepEqual([asked.q, asked.project_ids, asked.layers], ['redis', ['alpha'], ['episodic']]);
  assert.equal(app.find(node => node.textContent === 'Ya sustituida'), undefined, 'another one already takes its place'); assert.equal(app.find(node => node.tagName === 'b'), undefined);
  await app.confirm('Usar <b>Redis</b>'); assert.equal(app.named('supersedes').value, id(1)); assert.equal(app.document.activeElement.textContent, 'Quitar'); assert.doesNotMatch(app.dialog().textContent, new RegExp(id(1)), 'the identifier says nothing to a person');
  await app.fill('title', 'T'); await app.fill('content', 'C'); await app.submit('title'); assert.equal(sent(app)[0].payload.supersedes, id(1));
});

test('the choice can be taken back, and goes away with the project it was of', async () => {
  const projects = [{ id: 'alpha', title: 'Alfa', capture_mode: 'summary' }, { id: 'beta', title: 'Beta', capture_mode: 'summary' }]; const everything = ['read', 'write'];
  const app = await portal({ route: '?view=memory', capabilities: { ...session, projects: { alpha: { permissions: everything }, beta: { permissions: ['write'] } } }, handler: (path, body) => path === '/v1/projects' ? { projects } : path === '/v1/search' ? { items: [hit(1, 'Vieja')], backends: {}, partial: false } : path === '/v1/events' ? receipt(body) : undefined });
  await app.click('+ Nueva memoria'); await look(app, 'vieja'); await app.confirm('Vieja'); await app.confirm('Quitar'); assert.equal(app.named('supersedes').value, ''); assert.equal(app.document.activeElement, app.named('supersedes-search'));
  await look(app, 'vieja'); await app.confirm('Vieja'); app.named('project').value = 'beta'; app.named('project').dispatchEvent(new Event('change')); await tick();
  assert.equal(app.named('supersedes').value, ''); assert.match(app.dialog().textContent, /necesitas permiso de lectura/); assert.equal(app.named('supersedes-search').disabled, true);
});

test('Enter in the search looks for the memory and does not send the form', async () => {
  const app = await open({ hits: [hit(1, 'Vieja')] }); await app.fill('supersedes-search', 'vieja');
  const enter = Object.assign(new Event('keydown', { cancelable: true }), { key: 'Enter' }); app.named('supersedes-search').dispatchEvent(enter); await tick();
  assert.equal(enter.defaultPrevented, true); assert.equal(searches(app).length, 1); assert.deepEqual(sent(app), []);
});

test('a search without results, one that fails and one that arrives late say so and choose nothing', async () => {
  let release; const app = await open({ hits: body => body.q === 'nada' ? { items: [], backends: {}, partial: false } : body.q === 'falla' ? new Response('{"error":{"code":"service_unavailable"}}', { status: 503 }) : body.q === 'lenta' ? new Promise(resolve => { release = () => resolve({ items: [hit(3, 'Tarde')], backends: {}, partial: false }); }) : { items: [hit(1, 'Vieja')], backends: {}, partial: false } });
  await app.confirm('Buscar memoria'); assert.equal(searches(app).length, 0, 'without words there is nothing to look for');
  await look(app, 'nada'); assert.match(app.dialog().textContent, /No hay memorias/); await look(app, 'falla'); assert.match(app.dialog().textContent, /no está disponible/);
  const slow = look(app, 'lenta'); await tick(); await look(app, 'vieja'); release(); await slow; await tick();
  assert.ok(app.find(node => node.tagName === 'button' && node.textContent === 'Vieja')); assert.equal(app.find(node => node.textContent === 'Tarde'), undefined);
});

test('a validated memory is only replaced by who may validate', async () => {
  const hits = [hit(1, 'Regla', { validation_status: 'validated' })];
  const app = await open({ hits, scopes: ['read', 'write'], capabilities: session }); await look(app, 'regla'); assert.equal(app.find(node => node.tagName === 'button' && node.textContent === 'Regla').disabled, true); assert.match(app.dialog().textContent, /permiso para validar/);
  const other = await open({ hits }); await look(other, 'regla'); await other.confirm('Regla'); assert.equal(other.named('supersedes').value, id(1));
});
