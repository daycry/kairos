import { test } from 'node:test';
import assert from 'node:assert/strict';
import { portal, session } from './portal-fixture.mjs';

const current = { id: 'a', current: true, client_ip: '192.0.2.1', created_at: '2024-06-10T12:30Z', expires_at: '2030-10-10T12:00Z' };
const other = { ...current, id: 'b', current: false, client_ip: '192.0.2.2' };
async function account(handler, capabilities = session) {
  return portal({ route: '?view=account', scopes: ['read'], capabilities, handler });
}
async function change(app, next = 'fixture-next') {
  await app.fill('current_password', 'fixture-previous');
  await app.fill('new_password', next);
  await app.click('Cambiar contraseña');
  for (const name of ['current_password', 'new_password']) assert.equal(app.named(name).value, '');
}

test('my account works without assigned projects, independently of settings', async () => {
  const app = await account(path => path === '/v1/projects' ? { projects: [] } : undefined);
  assert.ok(app.find(n => n.dataset.view === 'account' && n.parent.className === 'topbar'));
  assert.ok(app.named('current_password'));
  assert.ok(app.calls.some(c => c.path === '/v1/auth/sessions'));
  assert.equal(app.calls.some(c => c.path === '/v1/users'), false);
});

test('direct account URLs also respect the capabilities returned by the server', async () => {
  const app = await account(undefined, { ...session, actions: [] });
  assert.equal(app.find(n => n.dataset.view === 'account'), undefined);
  assert.ok(app.mount.textContent.includes('Mi cuenta requiere una sesión de usuario.'));
  assert.equal(app.named('current_password'), undefined);
  assert.equal(app.calls.some(c => c.path === '/v1/auth/sessions'), false);
});

test('account.sessions alone offers session management without a password form', async () => {
  const app = await account(path => path === '/v1/auth/sessions' ? { items: [current] } : undefined,
    { ...session, actions: ['account.sessions'] });
  assert.match(app.mount.textContent, /Sesión actual/);
  assert.match(app.mount.textContent, /Cerrar las demás sesiones/);
  assert.ok(app.find(n => n.dataset.view === 'account' && n.parent.className === 'topbar'));
  assert.equal(app.named('current_password'), undefined);
  assert.equal(app.named('new_password'), undefined);
  assert.doesNotMatch(app.mount.textContent, /Cambiar contraseña/);
});

test('legacy account.password alone offers both password and session management', async () => {
  const app = await account(undefined, { ...session, actions: ['account.password'] });
  assert.ok(app.find(n => n.dataset.view === 'account'));
  assert.ok(app.named('new_password'));
  assert.ok(app.calls.some(c => c.path === '/v1/auth/sessions'));
  assert.match(app.mount.textContent, /Cerrar las demás sesiones/);
});

for (const [status, code, name, message] of [
  [403, 'invalid_current_password', 'current_password', /actual es incorrecta/],
  [422, 'invalid_password', 'new_password', /12/],
]) test('password error is associated with its field and both inputs clear: ' + code, async () => {
  const app = await account(path => path === '/v1/auth/password' ? Response.json({ error: { code } }, { status }) : undefined);
  await change(app, code === 'invalid_password' ? 'short' : 'fixture-next');
  const input = app.named(name);
  const error = input.parent.querySelector('#' + name + '-error');
  assert.match(error.textContent, message);
  assert.ok(input.getAttribute('aria-describedby').split(' ').includes(error.id));
  assert.equal(input.getAttribute('aria-invalid'), 'true');
});

for (const password of [true, false]) test('refresh sessions after ' + (password ? 'password change' : 'confirmed closure'), async () => {
  let changed = false;
  const app = await account(path => {
    if (path === '/v1/auth/sessions') return { items: changed ? [current] : [current, other] };
    if (path === '/v1/auth/password' || path.endsWith('/revoke-others')) { changed = true; return { changed, revoked: 1 }; }
  });
  assert.match(app.mount.textContent, /192\.0\.2\.2/);
  assert.match(app.mount.textContent, /2024/); assert.match(app.mount.textContent, /2030/);
  if (password) await change(app);
  else {
    await app.click('Cerrar las demás sesiones'); await app.confirm('Cerrar');
    assert.equal(changed, false);
    await app.click('Cerrar las demás sesiones'); await app.confirm('Confirmar');
  }
  const sent = app.calls.filter(c => c.options.method === 'POST');
  assert.equal(sent.length, 1);
  assert.equal(sent[0].path, password ? '/v1/auth/password' : '/v1/auth/sessions/revoke-others');
  assert.deepEqual(sent[0].body, password ? { current_password: 'fixture-previous', new_password: 'fixture-next' } : undefined);
  assert.match(app.mount.textContent, /Sesión actual/); assert.match(app.mount.textContent, /192\.0\.2\.1/);
  assert.doesNotMatch(app.mount.textContent, /192\.0\.2\.2/);
});

// Fix1 of the closing review (R1, lens B): the password fields are emptied before the answer and when the view goes away.
test('password fields are empty while the change request is pending', async () => {
  let finish;
  const pending = new Promise(resolve => { finish = resolve; });
  const app = await account(path => path === '/v1/auth/password' ? pending : undefined);
  await app.fill('current_password', 'fixture-previous'); await app.fill('new_password', 'fixture-next-long');
  const click = app.click('Cambiar contraseña');
  await new Promise(resolve => setTimeout(resolve, 30));
  assert.equal(app.named('current_password').value, ''); assert.equal(app.named('new_password').value, '');
  finish({ changed: true }); await click;
});

test('leaving my account clears the typed passwords', async () => {
  const app = await account();
  const fields = [await app.fill('current_password', 'fixture-previous'), await app.fill('new_password', 'fixture-next-long')];
  await app.click('Salir');
  assert.deepEqual(fields.map(input => input.value), ['', '']);
});
