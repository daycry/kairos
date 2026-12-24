// «Proyecto › Claves» (T-91, CA-66): what enters this project.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { admin } from './portal-fixture.mjs';
import { everything, open, words } from './project-fixture.mjs';

test('Claves shows what reaches this project, says whose it is, and leads to all of them', async () => {
  const key = (id, more = {}) => ({ id, name: 'Clave ' + id, kind: 'ci', project_ids: ['alpha'], scopes: ['read'], owner: { id: 'ana-id', username: 'Ana' }, expires_at: '2999-01-01T00:00:00Z', ...more });
  const app = await open('keys', { handler: path => path.startsWith('/v1/keys') ? { items: path.includes('project_id=alpha') ? [key('k1'), key('k2', { revoked_at: '2026-01-01T00:00:00Z' })] : [key('k1'), key('k3')] } : undefined });
  assert.deepEqual(app.calls.filter(call => call.path.startsWith('/v1/keys')).map(call => call.path), ['/v1/keys?project_id=alpha']); assert.match(words(app.mount), /llegan a.*Alfa/); assert.match(words(app.mount), /Solo ves los tuyos/);
  const old = app.find(node => node.tagName === 'details' && /Revocad/.test(words(node.children[0]))); assert.match(words(old), /Revocados \(1\) Clave k2/); assert.ok(!old.open);
  await app.click('Ver los de todos los proyectos'); assert.equal(app.calls.at(-1).path, '/v1/keys'); assert.match(words(app.mount), /Clave k3/);
  const global = await open('keys', { capabilities: { ...admin, projects: { alpha: { permissions: everything } } } }); assert.match(words(global.mount), /los de todas las personas/);
});
