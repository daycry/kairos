// «Sesiones»: each one says what it was about, not only its identifier (T-92, CA-08 point 1).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { portal } from './portal-fixture.mjs';

const words = node => node.textContent.replace(/\s+/g, ' ');
const id = '7d0a2f3c-1111-4000-8000-00000000000a';
const row = more => ({ id, project_id: 'alpha', agent_id: 'claude', started_at: '2026-12-24T10:00:00Z', ended_at: null, ...more });
const open = async (...items) => { const app = await portal({ route: '?view=sessions', handler: path => path.startsWith('/v1/sessions?') ? { items, has_more: false, next_cursor: null } : undefined });
  return { ...app, cards: app.mount.querySelectorAll('article') }; };

test('a session shows its title, its initiative and its date, and keeps its identifier', async () => {
  const { cards: [card] } = await open(row({ title: 'Cierre de la <b>fase 9</b>', initiatives: ['identity-oauth', 'portal'] }));
  assert.equal(card.querySelector('h3').textContent, 'Cierre de la <b>fase 9</b>'); assert.match(words(card), /Proyecto Ágil.*24 dic 2026.*Iniciativas: .*identity-oauth.*portal.*Agente: .*claude/); assert.ok(card.textContent.includes(id));
});

test('without a title the initiative names it, and without either, the agent; a server that does not say it breaks nothing', async () => {
  const named = async more => (await open(row(more))).cards[0].querySelector('h3').textContent;
  assert.equal(await named({ title: null, initiatives: ['identity-oauth'] }), 'identity-oauth'); assert.equal(await named({ title: null, initiatives: [] }), 'Sesión de claude'); assert.equal(await named({}), 'Sesión de claude');
  const { cards: [card] } = await open(row({ title: null, initiatives: ['identity-oauth'] })); assert.match(words(card), /Iniciativa: .*identity-oauth/);
});

test('its dialogs carry the title, and the filter finds it by its title and its initiative', async () => {
  const app = await open(row({ title: 'Cierre de la fase 9', initiatives: ['identity-oauth'] }), row({ id: 'other', title: 'Otra cosa', initiatives: [] }));
  await app.click('Ver memoria de esta sesión'); assert.match(app.find(node => node.tagName === 'dialog').querySelector('h2').textContent, /Cierre de la fase 9/);
  for (const [query, shown] of [['fase 9', 1], ['OAUTH', 1], ['otra', 1], ['claude', 2], ['sin nada', 0]]) { await app.fill('list-filter', query); assert.equal(app.mount.querySelectorAll('article').length, shown, query); }
});
