import { MemoryApiError } from './memory-api.ts';
import type { Identity, Row, WebSession } from './memory-types.ts';

export function el<K extends keyof HTMLElementTagNameMap>(tag: K, className = '', text?: string): HTMLElementTagNameMap[K] {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}
export function button(text: string, action?: () => void, className = 'button'): HTMLButtonElement {
  const b = el('button', className, text); b.type = 'button'; if (action) b.addEventListener('click', action); return b;
}

// Spanish search ignores vowel accents and diaeresis while preserving the letter ñ.
export function searchText(value: string): string {
  return value.trim().toLocaleLowerCase('es').normalize('NFD').replace(/[\u0300\u0301\u0308]/gu, '').normalize('NFC');
}

export function date(value: unknown): string {
  const raw = typeof value === 'string' || typeof value === 'number' ? String(value) : ''; const d = new Date(raw); return raw && !Number.isNaN(d.getTime()) ? new Intl.DateTimeFormat('es', { dateStyle: 'medium', timeStyle: 'short' }).format(d) : 'Fecha no disponible';
}

/** A day without an hour (`2026-12-03`), which is of UTC: read with the hour of here, it could be the day before. */
export function day(value: string): string { return new Intl.DateTimeFormat('es', { dateStyle: 'medium', timeZone: 'UTC' }).format(new Date(value)); }

/** A figure and what it is for. */
export function figure(said: string, use: string): HTMLElement { const p = el('p'); p.append(el('strong', '', said), el('span', '', ` ${use}`)); return p; }
/** How much something is used, in a place of its own: it comes after the rest of the page, which does not wait for it nor needs it. */
export async function showUse<T>(box: HTMLElement, signal: AbortSignal, read: Promise<T>, draw: (found: T) => HTMLElement[]): Promise<void> {
  const place = el('div'); place.append(el('p', 'hint', 'Cargando el uso…')); box.append(place); let said: HTMLElement[];
  try { said = draw(await read); } catch { said = [el('p', 'hint', 'El uso no se ha podido cargar.')]; }
  if (!signal.aborted) place.replaceChildren(...said);
}

export function formatError(error: unknown): string {
  if (error instanceof MemoryApiError) {
    const remaining = Math.ceil(((error.retryAt ?? 0) - Date.now()) / 1000);
    return reason(error, remaining > 0 ? ` Vuelve a intentarlo en ${remaining} s.` : '');
  }
  return reason(error);
}
/** What failed, without saying how long to wait: for whoever shows the wait apart. */
export function reason(error: unknown, wait = ''): string {
  if (error instanceof MemoryApiError) return `${error.message}${wait}${error.requestId ? ` Referencia: ${error.requestId}.` : ''}`;
  return error instanceof Error && !(error instanceof TypeError) ? error.message : 'No se pudo completar la acción. Vuelve a intentarlo.';
}

const retrying = new WeakSet<object>();
/** Counts down in it. Not a live region: it would be read aloud each second. */
export function waitClock(): HTMLElement { const clock = el('p', 'hint wait-clock'); clock.setAttribute('role', 'timer'); return clock; }
export interface LimitedRead { error: unknown; clock: HTMLElement; button: HTMLButtonElement; /** What is read. While its own retry runs there is not another one. */ owner: object; /** Only a read: nobody pressed anything. */ retry: () => unknown }
/** A read refused by a limit is asked for again by itself when the wait ends, once. If it is refused again, the person decides. `button` waits too.
 * `said`: what the page adds to the reason. `stop`: something else was asked for. It also stops when `clock` leaves the page. */
export function retryAfterLimit({ error, clock, button: action, owner, retry }: LimitedRead): { said: string; stop: () => void } {
  const until = error instanceof MemoryApiError ? error.retryAt ?? 0 : 0; const alone = !retrying.has(owner); let turn: ReturnType<typeof setTimeout> | undefined; let end: ReturnType<typeof setTimeout> | undefined;
  const stop = () => { clearTimeout(turn); clearTimeout(end); clock.textContent = ''; action.disabled = false; };
  if (until <= Date.now()) { stop(); return { said: '', stop }; }
  const show = () => { const left = Math.ceil((until - Date.now()) / 1000); clock.textContent = left > 90 ? `Quedan ${Math.ceil(left / 60)} min.` : `Quedan ${Math.max(1, left)} s.`; turn = setTimeout(show, 1000); };
  const finish = () => {
    if (Date.now() < until) { end = setTimeout(finish, until - Date.now()); return; } // a clock of the browser may ring a little early
    const here = clock.isConnected; stop(); if (!here || !alone) return;
    retrying.add(owner); void Promise.resolve(retry()).catch(() => undefined).finally(() => retrying.delete(owner));
  };
  action.disabled = true; show(); end = setTimeout(finish, until - Date.now());
  return { said: alone ? ' Se volverá a intentar solo.' : ' Podrás volver a intentarlo al terminar la espera.', stop };
}

/** The change is made, and what follows it, reading the page again, is what failed. */
export const doneUnread = 'Hecho, pero no se pudo actualizar la página. Vuelve a cargarla.';

const statuses: Record<string, string> = { pending: 'Pendiente', running: 'En curso', succeeded: 'Verificado', success: 'Verificado',
  failed: 'Fallido', unknown: 'Por conciliar', observed: 'Observado', unverified: 'Sin validar', validated: 'Validado',
  accepted: 'Recibido', duplicate: 'Ya recibido', superseded: 'Sustituido', active: 'Activo', revoked: 'Revocado', off: 'Desactivada', summary: 'Resúmenes', full: 'Contenido completo' };
export function statusName(value: string): string { return statuses[value] ?? value; }
export function badge(value: string, prefix = '', name = statusName): HTMLElement {
  const span = el('span', 'badge', prefix + name(value)); span.dataset.status = value; return span;
}
export function empty(target: HTMLElement, title: string, message: string): void {
  const box = el('div', 'state empty'); box.append(el('span', 'empty-symbol', '◌'), el('h3', '', title), el('p', '', message)); target.append(box);
}
/** Reads of a row of the server, whose shape changes with each collection. */
export function text(value: unknown, fallback = ''): string { return typeof value === 'string' || typeof value === 'number' ? String(value) : fallback; }
export function list(value: unknown): string[] { return Array.isArray(value) ? value.filter((v): v is string => typeof v === 'string') : []; }
export function payload(row: Row): Row {
  const body = row.body && typeof row.body === 'object' ? { ...row, ...row.body as Row } : row;
  return body.payload && typeof body.payload === 'object' ? { ...body, ...body.payload as Row } : body;
}
export function rows(result: { items: Row[] }): Row[] { if (!Array.isArray(result.items)) throw new MemoryApiError(502, 'invalid_response'); return result.items; }

export function panel(title: string, description?: string): HTMLElement {
  const p = el('section', 'panel'); p.append(el('h2', '', title)); if (description) p.append(el('p', 'muted', description)); return p;
}
/** What each field had when it was drawn: what is different is what the person wrote. */
const given = new WeakMap<HTMLElement, string | boolean>();
export function field(form: HTMLElement, label: string, options: { name: string; value?: string; type?: string; required?: boolean; max?: number; hint?: string; multiline?: boolean; choices?: [string, string][] } ): HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement {
  const wrapper = el('div', 'field'); const id = `field-${crypto.randomUUID()}`; const lab = el('label', '', label); lab.htmlFor = id;
  const input = options.choices ? el('select') : options.multiline ? el('textarea') : el('input'); input.id = id; input.name = options.name;
  if (input instanceof HTMLInputElement) input.type = options.type ?? 'text';
  if (input instanceof HTMLSelectElement) for (const [value, labelText] of options.choices!) { const option = el('option', '', labelText); option.value = value; input.append(option); }
  input.value = options.value ?? ''; input.required = !!options.required;
  if (options.max && !(input instanceof HTMLSelectElement)) input.maxLength = options.max;
  if (input instanceof HTMLTextAreaElement) input.rows = 4;
  wrapper.append(lab, input);
  if (options.hint) { const hint = el('p', 'hint', options.hint); hint.id = `${id}-hint`; input.setAttribute('aria-describedby', hint.id); wrapper.append(hint); }
  given.set(input, input.value); form.append(wrapper); return input;
}
export function check(parent: HTMLElement, label: string | HTMLElement[], checked = false): HTMLInputElement {
  const lab = el('label', 'check'); const input = el('input'); input.type = 'checkbox'; input.checked = checked;
  const text = el('span'); if (typeof label === 'string') text.textContent = label; else text.append(...label);
  given.set(input, checked); lab.append(input, text); parent.append(lab); return input;
}
export function submitButton(form: HTMLFormElement, label: string): HTMLButtonElement { const b = button(label); b.type = 'submit'; form.append(b); return b; }
export function formError(form: HTMLElement): HTMLElement { const p = el('p', 'form-status'); p.setAttribute('role', 'status'); form.append(p); return p; }

/** Text of somebody else inside a sentence of ours: it can neither be markup nor change the direction of what surrounds it. */
export function isolated(text: string): HTMLElement { return el('bdi', '', text); }

export type Sentence = string | (string | HTMLElement)[];
/** `target` says only this. */
export function put(target: HTMLElement, sentence: Sentence): void {
  target.replaceChildren(...[sentence].flat().map(part => typeof part === 'string' ? el('span', '', part) : part));
}
export function paragraph(className: string, sentence: Sentence): HTMLElement { const p = el('p', className); put(p, sentence); return p; }

/** «Ana te ofrece el proyecto «», up to the name of the project. An older server does not say who. */
export function offering(offer: { by_username?: string | null }): Sentence[number][] { return offer.by_username ? ['«', isolated(offer.by_username), '» te ofrece el proyecto «'] : ['Te ofrecen el proyecto «']; }
/** With all the projects in view, a tab that is about one lets the person say which. The first is shown at once. */
export function projectChoice(target: HTMLElement, name: string, projects: { id: string; title: string }[], show: (id: string) => void): void {
  const selector = field(target, 'Proyecto', { name, value: projects[0].id, choices: projects.map(project => [project.id, project.title]) });
  selector.addEventListener('change', () => show(selector.value)); show(selector.value);
}

const views = new WeakMap<HTMLDialogElement, { status: HTMLElement; unsaved?: () => boolean; pending?: () => boolean }>();
/** What this field says now is what it was given, and not something that the person chose. */
export function givenNow(input: HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement): void { given.set(input, input.value); }
/** For a dialog whose fields do not say by themselves what is still to be saved. */
export function unsavedWhile(d: HTMLDialogElement, unsaved: () => boolean): void { views.get(d)!.unsaved = unsaved; }
/** Something was sent and nobody knows yet how it ended. The dialog asks by itself before it closes; this is for the page that goes away. */
export function pendingWhile(d: HTMLDialogElement, pending: () => boolean): void { views.get(d)!.pending = pending; }
const pendings = new Set<() => boolean>();
/** The same as `pendingWhile`, for a form of the page: what it sent and nobody knows how it ended. Until `signal`, when it goes away with its view. */
export function pendingHere(pending: () => boolean, signal?: AbortSignal): void { pendings.add(pending); signal?.addEventListener('abort', () => pendings.delete(pending), { once: true }); }
const openDialogs = () => [...document.querySelectorAll<HTMLDialogElement>('dialog')].filter(d => d.open);
/** Something typed or ticked that is still to be sent. A field that is off is already sent, or being sent. */
function holds(d: HTMLDialogElement): boolean {
  const own = views.get(d)?.unsaved; if (own) return own();
  return [...d.querySelectorAll<HTMLInputElement>('input'), ...d.querySelectorAll<HTMLTextAreaElement>('textarea'), ...d.querySelectorAll<HTMLSelectElement>('select')].some(input => given.has(input) && !input.disabled && !(input as HTMLInputElement).readOnly && input.type !== 'search'
    && !input.closest('fieldset')?.disabled && given.get(input) !== (input.type === 'checkbox' ? (input as HTMLInputElement).checked : input.value));
}
/** Leaving the portal would lose something written, or the answer of something sent. */
export const losesOnLeave = (): boolean => [...pendings].some(pending => pending()) || openDialogs().some(d => holds(d) || !!views.get(d)?.pending?.());
/** The page is about to show something else: closes what is open on top of it, asking the same as «Cerrar». `false`: something stays, with its reason. */
export function leaveDialogs(): boolean {
  const open = openDialogs(); const held = open.filter(holds).at(-1);
  if (held) { const { status } = views.get(held)!; status.textContent = 'Tienes algo sin guardar. Guárdalo, o cierra esta ventana para descartarlo, y después cambia de página.'; status.scrollIntoView({ block: 'nearest' }); return false; }
  for (const d of open.reverse()) { if (!d.dispatchEvent(new Event('cancel', { cancelable: true }))) return false; d.close(); }
  return true;
}

export function dialog(title: string, subtitle?: Sentence): { dialog: HTMLDialogElement; body: HTMLElement; status: HTMLElement } {
  const d = el('dialog', 'dialog'); const top = el('header', 'dialog-heading'); const heading = el('h2', '', title); heading.tabIndex = -1; heading.id = `dialog-${crypto.randomUUID()}`; d.setAttribute('aria-labelledby', heading.id);
  top.append(heading, button('Cerrar', () => { const event = new Event('cancel', { cancelable: true }); if (d.dispatchEvent(event)) d.close(); }, 'button quiet')); const body = el('div', 'dialog-body'); if (subtitle) { const text = el('p', 'muted'); text.append(...[subtitle].flat().map(part => typeof part === 'string' ? el('span', '', part) : part)); body.append(text); } const status = el('p', 'form-status'); status.setAttribute('role', 'status');
  views.set(d, { status }); d.append(top, body, status); document.body.append(d); const trigger = document.activeElement as HTMLElement | null;
  // The browser gives the focus back at `close()` and says `close` later: by then, whoever closed this may have put it in its place. Only a lost focus is looked after here.
  // What is behind may have been read again, without the button that opened this: then, the dialog below, or the page.
  d.addEventListener('close', () => { d.remove(); if (document.activeElement && document.activeElement !== document.body) return; (trigger?.isConnected ? trigger : [...document.querySelectorAll('dialog')].filter(other => other.open).at(-1)?.querySelector('h2') ?? document.querySelector<HTMLElement>('#main'))?.focus(); }, { once: true }); d.showModal(); return { dialog: d, body, status };
}

export function fieldError(input: HTMLElement, error: HTMLElement): (message?: string) => void {
  if (!error.id) error.id = 'error-' + crypto.randomUUID();
  input.setAttribute('aria-describedby', [input.getAttribute('aria-describedby'), error.id].filter(Boolean).join(' '));
  return (message = '') => {
    error.textContent = message;
    if (message) {
      input.setAttribute('aria-invalid', 'true');
      input.focus();
    } else input.removeAttribute('aria-invalid');
  };
}

export function panelDialog(signal: AbortSignal, title: string, subtitle?: Sentence) {
  const view = dialog(title, subtitle);
  const close = () => view.dialog.close();
  signal.addEventListener('abort', close, { once: true });
  view.dialog.addEventListener('close', () => signal.removeEventListener('abort', close), { once: true });
  return view;
}

export function confirmAction(signal: AbortSignal, title: string, description: Sentence, action: () => void): void {
  const { dialog: d, body } = panelDialog(signal, title, description);
  body.append(button('Confirmar', () => { d.close(); if (!signal.aborted) action(); }, 'button danger'));
}

export function identityRows(target: HTMLElement, identities: Identity[]): void {
  target.replaceChildren();
  if (!identities.length) target.append(el('p', 'hint', 'Sin identidades vinculadas.'));
  for (const identity of identities) {
    const row = el('article', 'identity-row');
    row.append(el('h3', '', identity.email || 'Correo no disponible'),
      el('p', 'hint', 'Vinculada: ' + date(identity.created_at)),
      el('p', 'hint', 'Último acceso: ' + (identity.last_login_at ? date(identity.last_login_at) : 'Sin accesos')));
    target.append(row);
  }
}
export function sessionRows(target: HTMLElement, sessions: WebSession[]): void {
  target.replaceChildren();
  if (!sessions.length) target.append(el('p', 'hint', 'Sin sesiones activas.'));
  for (const session of sessions) {
    const row = el('article', 'session-row');
    row.append(el('h3', '', session.current ? 'Sesión actual' : 'Sesión activa'),
      el('p', 'hint', 'IP: ' + (session.client_ip || 'No disponible')),
      el('p', 'hint', 'Inicio: ' + date(session.created_at)), el('p', 'hint', 'Caducidad: ' + date(session.expires_at)));
    target.append(row);
  }
}
