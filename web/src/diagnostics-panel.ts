import { MemoryApiError, type MemoryApi } from './memory-api.ts';
import { mountGenerationPanel } from './generation-panel.ts';
import { mountList } from './list-panel.ts';
import type { Project, QueueHealth, Row, ScheduledCheck } from './memory-types.ts';
import { headRow, subjectOf, subjectWords, technical, type OpenMemory } from './row-subject.ts';
import { badge, button, date, el, empty, formatError, isolated, list, panel, paragraph, payload, statusName, text } from './portal-ui.ts';
import { destinationName, errorCause, eventName, operationName } from './server-names.ts';
import { deliveryCard } from './sessions-panel.ts';

export interface DiagnosticsPanel {
  target: HTMLElement; api: MemoryApi; signal: AbortSignal; projects: Project[]; category: string;
  announce: (message: string) => void; filter: string; filtered: (value: string) => void; may: (projectId: string, permission: 'write') => boolean; openMemory: OpenMemory;
}
const jobStates = ['failed', 'unknown', 'pending', 'running', 'succeeded'];
/** The failures that trying again may fix: the ones Inicio counts. «Fallido» also shows the ones nothing fixes, as a version that was replaced. */
const jobChoices: [string, string][] = [['retryable', 'Fallidos por reintentar'], ...jobStates.map((state): [string, string] => [state, statusName(state)])];

/** The lists of Diagnóstico. «Usuarios» is in access-panel.ts and «Salud» below. */
export function mountDiagnostics(options: DiagnosticsPanel, tab: 'operations' | 'deliveries' | 'events'): (manual?: boolean) => Promise<boolean> {
  if (tab === 'deliveries') return mountList({ ...options, endpoint: 'activity-log', card: row => deliveryCard(row, options.openMemory, options.projects), searched: loggedAs, nothing: ['Sin entregas registradas', 'Cada envío de un agente dejará aquí su registro.'] });
  if (tab === 'events') return mountList({ ...options, endpoint: 'history', card: row => eventCard(options, row), searched: loggedAs, nothing: ['Sin eventos registrados', 'Cada cambio de una memoria dejará aquí su registro.'] });
  return mountList({ ...options, endpoint: 'jobs', card: (row, refresh) => jobCard(options, row, refresh), nothing: ['Sin operaciones registradas', 'Los trabajos aparecerán al recibir memoria o publicar documentos.'],
    state: { name: 'job-state', label: 'Estado de las operaciones', param: 'state', asks: { retryable: { retryable: 'true' } }, value: jobChoices.some(([state]) => state === options.filter) ? options.filter : '', changed: options.filtered,
      nothing: () => ['Ninguna operación en ese estado', 'Elige otro estado para ver las demás.'], choices: [['', 'Todos los estados'], ...jobChoices] },
    searched: row => [...subjectWords(row), jobState(row), statusName(jobState(row)), destinationName(text(row.destination)), operationName(text(row.operation)), errorCause(text(row.error_code ?? row.last_error_code)), ...[row.destination ?? row.backend ?? row.target, row.kind ?? row.type ?? row.operation, row.id ?? row.job_id, row.item_id, row.project_id,
      row.error_code ?? row.last_error_code, row.version, row.attempts].map(value => text(value))] });
}

/** The text filter looks at the whole row, folded parts included, and at the name that is seen. */
const loggedAs = (row: Row): string[] => [JSON.stringify(row), eventName(text(payload(row).event_type ?? payload(row).type)), ...subjectWords(row)];
/** What is said on opening the text of an event that is not what the memory says today. Of an erased one there is no text to speak of: the notice of the erasure is all it holds. */
function textOfThen(row: Row): string {
  const subject = subjectOf(row); if (!subject || payload(row).erased) return '';
  if (subject.state === 'removed') return 'La memoria está retirada: este es el texto que llegó entonces.';
  return subject.older ? 'Este es el texto que llegó entonces, no el de hoy.' : '';
}
function jobState(row: Row): string { return text(row.state ?? row.status, 'unknown'); }
function jobCard({ api, announce, may, projects, openMemory }: DiagnosticsPanel, row: Row, refresh: () => void): HTMLElement {
  const card = el('article', 'result-card job-card'); const status = jobState(row); const header = el('div', 'card-meta'); header.append(badge(status), el('span', '', `Destino: ${destinationName(text(row.destination ?? row.backend ?? row.target, 'No indicado'))}`));
  const project = text(row.project_id); const job = text(row.id ?? row.job_id); const operation = operationName(text(row.kind ?? row.type ?? row.operation, 'Proyección de memoria'));
  card.append(header); headRow(card, row, `${project}:${job}`, operation, openMemory);
  if (subjectOf(row)) card.append(el('p', 'hint', `Operación: ${operation}`));
  card.append(paragraph('hint', ['Proyecto: ', isolated(projects.find(p => p.id === project)?.title ?? project), ` · Versión: ${text(row.version, '—')} · Intentos: ${text(row.attempts, '0')}`]));
  if (row.error_code || row.last_error_code) card.append(el('p', 'job-error', `Error: ${errorCause(text(row.error_code ?? row.last_error_code))}`));
  if (status === 'unknown') card.append(el('p', 'callout', 'El destino puede haber recibido el contenido. La conciliación comprueba el resultado antes de volver a enviarlo.'));
  if (may(text(row.project_id), 'write') && ['failed', 'unknown', 'pending'].includes(status)) {
    const feedback = el('p', 'form-status'); feedback.setAttribute('role', 'status');
    const retry = button(status === 'unknown' ? 'Conciliar resultado' : 'Reintentar', async () => { retry.disabled = true; feedback.textContent = '';
      try { await api.request(`/v1/jobs/${encodeURIComponent(job)}/retry`, 'POST'); announce('Operación solicitada. Comprueba su nuevo estado.'); refresh(); }
      catch (e) { feedback.textContent = formatError(e); retry.disabled = false; if (document.activeElement === document.body) retry.focus(); } // unless the person went elsewhere meanwhile
    }, 'button secondary'); card.append(retry, feedback);
  }
  technical(card, [['Operación', job], [subjectOf(row)?.type === 'document' ? 'Documento' : 'Elemento', text(row.item_id)], ['Proyecto', project]]);
  return card;
}

/** A step of the log. Its content is closed: this is not another list of memories. */
function eventCard({ projects, openMemory }: DiagnosticsPanel, raw: Row): HTMLElement {
  const row = payload(raw); const card = el('article', 'result-card timeline-card'); const meta = el('div', 'card-meta');
  const project = text(row.project_id); const event = text(row.event_id ?? row.id);
  meta.append(isolated(projects.find(p => p.id === project)?.title ?? project), badge(text(row.event_type ?? row.type, 'event'), '', eventName), el('span', '', date(row.occurred_at ?? row.created_at)));
  card.append(meta); headRow(card, raw, `${project}:${event}`, `Evento ${event}`, openMemory);
  card.append(paragraph('hint', [`Versión: ${text(row.version, 'no disponible')}`, ...row.agent_id ? [' · Agente: ', isolated(text(row.agent_id))] : []]));
  const detail = el('details', 'event-detail'); const then = textOfThen(raw); detail.append(el('summary', '', 'Ver contenido'));
  if (then) detail.append(el('p', 'callout', then));
  detail.append(el('h4', '', text(row.title, 'Sin título')), el('pre', 'prose', text(row.content, 'Sin contenido.')));
  for (const [key, label] of [['problem', 'Problema'], ['correction', 'Corrección'], ['supersedes', 'Sustituye a']] as const) if (row[key]) detail.append(el('p', '', `${label}: ${text(row[key])}`));
  const evidence = list(row.evidence); if (evidence.length) detail.append(el('p', 'hint', `Evidencia: ${evidence.join(' · ')}`));
  card.append(detail); technical(card, [['Evento', event], ['Elemento', text(row.item_id)], ['Sesión', text(row.session_id)], ['Proyecto', project]]);
  return card;
}

const unscheduled = { backup: 'Esta instalación no hace copias programadas. Las que se hacen a mano no aparecen aquí.', probe: 'Esta instalación no tiene la sonda en marcha.' };
/** What is said of a copy or of the probe (T-16): the state in a sentence, and the dates that explain it. */
function checkSentences(check: ScheduledCheck, kind: 'backup' | 'probe'): string[] {
  const good = check.last_success_at ? `La última que terminó bien es del ${date(check.last_success_at)}.` : 'Ninguna ha terminado bien.';
  switch (check.state) {
    case 'not_scheduled': return [unscheduled[kind]];
    case 'waiting': return ['Está programada y todavía no ha terminado la primera.'];
    case 'ok': return [`Terminó bien: ${date(check.last_run_at)}.`];
    case 'failed': return [`Falló: ${date(check.last_run_at)}${check.code ? ` (${check.code})` : ''}.`, good];
    case 'late': return [`Va con retraso: ${check.last_run_at ? `la última terminó el ${date(check.last_run_at)}` : 'no ha terminado ninguna'} y ya debería haber otra. Comprueba que el servicio está en marcha.`, good];
    case 'unknown': return ['No se pudo leer cómo terminó.'];
    default: return [`Estado: ${check.state}.`];
  }
}

/** The queue of jobs and its workers (A9), the last copy and the last probe (T-16), and below them the text generation of the instance. */
export function mountHealth({ target, api, signal }: Pick<DiagnosticsPanel, 'target' | 'api' | 'signal'>): void {
  const box = panel('Cola de trabajos', 'Lo que espera, lo que ha fallado y quién lo está haciendo ahora.'); const area = el('div'); area.setAttribute('aria-live', 'polite');
  let generation = 0;
  const read = async () => {
    const current = ++generation; area.replaceChildren(el('p', 'loading', 'Comprobando la cola…'));
    try {
      const queue = await api.request<QueueHealth>('/v1/queue', 'GET', undefined, signal);
      if (signal.aborted || current !== generation) return;
      if (![queue.depth, queue.failed, queue.workers].every(Array.isArray)) throw new MemoryApiError(502, 'invalid_response');
      area.replaceChildren(el('p', 'hint', 'Comprobado: ' + date(queue.generated_at)));
      if (queue.oldest_pending_at) area.append(el('p', '', 'El trabajo pendiente más antiguo espera desde ' + date(queue.oldest_pending_at) + '.'));
      section('Trabajos por estado', queue.depth.map(row => `${statusName(row.state)} · ${destinationName(row.destination)}: ${row.count}`), 'La cola está vacía.');
      section('Fallos', queue.failed.map(row => `${destinationName(row.destination)} · ${row.error_code ? errorCause(row.error_code) : 'sin código'}: ${row.count}`), 'Sin fallos pendientes.');
      section('Procesos con trabajo', queue.workers.map(row => `${row.worker_id ?? 'Sin identificar'}: ${row.running} en curso${row.lease_expired ? ' · plazo vencido' : row.lease_until ? ` · hasta ${date(row.lease_until)}` : ''}`), 'Ningún proceso tiene trabajo ahora.');
      if (!queue.idle_workers_visible) area.append(el('p', 'hint', 'Un proceso sin trabajo no aparece en la lista: que falte no significa que esté parado.'));
      if (queue.checks) {
        area.append(el('h2', '', 'Copias y sonda'));
        for (const [kind, title] of [['backup', 'Última copia programada'], ['probe', 'Última sonda de ida y vuelta']] as const) area.append(el('h3', '', title), ...checkSentences(queue.checks[kind], kind).map(said => el('p', '', said)));
      }
    } catch (error) { if (!signal.aborted && current === generation) { area.replaceChildren(); empty(area, 'No se pudo comprobar la cola', formatError(error)); } }
  };
  function section(title: string, items: string[], nothing: string): void {
    area.append(el('h3', '', title)); if (!items.length) { area.append(el('p', 'muted', nothing)); return; }
    const ul = el('ul', 'evidence'); for (const item of items) ul.append(el('li', '', item)); area.append(ul);
  }
  box.append(button('Comprobar ahora', () => void read(), 'button secondary'), area);
  target.append(box); mountGenerationPanel({ target, api, signal }); void read();
}
