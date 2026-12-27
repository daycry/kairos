import { MemoryApiError, mergePages, type MemoryApi } from './memory-api.ts';
import type { Project, Row } from './memory-types.ts';
import { button, el, empty, field, formatError, payload, reason, retryAfterLimit, rows, searchText, text, waitClock } from './portal-ui.ts';

export type Listing = 'notes' | 'rules' | 'documents' | 'sessions' | 'jobs' | 'activity-log' | 'history';
export interface ListPanel {
  target: HTMLElement; api: MemoryApi; signal: AbortSignal; projects: Project[]; category: string; endpoint: Listing;
  card: (row: Row, refresh: () => void) => HTMLElement;
  /** What it says when the project has nothing of this. */
  nothing: [title: string, message: string];
  filterLabel?: string;
  /** What the text filter looks at; the whole row when absent. */
  searched?: (row: Row) => string[];
  /** A state the server filters by, so that a failure of the last page is on the first one (A3). `changed`: the person chose another one. */
  state?: { name: string; label: string; param: 'state' | 'validation_status'; value: string; /** What a choice asks for when it is not a value of `param`. */ asks?: Record<string, Record<string, string>>; choices: [string, string][]; nothing: (value: string) => [string, string]; changed?: (value: string) => void };
  /** What the server is asked for besides the project, always. */
  only?: Record<string, string>;
  announce: (message: string) => void;
  /** Given: without access to a project (401, 403, 404), what was read of it does not stay on the screen, and this is called to take away what else names it. */
  forget?: () => void;
}

/** A paged list of a collection, newest first. Returns its refresh: `false` when it could not, or must not, read again. */
export function mountList(options: ListPanel): (manual?: boolean) => Promise<boolean> {
  const { target, api, signal, projects, category, endpoint, announce } = options;
  const area = el('section', 'list-area'); const toolbar = el('div', 'list-toolbar'); const label = el('p', 'muted', '');
  const filter = field(toolbar, options.filterLabel ?? 'Filtrar elementos cargados', { name: 'list-filter', type: 'search' });
  const state = options.state && field(toolbar, options.state.label, { name: options.state.name, value: options.state.value, choices: options.state.choices });
  toolbar.append(button('Actualizar', () => void retrieve(false), 'button secondary'));
  const pageActions = el('div', 'page-actions'); const pageStatus = el('p', 'form-status'); pageStatus.setAttribute('role', 'status');
  const more = button('Cargar más', () => void retrieve(true), 'button secondary'); more.hidden = true;
  const retry = button('Reintentar carga', () => void retrieve(lastAppend), 'button secondary'); retry.hidden = true; const clock = waitClock(); let wait: { said: string; stop: () => void } | undefined; pageActions.append(more, retry, pageStatus, clock);
  target.append(toolbar, label, area, pageActions);
  const cursors = new Map<string, string | null>(); const remaining = new Set<string>();
  let allRows: Row[] = []; let pending: AbortController | undefined; let generation = 0; let lastAppend = false; let loading = false; let loadFailed = false;
  signal.addEventListener('abort', () => { pending?.abort(); wait?.stop(); }, { once: true });
  const time = (row: Row): number => { const body = payload(row); const at = new Date(text(body.occurred_at ?? body.started_at ?? body.created_at)).getTime(); return Number.isFinite(at) ? at : 0; };

  // The manifest keeps the retired documents, and does not know of categories.
  const inForce = (row: Row) => endpoint !== 'documents' || !row.deleted && (!category || row.category === category);

  /** The controls of a row, in the order the Tab key meets them. */
  const controls = (node: Element): HTMLElement[] => [...node.children].flatMap(child => [...(/^(a|button|input|select|summary|textarea)$/i.test(child.tagName) ? [child as HTMLElement] : []), ...controls(child)]);
  /** What a control is after its row is read again: the title of a memory may be another one by then. */
  const called = (control: HTMLElement) => control.classList.contains('title-button') ? '.title-button' : control.getAttribute('aria-label') ?? control.textContent;
  const folds = (row: HTMLElement) => [...row.querySelectorAll<HTMLDetailsElement>('details')];
  const summed = (fold: HTMLDetailsElement) => fold.querySelector('summary')?.textContent;

  /** A row read again stays as it was: what was unfolded, and the focus on the same control, or on the row if that is gone. The page is not moved to it: a live reading is not asked for.
   * Only rows with a name (`data-row`). */
  function keepPlace(): () => void {
    const unfolded = new Map([...area.querySelectorAll<HTMLElement>('[data-row]')].map(row => [row.dataset.row, folds(row).filter(fold => fold.open).map(summed)]));
    const focused = document.activeElement as HTMLElement | null; const inside = focused?.closest('.list-area') === area ? focused : null;
    const from = inside?.closest<HTMLElement>('[data-row]'); const held = from?.dataset.row;
    const name = from && inside !== from ? called(inside!) : undefined; const nth = name === undefined ? -1 : controls(from!).filter(one => called(one) === name).indexOf(inside!);
    return () => { for (const row of area.querySelectorAll<HTMLElement>('[data-row]')) {
      for (const fold of folds(row)) if (unfolded.get(row.dataset.row)?.includes(summed(fold))) fold.open = true;
      if (held !== undefined && row.dataset.row === held) (controls(row).filter(one => called(one) === name)[nth] ?? row).focus({ preventScroll: true });
    } };
  }

  const visible = (count: number) => `${count} ${count === 1 ? 'elemento visible' : 'elementos visibles'}`;
  function render(): void {
    const restore = keepPlace(); area.replaceChildren(); const needle = searchText(filter.value);
    const matches = (row: Row) => options.searched ? options.searched(row).some(value => searchText(value).includes(needle)) : searchText(JSON.stringify(row)).includes(needle);
    const shown = needle ? allRows.filter(matches) : allRows;
    label.textContent = `${visible(shown.length)} · ${allRows.length} ${allRows.length === 1 ? 'cargado' : 'cargados'}${remaining.size ? ' · hay más páginas' : ''}`;
    if (shown.length) for (const row of shown) area.append(options.card(row, () => void retrieve(false)));
    else if (allRows.length) empty(area, 'Ningún elemento coincide', 'Prueba otro filtro.');
    else if (remaining.size) empty(area, 'Nada en esta parte', 'Carga más para seguir mirando.');
    else if (state?.value) empty(area, ...options.state!.nothing(state.value));
    else empty(area, ...options.nothing);
    restore(); announce(`${visible(shown.length)}.`);
  }

  async function retrieve(append: boolean): Promise<boolean> {
    pending?.abort(); pending = new AbortController(); const reading = pending.signal; const current = ++generation; lastAppend = append; loading = true; wait?.stop();
    more.disabled = true; retry.hidden = true; pageStatus.textContent = append ? 'Cargando la página siguiente…' : 'Actualizando lista…';
    if (!allRows.length) area.replaceChildren(el('p', 'loading', 'Cargando…')); area.setAttribute('aria-busy', 'true');
    try {
      if (projects.length > 20) throw new Error('Selecciona un proyecto para acotar la lista (máximo 20 proyectos por carga).');
      const batches: { id: string; items: Row[]; cursor: string | null; more: boolean }[] = []; const errors: string[] = []; let limit: MemoryApiError | undefined;
      const asked = projects.filter(project => !append || remaining.has(project.id)); let next = 0; const gone = new Set<string>();
      await Promise.all(Array.from({ length: Math.min(4, asked.length) }, async () => {
        while (next < asked.length && !reading.aborted) {
          const { id, title } = asked[next++];
          try {
            const query = new URLSearchParams({ limit: '50' });
            if (endpoint !== 'documents') { query.set('project_id', id); if (category) query.set('category', category); }
            if (endpoint !== 'rules' && endpoint !== 'documents') query.set('order', 'recent'); // the server has no order for these two
            for (const [name, value] of Object.entries(options.only ?? {})) query.set(name, value);
            if (state?.value) for (const [name, value] of Object.entries(options.state!.asks?.[state.value] ?? { [options.state!.param]: state.value })) query.set(name, value);
            if (append && cursors.get(id)) query.set('cursor', cursors.get(id)!);
            const result = await api.request<{ items: Row[]; next_cursor?: string | null; has_more?: boolean }>(endpoint === 'documents' ? `/v1/projects/${encodeURIComponent(id)}/manifest?${query}` : `/v1/${endpoint}?${query}`, 'GET', undefined, reading);
            if (result.has_more && (typeof result.next_cursor !== 'string' || !result.next_cursor)) throw new MemoryApiError(502, 'invalid_page');
            batches.push({ id, items: rows(result).map(row => ({ ...row, project_id: row.project_id ?? id })).filter(inForce), cursor: result.next_cursor ?? null, more: !!result.has_more });
          } catch (error) { if (!reading.aborted) { errors.push(`${title}: ${reason(error)}`); if (options.forget && error instanceof MemoryApiError && [401, 403, 404].includes(error.status)) { gone.add(id); remaining.delete(id); options.forget(); } if (error instanceof MemoryApiError && (error.retryAt ?? 0) > (limit?.retryAt ?? 0)) limit = error; } }
        }
      }));
      if (reading.aborted || signal.aborted || current !== generation) return false;
      for (const batch of batches) { cursors.set(batch.id, batch.cursor); if (batch.more) remaining.add(batch.id); else remaining.delete(batch.id); }
      const kept = allRows.filter(row => !gone.has(text(row.project_id)) && (append || !batches.some(batch => batch.id === row.project_id)));
      allRows = mergePages(kept, batches.flatMap(batch => batch.items), endpoint).sort((a, b) => endpoint === 'documents' ? text(a.title).localeCompare(text(b.title), 'es') : time(b) - time(a));
      render(); if (errors.length && !allRows.length) { area.replaceChildren(); label.textContent = ''; } // a failure is not an empty project
      loadFailed = !!errors.length; more.hidden = !remaining.size; retry.hidden = !errors.length;
      wait = retryAfterLimit({ error: limit, clock, button: retry, owner: area, retry: () => retrieve(append) });
      pageStatus.textContent = errors.length ? `Carga parcial. ${errors.join(' · ')}${wait.said}` : append ? 'Página añadida.' : ''; return !errors.length;
    } catch (error) {
      if (!reading.aborted && !signal.aborted && current === generation) { loadFailed = true; if (!allRows.length) area.replaceChildren(); pageStatus.textContent = formatError(error); retry.hidden = false; }
      return false;
    } finally { if (!signal.aborted && current === generation) { loading = false; more.disabled = false; area.setAttribute('aria-busy', 'false'); } }
  }

  state?.addEventListener('change', () => {
    // Another question: neither the rows nor the cursors of the one before answer it.
    options.state?.changed?.(state.value); allRows = []; cursors.clear(); remaining.clear(); more.hidden = true; label.textContent = ''; void retrieve(false);
  });
  filter.addEventListener('input', render); void retrieve(false);
  // Background history must not abort pagination, hide an error's retry button or silently retry a failed request while the user is choosing an action.
  return (manual = false) => !manual && (loading || loadFailed) ? Promise.resolve(false) : retrieve(false);
}
