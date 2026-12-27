// CA-60 (T-88): the menu, its tabs and where each old address goes (DC-11, D-08), without a page.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { entries, menu, routeOf, tabsOf } from '../src/portal-routes.ts';

const user = { actions: ['account.sessions', 'projects.create'], delegate: {}, delegate_keys: {} };
const admin = { ...user, actions: [...user.actions, 'users.list', 'users.manage', 'invites.manage'] };
const names = list => list.map(item => item.title);

test('the menu has exactly the seven entries of DC-11, in order, and Diagnóstico only for the global administrator', () => {
  const seven = ['Inicio', 'Buscar', 'Memoria', 'Trabajo', 'Sesiones', 'Proyecto', 'Diagnóstico'];
  assert.deepEqual(menu(admin).map(view => entries[view].title), seven);
  assert.deepEqual(menu(user).map(view => entries[view].title), seven.slice(0, -1));
  // The administrator of a project is not the global one.
  assert.equal(menu({ ...user, delegate: { alpha: ['admin'] }, delegate_keys: { alpha: ['admin'] } }).includes('diagnostics'), false);
});

test('Revisión is after Memoria, for who may validate and read in some project of a server that has it (T-12)', () => {
  const reviews = (permissions, review = true) => ({ ...user, features: { observation_state: true, review }, projects: { alpha: { permissions } } });
  assert.deepEqual(menu(reviews(['read', 'validate'])).map(view => entries[view].title), ['Inicio', 'Buscar', 'Memoria', 'Revisión', 'Trabajo', 'Sesiones', 'Proyecto']);
  for (const without of [reviews(['read', 'write']), reviews(['validate']), reviews(['read', 'validate'], false)]) assert.equal(menu(without).includes('review'), false);
  assert.deepEqual(names(tabsOf('review', reviews(['read', 'validate']))), ['Propuestas', 'Archivadas']);
  assert.deepEqual(tabsOf('review', user), []);
  // With the address by hand it stays: the page explains.
  assert.deepEqual([routeOf('?view=review', user).view, routeOf('?view=review', user).refused], ['review', false]);
});

test('Compartir is there for whoever administers a project or has been offered one (T-91)', () => {
  const four = ['Captura', 'Compartir', 'Claves', 'Conectar agente'];
  assert.deepEqual(names(tabsOf('project', { ...user, projects: { alpha: { permissions: ['read'], share: ['read'] } } })), four);
  assert.deepEqual(names(tabsOf('project', { ...user, projects: { alpha: { permissions: [], owner_offer: { to: 'u', by: 'v', at: '2026-12-24T09:00:00Z' } } } })), four);
  assert.deepEqual(names(tabsOf('project', { ...user, projects: { alpha: { permissions: ['read', 'write'], share: [] } } })), ['Captura', 'Claves', 'Conectar agente']);
  assert.equal(routeOf('?view=project&tab=share', user).tab, 'capture');
});

test('each entry has its tabs, in the order of DC-11', () => {
  assert.deepEqual(names(tabsOf('search', user)), ['Buscar', 'Contexto', 'Preguntar', 'Ver como mapa']);
  assert.deepEqual(names(tabsOf('memory', user)), ['Memorias', 'Reglas', 'Documentos']);
  assert.deepEqual(names(tabsOf('work', user)), ['Equipo', 'Mías']);
  assert.deepEqual(names(tabsOf('project', user)), ['Captura', 'Claves', 'Conectar agente']);
  assert.deepEqual(names(tabsOf('diagnostics', admin)), ['Operaciones', 'Entregas', 'Eventos', 'Usuarios', 'Salud']);
  for (const view of ['home', 'sessions', 'account']) assert.deepEqual(tabsOf(view, admin), []);
  assert.deepEqual(names(tabsOf('project', { ...user, actions: [] })), ['Captura', 'Conectar agente'], 'no session of its own and nothing to issue: no list of keys');
  assert.deepEqual(names(tabsOf('project', { ...user, actions: [], delegate_keys: { alpha: ['read'] } })), ['Captura', 'Claves', 'Conectar agente']);
});

for (const [old, view, tab, address] of [
  ['observations', 'memory', 'memories', 'view=memory'], ['memory', 'memory', 'memories', undefined], ['rules', 'memory', 'rules', 'view=memory&tab=rules'],
  ['history', 'memory', 'memories', 'view=memory'], ['activity', 'sessions', '', 'view=sessions'], ['corpora', 'search', 'ask', 'view=search&tab=ask'],
  ['map', 'search', 'map', 'view=search&tab=map'], ['operations', 'diagnostics', 'operations', 'view=diagnostics'], ['settings', 'project', 'capture', 'view=project'],
  ['account', 'account', '', undefined], ['search', 'search', 'search', undefined], ['work', 'work', 'team', undefined], ['sessions', 'sessions', '', undefined],
]) test('an old address goes to its new home: ' + old, () => {
  const { view: found, tab: section, address: next } = routeOf('?view=' + old, admin);
  assert.deepEqual([found, section, next], [view, tab, address]);
});

test('a saved link keeps its project, its category and whatever else it had', () => {
  assert.equal(routeOf('?view=rules&project=alpha&category=Dise%C3%B1o+%2F+API&from=mail', admin).address, 'view=memory&project=alpha&category=Dise%C3%B1o+%2F+API&from=mail&tab=rules');
  assert.equal(routeOf('?view=memory&tab=rules&project=alpha', admin).address, undefined, 'a new address stays as it is');
});

test('Diagnóstico sends whoever is not the global administrator to Inicio, by its old name and by the new one', () => {
  for (const address of ['?view=operations&project=alpha', '?view=diagnostics&tab=users&project=alpha']) {
    const route = routeOf(address, user);
    assert.deepEqual([route.view, route.tab, route.address, route.refused], ['home', '', 'view=home&project=alpha', true], address);
  }
  assert.equal(routeOf('?view=diagnostics&tab=users', admin).refused, false);
});

test('without a view, or with one that never existed, the portal opens in Inicio', () => {
  assert.deepEqual(routeOf('', user), { view: 'home', tab: '', address: undefined, refused: false });
  assert.deepEqual(routeOf('?project=alpha', user), { view: 'home', tab: '', address: undefined, refused: false });
  for (const odd of ['nothing', 'constructor', '__proto__', '']) assert.equal(routeOf('?view=' + odd, admin).view, 'home', odd);
  assert.equal(routeOf('?view=nothing', user).address, 'view=home');
});

test('a tab that is not of the entry, or that this person does not have, opens the first one', () => {
  assert.deepEqual([routeOf('?view=memory&tab=users', admin).tab, routeOf('?view=memory&tab=users', admin).address], ['memories', 'view=memory']);
  assert.equal(routeOf('?view=project&tab=keys', { ...user, actions: [] }).tab, 'capture');
  assert.equal(routeOf('?view=sessions&tab=x', admin).address, 'view=sessions');
});
