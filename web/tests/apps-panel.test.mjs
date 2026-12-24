import { test } from 'node:test';
import assert from 'node:assert/strict';
import { portal, session, admin } from './portal-fixture.mjs';

const user = { ...session, actions: [...session.actions, 'apps.manage'] };
const app = { id: 'k1', name: 'Ejemplo', prefix: 'mpo_AAAAAA', kind: 'oauth', client_id: 'mcp_synthetic', client_name: 'Ejemplo', owner: { id: 'ana-id', username: 'Ana' }, project_ids: ['alpha', 'beta'],
  scopes: ['read'], created_at: '2026-01-10T12:30Z', expires_at: '2999-05-04T12:30Z', last_used_at: null, revoked_at: null };
const account = (items, { capabilities = user, handler } = {}) => portal({ route: '?view=account', scopes: ['read'], capabilities,
  handler: (path, body, options) => handler?.(path, body, options) ?? (path === '/v1/keys' ? { items } : undefined) });
const rows = view => view.mount.querySelectorAll('.app-row');
/** As a person reads it: the fake document puts a space between elements. */
const read = node => node.textContent.replace(/\s+/g, ' ').replace(/ (?=[.,])/g, '');

test('a connected application shows its program, type, projects, permissions and dates', async () => {
  const view = await account([app]);
  const [row] = rows(view);
  assert.equal(row.querySelector('h3').textContent, 'Ejemplo');
  for (const text of ['Aplicación', 'Nombre que dice la aplicación, sin verificar.', 'alpha, beta', 'Lectura', 'Creación', '2026', 'Caducidad', '2999', 'Último uso', 'Sin uso registrado', 'Empieza por', 'mpo_AAAAAA', 'Activa'])
    assert.ok(read(row).includes(text), text);
  assert.ok(!row.textContent.includes('mcp_synthetic'), 'what says nothing to a person is not shown');
  assert.match(view.mount.textContent, /Quien administra un proyecto no ve los de los demás miembros/);
});

test('each type says what is known of it, and none says that it is verified', async () => {
  const cases = [
    [{ client_id: 'kairos-mem', client_name: 'Kairos Mem' }, /Dice ser la aplicación de Kairos\. Cualquier programa puede presentarse así, en tu equipo o en otro\./],
    [{ client_id: 'https://app.example.com/client.json' }, /Identificada por su dominio: app\.example\.com\. El nombre lo dice la aplicación\./],
    [{ client_id: 'http://app.example.com/client.json' }, /sin verificar/],
    [{ client_name: null, name: 'mcp_synthetic' }, /Aplicación sin nombre/],
    [{ kind: 'ci', client_id: null, client_name: null, name: 'nightly' }, /nightly.*Token para una automatización/],
    [{ kind: 'legacy', client_id: null, client_name: null, name: 'old', expires_at: null }, /old.*Clave heredada.*Sin caducidad/],
    [{ kind: 'service', client_id: null, client_name: null, name: 'probe' }, /probe.*Clave de un servicio de Kairos/],
    [{ kind: 'new-one', client_id: null, client_name: null, name: 'later' }, /later.*Otro tipo de credencial/],
  ];
  const view = await account(cases.map(([change], index) => ({ ...app, id: 'k' + index, ...change })));
  rows(view).forEach((row, index) => { assert.match(read(row), cases[index][1]); assert.doesNotMatch(row.textContent, /(?<!sin )verificad/i); });
  assert.equal(rows(view).length, cases.length);
});

test('two machines with the same program are told apart by how their tokens start, also when one is revoked', async () => {
  const mem = { ...app, client_id: 'kairos-mem', client_name: 'Kairos Mem' };
  const view = await account([{ ...mem, prefix: 'mpo_AAAAAA' }, { ...mem, id: 'k2', prefix: 'mpo_BBBBBB' }, { ...mem, id: 'k3', prefix: undefined }]);
  const starts = rows(view).map(row => { const at = row.querySelectorAll('dt').findIndex(dt => dt.textContent === 'Empieza por'); return row.querySelectorAll('dd')[at]?.textContent; });
  assert.deepEqual(starts, ['mpo_AAAAAA', 'mpo_BBBBBB', undefined]);
  const asked = [];
  for (const row of rows(view)) {
    row.querySelector('button').dispatchEvent(new Event('click'));
    const dialog = view.body.querySelector('dialog');
    asked.push(read(dialog));
    dialog.remove();
  }
  assert.match(asked[0], /« ?Kairos Mem ?» ?\(empieza por mpo_AAAAAA ?\) perderá el acceso en su próxima petición\./);
  assert.match(asked[1], /mpo_BBBBBB/);
  assert.match(asked[2], /« ?Kairos Mem ?» perderá el acceso en su próxima petición\./);
});

test('the permissions are the name of the level, or one by one when they are none', async () => {
  const levels = [[['read'], 'Lectura'], [['write', 'publish', 'validate'], 'Escritura'], [['write', 'read', 'publish', 'validate'], 'Lectura y escritura'],
    [['read', 'write'], 'Consultar, Capturar memoria'], [['read', 'admin'], 'Consultar, Administrar'], [['later'], 'later']];
  const view = await account(levels.map(([scopes], index) => ({ ...app, id: 'k' + index, scopes })));
  assert.deepEqual(rows(view).map(row => { const all = row.querySelectorAll('dt'); const at = all.findIndex(dt => dt.textContent === 'Permisos'); return row.querySelectorAll('dd')[at].textContent; }), levels.map(([, name]) => name));
});

test('only what is mine and still there: not of others, even for the global administrator, nor what was revoked', async () => {
  const others = [{ ...app, id: 'k2', owner: { id: 'bea-id', username: 'Bea' }, client_name: 'De Bea' }, { ...app, id: 'k3', owner: undefined, client_name: 'De quien sea' }, { ...app, id: 'k4', revoked_at: '2026-01-11T12:30Z', client_name: 'Terminada' }];
  const view = await account([app, ...others], { capabilities: { ...admin, actions: [...admin.actions, 'apps.manage'] } });
  assert.equal(rows(view).length, 1);
  assert.doesNotMatch(view.mount.textContent, /De Bea|De quien sea|Terminada/);
  assert.match((await account(others)).mount.textContent, /Ninguna aplicación usa tu cuenta\./);
});

test('an expired one is said, and a server that does not know the list is not asked for it', async () => {
  const [row] = rows(await account([{ ...app, expires_at: '2020-01-01T00:00Z' }]));
  assert.match(row.textContent, /Caducada/);
  const old = await account([app], { capabilities: session });
  assert.equal(old.calls.some(call => call.path === '/v1/keys'), false);
  assert.doesNotMatch(old.mount.textContent, /Aplicaciones conectadas/);
});

test('what an application or a project is called is text, isolated from the rest', async () => {
  const hostile = '\u202E<img src=x onerror=alert(1)>';
  const view = await account([{ ...app, client_name: hostile, project_ids: [hostile], prefix: hostile }]);
  const [row] = rows(view);
  assert.equal(row.querySelector('img') ?? undefined, undefined);
  assert.deepEqual(row.querySelectorAll('bdi').map(node => node.textContent), [hostile, hostile, hostile]);
  await view.click('Revocar');
  const dialog = view.body.querySelector('dialog');
  assert.deepEqual(dialog.querySelectorAll('bdi').map(node => node.textContent), [hostile, hostile]);
  assert.equal(dialog.querySelector('img') ?? undefined, undefined);
});

test('nothing is revoked without the confirmation; after it the row goes and the focus is on what happened', async () => {
  let gone = false;
  const view = await account([], { handler: (path, _body, options) => {
    if (path === '/v1/keys/k1' && options.method === 'DELETE') { gone = true; return { id: 'k1', revoked: true }; }
    if (path === '/v1/keys') return { items: gone ? [] : [app] };
  } });
  const deletes = () => view.calls.filter(call => call.options.method === 'DELETE').length;
  await view.click('Revocar');
  assert.equal(deletes(), 0);
  await view.click('Cerrar');
  assert.equal(deletes(), 0);
  await view.click('Revocar'); await view.click('Confirmar');
  assert.equal(deletes(), 1);
  assert.equal(rows(view).length, 0);
  assert.equal(view.document.activeElement.textContent, 'Acceso revocado.');
});

test('a failed revocation is said with the focus on it, the row stays and can be tried again', async () => {
  const view = await account([app], { handler: (path, _body, options) => options.method === 'DELETE' ? Response.json({ error: { code: 'service_unavailable' } }, { status: 503 }) : undefined });
  await view.click('Revocar'); await view.click('Confirmar');
  assert.equal(rows(view).length, 1);
  assert.match(view.document.activeElement.textContent, /no está disponible/);
  assert.equal(rows(view)[0].querySelectorAll('button').at(-1).disabled, false);
});
