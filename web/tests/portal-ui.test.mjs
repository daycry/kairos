// What counts as «sin guardar» in a dialog, field by field, without the rest of the portal.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import { webcrypto } from 'node:crypto';
import { createDom, moduleLoader } from './boundary-dom.mjs';

async function ui() {
  const { document, body, globals } = createDom(); const context = vm.createContext({ document, ...globals, Event, EventTarget, crypto: webcrypto, Intl, URL, setTimeout, clearTimeout, console });
  const module = await moduleLoader(context)(new URL('../src/portal-ui.ts', import.meta.url)); await module.evaluate(); return { ...module.namespace, document, body };
}
test('what was typed, ticked or chosen is to be saved; a field that is off or only for reading is not', async () => {
  const { dialog, field, check, givenNow, losesOnLeave, pendingWhile, document } = await ui(); const { dialog: d, body } = dialog('Prueba'); const group = document.createElement('fieldset'); body.append(group);
  const one = field(group, 'Uno', { name: 'uno', value: 'a' }); const long = field(group, 'Dos', { name: 'dos', value: 'a', multiline: true }); const list = field(group, 'Tres', { name: 'tres', value: 'a', choices: [['a', 'A'], ['b', 'B']] });
  const box = check(group, 'Cuatro', true); const search = field(group, 'Cinco', { name: 'cinco', type: 'search' }); assert.equal(losesOnLeave(), false);
  for (const input of [one, long, list]) {
    input.value = 'b'; assert.equal(losesOnLeave(), true, input.name); input.disabled = true; assert.equal(losesOnLeave(), false, 'off: ' + input.name); input.disabled = false;
    group.disabled = true; assert.equal(losesOnLeave(), false, 'its group is off'); group.disabled = false; input.value = 'a'; assert.equal(losesOnLeave(), false);
  }
  long.readOnly = true; long.value = 'b'; assert.equal(losesOnLeave(), false, 'only for reading'); long.readOnly = false; assert.equal(losesOnLeave(), true); givenNow(long); assert.equal(losesOnLeave(), false, 'the page gave it that value');
  box.checked = false; assert.equal(losesOnLeave(), true, 'a box'); box.checked = true; search.value = 'x'; assert.equal(losesOnLeave(), false, 'a search saves nothing');
  let sending = true; pendingWhile(d, () => sending); assert.equal(losesOnLeave(), true); sending = false; assert.equal(losesOnLeave(), false);
});
