import { test } from 'node:test';
import assert from 'node:assert/strict';
import { graphSnapshot, linkGroup, mapColors, graphNodeLabel, mountMemoryMap } from '../src/memory-map.ts';
import { linkStyles } from '../src/map-colors.ts';
import { readFile } from 'node:fs/promises';

const fixture = () => ({ nodes: [
  { id: 'a', name: 'Guía <img src=x onerror=alert(1)> 🚀', type: 'document', project_id: 'alpha', category: 'API', ref: 'doc-ref', validation_status: 'validated' },
  { id: 'b', name: 'Lección "sí",no', type: 'memory', project_id: 'alpha', category: 'Operaciones', ref: 'memory-ref', tags: ['uno,dos', 'dijo:"sí"'] },
  { id: 'c', name: 'Entidad', type: 'entity', project_id: 'alpha' },
], links: [{ source: 'a', target: 'b', label: 'documenta', project_id: 'alpha', evidence_refs: ['evidence-ref'] }, { source: 'b', target: 'c', label: 'menciona', project_id: 'alpha' }], stats: { nodes: 3, links: 2, memories: 1, documents: 1, entities: 1 }, partial: false });
const scope = { project_ids: ['alpha'], q: '', categories: ['API'], tags: ['uno,dos'], layers: ['episodic', 'documental', 'temporal'], limit: 20 };
const all = node => [node, ...node.children.flatMap(all)];
const tick = async () => { for (let i = 0; i < 5; i++) await new Promise(resolve => setImmediate(resolve)); };
function dom(t) {
  class Element extends EventTarget {
    constructor(tag = 'div') { super(); this.tagName = tag; this.children = []; this.style = {}; this.attributes = {}; this.text = ''; this.value = ''; this.clientWidth = 900; this.clientHeight = 440; }
    set textContent(text) { this.text = String(text); this.children = []; }
    get textContent() { return this.text + this.children.map(c => c.textContent).join(' '); }
    set innerHTML(_) { throw new Error('unsafe HTML'); }
    append(...nodes) { this.children.push(...nodes); }
    replaceChildren(...nodes) { this.text = ''; this.children = nodes; }
    setAttribute(key, value) { this.attributes[key] = value; }
  }
  const globals = ['document', 'window', 'ResizeObserver'].map(key => [key, Object.getOwnPropertyDescriptor(globalThis, key)]);
  const doc = new EventTarget(); doc.createElement = tag => new Element(tag); doc.hidden = false;
  Object.defineProperty(globalThis, 'document', { configurable: true, value: doc }); Object.defineProperty(globalThis, 'window', { configurable: true, value: { matchMedia: () => ({ matches: false }) } });
  const observations = [];
  Object.defineProperty(globalThis, 'ResizeObserver', { configurable: true, value: class { constructor(callback) { this.callback = callback; observations.push(this); } observe() {} disconnect() { this.disconnected = true; } } });
  t.after(() => { for (const [key, descriptor] of globals) { if (descriptor) Object.defineProperty(globalThis, key, descriptor); else delete globalThis[key]; } });
  return { target: new Element(), doc, observations };
}
function renderer() {
  const states = [];
  function Constructor() {
    const state = { destroyed: 0, paused: 0, calls: {} }; states.push(state);
    return new Proxy({}, { get(_target, name) {
      if (name === '_destructor') return () => state.destroyed++;
      return (...args) => { if (name === 'pauseAnimation') state.paused++; state.calls[name] = args; return state.instance; };
    }, set() { return true; } });
  }
  // Keep a stable fluent instance for every constructor invocation.
  function Runtime() { const value = new Constructor(); states.at(-1).instance = value; return value; }
  return { states, module: { default: Runtime } };
}

test('snapshot preserves Unicode and refs, rejects cross-project edges, and remains immutable under renderer mutations', () => {
  const source = fixture(); source.nodes.push({ id: 'foreign', name: 'Foreign', type: 'entity', project_id: 'beta' });
  source.links.push({ source: 'a', target: 'foreign', project_id: 'alpha', label: 'must not join' });
  const result = graphSnapshot(source); assert.equal(result.links.length, 2); assert.equal(result.partial, true); assert.equal(result.stats.nodes, 4);
  result.links[0].source = result.nodes[0]; result.nodes[1].tags.push('changed');
  assert.equal(source.links[0].source, 'a'); assert.deepEqual(source.nodes[1].tags, ['uno,dos', 'dijo:"sí"']);
  assert.throws(() => graphSnapshot({ ...fixture(), nodes: [fixture().nodes[0], fixture().nodes[0]] }), /solicitud/);
});

test('project/category colors are stable and distinguish categories; node labels use safe DOM', t => {
  dom(t); const nodes = fixture().nodes; const colors = mapColors(nodes); const reversed = mapColors([...nodes].reverse());
  assert.equal(colors.get('a'), reversed.get('a')); assert.notEqual(colors.get('a'), colors.get('b'));
  const label = graphNodeLabel(nodes[0]); assert.match(label.textContent, /<img src=x onerror=alert\(1\)> 🚀/);
  assert.equal(all(label).some(n => n.tagName === 'img'), false);
});

test('map requests one gateway scope, renders labeled counts/list, and opens authorized source/evidence refs', async t => {
  const { target } = dom(t); const runtime = renderer(); const calls = []; const opened = []; const controller = new AbortController();
  const map = mountMemoryMap({ target, signal: controller.signal, input: scope, api: { async request(...args) { calls.push(args); return fixture(); } }, openSource: node => opened.push(node), announce() {}, loadRenderer: async () => runtime.module });
  await tick(); assert.equal(calls[0][0], '/v1/graph'); assert.deepEqual(calls[0][2], { ...scope, limit: 100 });
  assert.match(target.textContent, /Memorias/); assert.match(target.textContent, /Documentos/); assert.match(target.textContent, /Entidades/); assert.match(target.textContent, /Relaciones/);
  all(target).find(n => n.tagName === 'button' && n.textContent === fixture().nodes[0].name).dispatchEvent(new Event('click'));
  all(target).find(n => n.tagName === 'button' && n.textContent === 'Abrir evidencia 1').dispatchEvent(new Event('click'));
  assert.deepEqual(opened.map(n => n.ref), ['doc-ref', 'evidence-ref']);
  assert.equal(runtime.states.length, 1); assert.equal(runtime.states[0].calls.graphData[0].nodes.length, 3);
  map.dispose();
});

test('renderer import is skipped on empty maps and fallback list stays functional after WebGL error', async t => {
  const { target } = dom(t); let rendererLoads = 0; let response = { ...fixture(), nodes: [], links: [] };
  const map = mountMemoryMap({ target, signal: new AbortController().signal, input: scope, api: { async request() { return response; } }, openSource() {}, announce() {}, loadRenderer: async () => { rendererLoads++; throw new Error('WebGL unavailable'); } });
  await tick(); assert.equal(rendererLoads, 0); assert.match(target.textContent, /No hay elementos/);
  response = fixture(); await map.refresh(); await tick(); assert.equal(rendererLoads, 1); assert.match(target.textContent, /vista 3D no está disponible/);
  assert.match(target.textContent, /Guía <img/); assert.ok(all(target).find(n => n.textContent === 'Reintentar vista 3D')); map.dispose();
});

test('refresh and navigation dispose GPU loops and observers; delayed renderer import cannot resurrect a closed map', async t => {
  const { target, observations } = dom(t); const runtime = renderer(); const controller = new AbortController();
  let release; let imports = 0;
  const map = mountMemoryMap({ target, signal: controller.signal, input: scope, api: { async request() { return fixture(); } }, openSource() {}, announce() {}, loadRenderer: () => { imports++; return imports === 2 ? new Promise(resolve => release = () => resolve(runtime.module)) : Promise.resolve(runtime.module); } });
  await tick(); assert.equal(runtime.states.length, 1); await map.refresh(); await tick();
  assert.equal(runtime.states[0].destroyed, 1); assert.equal(observations[0].disconnected, true);
  controller.abort(); release(); await tick(); assert.equal(runtime.states.length, 1); map.dispose(); assert.equal(runtime.states[0].destroyed, 1);
});

test('late aborted graph response cannot replace newer map even when network ignores cancellation', async t => {
  const { target } = dom(t); let first; let second; let requests = 0; const runtime = renderer();
  const map = mountMemoryMap({ target, signal: new AbortController().signal, input: scope, api: { request() { return new Promise(resolve => { if (++requests === 1) first = resolve; else second = resolve; }); } }, openSource() {}, announce() {}, loadRenderer: async () => runtime.module });
  const newer = map.refresh(); const current = fixture(); current.nodes[0].name = 'CURRENT'; second(current); await newer; await tick(); first(fixture()); await tick();
  assert.match(target.textContent, /CURRENT/); assert.equal(runtime.states.length, 1); map.dispose();
});

test('initial portal entry only imports map and renderer dynamically', async () => {
  const portal = await readFile(new URL('../src/memory-portal.ts', import.meta.url), 'utf8'); const map = await readFile(new URL('../src/memory-map.ts', import.meta.url), 'utf8');
  assert.match(portal, /await import\('\.\/memory-map\.ts'\)/); assert.doesNotMatch(portal, /import\s+[^\n]+from\s+['"]3d-force-graph/);
  assert.match(map, /import\('3d-force-graph'\)/); assert.doesNotMatch(map, /from\s+['"]3d-force-graph/);
});

const related = () => ({ nodes: [
  { id: 'm1', name: 'Decisión vigente', type: 'memory', project_id: 'alpha', category: 'API', ref: 'm1-ref' },
  { id: 'm0', name: 'Decisión anterior', type: 'memory', project_id: 'alpha', category: 'API', ref: 'm0-ref', superseded: true },
  { id: 'd', name: 'Diseño', type: 'document', project_id: 'alpha', category: 'API', ref: 'd-ref' },
  { id: 'e1', name: 'T-30', type: 'entity', project_id: 'alpha' }, { id: 'e2', name: 'lib/cli.mjs', type: 'entity', project_id: 'alpha' },
  { id: 's', name: 'ses-1', type: 'session', agent_id: 'claude', project_id: 'alpha' },
  { id: 'i', name: 'identity-oauth', type: 'initiative', project_id: 'alpha' }, { id: 'a', name: 'plan.md', type: 'artifact', project_id: 'alpha' },
], links: [
  { source: 'e1', target: 'e2', label: 'toca', kind: 'fact', structural: true, project_id: 'alpha', evidence_refs: ['fact-ref'] },
  { source: 'e1', target: 'e2', label: 'depende de', kind: 'fact', project_id: 'alpha' },
  { source: 'm1', target: 'm0', label: 'sustituye a', kind: 'supersedes', project_id: 'alpha', evidence_refs: ['m1-ref'] },
  { source: 'm1', target: 'd', label: 'se apoya en', kind: 'evidence', project_id: 'alpha' }, { source: 'm1', target: 'e1', label: 'menciona', kind: 'mentions', project_id: 'alpha' },
  { source: 'm1', target: 's', label: 'de la sesión', kind: 'session', project_id: 'alpha' }, { source: 'm0', target: 's', label: 'de la sesión', kind: 'session', project_id: 'alpha' },
  { source: 'm1', target: 'i', label: 'de la iniciativa', kind: 'initiative', project_id: 'alpha' }, { source: 'm1', target: 'a', label: 'produce', kind: 'artifact', project_id: 'alpha' },
], stats: { nodes: 8, links: 9, links_by_kind: {}, truncated: { links: false, anchors: false } }, partial: false });
const KINDS = ['Sustituye a', 'Se apoya en un documento', 'Menciona', 'Trabajo: tareas, artefactos y ficheros', 'Hechos', 'Sesión', 'Iniciativa', 'Artefacto'];
const mounted = async (t, response) => {
  let map; t.after(() => map?.dispose()); // before the hook of dom(), which takes the document away
  const { target } = dom(t); const runtime = renderer(); const calls = [];
  map = mountMemoryMap({ target, signal: new AbortController().signal, input: scope, api: { async request(...args) { calls.push(args); return typeof response === 'function' ? response() : response; } }, openSource() {}, announce() {}, loadRenderer: async () => runtime.module });
  await tick();
  const box = name => all(target).find(n => n.tagName === 'label' && n.textContent.trim().startsWith(name))?.children.find(n => n.tagName === 'input');
  const toggle = (name, value) => { const input = box(name); input.checked = value; input.dispatchEvent(new Event('change')); };
  const drawn = () => runtime.states.at(-1).calls.graphData[0];
  return { target, map, runtime, calls, box, toggle, drawn };
};

test('every kind of relation keeps its nodes, its own style and its count; an old server without kinds still draws facts', async t => {
  const snapshot = graphSnapshot(related()); assert.equal(snapshot.links.length, 9); assert.equal(snapshot.partial, false); assert.equal(snapshot.nodes.length, 8);
  assert.equal(snapshot.stats.memories, 2); assert.deepEqual(snapshot.links.map(linkGroup), ['structural', 'fact', 'supersedes', 'evidence', 'mentions', 'session', 'session', 'initiative', 'artifact']);
  assert.deepEqual(graphSnapshot(fixture()).links.map(linkGroup), ['fact', 'fact']); assert.equal(linkGroup({ kind: 'from the future' }), 'other'); assert.equal(linkGroup({ kind: 'constructor' }), 'other');
  const colors = Object.values(linkStyles).map(style => style.color); assert.equal(new Set(colors).size, colors.length, 'each kind has a colour of its own');
  const { runtime, box } = await mounted(t, related()); const call = name => runtime.states[0].calls[name][0];
  assert.equal(call('linkColor')({ kind: 'supersedes' }), linkStyles.supersedes.color); assert.equal(call('linkColor')({ kind: 'fact', structural: true }), linkStyles.structural.color);
  assert.ok(call('linkWidth')({ kind: 'supersedes' }) > call('linkWidth')({ kind: 'session' })); assert.notEqual(call('nodeColor')({ id: 's' }), call('nodeColor')({ id: 'm1' }));
  for (const name of KINDS) assert.equal(box(name).checked, true, name);
});

test('the names that the server gives to the relations of the work are read as a sentence', () => {
  const data = related(); data.links[0].label = 'pertenece_a'; data.links[1].label = 'usa_cola'; assert.deepEqual(graphSnapshot(data).links.slice(0, 2).map(link => link.label), ['pertenece a', 'usa_cola']);
});
test('every relation is seen on the background of the map', async t => {
  const { runtime } = await mounted(t, related()); const call = name => runtime.states[0].calls[name]?.[0]; const opacity = call('linkOpacity');
  const parts = hex => [1, 3, 5].map(at => parseInt(hex.slice(at, at + 2), 16)); const light = rgb => { const [r, g, b] = rgb.map(v => v / 255).map(v => v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4); return .2126 * r + .7152 * g + .0722 * b; };
  const back = parts(call('backgroundColor')); assert.ok(opacity > 0 && opacity <= 1, 'the renderer draws them at 20 % if nobody says otherwise');
  for (const [kind, { color }] of Object.entries(linkStyles)) { const contrast = (light(parts(color).map((v, i) => v * opacity + back[i] * (1 - opacity))) + .05) / (light(back) + .05); assert.ok(contrast >= 3, `${kind}: ${contrast.toFixed(2)}`); }
});
test('the help of the map is ours, in Spanish and outside what a screen reader skips', async t => {
  const { target, runtime } = await mounted(t, related()); assert.deepEqual(runtime.states[0].calls.showNavInfo, [false]);
  const help = all(target).find(n => n.className === 'hint map-help'); assert.match(help.textContent, /Arrastra para girar el mapa.*rueda.*botón derecho.*teclado.*lista/); assert.equal(all(target).some(n => n.attributes['aria-hidden'] === 'true' && all(n).includes(help)), false);
  const list = all(target).find(n => n.tagName === 'button' && n.textContent === 'Usar vista de lista'); list.dispatchEvent(new Event('click')); assert.equal(all(target).some(n => n.className === 'hint map-help'), false, 'the list needs no mouse');
});
test('without the 3D view its help goes too', async t => {
  let map; t.after(() => map?.dispose()); const { target } = dom(t);
  map = mountMemoryMap({ target, signal: new AbortController().signal, input: scope, api: { request: async () => related() }, openSource() {}, announce() {}, loadRenderer: async () => { throw new Error('no WebGL'); } }); await tick();
  assert.match(target.textContent, /no está disponible/); assert.equal(all(target).some(n => n.className === 'hint map-help'), false);
});

test('a kind is hidden and shown again without asking the server, in the map and in the list, and its lonely anchors go with it', async t => {
  const { target, calls, toggle, drawn, runtime, map, box } = await mounted(t, related);
  const count = () => Number(/(\d+) relaciones visibles/.exec(target.textContent)[1]);
  assert.equal(count(), 9); const before = drawn().nodes.find(n => n.id === 'm1'); before.x = 42;
  toggle('Sesión', false); assert.equal(count(), 7); assert.equal(drawn().links.some(link => link.kind === 'session'), false);
  assert.equal(drawn().nodes.some(n => n.type === 'session'), false, 'a session without any visible line is not a loose ball'); assert.equal(drawn().nodes.find(n => n.id === 'm1').x, 42, 'the rest stays where it was');
  toggle('Trabajo', false); toggle('Hechos', false); assert.equal(count(), 5); assert.ok(drawn().nodes.some(n => n.id === 'e2'), 'an element of the map stays');
  assert.equal(calls.length, 1); assert.equal(runtime.states.length, 1);
  await map.refresh(); await tick(); assert.equal(calls.length, 2); assert.equal(box('Sesión').checked, false, 'the choice survives a refresh'); assert.equal(count(), 5);
  toggle('Sesión', true); toggle('Hechos', true); toggle('Trabajo', true); assert.equal(count(), 9); assert.equal(drawn().links.length, 9); assert.equal(calls.length, 2);
});

test('turning a kind of relation off or on is announced with the relations that are left', async t => {
  const { target, toggle } = await mounted(t, related);
  const status = all(target).find(n => n.attributes?.role === 'status');
  toggle('Sesión', false); assert.equal(status.textContent, 'Se muestran 7 de 9 relaciones.');
  for (const name of KINDS.filter(name => name !== 'Sesión' && name !== 'Menciona')) toggle(name, false);
  assert.equal(status.textContent, 'Se muestra 1 de 9 relaciones.');
  toggle('Menciona', false); assert.equal(status.textContent, 'No se muestra ninguna de las 9 relaciones.');
  toggle('Sesión', true); assert.equal(status.textContent, 'Se muestran 2 de 9 relaciones.');
});

test('sessions and labels read as what they are and a cut map says it', async t => {
  const response = related(); response.stats.truncated = { links: false, anchors: true };
  const { target, map } = await mounted(t, response); const button = name => all(target).find(n => n.tagName === 'button' && n.textContent === name);
  assert.ok(button('Sesión de claude · ses-1')); assert.match(target.textContent, /Hay más relaciones de las que caben/); assert.match(target.textContent, /Memoria sustituida/);
  button('identity-oauth').dispatchEvent(new Event('click')); assert.match(target.textContent, /Este elemento agrupa memorias/);
  delete response.stats.truncated; await map.refresh(); await tick(); assert.doesNotMatch(target.textContent, /Hay más relaciones de las que caben/);
});
