// K-12: a tab nobody looks at gives its stream back, and goes on from the same place when it is seen again.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { tick } from './boundary-dom.mjs';
import { portal } from './portal-fixture.mjs';

/** One clock for all the tabs of a browser. */
function clock() {
  let now = Date.parse('2026-12-25T10:00:00Z'); const timers = new Map();
  return { Date: class extends Date { constructor(...at) { super(...at.length ? at : [now]); } static now() { return now; } },
    setTimeout(run, delay) { const id = Symbol(); timers.set(id, { run, at: now + delay }); return id; }, clearTimeout(id) { timers.delete(id); },
    async advance(ms) { now += ms; for (const [id, timer] of [...timers]) if (timer.at <= now && timers.delete(id)) timer.run(); await tick(); } };
}
const see = async (app, hidden) => { app.document.hidden = hidden; app.document.dispatchEvent(new Event('visibilitychange')); await tick(); };
const asked = source => Object.fromEntries(new URL(source.url, 'http://fixture').searchParams);
const open = (time, options = {}) => portal({ time, route: '?view=search&project=alpha', ...options });
const bar = app => app.mount.querySelector('.activity-bar');

test('hidden for a while it lets the stream go, and it goes on from its cursor without losing or repeating anything', async () => {
  const time = clock(); const app = await open(time); const [first] = app.streams; first.emit('ready', {}, 'c0'); first.emit('activity', { event_id: 'e1', project_id: 'alpha' }, 'c1'); await tick();
  await see(app, true); await time.advance(9_000); assert.equal(first.closed, 0); await time.advance(1_000); assert.equal(first.closed, 1); assert.equal(bar(app).dataset.state, 'paused');
  await time.advance(3_600_000); assert.equal(app.streams.length, 1, 'nothing is asked for meanwhile'); assert.equal(app.calls.filter(call => call.path === '/v1/projects').length, 1, 'it is not a failure');
  await app.click('Actualizar vista'); assert.equal(bar(app).querySelector('.activity-news').textContent, '');
  await see(app, false); assert.equal(app.streams.length, 2); assert.deepEqual(asked(app.streams[1]), { project_id: 'alpha', cursor: 'c1' });
  app.streams[1].emit('activity', { event_id: 'e1', project_id: 'alpha' }, 'c1'); await tick(); assert.equal(bar(app).querySelector('.activity-news').textContent, '', 'it was already seen');
  app.streams[1].emit('activity', { event_id: 'e2', project_id: 'alpha' }, 'c2'); await tick(); assert.match(bar(app).textContent, /Hay actividad nueva/); await app.click('Salir');
});

test('a quick look at another tab cuts nothing', async () => {
  const time = clock(); const app = await open(time); for (let turn = 0; turn < 3; turn++) { await see(app, true); await time.advance(6_000); await see(app, false); await time.advance(6_000); }
  assert.equal(app.streams.length, 1); assert.equal(app.streams[0].closed, 0); await app.click('Salir');
});

test('a tab that opens behind does not connect until it is seen, and says that it may be behind', async () => {
  const time = clock(); const app = await open(time, { hidden: true }); assert.equal(app.streams.length, 0); await time.advance(60_000); assert.equal(app.streams.length, 0);
  await see(app, false); assert.deepEqual(asked(app.streams[0]), { project_id: 'alpha', start: 'now' }); app.streams[0].emit('ready', { last_at: new time.Date(time.Date.now() - 30_000).toISOString() }, 'c0'); await tick(); assert.match(bar(app).textContent, /Puede haber actividad nueva/); await app.click('Salir');
});

test('the end of a stream while hidden does not open another one', async () => {
  const time = clock(); const app = await open(time); app.streams[0].emit('ready', {}, 'c0'); await tick(); await see(app, true); await time.advance(5_000); app.streams[0].emit('end', { reason: 'reconnect' }); await tick();
  await time.advance(3_000); assert.equal(app.streams.length, 2, 'still within the margin'); await time.advance(2_000); assert.equal(app.streams[1].closed, 1); await time.advance(60_000); assert.equal(app.streams.length, 2); await app.click('Salir');
});

test('one that had stopped waits for the person, and one that a limit holds keeps its wait', async () => {
  const time = clock(); const stopped = await open(time); stopped.streams[0].emit('error', { error: { code: 'forbidden' } }); await tick(); await see(stopped, true); await time.advance(20_000); await see(stopped, false);
  assert.equal(stopped.streams.length, 1); assert.match(bar(stopped).textContent, /Revisa tu sesión/); await stopped.click('Reconectar actividad'); assert.equal(stopped.streams.length, 2); await stopped.click('Salir');
  let tries = 0; const limited = await open(time, { handler: path => path.startsWith('/v1/activity?') && ++tries === 1 ? new Response('{"error":{"code":"too_many_streams"}}', { status: 429, headers: { 'Retry-After': '30' } }) : undefined });
  await see(limited, true); await time.advance(15_000); await see(limited, false); assert.equal(tries, 1); assert.match(bar(limited).textContent, /límite de flujos/); await time.advance(15_000); assert.equal(tries, 2); await limited.click('Salir');
});

test('a connection that is cut while nobody looks comes back by itself when the tab is seen', async () => {
  const time = clock(); const app = await open(time); app.streams[0].emit('ready', {}, 'c0'); await tick(); await see(app, true); app.streams[0].cut(); await tick(); await time.advance(60_000); assert.equal(app.streams.length, 1);
  await see(app, false); assert.deepEqual(asked(app.streams[1]), { project_id: 'alpha', cursor: 'c0' }); app.streams[1].cut(); await tick(); assert.match(bar(app).textContent, /desconectada/, 'seen, the person says'); assert.equal(app.streams.length, 2); await app.click('Salir');
});

test('leaving the view while hidden leaves nothing behind', async () => {
  const time = clock(); const app = await open(time); await see(app, true); await time.advance(20_000); await app.click('Salir'); await see(app, false); await time.advance(60_000); assert.equal(app.streams.length, 1);
});

test('with six tabs of one session and four streams, the one that is seen receives the activity', async () => {
  const time = clock(); let held = 0; const tabs = [];
  const handler = (path, _, init) => {
    if (!path.startsWith('/v1/activity?')) return undefined; if (held >= 4) return new Response('{"error":{"code":"too_many_streams"}}', { status: 429, headers: { 'Retry-After': '5' } });
    held++; init.signal.addEventListener('abort', () => held--, { once: true }); return undefined;
  };
  for (let turn = 0; turn < 6; turn++) { if (tabs.length) await see(tabs.at(-1), true); tabs.push(await open(time, { handler })); }
  const last = tabs.at(-1); assert.equal(last.streams.length, 0, 'the first four hold them all'); for (let turn = 0; turn < 4; turn++) await time.advance(5_000);
  assert.equal(held, 1); assert.equal(last.streams.length, 1); last.streams[0].emit('activity', { event_id: 'e1', project_id: 'alpha' }, 'c1'); await tick(); assert.match(bar(last).textContent, /Hay actividad nueva/);
  await see(last, true); await see(tabs[0], false); await time.advance(10_000); assert.equal(tabs[0].streams.length, 2); assert.equal(held, 1); for (const tab of tabs) await tab.click('Salir');
});
