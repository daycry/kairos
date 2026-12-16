import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { portal, session, admin } from './portal-fixture.mjs';

const user = { id: 'u1', username: 'Mateo', disabled: false, project_ids: ['alpha', 'beta'], scopes: ['read', 'write'],
  grants: [{ project_id: 'alpha', permissions: ['write'] }, { project_id: 'beta', permissions: ['read'] }] };
const key = { id: 'k1', name: 'Agente', project_ids: ['alpha'], scopes: ['read'], last_used_at: '2025-03-10T12:30Z' };
const grants = { alpha: ['read', 'write'], beta: ['read'] };
const global = { ...admin, delegate: grants };
const delegated = { ...session, delegate: grants };
const writes = app => app.calls.filter(c => c.options.method !== 'GET').map(c => [c.options.method, c.path, c.body]);
const error = status => Response.json({ error: { code: 'request_failed' } }, { status });
async function open(tab, handler, capabilities = global) {
  const app = await portal({ route: '?view=settings&project=alpha', capabilities, scopes: ['read'], handler: (path, body, options) => {
    if (path === '/v1/projects') return { projects: ['alpha', 'beta', 'gamma'].map(id => ({ id, title: id })) };
    if (path === '/v1/users/directory') path = '/v1/users';
    const result = handler?.(path, body, options);
    if (result !== undefined) return result;
    if (path === '/v1/users') return { items: [user] };
    if (path === '/v1/keys') return { items: [key] };
  } });
  if (tab) await app.click(tab);
  return app;
}

test('key list displays usage, expiry and revoked state per row', async () => {
  const app = await open('Claves para agentes', path => path === '/v1/keys' ? { items: [key,
    { ...key, id: 'k2', last_used_at: null, revoked_at: '2026-03-10T12:30Z', expires_at: '2034-03-10T12:30Z' }] } : undefined);
  const [one, two] = app.mount.querySelectorAll('.access-row');
  assert.match(one.textContent, /sin caducidad/i); assert.match(one.textContent, /Último uso.*2025/);
  assert.match(two.textContent, /2034/); assert.match(two.textContent, /Sin uso registrado/);
  assert.doesNotMatch(two.textContent, /Rotar/);
});

for (const expiry of ['', '2035-09-10T12:30']) test('create key with optional local expiry ' + expiry, async () => {
  let created;
  const app = await open('Claves para agentes', (path, body) => {
    if (path !== '/v1/keys') return;
    if (!body) return { items: created ? [created] : [] };
    created = { ...key, ...body }; return { ...created, token: 'fixture-once' };
  });
  await app.fill('name', 'Robot'); await app.fill('expires_at', expiry); await app.click('Crear clave');
  assert.deepEqual(writes(app), [['POST', '/v1/keys', { name: 'Robot', project_ids: ['alpha'], scopes: ['read'],
    ...(expiry ? { expires_at: new Date(expiry).toISOString() } : {}) }]]);
  const input = app.named('new-key'); assert.equal(input.value, 'fixture-once');
  await app.confirm('Cerrar'); assert.equal(input.value, ''); assert.equal(app.named('new-key'), undefined);
  assert.match(app.mount.querySelector('.access-row').textContent, /Robot/);
});

for (const grace of [0, 3600]) test('rotation with grace ' + grace + ' shows the new key exactly once', async () => {
  const app = await open('Claves para agentes', path => path.endsWith('/rotate') ? { token: 'fixture-rotated' } : undefined);
  await app.fill('grace_seconds', String(grace)); await app.click('Rotar');
  if (!grace) { assert.deepEqual(writes(app), []); await app.confirm('Confirmar'); }
  assert.deepEqual(writes(app), [['POST', '/v1/keys/k1/rotate', { grace_seconds: grace }]]);
  const field = app.named('new-key'); assert.equal(field.value, 'fixture-rotated');
  await app.confirm('Cerrar'); assert.equal(field.value, ''); assert.equal(app.named('new-key'), undefined);
});

test('revocation requires confirmation, refreshes the list and does not send a body', async () => {
  let revoked = false;
  const app = await open('Claves para agentes', path => {
    if (path === '/v1/keys/k1') { revoked = true; return { revoked }; }
    if (path === '/v1/keys' && revoked) return { items: [{ ...key, revoked_at: '2025-04-04T10:00Z' }] };
  });
  await app.click('Revocar'); await app.confirm('Cerrar'); assert.equal(revoked, false);
  await app.click('Revocar'); await app.confirm('Confirmar');
  assert.deepEqual(writes(app), [['DELETE', '/v1/keys/k1', undefined]]);
  assert.match(app.mount.textContent, /Revocada/);
});

test('a failed creation neither shows a token nor automatically resubmits', async () => {
  const app = await open('Claves para agentes', (path, body) => path === '/v1/keys' && body ? error(403) : undefined);
  await app.fill('name', 'Agente'); await app.click('Crear clave');
  assert.equal(app.dialog(), undefined); assert.equal(writes(app).length, 1);
  assert.match(app.mount.textContent, /Tu acceso/);
});

test('administration is never inferred from actor flags or scopes', async () => {
  const source = await readFile(new URL('../src/memory-portal.ts', import.meta.url), 'utf8');
  assert.doesNotMatch(source, /is_admin|scopes\.includes\(['"]admin|has\(['"]admin/);
  const app = await portal({ route: '?view=settings', capabilities: session });
  assert.equal(app.find(n => n.dataset.section && n.dataset.section !== 'keys'), undefined);
  assert.equal(app.find(n => n.dataset.section === 'keys').textContent, 'Mis claves');
  assert.equal(app.calls.some(c => ['/v1/keys', '/v1/users', '/v1/users/directory'].includes(c.path)), false);
});

test('a delegated creator sees only permitted projects and the intersection of their permissions', async () => {
  const app = await open('Usuarios', undefined, delegated);
  const values = name => app.boxes().filter(b => b.name === name).map(b => b.value);
  assert.deepEqual(values('project_ids'), ['alpha', 'beta']); assert.deepEqual(values('scopes'), ['read', 'write']);
  await app.check('scopes', 'write'); await app.check('project_ids', 'beta');
  assert.deepEqual(values('scopes'), ['read']);
  assert.doesNotMatch(app.mount.textContent, /Usuarios de la instancia|Deshabilitar|Cerrar sesiones|Editar permisos|Crear proyecto|Claves para agentes/);
  assert.equal(app.calls.some(c => c.path.startsWith('/v1/users')), false);
});

test('a delegated creation stays in this visit only, without any directory read', async () => {
  const app = await open('Usuarios', path => path === '/v1/users' ? user : undefined, { ...delegated, delegate_keys: grants });
  await app.fill('username', 'Mateo'); await app.fill('password', 'example-fixture'); await app.click('Crear usuario');
  assert.deepEqual(writes(app), [['POST', '/v1/users', { username: 'Mateo', password: 'example-fixture', project_ids: ['alpha'], scopes: ['read'] }]]);
  assert.equal(app.named('password').value, '');
  assert.match(app.mount.textContent, /Usuario creado/); assert.match(app.mount.textContent, /Mateo/);
  await app.click('Claves para agentes'); await app.click('Usuarios');
  assert.match(app.mount.textContent, /Mateo/);
  assert.doesNotMatch(app.mount.textContent, /example-fixture/);
  await app.click('Mi cuenta'); await app.click('⚙ Configuración');
  await app.click('Usuarios');
  assert.doesNotMatch(app.mount.textContent, /Mateo/);
  assert.equal(app.calls.filter(c => c.path.startsWith('/v1/users')).length, 1);
});

test('denied creation clears the initial password and reports the error', async () => {
  const app = await open('Usuarios', path => path === '/v1/users' ? error(403) : undefined, delegated);
  await app.fill('username', 'Mateo'); await app.fill('password', 'fixture-previous'); await app.click('Crear usuario');
  assert.equal(app.named('password').value, ''); assert.match(app.mount.textContent, /Tu acceso/);
  assert.doesNotMatch(app.mount.textContent, /Usuario creado/);
});

test('global creation refreshes directory without page reload', async () => {
  let created = false;
  const app = await open('Usuarios', (path, body) => {
    if (path !== '/v1/users') return;
    if (body) { created = true; return user; }
    return { items: created ? [user] : [] };
  });
  await app.fill('username', 'Mateo'); await app.fill('password', 'fixture-previous'); await app.click('Crear usuario');
  assert.match(app.mount.querySelector('.access-row').textContent, /Mateo/);
  assert.ok(app.calls.some(c => c.path === '/v1/users/directory'));
});

test('global administrator cannot disable own account', async () => {
  const app = await open('Usuarios', path => path === '/v1/users' ? { items: [{ ...user, id: 'ana-id' }] } : undefined);
  assert.doesNotMatch(app.mount.textContent, /Deshabilitar/);
});

test('disable requires confirmation, re-enable does not, both refresh the state', async () => {
  let disabled = false;
  const app = await open('Usuarios', (path, body) => {
    if (path === '/v1/users/u1') { disabled = body.disabled; return { disabled, sessions_revoked: 1 }; }
    if (path === '/v1/users') return { items: [{ ...user, disabled }] };
  });
  await app.click('Deshabilitar'); await app.confirm('Cerrar'); assert.deepEqual(writes(app), []);
  await app.click('Deshabilitar'); await app.confirm('Confirmar');
  assert.match(app.mount.textContent, /Deshabilitado/); await app.click('Rehabilitar');
  assert.match(app.mount.textContent, /Activo/);
  assert.deepEqual(writes(app), [['PATCH', '/v1/users/u1', { disabled: true }], ['PATCH', '/v1/users/u1', { disabled: false }]]);
});

test('a 409 on disable explains the administrator constraint', async () => {
  const app = await open('Usuarios', path => path === '/v1/users/u1' ? error(409) : undefined);
  await app.click('Deshabilitar'); await app.confirm('Confirmar');
  assert.match(app.body.textContent, /administrador/i); assert.doesNotMatch(app.mount.textContent, /Rehabilitar/);
});

test('user session details are fetched on demand', async () => {
  const app = await open('Usuarios', path => path === '/v1/users/u1/sessions' ? { items: [{ client_ip: '192.0.2.1', current: false }] } : undefined);
  assert.equal(app.calls.some(c => c.path.endsWith('/sessions')), false);
  await app.click('Ver sesiones'); assert.match(app.body.textContent, /192\.0\.2\.1/);
});

test('closing user sessions requires confirmation and reports the number closed', async () => {
  const app = await open('Usuarios', path => path.endsWith('/revoke') ? { revoked: 3 } : undefined);
  await app.click('Cerrar sesiones'); assert.deepEqual(writes(app), []);
  await app.confirm('Confirmar');
  assert.deepEqual(writes(app), [['POST', '/v1/users/u1/sessions/revoke', undefined]]);
  assert.match(app.mount.textContent, /Sesiones cerradas: 3/);
});

test('grant editor starts from exact project permissions and cancels without sending', async () => {
  const app = await open('Usuarios'); await app.click('Editar permisos');
  const boxes = app.boxes(app.dialog());
  assert.deepEqual(boxes.filter(b => b.checked).map(b => [b.name, b.value]), [['alpha', 'write'], ['beta', 'read']]);
  assert.equal(boxes.some(b => b.name === 'gamma'), false);
  await app.confirm('Cerrar'); assert.deepEqual(writes(app), []);
});

test('grant replacement sends all remaining permissions, including unchanged projects', async () => {
  let saved;
  const app = await open('Usuarios', (path, body) => {
    if (path.endsWith('/grants')) return saved = body;
    if (saved && path === '/v1/users') return { items: [{ ...user, ...saved }] };
  });
  await app.click('Editar permisos'); await app.check('alpha', 'write', false); await app.check('alpha', 'read');
  await app.confirm('Guardar permisos');
  assert.deepEqual(writes(app), [['PUT', '/v1/users/u1/grants', { grants: [
    { project_id: 'alpha', permissions: ['read'] }, { project_id: 'beta', permissions: ['read'] }] }]]);
  assert.equal(app.dialog(), undefined);
  assert.doesNotMatch(app.mount.querySelector('.access-row').textContent, /Capturar memoria|write/);
});

test('invalid grants leave the editor open with its error', async () => {
  const app = await open('Usuarios', path => path.endsWith('/grants') ? error(422) : undefined);
  await app.click('Editar permisos'); await app.confirm('Guardar permisos');
  assert.match(app.dialog().textContent, /Revisa/);
});

test('project policy controls are limited to managed projects, without global creation', async () => {
  const app = await open('Proyectos y políticas', undefined, { ...delegated, delegate_keys: { beta: ['admin', 'read'] } });
  assert.equal(app.named('policy-project').value, 'beta');
  assert.equal(app.named('policy-project').children.length, 1);
  assert.doesNotMatch(app.mount.textContent, /Crear proyecto/);
});

test('direct access to the key tab uses delegate_keys independently of user creation', async () => {
  const app = await open('Claves para agentes', undefined, { ...session, delegate_keys: { beta: ['read'] } });
  assert.equal(app.find(n => n.dataset.section === 'users'), undefined);
  assert.deepEqual(app.boxes().filter(n => n.name === 'project_ids').map(n => n.value), ['beta']);
  await app.check('project_ids', 'beta');
  assert.equal(app.named('scopes').checked, true);
});

test('a late key response cannot reopen a dialog after logout', async () => {
  let finish;
  const pending = new Promise(resolve => { finish = resolve; });
  const app = await open('Claves para agentes', (path, body) => path === '/v1/keys' && body ? pending : undefined);
  await app.fill('name', 'Robot'); await app.click('Crear clave');
  await app.click('Salir');
  finish({ token: 'fixture-late' });
  await app.fill('username', 'otro');
  assert.equal(app.named('new-key'), undefined);
  assert.equal(app.dialog(), undefined);
});

test('an incomplete directory entry never guesses the project grants', async () => {
  const app = await open('Usuarios', path => path === '/v1/users' ? { items: [{ id: 'u2', username: 'Luz', scopes: ['read'], project_ids: ['alpha'] }] } : undefined);
  assert.match(app.mount.textContent, /no disponibles/);
  assert.doesNotMatch(app.mount.textContent, /Editar permisos|Deshabilitar/);
});

test('closing every session of the administrator signs out the current browser', async () => {
  const app = await open('Usuarios', path => {
    if (path === '/v1/users') return { items: [{ ...user, id: 'ana-id' }] };
    if (path.endsWith('/sessions/revoke')) return { revoked: 1 };
  });
  await app.click('Cerrar sesiones');
  assert.match(app.dialog().textContent, /sesión actual/);
  await app.confirm('Confirmar');
  assert.match(app.mount.textContent, /Entra a tu memoria/);
  assert.equal(app.find(n => n.dataset.section), undefined);
});

test('user and key creation disambiguate equal project names by ID', async () => {
  const app = await portal({ route: '?view=settings', capabilities: { ...delegated, delegate_keys: grants }, handler: path => {
    if (path === '/v1/projects') return { projects: Object.keys(grants).map(id => ({ id, title: 'Equipo' })) };
  } });
  for (const tab of ['Claves para agentes', 'Usuarios']) {
    await app.click(tab);
    assert.deepEqual(app.boxes().filter(input => input.name === 'project_ids').map(input => input.parent.textContent.trim()),
      ['Equipo (alpha)', 'Equipo (beta)']);
  }
});

for (const rotate of [false, true]) test('settings wait for the one-time token during ' + (rotate ? 'rotation' : 'creation'), async () => {
  let finish;
  const pending = new Promise(resolve => { finish = resolve; });
  const app = await open('Claves para agentes', (path, body) => path.startsWith('/v1/keys') && body ? pending : undefined);
  if (!rotate) await app.fill('name', 'Robot');
  await app.click(rotate ? 'Rotar' : 'Crear clave');
  const tab = app.find(n => n.dataset.section === 'users');
  assert.equal(tab.disabled, true);
  assert.match(app.mount.textContent, /Espera a guardarla/);
  await app.click('Usuarios');
  assert.equal(app.named('username'), undefined);
  const original = app.context.location.search;
  await app.click('Mi cuenta');
  await app.click('Todos los proyectos autorizados');
  app.context.location.search = '?view=work';
  app.context.window.dispatchEvent(new Event('popstate'));
  assert.equal(app.context.location.search, original);
  assert.match(app.mount.textContent, /Espera a guardarla/);
  finish({ token: 'one-time-token' });
  await app.fill('project-filter', '');
  assert.equal(app.named('new-key').value, 'one-time-token');
  await app.confirm('Cerrar');
  assert.equal(tab.disabled, false);
  await app.click('Usuarios');
  assert.ok(app.named('username'));
});

test('own inventory is available on request when the last delegation is gone', async () => {
  const app = await open(null, undefined, session);
  assert.equal(app.calls.some(c => c.path === '/v1/keys'), false);
  await app.click('Mis claves');
  assert.match(app.mount.textContent, /Agente/);
  assert.equal(app.calls.filter(c => c.path === '/v1/keys').length, 1);
  assert.equal(app.named('name'), undefined);
  assert.doesNotMatch(app.mount.textContent, /Crear clave|Rotar/);
  assert.match(app.mount.textContent, /Revocar/);
});

test('missing project and scope selections focus their labelled groups', async () => {
  const app = await open('Claves para agentes');
  await app.fill('name', 'Robot');
  for (const [field, group] of [['project_ids', 'Proyectos permitidos'], ['scopes', 'Permisos comunes']]) {
    await app.check(field, field === 'project_ids' ? 'alpha' : 'read', false);
    await app.click('Crear clave');
    const target = app.document.activeElement;
    assert.equal(target.tabIndex, -1);
    assert.match(target.textContent, new RegExp(group));
    assert.equal(target.getAttribute('aria-invalid'), 'true');
    await app.check('project_ids', 'alpha', true);
  }
  assert.deepEqual(writes(app), []);
});

test('settings never subscribe to the activity refresh that replaces the current form', async () => {
  const app = await open('Claves para agentes');
  assert.equal(app.streams.length, 0);
});

test('a late project creation does not replace a pending issue on a different settings tab', async () => {
  let projectCreated, keyCreated;
  const project = new Promise(resolve => { projectCreated = resolve; });
  const key = new Promise(resolve => { keyCreated = resolve; });
  const app = await portal({ route: '?view=settings&project=alpha', handler(path, body) {
    if (path === '/v1/projects' && body) return project;
    if (path === '/v1/keys' && body) return key;
  } });
  await app.fill('id', 'beta'); await app.fill('title', 'Beta'); await app.click('Crear proyecto');
  await app.click('Claves para agentes');
  await app.fill('name', 'Robot'); await app.click('Crear clave');
  projectCreated({ id: 'beta' });
  await app.fill('project-filter', '');
  keyCreated({ token: 'fixture-only' });
  await app.fill('project-filter', '');
  assert.equal(app.named('new-key')?.value, 'fixture-only');
  await app.confirm('Cerrar');
});

// Fix1 of the closing review (R1, lens B): each case kills a mutant that survived the suite.
test('a late rotation response cannot open the key dialog after logout', async () => {
  let finish;
  const pending = new Promise(resolve => { finish = resolve; });
  const app = await open('Claves para agentes', path => path.endsWith('/rotate') ? pending : undefined);
  await app.fill('grace_seconds', '3600'); await app.click('Rotar');
  await app.click('Salir');
  finish({ token: 'fixture-late-rotated' });
  await app.fill('username', 'otro');
  assert.equal(app.named('new-key'), undefined);
  assert.equal(app.dialog(), undefined);
});

for (const [kind, grant] of [['project', { project_id: 'gamma', permissions: ['read'] }], ['permission', { project_id: 'beta', permissions: ['read', 'publish'] }]]) {
  test('a ' + kind + ' outside the delegation locks the grant editor so a replacement cannot drop it', async () => {
    const foreign = { ...user, grants: [user.grants[0], grant] };
    const app = await open('Usuarios', path => path === '/v1/users' ? { items: [foreign] } : undefined);
    await app.click('Editar permisos');
    assert.match(app.dialog().textContent, /no se pueden editar/);
    const save = app.find(n => n.tagName === 'button' && n.textContent === 'Guardar permisos');
    assert.equal(save.disabled, true);
    await app.confirm('Guardar permisos');
    assert.deepEqual(writes(app), []);
  });
}

test('project policies list only the projects with admin among their key delegations', async () => {
  const app = await open('Proyectos y políticas', undefined, { ...session, delegate_keys: { alpha: ['admin', 'read'], beta: ['read'] } });
  assert.deepEqual(app.named('policy-project').children.map(option => option.value), ['alpha']);
});

test('leaving the users tab clears a typed initial password', async () => {
  const app = await open('Usuarios');
  const password = await app.fill('password', 'fixture-initial-password');
  await app.click('Claves para agentes');
  assert.equal(password.value, '');
});

test('an expired key offers revocation but not rotation', async () => {
  const app = await open('Claves para agentes', path => path === '/v1/keys' ? { items: [{ ...key, expires_at: '2001-01-01T00:00Z' }] } : undefined);
  const row = app.mount.querySelector('.access-row');
  assert.match(row.textContent, /Caducada/); assert.doesNotMatch(row.textContent, /Rotar/); assert.match(row.textContent, /Revocar/);
});

test('a key response without a token never opens the key dialog', async () => {
  const app = await open('Claves para agentes', (path, body) => path === '/v1/keys' && body ? { ...key, id: 'k9' } : undefined);
  await app.fill('name', 'Robot'); await app.click('Crear clave');
  assert.equal(app.dialog(), undefined); assert.equal(app.named('new-key'), undefined);
  assert.doesNotMatch(app.mount.textContent, /Clave creada/);
});

test('own inventory is not offered without account.sessions', async () => {
  const app = await open(null, undefined, { ...session, actions: ['account.password'] });
  assert.equal(app.find(n => n.tagName === 'button' && n.textContent === 'Mis claves'), undefined);
  assert.equal(app.calls.some(c => c.path === '/v1/keys'), false);
});

test('a directory entry without its state never offers state actions', async () => {
  const app = await open('Usuarios', path => path === '/v1/users' ? { items: [{ id: 'u2', username: 'Luz', scopes: ['read'], project_ids: ['alpha'], grants: [] }] } : undefined);
  assert.match(app.mount.textContent, /no disponibles/);
  assert.doesNotMatch(app.mount.textContent, /Editar permisos|Deshabilitar|Habilitar/);
});
