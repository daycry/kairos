import type { MemoryApi } from './memory-api.ts';
import { mountAppsPanel } from './apps-panel.ts';
import { canOpenAccount, type Capabilities } from './memory-types.ts';
import { button, confirmAction, el, formatError, formError, identityRows, panel, sessionRows } from './portal-ui.ts';

interface AccountPanel {
  target: HTMLElement;
  api: MemoryApi;
  capabilities: Capabilities;
  actorId: string;
  signal: AbortSignal;
}

export function mountAccountPanel({ target, api, capabilities, actorId, signal }: AccountPanel): void {
  if (!canOpenAccount(capabilities)) {
    target.append(el('p', 'hint', 'Mi cuenta requiere una sesión de usuario.'));
    return;
  }
  const grid = el('div', 'settings-grid account-grid');
  target.append(grid);

  const identities = panel('Identidades vinculadas', 'Cuentas de Google con las que entras. Para cambiarlas, pide ayuda al administrador.');
  const linked = el('div');
  identities.append(button('Actualizar identidades', () => void loadIdentities(), 'button secondary'), linked);
  grid.append(identities);
  async function loadIdentities() {
    try {
      const items = await api.ownIdentities();
      if (!signal.aborted) identityRows(linked, items);
    } catch (error) {
      if (!signal.aborted) linked.replaceChildren(el('p', 'field-error', formatError(error)));
    }
  }
  void loadIdentities();

  const sessions = panel('Sesiones del portal', 'Revisa cuándo y desde dónde se ha iniciado sesión con tu cuenta.');
  const list = el('div'); const status = formError(sessions);
  const close = button('Cerrar las demás sesiones', () => confirmAction(signal, 'Cerrar las demás sesiones',
    'Tu sesión actual seguirá abierta. En los demás navegadores tendrás que volver a entrar.', async () => {
      close.disabled = true;
      try {
        const { revoked } = await api.revokeOtherSessions();
        if (signal.aborted) return;
        status.textContent = 'Sesiones cerradas: ' + revoked;
        await refresh();
      } catch (error) { status.textContent = formatError(error); }
      finally { close.disabled = false; }
    }), 'button danger quiet');
  sessions.append(button('Actualizar lista', () => void refresh(), 'button secondary'), close, list);
  grid.append(sessions);
  let generation = 0;
  async function refresh() {
    const id = ++generation;
    try {
      const items = await api.ownSessions();
      if (!signal.aborted && generation === id) sessionRows(list, items);
    } catch (error) {
      if (!signal.aborted && generation === id) list.replaceChildren(el('p', 'field-error', formatError(error)));
    }
  }
  void refresh();

  if (capabilities.actions.includes('apps.manage')) mountAppsPanel({ target: grid, api, actorId, signal });
}
