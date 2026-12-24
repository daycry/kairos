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
  assert.equal(app.kept.length, 0, 'nothing is kept in the browser');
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
  const notices = block(app, 'Avisos'); assert.deepEqual(buttons(notices), ['Reintentar', 'Rotar', 'Activar', 'Activar', 'Revocar']);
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
  assert.deepEqual([asked(app).get('project'), asked(app).get('filter')], ['alpha', 'failed']); assert.match(app.calls.at(-1).path, /^\/v1\/jobs\?.*state=failed/);
});

test('Reintentar asks, retries the jobs that failed and says how it went', async () => {
  let left = 3; const app = await home(() => summary([project('alpha', 'Alfa')], left ? [failed({ count: left })] : []), { handler: path => path.startsWith('/v1/jobs?') ? { items: [{ id: 'j/1' }, { id: 'j2' }, { id: 'j3' }] } : path.endsWith('/retry') ? (left--, { status: 'accepted' }) : undefined });
  const retried = () => app.calls.filter(c => c.path.endsWith('/retry')).map(c => c.path);
  await app.click('Reintentar'); assert.deepEqual(retried(), []); await app.confirm('Confirmar');
  assert.deepEqual(retried(), ['/v1/jobs/j%2F1/retry', '/v1/jobs/j2/retry', '/v1/jobs/j3/retry']);
  const listed = new URL(app.calls.find(c => c.path.startsWith('/v1/jobs?')).path, 'http://fixture').searchParams; assert.deepEqual([listed.get('project_id'), listed.get('state')], ['alpha', 'failed']);
  assert.match(app.mount.querySelector('.home-status').textContent, /3 trabajos/); assert.equal(block(app, 'Avisos'), undefined); assert.equal(app.document.activeElement, app.mount.querySelector('.home-status'));
});

test('a retry that fails stops, says how many went and keeps the notice', async () => {
  const app = await home(summary([project('alpha', 'Alfa')], [failed()]), { handler: path => path.startsWith('/v1/jobs?') ? { items: [{ id: 'j1' }, { id: 'j2' }, { id: 'j3' }] } : path === '/v1/jobs/j2/retry' ? new Response('{}', { status: 503 }) : undefined });
  await app.click('Reintentar'); await app.confirm('Confirmar');
  assert.equal(app.calls.some(c => c.path === '/v1/jobs/j3/retry'), false); assert.match(app.mount.querySelector('.home-status').textContent, /1 de 3/); assert.ok(block(app, 'Avisos'));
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

test('the last memory to validate opens in the same card, and after validating it Inicio is read again', async () => {
  const id = '11111111-1111-4111-8111-111111111111'; let version = 1;
  const row = { item_id: id, project_id: 'alpha', title: 'La última', content: 'Texto', version: 1, event_type: 'note', validation_status: 'unverified' };
  const app = await home(() => summary([project('alpha', 'Alfa', { memories: { counts: { observed: 4, unverified: 2 - version }, rules: {}, truncated: false } })]), { handler: (path, body) => {
    if (path.startsWith('/v1/notes?')) return { items: [row] };
    if (path.startsWith(`/v1/notes/${id}/versions`)) return { item_id: id, project_id: 'alpha', has_more: false, chain: [], versions: [{ version, current: true, event_type: 'note', agent_id: 'codex', session_id: 's1', occurred_at: at, title: row.title, content: row.content, tags: [], validation_status: version > 1 ? 'validated' : 'unverified' }] };
    if (path.endsWith('/observations/get')) return { items: [{ id, version, type: 'note', title: row.title, content: row.content, evidence: ['PR'], validation_status: version > 1 ? 'validated' : 'unverified', session_id: 's1' }] };
    if (path === '/v1/events') { version = body.version; return { event_id: body.event_id, item_id: id, version, status: 'accepted', jobs: [] }; }
  } });
  await app.click('Abrir la última'); const last = new URL(app.calls.find(c => c.path.startsWith('/v1/notes?')).path, 'http://fixture').searchParams;
  assert.deepEqual([last.get('order'), last.get('limit'), last.get('validation_status')], ['recent', '1', 'unverified']); assert.ok(app.body.querySelector('.memory-card'));
  await app.confirm('Validar'); await app.confirm('Confirmar validación'); assert.equal(overviews(app).length, 2); assert.match(words(block(app, 'Pendiente de ti')), /No tienes nada pendiente/);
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
  down = false; await app.click('Volver a intentar'); assert.ok(block(app, 'Pendiente de ti'));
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
  assert.match(await text(false), /El servidor no extrae hechos/); assert.match(await text(true), /El servidor extrae hechos/); assert.doesNotMatch(await text(undefined), /extrae hechos/);
});
