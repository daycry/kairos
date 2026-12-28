import type { MemoryApi } from './memory-api.ts';
import type { Overview, Project } from './memory-types.ts';
import { button, check, el } from './portal-ui.ts';

/** What the server takes in one search, one context or one Map. */
export const MOST_PROJECTS = 20;
/** How far back the activity of a project counts, and how long a question waits for it. */
const RECENT_DAYS = 90; const PATIENCE = 1500;
/** Which projects are looked at when there are more than fit. It lives as long as the page: another account, or a reload, starts again. */
export interface Scope {
  /** The projects to ask for, in the order of the list. With 20 or fewer, all of them. */
  ids: () => string[];
  /** Wait for it before the first question: until then nobody knows which projects are the ones to look at. Nothing, if there is nothing to wait for. */
  ready: () => Promise<void> | undefined;
  /** The list to choose from, or nothing if all of them fit. `changed`: the choice is another one. */
  draw: (parent: HTMLElement, signal: AbortSignal, changed: () => void) => void;
}

export function projectScope(api: MemoryApi, projects: () => Project[]): Scope {
  let chosen: Set<string> | undefined; let touched = false; let reading: Promise<void> | undefined; let repaint: (() => void) | undefined;
  const fits = () => projects().length <= MOST_PROJECTS;
  const first = () => new Set(projects().slice(0, MOST_PROJECTS).map(project => project.id));
  /** Somebody who lost a project no longer asks for it. Without any left, the first ones. */
  const ids = () => {
    if (fits()) return projects().map(project => project.id);
    const kept = projects().filter(project => (chosen ?? first()).has(project.id)).map(project => project.id);
    return kept.length || touched ? kept : [...first()];
  };
  /** The ones with the newest activity. Once something was asked with others, or the person chose, a late answer changes nothing: the page would say what it did not look at. */
  const recent = () => reading ??= api.request<Overview>(`/v1/overview?${new URLSearchParams({ since: new Date(Date.now() - RECENT_DAYS * 86_400_000).toISOString() })}`).then(({ projects: known }) => {
    if (chosen) return;
    const last = new Map(known.map(project => [project.project_id, Math.max(0, ...project.activity.agents.map(agent => Date.parse(agent.last_at)))]));
    const order = projects().map((project, place) => ({ id: project.id, at: last.get(project.id) ?? 0, place })).sort((a, b) => b.at - a.at || a.place - b.place);
    chosen = new Set(order.slice(0, MOST_PROJECTS).map(project => project.id)); repaint?.();
  }).catch(() => { reading = undefined; });  // the next page asks again

  const ready = () => fits() || chosen ? undefined : Promise.race([recent(), new Promise<void>(resolve => setTimeout(resolve, PATIENCE))]).then(() => { chosen ??= first(); repaint?.(); });

  return { ids, ready, draw(parent, signal, changed) {
    if (fits()) return;
    const box = el('details', 'advanced-filters project-scope'); const said = el('summary'); const list = el('fieldset', 'project-choices'); const legend = el('legend', 'hint', `Elige hasta ${MOST_PROJECTS} proyectos.`);
    const status = el('p', 'form-status'); status.setAttribute('role', 'status'); const boxes = new Map<string, HTMLInputElement>();
    const show = () => { const now = new Set(ids()); said.textContent = `Buscas en ${now.size} de ${projects().length} proyectos`; for (const [id, input] of boxes) { input.checked = now.has(id); input.disabled = !input.checked && now.size >= MOST_PROJECTS; } };
    const choose = (next: Set<string>) => { chosen = next; touched = true; show(); status.textContent = next.size >= MOST_PROJECTS ? `Ya hay ${MOST_PROJECTS}, el máximo. Quita alguno para añadir otro.` : next.size ? '' : 'Elige al menos un proyecto.'; changed(); };
    list.append(legend);
    for (const project of projects()) {
      const input = check(list, project.title); boxes.set(project.id, input);
      input.addEventListener('change', () => { const next = new Set(ids()); if (input.checked) next.add(project.id); else next.delete(project.id); choose(next); });
    }
    box.append(said, list, button('Quitar todos', () => { choose(new Set()); boxes.values().next().value?.focus(); }, 'button quiet'), status); parent.append(box); show();
    repaint = () => { if (!signal.aborted) show(); }; if (!chosen) void recent();
  } };
}
