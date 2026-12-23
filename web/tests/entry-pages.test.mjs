import { test } from 'node:test';
import assert from 'node:assert/strict';
import { portal } from './portal-fixture.mjs';

const google = 'https://accounts.google.com/o/oauth2/v2/auth?state=fixture';

async function login({ pathname = '/login', route = '', answer = { authorize_url: google } } = {}) {
  const visited = [];
  const app = await portal({ loggedIn: false, pathname, route, visited, handler: path => path === '/v1/auth/google/start' ? answer : undefined });
  return { ...app, visited, started: () => app.calls.filter(c => c.path === '/v1/auth/google/start') };
}

test('«Entrar con Google» asks the server for the address and goes there; it is the only way in', async () => {
  const app = await login();
  assert.equal(app.find(n => n.tagName === 'input'), undefined);
  const enter = await app.click('Entrar con Google');
  assert.deepEqual(app.started().map(c => [c.options.method, c.body]), [['POST', { purpose: 'login', return_to: '/app' }]]);
  assert.deepEqual(app.visited, [google]);
  assert.equal(enter.disabled, true);
});

test('from a page of the portal it comes back to that page', async () => {
  const app = await login({ pathname: '/app', route: '?view=search&project=alpha' });
  await app.click('Entrar con Google');
  assert.equal(app.started()[0].body.return_to, '/app?view=search&project=alpha');
});

test('a page with a long address comes back to the start of the portal', async () => {
  for (const [length, expected] of [[512, undefined], [513, '/app']]) {
    const route = '?view=' + 'a'.repeat(length - '/app?view='.length);
    const app = await login({ pathname: '/app', route });
    await app.click('Entrar con Google');
    assert.equal(app.started()[0].body.return_to, expected ?? '/app' + route);
  }
});

test('only Google over HTTPS is opened', async () => {
  for (const authorize_url of ['javascript:alert(1)', 'http://accounts.google.com/', '/app', 'https://evil.invalid/', 'https://accounts.google.com.evil.invalid/', 'https://accounts.google.com@evil.invalid/', 'https://accounts.google.com:8443/']) {
    const app = await login({ answer: { authorize_url } });
    const enter = await app.click('Entrar con Google');
    assert.deepEqual(app.visited, []);
    assert.equal(enter.disabled, false);
  }
});

for (const [status, code, message] of [[503, 'oidc_not_configured', /no está configurado/], [503, 'google_unavailable', /Google no responde/], [429, 'rate_limited', /límite de peticiones/]])
  test('a refused start says why: ' + code, async () => {
    const app = await login({ answer: Response.json({ error: { code } }, { status }) });
    await app.click('Entrar con Google');
    assert.match(app.mount.textContent, message);
    assert.deepEqual(app.visited, []);
  });

for (const [code, message] of [['access_denied', /No se pudo entrar con esa cuenta de Google/], ['email_unverified', /no ha verificado el correo/], ['google_unavailable', /Google no responde/],
  ['oidc_not_configured', /no está configurado/], ['rate_limited', /Demasiados intentos fallidos/], ['service_unavailable', /No se pudo completar el acceso con Google/]])
  test('the error of the callback is shown once: ' + code, async () => {
    const app = await login({ route: '?error=' + code });
    assert.match(app.mount.textContent, message);
    assert.equal(app.context.location.search, '');
  });

test('text of the address is never shown, whatever it says', async () => {
  for (const code of ['<b>llama al 555</b>', 'constructor', '__proto__']) {
    const app = await login({ route: '?error=' + encodeURIComponent(code) });
    assert.match(app.mount.textContent, /No se pudo completar el acceso con Google/);
    assert.equal(app.mount.textContent.includes(code), false);
  }
});

test('outside /login the parameter means nothing', async () => {
  const app = await login({ pathname: '/app', route: '?error=access_denied' });
  assert.doesNotMatch(app.mount.textContent, /No se pudo entrar/);
});
