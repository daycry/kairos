// T-89 (CA-58, CA-59, CA-71, E2E-07): what Inicio says and what each of its buttons does. The whole portal runs over one false `GET /v1/overview`.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { all } from './boundary-dom.mjs';
import { portal, session, admin } from './portal-fixture.mjs';

const at = '2026-12-01T10:00:00Z'; const zero = { counts: {}, capped: [] };
const project = (id, title, more = {}) => ({ project_id: id, title, capture_mode: 'summary', temporal_projection: true, jobs: zero, memories: { counts: { observed: 4 }, rules: {}, truncated: false },
  work: { needs_input: 0, doing: 0, items: [], truncated: false }, activity: { agents: [], truncated: false }, ...more });
const summary = (projects, attention = [], more = {}) => ({ since: at, generated_at: at, projects, projects_truncated: false, attention, attention_more: {}, ...more });
const failed = (more = {}) => ({ kind: 'jobs_failed', action: 'retry', project_id: 'alpha', count: 3, ...more });
const permits = (projects, more = {}) => ({ ...session, projects: Object.fromEntries(Object.entries(projects).map(([id, permissions]) => [id, { permissions }])), ...more });
const everything = ['read', 'write', 'publish', 'validate'];
/** Inicio over one or two projects and the summary the server gives. */
const home = (answer, { handler, projects = ['alpha', 'beta'], ...options } = {}) => portal({ route: '', capabilities: permits({ alpha: everything, beta: everything }), ...options,
  handler: async (path, ...rest) => await handler?.(path, ...rest) ?? (path === '/v1/projects' ? { projects: projects.map(id => ({ id, title: id === 'alpha' ? 'Alfa' : 'Beta', capture_mode: 'summary' })) }
    : path.startsWith('/v1/overview') ? typeof answer === 'function' ? answer(path) : answer : undefined) });
const block = (app, title) => app.mount.querySelectorAll('.panel').find(p => p.querySelector('h2')?.textContent === title);
const buttons = scope => scope ? all(scope).filter(n => n.tagName === 'button' && !n.hidden).map(n => n.textContent) : [];
const words = node => node.textContent.replace(/\s+/g, ' ');
const overviews = app => app.calls.filter(c => c.path.startsWith('/v1/overview'));
const asked = app => new URLSearchParams(app.location.search);

test('one request says everything; without notices there is no block of notices', async () => {
  const app = await home(summary([project('alpha', 'Alfa'), project('beta', 'Beta')]));
  assert.deepEqual(app.calls.map(c => c.path.split('?')[0]), ['/v1/auth/me', '/v1/projects', '/v1/overview']);
  assert.equal(block(app, 'Avisos'), undefined);
  for (const title of ['Pendiente de ti', 'Desde tu última visita', 'Trabajo en curso', 'Accesos rápidos']) assert.ok(block(app, title), title);
  assert.match(words(block(app, 'Pendiente de ti')), /No tienes nada pendiente/); assert.equal(block(app, 'Primeros pasos'), undefined);
  assert.ok(app.kept.every(([key, value]) => key === 'kairos:visit:ana-id' && /^\{"seen":\d+\}$/.test(value)), 'the browser keeps only when this person was here');
});

test('the summary is of the chosen project, or of all', async () => {
  const query = app => new URL(overviews(app)[0].path, 'http://fixture').searchParams;
  assert.deepEqual(query(await home(summary([project('alpha', 'Alfa')]), { route: '?view=home&project=alpha' })).getAll('project_id'), ['alpha']);
  assert.deepEqual(query(await home(summary([]))).getAll('project_id'), []);
});

test('each notice has its button, in the order of the server', async () => {
  const app = await home(summary([project('alpha', 'Alfa')], [failed({ capped: true }), { kind: 'token_expiring', action: 'rotate', credential_id: 'k1', name: 'CI <b>1</b>', expires_at: '2026-12-05T10:00:00Z' },
    { kind: 'capture_off', action: 'enable', project_id: 'alpha' }, { kind: 'facts_off', action: 'enable', project_id: 'alpha', count: 9 }, { kind: 'token_unused', action: 'revoke', credential_id: 'k2', name: 'Vieja' }, { kind: 'invented', action: 'dance', project_id: 'alpha' }], { attention_more: { token_unused: 4 } }),
  { capabilities: permits({ alpha: everything }, { delegate_keys: { alpha: ['admin'] } }) });
  const notices = block(app, 'Avisos'); assert.deepEqual(buttons(notices), ['Reintentar', 'Ver la causa', 'Rotar', 'Activar', 'Activar', 'Revocar']);
  assert.match(words(notices), /3 o más trabajos fallidos en Alfa/); assert.match(words(notices), /CI <b>1<\/b>/); assert.match(words(notices), /4 más/); assert.equal(all(notices).some(n => n.tagName === 'b' || n.tagName === 'a'), false);
});

test('a notice nobody can act on, or of a project one cannot read, is not shown', async () => {
  const shown = async (attention, options) => buttons(block(await home(summary([project('alpha', 'Alfa')], [attention]), options), 'Avisos'));
  assert.deepEqual(await shown(failed({ action: 'review' }), { capabilities: permits({ alpha: ['read'] }) }), [], 'the operations are only for the administrator');
  assert.deepEqual(await shown(failed(), { capabilities: permits({ alpha: ['read'] }) }), [], 'also when the server offers it');
  assert.deepEqual(await shown(failed(), { capabilities: permits({ alpha: ['write'] }) }), [], 'without `read`');
  assert.deepEqual(await shown(failed({ project_id: 'secret' }), {}), [], 'a project that is not in the list');
  assert.deepEqual(await shown({ kind: 'capture_off', action: 'enable', project_id: 'alpha' }, {}), [], 'only who administers the project');
  assert.deepEqual(await shown(failed(), { capabilities: { ...admin, ...permits({ alpha: everything }), actions: admin.actions } }), ['Reintentar', 'Revisar']);
  assert.deepEqual(await shown(failed({ action: 'review' }), { capabilities: { ...admin, projects: { alpha: { permissions: ['read'] } } } }), ['Revisar']);
});

test('Revisar opens the operations that failed in that project', async () => {
  const app = await home(summary([project('alpha', 'Alfa')], [failed()]), { capabilities: { ...admin, projects: { alpha: { permissions: everything } } } });
  await app.click('Revisar'); assert.equal(app.document.title, 'Operaciones · Diagnóstico · Kairos');
  assert.deepEqual([asked(app).get('project'), asked(app).get('filter')], ['alpha', 'retryable']); assert.match(app.calls.at(-1).path, /^\/v1\/jobs\?.*retryable=true/);
  assert.doesNotMatch(app.calls.at(-1).path, /state=/); await app.fill('job-state', 'failed'); app.named('job-state').dispatchEvent(new Event('change')); await app.fill('list-filter', ''); assert.match(app.calls.at(-1).path, /state=failed/, 'the other failures are still there');
});

test('Reintentar asks, retries the jobs that failed and says how it went', async () => {
  let left = 3; const app = await home(() => summary([project('alpha', 'Alfa')], left ? [failed({ count: left })] : []), { handler: path => path.startsWith('/v1/jobs?') ? { items: [{ id: 'j/1' }, { id: 'j2' }, { id: 'j3' }] } : path.endsWith('/retry') ? (left--, { status: 'accepted' }) : undefined });
  const retried = () => app.calls.filter(c => c.path.endsWith('/retry')).map(c => c.path);
  await app.click('Reintentar'); assert.deepEqual(retried(), []); await app.confirm('Confirmar');
  assert.deepEqual(retried(), ['/v1/jobs/j%2F1/retry', '/v1/jobs/j2/retry', '/v1/jobs/j3/retry']);
  const listed = new URL(app.calls.find(c => c.path.startsWith('/v1/jobs?')).path, 'http://fixture').searchParams; assert.deepEqual([listed.get('project_id'), listed.get('retryable')], ['alpha', 'true'], 'only the ones that trying again may fix');
  assert.match(app.mount.querySelector('.home-status').textContent, /3 trabajos/); assert.equal(block(app, 'Avisos'), undefined); assert.equal(app.document.activeElement, app.mount.querySelector('.home-status'));
});

test('one job that fails does not stop the others; a refusal of all or a lost connection does', async () => {
  const run = async answer => { const app = await home(summary([project('alpha', 'Alfa')], [failed()]), { handler: path => path.startsWith('/v1/jobs?') ? { items: [{ id: 'j1' }, { id: 'j2' }, { id: 'j3' }] } : path === '/v1/jobs/j2/retry' ? answer() : undefined });
    await app.click('Reintentar'); await app.confirm('Confirmar'); assert.ok(block(app, 'Avisos')); return [app.calls.some(c => c.path === '/v1/jobs/j3/retry'), app.mount.querySelector('.home-status').textContent]; };
  for (const status of [404, 409, 500, 503]) { const [went, said] = await run(() => new Response('{}', { status })); assert.equal(went, true, String(status)); assert.match(said, /2 trabajos/); assert.match(said, /1 no se pudo reintentar/); }
  for (const status of [401, 403, 429, 0]) { const [went, said] = await run(() => { if (!status) throw new TypeError('lost'); return new Response('{}', { status }); }); assert.equal(went, false, String(status)); assert.match(said, /1 de 3/); }
});

test('with more failures than fit in one go, the next press goes on where the last one ended', async () => {
  const app = await home(summary([project('alpha', 'Alfa')], [failed({ count: 60 })]), { handler: path => path.startsWith('/v1/jobs?') ? path.includes('cursor=c2') ? { items: [{ id: 'old' }], has_more: false } : { items: [{ id: 'new' }], has_more: true, next_cursor: 'c2' } : undefined });
  const cursors = () => app.calls.filter(c => c.path.startsWith('/v1/jobs?')).map(c => new URL(c.path, 'http://fixture').searchParams.get('cursor'));
  await app.click('Reintentar'); await app.confirm('Confirmar'); assert.match(app.mount.querySelector('.home-status').textContent, /Quedan más/);
  await app.click('Reintentar'); await app.confirm('Confirmar'); assert.deepEqual(cursors(), [null, 'c2'], 'the ones that fail again do not hide the old ones'); assert.ok(app.calls.some(c => c.path === '/v1/jobs/old/retry'));
  await app.click('Reintentar'); await app.confirm('Confirmar'); assert.deepEqual(cursors(), [null, 'c2', null]);
});

test('whoever cannot open Diagnóstico sees why the jobs failed and reconciles the ones without a result', async () => {
  const jobs = [{ id: 'j1', error_code: 'provider_timeout' }, { id: 'j2', error_code: 'provider_timeout' }, { id: 'j3', error_code: 'raro<b>' }];
  const answer = summary([project('alpha', 'Alfa', { jobs: { counts: { unknown: 2 }, capped: [] } }), project('beta', 'Beta', { jobs: { counts: { unknown: 1 }, capped: [] } })], [failed()]);
  const app = await home(answer, { capabilities: permits({ alpha: everything, beta: ['read'] }), handler: path => path.startsWith('/v1/jobs?') ? { items: path.includes('state=unknown') ? [{ id: 'u1' }, { id: 'u2' }] : jobs } : undefined });
  const notices = () => block(app, 'Avisos'); assert.deepEqual(buttons(notices()), ['Reintentar', 'Ver la causa', 'Conciliar resultado'], 'without `write` there is nothing to reconcile'); assert.match(words(notices()), /2 trabajos sin resultado confirmado en Alfa/);
  await app.click('Ver la causa'); assert.match(words(notices()), /2 · .*provider_timeout/); assert.match(words(notices()), /1 · raro<b>/); assert.equal(all(notices()).some(n => n.tagName === 'b'), false);
  await app.click('Ocultar la causa'); assert.doesNotMatch(words(notices()), /provider_timeout/);
  await app.click('Conciliar resultado'); await app.confirm('Confirmar'); assert.deepEqual(app.calls.filter(c => c.path.endsWith('/retry')).map(c => c.path), ['/v1/jobs/u1/retry', '/v1/jobs/u2/retry']); assert.match(app.mount.querySelector('.home-status').textContent, /2 trabajos/);
});

test('the projects that do not capture are one notice, and the person chooses where to turn it on', async () => {
  const ids = ['alpha', 'beta', 'p3', 'p4']; const off = id => ({ kind: 'capture_off', action: 'enable', project_id: id }); const capabilities = permits(Object.fromEntries(ids.map(id => [id, everything])), { delegate_keys: Object.fromEntries(ids.map(id => [id, ['admin']])) });
  const app = await home(summary(ids.map(id => project(id, id)), ids.map(off)), { projects: ids, capabilities, handler: (path, body) => path.endsWith('/policy') ? body ?? { capture_mode: 'off', temporal_projection: false } : undefined });
  assert.deepEqual(buttons(block(app, 'Avisos')), ['Activar']); assert.match(words(block(app, 'Avisos')), /desactivada en 4 proyectos/);
  const puts = () => app.calls.filter(c => c.options.method === 'PUT').map(c => c.path.split('/')[3]);
  await app.click('Activar'); await app.confirm('Activar'); assert.deepEqual(puts(), []); assert.match(app.dialog().textContent, /Elige al menos uno/);
  const boxes = all(app.dialog()).filter(n => n.type === 'checkbox'); assert.equal(boxes.length, 4); assert.ok(boxes.every(box => !box.checked)); boxes[0].checked = boxes[2].checked = true;
  await app.confirm('Activar'); assert.deepEqual(puts(), ['alpha', 'p3']); assert.match(app.mount.querySelector('.home-status').textContent, /activada en 2 proyectos/);
});

test('whoever may write but not read is told so, and nothing is asked', async () => {
  for (const route of ['', '?view=home&project=alpha']) {
    const app = await home(summary([]), { route, projects: ['alpha'], capabilities: permits({ alpha: ['write', 'publish', 'validate'] }) });
    assert.equal(overviews(app).length, 0); assert.match(app.mount.querySelector('.view-content').textContent, /puedes guardar.*pero no leer/i); assert.equal(app.named('home-query'), undefined, 'a search would be refused too');
    assert.doesNotMatch(app.mount.querySelector('.view-content').textContent, /No tienes nada pendiente|No se pudo/); await app.click('Guardar una memoria'); assert.ok(app.named('content')); app.dialog().close(); await app.click('Salir');
  }
});

test('two quick presses do one thing', async () => {
  const keys = [{ id: 'k2', name: 'Vieja', kind: 'ci', project_ids: ['alpha'], scopes: ['read'] }];
  const app = await home(summary([project('alpha', 'Alfa', { memories: { counts: { unverified: 7 }, rules: {}, truncated: false } })], [{ kind: 'token_unused', action: 'revoke', credential_id: 'k2', name: 'Vieja' }]), { handler: path => path === '/v1/keys' ? { items: keys } : path.startsWith('/v1/notes?') ? { items: [{ item_id: 'x', title: 'x' }] } : undefined });
  const opened = async label => { const node = app.find(n => n.tagName === 'button' && n.textContent === label); node.dispatchEvent(new Event('click')); node.dispatchEvent(new Event('click')); await app.fill('home-query', ''); const dialogs = all(app.body).filter(n => n.tagName === 'dialog'); dialogs.forEach(d => d.close()); return dialogs.length; };
  assert.equal(await opened('Revocar'), 1); assert.equal(await opened('Revisar una a una'), 1);
});

test('Activar changes only what it says of the policy, after asking', async () => {
  for (const [kind, before, sent] of [['capture_off', { capture_mode: 'off', temporal_projection: true }, { capture_mode: 'summary', temporal_projection: true }], ['facts_off', { capture_mode: 'full', temporal_projection: false }, { capture_mode: 'full', temporal_projection: true }]]) {
    const app = await home(summary([project('alpha', 'Alfa')], [{ kind, action: 'enable', project_id: 'alpha', count: 2 }]), { capabilities: permits({ alpha: everything }, { delegate_keys: { alpha: ['admin'] } }),
      handler: (path, body) => path.endsWith('/policy') ? body ?? before : undefined });
    const puts = () => app.calls.filter(c => c.options.method === 'PUT').map(c => c.body);
    await app.click('Activar'); assert.deepEqual(puts(), []); assert.match(app.dialog().textContent, /Alfa/); await app.confirm('Confirmar'); assert.deepEqual(puts(), [sent]); assert.equal(overviews(app).length, 2);
  }
});

test('Rotar leads to that credential in Claves; Revocar says whose it is and asks', async () => {
  const keys = [{ id: 'k1', name: 'CI', kind: 'ci', project_ids: ['alpha'], scopes: ['read'], owner: { id: 'ana-id', username: 'Ana' } }, { id: 'k2', name: 'Vieja', kind: 'ci', project_ids: ['alpha'], scopes: ['read'], owner: { id: 'x', username: 'Eva' } }];
  const answer = summary([project('alpha', 'Alfa')], [{ kind: 'token_expiring', action: 'rotate', credential_id: 'k1', name: 'CI', expires_at: at }, { kind: 'token_unused', action: 'revoke', credential_id: 'k2', name: 'Vieja' }]);
  const handler = (path, _, options) => path === '/v1/keys' ? { items: keys } : path === '/v1/keys/k2' && options.method === 'DELETE' ? { id: 'k2', revoked: true } : undefined;
  let app = await home(answer, { handler }); await app.click('Rotar');
  assert.equal(app.document.title, 'Claves · Proyecto · Kairos'); assert.equal(asked(app).get('filter'), 'k1'); assert.deepEqual(app.mount.querySelectorAll('.access-row').map(r => r.querySelector('h3').textContent), ['CI']);
  app = await home(answer, { handler }); await app.click('Revocar'); const revoked = () => app.calls.filter(c => c.options.method === 'DELETE').length;
  assert.match(app.dialog().textContent, /Vieja/); assert.match(app.dialog().textContent, /Eva/); assert.equal(revoked(), 0); await app.confirm('Confirmar'); assert.equal(revoked(), 1); assert.match(app.mount.querySelector('.home-status').textContent, /revocado/i);
});

test('Pendiente de ti: the work that waits for an answer and what is not validated, each to its filtered view', async () => {
  const answer = summary([project('alpha', 'Alfa', { memories: { counts: { unverified: 12 }, rules: { unverified: 3 }, truncated: true }, work: { needs_input: 1, doing: 0, truncated: false, items: [{ scope: 'own', list: 'Portal', task: 'Elegir <i>color</i>', needs_input: true, updated_at: at }] } })]);
  let app = await home(answer); const pending = block(app, 'Pendiente de ti');
  assert.match(words(pending), /Elegir <i>color<\/i>/); assert.match(words(pending), /12 o más memorias sin validar en Alfa/); assert.match(words(pending), /3 .*reglas/);
  await app.click('Elegir <i>color</i>'); assert.equal(app.document.title, 'Mías · Trabajo · Kairos'); assert.deepEqual([asked(app).get('project'), asked(app).get('filter')], ['alpha', 'list:Portal']);
  app = await home(answer); await app.click('Revisar memorias'); assert.equal(app.document.title, 'Memorias · Memoria · Kairos'); assert.equal(asked(app).get('filter'), 'unverified'); assert.match(app.calls.at(-1).path, /validation_status=unverified/);
  app = await home(answer); await app.click('Revisar reglas'); assert.equal(app.document.title, 'Reglas · Memoria · Kairos'); assert.equal(asked(app).get('filter'), 'unverified');
  app = await home(answer, { capabilities: permits({ alpha: ['read', 'write'] }) }); assert.doesNotMatch(words(block(app, 'Pendiente de ti')), /sin validar/, 'who cannot validate has nothing to do there');
});

// T-90: without going back to Inicio for each one.
const queue = (count, { reply } = {}) => {
  const items = new Map(Array.from({ length: count }, (_, i) => [`${i}1111111-1111-4111-8111-111111111111`, { title: `Memoria ${i}`, content: `Texto ${i}`, version: 1, status: 'unverified', deleted: false }])); const sent = [];
  const pending = () => [...items].filter(([, item]) => !item.deleted && item.status === 'unverified');
  return { items, sent, pending, handler: async (path, body) => {
    if (path.startsWith('/v1/notes?')) { const query = new URLSearchParams(path.split('?')[1]); const limit = Number(query.get('limit')); const from = Number(query.get('cursor') ?? 0); const rest = pending(); return { items: rest.slice(from, from + limit).map(([id, item]) => ({ item_id: id, title: item.title })), has_more: rest.length > from + limit, next_cursor: rest.length > from + limit ? String(from + limit) : null }; }
    const [, id] = /^\/v1\/notes\/([^/]+)\/versions/.exec(path) ?? []; const seen = id ?? body?.ids?.[0]; const item = items.get(seen);
    if (seen && (!item || item.deleted)) return Response.json({ error: { code: 'not_found' } }, { status: 404 });
    if (id) return { item_id: id, project_id: 'alpha', has_more: false, chain: [], versions: [{ version: item.version, current: true, event_type: 'note', agent_id: 'codex', session_id: 's1', occurred_at: at, title: item.title, content: item.content, tags: [], validation_status: item.status }] };
    if (path.endsWith('/observations/get')) return { items: [{ id: seen, version: item.version, type: 'note', title: item.title, content: item.content, evidence: ['PR'], validation_status: item.status, session_id: 's1' }] };
    if (path === '/v1/events') { sent.push(body); const answer = await reply?.(body, sent.length); if (answer) return answer; const now = items.get(body.item_id); Object.assign(now, body.event_type === 'delete' ? { deleted: true } : { title: body.payload.title, content: body.payload.content, status: body.payload.validation_status }, { version: body.version }); return { event_id: body.event_id, item_id: body.item_id, version: body.version, status: 'accepted', jobs: [] }; }
  } };
};
const reviewing = (server, options) => home(() => summary([project('alpha', 'Alfa', { memories: { counts: { observed: 4, unverified: server.pending().length }, rules: {}, truncated: false } })]), { handler: server.handler, ...options });
const said = app => words(app.dialog());

test('Revisar una a una goes from a memory to the next after validating, correcting, withdrawing or passing, and says when it ends', async () => {
  const server = queue(5); const app = await reviewing(server); await app.click('Revisar una a una'); const heading = () => app.dialog().querySelector('.memory-title');
  const first = new URL(app.calls.find(c => c.path.startsWith('/v1/notes?')).path, 'http://fixture').searchParams; assert.deepEqual([first.get('order'), first.get('validation_status'), first.get('project_id')], ['recent', 'unverified', 'alpha']);
  assert.match(heading().textContent, /Memoria 0/); assert.match(said(app), /Quedan 4 después de esta/);
  await app.confirm('Validar'); assert.equal(buttons(app.dialog().querySelector('.memory-queue')).length && !app.dialog().querySelector('.memory-queue').hidden, false, 'not in the middle of a question'); await app.confirm('Confirmar validación');
  assert.match(heading().textContent, /Memoria 1/); assert.match(said(app), /Quedan 3 después de esta/); assert.match(said(app), /Validada/); assert.equal(app.document.activeElement, heading());
  await app.confirm('Siguiente'); assert.match(heading().textContent, /Memoria 2/); assert.match(said(app), /Quedan 2 después de esta/); assert.doesNotMatch(said(app), /Validada\./);
  await app.confirm('Retirar'); await app.confirm('Confirmar retirada'); assert.match(heading().textContent, /Memoria 3/); assert.match(said(app), /Queda 1 después de esta/);
  await app.confirm('Corregir'); await app.fill('content', 'Corregida'); await app.submit('title'); assert.match(heading().textContent, /Memoria 4/, 'the corrected one does not come back'); assert.match(said(app), /Es la última/);
  await app.confirm('Validar'); await app.confirm('Confirmar validación'); assert.match(said(app), /Has llegado al final/); assert.match(said(app), /Has pasado 1 sin cambiarla/); assert.equal(buttons(app.dialog()).includes('Siguiente'), false);
  assert.deepEqual(server.sent.map(e => e.event_type), ['note', 'delete', 'note', 'note']); assert.equal(overviews(app).length, 5); await app.confirm('Cerrar'); assert.match(words(block(app, 'Pendiente de ti')), /2 memorias/);
});

test('one memory only: validating it is the end, and Inicio says there is nothing left', async () => {
  const app = await reviewing(queue(1)); await app.click('Revisar una a una'); assert.match(said(app), /Es la última/); await app.confirm('Validar'); await app.confirm('Confirmar validación');
  assert.match(said(app), /no queda nada por revisar/i); await app.confirm('Cerrar'); assert.match(words(block(app, 'Pendiente de ti')), /No tienes nada pendiente/);
});

test('a memory that somebody withdrew meanwhile, or a list that fails, does not end the review', async () => {
  const server = queue(3); let down = false; const app = await reviewing(server, { handler: (path, body) => down && path.startsWith('/v1/notes?') ? new Response('{}', { status: 503 }) : server.handler(path, body) }); await app.click('Revisar una a una');
  down = true; await app.confirm('Siguiente'); assert.match(said(app), /no está disponible/); assert.match(said(app), /Texto 0/); down = false; await app.confirm('Siguiente'); assert.match(said(app), /Texto 1/, 'the one that could not be reached is not skipped');
  const gone = queue(2); const other = await reviewing(gone, { handler: (path, body) => { const answer = gone.handler(path, body); if (path.startsWith('/v1/notes?')) gone.items.get([...gone.items.keys()][0]).deleted = true; return answer; } }); await other.click('Revisar una a una');
  assert.match(said(other), /ya no está/); await other.confirm('Siguiente'); assert.match(said(other), /Texto 1/);
});

test('with more than one page to review, the ones already seen are not offered again', async () => {
  const server = queue(9); const app = await reviewing(server); await app.click('Revisar una a una'); const shown = [];
  for (let n = 0; n < 9; n++) { shown.push(app.dialog().querySelector('.memory-title').textContent); await app.confirm(n < 8 ? 'Siguiente' : 'Terminar'); }
  assert.deepEqual(shown, Array.from({ length: 9 }, (_, i) => `Memoria ${i}`)); assert.match(said(app), /Has pasado 9 sin cambiarlas/);
});

test('Desde tu última visita: what each agent left, for a day or for a week', async () => {
  const agent = { agent_id: 'codex', events: 9, sessions: 2, last_at: at, by_type: { learning: 1, correction: 2, summary: 1, session_start: 2, tool_use: 3 } };
  const app = await home(summary([project('alpha', 'Alfa', { activity: { agents: [agent], truncated: false } })])); const since = () => Date.now() - Date.parse(new URL(overviews(app).at(-1).path, 'http://fixture').searchParams.get('since'));
  assert.match(words(block(app, 'Desde tu última visita')), /codex.*Alfa.*1 aprendizaje, 2 correcciones, 1 resumen.*2 sesiones/); assert.ok(Math.abs(since() - 864e5) < 6e4);
  await app.click('7 d'); assert.ok(Math.abs(since() - 7 * 864e5) < 6e4); assert.equal(overviews(app).length, 2);
  const chosen = all(block(app, 'Desde tu última visita')).filter(n => n.getAttribute?.('aria-pressed') === 'true'); assert.deepEqual(chosen.map(n => n.textContent), ['7 d']); assert.equal(app.document.activeElement, chosen[0]);
  await app.click('Ver sesiones'); assert.equal(app.document.title, 'Sesiones · Kairos'); assert.deepEqual([asked(app).get('project'), asked(app).get('filter')], ['alpha', 'agent:codex']);
});

test('Trabajo en curso shows a few and leads to the rest', async () => {
  const items = Array.from({ length: 8 }, (_, i) => ({ scope: 'team', list: 'Portal', task: `Tarea ${i}`, needs_input: false, updated_at: at }));
  const app = await home(summary([project('alpha', 'Alfa', { work: { needs_input: 0, doing: 14, items, truncated: false } })])); const work = block(app, 'Trabajo en curso');
  assert.deepEqual(buttons(work), ['Tarea 0', 'Tarea 1', 'Tarea 2', 'Tarea 3', 'Tarea 4', 'Ver las 14']);
  await app.click('Ver las 14'); assert.equal(app.document.title, 'Equipo · Trabajo · Kairos'); assert.deepEqual([asked(app).get('project'), asked(app).get('filter')], ['alpha', 'doing']);
});

// T-90: a figure of Inicio is of the whole project, so the view it leads to must be too.
test('a chosen category does not follow a figure of Inicio to its list', async () => {
  const route = '?view=home&project=alpha&category=Dise%C3%B1o'; const more = { memories: { counts: { unverified: 7 }, rules: {}, truncated: false }, activity: { truncated: false, agents: [{ agent_id: 'codex', events: 9, sessions: 9, last_at: at, by_type: {} }] } };
  for (const press of ['Revisar memorias', 'Ver sesiones']) {
    const app = await home(summary([project('alpha', 'Alfa', more)]), { route }); await app.click(press); const read = new URL(app.calls.filter(c => /^\/v1\/(notes|sessions)\?/.test(c.path)).at(-1).path, 'http://fixture').searchParams;
    assert.equal(read.get('category'), null, press); assert.equal(asked(app).get('category'), null); assert.equal(asked(app).get('project'), 'alpha'); assert.doesNotMatch(app.mount.querySelector('.page-heading').textContent, /Diseño/); await app.click('Salir');
  }
  const app = await home(summary([project('alpha', 'Alfa')]), { route }); await app.click('Ver las sesiones'); assert.equal(asked(app).get('category'), 'Diseño', 'a plain way on keeps what the person chose'); await app.click('Salir');
});

test('the sessions of an agent are asked to the server, not looked for in what was loaded', async () => {
  const app = await home(summary([]), { route: '?view=sessions&project=alpha&filter=agent:codex', handler: path => path.startsWith('/v1/sessions?') ? { items: [{ session_id: 'larga', agent_id: 'codex', started_at: at }] } : undefined });
  const read = () => new URL(app.calls.filter(c => c.path.startsWith('/v1/sessions?')).at(-1).path, 'http://fixture').searchParams;
  assert.equal(read().get('agent_id'), 'codex'); assert.equal(app.named('list-filter').value, ''); assert.match(app.mount.querySelector('.list-only').textContent, /codex/);
  await app.click('Ver todas las sesiones'); assert.equal(read().get('agent_id'), null); await app.click('Salir');
});

test('when the tasks are of the team and mine, there is a way to each', async () => {
  const item = (scope, i) => ({ scope, list: 'L', task: `${scope} ${i}`, needs_input: false, updated_at: at }); const both = [...Array.from({ length: 5 }, (_, i) => item('team', i)), item('own', 0)];
  const doing = (count, own, items) => project('alpha', 'Alfa', { work: { needs_input: 0, doing: count, own: { needs_input: 0, doing: own }, items, truncated: false } });
  let app = await home(summary([doing(9, 1, both)])); assert.deepEqual(buttons(block(app, 'Trabajo en curso')).slice(-2), ['Ver las 8 del equipo', 'Ver la mía']);
  await app.click('Ver la mía'); assert.equal(app.document.title, 'Mías · Trabajo · Kairos'); assert.equal(asked(app).get('filter'), 'doing');
  app = await home(summary([doing(6, 6, Array.from({ length: 6 }, (_, i) => item('own', i)))])); await app.click('Ver las 6'); assert.equal(app.document.title, 'Mías · Trabajo · Kairos');
});

test('with more projects than a search admits, it looks in 20 of them and says so', async () => {
  const ids = ['alpha', ...Array.from({ length: 20 }, (_, i) => 'p' + i)]; const app = await home(summary([]), { projects: ids, capabilities: permits(Object.fromEntries(ids.map(id => [id, everything]))) });
  app.named('home-query').value = 'cola'; await app.submit('home-query');
  assert.equal(app.calls.find(c => c.path === '/v1/search').body.project_ids.length, 20); assert.match(app.mount.querySelector('.project-scope').textContent, /Buscas en 20 de 21/); assert.equal(app.named('q').value, 'cola', 'the question is not lost');
});

test('a project that keeps the facts without drawing them is said once', async () => {
  const off = project('alpha', 'Alfa', { temporal_projection: false }); const line = async (answer, options) => (await home(answer, options)).mount.querySelector('.home-projection')?.textContent;
  assert.match(await line(summary([off, project('beta', 'Beta')])), /Alfa.*no se dibujan/); assert.equal(await line(summary([project('alpha', 'Alfa')])), undefined);
  assert.match(await line(summary([off]), { capabilities: permits({ alpha: everything }, { features: { observation_state: true, server_extraction: false } }) }), /servidor no extrae/);
  assert.equal(await line(summary([off], [{ kind: 'facts_off', action: 'enable', project_id: 'alpha', count: 1 }]), { capabilities: permits({ alpha: everything }, { delegate_keys: { alpha: ['admin'] } }) }), undefined, 'the notice already says it');
});

test('whoever has just arrived is told what to do first', async () => {
  const empty = (mode = 'summary') => summary([project('alpha', 'Alfa', { capture_mode: mode, memories: { counts: {}, rules: {}, truncated: false } })]);
  let app = await home(empty(), { projects: ['alpha'] }); assert.deepEqual(buttons(block(app, 'Primeros pasos')), ['Conectar un agente', 'Guardar una memoria']); assert.equal(block(app, 'Pendiente de ti'), undefined);
  await app.click('Guardar una memoria'); assert.ok(app.named('content'));
  app = await home(empty('off'), { projects: ['alpha'], capabilities: permits({ alpha: everything }, { delegate_keys: { alpha: ['admin'] } }) }); assert.deepEqual(buttons(block(app, 'Primeros pasos')), ['Activar la captura', 'Conectar un agente']);
  app = await home({ ...empty('off'), attention: [{ kind: 'capture_off', action: 'enable', project_id: 'alpha' }] }, { projects: ['alpha'], capabilities: permits({ alpha: everything }, { delegate_keys: { alpha: ['admin'] } }) });
  assert.deepEqual(buttons(block(app, 'Primeros pasos')), ['Conectar un agente'], 'the notice above has the button'); assert.match(words(block(app, 'Primeros pasos')), /Activa la captura/);
  app = await home(empty('off'), { projects: ['alpha'], capabilities: permits({ alpha: ['read'] }) }); assert.match(words(block(app, 'Primeros pasos')), /Pide a quien administra/);
});

test('without the summary, the search and the ways on stay; one block that breaks leaves the others', async () => {
  let down = true; const app = await home(() => down ? new Response('{}', { status: 503 }) : summary([project('alpha', 'Alfa')]));
  assert.ok(app.named('home-query')); assert.ok(block(app, 'Accesos rápidos')); assert.equal(block(app, 'Pendiente de ti'), undefined); assert.match(app.mount.querySelector('.home-status').textContent, /No se pudo/);
  down = false; app.find(n => n.textContent === 'Volver a intentar').focus(); await app.click('Volver a intentar'); assert.ok(block(app, 'Pendiente de ti')); assert.equal(app.document.activeElement, app.mount.querySelector('.home-status'), 'the button that had the focus is hidden');
  const broken = await home(summary([project('alpha', 'Alfa', { activity: null })])); assert.match(words(block(broken, 'Desde tu última visita')), /No se pudo mostrar/); assert.ok(block(broken, 'Trabajo en curso')); assert.ok(block(broken, 'Pendiente de ti'));
  const odd = await home({ items: [] }); assert.match(odd.mount.querySelector('.home-status').textContent, /No se pudo/); assert.ok(odd.named('home-query'));
});

test('a late answer of the summary does not write over the one that was asked after', async () => {
  let free; const slow = new Promise(resolve => { free = resolve; }); let asks = 0;
  const app = await home(async () => ++asks === 2 ? (await slow, summary([project('alpha', 'Vieja')], [failed({ count: 99 })])) : summary([project('alpha', 'Alfa')]));
  await app.click('7 d'); await app.click('24 h'); free(); await app.fill('home-query', ''); assert.equal(block(app, 'Avisos'), undefined); assert.equal(asks, 3);
});

test('the live activity of a project waits for the person and then reads only the summary', async () => {
  const app = await home(summary([project('alpha', 'Alfa')]), { route: '?view=home&project=alpha' }); app.named('home-query').value = 'a medias';
  app.streams[0].emit('activity', { event_id: 'e1', project_id: 'alpha' }, 'c1'); await app.fill('project-filter', ''); assert.equal(overviews(app).length, 1);
  await app.click('Actualizar vista'); assert.equal(overviews(app).length, 2); assert.equal(app.named('home-query').value, 'a medias'); await app.click('Salir');
});

test('Captura says whether the server extracts facts', async () => {
  const text = async server_extraction => (await portal({ route: '?view=project&project=alpha', capabilities: { ...admin, features: { observation_state: true, server_extraction } } })).mount.textContent;
  assert.match(await text(false), /Este servidor no extrae hechos/); assert.match(await text(true), /El servidor extrae hechos/); assert.doesNotMatch(await text(undefined), /extrae hechos/);
});
