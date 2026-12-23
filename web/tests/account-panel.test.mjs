import { test } from 'node:test';
import assert from 'node:assert/strict';
import { portal, session, admin } from './portal-fixture.mjs';

const current = { id: 'a', current: true, client_ip: '192.0.2.1', created_at: '2024-06-10T12:30Z', expires_at: '2030-10-10T12:00Z' };
const identity = { email: 'ana@example.invalid', created_at: '2024-02-01T12:30Z', last_login_at: '2026-01-10T12:30Z' };
const other = { ...current, id: 'b', current: false, client_ip: '192.0.2.2' };
async function account(handler, capabilities = session) {
  return portal({ route: '?view=account', scopes: ['read'], capabilities, handler });
}

test('my account works without assigned projects, independently of settings', async () => {
  const app = await account(path => path === '/v1/projects' ? { projects: [] } : undefined);
  assert.ok(app.find(n => n.dataset.view === 'account' && n.parent.className === 'topbar'));
  assert.equal(app.find(n => n.type === 'password'), undefined);
  for (const path of ['/v1/auth/sessions', '/v1/auth/identities']) assert.ok(app.calls.some(c => c.path === path), path);
  assert.equal(app.calls.some(c => c.path === '/v1/users'), false);
});

test('direct account URLs also respect the capabilities returned by the server', async () => {
  const app = await account(undefined, { ...session, actions: [] });
  assert.equal(app.find(n => n.dataset.view === 'account'), undefined);
  assert.ok(app.mount.textContent.includes('Mi cuenta requiere una sesión de usuario.'));
  assert.equal(app.calls.some(c => ['/v1/auth/sessions', '/v1/auth/identities'].includes(c.path)), false);
});

test('account.password opens nothing: no control uses it', async () => {
  const app = await account(undefined, { ...session, actions: ['account.password'] });
  assert.equal(app.find(n => n.dataset.view === 'account'), undefined);
  assert.equal(app.calls.some(c => c.path.startsWith('/v1/auth/') && c.path !== '/v1/auth/me'), false);
});

for (const [level, capabilities] of [['user', session], ['administrator', admin]]) test('my account shows sessions and linked identities without a password form: ' + level, async () => {
  const app = await account(path => path === '/v1/auth/sessions' ? { items: [current] } : path === '/v1/auth/identities' ? { items: [identity,
    { email: null, created_at: '2024-03-01T12:30Z', last_login_at: null }] } : undefined, capabilities);
  assert.match(app.mount.textContent, /Sesión actual/);
  const rows = app.mount.querySelectorAll('.identity-row');
  assert.equal(rows.length, 2);
  assert.match(rows[0].textContent, /ana@example\.invalid/); assert.match(rows[0].textContent, /Último acceso: .*2026/);
  assert.match(rows[1].textContent, /Correo no disponible/); assert.match(rows[1].textContent, /Sin accesos/);
  assert.equal(app.find(n => n.type === 'password'), undefined);
  assert.doesNotMatch(app.mount.textContent, /contraseña/i);
});

test('an e-mail is text, never markup', async () => {
  const app = await account(path => path === '/v1/auth/identities' ? { items: [{ ...identity, email: '<img src=x>' }] } : undefined);
  const [row] = app.mount.querySelectorAll('.identity-row');
  assert.match(row.textContent, /<img src=x>/);
  assert.equal(row.querySelector('img') ?? undefined, undefined);
});

test('a failure of the identities does not hide the sessions, and can be retried', async () => {
  let ready = false;
  const app = await account(path => path === '/v1/auth/sessions' ? { items: [current] }
    : path === '/v1/auth/identities' ? ready ? { items: [identity] } : Response.json({ error: { code: 'service_unavailable' } }, { status: 503 }) : undefined);
  assert.match(app.mount.textContent, /Sesión actual/); assert.match(app.mount.textContent, /no está disponible/);
  ready = true;
  await app.click('Actualizar identidades');
  assert.match(app.mount.textContent, /ana@example\.invalid/); assert.doesNotMatch(app.mount.textContent, /no está disponible/);
});

test('closing the other sessions requires confirmation and refreshes the list', async () => {
  let changed = false;
  const app = await account(path => {
    if (path === '/v1/auth/sessions') return { items: changed ? [current] : [current, other] };
    if (path.endsWith('/revoke-others')) { changed = true; return { revoked: 1 }; }
  });
  assert.match(app.mount.textContent, /192\.0\.2\.2/);
  assert.match(app.mount.textContent, /2024/); assert.match(app.mount.textContent, /2030/);
  await app.click('Cerrar las demás sesiones'); await app.confirm('Cerrar');
  assert.equal(changed, false);
  await app.click('Cerrar las demás sesiones'); await app.confirm('Confirmar');
  const sent = app.calls.filter(c => c.options.method === 'POST');
  assert.deepEqual(sent.map(c => [c.path, c.body]), [['/v1/auth/sessions/revoke-others', undefined]]);
  assert.match(app.mount.textContent, /Sesión actual/); assert.match(app.mount.textContent, /192\.0\.2\.1/);
  assert.doesNotMatch(app.mount.textContent, /192\.0\.2\.2/);
});
