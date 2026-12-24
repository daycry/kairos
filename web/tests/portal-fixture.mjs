import vm from 'node:vm';
import { webcrypto } from 'node:crypto';
import { activityFixture } from './activity-fixture.mjs';
import { createDom, moduleLoader, fixtureApi } from './boundary-dom.mjs';

export const session = { actions: ['account.sessions'], delegate: {}, delegate_keys: {} };
const allowed = { alpha: ['read', 'write', 'publish', 'validate', 'admin'] };
/** What the server publishes for these scopes on a project: `admin` implies the other four. */
export const permits = scopes => ['publish', 'read', 'validate', 'write'].filter(scope => scopes.includes(scope) || scopes.includes('admin'));
export const admin = { actions: [...session.actions, 'projects.create', 'users.list', 'users.manage'], delegate: allowed, delegate_keys: allowed };

export async function portal({ loggedIn = true, username = 'Ana', scopes = ['read', 'write', 'admin', 'publish', 'validate'], capabilities = admin, route = '?view=search', hash = '', pathname = '/portal.html', visited = [], handler, time } = {}) {
  const { document, body, globals } = createDom();
  const mount = document.createElement('div'); mount.id = 'memory-app'; body.append(mount);
  const calls = []; const addresses = []; let pushes = 0; const location = { search: route, hash, pathname, origin: 'http://localhost:5173', assign(url) { visited.push(url); } };
  const streams = [];
  const actor = { id: 'ana-id', username, scopes, project_ids: ['alpha'] };
  const fetch = async (url, options) => {
    const path = url.replace('/memory-api', ''); const body = options.body ? JSON.parse(options.body) : undefined; calls.push({ path, options, body });
    const custom = await handler?.(path, body, options); if (custom !== undefined) return custom instanceof Response ? custom : new Response(JSON.stringify(custom));
    if (path.startsWith('/v1/activity?')) {
      const source = activityFixture(url, options); streams.push(source); return source.response;
    }
    if (path === '/v1/auth/me') return new Response(JSON.stringify(loggedIn ? { actor, csrf_token: 'csrf', capabilities: { projects: { alpha: { permissions: permits(scopes) } }, ...capabilities } } : { error: { code: 'unauthorized' } }), { status: loggedIn ? 200 : 401 });
    if (path === '/v1/projects') return new Response(JSON.stringify({ projects: [{ id: 'alpha', title: 'Proyecto Ágil 🚀', categories: ['Diseño / API'], capture_mode: 'summary' }] }));
    if (path.endsWith('/policy')) return new Response(JSON.stringify({ capture_mode: 'summary', temporal_projection: false }));
    return new Response(JSON.stringify({ items: [] }));
  };
  // What the page keeps in the browser or writes to its console, by whatever name it reaches them.
  const kept = []; const written = [];
  const storage = () => new Proxy({ getItem: () => null, setItem: (...entry) => kept.push(entry), removeItem() {} }, { set: (_, ...entry) => kept.push(entry.slice(0, 2)) });
  const stores = { localStorage: storage(), sessionStorage: storage() };
  const written_to = new Proxy(console, { get: () => (...values) => written.push(values) });
  const window = Object.assign(new EventTarget(), stores, { console: written_to });
  const context = vm.createContext({ document, window, ...stores, location, history: Object.fromEntries(['pushState', 'replaceState'].map(name => [name, (_a, _b, url) => { addresses.push(url); if (name === 'pushState') pushes++; location.hash = url.includes('#') ? '#' + url.split('#')[1] : ''; location.search = url.includes('?') ? `?${url.split('?')[1].split('#')[0]}` : ''; }])),
    ...globals,
    Event, EventTarget, setTimeout, clearTimeout, fetch, Response, URL, URLSearchParams, AbortController, DOMException, Intl, crypto: webcrypto, TextEncoder, TextDecoder,
    ...(time ? { Date: time.Date, setTimeout: time.setTimeout, clearTimeout: time.clearTimeout } : {}),
    navigator: { clipboard: { async writeText() {} } }, confirm: () => true, console: written_to });
  const load = moduleLoader(context);
  await (await load(new URL('../src/memory-portal.ts', import.meta.url))).evaluate(); await load.settle();
  // Back or forward: the browser changes the address and tells the page.
  const travel = async url => { const [query, fragment = ''] = url.split('#'); location.search = query; location.hash = fragment && '#' + fragment; window.dispatchEvent(new Event('popstate')); await load.settle(); };
  const tabs = () => mount.querySelectorAll('[data-tab]').map(tab => tab.textContent);
  return { body, mount, calls, travel, tabs, location, pushed: () => pushes, ...fixtureApi(body, { settle: load.settle }), context, document, streams, addresses, kept, written };
}
