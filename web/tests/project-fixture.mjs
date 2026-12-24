// A portal in «Proyecto», with Alfa, which this person administers, and Beta, which it only reads (T-91).
import { portal, session } from './portal-fixture.mjs';

export const everything = ['publish', 'read', 'validate', 'write'];
export const words = node => node.textContent.replace(/\s+/g, ' ');
export const failed = (status, code) => Response.json({ error: { code } }, { status });
export const caps = (more = {}) => ({ ...session, actions: [...session.actions, 'projects.create'], delegate_keys: { alpha: ['admin', ...everything] }, projects: { alpha: { permissions: everything }, beta: { permissions: ['read'] } }, ...more });
export const both = [{ id: 'alpha', title: 'Alfa', capture_mode: 'summary' }, { id: 'beta', title: 'Beta', capture_mode: 'off' }];

export async function open(tab, { extraction = { server_enabled: true, pending_jobs: 0, disabled_jobs: 0 }, capabilities = caps(), project = 'alpha', projects = both, handler } = {}) {
  const app = await portal({ route: `?view=project&tab=${tab}${project ? '&project=' + project : ''}`, capabilities, handler: (path, body, options) => {
    const custom = handler?.(path, body, options); if (custom !== undefined) return custom;
    if (path === '/v1/projects' && options.method === 'GET') return { projects };
    const read = /^\/v1\/projects\/(.+)\/capture-policy$/.exec(path)?.[1]; if (read) return { project_id: read, capture_mode: projects.find(item => item.id === read).capture_mode, capture_allowed: true, extraction };
    if (path.endsWith('/policy') && options.method === 'PUT') return body;
  } });
  const button = label => app.find(node => node.tagName === 'button' && node.textContent === label);
  return { ...app, button };
}
