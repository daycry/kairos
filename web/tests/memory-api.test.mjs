import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { MemoryApi, MemoryApiError, EventSubmission, ActivitySubscription, mergePages, createEvent, lines, safeHttpUrl } from '../src/memory-api.ts';
import { activityFixture } from './activity-fixture.mjs';

const json = (value, status = 200) => new Response(JSON.stringify(value), { status });
const auth = { actor: { id: 'user', username: 'Ana', project_ids: ['alpha'], scopes: ['read', 'write'] }, csrf_token: 'csrf-not-persisted' };
const limited = (code, seconds) => new Response(JSON.stringify({ error: { code } }), {
  status: 429, headers: { 'Retry-After': seconds },
});

test('HTTP 429 parses bounded delta seconds, keeps unknown codes and falls back for nonnumeric headers', async t => {
  t.mock.method(Date, 'now', () => 10_000);
  for (const [retryAfter, code, seconds, expectedCode = code] of [
    ['999999', 'quota_exceeded', 86401], ['0', 'rate_limited', 1], ['-2', 'rate_limited', 1],
    ['Wed, 21 Oct 2037 07:28:00 GMT', 'too_many_streams', 1], ['later', 'unexpected_code', 1],
  ]) {
    const api = new MemoryApi(async () => limited(code, retryAfter));
    await assert.rejects(api.request('/v1/projects'), {
      status: 429, code: expectedCode, retryAt: Date.now() + seconds * 1000,
    });
  }
});

test('a change says that it is on its way until it is answered; a read does not', async () => {
  let answer; const api = new MemoryApi(() => new Promise((resolve, reject) => { answer = { resolve, reject }; }));
  for (const [path, method, sending] of [['/v1/projects', 'POST', true], ['/v1/keys/a', 'DELETE', true], ['/v1/projects', 'GET', false], ['/v1/search', 'POST', false], ['/v1/projects/a/observations/get', 'POST', false]]) for (const lost of [false, true]) {
    const asked = api.request(path, method).catch(() => {}); assert.equal(api.sending, sending, path); if (lost) answer.reject(new TypeError('lost')); else answer.resolve(json({})); await asked; assert.equal(api.sending, false);
  }
});

test('write quota waits across write routes while reads and authentication reach the API', async t => {
  t.mock.method(Date, 'now', () => 10_000);
  const calls = [];
  const api = new MemoryApi(async url => {
    calls.push(url);
    if (url.endsWith('/events')) return limited('quota_exceeded', '60');
    return url.includes('/auth/') ? json(auth) : json({});
  });
  const wait = { code: 'quota_exceeded', retryAt: 70_000 };
  await assert.rejects(api.request('/v1/events', 'POST', {}), wait);
  await assert.rejects(api.request('/v1/projects/alpha/policy', 'PUT', {}), wait);
  await api.request('/v1/projects');
  for (const route of ['/search', '/context', '/details', '/graph', '/timeline', '/projects/alpha/observations/get', '/projects/alpha/corpora/sample/query']) {
    await api.request('/v1' + route, 'POST', {});
  }
  await api.authenticate('Ana', 'fixture');
  await api.logout();
  assert.equal(calls.length, 11);
  assert.ok(calls.every(url => !url.endsWith('/policy')));
});

test('too many wrong codes of a device are an error without a wait: nothing else of the portal stops', async t => {
  t.mock.method(Date, 'now', () => 10_000);
  const calls = [];
  const api = new MemoryApi(async url => { calls.push(url); return url.endsWith('/device/verify') ? limited('too_many_codes', '900') : json({}); });
  for (let turn = 0; turn < 2; turn++) await assert.rejects(api.verifyDeviceCode('BCDF-GHJK'), { status: 429, code: 'too_many_codes', retryAt: 910_000 });
  await api.request('/v1/projects');
  await api.request('/v1/events', 'POST', {});
  assert.equal(calls.length, 4);
});

test('another page of the same session renews its CSRF token: what this one sends reads the new one and goes through, once', async () => {
  // The server keeps one token for each session, and every page that opens renews it.
  const page = ({ who = 'user', refuse = false, me = 200 } = {}) => {
    const server = { token: 't0', reads: 0, sent: [], who: 'user', me: 200 };
    const api = new MemoryApi(async (url, options) => {
      if (url.endsWith('/auth/me')) { if (server.me !== 200) return json({ error: { code: 'unauthorized' } }, server.me); server.token = `t${++server.reads}`; return json({ ...auth, actor: { ...auth.actor, id: server.who }, csrf_token: server.token }); }
      if (options.method === 'GET') return json({ error: { code: 'forbidden' } }, 403);
      const token = options.headers['X-CSRF-Token']; server.sent.push([url.replace('/memory-api', ''), token, options.body]);
      return refuse || token !== server.token ? json({ error: { code: 'forbidden' } }, 403) : json({ saved: true });
    });
    return { api, server, async leave() { await api.authenticate(); server.token = 'of another page'; server.who = who; server.me = me; } };
  };
  const one = page(); await one.leave();
  assert.deepEqual(await one.api.request('/v1/events', 'POST', { event_id: 'e' }), { saved: true });
  assert.deepEqual(one.server.sent, [['/v1/events', 't1', '{"event_id":"e"}'], ['/v1/events', 't2', '{"event_id":"e"}']], 'the same event, not another one');
  await one.api.request('/v1/events', 'POST', {}); assert.equal(one.server.reads, 2, 'the new one is kept');
  // Two at once share the new token: the second does not leave the first without it.
  const two = page(); await two.leave(); await Promise.all([two.api.request('/v1/events', 'POST', {}), two.api.request('/v1/search', 'POST', {})]); assert.equal(two.server.reads, 2);
  // A permission that is missing is still missing: it is asked once more, not for ever.
  const without = page({ refuse: true }); await without.leave(); await assert.rejects(without.api.request('/v1/events', 'POST', {}), { status: 403 }); assert.equal(without.server.sent.length, 2);
  // Another account entered in the other page: nothing of this one is sent in its name, neither now nor later.
  const other = page({ who: 'somebody-else' }); await other.leave();
  for (let turn = 0; turn < 2; turn++) await assert.rejects(other.api.request('/v1/events', 'POST', {}), { status: 403 }); assert.deepEqual(other.server.sent.map(([, token]) => token), ['t1', 't1']);
  const closed = page({ me: 401 }); await closed.leave(); await assert.rejects(closed.api.request('/v1/events', 'POST', {}), { status: 403 }); assert.equal(closed.server.sent.length, 1);
  // What a person decides about an application is read again before it is sent again (`connect-page.ts`); a read has no token.
  const decision = page(); await decision.leave(); await assert.rejects(decision.api.decideOAuthRequest('r', { approve: false }), { status: 403 }); await assert.rejects(decision.api.request('/v1/projects'), { status: 403 });
  assert.equal(decision.server.sent.length, 1); assert.equal(decision.server.reads, 1);
});

test('stream saturation confines the wait to activity', async t => {
  t.mock.method(Date, 'now', () => 10_000);
  const calls = [];
  const api = new MemoryApi(async url => {
    calls.push(url);
    return url.includes('/activity?') ? limited('too_many_streams', '5') : json({});
  });
  const open = project => api.openActivity(project, '', new AbortController().signal);
  await assert.rejects(open('alpha'), { code: 'too_many_streams', retryAt: 15_000 });
  await assert.rejects(open('beta'), { code: 'too_many_streams', retryAt: 15_000 });
  await api.request('/v1/projects');
  await api.request('/v1/events', 'POST', {});
  assert.equal(calls.filter(url => url.includes('/activity?')).length, 1);
});

test('auth me, login and work have independent waits, and logout can always reach the API', async t => {
  t.mock.method(Date, 'now', () => 10_000);
  const calls = [];
  const api = new MemoryApi(async url => {
    const route = url.split('/').at(-1);
    calls.push(route);
    return route === 'logout' ? json({}) : limited('rate_limited', { me: '7', start: '11', projects: '13' }[route]);
  });
  const me = () => api.authenticate();
  const login = () => api.googleStart('/app');
  const work = () => api.request('/v1/projects');
  for (const [request, retryAt] of [[me, 17_000], [login, 21_000], [work, 23_000]]) {
    await assert.rejects(request(), { code: 'rate_limited', retryAt });
    await assert.rejects(request(), { code: 'rate_limited', retryAt });
  }
  await api.logout();
  assert.deepEqual(calls, ['me', 'start', 'projects', 'logout']);
});

test('only the limit codes wait: a refused start of the login waits on its own route and other 429s never block work', async t => {
  t.mock.method(Date, 'now', () => 10_000);
  const calls = [];
  const replies = { start: limited('rate_limited', '30'), jobs: limited('unexpected_code', '40') };
  const api = new MemoryApi(async url => {
    const route = url.split('/').at(-1);
    calls.push(route);
    const reply = replies[route];
    delete replies[route];
    return reply ?? json({ items: [] });
  });
  await assert.rejects(api.googleStart('/app'), { status: 429, code: 'rate_limited', retryAt: 40_000 });
  await assert.rejects(api.googleStart('/app'), { code: 'rate_limited', retryAt: 40_000 });
  await api.request('/v1/projects');
  await api.authenticate().catch(() => {});
  // Unknown codes are errors without a wait. An unknown limit code keeps the generic message of a 429, not the one of any failure.
  await assert.rejects(api.request('/v1/jobs'), {
    status: 429, code: 'unexpected_code', retryAt: 50_000,
    message: 'El servidor ha rechazado la petición por un límite. Puedes volver a intentarlo más tarde.',
  });
  await api.request('/v1/jobs');
  await api.request('/v1/events', 'POST', {});
  assert.deepEqual(calls, ['start', 'projects', 'me', 'jobs', 'jobs', 'events']);
});

test('a later short response preserves the current wait until clearSession', async t => {
  let now = 10_000;
  t.mock.method(Date, 'now', () => now);
  const replies = new Map();
  let notes = 0;
  const api = new MemoryApi(async url => {
    const route = url.split('/').at(-1);
    if (route === 'notes') { notes++; return json({ items: [] }); }
    return new Promise(resolve => replies.set(route, resolve));
  });
  const first = api.request('/v1/projects');
  const second = api.request('/v1/jobs');
  replies.get('projects')(limited('rate_limited', '20'));
  await assert.rejects(first, { retryAt: 30_000 });
  replies.get('jobs')(limited('rate_limited', '2'));
  await assert.rejects(second, { retryAt: 12_000 });
  now = 12_001;
  await assert.rejects(api.request('/v1/notes'), { retryAt: 30_000 });
  assert.equal(notes, 0);
  api.clearSession();
  assert.deepEqual(await api.request('/v1/notes'), { items: [] });
  assert.equal(notes, 1);
});
const draft = () => createEvent({ projectId: 'alpha', sessionId: 'sesión 🚀', agentId: 'agent-1', type: 'learning', payload: {
  title: '<script>título</script>', content: 'texto', problem: 'Problema', correction: 'Corrección', tags: ['uno,dos', 'dijo:"sí"', 'área 🚀'], evidence: ['test-1'], validation_status: 'observed',
} }, (() => { let id = 0; return () => `id-${++id}`; })(), () => '2026-11-04T08:00:00.000Z');
const receipt = event => ({ event_id: event.event_id, item_id: event.item_id, version: event.version, status: 'accepted', jobs: ['job-1'] });

test('cookie session rehydration adds RAM CSRF to POST reads and mutations; logout clears it', async () => {
  const calls = [];
  const api = new MemoryApi(async (url, options) => { calls.push({ url, options }); return json(url.endsWith('/me') ? auth : {}); });
  await api.authenticate();
  await api.request('/v1/search', 'POST', { project_ids: ['alpha'], q: 'test' });
  assert.equal(calls[0].url, '/memory-api/v1/auth/me');
  assert.equal(calls[0].options.credentials, 'include');
  assert.equal(calls[1].options.headers['X-CSRF-Token'], auth.csrf_token);
  assert.equal(calls[1].options.headers.Authorization, undefined);
  assert.equal(calls[1].options.cache, 'no-store');
  await api.logout(); await api.request('/v1/search', 'POST', {});
  assert.equal(calls.at(-1).options.headers['X-CSRF-Token'], undefined);
});

test('lost acceptance response retries exact body, IDs, timestamp and original payload', async () => {
  const bodies = []; let buildCount = 0;
  const api = new MemoryApi(async (_url, options) => { bodies.push(options.body); if (bodies.length === 1) throw new TypeError('secret provider URL'); return json(receipt(JSON.parse(options.body))); });
  const submission = new EventSubmission();
  await assert.rejects(submission.submit(api, () => { buildCount++; return draft(); }), error => error instanceof MemoryApiError && error.status === 0 && !error.message.includes('provider'));
  const initial = submission.pending;
  const accepted = await submission.submit(api, () => { throw new Error('must not rebuild'); });
  assert.equal(buildCount, 1); assert.equal(bodies[0], bodies[1]);
  assert.equal(JSON.parse(bodies[1]).occurred_at, initial.occurred_at);
  assert.deepEqual(JSON.parse(bodies[1]).payload.tags, ['uno,dos', 'dijo:"sí"', 'área 🚀']);
  assert.equal(accepted.item_id, initial.item_id);
  await submission.submit(api, () => { throw new Error('must not resend accepted event'); }); assert.equal(bodies.length, 2);
});

test('response claiming a different event is unconfirmed and retains original retry identity', async () => {
  let body;
  const api = new MemoryApi(async (_url, options) => { body = JSON.parse(options.body); return json({ ...receipt(body), event_id: 'wrong-id' }); });
  const submission = new EventSubmission();
  await assert.rejects(submission.submit(api, draft), error => error instanceof MemoryApiError && error.code === 'invalid_receipt');
  assert.equal(submission.pending.event_id, body.event_id);
});

test('submission excludes concurrent double clicks and detaches payload from mutable form data', async () => {
  let release; let wire;
  const api = new MemoryApi(async (_url, options) => { wire = options.body; await new Promise(resolve => release = resolve); return json(receipt(JSON.parse(wire))); });
  const event = draft(); const submission = new EventSubmission(); const pending = submission.submit(api, () => event);
  event.payload.title = 'edited after send';
  await assert.rejects(submission.submit(api, draft), /curso/);
  assert.equal(submission.pending.payload.title, '<script>título</script>');
  release(); await pending;
});

test('public errors redact backend text and reject unsafe request IDs', async () => {
  const api = new MemoryApi(async () => json({ error: { code: 'db_error', message: 'postgres://private:password@host' }, request_id: 'safe-id-42' }, 503));
  await assert.rejects(api.request('/v1/projects'), error => error.requestId === 'safe-id-42' && !error.message.includes('password'));
  const invalid = new MemoryApiError(500, 'unknown', '<script>secret</script>'); assert.equal(invalid.requestId, undefined);
});

test('corpus admission limits explain budgets and input size without pretending to be version conflicts', () => {
  const budget = new MemoryApiError(409,'corpus_answer_budget_exceeded');
  assert.match(budget.message,/presupuesto de admisión/);assert.match(budget.message,/no restablece/);assert.doesNotMatch(budget.message,/versión o el identificador/);
  const input = new MemoryApiError(422,'corpus_answer_input_budget');assert.match(input.message,/Acota las fuentes/);assert.match(input.message,/conversación nueva/);
});

test('abort stays an abort so canceled navigation cannot become a visible network failure', async () => {
  const abort = new AbortController(); abort.abort(); const api = new MemoryApi(async (_url, options) => { assert.equal(options.signal, abort.signal); throw new DOMException('Aborted', 'AbortError'); });
  await assert.rejects(api.request('/v1/projects', 'GET', undefined, abort.signal), error => error.name === 'AbortError');
});

test('what is not found says that it is gone or no longer shared, and does not ask to try again', () => {
  assert.equal(new MemoryApiError(404, 'not_found').message, 'No se encuentra: ya no existe, o ya no tienes acceso.'); assert.match(new MemoryApiError(500, 'x').message, /volver a intentarlo/);
});

test('only absolute http(s) source links are clickable and tag punctuation survives round trip', () => {
  for (const input of ['javascript:alert(1)', 'data:text/html,<script>', 'file:///C:/private', '//remote.test/path', '/local', 'not a URL']) assert.equal(safeHttpUrl(input), null);
  assert.equal(safeHttpUrl('https://example.test/fuente?q=%22sí%22'), 'https://example.test/fuente?q=%22s%C3%AD%22');
  assert.deepEqual(lines(' uno,dos\n dijo:"sí"\r\nárea 🚀\n uno,dos\n'), ['uno,dos', 'dijo:"sí"', 'área 🚀']);
});

test('version updates require explicit monotonically advancing version', () => {
  const base = { projectId: 'alpha', sessionId: 'session', agentId: 'agent', type: 'note', itemId: 'item', payload: { title: 'Title', content: 'Content' } };
  assert.throws(() => createEvent(base), /versión/);
  assert.throws(() => createEvent({ ...base, version: 1 }), /versión/);
  const event = createEvent({ ...base, version: 2 }, () => 'id', () => 'time'); assert.equal(event.version, 2); assert.equal(event.item_id, 'item');
});

const flushActivity = () => new Promise(resolve => setImmediate(resolve));
function activityApi(sources) {
  return new MemoryApi(async (url, init) => {
    const source = activityFixture(url, init);
    sources.push(source);
    return source.response;
  });
}
test('activity owns one credentialed connection, filters project metadata and closes on abort', async () => {
  const sources = []; const received = []; const saved = []; const controller = new AbortController();
  const feed = new ActivitySubscription({ api: activityApi(sources), projectId: 'alpha', signal: controller.signal, state() {}, refreshIdentity: async () => {}, receive: event => received.push(event), saveCursor: cursor => saved.push(cursor) });
  feed.connect(); await flushActivity(); feed.connect(); await flushActivity();
  assert.equal(sources[0].closed, 1); assert.equal(sources[1].url, '/memory-api/v1/activity?project_id=alpha&start=now');
  assert.equal(sources[1].init.credentials, 'include'); assert.equal(sources[1].init.headers.Accept, 'text/event-stream');
  sources[1].emit('activity', { event_id: 'wrong', project_id: 'beta', body: 'secret' }, 'foreign-cursor');
  sources[1].emit('activity', { event_id: 'e1', project_id: 'alpha', body: '<script>secret</script>', title: 'private', event_type: 'note' }, 'opaque/cursor+1');
  sources[1].emit('activity', { event_id: 'e1', project_id: 'alpha' }, 'opaque/cursor+1');
  await flushActivity();
  assert.equal(received.length, 1); assert.equal(received[0].body, undefined); assert.equal(received[0].title, undefined); assert.equal(saved.includes('foreign-cursor'), false);
  controller.abort(); assert.equal(sources[1].closed, 1); feed.connect(); assert.equal(sources.length, 2);
});
test('of a server that ignores `start`, the first connection without a cursor receives the whole history of the project, and what was there before the view opened is not new', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const opened = Date.parse('2026-12-24T10:00:00Z'); const ago = seconds => new Date(opened - seconds * 1000).toISOString();
  const follow = async (initialCursor, date) => {
    const sources = []; const received = []; const saved = [];
    const api = new MemoryApi(async (url, init) => { const source = activityFixture(url, init); if (date) source.response.headers.set('Date', new Date(date + sources.length * 60_000).toUTCString()); sources.push(source); return source.response; });
    const feed = new ActivitySubscription({ api, projectId: 'alpha', signal: new AbortController().signal, initialCursor, state() {}, refreshIdentity: async () => {}, receive: event => received.push(event.event_id), saveCursor: cursor => saved.push(cursor) });
    t.after(() => feed.dispose()); feed.connect(); await flushActivity(); return { sources, received, saved };
  };
  const first = await follow(undefined, opened);
  first.sources[0].emit('activity', { event_id: 'old', project_id: 'alpha', created_at: ago(3600) }, 'c1'); first.sources[0].emit('activity', { event_id: 'just', project_id: 'alpha', created_at: ago(2) }, 'c2');
  await flushActivity(); assert.deepEqual(first.received, ['just'], 'the view may have been read before it was written'); assert.deepEqual(first.saved, ['c1', 'c2'], 'the next connection goes on from here');
  // Nothing had been written when it opened: what is written before the second connection, a minute later, is new.
  const empty = await follow(undefined, opened); empty.sources[0].emit('end', { reason: 'reconnect' }); await flushActivity(); t.mock.timers.tick(3000); await flushActivity();
  empty.sources[1].emit('activity', { event_id: 'meanwhile', project_id: 'alpha', created_at: ago(-20) }, 'c1'); await flushActivity(); assert.deepEqual(empty.received, ['meanwhile']);
  // With a cursor all that comes is later than what was seen; without the time of the server, nothing is hidden.
  for (const [cursor, date] of [['seen', opened], [undefined, undefined]]) { const { sources, received } = await follow(cursor, date); sources[0].emit('activity', { event_id: 'old', project_id: 'alpha', created_at: ago(3600) }, 'c1'); await flushActivity(); assert.deepEqual(received, ['old']); }
});
test('what this page wrote itself is not new activity, and neither is what was written well before the view opened', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const opened = Date.parse('2026-12-24T10:00:00Z'); const ago = seconds => new Date(opened - seconds * 1000).toISOString(); const sources = []; const posts = [];
  const api = new MemoryApi(async (url, init) => {
    if (init.method === 'POST') { const event = JSON.parse(init.body); posts.push(event); return posts.length === 1 ? new Response('{}', { status: 503 }) : json({ event_id: event.event_id, item_id: event.item_id, version: 1, status: 'accepted', jobs: [] }); }
    const source = activityFixture(url, init); source.response.headers.set('Date', new Date(opened).toUTCString()); sources.push(source); return source.response;
  });
  const submission = new EventSubmission(); const build = () => createEvent({ projectId: 'alpha', sessionId: 's', agentId: 'ana', type: 'note', payload: { title: 'Mía', content: 'Texto', category: '', tags: [], validation_status: 'unverified' } });
  await assert.rejects(submission.submit(api, build)); const own = submission.pending.event_id; // without an answer it may have been written
  const follow = async initialCursor => {
    const received = []; const saved = [];
    const feed = new ActivitySubscription({ api, projectId: 'alpha', signal: new AbortController().signal, initialCursor, state() {}, refreshIdentity: async () => {}, receive: event => received.push(event.event_id), saveCursor: cursor => saved.push(cursor) });
    t.after(() => feed.dispose()); feed.connect(); await flushActivity(); const source = sources.at(-1);
    source.emit('activity', { event_id: 'shown', project_id: 'alpha', created_at: ago(5) }, 'c1'); source.emit('activity', { event_id: own, project_id: 'alpha', created_at: ago(1) }, 'c2'); source.emit('activity', { event_id: 'theirs', project_id: 'alpha', created_at: ago(1) }, 'c3');
    await flushActivity(); return { received, saved };
  };
  assert.deepEqual(await follow(), { received: ['theirs'], saved: ['c1', 'c2', 'c3'] }, 'five seconds before, the view had already read it');
  assert.deepEqual((await follow('seen')).received, ['shown', 'theirs'], 'the next view of the same page goes on from the cursor');
});
test('normal SSE end reconnects with the cursor while errors stop and check identity once', async t => {
  const sources = []; const states = []; let checks = 0;
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const feed = new ActivitySubscription({ api: activityApi(sources), projectId: 'alpha', signal: new AbortController().signal, state: (...state) => states.push(state), receive() {}, refreshIdentity: async () => { checks++; throw new Error('expired'); } });
  t.after(() => feed.dispose());
  feed.connect(); sources[0].emit('activity', { event_id: 'e1', project_id: 'alpha' }, 'opaque/+cursor='); sources[0].emit('end', { reason: 'reconnect' });
  await flushActivity();
  assert.equal(sources[0].closed, 1); assert.equal(checks, 0); assert.equal(states.at(-1)[0], 'reconnecting');
  t.mock.timers.tick(3000); await flushActivity();
  assert.match(sources[1].url, /cursor=opaque%2F%2Bcursor%3D/);
  sources[1].emit('error', { error: { code: 'forbidden', message: 'private backend details' } }); await flushActivity();
  assert.equal(checks, 1); assert.equal(sources[1].closed, 1); assert.deepEqual(states.at(-1), ['stopped', 'forbidden']);
  assert.equal(sources.length, 2);
});
test('paged merge deduplicates by collection/project identity and retains the newest version', () => {
  const first = [{ project_id: 'alpha', item_id: 'same', version: 2, title: 'current' }, { project_id: 'beta', item_id: 'same', version: 1 }];
  const merged = mergePages(first, [{ project_id: 'alpha', item_id: 'same', version: 1, title: 'old' }, { project_id: 'alpha', item_id: 'new', version: 1 }], 'notes');
  assert.equal(merged.length, 3); assert.equal(merged[0].title, 'current');
  assert.equal(mergePages([{ project_id: 'alpha', event_id: 'e1' }], [{ project_id: 'alpha', event_id: 'e1' }, { project_id: 'alpha', event_id: 'e2' }], 'history').length, 2);
});

// T-75 (CA-43, P-02): the access routes of the portal. Each method calls its /v1 operation with the body and the CSRF token
// of the session, and every operation it calls is in the exported contract (docs/contracts/memory-platform.openapi.json).
const accessCalls = async () => {
  const calls = [];
  const api = new MemoryApi(async (url, options) => {
    calls.push({ url: url.replace('/memory-api', ''), method: options.method, csrf: options.headers['X-CSRF-Token'], body: options.body === undefined ? undefined : JSON.parse(options.body) });
    return json(url.endsWith('/me') ? auth : { items: [] });
  });
  await api.authenticate();
  calls.length = 0;
  await api.ownIdentities();
  await api.ownSessions();
  await api.revokeOtherSessions();
  await api.users();
  await api.setUserDisabled('user/1', true);
  await api.replaceGrants('user/1', [{ project_id: 'alpha', permissions: ['read', 'write'] }]);
  await api.userSessions('user/1');
  await api.revokeUserSessions('user/1');
  await api.keys();
  await api.createKey({ name: 'agente', project_ids: ['alpha'], scopes: ['read'], ttl_days: 90 });
  await api.rotateKey('key/1', 86400, 365);
  await api.rotateKey('key/1', 0, 90);
  await api.revokeKey('key/1');
  await api.oauthRequest('request/1');
  await api.decideOAuthRequest('request/1', { approve: true, project_ids: ['alpha'], level: 'read', ttl_days: 90 });
  await api.decideOAuthRequest('request/1', { approve: false });
  await api.verifyDeviceCode('BCDF-GHJK');
  return calls;
};

test('of two reads of the session at once, the token of the last one asked is the one that is sent', async () => {
  const answers = [];
  let sent;
  const api = new MemoryApi((url, options) => {
    if (url.endsWith('/me')) return new Promise(resolve => answers.push(token => resolve(json({ ...auth, csrf_token: token }))));
    sent = options.headers['X-CSRF-Token'];
    return Promise.resolve(json({ status: 'denied', redirect_to: null }));
  });
  const reads = [api.authenticate(), api.authenticate()];
  answers[1]('of-the-last'); answers[0]('of-the-first');
  await Promise.all(reads);
  await api.decideOAuthRequest('request-1', { approve: false });
  assert.equal(sent, 'of-the-last');
});

test('each access method calls its /v1 route with its body and the CSRF token of the session', async () => {
  const calls = await accessCalls();
  assert.deepEqual(calls.map(c => [c.method, c.url, c.body]), [
    ['GET', '/v1/auth/identities', undefined],
    ['GET', '/v1/auth/sessions', undefined],
    ['POST', '/v1/auth/sessions/revoke-others', undefined],
    ['GET', '/v1/users/directory', undefined],
    ['PATCH', '/v1/users/user%2F1', { disabled: true }],
    ['PUT', '/v1/users/user%2F1/grants', { grants: [{ project_id: 'alpha', permissions: ['read', 'write'] }] }],
    ['GET', '/v1/users/user%2F1/sessions', undefined],
    ['POST', '/v1/users/user%2F1/sessions/revoke', undefined],
    ['GET', '/v1/keys', undefined],
    ['POST', '/v1/keys', { name: 'agente', project_ids: ['alpha'], scopes: ['read'], ttl_days: 90 }],
    ['POST', '/v1/keys/key%2F1/rotate', { grace_seconds: 86400, ttl_days: 365 }],
    ['POST', '/v1/keys/key%2F1/rotate', { grace_seconds: 0, ttl_days: 90 }],
    ['DELETE', '/v1/keys/key%2F1', undefined],
    ['GET', '/v1/oauth/requests/request%2F1', undefined],
    ['POST', '/v1/oauth/requests/request%2F1/decision', { approve: true, project_ids: ['alpha'], level: 'read', ttl_days: 90 }],
    ['POST', '/v1/oauth/requests/request%2F1/decision', { approve: false }],
    ['POST', '/v1/oauth/device/verify', { user_code: 'BCDF-GHJK' }],
  ]);
  for (const call of calls) assert.equal(call.csrf, call.method === 'GET' ? undefined : auth.csrf_token, `${call.method} ${call.url}`);
});

test('the access methods only call operations of the exported contract', async () => {
  const contract = JSON.parse(await readFile(new URL('../../docs/contracts/memory-platform.openapi.json', import.meta.url), 'utf8'));
  const operations = Object.entries(contract.paths).flatMap(([path, methods]) => Object.keys(methods).map(method => [method.toUpperCase(), new RegExp('^' + path.replace(/\{[^}]+\}/g, '[^/]+') + '$')]));
  for (const call of await accessCalls()) {
    assert.ok(operations.some(([method, pattern]) => method === call.method && pattern.test(call.url.split('?')[0])), `${call.method} ${call.url} is not in memory-platform.openapi.json`);
  }
});

test('the identity carries the capabilities and the key the server publishes, and lists unwrap their items', async () => {
  const identity = { ...auth, capabilities: { actions: [], delegate: {}, delegate_keys: { alpha: ['admin', 'read'] } }, key: { id: 'k1', name: 'agente', prefix: 'mp_abc', expires_at: '2027-01-01T00:00:00Z' } };
  const sessions = { '/memory-api/v1/auth/sessions': [{ id: 's1', expires_at: '2027-01-01T00:00:00Z', current: true }], '/memory-api/v1/users/u%2F1/sessions': [{ id: 's2', expires_at: '2027-01-02T00:00:00Z', current: false }] };
  const api = new MemoryApi(async url => json(url.endsWith('/me') ? identity : url in sessions ? { items: sessions[url] } : { items: [{ id: 'u1' }] }));
  assert.deepEqual(await api.authenticate(), identity);
  assert.deepEqual(await api.ownSessions(), [{ id: 's1', expires_at: '2027-01-01T00:00:00Z', current: true }]);
  assert.deepEqual(await api.userSessions('u/1'), [{ id: 's2', expires_at: '2027-01-02T00:00:00Z', current: false }]);
  assert.deepEqual(await api.users(), [{ id: 'u1' }]);
  assert.deepEqual(await api.keys(), [{ id: 'u1' }]);
});

// The types of the identity follow the exported contract (fix1 and fix2 of the review of phase 13): `Action` is the enum of `Capabilities.actions`; `Capabilities`,
// `Auth` (the `Identity` of `/v1/auth/me`), `Actor` and `KeyIdentity` have its properties, each of its basic type (string, number, boolean, array of, map of or
// the named schema; `null` aside) and optional exactly where the contract does not require it; and `IssuedKey` is `KeyRotated` field by field, except that the
// fields of the rotation are optional, because a key just made (`POST /v1/keys`, a response without a schema) has none.
const ROTATION_ONLY = ['previous_expires_at', 'previous_id'];
const tsKind = (types, text) => {
  const type = text.replace(/\s*\|\s*null\b/g, '').replace(/\s*\|\s*\(string & \{\}\)$/, '').trim();
  const record = /^Record<string,\s*(.+)>$/.exec(type);
  const alias = new RegExp(`export type ${type} = ([^;]*);`).exec(types);
  if (type.endsWith('[]')) return `array<${tsKind(types, type.slice(0, -2))}>`;
  if (record) return `map<${tsKind(types, record[1])}>`;
  if (/^'[^']*'(\s*\|\s*'[^']*')*$/.test(type)) return 'string';
  return alias ? tsKind(types, alias[1]) : type;
};
const schemaKind = schema => {
  const options = (schema.anyOf ?? [schema]).filter(option => option.type !== 'null');
  assert.equal(options.length, 1, JSON.stringify(schema));
  const [one] = options;
  if (one.$ref) return one.$ref.split('/').at(-1);
  if (one.type === 'array') return `array<${schemaKind(one.items)}>`;
  if (one.type === 'object' && one.additionalProperties) return `map<${schemaKind(one.additionalProperties)}>`;
  return one.type === 'integer' ? 'number' : one.type;
};
// The same with everything the page of the consent decides on: `null` and the values of an enumeration (sorted; `…` when others may come).
const exactType = (types, text) => {
  const options = text.split('|').map(option => option.trim());
  const alias = options.length === 1 && new RegExp(`export type ${options[0]} = ([^;]*);`).exec(types);
  if (alias) return exactType(types, alias[1]);
  if (options.length === 1 && text.endsWith('[]')) return `array<${exactType(types, text.slice(0, -2))}>`;
  return options.map(option => option === '(string & {})' ? '…' : option).sort().join(' | ');
};
const exactSchema = schema => (schema.anyOf ?? [schema]).flatMap(one => {
  if (one.$ref) return [one.$ref.split('/').at(-1)];
  if (one.type === 'array') return [`array<${exactSchema(one.items)}>`];
  if (one.type === 'string' && one.enum) return [...one.enum.map(value => `'${value}'`), ...(one['x-kairos-open-enum'] ? ['…'] : [])];
  return [one.type === 'integer' ? 'number' : one.type];
}).sort().join(' | ');
const typeFields = (types, name) => {
  const body = new RegExp(`export interface ${name} \\{([^}]*)\\}`).exec(types);
  assert.ok(body, `interface ${name} in memory-types.ts`);
  return Object.fromEntries(body[1].split(';').map(field => field.trim()).filter(Boolean).map(field => {
    const [, key, optional, type] = /^(\w+)(\??):\s*(.+)$/.exec(field);
    return [key, { optional: optional === '?', type: tsKind(types, type) }];
  }));
};
const fieldsOf = schema => Object.fromEntries(Object.entries(schema.properties).map(([key, property]) => [key, { optional: !(schema.required ?? []).includes(key), type: schemaKind(property) }]));

test('the types of the consent are the ones of the contract, with their nulls and values', async () => {
  const { components: { schemas } } = JSON.parse(await readFile(new URL('../../docs/contracts/memory-platform.openapi.json', import.meta.url), 'utf8'));
  const types = await readFile(new URL('../src/memory-types.ts', import.meta.url), 'utf8');
  const members = text => Object.fromEntries(text.split(';').map(field => field.trim()).filter(Boolean).map(field => {
    const [, key, optional, type] = /^(\w+)(\??):\s*(.+)$/s.exec(field);
    return [key, (optional ? 'optional ' : '') + exactType(types, type)];
  }));
  const wanted = ({ properties, required }) => Object.fromEntries(Object.entries(properties).map(([key, schema]) => [key, (required.includes(key) ? '' : 'optional ') + exactSchema(schema)]));
  for (const name of ['OAuthApplication', 'OAuthProject', 'OAuthRequest', 'OAuthDecided'])
    assert.deepEqual(members(new RegExp(`export interface ${name} \\{([^}]*)\\}`).exec(types)[1]), wanted(schemas[name]), name);
  // The body: to refuse is only that; to approve needs every other field, which the contract lets out (or null) because a refusal has none.
  const { approve, ...choices } = wanted(schemas.OAuthDecision);
  assert.equal(approve, 'boolean');
  const decision = /export type OAuthDecision = ([^\n]*);\n/.exec(types)[1];
  assert.deepEqual([...decision.matchAll(/\{([^}]*)\}/g)].map(arm => members(arm[1])),
    [{ approve: 'false' }, { approve: 'true', ...Object.fromEntries(Object.entries(choices).map(([key, type]) => [key, type.replace('optional ', '').split(' | ').filter(option => option !== 'null').join(' | ')])) }]);
  assert.equal(decision.replace(/\{[^}]*\}/g, '').trim(), '|', 'and there is no third one');
});

test('the identity types of the portal follow the exported contract', async () => {
  const contract = JSON.parse(await readFile(new URL('../../docs/contracts/memory-platform.openapi.json', import.meta.url), 'utf8'));
  const types = await readFile(new URL('../src/memory-types.ts', import.meta.url), 'utf8');
  const schemas = contract.components.schemas;
  const identity = contract.paths['/v1/auth/me'].get.responses['200'].content['application/json'].schema.$ref.split('/').at(-1);
  const action = /export type Action = ([^;]*);/.exec(types);
  assert.ok(action, 'type Action in memory-types.ts');
  assert.equal(action[1].includes('(string & {})'), schemas.Capabilities.properties.actions.items['x-kairos-open-enum']);
  assert.deepEqual([...action[1].matchAll(/'([^']+)'/g)].map(m => m[1]).sort(),
    // The contract only grows, so it keeps the action of the passwords; the server does not publish it and no control of the portal knows it (T-44).
    schemas.Capabilities.properties.actions.items.enum.filter(value => value !== 'account.password').sort());
  for (const [type, schema] of [['Capabilities', 'Capabilities'], ['Auth', identity], ['Actor', 'Actor'], ['KeyIdentity', 'KeyIdentity'], ['Identity', 'LinkedIdentity'],
    ...['OAuthApplication', 'OAuthProject', 'OAuthRequest', 'OAuthDecided'].map(name => [name, name])]) {
    assert.deepEqual(typeFields(types, type), fieldsOf(schemas[schema]), `${type} against ${schema}`);
  }
  const rotated = fieldsOf(schemas.KeyRotated);
  for (const key of ROTATION_ONLY) {
    assert.equal(rotated[key].optional, false, `${key} is a field of every rotation`);
    rotated[key] = { ...rotated[key], optional: true };
  }
  assert.deepEqual(typeFields(types, 'IssuedKey'), rotated, 'IssuedKey against KeyRotated');
});
test('what is not new is counted from when the view opened, however late the first connection comes', async t => {
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'], now: Date.parse('2026-12-24T10:00:00Z') }); const start = Date.now(); const at = seconds => new Date(start + seconds * 1000).toISOString();
  /** `refuse`: what the server answers to each try before it lets it connect. */
  const follow = async refuse => {
    const first = (Date.now() - start) / 1000; const sources = []; const received = []; let tries = 0;
    const api = new MemoryApi(async (url, init) => { const answer = await refuse(++tries); if (answer) return answer; const source = activityFixture(url, init); source.response.headers.set('Date', new Date(Date.now()).toUTCString()); sources.push(source); return source.response; });
    const feed = new ActivitySubscription({ api, projectId: 'alpha', signal: new AbortController().signal, state() {}, refreshIdentity: async () => {}, receive: event => received.push(event.event_id) });
    t.after(() => feed.dispose()); feed.connect(); await flushActivity(); return { feed, sources, received, first };
  };
  const say = async ({ sources, received }, first, meanwhile) => { const [source] = sources; source.emit('activity', { event_id: 'before', project_id: 'alpha', created_at: at(first - 10) }, 'c1'); source.emit('activity', { event_id: 'meanwhile', project_id: 'alpha', created_at: at(first + meanwhile) }, 'c2'); await flushActivity(); return received; };
  const limited = await follow(tries => tries === 1 ? json({ error: { code: 'too_many_streams' } }, 429, { 'Retry-After': '60' }) : undefined);
  assert.equal(limited.sources.length, 0); t.mock.timers.tick(60_000); await flushActivity(); assert.deepEqual(await say(limited, limited.first, 20), ['meanwhile'], 'after a 429');
  const lost = await follow(tries => tries === 1 ? json({ error: { code: 'service_unavailable' } }, 503) : undefined);
  t.mock.timers.tick(300_000); lost.feed.connect(); await flushActivity(); assert.deepEqual(await say(lost, lost.first, 100), ['meanwhile'], 'connected by hand five minutes later');
  // The connection itself takes its time.
  let connect; const slow = await follow(() => new Promise(resolve => { connect = resolve; })); t.mock.timers.tick(10_000); connect(); await flushActivity(); assert.deepEqual(await say(slow, slow.first, 4), ['meanwhile'], 'while it connected');
});
test('a submission without an answer is known as stored when the live activity brings it', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] }); const sources = []; let posts = 0; let hold;
  const api = new MemoryApi(async (url, init) => { if (init.method === 'POST') { posts++; if (hold) await new Promise(resolve => { hold = resolve; }); return new Response('{}', { status: 503 }); } const source = activityFixture(url, init); sources.push(source); return source.response; });
  const received = []; let own = 0; const feed = new ActivitySubscription({ api, projectId: 'alpha', signal: new AbortController().signal, state() {}, refreshIdentity: async () => {}, own: () => own++, receive: event => received.push(event.event_id) });
  t.after(() => feed.dispose()); feed.connect(); await flushActivity(); let turn = 0; let made = 0; const next = () => ({ ...draft(), event_id: `event-${++made}` });
  const arrives = async submission => { sources[0].emit('activity', { event_id: submission.pending.event_id, project_id: 'alpha' }, 'c' + ++turn); await flushActivity(); };
  // Nobody finishes it: the view is refreshed, and nothing is announced.
  const alone = new EventSubmission(); await assert.rejects(alone.submit(api, next)); await arrives(alone); assert.equal(own, 1); assert.deepEqual(received, []);
  const receipt = await alone.submit(api, next); assert.equal(posts, 1, 'it is not sent again'); assert.deepEqual([receipt.event_id, receipt.item_id, receipt.version, receipt.unread], [alone.pending.event_id, alone.pending.item_id, 1, true]);
  // Its form is there: it finishes, and refreshes by itself.
  let finished = 0; const open = new EventSubmission(() => { finished++; return true; }); await assert.rejects(open.submit(api, next)); await arrives(open); assert.deepEqual([own, finished], [1, 1]);
  const closed = new EventSubmission(() => { finished++; return true; }); await assert.rejects(closed.submit(api, next)); closed.forget(); await arrives(closed); assert.deepEqual([own, finished], [2, 1], 'the form has closed');
  // It arrives before its answer, which then is lost.
  hold = true; const early = new EventSubmission(() => { finished++; return true; }); const sending = early.submit(api, next); await flushActivity(); await arrives(early); assert.deepEqual([own, finished], [2, 1], 'it is still being sent'); hold(); assert.equal((await sending).unread, true); assert.deepEqual(received, []);
});
