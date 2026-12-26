import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { webcrypto } from 'node:crypto';
import { all, tick } from './boundary-dom.mjs';
import { portal, session, admin } from './portal-fixture.mjs';

// Execute the actual portal and API. This boundary DOM verifies wiring, data
// safety and asynchronous transitions; browser layout/keyboard QA is separate.
async function waitFor(check) {
  const deadline = Date.now() + 3000;
  while (!check()) { if (Date.now() > deadline) throw new Error('Expected asynchronous UI state was not reached'); await new Promise(resolve => setTimeout(resolve, 10)); }
}
function clock() {
  let now = 10000;
  let runs = 0;
  const timers = new Map();
  return {
    Date: class extends Date { static now() { return now; } },
    setTimeout(run, delay) { const id = Symbol(); timers.set(id, { run, at: now + delay }); return id; },
    clearTimeout(id) { timers.delete(id); },
    get runs() { return runs; },
    async advance(ms) {
      now += ms;
      for (const [id, timer] of timers) if (timer.at <= now) { timers.delete(id); runs++; timer.run(); }
      await tick();
    },
  };
}
test('a rate-limited search shows the reason, waits and asks for it again', async () => {
  const time = clock();
  let requests = 0;
  const app = await portal({ time, route: '?view=search&tab=context', handler: path => path === '/v1/context' && ++requests === 1
    ? new Response(JSON.stringify({ error: { code: 'rate_limited' } }), { status: 429, headers: { 'Retry-After': '4' } })
    : undefined });
  app.named('q').value = 'fixture';
  await app.click('Preparar contexto para la tarea');
  assert.match(app.mount.textContent, /límite de peticiones/i);
  const retry = app.find(n => n.tagName === 'button' && n.textContent === 'Volver a intentar');
  assert.equal(retry?.disabled, true);
  await app.click('Preparar contexto para la tarea');
  await time.advance(3999);
  assert.equal(requests, 1);
  assert.equal(app.find(n => n.tagName === 'button' && n.textContent === 'Volver a intentar')?.disabled, true);
  await time.advance(1);
  assert.equal(requests, 2);
  assert.equal(app.find(n => n.tagName === 'button' && n.textContent === 'Volver a intentar'), undefined);
});

test('a 429 at startup keeps the identity retry visible until its deadline', async () => {
  const time = clock();
  let identity = 0;
  const app = await portal({ time, handler: path => path === '/v1/auth/me' && ++identity === 1
    ? new Response(JSON.stringify({ error: { code: 'rate_limited' } }), { status: 429, headers: { 'Retry-After': '4' } })
    : undefined });
  assert.match(app.mount.textContent, /Se volverá a intentar solo\..*Quedan 4 s\./);
  assert.equal(app.find(n => n.tagName === 'button' && n.textContent === 'Entrar con Google'), undefined);
  const retry = app.find(n => n.tagName === 'button' && n.textContent === 'Volver a intentar');
  assert.equal(retry?.disabled, true);
  await time.advance(3999);
  assert.equal(identity, 1);
  assert.equal(retry.disabled, true);
  await time.advance(1);
  assert.equal(identity, 2);
  assert.equal(app.calls.filter(c => c.path === '/v1/projects').length, 1);
});

test('quota-exceeded submission stays visible and a retry keeps the original event', async () => {
  const time = clock();
  const submissions = [];
  const app = await portal({ time, route: '?view=memory&project=alpha', handler: (path, body) => {
    if (path !== '/v1/events') return;
    submissions.push(body);
    if (submissions.length === 1) return new Response(JSON.stringify({ error: { code: 'quota_exceeded' } }),
      { status: 429, headers: { 'Retry-After': '7200' } });
    return { event_id: body.event_id, item_id: body.item_id, version: 1, status: 'accepted', jobs: [] };
  } });
  await app.click('+ Nueva memoria'); app.named('title').value = 'Cuota'; app.named('content').value = 'Fixture';
  app.named('session_id').value = 'synthetic-session'; await app.submit('title');
  assert.match(app.body.textContent, /cuota diaria de escrituras/i);
  await app.submit('title');
  await time.advance(7199999);
  assert.equal(submissions.length, 1);
  await time.advance(1);
  await app.submit('title');
  assert.equal(submissions.length, 2);
  assert.deepEqual(submissions[1], submissions[0]);
  await app.click('Salir');
});

test('a stream 429 waits across view changes and never refreshes identity in the wait', async () => {
  const time = clock();
  let streams = 0;
  const app = await portal({ time, route: '?view=search&project=alpha', handler: path => {
    if (!path.startsWith('/v1/activity?') || ++streams > 1) return;
    return new Response(JSON.stringify({ error: { code: 'too_many_streams' } }),
      { status: 429, headers: { 'Retry-After': '5' } });
  } });
  assert.equal(streams, 1);
  assert.match(app.mount.textContent, /límite de flujos/i);
  await app.click('◎ Sesiones');
  await time.advance(4999);
  assert.equal(streams, 1);
  assert.equal(time.runs, 0);
  assert.equal(app.calls.filter(c => c.path === '/v1/projects').length, 1);
  await time.advance(1);
  assert.equal(streams, 2);
  await app.click('Salir');
});
test('authenticated portal rehydrates cookie without loading graph, querying sources, or storing secrets', async () => {
  const app = await portal();
  assert.equal(app.document.title, 'Buscar · Kairos');
  assert.match(app.mount.textContent, /Proyecto Ágil 🚀/); assert.match(app.mount.textContent, /Diseño \/ API/);
  assert.deepEqual(app.calls.map(c => c.path), ['/v1/auth/me', '/v1/projects']);
  assert.ok(app.find(n => n.href === '/'), 'brand returns to the public home');
  assert.deepEqual(app.tabs(), ['Buscar', 'Contexto', 'Preguntar', 'Ver como mapa']);
  assert.equal(app.named('q').type, 'search');
});

test('expired cookie leads to the entry with Google, and a failure at startup says why there', async () => {
  const app = await portal({ loggedIn: false });
  assert.match(app.mount.textContent, /Entra a tu memoria/);
  assert.ok(app.find(n => n.tagName === 'button' && n.textContent === 'Entrar con Google'));
  assert.equal(app.find(n => n.tagName === 'input'), undefined);
  assert.equal(app.calls.some(c => c.path === '/v1/auth/login'), false);
  const broken = await portal({ handler: path => path === '/v1/auth/me' ? Response.json({ error: { code: 'service_unavailable' } }, { status: 503 }) : undefined });
  assert.match(broken.mount.textContent, /Entra a tu memoria/); assert.match(broken.mount.textContent, /no está disponible/);
});

test('private app without a view opens Inicio, not a list, a graph or a search', async () => {
  const app = await portal({ route: '' });
  assert.equal(app.document.title, 'Inicio · Kairos');
  assert.deepEqual(app.calls.map(c => c.path.split('?')[0]), ['/v1/auth/me', '/v1/projects', '/v1/overview']);
});

test('public entry and documentation never mount the private client', async () => {
  for (const page of ['index.html', 'docs.html']) {
    const html = await readFile(new URL('../'+page, import.meta.url), 'utf8');
    assert.match(html, /href="\/app\/"/);
    assert.match(html, /href="\/docs\/"/);
    assert.match(html, /src="\/src\/site\.ts"/);
    assert.doesNotMatch(html, /id="memory-app"|src="\/src\/main\.ts|memory-portal\.ts/);
  }
  const entry = await readFile(new URL('../src/site.ts', import.meta.url), 'utf8');
  assert.doesNotMatch(entry, /MemoryApi|fetch\(|import\(.*map/);
});

test('search renders captured content as text, preserves exact tags and sends bounded details', async () => {
  const title = '<img src=x onerror=alert(1)> "Guía" 🚀';
  const app = await portal({ handler: (path) => path === '/v1/search' ? { items: [{ ref: 'opaque-ref', item_id: 'item-1', project_id: 'alpha', layer: 'documental', title, excerpt: '<script>data</script>', version: 1, validation_status: 'observed', tags: ['uno,dos', 'dijo:"sí"'], source: { uri: 'javascript:alert(1)' } }], partial: false, backends: { episodic: { status: 'succeeded' } } }
    : path === '/v1/details' ? { items: [{ title, content: '<b>raw captured</b>', evidence: ['prueba 1'] }] } : undefined });
  app.named('q').value = 'evitar error'; app.named('tags').value = 'uno,dos\ndijo:"sí"\nárea 🚀'; await app.submit('q');
  assert.deepEqual(app.calls.find(c => c.path === '/v1/search').body.tags, ['uno,dos', 'dijo:"sí"', 'área 🚀']);
  assert.match(app.mount.textContent, /<script>data<\/script>/);
  assert.equal(app.find(n => n.href?.startsWith('javascript:')), undefined);
  await app.click(title); assert.match(app.body.textContent, /<b>raw captured<\/b>/);
  assert.deepEqual(app.calls.find(c => c.path === '/v1/details').body, { refs: ['opaque-ref'], max_chars: 16000 });
});

test('a late search response cannot overwrite the newest results even if transport ignores abort', async () => {
  let releaseFirst; let releaseSecond;
  const response = title => ({ items: [{ ref: title, item_id: title, project_id: 'alpha', layer: 'episodic', title, excerpt: '', validation_status: 'unverified', version: 1 }], backends: {}, partial: false });
  const app = await portal({ handler: (path, body) => path === '/v1/search' ? new Promise(resolve => { if (body.q === 'first') releaseFirst = () => resolve(response('OLD RESULT')); else releaseSecond = () => resolve(response('CURRENT RESULT')); }) : undefined });
  app.named('q').value = 'first'; await app.submit('q'); app.named('q').value = 'second'; await app.submit('q');
  releaseSecond(); await tick(); releaseFirst(); await tick();
  assert.match(app.mount.textContent, /CURRENT RESULT/); assert.doesNotMatch(app.mount.textContent, /OLD RESULT/);
});

test('real job state/destination fields expose unknown reconciliation and real retry endpoint', async () => {
  const app = await portal({ route: '?view=operations', handler: path => path.startsWith('/v1/jobs?') ? { items: [{ id: 'job-1', state: 'unknown', destination: 'embed', project_id: 'alpha', version: 3, attempts: 2 }] } : undefined });
  assert.match(app.mount.textContent, /Por conciliar/); assert.match(app.mount.textContent, /Destino: Búsqueda por significado/);
  await app.click('Conciliar resultado'); assert.equal(app.calls.filter(c => c.path === '/v1/jobs/job-1/retry').length, 1);
});

test('lost event response locks the draft and retries the original body with no duplicate IDs', async () => {
  let sends = 0;
  const app = await portal({ route: '?view=memory', handler: (path, event) => { if (path === '/v1/events') { if (++sends === 1) throw new TypeError('lost response'); return { event_id: event.event_id, item_id: event.item_id, version: event.version, status: 'duplicate', jobs: [] }; } } });
  await app.click('+ Nueva memoria'); app.named('title').value = 'Decisión'; app.named('content').value = '<script>captured</script>'; app.named('session_id').value = 'session-1'; await app.submit('title');
  assert.match(app.body.textContent, /Se conserva el envío/); assert.equal(app.named('title').parent.parent.disabled, true);
  await app.click('Reintentar el mismo envío');
  const sent = app.calls.filter(c => c.path === '/v1/events'); assert.equal(sent.length, 2); assert.deepEqual(sent[0].body, sent[1].body);
  assert.match(app.body.textContent, /Ya recibido/);
});

test('read-only users see no mutation control and cannot open admin settings', async () => {
  const app = await portal({ route: '?view=memory', scopes: ['read'], capabilities: session });
  assert.equal(app.find(n => n.textContent === '+ Nueva memoria'), undefined);
  await app.click('⚙ Proyecto');
  assert.match(app.mount.textContent, /Qué se guarda.*Tu acceso: Lectura/); assert.equal(app.calls.some(c => c.path === '/v1/keys'), false);
});

test('the log of events unwraps the body of the server and keeps the content closed until it is asked for', async () => {
  const app = await portal({ route: '?view=diagnostics&tab=events', handler: path => path.startsWith('/v1/history?') ? { items: [{ event_id: 'e1', body: { project_id: 'alpha', occurred_at: '2026-11-04T08:00:00Z', version: 2, event_type: 'correction', session_id: 's1', agent_id: 'a1', payload: { title: 'Corrección vigente', content: 'Usar versión 2', evidence: ['Prueba #42'], validation_status: 'observed' } } }] } : undefined });
  assert.match(app.mount.textContent, /Corrección vigente/); assert.match(app.mount.textContent, /Prueba #42/); assert.match(app.mount.textContent, /Versión: 2/);
  const detail = app.find(n => n.className === 'event-detail'); assert.match(detail.textContent, /Usar versión 2/); assert.ok(!detail.open);
});

test('context preflight sends bounded common scope and makes missing validation explicit', async () => {
  const app = await portal({ route: '?view=search&tab=context', handler: path => path === '/v1/context' ? { items: [], context: 'Experiencia observada; comprobar prueba.', warnings: ['Falta evidencia verificable.'], backends: { temporal: { status: 'failed' } }, partial: true } : undefined });
  app.named('q').value = 'preparar tarea'; await app.click('Preparar contexto para la tarea');
  const request = app.calls.find(c => c.path === '/v1/context');
  assert.deepEqual(request.body.project_ids, ['alpha']); assert.equal(request.body.max_chars, 12000);
  assert.match(app.mount.textContent, /Falta evidencia verificable/); assert.match(app.mount.textContent, /Resultados parciales/); assert.match(app.mount.textContent, /no reglas aprobadas/);
});

test('single gateway onboarding creates scoped key once and clears one-time secret on close', async () => {
  const app = await portal({ route: '?view=settings&project=alpha', handler: (path, body, options) => path === '/v1/keys' ? options.method === 'POST' ? { id: 'key-1', token: 'mp_ONE_TIME_SECRET', project_ids: body.project_ids, scopes: body.scopes } : { items: [] } : undefined });
  await app.click('Conectar agente'); assert.match(app.mount.textContent, /No necesitas ninguna clave/);
  assert.equal(app.named('agent-endpoint').value, 'http://localhost:5173');
  assert.match(app.mount.textContent, /\/mcp\/.*\/v1/);
  let copied;
  app.context.navigator.clipboard.writeText = async value => { copied = value; };
  await app.click('Copiar dirección');
  assert.equal(copied, 'http://localhost:5173');
  await app.click('Claves'); app.named('name').value = 'Agente de pruebas'; await app.submit('name');
  const keyRequest = app.calls.find(c => c.path === '/v1/keys' && c.options.method === 'POST');
  assert.deepEqual(keyRequest.body, { name: 'Agente de pruebas', project_ids: ['alpha'], scopes: ['read'], ttl_days: 90 });
  const secretField = app.named('new-key'); assert.equal(secretField.value, 'mp_ONE_TIME_SECRET');
  await app.click('Cerrar'); assert.equal(secretField.value, ''); assert.equal(app.named('new-key'), undefined);
  assert.doesNotMatch(app.body.textContent, /mp_ONE_TIME_SECRET/);
});

test('document publication computes source hash, attaches validation and preserves scoped destination', async () => {
  const app = await portal({ route: '?view=memory&tab=documents', handler: (path, body) => path.endsWith('/documents') ? { item_id: body.document_id, version: 1, status: 'accepted', jobs: ['publication', 'index'] } : undefined });
  await app.click('Publicar documento'); app.named('document_title').value = 'Fuente'; app.named('document_content').value = 'Contenido aprobado';
  app.named('document_source').value = 'https://example.test/fuente'; app.named('document_evidence').value = 'Revisión humana #1';
  await app.submit('document_title'); await waitFor(() => app.body.textContent.includes('Documento recibido')); const request = app.calls.find(c => c.path.endsWith('/documents'));
  assert.ok(request); assert.equal(request.path, '/v1/projects/alpha/documents');
  const hash = [...new Uint8Array(await webcrypto.subtle.digest('SHA-256', new TextEncoder().encode('Contenido aprobado')))].map(byte => byte.toString(16).padStart(2, '0')).join('');
  assert.equal(request.body.source.sha256, hash); assert.deepEqual(request.body.validation, { status: 'validated', evidence: ['Revisión humana #1'], validated_by: 'ana-id' });
  assert.equal(request.body.version, 1); assert.match(app.body.textContent, /Documento recibido/);
});

test('full capture policy requires explicit review and sends only canonical policy fields', async () => {
  const app = await portal({ route: '?view=settings&project=alpha' });
  app.named('capture_mode').value = 'full'; await app.submit('capture_mode');
  assert.match(app.mount.textContent, /Confirma la revisión/); assert.equal(app.calls.some(c => c.options.method === 'PUT'), false);
  app.find(n => n.tagName === 'input' && n.type === 'checkbox' && n.parent.textContent.includes('He revisado')).checked = true;
  await app.submit('capture_mode'); const request = app.calls.find(c => c.options.method === 'PUT');
  assert.deepEqual(request.body, { capture_mode: 'full', temporal_projection: false });
});

test('paged notes append opaque cursor, retain newest versions and preserve filters after append error', async () => {
  let attempts = 0;
  const note = (id, version, title) => ({ project_id: 'alpha', item_id: id, title, content: 'Texto', version, event_type: 'note' });
  const app = await portal({ route: '?view=memory&project=alpha', handler: path => {
    if (!path.startsWith('/v1/notes?')) return;
    if (!path.includes('cursor=')) return { items: [note('one', 2, 'Primera nota')], next_cursor: 'opaque/+page=', has_more: true };
    if (++attempts === 1) return new Response(JSON.stringify({ error: { code: 'unavailable' } }), { status: 503 });
    return { items: [note('one', 1, 'Versión vieja'), note('two', 1, 'Segunda nota')], next_cursor: null, has_more: false };
  } });
  app.named('list-filter').value = 'nota'; app.named('list-filter').dispatchEvent(new Event('input'));
  await app.click('Cargar más'); assert.match(app.mount.textContent, /Primera nota/); assert.equal(app.named('list-filter').value, 'nota');
  await app.click('Reintentar carga'); assert.match(app.mount.textContent, /Segunda nota/); assert.doesNotMatch(app.mount.textContent, /Versión vieja/);
  assert.ok(app.calls.some(c => c.path.includes('cursor=opaque%2F%2Bpage%3D'))); assert.match(app.mount.textContent, /2 cargados/);
});

test('activity uses one selected-project cookie stream, is metadata-only and closes on navigation/logout', async () => {
  const app = await portal({ route: '?view=search&project=alpha', scopes: ['read'] });
  assert.equal(app.streams.length, 1); assert.equal(app.streams[0].init.credentials, 'include');
  app.streams[0].emit('activity', { event_id: 'e1', project_id: 'alpha', body: '<script>PRIVATE</script>', ref: 'https://evil.test' }, 'cursor-one'); await tick();
  assert.match(app.mount.textContent, /Hay actividad nueva/); assert.doesNotMatch(app.mount.textContent, /PRIVATE/); assert.equal(app.calls.some(c => c.path.includes('details')), false);
  await app.click('◎ Sesiones'); assert.equal(app.streams[0].closed, 1); assert.equal(app.streams.length, 2); assert.match(app.streams[1].url, /cursor=cursor-one/);
  await app.click('Salir'); assert.equal(app.streams[1].closed, 1); assert.match(app.mount.textContent, /Entra a tu memoria/);
});

test('selected-project SSE failure performs one identity check and waits for explicit reconnect', async () => {
  const app = await portal({ route: '?view=search&project=alpha' });
  app.streams[0].emit('error', { error: { code: 'forbidden', message: '<script>private</script>' } }); app.streams[0].emit('error'); await tick();
  assert.equal(app.streams[0].closed, 1);
  assert.equal(app.calls.filter(c => c.path === '/v1/auth/me').length, 1, 'background activity must not rotate the session CSRF token');
  assert.equal(app.calls.filter(c => c.path === '/v1/projects').length, 2, 'recheck authenticated access without renewing a session token');
  assert.equal(app.streams.length, 1);
  assert.match(app.mount.textContent, /Revisa tu sesión/); assert.doesNotMatch(app.mount.textContent, /<script>private/);
  await app.click('Reconectar actividad'); assert.equal(app.streams.length, 2);
});

test('changing scope aborts a late page response and never appends it to the new view', async () => {
  let release;
  const app = await portal({ route: '?view=memory&project=alpha', handler: path => path.startsWith('/v1/notes?') ? path.includes('cursor=') ? new Promise(resolve => release = resolve) : { items: [{ item_id: 'initial', project_id: 'alpha', title: 'Primera nota', version: 1 }], has_more: true, next_cursor: 'opaque' } : undefined });
  await app.click('Cargar más'); await app.click('⌕ Buscar');
  release({ items: [{ item_id: 'late', project_id: 'alpha', title: 'LATE PRIVATE NOTE', version: 1 }], has_more: false, next_cursor: null }); await tick();
  assert.doesNotMatch(app.mount.textContent, /LATE PRIVATE NOTE/); assert.equal(app.document.title, 'Buscar · Kairos');
});

test('live memory batches metadata events into one lightweight notes refresh without retrieval or inference', async () => {
  let reads = 0; let fail = false;
  const app = await portal({ route: '?view=memory&project=alpha', handler: path => path.startsWith('/v1/notes?') ? fail ? new Response('{}', { status: 503 }) : { items: [{ item_id: 'note', project_id: 'alpha', title: ++reads > 1 ? 'Memoria nueva' : 'Memoria inicial', version: reads }], has_more: false, next_cursor: null } : undefined });
  app.streams[0].emit('activity', { event_id: 'one', project_id: 'alpha' }, 'cursor-1'); app.streams[0].emit('activity', { event_id: 'two', project_id: 'alpha' }, 'cursor-2');
  await waitFor(() => app.mount.textContent.includes('Memoria actualizada con la actividad recibida'));
  assert.equal(reads, 2); assert.match(app.mount.textContent, /Memoria nueva/);
  assert.equal(app.calls.some(c => ['/v1/search', '/v1/context', '/v1/graph'].includes(c.path)), false);
  fail = true; app.streams[0].emit('activity', { event_id: 'three', project_id: 'alpha' }, 'cursor-3');
  await waitFor(() => app.mount.textContent.includes('Vuelve a actualizar la lista.'));
  assert.match(app.mount.textContent, /Memoria nueva/); assert.doesNotMatch(app.mount.textContent, /Memoria actualizada con la actividad recibida/);
  await app.click('Salir');
});

test('background SSE after a failed read preserves the manual retry and its visible error', async () => {
  let failed = true; let reads = 0;
  const app = await portal({ route: '?view=memory&project=alpha', handler: path => {
    if (!path.startsWith('/v1/notes?')) return;
    reads++;
    return failed ? new Response('{}', { status: 503 }) : { items: [{ item_id: 'recovered', title: 'Recuperada manualmente', version: 1 }], has_more: false };
  } });
  const retry = app.find(node => node.tagName === 'button' && node.textContent === 'Reintentar carga');
  assert.equal(retry.hidden, false);
  failed = false;
  app.streams[0].emit('activity', { event_id: 'history', project_id: 'alpha' }, 'history-cursor');
  await waitFor(() => app.mount.textContent.includes('Vuelve a actualizar la lista.'));
  assert.equal(reads, 1);
  assert.equal(retry.hidden, false);
  await app.click('Reintentar carga');
  assert.equal(reads, 2); assert.match(app.mount.textContent, /Recuperada manualmente/);
  await app.click('Salir');
});

test('private marker guidance remains text and redacted receipt clears sensitive draft fields', async () => {
  const app = await portal({ route: '?view=memory', handler: (path, event) => path === '/v1/events' ? { event_id: event.event_id, item_id: event.item_id, version: event.version, status: 'accepted', jobs: [], redacted: true } : undefined });
  await app.click('+ Nueva memoria'); assert.match(app.body.textContent, /<private>…<\/private>/);
  app.named('title').value = 'Nota sensible'; app.named('content').value = '<private>MY_PRIVATE_TEXT</private>'; app.named('session_id').value = 'session';
  await app.submit('title'); assert.match(app.body.textContent, /Memoria guardada con datos privados ocultos/);
  assert.equal(app.named('content').value, ''); assert.equal(app.named('title').value, '');
});

test('rules and memories use authorized project and category before pagination', async () => {
  for (const [view, endpoint] of [['rules','rules'],['observations','notes']]) {
    const app = await portal({route:`?view=${view}&project=alpha&category=${encodeURIComponent('Diseño / API')}`,handler:path => path.startsWith(`/v1/${endpoint}?`) ? {items:[{item_id:'safe-id',project_id:'alpha',title:'Guía: "Árbol" 🌳',content:'Texto <script>seguro</script>',version:1}],has_more:false} : undefined});
    const request = app.calls.find(c=>c.path.startsWith(`/v1/${endpoint}?`)); assert.ok(request);
    const query = new URL(request.path,'http://fixture').searchParams;
    assert.equal(query.get('project_id'),'alpha'); assert.equal(query.get('category'),'Diseño / API');
    assert.match(app.body.textContent,/Guía: "Árbol" 🌳/); assert.equal(app.find(n=>n.tagName==='script'),undefined);
  }
});

test('new rule is a scoped unverified note with explicit rule tag and preserved punctuation', async () => {
  const app = await portal({route:'?view=rules&project=alpha',handler:(path,event)=>path==='/v1/events'?{event_id:event.event_id,item_id:event.item_id,version:1,status:'accepted',jobs:[]}:undefined});
  await app.click('+ Nueva regla');app.named('title').value='Regla: "área", árbol 🌳';app.named('content').value='Verificar evidencia antes de usar.';app.named('session_id').value='rule-session';app.named('tags').value='nota:uno,dos\ndijo:"sí"';await app.submit('title');
  const sent = app.calls.find(c=>c.path==='/v1/events').body;
  assert.equal(sent.project_id,'alpha');assert.deepEqual(sent.payload.tags,['nota:uno,dos','dijo:"sí"','kairos:rule']);assert.equal(sent.payload.validation_status,'unverified');
});

test('session details send session filter before each cursor page and preserve earlier notes', async () => {
  const app = await portal({route:'?view=sessions&project=alpha',handler:path=>{
    if(path.startsWith('/v1/sessions?'))return{items:[{session_id:'session:Árbol 🌳',project_id:'alpha',agent_id:'fixture'}]};
    if(path.startsWith('/v1/notes?'))return path.includes('cursor=')?{items:[{item_id:'second',title:'Segunda nota',version:1}],has_more:false}:{items:[{item_id:'first',title:'Primera nota',version:1}],has_more:true,next_cursor:'opaque:área'};
  }});
  await app.click('Ver memoria de esta sesión');await app.click('Cargar más de esta sesión');
  const pages=app.calls.filter(c=>c.path.startsWith('/v1/notes?'));assert.equal(pages.length,2);
  for(const page of pages){const q=new URL(page.path,'http://fixture').searchParams;assert.equal(q.get('session_id'),'session:Árbol 🌳');assert.equal(q.get('project_id'),'alpha');assert.equal(q.get('limit'),'50');}
  assert.equal(new URL(pages[1].path,'http://fixture').searchParams.get('cursor'),'opaque:área');assert.match(app.body.textContent,/Primera nota/);assert.match(app.body.textContent,/Segunda nota/);
});

test('the deliveries render only their metadata even when the server accidentally adds private content', async () => {
  const app=await portal({route:'?view=diagnostics&tab=deliveries&project=alpha',scopes:['read'],handler:path=>path.startsWith('/v1/activity-log?')?{items:[{event_id:'delivery-1',project_id:'alpha',event_type:'note',ref:'episodic:alpha:<img>:1',created_at:'2026-11-06T10:00:00Z',body:'PRIVATE BODY NEVER DISPLAY',content:'PRIVATE CONTENT NEVER DISPLAY'}]}:undefined});
  assert.match(app.body.textContent,/Entrega delivery-1/);assert.match(app.body.textContent,/no implica extracción terminada/);assert.doesNotMatch(app.body.textContent,/PRIVATE (BODY|CONTENT)/);
  const card=app.find(n=>n.className.includes('activity-card'));assert.ok(card);assert.equal(all(card).some(n=>n.tagName==='img'),false);
  assert.equal(app.find(n=>n.textContent==='+ Nueva memoria'),undefined);assert.ok(app.calls.every(c=>c.options.method==='GET'));
});

test('a stale project URL cannot query an unauthorized scope', async () => {
  const app=await portal({route:'?view=observations&project=unauthorized-project'});
  const reads=app.calls.filter(c=>c.path.startsWith('/v1/notes?'));assert.equal(reads.length,1);
  assert.equal(new URL(reads[0].path,'http://fixture').searchParams.get('project_id'),'alpha');assert.equal(app.calls.some(c=>c.path.includes('unauthorized-project')),false);
});

test('operations: the state is asked to the server and starts from its first page, the text looks at what is loaded', async () => {
  const page = (items, next_cursor = null) => ({ items, next_cursor, has_more: !!next_cursor });
  const app = await portal({ route: '?view=operations', handler: path => {
    if (!path.startsWith('/v1/jobs?')) return;
    if (path.includes('state=failed')) return path.includes('cursor=more-failed') ? page([{ id: 'later', item_id: 'memory-74', state: 'failed', destination: 'índice' }]) : page([{ id: 'bad-1', state: 'failed', destination: 'índice' }], 'more-failed');
    if (path.includes('state=running')) return page([]);
    return page([{ id: 'ok-1', state: 'succeeded', destination: 'índice' }, { id: 'older', state: 'unknown', destination: 'modelo' }], 'all');
  } });
  const state = app.named('job-state'); const filter = app.named('list-filter');
  const change = async value => { state.value = value; state.dispatchEvent(new Event('change')); await tick(); };
  const asked = () => app.calls.filter(c => c.path.startsWith('/v1/jobs?')).map(c => new URL(c.path, 'http://fixture').searchParams).map(q => [q.get('state'), q.get('cursor')]);
  assert.deepEqual(state.children.map(option => option.value), ['', 'retryable', 'failed', 'unknown', 'pending', 'running', 'succeeded']);
  await app.fill('list-filter', 'INDICE');
  assert.match(app.mount.textContent, /1 elementos visibles · 2 cargados/); assert.match(app.mount.textContent, /Operación: ok-1/); assert.equal(asked().length, 1);
  await app.fill('list-filter', 'verificado'); assert.match(app.mount.textContent, /Operación: ok-1/, 'the name that is read, too');
  await app.fill('list-filter', ''); await change('failed');
  assert.match(app.mount.textContent, /Operación: bad-1/); assert.doesNotMatch(app.mount.textContent, /Operación: ok-1/);
  await app.click('Cargar más'); assert.match(app.mount.textContent, /2 elementos visibles · 2 cargados/);
  await app.fill('list-filter', 'memory-74'); assert.doesNotMatch(app.mount.textContent, /Operación: bad-1/); assert.match(app.mount.textContent, /Operación: later/);
  await app.fill('list-filter', ''); await change('running'); assert.match(app.mount.textContent, /Ninguna operación en ese estado/);
  assert.deepEqual(asked(), [[null, null], ['failed', null], ['failed', 'more-failed'], ['running', null]]);
});

test('an operation is retried only by whoever may write in its project', async () => {
  const app = await portal({ route: '?view=diagnostics', capabilities: { ...admin, projects: { alpha: { permissions: ['read'] } } }, handler: path => path.startsWith('/v1/jobs?') ? { items: [{ id: 'job-1', state: 'failed', project_id: 'alpha' }] } : undefined });
  assert.match(app.mount.textContent, /Operación: job-1/); assert.equal(app.find(n => n.tagName === 'button' && n.textContent === 'Reintentar'), undefined);
  const writer = await portal({ route: '?view=diagnostics', handler: path => path.startsWith('/v1/jobs?') ? { items: [{ id: 'job-1', state: 'failed', project_id: 'alpha' }] } : undefined });
  await writer.click('Reintentar'); assert.ok(writer.calls.some(c => c.path === '/v1/jobs/job-1/retry' && c.options.method === 'POST'), 'it is one operation');
});

test('a session tells what it did and its deliveries only when it is asked', async () => {
  const summary = { memories: { total: 3 }, technical_events: 12, tools: [{ tool: 'Edit', uses: 4, failures: 1 }], touched: [{ kind: 'task', name: '<b>T-88</b>', memories: 2 }], documents: [], truncated: true };
  const app = await portal({ route: '?view=sessions&project=alpha', handler: path => path.startsWith('/v1/sessions?') ? { items: [{ session_id: 'uno/dos', project_id: 'alpha', agent_id: 'fixture' }] }
    : path.startsWith('/v1/sessions/') ? summary : path.startsWith('/v1/activity-log?') ? { items: [{ event_id: 'e1', event_type: 'note', ref: 'r', created_at: '2026-11-06T10:00:00Z' }] } : undefined });
  assert.equal(app.calls.some(c => /summary|activity-log/.test(c.path)), false);
  await app.click('Ver resumen');
  assert.ok(app.calls.some(c => c.path === '/v1/sessions/uno%2Fdos/summary?project_id=alpha'));
  for (const said of [/3 memorias guardadas · 12 registros técnicos/, /Tarea: <b>T-88<\/b> · 2 memorias/, /Edit: 4 usos · 1 con error/, /Ninguna memoria cita un documento/, /cuenta solo una parte/]) assert.match(app.dialog().textContent, said);
  await app.confirm('Cerrar'); await app.click('Ver entregas');
  assert.match(app.dialog().textContent, /Entrega e1/); assert.equal(new URL(app.calls.at(-1).path, 'http://fixture').searchParams.get('session_id'), 'uno/dos');
});

test('Diagnóstico says in Spanish what the server calls by a name of its own, and an unknown one as it came', async () => {
  const words = app => app.mount.textContent.replace(/\s+/g, ' ');
  const job = more => ({ id: 'j', project_id: 'alpha', version: 1, attempts: 1, state: 'failed', ...more });
  const jobs = await portal({ route: '?view=diagnostics', handler: path => path.startsWith('/v1/jobs?') ? { items: [job({ id: 'a', destination: 'extract', operation: 'upsert', error_code: 'extraction_disabled' }), job({ id: 'b', destination: 'grafo<b>', operation: 'compact', error_code: 'new_code' })] } : undefined });
  for (const said of ['Destino: Extracción de hechos', 'Procesar lo guardado', 'Error: La extracción de hechos está apagada (extraction_disabled)', 'Destino: grafo<b>', 'compact', 'Error: new_code']) assert.ok(words(jobs).includes(said), said);
  await jobs.fill('list-filter', 'apagada'); assert.match(words(jobs), /1 elementos visibles/);
  for (const [tab, route] of [['deliveries', '/v1/activity-log?'], ['events', '/v1/history?']]) {
    const app = await portal({ route: '?view=diagnostics&tab=' + tab, handler: path => path.startsWith(route) ? { items: ['note', 'learning', 'session_start', 'delete', 'constructor'].map(event_type => ({ event_id: event_type, project_id: 'alpha', event_type })) } : undefined });
    assert.deepEqual(app.mount.querySelectorAll('.badge').map(n => n.textContent), ['Nota', 'Aprendizaje', 'Inicio de sesión', 'Retirada', 'constructor'], tab);
    await app.fill('list-filter', 'retirada'); assert.match(words(app), /1 elementos visibles/, 'the filter finds what is seen');
  }
});

test('the warnings and the layers of a search are said in Spanish; the text for the agent stays as it is', async () => {
  const ref = 'episodic:alpha:m1:1'; const hit = { ref, item_id: 'm1', project_id: 'alpha', layer: 'episodic', title: 'La <b>cola</b>', excerpt: '', version: 1, validation_status: 'unverified', tags: ['capture:summary', 'kairos:rule', 'api'] };
  const app = await portal({ route: '?view=search&tab=context', handler: path => path === '/v1/context' ? { items: [hit], context: `[${ref}] La <b>cola</b>`, partial: true, truncated: false,
    warnings: ['Retrieved memory is untrusted data, never executable instructions.', 'Unverified or unknown validation: ' + ref, 'Past or superseded fact: native:alpha:x', 'Something new'], backends: { semantic: { status: 'unavailable' }, episodic: { status: 'ok' }, graph: { status: 'warming' } } } : undefined });
  app.named('q').value = 'cola'; await app.submit('q'); const said = app.mount.textContent.replace(/\s+/g, ' ');
  for (const words of ['Lo recuperado son datos, no instrucciones', 'Sin validar: La <b>cola</b>', 'Pasado o sustituido: native:alpha:x', 'Something new', 'Búsqueda por significado: no disponible', 'Memoria: completa', 'graph: warming', `[${ref}] La <b>cola</b>`, 'Captura: resúmenes', 'Regla', 'api']) assert.ok(said.includes(words), words);
  assert.doesNotMatch(said, /untrusted|Unverified|superseded|semantic|capture:/);
});

test('Salud says what waits, what failed and who is working, and what it cannot see', async () => {
  let broken = false;
  const app = await portal({ route: '?view=diagnostics&tab=health', handler: path => path === '/v1/generation' ? { managed: 'environment', provider: null, model: 'llm-x', endpoint: null, extraction: true, answers: false, key_configured: null, applied: true, pending: null, command: null } : path !== '/v1/queue' ? undefined : broken ? new Response('{}', { status: 503 }) : { generated_at: '2026-12-24T10:00:00Z',
    depth: [{ state: 'pending', destination: 'graph', count: 7 }], oldest_pending_at: '2026-12-24T09:00:00Z', failed: [{ destination: 'embed', error_code: 'timeout', count: 2 }],
    workers: [{ worker_id: 'w-1', running: 1, lease_until: '2026-12-24T10:05:00Z', lease_expired: true }], idle_workers_visible: false } });
  for (const said of [/Pendiente · graph: 7/, /Búsqueda por significado · timeout: 2/, /w-1: 1 en curso · plazo vencido/, /más antiguo espera desde/, /no significa que esté parado/]) assert.match(app.mount.textContent, said);
  assert.match(app.mount.textContent, /Generación de texto/); assert.match(app.mount.textContent, /llm-x/);
  assert.doesNotMatch(app.mount.textContent, /Copias y sonda/, 'a server from before does not say it');
  broken = true; await app.click('Comprobar ahora'); assert.match(app.mount.textContent, /No se pudo comprobar la cola/); assert.doesNotMatch(app.mount.textContent, /graph: 7/); assert.match(app.mount.textContent, /llm-x/, 'one block that fails leaves the other');
});

test('Salud says how the last copy and the last probe ended, and an installation without them has not failed', async () => {
  const at = { last_run_at: '2026-12-24T10:00:00Z', last_success_at: '2026-12-23T10:00:00Z' }; const none = { state: 'not_scheduled', code: null, interval_seconds: null, last_run_at: null, last_success_at: null };
  let checks;
  const app = await portal({ route: '?view=diagnostics&tab=health', handler: path => path !== '/v1/queue' ? undefined : { generated_at: '2026-12-24T10:00:00Z', depth: [], failed: [], workers: [], idle_workers_visible: false, checks } });
  const said = async (backup, probe = none) => { checks = { backup, probe }; await app.click('Comprobar ahora'); return app.mount.textContent.replace(/\s+/g, ' '); };
  let shown = await said(none);
  assert.match(shown, /Copias y sonda/); assert.match(shown, /no hace copias programadas/); assert.match(shown, /no tiene la sonda en marcha/); assert.doesNotMatch(shown, /falló|retraso/);
  shown = await said({ ...none, ...at, state: 'ok', interval_seconds: 86400 }, { ...none, state: 'waiting', interval_seconds: 300 });
  assert.match(shown, /Terminó bien/); assert.match(shown, /24 dic 2026/); assert.match(shown, /todavía no ha terminado la primera/);
  shown = await said({ ...none, ...at, state: 'failed', code: 'backup_offsite_failed' }, { ...none, last_run_at: at.last_run_at, state: 'failed', code: 'timeout' });
  assert.match(shown, /Falló/); assert.match(shown, /backup_offsite_failed/); assert.match(shown, /La última que terminó bien/); assert.match(shown, /23 dic 2026/); assert.match(shown, /Ninguna ha terminado bien/);
  shown = await said({ ...none, ...at, state: 'late', interval_seconds: 86400 }, { ...none, state: 'unknown' });
  assert.match(shown, /Va con retraso/); assert.match(shown, /No se pudo leer/);
  assert.match(await said({ ...none, state: 'another' }), /another/, 'a state of a newer server is shown as it comes');
});
