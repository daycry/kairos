import { mountList, type ListPanel } from './list-panel.ts';
import type { Hit, Row } from './memory-types.ts';
import { badge, button, el, isolated, text } from './portal-ui.ts';

export interface MemoryPanel extends Pick<ListPanel, 'target' | 'api' | 'signal' | 'projects' | 'category' | 'announce'> {
  /** The validation the address asks for; any other value is no filter. */
  filter: string; filtered: (value: string) => void;
  memoryCard: (row: Row) => HTMLElement; openDocument: (hit: Hit) => void;
}
const validations: [string, string][] = [['', 'Todas'], ['unverified', 'Sin validar'], ['observed', 'Observadas'], ['validated', 'Validadas']];

/** Memoria: the memories, the rules and the documents of the projects in view. */
export function mountMemory(options: MemoryPanel, tab: 'memories' | 'rules' | 'documents'): (manual?: boolean) => Promise<boolean> {
  if (tab === 'documents') return mountList({ ...options, endpoint: 'documents', card: row => documentCard(options, row), filterLabel: 'Filtrar por título o fuente', searched: row => [text(row.title), text((row.source as Row | null)?.uri), text(row.category)],
    nothing: ['Todavía no hay documentos', 'Publica una guía o una especificación validada para que tus agentes la encuentren.'] });
  const rules = tab === 'rules'; const value = validations.some(([id]) => id === options.filter) ? options.filter : '';
  return mountList({ ...options, endpoint: rules ? 'rules' : 'notes', card: options.memoryCard,
    state: { name: 'validation', label: 'Validación', param: 'validation_status', value, choices: validations, changed: options.filtered,
      nothing: chosen => chosen === 'unverified' ? ['Nada sin validar', 'No queda nada por revisar aquí.'] : ['Nada con esa validación', 'Elige otra para ver el resto.'] },
    nothing: rules ? ['Todavía no hay reglas', 'Guarda una guía del proyecto con su evidencia. Sin validar sigue siendo una propuesta.']
      : ['Todavía no hay memoria aquí', 'La captura se activa por proyecto. Lo que aprendan tus agentes aparecerá aquí.'] });
}

function documentCard({ projects, openDocument }: MemoryPanel, row: Row): HTMLElement {
  const project = text(row.project_id); const id = text(row.document_id); const version = Number(row.version); const title = text(row.title, 'Documento sin título');
  const card = el('article', 'result-card memory-row'); const meta = el('div', 'card-meta');
  meta.append(badge('documental'), isolated(projects.find(p => p.id === project)?.title ?? project), el('span', '', `Versión ${version}`)); meta.firstElementChild!.textContent = 'Documento';
  if (row.category) { const label = el('span', 'category-label'); label.append(isolated(text(row.category))); meta.append(label); }
  const heading = el('h3'); heading.append(button(title, () => openDocument({ ref: `documental:${project}:${id}:${version}`, item_id: id, project_id: project, layer: 'documental', title, excerpt: '', version, validation_status: 'validated', source: row.source as Hit['source'] }), 'title-button'));
  card.append(meta, heading); const uri = text((row.source as Row | null)?.uri);
  if (uri) { const from = el('p', 'hint'); from.append(el('span', '', 'Fuente: '), isolated(uri)); card.append(from); }
  return card;
}
