// T-68 (CA-40, CA-41; rules R18, R20 and R21 of DC-06): the page where a user writes the code of a program without a browser, `/app/device`, and the consent it leads to.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { all } from './boundary-dom.mjs';
import { portal } from './portal-fixture.mjs';

const verify = '/v1/oauth/device/verify';
const page = '/v1/oauth/requests/synthetic-request-0001';
const google = 'https://accounts.google.com/o/oauth2/v2/auth?state=fixture';
const asked = {
  id: 'synthetic-request-0001', flow: 'device', client: { name: 'Kairos Mem', kind: 'first_party', host: null }, redirect_uri: null, level: 'read_write',
  projects: [{ id: 'alpha', title: 'Proyecto Alfa', levels: ['read', 'write', 'read_write'] }], ttl_days: [90, 180, 365], default_ttl_days: 90, account: 'lucia', expires_at: '2026-01-01T00:10:00Z',
};
const warning = 'Lo pide un programa que dice ser Kairos Mem, quizá en otro equipo. Si alguien te ha enviado este enlace o este código, recházalo';
const refusal = (status, code, headers) => () => Response.json({ error: { code, message: 'x' } }, { status, headers });
const answered = (answers, at) => { const next = answers[Math.min(at, answers.length - 1)]; return typeof next === 'function' ? next() : next; };

/** The page with a session. `found`, `request` and `answers` are what the server says to the code, to the read of the request and to the decision, in order (the last one repeats); `me`, who has the session in each read. */
async function device({ me, found = [{ request_id: asked.id }], request = [asked], answers = [{ status: 'approved', redirect_to: null }], ...given } = {}) {
  const visited = [];
  let codes = 0, reads = 0, sent = 0, sessions = 0;
  const app = await portal({ username: 'lucia', pathname: '/app/device', route: '', visited, ...given, handler: path => {
    if (path === '/v1/auth/me' && me) { const username = answered(me, sessions++); return { actor: { id: username + '-id', username, scopes: ['read'], project_ids: ['alpha'] }, csrf_token: 'csrf-' + username }; }
    if (path === verify) return answered(found, codes++);
    if (path === page) return answered(request, reads++);
    if (path === page + '/decision') return answered(answers, sent++);
    if (path === '/v1/auth/google/start') return { authorize_url: google };
    return undefined;
  } });
  return {
    ...app, visited, text: () => app.mount.textContent.replace(/\s+/g, ' '), heading: () => app.find(n => n.tagName === 'h2').textContent,
    codes: () => app.calls.filter(c => c.path === verify).map(c => c.body), posts: () => app.calls.filter(c => c.options.method !== 'GET').map(c => c.path),
    has: label => !!all(app.mount).find(n => n.tagName === 'button' && n.textContent === label),
    wrong: () => app.find(n => n.id && n.id === app.named('user_code').getAttribute('aria-describedby')?.split(' ').at(-1)).textContent,
    write: async code => { await app.fill('user_code', code); await app.submit('user_code'); },
  };
}

test('it opens with the field, for whom it is and the warning, and asks nothing but who the user is', async () => {
  const app = await device();
  assert.equal(app.heading(), 'Conectar un equipo sin navegador');
  assert.equal(app.document.title, 'Conectar un equipo · Kairos');
  assert.match(app.text(), /lucia/);
  assert.match(app.text(), /Escribe solo un código que te haya dado un programa que acabas de iniciar tú/);
  assert.equal(app.named('user_code').value, '');
  assert.equal(app.document.activeElement.tagName, 'h2');
  assert.deepEqual(app.calls.map(c => [c.options.method, c.path]), [['GET', '/v1/auth/me']]);
});

test('a code in the address fills the field and is not sent until the user does it', async () => {
  const app = await device({ route: '?user_code=BCDF-GHJK' });
  assert.equal(app.named('user_code').value, 'BCDF-GHJK');
  await new Promise(resolve => setTimeout(resolve, 30));
  assert.deepEqual(app.posts(), []);
  await app.submit('user_code');
  assert.deepEqual(app.codes(), [{ user_code: 'BCDF-GHJK' }]);
  assert.equal(app.calls.find(c => c.path === verify).options.headers['X-CSRF-Token'], 'csrf');
});

test('of the address only a code stays, written in one way', async () => {
  for (const [route, address, value] of [['?user_code=bcdfghjk', '/app/device?user_code=BCDF-GHJK', 'BCDF-GHJK'], ['?user_code=%3Cimg%3E', '/app/device', ''], ['?user_code=BCDF-GHJA', '/app/device', ''],
    ['?next=https://evil.example&user_code=BCDF-GHJK', '/app/device?user_code=BCDF-GHJK', 'BCDF-GHJK'], ['?x=1', '/app/device', '']]) {
    const app = await device({ route });
    assert.deepEqual([app.addresses, app.named('user_code').value], [[address], value], route);
    assert.deepEqual(app.posts(), []);
  }
  for (const route of ['', '?user_code=BCDF-GHJK']) assert.deepEqual((await device({ route })).addresses, []);
});

test('without a session there is only the button of Google, and the code is there at the return', async () => {
  const app = await device({ loggedIn: false, route: '?user_code=bcdfghjk' });
  assert.equal(app.find(n => n.tagName === 'input'), undefined);
  assert.deepEqual(all(app.mount).filter(n => n.tagName === 'button').map(n => n.textContent), ['Entrar con Google']);
  assert.deepEqual(app.posts(), []);
  await app.click('Entrar con Google');
  assert.equal(app.calls.at(-1).body.return_to, '/app/device?user_code=BCDF-GHJK');
  assert.deepEqual(app.visited, [google]);
});

test('the code as people write it; what cannot be one is told without asking the server', async () => {
  for (const typed of ['bcdfghjk', ' BCDF GHJK ', 'bcdf-ghjk', 'B-C-D-F-G-H-J-K']) {
    const app = await device(); await app.write(typed);
    assert.deepEqual(app.codes(), [{ user_code: 'BCDF-GHJK' }], typed);
  }
  for (const typed of ['', 'BCDF', 'BCDF-GHJA', 'BCDF-GHJKL', 'BCDF-GH1K', '<img src=x>']) {
    const app = await device(); await app.write(typed);
    assert.deepEqual(app.posts(), [], typed);
    assert.match(app.wrong(), /8 letras/);
    assert.equal(app.document.activeElement, app.named('user_code'));
  }
});

test('the consent of a device says that somebody else may have sent the code, and shows it to be compared', async () => {
  const app = await device(); await app.write('bcdfghjk');
  assert.equal(app.heading(), 'Un programa que dice ser Kairos Mem pide acceso a tu memoria');
  const heading = app.find(n => n.tagName === 'h2');
  assert.ok(heading.parent.children[1].textContent.startsWith(warning), 'right after the title');
  const list = app.find(n => n.tagName === 'dl').children;
  assert.deepEqual(list.slice(0, 2).map(n => n.children[0]?.textContent ?? n.textContent), ['Código', 'BCDF-GHJK']);
  assert.match(list[1].textContent, /el mismo que muestra el programa/);
  assert.match(app.text(), /Permite el acceso solo si acabas de iniciar tú esta conexión/);
  assert.doesNotMatch(app.text(), /Cualquier programa de tu equipo puede presentarse así|Dirección de vuelta|Aplicación de Kairos/);
  assert.deepEqual([app.named('level').value, app.boxes().filter(box => box.checked).length], ['read_write', 0]);
});

test('the warning is there too for whoever has no project', async () => {
  const app = await device({ request: [{ ...asked, projects: [] }] }); await app.write('BCDFGHJK');
  assert.ok(app.text().includes(warning));
  assert.ok(app.has('Rechazar') && !app.has('Permitir acceso'));
});

test('the answer goes to the program: the page shows the result and forgets the code', async () => {
  for (const [button, status, message] of [['Permitir acceso', 'approved', /Acceso permitido.*Vuelve al programa/], ['Rechazar', 'denied', /Acceso rechazado.*cerrar esta página/]]) {
    const app = await device({ route: '?user_code=BCDF-GHJK', answers: [{ status, redirect_to: null }] });
    await app.submit('user_code'); await app.check('project', 'alpha'); await app.click(button);
    assert.match(app.text(), message);
    assert.equal(app.addresses.at(-1), '/app/device');
    assert.deepEqual(app.visited, []);
  }
});

test('a wrong code is told in the field and another one may be written', async () => {
  const app = await device({ found: [refusal(404, 'not_found'), { request_id: asked.id }] });
  await app.write('BCDF-GHJK');
  assert.match(app.wrong(), /no sirve.*caducado/);
  assert.equal(app.named('user_code').getAttribute('aria-invalid'), 'true');
  assert.equal(app.named('user_code').value, 'BCDF-GHJK');
  assert.deepEqual([app.document.activeElement, app.named('user_code').disabled], [app.named('user_code'), false]);
  await app.write('BCDF-GHJL');
  assert.match(app.heading(), /dice ser Kairos Mem/);
});

test('too many wrong codes say how long to wait and stop nothing else', async () => {
  const app = await device({ found: [refusal(429, 'too_many_codes', { 'Retry-After': '899' }), { request_id: asked.id }] });
  await app.write('BCDF-GHJK');
  assert.match(app.text(), /demasiados códigos que no sirven.*15 minutos/i);
  assert.equal(app.named('user_code').value, 'BCDF-GHJK');
  await app.write('BCDF-GHJL');
  assert.equal(app.codes().length, 2, 'the server decides when it ends');
  assert.match(app.heading(), /dice ser Kairos Mem/);
});

test('a session that ended asks to enter again and keeps the code', async () => {
  const app = await device({ found: [refusal(401, 'unauthorized')] });
  await app.write('bcdf ghjk');
  assert.ok(app.has('Entrar con Google'));
  await app.click('Entrar con Google');
  assert.equal(app.calls.at(-1).body.return_to, '/app/device?user_code=BCDF-GHJK');
});

test('a session that ends in the consent asks to enter again and keeps the code', async () => {
  const app = await device({ answers: [refusal(401, 'unauthorized')] });
  await app.write('BCDFGHJK'); await app.check('project', 'alpha'); await app.click('Permitir acceso');
  await app.click('Entrar con Google');
  assert.equal(app.calls.at(-1).body.return_to, '/app/device?user_code=BCDF-GHJK');
});

test('a 403 reads the session again, says whose it is and sends nothing by itself', async () => {
  let reads = 0;
  const app = await device({ found: [refusal(403, 'forbidden'), { request_id: asked.id }] });
  const before = app.calls.filter(c => c.path === '/v1/auth/me').length;
  await app.write('BCDFGHJK');
  reads = app.calls.filter(c => c.path === '/v1/auth/me').length;
  assert.deepEqual([reads - before, app.codes().length], [1, 1]);
  assert.match(app.text(), /sesión ha cambiado.*vuelve a continuar/i);
  assert.equal(app.named('user_code').value, 'BCDF-GHJK');
  await app.click('Continuar');
  assert.equal(app.codes().length, 2);
});

test('two presses send one code', async () => {
  let release;
  const app = await device({ found: [() => new Promise(resolve => { release = () => resolve({ request_id: asked.id }); })] });
  await app.write('BCDFGHJK'); await app.submit('user_code');
  assert.equal(app.codes().length, 1);
  release(); await new Promise(resolve => setTimeout(resolve, 20));
  assert.equal(app.codes().length, 1);
});

test('a request that is gone asks for another code, here', async () => {
  for (const given of [{ request: [refusal(404, 'not_found')] }, { answers: [refusal(404, 'not_found')] }]) {
    const app = await device(given); await app.write('BCDFGHJK');
    if (given.answers) { await app.check('project', 'alpha'); await app.click('Permitir acceso'); }
    assert.equal(app.heading(), 'Este código ya no sirve');
    assert.doesNotMatch(app.text(), /abrió esta página/);
    assert.equal(app.addresses.at(-1), '/app/device');
    await app.click('Escribir otro código');
    assert.equal(app.named('user_code').value, '');
  }
});

test('with another account in the session the code still waits: the page goes back to it and sends nothing by itself', async () => {
  const cases = {
    'after an answer that was not admitted': [{ me: ['lucia', 'lucia', 'marta'], request: [asked, refusal(404, 'not_found')], answers: [refusal(403, 'forbidden')] }, 1],
    'between the code and the request': [{ me: ['lucia', 'marta'], request: [refusal(404, 'not_found')] }, 0],
    'between the two reads': [{ me: ['lucia', 'lucia', 'marta'], request: [refusal(404, 'not_found')] }, 1],
  };
  for (const [when, [given, reads]] of Object.entries(cases)) {
    const app = await device({ route: '?user_code=BCDF-GHJK', ...given }); await app.submit('user_code');
    if (given.answers) { await app.check('project', 'alpha'); await app.click('Permitir acceso'); }
    assert.equal(app.heading(), 'Conectar un equipo sin navegador', when);
    assert.equal(app.named('user_code').value, 'BCDF-GHJK');
    assert.match(app.text(), /Le darás acceso con tu cuenta: marta.*Ahora estás con otra cuenta/);
    assert.doesNotMatch(app.text(), /ya no sirve|ya se ha respondido|Proyecto Alfa/);
    assert.deepEqual(app.addresses, [], 'the code stays in the address');
    assert.deepEqual([app.codes().length, app.calls.filter(c => c.path === page).length], [1, reads], 'the new account asks for nothing');
    await app.click('Continuar');
    assert.equal(app.codes().length, 2);
    assert.equal(app.calls.filter(c => c.path === verify).at(-1).options.headers['X-CSRF-Token'], 'csrf-marta');
  }
});

test('with the same account in a new session the consent stays, and a code that is over is still told', async () => {
  const app = await device({ me: ['lucia'], request: [asked, asked, refusal(404, 'not_found')], answers: [refusal(403, 'forbidden')] });
  await app.write('BCDFGHJK'); await app.check('project', 'alpha'); await app.click('Permitir acceso');
  assert.match(app.heading(), /dice ser Kairos Mem/);
  await app.click('Permitir acceso');
  assert.equal(app.heading(), 'Este código ya no sirve');
});

test('a server that does not answer keeps the code and may be asked again', async () => {
  const app = await device({ found: [refusal(503, 'temporarily_unavailable'), { request_id: asked.id }] });
  await app.write('BCDFGHJK');
  assert.match(app.text(), /no está disponible/);
  await app.click('Continuar');
  assert.match(app.heading(), /dice ser Kairos Mem/);
  let down = true;
  const closed = await portal({ pathname: '/app/device', route: '?user_code=BCDF-GHJK', handler: path => path === '/v1/auth/me' && down ? refusal(503, 'temporarily_unavailable')() : undefined });
  down = false; await closed.click('Volver a intentar');
  assert.equal(closed.named('user_code').value, 'BCDF-GHJK');
});

test('the consent of a device is not shown at the address of the applications: there is no code there to compare', async () => {
  const app = await device({ pathname: '/app/connect', route: '?request=' + asked.id });
  assert.equal(app.has('Permitir acceso') || app.has('Rechazar'), false);
  assert.match(app.text(), /código/);
  assert.equal(app.find(n => n.tagName === 'a').href, '/app/device');
});

test('neither the code nor the request is kept in the browser or written to its console', async () => {
  const app = await device({ route: '?user_code=BCDF-GHJK' });
  await app.submit('user_code'); await app.check('project', 'alpha'); await app.click('Permitir acceso');
  assert.deepEqual([app.kept, app.written], [[], []]);
});

test('both servers give the portal at the address of the device', async () => {
  const read = name => readFile(new URL('../' + name, import.meta.url), 'utf8');
  assert.match(await read('nginx.conf'), /location = \/app\/device \{ expires -1; try_files \/portal\.html =404; \}/);
  assert.match(await read('vite.config.ts'), /'\/app\/device'/);
});
