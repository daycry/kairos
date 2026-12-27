// The list that «Revisión» and the trash share (row-list.ts): what neither of the two pages reaches on purpose.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import { createDom, moduleLoader, tick } from './boundary-dom.mjs';

async function list() {
  const { document, body, globals } = createDom();
  const context = vm.createContext({ document, ...globals, Event, EventTarget, setTimeout, clearTimeout, AbortController, Response, URL, URLSearchParams, Intl, DOMException });
  const load = moduleLoader(context);
  const loaded = await load(new URL('../src/row-list.ts', import.meta.url)); await loaded.evaluate(); await load.settle();
  const status = document.createElement('p'); const target = document.createElement('div'); body.append(status, target);
  /** Each reading waits until the test answers it. */
  const asked = [];
  const made = loaded.namespace.mountRows({ signal: new AbortController().signal, target, status, prefix: 'x', loading: 'Cargando…', page: () => new Promise(answer => asked.push(answer)),
    id: item => item, key: item => item, done: () => false, counted: size => String(size), nothing: () => {},
    draw: item => { const node = document.createElement('article'); node.dataset.id = item; return { node, focus: document.createElement('button'), told: document.createElement('p'), key: item }; } });
  return { made, asked, status, answer: (at, ...items) => asked[at]({ items, has_more: false, next_cursor: null }) };
}

test('a reading that a newer one overtook ends when that one does, and what it had to say is said', async () => {
  const { made, asked, status, answer } = await list();
  let older; const first = made.read(false, 1, () => ['Hecho.']).then(ok => older = ok); const second = made.read(false, 1);
  assert.equal(asked.length, 2); answer(0, 'a'); await tick(); assert.equal(older, undefined, 'the newer one has not ended');
  answer(1, 'b'); await Promise.all([first, second]);
  assert.equal(older, true); assert.equal(status.textContent, 'Hecho.'); assert.deepEqual([...made.rows.keys()], ['b']);
});

test('a reading on its way when the session ends brings nothing back', async () => {
  const { made, answer } = await list();
  const reading = made.read(false, 1, () => ['Hecho.']); made.shut(); answer(0, 'a');
  assert.equal(await reading, false); assert.equal(made.rows.size, 0);
});
