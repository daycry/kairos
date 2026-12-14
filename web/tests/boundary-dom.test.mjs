import { test } from 'node:test';
import assert from 'node:assert/strict';
import { all, createDom, fixtureApi } from './boundary-dom.mjs';

// The shared boundary DOM covers what the access panels need (T-74): a confirmation dialog, one check box per
// permission and password fields. A panel is built here by hand, with the same calls the portal modules make.
function accessForm() {
  const { document, body } = createDom();
  const form = document.createElement('form');
  const password = document.createElement('input'); password.type = 'password'; password.name = 'new_password';
  const boxes = ['read', 'write', 'admin'].map(permission => { const box = document.createElement('input'); box.type = 'checkbox'; box.name = 'permission'; box.value = permission; return box; });
  const save = document.createElement('button'); save.type = 'submit'; save.textContent = 'Guardar';
  form.append(password, ...boxes, save); body.append(form);
  const events = [];
  form.addEventListener('submit', event => { event.preventDefault(); events.push({ password: password.value, permissions: boxes.filter(b => b.checked).map(b => b.value) }); });
  boxes.forEach(box => box.addEventListener('change', () => events.push({ changed: box.value, checked: box.checked })));
  return { document, body, form, password, boxes, events, app: fixtureApi(body) };
}

test('a check box per permission toggles on click, says so with change, and a disabled one stays', async () => {
  const { boxes, events, app } = accessForm();
  await app.check('permission', 'write');
  assert.deepEqual(boxes.map(b => b.checked), [false, true, false]);
  assert.deepEqual(events, [{ changed: 'write', checked: true }]);
  await app.check('permission', 'write', false);
  assert.equal(boxes[1].checked, false);
  boxes[2].disabled = true; boxes[2].click();
  assert.equal(boxes[2].checked, false, 'a disabled box does not change');
  assert.deepEqual(app.boxes().map(b => b.value), ['read', 'write', 'admin']);
});

test('a password field is an input of type password, filled with its input event and sent by submit', async () => {
  const { password, events, app } = accessForm();
  let typed = 0; password.addEventListener('input', () => typed++);
  await app.fill('new_password', 'synthetic-password-123');
  assert.equal(typed, 1);
  await app.check('permission', 'read');
  await app.click('Guardar');
  assert.deepEqual(events.at(-1), { password: 'synthetic-password-123', permissions: ['read'] });
  assert.equal(app.named('new_password').type, 'password');
});

test('a confirmation dialog is answered only by a button inside it and closing it says close', async () => {
  const { document, body } = createDom();
  const app = fixtureApi(body);
  const outside = document.createElement('button'); outside.textContent = 'Deshabilitar'; body.append(outside);
  const dialog = document.createElement('dialog');
  const confirm = document.createElement('button'); confirm.textContent = 'Deshabilitar';
  const cancel = document.createElement('button'); cancel.textContent = 'Cancelar';
  dialog.append(confirm, cancel); body.append(dialog);
  const answers = [];
  confirm.addEventListener('click', () => { answers.push('yes'); dialog.close('yes'); });
  cancel.addEventListener('click', () => { answers.push('no'); dialog.close('no'); });
  dialog.addEventListener('close', () => answers.push('closed:' + dialog.returnValue));
  await assert.rejects(app.confirm('Deshabilitar'), /no open dialog/);
  dialog.showModal();
  assert.equal(app.dialog(), dialog);
  assert.equal(document.activeElement, dialog);
  await app.confirm('Deshabilitar');
  assert.deepEqual(answers, ['yes', 'closed:yes']);
  assert.equal(app.dialog(), undefined);
});

test('the shared document finds by id, class, data attribute, name and tag, and never takes HTML', () => {
  const { document, body } = createDom();
  const node = document.createElement('section'); node.id = 'users'; node.className = 'panel access'; node.dataset.view = 'users'; node.name = 'grants';
  body.append(node);
  for (const selector of ['#users', '.access', '[data-view]', '[name="grants"]', 'section']) assert.equal(document.querySelector(selector), node, selector);
  assert.equal(document.querySelector('.missing'), null);
  assert.equal(node.closest('body'), body);
  assert.throws(() => { node.innerHTML = '<b>x</b>'; }, /never be inserted/);
  assert.equal(all(body).length, 2);
});
