// K-11: a read that a limit refused is asked for again by itself when the wait ends: once, and never a write.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { tick } from './boundary-dom.mjs';
import { portal, session } from './portal-fixture.mjs';

function clock() {
  let now = Date.parse('2026-12-25T10:00:00Z'); const timers = new Map();
  return { Date: class extends Date { constructor(...at) { super(...at.length ? at : [now]); } static now() { return now; } },
    setTimeout(run, delay) { const id = Symbol(); timers.set(id, { run, at: now + delay }); return id; }, clearTimeout(id) { timers.delete(id); },
    async advance(ms) { now += ms; for (const [id, timer] of [...timers]) if (timer.at <= now && timers.delete(id)) timer.run(); await tick(); } };
}
const refused = (seconds = 4, code = 'rate_limited') => new Response(JSON.stringify({ error: { code } }), { status: 429, headers: { 'Retry-After': String(seconds) } });
const counts = app => app.mount.querySelectorAll('.wait-clock').filter(node => node.textContent);
/** The portal where `route` is refused the first `times` times. */
const limited = async (route, path, times, answer = { items: [], backends: {}, partial: false }) => {
  const time = clock(); let asked = 0;
  const app = await portal({ time, route, handler: at => at.startsWith(path) ? ++asked <= times ? refused() : typeof answer === 'function' ? answer() : answer : undefined });
  return { app, time, asked: () => asked };
};

test('the wait is counted down and the search is asked for once more by itself', async () => {
  const { app, time, asked } = await limited('?view=search&project=alpha', '/v1/search', 1); await app.fill('q', 'cola'); await app.submit('q');
  assert.equal(asked(), 1); assert.match(app.mount.textContent, /Se volverá a intentar solo/); const [line] = counts(app); assert.match(line.textContent, /Quedan 4 s/);
  assert.equal(line.getAttribute('role'), 'timer', 'it is not read aloud each second'); assert.match(app.mount.querySelector('.live-status').textContent, /límite de peticiones.*Se volverá a intentar solo/, 'it is said once');
  await time.advance(1000); assert.match(line.textContent, /Quedan 3 s/); await app.fill('q', 'cola a medio escribir'); await time.advance(2999); assert.equal(asked(), 1); await time.advance(1); assert.equal(asked(), 2);
  assert.equal(app.calls.filter(call => call.path === '/v1/search').at(-1).body.q, 'cola', 'what was asked, not what is being written'); assert.match(app.mount.textContent, /No hay coincidencias/); await time.advance(60_000); assert.equal(asked(), 2); await app.click('Salir');
});

test('refused again, it waits for the person; and what the person asks for has its own retry', async () => {
  const { app, time, asked } = await limited('?view=search', '/v1/search', 3); await app.fill('q', 'cola'); await app.submit('q');
  await time.advance(4000); assert.equal(asked(), 2); assert.doesNotMatch(app.mount.querySelector('.results').textContent, /volverá a intentar solo/); const retry = () => app.find(node => node.textContent === 'Volver a intentar');
  assert.equal(retry().disabled, true); assert.equal(counts(app).length, 1); await time.advance(4000); await time.advance(600_000); assert.equal(asked(), 2, 'never in a loop'); assert.equal(retry().disabled, false);
  await app.click('Volver a intentar'); assert.equal(asked(), 3); await time.advance(4000); assert.equal(asked(), 4); assert.match(app.mount.textContent, /No hay coincidencias/); await app.click('Salir');
});

test('leaving the view, or asking for something else, forgets the retry', async () => {
  const left = await limited('?view=search', '/v1/search', 1); await left.app.fill('q', 'cola'); await left.app.submit('q'); await left.app.click('◎ Sesiones'); await left.time.advance(10_000); assert.equal(left.asked(), 1); await left.app.click('Salir');
  const list = await limited('?view=memory', '/v1/notes', 1); await list.app.click('◎ Sesiones'); await list.time.advance(10_000); assert.equal(list.asked(), 1); await list.app.click('Salir');
});

test('the lists, Inicio and the start of the portal do the same', async () => {
  const overview = { since: '2026-12-24T10:00:00Z', projects: [], projects_truncated: false, attention: [], attention_more: {} };
  for (const [route, path, answer, label] of [['?view=memory', '/v1/notes', { items: [{ item_id: 'n', project_id: 'alpha', title: 'Recuperada', version: 1 }], has_more: false }, 'Reintentar carga'], ['', '/v1/overview', overview, 'Volver a intentar'],
    ['?view=search', '/v1/auth/me', () => ({ actor: { id: 'ana-id', username: 'Ana', scopes: ['read'], project_ids: ['alpha'] }, csrf_token: 'csrf', capabilities: { ...session, projects: { alpha: { permissions: ['read'] } } } }), 'Volver a intentar']]) {
    const { app, time, asked } = await limited(route, path, 2, answer); const button = () => app.find(node => node.tagName === 'button' && node.textContent === label);
    assert.equal(button().disabled, true, path); assert.match(counts(app)[0].textContent, /Quedan 4 s/, path); await time.advance(4000); assert.equal(asked(), 2, path); await time.advance(4000); await time.advance(600_000); assert.equal(asked(), 2, path);
    assert.equal(button().disabled, false, path); assert.equal(counts(app).length, 0, path); await app.click(label); assert.equal(asked(), 3, path); assert.ok(!button() || button().hidden, path);
  }
});

test('a write that a limit refused is never sent again by itself', async () => {
  const time = clock(); let writes = 0; const app = await portal({ time, route: '?view=memory&project=alpha', handler: path => path === '/v1/events' ? (writes++, refused()) : undefined });
  await app.click('+ Nueva memoria'); await app.fill('title', 'T'); await app.fill('content', 'C'); await app.submit('title'); await time.advance(4000); await time.advance(600_000); assert.equal(writes, 1);
});

test('the card that is read again by itself does not take the focus from where the person is', async () => {
  const id = '11111111-1111-4111-8111-111111111111'; const row = { item_id: id, project_id: 'alpha', title: 'La cola', version: 1, ref: `episodic:alpha:${id}:1`, layer: 'episodic', validation_status: 'observed' };
  for (const where of ['Cerrar', 'La cola', 'nothing']) {
    const time = clock(); let asked = 0; const app = await portal({ time, route: '?view=memory&project=alpha', handler: path => path.startsWith('/v1/notes?') ? { items: [row], has_more: false }
      : path.includes('/versions') ? asked++ ? { project_id: 'alpha', item_id: id, has_more: false, chain: [], versions: [{ version: 1, current: true, event_type: 'note', title: 'La cola', content: 'C', tags: [], validation_status: 'observed', occurred_at: '2026-12-01T10:00:00Z' }] } : refused()
      : path.endsWith('/observations/get') ? asked > 1 ? { items: [{ id, version: 1, type: 'note', title: 'La cola', content: 'C' }], states: [] } : refused() : undefined });
    await app.click('La cola'); const card = app.dialog(); const heading = card.querySelector('h2'); const again = card.querySelectorAll('button').find(node => node.textContent === 'Volver a intentar'); assert.equal(again.disabled, true);
    const close = card.querySelectorAll('button').find(node => node.textContent === 'Cerrar'); const held = where === 'Cerrar' ? close : where === 'La cola' ? heading : undefined; if (held) held.focus(); else { again.disabled = false; again.focus(); assert.equal(app.document.activeElement, again); }
    await time.advance(4000); assert.equal(asked, 2, 'read again'); assert.equal(app.document.activeElement, held ?? heading, where); await app.click('Salir');
  }
});
