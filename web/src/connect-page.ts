import { MemoryApiError, type MemoryApi } from './memory-api.ts';
import type { OAuthApplication, OAuthDecided, OAuthRequest, ShareLevel } from './memory-types.ts';
import { googleEntry } from './entry-pages.ts';
import { button, check, date, el, field, formatError, formError } from './portal-ui.ts';

export const connectPage = '/app/connect';
const levels: Record<ShareLevel, string> = { read: 'Lectura', write: 'Escritura', read_write: 'Lectura y escritura' };
const maxProjects = 100; // of a decision, in the contract
const loopback = ['127.0.0.1', '[::1]', 'localhost'];
/** Schemes that the browser itself runs or shows. Any other one that is not of the web opens an application. */
const browserSchemes = ['javascript:', 'vbscript:', 'data:', 'blob:', 'filesystem:', 'file:', 'about:', 'view-source:', 'ftp:', 'ws:', 'wss:'];

/** The request the address names, or '' when it names none. */
export function requestInAddress(): string {
  const id = new URLSearchParams(location.search).get('request') ?? '';
  return /^[A-Za-z0-9_-]{1,100}$/.test(id) ? id : '';
}

/** Whether the browser may be sent there. The server only gives good ones: this is the second lock (DC-06). */
function isApplicationAddress(value: unknown): value is string {
  if (typeof value !== 'string' || /[^!-~]/.test(value) || !URL.canParse(value)) return false;
  const url = new URL(value);
  if (url.username || url.password) return false;
  return url.protocol === 'https:' || (url.protocol === 'http:' ? loopback.includes(url.hostname) : !browserSchemes.includes(url.protocol));
}

/** Who asks, without trusting its name (R7): the title only has what the application cannot choose. A kind this page does not know is one nobody checked. */
function presented({ name, kind, host }: OAuthApplication): { title: string; type: string } {
  if (kind === 'first_party') return { title: `${name} pide acceso a tu memoria`, type: 'Aplicación de Kairos. Cualquier programa de tu equipo puede presentarse así.' };
  if (kind === 'cimd' && host) return { title: `Una aplicación de ${host} pide acceso a tu memoria`, type: `Identificada por su dominio: ${host}. El nombre lo dice la aplicación.` };
  return { title: 'Una aplicación sin verificar pide acceso a tu memoria', type: 'Se ha registrado ella misma. Nombre que dice la aplicación, sin verificar.' };
}

/**
 * The user answers an application that asks for access (CA-34). The same component is for the two flows: an application that waits elsewhere (`redirect_uri` null) gets no address back,
 * and the page shows the result.
 */
export function connectEntry(api: MemoryApi, requestId: string): HTMLElement {
  const box = el('div', 'connect-page'); const view = el('div'); box.append(view);
  const status = formError(box);
  // What the user chose stays when the request is read again.
  const chosen = new Set<string>();
  let level: ShareLevel | undefined;
  let days: number | undefined;

  function show(title: string, ...content: HTMLElement[]): void {
    const heading = el('h2', '', title); heading.tabIndex = -1;
    status.textContent = ''; view.replaceChildren(heading, ...content); heading.focus();
  }
  const gone = () => show('Esta petición ya no sirve', el('p', 'muted', 'Ha caducado o ya se ha respondido. Si no has terminado, vuelve a conectar desde el programa que abrió esta página.'));
  const notOpened = () => show('No se puede volver a la aplicación', el('p', 'muted', 'La dirección de vuelta de la aplicación no es válida y Kairos no la ha abierto. El programa no ha recibido ningún acceso: vuelve a él y empieza de nuevo.'));
  const signIn = () => show('Una aplicación quiere conectarse a Kairos', el('p', 'muted', 'Entra con tu cuenta de Google para ver qué aplicación es y decidir. Después volverás a esta petición.'), googleEntry(api));

  async function load(notice = ''): Promise<void> {
    status.textContent = 'Comprobando la petición…';
    try {
      await api.authenticate();
      ask(await api.oauthRequest(requestId));
      if (notice) status.textContent = notice;
    } catch (error) {
      const code = error instanceof MemoryApiError ? error.status : undefined;
      if (code === 401) signIn();
      else if (code === 404) gone();
      else show('No se puede mostrar la petición', el('p', 'field-error', formatError(error)), button('Volver a intentar', () => void load(notice), 'button secondary'));
    }
  }

  function ask(request: OAuthRequest): void {
    if (request.redirect_uri !== null && !isApplicationAddress(request.redirect_uri)) { notOpened(); return; }
    const who = presented(request.client);
    const facts = el('dl', 'key-dates');
    const fact = (name: string, ...values: HTMLElement[]) => { const value = el('dd'); value.append(...values); facts.append(el('dt', '', name), value); };
    fact('Aplicación', el('bdi', 'connect-name', request.client.name ?? 'Aplicación sin nombre'), el('p', 'hint', who.type));
    if (request.redirect_uri !== null) {
      const { host, hostname } = new URL(request.redirect_uri);
      fact('Dirección de vuelta', el('span', '', (host || request.redirect_uri) + (loopback.includes(hostname) ? ' (este equipo)' : '')), el('p', 'hint', request.redirect_uri));
    }
    fact('Pide', el('span', '', levels[request.level]));
    fact('Tu cuenta', el('bdi', '', request.account));
    fact('Responde antes de', el('span', '', date(request.expires_at)));
    const actions = el('div', 'connect-actions');
    const refuse = button('Rechazar', () => void decide(false), 'button secondary');
    const warning = el('p', 'connect-warning', 'Permite el acceso solo si acabas de iniciar tú esta conexión. La aplicación actuará con tu cuenta en los proyectos que elijas.');
    if (!request.projects.length) {
      const portal = el('a', '', 'Abrir Kairos'); portal.href = '/app/';
      actions.append(refuse);
      show(who.title, facts, el('p', '', 'No tienes ningún proyecto al que dar acceso. Crea uno en Kairos o pide permiso a quien administre el tuyo, y después recarga esta página.'), portal, actions);
      return;
    }

    const form = el('div', 'connect-choices');
    const levelField = field(form, 'Nivel de acceso', { name: 'level', value: level ??= request.level, choices: Object.entries(levels), hint: 'Lectura consulta la memoria. Escritura guarda, publica y valida. Ningún nivel da permisos de administración.' });
    const projects = el('fieldset', 'selection'); const list = el('div', 'connect-projects'); projects.append(el('legend', '', 'Proyectos'), list); form.append(projects);
    const daysField = field(form, 'Duración del acceso', { name: 'ttl', value: String(days ??= request.default_ttl_days), choices: request.ttl_days.map((n): [string, string] => [String(n), `${n} días`]) });
    const allow = button('Permitir acceso', () => void decide(true));
    actions.append(allow, refuse);

    /** The projects that admit the level. Returns how many chosen ones it had to take away. */
    function offer(): number {
      const offered = request.projects.filter(project => project.levels.includes(level!));
      const before = chosen.size;
      for (const id of chosen) if (!offered.some(project => project.id === id)) chosen.delete(id);
      list.replaceChildren();
      for (const { id, title } of offered) {
        const input = check(list, title === id ? id : `${title} (${id})`, chosen.has(id)); input.name = 'project'; input.value = id;
        input.addEventListener('change', () => { if (input.checked) chosen.add(id); else chosen.delete(id); status.textContent = ''; });
      }
      if (!offered.length) list.append(el('p', 'hint', 'Ninguno de tus proyectos admite este nivel. Elige otro, o pide permiso a quien administre el proyecto.'));
      return before - chosen.size;
    }
    levelField.addEventListener('change', () => {
      level = levelField.value as ShareLevel;
      const removed = offer();
      status.textContent = removed ? `Se ha desmarcado ${removed === 1 ? '1 proyecto que no admite' : `${removed} proyectos que no admiten`} este nivel.` : '';
    });
    daysField.addEventListener('change', () => { days = Number(daysField.value); });
    offer();
    show(who.title, facts, warning, form, actions);

    function busy(on: boolean): void {
      for (const tag of ['input', 'select', 'button'] as const) view.querySelectorAll(tag).forEach(control => { control.disabled = on; });
    }
    async function decide(approve: boolean): Promise<void> {
      if (refuse.disabled) return;
      if (approve && (!chosen.size || chosen.size > maxProjects)) {
        status.textContent = chosen.size ? `Elige como máximo ${maxProjects} proyectos.` : 'Elige al menos un proyecto.';
        (list.querySelector('input') ?? levelField).focus();
        return;
      }
      busy(true); status.textContent = 'Enviando tu respuesta…';
      try {
        finish(await api.decideOAuthRequest(requestId, approve ? { approve, project_ids: [...chosen], level: level!, ttl_days: days! } : { approve }));
      } catch (error) {
        const code = error instanceof MemoryApiError ? error.status : undefined;
        if (code === 401) signIn();
        else if (code === 404) gone();
        // The request still waits: a permission changed, or another tab renewed the CSRF token of the session.
        else if (code === 403) await load('Kairos no ha admitido la respuesta porque han cambiado tu sesión o tus permisos. Revisa los proyectos y vuelve a responder.');
        else {
          busy(false); (approve ? allow : refuse).focus();
          status.textContent = code === 422 ? 'Kairos no ha aceptado los datos. Revisa el nivel, los proyectos y la duración, y vuelve a intentarlo.' : formatError(error);
        }
      }
    }
    function finish(decided: OAuthDecided): void {
      const title = decided.status === 'approved' ? 'Acceso permitido' : 'Acceso rechazado';
      const nothing = decided.status === 'approved' ? '' : 'La aplicación no ha recibido ningún acceso. ';
      // A device has nowhere to go back to, nor has an application that was refused and is no longer known or allowed.
      if (request.redirect_uri === null || (nothing && decided.redirect_to === null)) {
        show(title, el('p', 'muted', nothing + (nothing ? 'Ya puedes cerrar esta página.' : 'Vuelve al programa: seguirá solo. Ya puedes cerrar esta página.')));
        return;
      }
      const target = decided.redirect_to;
      // Only to the address that the user saw, with the answer added to it.
      if (!isApplicationAddress(target) || !target.startsWith(request.redirect_uri + (request.redirect_uri.includes('?') ? '&' : '?'))) { notOpened(); return; }
      show(title, el('p', 'muted', nothing + 'Volviendo a la aplicación… Si no se abre, vuelve tú al programa.'));
      location.assign(target);
    }
  }

  if (requestId) void load(); else gone();
  return box;
}
