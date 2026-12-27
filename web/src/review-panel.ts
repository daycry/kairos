import { MemoryApiError, unanswered, type MemoryApi } from './memory-api.ts';
import type { MemoryRef } from './memory-card.ts';
import { mountList } from './list-panel.ts';
import { reviewsIn, type Capabilities, type Project, type ReviewDecided, type ReviewPage, type ReviewProposal, type Row } from './memory-types.ts';
import { badge, button, date, day, el, empty, formatError, isolated, projectChoice, put, reason, retryAfterLimit, text, waitClock, type Sentence } from './portal-ui.ts';

export interface ReviewPanel {
  target: HTMLElement; api: MemoryApi; signal: AbortSignal; projects: Project[]; category: string; capabilities: Capabilities; tab: string;
  announce: (message: Sentence) => void; memoryCard: (row: Row) => HTMLElement; openMemory: (memory: MemoryRef) => void;
}
type Action = 'accept' | 'snooze' | 'reject';
type Refresh = () => Promise<boolean>;
interface Place { target: HTMLElement; status: HTMLElement; signal: AbortSignal; project: Project }
/** A proposal on the screen. `told`: what happens with it is said there, next to what was pressed. */
interface Entry { node: HTMLElement; read: HTMLButtonElement; told: HTMLElement; key: string }
/** Built each time it is said: the title is an element, and one cannot be in two places. */
type Message = () => (string | HTMLElement)[];

const nothing: Refresh = async () => true;
const untitled = 'Memoria sin título';
const snooze = 30;
/** A sentence about one memory. Its title is somebody else's text. */
const about = (before: string, title: string, after: string): (string | HTMLElement)[] => [`${before}«`, isolated(title), `»${after}`];
/** What says how something went, next to the buttons that did it. */
function toldBox(): HTMLElement { const box = el('p', 'review-said'); box.setAttribute('role', 'status'); return box; }
const off = 'Las propuestas automáticas están desactivadas en este servidor. Puedes seguir archivando a mano desde la ficha de cada memoria, y lo que ya estaba propuesto se puede seguir decidiendo.';
const changeable = 'Quien instala Kairos puede cambiar el plazo o apagar las propuestas.';
/** When a proposal comes. `days`: the term, when the server says it. */
function conditions(days: number | undefined): string {
  const measured = days ? `más de ${days} días` : 'más tiempo que el plazo de esta instalación';
  const older = days ? `de más de ${days} días` : 'más antigua que el plazo';
  return `Para que Kairos proponga algo, el uso tiene que llevar midiéndose ${measured}, con actividad en 30 días distintos de ese plazo y en los últimos 30 días, y tiene que haber alguna memoria ${older} que nadie haya citado ni abierto en ese tiempo.`;
}
/** What a decision that closes a proposal keeps it quiet: twice the term. */
const silence = (days: number | undefined) => days ? `${2 * days} días` : 'mucho tiempo';
function introduction(days: number | undefined): string {
  const first = 'Archivar no borra: la memoria deja de salir en las búsquedas y puedes desarchivarla cuando quieras, en «Archivadas» o desde su ficha. Antes de decidir, «Leer la memoria» enseña su texto.';
  return days === 0 ? first : `${first} «Posponer» la quita ${snooze} días; «No archivar» y «Sigue valiendo», ${days ? silence(days) : 'mucho más tiempo'}.`;
}

/** Why it is here and what accepting it does. A newer server may send a `kind` or a `reason` that is not known. */
function why({ kind, reason: cause }: ReviewProposal, days: number | undefined): string {
  const known = cause === 'unused'; const long = days ? `en más de ${days} días` : 'en mucho tiempo';
  if (kind === 'archive') return `${known ? `Nadie la ha citado ni abierto ${long}` : 'Kairos la propone por un motivo que esta página no conoce'}: si la archivas, deja de salir en las búsquedas, el contexto y las listas, pero no se borra.`;
  if (kind === 'review') return `${known ? `Está validada, pero nadie la ha citado ni abierto ${long}` : 'Kairos pide releerla por un motivo que esta página no conoce'}: si confirmas que sigue valiendo, se queda como está y no se archiva.`;
  return 'Kairos la propone por un motivo que esta página no conoce, así que aquí no se puede aceptar. Vuelve a cargar la página para ponerla al día.';
}
/** From what the server answers: what is on the screen may be older. */
function decided({ kind, status }: ReviewDecided, title: string, days: number | undefined): Message {
  if (status === 'snoozed') return () => about('', title, ` pospuesta ${snooze} días.`);
  if (status === 'rejected') return () => about('Propuesta descartada: ', title, ` no se ha tocado y no se volverá a proponer en ${silence(days)}.`);
  if (status === 'accepted' && kind === 'review') return () => about('', title, ' sigue valiendo: se queda como está. No se ha archivado.');
  if (status === 'accepted' && kind === 'archive') return () => about('', title, ' archivada. No se ha borrado: está en «Archivadas», donde puedes desarchivarla.');
  return () => about('', title, ': decisión guardada.');
}

/** Revisión: what waits for a decision and what is archived, of one project at a time. Returns its refresh. */
export function mountReview(options: ReviewPanel): Refresh {
  const { target, signal, capabilities, category, tab } = options;
  if (!capabilities.features?.review) { empty(target, 'Este servidor todavía no tiene la revisión', 'Hay que actualizar Kairos para archivar memorias y ver lo que propone.'); return nothing; }
  const allowed = options.projects.filter(project => reviewsIn(capabilities, project.id));
  if (!allowed.length) {
    empty(target, options.projects.length === 1 ? 'En este proyecto no puedes revisar' : 'No puedes revisar', 'Hace falta poder validar y leer en el proyecto. Pídeselo a quien lo administra.');
    return nothing;
  }
  const chooser = el('div', 'review-project'); const place = el('div'); target.append(chooser, place);
  let shown: AbortController | undefined; let refresh = nothing;
  signal.addEventListener('abort', () => shown?.abort(), { once: true });
  projectChoice(chooser, 'review-project', allowed, id => {
    shown?.abort(); shown = new AbortController(); place.replaceChildren();
    if (category) place.append(el('p', 'hint', 'La revisión es del proyecto entero, no solo de la categoría elegida.'));
    const status = el('p', 'review-status'); status.setAttribute('role', 'status'); status.tabIndex = -1;
    const here: Place = { target: place, status, signal: shown.signal, project: allowed.find(project => project.id === id)! };
    refresh = tab === 'archived' ? archived(options, here) : proposals(options, here);
  });
  return () => refresh();
}

function proposals({ api, announce, openMemory }: ReviewPanel, { target, status, signal, project }: Place): Refresh {
  const route = `/v1/projects/${encodeURIComponent(project.id)}/review`;
  const intro = el('p', 'muted'); const count = el('p', 'hint'); const list = el('div'); const none = el('div'); const stopped = el('div');
  let last = () => read(false, 1);
  const again = button('Volver a intentar', () => void last(), 'button secondary'); again.hidden = true; const clock = waitClock(); let wait: { said: string; stop: () => void } | undefined;
  const more = button('Cargar más', () => void loadMore(), 'button secondary'); more.hidden = true;
  target.append(intro, stopped, status, clock, again, count, list, none, more);
  const rows = new Map<string, Entry>(); const sending = new Set<string>();
  /** Decided or gone while this page was open: a reading that left before must not bring them back. */
  const done = new Set<string>();
  /** The memory whose card was opened last, to come back to it. */
  let seen: { id: string; opener: HTMLElement } | undefined;
  let cursor: string | null = null; let since: string | null = null; let days: number | undefined; let generation = 0; let reading = false; let drawn = false;
  signal.addEventListener('abort', () => wait?.stop(), { once: true });
  void read(false, 1);
  return refresh;

  /** Reads until there are `want` rows, from the start or from where it was left (`append`). `said` stays in the status. */
  async function read(append: boolean, want: number, said?: Message): Promise<boolean> {
    const current = ++generation; last = () => read(append, want, said); wait?.stop(); again.hidden = true; reading = true; more.setAttribute('aria-disabled', 'true');
    put(status, said?.() ?? (drawn ? 'Actualizando…' : 'Cargando las propuestas…'));
    try {
      const found: ReviewProposal[] = []; let from = append ? cursor : null; let page: ReviewPage;
      do {
        const query = new URLSearchParams({ status: 'open', limit: '50' }); if (from) query.set('cursor', from);
        page = await api.request<ReviewPage>(`${route}?${query}`, 'GET', undefined, signal);
        if (signal.aborted || current !== generation) return false;
        if (!Array.isArray(page.items) || page.has_more && !page.next_cursor) throw new MemoryApiError(502, 'invalid_response');
        found.push(...page.items); from = page.has_more ? page.next_cursor : null;
      } while (from && found.filter(item => !done.has(item.id)).length < want);
      cursor = from; since = page.measured_since; days = page.archive_after_days; drawn = true;
      intro.textContent = introduction(days); stopped.replaceChildren(...(days === 0 ? [el('p', 'callout', off)] : []));
      const before = new Map(rows); if (!append) rows.clear();
      for (const item of found) {
        if (done.has(item.id) || rows.has(item.id)) continue;
        const kept = before.get(item.id); const entry = kept?.key === keyOf(item) ? kept : draw(item);
        rows.set(item.id, entry); if (append) list.append(entry.node);
      }
      if (!append) list.replaceChildren(...[...rows.values()].map(entry => entry.node));
      put(status, said?.() ?? ''); counted(); return true;
    } catch (error) {
      if (signal.aborted || current !== generation) return false;
      // No access any more: the titles do not stay, neither in the rows nor in what was being said.
      const shut = error instanceof MemoryApiError && [401, 403, 404].includes(error.status);
      if (shut) { rows.clear(); cursor = null; list.replaceChildren(); none.replaceChildren(); stopped.replaceChildren(); count.textContent = ''; more.hidden = true; }
      wait = retryAfterLimit({ error, clock, button: again, owner: list, retry: () => last() });
      put(status, [...(shut ? [] : said?.() ?? []), ` No se pudo cargar la lista. ${reason(error)}${wait.said}`]); again.hidden = false; return false;
    } finally { if (current === generation) { reading = false; more.removeAttribute('aria-disabled'); } }
  }

  async function loadMore(): Promise<void> {
    if (reading) return; const had = rows.size;
    if (!await read(true, 1) || cursor) return;
    // The button is gone: the keyboard goes on with what it brought.
    [...rows.values()][had]?.read.focus();
  }

  /** The ids around this one, the following ones first: where to go when it is gone. */
  function around(id: string): string[] {
    const ids = (Array.from(list.children) as HTMLElement[]).map(node => node.dataset.id ?? ''); const at = ids.indexOf(id);
    return at < 0 ? [] : [...ids.slice(at + 1), ...ids.slice(0, at).reverse()];
  }
  function first(ids: string[]): Entry | undefined { return ids.map(id => rows.get(id)).find(Boolean); }
  /** The keyboard is in that row, or nowhere. */
  function held(node: HTMLElement): boolean { return document.activeElement === document.body || document.activeElement?.closest('.review-item') === node; }

  /** Something changed from the card: as many rows as there were, and back to the same one or its neighbour. */
  async function refresh(): Promise<boolean> {
    const opened = seen; const near = opened ? [opened.id, ...around(opened.id)] : [];
    if (!await read(false, rows.size || 1)) return false;
    if (!opened) return true;
    const back = () => { if (!opened.opener.isConnected) (first(near)?.read ?? status).focus(); };
    const open = document.querySelector<HTMLDialogElement>('dialog');
    if (open?.open) open.addEventListener('close', back, { once: true }); else back();
    return true;
  }

  function counted(): void {
    const size = rows.size; count.textContent = size ? `${size} ${size === 1 ? 'propuesta cargada' : 'propuestas cargadas'}${cursor ? ' · hay más' : ''}` : '';
    more.hidden = !cursor; none.replaceChildren(); if (size || cursor) return;
    if (days === 0) { empty(none, 'No hay nada que decidir', 'Kairos no va a proponer nada mientras las propuestas sigan desactivadas.'); return; }
    if (!since) { explain('Este proyecto aún no se mide', 'Ningún agente ha enviado todavía lo que recibe o cita, así que Kairos no propone nada.', conditions(days), changeable); return; }
    // The first day has to be older than the term.
    const earliest = days ? Date.parse(since) + (days + 1) * 864e5 : 0;
    explain('No hay nada que decidir', `Se mide desde el ${day(since)}.${earliest > Date.now() ? ` La primera propuesta no puede llegar antes del ${day(new Date(earliest).toISOString())}.` : ''}`, conditions(days), changeable);
  }

  /** The empty queue, one idea in each paragraph: a single long one is not read. */
  function explain(title: string, lead: string, ...others: string[]): void {
    empty(none, title, lead); none.firstElementChild!.append(...others.map(line => el('p', '', line)));
  }

  function keyOf(item: ReviewProposal): string { return JSON.stringify([item, days]); }

  function draw(item: ReviewProposal): Entry {
    const node = el('article', 'result-card review-item'); node.dataset.id = item.id; const title = item.title || untitled;
    const meta = el('div', 'card-meta'); meta.append(badge(item.validation_status), el('span', '', `Propuesta el ${date(item.created_at)}`));
    const open = (opener: HTMLElement) => { seen = { id: item.id, opener }; openMemory({ project_id: project.id, item_id: item.item_id, title }); };
    const heading = el('h3'); const name = button(title, () => open(name), 'title-button'); heading.append(name);
    const actions = el('div', 'card-actions');
    const look = button('Leer la memoria', () => open(look), 'button secondary'); look.setAttribute('aria-label', `Leer la memoria: ${title}`); actions.append(look);
    const offer = (label: string, action: Action, kind = 'button secondary') => {
      const made = button(label, undefined, kind); made.setAttribute('aria-label', `${label}: ${title}`);
      // The second click of a double click lands on the row that has just moved up.
      made.addEventListener('click', event => { if (!((event as MouseEvent).detail > 1)) void decide(item, title, action); });
      actions.append(made);
    };
    if (item.kind === 'archive') offer('Archivar', 'accept', 'button primary');
    else if (item.kind === 'review') offer('Sigue valiendo', 'accept', 'button primary');
    // With the term at 0 nothing brings back what is snoozed.
    if (days !== 0) offer(`Posponer ${snooze} días`, 'snooze');
    // To dismiss a `review` does the same as to accept it: it is not offered twice.
    if (item.kind !== 'review') offer(item.kind === 'archive' ? 'No archivar' : 'Quitar la propuesta', 'reject', 'button quiet');
    const told = toldBox(); node.append(meta, heading, el('p', 'review-why', why(item, days)), actions, told);
    return { node, read: look, told, key: keyOf(item) };
  }

  /** Sent once. When it is not known how it ended, the list says: a `snooze` sent again would count its days again. */
  async function decide(item: ReviewProposal, title: string, action: Action): Promise<void> {
    if (sending.has(item.id)) return; sending.add(item.id);
    const entry = rows.get(item.id); if (entry) entry.told.textContent = 'Guardando la decisión…';
    let answer: ReviewDecided;
    try {
      answer = await api.request<ReviewDecided>(`${route}/${encodeURIComponent(item.id)}`, 'POST', action === 'snooze' ? { action, snooze_days: snooze } : { action });
    } catch (error) {
      await failed(item.id, title, action, error); return;
    } finally { sending.delete(item.id); }
    done.add(item.id); const message = decided(answer, title, days);
    if (signal.aborted) { announce(message()); return; }
    const row = rows.get(item.id); if (!row) { put(status, message()); return; }
    const here = held(row.node); const near = around(item.id);
    row.node.remove(); rows.delete(item.id); put(status, message()); counted();
    if (here) (first(near)?.read ?? status).focus();
    // Nothing left in sight: the next page, or what the server says of an empty queue.
    if (!rows.size) await read(!!cursor, 1, message);
  }

  async function failed(id: string, title: string, action: Action, error: unknown): Promise<void> {
    const code = error instanceof MemoryApiError ? error.code : ''; const answered = error instanceof MemoryApiError ? error.status : 0;
    const gone = code === 'review_conflict' || answered === 404; const stale = code === 'review_stale';
    const unknown = !gone && !stale && answered !== 429 && unanswered(error);
    const message: Message = code === 'review_conflict' ? () => about('Ya se había decidido sobre ', title, ' de otra forma. No se ha cambiado nada.')
      : answered === 404 ? () => about('La propuesta de ', title, ' ya no está: la memoria se ha retirado o la propuesta se ha quitado.')
      : stale ? () => about('', title, ` se ha validado, citado o sustituido desde que se propuso: no se ha archivado.${days === 0 ? '' : ' Puede seguir en la lista hasta que Kairos la revise otra vez.'}`)
      : unknown ? () => about('No se ha podido confirmar la decisión sobre ', title, `: puede que se haya guardado.${action === 'snooze' ? ' No la vuelvas a posponer sin comprobarlo: los días contarían otra vez desde hoy.' : ''}`)
      : () => [...about('No se ha guardado la decisión sobre ', title, '. '), formatError(error)];
    if (gone) done.add(id);
    if (signal.aborted) { announce(message()); return; }
    const row = rows.get(id); if (!row) { put(status, message()); return; }
    if (gone) { await drop(id, row, message); return; }
    put(row.told, message());
    if (!stale && !unknown) return;
    const here = held(row.node); const near = [id, ...around(id)];
    if (!await read(false, rows.size)) return;
    const back = first(near); put(back?.told ?? status, message());
    if (here) (back?.read ?? status).focus();
  }

  /** Only that row goes, and what happened is said in its place. */
  async function drop(id: string, row: Entry, message: Message): Promise<void> {
    const here = held(row.node); const near = around(id);
    for (const child of [...row.node.children]) if (child !== row.told) child.remove();
    row.node.className = 'result-card review-note'; row.told.tabIndex = -1; put(row.told, message()); rows.delete(id); counted();
    if (here) (first(near)?.read ?? row.told).focus();
    if (!rows.size && cursor) await read(true, 1);
  }
}

function archived({ api, announce, memoryCard }: ReviewPanel, { target, status, signal, project }: Place): Refresh {
  const sending = new Set<string>();
  target.append(el('p', 'muted', 'Lo archivado no sale en las búsquedas, el contexto ni las listas. No se ha borrado: al desarchivarlo vuelve con su texto y sus versiones.'), status);
  return mountList({ target, api, signal, projects: [project], category: '', endpoint: 'notes', only: { archived: 'only' }, announce, forget: () => status.replaceChildren(),
    nothing: ['No hay nada archivado', 'Lo que archives aparecerá aquí, listo para desarchivar.'],
    card: (row, refresh) => {
      const card = memoryCard(row); const id = text(row.item_id ?? row.id); const title = text(row.title) || untitled; const told = toldBox();
      const made = button('Desarchivar', undefined, 'button secondary'); made.setAttribute('aria-label', `Desarchivar: ${title}`);
      made.addEventListener('click', event => { if (!((event as MouseEvent).detail > 1)) void unarchive(id, title, made, told, refresh); });
      const actions = el('div', 'card-actions'); actions.append(made); card.append(actions, told); return card;
    } });

  async function unarchive(id: string, title: string, made: HTMLButtonElement, told: HTMLElement, refresh: () => void): Promise<void> {
    if (sending.has(id)) return; sending.add(id); told.textContent = 'Desarchivando…';
    try {
      await api.request(`/v1/notes/${encodeURIComponent(id)}/unarchive?${new URLSearchParams({ project_id: project.id })}`, 'POST');
    } catch (error) {
      const answered = error instanceof MemoryApiError ? error.status : 0;
      const message: Message = answered === 404 ? () => about('', title, ' ya no está: se ha retirado.')
        : answered !== 429 && unanswered(error) ? () => about('No se ha podido confirmar que ', title, ' se haya desarchivado. Pulsa «Actualizar» para ver cómo está; repetirlo no cambia nada.')
        : () => [...about('No se ha desarchivado ', title, '. '), formatError(error)];
      if (signal.aborted) { announce(message()); return; }
      put(told, message()); made.disabled = answered === 404; return;
    } finally { sending.delete(id); }
    const message = about('', title, ' desarchivada: vuelve a salir en las búsquedas y en el contexto. No se propondrá archivarla durante un tiempo.');
    if (signal.aborted) { announce(message); return; }
    put(status, message); status.focus(); refresh();
  }
}
