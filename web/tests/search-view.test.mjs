import test from 'node:test';
import assert from 'node:assert/strict';
import { admin, portal } from './portal-fixture.mjs';

const able = { ...admin, features: { observation_state: true, search_dates: true, search_highlight: true } };
const hit = (n, more = {}) => ({ ref: `episodic:alpha:item-${n}:1`, item_id: `item-${n}`, project_id: 'alpha', layer: 'episodic', title: `Memoria ${n}`, excerpt: `Texto ${n}`, version: 1, validation_status: 'observed', ...more });
const many = (count, first = 0) => Array.from({ length: count }, (_, i) => hit(first + i));
const searches = app => app.calls.filter(call => call.path === '/v1/search').map(call => call.body);
/** The simulated DOM only knows simple selectors: one step for each. */
const within = (node, ...steps) => steps.reduce((found, step) => found?.querySelector(step), node);
const shown = app => app.mount.querySelector('.results-more').textContent;
const button = (app, label) => app.find(node => node.tagName === 'button' && node.textContent === label);
const titles = app => app.mount.querySelectorAll('.result-card').map(card => card.querySelector('h3').textContent);
const view = (answer, options = {}) => portal({ route: '?view=search&project=alpha', capabilities: able, ...options, handler: (path, body, init) => path === '/v1/search' ? { backends: {}, partial: false, ...answer(body) } : options.handler?.(path, body, init) });
const look = async (app, words = 'cola') => { await app.fill('q', words); await app.submit('q'); };

test('the dates are whole days of who searches, and the documents that stay out are said', async () => {
  const app = await view(() => ({ items: many(1) })); const note = () => within(app.mount, '.search-dates', '.form-status').textContent;
  await look(app); assert.deepEqual(['occurred_from', 'occurred_to'].filter(key => key in searches(app)[0]), []); assert.equal(note(), '');
  await app.fill('from', '2026-03-01'); await app.fill('to', '2026-03-03'); assert.match(note(), /documentos no tienen fecha/); await app.submit('q');
  const { occurred_from, occurred_to } = searches(app).at(-1); const from = new Date(occurred_from), to = new Date(occurred_to);
  assert.deepEqual([from.getFullYear(), from.getMonth(), from.getDate(), from.getHours(), from.getMinutes()], [2026, 2, 1, 0, 0]); assert.deepEqual([to.getDate(), to.getHours(), to.getMinutes(), to.getSeconds()], [3, 23, 59, 59]);
  await app.fill('from', '2026-04-01'); const before = searches(app).length; await app.submit('q'); assert.equal(searches(app).length, before, 'it is said here, without asking'); assert.match(app.mount.querySelector('.results').textContent, /posterior/);
  await app.click('Limpiar filtros'); assert.equal(note(), ''); await look(app); assert.equal('occurred_from' in searches(app).at(-1), false);
});

test('the matching text is marked with nodes of text, and says where there is more and when it is from', async () => {
  const evil = '<img src=x onerror=alert(1)>';
  const found = { title: [{ text: 'La ' }, { text: 'cola', match: true }, { text: evil }], text: [{ text: evil + ' una ' }, { text: 'Cóla', match: true }, { text: ' larga' }], before: true, after: false };
  const app = await view(() => ({ items: [hit(1, { title: 'La cola' + evil, highlight: found, occurred_at: '2026-03-03T10:00:00Z' }), hit(2)] })); await look(app);
  assert.equal(searches(app)[0].highlight, true); const [first, second] = app.mount.querySelectorAll('.result-card');
  assert.deepEqual(first.querySelectorAll('mark').map(mark => mark.textContent), ['cola', 'Cóla']); assert.equal(first.querySelectorAll('img').length, 0);
  const parts = node => node.children.map(piece => piece.textContent);
  assert.deepEqual(parts(first.querySelector('.excerpt')), ['… ', evil + ' una ', 'Cóla', ' larga']); assert.deepEqual(parts(first.querySelector('.title-button')), ['La ', 'cola', evil]); assert.match(first.textContent, /2026/);
  assert.equal(second.querySelector('.excerpt').textContent, 'Texto 2', 'without it, the text of always'); assert.equal(second.querySelectorAll('mark').length, 0);
});

test('«Ver más» adds what was missing below, in its order, and moves nothing', async () => {
  const app = await view(body => ({ items: body.limit === 100 ? [hit(40), ...many(20).reverse(), hit(41), hit(5, { version: 2 })] : many(20) })); await look(app);
  const seen = titles(app); await app.fill('q', 'otra cosa'); await app.click('Ver más');
  assert.deepEqual(searches(app).at(-1), { ...searches(app)[0], limit: 100 }, 'the question of what is on the screen'); assert.deepEqual(titles(app), [...seen, 'Memoria 40', 'Memoria 41']);
  assert.match(shown(app), /2 resultados más/); assert.equal(app.mount.querySelector('.result-count').textContent, '22 resultados recibidos'); assert.equal(button(app, 'Ver más'), undefined);
  assert.equal(app.document.activeElement?.textContent, 'Memoria 40');
});

test('it stops at 100, says it, and only offers more when there may be', async () => {
  let app = await view(body => ({ items: many(body.limit) })); await look(app); await app.click('Ver más'); assert.equal(titles(app).length, 100); assert.match(shown(app), /100 es el máximo/);
  app = await view(() => ({ items: many(7) })); await look(app); assert.equal(button(app, 'Ver más'), undefined);
  app = await view(() => ({ items: many(20) })); await look(app); await app.click('Ver más'); assert.match(shown(app), /No hay más resultados/);
});

test('when asking for more fails, what is seen stays and it can be asked again', async () => {
  let broken = true; const app = await portal({ route: '?view=search&project=alpha', capabilities: able, handler: (path, body) => path !== '/v1/search' ? undefined : body.limit === 100 && broken ? new Response(JSON.stringify({ error: { code: 'service_unavailable', message: 'x' } }), { status: 503 }) : { items: many(body.limit === 100 ? 25 : 20), backends: {}, partial: false } });
  await look(app); await app.click('Ver más'); assert.equal(titles(app).length, 20); assert.equal(button(app, 'Ver más').disabled, false); broken = false; await app.click('Ver más'); assert.equal(titles(app).length, 25);
});

test('an earlier server, and the context, are asked for nothing that they do not know', async () => {
  const old = await view(() => ({ items: many(20) }), { capabilities: { ...admin, features: { observation_state: true } } }); await look(old); assert.equal(old.named('from'), undefined); assert.deepEqual(Object.keys(searches(old)[0]).filter(key => /occurred|highlight/.test(key)), []);
  const app = await portal({ route: '?view=search&tab=context&project=alpha', capabilities: able, handler: path => path === '/v1/context' ? { items: [], backends: {}, partial: false, context: 'x' } : undefined }); assert.equal(app.named('from'), undefined);
  await look(app); assert.deepEqual(Object.keys(app.calls.find(call => call.path === '/v1/context').body).filter(key => /occurred|highlight/.test(key)), []);
});

const ids = ['alpha', ...Array.from({ length: 24 }, (_, i) => `p${i}`)]; const everyone = { ...able, projects: Object.fromEntries(ids.map(id => [id, { permissions: ['read'] }])) };
const activity = id => ({ agents: id === 'p23' || id === 'p20' ? [{ agent_id: 'a', events: 1, sessions: 1, last_at: `2026-12-2${id === 'p23' ? 8 : 7}T00:00:00Z`, by_type: {} }] : [], truncated: false });
const crowded = (more = {}) => portal({ route: '?view=search', capabilities: everyone, ...more, handler: (path, body) => path === '/v1/projects' ? { projects: ids.map(id => ({ id, title: `Título ${id}`, categories: [], capture_mode: 'summary' })) }
  : path === '/v1/overview' ? { projects: ids.map(project_id => ({ project_id, activity: activity(project_id) })), attention: [], attention_more: {}, projects_truncated: false, since: '2026-12-01T00:00:00Z' } : path === '/v1/search' ? { items: many(1), backends: {}, partial: false } : path === '/v1/graph' ? { nodes: [], edges: [] } : undefined });
const choices = app => app.mount.querySelector('.project-choices').querySelectorAll('input');

test('with 25 projects it looks in the 20 with the newest activity, says so, and lets choose', async () => {
  const app = await crowded(); assert.match(within(app.mount, '.project-scope', 'summary').textContent, /Buscas en 20 de 25/); assert.equal(choices(app).length, 25);
  await look(app); let asked = searches(app)[0].project_ids; assert.equal(asked.length, 20); assert.ok(asked.includes('p23') && asked.includes('p20') && !asked.includes('p19'), asked.join());
  assert.equal(choices(app).filter(input => input.disabled).length, 5, 'full: another one does not fit');
  await app.click('Quitar todos'); await app.submit('q'); assert.equal(searches(app).length, 1); assert.match(app.mount.querySelector('.results').textContent, /Elige al menos un proyecto/);
  choices(app)[3].checked = true; await choices(app)[3].dispatchEvent(new Event('change')); await app.submit('q'); assert.deepEqual(searches(app).at(-1).project_ids, ['p2']); assert.match(within(app.mount, '.project-scope', 'summary').textContent, /1 de 25/);
  await app.click('Contexto'); await look(app); assert.deepEqual(app.calls.find(call => call.path === '/v1/context').body.project_ids, ['p2'], 'the same choice in the three pages');
});

test('with 20 or fewer there is nothing to choose, and one project of the side bar decides', async () => {
  const app = await view(() => ({ items: many(1) })); assert.equal(app.mount.querySelectorAll('.project-scope').length, 0);
  const one = await crowded({ route: '?view=search&project=p7' }); assert.equal(one.mount.querySelectorAll('.project-scope').length, 0); await look(one); assert.deepEqual(searches(one)[0].project_ids, ['p7']);
});
