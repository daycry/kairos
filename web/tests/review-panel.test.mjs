// T-12 of memory-learning (E2E-03, E2E-04): «Revisión», what waits for a decision and what is archived. The whole portal runs over a false server.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { all, tick } from './boundary-dom.mjs';
import { portal, session } from './portal-fixture.mjs';

const person = (permissions = ['read', 'validate'], review = true) => ({ ...session, features: { observation_state: true, ...(review ? { review: true } : {}) }, projects: { alpha: { permissions } } });
const proposal = (n, more = {}) => ({ id: `r${n}`, kind: 'archive', status: 'open', item_id: `m${n}`, title: `Memoria ${n}`, validation_status: 'observed', reason: 'unused', created_at: '2026-12-20T10:00:00Z', snoozed_until: null, ...more });
const ago = days => new Date(Date.now() - days * 864e5).toISOString().slice(0, 10);
const refusal = (status, code) => new Response(JSON.stringify({ error: { code, message: 'x' } }), { status });

/** A server with a queue and an archive. `decide`: what it answers instead of doing what was asked. `term`: `archive_after_days`; null is a server that does not say it. */
function server({ queue = [proposal(1), proposal(2), proposal(3)], archived = [], measured = ago(200), term = 180, decide, size = 50, fail } = {}) {
  const state = { queue: [...queue], archived: [...archived] };
  state.handler = async (path, body, options) => {
    const [route, query] = path.split('?'); const params = new URLSearchParams(query);
    const failed = await fail?.(route, options.method); if (failed) return failed;
    if (route === '/v1/projects/alpha/review') {
      // The cursor of the server says after which proposal: deciding one of the ones read moves nothing.
      const after = state.queue.filter(item => Number(item.id.slice(1)) > Number(params.get('cursor') ?? 0)); const items = after.slice(0, size); const more = after.length > size;
      return { items, next_cursor: more ? items.at(-1).id.slice(1) : null, has_more: more, measured_since: measured, ...(term === null ? {} : { archive_after_days: term }) };
    }
    const decided = /^\/v1\/projects\/alpha\/review\/(.+)$/.exec(route);
    if (decided) {
      const answer = await decide?.(decided[1], body); if (answer) return answer;
      const found = state.queue.find(item => item.id === decided[1]); state.queue = state.queue.filter(item => item !== found);
      return { id: decided[1], kind: found?.kind ?? 'archive', status: 'accepted', item_id: found?.item_id ?? '', snoozed_until: null };
    }
    if (route === '/v1/notes' && params.get('archived') === 'only') return { items: state.archived, has_more: false, next_cursor: null };
    const out = /^\/v1\/notes\/(.+)\/unarchive$/.exec(route);
    if (out) { state.archived = state.archived.filter(item => item.item_id !== out[1]); return { item_id: out[1], archived: false, archived_at: null }; }
  };
  return state;
}
const open = (state, { route = '?view=review&project=alpha', capabilities = person() } = {}) => portal({ route, capabilities, handler: state.handler });
const words = node => node.textContent.replace(/\s+/g, ' ');
const items = app => app.mount.querySelectorAll('.review-item');
const content = app => words(app.mount.querySelector('.view-content'));
const status = app => words(app.mount.querySelector('.review-status'));
const posts = app => app.calls.filter(c => c.options.method === 'POST');
const reads = app => app.calls.filter(c => c.path.startsWith('/v1/projects/alpha/review?'));
const press = async (app, row, label, detail) => {
  const found = app.mount.querySelectorAll('.review-item')[row]; const b = all(found).find(n => n.tagName === 'button' && n.textContent === label); assert.ok(b, `missing ${label}`);
  b.focus(); b.dispatchEvent(Object.assign(new Event('click'), detail ? { detail } : {})); await app.settle();
};
const opened = async (...args) => { const app = await open(...args); app.settle = () => tick(40); app.button = label => all(app.mount).find(n => n.tagName === 'button' && n.textContent === label); return app; };
const menu = app => app.mount.querySelectorAll('.nav-item').map(item => item.dataset.view);

test('each proposal says why it is there and what happens when it is accepted', async () => {
  const app = await opened(server({ queue: [proposal(1), proposal(2, { kind: 'review', validation_status: 'validated' })] }));
  const [archive, review] = items(app).map(words);
  assert.match(archive, /Nadie la ha citado ni abierto en mucho tiempo: si la archivas, deja de salir en las búsquedas, el contexto y las listas, pero no se borra\./);
  assert.match(review, /Está validada, pero nadie la ha citado ni abierto en mucho tiempo: si confirmas que sigue valiendo, se queda como está y no se archiva\./);
  const labels = row => all(items(app)[row]).filter(n => n.tagName === 'button').map(n => n.textContent);
  assert.deepEqual(labels(0), ['Memoria 1', 'Archivar', 'Posponer 30 días', 'No archivar']);
  assert.deepEqual(labels(1), ['Memoria 2', 'Sigue valiendo', 'Posponer 30 días', 'Descartar']);
  assert.match(content(app), /Archivar no borra.*desarchivar.*«Archivadas»/);
  assert.equal(app.document.title, 'Propuestas · Revisión · Kairos');
});

test('an unknown kind or reason, an empty title and a title with markup do not break the page', async () => {
  const app = await opened(server({ queue: [proposal(1, { kind: 'contradiction', reason: 'conflicts', title: '' }), proposal(2, { reason: 'stale', title: '<img src=x onerror=alert(1)>', validation_status: 'odd' })] }));
  const [kind, reason] = items(app).map(words);
  assert.match(kind, /Memoria sin título/); assert.match(kind, /un motivo que esta página no conoce/); assert.match(kind, /Vuelve a cargar la página/);
  assert.deepEqual(all(items(app)[0]).filter(n => n.tagName === 'button').map(n => n.textContent), ['Memoria sin título', 'Posponer 30 días', 'Descartar'], 'nobody accepts what nobody knows');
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
    assert.doesNotMatch(content(app), /antes del|aún no se mide|Kairos propone algo cuando/);
  }
  const app = await opened(server({ term: 0 })); assert.match(content(app), /desactivadas/); assert.equal(items(app).length, 3);
  await press(app, 0, 'Archivar'); assert.equal(posts(app).length, 1); assert.equal(items(app).length, 2);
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
  assert.equal(app.document.activeElement.textContent, 'Memoria 2');
  await press(app, 1, 'Posponer 30 días');
  assert.deepEqual(posts(app).at(-1).body, { action: 'snooze', snooze_days: 30 }); assert.match(status(app), /pospuesta 30 días/); assert.equal(app.document.activeElement.textContent, 'Memoria 2');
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

for (const [code, said] of [['review_conflict', /Otra persona ya había decidido.*No se ha cambiado nada/], ['review_stale', /validado, citado o sustituido.*no se ha archivado/]]) {
  test(`409 ${code}: it says so, reads the list again and does not repeat the decision`, async () => {
    const state = server({ decide: () => { state.queue = state.queue.slice(1); return refusal(409, code); } });
    const app = await opened(state);
    await press(app, 0, 'Archivar');
    assert.match(status(app), said); assert.equal(posts(app).length, 1); assert.equal(reads(app).length, 2); assert.equal(items(app).length, 2);
    assert.equal(app.document.activeElement, app.mount.querySelector('.review-status'));
  });
}

test('a proposal that is gone is said and read again', async () => {
  const app = await opened(server({ decide: () => refusal(404, 'not_found') })); await press(app, 0, 'Archivar');
  assert.match(status(app), /ya no está/); assert.equal(reads(app).length, 2); assert.equal(posts(app).length, 1);
});

test('a lost answer is not repeated, not even a snooze: it says so and reads the list', async () => {
  const app = await opened(server({ decide: () => { throw new TypeError('lost'); } })); await press(app, 0, 'Posponer 30 días');
  assert.match(status(app), /No se ha podido confirmar.*antes de repetirla/); assert.equal(posts(app).length, 1); assert.equal(reads(app).length, 2); assert.equal(items(app).length, 3);
});

test('a refusal says why and leaves the row', async () => {
  const app = await opened(server({ decide: () => refusal(403, 'forbidden') })); await press(app, 0, 'Archivar');
  assert.match(status(app), /no permite/); assert.equal(items(app).length, 3); assert.equal(posts(app).length, 1);
});

test('two quick presses are one decision, and the second click of a double click decides nothing', async () => {
  let release; const app = await opened(server({ decide: () => new Promise(resolve => { release = resolve; }) }));
  await press(app, 0, 'Archivar'); await press(app, 0, 'Archivar'); await press(app, 0, 'No archivar');
  assert.equal(posts(app).length, 1); release(); await app.settle(); assert.equal(items(app).length, 2);
  // The row that moved up is under the pointer.
  await press(app, 0, 'Archivar', 2); assert.equal(posts(app).length, 1);
});

test('a long queue comes in pages, and deciding the last one shown brings the next', async () => {
  const app = await opened(server({ size: 2 }));
  assert.equal(items(app).length, 2); assert.match(content(app), /2 propuestas cargadas · hay más/);
  await app.click('Cargar más'); assert.equal(items(app).length, 3); assert.match(reads(app).at(-1).path, /cursor=2/); assert.equal(app.button('Cargar más').hidden, true);
  const other = await opened(server({ size: 1, queue: [proposal(1), proposal(2)] }));
  await press(other, 0, 'Archivar'); assert.deepEqual(items(other).map(row => words(row).includes('Memoria 2')), [true]);
});

test('a list that cannot be read says so and can be asked again', async () => {
  let down = true; const app = await opened(server({ fail: route => down && route === '/v1/projects/alpha/review' ? refusal(503, 'unavailable') : undefined }));
  assert.match(status(app), /No se pudo cargar/); assert.doesNotMatch(content(app), /No hay nada que decidir/);
  down = false; await app.click('Volver a intentar'); assert.equal(items(app).length, 3); assert.equal(status(app), '');
});

test('with several projects the person says which one', async () => {
  const app = await opened(server(), { route: '?view=review' });
  assert.ok(app.named('review-project')); assert.equal(items(app).length, 3);
});

const archivedRow = { item_id: 'm9', project_id: 'alpha', title: 'La vieja <b>x</b>', content: 'Texto', validation_status: 'observed', event_type: 'learning', occurred_at: '2026-01-01T10:00:00Z', version: 2 };

test('the archived ones are asked for as such, and taken out from the list', async () => {
  const app = await opened(server({ archived: [archivedRow] }), { route: '?view=review&tab=archived&project=alpha' });
  const read = new URLSearchParams(app.calls.find(c => c.path.startsWith('/v1/notes?')).path.split('?')[1]);
  assert.deepEqual([read.get('archived'), read.get('project_id'), read.get('status')], ['only', 'alpha', null]);
  assert.match(content(app), /La vieja <b>x<\/b>/);
  await app.click('Desarchivar'); await app.settle();
  assert.equal(posts(app).at(-1).path, '/v1/notes/m9/unarchive?project_id=alpha');
  assert.match(status(app), /desarchivada: vuelve a salir en las búsquedas y en el contexto/); assert.match(content(app), /No hay nada archivado/);
  assert.equal(app.document.activeElement, app.mount.querySelector('.review-status'));
});

test('an answer that is lost when taking out says so, and is not sent again', async () => {
  const app = await opened(server({ archived: [archivedRow], fail: route => { if (route.endsWith('/unarchive')) throw new TypeError('lost'); } }), { route: '?view=review&tab=archived&project=alpha' });
  await app.click('Desarchivar'); await app.settle();
  assert.match(status(app), /No se ha podido confirmar/); assert.equal(posts(app).length, 1);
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
  assert.match(words(app.dialog()), /No se ha podido confirmar/); assert.ok(dialogButtons(app).includes('Archivar'));
});
