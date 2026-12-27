// T-13 of memory-learning (E2E-05): «Papelera», what was withdrawn and how it comes back. The whole portal runs over a false server.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { all, tick } from './boundary-dom.mjs';
import { portal, session } from './portal-fixture.mjs';

const person = (permissions = ['read', 'write'], trash = true, projects = ['alpha']) => ({ ...session, features: { observation_state: true, review: true, ...(trash ? { trash: true } : {}) }, projects: Object.fromEntries(projects.map(id => [id, { permissions }])) });
const gone = (n, more = {}) => ({ item_id: `m${n}`, version: 2, title: `Memoria ${n}`, validation_status: 'observed', withdrawn_at: `2026-12-${String(28 - n).padStart(2, '0')}T10:00:00Z`, extracted_from: null, source: null, extracted: null, ...more });
const many = count => Array.from({ length: count }, (_, i) => gone(i + 1));
const refusal = (status, code) => new Response(JSON.stringify({ error: { code, message: 'x' } }), { status });
const held = () => { let release; const wait = new Promise(resolve => { release = resolve; }); return { wait, release }; };
const answer = (id, more = {}) => ({ item_id: id, version: 3, event_id: 'e', extracted: null, archived: false, ...more });

/** A server with a trash. `restore`: what it answers instead of doing what was asked. */
function server({ trash = many(3), restore, size = 50, fail, projects } = {}) {
  const state = { trash: [...trash] };
  state.handler = async (path, body, options) => {
    const [route, query] = path.split('?'); const params = new URLSearchParams(query);
    const failed = await fail?.(route, options.method, state); if (failed) return failed;
    if (projects && route === '/v1/projects') return { projects: projects.map(id => ({ id, title: id, categories: [], capture_mode: 'summary' })) };
    if (projects && route === '/v1/projects/beta/trash') return { items: [gone(80)], has_more: false, next_cursor: null };
    if (route === '/v1/projects/alpha/trash') {
      const after = state.trash.filter(item => Number(item.item_id.slice(1)) > Number(params.get('cursor') ?? 0)); const items = after.slice(0, size);
      return { items, has_more: after.length > size, next_cursor: after.length > size ? items.at(-1).item_id.slice(1) : null };
    }
    const found = /^\/v1\/projects\/alpha\/trash\/(.+)\/restore$/.exec(route);
    if (found) {
      const said = await restore?.(found[1], body, state); if (said) return said;
      state.trash = state.trash.filter(item => item.item_id !== found[1]); return answer(found[1]);
    }
    const versions = /^\/v1\/notes\/(m\d+)\/versions$/.exec(route);
    if (versions) return { project_id: 'alpha', item_id: versions[1], superseded_by: null, has_more: false, chain: [], derived: { total: 0, validated: 0 },
      versions: [{ version: 3, current: true, event_type: 'learning', agent_id: 'codex', session_id: 's', occurred_at: '2026-01-01T10:00:00Z', title: 'Ficha', content: 'Texto', tags: [], validation_status: 'observed', restored_from: 1 },
        { version: 2, current: false, event_type: 'delete', agent_id: 'codex', session_id: 's', occurred_at: '2026-01-02T10:00:00Z', title: 'Retirada en el portal', content: '', tags: [], validation_status: 'observed', restored_from: null }] };
    if (route === '/v1/projects/alpha/observations/get') return { items: [{ id: body.ids[0], version: 3, title: 'Ficha', content: 'Texto', type: 'learning', session_id: 's' }] };
  };
  return state;
}
const open = async (state, { route = '?view=memory&tab=trash&project=alpha', capabilities = person() } = {}) => {
  const app = await portal({ route, capabilities, handler: state.handler });
  app.settle = () => tick(40); app.button = label => all(app.mount).find(n => n.tagName === 'button' && n.textContent === label); return app;
};
// The false DOM puts a space between the parts of a sentence.
const words = node => node.textContent.replace(/\s+/g, ' ').replace(/« /g, '«').replace(/ »/g, '»');
const items = app => app.mount.querySelectorAll('.trash-item');
const titles = app => items(app).map(row => words(row.querySelector('h3')));
const content = app => words(app.mount.querySelector('.view-content'));
const status = app => words(app.mount.querySelector('.trash-status'));
const said = status;
const told = row => words(row.querySelector('.trash-said'));
const notes = app => app.mount.querySelectorAll('.trash-note');
const posts = app => app.calls.filter(c => c.options.method === 'POST' && c.path.endsWith('/restore'));
const reads = app => app.calls.filter(c => c.path.startsWith('/v1/projects/alpha/trash?'));
const buttonsOf = node => all(node).filter(n => n.tagName === 'button' && !n.hidden);
const labels = node => buttonsOf(node).map(n => n.textContent);
const press = async (app, row, label, detail) => {
  const found = typeof row === 'number' ? items(app)[row] : row; const b = buttonsOf(found).find(n => n.textContent === label); assert.ok(b, `missing ${label}`);
  b.focus(); b.dispatchEvent(Object.assign(new Event('click'), detail ? { detail } : {})); await app.settle(); return b;
};
/** Asks for the recovery of a row and confirms it. */
const recover = async (app, at) => { const row = items(app)[at]; await press(app, row, 'Recuperar'); await press(app, row, 'Confirmar recuperación'); return row; };
const focused = app => app.document.activeElement.getAttribute('aria-label');
const tabsShown = app => app.tabs();

test('the tab is there with `write` and `read`, and the address explains itself without them', async () => {
  assert.deepEqual(tabsShown(await open(server())), ['Memorias', 'Reglas', 'Documentos', 'Papelera']);
  for (const permissions of [['read'], ['write'], ['read', 'validate'], []]) {
    const app = await open(server(), { capabilities: person(permissions) });
    assert.equal(tabsShown(app).includes('Papelera'), false, String(permissions));
    assert.match(content(app), /escribir y leer/, String(permissions)); assert.equal(reads(app).length, 0); assert.equal(items(app).length, 0);
  }
  const older = await open(server(), { capabilities: person(['read', 'write'], false) });
  assert.equal(tabsShown(older).includes('Papelera'), false); assert.match(content(older), /todavía no tiene la papelera/); assert.equal(reads(older).length, 0);
});

test('a row says its title, when it was withdrawn, its state and whether it was extracted, and no version', async () => {
  const app = await open(server({ trash: [gone(1, { version: 7, validation_status: 'validated' }), gone(2, { extracted_from: 'm1', source: 'gone', title: '', validation_status: 'odd' }), gone(3, { title: '<img src=x onerror=alert(1)>' })] }));
  const [first, second, third] = items(app).map(words);
  assert.match(first, /Validado.*Retirada el .*2026.*Memoria 1/); assert.doesNotMatch(first, /extraída|[Vv]ersión|\b7\b/);
  assert.match(second, /odd.*extraída.*Memoria sin título/);
  assert.match(third, /<img src=x onerror=alert\(1\)>/); assert.equal(all(app.mount).some(n => n.tagName === 'img' && n.src === 'x'), false);
  assert.ok(items(app)[2].querySelector('h3').querySelector('bdi'));
  assert.deepEqual(items(app).map(row => buttonsOf(row)[0].getAttribute('aria-label')), ['Recuperar: Memoria 1', 'Recuperar: Memoria sin título', 'Recuperar: <img src=x onerror=alert(1)>']);
  assert.match(content(app), /Lo retirado se guarda sin plazo\. Un administrador puede borrarlo para siempre con erase-text\./);
  assert.match(content(app), /Archivar:.*Retirar:.*Borrar para siempre:.*no se puede deshacer/);
  assert.match(content(app), /3 memorias retiradas cargadas/); assert.equal(app.document.title, 'Papelera · Memoria · Kairos');
});

test('an empty trash says so', async () => {
  const app = await open(server({ trash: [] }));
  assert.match(content(app), /No hay memorias retiradas\./); assert.doesNotMatch(content(app), /cargada/);
});

test('it asks first, says what comes back, and offers to extract again only when the extracted one stays out', async () => {
  const app = await open(server({ trash: [gone(1, { extracted: 'returns' }), gone(2, { extracted: 'stays_out' }), gone(3, { extracted: 'something-new' })] }));
  for (let at = 0; at < 3; at++) await press(app, at, 'Recuperar');
  assert.equal(posts(app).length, 0);
  const [returns, out, unknown] = items(app);
  for (const row of items(app)) assert.match(words(row), /Vuelve como versión nueva, con el texto que tenía al retirarla\./);
  assert.match(words(returns), /Vuelve también lo que Kairos extrajo de ella\./); assert.equal(all(returns).some(n => n.type === 'checkbox'), false);
  const box = all(out).find(n => n.type === 'checkbox'); assert.equal(box.checked, false); assert.equal(box.getAttribute('aria-label'), 'Volver a extraer: Memoria 2');
  assert.doesNotMatch(words(out), /Vuelve también/);
  assert.equal(all(unknown).some(n => n.type === 'checkbox'), false); assert.doesNotMatch(words(unknown), /Vuelve también|extrajo/);
  assert.deepEqual(labels(out).slice(1), ['Confirmar recuperación', 'Cancelar']);
  assert.deepEqual(buttonsOf(out).slice(1).map(b => b.getAttribute('aria-label')), ['Confirmar recuperación: Memoria 2', 'Cancelar: Memoria 2']);
  await press(app, out, 'Cancelar');
  assert.deepEqual(labels(out), ['Recuperar']); assert.equal(focused(app), 'Recuperar: Memoria 2'); assert.equal(posts(app).length, 0);
});

test('it sends the version of the withdrawal and whether to extract again', async () => {
  const app = await open(server({ trash: [gone(1, { version: 5, extracted: 'stays_out' }), gone(2)] }));
  await press(app, 0, 'Recuperar'); all(items(app)[0]).find(n => n.type === 'checkbox').click(); await press(app, 0, 'Confirmar recuperación');
  assert.deepEqual([posts(app)[0].path, posts(app)[0].body], ['/v1/projects/alpha/trash/m1/restore', { version: 5, extract: true }]);
  await recover(app, 0);
  assert.deepEqual(posts(app)[1].body, { version: 2, extract: false });
});

test('recovered: it says so in its row, with a way to the card, and the neighbour has the focus', async () => {
  const app = await open(server());
  await recover(app, 1);
  assert.deepEqual(titles(app), ['Memoria 1', 'Memoria 3']); assert.match(content(app), /2 memorias retiradas cargadas/);
  const [note] = notes(app); assert.match(words(note), /^Memoria «Memoria 2» recuperada\. Abrir su ficha$/);
  assert.equal(note.querySelector('.trash-said').getAttribute('role'), 'status'); assert.equal(focused(app), 'Recuperar: Memoria 3');
  await press(app, note, 'Abrir su ficha'); assert.match(words(app.dialog()), /Recuperada de la versión 1\./);
});

test('the sentence of success is of what the server answers', async () => {
  for (const [more, expected, not] of [[{ archived: true }, /Estaba archivada y sigue archivada/, /extra/], [{ extracted: 'restored' }, /También ha vuelto lo que Kairos extrajo/, /no ha vuelto|archivada/],
    [{ extracted: 'stays_out' }, /Lo que Kairos extrajo de ella, o tenía pendiente de extraer, no ha vuelto\./, /ya se había/], [{ extracted: 'requested' }, /Se ha pedido volver a extraer/, /no ha vuelto/],
    [{ extracted: 'disabled' }, /o tenía pendiente de extraer, no ha vuelto: la extracción está apagada/, /Se ha pedido/], [{ extracted: 'something-new' }, /recuperada\./, /extra/]]) {
    // The list said the opposite.
    const app = await open(server({ trash: [gone(1, { extracted: 'returns' })], restore: id => answer(id, more) })); await recover(app, 0);
    assert.match(words(notes(app)[0]), expected, JSON.stringify(more)); assert.doesNotMatch(words(notes(app)[0]), not, JSON.stringify(more));
  }
});

test('asked to extract again and somebody else had recovered it: it does not say that it was asked', async () => {
  const app = await open(server({ trash: [gone(1, { extracted: 'stays_out' })], restore: id => answer(id, { extracted: 'stays_out' }) }));
  await press(app, 0, 'Recuperar'); all(items(app)[0]).find(n => n.type === 'checkbox').click(); await press(app, 0, 'Confirmar recuperación');
  assert.match(words(notes(app)[0]), /No se ha pedido volver a extraer: ya se había recuperado antes/);
});

test('an empty trash after the last one, and the focus stays on what says it', async () => {
  const app = await open(server({ trash: [gone(1)] })); await recover(app, 0);
  assert.match(content(app), /No hay memorias retiradas\./); assert.doesNotMatch(content(app), /cargada/);
  assert.equal(app.document.activeElement, notes(app)[0].querySelector('.trash-said'));
});

const lost = () => { throw new TypeError('lost'); };
const refusals = [
  [() => refusal(403, 'capture_disabled'), /Este proyecto tiene la captura desactivada\. Actívala para recuperar memorias\./],
  [() => refusal(403, 'forbidden'), /No se ha recuperado\. Tu acceso no lo permite, o era una captura completa/],
  [() => refusal(422, 'sensitive_source_requires_review'), /El filtro de secretos encuentra en ella algo que hoy no se guardaría, así que no puede volver\. Guarda en una memoria nueva/],
  [() => refusal(503, 'store_busy'), /Kairos está ocupado\. Inténtalo otra vez\. Repetir no crea otra copia\./],
  [() => refusal(429, 'rate_limited'), /No se ha recuperado\. .*límite/],
  [() => refusal(422, 'validation_error'), /No se ha recuperado\. Revisa los campos/],
  [() => refusal(500, 'x'), /No se ha podido confirmar que se haya recuperado: puede que sí.*no crea otra copia/],
  [() => refusal(503, 'unavailable'), /No se ha podido confirmar/],
  [lost, /No se ha podido confirmar/],
];

test('what goes wrong is said next to the row, after «Guardando…», and nothing is sent again by itself', async () => {
  for (const [said, expected] of refusals) {
    const wait = held(); const app = await open(server({ trash: many(5), restore: async () => { await wait.wait; return said(); } }));
    await recover(app, 3); const row = items(app)[3];
    assert.equal(row.querySelector('.trash-said').getAttribute('role'), 'status'); assert.equal(told(row), 'Guardando…');
    wait.release(); await app.settle(); await tick(80);
    assert.match(told(row), expected); assert.equal(items(app).length, 5); assert.equal(posts(app).length, 1); assert.equal(status(app), '', 'once'); assert.equal(reads(app).length, 1);
    assert.equal(focused(app), 'Confirmar recuperación: Memoria 4');
  }
});

test('after an unknown outcome the person can send the same one again, and only the person does', async () => {
  let count = 0; const app = await open(server({ restore: () => count++ ? undefined : lost() }));
  await recover(app, 0); await press(app, 0, 'Confirmar recuperación');
  assert.equal(posts(app).length, 2); assert.deepEqual(posts(app)[0].body, posts(app)[1].body); assert.match(words(notes(app)[0]), /recuperada/);
});

test('without `validate`, a validated one says what is missing', async () => {
  for (const more of [{ validation_status: 'validated' }, { validation_status: 'validated', extracted: 'returns' }]) {
    const app = await open(server({ trash: [gone(1, more)], restore: () => refusal(403, 'forbidden') })); await recover(app, 0);
    assert.match(told(items(app)[0]), /Estaba validada, o lo está algo que se extrajo de ella\. Para recuperarla necesitas permiso para validar\./);
  }
  // With `validate` the reason is another one.
  const app = await open(server({ trash: [gone(1, { validation_status: 'validated' })], restore: () => refusal(403, 'forbidden') }), { capabilities: person(['read', 'write', 'validate']) }); await recover(app, 0);
  assert.doesNotMatch(told(items(app)[0]), /permiso para validar/);
});

/** Three pages of two, of a trash of seven: six rows. */
const paged = async options => {
  const state = server({ trash: many(7), size: 2, ...options }); const app = await open(state);
  await app.click('Cargar más'); await app.settle(); await app.click('Cargar más'); await app.settle(); assert.equal(items(app).length, 6);
  return { app, state };
};

test('404 with a list that can still be read: only that row goes, it says so without saying why, and the place is kept', async () => {
  const { app } = await paged({ restore: () => refusal(404, 'not_found') }); const before = reads(app).length;
  await recover(app, 4);
  assert.deepEqual(titles(app), ['Memoria 1', 'Memoria 2', 'Memoria 3', 'Memoria 4', 'Memoria 6']); assert.ok(reads(app).length > before, 'the list is read, to know that there is still access');
  assert.equal(words(notes(app)[0]), '«Memoria 5»: Ya no está en la papelera.'); assert.equal(focused(app), 'Recuperar: Memoria 6'); assert.match(content(app), /5 memorias retiradas cargadas · hay más/);
});

test('409 trash_conflict reads again as many as there were and says it on the same row', async () => {
  const { app } = await paged({ restore: (id, body, state) => { state.trash = state.trash.map(item => item.item_id === id ? { ...item, version: 4 } : item); return refusal(409, 'trash_conflict'); } });
  await recover(app, 4);
  assert.equal(items(app).length, 6); assert.equal(told(items(app)[4]), 'Ha cambiado mientras la mirabas.'); assert.equal(focused(app), 'Recuperar: Memoria 5'); assert.equal(posts(app).length, 1);
  // What is sent now is the version that was read again.
  await recover(app, 4); assert.equal(posts(app)[1].body.version, 4);
});

test('409 trash_conflict and the row is gone: the neighbour has the focus and says which one', async () => {
  const { app } = await paged({ restore: (id, body, state) => { state.trash = state.trash.filter(item => item.item_id !== id); return refusal(409, 'trash_conflict'); } });
  await recover(app, 4);
  assert.equal(focused(app), 'Recuperar: Memoria 6'); assert.equal(told(items(app)[4]), '«Memoria 5»: Ha cambiado mientras la mirabas.');
});

test('409 trash_source_changed says what to do by how the source is now', async () => {
  const gonePhrase = /La memoria de la que se extrajo no está\. Si sigue en la papelera, recupérala antes\./;
  const changed = /La memoria de la que se extrajo ha cambiado desde entonces, así que esta ya no puede volver\./;
  for (const [before, after, expected] of [['gone', 'gone', gonePhrase], ['live', 'live', changed], ['live', 'gone', gonePhrase]]) {
    const app = await open(server({ trash: [gone(1, { extracted_from: 'm9', source: before })], restore: (id, body, state) => { state.trash = [{ ...state.trash[0], source: after }]; return refusal(409, 'trash_source_changed'); } }));
    await recover(app, 0); assert.match(told(items(app)[0]), expected, `${before} ${after}`); assert.equal(reads(app).length, 2);
  }
});

test('without access any more, the titles do not stay on the screen', async () => {
  for (const code of [401, 403, 404]) {
    let count = 0; const app = await open(server({ restore: () => refusal(409, 'trash_conflict'), fail: route => route === '/v1/projects/alpha/trash' && count++ ? refusal(code, 'x') : undefined }));
    await recover(app, 0);
    assert.equal(items(app).length, 0, String(code)); assert.doesNotMatch(content(app), /Memoria \d|cargadas|No hay memorias/); assert.match(status(app), /No se pudo cargar/);
  }
});

test('two quick presses send once, and the second click of a double click does nothing', async () => {
  const wait = held(); const app = await open(server({ restore: async () => { await wait.wait; } }));
  await press(app, 0, 'Recuperar', 2); assert.deepEqual(labels(items(app)[0]), ['Recuperar']);
  await recover(app, 0); await press(app, 0, 'Confirmar recuperación'); await press(app, 0, 'Cancelar');
  assert.equal(posts(app).length, 1); assert.equal(told(items(app)[0]), 'Guardando…'); assert.deepEqual(labels(items(app)[0]), ['Recuperar', 'Confirmar recuperación', 'Cancelar']);
  wait.release(); await app.settle(); assert.equal(items(app).length, 2);
  await press(app, 0, 'Recuperar'); await press(app, 0, 'Confirmar recuperación', 2); assert.equal(posts(app).length, 1);
});

test('a long trash comes in pages and keeps its place; the last one shown brings the next', async () => {
  const app = await open(server({ size: 2, trash: many(5) }));
  assert.equal(items(app).length, 2); assert.match(content(app), /2 memorias retiradas cargadas · hay más/);
  await app.click('Cargar más'); await app.settle(); assert.equal(items(app).length, 4); assert.match(reads(app).at(-1).path, /cursor=2/);
  const other = await open(server({ size: 1, trash: many(2) })); await recover(other, 0);
  assert.deepEqual(titles(other), ['Memoria 2']); assert.match(words(notes(other)[0]), /Memoria 1.*recuperada/);
});

test('a memory that was recovered does not come back with a reading that left before', async () => {
  const wait = held(); let count = 0; const snapshot = many(3);
  const app = await open(server({ restore: id => id === 'm1' ? refusal(409, 'trash_conflict') : undefined,
    fail: async route => { if (route === '/v1/projects/alpha/trash' && count++) { await wait.wait; return { items: snapshot, has_more: false, next_cursor: null }; } } }));
  await recover(app, 0); await recover(app, 1); assert.deepEqual(titles(app), ['Memoria 1', 'Memoria 3']);
  wait.release(); await app.settle(); assert.deepEqual(titles(app), ['Memoria 1', 'Memoria 3']);
});

test('recovered and withdrawn again from its card, it is in the list again, and the place is kept', async () => {
  const state = server({ trash: many(7), size: 2 }); const base = state.handler;
  state.handler = async (path, body, options) => {
    if (path !== '/v1/events') return base(path, body, options);
    state.trash = [...state.trash.filter(item => Number(item.item_id.slice(1)) < 5), gone(5, { version: 4 }), gone(6), gone(7)];
    return { event_id: body.event_id, item_id: body.item_id, version: body.version, status: 'accepted', jobs: [] };
  };
  const app = await open(state); await app.click('Cargar más'); await app.settle(); await app.click('Cargar más'); await app.settle();
  await recover(app, 4); await press(app, notes(app)[0], 'Abrir su ficha');
  await app.confirm('Retirar'); await app.confirm('Confirmar retirada'); await app.settle();
  assert.deepEqual(titles(app), ['Memoria 1', 'Memoria 2', 'Memoria 3', 'Memoria 4', 'Memoria 5', 'Memoria 6']); assert.equal(notes(app).length, 0);
  await app.click('Cerrar'); await app.settle(); assert.equal(focused(app), 'Recuperar: Memoria 5');
});

test('a list that cannot be read says so and can be asked again', async () => {
  let down = true; const app = await open(server({ fail: route => down && route === '/v1/projects/alpha/trash' ? refusal(503, 'unavailable') : undefined }));
  assert.match(status(app), /No se pudo cargar/); assert.doesNotMatch(content(app), /No hay memorias/);
  down = false; await app.click('Volver a intentar'); await app.settle(); assert.equal(items(app).length, 3); assert.equal(status(app), '');
});

test('a late answer after changing of project or tab names its memory, and does not touch the other list', async () => {
  for (const [said, expected] of [[undefined, /Memoria «Memoria 1» recuperada/], [() => refusal(503, 'store_busy'), /«Memoria 1»: Kairos está ocupado/], [() => refusal(500, 'x'), /«Memoria 1»: No se ha podido confirmar/]]) {
    for (const leave of ['project', 'tab']) {
      const wait = held(); const app = await open(server({ projects: ['alpha', 'beta'], restore: async () => { await wait.wait; return said?.(); } }), { route: '?view=memory&tab=trash', capabilities: person(['read', 'write'], true, ['alpha', 'beta']) });
      await recover(app, 0);
      if (leave === 'project') { const chooser = app.named('trash-project'); chooser.value = 'beta'; chooser.dispatchEvent(new Event('change')); }
      else app.mount.querySelectorAll('[data-tab]').find(t => t.textContent === 'Documentos').dispatchEvent(new Event('click'));
      await app.settle(); wait.release(); await app.settle();
      assert.match(words(app.mount.querySelector('.live-status')), expected, leave);
      if (leave === 'project') { assert.deepEqual(titles(app), ['Memoria 80']); assert.equal(notes(app).length, 0); }
    }
  }
});

test('after signing out, a late answer says no title', async () => {
  const wait = held(); const app = await open(server({ restore: async () => { await wait.wait; } }));
  await recover(app, 0); await app.click('Salir'); await app.settle(); wait.release(); await app.settle();
  assert.doesNotMatch(words(app.mount), /Memoria 1/);
});

test('a late answer is not told to another account that entered in this browser', async () => {
  const wait = held(); let other = false;
  const capabilities = person(['read', 'write', 'admin']); capabilities.projects.alpha.share = ['read'];
  const state = server({ restore: async () => { await wait.wait; } }); const base = state.handler;
  state.handler = async (path, body, options) => {
    if (path === '/v1/auth/me' && other) return { actor: { id: 'bea-id', username: 'Bea', scopes: [], project_ids: ['alpha'] }, csrf_token: 'csrf', capabilities };
    if (path === '/v1/projects/alpha/members') return { items: [] };
    return base(path, body, options);
  };
  const app = await open(state, { capabilities });
  await recover(app, 0);
  app.mount.querySelectorAll('.nav-item').find(item => item.dataset.view === 'project').dispatchEvent(new Event('click')); await app.settle();
  app.mount.querySelectorAll('[data-tab]').find(tab => tab.textContent === 'Compartir').dispatchEvent(new Event('click')); await app.settle();
  other = true; await app.click('Actualizar la lista'); await app.settle();
  assert.match(words(app.mount), /ha entrado otra cuenta/);
  wait.release(); await app.settle();
  assert.doesNotMatch(words(app.mount), /Memoria 1|recuperada/);
});

test('retiring says that the text stays and where to recover it, and sends a title of its own', async () => {
  const sent = []; const state = server(); const base = state.handler;
  state.handler = async (path, body, options) => {
    if (path === '/v1/events') { sent.push(body); return { event_id: body.event_id, item_id: body.item_id, version: body.version, status: 'accepted', jobs: [] }; }
    if (path.startsWith('/v1/notes?')) return { items: [{ item_id: 'm9', project_id: 'alpha', title: 'La clave de Ana', content: 'x', validation_status: 'observed', event_type: 'note', version: 1 }], has_more: false };
    return base(path, body, options);
  };
  const app = await open(state, { route: '?view=memory&project=alpha' });
  await app.click('La clave de Ana'); await app.settle(); await app.confirm('Retirar');
  assert.match(words(app.dialog()), /Deja de salir en las listas y en las búsquedas, pero su texto no se borra\. Quien lee este proyecto lo sigue viendo en el historial, y quien escribe puede recuperarla desde la papelera\. Para borrarlo de forma definitiva, pídelo a un administrador \(erase-text\)\./);
  await app.confirm('Confirmar retirada'); await app.settle();
  assert.deepEqual([sent[0].event_type, sent[0].payload], ['delete', { title: 'Retirada en el portal', content: '' }]);
  assert.match(words(app.dialog()), /La puedes recuperar en «Memoria», pestaña «Papelera»\./);
});

test('404 because the person is out of the project: the list is emptied and says why', async () => {
  for (const [code, name, why] of [[404, 'not_found', /ya no tienes acceso/], [403, 'forbidden', /no permite/], [401, 'unauthorized', /sesión ha caducado/]]) {
    let out = false;
    const app = await open(server({ restore: () => { out = true; return refusal(404, 'not_found'); }, fail: route => out && route === '/v1/projects/alpha/trash' ? refusal(code, name) : undefined }));
    await recover(app, 0);
    assert.equal(items(app).length, 0, String(code)); assert.equal(notes(app).length, 0); assert.doesNotMatch(content(app), /Memoria \d|Ya no está en la papelera|cargada|No hay memorias/);
    assert.match(said(app), /No se pudo cargar la lista\./); assert.match(said(app), why);
  }
});

test('401 when recovering empties the list, as when reading', async () => {
  const app = await open(server({ restore: () => refusal(401, 'unauthorized') }));
  await recover(app, 0);
  assert.equal(items(app).length, 0); assert.doesNotMatch(content(app), /Memoria \d|cargada|No hay memorias/);
  assert.match(said(app), /No se ha recuperado\. La sesión ha caducado\. Vuelve a entrar\./); assert.equal(app.document.activeElement, app.mount.querySelector('.trash-status'));
  assert.equal(reads(app).length, 1);
});

test('without `validate`, a refusal of an observed one with something extracted gives the two causes', async () => {
  const app = await open(server({ trash: [gone(1, { extracted: 'returns' })], restore: () => refusal(403, 'forbidden') })); await recover(app, 0);
  assert.equal(told(items(app)[0]), 'No se ha recuperado. O lo que se extrajo de ella está validado y necesitas permiso para validar, o era una captura completa y el proyecto ya no la admite.');
});

test('the same memory number in two projects is not the same memory', async () => {
  const state = server({ projects: ['alpha', 'beta'], trash: [gone(80)] });
  const app = await open(state, { route: '?view=memory&tab=trash', capabilities: person(['read', 'write'], true, ['alpha', 'beta']) });
  await recover(app, 0); const chooser = app.named('trash-project'); chooser.value = 'beta'; chooser.dispatchEvent(new Event('change')); await app.settle();
  assert.deepEqual(titles(app), ['Memoria 80']);
});

/** The first recovery finds its memory changed, and the reading that follows waits. */
const slowReread = async () => {
  const wait = held(); let count = 0;
  const app = await open(server({ trash: many(4), restore: (id, body, state) => { if (id !== 'm1') return undefined; state.trash = state.trash.map(item => item.item_id === id ? { ...item, version: 4 } : item); return refusal(409, 'trash_conflict'); },
    fail: async route => { if (route === '/v1/projects/alpha/trash' && ++count === 2) await wait.wait; } }));
  await recover(app, 0);
  return { app, wait };
};

test('a reading for one row keeps what was said of another, where it was', async () => {
  const { app, wait } = await slowReread();
  await recover(app, 1); assert.equal(notes(app).length, 1);
  wait.release(); await app.settle();
  assert.deepEqual(notes(app).map(words), ['Memoria «Memoria 2» recuperada. Abrir su ficha']);
  assert.deepEqual(notes(app)[0].parent.children.map(node => node.dataset.id), ['m1', 'm2', 'm3', 'm4']);
});

test('a reading does not take the keyboard from where the person has gone meanwhile', async () => {
  const { app, wait } = await slowReread();
  const other = buttonsOf(items(app)[2])[0]; other.focus();
  wait.release(); await app.settle();
  assert.equal(app.document.activeElement, other); assert.equal(told(items(app)[0]), 'Ha cambiado mientras la mirabas.');
});

test('two conflicts at once: each row says it, and the keyboard stays with the last one pressed', async () => {
  const one = held(); const two = held(); let count = 0;
  const app = await open(server({ restore: (id, body, state) => { state.trash = state.trash.map(item => item.item_id === id ? { ...item, version: 4 } : item); return refusal(409, 'trash_conflict'); },
    fail: async route => { if (route === '/v1/projects/alpha/trash') { count++; if (count === 2) await one.wait; if (count === 3) await two.wait; } } }));
  await recover(app, 0); await recover(app, 1); one.release(); await app.settle(); two.release(); await app.settle();
  assert.deepEqual(items(app).map(told), ['Ha cambiado mientras la mirabas.', 'Ha cambiado mientras la mirabas.', '']); assert.equal(focused(app), 'Recuperar: Memoria 2');
});

test('with the capture off, what is said after retiring promises no recovery', async () => {
  const note = { item_id: 'm9', project_id: 'alpha', title: 'Una nota', content: 'x', validation_status: 'observed', event_type: 'note', version: 1 };
  for (const [mode, off] of [['off', true], ['summary', false]]) {
    const state = server(); const base = state.handler;
    state.handler = async (path, body, options) => {
      if (path === '/v1/projects') return { projects: [{ id: 'alpha', title: 'alpha', categories: [], capture_mode: mode }] };
      if (path === '/v1/events') return { event_id: body.event_id, item_id: body.item_id, version: body.version, status: 'accepted', jobs: [] };
      if (path.startsWith('/v1/notes?')) return { items: [note], has_more: false };
      return base(path, body, options);
    };
    const app = await open(state, { route: '?view=memory&project=alpha' });
    await app.click('Una nota'); await app.settle(); await app.confirm('Retirar'); await app.confirm('Confirmar retirada'); await app.settle();
    assert.equal(/La puedes recuperar/.test(words(app.dialog())), !off, mode);
    assert.equal(/Está en «Memoria», pestaña «Papelera»\. Mientras la captura siga desactivada en este proyecto, no se podrá recuperar\./.test(words(app.dialog())), off, mode);
  }
});

test('with the capture off, retiring does not promise a recovery that the server would refuse', async () => {
  const note = { item_id: 'm9', project_id: 'alpha', title: 'Una nota', content: 'x', validation_status: 'observed', event_type: 'note', version: 1 };
  for (const [mode, says] of [['off', true], ['summary', false]]) {
    const state = server(); const base = state.handler;
    state.handler = async (path, body, options) => {
      if (path === '/v1/projects') return { projects: [{ id: 'alpha', title: 'alpha', categories: [], capture_mode: mode }] };
      if (path.startsWith('/v1/notes?')) return { items: [note], has_more: false };
      return base(path, body, options);
    };
    const app = await open(state, { route: '?view=memory&project=alpha' });
    await app.click('Una nota'); await app.settle(); await app.confirm('Retirar');
    assert.equal(/no se podrá recuperar/.test(words(app.dialog())), says, mode);
  }
});

test('asked to extract again and there was nothing left to offer: it says that nothing was asked', async () => {
  const app = await open(server({ trash: [gone(1, { extracted: 'stays_out' })] }));
  await press(app, 0, 'Recuperar'); all(items(app)[0]).find(n => n.type === 'checkbox').click(); await press(app, 0, 'Confirmar recuperación');
  assert.match(words(notes(app)[0]), /No se ha pedido volver a extraer de ella\./);
});
