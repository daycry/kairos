// K-14: the portal opens with the light list of projects. The full one, which reads every memory, is asked for when the categories are going to be seen.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { portal, session } from './portal-fixture.mjs';
import { tick } from './boundary-dom.mjs';

const light = [{ id: 'alpha', title: 'Alfa', capture_mode: 'summary', temporal_projection: false }, { id: 'beta', title: 'Beta', capture_mode: 'summary', temporal_projection: false }];
const full = [{ ...light[0], categories: ['API', 'Diseño'], counts: {} }, { ...light[1], categories: ['Datos'], counts: {} }];
const both = { ...session, projects: { alpha: { permissions: ['read'] }, beta: { permissions: ['read'] } } };
const open = (route, { total = 2, list = () => ({ projects: full }) } = {}) => portal({ route, capabilities: both,
  handler: path => path === '/v1/projects?view=summary' ? { projects: light, total, truncated: total > 100 } : path === '/v1/projects' ? list() : undefined });
const asked = app => app.calls.filter(call => call.path === '/v1/projects').map(call => call.summary ? 'summary' : 'full');
const tree = (app, id) => app.mount.querySelectorAll('.project-tree').find(node => node.querySelector('summary').title === id);
const unfold = async details => { details.open = true; details.dispatchEvent(new Event('toggle')); await tick(); await tick(); };
const categories = node => node.querySelectorAll('.category-item').map(item => item.textContent);
const filters = app => app.mount.querySelector('.advanced-filters');
const offered = app => app.named('category').querySelectorAll('option').map(option => option.value);

test('it opens with the light list, and unfolding a project asks once for the categories of all', async () => {
  const app = await open('?view=home'); assert.deepEqual(asked(app), ['summary']);
  await unfold(tree(app, 'alpha')); assert.deepEqual(asked(app), ['summary', 'full']); assert.deepEqual(categories(tree(app, 'alpha')), ['API', 'Diseño']); assert.equal(tree(app, 'alpha').open, true);
  await unfold(tree(app, 'beta')); assert.deepEqual(categories(tree(app, 'beta')), ['Datos']); assert.deepEqual(asked(app), ['summary', 'full']);
});

test('the filters of Buscar and Contexto ask for them when they are unfolded, and keep the one that was chosen', async () => {
  for (const tab of ['', '&tab=context']) {
    const app = await open(`?view=search${tab}&category=Diseño`); assert.deepEqual(asked(app), ['summary']); assert.deepEqual(offered(app), ['', 'Diseño']);
    await app.fill('q', 'algo'); await unfold(filters(app)); assert.deepEqual(offered(app), ['', 'API', 'Datos', 'Diseño']); assert.equal(app.named('category').value, 'Diseño'); assert.equal(app.named('q').value, 'algo');
  }
});

test('with a project chosen its tree is already unfolded, and the page does not wait for the categories', async () => {
  let answer; const app = await open('?view=memory&project=alpha', { list: () => new Promise(resolve => { answer = resolve; }) });
  assert.match(tree(app, 'alpha').textContent, /Cargando categorías/); assert.ok(app.calls.some(call => call.path.startsWith('/v1/notes?')), 'the view is there');
  answer({ projects: full }); await tick(); await tick(); assert.deepEqual(categories(tree(app, 'alpha')), ['API', 'Diseño']); assert.doesNotMatch(tree(app, 'alpha').textContent, /Cargando/);
  app.mount.querySelectorAll('[data-view]').find(node => node.dataset.view === 'search').dispatchEvent(new Event('click')); await tick(); await unfold(filters(app)); assert.deepEqual(offered(app), ['', 'API', 'Diseño']); assert.deepEqual(asked(app), ['summary', 'full'], 'another view does not ask again');
});

test('if they cannot be read it says so, and only the person asks again', async () => {
  let broken = true; const app = await open('?view=home', { list: () => broken ? new Response('{"error":{"code":"unavailable"}}', { status: 503 }) : { projects: full } });
  await unfold(tree(app, 'alpha')); assert.match(tree(app, 'alpha').textContent, /No se han podido cargar las categorías/);
  await unfold(tree(app, 'alpha')); assert.deepEqual(asked(app), ['summary', 'full'], 'a list that is drawn again says `toggle` too: it must not go round');
  broken = false; tree(app, 'alpha').querySelectorAll('button').find(node => node.textContent === 'Reintentar').dispatchEvent(new Event('click')); await tick(); await tick(); assert.deepEqual(categories(tree(app, 'alpha')), ['API', 'Diseño']);
});

test('with more than 100 projects it says that some are missing', async () => {
  assert.match((await open('?view=home', { total: 137 })).mount.querySelector('.project-section').textContent, /Se muestran 2 de tus 137 proyectos/);
  assert.doesNotMatch((await open('?view=home')).mount.querySelector('.project-section').textContent, /Se muestran/);
});

test('a server that ignores `view` has already said everything', async () => {
  const app = await portal({ route: '?view=home&project=alpha', capabilities: both, handler: path => path === '/v1/projects' ? { projects: full } : undefined });
  assert.deepEqual(categories(tree(app, 'alpha')), ['API', 'Diseño']); await unfold(tree(app, 'beta')); assert.deepEqual(asked(app), ['summary']);
});

test('what arrives after leaving the session is dropped', async () => {
  let answer; const app = await open('?view=home&project=alpha', { list: () => new Promise(resolve => { answer = resolve; }) }); await app.click('Salir');
  answer({ projects: full }); await tick(); await tick(); assert.match(app.mount.textContent, /Entra a tu memoria/); assert.doesNotMatch(app.mount.textContent, /Diseño/);
});
