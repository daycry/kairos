// «Proyecto › Captura» (T-91): what a project keeps, and the extraction of the server (DC-16, CA-05).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { tick } from './boundary-dom.mjs';
import { leaving, session } from './portal-fixture.mjs';
import { both, caps, everything, failed, open, words } from './project-fixture.mjs';

test('Captura says when the server does not extract, and only the general administrator gets the way to change it', async () => {
  const off = { server_enabled: false, pending_jobs: 0, disabled_jobs: 3 };
  let app = await open('capture', { extraction: off });
  assert.match(words(app.mount), /Este servidor no extrae hechos del texto.*solo.*los que envíen los agentes.*3 .*esperan.*quien administra Kairos/); assert.equal(app.button('Abrir Diagnóstico → Salud'), undefined); assert.equal(app.button('Extraer ahora'), undefined, 'it would be a 409');
  app = await open('capture', { extraction: off, capabilities: caps({ actions: [...session.actions, 'projects.create', 'users.list'] }) }); await app.click('Abrir Diagnóstico → Salud'); assert.match(app.addresses.at(-1), /view=diagnostics&tab=health/);
});

test('with the extraction on there is no warning, and what stayed behind is extracted with a button', async () => {
  let app = await open('capture'); assert.doesNotMatch(words(app.mount), /no extrae hechos/); assert.equal(app.button('Extraer ahora'), undefined);
  let left = 3; const extraction = { server_enabled: true, pending_jobs: 0, get disabled_jobs() { return left; } };
  app = await open('capture', { extraction, handler: path => { if (path.endsWith('/extraction/reprocess')) { left = 0; return { project_id: 'alpha', reprocessed: 3 }; } } });
  await app.click('Extraer ahora'); assert.ok(app.calls.some(call => call.path === '/v1/projects/alpha/extraction/reprocess' && call.options.method === 'POST')); assert.match(words(app.mount), /En marcha: 3/); assert.equal(app.button('Extraer ahora'), undefined);
  app = await open('capture', { extraction: { server_enabled: true, pending_jobs: 0, disabled_jobs: 1 }, handler: path => path.endsWith('/reprocess') ? failed(409, 'conflict') : undefined });
  await app.click('Extraer ahora'); assert.match(words(app.mount), /ha dejado de extraer/); assert.doesNotMatch(words(app.mount), /versión o el identificador/);
});

test('each kind of capture says what it does before it is saved', async () => {
  const app = await open('capture'); assert.match(words(app.mount), /no las conversaciones/);
  const mode = app.named('capture_mode'); mode.value = 'off'; mode.dispatchEvent(new Event('change')); assert.match(words(app.mount), /No se guarda nada nuevo.*sigue ahí/);
});

test('the confirmation of full content is only there with full content, and it is asked again when it comes back', async () => {
  const app = await open('capture'); const consent = () => app.find(node => node.tagName === 'label' && /consentimiento explícito/.test(node.textContent)); const mode = app.named('capture_mode');
  const choose = value => { mode.value = value; mode.dispatchEvent(new Event('change')); };
  assert.equal(consent(), undefined); choose('full'); assert.ok(consent());
  await app.click('Guardar política'); assert.match(words(app.mount), /Confirma la revisión del consentimiento/); assert.equal(app.calls.some(call => call.path.endsWith('/policy') && call.options.method === 'PUT'), false);
  const box = app.find(node => node.type === 'checkbox' && node.parentElement === consent()) ?? consent().children[0]; box.checked = true;
  choose('summary'); assert.equal(consent(), undefined); assert.doesNotMatch(words(app.mount), /Confirma la revisión/); choose('full'); assert.equal(consent().children[0].checked, false);
  consent().children[0].checked = true; await app.click('Guardar política'); assert.equal(app.calls.filter(call => call.path.endsWith('/policy') && call.options.method === 'PUT').length, 1);
});

test('whoever does not administer the project reads what it keeps and its own access, without a control', async () => {
  const app = await open('capture', { project: 'beta' });
  assert.match(words(app.mount), /Beta.*La captura está desactivada.*Tu acceso: Lectura.*Para cambiarlo o salir, pídeselo a quien administra el proyecto/); assert.equal(app.named('capture_mode'), undefined, 'the form of another project is not shown under this one');
  assert.equal(app.calls.some(call => call.path.endsWith('/policy')), false);
});

test('the browser checks the identifier: it reads the pattern with the flag `v`, and without a valid one it checks nothing', async () => {
  const app = await open('capture'); const pattern = new RegExp(`^(?:${app.named('id').pattern})$`, 'v');
  for (const id of ['tienda', 'tienda-1_b', '9']) assert.match(id, pattern); for (const id of ['Tienda', '-tienda', 'mi tienda', 'año', 'a'.repeat(65)]) assert.doesNotMatch(id, pattern);
});

test('whoever only takes part may leave, after it says what is lost; a refusal leaves everything as it was', async () => {
  let projects = both; let refuse = true; const capabilities = caps({ projects: { alpha: { permissions: everything }, beta: { permissions: ['read'], leave: true } } });
  const app = await open('capture', { project: 'beta', capabilities, handler: (path, _body, { method }) => {
    if (path === '/v1/projects/beta/members/ana-id' && method === 'DELETE') { if (refuse) return failed(403, 'forbidden'); projects = [both[0]]; return { project_id: 'beta', actor_id: 'ana-id', removed: true }; }
    if (path === '/v1/projects') return { projects };
  } });
  assert.match(words(app.mount), /Para cambiarlo, pídeselo a quien administra el proyecto/); await app.click('Salir del proyecto'); assert.match(words(app.dialog()), /Dejarás de ver.*Beta.*tus agentes y tokens.*Lo que has guardado se queda.*tendrá que darte acceso/);
  await app.confirm('Cerrar'); assert.equal(app.calls.some(call => call.options.method === 'DELETE'), false);
  await app.click('Salir del proyecto'); await app.confirm('Confirmar'); assert.match(words(app.mount), /Tu acceso no permite/); assert.equal(app.button('Salir del proyecto').disabled, false);
  refuse = false; await app.click('Salir del proyecto'); await app.confirm('Confirmar'); assert.match(words(app.mount), /Has salido de.*Beta/); assert.doesNotMatch(app.addresses.at(-1), /beta/);
  assert.equal((await open('capture', { project: 'beta' })).button('Salir del proyecto'), undefined, 'only when the server says that it may');
});

test('leaving, or making a project, is said as done when the page cannot be read again', async () => {
  let done = false; const handler = (path, _body, { method }) => {
    if (method === 'DELETE' || method === 'POST') { done = true; return { removed: true }; }
    if (done && path === '/v1/auth/me') return failed(503, 'service_unavailable');
  };
  let app = await open('capture', { project: 'beta', handler, capabilities: caps({ projects: { alpha: { permissions: everything }, beta: { permissions: ['read'], leave: true } } }) });
  await app.click('Salir del proyecto'); await app.confirm('Confirmar'); assert.match(words(app.mount), /Hecho, pero no se pudo actualizar la página/); assert.equal(app.button('Salir del proyecto').disabled, true);
  done = false; app = await open('capture', { handler }); await app.fill('id', 'nuevo'); await app.fill('title', 'Nuevo'); await app.click('Crear proyecto');
  assert.match(words(app.mount), /Hecho, pero no se pudo actualizar la página/); assert.equal(app.button('Crear proyecto').disabled, true);
});

test('a new project says what the capture is, and keeps what was chosen there', async () => {
  const made = async (choose, { refuse } = {}) => {
    let projects = both; const sent = []; const app = await open('capture', { handler: (path, body, { method }) => {
      if (path === '/v1/projects' && method === 'POST') { sent.push([path, body]); projects = [...both, { id: body.id, title: body.title, capture_mode: 'off' }]; return projects.at(-1); }
      if (path === '/v1/projects') return { projects };
      if (path === '/v1/projects/nuevo/policy' && method === 'PUT') { if (refuse) return failed(refuse, 'forbidden'); sent.push([path, body]); projects.at(-1).capture_mode = body.capture_mode; return body; }
      if (path.endsWith('/capture-policy')) return { capture_mode: 'off', extraction: { server_enabled: true, pending_jobs: 0, disabled_jobs: 0 } };
    } });
    await app.fill('id', 'nuevo'); await app.fill('title', 'Nuevo'); await choose?.(app); await app.click('Crear proyecto'); return { app, sent };
  };
  const pick = value => app => { const mode = app.named('new-capture'); mode.value = value; mode.dispatchEvent(new Event('change')); };
  const consent = app => app.find(node => node.tagName === 'label' && /consentimiento explícito/.test(node.textContent));
  const start = await open('capture'); assert.equal(start.named('new-capture').value, 'off'); assert.match(words(start.mount), /La captura decide qué guardan los agentes.*si un agente intenta guardar algo, el servidor lo rechaza/);
  const off = await made(); assert.deepEqual(off.sent.map(([path]) => path), ['/v1/projects']); assert.match(words(off.app.mount), /Proyecto creado.*no podrán guardar nada hasta que la actives/);
  const some = await made(pick('summary')); assert.deepEqual(some.sent.at(-1), ['/v1/projects/nuevo/policy', { capture_mode: 'summary', temporal_projection: false }]); assert.match(words(some.app.mount), /Proyecto creado.*ya pueden guardar/);
  // Full content asks the same as the page of the capture, before anything is made.
  const full = await made(pick('full')); assert.deepEqual(full.sent, []); assert.match(words(full.app.mount), /Confirma la revisión del consentimiento/);
  consent(full.app).children[0].checked = true; await full.app.click('Crear proyecto'); assert.equal(full.sent.at(-1)[1].capture_mode, 'full');
  // The project is made: a refusal of the second step is told in its page, and does not make another one.
  const half = await made(pick('summary'), { refuse: 403 }); assert.match(half.app.addresses.at(-1), /project=nuevo/); assert.match(words(half.app.mount), /Proyecto creado, pero la captura sigue desactivada/); assert.equal(half.sent.length, 1);
});

test('a new project opens, ready to choose what it keeps; without room there is no form', async () => {
  let projects = both; const app = await open('capture', { projects: both, handler: (path, body, options) => {
    if (path === '/v1/projects' && options.method === 'POST') { projects = [...both, { id: body.id, title: body.title, capture_mode: 'off' }]; return projects.at(-1); }
    if (path === '/v1/projects') return { projects };
    if (path.endsWith('/capture-policy')) return { capture_mode: 'off', extraction: { server_enabled: true, pending_jobs: 0, disabled_jobs: 0 } };
  } });
  await app.fill('id', 'nuevo'); await app.fill('title', 'Nuevo'); await app.click('Crear proyecto'); assert.match(app.addresses.at(-1), /project=nuevo/); assert.match(words(app.mount), /Proyecto creado/);
  const full = await open('capture', { capabilities: caps({ project_quota: { used: 10, limit: 10 } }) }); assert.equal(full.named('id'), undefined); assert.match(words(full.mount), /10 de 10 proyectos/);
});

/** A server that makes projects. `post` and `put`: what happens with the answer; a lost one is of something done. */
async function maker({ post = () => undefined, put = () => undefined, policy = () => undefined, list = () => undefined, me = () => undefined, taken = [] } = {}) {
  const made = new Map(); const posts = []; const app = await open('capture', { handler: (path, body, { method }) => {
    if (path === '/v1/projects' && method === 'POST') { posts.push(body); if (made.has(body.id) || taken.includes(body.id)) return failed(409, 'conflict'); return post(body, () => made.set(body.id, { ...body, capture_mode: 'off' })) ?? (made.set(body.id, { ...body, capture_mode: 'off' }), body); }
    if (path === '/v1/auth/me') return me();
    if (path === '/v1/projects') return list() ?? { projects: [...both, ...[...made.values()].map(({ id, title, capture_mode }) => ({ id, title, capture_mode }))] };
    const id = /^\/v1\/projects\/(.+)\/policy$/.exec(path)?.[1]; const project = made.get(id); if (!project) return;
    if (method === 'PUT') { const apply = () => { project.capture_mode = body.capture_mode; }; return put(apply) ?? (apply(), body); }
    return policy() ?? { capture_mode: project.capture_mode, temporal_projection: false };
  } });
  await app.fill('id', 'nuevo'); await app.fill('title', 'Nuevo'); const mode = app.named('new-capture'); mode.value = 'summary'; mode.dispatchEvent(new Event('change')); return { app, made, posts };
}
const lost = () => { throw new TypeError('lost'); };
test('a capture whose answer is lost says what the project really has, and nothing that is not known', async () => {
  const says = async options => { const { app } = await maker(options); await app.click('Crear proyecto'); await tick(); return words(app.mount); };
  for (const answer of [lost, () => failed(503, 'service_unavailable')]) {
    assert.match(await says({ put: apply => { apply(); return answer(); } }), /Proyecto creado\. Los agentes ya pueden guardar en él/); assert.match(await says({ put: answer }), /Proyecto creado, pero la captura sigue desactivada\..*Elígela otra vez aquí/);
  }
  // After a limit nothing can be asked until it passes.
  const limited = await maker({ put: () => Response.json({ error: { code: 'rate_limited' } }, { status: 429, headers: { 'Retry-After': '1' } }) }); await limited.app.click('Crear proyecto'); await new Promise(resolve => setTimeout(resolve, 1200)); await tick(); assert.match(words(limited.app.mount), /pero la captura sigue desactivada/);
  const blind = await says({ put: apply => { apply(); return lost(); }, policy: lost }); assert.match(blind, /Proyecto creado\. No sabemos si la captura se activó; compruébalo aquí/); assert.doesNotMatch(blind, /sigue desactivada/);
});
test('a project whose answer is lost is looked for, and what was chosen is applied to it', async () => {
  const there = await maker({ post: (_, keep) => { keep(); return lost(); } }); await there.app.click('Crear proyecto'); await tick();
  assert.equal(there.made.get('nuevo').capture_mode, 'summary'); assert.match(words(there.app.mount), /Proyecto creado\. Los agentes ya pueden guardar/); assert.equal(there.posts.length, 1);
  // It cannot be read either: trying again finds it, instead of saying that the name is taken.
  let blind = false; const later = await maker({ post: (_, keep) => { keep(); return lost(); }, list: () => blind ? lost() : undefined }); blind = true; await later.app.click('Crear proyecto'); await tick();
  assert.match(words(later.app.mount), /No sabemos si el proyecto se creó/); blind = false; await later.app.click('Crear proyecto'); await tick();
  assert.equal(later.made.get('nuevo').capture_mode, 'summary'); assert.match(words(later.app.mount), /Proyecto creado\. Los agentes ya pueden guardar/);
  // It was not made: the same as always. And a name of somebody else is still taken.
  const never = await maker({ post: lost }); await never.app.click('Crear proyecto'); await tick(); assert.doesNotMatch(words(never.app.mount), /Proyecto creado|No sabemos/); assert.equal(never.app.button('Crear proyecto').disabled, false);
  const taken = await maker({ taken: ['nuevo'] }); await taken.app.click('Crear proyecto'); await tick(); assert.match(words(taken.app.mount), /Ya hay un proyecto con ese identificador/);
});
test('whoever has left the page is told how the new project ended, with its name and where to look', async () => {
  const leaves = async options => { let go; const gate = new Promise(resolve => { go = resolve; }); const slow = answer => async (...args) => { await gate; return answer?.(...args); };
    const { app } = await maker(options(slow)); const sending = app.click('Crear proyecto'); await tick(); app.find(node => node.dataset?.view === 'search').dispatchEvent(new Event('click')); await tick(); go(); await sending; await tick();
    assert.equal(app.document.title.includes('Buscar'), true, 'and stays where it is'); return words(app.find(node => node.className === 'live-status')); };
  assert.match(await leaves(slow => ({ put: slow(() => failed(403, 'forbidden')) })), /Proyecto «\s*Nuevo\s*»: creado, pero la captura sigue desactivada\..*Elígela otra vez en Proyecto › Captura/);
  assert.match(await leaves(slow => ({ put: slow(lost), policy: lost })), /No sabemos si la captura se activó; compruébalo en Proyecto › Captura/);
  assert.match(await leaves(slow => ({ post: slow((_, keep) => { keep(); return lost(); }) })), /Proyecto «\s*Nuevo\s*»: creado\. Los agentes ya pueden guardar/);
  assert.match(await leaves(slow => ({ post: slow(lost) })), /Proyecto «\s*Nuevo\s*»: no se ha creado/);
});
const go = async (app, view) => { app.find(node => node.dataset?.view === view).dispatchEvent(new Event('click')); await tick(); };
const menu = app => app.mount.querySelectorAll('summary').map(node => node.textContent); const said = app => words(app.find(node => node.className === 'live-status'));
/** A maker whose POST waits: `end` lets it finish. */
async function slow(options = {}) { let end; const gate = new Promise(resolve => { end = resolve; }); const all = await maker({ ...options, post: async (body, keep) => { await gate; if (options.post) return options.post(body, keep); keep(); return body; } }); return { ...all, end }; }
test('a project that ends in another view is in the menu, and what is written there stays', async () => {
  const { app, end } = await slow(); const sending = app.click('Crear proyecto'); await tick(); await go(app, 'search'); await app.fill('q', 'a medio escribir'); const field = app.named('q'); field.focus();
  const beta = app.mount.querySelectorAll('details').find(node => /Beta/.test(node.textContent)); beta.open = true; assert.equal(leaving(app), true, 'it is on its way'); end(); await sending; await tick();
  assert.deepEqual(menu(app).filter(name => name === 'Nuevo'), ['Nuevo']); assert.equal(app.named('q'), field, 'the view is not drawn again'); assert.equal(field.value, 'a medio escribir'); assert.equal(app.document.activeElement, field); assert.equal(leaving(app), false);
  assert.equal(app.mount.querySelectorAll('details').find(node => /Beta/.test(node.textContent)).open, true); assert.match(said(app), /creado\. Los agentes ya pueden guardar/);
  await go(app, 'project'); assert.equal(app.named('id').value, '');
});
test('the focus stays on its button when the list of projects is drawn again', async () => {
  const { app, end } = await slow(); const sending = app.click('Crear proyecto'); await tick(); await go(app, 'search'); const whole = () => app.mount.querySelectorAll('details').find(node => /Beta/.test(node.textContent)).querySelectorAll('button')[0];
  const before = whole(); before.focus(); end(); await sending; await tick(); assert.notEqual(whole(), before); assert.equal(app.document.activeElement, whole());
});
test('a project that ends when another account has entered in this browser is not told to that one', async () => {
  let other = false; const { app, end } = await slow({ me: () => other ? { actor: { id: 'bea-id', username: 'Bea', scopes: [], project_ids: [] }, csrf_token: 'csrf', capabilities: caps() } : undefined });
  const sending = app.click('Crear proyecto'); await tick(); await go(app, 'search'); other = true; end(); await sending; await tick(); assert.match(said(app), /ha entrado otra cuenta/); assert.doesNotMatch(said(app), /Nuevo/); assert.match(words(app.mount), /Bea/);
});
test('a project that nobody knows whether it was made is not forgotten with its form: coming back goes on with the same one', async () => {
  let blind = false; const { app, end, posts, made } = await slow({ post: (_, keep) => { keep(); blind = true; return lost(); }, list: () => blind ? lost() : undefined });
  const sending = app.click('Crear proyecto'); await tick(); await go(app, 'search'); end(); await sending; await tick(); assert.match(said(app), /no sabemos si se creó\. Vuelve a Proyecto › Captura/); assert.equal(leaving(app), true);
  await go(app, 'project'); assert.match(words(app.mount), /No sabemos si el proyecto se creó/); assert.deepEqual(['id', 'title', 'new-capture'].map(name => app.named(name).value), ['nuevo', 'Nuevo', 'summary']);
  blind = false; await app.click('Crear proyecto'); await tick(); assert.match(words(app.mount), /Proyecto creado\. Los agentes ya pueden guardar/); assert.equal(made.size, 1); assert.equal(posts.length, 2); assert.ok(menu(app).includes('Nuevo')); assert.equal(leaving(app), false);
});
test('from another view a lost answer is looked at twice before saying that nobody knows', async () => {
  let blind = false; const { app, end } = await slow({ post: (_, keep) => { keep(); blind = true; return lost(); }, list: () => { if (!blind) return undefined; blind = false; return lost(); } });
  const sending = app.click('Crear proyecto'); await tick(); await go(app, 'search'); end(); await sending; await tick(); assert.match(said(app), /creado\. Los agentes ya pueden guardar/); assert.ok(menu(app).includes('Nuevo')); assert.equal(leaving(app), false);
});
test('while a project is being made there is no other form, and then there is', async () => {
  const { app, end } = await slow(); const sending = app.click('Crear proyecto'); await tick(); await go(app, 'search'); await go(app, 'project'); assert.equal(app.named('id'), undefined); assert.match(words(app.mount), /Se está creando el proyecto «\s*Nuevo\s*»/);
  end(); await sending; await tick(); assert.equal(app.named('id').value, ''); assert.match(said(app), /creado/); assert.ok(menu(app).includes('Nuevo'));
});
test('whoever leaves while the page is read again finds the project too', async () => {
  let hold = false; let release; const { app } = await maker({ list: () => { if (!hold) return undefined; hold = false; return new Promise(resolve => { release = () => resolve(undefined); }); }, put: () => { hold = true; } });
  const sending = app.click('Crear proyecto'); await tick(); assert.ok(release); await go(app, 'search'); release(); await sending; await tick(); assert.match(said(app), /Proyecto «\s*Nuevo\s*»: creado/); assert.ok(menu(app).includes('Nuevo')); assert.equal(app.document.title.includes('Buscar'), true);
});
test('a name corrected between two tries: it is said with which one the project was made', async () => {
  let blind = false; const { app, made } = await maker({ post: (_, keep) => { keep(); blind = true; return lost(); }, list: () => blind ? lost() : undefined });
  await app.fill('title', 'Nuebo'); await app.click('Crear proyecto'); await tick(); blind = false; await app.fill('title', 'Nuevo'); await app.click('Crear proyecto'); await tick();
  assert.equal(made.get('nuevo').title, 'Nuebo'); assert.match(said(app), /Proyecto creado con el nombre «\s*Nuebo\s*», el de un intento anterior\. Los agentes ya pueden/);
});
test('leaving asks while a project or a policy has no answer, and not for what is only written', async () => {
  let blind = false; let first = true; const { app } = await maker({ post: () => { blind = first; first = false; return lost(); }, list: () => blind ? lost() : undefined }); assert.equal(leaving(app), false);
  await app.click('Crear proyecto'); await tick(); assert.equal(leaving(app), true); await app.click('Crear proyecto'); await tick(); assert.equal(leaving(app), false, 'it was looked at, and it is not there');
  const page = await open('capture', { handler: (path, body, { method }) => path.endsWith('/policy') && method === 'PUT' ? body.capture_mode === 'off' ? failed(403, 'forbidden') : body.temporal_projection ? body : failed(503, 'x') : undefined });
  const save = async (mode, facts) => { page.named('capture_mode').value = mode; page.boxes()[0].checked = facts; await page.click('Guardar política'); return leaving(page); };
  assert.deepEqual([await save('summary', false), await save('off', false), await save('summary', false), await save('summary', true)], [true, false, true, false]);
});
test('pressing twice makes one project', async () => {
  let release; const { app, posts } = await maker({ post: () => new Promise(resolve => { release = () => resolve(undefined); }) });
  const one = app.submit('id'); const two = app.submit('id'); await tick(); assert.equal(posts.length, 1); release(); await one; await two; assert.equal(posts.length, 1);
});

/** «Captura» with this use of the project, or with what the server answers instead. */
const withUse = async (found, more = {}) => {
  const app = await open('capture', { capabilities: caps({ features: { observation_state: true, usage: true } }), handler: path => /^\/v1\/projects\/[a-z]+\/usage\?days=30$/.test(path) ? found instanceof Response ? found : { days: 30, ...found } : undefined, ...more });
  return { app, said: words(app.mount), asked: app.calls.filter(call => call.path.includes('/usage')).map(call => call.path) };
};

test('the project says how much of its memory is used, as the least it can be and not as a mark', async () => {
  const { said, asked } = await withUse({ measured_since: '2026-12-03', injected: 240, cited: 29, opened: 4, items_used: 8, rate: 0.1208 }); assert.deepEqual(asked, ['/v1/projects/alpha/usage?days=30']);
  assert.match(said, /Citadas: 12 %\..*240 veces.*29.*mínimo, no una nota/); assert.match(said, /8 memorias en uso\./); assert.match(said, /Se mide desde el 3 dic 2026\./);
  assert.match((await withUse({ measured_since: '2026-12-03', injected: 1000, cited: 1, opened: 0, items_used: 1, rate: 0.001 })).said, /Citadas: menos del 1 %\..*1 memoria en uso\./);
  assert.match((await withUse({ measured_since: '2026-12-03', injected: 5, cited: 0, opened: 0, items_used: 0, rate: 0 })).said, /Citadas: 0 %\..*no nombraron ninguna.*Ninguna memoria en uso\. En ese tiempo ningún agente/);
});

test('without measures the project says so and gives no percentage; a month without deliveries is another thing', async () => {
  const none = (await withUse({ measured_since: null, injected: 0, cited: 0, opened: 0, items_used: 0, rate: null })).said; assert.match(none, /Aún sin medir/); assert.doesNotMatch(none, /\d %|en uso/);
  const opened = (await withUse({ measured_since: null, injected: 0, cited: 0, opened: 5, items_used: 2, rate: null })).said; assert.match(opened, /Aún sin medir.*2 memorias en uso\./); assert.doesNotMatch(opened, /\d %/);
  const quiet = (await withUse({ measured_since: '2026-10-03', injected: 0, cited: 0, opened: 0, items_used: 0, rate: null })).said; assert.match(quiet, /No consta ninguna entrega en 30 días, así que no hay porcentaje\..*Ninguna memoria en uso\./); assert.doesNotMatch(quiet, /sin medir|\d %/);
});

test('no sentence of the use denies another one: agents also cite and open what they find by searching', async () => {
  const said = async (injected, cited, opened, items_used) => (await withUse({ measured_since: '2026-12-03', injected, cited, opened, items_used, rate: injected ? Math.min(1, cited / injected) : null })).said;
  const more = await said(3, 5, 0, 2); assert.match(more, /Entregadas 3 veces, citadas 5 veces\..*lo que encuentran buscando/); assert.match(more, /2 memorias en uso\./); assert.doesNotMatch(more, /\d %/);
  const found = await said(0, 3, 0, 1); assert.match(found, /No consta ninguna entrega en 30 días, así que no hay porcentaje\. .*citadas 3 veces.*1 memoria en uso\./); assert.doesNotMatch(found, /\d %|Ninguna memoria/);
  const none = await said(10, 0, 0, 0); assert.match(none, /Citadas: 0 %\..*recibieron memorias 10 veces y no nombraron ninguna.*Ninguna memoria en uso\./);
  const opened = await said(0, 0, 4, 2); assert.match(opened, /No consta ninguna entrega.*2 memorias en uso\. Un agente las citó o pidió su texto entero/); assert.doesNotMatch(opened, /\d %|citadas|Ninguna memoria/);
  for (const one of [more, found, none, opened]) assert.doesNotMatch(one, /conviene/);
});

test('without the use the rest of the page is the same, and an older server is not asked', async () => {
  const { app, said } = await withUse(failed(500, 'internal_error')); assert.match(said, /El uso no se ha podido cargar\./); assert.ok(app.button('Guardar política'));
  const old = await withUse({}, { capabilities: caps() }); assert.deepEqual(old.asked, []); assert.doesNotMatch(old.said, /Uso de la memoria/);
  assert.deepEqual((await withUse({ measured_since: null, injected: 0, cited: 0, opened: 0, items_used: 0, rate: null }, { project: 'beta' })).asked, ['/v1/projects/beta/usage?days=30'], 'whoever only reads it sees it too');
});
