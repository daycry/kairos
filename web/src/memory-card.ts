import { EventSubmission, MemoryApiError, createEvent, lines, unanswered, type MemoryApi } from './memory-api.ts';
import { tagName, typeName, typeNames } from './server-names.ts';
import type { ItemUsage, NoteVersions, Payload, Project, ProjectCapabilities, Row } from './memory-types.ts';
import { badge, button, date, day, dialog, el, empty, field, figure, formatError, isolated, list, payload, pendingWhile, reason, retryAfterLimit, showUse, statusName, text, waitClock, type Sentence } from './portal-ui.ts';

/** What the card needs of the portal, the same from every view. */
export interface MemoryTools {
  api: MemoryApi; projects: Project[]; author: string;
  may: (projectId: string, permission: ProjectCapabilities['permissions'][number]) => boolean;
  announce: (message: Sentence) => void;
  /** The server counts how each memory is used. */
  measures: boolean;
  /** The server archives memories. */
  archives: boolean;
  /** The server has a trash: what is withdrawn can be recovered. */
  trash: boolean;
  /** Opens the form of the next version; `saved` runs when the server has it. */
  correct: (memory: Row, saved: () => void) => void;
  openSession: (projectId: string, sessionId: string) => void;
  /** Something was written: the view behind the card reads again. It ends when it has. */
  changed: () => unknown;
}
export interface MemoryRef { project_id: string; item_id: string; title?: string }
/** One of a row of memories to review. `left`: how many come after it, `more` when that is only the least there are. */
export interface Step extends MemoryRef { left: number; more: boolean }
/** The next one, or nothing at the end. */
export type NextMemory = () => Promise<Step | undefined>;


/** The memory a reference names (`episodic:<project>:<memory>:<version>`), or nothing when it is of another layer. */
export function memoryOf(ref: string | undefined, title = ''): MemoryRef | undefined {
  const found = /^episodic:([a-z0-9_-]+):([^:]+):\d+$/.exec(ref ?? '');
  return found ? { project_id: found[1], item_id: found[2], title } : undefined;
}

/** A memory in a list: enough to choose it. All the rest, and what can be done with it, is in its card. */
export function memoryRow(tools: MemoryTools, raw: Row): HTMLElement {
  const row = payload(raw); const card = el('article', 'result-card memory-row'); const meta = el('div', 'card-meta'); const project = text(row.project_id);
  meta.append(badge(text(row.validation_status, 'unverified')), el('span', '', typeName(text(row.event_type ?? row.type, 'note'))), isolated(tools.projects.find(p => p.id === project)?.title ?? project),
    el('span', '', date(row.occurred_at ?? row.updated_at ?? row.created_at)));
  const title = el('h3'); title.append(button(text(row.title, 'Memoria sin título'), () => openMemory(tools, { project_id: project, item_id: text(row.item_id ?? row.id), title: text(row.title) }), 'title-button'));
  card.append(meta, title, el('p', 'excerpt', text(row.content ?? row.excerpt).slice(0, 400)));
  if (row.agent_id) { const from = el('p', 'hint'); from.append(el('span', '', 'Agente: '), isolated(text(row.agent_id))); card.append(from); }
  return card;
}

/** What a client may send of a memory (`Payload` of the server); the server writes the rest. */
const sendable = ['title', 'content', 'category', 'tags', 'source', 'problem', 'correction', 'evidence', 'facts', 'structured'] as const;
/** The memory as it is, ready to be its next version. A person signs it: it is no longer an automatic capture, whose rules would refuse it. */
function nextPayload(memory: Row): Payload {
  const next: Row = {};
  for (const key of sendable) if (memory[key] !== undefined && memory[key] !== null) next[key] = memory[key];
  if (Array.isArray(next.tags)) next.tags = withoutCapture(list(next.tags));
  return next as unknown as Payload;
}
export function withoutCapture(tags: string[]): string[] { return tags.filter(tag => tag !== 'capture:summary' && tag !== 'capture:full'); }

const unchanged = ['title', 'content', 'problem', 'correction', 'source', 'facts', 'structured', 'supersedes'] as const;
/** Whether what Kairos extracted from a memory stays when the version `after` follows `before`: the rule of the server (`keeps_extracted`), which decides. Both answer the cases of
 * `docs/contracts/fixtures/extracted-memory.json`. The validation and the category may change; the evidence and the tags may only gain entries. */
export function keepsExtracted(before: object, after: object): boolean {
  const [was, now] = [before, after] as Row[];
  const sorted = (_: string, value: unknown) => value && typeof value === 'object' && !Array.isArray(value) ? Object.fromEntries(Object.entries(value).sort(([a], [b]) => a < b ? -1 : 1)) : value;
  const given = (value: unknown) => typeof value === 'string' ? value : value === undefined || value === null || Array.isArray(value) && !value.length ? '' : JSON.stringify(value, sorted);
  return unchanged.every(key => given(was[key]) === given(now[key])) && list(was.evidence).every(item => list(now.evidence).includes(item)) && withoutCapture(list(was.tags)).every(tag => list(now.tags).includes(tag));
}

/** What goes away with this text, said before it does. `null`: the history could not be read, so it is not known. */
export function extractedNote(start: string, derived: NoteVersions['derived'] | null): string {
  if (derived === null) return `${start} se retiran las memorias que Kairos haya extraído de ella.`;
  if (!derived?.total) return ''; const { total, validated } = derived;
  if (total === 1) return `${start} se retira la memoria que Kairos extrajo de ella${validated ? ', que ya está validada' : ''}.`;
  return `${start} se retiran ${total} memorias que Kairos extrajo de ella${validated ? `: ${validated} ya ${validated === 1 ? 'está validada' : 'están validadas'}` : ''}.`;
}

/** «Aún sin medir» is not a zero: nobody has counted what the agents receive and cite. What they open, the server counts too. */
function useOf({ measured_since: since, injected, cited, opened, last_used_at: last }: ItemUsage): HTMLElement[] {
  const times = (word: string, count: number) => count ? `${word} ${count.toLocaleString('es')} ${count === 1 ? 'vez' : 'veces'}.` : `${word}: ninguna vez.`;
  const open = () => figure(times('Abierta', opened), 'Dice si interesa: un agente pidió el texto entero. Lo que abres tú en el portal no cuenta.');
  if (!since) return [el('p', '', 'Aún sin medir: ningún agente ha contado todavía si la recibe o la cita.'), ...(opened ? [open()] : [])];
  return [figure(times('Entregada', injected), 'Dice si llega a los agentes: la recibieron en su contexto.'),
    figure(times('Citada', cited), 'Dice si les sirve: la nombraron en su respuesta. Es un mínimo, porque pueden usarla sin nombrarla.'), open(),
    el('p', 'hint', `Se mide desde el ${day(since)}. ${last ? `Último uso: ${day(last)}.` : 'Nadie la ha citado ni abierto todavía.'}`)];
}

/** The only card of a memory: its state, its text, where it comes from, its history and what this person may do with it. */
/** With `next`, the card is a review: after each memory comes the following one. */
export function openMemory(tools: MemoryTools, first: MemoryRef | Step, next?: NextMemory): void {
  const { api, may, announce } = tools;
  const { dialog: d, body, status } = dialog(first.title || 'Memoria'); const heading = d.querySelector('h2')!; heading.className = 'memory-title';
  const closed = new AbortController(); d.addEventListener('close', () => closed.abort(), { once: true });
  let generation = 0; let unsaved = false; let opened = false; let shownId = ''; let typed = { id: '', evidence: '' };
  const area = el('div', 'memory-area'); const queue = el('div', 'memory-queue'); queue.hidden = !next; const place = el('p', 'hint'); let step = next ? first as Step : undefined; let passed = 0; let handled = false; let looking = false;
  const pass = button('Siguiente', () => void advance(''), 'button secondary'); queue.append(place, pass); 
  // It arrives late: after everything that is pressed, it moves nothing that somebody is about to press.
  const use = el('section', 'memory-use'); body.append(area, queue, use); d.className += ' memory-dialog';
  d.addEventListener('cancel', event => { if (unsaved && !confirm('El envío aún no está confirmado. Si cierras, comprueba la memoria antes de repetirlo. ¿Cerrar?')) event.preventDefault(); });
  let sending = false; pendingWhile(d, () => sending || unsaved);
  void read(first);

  /** `alone`: nobody asked for it, so the focus moves only if what has it is about to go. */
  async function read(ref: MemoryRef, said = '', alone = false): Promise<void> {
    const held = document.activeElement?.closest('.memory-area') === area;
    use.replaceChildren(); const current = ++generation; unsaved = false; status.textContent = said; area.setAttribute('aria-busy', 'true');
    if (!said || shownId !== ref.item_id) { heading.textContent = ref.title || 'Memoria'; area.replaceChildren(el('p', 'loading', 'Abriendo la memoria…')); } shownId = ref.item_id;
    // What was pressed is about to go: the title stays, and says which memory this is.
    if (opened && (held || !alone)) heading.focus(); opened = true;
    if (step) { queue.hidden = false; const last = !step.left && !step.more; place.textContent = last ? 'Es la última.' : `${step.left === 1 && !step.more ? 'Queda 1' : `Quedan ${step.left}${step.more ? ' o más' : ''}`} después de esta.`; pass.textContent = last ? 'Terminar' : 'Siguiente'; }
    const [history, whole] = await Promise.allSettled([
      api.request<NoteVersions>(`/v1/notes/${encodeURIComponent(ref.item_id)}/versions?${new URLSearchParams({ project_id: ref.project_id })}`, 'GET', undefined, closed.signal),
      api.request<{ items: Row[]; states?: Row[] }>(`/v1/projects/${encodeURIComponent(ref.project_id)}/observations/get`, 'POST', { ids: [ref.item_id], include_state: true }, closed.signal),
    ]);
    if (closed.signal.aborted || current !== generation) return;
    area.setAttribute('aria-busy', 'false');
    const versions = history.status === 'fulfilled' && Array.isArray(history.value.versions) && history.value.versions.length ? history.value : undefined;
    const memory = whole.status === 'fulfilled' && Array.isArray(whole.value.items) ? whole.value.items[0] : undefined;
    if (versions || memory) { draw(ref, versions, memory, whole.status === 'rejected' || history.status === 'rejected'); return; }
    area.replaceChildren(); const gone = (result: PromiseSettledResult<unknown>) => result.status === 'fulfilled' || result.reason instanceof MemoryApiError && result.reason.status === 404;
    if (gone(history) && gone(whole)) { handled = true; empty(area, 'Esta memoria ya no está', 'Puede que alguien la haya retirado. Vuelve a la lista y actualízala.'); return; }
    const error = [history, whole].find(result => result.status === 'rejected')?.reason; const words = el('p', 'state error'); const clock = waitClock(); const again = button('Volver a intentar', () => void read(ref), 'button secondary');
    area.append(words, clock, again); words.textContent = reason(error) + retryAfterLimit({ error, clock, button: again, owner: area, retry: () => read(ref, '', true) }).said;
  }

  /** Goes to the next memory of the review. One that was not changed is passed, and the end says how many. */
  async function advance(said: string): Promise<void> {
    if (looking) return; looking = true; status.textContent = [said, 'Buscando la siguiente…'].filter(Boolean).join(' ');
    try {
      const found = await next!(); if (closed.signal.aborted) return;
      if (!handled) passed++; handled = false;
      if (found) { step = found; void read(found, said); return; }
      use.replaceChildren(); step = undefined; queue.hidden = true; status.textContent = said; heading.textContent = 'Revisión terminada'; heading.focus();
      area.replaceChildren(el('p', '', passed ? `Has llegado al final. Has pasado ${passed} sin cambiar${passed === 1 ? 'la' : 'las'}.` : 'Has llegado al final: no queda nada por revisar.'));
    } catch (error) {
      if (closed.signal.aborted) return; status.textContent = [said, formatError(error)].filter(Boolean).join(' ');
      if (handled) { use.replaceChildren(); queue.hidden = false; area.replaceChildren(el('p', '', 'La siguiente no se pudo cargar. Vuelve a intentarlo.')); }
    } finally { looking = false; }
  }
  /** After a change: the next one of the review, or this same one again. */
  const settled = (ref: MemoryRef, said: string) => { handled = true; void (step ? advance(said) : read(ref, said)); };

  function draw(ref: MemoryRef, versions: NoteVersions | undefined, memory: Row | undefined, partial: boolean): void {
    const latest = versions?.versions.find(version => version.current) ?? versions?.versions[0]; const number = Number(memory?.version ?? latest?.version);
    const state = text(memory?.validation_status ?? latest?.validation_status, 'observed'); const project = tools.projects.find(p => p.id === ref.project_id);
    heading.textContent = text(memory?.title ?? latest?.title) || 'Memoria sin título';
    const card = el('article', 'memory-card'); const meta = el('div', 'card-meta');
    meta.append(badge(state), el('span', '', typeName(text(memory?.type ?? latest?.event_type, 'note'))), el('span', '', `Versión ${number}`), isolated(project?.title ?? ref.project_id));
    const category = text(memory?.category ?? latest?.category); if (category) { const label = el('span', 'category-label'); label.append(isolated(category)); meta.append(label); }
    for (const tag of memory ? list(memory.tags) : latest?.tags ?? []) meta.append(el('span', 'tag', tagName(tag)));
    const archived = !!(versions?.archived || memory?.archived);
    card.append(meta);
    if (latest?.restored_from && latest.version === number) card.append(el('p', 'hint', `Recuperada de la versión ${latest.restored_from}.`));
    if (archived) card.append(el('p', 'callout', 'Está archivada: no sale en las búsquedas, el contexto ni las listas. No se ha borrado.'));
    const replaced = versions?.superseded_by;
    if (replaced) card.append(el('p', 'callout', 'Otra memoria la sustituye. Usa la nueva.'));

    const shown = el('div', 'memory-text'); shown.setAttribute('aria-live', 'polite'); const actions = el('div', 'memory-actions');
    const now = () => {
      shown.replaceChildren();
      for (const [key, label] of [['problem', 'Problema'], ['correction', 'Corrección'], ['content', 'Contenido']] as const) {
        const said = text(memory?.[key] ?? (key === 'content' ? latest?.content : '')); if (said) shown.append(el('h3', '', label), el('pre', 'prose', said));
      }
      if (memory) {
        const evidence = list(memory.evidence); shown.append(el('h3', '', 'Evidencia'));
        if (evidence.length) { const items = el('ul', 'evidence'); for (const item of evidence) items.append(el('li', '', item)); shown.append(items); }
        else shown.append(el('p', 'muted', 'Sin evidencia.'));
      }
      actions.hidden = false;
    };
    card.append(shown); now();
    card.append(origin(ref, versions, memory));
    if (versions) card.append(past(ref, versions, number, shown, actions, now));
    if (tools.measures) {
      use.replaceChildren(el('h3', '', 'Uso'));
      void showUse(use, closed.signal, api.request<ItemUsage>(`/v1/notes/${encodeURIComponent(ref.item_id)}/usage?${new URLSearchParams({ project_id: ref.project_id })}`, 'GET', undefined, closed.signal), useOf);
    }
    if (partial) {
      card.append(el('p', 'callout', versions ? 'Falta una parte: el problema, la evidencia y las acciones no se pudieron cargar.' : 'El historial no se pudo cargar.'), button('Volver a intentar', () => void read(ref), 'button secondary'));
    }
    if (memory && !replaced) offer(ref, memory, number, state, archived, versions, actions, project);
    card.append(actions); area.replaceChildren(card);
  }

  /** Who left it, in which session and when: the first version of the ones that came, not the last person who touched it. */
  function origin(ref: MemoryRef, versions: NoteVersions | undefined, memory: Row | undefined): HTMLElement {
    const facts = el('dl', 'key-dates'); const fact = (label: string, value: HTMLElement) => { const dd = el('dd'); dd.append(value); facts.append(el('dt', '', label), dd); };
    const oldest = versions && !versions.has_more ? versions.versions.at(-1) : undefined; const latest = versions?.versions[0];
    const agent = oldest?.agent_id ?? latest?.agent_id; const session = oldest?.session_id ?? latest?.session_id ?? text(memory?.session_id);
    if (agent) fact('Agente', isolated(agent));
    if (session) { const go = button('', () => tools.openSession(ref.project_id, session), 'title-button'); go.append(isolated(session)); fact('Sesión', go); }
    fact(oldest ? 'Guardada' : 'Última versión', el('span', '', date(oldest?.occurred_at ?? latest?.occurred_at ?? memory?.occurred_at)));
    if (oldest && latest && oldest !== latest) { const last = el('span', '', `${date(latest.occurred_at)} · `); last.append(isolated(latest.agent_id)); fact('Última versión', last); }
    const source = memory?.source as Row | undefined; const uri = text(source?.uri);
    if (uri) { const said = el('span'); if (source?.label) said.append(isolated(text(source.label)), el('span', '', ' · ')); said.append(isolated(uri)); fact('Fuente', said); }
    const box = el('section'); box.append(el('h3', '', 'Origen'), facts); return box;
  }

  function past(ref: MemoryRef, versions: NoteVersions, number: number, shown: HTMLElement, actions: HTMLElement, now: () => void): HTMLElement {
    const box = el('section'); const steps = el('div', 'memory-versions'); steps.setAttribute('role', 'group'); steps.setAttribute('aria-label', 'Versiones'); box.append(el('h3', '', 'Historial'), steps);
    const add = (items: NoteVersions['versions']) => { for (const version of items) {
      const step = button(`v${version.version}`, () => {
        for (const other of steps.querySelectorAll('button')) other.setAttribute('aria-pressed', String(other === step));
        if (version.version === number) { now(); return; }
        actions.hidden = true;
        const by = el('p', 'hint'); by.append(el('span', '', `${statusName(version.validation_status)} · ${date(version.occurred_at)} · `), isolated(version.agent_id));
        if (version.restored_from) by.append(el('span', '', ` · Recuperada de la versión ${version.restored_from}`));
        shown.replaceChildren(el('p', 'callout', `Estás viendo la versión ${version.version}. La vigente es la ${number}.`), by, el('h3', '', version.title || 'Sin título'), el('pre', 'prose', version.content));
      }, 'button secondary');
      step.setAttribute('aria-pressed', String(version.version === number)); steps.append(step);
    } };
    add(versions.versions);
    if (versions.has_more) {
      let last = versions.versions.at(-1)!.version;
      const more = button('Ver anteriores', async () => {
        more.disabled = true;
        try {
          const page = await api.request<NoteVersions>(`/v1/notes/${encodeURIComponent(ref.item_id)}/versions?${new URLSearchParams({ project_id: ref.project_id, before: String(last) })}`, 'GET', undefined, closed.signal);
          add(page.versions); last = page.versions.at(-1)?.version ?? last; more.hidden = !page.has_more;
        } catch (error) { if (!closed.signal.aborted) status.textContent = formatError(error); }
        more.disabled = false;
      }, 'button quiet'); box.append(more);
    }
    for (const [relation, label] of [['newer', 'Sustituida por'], ['older', 'Sustituye a']] as const) {
      const linked = versions.chain.filter(item => item.relation === relation); if (!linked.length) continue;
      const row = el('p', 'memory-chain'); row.append(el('span', 'muted', `${label}: `));
      for (const item of linked) row.append(button(item.title || 'Memoria sin título', () => void read({ project_id: ref.project_id, item_id: item.item_id }), 'title-button'));
      box.append(row);
    }
    return box;
  }

  function offer(ref: MemoryRef, memory: Row, number: number, state: string, archived: boolean, versions: NoteVersions | undefined, actions: HTMLElement, project: Project | undefined): void {
    // The server asks `validate` for any change of a validated memory, its withdrawal included.
    const changes = may(ref.project_id, 'write') && (state !== 'validated' || may(ref.project_id, 'validate'));
    // Archiving writes no version: it asks for `validate` alone, and the capture may be off.
    const keeps = tools.archives && may(ref.project_id, 'validate'); if (!changes && !keeps) return;
    const bar = el('div', 'card-actions'); const asked = el('div', 'memory-ask'); asked.hidden = true; const off = project?.capture_mode === 'off'; const derived = versions ? versions.derived : null;
    const event = (type: string, sent: Payload) => createEvent({ projectId: ref.project_id, sessionId: text(memory.session_id, 'portal'), agentId: tools.author, type, itemId: ref.item_id, version: number + 1, payload: sent });
    if (changes && !off && state !== 'validated' && may(ref.project_id, 'validate')) bar.append(button('Validar', () => {
      const known = list(memory.evidence); const room = 20 - known.length;
      const evidence = room > 0 ? field(asked, known.length ? 'Añadir evidencia (opcional)' : '¿En qué te basas?', { name: 'evidence', multiline: true, max: 4000, value: typed.id === ref.item_id ? typed.evidence : '', hint: 'Una referencia por línea: una prueba, una incidencia o un documento.' }) : undefined;
      const kept = text(memory.supersedes); const alive = versions?.chain.some(item => item.relation === 'older' && item.item_id === kept);
      const next = { ...nextPayload(memory), ...(alive ? { supersedes: kept } : {}) };
      ask([`Se guarda como versión ${number + 1}, validada con tu nombre. El texto no cambia.`, keepsExtracted(memory, next) ? '' : extractedNote('También', derived)].filter(Boolean).join(' '), 'Confirmar validación', 'button primary', () => {
        const all = [...new Set([...known, ...lines(evidence?.value ?? '')])];
        if (!all.length) { evidence?.focus(); throw new Error('Indica en qué te basas para validarla.'); }
        if (all.length > 20) throw new Error('Una memoria admite 20 referencias como mucho.');
        return event(typeNames[text(memory.type)] && !text(memory.type).startsWith('session_') ? text(memory.type) : 'note',
          { ...next, evidence: all, validation_status: 'validated' });
      }, version => { announce('Memoria validada.'); settled(ref, `Validada. Ahora es la versión ${version}.`); });
    }, 'button primary'));
    if (changes && !off) bar.append(button('Corregir', () => tools.correct({ ...memory, project_id: ref.project_id, item_id: ref.item_id, event_type: memory.type, version: number, agent_id: versions?.versions[0]?.agent_id, derived,
      supersedes_title: versions?.chain.find(item => item.relation === 'older' && item.item_id === memory.supersedes)?.title }, () => { tools.changed(); settled(ref, 'Corrección guardada.'); }), 'button secondary'));
    if (keeps) bar.append(archived ? button('Desarchivar', () => void keep(false), 'button secondary') : button('Archivar', askArchive, 'button secondary'));
    // The title of the withdrawal is always the same: the one of the memory would outlive an erasure of its text.
    if (changes) bar.append(button('Retirar', () => ask([tools.trash ? 'Deja de salir en las listas y en las búsquedas, pero su texto no se borra. Quien lee este proyecto lo sigue viendo en el historial, y quien escribe puede recuperarla desde la papelera. Para borrarlo de forma definitiva, pídelo a un administrador (erase-text).'
        + (off ? ' Mientras la captura siga desactivada en este proyecto, no se podrá recuperar.' : '')
      : 'La memoria deja de salir en las listas y en las búsquedas. Su historial se conserva.', extractedNote('También', derived)].filter(Boolean).join(' '), 'Confirmar retirada', 'button danger', () => event('delete', { title: 'Retirada en el portal', content: '' }),
      () => { announce('Memoria retirada.'); if (step) { settled(ref, 'Retirada.'); return; } use.replaceChildren();
        const where = !tools.trash || !may(ref.project_id, 'read') ? '' : off ? ' Está en «Memoria», pestaña «Papelera». Mientras la captura siga desactivada en este proyecto, no se podrá recuperar.' : ' La puedes recuperar en «Memoria», pestaña «Papelera».';
        area.replaceChildren(el('p', '', `Ya no sale en las listas ni en las búsquedas.${where}`)); status.textContent = 'Retirada recibida.'; }), 'button quiet danger'));
    if (changes && off) actions.append(el('p', 'hint', 'La captura está desactivada en este proyecto: no se pueden guardar versiones nuevas.'));
    actions.append(bar, asked);

    function askArchive(): void {
      const said = el('p', '', 'La memoria deja de salir en las búsquedas, el contexto y las listas. No se borra: conserva su texto y sus versiones, y puedes desarchivarla aquí o en «Revisión».'); said.tabIndex = -1; status.textContent = '';
      const cancel = button('Cancelar', () => { asked.hidden = true; asked.replaceChildren(); bar.hidden = false; queue.hidden = !step; status.textContent = ''; bar.querySelector('button')?.focus(); }, 'button secondary');
      asked.replaceChildren(said, button('Confirmar archivado', () => void keep(true), 'button primary'), cancel); asked.hidden = false; bar.hidden = true; queue.hidden = true; said.focus(); asked.scrollIntoView({ block: 'nearest' });
    }
    /** Repeating it changes nothing. After a lost answer the card is read again and shows how it is. */
    async function keep(wanted: boolean): Promise<void> {
      const about = (before: string, after: string): Sentence => [`${before}«`, isolated(heading.textContent ?? ''), `»${after}`]; const done = wanted ? 'archivado' : 'desarchivado';
      if (sending) return; sending = true; status.textContent = wanted ? 'Archivando…' : 'Desarchivando…';
      try {
        await api.request(`/v1/notes/${encodeURIComponent(ref.item_id)}/${wanted ? 'archive' : 'unarchive'}?${new URLSearchParams({ project_id: ref.project_id })}`, 'POST');
      } catch (error) {
        if (error instanceof MemoryApiError && error.status === 429 || !unanswered(error)) {
          if (closed.signal.aborted) announce(about('No se ha ' + done + ' ', `. ${formatError(error)}`)); else status.textContent = formatError(error); return;
        }
        const unsure = ` se haya ${done}: puede que sí.`; const behind = tools.changed();
        // With the card closed it is said after the view has read again: what it says of its list would cover it.
        if (closed.signal.aborted) { await behind; announce(about('No se ha podido confirmar que ', unsure)); } else void read(ref, `No se ha podido confirmar que «${heading.textContent}»${unsure} Aquí ves cómo está ahora.`);
        return;
      } finally { sending = false; }
      const behind = tools.changed(); if (closed.signal.aborted) await behind;
      announce(about('', wanted ? ' archivada.' : ' desarchivada.')); if (closed.signal.aborted) return;
      if (wanted) settled(ref, 'Archivada. No se ha borrado: puedes desarchivarla aquí o en «Revisión».');
      else void read(ref, 'Desarchivada: vuelve a salir en las búsquedas y en el contexto.');
    }

    /** Asks in the card itself. Somebody else's newer version is shown before trying again: the same press would be refused for ever. A lost answer keeps the event, to send the same one; a refusal wrote nothing, and starts again. */
    function ask(note: string, label: string, kind: string, build: () => ReturnType<typeof createEvent>, done: (version: number) => void): void {
      const start = () => new EventSubmission(() => { if (closed.signal.aborted || !unsaved) return false; void give(); return true; });
      let submission = start(); closed.signal.addEventListener('abort', () => submission.forget(), { once: true }); const inputs = [...asked.childNodes]; const said = el('p', '', note); said.tabIndex = -1; status.textContent = '';
      const close = () => { asked.hidden = true; asked.replaceChildren(); bar.hidden = false; queue.hidden = !step; unsaved = false; status.textContent = ''; };
      const cancel = button('Cancelar', () => { close(); bar.querySelector('button')?.focus(); }, 'button secondary');
      const give = async () => {
        send.disabled = cancel.disabled = sending = true; status.textContent = 'Guardando…';
        try {
          const receipt = await submission.submit(api, build); if (closed.signal.aborted) { tools.changed(); return; }
          typed = { id: '', evidence: '' }; close(); status.tabIndex = -1; status.focus(); done(receipt.version); tools.changed();
        } catch (error) {
          if (closed.signal.aborted) { announce(`«${heading.textContent}»: ${formatError(error)}`); return; }
          if (error instanceof MemoryApiError && error.status === 409) {
            unsaved = false;
            typed = { id: ref.item_id, evidence: asked.querySelector('textarea')?.value ?? '' }; status.textContent = ''; const see = button('Ver la versión nueva', () => void read(ref), 'button primary');
            asked.replaceChildren(el('p', '', 'Alguien cambió esta memoria mientras la tenías abierta. No se ha guardado nada.'), see); see.focus(); return;
          }
          const refused = !submission.pending || error instanceof MemoryApiError && error.status >= 400 && error.status < 500 && error.status !== 429;
          status.textContent = formatError(error); send.disabled = false; cancel.disabled = unsaved = !refused;
          if (refused) { submission.forget(); submission = start(); } else send.textContent = 'Reintentar el mismo envío';
          for (const input of asked.querySelectorAll('textarea')) input.disabled = !refused;
          if (document.activeElement === document.body) send.focus(); // it was disabled while it was sent: the keyboard would start again from the top
        } finally { sending = false; }
      };
      const send = button(label, () => void give(), kind);
      asked.replaceChildren(said, ...inputs, send, cancel); asked.hidden = false; bar.hidden = true; queue.hidden = true; (asked.querySelector('textarea') ?? said).focus(); asked.scrollIntoView({ block: 'nearest' });
    }
  }
}
