import { MemoryApiError, type MemoryApi } from './memory-api.ts';
import type { Attention, Capabilities, Overview, OverviewProject, OverviewWorkItem, Policy, Project, ProjectCapabilities, Row } from './memory-types.ts';
import { canOpenDiagnostics, canOpenReview } from './memory-types.ts';
import type { NextMemory, Step } from './memory-card.ts';
import type { View } from './portal-routes.ts';
import { errorCause } from './server-names.ts';
import { button, confirmAction, date, el, field, formatError, isolated, check, panel, panelDialog, reason, retryAfterLimit, rows, submitButton, text, waitClock } from './portal-ui.ts';

export interface HomePanel {
  target: HTMLElement; api: MemoryApi; signal: AbortSignal; projects: Project[]; projectId: string; category: string; capabilities: Capabilities; actorId: string;
  may: (projectId: string, permission: ProjectCapabilities['permissions'][number]) => boolean;
  search: (question: string) => void;
  go: (view: View, tab?: string, place?: { project?: string; filter?: string }) => void;
  /** When the visit before this one ended, if the browser knows it. */
  lastVisit: () => number | undefined;
  /** The card of a memory, and after it the ones that `next` gives. */
  openMemory: (memory: Step, next: NextMemory) => void; newMemory: () => void;
}
type Said = (string | HTMLElement)[];
interface Notice { said: Said; actions: HTMLButtonElement[]; more?: HTMLElement }

/** `0` is the last visit. */
const ranges: [string, number][] = [['Última visita', 0], ['24 h', 1], ['7 d', 7]]; const few = 5; const batch = 50;
const left: Record<string, [string, string]> = { learning: ['aprendizaje', 'aprendizajes'], correction: ['corrección', 'correcciones'], summary: ['resumen', 'resúmenes'], note: ['nota', 'notas'], delete: ['retirada', 'retiradas'] };
const amount = (count: number, [one, many]: [string, string], more = false) => `${count.toLocaleString('es')}${more ? ' o más' : ''} ${count === 1 && !more ? one : many}`;
const put = (node: HTMLElement, said: Said) => { node.append(...said.map(part => typeof part === 'string' ? el('span', '', part) : part)); return node; };
const total = (counts: Record<string, number>) => Object.values(counts).reduce((sum, count) => sum + count, 0);

/** Inicio: is there something I must do, what is new and what is the team at. One request answers the three; every number is a way to the view where it is acted on. Returns its refresh. */
export function mountHome(options: HomePanel): () => Promise<boolean> {
  const { target, api, signal, projects, capabilities, may, go } = options;
  const administers = (id: string) => !!capabilities.delegate_keys[id]?.includes('admin');
  const readable = (id: string | undefined) => projects.some(project => project.id === id) && may(id!, 'read');
  const name = (id: string) => isolated(projects.find(project => project.id === id)?.title ?? id);
  const offered = options.lastVisit() === undefined ? ranges.slice(1) : ranges; let days = offered[0][1]; let generation = 0; let drawn = false;
  // `write` does not include `read`: the summary and the search would only answer with a refusal.
  if (!projects.some(project => may(project.id, 'read'))) { unreadable(); return async () => true; }
  /** Where the next batch of each project starts: the jobs that fail again are the newest, and would hide the older ones. */
  const reached = new Map<string, string>();

  const form = el('form', 'search-panel panel'); const line = el('div', 'search-line');
  const question = field(line, '¿Qué necesitas saber?', { name: 'home-query', type: 'search', max: 4000, required: true, hint: 'Busca una decisión, un problema ya resuelto o un documento.' });
  line.append(submitButton(form, 'Buscar')); form.append(line);
  form.addEventListener('submit', event => { event.preventDefault(); if (question.value.trim()) options.search(question.value); });

  const status = el('p', 'home-status hint'); status.setAttribute('role', 'status'); status.tabIndex = -1;
  const again = button('Volver a intentar', () => void read(), 'button secondary'); again.hidden = true; const clock = waitClock(); let wait: { said: string; stop: () => void } | undefined; signal.addEventListener('abort', () => wait?.stop(), { once: true });
  const notices = el('div'); const blocks = el('div', 'home-grid'); const foot = el('div');
  const next = panel('Accesos rápidos'); const ways = el('div', 'card-actions');
  for (const [label, view, tab] of [['Preparar contexto', 'search', 'context'], ['Revisar el trabajo', 'work'], ['Ver las sesiones', 'sessions'], ['Conectar un agente', 'project', 'connect'], ...(canOpenReview(capabilities) ? [['Ver la revisión', 'review']] : [])] as [string, View, string?][]) {
    ways.append(button(label, () => go(view, tab), 'button secondary'));
  }
  next.append(ways); blocks.append(next); target.append(form, status, clock, again, notices, blocks, foot);
  // Kept across readings: it says what was chosen and holds the focus.
  const range = el('div', 'home-range'); range.setAttribute('role', 'group'); range.setAttribute('aria-label', 'Periodo');
  const steps = offered.map(([label, value]) => {
    const step = button(label, () => { days = value; step.focus(); for (const other of steps) other.setAttribute('aria-pressed', String(other === step)); void read(); }, 'button secondary');
    step.setAttribute('aria-pressed', String(value === days)); return step;
  });
  range.append(...steps);
  void read(); return () => read();

  /** Where the period that is chosen starts. */
  function start(): number { return days ? Date.now() - days * 864e5 : options.lastVisit() ?? Date.now() - 864e5; }
  /** Reads and draws. `said`: the result of an action, which the reading must not cover. */
  async function read(said = ''): Promise<boolean> {
    const current = ++generation; if (document.activeElement === again) status.focus(); again.hidden = true; wait?.stop(); status.textContent = said || (drawn ? 'Actualizando…' : 'Cargando el resumen…');
    const query = new URLSearchParams({ since: new Date(start()).toISOString() }); if (options.projectId) query.append('project_id', options.projectId);
    try {
      const answer = await api.request<Overview>(`/v1/overview?${query}`, 'GET', undefined, signal);
      if (signal.aborted || current !== generation) return false;
      if (!Array.isArray(answer.projects) || !Array.isArray(answer.attention)) throw new MemoryApiError(502, 'invalid_response');
      draw(answer); drawn = true; status.textContent = said; return true;
    } catch (error) {
      if (signal.aborted || current !== generation) return false;
      wait = retryAfterLimit({ error, clock, button: again, owner: status, retry: () => read() });
      status.textContent = [said, `No se pudo cargar el resumen. ${reason(error)}${wait.said}`].filter(Boolean).join(' '); again.hidden = false; return false;
    }
  }

  function draw(answer: Overview): void {
    const seen = answer.projects.filter(project => readable(project.project_id)); const focused = steps.find(step => step === document.activeElement);
    notices.replaceChildren(); blocks.replaceChildren(); foot.replaceChildren();
    const off = answer.attention.filter(item => item.kind === 'capture_off' && item.action === 'enable' && readable(item.project_id) && administers(item.project_id!)); const grouped = off.length > 1;
    const shown = answer.attention.map(item => grouped && item.kind === 'capture_off' ? item === off[0] ? captures(off.map(({ project_id }) => project_id!)) : undefined : notice(item)).filter((item): item is Notice => !!item);
    shown.push(...seen.map(unresolved).filter((item): item is Notice => !!item));
    if (shown.length) block(notices, 'Avisos', box => {
      const rest = entries(box, shown.map(item => { const row = entry(item.said, item.actions); if (item.more) row.append(item.more); return row; }));
      const more = total(answer.attention_more ?? {}); if (more) (rest ?? box).append(el('p', 'hint', `Hay ${more} más. Aparecerán al resolver estos.`));
    }, 'home-notices');
    const blank = seen.length > 0 && seen.every(project => !total(project.memories.counts) && !project.activity?.agents.length && !project.work.items.length);
    if (blank) block(blocks, 'Primeros pasos', box => firstSteps(box, seen, new Set(answer.attention.filter(item => item.kind === 'capture_off').map(item => item.project_id))), 'home-wide');
    else {
      block(blocks, 'Pendiente de ti', box => pending(box, seen));
      block(blocks, 'Desde tu última visita', box => { box.append(range); if (!days) box.append(el('p', 'hint', `Desde el ${date(answer.since)}.`)); recent(box, seen); });
      block(blocks, 'Trabajo en curso', box => working(box, seen));
    }
    blocks.append(next);
    if (options.category) foot.append(el('p', 'hint', 'Inicio resume el proyecto entero, no solo la categoría elegida.'));
    if (answer.projects_truncated) foot.append(el('p', 'hint', 'Hay más proyectos de los que caben aquí. Elige uno para ver su resumen.'));
    projection(seen, new Set(answer.attention.filter(item => item.kind === 'facts_off' && administers(item.project_id ?? '')).map(item => item.project_id)));
    focused?.focus();
  }

  /** One part that cannot be drawn says so and leaves the others. */
  function block(parent: HTMLElement, title: string, fill: (box: HTMLElement) => void, kind = ''): void {
    const box = panel(title); if (kind) box.classList.add(kind);
    try { fill(box); } catch { box.replaceChildren(el('h2', '', title), el('p', 'muted', 'No se pudo mostrar este bloque.')); }
    parent.append(box);
  }
  function entry(said: Said, actions: HTMLButtonElement[]): HTMLElement {
    const row = el('li', 'home-entry'); row.append(put(el('p'), said));
    if (actions.length) { const bar = el('div', 'card-actions'); bar.append(...actions); row.append(bar); } return row;
  }
  /** The first ones; the rest waits behind a button. */
  function entries(box: HTMLElement, items: HTMLElement[]): HTMLElement | undefined {
    const list = el('ul', 'home-list'); list.append(...items.slice(0, few)); box.append(list); if (items.length <= few) return undefined;
    const rest = el('div'); rest.hidden = true; const others = el('ul', 'home-list'); others.append(...items.slice(few)); rest.append(others);
    const show = button(`Ver ${items.length - few} más`, () => { rest.hidden = false; show.hidden = true; others.querySelector('button')?.focus(); }, 'button quiet'); box.append(show, rest); return rest;
  }
  /** Several rows have the same button: its name for a screen reader says which one it is. */
  function action(label: string, about: string, run: () => void | Promise<void>, kind = 'button secondary'): HTMLButtonElement {
    // Two quick presses are one. Not `disabled`: the button would lose the focus, which returns to it when the dialog closes.
    let running = false; const node = button(label, async () => { if (running) return; running = true; try { await run(); } finally { running = false; } }, kind); node.setAttribute('aria-label', `${label}: ${about}`); return node;
  }

  // ---- notices: only what this person can act on ----

  function notice(item: Attention): Notice | undefined {
    if (item.project_id !== undefined && !readable(item.project_id)) return undefined;
    const id = item.project_id; const title = projects.find(project => project.id === id)?.title ?? ''; const credential = item.credential_id; const named = item.name ?? '';
    if (item.kind === 'jobs_failed' && id) {
      const actions: HTMLButtonElement[] = []; let more: HTMLElement | undefined;
      if (item.action === 'retry' && may(id, 'write')) actions.push(action('Reintentar', title, () => ask('Reintentar los trabajos', ['Se vuelven a enviar los trabajos fallidos de «', name(id), `», hasta ${batch} cada vez.`], () => resend(id, { retryable: 'true' })), 'button primary'));
      if (canOpenDiagnostics(capabilities)) actions.push(action('Revisar', title, () => go('diagnostics', 'operations', { project: id, filter: 'retryable' })));
      else if (actions.length) { more = el('div', 'home-causes'); more.setAttribute('aria-live', 'polite'); actions.push(why(id, title, more)); }
      return actions.length ? { said: [amount(item.count ?? 0, ['trabajo fallido', 'trabajos fallidos'], item.capped), ' en ', name(id), '. Esa memoria está guardada, pero aún no sale en todas las búsquedas.'], actions, more } : undefined;
    }
    if ((item.kind === 'capture_off' || item.kind === 'facts_off') && item.action === 'enable' && id && administers(id)) {
      const capture = item.kind === 'capture_off';
      return { said: capture ? ['La captura está desactivada en ', name(id), '. Lo que hagan los agentes no se guarda.'] : [name(id), ` guarda los hechos de ${amount(item.count ?? 0, ['memoria', 'memorias'], item.capped)}, pero no los dibuja en el mapa.`],
        actions: [action('Activar', title, () => ask(capture ? 'Activar la captura' : 'Dibujar los hechos', capture ? ['Kairos guardará los resúmenes y aprendizajes de «', name(id), '». No guarda el contenido completo.'] : ['Los hechos nuevos de «', name(id), '» saldrán en el mapa y en las búsquedas.'], () => enable(id, capture)), 'button primary')] };
    }
    if (item.kind === 'token_expiring' && credential) return { said: ['El token «', isolated(named), `» caduca el ${date(item.expires_at)}.`],
      actions: [action(item.action === 'rotate' ? 'Rotar' : 'Revisar', named, () => go('project', 'keys', { filter: credential }), item.action === 'rotate' ? 'button primary' : 'button secondary')] };
    if (item.kind === 'token_unused' && item.action === 'revoke' && credential) return { said: ['El token «', isolated(named), item.last_used_at ? `» no se usa desde el ${date(item.last_used_at)}.` : '» no se ha usado nunca.'], actions: [action('Revocar', named, () => revoke(credential))] };
    return undefined;
  }

  /** Several projects do not capture: one notice, because it may be on purpose, and the person says in which ones. */
  function captures(ids: string[]): Notice {
    const named = ids.slice(0, 3).flatMap((id, index) => [index ? ', ' : '', name(id)]);
    return { said: [`La captura está desactivada en ${ids.length} proyectos: `, ...named, ids.length > 3 ? ` y ${ids.length - 3} más` : '', '. Si es a propósito, no hay nada que hacer.'], actions: [action('Activar', `${ids.length} proyectos`, () => {
      const { dialog: d, body, status: said } = panelDialog(signal, 'Activar la captura', 'Kairos guardará los resúmenes y aprendizajes de los proyectos que elijas. No guarda el contenido completo.');
      const choices = el('div', 'check-list'); choices.setAttribute('role', 'group'); choices.setAttribute('aria-label', 'Proyectos'); body.append(choices); const boxes = ids.map(id => [id, check(choices, [name(id)])] as const);
      body.append(button('Activar', () => {
        const chosen = boxes.filter(([, box]) => box.checked).map(([id]) => id); if (!chosen.length) { said.textContent = 'Elige al menos uno.'; boxes[0][1].focus(); return; }
        d.close(); void act(async () => {
          let done = 0; try { for (const id of chosen) { await enable(id, true); done++; } } catch (error) { return `Captura activada en ${done} de ${chosen.length} proyectos. ${formatError(error)}`; }
          return `Captura activada en ${amount(done, ['proyecto', 'proyectos'])}.`;
        });
      }, 'button primary'));
    }, 'button primary')] };
  }
  /** Jobs whose destination may have received the content: neither done nor failed until somebody asks. */
  function unresolved(project: OverviewProject): Notice | undefined {
    const id = project.project_id; const count = project.jobs?.counts.unknown ?? 0; if (!count || !may(id, 'write')) return undefined;
    const actions = [action('Conciliar resultado', project.title, () => ask('Conciliar los trabajos', ['Kairos comprueba si «', name(id), `» ya tiene el contenido antes de volver a enviarlo, hasta ${batch} trabajos cada vez.`], () => resend(id, { state: 'unknown' })))];
    if (canOpenDiagnostics(capabilities)) actions.push(action('Revisar', project.title, () => go('diagnostics', 'operations', { project: id, filter: 'unknown' })));
    return { said: [amount(count, ['trabajo', 'trabajos'], project.jobs?.capped.includes('unknown')), ' sin resultado confirmado en ', name(id), '.'], actions };
  }
  /** Why they failed, for whoever has no Diagnóstico to look at. */
  function why(id: string, title: string, box: HTMLElement): HTMLButtonElement {
    const node = action('Ver la causa', title, async () => {
      if (node.getAttribute('aria-expanded') === 'true') { box.replaceChildren(); shown(false); return; }
      box.replaceChildren(el('p', 'hint', 'Un momento…')); let failed: Row[];
      try { failed = rows(await api.request(`/v1/jobs?${new URLSearchParams({ project_id: id, retryable: 'true', order: 'recent', limit: String(batch) })}`, 'GET', undefined, signal)); }
      catch (error) { if (!signal.aborted) box.replaceChildren(el('p', 'hint', formatError(error))); return; }
      const found = new Map<string, number>(); for (const job of failed) { const code = text(job.error_code, 'sin código'); found.set(code, (found.get(code) ?? 0) + 1); }
      const list = el('ul', 'hint'); for (const [code, count] of [...found].sort((a, b) => b[1] - a[1])) list.append(el('li', '', `${count} · ${errorCause(code)}`));
      box.replaceChildren(failed.length ? list : el('p', 'hint', 'Ya no queda ningún trabajo fallido.')); shown(true);
    });
    const shown = (open: boolean) => { node.setAttribute('aria-expanded', String(open)); node.textContent = open ? 'Ocultar la causa' : 'Ver la causa'; node.setAttribute('aria-label', `${node.textContent}: ${title}`); }; shown(false); return node;
  }

  function ask(title: string, description: Said, run: () => Promise<string>): void { confirmAction(signal, title, description, () => void act(run)); }
  /** Does it, reads the summary again and says how it went, with the focus on what it says. */
  async function act(run: () => Promise<string>): Promise<void> {
    status.textContent = 'Un momento…'; status.focus(); let said: string;
    try { said = await run(); } catch (error) { said = formatError(error); }
    if (!signal.aborted) { await read(said); if (!signal.aborted) status.focus(); }
  }
  /** One batch. A job that is refused is not the others' problem; a refusal of everything, or no connection, is. */
  async function resend(id: string, which: Record<string, string>): Promise<string> {
    const key = JSON.stringify([id, which]); const query = new URLSearchParams({ project_id: id, ...which, order: 'recent', limit: String(batch) }); const from = reached.get(key); if (from) query.set('cursor', from);
    const page = await api.request<{ items: Row[]; has_more?: boolean; next_cursor?: string | null }>(`/v1/jobs?${query}`, 'GET', undefined, signal); const jobs = rows(page); let sent = 0; let refused = 0;
    for (const job of jobs) {
      if (signal.aborted) return '';
      try { await api.request(`/v1/jobs/${encodeURIComponent(text(job.id ?? job.job_id))}/retry`, 'POST', undefined, signal); sent++; }
      catch (error) {
        if (!(error instanceof MemoryApiError) || [0, 401, 403, 429].includes(error.status)) return `Se han reintentado ${sent} de ${jobs.length}. ${formatError(error)}`;
        refused++;
      }
    }
    const more = !!page.has_more && !!page.next_cursor; if (more) reached.set(key, page.next_cursor!); else reached.delete(key);
    const said = [sent ? `En marcha otra vez: ${amount(sent, ['trabajo', 'trabajos'])}. Si alguno vuelve a fallar, saldrá aquí.` : '', refused ? `${refused} no se ${refused === 1 ? 'pudo' : 'pudieron'} reintentar.` : '', more ? 'Quedan más: vuelve a pulsar para seguir.' : ''];
    return said.filter(Boolean).join(' ') || (from ? 'Has llegado al final de la lista. Vuelve a pulsar para empezar otra vez.' : 'Ya no queda ninguno.');
  }
  /** The policy is written whole: read it first, so that only what the button says changes. */
  async function enable(id: string, capture: boolean): Promise<string> {
    const now = await api.request<Policy>(`/v1/projects/${encodeURIComponent(id)}/policy`, 'GET', undefined, signal);
    const saved = await api.request<Policy>(`/v1/projects/${encodeURIComponent(id)}/policy`, 'PUT', capture ? { capture_mode: now.capture_mode === 'off' ? 'summary' : now.capture_mode, temporal_projection: now.temporal_projection } : { capture_mode: now.capture_mode, temporal_projection: true }, signal);
    const known = projects.find(project => project.id === id); if (known) known.capture_mode = saved.capture_mode;
    return capture ? 'Captura activada.' : 'Los hechos nuevos saldrán en el mapa.';
  }
  /** An administrator also sees the credentials of others: say whose it is before asking. */
  async function revoke(id: string): Promise<void> {
    status.textContent = 'Un momento…';
    try {
      const key = (await api.keys()).find(item => item.id === id && !item.revoked_at); if (signal.aborted) return;
      if (!key) { await read('Ese token ya no está.'); return; }
      status.textContent = ''; const owner = key.owner && key.owner.id !== options.actorId ? [' Es de ', isolated(key.owner.username), '.'] : [];
      ask('Revocar el acceso', ['El programa que usa «', isolated(key.name), '» perderá el acceso en su próxima petición.', ...owner, ' La memoria guardada no se borra.'], async () => { await api.revokeKey(id); return 'Acceso revocado.'; });
    } catch (error) { if (!signal.aborted) status.textContent = formatError(error); }
  }

  // ---- blocks ----

  function task(project: OverviewProject, item: OverviewWorkItem): HTMLElement {
    const go_ = button(item.task ?? item.list, () => go('work', item.scope === 'own' ? 'mine' : 'team', { project: project.project_id, filter: `list:${item.list}` }), 'title-button');
    const where = put(el('span', 'hint'), [' · ', ...(item.task ? [isolated(item.list), ' · '] : []), name(project.project_id), item.scope === 'own' ? ' · Solo tuyo' : '']); return entry([go_, where], []);
  }
  /** The first tasks of a state, and the way to all of them when there are more. */
  function tasks(box: HTMLElement, seen: OverviewProject[], state: 'needs_input' | 'doing'): number {
    const with_ = seen.filter(project => project.work[state]); const count = with_.reduce((sum, project) => sum + project.work[state], 0);
    const found = seen.flatMap(project => project.work.items.filter(item => item.needs_input === (state === 'needs_input')).map(item => ({ project, item }))).sort((a, b) => b.item.updated_at.localeCompare(a.item.updated_at)).slice(0, few);
    if (found.length) { const list = el('ul', 'home-list'); list.append(...found.map(({ project, item }) => task(project, item))); box.append(list); }
    if (count > found.length) {
      const own = with_.reduce((sum, project) => sum + (project.work.own?.[state] ?? 0), 0); const team = count - own; const bar = el('div', 'card-actions'); box.append(bar);
      const all = (label: string, tab: string, mine: (project: OverviewProject) => boolean) => { const where = with_.filter(mine); bar.append(button(label, () => go('work', tab, { project: where.length === 1 ? where[0].project_id : undefined, filter: state }), 'button secondary')); };
      if (team) all(own ? `Ver ${team === 1 ? 'la' : `las ${team}`} del equipo` : `Ver las ${count}`, 'team', project => project.work[state] > (project.work.own?.[state] ?? 0));
      if (own) all(team ? `Ver ${own === 1 ? 'la mía' : `las ${own} mías`}` : `Ver las ${count}`, 'mine', project => !!project.work.own?.[state]);
    }
    return count + found.length;
  }
  function pending(box: HTMLElement, seen: OverviewProject[]): void {
    const waits = tasks(box, seen, 'needs_input'); const items: HTMLElement[] = [];
    for (const project of seen) {
      const id = project.project_id; const count = project.memories.counts.unverified ?? 0; const rules = project.memories.rules.unverified ?? 0;
      if (!count || project.capture_mode === 'off' || !may(id, 'write') || !may(id, 'validate')) continue;
      const actions = [action('Revisar memorias', project.title, () => go('memory', 'memories', { project: id, filter: 'unverified' })), action('Revisar una a una', project.title, () => review(id, count, project.memories.truncated))];
      if (rules) actions.splice(1, 0, action('Revisar reglas', project.title, () => go('memory', 'rules', { project: id, filter: 'unverified' })));
      items.push(entry([amount(count, ['memoria', 'memorias'], project.memories.truncated), ' sin validar en ', name(id), rules ? `. ${amount(rules, ['es regla', 'son reglas'])}.` : '.'], actions));
    }
    if (items.length) entries(box, items); else if (!waits) box.append(el('p', 'muted', 'No tienes nada pendiente.'));
  }
  /** The memories to validate, one after another. Asked each time: somebody else may be reviewing too. `known`: how many the summary counted, for when they do not fit in a page. */
  async function review(id: string, known: number, atLeast: boolean): Promise<void> {
    const seen = new Set<string>(); status.textContent = 'Abriendo la memoria…';
    const next: NextMemory = async () => {
      for (let cursor: string | undefined; ;) {
        const query = new URLSearchParams({ project_id: id, validation_status: 'unverified', order: 'recent', limit: String(batch) }); if (cursor) query.set('cursor', cursor);
        const page = await api.request<{ items: Row[]; has_more?: boolean; next_cursor?: string | null }>(`/v1/notes?${query}`, 'GET', undefined, signal); const more = !!page.has_more && !!page.next_cursor;
        const fresh = rows(page).filter(row => !seen.has(text(row.item_id ?? row.id)));
        if (fresh.length) { const item = text(fresh[0].item_id ?? fresh[0].id); seen.add(item); return { project_id: id, item_id: item, title: text(fresh[0].title), left: more ? Math.max(fresh.length - 1, known - seen.size) : fresh.length - 1, more: more && atLeast }; }
        if (!more) return undefined; cursor = page.next_cursor!;
      }
    };
    try {
      const first = await next(); if (signal.aborted) return;
      if (!first) { await read('Ya no queda nada sin validar.'); return; }
      status.textContent = ''; options.openMemory(first, next);
    } catch (error) { if (!signal.aborted) status.textContent = formatError(error); }
  }
  function recent(box: HTMLElement, seen: OverviewProject[]): void {
    const found = seen.flatMap(project => project.activity.agents.map(agent => ({ project, agent }))).sort((a, b) => b.agent.last_at.localeCompare(a.agent.last_at));
    if (!found.length) { box.append(el('p', 'muted', !days ? 'Nada nuevo desde tu última visita.' : days === 1 ? 'Nada nuevo en las últimas 24 horas.' : 'Nada nuevo en los últimos 7 días.')); return; }
    entries(box, found.map(({ project, agent }) => {
      const what = Object.entries(left).filter(([type]) => agent.by_type[type]).map(([type, words]) => amount(agent.by_type[type], words)).join(', ');
      const facts = el('span', 'home-facts', [what, agent.sessions ? amount(agent.sessions, ['sesión', 'sesiones']) : '', date(agent.last_at)].filter(Boolean).join(' · '));
      return entry([isolated(agent.agent_id), ' en ', name(project.project_id), facts], [action('Ver sesiones', `${agent.agent_id}, ${project.title}`, () => go('sessions', undefined, { project: project.project_id, filter: `agent:${agent.agent_id}` }))]);
    }));
    if (seen.some(project => project.activity.truncated)) box.append(el('p', 'hint', 'Hay más actividad: aquí solo se cuenta la más reciente.'));
  }
  function working(box: HTMLElement, seen: OverviewProject[]): void { if (!tasks(box, seen, 'doing')) box.append(el('p', 'muted', 'Nadie tiene una tarea en curso.')); }

  function unreadable(): void {
    const box = panel('Tu acceso no permite leer'); const writable = projects.filter(project => may(project.id, 'write')); const names = projects.slice(0, few).flatMap((project, index) => [index ? ', ' : '', name(project.id)]); const more = projects.length > few ? ` y ${projects.length - few} más` : '';
    const words: Said = writable.length ? ['En ', ...names, more, ' puedes guardar memorias, pero no leer lo que hay.'] : ['No puedes leer lo que hay en ', ...names, more, '.'];
    box.append(put(el('p'), words), el('p', 'muted', 'Pide permiso de lectura a quien administra el proyecto.'));
    const bar = el('div', 'card-actions'); if (writable.some(project => project.capture_mode !== 'off')) bar.append(button('Guardar una memoria', options.newMemory, 'button primary'));
    bar.append(button('Conectar un agente', () => go('project', 'connect'), 'button secondary')); box.append(bar); target.append(box);
  }

  /** `noticed`: the projects whose capture a notice above already offers to turn on. */
  function firstSteps(box: HTMLElement, seen: OverviewProject[], noticed: Set<string | undefined>): void {
    const steps_ = el('ol', 'home-list'); const step = (said: string, act?: HTMLButtonElement) => { const row = entry([said], act ? [act] : []); steps_.append(row); };
    const off = seen.filter(project => project.capture_mode === 'off'); const mine = off.find(project => administers(project.project_id));
    if (mine) step('Activa la captura: sin ella no se guarda nada.', noticed.has(mine.project_id) ? undefined : button('Activar la captura', () => go('project', 'capture', { project: mine.project_id }), 'button primary'));
    else if (off.length === seen.length) step('Pide a quien administra el proyecto que active la captura: sin ella no se guarda nada.');
    step('Conecta tu agente. Lo que aprenda aparecerá aquí.', button('Conectar un agente', () => go('project', 'connect'), 'button secondary'));
    if (seen.some(project => project.capture_mode !== 'off' && may(project.project_id, 'write'))) step('Guarda una decisión que no quieras volver a discutir.', button('Guardar una memoria', options.newMemory, 'button secondary'));
    box.append(steps_);
  }

  /** CA-71: the facts are kept, but not drawn. Not a notice: whoever cannot change it only needs to know. */
  function projection(seen: OverviewProject[], said: Set<string | undefined>): void {
    const off = seen.filter(project => project.capture_mode !== 'off' && !project.temporal_projection && !said.has(project.project_id)); if (!off.length) return;
    const row = el('div', 'home-projection callout'); const words = el('p'); off.slice(0, few).forEach((project, index) => put(words, [index ? ', ' : '', name(project.project_id)]));
    put(words, [off.length > few ? ` y ${off.length - few} más` : '', ': los hechos se guardan, pero no se dibujan en el mapa.', capabilities.features?.server_extraction === false ? ' El servidor no extrae hechos del texto: solo guarda los que envían los agentes.' : '']); row.append(words);
    const mine = off.find(project => administers(project.project_id)); if (mine) row.append(button('Ver la captura', () => go('project', 'capture', { project: mine.project_id }), 'button secondary'));
    foot.append(row);
  }
}
