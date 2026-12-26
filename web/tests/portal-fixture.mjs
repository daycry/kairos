import vm from 'node:vm';
import { webcrypto } from 'node:crypto';
import { activityFixture } from './activity-fixture.mjs';
import { createDom, moduleLoader, fixtureApi } from './boundary-dom.mjs';

export const session = { actions: ['account.sessions'], delegate: {}, delegate_keys: {} };
const allowed = { alpha: ['read', 'write', 'publish', 'validate', 'admin'] };
/** Whether the browser asks before the page goes away. */
export const leaving = app => { const event = Object.defineProperty(new Event('beforeunload', { cancelable: true }), 'returnValue', { writable: true, value: true }); app.context.window.dispatchEvent(event); return event.defaultPrevented; };
/** What the server publishes for these scopes on a project: `admin` implies the other four. */
export const permits = scopes => ['publish', 'read', 'validate', 'write'].filter(scope => scopes.includes(scope) || scopes.includes('admin'));
export const admin = { actions: [...session.actions, 'projects.create', 'users.list', 'users.manage'], delegate: allowed, delegate_keys: allowed };

export async function portal({ loggedIn = true, username = 'Ana', scopes = ['read', 'write', 'admin', 'publish', 'validate'], capabilities = admin, route = '?view=search', hash = '', pathname = '/portal.html', visited = [], handler, time, store, hidden = false } = {}) {
  const { document, body, globals } = createDom(); document.hidden = hidden;
  const mount = document.createElement('div'); mount.id = 'memory-app'; body.append(mount);
  const calls = []; const addresses = []; let pushes = 0; const location = { search: route, hash, pathname, origin: 'http://localhost:5173', assign(url) { visited.push(url); } };
  const streams = [];
  const actor = { id: 'ana-id', username, scopes, project_ids: ['alpha'] };
  const fetch = async (url, options) => {
    // A test that does not answer `?view=summary` is a server that ignores the parameter.
    const asked = url.replace('/memory-api', ''); const summary = asked === '/v1/projects?view=summary'; const path = summary ? '/v1/projects' : asked;
    const body = options.body ? JSON.parse(options.body) : undefined; calls.push({ path, options, body, summary });
    const custom = (summary ? await handler?.(asked, body, options) : undefined) ?? await handler?.(path, body, options); if (custom !== undefined) return custom instanceof Response ? custom : new Response(JSON.stringify(custom));
    if (path.startsWith('/v1/activity?')) {
      const source = activityFixture(url, options); source.response.headers.set('Date', new (time?.Date ?? Date)().toUTCString()); streams.push(source); return source.response;
    }
    if (path === '/v1/auth/me') return new Response(JSON.stringify(loggedIn ? { actor, csrf_token: 'csrf', capabilities: { projects: { alpha: { permissions: permits(scopes) } }, ...capabilities } } : { error: { code: 'unauthorized' } }), { status: loggedIn ? 200 : 401 });
    if (path === '/v1/projects') return new Response(JSON.stringify({ projects: [{ id: 'alpha', title: 'Proyecto Ágil 🚀', categories: ['Diseño / API'], capture_mode: 'summary' }] }));
    if (path.endsWith('/policy')) return new Response(JSON.stringify({ capture_mode: 'summary', temporal_projection: false }));
    return new Response(JSON.stringify({ items: [] }));
  };
  // What the page keeps in the browser or writes to its console, by whatever name it reaches them.
  const kept = []; const written = [];
  const storage = () => new Proxy({ getItem: () => null, setItem: (...entry) => kept.push(entry), removeItem() {} }, { set: (_, ...entry) => kept.push(entry.slice(0, 2)) });
  const stores = { localStorage: store ?? storage(), sessionStorage: storage() };
  const written_to = new Proxy(console, { get: () => (...values) => written.push(values) });
  const window = Object.assign(new EventTarget(), stores, { console: written_to });
  // The steps of the browser: each one with its address and what the page wrote in it. Going to one tells the page later, as the browser does.
  const steps = [{ url: route + hash, state: null }]; let at = 0;
  const put = url => { location.hash = url.includes('#') ? '#' + url.split('#')[1] : ''; location.search = url.includes('?') ? `?${url.split('?')[1].split('#')[0]}` : ''; };
  const move = count => { if (!steps[at + count]) return; at += count; put(steps[at].url); window.dispatchEvent(new Event('popstate')); };
  const history = { get state() { return steps[at].state; }, go: count => queueMicrotask(() => move(count)),
    pushState(state, _title, url) { addresses.push(url); pushes++; put(url); steps.splice(++at, Infinity, { url, state: structuredClone(state) }); },
    replaceState(state, _title, url) { steps[at] = { url: url ?? steps[at].url, state: structuredClone(state) }; if (url !== undefined) { addresses.push(url); put(url); } } };
  const context = vm.createContext({ document, window, ...stores, location, history,
    ...globals,
    Event, EventTarget, setTimeout, clearTimeout, fetch, Response, URL, URLSearchParams, AbortController, DOMException, Intl, crypto: webcrypto, TextEncoder, TextDecoder,
    ...(time ? { Date: time.Date, setTimeout: time.setTimeout, clearTimeout: time.clearTimeout } : {}),
    navigator: { clipboard: { async writeText() {} } }, confirm: () => true, console: written_to });
  const load = moduleLoader(context);
  await (await load(new URL('../src/memory-portal.ts', import.meta.url))).evaluate(); await load.settle();
  // A number: that many steps, back or forward. An address: a step that was before all of these ones, or a link inside the page. The page may undo it a moment later.
  const travel = async to => {
    if (typeof to === 'number') move(to);
    else if (to.split('#')[0] === location.search) { steps.splice(++at, Infinity, { url: to, state: null }); put(to); window.dispatchEvent(new Event('popstate')); }
    else { steps.unshift({ url: to, state: { step: (steps[0].state?.step ?? 0) - 1 } }); at = 0; put(to); window.dispatchEvent(new Event('popstate')); }
    await load.settle(); await new Promise(resolve => setTimeout(resolve, 60)); await load.settle();
  };
  const tabs = () => mount.querySelectorAll('[data-tab]').map(tab => tab.textContent);
  return { body, mount, calls, travel, tabs, location, pushed: () => pushes, steps: () => steps.map(({ url }, index) => (index === at ? '> ' : '') + url.replace(/^.*\?/, '')), ...fixtureApi(body, { settle: load.settle }), context, document, streams, addresses, kept, written };
}
