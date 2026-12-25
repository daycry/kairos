// «Memoria › Reglas»: import rules from a Markdown file, with a look at them before anything is saved (T-92, CA-08 point 4).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseRules } from '../src/rules-import.ts';
import { tick } from './boundary-dom.mjs';
import { portal, session } from './portal-fixture.mjs';

const words = node => node.textContent.replace(/\s+/g, ' ');
const guide = ['---', 'owner: equipo', '---', '# Guía', '', '<!-- nota interna -->', '## Despliegue', '', 'Se despliega desde la rama principal.', '', '- **Nunca** publiques un viernes. Espera al lunes.', '  - Salvo una urgencia', '* Prueba `npm test` antes',
  '1. Avisa al equipo', '', '---', '', '## Estilo', '', 'Escribe frases cortas.', '', '```sh', '# esto no es un título', '- ni esto una regla', '```', ''].join('\r\n');

test('each point of a list is a rule, and a section without a list is one; nothing of the text is lost', () => {
  assert.deepEqual(parseRules(guide), [
    { title: 'Despliegue', content: 'Se despliega desde la rama principal.' },
    { title: 'Nunca publiques un viernes.', content: 'Despliegue\n\n**Nunca** publiques un viernes. Espera al lunes.\n- Salvo una urgencia' },
    { title: 'Prueba npm test antes', content: 'Despliegue\n\nPrueba `npm test` antes' },
    { title: 'Avisa al equipo', content: 'Despliegue\n\nAvisa al equipo' },
    { title: 'Estilo', content: 'Escribe frases cortas.\n\n```sh\n# esto no es un título\n- ni esto una regla\n```' },
  ]);
  assert.deepEqual(parseRules('# Solo un título\n\n'), []); assert.deepEqual(parseRules(''), []);
  const [long] = parseRules('- ' + 'palabra '.repeat(60)); assert.ok(long.title.length <= 121 && long.title.endsWith('…')); assert.equal(long.content.length, 60 * 8 - 1);
  assert.deepEqual(parseRules('- uno\n\nUn párrafo aparte.').map(rule => rule.content), ['uno', 'Un párrafo aparte.']);
});

test('an empty heading ends the one before, and what has no words is not a rule', () => {
  for (const empty of ['## ', '##', '# #', '##   ##']) assert.deepEqual(parseRules(`# Normas\n\n- Una\n\n${empty}\n\n- Dos\n`), [{ title: 'Una', content: 'Normas\n\nUna' }, { title: 'Dos', content: 'Dos' }], empty);
  assert.deepEqual(parseRules('- ![](x.png)\n- `\n- **\n- Tres'), [{ title: 'Tres', content: 'Tres' }]);
  assert.deepEqual(parseRules('![](logo.png)\nEscribe claro.'), [{ title: 'Escribe claro.', content: '![](logo.png)\nEscribe claro.' }]);
  assert.deepEqual(parseRules('## Estilo ##\n\nBreve.'), [{ title: 'Estilo', content: 'Breve.' }]);
});

test('a list with some spaces before it has one rule for each point, and what hangs from a point stays in it', () => {
  assert.deepEqual(parseRules('Reglas:\n\n  - Una\n    - detalle\n  - Dos\n   - Tres\n').map(rule => rule.content), ['Reglas:', 'Una\n- detalle', 'Dos\n- Tres']);
  assert.deepEqual(parseRules('1. Una\n  - detalle\n2. Dos').map(rule => rule.content), ['Una\n- detalle', 'Dos']);
});

test('a comment goes away, but not from a block of code, nor one that nobody closes', () => {
  assert.deepEqual(parseRules('- Usa esto:\n\n```html\n<!-- importante -->\n<p>\n```\n').map(rule => rule.content), ['Usa esto:\n\n```html\n<!-- importante -->\n<p>\n```']);
  assert.deepEqual(parseRules('- Una <!-- a --> y <!-- b\n- no es una regla\n``` --> media\n- Dos').map(rule => rule.content), ['Una  y  media', 'Dos']);
  assert.deepEqual(parseRules('- Una <!-- a --> <!-- sin cerrar').map(rule => rule.content), ['Una  <!-- sin cerrar']);
});

test('no text within the limit takes long to read', () => { // seconds, or minutes, when a pattern goes back over what it read; about 0.1 s in all if not
  const size = 262_144; const started = performance.now();
  for (const text of ['- ' + '['.repeat(size), '<!--'.repeat(size / 4), '# ' + ' '.repeat(size / 2) + 'x' + ' '.repeat(size / 2) + 'y', '# ' + 'a '.repeat(size / 2) + 'b', '# ' + ' #'.repeat(size / 2) + 'x', '---' + ' '.repeat(size) + 'x', '- '.repeat(size / 2) + 'x',
    ('- ' + '['.repeat(1000) + '\n').repeat(size / 1003), '<!---->'.repeat(size / 7), '[]\n'.repeat(size / 3)]) parseRules(text);
  assert.ok(performance.now() - started < 10_000, `${Math.round(performance.now() - started)} ms`);
});

const everything = ['publish', 'read', 'validate', 'write'];
const all = [{ id: 'alpha', title: 'Alfa', capture_mode: 'summary' }, { id: 'beta', title: 'Beta', capture_mode: 'summary' }, { id: 'gamma', title: 'Gamma', capture_mode: 'off' }];
async function rules({ project = 'alpha', permissions = everything, saved = [], post, read, beta = ['read'] } = {}) {
  const events = [];
  const app = await portal({ route: `?view=memory&tab=rules${project ? '&project=' + project : ''}`, capabilities: { ...session, projects: { alpha: { permissions }, beta: { permissions: beta }, gamma: { permissions } } }, handler: (path, body, options) => {
    if (path === '/v1/projects') return { projects: all };
    const answer = path.startsWith('/v1/rules') && read?.(path); if (answer) return answer;
    if (path.startsWith('/v1/rules')) return { items: saved, has_more: false, next_cursor: null };
    if (path === '/v1/events' && options.method === 'POST') { events.push(body); return post?.(body, events.length) ?? { event_id: body.event_id, item_id: body.item_id, version: 1, status: 'accepted', jobs: [] }; }
  } });
  const button = label => app.find(node => node.tagName === 'button' && node.textContent === label);
  const paste = async text => { await app.click('Importar reglas'); app.named('markdown').value = text; await app.click('Ver las reglas'); };
  return { ...app, button, events, paste };
}

test('nothing is saved until it is seen: the chosen ones go one by one, not validated and with their file', async () => {
  const app = await rules(); await app.click('Importar reglas');
  const file = app.named('file'); file.files = [{ name: 'CLAUDE.md', size: guide.length, text: async () => guide }]; file.dispatchEvent(new Event('change')); await tick();
  await app.click('Ver las reglas'); assert.equal(app.events.length, 0); const dialog = app.find(node => node.tagName === 'dialog');
  assert.match(words(dialog), /5 reglas.*Alfa.*Nunca publiques un viernes.*Espera al lunes/); assert.ok(app.button('Guardar 5 reglas'));
  const boxes = dialog.querySelectorAll('input').filter(node => node.type === 'checkbox'); boxes[0].checked = false; boxes[0].dispatchEvent(new Event('change')); await app.click('Guardar 4 reglas');
  assert.equal(app.events.length, 4); const [first] = app.events;
  assert.deepEqual([first.project_id, first.event_type, first.version, first.payload.title, first.payload.tags, first.payload.validation_status, first.payload.source], ['alpha', 'note', 1, 'Nunca publiques un viernes.', ['kairos:rule'], 'unverified', { uri: 'CLAUDE.md' }]);
  assert.equal(new Set(app.events.map(event => event.item_id)).size, 4); assert.equal(new Set(app.events.map(event => event.session_id)).size, 1); assert.match(words(dialog), /4 reglas guardadas.*sin validar/);
});

test('a rule that is already there is not saved twice, and a text without rules says so', async () => {
  const app = await rules({ saved: [{ item_id: 'r', project_id: 'alpha', payload: { title: 'x', content: 'Despliegue\n\nAvisa al  equipo' } }] }); await app.paste(guide);
  assert.match(words(app.find(node => node.tagName === 'dialog')), /Avisa al equipo.*Ya está guardada/); assert.ok(app.button('Guardar 4 reglas'));
  const empty = await rules(); await empty.paste('# Título'); assert.match(words(empty.find(node => node.tagName === 'dialog')), /No hay ninguna regla en este texto/); assert.equal(empty.events.length, 0);
});

test('the same rule twice in the text is offered once', async () => {
  const app = await rules(); await app.paste('- Igual\n- Otra\n- Igual'); assert.match(words(app.find(node => node.tagName === 'dialog')), /Igual.*Otra.*Igual.*Está repetida en el texto/);
  await app.click('Guardar 2 reglas'); assert.deepEqual(app.events.map(event => event.payload.content), ['Igual', 'Otra']);
});

test('the project is the one chosen when the comparison began', async () => {
  let release; const read = path => path.includes('limit=100') && new Promise(resolve => { release = () => resolve({ items: [], next_cursor: null }); });
  const app = await rules({ read, beta: everything }); await app.click('Importar reglas'); app.named('markdown').value = '- Una'; const asked = app.click('Ver las reglas'); await tick();
  const project = app.named('project'); assert.equal(project.disabled, true); project.value = 'beta'; release(); await asked; await tick();
  assert.equal(project.disabled, false); assert.match(words(app.find(node => node.tagName === 'dialog')), /1 regla para «\s*Alfa/); await app.click('Guardar 1 regla'); assert.equal(app.events[0].project_id, 'alpha');
});

test('leaving the page stops what is still to be sent', async () => {
  let release; const app = await rules({ post: (body, n) => n === 1 ? new Promise(resolve => { release = () => resolve({ event_id: body.event_id, item_id: body.item_id, version: 1, status: 'accepted', jobs: [] }); }) : undefined });
  await app.paste('- uno\n- dos\n- tres'); const sending = app.click('Guardar 3 reglas'); await tick(); await app.click('⌕ Buscar'); release(); await sending; await tick();
  assert.equal(app.events.length, 1);
});
test('back does not lose the rules that were pasted, nor the ones still to be sent', async () => {
  let release; const app = await rules({ post: (body, n) => n === 1 ? new Promise(resolve => { release = () => resolve({ event_id: body.event_id, item_id: body.item_id, version: 1, status: 'accepted', jobs: [] }); }) : undefined });
  await app.travel('?view=memory&tab=rules&project=alpha'); await app.paste('- uno\n- dos'); const dialog = app.find(node => node.tagName === 'dialog');
  const back = async stays => { await app.travel('?view=search'); await tick(); assert.equal(dialog.open, stays); };
  await back(true); assert.match(words(dialog), /sin guardar/); const sending = app.click('Guardar 2 reglas'); await tick(); await back(true); release(); await sending; await tick();
  assert.equal(app.events.length, 2); await back(false);
});

test('when the answer is lost, the same rule is sent again and the saved ones are not', async () => {
  const app = await rules({ post: (_, n) => n === 2 ? Response.json({ error: { code: 'service_unavailable' } }, { status: 503 }) : undefined });
  await app.paste('- uno\n- dos\n- tres'); await app.click('Guardar 3 reglas'); const dialog = app.find(node => node.tagName === 'dialog');
  assert.equal(app.events.length, 2); assert.match(words(dialog), /1 guardada.*Quedan 2/); await app.click('Guardar las 2 que faltan');
  assert.deepEqual(app.events.map(event => event.payload.content), ['uno', 'dos', 'dos', 'tres']); assert.equal(app.events[1].event_id, app.events[2].event_id); assert.match(words(dialog), /3 reglas guardadas/);
});

test('the browser asks while rules are being sent; one stored without an answer is told by the live activity', async () => {
  let release; const app = await rules({ post: (_, n) => n === 1 ? new Promise(resolve => { release = () => resolve(Response.json({ error: { code: 'service_unavailable' } }, { status: 503 })); }) : undefined });
  const leaving = () => { const event = Object.defineProperty(new Event('beforeunload', { cancelable: true }), 'returnValue', { writable: true, value: true }); app.context.window.dispatchEvent(event); return event.defaultPrevented; };
  await app.paste('- uno\n- dos'); const sending = app.click('Guardar 2 reglas'); await tick(); assert.equal(leaving(), true); release(); await sending; await tick(); const dialog = app.find(node => node.tagName === 'dialog');
  assert.match(words(dialog), /0 guardadas.*Quedan 2/); app.streams.at(-1).emit('activity', { event_id: app.events[0].event_id, project_id: 'alpha' }, 'c1'); await tick(); await tick();
  assert.match(words(dialog), /uno\s*Guardada\..*Guardar las 1 que faltan.*1 guardada\. Quedan 1/); assert.doesNotMatch(app.mount.textContent, /actividad nueva/i);
  await app.click('Guardar las 1 que faltan'); assert.deepEqual(app.events.map(event => event.payload.content), ['uno', 'dos']); assert.match(words(dialog), /2 reglas guardadas/); assert.equal(leaving(), false);
});

test('one the server refuses says why beside it, and the rest are saved', async () => {
  const app = await rules({ post: body => body.payload.content === 'dos' ? Response.json({ error: { code: 'invalid_capture_text' } }, { status: 422 }) : undefined });
  await app.paste('- uno\n- dos\n- tres'); await app.click('Guardar 3 reglas');
  assert.equal(app.events.length, 3); assert.match(words(app.find(node => node.tagName === 'dialog')), /dos.*No se ha guardado.*tres.*2 reglas guardadas.*1 sin guardar/);
});

test('whoever cannot write there, or in a project that keeps nothing, has no button; the others are not offered', async () => {
  assert.equal((await rules({ permissions: ['read'] })).button('Importar reglas'), undefined); assert.equal((await rules({ project: 'gamma' })).button('Importar reglas'), undefined);
  const app = await rules({ project: '' }); await app.click('Importar reglas'); assert.deepEqual(app.named('project').children.map(option => option.value), ['alpha']);
});
