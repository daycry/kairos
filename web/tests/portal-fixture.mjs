import vm from 'node:vm';
import { webcrypto } from 'node:crypto';
import { activityFixture } from './activity-fixture.mjs';
import { createDom, moduleLoader, fixtureApi } from './boundary-dom.mjs';

export const session = { actions: ['account.password', 'account.sessions'], delegate: {}, delegate_keys: {} };
const allowed = { alpha: ['read', 'write', 'publish', 'validate', 'admin'] };
export const admin = { actions: [...session.actions, 'projects.create', 'users.list', 'users.manage'], delegate: allowed, delegate_keys: allowed };

export async function portal({ loggedIn = true, scopes = ['read', 'write', 'admin', 'publish', 'validate'], capabilities = admin, route = '?view=search', pathname = '/portal.html', visited = [], handler, time } = {}) {
  const { document, body, globals } = createDom();
  const mount = document.createElement('div'); mount.id = 'memory-app'; body.append(mount);
  const calls = []; const location = { search: route, pathname, origin: 'http://localhost:5173', assign(url) { visited.push(url); } };
  const streams = [];
  const actor = { id: 'ana-id', username: 'Ana', scopes, project_ids: ['alpha'] };
  const fetch = async (url, options) => {
    const path = url.replace('/memory-api', ''); const body = options.body ? JSON.parse(options.body) : undefined; calls.push({ path, options, body });
    const custom = await handler?.(path, body, options); if (custom !== undefined) return custom instanceof Response ? custom : new Response(JSON.stringify(custom));
    if (path.startsWith('/v1/activity?')) {
      const source = activityFixture(url, options); streams.push(source); return source.response;
    }
    if (path === '/v1/auth/login') loggedIn = true;
    if (path === '/v1/auth/me' || path === '/v1/auth/login') return new Response(JSON.stringify(loggedIn || path.endsWith('login') ? { actor, csrf_token: 'csrf', capabilities: path.endsWith('login') ? undefined : capabilities } : { error: { code: 'unauthorized' } }), { status: loggedIn || path.endsWith('login') ? 200 : 401 });
    if (path === '/v1/projects') return new Response(JSON.stringify({ projects: [{ id: 'alpha', title: 'Proyecto Ágil 🚀', categories: ['Diseño / API'], capture_mode: 'summary' }] }));
    if (path.endsWith('/policy')) return new Response(JSON.stringify({ capture_mode: 'summary', temporal_projection: false }));
    return new Response(JSON.stringify({ items: [] }));
  };
  const context = vm.createContext({ document, window: new EventTarget(), location, history: Object.fromEntries(['pushState', 'replaceState'].map(name => [name, (_a, _b, url) => { location.search = url.includes('?') ? `?${url.split('?')[1]}` : ''; }])),
    ...globals,
    Event, EventTarget, setTimeout, clearTimeout, fetch, Response, URL, URLSearchParams, AbortController, DOMException, Intl, crypto: webcrypto, TextEncoder, TextDecoder,
    ...(time ? { Date: time.Date, setTimeout: time.setTimeout, clearTimeout: time.clearTimeout } : {}),
    navigator: { clipboard: { async writeText() {} } }, confirm: () => true, console });
  const load = moduleLoader(context);
  await (await load(new URL('../src/memory-portal.ts', import.meta.url))).evaluate(); await load.settle();
  return { body, mount, calls, ...fixtureApi(body, { settle: load.settle }), context, document, streams };
}
