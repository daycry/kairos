// T-88: the paged list the views share. The whole portal runs; each case looks at one rule of the list.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mergePages } from '../src/memory-api.ts';
import { portal } from './portal-fixture.mjs';

const query = call => new URL(call.path, 'http://fixture').searchParams;
const reads = (app, route) => app.calls.filter(c => c.path.startsWith(route + '?')).map(query);

test('each list asks for the newest first; the rules have no such order in the server', async () => {
  for (const [route, endpoint, order] of [['?view=memory', '/v1/notes', 'recent'], ['?view=memory&tab=rules', '/v1/rules', null], ['?view=sessions', '/v1/sessions', 'recent'], ['?view=diagnostics', '/v1/jobs', 'recent'],
    ['?view=diagnostics&tab=deliveries', '/v1/activity-log', 'recent'], ['?view=diagnostics&tab=events', '/v1/history', 'recent']]) {
    const app = await portal({ route }); assert.deepEqual(reads(app, endpoint).map(q => q.get('order')), [order], route);
  }
});

test('two deliveries of the same memory are two deliveries', () => {
  const rows = [{ project_id: 'alpha', event_id: 'e1', item_id: 'm1', version: '1' }, { project_id: 'alpha', event_id: 'e2', item_id: 'm1', version: '2' }];
  assert.deepEqual(mergePages([], rows, 'activity-log').map(row => row.event_id), ['e1', 'e2']);
});

test('a first reading that fails is not shown as an empty project', async () => {
  const app = await portal({ route: '?view=memory', handler: path => path.startsWith('/v1/notes?') ? new Response('{}', { status: 503 }) : undefined });
  assert.doesNotMatch(app.mount.textContent, /Todavía no hay/); assert.match(app.mount.textContent, /Carga parcial/);
});
