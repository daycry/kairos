import { MemoryApiError, mergePages, type MemoryApi } from './memory-api.ts';
import { mountList } from './list-panel.ts';
import { headRow, technical, type OpenMemory } from './row-subject.ts';
import { eventName } from './server-names.ts';
import type { Project, Row, SessionSummary } from './memory-types.ts';
import { badge, button, date, dialog, el, empty, formatError, isolated, list, paragraph, rows, text } from './portal-ui.ts';

export interface SessionsPanel {
  target: HTMLElement; api: MemoryApi; signal: AbortSignal; projects: Project[]; category: string;
  announce: (message: string) => void; failure: (target: HTMLElement, error: unknown, retry?: () => void) => void;
  memoryCard: (row: Row) => HTMLElement; openMemory: OpenMemory;
  /** `session:<id>`: only that session. `agent:<name>`: the ones of that agent. The server looks for them, in every page. */
  filter: string; showAll: () => void;
}
const touchedNames: Record<string, string> = { initiative: 'Iniciativa', task: 'Tarea', artifact: 'Artefacto' };

/** What each agent did (`sessions` and `activity` of the old menu). */
export function mountSessions(options: SessionsPanel): (manual?: boolean) => Promise<boolean> {
  const [, kind, value = ''] = /^(session|agent):([^]+)$/.exec(options.filter) ?? [];
  if (kind) {
    const only = el('p', 'callout list-only'); only.append(el('span', '', kind === 'session' ? 'Solo la sesión ' : 'Solo las sesiones de '), isolated(value), el('span', '', '. '), button('Ver todas las sesiones', options.showAll, 'button secondary'));
    options.target.append(only);
  }
  return mountList({ ...options, only: kind ? { [kind === 'session' ? 'session_id' : 'agent_id']: value } : undefined, endpoint: 'sessions', card: row => sessionCard(options, row), filterLabel: 'Filtrar por título, iniciativa, agente o identificador', searched: row => [text(row.title), ...list(row.initiatives), text(row.agent_id), text(row.session_id ?? row.id), text(row.project_id)],
    nothing: ['Todavía no hay sesiones', 'Conecta un agente y activa la captura del proyecto. Sus sesiones aparecerán aquí.'] });
}

/** A delivery: its metadata, never its content. */
export function deliveryCard(row: Row, openMemory: OpenMemory, projects: Project[]): HTMLElement {
  const card = el('article', 'result-card activity-card');
  const meta = el('div', 'card-meta'); meta.append(isolated(projects.find(p => p.id === row.project_id)?.title ?? text(row.project_id)), badge(text(row.event_type, 'event'), '', eventName), el('span', '', date(row.created_at)));
  card.append(meta); headRow(card, row, `${text(row.project_id)}:${text(row.event_id)}`, `Entrega ${text(row.event_id)}`, openMemory);
  card.append(el('p', 'hint', 'Registro de entrega; no implica extracción terminada ni validación del contenido.'));
  technical(card, [['Entrega', text(row.event_id)], ['Elemento', text(row.item_id)], ['Referencia', text(row.ref)]]);
  return card;
}

function sessionCard(options: SessionsPanel, row: Row): HTMLElement {
  const { api } = options; const project = text(row.project_id);
  const card = el('article', 'result-card'); const id = text(row.session_id ?? row.id); const agent = text(row.agent_id, list(row.agent_ids).join(', ')); const initiatives = list(row.initiatives);
  const name = text(row.title, initiatives[0] ?? (agent ? `Sesión de ${agent}` : 'Sesión')); const heading = el('h3'); heading.append(isolated(name));
  const meta = el('div', 'card-meta'); meta.append(isolated(options.projects.find(p => p.id === project)?.title ?? project), el('span', '', `${date(row.started_at ?? row.created_at ?? row.occurred_at)}${row.ended_at ? ` → ${date(row.ended_at)}` : ''}`));
  card.append(meta, heading);
  if (initiatives.length) card.append(paragraph('', [initiatives.length === 1 ? 'Iniciativa: ' : 'Iniciativas: ', ...initiatives.flatMap((one, at) => at ? [' · ', isolated(one)] : [isolated(one)])]));
  card.append(paragraph('', ['Agente: ', isolated(agent || 'No indicado')]), paragraph('hint', ['Identificador: ', isolated(id || 'no indicado')]));
  if (row.summary) card.append(el('p', 'excerpt', text(row.summary)));
  const actions = el('div', 'card-actions'); card.append(actions);
  if (!id) return card;
  actions.append(
    button('Ver resumen', () => void showSummary(options, project, id, name), 'button secondary'),
    button('Ver memoria de esta sesión', () => showPages(options, `Memoria de «${name}»`, 'notes', options.memoryCard, ['Esta sesión no tiene memoria vigente', 'El filtro se aplica a todas las notas del proyecto antes de paginar.'],
      { project, id, loading: 'Cargando memoria de la sesión…' }), 'button secondary'),
    button('Ver entregas', () => showPages(options, `Entregas de «${name}»`, 'activity-log', row => deliveryCard(row, options.openMemory, options.projects), ['Sin entregas de esta sesión', 'El servidor no conserva entregas con este identificador.'],
      { project, id, loading: 'Cargando entregas de la sesión…' }), 'button secondary'));
  return card;

  function showPages({ failure }: SessionsPanel, title: string, endpoint: 'notes' | 'activity-log', cardOf: (row: Row) => HTMLElement, nothing: [string, string], session: { project: string; id: string; loading: string }): void {
    const { body, dialog: d } = dialog(title); const abort = new AbortController(); d.addEventListener('close', () => abort.abort(), { once: true });
    let cursor: string | undefined; let loaded: Row[] = []; let busy = false;
    const retrieve = async () => { if (busy) return; busy = true;
      if (!loaded.length) body.replaceChildren(el('p', 'loading', session.loading));
      try {
        const params = new URLSearchParams({ project_id: session.project, session_id: session.id, limit: '50', order: 'recent' }); if (cursor) params.set('cursor', cursor);
        const response = await api.request<{ items: Row[]; has_more?: boolean; next_cursor?: string }>(`/v1/${endpoint}?${params}`, 'GET', undefined, abort.signal);
        if (abort.signal.aborted) return;
        if (response.has_more && !response.next_cursor) throw new MemoryApiError(502, 'invalid_page');
        loaded = mergePages(loaded, rows(response), endpoint); cursor = response.has_more ? response.next_cursor : undefined; body.replaceChildren();
        if (!loaded.length) empty(body, ...nothing);
        else for (const item of loaded) body.append(cardOf({ ...item, project_id: item.project_id ?? session.project }));
        if (response.has_more) body.append(button('Cargar más de esta sesión', () => void retrieve(), 'button secondary'));
      } catch (e) { if (!abort.signal.aborted) { if (!loaded.length) failure(body, e, retrieve); else { body.append(el('p', 'callout', formatError(e)), button('Reintentar página de sesión', () => void retrieve(), 'button secondary')); } } }
      finally { busy = false; }
    };
    void retrieve();
  }
}

async function showSummary({ api, failure }: SessionsPanel, project: string, id: string, name: string): Promise<void> {
  const { body, dialog: d } = dialog(`Resumen de «${name}»`); const abort = new AbortController(); d.addEventListener('close', () => abort.abort(), { once: true });
  const section = (title: string, items: string[], nothing: string) => {
    body.append(el('h3', '', title)); if (!items.length) { body.append(el('p', 'muted', nothing)); return; }
    const ul = el('ul', 'evidence'); for (const item of items) ul.append(el('li', '', item)); body.append(ul);
  };
  const retrieve = async () => {
    body.replaceChildren(el('p', 'loading', 'Preparando el resumen…'));
    try {
      const summary = await api.request<SessionSummary>(`/v1/sessions/${encodeURIComponent(id)}/summary?${new URLSearchParams({ project_id: project })}`, 'GET', undefined, abort.signal);
      if (abort.signal.aborted) return;
      if (!summary.memories || !Array.isArray(summary.tools) || !Array.isArray(summary.touched) || !Array.isArray(summary.documents)) throw new MemoryApiError(502, 'invalid_response');
      body.replaceChildren(el('p', '', `${summary.memories.total} memorias guardadas · ${summary.technical_events} registros técnicos sin conocimiento.`));
      section('Tareas e iniciativas', summary.touched.map(t => `${touchedNames[t.kind] ?? t.kind}: ${t.name} · ${t.memories} memorias`), 'Ninguna memoria nombra una tarea.');
      section('Herramientas', summary.tools.map(t => `${t.tool}: ${t.uses} usos${t.failures ? ` · ${t.failures} con error` : ''}`), 'Sin usos registrados.');
      section('Documentos citados', summary.documents.map(t => `${t.title} · versión ${t.version}`), 'Ninguna memoria cita un documento.');
      if (summary.truncated) body.append(el('p', 'callout', 'La sesión es larga: el resumen cuenta solo una parte.'));
    } catch (e) { if (!abort.signal.aborted) failure(body, e, retrieve); }
  };
  await retrieve();
}
