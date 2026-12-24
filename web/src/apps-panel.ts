import type { MemoryApi } from './memory-api.ts';
import type { ApiKey } from './memory-types.ts';
import { keyKind, keyOrigin, permissionNames } from './credentials.ts';
import { button, confirmAction, date, el, formatError, formError, isolated, panel } from './portal-ui.ts';

interface AppsPanel {
  target: HTMLElement;
  api: MemoryApi;
  actorId: string;
  signal: AbortSignal;
}

/** «Aplicaciones conectadas»: what enters Kairos as this user, and how to end it. Only its own, also for the global administrator, who has the rest in «Tokens y claves». */
export function mountAppsPanel({ target, api, actorId, signal }: AppsPanel): void {
  const section = panel('Aplicaciones conectadas', 'Programas y automatizaciones que entran en Kairos con tu cuenta. Revoca los que ya no uses.');
  section.append(el('p', 'hint', 'Aquí solo están los tuyos. Quien administra un proyecto no ve los de los demás miembros: para cortar su acceso, tiene que quitarlos del proyecto.'));
  const list = el('div'); const status = formError(section); status.tabIndex = -1;
  section.append(button('Actualizar aplicaciones', () => void refresh(), 'button secondary'), list);
  target.append(section);
  /** Said where the user is: the button it pressed may no longer exist. */
  const say = (message: string) => { status.textContent = message; status.focus(); };
  let generation = 0;

  async function refresh() {
    const id = ++generation;
    try {
      const items = await api.keys();
      if (signal.aborted || generation !== id) return;
      const mine = items.filter(item => item.owner?.id === actorId && !item.revoked_at);
      list.replaceChildren(...(mine.length ? mine.map(row) : [el('p', 'hint', 'Ninguna aplicación usa tu cuenta.')]));
    } catch (error) {
      if (!signal.aborted && generation === id) list.replaceChildren(el('p', 'field-error', formatError(error)));
    }
  }

  function row(item: ApiKey) {
    const article = el('article', 'access-row app-row');
    const name = (item.kind === 'oauth' ? item.client_name : item.name) || 'Aplicación sin nombre';
    const heading = el('h3'); heading.id = `app-${crypto.randomUUID()}`; heading.append(isolated(name));
    const expired = !!item.expires_at && Date.parse(item.expires_at) <= Date.now();
    const badge = el('span', 'badge', expired ? 'Caducada' : 'Activa'); badge.dataset.status = expired ? 'revoked' : 'active';
    const facts = el('dl', 'key-dates');
    const fact = (label: string, ...value: HTMLElement[]) => { const dd = el('dd'); dd.append(...value); facts.append(el('dt', '', label), dd); };
    fact('Tipo', el('span', '', keyKind(item)), ...keyOrigin(item));
    // How it starts is all that tells two machines with the same program apart: it is in the file or the settings of each one.
    const start = item.prefix;
    if (start) fact('Empieza por', isolated(start));
    fact('Proyectos', ...item.project_ids.flatMap((project, index) => index ? [el('span', '', ', '), isolated(project)] : [isolated(project)]));
    fact('Permisos', el('span', '', permissionNames(item.scopes)));
    fact('Creación', el('span', '', date(item.created_at)));
    fact('Caducidad', el('span', '', item.expires_at ? date(item.expires_at) : 'Sin caducidad'));
    fact('Último uso', el('span', '', item.last_used_at ? date(item.last_used_at) : 'Sin uso registrado'));
    const revoke = button('Revocar', () => confirmAction(signal, 'Revocar el acceso',
      ['«', isolated(name), '»', ...(start ? [' (empieza por ', isolated(start), ')'] : []), ' perderá el acceso en su próxima petición. La memoria guardada no se borra.'], () => void end()), 'button danger quiet');
    revoke.setAttribute('aria-describedby', heading.id);
    article.append(heading, badge, facts, revoke);
    async function end() {
      revoke.disabled = true;
      try {
        await api.revokeKey(item.id);
        if (signal.aborted) return;
        await refresh();
        if (!signal.aborted) say('Acceso revocado.');
      } catch (error) {
        if (signal.aborted) return;
        revoke.disabled = false;
        say(formatError(error) + ' Actualiza la lista antes de volver a intentarlo.');
      }
    }
    return article;
  }
  void refresh();
}
