import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { portal } from './portal-fixture.mjs';

const google = 'https://accounts.google.com/o/oauth2/v2/auth?state=fixture';

async function login({ pathname = '/login', route = '', hash = '', answer = { authorize_url: google } } = {}) {
  const visited = [];
  const app = await portal({ loggedIn: false, pathname, route, hash, visited, handler: path => path === '/v1/auth/google/start' ? answer : undefined });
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

test('back from Google with the page as it was, the button works again', async () => {
  const app = await login();
  const enter = await app.click('Entrar con Google');
  const shown = persisted => app.context.window.dispatchEvent(Object.assign(new Event('pageshow'), { persisted }));
  shown(false);
  assert.equal(enter.disabled, true, 'the page that is leaving is not the one that comes back');
  for (let visits = 2; visits < 4; visits++) {
    shown(true);
    assert.equal(enter.disabled, false);
    assert.doesNotMatch(app.mount.textContent, /Abriendo Google/);
    await app.click('Entrar con Google');
    assert.equal(app.visited.length, visits);
  }
});

test('back on the page, a message that is not about leaving stays', async () => {
  const app = await login({ route: '?error=access_denied' });
  app.context.window.dispatchEvent(Object.assign(new Event('pageshow'), { persisted: true }));
  assert.match(app.mount.textContent, /No se pudo entrar con esa cuenta de Google/);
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

const token = 'kinv_' + 'a'.repeat(42) + '-';

test('the token of an invitation leaves the address first and travels only in the body of the start', async () => {
  const app = await login({ pathname: '/app/invite', route: '', hash: '#' + token });
  assert.equal(app.context.location.hash, '');
  assert.deepEqual(app.addresses, ['/app/invite']);
  assert.deepEqual(app.calls, [], 'nothing was asked to the server, not even whose session this is');
  assert.equal(app.body.textContent.includes(token), false);
  await app.click('Aceptar con Google');
  assert.deepEqual(app.calls.map(c => [c.options.method, c.path, c.body]),
    [['POST', '/v1/auth/google/start', { purpose: 'invitation', invitation_token: token, return_to: '/app' }]]);
  assert.deepEqual(app.visited, [google]);
});

const elsewhere = public_url => Response.json({ error: { code: 'use_public_url', message: 'x', public_url } }, { status: 409 });

test('from another host of the server the login goes on at the public address, on the same page', async () => {
  for (const [pathname, route, page] of [['/login', '', '/app'], ['/app', '?view=search&project=alpha', '/app?view=search&project=alpha'], ['/app/', '', '/app/']]) {
    const app = await login({ pathname, route, answer: elsewhere('https://kairos.example.com') });
    await app.click('Entrar con Google');
    assert.deepEqual(app.visited, ['https://kairos.example.com' + page]);
    assert.match(app.mount.textContent, /dirección pública/);
  }
  const local = await login({ answer: elsewhere('http://127.0.0.1:8791') });
  await local.click('Entrar con Google');
  assert.deepEqual(local.visited, ['http://127.0.0.1:8791/app']);
});

test('an invitation goes on at the public address with its token in the fragment and nowhere else', async () => {
  const app = await login({ pathname: '/app/invite', hash: '#' + token, answer: elsewhere('https://kairos.example.com') });
  await app.click('Aceptar con Google');
  assert.deepEqual(app.visited, ['https://kairos.example.com/app/invite#' + token]);
  assert.equal(new URL(app.visited[0]).search, '');
  assert.deepEqual(app.addresses, ['/app/invite'], 'nor in the history of this page');
  assert.equal(app.body.textContent.includes(token), false);
  assert.equal(app.started().length, 1);
});

test('only an origin of the server is opened as its public address', async () => {
  for (const public_url of [undefined, null, 5, '', 'javascript:alert(1)', '//evil.invalid', 'http://kairos.example.com', 'https://user@kairos.example.com', 'https://kairos.example.com/path', 'https://kairos.example.com?x', 'http://localhost.evil.invalid']) {
    const app = await login({ pathname: '/app/invite', hash: '#' + token, answer: elsewhere(public_url) });
    const enter = await app.click('Aceptar con Google');
    assert.deepEqual(app.visited, [], String(public_url));
    assert.equal(enter.disabled, false);
    assert.match(app.mount.textContent, /Pide esa dirección al administrador/);
  }
  const other = await login({ answer: Response.json({ error: { code: 'conflict', public_url: 'https://kairos.example.com' } }, { status: 409 }) });
  await other.click('Entrar con Google');
  assert.deepEqual(other.visited, []);
});

test('the page of an invitation without a whole token asks for the link', async () => {
  for (const hash of ['', '#kinv_short', '#' + token + 'x', '#<b>x</b>']) {
    const app = await login({ pathname: '/app/invite', hash });
    assert.match(app.mount.textContent, /Vuelve a abrir el enlace completo/);
    assert.equal(app.context.location.hash, '');
    assert.equal(app.find(n => n.textContent === 'Aceptar con Google'), undefined);
  }
});

test('an invitation that is no longer good says so before Google', async () => {
  const app = await login({ pathname: '/app/invite', hash: '#' + token, answer: Response.json({ error: { code: 'invitation_invalid' } }, { status: 403 }) });
  await app.click('Aceptar con Google');
  assert.match(app.mount.textContent, /La invitación ya no sirve/);
  assert.deepEqual(app.visited, []);
});

test('both servers give the portal at the address of the link', async () => {
  const read = name => readFile(new URL('../' + name, import.meta.url), 'utf8');
  assert.match(await read('nginx.conf'), /location = \/app\/invite \{ expires -1; try_files \/portal\.html =404; \}/);
  assert.match(await read('vite.config.ts'), /'\/app\/invite'/);
});

test('elsewhere the fragment is not an invitation', async () => {
  const app = await login({ pathname: '/app', hash: '#' + token });
  await app.click('Entrar con Google');
  assert.deepEqual(app.started()[0].body, { purpose: 'login', return_to: '/app' });
});

test('a refusal is shown too in a browser that already has a session', async () => {
  const app = await portal({ pathname: '/login', route: '?error=already_registered' });
  assert.match(app.mount.textContent, /ya tiene un usuario en Kairos/);
  assert.equal(app.context.location.search, '');
});

for (const [code, message] of [['invitation_invalid', /La invitación ya no sirve/], ['invitation_other_account', /para otra cuenta de Google/], ['already_registered', /ya tiene un usuario/], ['access_denied', /No se pudo entrar con esa cuenta de Google/], ['email_unverified', /no ha verificado el correo/], ['google_unavailable', /Google no responde/],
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
