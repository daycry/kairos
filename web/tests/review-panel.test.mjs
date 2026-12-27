// T-12 of memory-learning (E2E-03, E2E-04): «Revisión», what waits for a decision and what is archived. The whole portal runs over a false server.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { all, tick } from './boundary-dom.mjs';
import { portal, session } from './portal-fixture.mjs';

const person = (permissions = ['read', 'validate'], review = true, projects = ['alpha']) => ({ ...session, features: { observation_state: true, ...(review ? { review: true } : {}) }, projects: Object.fromEntries(projects.map(id => [id, { permissions }])) });
const proposal = (n, more = {}) => ({ id: `r${n}`, kind: 'archive', status: 'open', item_id: `m${n}`, title: `Memoria ${n}`, validation_status: 'observed', reason: 'unused', created_at: '2026-12-20T10:00:00Z', snoozed_until: null, ...more });
const many = count => Array.from({ length: count }, (_, i) => proposal(i + 1));
const ago = days => new Date(Date.now() - days * 864e5).toISOString().slice(0, 10);
const refusal = (status, code) => new Response(JSON.stringify({ error: { code, message: 'x' } }), { status });
const statuses = { accept: 'accepted', snooze: 'snoozed', reject: 'rejected' };
/** An answer that waits until the test lets it go. */
const held = () => { let release; const wait = new Promise(resolve => { release = resolve; }); return { wait, release }; };

/** A server with a queue and an archive. `decide`: what it answers instead of doing what was asked. `term`: `archive_after_days`; null is a server that does not say it. */
function server({ queue = many(3), archived = [], measured = ago(200), term = 180, decide, size = 50, fail, projects } = {}) {
  const state = { queue: [...queue], archived: [...archived] };
  const page = (items, more) => ({ items, next_cursor: more ? items.at(-1).id.slice(1) : null, has_more: more, measured_since: measured, ...(term === null ? {} : { archive_after_days: term }) });
  state.handler = async (path, body, options) => {
    const [route, query] = path.split('?'); const params = new URLSearchParams(query);
    const failed = await fail?.(route, options.method, state); if (failed) return failed;
    if (projects && route === '/v1/projects') return { projects: projects.map(id => ({ id, title: id, categories: [], capture_mode: 'summary' })) };
    if (projects && route === '/v1/projects/beta/review') return page([proposal(80)], false);
    if (route === '/v1/projects/alpha/review') {
      // The cursor of the server says after which proposal: deciding one of the ones read moves nothing.
      const after = state.queue.filter(item => Number(item.id.slice(1)) > Number(params.get('cursor') ?? 0));
      return page(after.slice(0, size), after.length > size);
    }
    const decided = /^\/v1\/projects\/alpha\/review\/(.+)$/.exec(route);
    if (decided) {
      const answer = await decide?.(decided[1], body, state); if (answer) return answer;
      const found = state.queue.find(item => item.id === decided[1]); state.queue = state.queue.filter(item => item !== found);
      return { id: decided[1], kind: found?.kind ?? 'archive', status: statuses[body.action], item_id: found?.item_id ?? '', snoozed_until: null };
    }
    if (route === '/v1/notes' && params.get('archived') === 'only') return { items: state.archived, has_more: false, next_cursor: null };
    const out = /^\/v1\/notes\/(.+)\/unarchive$/.exec(route);
    if (out) { state.archived = state.archived.filter(item => item.item_id !== out[1]); return { item_id: out[1], archived: false, archived_at: null }; }
    // The card of a memory of the queue, and the archiving from it.
    const versions = /^\/v1\/notes\/(m\d+)\/versions$/.exec(route);
    if (versions) return { project_id: 'alpha', item_id: versions[1], superseded_by: null, has_more: false, chain: [], versions: [{ version: 1, current: true, event_type: 'learning', agent_id: 'codex', session_id: 's', occurred_at: '2026-01-01T10:00:00Z', title: 'Ficha', content: 'Texto', tags: [], validation_status: 'observed' }] };
    if (route === '/v1/projects/alpha/observations/get') return { items: [{ id: body.ids[0], version: 1, title: 'Ficha', content: 'Texto', type: 'learning', session_id: 's' }] };
    const archive = /^\/v1\/notes\/(m\d+)\/archive$/.exec(route);
    if (archive) { state.queue = state.queue.filter(item => item.item_id !== archive[1]); return { item_id: archive[1], archived: true, archived_at: null }; }
  };
  return state;
}
const open = (state, { route = '?view=review&project=alpha', capabilities = person() } = {}) => portal({ route, capabilities, handler: state.handler });
const words = node => node.textContent.replace(/\s+/g, ' ');
const items = app => app.mount.querySelectorAll('.review-item');
const titles = app => items(app).map(row => row.querySelector('.title-button').textContent);
const content = app => words(app.mount.querySelector('.view-content'));
const status = app => words(app.mount.querySelector('.review-status'));
const notice = app => app.mount.querySelector('.live-status');
/** What a row says about itself, next to its buttons. */
const told = row => words(row.querySelector('.review-said'));
const posts = app => app.calls.filter(c => c.options.method === 'POST');
const reads = app => app.calls.filter(c => c.path.startsWith('/v1/projects/alpha/review?'));
const buttonsOf = node => all(node).filter(n => n.tagName === 'button' && !n.hidden);
const labels = node => buttonsOf(node).map(n => n.textContent);
const press = async (app, row, label, detail) => {
  const found = typeof row === 'number' ? app.mount.querySelectorAll('.review-item')[row] : row; const b = buttonsOf(found).find(n => n.textContent === label); assert.ok(b, `missing ${label}`);
  b.focus(); b.dispatchEvent(Object.assign(new Event('click'), detail ? { detail } : {})); await app.settle(); return b;
};
const opened = async (...args) => { const app = await open(...args); app.settle = () => tick(40); app.button = label => all(app.mount).find(n => n.tagName === 'button' && n.textContent === label); return app; };
const menu = app => app.mount.querySelectorAll('.nav-item').map(item => item.dataset.view);
const focused = app => app.document.activeElement.getAttribute('aria-label');

test('each proposal says why it is there, what happens when it is accepted and has a way to read it', async () => {
  const app = await opened(server({ queue: [proposal(1), proposal(2, { kind: 'review', validation_status: 'validated' })] }));
  const [archive, review] = items(app).map(words);
  assert.match(archive, /Nadie la ha citado ni abierto en más de 180 días: si la archivas, deja de salir en las búsquedas, el contexto y las listas, pero no se borra\./);
  assert.match(review, /Está validada, pero nadie la ha citado ni abierto en más de 180 días: si confirmas que sigue valiendo, se queda como está y no se archiva\./);
  assert.deepEqual(labels(items(app)[0]), ['Memoria 1', 'Leer la memoria', 'Archivar', 'Posponer 30 días', 'No archivar']);
  // To dismiss a validated one does the same as to say that it is still good: only one of the two is there.
  assert.deepEqual(labels(items(app)[1]), ['Memoria 2', 'Leer la memoria', 'Sigue valiendo', 'Posponer 30 días']);
  const read = buttonsOf(items(app)[0])[1]; assert.equal(read.getAttribute('aria-label'), 'Leer la memoria: Memoria 1');
  assert.match(content(app), /Archivar no borra.*desarchivar.*«Archivadas».*«Leer la memoria».*«No archivar» y «Sigue valiendo», 360 días/);
  assert.equal(app.document.title, 'Propuestas · Revisión · Kairos');
  await press(app, 0, 'Leer la memoria'); assert.ok(app.dialog()); assert.match(words(app.dialog()), /Ficha/);
});

test('with another term the days are of that term, and without it nothing is made up', async () => {
  const queue = [proposal(1), proposal(2, { kind: 'review' })];
  const app = await opened(server({ queue, term: 120 }));
  for (const row of items(app)) assert.match(words(row), /en más de 120 días/);
  assert.match(content(app), /240 días/); await press(app, 0, 'No archivar'); assert.match(status(app), /no se volverá a proponer en 240 días/);
  const older = await opened(server({ queue, term: null }));
  for (const row of items(older)) assert.match(words(row), /en mucho tiempo/);
  assert.match(content(older), /mucho más tiempo/); assert.doesNotMatch(content(older), /\d+ días: |360|undefined/);
  await press(older, 0, 'No archivar'); assert.match(status(older), /no se volverá a proponer en mucho tiempo/);
});

test('an unknown kind or reason, an empty title and a title with markup do not break the page', async () => {
  const app = await opened(server({ queue: [proposal(1, { kind: 'contradiction', reason: 'conflicts', title: '' }), proposal(2, { reason: 'stale', title: '<img src=x onerror=alert(1)>', validation_status: 'odd' })] }));
  const [kind, reason] = items(app).map(words);
  assert.match(kind, /Memoria sin título/); assert.match(kind, /un motivo que esta página no conoce/); assert.match(kind, /Vuelve a cargar la página/);
  assert.deepEqual(labels(items(app)[0]), ['Memoria sin título', 'Leer la memoria', 'Posponer 30 días', 'Quitar la propuesta'], 'nobody accepts what nobody knows');
  assert.match(reason, /un motivo que esta página no conoce: si la archivas/); assert.match(reason, /<img src=x onerror=alert\(1\)>/);
  assert.equal(all(app.mount).some(n => n.tagName === 'img' && n.src === 'x'), false);
});

test('without `validate` and `read` there is no entry in the menu, and the address explains why', async () => {
  for (const permissions of [['read', 'write'], ['validate'], []]) {
    const state = server(); const app = await opened(state, { capabilities: person(permissions) });
    assert.equal(menu(app).includes('review'), false, String(permissions));
    assert.match(content(app), /validar y leer/, String(permissions));
    assert.equal(app.calls.some(c => c.path.includes('/review')), false); assert.equal(items(app).length, 0);
  }
  const app = await opened(server()); assert.deepEqual(menu(app), ['home', 'search', 'memory', 'review', 'work', 'sessions', 'project']);
});

test('a server without the review has no entry and says so', async () => {
  const app = await opened(server(), { capabilities: person(['read', 'validate'], false) });
  assert.equal(menu(app).includes('review'), false); assert.match(content(app), /todavía no tiene la revisión/); assert.equal(app.calls.some(c => c.path.includes('/review')), false);
});

const said = day => new Intl.DateTimeFormat('es', { dateStyle: 'medium', timeZone: 'UTC' }).format(new Date(day));

test('empty and not measured: it says that nothing is proposed, with the term of the server, and promises no date', async () => {
  const app = await opened(server({ queue: [], measured: null, term: 120 }));
  assert.match(content(app), /aún no se mide/); assert.match(content(app), /más de 120 días/);
  assert.doesNotMatch(content(app), /antes del|180|\b90\b/);
});

test('empty and measured: since when, and the earliest day a proposal could come with that term', async () => {
  const since = ago(10); const app = await opened(server({ queue: [], measured: since, term: 120 }));
  assert.ok(content(app).includes(`Se mide desde el ${said(since)}.`), content(app));
  // The first day has to be older than the term: day 121 at the earliest.
  assert.ok(content(app).includes(`no puede llegar antes del ${said(Date.parse(since) + 121 * 864e5)}`), content(app));
  assert.equal(app.mount.querySelector('.empty').querySelectorAll('p').length, 3, 'since when, what it takes and who changes it, apart');
  for (const condition of [/más de 120 días/, /30 días distintos/, /últimos 30 días/, /apagar/]) assert.match(content(app), condition);
  assert.doesNotMatch(content(app), /180|\b90\b|desactivadas/);
  const old = await opened(server({ queue: [], measured: ago(200) })); assert.match(content(old), /No hay nada que decidir/); assert.doesNotMatch(content(old), /antes del/);
});

test('with the term at 0 the proposals are off: it says so, and what was proposed can still be decided', async () => {
  for (const measured of [null, ago(10)]) {
    const app = await opened(server({ queue: [], measured, term: 0 }));
    assert.match(content(app), /propuestas automáticas están desactivadas en este servidor/); assert.match(content(app), /archivando a mano/);
    assert.doesNotMatch(content(app), /antes del|aún no se mide|Para que Kairos proponga/);
  }
  const app = await opened(server({ term: 0 })); assert.match(content(app), /desactivadas/); assert.equal(items(app).length, 3);
  await press(app, 0, 'Archivar'); assert.equal(posts(app).length, 1); assert.equal(items(app).length, 2);
});

test('with the term at 0 nothing is snoozed: nobody would bring it back', async () => {
  const queue = [proposal(1), proposal(2, { kind: 'review' }), proposal(3, { kind: 'invented' })];
  const app = await opened(server({ queue, term: 0 }));
  assert.deepEqual(items(app).map(row => labels(row).slice(2)), [['Archivar', 'No archivar'], ['Sigue valiendo'], ['Quitar la propuesta']]);
  assert.doesNotMatch(content(app), /Posponer|posponer|0 días/);
  const stale = await opened(server({ term: 0, decide: () => refusal(409, 'review_stale') })); await press(stale, 0, 'Archivar');
  assert.match(told(items(stale)[0]), /no se ha archivado/); assert.doesNotMatch(content(stale), /en un día|revise otra vez/);
});

test('a server that does not say its term: no number and no date are made up', async () => {
  for (const measured of [null, ago(10)]) {
    const app = await opened(server({ queue: [], measured, term: null }));
    assert.match(content(app), /el plazo de esta instalación/); assert.doesNotMatch(content(app), /antes del|180|\b90\b|desactivadas|undefined/);
  }
});

test('accept, snooze and reject send their decision, take the row away and keep the focus in the list', async () => {
  const app = await opened(server());
  await press(app, 0, 'Archivar');
  assert.deepEqual([posts(app).at(-1).path, posts(app).at(-1).body], ['/v1/projects/alpha/review/r1', { action: 'accept' }]);
  assert.deepEqual(items(app).length, 2); assert.match(status(app), /Memoria 1.*archivada.*No se ha borrado.*«Archivadas»/);
  assert.equal(focused(app), 'Leer la memoria: Memoria 2');
  await press(app, 1, 'Posponer 30 días');
  assert.deepEqual(posts(app).at(-1).body, { action: 'snooze', snooze_days: 30 }); assert.match(status(app), /pospuesta 30 días/); assert.equal(focused(app), 'Leer la memoria: Memoria 2');
  await press(app, 0, 'No archivar');
  assert.deepEqual(posts(app).at(-1).body, { action: 'reject' }); assert.equal(items(app).length, 0);
  assert.match(content(app), /No hay nada que decidir/); assert.equal(app.document.activeElement, app.mount.querySelector('.review-status'));
});

test('accepting a `review` says that it is still good, and archives nothing', async () => {
  const app = await opened(server({ queue: [proposal(1, { kind: 'review', validation_status: 'validated' })] }));
  await press(app, 0, 'Sigue valiendo');
  assert.deepEqual(posts(app).map(c => [c.path, c.body]), [['/v1/projects/alpha/review/r1', { action: 'accept' }]]);
  assert.match(status(app), /sigue valiendo.*No se ha archivado/i);
});

test('the sentence of success is of what the server answers, not of what was on the screen', async () => {
  const answer = (kind, state) => ({ id: 'r1', kind, status: state, item_id: 'm1', snoozed_until: null });
  for (const [kind, state, expected] of [['review', 'accepted', /sigue valiendo/], ['archive', 'snoozed', /pospuesta/], ['archive', 'rejected', /descartada/], ['archive', 'later', /decisión guardada/]]) {
    const app = await opened(server({ decide: () => answer(kind, state) })); await press(app, 0, 'Archivar'); assert.match(status(app), expected, `${kind} ${state}`);
  }
});

test('a refusal is said in the card that was pressed, wherever it is in the list', async () => {
  for (const [answer, expected] of [[() => refusal(403, 'forbidden'), /no permite/], [() => refusal(422, 'validation_error'), /Revisa los campos/],
    [() => refusal(429, 'rate_limited'), /límite/], [() => refusal(500, 'x'), /No se ha podido confirmar/], [() => { throw new TypeError('lost'); }, /No se ha podido confirmar/]]) {
    const wait = held(); const app = await opened(server({ queue: many(5), decide: async () => { await wait.wait; return answer(); } }));
    await press(app, 3, 'Archivar');
    const box = () => items(app)[3].querySelector('.review-said');
    assert.equal(box().getAttribute('role'), 'status'); assert.match(told(items(app)[3]), /Guardando la decisión/);
    wait.release(); await app.settle();
    assert.match(told(items(app)[3]), expected); assert.match(told(items(app)[3]), /Memoria 4/); assert.equal(items(app).length, 5); assert.equal(posts(app).length, 1);
    assert.doesNotMatch(status(app), expected, 'once'); assert.ok(box().querySelector('bdi'), 'the title is isolated');
  }
});

test('an answer that is lost does not ask to snooze again', async () => {
  const app = await opened(server({ decide: () => { throw new TypeError('lost'); } })); await press(app, 0, 'Posponer 30 días');
  assert.match(told(items(app)[0]), /puede que se haya guardado.*los días contarían otra vez/); assert.doesNotMatch(content(app), /repetirla/);
  assert.equal(posts(app).length, 1); assert.equal(reads(app).length, 2);
});

/** Three pages of two, of a queue of seven: six rows. */
const paged = async options => {
  const state = server({ queue: many(7), size: 2, ...options }); const app = await opened(state);
  await app.click('Cargar más'); await app.settle(); await app.click('Cargar más'); await app.settle(); assert.equal(items(app).length, 6);
  return { app, state };
};

for (const [name, answer, expected] of [['409 review_conflict', () => refusal(409, 'review_conflict'), /Ya se había decidido sobre.*de otra forma.*No se ha cambiado nada/], ['404', () => refusal(404, 'not_found'), /ya no está/]]) {
  test(`${name}: only that row goes, it says why in its place and the neighbour has the focus`, async () => {
    const { app } = await paged({ decide: () => answer() }); const before = reads(app).length;
    await press(app, 4, 'Archivar');
    assert.deepEqual(titles(app), ['Memoria 1', 'Memoria 2', 'Memoria 3', 'Memoria 4', 'Memoria 6']);
    // After a 404 the list is read, to know that there is still access; after a conflict it is not.
    assert.equal(reads(app).length > before, name === '404', name);
    const note = app.mount.querySelector('.review-note'); assert.match(words(note), expected); assert.doesNotMatch(words(note), /Otra persona/); assert.deepEqual(labels(note), []);
    assert.equal(focused(app), 'Leer la memoria: Memoria 6'); assert.match(content(app), /5 propuestas cargadas/);
  });
}

for (const [name, answer] of [['409 review_stale', () => refusal(409, 'review_stale')], ['a lost answer', () => { throw new TypeError('lost'); }], ['a 503', () => refusal(503, 'x')]]) {
  test(`${name} reads again as many rows as there were, and comes back to the same one`, async () => {
    const { app } = await paged({ decide: () => answer() });
    await press(app, 4, 'Archivar');
    assert.deepEqual(titles(app), ['Memoria 1', 'Memoria 2', 'Memoria 3', 'Memoria 4', 'Memoria 5', 'Memoria 6']);
    assert.equal(focused(app), 'Leer la memoria: Memoria 5'); assert.match(told(items(app)[4]), /Memoria 5/); assert.equal(posts(app).length, 1);
  });
}

test('when the row is gone after reading again, the neighbour has the focus and says what happened', async () => {
  const { app } = await paged({ decide: (id, body, state) => { state.queue = state.queue.filter(item => item.id !== id); throw new TypeError('lost'); } });
  await press(app, 4, 'Archivar');
  assert.equal(focused(app), 'Leer la memoria: Memoria 6'); assert.match(told(items(app)[4]), /No se ha podido confirmar.*Memoria 5/);
});

test('archiving from the card keeps the place in a long list', async () => {
  const { app } = await paged({});
  await press(app, 4, 'Leer la memoria'); await app.confirm('Archivar'); await app.confirm('Confirmar archivado'); await app.settle();
  assert.deepEqual(titles(app), ['Memoria 1', 'Memoria 2', 'Memoria 3', 'Memoria 4', 'Memoria 6', 'Memoria 7']);
  await app.click('Cerrar'); await app.settle();
  assert.equal(focused(app), 'Leer la memoria: Memoria 6');
});

test('a proposal that was decided does not come back with a reading that left before', async () => {
  const wait = held(); let count = 0; const snapshot = many(3);
  const app = await opened(server({ decide: id => id === 'r1' ? refusal(409, 'review_stale') : undefined,
    fail: async route => { if (route === '/v1/projects/alpha/review' && count++) { await wait.wait; return { items: snapshot, has_more: false, next_cursor: null, measured_since: ago(200), archive_after_days: 180 }; } } }));
  await press(app, 0, 'Archivar'); await press(app, 1, 'Posponer 30 días'); assert.deepEqual(titles(app), ['Memoria 1', 'Memoria 3']);
  wait.release(); await app.settle(); assert.deepEqual(titles(app), ['Memoria 1', 'Memoria 3']);
});

test('the count does not stay behind when the next page cannot be read', async () => {
  let count = 0; const app = await opened(server({ queue: many(3), size: 1, fail: route => route === '/v1/projects/alpha/review' && count++ ? refusal(503, 'unavailable') : undefined }));
  await press(app, 0, 'Archivar');
  assert.equal(items(app).length, 0); assert.doesNotMatch(content(app), /1 propuesta cargada|No hay nada que decidir/); assert.match(status(app), /No se pudo cargar/);
});

test('two quick presses are one decision, and the second click of a double click decides nothing', async () => {
  const wait = held(); const app = await opened(server({ decide: async () => { await wait.wait; } }));
  await press(app, 0, 'Archivar'); await press(app, 0, 'Archivar'); await press(app, 0, 'No archivar');
  assert.equal(posts(app).length, 1); wait.release(); await app.settle(); assert.equal(items(app).length, 2);
  // The row that moved up is under the pointer.
  await press(app, 0, 'Archivar', 2); assert.equal(posts(app).length, 1);
});

test('a long queue comes in pages: the focus goes to the first new one, and deciding the last one shown brings the next', async () => {
  const app = await opened(server({ size: 2, queue: many(5) }));
  assert.equal(items(app).length, 2); assert.match(content(app), /2 propuestas cargadas · hay más/);
  const more = app.button('Cargar más'); more.focus(); await app.click('Cargar más'); await app.settle();
  assert.equal(items(app).length, 4); assert.match(reads(app).at(-1).path, /cursor=2/); assert.equal(app.document.activeElement, more, 'there is more to ask for');
  await app.click('Cargar más'); await app.settle(); assert.equal(more.hidden, true); assert.equal(focused(app), 'Leer la memoria: Memoria 5');
  const other = await opened(server({ size: 1, queue: many(2) }));
  await press(other, 0, 'Archivar'); assert.deepEqual(titles(other), ['Memoria 2']);
});

test('a list that cannot be read says so and can be asked again', async () => {
  let down = true; const app = await opened(server({ fail: route => down && route === '/v1/projects/alpha/review' ? refusal(503, 'unavailable') : undefined }));
  assert.match(status(app), /No se pudo cargar/); assert.doesNotMatch(content(app), /No hay nada que decidir/);
  down = false; await app.click('Volver a intentar'); assert.equal(items(app).length, 3); assert.equal(status(app), '');
});

test('without access any more, the titles do not stay on the screen', async () => {
  for (const code of [401, 403, 404]) {
    let count = 0; const app = await opened(server({ decide: () => refusal(409, 'review_stale'), fail: route => route === '/v1/projects/alpha/review' && count++ ? refusal(code, 'x') : undefined }));
    await press(app, 0, 'Archivar');
    assert.equal(items(app).length, 0, String(code)); assert.doesNotMatch(content(app), /Memoria 2|propuestas cargadas|No hay nada que decidir/); assert.match(status(app), /No se pudo cargar/);
  }
});

test('404 because the person is out of the project: the queue is emptied and says why', async () => {
  let out = false; const app = await opened(server({ decide: () => { out = true; return refusal(404, 'not_found'); }, fail: route => out && route === '/v1/projects/alpha/review' ? refusal(404, 'not_found') : undefined }));
  await press(app, 0, 'Archivar');
  assert.equal(items(app).length, 0); assert.equal(app.mount.querySelector('.review-note'), null); assert.doesNotMatch(content(app), /Memoria \d|cargada|ya no está:/);
  assert.match(status(app), /No se pudo cargar la lista\..*ya no tienes acceso/);
});

test('401 when deciding empties the queue, as when reading', async () => {
  const app = await opened(server({ decide: () => refusal(401, 'unauthorized') }));
  await press(app, 0, 'Archivar');
  assert.equal(items(app).length, 0); assert.doesNotMatch(content(app), /Memoria \d|cargada/);
  assert.match(status(app), /No se ha guardado la decisión\. La sesión ha caducado/); assert.equal(app.document.activeElement, app.mount.querySelector('.review-status'));
});

test('a reading of the queue does not take the keyboard from where the person has gone meanwhile', async () => {
  const wait = held(); let count = 0;
  const app = await opened(server({ decide: () => refusal(409, 'review_stale'), fail: async route => { if (route === '/v1/projects/alpha/review' && ++count === 2) await wait.wait; } }));
  await press(app, 0, 'Archivar'); const other = buttonsOf(items(app)[2])[1]; other.focus();
  wait.release(); await app.settle();
  assert.equal(app.document.activeElement, other); assert.match(told(items(app)[0]), /no se ha archivado/);
});

test('a late answer of the queue is not told to another account that entered in this browser', async () => {
  const wait = held(); let other = false;
  const capabilities = person(['read', 'write', 'validate', 'admin']); capabilities.projects.alpha.share = ['read'];
  const state = server({ decide: async () => { await wait.wait; } }); const base = state.handler;
  state.handler = async (path, body, options) => {
    if (path === '/v1/auth/me' && other) return { actor: { id: 'bea-id', username: 'Bea', scopes: [], project_ids: ['alpha'] }, csrf_token: 'csrf', capabilities };
    if (path === '/v1/projects/alpha/members') return { items: [] };
    return base(path, body, options);
  };
  const app = await opened(state, { capabilities });
  await press(app, 0, 'Archivar');
  app.mount.querySelectorAll('.nav-item').find(item => item.dataset.view === 'project').dispatchEvent(new Event('click')); await app.settle();
  app.mount.querySelectorAll('[data-tab]').find(tab => tab.textContent === 'Compartir').dispatchEvent(new Event('click')); await app.settle();
  other = true; await app.click('Actualizar la lista'); await app.settle();
  assert.match(words(app.mount), /ha entrado otra cuenta/);
  wait.release(); await app.settle();
  assert.doesNotMatch(words(app.mount), /Memoria 1|archivada/);
});

const archivedRow = { item_id: 'm9', project_id: 'alpha', title: 'La vieja <b>x</b>', content: 'Texto', validation_status: 'observed', event_type: 'learning', occurred_at: '2026-01-01T10:00:00Z', version: 2 };
const archivedPage = { route: '?view=review&tab=archived&project=alpha' };
const row = app => app.mount.querySelector('.memory-row');

test('the archived ones are asked for as such, and taken out from the list', async () => {
  const app = await opened(server({ archived: [archivedRow] }), archivedPage);
  const read = new URLSearchParams(app.calls.find(c => c.path.startsWith('/v1/notes?')).path.split('?')[1]);
  assert.deepEqual([read.get('archived'), read.get('project_id'), read.get('status')], ['only', 'alpha', null]);
  assert.match(content(app), /La vieja <b>x<\/b>/); assert.match(content(app), /1 elemento visible · 1 cargado/);
  await app.click('Desarchivar'); await app.settle();
  assert.equal(posts(app).at(-1).path, '/v1/notes/m9/unarchive?project_id=alpha');
  assert.match(status(app), /desarchivada: vuelve a salir en las búsquedas y en el contexto/); assert.match(content(app), /No hay nada archivado/);
  assert.equal(app.document.activeElement, app.mount.querySelector('.review-status'));
});

test('what goes wrong when taking out is said in the card, and nothing is sent again', async () => {
  for (const [answer, expected] of [[() => refusal(403, 'forbidden'), /No se ha desarchivado.*no permite/], [() => refusal(404, 'not_found'), /ya no está/], [() => refusal(500, 'x'), /No se ha podido confirmar/], [() => { throw new TypeError('lost'); }, /No se ha podido confirmar/]]) {
    const wait = held(); const app = await opened(server({ archived: [archivedRow], fail: async route => { if (route.endsWith('/unarchive')) { await wait.wait; return answer(); } } }), archivedPage);
    await app.click('Desarchivar'); await app.settle();
    assert.equal(row(app).querySelector('.review-said').getAttribute('role'), 'status'); assert.match(told(row(app)), /Desarchivando/);
    wait.release(); await app.settle(); assert.match(told(row(app)), expected); assert.equal(posts(app).length, 1);
  }
});

test('the archived titles do not stay either without access any more', async () => {
  let count = 0; const app = await opened(server({ archived: [archivedRow, { ...archivedRow, item_id: 'm8', title: 'Otra' }], fail: route => route === '/v1/notes' && count++ ? refusal(403, 'forbidden') : undefined }), archivedPage);
  await app.click('Desarchivar'); await app.settle();
  assert.equal(app.mount.querySelectorAll('.memory-row').length, 0); assert.doesNotMatch(content(app), /La vieja|Otra/);
});

test('taking out: a 404 because the person is out, or a 401, leaves no title', async () => {
  for (const code of [404, 401]) {
    let out = false;
    const app = await opened(server({ archived: [archivedRow, { ...archivedRow, item_id: 'm8', title: 'Otra' }], fail: route => {
      if (route.endsWith('/unarchive')) { out = true; return refusal(code, 'x'); }
      if (out && route === '/v1/notes') return refusal(code, 'x');
    } }), archivedPage);
    await app.click('Desarchivar'); await app.settle();
    assert.equal(app.mount.querySelectorAll('.memory-row').length, 0, String(code)); assert.doesNotMatch(content(app), /La vieja|Otra|ya no está:/);
    assert.match(status(app), code === 404 ? /ya no tienes acceso/ : /sesión ha caducado/);
  }
});

test('with several projects the person says which one, and an answer that was on its way says the same', async () => {
  for (const [answer, expected] of [[undefined, /pospuesta 30 días/], [() => refusal(409, 'review_conflict'), /Ya se había decidido/], [() => refusal(500, 'x'), /puede que se haya guardado.*los días contarían/]]) {
    const wait = held(); const app = await opened(server({ projects: ['alpha', 'beta'], decide: async () => { await wait.wait; return answer?.(); } }), { route: '?view=review', capabilities: person(['read', 'validate'], true, ['alpha', 'beta']) });
    assert.equal(items(app).length, 3); await press(app, 0, 'Posponer 30 días');
    const chooser = app.named('review-project'); chooser.value = 'beta'; chooser.dispatchEvent(new Event('change')); await app.settle();
    assert.deepEqual(titles(app), ['Memoria 80']);
    wait.release(); await app.settle();
    assert.match(words(notice(app)), expected); assert.match(words(notice(app)), /Memoria 1/); assert.ok(notice(app).querySelector('bdi'), 'the title is isolated');
    assert.deepEqual(titles(app), ['Memoria 80']); assert.equal(status(app), '');
  }
});

test('taking out answered after another tab was opened is said too', async () => {
  const wait = held(); const app = await opened(server({ archived: [archivedRow], fail: async route => { if (route.endsWith('/unarchive')) await wait.wait; } }), archivedPage);
  await app.click('Desarchivar'); await app.click('Propuestas'); await app.settle(); wait.release(); await app.settle();
  assert.match(words(notice(app)), /desarchivada/);
});

/** A memory with one version, and whether it is archived. */
function memory({ archived = false, fail } = {}) {
  const state = { archived };
  state.handler = async (path, body, options) => {
    const route = path.split('?')[0];
    if (route === '/v1/notes') return { items: [{ item_id: 'm1', project_id: 'alpha', title: 'Una memoria', content: 'Texto', validation_status: 'observed', occurred_at: '2026-01-01T10:00:00Z' }], has_more: false };
    if (route === '/v1/notes/m1/versions') return { project_id: 'alpha', item_id: 'm1', superseded_by: null, has_more: false, chain: [], ...(state.archived ? { archived: true } : {}),
      versions: [{ version: 1, current: true, event_type: 'learning', agent_id: 'codex', session_id: 's', occurred_at: '2026-01-01T10:00:00Z', title: 'Una memoria', content: 'Texto', tags: [], validation_status: 'observed' }] };
    if (route === '/v1/projects/alpha/observations/get') return { items: [{ id: 'm1', version: 1, title: 'Una memoria', content: 'Texto', type: 'learning', session_id: 's', ...(state.archived ? { archived: true } : {}) }] };
    const moved = /^\/v1\/notes\/m1\/(archive|unarchive)$/.exec(route);
    if (moved) { const answer = await fail?.(); if (answer) return answer; state.archived = moved[1] === 'archive'; return { item_id: 'm1', archived: state.archived, archived_at: null }; }
  };
  return state;
}
const card = async (state, permissions = ['read', 'validate'], review = true) => { const app = await opened(state, { route: '?view=memory&project=alpha', capabilities: person(permissions, review) }); await app.click('Una memoria'); await app.settle(); return app; };
const dialogButtons = app => all(app.dialog()).filter(n => n.tagName === 'button' && !n.hidden).map(n => n.textContent);

test('archive from the card asks first, says that nothing is erased, and can be taken back there', async () => {
  const state = memory(); const app = await card(state);
  assert.ok(dialogButtons(app).includes('Archivar'), String(dialogButtons(app)));
  await app.click('Archivar'); assert.equal(posts(app).filter(c => c.path.includes('archive')).length, 0);
  assert.match(words(app.dialog()), /deja de salir en las búsquedas, el contexto y las listas\. No se borra/);
  await app.confirm('Confirmar archivado'); await app.settle();
  assert.equal(posts(app).filter(c => c.path.includes('archive')).at(-1).path, '/v1/notes/m1/archive?project_id=alpha');
  assert.match(words(app.dialog()), /Archivada\. No se ha borrado/); assert.match(words(app.dialog()), /Está archivada/);
  assert.equal(dialogButtons(app).includes('Archivar'), false);
  await app.click('Desarchivar'); await app.settle();
  assert.equal(posts(app).filter(c => c.path.includes('archive')).at(-1).path, '/v1/notes/m1/unarchive?project_id=alpha'); assert.match(words(app.dialog()), /Desarchivada/); assert.ok(dialogButtons(app).includes('Archivar'));
});

test('the card offers it only to who may validate, on a server that has it', async () => {
  for (const [permissions, review] of [[['read', 'write'], true], [['read', 'write', 'validate'], false]]) {
    const app = await card(memory(), permissions, review);
    assert.deepEqual(dialogButtons(app).filter(label => /rchivar/.test(label)), [], `${permissions} ${review}`);
  }
  const app = await card(memory({ archived: true }), ['read']); assert.match(words(app.dialog()), /Está archivada/); assert.equal(dialogButtons(app).includes('Desarchivar'), false);
});

test('an answer that is lost when archiving from the card is said, and the card is read again', async () => {
  const app = await card(memory({ fail: () => { throw new TypeError('lost'); } }));
  await app.click('Archivar'); await app.confirm('Confirmar archivado'); await app.settle();
  assert.match(words(app.dialog()), /No se ha podido confirmar que.*Una memoria.*se haya archivado/); assert.ok(dialogButtons(app).includes('Archivar'));
});

test('the card closed before the answer: it is said all the same, with the title', async () => {
  for (const [answer, expected] of [[undefined, /archivada/], [() => refusal(500, 'x'), /No se ha podido confirmar/]]) {
    const wait = held(); const app = await card(memory({ fail: async () => { await wait.wait; return answer?.(); } }));
    await app.click('Archivar'); await app.confirm('Confirmar archivado'); await app.click('Cerrar'); await app.settle(); wait.release(); await app.settle();
    assert.match(words(notice(app)), expected); assert.match(words(notice(app)), /Una memoria/); assert.ok(notice(app).querySelector('bdi'));
  }
});
