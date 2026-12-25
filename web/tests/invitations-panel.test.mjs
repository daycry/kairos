import { test } from 'node:test';
import assert from 'node:assert/strict';
import { portal, admin } from './portal-fixture.mjs';

const item = { id: 'i1', email: 'new@example.com', grants: [{ project_id: 'alpha', level: 'read' }], status: 'pending', created_by: 'Ana',
  created_at: '2026-12-01T10:00Z', expires_at: '2034-03-10T12:30Z' };
const capabilities = { ...admin, actions: [...admin.actions, 'invites.manage'], projects: { alpha: { permissions: ['read'], share: ['read', 'write', 'read_write'] }, beta: { permissions: ['read'] } } };
async function open(handler, granted = capabilities) {
  const app = await portal({ route: '?view=diagnostics&tab=users', capabilities: granted, handler: (path, body, options) => {
    const answer = handler?.(path, body, options);
    if (answer !== undefined) return answer;
    if (path === '/v1/invitations') return { items: [item] };
  } });
  return app;
}
const writes = app => app.calls.filter(c => c.options.method !== 'GET').map(c => [c.options.method, c.path, c.body]);

test('only invites.manage shows the invitations', async () => {
  const app = await open(undefined, admin);
  assert.doesNotMatch(app.mount.textContent, /nvitar|nvitaci/);
  assert.equal(app.calls.some(c => c.path.startsWith('/v1/invitations')), false);
});

test('the link is shown once, and the e-mail and the accesses are optional', async () => {
  const url = 'https://kairos.example.com/app/invite#kinv_fixture';
  const app = await open((path, body) => path === '/v1/invitations' && body ? { id: 'i2', url, expires_at: item.expires_at } : undefined);
  assert.equal(app.mount.querySelectorAll('[name="invite-level"]').length, 1, 'only the projects the administrator may share');
  assert.deepEqual(app.named('invite-level').children.map(o => o.textContent), ['Sin acceso', 'Lectura', 'Escritura', 'Lectura y escritura'], 'the names of Compartir and Claves'); assert.match(app.mount.textContent, /alpha: Lectura/);
  await app.click('Crear invitación');
  const shown = app.named('invite-link'); assert.equal(shown.value, url);
  assert.equal(app.mount.textContent.includes('kinv_'), false);
  await app.confirm('Cerrar'); assert.equal(shown.value, ''); assert.equal(app.named('invite-link'), undefined);
  await app.fill('invite-email', ' new@example.com '); await app.fill('invite-level', 'read_write'); await app.click('Crear invitación');
  assert.deepEqual(writes(app), [['POST', '/v1/invitations', { grants: [] }],
    ['POST', '/v1/invitations', { grants: [{ project_id: 'alpha', level: 'read_write' }], email: 'new@example.com' }]]);
});

test('a wrong address is explained', async () => {
  const app = await open((path, body) => body ? Response.json({ error: { code: 'invalid_email' } }, { status: 422 }) : undefined);
  await app.fill('invite-email', 'wrong'); await app.click('Crear invitación');
  assert.match(app.mount.textContent, /no es una dirección válida/); assert.equal(app.dialog(), undefined);
});

test('revoking needs a confirmation; one accepted meanwhile is explained; a finished one has no button', async () => {
  let status = 200;
  const app = await open(path => path === '/v1/invitations/i1' ? Response.json(status === 200 ? { id: 'i1', revoked: true } : { error: { code: 'conflict' } }, { status }) : undefined);
  await app.click('Revocar'); await app.confirm('Cerrar'); assert.deepEqual(writes(app), []);
  await app.click('Revocar'); await app.confirm('Confirmar');
  assert.deepEqual(writes(app), [['DELETE', '/v1/invitations/i1', undefined]]);
  assert.match(app.mount.textContent, /Invitación revocada/);
  status = 409;
  await app.click('Revocar'); await app.confirm('Confirmar');
  assert.match(app.mount.textContent, /Deshabilita al usuario/);
  const done = await open(path => path === '/v1/invitations' ? { items: [{ ...item, status: 'used', used_by: 'new@example.com', used_at: '2026-12-02T10:00Z' }] } : undefined);
  assert.match(done.mount.textContent, /Aceptada por new@example.com/); assert.doesNotMatch(done.mount.textContent, /Revocar/);
});

test('the link that is shown once does not go away with a step back, nor with the menu', async () => {
  const url = 'https://kairos.example.com/app/invite#kinv_fixture'; const app = await open((path, body) => path === '/v1/invitations' && body ? { id: 'i2', url, expires_at: item.expires_at } : undefined);
  const leaving = () => { const event = Object.defineProperty(new Event('beforeunload', { cancelable: true }), 'returnValue', { writable: true, value: true }); app.context.window.dispatchEvent(event); return event.defaultPrevented; };
  const search = () => app.find(node => node.dataset?.view === 'search').dispatchEvent(new Event('click')); search(); await app.travel(-1); // there is something behind and something ahead
  assert.equal(leaving(), false); await app.click('Crear invitación'); assert.match(app.mount.textContent, /Creando la invitación\. Copia su enlace/); assert.doesNotMatch(app.mount.textContent, /token/i); const steps = app.steps(); assert.equal(leaving(), true);
  assert.equal(steps.length, 2); await app.travel(1); assert.equal(app.named('invite-link').value, url); assert.deepEqual(app.steps(), steps, 'the history stays as it was');
  await app.travel('?view=memory&project=alpha'); assert.equal(app.named('invite-link').value, url); assert.equal(app.document.title, 'Usuarios · Diagnóstico · Kairos'); assert.deepEqual(app.steps().slice(1), steps);
  search(); assert.equal(app.named('invite-link').value, url);
  await app.confirm('Cerrar'); assert.equal(app.named('invite-link'), undefined); assert.equal(leaving(), false); await app.travel(-1); assert.match(app.document.title, /Memoria/);
});
