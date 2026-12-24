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
/** `keys` is «Proyecto › Claves», `users` is «Diagnóstico › Usuarios», `capture` is where the old «Configuración» leads. */
const homes = { keys: '?view=project&tab=keys', users: '?view=diagnostics&tab=users', capture: '?view=settings' };
async function open(section, handler, capabilities = global) {
  const app = await portal({ route: homes[section] + '&project=alpha', capabilities, scopes: ['read'], handler: (path, body, options) => {
    if (path === '/v1/projects') return { projects: ['alpha', 'beta', 'gamma'].map(id => ({ id, title: id })) };
    if (path === '/v1/users/directory') path = '/v1/users';
    if (path === '/v1/keys?project_id=alpha') path = '/v1/keys';
    const result = handler?.(path, body, options);
    if (result !== undefined) return result;
    if (path === '/v1/users') return { items: [user] };
    if (path === '/v1/keys') return { items: [key] };
  } });
  return app;
}

test('key list displays usage, expiry and revoked state per row', async () => {
  const app = await open('keys', path => path === '/v1/keys' ? { items: [key,
    { ...key, id: 'k2', last_used_at: null, revoked_at: '2026-03-10T12:30Z', expires_at: '2034-03-10T12:30Z' }] } : undefined);
  const [one, two] = app.mount.querySelectorAll('.access-row');
  assert.match(one.textContent, /sin caducidad/i); assert.match(one.textContent, /Último uso.*2025/);
  assert.match(two.textContent, /2034/); assert.match(two.textContent, /Sin uso registrado/);
  assert.doesNotMatch(two.textContent, /Cambiar por/);
});

for (const [level, scopes, days] of [['read', ['read'], 90], ['write', ['publish', 'validate', 'write'], 180], ['read_write', ['publish', 'read', 'validate', 'write'], 365]]) test('a CI token asks for a level and a validity, and is shown once: ' + level, async () => {
  let created;
  const app = await open('keys', (path, body) => {
    if (path !== '/v1/keys') return;
    if (!body) return { items: created ? [created] : [] };
    created = { ...key, ...body, kind: 'ci' }; return { ...created, token: 'fixture-once' };
  });
  assert.equal(app.named('expires_at'), undefined, 'a free expiry is refused by the server');
  await app.fill('name', 'Robot');
  if (level !== 'read') { app.named('level').value = level; app.named('ttl_days').value = String(days); }
  await app.click('Crear token');
  assert.deepEqual(writes(app), [['POST', '/v1/keys', { name: 'Robot', project_ids: ['alpha'], scopes, ttl_days: days }]]);
  const input = app.named('new-key'); assert.equal(input.value, 'fixture-once');
  await app.confirm('Cerrar'); assert.equal(input.value, ''); assert.equal(app.named('new-key'), undefined);
  assert.match(app.mount.querySelector('.access-row').textContent, /Robot/);
  assert.doesNotMatch(app.mount.textContent, /fixture-once/);
});

for (const grace of [0, 3600]) test('rotation with grace ' + grace + ' shows the new key exactly once', async () => {
  const app = await open('keys', path => path.endsWith('/rotate') ? { token: 'fixture-rotated' } : undefined);
  await app.fill('grace_seconds', String(grace)); await app.click('Cambiar por un token nuevo');
  if (!grace) { assert.deepEqual(writes(app), []); await app.confirm('Confirmar'); }
  assert.deepEqual(writes(app), [['POST', '/v1/keys/k1/rotate', { grace_seconds: grace, ttl_days: 90 }]]);
  const field = app.named('new-key'); assert.equal(field.value, 'fixture-rotated');
  await app.confirm('Cerrar'); assert.equal(field.value, ''); assert.equal(app.named('new-key'), undefined);
});

test('revocation requires confirmation, refreshes the list and does not send a body', async () => {
  let revoked = false;
  const app = await open('keys', path => {
    if (path === '/v1/keys/k1') { revoked = true; return { revoked }; }
    if (path === '/v1/keys' && revoked) return { items: [{ ...key, revoked_at: '2025-04-04T10:00Z' }] };
  });
  await app.click('Revocar'); await app.confirm('Cerrar'); assert.equal(revoked, false);
  await app.click('Revocar'); await app.confirm('Confirmar');
  assert.deepEqual(writes(app), [['DELETE', '/v1/keys/k1', undefined]]);
  assert.match(app.mount.textContent, /Revocada/);
});

test('a failed creation neither shows a token nor automatically resubmits', async () => {
  const app = await open('keys', (path, body) => path === '/v1/keys' && body ? error(403) : undefined);
  await app.fill('name', 'Agente'); await app.click('Crear token');
  assert.equal(app.dialog(), undefined); assert.equal(writes(app).length, 1);
  assert.match(app.mount.textContent, /Tu acceso/);
});

test('administration is never inferred from actor flags or scopes', async () => {
  const source = await readFile(new URL('../src/memory-portal.ts', import.meta.url), 'utf8');
  assert.doesNotMatch(source, /is_admin|scopes\.includes\(['"]admin|has\(['"]admin/);
  const app = await portal({ route: '?view=settings', capabilities: session });
  assert.deepEqual(app.tabs(), ['Captura', 'Claves', 'Conectar agente']); assert.match(app.mount.textContent, /Qué se guarda.*pídeselo a quien administra/); assert.equal(app.named('capture_mode'), undefined);
  assert.equal(app.find(n => n.dataset.view === 'diagnostics'), undefined);
  assert.equal(app.calls.some(c => ['/v1/keys', '/v1/users', '/v1/users/directory'].includes(c.path)), false);
});

test('nobody creates a user from the portal: without users.list there is no Diagnóstico, with it only the directory', async () => {
  const app = await open('capture', undefined, { ...delegated, delegate_keys: grants });
  assert.equal(app.find(n => n.dataset.view === 'diagnostics'), undefined);
  assert.equal(app.calls.some(c => c.path.startsWith('/v1/users')), false);
  const administrator = await open('users');
  assert.match(administrator.mount.textContent, /Usuarios de la instancia/);
  assert.equal(administrator.named('username'), undefined);
  assert.equal(administrator.find(n => n.type === 'password'), undefined);
  assert.doesNotMatch(administrator.mount.textContent, /Crear usuario|contraseña/i);
});

test('the token form offers only the projects where the session may issue one', async () => {
  const app = await open('keys', undefined, { ...delegated, delegate_keys: grants });
  assert.deepEqual(app.boxes().filter(b => b.name === 'project_ids').map(b => b.value), ['alpha', 'beta']);
});

for (const [why, extra, text] of [['an application', { kind: 'oauth' }, /vuelve a conectar la aplicación/], ['a service', { kind: 'service' }, /administrador del servidor/],
  ['a key with admin', { scopes: ['admin', 'read'] }, /crea un token nuevo y revoca esta clave/]]) test('what the server refuses to rotate is not offered, and says what to do: ' + why, async () => {
  const app = await open('keys', path => path === '/v1/keys' ? { items: [{ ...key, ...extra }] } : undefined);
  const row = app.mount.querySelector('.access-row');
  assert.match(row.textContent, text); assert.doesNotMatch(row.textContent, /Cambiar por/); assert.match(row.textContent, /Revocar/);
});

test('a hostile name is isolated text in the confirmation', async () => {
  const name = '<img src=x>\u202ereversed';
  const app = await open('keys', path => path === '/v1/keys' ? { items: [{ ...key, name }] } : undefined);
  await app.click('Revocar');
  assert.equal(app.dialog().querySelector('bdi').textContent, name);
  assert.equal(app.dialog().querySelector('img') ?? undefined, undefined);
});

test('global administrator cannot disable own account', async () => {
  const app = await open('users', path => path === '/v1/users' ? { items: [{ ...user, id: 'ana-id' }] } : undefined);
  assert.doesNotMatch(app.mount.textContent, /Deshabilitar/);
});

test('disable requires confirmation, re-enable does not, both refresh the state', async () => {
  let disabled = false;
  const app = await open('users', (path, body) => {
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
  const app = await open('users', path => path === '/v1/users/u1' ? error(409) : undefined);
  await app.click('Deshabilitar'); await app.confirm('Confirmar');
  assert.match(app.body.textContent, /administrador/i); assert.doesNotMatch(app.mount.textContent, /Rehabilitar/);
});

test('user session details are fetched on demand', async () => {
  const app = await open('users', path => path === '/v1/users/u1/sessions' ? { items: [{ client_ip: '192.0.2.1', current: false }] } : undefined);
  assert.equal(app.calls.some(c => c.path.endsWith('/sessions')), false);
  await app.click('Ver sesiones'); assert.match(app.body.textContent, /192\.0\.2\.1/);
});

test('closing user sessions requires confirmation and reports the number closed', async () => {
  const app = await open('users', path => path.endsWith('/revoke') ? { revoked: 3 } : undefined);
  await app.click('Cerrar sesiones'); assert.deepEqual(writes(app), []);
  await app.confirm('Confirmar');
  assert.deepEqual(writes(app), [['POST', '/v1/users/u1/sessions/revoke', undefined]]);
  assert.match(app.mount.textContent, /Sesiones cerradas: 3/);
});

test('grant editor starts from exact project permissions and cancels without sending', async () => {
  const app = await open('users'); await app.click('Editar permisos');
  const boxes = app.boxes(app.dialog());
  assert.deepEqual(boxes.filter(b => b.checked).map(b => [b.name, b.value]), [['alpha', 'write'], ['beta', 'read']]);
  assert.equal(boxes.some(b => b.name === 'gamma'), false);
  await app.confirm('Cerrar'); assert.deepEqual(writes(app), []);
});

test('grant replacement sends all remaining permissions, including unchanged projects', async () => {
  let saved;
  const app = await open('users', (path, body) => {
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
  const app = await open('users', path => path.endsWith('/grants') ? error(422) : undefined);
  await app.click('Editar permisos'); await app.confirm('Guardar permisos');
  assert.match(app.dialog().textContent, /Revisa/);
});

test('project policy controls are limited to managed projects, without global creation', async () => {
  const capabilities = { ...delegated, delegate_keys: { beta: ['admin', 'read'] } };
  const other = await open('capture', undefined, capabilities); assert.equal(other.named('capture_mode'), undefined, 'alpha is the one in the menu, and beta the one it administers');
  await other.click('Todos los proyectos autorizados'); const app = other;
  assert.equal(app.named('policy-project').value, 'beta');
  assert.equal(app.named('policy-project').children.length, 1);
  assert.doesNotMatch(app.mount.textContent, /Crear proyecto/);
});

test('direct access to the key tab uses delegate_keys independently of user creation', async () => {
  const app = await open('keys', undefined, { ...session, delegate_keys: { beta: ['read'] } });
  assert.equal(app.find(n => n.dataset.view === 'diagnostics'), undefined);
  assert.deepEqual(app.boxes().filter(n => n.name === 'project_ids').map(n => n.value), ['beta']);
});

test('a late key response cannot reopen a dialog after logout', async () => {
  let finish;
  const pending = new Promise(resolve => { finish = resolve; });
  const app = await open('keys', (path, body) => path === '/v1/keys' && body ? pending : undefined);
  await app.fill('name', 'Robot'); await app.click('Crear token');
  await app.click('Salir');
  finish({ token: 'fixture-late' });
  await new Promise(resolve => setTimeout(resolve, 30));
  assert.match(app.mount.textContent, /Entra a tu memoria/);
  assert.equal(app.named('new-key'), undefined);
  assert.equal(app.dialog(), undefined);
});

test('an incomplete directory entry never guesses the project grants', async () => {
  const app = await open('users', path => path === '/v1/users' ? { items: [{ id: 'u2', username: 'Luz', scopes: ['read'], project_ids: ['alpha'] }] } : undefined);
  assert.match(app.mount.textContent, /no disponibles/);
  assert.doesNotMatch(app.mount.textContent, /Editar permisos|Deshabilitar/);
});

test('closing every session of the administrator signs out the current browser', async () => {
  const app = await open('users', path => {
    if (path === '/v1/users') return { items: [{ ...user, id: 'ana-id' }] };
    if (path.endsWith('/sessions/revoke')) return { revoked: 1 };
  });
  await app.click('Cerrar sesiones');
  assert.match(app.dialog().textContent, /sesión actual/);
  await app.confirm('Confirmar');
  assert.match(app.mount.textContent, /Entra a tu memoria/);
  assert.deepEqual(app.tabs(), []);
});

test('key creation disambiguates equal project names by ID', async () => {
  const app = await portal({ route: homes.keys, capabilities: { ...delegated, delegate_keys: grants }, handler: path => {
    if (path === '/v1/projects') return { projects: Object.keys(grants).map(id => ({ id, title: 'Equipo' })) };
  } });
  assert.deepEqual(app.boxes().filter(input => input.name === 'project_ids').map(input => input.parent.textContent.trim()),
    ['Equipo (alpha)', 'Equipo (beta)']);
});

for (const rotate of [false, true]) test('settings wait for the one-time token during ' + (rotate ? 'rotation' : 'creation'), async () => {
  let finish;
  const pending = new Promise(resolve => { finish = resolve; });
  const app = await open('keys', (path, body) => path.startsWith('/v1/keys') && body ? pending : undefined);
  if (!rotate) await app.fill('name', 'Robot');
  await app.click(rotate ? 'Cambiar por un token nuevo' : 'Crear token');
  const tab = app.find(n => n.dataset.tab === 'capture');
  assert.equal(tab.disabled, true);
  assert.match(app.mount.textContent, /Espera a guardarlo/);
  await app.click('Captura');
  app.find(n => n.dataset.view === 'diagnostics').dispatchEvent(new Event('click'));
  assert.doesNotMatch(app.mount.textContent, /Política de captura|Operaciones/);
  const original = app.context.location.search;
  await app.click('Mi cuenta');
  await app.click('Todos los proyectos autorizados');
  app.context.location.search = '?view=work';
  app.context.window.dispatchEvent(new Event('popstate'));
  assert.equal(app.context.location.search, original);
  assert.match(app.mount.textContent, /Espera a guardarlo/);
  finish({ token: 'one-time-token' });
  await app.fill('project-filter', '');
  assert.equal(app.named('new-key').value, 'one-time-token');
  await app.confirm('Cerrar');
  assert.equal(tab.disabled, false);
  await app.click('Captura');
  assert.match(app.mount.textContent, /Política de captura/);
});

test('own inventory is available on request when the last delegation is gone', async () => {
  const app = await open('capture', undefined, session);
  assert.equal(app.calls.some(c => c.path.startsWith('/v1/keys')), false);
  await app.click('Claves');
  assert.match(app.mount.textContent, /Agente/);
  assert.equal(app.calls.filter(c => c.path === '/v1/keys?project_id=alpha').length, 1);
  assert.equal(app.named('name'), undefined);
  assert.doesNotMatch(app.mount.textContent, /Crear token|Cambiar por/);
  assert.match(app.mount.textContent, /Revocar/);
});

test('a missing project selection focuses its labelled group', async () => {
  const app = await open('keys');
  await app.fill('name', 'Robot'); await app.check('project_ids', 'alpha', false);
  await app.click('Crear token');
  const target = app.document.activeElement;
  assert.equal(target.tabIndex, -1); assert.match(target.textContent, /Proyectos permitidos/);
  assert.equal(target.getAttribute('aria-invalid'), 'true');
  assert.deepEqual(writes(app), []);
});

test('settings never subscribe to the activity refresh that replaces the current form', async () => {
  const app = await open('keys');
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
  await app.click('Claves');
  await app.fill('name', 'Robot'); await app.click('Crear token');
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
  const app = await open('keys', path => path.endsWith('/rotate') ? pending : undefined);
  await app.fill('grace_seconds', '3600'); await app.click('Cambiar por un token nuevo');
  await app.click('Salir');
  finish({ token: 'fixture-late-rotated' });
  await new Promise(resolve => setTimeout(resolve, 30));
  assert.match(app.mount.textContent, /Entra a tu memoria/);
  assert.equal(app.named('new-key'), undefined);
  assert.equal(app.dialog(), undefined);
});

for (const [kind, grant] of [['project', { project_id: 'gamma', permissions: ['read'] }], ['permission', { project_id: 'beta', permissions: ['read', 'publish'] }]]) {
  test('a ' + kind + ' outside the delegation locks the grant editor so a replacement cannot drop it', async () => {
    const foreign = { ...user, grants: [user.grants[0], grant] };
    const app = await open('users', path => path === '/v1/users' ? { items: [foreign] } : undefined);
    await app.click('Editar permisos');
    assert.match(app.dialog().textContent, /no se pueden editar/);
    const save = app.find(n => n.tagName === 'button' && n.textContent === 'Guardar permisos');
    assert.equal(save.disabled, true);
    await app.confirm('Guardar permisos');
    assert.deepEqual(writes(app), []);
  });
}

test('project policies list only the projects with admin among their key delegations', async () => {
  const app = await open('capture', undefined, { ...session, delegate_keys: { alpha: ['admin', 'read'], beta: ['read'] } });
  assert.ok(app.named('capture_mode')); await app.click('Todos los proyectos autorizados');
  assert.deepEqual(app.named('policy-project').children.map(option => option.value), ['alpha']);
});

test('an expired key offers revocation but not rotation', async () => {
  const app = await open('keys', path => path === '/v1/keys' ? { items: [{ ...key, expires_at: '2001-01-01T00:00Z' }] } : undefined);
  const row = app.mount.querySelector('.access-row');
  assert.match(row.textContent, /Caducada/); assert.doesNotMatch(row.textContent, /Cambiar por/); assert.match(row.textContent, /Revocar/);
});

test('a key response without a token never opens the key dialog', async () => {
  const app = await open('keys', (path, body) => path === '/v1/keys' && body ? { ...key, id: 'k9' } : undefined);
  await app.fill('name', 'Robot'); await app.click('Crear token');
  assert.equal(app.dialog(), undefined); assert.equal(app.named('new-key'), undefined);
  assert.doesNotMatch(app.mount.textContent, /Token creado/);
});

test('own inventory is not offered without account.sessions', async () => {
  const app = await open('capture', undefined, { ...session, actions: ['account.password'] });
  assert.deepEqual(app.tabs(), ['Captura', 'Conectar agente']);
  assert.equal(app.calls.some(c => c.path === '/v1/keys'), false);
});

test('a directory entry without its state never offers state actions', async () => {
  const app = await open('users', path => path === '/v1/users' ? { items: [{ id: 'u2', username: 'Luz', scopes: ['read'], project_ids: ['alpha'], grants: [] }] } : undefined);
  assert.match(app.mount.textContent, /no disponibles/);
  assert.doesNotMatch(app.mount.textContent, /Editar permisos|Deshabilitar|Habilitar/);
});

test('the list says what each credential is and, when it is of somebody else, of whom, as isolated text', async () => {
  const base = { prefix: 'mpo_AAAAAA', project_ids: ['alpha'], scopes: ['read'], expires_at: '2999-05-04T12:30Z', last_used_at: null, revoked_at: null };
  const hostile = '\u202E<b>bea</b>';
  const app = await portal({ route: homes.keys, handler: path => path === '/v1/keys' ? { items: [
    { ...base, id: 'k1', name: 'antigua', kind: 'legacy', owner: { id: 'ana-id', username: 'Ana' } }, { ...base, id: 'k2', name: hostile, kind: 'oauth', client_id: 'https://app.example.com/c.json', client_name: hostile, owner: { id: 'bea-id', username: hostile } }] } : undefined });
  const [mine, foreign] = app.mount.querySelectorAll('.access-row');
  assert.match(mine.textContent, /Clave heredada.*Sigue funcionando; ya no se crean más/); assert.doesNotMatch(mine.textContent, /Usuario:/);
  assert.match(foreign.textContent, /Aplicación.*app\.example\.com.*Usuario: /);
  assert.deepEqual(foreign.querySelectorAll('bdi').map(node => node.textContent), [hostile, 'app.example.com', hostile]);
  assert.equal(foreign.querySelector('b') ?? undefined, undefined);
});
