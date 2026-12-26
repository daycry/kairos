// K-10: «Desde tu última visita» starts where this account was last here, in this browser.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { startVisit, stillHere } from '../src/last-visit.ts';
import { portal, session } from './portal-fixture.mjs';

const minutes = 60_000; const start = Date.parse('2026-12-20T09:00:00Z');
const store = (initial = {}) => { const kept = new Map(Object.entries(initial)); return { kept, getItem: key => kept.get(key) ?? null, setItem: (key, value) => { kept.set(key, String(value)); }, removeItem: key => kept.delete(key) }; };

test('the first visit has none before; the next one starts where the last one ended', () => {
  const box = store(); assert.equal(startVisit('ana', start, () => box), undefined);
  assert.equal(startVisit('ana', start + 10 * minutes, () => box), undefined, 'the same visit');
  const next = start + 24 * 60 * minutes; assert.equal(startVisit('ana', next, () => box), start + 10 * minutes);
});

test('loading the page again does not lose it', () => {
  const box = store(); startVisit('ana', start, () => box); const next = start + 24 * 60 * minutes;
  for (const later of [0, 1, 20, 45, 70]) assert.equal(startVisit('ana', next + later * minutes, () => box), start, `${later} minutes later`);
  assert.equal(startVisit('ana', next + 200 * minutes, () => box), next + 70 * minutes, 'more than half an hour away is another visit');
});

test('being here, however long, is not another visit; it only says when this one ends', () => {
  const box = store(); startVisit('ana', start, () => box); const next = start + 24 * 60 * minutes; startVisit('ana', next, () => box);
  for (const later of [10, 50, 300]) assert.equal(stillHere('ana', next + later * minutes, () => box), start, `${later} minutes later`);
  assert.equal(startVisit('ana', next + 310 * minutes, () => box), start, 'a moment in another tab'); assert.equal(startVisit('ana', next + 400 * minutes, () => box), next + 310 * minutes);
  for (const broken of [() => { throw new Error('SecurityError'); }, () => undefined]) assert.equal(stillHere('ana', start, broken), undefined);
});

test('each account has its own, and nothing but two dates is kept', () => {
  const box = store(); startVisit('ana', start, () => box); assert.equal(startVisit('luis', start + 300 * minutes, () => box), undefined);
  assert.equal(startVisit('ana', start + 300 * minutes, () => box), start); assert.equal(box.kept.size, 2);
  for (const value of box.kept.values()) assert.match(value, /^\{("(seen|before)":\d+,?)+\}$/);
});

test('a store that is damaged, or that says a date to come, is a first visit and is written again', () => {
  const key = (() => { const box = store(); startVisit('ana', start, () => box); return [...box.kept.keys()][0]; })();
  for (const damaged of ['', '{', 'null', '[]', '7', '"x"', '{"seen":"ayer"}', '{"seen":null,"before":3}', `{"seen":${start + 9e9}}`, '{"seen":-5}']) {
    const box = store({ [key]: damaged }); assert.equal(startVisit('ana', start, () => box), undefined, damaged); assert.equal(startVisit('ana', start + 60 * minutes, () => box), start, damaged);
  }
  const box = store({ [key]: JSON.stringify({ seen: start, before: start + 9e9 }) }); assert.equal(startVisit('ana', start + minutes, () => box), undefined);
});

test('a browser that blocks the store does not break anything', () => {
  const blocked = [() => { throw new Error('SecurityError'); }, () => undefined, () => ({ getItem() { throw new Error('no'); }, setItem() { throw new Error('no'); } }), () => ({ getItem: () => null, setItem() { throw new Error('QuotaExceededError'); } })];
  for (const source of blocked) for (const at of [0, 60, 600]) assert.equal(startVisit('ana', start + at * minutes, source), undefined);
});

const at = '2026-12-01T10:00:00Z';
const summary = { since: at, generated_at: at, projects_truncated: false, attention: [], attention_more: {}, projects: [{ project_id: 'alpha', title: 'Alfa', capture_mode: 'summary', temporal_projection: true, jobs: { counts: {}, capped: [] }, memories: { counts: { observed: 4 }, rules: {}, truncated: false }, work: { needs_input: 0, doing: 0, items: [], truncated: false }, activity: { agents: [], truncated: false } }] };
const home = (kept, options = {}) => portal({ route: '', store: kept, capabilities: { ...session, projects: { alpha: { permissions: ['read'] } } }, handler: path => path.startsWith('/v1/overview') ? summary : undefined, ...options });
const since = app => Date.parse(new URL(app.calls.filter(call => call.path.startsWith('/v1/overview')).at(-1).path, 'http://fixture').searchParams.get('since'));
const range = app => app.mount.querySelector('.home-range').querySelectorAll('button').map(step => step.textContent + (step.attributes['aria-pressed'] === 'true' ? '*' : ''));

test('Inicio offers the last visit first, and asks for what came after it', async () => {
  const box = store(); const first = await home(box); assert.deepEqual(range(first), ['24 h*', '7 d']); assert.match(first.mount.textContent, /Nada nuevo en las últimas 24 horas/);
  const key = [...box.kept.keys()][0]; const seen = Date.now() - 3 * 24 * 60 * minutes; box.kept.set(key, JSON.stringify({ seen }));
  for (const turn of ['the second visit', 'the page loaded again']) { const app = await home(box); assert.deepEqual(range(app), ['Última visita*', '24 h', '7 d'], turn); assert.equal(since(app), seen, turn); assert.match(app.mount.textContent, /Nada nuevo desde tu última visita/); }
  const app = await home(box); await app.click('7 d'); assert.ok(Math.abs(Date.now() - since(app) - 7 * 24 * 60 * minutes) < minutes); await app.click('Última visita'); assert.equal(since(app), seen);
});

test('the visit is of whoever is in the portal, whatever the view, and coming back to the tab counts', async () => {
  const box = store(); const app = await home(box, { route: '?view=search' }); assert.equal(box.kept.size, 1); const [key] = box.kept.keys(); assert.match(key, /ana-id/);
  const seen = Date.now() - 24 * 60 * minutes; box.kept.set(key, JSON.stringify({ seen })); app.document.dispatchEvent(new Event('visibilitychange'));
  assert.equal(JSON.parse(box.kept.get(key)).before, seen); await app.click('Salir'); box.kept.clear(); app.document.dispatchEvent(new Event('visibilitychange')); assert.equal(box.kept.size, 0, 'nobody is in');
});

test('forty minutes looking at Inicio, and going on, keep the visit before; coming back after as long does not', async () => {
  let now = start; const time = { Date: class extends Date { constructor(...at) { super(...at.length ? at : [now]); } static now() { return now; } }, setTimeout, clearTimeout };
  const box = store(); await home(box, { time }); const [key] = box.kept.keys(); now = start + 24 * 60 * minutes; const app = await home(box, { time, route: '?view=home&project=alpha' }); assert.equal(since(app), start);
  const kept = () => JSON.parse(box.kept.get(key)); const see = hidden => { app.document.hidden = hidden; app.document.dispatchEvent(new Event('visibilitychange')); };
  now += 40 * minutes; await app.click('Actualizar vista'); assert.equal(since(app), start); now += 40 * minutes; await app.click('7 d'); await app.click('Última visita'); assert.equal(since(app), start);
  now += 40 * minutes; app.find(node => node.dataset?.view === 'search').dispatchEvent(new Event('click')); assert.equal(kept().before, start, 'another view');
  now += 40 * minutes; see(true); const left = now; assert.deepEqual(kept(), { seen: left, before: start }); now += 5 * minutes; see(false); assert.equal(kept().before, start, 'a moment in another tab');
  see(true); const gone = now; now += 40 * minutes; see(false); assert.equal(kept().before, gone, 'another visit'); await app.click('Salir');
});

test('with the store blocked Inicio works as in a first visit', async () => {
  const app = await home({ getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); } }); assert.deepEqual(range(app), ['24 h*', '7 d']); assert.match(app.mount.textContent, /Accesos rápidos/);
});
