import { MemoryApi, MemoryApiError, unanswered } from './memory-api.ts';
import { date, el as element, isolated, pendingHere, searchText } from './portal-ui.ts';
import type { Project } from './memory-types.ts';
import { workFieldName } from './server-names.ts';

type Scalar = string | number | boolean | null;
interface WorkState { fields: Record<string, Scalar>; tasks: Record<string, Record<string, Scalar>> }
interface WorkList { list: string; version: number; hash: string; state: WorkState; updated_at: string; updated_by_username?: string; updated_with?: { kind: string; name?: string | null } | null; archived_at?: string | null }
interface WorkResponse { project: string; lists: WorkList[]; truncated?: boolean }
interface Entry { project: Project; list: WorkList }

function text(value: Scalar | undefined): string { return value == null ? '' : String(value); }
function matchesWork({ project, list }: Entry, query: string): boolean {
  if (!query) return true;
  const matches = (value: Scalar) => searchText(text(value)).includes(query);
  if ([project.title, list.list, ...Object.values(list.state.fields)].some(matches)) return true;
  return Object.entries(list.state.tasks).some(([name, task]) => matches(name) || Object.values(task).some(matches));
}
function closed(task: Record<string, Scalar>): boolean { return task.status === 'done' || task.status === 'dropped'; }
const means: Record<string, string> = { oauth: 'la aplicación ', ci: 'el token ', legacy: 'la clave ' };
const unnamed: Record<string, string> = { oauth: 'una aplicación', ci: 'un token', legacy: 'una clave' };
/** Who, and with what: the portal, an application, a token or a key, by its name if the server gives it: only to its owner and to whoever administers the project. */
function lastEdit(username: string, used: WorkList['updated_with']): HTMLElement {
  const said = element('span', '', 'Última edición: '); said.append(isolated(username));
  if (used?.kind === 'session') said.append(element('span', '', ', desde el portal'));
  else if (used?.name) said.append(element('span', '', `, con ${means[used.kind] ?? ''}`), isolated(used.name));
  else if (used && unnamed[used.kind]) said.append(element('span', '', `, con ${unnamed[used.kind]}`));
  return said;
}
const doing = (list: WorkList) => list.state.fields.status === 'doing' || Object.values(list.state.tasks).some(task => task.status === 'doing');
function status(list: WorkList): string {
  const tasks = Object.values(list.state.tasks);
  if (closed(list.state.fields)) return 'done'; // the same rules as the summary of Inicio: a closed list hides its tasks
  if (list.state.fields.needs_input === true || tasks.some(task => task.needs_input === true && !closed(task))) return 'needs_input';
  if (tasks.length && tasks.every(closed) && list.state.fields.status !== 'doing') return 'done';
  return doing(list) ? 'doing' : 'todo';
}
/** A list that needs an answer may also be in progress: its badge says the first, and both filters find it. */
const inState = (list: WorkList, state: string) => status(list) === state || state === 'doing' && status(list) === 'needs_input' && doing(list);
const labels: Record<string, string> = { todo: 'Por empezar', doing: 'En curso', needs_input: 'Necesita tu atención', done: 'Finalizado' };

/** The value of a field, as a person reads it. */
const said = (key: string, value: Scalar): string => typeof value === 'boolean' ? value ? 'Sí' : 'No' : key !== 'status' ? text(value) : value === 'dropped' ? 'Descartada' : labels[text(value)] ?? text(value);

/** The board displays persisted work, never inferred presence or invented progress. */
export function mountWorkBoard(options: {
  target: HTMLElement; api: MemoryApi; projects: Project[]; signal: AbortSignal;
  /** Whose lists: the tab of «Trabajo» that is open. */
  visibility: 'team' | 'private';
  writable: (projectId: string) => boolean; announce: (message: string) => void; category?: string;
  /** A task without a confirmed answer keeps the other tabs closed: leaving would lose the operation to retry. */
  hold?: (held: boolean) => void;
  /** A state, or `list:<name>`, from the address. */
  filter?: string;
}): void {
  const { target, api, projects, signal, writable, announce, visibility } = options; const team = visibility === 'team';
  const asked = options.filter ?? ''; const wanted = asked.startsWith('list:') ? asked.slice(5) : '';
  let entries: Entry[] = []; let filter = Object.hasOwn(labels, asked) ? asked : 'all'; let query = searchText(wanted); let generation = 0;
  let unread = false; // the choice of «Archivadas» has changed and its answer is not here: what is loaded says nothing about it
  const toolbar = element('section', 'work-toolbar'); toolbar.setAttribute('aria-label', 'Filtrar trabajo');
  const search = element('input'); search.type = 'search'; search.value = wanted; search.placeholder = 'Buscar una tarea o lista…'; search.setAttribute('aria-label', 'Buscar trabajo');
  const choose = element('select'); choose.setAttribute('aria-label', 'Estado del trabajo');
  for (const [value, name] of [['all', 'Todos los estados'], ...Object.entries(labels), ['archived', 'Archivadas']]) {
    const option = element('option', '', name); option.value = value; choose.append(option);
  }
  choose.value = filter;
  const refresh = element('button', 'button secondary', 'Actualizar trabajo'); refresh.type = 'button';
  const access = element('p', 'hint', team ? 'Quien puede leer el proyecto ve estas listas.' : 'Solo tú ves estas listas.');
  const summary = element('p', 'hint'); summary.setAttribute('role', 'status');
  const errors = element('div', 'work-errors'); errors.setAttribute('role', 'status');
  const cards = element('section', 'work-grid'); cards.setAttribute('aria-label', 'Listas de trabajo');
  toolbar.append(search, choose, refresh); target.replaceChildren(toolbar, access, summary, errors, cards);

  // Redrawing a filtered list must not allow a second request for the same revision.
  // The write can succeed before a refresh sees the newer revision. Keep the
  // original button until a current response replaces that list version.
  const confirmations = new Map<string, {
    button: HTMLButtonElement; projectId: string; list: string; version: number;
  }>();
  /** The ones of `confirmations` that were sent and not answered. */
  const doubts = new Set<string>(); pendingHere(() => doubts.size > 0, signal);
  function completionButton(project: Project, list: string, version: number, task: string): HTMLButtonElement {
    const path = `/v1/projects/${encodeURIComponent(project.id)}/${team ? 'team-work' : 'work-state'}`;
    const key = JSON.stringify([path, list, version, task]);
    const current = confirmations.get(key);
    if (current) return current.button;
    const done = element('button', 'button quiet', 'Completar'); done.type = 'button';
    let requestId: string | undefined;
    done.addEventListener('click', async () => {
      if (done.disabled || signal.aborted) return;
      requestId ??= crypto.randomUUID();
      done.disabled = true;
      confirmations.set(key, { button: done, projectId: project.id, list, version });
      try {
        await api.request(path, 'POST', {
          list, fields: { task, status: 'done' }, request_id: requestId, expected_version: version,
        }, signal);
        doubts.delete(key);
      } catch (error) {
        if (signal.aborted) return;
        if (unanswered(error)) doubts.add(key); else doubts.delete(key);
        done.disabled = false;
        done.textContent = 'Reintentar confirmación';
        announce(error instanceof MemoryApiError ? error.message : 'No se pudo confirmar la actualización. Reintenta la misma operación.');
        return;
      }
      done.textContent = 'Guardada';
      if (signal.aborted) return;
      announce('Tarea guardada como finalizada.');
      await reload();
    });
    return done;
  }

  /** Out of the board or back to it. It can be undone, so nothing is asked first; the server deletes nothing. */
  function archiveButton(project: Project, list: WorkList): HTMLButtonElement {
    const archived = !list.archived_at; const move = element('button', 'button quiet', archived ? 'Archivar' : 'Recuperar'); move.type = 'button';
    move.addEventListener('click', async () => {
      if (move.disabled || signal.aborted) return;
      move.disabled = true;
      try {
        await api.request(`/v1/projects/${encodeURIComponent(project.id)}/${team ? 'team-work' : 'work-state'}/archive`, 'POST', { list: list.list, archived, expected_version: list.version }, signal);
        if (signal.aborted) return;
        announce(archived ? 'Lista archivada. La tienes en «Archivadas», en el selector de estado.' : 'Lista recuperada: vuelve a estar con las demás.');
      } catch (error) {
        if (signal.aborted) return;
        move.disabled = false;
        if (!(error instanceof MemoryApiError && error.status === 409)) { announce(error instanceof MemoryApiError ? error.message : 'No se pudo confirmar. Vuelve a intentarlo.'); return; }
        announce('La lista ha cambiado desde que la abriste. Revísala y vuelve a intentarlo.');
      }
      await reload(); if (!signal.aborted) choose.focus(); // the button is gone
    });
    return move;
  }

  function render(): void {
    if (unread) return;
    cards.replaceChildren(); const old = filter === 'archived'; const present = entries.filter(entry => !!entry.list.archived_at === old);
    const categorized = present.filter(entry => !options.category || entry.list.state.fields.category === options.category || Object.values(entry.list.state.tasks).some(task => task.category === options.category));
    const shown = categorized.filter(entry => (old || filter === 'all' || inState(entry.list, filter)) &&
      matchesWork(entry, query));
    const tasks = shown.reduce((n, entry) => n + Object.keys(entry.list.state.tasks).length, 0);
    summary.textContent = `${shown.length} de ${present.length} listas${old ? ' archivadas' : ''} · ${tasks} tareas guardadas. El estado no indica agentes conectados.${options.category ? ' Sólo listas con esa categoría explícita.' : ''}`;
    if (!shown.length) {
      const empty = element('div', 'state empty'); empty.append(element('h2', '', present.length ? 'Sin coincidencias' : old ? 'No hay listas archivadas' : 'Tu siguiente paso, con contexto'),
        element('p', '', present.length ? 'Prueba otra búsqueda o estado.' : old ? 'Al archivar una lista deja de verse con las demás y se guarda aquí, entera.' : 'Los agentes conectados guardan aquí sus tareas. Verás el trabajo pendiente y podrás revisar lo que ya terminaron.'));
      cards.append(empty); return;
    }
    for (const entry of shown) {
      const { list, project } = entry; const currentStatus = status(list);
      const card = element('article', 'work-card'); const top = element('div', 'work-card-top');
      const badge = element('span', 'work-status', labels[currentStatus]); badge.dataset.status = currentStatus;
      top.append(element('span', 'work-project', project.title), element('span', 'badge', team ? 'Equipo' : 'Privado'), badge);
      const heading = element('h2', '', list.list); const description = text(list.state.fields.description ?? list.state.fields.summary);
      card.append(top, heading); if (description) card.append(element('p', 'muted', description));
      const items = Object.entries(list.state.tasks); const completed = items.filter(([, task]) => closed(task)).length;
      if (items.length) {
        const progress = element('progress'); progress.max = items.length; progress.value = completed; progress.setAttribute('aria-label', `${completed} de ${items.length} tareas finalizadas`);
        card.append(progress, element('p', 'hint', `${completed} de ${items.length} tareas finalizadas`));
      }
      const detail = element('details', 'work-detail'); detail.open = !!query; detail.append(element('summary', '', 'Ver tareas y detalles'));
      for (const [name, task] of items) {
        const row = element('div', 'work-task'); const title = element('div');
        title.append(element('strong', '', name), element('span', 'hint', task.status === 'dropped' ? 'Descartada' : labels[text(task.status)] ?? 'Por empezar'));
        row.append(title);
        for (const [key, value] of Object.entries(task)) {
          if (key !== 'status' && value != null) title.append(element('p', 'hint', `${workFieldName(key)}: ${said(key, value)}`));
        }
        if (writable(project.id) && project.capture_mode !== 'off' && !old && !closed(task)) {
          row.append(completionButton(project, list.list, list.version, name));
        }
        detail.append(row);
      }
      const fields = element('dl', 'work-fields');
      for (const [key, value] of Object.entries(list.state.fields)) {
        if (value == null || key === 'description' || key === 'summary') continue;
        fields.append(element('dt', '', workFieldName(key)), element('dd', '', said(key, value)));
      }
      if (fields.childNodes.length) detail.append(fields);
      if (!items.length && !fields.childNodes.length) detail.append(element('p', 'hint', 'Esta lista todavía no contiene tareas.'));
      card.append(detail);
      const footer = element('div', 'work-card-footer');
      const updated = new Date(list.updated_at); footer.append(element('span', '', `Versión ${list.version}`), element('span', '', Number.isNaN(updated.getTime()) ? '' : new Intl.DateTimeFormat('es', {dateStyle: 'medium', timeStyle: 'short'}).format(updated)));
      if (list.updated_by_username) footer.append(lastEdit(list.updated_by_username, list.updated_with));
      if (list.archived_at) footer.append(element('span', '', `Archivada el ${date(list.archived_at)}`));
      if (writable(project.id)) footer.append(archiveButton(project, list));
      card.append(footer); cards.append(card);
    }
  }

  async function reload(): Promise<void> {
    const current = ++generation; const archived = filter === 'archived'; const endpoint = team ? 'team-work' : 'work-state'; refresh.disabled = true; errors.replaceChildren(); cards.setAttribute('aria-busy', 'true');
    summary.textContent = 'Cargando trabajo guardado…';
    if (projects.length > 20) {
      summary.textContent = 'Selecciona un proyecto para acotar el trabajo.'; refresh.disabled = false; cards.setAttribute('aria-busy', 'false'); return;
    }
    const results: Entry[][] = []; let next = 0;
    await Promise.all(Array.from({ length: Math.min(4, projects.length) }, async () => {
      while (next < projects.length && !signal.aborted && current === generation) {
        const index = next++; const project = projects[index];
        try {
          const result = await api.request<WorkResponse>(`/v1/projects/${encodeURIComponent(project.id)}/${endpoint}?include_closed=true${archived ? '&include_archived=true' : ''}`, 'GET', undefined, signal);
          if (!Array.isArray(result.lists) || result.project !== project.id) throw new MemoryApiError(502, 'invalid_response');
          if (result.truncated) errors.append(element('p', 'callout', `${project.title}: no caben todas las listas${archived ? ' archivadas' : ''} y faltan algunas.${archived ? '' : ' Archiva las que ya no uses.'}`));
          results[index] = result.lists.filter(list => list.state && list.state.fields && list.state.tasks).map(list => ({ project, list }));
        } catch (error) {
          if (signal.aborted || current !== generation) return;
          errors.append(element('p', 'callout', `${project.title}: ${error instanceof MemoryApiError ? error.message : 'No se pudo leer el trabajo.'}`));
        }
      }
    }));
    if (signal.aborted || current !== generation) return;
    entries = results.flat().sort((a, b) => b.list.updated_at.localeCompare(a.list.updated_at));
    for (const [key, pending] of confirmations) {
      const projectRows = results[projects.findIndex(p => p.id === pending.projectId)];
      if (projectRows && !projectRows.some(({ list }) => list.list === pending.list && list.version === pending.version)) {
        confirmations.delete(key); doubts.delete(key);
      }
    }
    unread = false; render(); refresh.disabled = false; cards.setAttribute('aria-busy', 'false');
  }
  const accepting = projects.filter(p => writable(p.id) && p.capture_mode !== 'off');
  if (accepting.length) {
    const details = element('details', 'panel work-create'); details.append(element('summary', '', 'Guardar una tarea'));
    const form = element('form'); const fields = element('fieldset'); fields.className = 'field-grid';
    const input = (label: string, name: string, max = 200) => {
      const wrap = element('label', 'field'); const item = element('input'); item.name = name; item.maxLength = max;
      wrap.append(element('span', '', label), item); fields.append(wrap); return item;
    };
    const projectLabel = element('label', 'field'); const project = element('select'); project.name = 'work-project';
    projectLabel.append(element('span', '', 'Proyecto de la tarea'), project); fields.append(projectLabel);
    for (const p of accepting) { const option = element('option', '', p.title); option.value = p.id; project.append(option); }
    const name = input('Lista', 'work-list'); name.required = true;
    const task = input('Tarea', 'work-task', 300); task.required = true;
    const description = input('Descripción (opcional)', 'work-description', 2000);
    const owner = input('Responsable (referencia de texto, opcional)', 'work-owner');
    const state = element('p', 'form-status'); state.setAttribute('role', 'status');
    const send = element('button', 'button primary', 'Guardar tarea'); send.type = 'submit';
    let pending: {path: string; body: {list: string; fields: Record<string, Scalar>; expected_version: number; request_id: string}} | undefined; let busy = false; let doubt = false; pendingHere(() => busy || doubt, signal);
    form.append(fields, element('p', 'hint', (team ? 'La verá el equipo del proyecto.' : 'Solo la verás tú.') + ' Si la lista no existe, se crea.'), send, state);
    form.addEventListener('submit', async event => {
      event.preventDefault(); if (busy || signal.aborted || (!pending && (!name.value.trim() || !task.value.trim()))) return;
      busy = true; fields.disabled = true; options.hold?.(true); send.disabled = true; state.textContent = 'Guardando la misma operación…';
      try {
        if (!pending) {
          const path = `/v1/projects/${encodeURIComponent(project.value)}/${team ? 'team-work' : 'work-state'}`; const list = name.value.trim();
          // One that is not on the board may exist: archived, and the task brings it back, or left out because it did not fit.
          const known = entries.find(e => e.project.id === project.value && e.list.list === list)?.list
            ?? (await api.request<WorkResponse>(`${path}?include_closed=true&list=${encodeURIComponent(list)}`, 'GET', undefined, signal)).lists.find(found => found.list === list);
          if (signal.aborted) return;
          pending = {path: path, /* in full: portal-operations.mjs reads it */ body: {list, fields: {task: task.value.trim(), status: 'todo', description: description.value, assignee: owner.value, ...(options.category ? {category: options.category} : {})},
            expected_version: known?.version ?? 0, request_id: crypto.randomUUID()}};
        }
        await api.request(pending.path, 'POST', pending.body, signal); if (signal.aborted) return;
        pending = undefined; doubt = false; fields.disabled = false; options.hold?.(false); send.textContent = 'Guardar tarea'; state.textContent = 'Tarea guardada.'; task.value = ''; await reload();
      } catch (error) {
        if (!signal.aborted && !pending) { fields.disabled = false; options.hold?.(false); state.textContent = `${error instanceof MemoryApiError ? error.message : 'No se pudo leer la lista.'} No se ha guardado nada.`; }
        else if (!signal.aborted) { doubt = unanswered(error); send.textContent = 'Reintentar la misma tarea'; state.textContent = `${error instanceof MemoryApiError ? error.message : 'No se pudo confirmar.'} Se conserva la operación. Actualiza y revisa la lista antes de iniciar otro intento distinto.`; } }
      finally { busy = false; send.disabled = false; }
    });
    details.append(form); target.append(details);
  }
  search.addEventListener('input', () => { query = searchText(search.value); render(); });
  choose.addEventListener('change', () => {
    const crossed = (filter === 'archived') !== (choose.value === 'archived'); filter = choose.value;
    if (crossed) { unread = true; cards.replaceChildren(); void reload(); } else render();
  });
  refresh.addEventListener('click', () => void reload()); void reload();
}
