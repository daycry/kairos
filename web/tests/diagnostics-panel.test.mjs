// «Diagnóstico» says what each row is about: the name of the memory and a way to its card, with the identifiers folded (T-14 of memory-learning).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { portal } from './portal-fixture.mjs';
import { all, tick } from './boundary-dom.mjs';

const words = node => node.textContent.replace(/\s+/g, ' ');
const about = (title, more = {}) => ({ type: 'memory', state: 'live', title, older: false, ...more });
const job = (id, subject, more = {}) => ({ id, project_id: 'alpha', item_id: `memory-${id}`, version: 1, attempts: 1, state: 'failed', destination: 'embed', operation: 'upsert', ...(subject ? { subject } : {}), ...more });
const page = items => ({ items, has_more: false, next_cursor: null });
const versions = title => ({ versions: [{ version: 1, current: true, title, content: 'Body', validation_status: 'observed', agent_id: 'a', occurred_at: '2026-12-24T10:00:00Z', tags: [] }], has_more: false, chain: [] });
const open = async (tab, items, handler) => {
  const path = { operations: 'jobs', deliveries: 'activity-log', events: 'history' }[tab];
  const app = await portal({ route: `?view=diagnostics&tab=${tab}&project=alpha`, handler: (asked, body) => handler?.(asked, body) ?? (asked.startsWith(`/v1/${path}?`) ? page(items()) : undefined) });
  return { ...app, cards: () => app.mount.querySelectorAll('article'), links: () => app.mount.querySelectorAll('.title-button') };
};
const opened = handled => (path) => path.startsWith('/v1/notes/') && path.includes('/versions') ? versions('The name of today') : path.endsWith('/observations/get') ? { items: [] } : handled?.(path);
const press = async node => { node.focus(); node.dispatchEvent(new Event('click')); await tick(); };

test('each row carries the title of its memory, which opens its card, and keeps the identifiers folded', async () => {
  const app = await open('operations', () => [job('one', about('A <b>heading</b>'))], opened());
  const [card] = app.cards(); const heading = card.querySelector('h3');
  assert.equal(heading.textContent, 'A <b>heading</b>'); assert.equal(heading.querySelector('bdi').textContent, 'A <b>heading</b>', 'the text of a memory is isolated, and never markup');
  const folded = card.querySelector('details'); assert.equal(folded.querySelector('summary').textContent, 'Datos técnicos'); assert.ok(!folded.open);
  for (const said of [/Operación: one/, /Elemento: memory-one/, /Proyecto: alpha/]) assert.match(words(folded), said);
  assert.doesNotMatch(words(card).replace(words(folded), ''), /memory-one|one\b.*memory/, 'the identifiers are only in the folded part');
  assert.match(words(card), /Proyecto: .*Proyecto Ágil/);
  await press(app.links()[0]);
  assert.ok(app.dialog(), 'the card is open');
  assert.ok(app.calls.some(c => c.path === '/v1/notes/memory-one/versions?project_id=alpha'));
  await app.confirm('Cerrar'); await tick();
  assert.equal(app.document.activeElement, app.links()[0], 'back where the person was');
});

test('each state is said as it is, and what is removed has neither title nor link', async () => {
  const app = await open('operations', () => [job('live', about('Alive')), job('archived', about('Put away', { state: 'archived' })), job('gone', { type: 'memory', state: 'removed', title: 'must not be read' }),
    job('old', about('Name of today', { older: true })), job('untitled', about(null)), job('replaced', about('Old decision', { state: 'replaced' })),
    job('paper', about('A manual', { type: 'document' })), job('lost', { type: 'document', state: 'removed' }), job('plain')]);
  const said = Object.fromEntries(app.cards().map(card => [card.dataset.row.split(':')[1], { heading: card.querySelector('h3').textContent, text: words(card), link: !!card.querySelector('.title-button') }]));
  assert.deepEqual(Object.fromEntries(Object.entries(said).map(([id, row]) => [id, [row.heading, row.link]])), {
    live: ['Alive', true], archived: ['Put away', true], gone: ['Memoria retirada o borrada', false], old: ['Name of today', true], untitled: ['Memoria sin título', true], replaced: ['Old decision', true],
    paper: ['A manual', false], lost: ['Documento retirado o borrado', false], plain: ['Procesar lo guardado', false] });
  assert.match(said.archived.text, /Archivada/); assert.doesNotMatch(said.live.text, /Archivada|versión anterior|Sustituida/);
  assert.match(said.old.text, /versión anterior/); assert.match(said.replaced.text, /Sustituida/);
  assert.match(said.paper.text, /Documento/); assert.doesNotMatch(said.paper.text, /Memoria/, 'a document is not presented as a memory');
  assert.doesNotMatch(app.mount.textContent, /must not be read/);
  await app.fill('list-filter', 'put away'); assert.equal(app.cards().length, 1, 'the filter finds the name that is seen');
  await app.fill('list-filter', 'retirada o borrada'); assert.equal(app.cards().length, 1);
});

test('an event of something removed or of an earlier version keeps its text folded, and says what it is when it is opened', async () => {
  const event = (id, subject, payload = {}) => ({ event_id: id, project_id: 'alpha', created_at: '2026-12-24T10:00:00Z', subject, body: { item_id: `memory-${id}`, version: 1, event_type: 'note', session_id: 's1', agent_id: 'claude', payload: { title: `Title of ${id}`, content: `Text of ${id}`, ...payload } } });
  const erased = { title: 'Texto borrado / Text erased', content: 'Un administrador borró este texto.', erased: true };
  const app = await open('events', () => [event('live', about('Title of live')), event('gone', { type: 'memory', state: 'removed' }), event('old', about('Name of today', { older: true })), event('erased', { type: 'memory', state: 'removed' }, erased)]);
  const cards = Object.fromEntries(app.cards().map(card => [card.dataset.row.split(':')[1], card]));
  const content = card => card.querySelectorAll('details').find(one => one.querySelector('summary').textContent === 'Ver contenido');
  for (const id of ['live', 'gone', 'old', 'erased']) { assert.ok(content(cards[id]), id); assert.ok(!content(cards[id]).open, `${id} starts folded`); }
  assert.match(words(content(cards.gone)), /retirada.*llegó entonces.*Title of gone.*Text of gone/);
  assert.match(words(content(cards.old)), /llegó entonces, no el de hoy.*Text of old/);
  assert.doesNotMatch(words(content(cards.live)), /llegó entonces/);
  assert.match(words(content(cards.erased)), /Un administrador borró este texto/); assert.doesNotMatch(words(content(cards.erased)), /llegó entonces/, 'there is no text of then to speak of');
  assert.equal(cards.gone.querySelector('h3').textContent, 'Memoria retirada o borrada'); assert.equal(cards.gone.querySelector('.title-button'), null, 'the row has neither title nor link');
  await app.fill('list-filter', 'title of gone'); assert.equal(app.cards().length, 1, 'what was retired is found in the record by what it said');
});

test('a delivery says the memory too, and without the name of the server it stays as it was', async () => {
  const app = await open('deliveries', () => [{ event_id: 'e1', project_id: 'alpha', event_type: 'note', ref: 'episodic:alpha:m1:1', item_id: 'm1', subject: about('Delivered') }, { event_id: 'e2', project_id: 'alpha', event_type: 'note', ref: 'r2' }], opened());
  assert.deepEqual(app.cards().map(card => card.querySelector('h3').textContent), ['Delivered', 'Entrega e2']);
  assert.match(words(app.cards()[0].querySelector('details')), /Entrega: e1.*Elemento: m1.*Referencia: episodic:alpha:m1:1/);
  assert.ok(app.cards()[0].querySelectorAll('button').some(one => one.getAttribute('aria-label') === 'Copiar elemento: m1'), 'the identifier of the memory is copied by itself');
  await press(app.links()[0]); assert.ok(app.calls.some(c => c.path === '/v1/notes/m1/versions?project_id=alpha'));
});

test('each identifier is copied by its button, and a failure says so next to it', async () => {
  const app = await open('operations', () => [job('one', about('A'))]);
  const copied = []; let fails = false;
  app.context.navigator.clipboard.writeText = async value => { if (fails) throw new Error('denied'); copied.push(value); };
  const items = app.cards()[0].querySelectorAll('li'); const button = item => item.querySelector('button');
  assert.deepEqual(items.map(item => button(item).getAttribute('aria-label')), ['Copiar operación: one', 'Copiar elemento: memory-one', 'Copiar proyecto: alpha']);
  await press(button(items[1])); assert.deepEqual(copied, ['memory-one']); assert.equal(items[1].querySelector('.form-status').textContent, 'Copiado.');
  fails = true; await press(button(items[0])); assert.match(items[0].querySelector('.form-status').textContent, /No se pudo copiar/);
  assert.equal(items[0].querySelector('.form-status').getAttribute('role'), 'status'); assert.equal(items[2].querySelector('.form-status').textContent, '');
});

test('a retry that fails says why in its row and keeps the focus; a second try does not pile up reasons', async () => {
  const app = await open('operations', () => [job('one', about('A'))], path => path === '/v1/jobs/one/retry' ? new Response(JSON.stringify({ error: { code: 'conflict', message: 'Refused now' } }), { status: 409 }) : undefined);
  const retry = all(app.mount).find(node => node.tagName === 'button' && node.textContent === 'Reintentar');
  await press(retry); await press(retry);
  const [card] = app.cards(); assert.equal(words(card).match(/ya cambió/g)?.length, 1, words(card));
  assert.equal(card.querySelectorAll('.form-status').filter(node => node.parent === card).length, 1);
  assert.equal(app.document.activeElement, retry);
});

test('after the card changes the memory, the list is read again and the person is in the same row, with its folded part as it was', async () => {
  let title = 'Before';
  const app = await open('operations', () => [job('one', about(title)), job('two', about('Other'))], opened());
  app.cards()[0].querySelector('details').open = true;
  await press(app.links()[0]);
  title = 'After';
  const refresh = all(app.mount).find(node => node.tagName === 'button' && node.textContent === 'Actualizar');
  refresh.dispatchEvent(new Event('click')); await tick();
  await app.confirm('Cerrar'); await tick();
  assert.equal(app.document.activeElement, app.links()[0]); assert.equal(app.links()[0].textContent, 'After');
  assert.equal(app.cards()[0].querySelector('details').open, true); assert.ok(!app.cards()[1].querySelector('details').open);
});

test('a list that cannot be read says so and reads again on request', async () => {
  let down = true;
  const app = await open('operations', () => [job('one', about('Back again'))], path => down && path.startsWith('/v1/jobs?') ? new Response('{}', { status: 503 }) : undefined);
  assert.equal(app.cards().length, 0); down = false; await app.click('Reintentar carga');
  assert.equal(app.cards()[0].querySelector('h3').textContent, 'Back again');
});

test('a list read again while the person is in a row, as after a slow change or live activity, leaves them there', async () => {
  const app = await open('operations', () => [job('one', about('A')), job('two', about('B'))]);
  const refresh = () => all(app.mount).find(node => node.tagName === 'button' && node.textContent === 'Actualizar').dispatchEvent(new Event('click'));
  app.links()[1].focus(); refresh(); await tick();
  assert.equal(app.document.activeElement, app.links()[1]);
  app.cards()[0].querySelector('summary').focus(); refresh(); await tick();
  assert.equal(app.document.activeElement, app.cards()[0].querySelector('summary'));
});

const press$ = (app, label) => all(app.mount).find(node => node.tagName === 'button' && node.textContent === label);
const reread = async app => { press$(app, 'Actualizar').dispatchEvent(new Event('click')); await tick(); };
const delivery = (id, title) => ({ event_id: id, project_id: 'alpha', event_type: 'note', ref: `ref-${id}`, item_id: `m-${id}`, subject: about(title) });

test('a list read again keeps the very control that had the focus, and does not move the page to it', async () => {
  const app = await open('deliveries', () => [delivery('e1', 'One'), delivery('e2', 'Two')]);
  const copy = () => app.cards()[1].querySelectorAll('button').find(one => one.getAttribute('aria-label') === 'Copiar referencia: ref-e2');
  app.cards()[1].querySelector('details').open = true; copy().focus();
  await reread(app);
  assert.equal(app.document.activeElement, copy(), 'an Enter after the reread still copies, and opens nothing');
  assert.equal(copy().focusOptions?.preventScroll, true);
  app.cards()[1].focus(); await reread(app);
  assert.equal(app.document.activeElement, app.cards()[1], 'the focus that was on the row stays on the row');
  assert.equal(app.cards()[1].focusOptions?.preventScroll, true);
});

test('a control that is gone after the reread leaves the focus on its row, not on another control', async () => {
  let state = 'failed';
  const app = await open('operations', () => [job('one', about('A'), { state })]);
  press$(app, 'Reintentar').focus(); state = 'succeeded'; await reread(app);
  assert.equal(app.document.activeElement, app.cards()[0]);
});

test('every folded part of a row stays as it was', async () => {
  const event = { event_id: 'x', project_id: 'alpha', created_at: '2026-12-24T10:00:00Z', subject: about('T'), body: { item_id: 'm', version: 1, event_type: 'note', payload: { title: 'T', content: 'Body' } } };
  const app = await open('events', () => [event]);
  const folds = () => app.cards()[0].querySelectorAll('details');
  folds()[0].open = true; folds()[0].querySelector('summary').focus(); await reread(app);
  assert.deepEqual(folds().map(one => !!one.open), [true, false]);
  assert.equal(app.document.activeElement, folds()[0].querySelector('summary'));
  folds()[1].open = true; await reread(app);
  assert.deepEqual(folds().map(one => !!one.open), [true, true]);
});

test('a retry that fails late leaves the focus where the person went', async () => {
  let answer;
  const app = await open('operations', () => [job('one', about('A'))], path => path === '/v1/jobs/one/retry' ? new Promise(resolve => { answer = () => resolve(new Response(JSON.stringify({ error: { code: 'conflict' } }), { status: 409 })); }) : undefined);
  const retry = press$(app, 'Reintentar'); retry.focus(); retry.dispatchEvent(new Event('click')); await tick();
  app.named('list-filter').focus(); answer(); await tick(); await tick();
  assert.match(words(app.cards()[0]), /ya cambió/); assert.equal(app.document.activeElement, app.named('list-filter'));
});

test('«Actualizar vista» reads the list again and keeps the filter and what was unfolded', async () => {
  for (const [tab, path, row] of [['operations', '/v1/jobs?', job('one', about('A'))], ['events', '/v1/history?', { event_id: 'x', project_id: 'alpha', subject: about('A'), body: { item_id: 'm', version: 1, event_type: 'note', payload: {} } }]]) {
    const app = await open(tab, () => [row]);
    await app.fill('list-filter', 'a'); app.cards()[0].querySelector('details').open = true;
    const asked = () => app.calls.filter(call => call.path.startsWith(path)).length; const before = asked();
    press$(app, 'Actualizar vista').dispatchEvent(new Event('click')); await tick();
    assert.equal(asked(), before + 1, tab);
    assert.equal(app.named('list-filter').value, 'a', tab); assert.ok(app.cards()[0].querySelector('details').open, tab);
  }
});
