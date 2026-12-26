// K-02: a page that has just been loaded follows the activity from now on, and not from the first event of the project.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { MemoryApi, ActivitySubscription } from '../src/memory-api.ts';
import { activityFixture } from './activity-fixture.mjs';
import { tick } from './boundary-dom.mjs';
import { portal } from './portal-fixture.mjs';

const asked = source => Object.fromEntries(new URL(source.url, 'http://fixture').searchParams);
const follow = async (t, { initialCursor, answer } = {}) => {
  const sources = []; const received = []; const saved = []; let missed = 0; let tries = 0;
  const api = new MemoryApi(async (url, init) => { const refused = answer?.(++tries); if (refused) return refused; const source = activityFixture(url, init); source.response.headers.set('Date', new Date(Date.now()).toUTCString()); sources.push(source); return source.response; });
  const feed = new ActivitySubscription({ api, projectId: 'alpha', signal: new AbortController().signal, initialCursor, state() {}, refreshIdentity: async () => {}, receive: event => received.push(event.event_id), missed: () => missed++, saveCursor: cursor => saved.push(cursor) });
  t.after(() => feed.dispose()); feed.connect(); await tick(); return { feed, sources, received, saved, missed: () => missed };
};
const event = (id, at = Date.now()) => ({ event_id: id, project_id: 'alpha', created_at: new Date(at).toISOString() });

test('without a cursor it asks to start from now, and goes on from the cursor of `ready` also when nothing has happened', async t => {
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'], now: Date.parse('2026-12-25T10:00:00Z') }); const { sources, received, saved, missed } = await follow(t);
  assert.deepEqual(asked(sources[0]), { project_id: 'alpha', start: 'now' }); sources[0].emit('ready', { last_at: '2026-12-25T09:00:00+00:00' }, 'c0'); await tick(); assert.deepEqual([saved, received, missed()], [['c0'], [], 0]);
  sources[0].emit('end', { reason: 'reconnect' }); await tick(); t.mock.timers.tick(3000); await tick(); assert.deepEqual(asked(sources[1]), { project_id: 'alpha', cursor: 'c0' });
  // What was being saved while it connected was dated before, and is still new.
  sources[1].emit('activity', event('slow', Date.now() - 60_000), 'c1'); sources[1].emit('activity', event('slow', Date.now() - 60_000), 'c1'); await tick(); assert.deepEqual(received, ['slow']); assert.equal(missed(), 0);
  assert.deepEqual(asked((await follow(t, { initialCursor: 'seen' })).sources[0]), { project_id: 'alpha', cursor: 'seen' });
});

test('a server that does not know `start` sends its history, and nothing of before is announced', async t => {
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'], now: Date.parse('2026-12-25T10:00:00Z') }); const { sources, received, saved, missed } = await follow(t);
  sources[0].emit('activity', event('old', Date.now() - 3_600_000), 'c1'); sources[0].emit('activity', event('new'), 'c2'); await tick(); assert.deepEqual([received, saved, missed()], [['new'], ['c1', 'c2'], 0]);
});

test('the date of the last event says whether the view may be behind, however long it took to connect', async t => {
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'], now: Date.parse('2026-12-25T10:00:00Z') }); const opened = Date.now(); const at = ms => ({ last_at: new Date(opened + ms).toISOString() });
  const wait = tries => tries === 1 ? new Response('{"error":{"code":"too_many_streams"}}', { status: 429, headers: { 'Retry-After': '30' } }) : undefined;
  // Written 20 s after the view was read, or before it; nothing written ever; a server that does not say it.
  for (const [data, missed] of [[at(20_000), 1], [at(-60_000), 0], [{ last_at: null }, 0], [{}, 0], [{ last_at: 'ayer' }, 0]]) {
    const late = await follow(t, { answer: wait }); const from = Date.now(); if (data.last_at && missed) data.last_at = new Date(from + 20_000).toISOString();
    t.mock.timers.tick(30_000); await tick(); late.sources[0].emit('ready', data, 'c0'); await tick(); assert.equal(late.missed(), missed, JSON.stringify(data));
    late.sources[0].emit('end', { reason: 'reconnect' }); await tick(); t.mock.timers.tick(3000); await tick(); assert.deepEqual(asked(late.sources[1]), { project_id: 'alpha', cursor: 'c0' }); assert.equal(late.missed(), missed, 'once');
  }
  // At once: what was written between reading the view and connecting is not lost either.
  const quick = await follow(t); quick.sources[0].emit('ready', { last_at: new Date(Date.now()).toISOString() }, 'c0'); await tick(); assert.equal(quick.missed(), 1);
});

test('a view that may be behind is read again if it is a list; the others offer it', async () => {
  for (const [route, path] of [['?view=memory&project=alpha', '/v1/notes?'], ['?view=home&project=alpha', '/v1/overview?']]) {
    let now = Date.parse('2026-12-25T10:00:00Z'); const timers = new Set(); let reads = 0;
    const time = { Date: class extends Date { constructor(...at) { super(...at.length ? at : [now]); } static now() { return now; } }, setTimeout(run) { timers.add(run); return run; }, clearTimeout: run => timers.delete(run) };
    const app = await portal({ time, route, handler: at => { if (at.startsWith(path)) reads++; return undefined; } }); assert.equal(reads, 1); now += 10_000;
    app.streams[0].emit('ready', { last_at: new Date(now - 5_000).toISOString() }, 'c0'); await tick(); assert.match(app.mount.textContent, /Puede haber actividad nueva/); assert.equal(app.find(node => node.textContent === 'Actualizar vista').hidden, false);
    for (const run of [...timers]) { timers.delete(run); run(); } await tick(); assert.equal(reads, path === '/v1/notes?' ? 2 : 1, route); await app.click('Salir');
  }
});
