// «Proyecto › Compartir» (T-91, CA-11, CA-12, CA-66): who may enter a project, with which level, and handing it on.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { leaving, portal, session } from './portal-fixture.mjs';

const everything = ['publish', 'read', 'validate', 'write'];
const levels = { read: ['read'], write: ['publish', 'validate', 'write'], read_write: everything };
const share = Object.keys(levels);
const member = (actor_id, username, level, more = {}) => ({ actor_id, username, level, permissions: levels[level] ?? [], owner: false, admin: false, ...more });
const ana = member('ana-id', 'Ana', 'read_write', { permissions: ['admin', ...everything], owner: true, admin: true });
const failed = (status, code) => Response.json({ error: { code } }, { status });
const none = () => new Response(null, { status: 204 });
const offer = (to, by = 'ana-id') => ({ to, by, at: '2026-12-24T09:00:00Z' });

/** A server with two projects, alpha of Ana. `state` is what it keeps, and what a test looks at. */
async function open(state = {}, { route = '?view=project&tab=share&project=alpha', actions = ['projects.create'], handler } = {}) {
  state.members ??= [ana, member('bea-id', 'bea@example.com', 'read_write')]; state.people ??= { 'cid@example.com': { actor_id: 'cid-id', username: 'cid@example.com' } };
  state.projects ??= ['alpha', 'beta']; state.owns ??= true; state.shares ??= ['alpha'];
  const capabilities = () => ({ ...session, actions: [...session.actions, ...actions], delegate_keys: Object.fromEntries(state.shares.map(id => [id, ['admin', ...everything]])), project_quota: state.quota, projects: {
    ...Object.fromEntries(state.projects.map(id => [id, { permissions: state.shares.includes(id) ? everything : ['read'], ...(state.shares.includes(id) ? { share, ...(state.owns ? { owner: true } : {}) } : {}) }])),
    ...(state.offer ? { [state.offer.id ?? 'alpha']: { permissions: state.projects.includes(state.offer.id ?? 'alpha') ? everything : [], ...(state.shares.includes(state.offer.id ?? 'alpha') ? { share, owner: true } : {}), owner_offer: state.offer, ...(state.accepts ? { can_accept_owner_offer: true } : {}) } } : {}) } });
  const app = await portal({ route, capabilities: capabilities(), handler: async (path, body, options) => {
    const custom = await handler?.(path, body, options); if (custom !== undefined) return custom;
    const to = `${options.method} ${path}`;
    if (path === '/v1/auth/me') return { actor: { id: 'ana-id', username: 'Ana', scopes: everything, project_ids: state.projects }, csrf_token: 'csrf', capabilities: capabilities() };
    if (to === 'GET /v1/projects') return { projects: state.projects.map(id => ({ id, title: id === 'alpha' ? 'Alfa' : 'Beta', capture_mode: 'summary' })) };
    if (to === 'GET /v1/projects/alpha/members') return { items: state.members };
    if (path.startsWith('/v1/users/lookup?')) { const found = state.people[new URLSearchParams(path.split('?')[1]).get('q')]; return found ?? failed(404, 'user_not_found'); }
    const one = /^\/v1\/projects\/alpha\/members\/(.+)$/.exec(path)?.[1];
    if (one && options.method === 'PUT') {
      const known = state.members.find(item => item.actor_id === one); const next = { ...(known ?? member(one, Object.values(state.people).find(item => item.actor_id === one).username, body.level)), level: body.level, permissions: levels[body.level] };
      state.members = [...state.members.filter(item => item !== known), next]; return next;
    }
    if (one && options.method === 'DELETE') { if (state.offer?.to === one) delete state.offer; /* the server withdraws it with the access (T-92) */ state.members = state.members.filter(item => item.actor_id !== one); if (one === 'ana-id') { state.projects = state.projects.filter(id => id !== 'alpha'); state.shares = []; } return { project_id: 'alpha', actor_id: one, removed: true }; }
    if (to === 'PUT /v1/projects/alpha/owner') { state.offer = offer(body.actor_id); return { project_id: 'alpha', owner_offer: state.offer }; }
    if (to === 'DELETE /v1/projects/alpha/owner/offer') { delete state.offer; return none(); }
    if (/\/owner\/accept$/.test(path)) { const id = state.offer.id; delete state.offer; state.projects = [...new Set([...state.projects, id])]; state.shares = [...state.shares, id]; return { project_id: id, owner_actor_id: 'ana-id' }; }
    if (/\/owner\/decline$/.test(path)) { delete state.offer; return none(); }
  } });
  const row = name => app.mount.querySelectorAll('.access-row').find(node => node.querySelector('h3').textContent === name);
  const inside = (scope, label) => scope.querySelectorAll('button').find(node => node.textContent === label);
  const press = async (scope, label) => { const node = inside(scope, label); assert.ok(node, `missing button ${label}`); node.dispatchEvent(new Event('click')); if (node.type === 'submit') node.closest('form').dispatchEvent(new Event('submit', { cancelable: true })); for (let i = 0; i < 30; i++) await new Promise(resolve => setImmediate(resolve)); };
  const writes = () => app.calls.filter(call => call.options.method !== 'GET').map(call => [call.options.method, call.path, call.body]);
  return { ...app, row, inside, press, writes, state };
}
const words = node => node.textContent.replace(/\s+/g, ' ');

test('whoever administers sees who may enter, in plain words, and no control that the server would refuse', async () => {
  const app = await open({ members: [ana, member('bea-id', 'bea@example.com', 'read'), member('dan-id', 'Dan', null, { permissions: ['admin'], admin: true }), member('eva-id', 'Eva', null, { permissions: ['write'] })] });
  assert.deepEqual(app.tabs(), ['Captura', 'Compartir', 'Claves', 'Conectar agente']);
  assert.match(words(app.row('Ana')), /Propietario.*Tú.*decidir quién entra/); assert.equal(app.row('Ana').querySelectorAll('button').length, 0, 'the owner is neither lowered nor removed: 409');
  assert.match(words(app.row('bea@example.com')), /Lectura.*Busca y lee/); assert.ok(app.inside(app.row('bea@example.com'), 'Quitar acceso'));
  // Its level changes nothing while it administers: the server keeps `admin`.
  assert.match(words(app.row('Dan')), /Administra.*quítale el acceso y vuelve a dárselo/); assert.equal(app.row('Dan').querySelector('select'), null);
  assert.match(words(app.row('Eva')), /Capturar memoria/); assert.equal(app.row('Eva').querySelector('select').value, '');
});

test('an access without an answer asks before leaving the portal; a refusal, or a search that failed, does not', async () => {
  let put = 503; let search = 200; const app = await open({}, { handler: (path, _body, { method }) => method === 'PUT' && put !== 200 ? failed(put, 'x') : path.startsWith('/v1/users/lookup') && search !== 200 ? failed(search, 'x') : undefined });
  const give = async () => { await app.fill('member', 'cid@example.com'); await app.click('Dar acceso'); return leaving(app); };
  assert.equal(await give(), true); search = 503; assert.equal(await give(), false); search = 200; put = 403; assert.equal(await give(), false); put = 503; assert.equal(await give(), true); await app.click('Actualizar la lista'); assert.equal(leaving(app), false, 'the list says how it is');
  const bea = app.row('bea@example.com'); bea.querySelector('select').value = 'write'; await app.press(bea, 'Cambiar nivel'); if (app.dialog()) await app.confirm('Confirmar'); assert.equal(leaving(app), true);
  put = 200; await app.press(app.row('bea@example.com'), 'Cambiar nivel'); if (app.dialog()) await app.confirm('Confirmar'); assert.equal(leaving(app), false);
});

test('sharing asks for one exact person, says who it was and never lowers whoever was already in', async () => {
  const app = await open();
  await app.fill('member', ' cid@example.com '); app.named('member-level').value = 'read'; await app.click('Dar acceso');
  assert.ok(app.calls.some(call => call.path === '/v1/users/lookup?q=cid%40example.com'));
  assert.deepEqual(app.writes(), [['PUT', '/v1/projects/alpha/members/cid-id', { level: 'read' }]]);
  assert.match(words(app.mount), /cid@example\.com.*ya tiene acceso.*Lectura/); assert.ok(app.row('cid@example.com')); assert.equal(app.named('member').value, '');
  app.state.people.bea = { actor_id: 'bea-id', username: 'bea@example.com' };
  await app.fill('member', 'bea'); await app.click('Dar acceso');
  assert.equal(app.writes().length, 1, 'a level that was higher is only changed in the list, where it asks first'); assert.match(words(app.mount), /Ya tiene acceso.*en la lista/);
  app.state.people.Ana = { actor_id: 'ana-id', username: 'Ana' }; await app.fill('member', 'Ana'); await app.click('Dar acceso'); assert.equal(app.writes().length, 1); assert.match(words(app.mount), /Eres tú/);
});

test('nobody with that name: it says what to do, and only whoever may invite gets the way there', async () => {
  let app = await open(); await app.fill('member', 'nadie@example.com'); await app.click('Dar acceso');
  assert.match(words(app.mount), /No hay nadie con ese correo.*pide a quien administra Kairos que le invite/i); assert.equal(app.named('member').getAttribute('aria-invalid'), 'true'); assert.equal(app.document.activeElement, app.named('member'));
  assert.equal(app.find(node => node.tagName === 'button' && node.textContent === 'Invitar a una persona'), undefined); assert.equal(app.named('member').value, 'nadie@example.com', 'what was written stays');
  app = await open({}, { actions: ['projects.create', 'invites.manage', 'users.list', 'users.manage'] }); await app.fill('member', 'nadie@example.com'); await app.click('Dar acceso'); await app.click('Invitar a una persona');
  assert.match(app.addresses.at(-1), /view=diagnostics&tab=users/);
});

test('too many searches stop the searches, not the portal', async () => {
  const app = await open({}, { handler: path => path.startsWith('/v1/users/lookup') ? Response.json({ error: { code: 'rate_limited' } }, { status: 429, headers: { 'Retry-After': '900' } }) : undefined });
  await app.fill('member', 'cid@example.com'); await app.click('Dar acceso'); assert.match(words(app.mount), /límite de peticiones/);
  const before = app.calls.length; await app.click('Actualizar la lista'); assert.ok(app.calls.slice(before).some(call => call.path === '/v1/projects/alpha/members'));
});

test('a change that takes something away asks first and says what is lost; one that only adds does not', async () => {
  const app = await open(); const bea = () => app.row('bea@example.com');
  bea().querySelector('select').value = 'write'; await app.press(bea(), 'Cambiar nivel');
  assert.match(words(app.dialog()), /bea@example\.com.*dejará de leer y buscar.*agentes y tokens.*próxima petición.*no se borra/); assert.doesNotMatch(words(app.dialog()), /dejará de guardar/);
  await app.confirm('Cerrar'); assert.deepEqual(app.writes(), []);
  await app.press(bea(), 'Cambiar nivel'); await app.confirm('Confirmar'); assert.deepEqual(app.writes(), [['PUT', '/v1/projects/alpha/members/bea-id', { level: 'write' }]]);
  bea().querySelector('select').value = 'read_write'; await app.press(bea(), 'Cambiar nivel');
  assert.equal(app.dialog(), undefined); assert.equal(app.writes().length, 2); assert.match(words(bea()), /Lectura y escritura/); assert.equal(app.document.activeElement.getAttribute('role'), 'status', 'the button that was pressed is gone: the focus is on what happened');
  await app.press(bea(), 'Cambiar nivel'); assert.equal(app.writes().length, 2, 'the same level is not sent');
});

test('removing asks first, with its real effect, and a refusal leaves everything as it was', async () => {
  let refuse = true; const app = await open({}, { handler: (path, _body, { method }) => method === 'DELETE' && refuse ? failed(403, 'forbidden') : undefined });
  await app.press(app.row('bea@example.com'), 'Quitar acceso');
  assert.match(words(app.dialog()), /dejará de ver.*Alfa.*próxima petición.*agentes y tokens.*Lo que ha guardado se queda.*Si vuelves a darle acceso/); assert.deepEqual(app.writes(), []);
  await app.confirm('Confirmar'); assert.match(words(app.mount), /Tu acceso no permite/); assert.equal(app.inside(app.row('bea@example.com'), 'Quitar acceso').disabled, false);
  refuse = false; await app.press(app.row('bea@example.com'), 'Quitar acceso'); await app.confirm('Confirmar'); assert.equal(app.row('bea@example.com'), undefined); assert.match(words(app.mount), /Acceso quitado/);
});

test('the project is offered to a member and stays as it is until it is accepted; the offer can be taken back', async () => {
  const app = await open(); assert.deepEqual(app.named('new-owner').children.map(option => option.textContent), ['bea@example.com']);
  await app.click('Ofrecer el proyecto'); assert.match(words(app.dialog()), /Cuando.*bea@example\.com.*acepte.*Hasta entonces no cambia nada.*seguirás administrándolo/); await app.confirm('Confirmar');
  assert.deepEqual(app.writes(), [['PUT', '/v1/projects/alpha/owner', { actor_id: 'bea-id' }]]); assert.match(words(app.mount), /Ofrecido a.*bea@example\.com.*esperando su respuesta/i); assert.equal(app.named('new-owner'), undefined);
  // Without access it could still accept, and would come back as the owner.
  await app.press(app.row('bea@example.com'), 'Quitar acceso'); assert.match(words(app.dialog()), /También se retira la oferta/); await app.confirm('Cerrar');
  await app.click('Retirar la oferta'); assert.deepEqual(app.writes().at(-1), ['DELETE', '/v1/projects/alpha/owner/offer', undefined]); assert.ok(app.named('new-owner')); assert.match(words(app.mount), /Oferta retirada/);
});

test('removing whoever has the offer is one request: the server withdraws the offer with the access', async () => {
  const app = await open({ offer: offer('bea-id') }); await app.press(app.row('bea@example.com'), 'Quitar acceso'); await app.confirm('Confirmar');
  assert.deepEqual(app.writes().map(([method, path]) => `${method} ${path}`), ['DELETE /v1/projects/alpha/members/bea-id']); assert.match(words(app.mount), /Acceso quitado/);
  assert.doesNotMatch(words(app.mount), /esperando su respuesta/, 'and the page shows that there is no offer');
});

test('whoever administers without being the owner neither transfers nor is stuck: it may leave', async () => {
  const mine = { ...ana, owner: false }; const app = await open({ owns: false, members: [mine, member('bea-id', 'bea@example.com', 'read', { owner: true, admin: true })] });
  assert.equal(app.find(node => node.textContent === 'Ofrecer el proyecto'), undefined);
  await app.press(app.row('Ana'), 'Salir del proyecto'); assert.match(words(app.dialog()), /Dejarás de ver.*Alfa.*tus agentes y tokens/); await app.confirm('Confirmar');
  assert.deepEqual(app.writes(), [['DELETE', '/v1/projects/alpha/members/ana-id', undefined]]); assert.deepEqual(app.tabs(), ['Captura', 'Claves', 'Conectar agente']); assert.match(words(app.mount), /Has salido de/);
  assert.doesNotMatch(app.addresses.at(-1), /alpha/);
});

test('an offer reaches whoever has no access yet, from Inicio, and only the server decides whether it fits', async () => {
  const waiting = { projects: [], shares: [], offer: { ...offer('ana-id', 'bea-id'), id: 'gamma' }, accepts: true };
  let app = await open(waiting, { route: '?view=home' }); assert.match(words(app.mount), /Te ofrecen el proyecto.*gamma/); await app.click('Ver la oferta');
  assert.match(app.addresses.at(-1), /view=project&tab=share/); assert.match(words(app.mount), /pasa a ser tuyo.*Si no lo esperabas, recházalo/); await app.click('Aceptar el proyecto');
  assert.deepEqual(app.writes(), [['POST', '/v1/projects/gamma/owner/accept', undefined]]); assert.match(app.addresses.at(-1), /project=gamma/); assert.match(words(app.mount), /ya es tuyo/);
  app = await open({ projects: ['beta'], shares: [], offer: { ...offer('ana-id', 'bea-id'), id: 'gamma' }, quota: { used: 10, limit: 10 } }, { route: '?view=project&tab=share' });
  assert.match(words(app.mount), /Tienes 10 de 10 proyectos/); assert.equal(app.find(node => node.textContent === 'Aceptar el proyecto'), undefined); await app.click('Rechazar');
  assert.deepEqual(app.writes(), [['POST', '/v1/projects/gamma/owner/decline', undefined]]); assert.deepEqual(app.tabs(), ['Captura', 'Claves', 'Conectar agente'], 'nothing left for this person in Compartir');
});

test('an offer says who makes it, in Inicio and in Compartir, and its name is only text', async () => {
  const waiting = { projects: ['beta'], shares: [], offer: { ...offer('ana-id', 'bea-id'), by_username: '<b>bea@example.com</b>', id: 'gamma' }, accepts: true };
  const app = await open(waiting, { route: '?view=home' }); assert.match(words(app.mount), /<b>bea@example\.com<\/b>.*te ofrece el proyecto.*gamma/); await app.click('Ver la oferta');
  assert.match(words(app.mount), /<b>bea@example\.com<\/b>.*te ofrece el proyecto.*gamma/); assert.ok(app.mount.querySelectorAll('bdi').some(node => node.textContent === '<b>bea@example.com</b>'));
});

test('an offer that is gone is said, and the page shows how things are now', async () => {
  const state = { projects: ['beta'], shares: [], offer: { ...offer('ana-id', 'bea-id'), id: 'gamma' }, accepts: true };
  const app = await open(state, { route: '?view=project&tab=share', handler: path => { if (path.endsWith('/accept')) { delete state.offer; return failed(409, 'invalid_owner_offer'); } } });
  await app.click('Aceptar el proyecto'); assert.match(words(app.mount), /Esa oferta ya no está/); assert.equal(app.find(node => node.textContent === 'Aceptar el proyecto'), undefined);
});

test('the general administrator may take a project of somebody who left, without being a member', async () => {
  const app = await open({ members: [member('bea-id', 'bea@example.com', null, { owner: true, admin: true })] }, { actions: ['projects.create', 'users.list'] });
  assert.deepEqual(app.named('new-owner').children.map(option => [option.value, option.textContent]), [['ana-id', 'Yo']]);
});

test('Compartir is not there for whoever has nothing to do in it, and another project in the menu is never changed by mistake', async () => {
  const reader = await open({ shares: [] }); assert.deepEqual(reader.tabs(), ['Captura', 'Claves', 'Conectar agente']); assert.equal(reader.calls.some(call => call.path.endsWith('/members')), false);
  const other = await open({}, { route: '?view=project&tab=share&project=beta' }); assert.match(words(other.mount), /No administras.*Beta.*Lectura/); assert.equal(other.calls.some(call => call.path.endsWith('/members')), false); assert.equal(other.named('member'), undefined);
  const all = await open({}, { route: '?view=project&tab=share' }); assert.deepEqual(all.named('share-project').children.map(option => option.value), ['alpha']); assert.ok(all.row('bea@example.com'));
});

test('what was done is said as done when the page cannot be read again, and it cannot be sent twice', async () => {
  const waiting = () => ({ projects: ['beta'], shares: [], offer: { ...offer('ana-id', 'bea-id'), id: 'gamma' }, accepts: true }); const mine = { ...ana, owner: false };
  for (const [state, press, sent] of [
    [{}, async app => { await app.click('Ofrecer el proyecto'); await app.confirm('Confirmar'); }, 'PUT /v1/projects/alpha/owner'],
    [{ offer: offer('bea-id') }, app => app.click('Retirar la oferta'), 'DELETE /v1/projects/alpha/owner/offer'],
    [{ offer: offer('bea-id') }, async app => { await app.press(app.row('bea@example.com'), 'Quitar acceso'); await app.confirm('Confirmar'); }, 'DELETE /v1/projects/alpha/members/bea-id'],
    [{ owns: false, members: [mine, member('bea-id', 'bea@example.com', 'read', { owner: true, admin: true })] }, async app => { await app.press(app.row('Ana'), 'Salir del proyecto'); await app.confirm('Confirmar'); }, 'DELETE /v1/projects/alpha/members/ana-id'],
    [waiting(), app => app.click('Aceptar el proyecto'), 'POST /v1/projects/gamma/owner/accept'], [waiting(), app => app.click('Rechazar'), 'POST /v1/projects/gamma/owner/decline'],
  ]) {
    let done = false; const app = await open(state, { route: `?view=project&tab=share${state.accepts ? '' : '&project=alpha'}`, handler: (path, _body, { method }) => { if (method !== 'GET') done = true; else if (done && path === '/v1/auth/me') return failed(503, 'service_unavailable'); } });
    await press(app); assert.deepEqual(app.writes().map(([method, path]) => `${method} ${path}`), [sent]);
    assert.match(words(app.mount), /Hecho, pero no se pudo actualizar la página/, sent); assert.doesNotMatch(words(app.mount), /no está disponible|no responde/, sent);
    const [label] = { 'PUT /v1/projects/alpha/owner': ['Ofrecer el proyecto'], 'POST /v1/projects/gamma/owner/accept': ['Aceptar el proyecto'], 'POST /v1/projects/gamma/owner/decline': ['Rechazar'] }[sent] ?? [];
    if (label) assert.equal(app.find(node => node.textContent === label && node.tagName === 'button').disabled, true, sent);
  }
});

test('taking away an access does not promise what is not so for whoever administers Kairos', async () => {
  const app = await open(); await app.press(app.row('bea@example.com'), 'Quitar acceso'); assert.match(words(app.dialog()), /dejará de ver.*Alfa.*salvo que administre Kairos/); await app.confirm('Cerrar');
  app.row('bea@example.com').querySelector('select').value = 'read'; await app.press(app.row('bea@example.com'), 'Cambiar nivel'); assert.match(words(app.dialog()), /dejará de guardar.*Alfa.*salvo que administre Kairos/);
});

test('a name of somebody else is only text, wherever it is said', async () => {
  const hostile = '\u202E<b>bea</b>'; const app = await open({ members: [ana, member('bea-id', hostile, 'read')] });
  assert.equal(app.row(hostile).querySelector('h3').querySelector('bdi').textContent, hostile);
  await app.press(app.row(hostile), 'Quitar acceso'); assert.ok(app.dialog().querySelectorAll('bdi').some(node => node.textContent === hostile)); assert.equal(app.dialog().querySelector('b'), null);
});

test('another account that signs in from another tab gets its own page, never the one of the account before', async () => {
  let who = 'ana-id'; const mine = [ana, member('bea-id', 'bea@example.com', 'read_write')];
  const app = await open({}, { handler: path => path === '/v1/auth/me' && who === 'bea-id' ? { actor: { id: 'bea-id', username: 'bea@example.com', scopes: everything, project_ids: ['alpha'] }, csrf_token: 'csrf-bea',
    capabilities: { ...session, actions: session.actions, projects: { alpha: { permissions: everything, share } } } } : path === '/v1/projects/alpha/members' ? { items: mine } : undefined });
  assert.match(words(app.row('Ana')), /Tú/); who = 'bea-id';
  await app.press(app.mount, 'Actualizar la lista');
  assert.match(words(app.mount), /ha entrado otra cuenta/); assert.doesNotMatch(words(app.row('Ana')), /Tú/); assert.match(words(app.row('bea@example.com')), /Tú/);
  assert.deepEqual(app.writes(), []);
});
