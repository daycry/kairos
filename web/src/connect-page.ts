import { MemoryApiError, type MemoryApi } from './memory-api.ts';
import type { OAuthApplication, OAuthDecided, OAuthRequest, ShareLevel } from './memory-types.ts';
import { googleEntry } from './entry-pages.ts';
import { button, check, date, el, field, fieldError, formatError, formError } from './portal-ui.ts';

export const connectPage = '/app/connect';
export const devicePage = '/app/device';
const levels: Record<ShareLevel, string> = { read: 'Lectura', write: 'Escritura', read_write: 'Lectura y escritura' };
const maxProjects = 100; // of a decision, in the contract
const maxReads = 3;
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
function presented({ name, kind, host }: OAuthApplication, device: boolean): { title: string; type: string } {
  if (kind === 'first_party' && device) return { title: `Un programa que dice ser ${name} pide acceso a tu memoria`, type: 'Nombre que dice el programa. Kairos no puede comprobarlo.' };
  if (kind === 'first_party') return { title: `${name} pide acceso a tu memoria`, type: 'Aplicación de Kairos. Cualquier programa de tu equipo puede presentarse así.' };
  if (kind === 'cimd' && host) return { title: `Una aplicación de ${host} pide acceso a tu memoria`, type: `Identificada por su dominio: ${host}. El nombre lo dice la aplicación.` };
  return { title: 'Una aplicación sin verificar pide acceso a tu memoria', type: 'Se ha registrado ella misma. Nombre que dice la aplicación, sin verificar.' };
}

/** Where the request of a device comes from: the code that the user wrote and with which account, what to do once it is over, how to write another one, and how to go back when the account is another. */
export interface DeviceOrigin { code: string; account: string; over(): void; again(): void; changed(): void }

/**
 * The user answers an application that asks for access (CA-34). The same component is for the two flows: an application that waits elsewhere (`redirect_uri` null) gets no address back,
 * and the page shows the result. Such a request is only shown with its `device`: without the page of the code, nobody would have warned the user (R20, R21).
 */
export function connectEntry(api: MemoryApi, requestId: string, device?: DeviceOrigin): HTMLElement {
  const box = el('div', 'connect-page'); const view = el('div'); box.append(view);
  const status = formError(box);
  // What the user chose stays when the request is read again for the same account.
  let account: string | undefined;
  let loads = 0;
  const chosen = new Set<string>();
  let level: ShareLevel | undefined;
  let days: number | undefined;

  function show(title: string, ...content: HTMLElement[]): void {
    const heading = el('h2', '', title); heading.tabIndex = -1;
    status.textContent = ''; view.replaceChildren(heading, ...content); heading.focus();
    if (device) heading.scrollIntoView({ block: 'start' }); // with its warning
  }
  function gone(): void {
    if (!device) { show('Esta petición ya no sirve', el('p', 'muted', 'Ha caducado o ya se ha respondido. Si no has terminado, vuelve a conectar desde el programa que abrió esta página.')); return; }
    device.over();
    show('Este código ya no sirve', el('p', 'muted', 'Ha caducado o ya se ha respondido. Si no has terminado, pide otro código en el programa y escríbelo aquí.'), button('Escribir otro código', () => device.again(), 'button secondary'));
  }
  function codeFirst(): void {
    const link = el('a', '', 'Escribir el código'); link.href = devicePage;
    show('Falta el código del programa', el('p', 'muted', 'Esta petición es de un programa que muestra un código. Escríbelo para ver qué pide y decidir.'), link);
  }
  const notOpened = () => show('No se puede volver a la aplicación', el('p', 'muted', 'La dirección de vuelta de la aplicación no es válida y Kairos no la ha abierto. El programa no ha recibido ningún acceso: vuelve a él y empieza de nuevo.'));
  const signIn = () => show('Una aplicación quiere conectarse a Kairos', el('p', 'muted', 'Entra con tu cuenta de Google para ver qué aplicación es y decidir. Después volverás a esta petición.'), googleEntry(api));

  function busy(on: boolean): void {
    for (const tag of ['input', 'select', 'button'] as const) view.querySelectorAll(tag).forEach(control => { control.disabled = on; });
  }
  /** Why the page is another one now: after the title and with the focus, so it is in view wherever the user was. */
  function notify(...content: HTMLElement[]): void {
    const note = el('p', 'connect-notice'); note.setAttribute('role', 'status'); note.tabIndex = -1; note.append(...content);
    view.insertBefore(note, view.children[1] ?? null); note.focus();
  }

  /** Reads the session and the request, and shows them only if they are of the same account: another tab may enter with another one at any time. Only the last call counts. */
  async function load(notice = ''): Promise<void> {
    const turn = ++loads;
    busy(true); status.textContent = 'Comprobando la petición…';
    try {
      let request: OAuthRequest | undefined;
      for (let read = 0; !request; read++) {
        if (read === maxReads) throw new Error('La cuenta ha cambiado mientras se leía la petición. Vuelve a intentarlo.');
        const { actor } = await api.authenticate();
        if (turn !== loads) return;
        // The request of a device is of the account that wrote the code: for another one it is not there (R20), although the code still waits.
        if (device && actor.username !== device.account) { device.changed(); return; }
        const found = await api.oauthRequest(requestId).catch(async (error: unknown) => {
          if (!device || !(error instanceof MemoryApiError) || error.status !== 404 || (await api.authenticate()).actor.username === device.account) throw error;
          return undefined; // the account changed between the two reads
        });
        if (turn !== loads) return;
        if (!found) { device?.changed(); return; }
        if (found.account === actor.username) request = found;
      }
      const changed = account !== undefined && account !== request.account;
      account = request.account;
      if (changed) { chosen.clear(); level = days = undefined; }
      ask(request);
      if (changed) notify(el('span', '', 'Ahora estás con la cuenta '), el('bdi', '', account), el('span', '', '. Revisa la petición antes de responder.'));
      else if (notice) notify(el('span', '', notice));
    } catch (error) {
      if (turn !== loads) return;
      const code = error instanceof MemoryApiError ? error.status : undefined;
      if (code === 401) signIn();
      else if (code === 404) gone();
      else show('No se puede mostrar la petición', el('p', 'field-error', formatError(error)), button('Volver a intentar', () => void load(notice), 'button secondary'));
    }
  }

  function ask(request: OAuthRequest): void {
    if (request.redirect_uri !== null && !isApplicationAddress(request.redirect_uri)) { notOpened(); return; }
    if (request.redirect_uri === null && !device) { codeFirst(); return; }
    const who = presented(request.client, !!device);
    const facts = el('dl', 'key-dates');
    const fact = (name: string, ...values: HTMLElement[]) => { const value = el('dd'); value.append(...values); facts.append(el('dt', '', name), value); };
    if (device) fact('Código', el('strong', 'device-code', device.code), el('p', 'hint', 'Tiene que ser el mismo que muestra el programa. Si no lo es, rechaza la petición.'));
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
    // The first thing after the title: whoever sends its own code to somebody else counts on nobody reading it.
    const first = device ? [el('p', 'connect-warning', `Lo pide un programa que dice ser ${request.client.name ?? 'otra aplicación'}, quizá en otro equipo. Si alguien te ha enviado este enlace o este código, recházalo.`)] : [];
    const warning = el('p', 'connect-warning', 'Permite el acceso solo si acabas de iniciar tú esta conexión. La aplicación actuará con tu cuenta en los proyectos que elijas.');
    if (!request.projects.length) {
      const portal = el('a', '', 'Abrir Kairos'); portal.href = '/app/';
      actions.append(refuse);
      show(who.title, ...first, facts, el('p', '', 'No tienes ningún proyecto al que dar acceso. Crea uno en Kairos o pide permiso a quien administre el tuyo, y después recarga esta página.'), portal, actions);
      return;
    }

    const form = el('div', 'connect-choices');
    const levelField = field(form, 'Nivel de acceso', { name: 'level', value: level ??= request.level, choices: Object.entries(levels), hint: 'Lectura consulta la memoria. Escritura guarda, publica y valida. Ningún nivel da permisos de administración.' });
    const projects = el('fieldset', 'selection'); projects.tabIndex = -1;
    const list = el('div', 'connect-projects'); const wrong = el('p', 'field-error'); projects.append(el('legend', '', 'Proyectos'), wrong, list); form.append(projects);
    const report = fieldError(projects, wrong);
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
        const input = check(list, title === id ? [el('bdi', '', id)] : [el('bdi', '', title), el('span', '', ' ('), el('bdi', '', id), el('span', '', ')')], chosen.has(id)); input.name = 'project'; input.value = id;
        input.addEventListener('change', () => { if (input.checked) chosen.add(id); else chosen.delete(id); report(); status.textContent = ''; });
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
    show(who.title, ...first, facts, warning, form, actions);

    async function decide(approve: boolean): Promise<void> {
      if (refuse.disabled) return;
      if (approve && (!chosen.size || chosen.size > maxProjects)) {
        status.textContent = '';
        report(chosen.size ? `Elige como máximo ${maxProjects} proyectos.` : 'Elige al menos un proyecto.');
        return;
      }
      view.querySelector('.connect-notice')?.remove();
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
          status.scrollIntoView({ block: 'nearest' });
        }
      }
    }
    function finish(decided: OAuthDecided): void {
      device?.over();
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
