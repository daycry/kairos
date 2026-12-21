import { MemoryApiError, type MemoryApi } from './memory-api.ts';
import { canOpenAccount, type Capabilities } from './memory-types.ts';
import { button, confirmAction, el, field, fieldError, formatError, formError, panel, sessionRows, submitButton } from './portal-ui.ts';

interface AccountPanel {
  target: HTMLElement;
  api: MemoryApi;
  capabilities: Capabilities;
  signal: AbortSignal;
}

export function mountAccountPanel({ target, api, capabilities, signal }: AccountPanel): void {
  if (!canOpenAccount(capabilities)) {
    target.append(el('p', 'hint', 'Mi cuenta requiere una sesión de usuario.'));
    return;
  }
  const grid = el('div', 'settings-grid account-grid');
  target.append(grid);
  if (capabilities.actions.includes('account.password')) mountPasswordForm(grid, api, signal, refresh);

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
}

function mountPasswordForm(grid: HTMLElement, api: MemoryApi, signal: AbortSignal, refresh: () => Promise<void>): void {
  const password = panel('Cambiar contraseña', 'Al cambiarla se cierran las demás sesiones del portal.');
  grid.append(password);
  const form = el('form');
  function passwordField(label: string, name: string, autocomplete: string) {
    const input = field(form, label, { name, type: 'password', required: true, max: 1024,
      hint: name === 'new_password' ? 'Entre 12 y 1024 caracteres.' : undefined }) as HTMLInputElement;
    input.setAttribute('autocomplete', autocomplete);
    const error = el('p', 'field-error'); error.id = name + '-error'; error.setAttribute('role', 'alert');
    input.closest('.field')!.append(error);
    return { input, report: fieldError(input, error) };
  }
  const current = passwordField('Contraseña actual', 'current_password', 'current-password');
  const next = passwordField('Contraseña nueva', 'new_password', 'new-password');
  const feedback = formError(form);
  const send = submitButton(form, 'Cambiar contraseña');
  password.append(form);
  const clear = () => { current.input.value = ''; next.input.value = ''; };
  signal.addEventListener('abort', clear, { once: true });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (send.disabled) return;
    current.report(); next.report(); feedback.textContent = ''; send.disabled = true;
    try {
      const request = api.changePassword(current.input.value, next.input.value);
      clear();
      await request;
      if (signal.aborted) return;
      feedback.textContent = 'Contraseña cambiada.';
      await refresh();
    } catch (error) {
      if (signal.aborted) return;
      if (error instanceof MemoryApiError && error.code === 'invalid_current_password') current.report('La contraseña actual es incorrecta.');
      else if (error instanceof MemoryApiError && error.code === 'invalid_password') next.report('La contraseña nueva debe tener entre 12 y 1024 caracteres.');
      else feedback.textContent = formatError(error);
    } finally { clear(); send.disabled = false; }
  });
}
