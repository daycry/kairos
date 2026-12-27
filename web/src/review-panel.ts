import { MemoryApiError, unanswered, type MemoryApi } from './memory-api.ts';
import type { MemoryRef } from './memory-card.ts';
import { mountList } from './list-panel.ts';
import { reviewsIn, type Capabilities, type Project, type ReviewPage, type ReviewProposal, type Row } from './memory-types.ts';
import { badge, button, date, day, el, empty, formatError, isolated, projectChoice, put, reason, retryAfterLimit, text, waitClock, type Sentence } from './portal-ui.ts';

export interface ReviewPanel {
  target: HTMLElement; api: MemoryApi; signal: AbortSignal; projects: Project[]; category: string; capabilities: Capabilities; tab: string;
  announce: (message: string) => void; memoryCard: (row: Row) => HTMLElement; openMemory: (memory: MemoryRef) => void;
}
type Action = 'accept' | 'snooze' | 'reject';
type Refresh = () => Promise<boolean>;
interface Place { target: HTMLElement; status: HTMLElement; signal: AbortSignal; project: Project }

const nothing: Refresh = async () => true;
const untitled = 'Memoria sin título';
const snooze = 30;
/** A sentence about one memory. Its title is somebody else's text. */
const about = (before: string, title: string, after: string): Sentence => [`${before}«`, isolated(title), `»${after}`];
const off = 'Las propuestas automáticas están desactivadas en este servidor. Puedes seguir archivando a mano desde la ficha de cada memoria, y lo que ya estaba propuesto se puede seguir decidiendo.';
const changeable = 'Quien instala Kairos puede cambiar el plazo o apagar las propuestas.';
/** When a proposal comes. `days`: the term, when the server says it. */
function conditions(days: number | undefined): string {
  const measured = days ? `más de ${days} días` : 'más tiempo que el plazo de esta instalación';
  const older = days ? `de más de ${days} días` : 'más antigua que el plazo';
  return `Para que Kairos proponga algo, el uso tiene que llevar midiéndose ${measured}, con actividad en 30 días distintos de ese plazo y en los últimos 30 días, y tiene que haber alguna memoria ${older} que nadie haya citado ni abierto en ese tiempo.`;
}

/** Why it is here and what accepting it does. A newer server may send a `kind` or a `reason` that is not known. */
function why({ kind, reason: cause }: ReviewProposal): string {
  const known = cause === 'unused';
  if (kind === 'archive') return `${known ? 'Nadie la ha citado ni abierto en mucho tiempo' : 'Kairos la propone por un motivo que esta página no conoce'}: si la archivas, deja de salir en las búsquedas, el contexto y las listas, pero no se borra.`;
  if (kind === 'review') return `${known ? 'Está validada, pero nadie la ha citado ni abierto en mucho tiempo' : 'Kairos pide releerla por un motivo que esta página no conoce'}: si confirmas que sigue valiendo, se queda como está y no se archiva.`;
  return 'Kairos la propone por un motivo que esta página no conoce, así que aquí no se puede aceptar. Vuelve a cargar la página para ponerla al día.';
}
function decided(action: Action, kind: string, title: string): Sentence {
  if (action === 'snooze') return about('', title, ` pospuesta ${snooze} días.`);
  if (action === 'reject') return about('Propuesta descartada: ', title, ' no se ha tocado y no se volverá a proponer en mucho tiempo.');
  if (kind === 'review') return about('', title, ' sigue valiendo: se queda como está. No se ha archivado.');
  return about('', title, ' archivada. No se ha borrado: está en «Archivadas», donde puedes desarchivarla.');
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
  const intro = el('p', 'muted', `Archivar no borra: la memoria deja de salir en las búsquedas y puedes desarchivarla cuando quieras, en «Archivadas» o desde su ficha. «Posponer» la quita ${snooze} días; «No archivar» y «Descartar», mucho más tiempo.`);
  const count = el('p', 'hint'); const list = el('div'); const none = el('div'); const stopped = el('div');
  const again = button('Volver a intentar', () => void load(appending), 'button secondary'); again.hidden = true; const clock = waitClock(); let wait: { said: string; stop: () => void } | undefined;
  const more = button('Cargar más', () => void load(true), 'button secondary'); more.hidden = true;
  target.append(intro, stopped, status, clock, again, count, list, none, more);
  const rows = new Map<string, HTMLElement>(); const sending = new Set<string>();
  let cursor: string | null = null; let since: string | null = null; let days: number | undefined; let generation = 0; let appending = false; let drawn = false;
  signal.addEventListener('abort', () => wait?.stop(), { once: true });
  void load(false);
  return () => load(false);

  /** `said`: what happened with a decision, which the reading must not cover. */
  async function load(append: boolean, said: Sentence = ''): Promise<boolean> {
    const current = ++generation; appending = append; wait?.stop(); again.hidden = true; more.disabled = true;
    put(status, said || (drawn ? 'Actualizando…' : 'Cargando las propuestas…'));
    const query = new URLSearchParams({ status: 'open', limit: '50' }); if (append && cursor) query.set('cursor', cursor);
    try {
      const page = await api.request<ReviewPage>(`${route}?${query}`, 'GET', undefined, signal);
      if (signal.aborted || current !== generation) return false;
      if (!Array.isArray(page.items) || page.has_more && !page.next_cursor) throw new MemoryApiError(502, 'invalid_response');
      if (!append) { list.replaceChildren(); rows.clear(); }
      for (const item of page.items) if (!rows.has(item.id)) { const row = draw(item); rows.set(item.id, row); list.append(row); }
      cursor = page.has_more ? page.next_cursor : null; since = page.measured_since; days = page.archive_after_days; stopped.replaceChildren(...(days === 0 ? [el('p', 'callout', off)] : [])); drawn = true; put(status, said); counted(); return true;
    } catch (error) {
      if (signal.aborted || current !== generation) return false;
      wait = retryAfterLimit({ error, clock, button: again, owner: list, retry: () => load(append, said) });
      put(status, [...[said].flat(), ` No se pudo cargar la lista. ${reason(error)}${wait.said}`]); again.hidden = false; return false;
    } finally { if (current === generation) more.disabled = false; }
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
  function explain(title: string, first: string, ...more: string[]): void {
    empty(none, title, first); none.firstElementChild!.append(...more.map(line => el('p', '', line)));
  }

  function draw(item: ReviewProposal): HTMLElement {
    const row = el('article', 'result-card review-item'); const title = item.title || untitled;
    const meta = el('div', 'card-meta'); meta.append(badge(item.validation_status), el('span', '', `Propuesta el ${date(item.created_at)}`));
    const heading = el('h3'); heading.append(button(title, () => openMemory({ project_id: project.id, item_id: item.item_id, title }), 'title-button'));
    const actions = el('div', 'card-actions');
    const offer = (label: string, action: Action, kind = 'button secondary') => {
      const node = button(label, undefined, kind); node.setAttribute('aria-label', `${label}: ${title}`);
      // The second click of a double click lands on the row that has just moved up.
      node.addEventListener('click', event => { if (!((event as MouseEvent).detail > 1)) void decide(item, title, action); });
      actions.append(node);
    };
    if (item.kind === 'archive') offer('Archivar', 'accept', 'button primary');
    else if (item.kind === 'review') offer('Sigue valiendo', 'accept', 'button primary');
    offer(`Posponer ${snooze} días`, 'snooze');
    offer(item.kind === 'archive' ? 'No archivar' : 'Descartar', 'reject', 'button quiet');
    row.append(meta, heading, el('p', 'review-why', why(item)), actions); return row;
  }

  /** Sent once. When it is not known how it ended, the list says: a `snooze` sent again would count its days again. */
  async function decide(item: ReviewProposal, title: string, action: Action): Promise<void> {
    if (sending.has(item.id)) return; sending.add(item.id); status.textContent = 'Guardando la decisión…';
    try {
      await api.request(`${route}/${encodeURIComponent(item.id)}`, 'POST', action === 'snooze' ? { action, snooze_days: snooze } : { action });
    } catch (error) {
      if (signal.aborted) { announce(`«${title}»: ${formatError(error)}`); return; }
      const code = error instanceof MemoryApiError ? error.code : ''; const answered = error instanceof MemoryApiError ? error.status : 0;
      const said = code === 'review_conflict' ? about('Otra persona ya había decidido sobre ', title, ' de otra forma. No se ha cambiado nada.')
        : code === 'review_stale' ? about('', title, ' se ha validado, citado o sustituido desde que se propuso: no se ha archivado. Puede seguir en la lista hasta que Kairos la revise otra vez, en un día.')
        : answered === 404 ? about('La propuesta de ', title, ' ya no está: la memoria se ha retirado o la propuesta se ha quitado.')
        : answered !== 429 && unanswered(error) ? about('No se ha podido confirmar la decisión sobre ', title, ': puede que haya llegado. Mira la lista antes de repetirla.') : '';
      if (!said) { status.textContent = formatError(error); return; }
      status.focus(); await load(false, said); return;
    } finally { sending.delete(item.id); }
    if (signal.aborted) { announce(`«${title}»: decisión guardada.`); return; }
    const said = decided(action, item.kind, title); const row = rows.get(item.id); if (!row) { put(status, said); return; }
    const held = document.activeElement === document.body || document.activeElement?.closest('.review-item') === row;
    const order = Array.from(list.children) as HTMLElement[]; const at = order.indexOf(row); const near = order[at + 1] ?? order[at - 1];
    row.remove(); rows.delete(item.id); put(status, said);
    if (held) (near?.querySelector<HTMLElement>('.title-button') ?? status).focus();
    // Nothing left in sight: the next page, or what the server says of an empty queue.
    if (!rows.size) await load(!!cursor, said); else counted();
  }
}

function archived({ api, announce, memoryCard }: ReviewPanel, { target, status, signal, project }: Place): Refresh {
  const sending = new Set<string>();
  target.append(el('p', 'muted', 'Lo archivado no sale en las búsquedas, el contexto ni las listas. No se ha borrado: al desarchivarlo vuelve con su texto y sus versiones.'), status);
  return mountList({ target, api, signal, projects: [project], category: '', endpoint: 'notes', only: { archived: 'only' }, announce,
    nothing: ['No hay nada archivado', 'Lo que archives aparecerá aquí, listo para desarchivar.'],
    card: (row, refresh) => {
      const card = memoryCard(row); const id = text(row.item_id ?? row.id); const title = text(row.title) || untitled;
      const node = button('Desarchivar', undefined, 'button secondary'); node.setAttribute('aria-label', `Desarchivar: ${title}`);
      node.addEventListener('click', event => { if (!((event as MouseEvent).detail > 1)) void unarchive(id, title, refresh); });
      const actions = el('div', 'card-actions'); actions.append(node); card.append(actions); return card;
    } });

  async function unarchive(id: string, title: string, refresh: () => void): Promise<void> {
    if (sending.has(id)) return; sending.add(id); status.textContent = 'Desarchivando…';
    let said = about('', title, ' desarchivada: vuelve a salir en las búsquedas y en el contexto. No se propondrá archivarla durante un tiempo.');
    try {
      await api.request(`/v1/notes/${encodeURIComponent(id)}/unarchive?${new URLSearchParams({ project_id: project.id })}`, 'POST');
    } catch (error) {
      if (signal.aborted) { announce(`«${title}»: ${formatError(error)}`); return; }
      const answered = error instanceof MemoryApiError ? error.status : 0;
      if (answered !== 404 && (answered === 429 || !unanswered(error))) { status.textContent = formatError(error); return; }
      said = answered === 404 ? about('', title, ' ya no está: se ha retirado.') : about('No se ha podido confirmar que ', title, ' se haya desarchivado. La lista se vuelve a leer.');
    } finally { sending.delete(id); }
    if (signal.aborted) return;
    put(status, said); status.focus(); refresh();
  }
}
