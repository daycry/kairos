import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { stripTypeScriptTypes } from 'node:module';
import vm from 'node:vm';
import test from 'node:test';
import { webcrypto } from 'node:crypto';

const tree = node => [node, ...node.children.flatMap(tree)];
const tick = async () => { for (let n = 0; n < 8; n++) await new Promise(resolve => setImmediate(resolve)); };
const sample = () => ({ project: 'alpha', lists: [{ list: 'Revisión: "Árbol" 🌳', version: 3, hash: 'verified-fixture', updated_at: '2026-11-04T10:00:00Z',
  state: { fields: { description: '<img src=x onerror=alert(1)>', needs_input: false }, tasks: { 'Conservar nota:uno,dos': { status: 'doing' }, 'Comprobar persistencia': { status: 'done' } } } }] });

async function fixture({ writable = true, handler, category = '', visibility = 'private' } = {}) {
  class Element extends EventTarget {
    constructor(tag) { super(); this.tagName = tag; this.children = []; this.attributes = {}; this.dataset = {}; this.value = ''; this.text = ''; }
    append(...children) { this.children.push(...children); if (this.tagName === 'select' && children.length && !this.value) this.value = children[0].value; }
    replaceChildren(...children) { this.children = []; this.text = ''; this.append(...children); }
    set textContent(value) { this.text = String(value); this.children = []; }
    get textContent() { return this.text + this.children.map(child => child.textContent).join(' '); }
    get childNodes() { return this.children; }
    set innerHTML(_) { throw new Error('Untrusted work state must remain text'); }
    setAttribute(key, value) { this.attributes[key] = value; }
    focus() { document.activeElement = this; }
  }
  const document = { createElement: tag => new Element(tag), activeElement: undefined };
  const context = vm.createContext({ document, Intl, Date, crypto: webcrypto, AbortController, console });
  const cache = new Map();
  async function load(url) {
    const key = String(url); // the promise, not the module: two that ask for a file at once must receive the same one
    if (!cache.has(key)) cache.set(key, readFile(url, 'utf8').then(code => new vm.SourceTextModule(stripTypeScriptTypes(code, { mode: 'strip' }), { context, identifier: key })));
    return cache.get(key);
  }
  const module = await load(new URL('../src/work-board.ts', import.meta.url)); await module.link((specifier, from) => load(new URL(specifier, from.identifier))); await module.evaluate();
  const target = new Element('main'); const controller = new AbortController(); const calls = []; const messages = []; const holds = [];
  const api = { async request(path, method, body, signal) { calls.push({path, method, body: body && JSON.parse(JSON.stringify(body)), signal});
    const result = await handler?.(path, method, body); return result === undefined ? sample() : result; } };
  module.namespace.mountWorkBoard({ target, api, projects: [{ id: 'alpha', title: 'Proyecto Ágil', capture_mode: 'summary' }], signal: controller.signal, writable: () => writable, visibility, hold: held => holds.push(held), category, announce: message => messages.push(message) });
  await tick();
  const find = predicate => tree(target).find(predicate);
  const { MemoryApiError } = (await load(new URL('../src/memory-api.ts', import.meta.url))).namespace;
  return { document, MemoryApiError, target, calls, messages, holds, controller, find, async click(text) { const button = find(node => node.tagName === 'button' && node.textContent === text); assert.ok(button, 'Missing '+text); button.dispatchEvent(new Event('click')); await tick(); return button; } };
}

test('work cards use persisted Unicode state, explicit counters and safe text', async () => {
  const app = await fixture();
  assert.match(app.target.textContent, /Revisión: "Árbol" 🌳/);
  assert.match(app.target.textContent, /1 de 2 tareas finalizadas/);
  assert.match(app.target.textContent, /1 de 1 listas · 2 tareas guardadas/);
  assert.match(app.target.textContent, /<img src=x onerror=alert\(1\)>/);
  assert.equal(app.find(node => node.tagName === 'img'), undefined);
  assert.equal(app.calls[0].path, '/v1/projects/alpha/work-state?include_closed=true');
});

test('search and status filter the loaded work without another API request', async () => {
  const app = await fixture(); const query = app.find(node => node.tagName === 'input');
  query.value = 'no-existe'; query.dispatchEvent(new Event('input')); assert.match(app.target.textContent, /Sin coincidencias/);
  query.value = 'ÁRBOL'; query.dispatchEvent(new Event('input')); assert.match(app.target.textContent, /Ver tareas y detalles/);
  const state = app.find(node => node.tagName === 'select'); state.value = 'done'; state.dispatchEvent(new Event('change'));
  assert.match(app.target.textContent, /Sin coincidencias/); assert.equal(app.calls.length, 1);
});

test('uncertain completion retries the exact request ID, fields and revision', async () => {
  let writes = 0;
  const app = await fixture({ handler(path, method) { if (method === 'POST' && ++writes === 1) throw new Error('Uncertain fixture response'); } });
  await app.click('Completar'); assert.match(app.target.textContent, /Reintentar confirmación/);
  await app.click('Reintentar confirmación');
  const requests = app.calls.filter(call => call.method === 'POST');
  assert.equal(requests.length, 2); assert.deepEqual(requests[0].body, requests[1].body);
  assert.equal(requests[0].body.expected_version, 3);
  assert.equal(requests[0].body.fields.task, 'Conservar nota:uno,dos');
  assert.match(requests[0].body.request_id, /^[a-f0-9-]{36}$/);
});

test('read-only work stays readable without offering mutation controls', async () => {
  const app = await fixture({ writable: false });
  assert.match(app.target.textContent, /Conservar nota:uno,dos/);
  assert.equal(app.find(node => node.textContent === 'Completar'), undefined);
  assert.ok(app.calls.every(call => call.method === 'GET'));
});

test('leaving a view prevents a late response from rendering its cards', async () => {
  let resolve;
  const app = await fixture({ handler() { return new Promise(done => { resolve = done; }); } });
  app.controller.abort(); app.target.replaceChildren(); resolve(sample()); await tick();
  assert.equal(app.target.textContent, '');
});

test('team work uses its own read and write endpoint and shows attribution as text', async () => {
  const app=await fixture({visibility:'team',handler(path){if(path.includes('/team-work'))return{...sample(),lists:sample().lists.map(row=>({...row,updated_by:'an-id',updated_by_username:'Ana: <img src=x> 🌳'}))};}});
  assert.deepEqual(app.calls.map(c=>c.path),['/v1/projects/alpha/team-work?include_closed=true']);assert.match(app.target.textContent,/Última edición: Ana: <img src=x> 🌳/);assert.equal(app.find(n=>n.tagName==='img'),undefined);
  await app.click('Completar');const write=app.calls.find(c=>c.method==='POST');assert.equal(write.path,'/v1/projects/alpha/team-work');assert.equal(write.body.expected_version,3);
});

test('selected category only shows work explicitly categorized on list or task', async () => {
  const unrelated=await fixture({category:'Diseño'});assert.match(unrelated.target.textContent,/Sin coincidencias/);
  const explicit=await fixture({category:'Diseño',handler(){const value=sample();value.lists[0].state.tasks['Conservar nota:uno,dos'].category='Diseño';return value;}});
  assert.match(explicit.target.textContent,/Ver tareas y detalles/);assert.match(explicit.target.textContent,/Categoría: Diseño/);
});
test('the fields that the agents use are said in Spanish, and the others as they came', async () => {
  const app=await fixture({handler(){const value=sample();const {fields,tasks}=value.lists[0].state;Object.assign(fields,{status:'doing',needs_input:true,assignee:'Ana',rama_git:'main'});Object.assign(tasks['Conservar nota:uno,dos'],{needs_input:false,priority:'alta',estimate:3});return value;}});
  const said=app.target.textContent.replace(/\s+/g,' ');for(const words of ['Estado En curso','Necesita tu atención Sí','Responsable Ana','rama_git main','Necesita tu atención: No','Prioridad: alta','estimate: 3'])assert.ok(said.includes(words),`${words}: ${said}`);
  assert.doesNotMatch(said,/needs_input|assignee|true|false|status/);
});

test('manual tasks fence existing and new list versions and preserve Unicode assignment/category', async () => {
  for(const [name,version] of [['Revisión: "Árbol" 🌳',3],['Lista nueva',0]]){
    const app=await fixture({category:'Diseño'});assert.match(app.target.textContent,/Si la lista no existe, se crea/);assert.doesNotMatch(app.target.textContent,/exige su versión/,'the portal gives it');app.find(n=>n.name==='work-list').value=name;app.find(n=>n.name==='work-task').value='Tarea: "sí", árbol 🌳';app.find(n=>n.name==='work-owner').value='Inés';
    app.find(n=>n.tagName==='form').dispatchEvent(new Event('submit',{cancelable:true}));await tick();
    const sent=app.calls.find(c=>c.method==='POST');assert.equal(sent.path,'/v1/projects/alpha/work-state');assert.equal(sent.body.expected_version,version);assert.equal(sent.body.fields.category,'Diseño');assert.equal(sent.body.fields.assignee,'Inés');assert.equal(sent.body.fields.task,'Tarea: "sí", árbol 🌳');
  }
});

test('uncertain manual task holds the other tabs and retries the exact destination and request body', async () => {
  let writes=0;const app=await fixture({handler(path,method){if(method==='POST'&&++writes===1)throw Error('uncertain');}});
  app.find(n=>n.name==='work-list').value='New';app.find(n=>n.name==='work-task').value='Original';const form=app.find(n=>n.tagName==='form');form.dispatchEvent(new Event('submit',{cancelable:true}));await tick();
  assert.deepEqual(app.holds,[true]);assert.match(app.target.textContent,/Reintentar la misma tarea/);
  app.find(n=>n.name==='work-task').value='Changed';form.dispatchEvent(new Event('submit',{cancelable:true}));await tick();
  const sent=app.calls.filter(c=>c.method==='POST');assert.equal(sent.length,2);assert.equal(sent[0].path,sent[1].path);assert.deepEqual(sent[0].body,sent[1].body);assert.equal(sent[1].body.fields.task,'Original');assert.deepEqual(app.holds,[true,true,false]);
});

test('local search finds task details and descriptions with accent folding, keeping ñ distinct', async () => {
  const response = sample();
  response.lists[0].state.fields.description = 'Selección de fuentes';
  response.lists[0].state.tasks['Comprobar persistencia'].title = 'Preparar la reunión de mañana';
  const app = await fixture({ handler: () => response });
  const input = app.find(node => node.attributes['aria-label'] === 'Buscar trabajo');
  function search(query) {
    input.value = query;
    input.dispatchEvent(new Event('input'));
    return app.find(node => node.tagName === 'details' && node.className === 'work-detail');
  }
  assert.ok(search('  SELECCION  '));
  assert.equal(search('reunión').open, true);
  assert.equal(search('manana'), undefined);
  assert.ok(search('mañana'));
  assert.ok(search('agil'));
  assert.equal(app.calls.length, 1);
});

test('filtering during an uncertain completion preserves the request across redraws', async () => {
  let rejectWrite;
  const app = await fixture({ handler: (_, method) => {
    if (method === 'POST') return new Promise((_, reject) => { rejectWrite = reject; });
  } });
  await app.click('Completar');
  const input = app.find(node => node.attributes['aria-label'] === 'Buscar trabajo');
  function search(query) { input.value = query; input.dispatchEvent(new Event('input')); }
  search('absent'); search('conservar');
  assert.equal(app.find(node => node.textContent === 'Completar').disabled, true);
  rejectWrite(new Error('Lost response')); await tick();
  search('');
  await app.click('Reintentar confirmación');
  const posts = app.calls.filter(c => c.method === 'POST');
  assert.equal(posts.length, 2);
  assert.deepEqual(posts[0].body, posts[1].body);
  rejectWrite(new Error('Lost response')); await tick();
});

test('a successful completion stays locked while a delayed or stale reload redraws the same version', async () => {
  let reads = 0;
  let release;
  const app = await fixture({ handler: (_, method) => {
    if (method === 'GET' && ++reads === 2) return new Promise(resolve => { release = resolve; });
    if (method === 'GET' && reads === 3) {
      const newer = sample();
      newer.lists[0].version++;
      newer.lists[0].state.tasks['Conservar nota:uno,dos'].status = 'done';
      return newer;
    }
  } });
  await app.click('Completar');
  const input = app.find(node => node.attributes['aria-label'] === 'Buscar trabajo');
  function filter(query) { input.value = query; input.dispatchEvent(new Event('input')); }
  for (const step of ['loading', 'same-version']) {
    if (step === 'same-version') { release(sample()); await tick(); }
    filter('absent'); filter('conservar');
    const button = app.find(node => node.tagName === 'button' && node.className === 'button quiet');
    assert.equal(button.disabled, true);
    button.dispatchEvent(new Event('click')); await tick();
    assert.equal(app.calls.filter(c => c.method === 'POST').length, 1);
  }
  await app.click('Actualizar trabajo');
  assert.match(app.target.textContent, /2 de 2 tareas finalizadas/);
});

test('a list is archived with its version, leaves the board without leaving the server, and comes back from «Archivadas»', async () => {
  let archived = null;
  const app = await fixture({ visibility: 'team', handler(path, method, body) {
    if (path.endsWith('/team-work/archive')) { archived = body.archived ? '2026-12-24T10:00:00Z' : null; return { project: 'alpha', list: body.list, version: 3, archived_at: archived }; }
    const now = sample(); if (archived) now.lists = path.includes('include_archived=true') ? [{ ...now.lists[0], archived_at: archived }] : []; return now;
  } });
  await app.click('Archivar');
  assert.deepEqual(app.calls.find(call => call.method === 'POST').body, { list: 'Revisión: "Árbol" 🌳', archived: true, expected_version: 3 });
  assert.doesNotMatch(app.target.textContent, /Conservar nota/); assert.match(app.target.textContent, /0 de 0 listas/); assert.match(app.messages.at(-1), /archivada.*Archivadas/);
  const state = app.find(node => node.tagName === 'select'); assert.equal(app.document.activeElement, state, 'the button is gone: the keyboard goes where the list can be found');
  state.value = 'archived'; state.dispatchEvent(new Event('change')); assert.doesNotMatch(app.target.textContent, /No hay listas archivadas/, 'not said until it is known'); await tick(); assert.match(app.target.textContent, /Conservar nota.*Archivada el /); assert.equal(app.find(node => node.textContent === 'Completar'), undefined, 'first it comes back');
  await app.click('Recuperar'); assert.equal(app.calls.filter(call => call.method === 'POST').at(-1).body.archived, false); assert.match(app.target.textContent, /No hay listas archivadas/);
  state.value = 'all'; state.dispatchEvent(new Event('change')); await tick(); assert.match(app.target.textContent, /Conservar nota/);
});

test('the archived lists are only read when they are asked for, and a list that did not fit is told', async () => {
  const reads = app => app.calls.map(call => call.path.split('?')[1]); let full = false;
  const app = await fixture({ visibility: 'team', handler: () => ({ ...sample(), truncated: full }) }); const state = app.find(node => node.tagName === 'select');
  const choose = async value => { state.value = value; state.dispatchEvent(new Event('change')); await tick(); };
  await choose('doing'); assert.deepEqual(reads(app), ['include_closed=true']); assert.doesNotMatch(app.target.textContent, /faltan algunas/);
  full = true; await choose('archived'); assert.equal(reads(app).at(-1), 'include_closed=true&include_archived=true'); assert.match(app.target.textContent, /Proyecto Ágil: no caben todas las listas archivadas y faltan algunas/);
  await choose('all'); assert.equal(reads(app).at(-1), 'include_closed=true'); assert.match(app.target.textContent, /Proyecto Ágil: no caben todas las listas y faltan algunas\. Archiva/);
});

test('a task for a list that is not on the board gives the version it has, archived or not', async () => {
  const save = async handler => {
    const app = await fixture({ visibility: 'team', handler }); app.find(node => node.name === 'work-list').value = 'Guardada & cerrada'; app.find(node => node.name === 'work-task').value = 'Otra';
    app.find(node => node.tagName === 'form').dispatchEvent(new Event('submit', { cancelable: true })); await tick(); return app;
  };
  const app = await save(path => path.includes('&list=') ? { project: 'alpha', lists: [{ ...sample().lists[0], list: 'Guardada & cerrada', version: 7, archived_at: '2026-12-24T10:00:00Z' }] } : undefined);
  assert.equal(app.calls[1].path, '/v1/projects/alpha/team-work?include_closed=true&list=Guardada%20%26%20cerrada'); assert.equal(app.calls.find(call => call.method === 'POST').body.expected_version, 7);
  const lost = await save(path => { if (path.includes('&list=')) throw new Error('lost'); }); assert.equal(lost.calls.some(call => call.method === 'POST'), false);
  assert.match(lost.target.textContent, /No se ha guardado nada/); assert.deepEqual(lost.holds, [true, false]); assert.ok(lost.find(node => node.textContent === 'Guardar tarea'));
});

test('whoever only reads has no way to archive, and a list that changed meanwhile is read again and not archived', async () => {
  let app = await fixture({ writable: false }); assert.equal(app.find(node => node.textContent === 'Archivar'), undefined);
  app = await fixture({ handler(path) { if (path.endsWith('/archive')) throw new app.MemoryApiError(409, 'conflict'); } });
  const reads = app.calls.length; await app.click('Archivar');
  assert.match(app.messages.at(-1), /ha cambiado/); assert.equal(app.calls.length, reads + 2, 'the request and a new read'); assert.ok(app.find(node => node.textContent === 'Archivar'));
});

test('the last edit names the person and what they used, as text and never by an id', async () => {
  const id = '3f1c9a52-0000-4000-8000-000000000001';
  for (const [edit, expected] of [
    [{ updated_by_username: 'ana', updated_with: { kind: 'session', name: null } }, /Última edición: ana, desde el portal/],
    [{ updated_by_username: 'ana', updated_with: { kind: 'oauth', name: 'Codex <b>' } }, /Última edición: ana, con la aplicación Codex <b>/],
    [{ updated_by_username: 'ana', updated_with: { kind: 'ci', name: 'Compilación nocturna' } }, /Última edición: ana, con el token Compilación nocturna/],
    [{ updated_by_username: 'ana', updated_with: { kind: 'legacy', name: 'Portátil' } }, /Última edición: ana, con la clave Portátil/],
    [{ updated_by_username: 'ana', updated_with: { kind: 'kind-of-tomorrow', name: 'X' } }, /Última edición: ana, con X/],
    [{ updated_by_username: 'ana', updated_with: { kind: 'oauth', name: null } }, /Última edición: ana, con una aplicación/],
    [{ updated_by_username: 'ana', updated_with: { kind: 'ci', name: null } }, /Última edición: ana, con un token/],
    [{ updated_by_username: 'ana', updated_with: { kind: 'legacy', name: null } }, /Última edición: ana, con una clave/],
    [{ updated_by_username: 'ana', updated_with: null }, /Última edición: ana\s*(Archivar|$)/],
  ]) {
    const now = sample(); Object.assign(now.lists[0], { updated_by: id, ...edit });
    const app = await fixture({ visibility: 'team', handler: () => now }); const words = app.target.textContent.replace(/\s+/g, ' ').replace(/ ,/g, ',');
    assert.match(words, expected); assert.ok(!words.includes(id));
  }
  const old = sample(); old.lists[0].updated_by = id; const app = await fixture({ visibility: 'team', handler: () => old });
  assert.ok(!app.target.textContent.includes(id)); assert.doesNotMatch(app.target.textContent, /Última edición/, 'a server that only gives the id');
});
