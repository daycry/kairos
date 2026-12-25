// T-88 (CA-60, E2E-08): the frame of the portal, run against the real modules. The table of addresses alone is in portal-routes.test.mjs.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { all, tick } from './boundary-dom.mjs';
import { leaving, portal, session, admin } from './portal-fixture.mjs';

const entry = (app, view) => app.find(n => n.dataset.view === view && n.parent.tagName === 'nav');
const nav = app => all(app.mount).find(n => n.className === 'navigation').children;
const tab = (app, id) => app.find(n => n.dataset.tab === id);
const press = async (app, node) => { node.dispatchEvent(new Event('click')); await app.fill('project-filter', ''); };
const labels = app => app.mount.querySelectorAll('button').map(b => b.textContent);
const memory = { item_id: 'm1', project_id: 'alpha', title: 'Decisión', content: 'Texto', version: 1, event_type: 'note', ref: 'episodic:alpha:m1:1' };

test('the menu shows seven entries in order to the global administrator and six to the rest', async () => {
  const seven = ['home', 'search', 'memory', 'work', 'sessions', 'project', 'diagnostics'];
  assert.deepEqual(nav(await portal({ route: '' })).map(n => n.dataset.view), seven);
  const app = await portal({ route: '', capabilities: session });
  assert.deepEqual(nav(app).map(n => n.dataset.view), seven.slice(0, -1));
  assert.deepEqual(nav(app).map(n => n.children[1].textContent), ['Inicio', 'Buscar', 'Memoria', 'Trabajo', 'Sesiones', 'Proyecto']);
  assert.ok(nav(app).every(n => n.children[0].getAttribute('aria-hidden') === 'true'), 'the symbol is not read aloud');
});

test('an old link opens its new home in place: no new step in the history, and the project, the category and the fragment stay', async () => {
  const app = await portal({ route: '?view=rules&project=alpha&category=Dise%C3%B1o+%2F+API', hash: '#main' });
  assert.deepEqual(app.addresses, ['/portal.html?view=memory&project=alpha&category=Dise%C3%B1o+%2F+API&tab=rules#main']);
  assert.equal(app.pushed(), 0);
  assert.equal(app.document.title, 'Reglas · Memoria · Kairos');
  assert.ok(app.calls.some(c => c.path.startsWith('/v1/rules?')));
  const current = await portal({ route: '?view=memory&project=alpha' });
  assert.deepEqual(current.addresses, [], 'an address of today is not touched');
});

for (const [old, title, endpoint] of [['observations', 'Memorias · Memoria', '/v1/notes'], ['history', 'Memorias · Memoria', '/v1/notes'], ['activity', 'Sesiones', '/v1/sessions'],
  ['corpora', 'Preguntar · Buscar', '/v1/projects/alpha/corpora'], ['map', 'Ver como mapa · Buscar', '/v1/graph'], ['operations', 'Operaciones · Diagnóstico', '/v1/jobs'],
  ['settings', 'Captura · Proyecto', '/v1/projects/alpha/policy'], ['account', 'Mi cuenta', '/v1/auth/sessions']]) test('the old view shows its new home: ' + old, async () => {
  const app = await portal({ route: '?view=' + old, handler: path => path === '/v1/graph' ? { nodes: [], links: [] } : undefined });
  assert.equal(app.document.title, title + ' · Kairos');
  assert.ok(app.calls.some(c => c.path.split('?')[0] === endpoint), endpoint);
});

test('back and forward: an old step is translated where it is, and one that only changes the fragment redraws nothing', async () => {
  const app = await portal({ route: '?view=memory&project=alpha' });
  await app.travel('?view=map&project=alpha');
  assert.equal(app.document.title, 'Ver como mapa · Buscar · Kairos');
  assert.equal(app.location.search, '?view=search&project=alpha&tab=map'); assert.equal(app.pushed(), 0);
  assert.equal(app.document.activeElement.id, 'main', 'the focus goes to the view that opens');
  await app.travel('?view=project&project=alpha');
  const form = app.named('id'); form.value = 'half-written';
  await app.travel('?view=project&project=alpha#main');
  assert.equal(app.named('id'), form, 'the link «Ir al contenido» does not empty a form');
});

/** A memory opened from the list, and the way to its form. */
const opened = async () => {
  const item = { project_id: 'alpha', item_id: '11111111-1111-4111-8111-111111111111', version: 1, title: 'La cola usa leases', content: 'Texto', event_type: 'note', type: 'note', validation_status: 'unverified', tags: [], evidence: [] };
  const app = await portal({ route: '?view=memory&project=alpha', handler: path => path.startsWith('/v1/notes?') ? { items: [item] } : path.endsWith('/observations/get') ? { items: [{ ...item, id: item.item_id }], states: [{ id: item.item_id, state: 'live' }] }
    : path.includes('/versions?') ? { ...item, superseded_by: null, has_more: false, chain: [], versions: [{ version: 1, current: true, event_type: 'note', agent_id: 'ana', title: item.title, content: 'Texto', tags: [] }] } : undefined });
  await app.click(item.title); assert.ok(app.dialog()); return app;
};
test('back and forward close the card of a memory, and leave the view they go to with the focus', async () => {
  for (const route of ['?view=search&project=alpha', '?view=memory&project=alpha&tab=rules', '?view=memory&project=alpha&filter=unverified']) {
    const app = await opened(); await app.travel(route); await tick();
    assert.equal(app.body.querySelectorAll('dialog').length, 0, route); assert.equal(app.location.search, route); assert.equal(app.pushed(), 0); assert.equal(app.document.activeElement.id, 'main');
  }
  // A step that only changes the fragment moves nobody: the card stays.
  const app = await opened(); await app.travel('?view=memory&project=alpha#main'); assert.ok(app.dialog());
});
test('back with something written keeps the form, the view and its address, and says why', async () => {
  const app = await opened(); assert.equal(leaving(app), false, 'reading loses nothing');
  await app.click('Corregir'); assert.equal(app.body.querySelectorAll('dialog').length, 2); assert.equal(leaving(app), false, 'the form as it opens is not something written');
  await app.fill('content', 'Texto corregido'); assert.equal(leaving(app), true);
  await app.travel('?view=search&project=alpha');
  assert.equal(app.location.search, '?view=memory&project=alpha'); assert.equal(app.document.title, 'Memorias · Memoria · Kairos'); assert.equal(app.body.querySelectorAll('dialog').length, 2);
  assert.equal(app.named('content').value, 'Texto corregido'); assert.match(app.body.textContent, /Tienes algo sin guardar/);
  await app.fill('content', 'Texto'); await app.travel('?view=search&project=alpha'); await tick();
  assert.equal(app.body.querySelectorAll('dialog').length, 0, 'as it was: there is nothing to lose'); assert.equal(app.document.title, 'Buscar · Kairos');
});
test('back does not close what is being sent', async () => {
  let release; const app = await portal({ route: '?view=memory&project=alpha', handler: path => path === '/v1/events' ? new Promise(resolve => { release = () => resolve(new Response('{}', { status: 503 })); }) : undefined });
  await app.click('+ Nueva memoria'); for (const name of ['title', 'content', 'session_id']) await app.fill(name, 'uno');
  const sending = app.submit('title'); await tick(); await app.travel('?view=search&project=alpha'); assert.ok(app.dialog()); assert.equal(app.location.search, '?view=memory&project=alpha');
  release(); await sending; await tick();
  // Without an answer it may have been written: leaving asks the same as «Cerrar».
  let asked = 0; app.context.confirm = () => { asked++; return false; }; await app.travel('?view=search&project=alpha'); assert.equal(asked, 1); assert.ok(app.dialog()); assert.equal(app.location.search, '?view=memory&project=alpha');
  app.context.confirm = () => true; await app.travel('?view=search&project=alpha'); await tick(); assert.equal(app.dialog(), undefined);
});

test('a step that is held leaves the history as it was, back and forward, one or several at once', async () => {
  const app = await portal({ route: '?view=home&project=alpha' }); for (const label of ['⌕ Buscar', '◇ Memoria', '✓ Trabajo']) await press(app, entry(app, { '⌕ Buscar': 'search', '◇ Memoria': 'memory', '✓ Trabajo': 'work' }[label]));
  const all = app.steps(); assert.equal(all.length, 4);
  await app.travel(-1); const here = app.steps(); assert.match(here[2], /^> .*view=memory/); assert.equal(app.document.title, 'Memorias · Memoria · Kairos');
  await app.click('+ Nueva memoria'); await app.fill('title', 'A medias');
  for (const steps of [-1, 1, -2, -1, 1]) { await app.travel(steps); assert.deepEqual(app.steps(), here, String(steps)); assert.equal(app.named('title').value, 'A medias'); assert.equal(app.document.title, 'Memorias · Memoria · Kairos'); }
  // Two in a row, faster than they are undone.
  app.context.history.go(-1); app.context.history.go(-1); await app.travel(0); assert.deepEqual(app.steps(), here);
  await app.click('Cerrar'); await app.travel(1); assert.match(app.steps()[3], /^> .*view=work/); assert.equal(app.document.title.includes('Trabajo'), true); await app.travel(-3); assert.match(app.steps()[0], /^> .*view=home/); assert.equal(app.steps().length, 4);
});
test('a step is held in its place also when a refused login was the first thing the portal cleaned', async () => {
  const app = await portal({ pathname: '/login', route: '?error=access_denied' }); await press(app, entry(app, 'memory')); await app.click('+ Nueva memoria'); await app.fill('title', 'A medias');
  const here = app.steps(); await app.travel(-1); assert.deepEqual(app.steps(), here); assert.equal(app.named('title').value, 'A medias'); assert.equal(app.document.title, 'Memorias · Memoria · Kairos');
});
test('a refused withdrawal of a document leaves nothing to ask about; one without an answer does', async () => {
  const hit = { ref: 'documental:alpha:d1:1', item_id: 'd1', title: 'Guía', project_id: 'alpha', layer: 'documental', excerpt: '', version: 1, validation_status: 'validated' };
  for (const [status, asks] of [[409, false], [403, false], [503, true], [429, true]]) {
    const app = await portal({ route: '?view=search&project=alpha', handler: (path, _body, { method }) => path === '/v1/search' ? { items: [hit], backends: {}, partial: false } : path === '/v1/details' ? { items: [{ ...hit, content: 'x' }] }
      : method === 'DELETE' ? Response.json({ error: { code: 'x' } }, { status }) : undefined });
    await app.fill('q', 'x'); await app.submit('q'); await app.click('Guía'); await app.click('Retirar este documento'); assert.equal(leaving(app), false); await app.click('Confirmar retirada'); assert.equal(leaving(app), asks, String(status));
  }
});
test('a memory changed after a refusal is not sent by the late news of the first try', async () => {
  const sent = []; const app = await portal({ route: '?view=memory&project=alpha', handler: (path, body) => { if (path === '/v1/events') { sent.push(body); return new Response('{}', { status: sent.length === 1 ? 503 : 422 }); } } });
  await app.click('+ Nueva memoria'); for (const name of ['title', 'content', 'session_id']) await app.fill(name, 'uno'); await app.submit('title'); await tick(); await app.submit('title'); await tick(); assert.equal(sent.length, 2);
  await app.fill('title', 'uno, a medio cambiar'); app.streams[0].emit('activity', { event_id: sent[0].event_id, project_id: 'alpha' }, 'c1'); await tick(); await tick(); assert.equal(sent.length, 2); assert.equal(app.named('title').value, 'uno, a medio cambiar');
});
test('a task on its way, or without an answer, asks before leaving; one only written, or refused, does not', async () => {
  let answer; const app = await portal({ route: '?view=work&project=alpha', handler: (path, _body, { method }) => path.includes('/team-work') ? method === 'POST' ? new Promise(resolve => { answer = status => resolve(Response.json(status === 200 ? {} : { error: { code: 'x' } }, { status })); }) : { project: 'alpha', lists: [{ list: 'L', version: 1, updated_at: '2026-12-01T10:00:00Z', state: { fields: {}, tasks: { Una: { status: 'todo' } } } }] } : undefined });
  await app.fill('work-list', 'L'); await app.fill('work-task', 'T'); assert.equal(leaving(app), false, 'as when the view changes');
  for (const [status, asks] of [[503, true], [403, false], [200, false]]) { const sending = app.submit('work-task'); await tick(); assert.equal(leaving(app), true, 'on its way'); answer(status); await sending; await tick(); assert.equal(leaving(app), asks, String(status)); }
  for (const [label, status, asks] of [['Completar', 503, true], ['Reintentar confirmación', 200, false]]) { const sending = app.click(label); await tick(); assert.equal(leaving(app), true); answer(status); await sending; await tick(); assert.equal(leaving(app), asks, label); }
  // What a view held goes away with it.
  await app.fill('work-task', 'T'); const sending = app.submit('work-task'); await tick(); answer(503); await sending; await tick(); assert.equal(leaving(app), true); await press(app, entry(app, 'home')); assert.equal(leaving(app), false);
});
test('leaving the portal with something sent and not confirmed asks first', async () => {
  let release; const app = await portal({ route: '?view=memory&project=alpha', handler: path => path === '/v1/events' ? new Promise(resolve => { release = status => resolve(new Response('{}', { status })); }) : undefined });
  await app.click('+ Nueva memoria'); for (const name of ['title', 'content', 'session_id']) await app.fill(name, 'uno');
  const sending = app.submit('title'); await tick(); for (const name of ['title', 'content', 'session_id']) app.named(name).value = ''; assert.equal(leaving(app), true, 'it is being sent');
  release(503); await sending; await tick(); assert.equal(app.named('title').disabled || app.named('title').closest('fieldset').disabled, true); assert.equal(leaving(app), true, 'nobody knows how it ended');
  app.context.confirm = () => true; await app.click('Cerrar'); await tick(); assert.equal(leaving(app), false);
  const card = await opened(); assert.equal(leaving(card), false); await card.click('Retirar'); const text = card.dialog().textContent; assert.match(text, /Confirmar retirada/);
});
test('a memory stored without an answer ends its form when the live activity brings it, and announces nothing', async () => {
  let sent; const app = await portal({ route: '?view=memory&project=alpha', handler: (path, body) => { if (path === '/v1/events') { sent = body; return new Response('{}', { status: 503 }); } } });
  await app.click('+ Nueva memoria'); for (const name of ['title', 'content', 'session_id']) await app.fill(name, 'uno'); await app.submit('title'); await tick();
  assert.match(app.dialog().textContent, /Se conserva el envío/); const reads = () => app.calls.filter(c => c.path.startsWith('/v1/notes?')).length; const before = reads();
  app.streams[0].emit('activity', { event_id: sent.event_id, project_id: 'alpha' }, 'c1'); await tick(); await tick();
  assert.match(app.dialog().textContent, /Memoria guardada, aunque su respuesta no llegó · Versión 1\./); assert.equal(app.calls.filter(c => c.path === '/v1/events').length, 1, 'it is not sent again'); assert.ok(reads() > before); assert.doesNotMatch(app.mount.textContent, /actividad nueva/i); assert.equal(leaving(app), false);
  // The form was closed without knowing: the list is read, and nothing is announced either.
  await app.click('Cerrar'); await app.click('+ Nueva memoria'); for (const name of ['title', 'content', 'session_id']) await app.fill(name, 'dos'); await app.submit('title'); await tick(); await app.click('Cerrar'); await tick(); const then = reads();
  app.streams[0].emit('activity', { event_id: sent.event_id, project_id: 'alpha' }, 'c2'); await tick(); await tick(); assert.ok(reads() > then); assert.doesNotMatch(app.mount.textContent, /actividad nueva/i);
});
test('a choice alone is something to save, and what the form fills by itself is not', async () => {
  const app = await opened(); await app.click('Corregir'); const change = (name, value) => { const input = app.named(name); input.value = value; input.dispatchEvent(new Event('change')); };
  assert.equal(leaving(app), false, 'as it opens, with the states filled afterwards'); change('project', 'beta'); assert.equal(leaving(app), false, 'the project of a memory is off');
  change('event_type', 'learning'); assert.equal(leaving(app), true); change('event_type', 'note'); assert.equal(leaving(app), false);
  change('validation_status', 'observed'); assert.equal(leaving(app), true); await app.travel('?view=search&project=alpha'); assert.match(app.body.textContent, /Tienes algo sin guardar/);
});

test('Diagnóstico by hand takes whoever is not the global administrator to Inicio, says why and asks the server nothing', async () => {
  for (const route of ['?view=operations', '?view=diagnostics&tab=users', '?view=diagnostics&tab=health']) {
    const app = await portal({ route, capabilities: session });
    assert.equal(app.document.title, 'Inicio · Kairos', route); assert.equal(app.location.search, '?view=home');
    assert.match(app.mount.textContent, /Diagnóstico es solo para quien administra Kairos/);
    assert.deepEqual(app.calls.map(c => c.path.split('?')[0]), ['/v1/auth/me', '/v1/projects', '/v1/overview'], 'only what Inicio reads');
  }
});

test('a tab is an address of its own, marks itself and keeps the focus; an entry takes it to the content', async () => {
  const app = await portal({ route: '?view=memory&project=alpha' });
  assert.deepEqual(app.tabs(), ['Memorias', 'Reglas', 'Documentos']);
  assert.equal(tab(app, 'memories').getAttribute('aria-current'), 'page');
  await app.click('Reglas');
  assert.equal(app.addresses.at(-1), '/portal.html?view=memory&tab=rules&project=alpha');
  assert.equal(tab(app, 'rules').getAttribute('aria-current'), 'page'); assert.equal(tab(app, 'memories').getAttribute('aria-current'), 'false');
  assert.equal(app.document.activeElement, tab(app, 'rules'));
  assert.equal(entry(app, 'memory').getAttribute('aria-current'), 'page');
  const steps = app.addresses.length;
  await app.click('Reglas'); assert.equal(app.addresses.length, steps, 'the same address is not another step');
  await press(app, entry(app, 'sessions'));
  assert.equal(app.document.activeElement.id, 'main'); assert.deepEqual(app.tabs(), []);
  assert.equal(entry(app, 'memory').getAttribute('aria-current'), 'false'); assert.equal(entry(app, 'sessions').getAttribute('aria-current'), 'page');
});

test('the menu of a phone closes when a view opens, and says so', async () => {
  const app = await portal({ route: '' });
  const toggle = await app.click('Menú'); assert.equal(toggle.getAttribute('aria-expanded'), 'true');
  await press(app, entry(app, 'memory'));
  assert.equal(toggle.getAttribute('aria-expanded'), 'false'); assert.equal(app.mount.children[0].className.includes('sidebar-open'), false);
});

test('Inicio is the first view, reads no list of memories and takes the question to Buscar', async () => {
  const app = await portal({ route: '', handler: path => path === '/v1/search' ? { items: [], backends: {}, partial: false } : undefined });
  assert.equal(app.document.title, 'Inicio · Kairos'); assert.deepEqual(app.addresses, []);
  assert.deepEqual(app.calls.map(c => c.path.split('?')[0]), ['/v1/auth/me', '/v1/projects', '/v1/overview']);
  await app.fill('home-query', 'desplegar'); await app.submit('home-query');
  assert.equal(app.document.title, 'Buscar · Kairos'); assert.equal(app.named('q').value, 'desplegar');
  assert.deepEqual(app.calls.filter(c => c.path === '/v1/search').map(c => c.body.q), ['desplegar']);
  assert.equal(app.addresses.some(url => url.includes('desplegar')), false, 'the question is not written in the address');
});

test('no list of memories is in two places', async () => {
  const asked = new Map();
  for (const [view, sections] of [['home', ['']], ['search', ['search', 'context', 'ask', 'map']], ['memory', ['memories', 'rules', 'documents']], ['work', ['team', 'mine']], ['sessions', ['']],
    ['project', ['capture', 'keys', 'connect']], ['diagnostics', ['operations', 'deliveries', 'events', 'users', 'health']]]) for (const section of sections) {
    const app = await portal({ route: `?view=${view}&tab=${section}` });
    for (const { path } of app.calls) { const route = path.split('?')[0]; if (['/v1/notes', '/v1/rules', '/v1/observations', '/v1/history', '/v1/activity-log'].includes(route)) asked.set(route, [...asked.get(route) ?? [], `${view}/${section}`]); }
  }
  assert.deepEqual(Object.fromEntries(asked), { '/v1/notes': ['memory/memories'], '/v1/rules': ['memory/rules'], '/v1/activity-log': ['diagnostics/deliveries'], '/v1/history': ['diagnostics/events'] });
});

test('only Inicio and Memoria offer to write, and Buscar has no counters', async () => {
  const writes = async route => labels(await portal({ route })).filter(text => /Nueva|Publicar/.test(text));
  assert.deepEqual(await writes(''), ['Publicar documento', '+ Nueva memoria']);
  assert.deepEqual(await writes('?view=memory'), ['+ Nueva memoria']); assert.deepEqual(await writes('?view=memory&tab=documents'), ['Publicar documento']);
  assert.deepEqual(await writes('?view=memory&tab=rules'), ['+ Nueva regla']);
  const add = (await portal({ route: '?view=memory' })).find(n => n.tagName === 'button' && /Nueva memoria/.test(n.textContent)); assert.equal(add.children[0].textContent, '+'); assert.equal(add.children[0].getAttribute('aria-hidden'), 'true', 'its name is «Nueva memoria»');
  for (const view of ['search', 'work', 'sessions', 'project', 'diagnostics', 'account']) assert.deepEqual(await writes('?view=' + view), [], view);
  const counted = await portal({ route: '?view=search', handler: path => path === '/v1/projects' ? { projects: [{ id: 'alpha', title: 'alpha', counts: { notes: 7421, documents: 1, sessions: 1, jobs: 1 } }] } : undefined });
  assert.doesNotMatch(counted.mount.textContent, /7\.?421/);
});

test('every control comes from the permissions the server publishes for that project, never from the scopes of the actor', async () => {
  const source = await readFile(new URL('../src/memory-portal.ts', import.meta.url), 'utf8');
  assert.doesNotMatch(source, /\.scopes/);
  const two = { projects: [{ id: 'alpha', title: 'Alfa', capture_mode: 'summary' }, { id: 'beta', title: 'Beta', capture_mode: 'summary' }] };
  const permissions = (alpha, beta) => ({ ...session, projects: { alpha: { permissions: alpha }, beta: { permissions: beta } } });
  const open = (route, capabilities) => portal({ route, capabilities, handler: path => path === '/v1/projects' ? two
    : path.startsWith('/v1/notes?') ? { items: [{ ...memory, project_id: path.includes('beta') ? 'beta' : 'alpha', title: path.includes('beta') ? 'De beta' : 'De alfa' }] }
    : path.endsWith('/observations/get') ? { items: [{ id: 'm1', version: 1, type: 'note', title: 'T', content: 'C' }] } : undefined });
  const none = await open('?view=memory', { ...session, projects: undefined });
  assert.equal(labels(none).some(text => /Nueva|Publicar|Retirar|versión/.test(text)), false, 'the actor has every scope, and the server publishes nothing');

  const app = await open('?view=memory', permissions(['read'], ['read', 'write']));
  const offered = async title => { await app.click(title); const text = app.dialog().textContent; await app.confirm('Cerrar'); return text; };
  assert.match(await offered('De beta'), /Corregir.*Retirar/); assert.doesNotMatch(await offered('De alfa'), /Validar|Corregir|Retirar/);
  assert.equal(labels(app).includes('Publicar documento'), false);
  await app.click('+ Nueva memoria');
  assert.deepEqual(app.named('project').children.map(o => o.value), ['beta'], 'only where this person may write');
  assert.equal(labels(await open('?view=memory&project=alpha', permissions(['read'], ['read', 'write']))).includes('+ Nueva memoria'), false, 'not in the project that is chosen');
});

test('«Validado» is offered only while the chosen project lets this person validate', async () => {
  const app = await portal({ route: '?view=memory', capabilities: { ...session, projects: { alpha: { permissions: ['read', 'write'] }, beta: { permissions: ['read', 'validate', 'write'] } } },
    handler: path => path === '/v1/projects' ? { projects: ['alpha', 'beta'].map(id => ({ id, title: id, capture_mode: 'summary' })) } : undefined });
  await app.click('+ Nueva memoria');
  const offered = () => app.named('validation_status').children.map(o => o.value);
  assert.deepEqual(offered(), ['unverified', 'observed']);
  const choose = async id => { app.named('project').value = id; app.named('project').dispatchEvent(new Event('change')); };
  await choose('beta'); assert.deepEqual(offered(), ['unverified', 'observed', 'validated']);
  app.named('validation_status').value = 'validated';
  await choose('alpha'); assert.deepEqual(offered(), ['unverified', 'observed']); assert.equal(app.named('validation_status').value, 'unverified');
});

test('after saving, the way to the operations is only for whoever can open them', async () => {
  for (const [capabilities, expected] of [[admin, true], [session, false]]) {
    const app = await portal({ route: '?view=memory&project=alpha', capabilities, handler: (path, event) => path === '/v1/events' ? { event_id: event.event_id, item_id: event.item_id, version: 1, status: 'accepted', jobs: ['j'] } : undefined });
    await app.click('+ Nueva memoria'); app.named('title').value = 'T'; app.named('content').value = 'C'; app.named('session_id').value = 's'; await app.submit('title');
    assert.match(app.body.textContent, /Recibido/);
    assert.equal(app.body.querySelectorAll('button').some(b => b.textContent === 'Ver operaciones'), expected);
    assert.equal(/Diagnóstico › Operaciones/.test(app.dialog().textContent), expected);
    if (expected) { await app.confirm('Ver operaciones'); assert.equal(app.document.title, 'Operaciones · Diagnóstico · Kairos'); }
  }
});

test('what was written in Buscar is still there in Contexto, and is gone after leaving the session', async () => {
  const app = await portal({ route: '?view=search' });
  app.named('q').value = 'desplegar'; app.named('tags').value = 'uno'; await app.click('Contexto');
  assert.equal(app.named('q').value, 'desplegar'); assert.equal(app.named('tags').value, 'uno');
  assert.equal(app.calls.some(c => ['/v1/search', '/v1/context'].includes(c.path)), false, 'changing the tab asks nothing');
  await app.click('Limpiar filtros'); assert.equal(app.named('q').value, '');
  app.named('q').value = 'privado'; await app.click('Salir');
  assert.match(app.mount.textContent, /Entra a tu memoria/); assert.doesNotMatch(app.mount.textContent, /privado/);
});

test('the activity is followed only in the views a refresh cannot spoil', async () => {
  for (const [route, streams] of [['?view=memory', 1], ['?view=diagnostics', 1], ['?view=diagnostics&tab=users', 0], ['?view=diagnostics&tab=health', 0], ['?view=project', 0], ['?view=project&tab=connect', 0], ['?view=account', 0]]) {
    assert.equal((await portal({ route: route + '&project=alpha' })).streams.length, streams, route);
  }
});

test('without projects, whoever may create one is taken to where it is done, and Diagnóstico still opens', async () => {
  const empty = path => path === '/v1/projects' ? { projects: [] } : undefined;
  const app = await portal({ route: '', capabilities: { ...session, actions: [...session.actions, 'projects.create'] }, handler: empty });
  await app.click('Crear proyecto'); assert.equal(app.document.title, 'Captura · Proyecto · Kairos'); assert.ok(app.named('id'));
  assert.match((await portal({ route: '', capabilities: session, handler: empty })).mount.textContent, /Pide al administrador acceso/);
  const root = await portal({ route: '?view=diagnostics&tab=users', handler: path => empty(path) ?? (path === '/v1/users/directory' ? { items: [] } : undefined) });
  assert.match(root.mount.textContent, /Usuarios de la instancia/);
});
