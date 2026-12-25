import { MemoryApiError, type MemoryApi } from './memory-api.ts';
import { levelName } from './credentials.ts';
import type { Capabilities, Invitation, InvitationInput, IssuedInvitation, Project, ShareLevel } from './memory-types.ts';
import { button, confirmAction, date, el, field, formatError, formError, panel, panelDialog, submitButton } from './portal-ui.ts';

interface InvitationsPanel { target: HTMLElement; api: MemoryApi; capabilities: Capabilities; signal: AbortSignal; projects: Project[];
  /** While the only sight of a link is on the screen, nothing in the page goes elsewhere. */ setIssuing: (busy: boolean, said?: string) => void }

const statuses: Record<Invitation['status'], string> = {
  pending: 'Pendiente', used: 'Aceptada', revoked: 'Revocada', expired: 'Caducada', suspended: 'Suspendida',
};

/** The invitations of the instance (CA-22), for whoever has `invites.manage`. The link is shown once and Kairos sends no e-mail. */
export function mountInvitations({ target, api, capabilities, signal, projects, setIssuing }: InvitationsPanel): void {
  const create = panel('Invitar a una persona', 'Crea un enlace de un solo uso y envíalo tú: Kairos no manda correos. Quien lo acepte tendrá su usuario y un proyecto personal.');
  const form = el('form'); form.id = 'create-invitation'; create.append(form);
  const email = field(form, 'Correo de Google', { name: 'invite-email', type: 'email', max: 254, hint: 'Opcional. Con un correo, solo esa cuenta puede aceptar. En blanco, vale para quien tenga el enlace.' });
  const shared = el('fieldset', 'selection'); shared.append(el('legend', '', 'Acceso a proyectos'));
  const grants = Object.entries(capabilities.projects ?? {}).filter(([, project]) => project.share?.length).map(([id, project]) => {
    const title = projects.find(p => p.id === id)?.title ?? id;
    const level = field(shared, title === id ? id : `${title} (${id})`, { name: 'invite-level', choices: [['', 'Sin acceso'], ...project.share!.map((l): [string, string] => [l, levelName(l)])] });
    return { id, level };
  });
  if (grants.length) form.append(shared);
  const send = submitButton(form, 'Crear invitación'); const feedback = formError(form);

  const listing = panel('Invitaciones'); const list = el('div'); const status = formError(listing);
  listing.append(button('Actualizar invitaciones', () => void refresh(), 'button secondary'), list);
  target.append(create, listing);
  let generation = 0;
  async function refresh(): Promise<void> {
    const id = ++generation;
    try {
      const items = await api.invitations();
      if (signal.aborted || generation !== id) return;
      list.replaceChildren(...items.map(row));
      if (!items.length) list.append(el('p', 'hint', 'Sin invitaciones.'));
    } catch (error) {
      if (!signal.aborted && generation === id) list.replaceChildren(el('p', 'field-error', formatError(error)));
    }
  }
  function row(item: Invitation): HTMLElement {
    const box = el('article', 'access-row'); const name = item.email ?? 'Cualquier cuenta de Google';
    const badge = el('span', 'badge', statuses[item.status]); badge.dataset.status = item.status === 'pending' ? 'active' : 'revoked';
    box.append(el('h3', '', name), badge,
      el('p', 'hint', item.used_by ? 'Aceptada por ' + item.used_by + ': ' + date(item.used_at) : 'Caducidad: ' + date(item.expires_at)),
      el('p', 'hint', 'Creada por ' + item.created_by + (item.grants.length ? ' · ' + item.grants.map(g => g.project_id + ': ' + levelName(g.level)).join(', ') : '')));
    if (item.status !== 'pending' && item.status !== 'suspended') return box;
    const revoke = button('Revocar', () => confirmAction(signal, 'Revocar invitación', 'El enlace dejará de funcionar.', async () => {
      revoke.disabled = true;
      try {
        await api.revokeInvitation(item.id);
        if (!signal.aborted) status.textContent = 'Invitación revocada.';
      } catch (error) {
        if (!signal.aborted) status.textContent = error instanceof MemoryApiError && error.status === 409 ? 'Ya se había aceptado. Deshabilita al usuario si no debe entrar.' : formatError(error);
      }
      if (!signal.aborted) await refresh();
    }), 'button danger quiet');
    box.append(revoke);
    return box;
  }
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (send.disabled) return;
    send.disabled = true; feedback.textContent = ''; setIssuing(true, 'Creando la invitación. Copia su enlace antes de cambiar de vista.');
    const chosen = grants.filter(g => g.level.value).map(g => ({ project_id: g.id, level: g.level.value as ShareLevel }));
    const input: InvitationInput = { grants: chosen, ...(email.value.trim() ? { email: email.value.trim() } : {}) };
    try {
      const issued = await api.createInvitation(input);
      if (signal.aborted) return;
      await showLink(signal, issued); if (signal.aborted) return;
      setIssuing(false); email.value = ''; for (const g of grants) g.level.value = '';
      await refresh();
    } catch (error) {
      if (!signal.aborted) feedback.textContent = formatError(error) + ' Revisa la lista antes de crear otra invitación.';
    } finally { send.disabled = false; if (!signal.aborted) setIssuing(false); }
  });
  void refresh();
}

function showLink(signal: AbortSignal, issued: IssuedInvitation): Promise<void> {
  const { dialog: d, body, status } = panelDialog(signal, 'Envía este enlace',
    'Se muestra una sola vez. Mándalo solo a la persona invitada. Caduca: ' + date(issued.expires_at) + '.');
  const input = field(body, 'Enlace de la invitación', { name: 'invite-link', value: issued.url, multiline: true }) as HTMLTextAreaElement;
  input.readOnly = true; input.spellcheck = false; input.autocomplete = 'off';
  body.append(button('Copiar enlace', async () => {
    try { await navigator.clipboard.writeText(input.value); status.textContent = 'Enlace copiado.'; }
    catch { input.select(); status.textContent = 'Seleccionado. Usa la opción Copiar de tu navegador.'; }
  }, 'button secondary'));
  return new Promise(resolve => d.addEventListener('close', () => { input.value = ''; resolve(); }, { once: true }));
}
