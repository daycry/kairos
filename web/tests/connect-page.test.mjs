// T-65 (CA-32, CA-34; rules R4, R7 and R8 of DC-06): the page where a user answers an application, `/app/connect?request=<id>`.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { all } from './boundary-dom.mjs';
import { portal } from './portal-fixture.mjs';

const id = 'synthetic-request-0001';
const page = '/v1/oauth/requests/' + id;
const back = 'http://127.0.0.1:53682/callback';
const asked = {
  id, flow: 'code', client: { name: 'Kairos Mem', kind: 'first_party', host: null }, redirect_uri: back, level: 'read_write',
  projects: [{ id: 'alpha', title: 'Proyecto Alfa', levels: ['read', 'write', 'read_write'] }, { id: 'beta', title: 'Beta', levels: ['read'] }, { id: 'gamma', title: 'gamma', levels: ['read', 'write', 'read_write'] }],
  ttl_days: [90, 180, 365], default_ttl_days: 90, account: 'lucia', expires_at: '2026-01-01T00:10:00Z',
};
const approved = { status: 'approved', redirect_to: back + '?code=synthetic-code&state=s&iss=https%3A%2F%2Fkairos.example.com' };
const denied = { status: 'denied', redirect_to: back + '?error=access_denied&state=s&iss=https%3A%2F%2Fkairos.example.com' };
const refusal = (status, code, headers) => () => Response.json({ error: { code, message: 'x' } }, { status, headers });

/** The page with a session. `answers` are the ones of the decision, in order (the last one repeats). Any answer may be a function; the one of `request` gets how many times it was read before. */
async function connect({ request = asked, answers = [approved], ...given } = {}) {
  const visited = [];
  let reads = 0, sent = 0;
  const app = await portal({ username: 'lucia', pathname: '/app/connect', route: '?request=' + id, visited, ...given, handler: path => {
    if (path === page) return typeof request === 'function' ? request(reads++) : request;
    if (path === page + '/decision') { const next = answers[Math.min(sent++, answers.length - 1)]; return typeof next === 'function' ? next() : next; }
    return undefined;
  } });
  return {
    ...app, visited, text: () => app.mount.textContent,
    offered: () => app.boxes().map(box => box.value), chosen: () => app.boxes().filter(box => box.checked).map(box => box.value),
    choose: async (name, value) => { const input = app.named(name); input.value = value; input.dispatchEvent(new Event('change')); },
    decisions: () => app.calls.filter(c => c.path === page + '/decision').map(c => c.body),
    has: label => !!all(app.mount).find(n => n.tagName === 'button' && n.textContent === label),
    status: () => app.find(n => n.attributes?.role === 'status')?.textContent,
    heading: () => app.find(n => n.tagName === 'h2').textContent,
    notice: () => app.find(n => n.className === 'connect-notice'),
    group: () => app.find(n => n.tagName === 'fieldset'),
  };
}
/** The text of a node as a person reads it: the DOM of the tests puts a space between two elements. */
const read = node => node.textContent.replace(/\s+/g, ' ').replace(/ ([.)])/g, '$1').replace(/\( /g, '(');
/** `GET /v1/auth/me` of an account. */
const session = username => ({ actor: { id: username + '-id', username, scopes: ['read'], project_ids: ['alpha'] }, csrf_token: 'csrf-' + username });
/** The page in a browser whose account changes: `me` and `account` give, for each read (from 0), who has the session. */
async function shared({ me, account = me, request = asked, answers = [approved] }) {
  let sessions = 0, requests = 0, sent = 0;
  const visited = [];
  const app = await portal({ pathname: '/app/connect', route: '?request=' + id, visited, handler: path => {
    if (path === '/v1/auth/me') { const who = me(sessions++); return typeof who === 'string' ? session(who) : who; }
    if (path === page) { const who = account(requests++); return typeof who === 'string' ? { ...request, account: who } : who; }
    if (path === page + '/decision') { const next = answers[Math.min(sent++, answers.length - 1)]; return typeof next === 'function' ? next() : next; }
    return undefined;
  } });
  return { ...app, visited, text: () => read(app.mount), account: () => app.find(n => n.tagName === 'dd' && n.children[0]?.tagName === 'bdi' && !n.children[1])?.textContent,
    notice: () => app.find(n => n.className === 'connect-notice'), chosen: () => app.boxes().filter(box => box.checked).map(box => box.value),
    decisions: () => app.calls.filter(c => c.path === page + '/decision'), reads: () => [sessions, requests] };
}

test('it opens with the level the application asks for, no project and 90 days, and says for whom and where it goes back', async () => {
  const app = await connect();
  assert.equal(app.named('level').value, 'read_write');
  assert.equal(app.named('ttl').value, '90');
  assert.deepEqual(app.named('ttl').children.map(o => [o.value, o.textContent]), [['90', '90 días'], ['180', '180 días'], ['365', '365 días']]);
  assert.deepEqual(app.chosen(), []);
  assert.match(app.text(), /lucia/);
  assert.match(app.text(), /127\.0\.0\.1:53682/);
  assert.ok(app.text().includes(back));
  assert.match(app.text(), /Permite el acceso solo si acabas de iniciar tú esta conexión/);
  assert.equal(app.document.title, 'Conectar una aplicación · Kairos');
  assert.equal(app.document.activeElement.tagName, 'h2', 'the focus is on what is asked, not on a button that answers it');
  assert.deepEqual(app.visited, []);
});

test('only the projects that admit the level are offered, and a change of level unticks the others', async () => {
  const app = await connect({ request: { ...asked, level: 'read' } });
  assert.deepEqual(app.offered(), ['alpha', 'beta', 'gamma']);
  assert.match(read(app.mount), /Proyecto Alfa \(alpha\)/);
  await app.check('project', 'alpha'); await app.check('project', 'beta');
  await app.choose('level', 'write');
  assert.deepEqual([app.offered(), app.chosen()], [['alpha', 'gamma'], ['alpha']]);
  assert.match(app.status(), /1 proyecto/);
  await app.choose('level', 'read');
  assert.deepEqual([app.offered(), app.chosen()], [['alpha', 'beta', 'gamma'], ['alpha']], 'what was unticked does not come back ticked');
});

test('it sends exactly what was chosen, once, and goes back to the application', async () => {
  const app = await connect();
  await app.check('project', 'gamma'); await app.choose('level', 'write'); await app.choose('ttl', '180');
  await app.click('Permitir acceso');
  assert.deepEqual(app.decisions(), [{ approve: true, project_ids: ['gamma'], level: 'write', ttl_days: 180 }]);
  assert.equal(app.calls.find(c => c.path.endsWith('/decision')).options.headers['X-CSRF-Token'], 'csrf');
  assert.deepEqual(app.visited, [approved.redirect_to]);
  assert.match(app.text(), /Acceso permitido/);
  assert.equal(app.text().includes('synthetic-code'), false);
  assert.equal(app.has('Permitir acceso') || app.has('Rechazar'), false);
});

test('a refusal without an address to go back to is only a refusal', async () => {
  const app = await connect({ answers: [{ status: 'denied', redirect_to: null }] });
  await app.click('Rechazar');
  assert.match(app.text(), /Acceso rechazado.*La aplicación no ha recibido ningún acceso. Ya puedes cerrar esta página/s);
  assert.deepEqual(app.visited, []);
});

test('without a project nothing is approved, and it can always be refused', async () => {
  const app = await connect({ answers: [denied] });
  await app.click('Permitir acceso');
  assert.deepEqual(app.decisions(), []);
  assert.match(read(app.group()), /Elige al menos un proyecto/);
  assert.equal(app.group().getAttribute('aria-invalid'), 'true');
  assert.equal(app.find(n => n.id === app.group().getAttribute('aria-describedby')).textContent, 'Elige al menos un proyecto.');
  assert.equal(app.document.activeElement, app.group(), 'the focus is on what is wrong');
  await app.check('project', 'alpha');
  assert.equal(app.group().getAttribute('aria-invalid'), undefined);
  assert.doesNotMatch(app.text(), /Elige al menos un proyecto/);
  await app.click('Rechazar');
  assert.deepEqual(app.decisions(), [{ approve: false }]);
  assert.deepEqual(app.visited, [denied.redirect_to]);
  assert.match(app.text(), /Acceso rechazado/);
});

test('more projects than an application may have are not sent', async () => {
  const projects = Array.from({ length: 101 }, (_, i) => ({ id: 'p' + i, title: 'p' + i, levels: ['read_write'] }));
  const app = await connect({ request: { ...asked, projects } });
  for (const box of app.boxes()) box.click();
  await app.click('Permitir acceso');
  assert.deepEqual(app.decisions(), []);
  assert.match(read(app.group()), /como máximo 100/);
  assert.equal(app.group().getAttribute('aria-invalid'), 'true');
});

test('without projects it says what to do and only offers to refuse', async () => {
  const none = await connect({ request: { ...asked, projects: [] }, answers: [denied] });
  assert.match(none.text(), /No tienes ningún proyecto/);
  assert.equal(none.has('Permitir acceso'), false);
  await none.click('Rechazar');
  assert.deepEqual(none.visited, [denied.redirect_to]);
  const other = await connect({ request: { ...asked, projects: [asked.projects[1]] } });
  assert.match(other.text(), /Ninguno de tus proyectos admite este nivel/);
  await other.choose('level', 'read');
  assert.deepEqual(other.offered(), ['beta']);
});

test('who asks is told in words: ours, one that registered itself or one of a domain', async () => {
  const shown = async client => { const app = await connect({ request: { ...asked, client } }); return { heading: app.find(n => n.tagName === 'h2').textContent, text: app.text() }; };
  const own = await shown(asked.client);
  assert.equal(own.heading, 'Kairos Mem pide acceso a tu memoria');
  assert.match(own.text, /Aplicación de Kairos/);
  assert.match(own.text, /Cualquier programa de tu equipo puede presentarse así/);
  assert.doesNotMatch(own.text, /verificada/i, 'its identifier is public: it is not presented as verified (R7)');
  const impostor = await shown({ name: 'Kairos Mem', kind: 'dcr', host: null });
  assert.equal(impostor.heading, 'Una aplicación sin verificar pide acceso a tu memoria');
  assert.match(impostor.text, /Nombre que dice la aplicación, sin verificar/);
  assert.doesNotMatch(impostor.text, /Aplicación de Kairos/);
  const domain = await shown({ name: 'Kairos Mem', kind: 'cimd', host: 'app.example.com' });
  assert.equal(domain.heading, 'Una aplicación de app.example.com pide acceso a tu memoria');
  assert.match(domain.text, /Identificada por su dominio: app\.example\.com/);
  const newer = await shown({ name: 'Kairos Mem', kind: 'something_new', host: null });
  assert.equal(newer.heading, impostor.heading, 'a kind this page does not know is not trusted');
  assert.match((await shown({ name: null, kind: 'dcr', host: null })).text, /Aplicación sin nombre/);
});

test('what the application and other people write is only text', async () => {
  const evil = '<img src=x onerror=alert(1)>';
  const app = await connect({ request: { ...asked, client: { name: evil, kind: 'dcr', host: null }, projects: [{ id: 'alpha', title: evil, levels: ['read_write'] }] } });
  assert.equal(app.text().split(evil).length, 3);
  assert.equal(app.find(n => n.tagName === 'img' && n.src === 'x'), undefined);
});

test('the direction of what other people write ends with it', async () => {
  const turned = 'Notas \u202e)enim(';
  const app = await connect({ request: { ...asked, client: { name: turned, kind: 'dcr', host: null }, projects: [{ id: 'alpha', title: turned, levels: ['read_write'] }, asked.projects[2]] } });
  const alone = all(app.mount).filter(n => n.textContent === turned && !n.children.length);
  assert.deepEqual(alone.map(n => [n.tagName, n.className]), [['bdi', 'connect-name'], ['bdi', '']]);
  const [first, second] = app.boxes().map(box => all(box.parent).filter(n => n.tagName === 'bdi').map(n => n.textContent));
  assert.deepEqual([first, second], [[turned, 'alpha'], ['gamma']]);
  assert.equal(all(app.mount).filter(n => n.text.includes('\u202e')).length, 2, 'nowhere else');
});

test('it says what is asked for and until when', async () => {
  const facts = async request => { const app = await connect({ request: { ...asked, ...request } }); const list = app.find(n => n.tagName === 'dl').children; return Object.fromEntries(list.filter((_, at) => at % 2 === 0).map((name, at) => [name.textContent, list[at * 2 + 1].textContent])); };
  const when = value => new Intl.DateTimeFormat('es', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value));
  for (const [level, words] of [['read', 'Lectura'], ['write', 'Escritura'], ['read_write', 'Lectura y escritura']]) assert.equal((await facts({ level }))['Pide'], words);
  for (const expires_at of [asked.expires_at, '2026-05-06T07:08:09Z']) assert.equal((await facts({ expires_at }))['Responde antes de'], when(expires_at));
  assert.equal((await facts({}))['Tu cuenta'], 'lucia');
});

test('neither the request nor the answer is kept in the browser or written to its console', async () => {
  for (const [answer, button] of [[approved, 'Permitir acceso'], [denied, 'Rechazar'], [refusal(422, 'invalid_request'), 'Permitir acceso'], [refusal(403, 'forbidden'), 'Permitir acceso'], [{ status: 'approved', redirect_to: 'https://evil.example/?code=x' }, 'Permitir acceso']]) {
    const app = await connect({ answers: [answer] });
    await app.check('project', 'alpha'); await app.click(button);
    assert.equal(app.decisions().length, 1);
    assert.deepEqual([app.kept, app.written, app.addresses], [[], [], []]);
  }
});

test('two clicks send one decision', async () => {
  let release;
  const app = await connect({ answers: [() => new Promise(resolve => { release = () => resolve(approved); })] });
  await app.check('project', 'alpha');
  await app.click('Permitir acceso');
  assert.ok(app.named('level').disabled && app.boxes().every(box => box.disabled), 'what was sent cannot change meanwhile');
  await app.click('Permitir acceso'); await app.click('Rechazar');
  assert.equal(app.decisions().length, 1);
  release(); await new Promise(resolve => setTimeout(resolve, 20));
  assert.deepEqual([app.decisions().length, app.visited], [1, [approved.redirect_to]]);
});

test('without a session it asks to enter and comes back to the same request', async () => {
  const visited = [];
  const app = await portal({ loggedIn: false, pathname: '/app/connect', route: '?request=' + id, visited, handler: path => path === '/v1/auth/google/start' ? { authorize_url: 'https://accounts.google.com/o/oauth2/v2/auth?state=fixture' } : undefined });
  assert.match(app.mount.textContent, /Una aplicación quiere conectarse a Kairos/);
  assert.equal(app.calls.some(c => c.path === page), false);
  await app.click('Entrar con Google');
  assert.equal(app.calls.find(c => c.path === '/v1/auth/google/start').body.return_to, '/app/connect?request=' + id);
  assert.equal(visited.length, 1);
});

test('a session that ends meanwhile asks to enter again, for the same request', async () => {
  const app = await connect({ answers: [refusal(401, 'unauthorized')] });
  await app.check('project', 'alpha'); await app.click('Permitir acceso');
  assert.ok(app.has('Entrar con Google'));
  assert.deepEqual(app.visited, []);
});

test('a request that is gone says to start again from the program, before or after deciding', async () => {
  for (const given of [{ request: refusal(404, 'not_found') }, { answers: [refusal(404, 'not_found')] }]) {
    const app = await connect(given);
    if (given.answers) { await app.check('project', 'alpha'); await app.click('Permitir acceso'); }
    assert.match(app.text(), /Esta petición ya no sirve/);
    assert.match(app.text(), /vuelve a conectar desde el programa/);
    assert.equal(app.has('Permitir acceso') || app.has('Rechazar'), false);
    assert.deepEqual(app.visited, []);
  }
});

test('an address without a request asks nothing to the server', async () => {
  for (const route of ['', '?request=', '?request=../../auth/me', '?request=' + 'a'.repeat(101)]) {
    const app = await connect({ route });
    assert.match(app.text(), /Esta petición ya no sirve/);
    assert.deepEqual(app.calls, []);
  }
});

for (const [status, code, message] of [[422, 'invalid_request', /no ha aceptado/], [503, 'temporarily_unavailable', /no está disponible/], [429, 'rate_limited', /límite de peticiones.*Vuelve a intentarlo en/]])
  test('a decision that fails keeps what was chosen and may be sent again: ' + status, async () => {
    const app = await connect({ answers: [refusal(status, code, { 'Retry-After': '1' }), approved] });
    await app.check('project', 'gamma'); await app.choose('ttl', '365');
    await app.click('Permitir acceso');
    assert.match(app.status(), message);
    assert.deepEqual([app.chosen(), app.named('ttl').value, app.named('ttl').disabled], [['gamma'], '365', false]);
    assert.equal(app.document.activeElement.textContent, 'Permitir acceso', 'the focus goes back to the button that sent it');
    assert.ok(app.find(n => n.attributes?.role === 'status' && n.textContent).scrolled, 'and the message is in view');
    if (status === 429) await new Promise(resolve => setTimeout(resolve, 1100));
    await app.click('Permitir acceso');
    assert.deepEqual(app.visited, [approved.redirect_to]);
  });

test('a lost answer may be sent again', async () => {
  const app = await connect({ answers: [() => { throw new TypeError('network'); }, approved] });
  await app.check('project', 'alpha'); await app.click('Permitir acceso');
  assert.match(app.status(), /No se pudo confirmar/);
  await app.click('Permitir acceso');
  assert.deepEqual(app.visited, [approved.redirect_to]);
});

test('a 403 reads the session and the request again and keeps what is still possible', async () => {
  // Another tab renews the CSRF token of the session, or somebody took a permission away: the request still waits in both cases.
  const less = { ...asked, projects: [{ ...asked.projects[0], levels: ['read'] }, asked.projects[2]] };
  const app = await connect({ request: reads => reads ? less : asked, answers: [refusal(403, 'forbidden'), approved] });
  await app.check('project', 'alpha'); await app.check('project', 'gamma'); await app.choose('ttl', '180');
  await app.click('Permitir acceso');
  assert.equal(app.calls.filter(c => c.path === '/v1/auth/me').length, 2);
  assert.match(app.status(), /Revisa los proyectos y vuelve a responder/);
  assert.deepEqual([app.document.activeElement, app.document.activeElement.parent.children[1]], [app.notice(), app.notice()], 'after the title, and with the focus');
  assert.deepEqual([app.offered(), app.chosen(), app.named('ttl').value], [['gamma'], ['gamma'], '180']);
  assert.deepEqual(app.visited, []);
  await app.click('Permitir acceso');
  assert.deepEqual(app.decisions().at(-1), { approve: true, project_ids: ['gamma'], level: 'read_write', ttl_days: 180 });
});

test('with another account nothing of what was chosen stays, and the page says whose it is now', async () => {
  const app = await shared({ me: reads => reads ? 'marta' : 'lucia', request: { ...asked, level: 'read' }, answers: [refusal(403, 'forbidden'), approved] });
  await app.check('project', 'alpha');
  for (const [name, value] of [['level', 'write'], ['ttl', '365']]) { const input = app.named(name); input.value = value; input.dispatchEvent(new Event('change')); }
  await app.click('Permitir acceso');
  assert.deepEqual([app.account(), app.chosen(), app.named('level').value, app.named('ttl').value], ['marta', [], 'read', '90']);
  assert.equal(read(app.notice()), 'Ahora estás con la cuenta marta. Revisa la petición antes de responder.');
  assert.equal(app.notice().children[1].tagName, 'bdi');
  assert.equal(app.document.activeElement, app.notice());
  await app.click('Permitir acceso');
  assert.equal(app.decisions().length, 1, 'another press does not approve with an account nobody chose for this');
  await app.check('project', 'gamma'); await app.click('Permitir acceso');
  assert.deepEqual(app.decisions()[1].body, { approve: true, project_ids: ['gamma'], level: 'read', ttl_days: 90 });
  assert.equal(app.decisions()[1].options.headers['X-CSRF-Token'], 'csrf-marta');
});

test('an account that changes while the page cannot be read is told as well', async () => {
  const app = await shared({ me: reads => reads ? 'marta' : 'lucia', account: reads => ['lucia', refusal(503, 'temporarily_unavailable')(), 'marta'][reads], answers: [refusal(403, 'forbidden')] });
  await app.check('project', 'alpha'); await app.click('Permitir acceso');
  await app.click('Volver a intentar');
  assert.match(read(app.notice()), /Ahora estás con la cuenta marta/);
  assert.deepEqual(app.chosen(), []);
});

test('a request read with another account than the session is never shown: both are read again', async () => {
  const app = await shared({ me: reads => reads ? 'marta' : 'lucia', account: () => 'marta' });
  assert.deepEqual([app.reads(), app.account(), app.notice()], [[2, 2], 'marta', undefined]);
  await app.check('project', 'alpha'); await app.click('Permitir acceso');
  assert.equal(app.decisions()[0].options.headers['X-CSRF-Token'], 'csrf-marta');
});

test('an account that never settles is not asked for ever, and nothing of it is shown', async () => {
  const app = await shared({ me: () => 'lucia', account: () => 'marta' });
  assert.deepEqual(app.reads(), [3, 3]);
  assert.match(app.text(), /No se puede mostrar la petición.*La cuenta ha cambiado mientras se leía la petición. Vuelve a intentarlo./);
  assert.doesNotMatch(app.text(), /lucia|marta|Permitir acceso/);
});

test('of two reads at once only the last one counts, whatever the order of their answers', async () => {
  const waiting = [];
  const app = await shared({ me: reads => reads ? new Promise(resolve => waiting.push(who => resolve(session(who)))) : refusal(503, 'temporarily_unavailable')(), account: () => 'marta' });
  const retry = await app.click('Volver a intentar');
  assert.equal(retry.disabled, true, 'a person cannot start another one');
  await app.click('Volver a intentar');
  waiting[1]('marta'); await new Promise(resolve => setTimeout(resolve, 20));
  waiting[0]('lucia'); await new Promise(resolve => setTimeout(resolve, 20));
  assert.deepEqual([app.account(), app.reads()], ['marta', [3, 1]]);
  await app.check('project', 'alpha'); await app.click('Permitir acceso');
  assert.equal(app.decisions()[0].options.headers['X-CSRF-Token'], 'csrf-marta', 'the token is the one of the account that is shown');
});

test('a request that arrives after the one of a newer read is not shown', async () => {
  const waiting = [];
  const app = await shared({ me: reads => [refusal(503, 'temporarily_unavailable')(), 'lucia', 'marta'][reads], account: () => new Promise(resolve => waiting.push(who => resolve({ ...asked, account: who }))) });
  await app.click('Volver a intentar'); await app.click('Volver a intentar');
  waiting[1]('marta'); await new Promise(resolve => setTimeout(resolve, 20));
  waiting[0]('lucia'); await new Promise(resolve => setTimeout(resolve, 20));
  assert.deepEqual([app.account(), app.notice()], ['marta', undefined]);
});

test('a read that fails after a newer one says nothing', async () => {
  const waiting = [];
  const app = await shared({ me: reads => reads ? new Promise(resolve => waiting.push(resolve)) : refusal(503, 'temporarily_unavailable')(), account: () => 'marta' });
  await app.click('Volver a intentar'); await app.click('Volver a intentar');
  waiting[1](session('marta')); await new Promise(resolve => setTimeout(resolve, 20));
  waiting[0](refusal(401, 'unauthorized')()); await new Promise(resolve => setTimeout(resolve, 20));
  assert.equal(app.account(), 'marta');
});

test('a request that cannot be read now can be asked for again', async () => {
  for (const [status, code] of [[503, 'temporarily_unavailable'], [403, 'forbidden']]) {
    const app = await connect({ request: reads => reads ? asked : refusal(status, code)() });
    assert.equal(app.has('Permitir acceso'), false);
    await app.click('Volver a intentar');
    assert.ok(app.has('Permitir acceso'));
  }
});

const badAddresses = ['javascript:alert(1)//', 'JavaScript:alert(1)', 'java\nscript:alert(1)', ' javascript:alert(1)', 'data:text/html,x', 'vbscript:x', 'blob:https://kairos.example.com/x', 'file:///etc/passwd', 'about:blank',
  'view-source:https://x.example.com', 'http://app.example.com/callback', 'http://127.0.0.1.evil.example/callback', 'https://user@app.example.com/callback', '//evil.example', '/app', '', 7];

test('an address that is not one of an application is not opened, nor can it be approved', async () => {
  for (const redirect_uri of badAddresses) {
    const app = await connect({ request: { ...asked, redirect_uri }, answers: [{ status: 'approved', redirect_to: redirect_uri + '?code=x' }] });
    assert.match(app.text(), /dirección de vuelta/, String(redirect_uri));
    assert.equal(app.has('Permitir acceso'), false, String(redirect_uri));
    assert.deepEqual([app.visited, app.decisions()], [[], []]);
  }
});

test('the answer only goes to the address that was shown', async () => {
  for (const redirect_to of [...badAddresses, 'https://evil.example/callback?code=x', 'http://127.0.0.1:1/callback?code=x', back + '.evil?code=x', back, undefined, null]) {
    const app = await connect({ answers: [{ status: 'approved', redirect_to }] });
    await app.check('project', 'alpha'); await app.click('Permitir acceso');
    assert.deepEqual(app.visited, [], String(redirect_to));
    assert.match(app.text(), /no la ha abierto/, String(redirect_to));
  }
});

test('it goes back to the loopback, to a site and to the scheme of an application', async () => {
  for (const redirect_uri of [back, 'http://[::1]:5/callback', 'http://localhost:5/callback?a=b', 'https://app.example.com/callback', 'com.example.app:/callback', 'example-app://callback']) {
    const redirect_to = redirect_uri + (redirect_uri.includes('?') ? '&' : '?') + 'code=x&state=s';
    const app = await connect({ request: { ...asked, redirect_uri }, answers: [{ status: 'approved', redirect_to }] });
    await app.check('project', 'alpha'); await app.click('Permitir acceso');
    assert.deepEqual(app.visited, [redirect_to]);
  }
});

test('an application that waits elsewhere (device flow) gets its answer there: the page shows the result', async () => {
  const waiting = { ...asked, flow: 'device', redirect_uri: null };
  for (const [button, status, message] of [['Permitir acceso', 'approved', /Acceso permitido.*Vuelve al programa/s], ['Rechazar', 'denied', /Acceso rechazado.*cerrar esta página/s]]) {
    const app = await connect({ request: waiting, answers: [{ status, redirect_to: null }] });
    assert.doesNotMatch(app.text(), /Dirección de vuelta/);
    await app.check('project', 'alpha'); await app.click(button);
    assert.match(app.text(), message);
    assert.deepEqual(app.visited, []);
  }
});

test('both servers give the portal at the address of the consent', async () => {
  const read = name => readFile(new URL('../' + name, import.meta.url), 'utf8');
  assert.match(await read('nginx.conf'), /location = \/app\/connect \{ expires -1; try_files \/portal\.html =404; \}/);
  assert.match(await read('vite.config.ts'), /'\/app\/connect'/);
});
