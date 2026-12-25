// «Proyecto › Conectar agente» (T-91, CA-08): the commands of each program, without a key.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { session } from './portal-fixture.mjs';
import { both, open, words } from './project-fixture.mjs';

// The recommended version is written once, in the panel: this file reads it from there (docs/server-install.md says when it changes).
const src = new URL('../src/', import.meta.url); const version = /export const recommendedKairosMem = '(\d+\.\d+\.\d+)';/.exec(readFileSync(new URL('agent-panel.ts', src), 'utf8'))?.[1];
const commands = app => app.mount.querySelectorAll('.command').map(node => node.querySelector('code').textContent);

test('the recommended version of kairos-mem is written in one place, and it is 1.5.1 or later', () => {
  assert.ok(version, 'agent-panel.ts exports recommendedKairosMem'); const [major, minor, patch] = version.split('.').map(Number); assert.ok(major * 1e6 + minor * 1e3 + patch >= 1005001, version);
  const written = readdirSync(src).filter(name => name.endsWith('.ts')).flatMap(name => Array(readFileSync(new URL(name, src), 'utf8').split(version).length - 1).fill(name)); assert.deepEqual(written, ['agent-panel.ts']);
});

test('each program gets its own commands, without a key and with the address of this Kairos', async () => {
  const app = await open('connect'); const choose = async (name, value) => { const node = app.named(name); node.value = value; node.dispatchEvent(new Event('change')); };
  const pack = 'npm i -g https://github.com/daycry/kairos-mem/releases/download/kairos-mem--v' + version + '/daycry-kairos-mem-' + version + '.tgz'; const link = 'kairos-mem setup --url http://localhost:5173 --project alpha --yes';
  assert.deepEqual(commands(app), ['claude mcp add --transport http kairos http://localhost:5173/mcp', 'claude mcp login kairos', 'claude plugin marketplace add daycry/kairos-mem', 'claude plugin install kairos-mem@kairos-mem', pack, link, 'kairos-mem login', 'kairos-mem doctor --online']);
  await choose('connect-client', 'codex'); assert.deepEqual(commands(app), ['codex mcp add kairos --url http://localhost:5173/mcp', 'codex mcp login kairos', 'codex plugin marketplace add daycry/kairos-mem', 'codex plugin add kairos-mem@kairos-mem', pack, link, 'kairos-mem login', 'kairos-mem doctor --online']); assert.match(words(app.mount), /\/hooks.*aprueba/);
  await choose('connect-client', 'opencode2'); assert.deepEqual(commands(app), [pack, link, 'kairos-mem setup --client opencode --yes', 'kairos-mem login', 'opencode mcp auth kairos', 'kairos-mem doctor --online']);
  await choose('connect-client', 'opencode1'); assert.deepEqual(commands(app), ['{"mcp": {"kairos": {"type": "remote", "url": "http://localhost:5173/mcp"}}}', 'opencode mcp auth kairos']);
  assert.doesNotMatch(words(app.mount), /Sin probar/); await choose('connect-client', 'cursor'); assert.deepEqual(commands(app), [pack, link, 'kairos-mem setup --client cursor --yes', 'kairos-mem login', 'kairos-mem doctor --online']); assert.match(words(app.mount), /Sin probar en un Cursor real/);
  assert.doesNotMatch(words(app.mount), /mpo_|mp_|KAIROS_MEM_TOKEN/);
});

test('a computer without a browser signs in with a code, and only what can do it is shown', async () => {
  const app = await open('connect'); const box = app.named('connect-device'); box.click();
  assert.deepEqual(commands(app).filter(command => /login|mcp/.test(command.replaceAll('kairos-mem', ''))), ['kairos-mem login --device']); assert.match(words(app.mount), /código de 8 letras.*solo.*que acabes de pedir/i);
  assert.equal(app.find(node => node.tagName === 'a' && node.href === '/app/device').textContent, 'Escribir el código');
  app.named('connect-client').value = 'opencode1'; app.named('connect-client').dispatchEvent(new Event('change')); assert.deepEqual(commands(app), []); assert.match(words(app.mount), /necesita un navegador/);
});

test('who uses several projects is told to mark them all when signing in, with a browser and without one', async () => {
  const app = await open('connect'); const step = () => words(app.mount.querySelectorAll('li').find(item => /kairos-mem login/.test(item.textContent)));
  for (const client of ['claude', 'codex', 'opencode2', 'cursor']) for (const device of [false, true]) {
    app.named('connect-client').value = client; const box = app.named('connect-device'); box.checked = device; box.dispatchEvent(new Event('change'));
    assert.equal(/login --device/.test(step()), device); assert.match(step(), /varios proyectos con este Kairos, márcalos todos: cada entrada sustituye a la anterior/, `${client} ${device}`);
  }
});

test('it says that nothing would be kept before the person connects anything, and copies one command', async () => {
  const app = await open('connect', { projects: [{ ...both[0], capture_mode: 'off' }] }); assert.match(words(app.mount), /La captura de.*Alfa.*está desactivada/);
  let copied; app.context.navigator.clipboard.writeText = async value => { copied = value; }; const first = app.mount.querySelector('.command').querySelector('button'); first.dispatchEvent(new Event('click')); await new Promise(resolve => setTimeout(resolve)); assert.equal(copied, commands(app)[0]); assert.match(first.getAttribute('aria-label'), /claude mcp add/); assert.match(words(app.mount.querySelector('.command')), /Copiado/, 'said beside the button: the end of the panel may be out of sight');
  app.context.navigator.clipboard.writeText = async () => { throw new Error('denied'); }; first.dispatchEvent(new Event('click')); await new Promise(resolve => setTimeout(resolve)); assert.match(words(app.mount.querySelector('.command')), /Selecciona el texto/);
  await app.click('Activar la captura'); assert.match(app.addresses.at(-1), /view=project.*project=alpha/); assert.doesNotMatch(app.addresses.at(-1), /tab=connect/);
});

test('without a project to write in, the memory of kairos-mem is not linked to one', async () => {
  const app = await open('connect', { capabilities: { ...session, projects: { beta: { permissions: ['read'] } } }, projects: [both[1]], project: '' });
  assert.equal(commands(app).some(command => command.includes('--project')), false); assert.match(words(app.mount), /permiso de escritura/);
  const all = await open('connect', { project: '' }); assert.deepEqual(all.named('connect-project').children.map(option => option.value), ['alpha']);
});
