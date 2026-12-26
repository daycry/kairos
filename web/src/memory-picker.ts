import type { MemoryApi } from './memory-api.ts';
import type { Hit, SearchInput, SearchResult } from './memory-types.ts';
import { badge, button, el, field, formatError, givenNow, isolated, rows } from './portal-ui.ts';

export interface MemoryPicker {
  api: MemoryApi; signal: AbortSignal; label: string; hint: string;
  /** The memory that is already chosen, and its title if it is known. */
  value: string; title?: string;
  /** The project where it looks, as the form says it now. */
  project: () => string;
  may: (projectId: string, permission: 'read' | 'validate') => boolean;
  /** A memory does not replace itself. */
  except?: string;
}

/** Chooses a memory of the project by looking for it. `input` keeps its identifier as one more field of the form: whoever writes in it calls `draw`. */
export function memoryPicker(parent: HTMLElement, options: MemoryPicker): { input: HTMLInputElement; draw: () => void; titleOf: (id: string) => string } {
  const { api, signal } = options; const titles = new Map<string, string>(); if (options.value && options.title) titles.set(options.value, options.title);
  const box = el('div', 'memory-picker'); const input = el('input'); input.type = 'hidden'; input.name = 'supersedes'; input.value = options.value; givenNow(input);
  const line = el('div', 'search-line'); const query = field(line, options.label, { name: 'supersedes-search', type: 'search', max: 4000, hint: options.hint });
  const go = button('Buscar memoria', () => void look(), 'button secondary'); line.append(go);
  const chosen = el('p', 'callout'); const found = el('ul', 'home-list'); const status = el('p', 'form-status'); status.setAttribute('role', 'status');
  box.append(input, line, chosen, found, status); parent.append(box);
  let asked: AbortController | undefined; signal.addEventListener('abort', () => asked?.abort(), { once: true });
  const titleOf = (id: string) => titles.get(id) ?? id;

  function choose(id: string): void { input.value = id; input.dispatchEvent(new Event('input')); }
  function draw(): void {
    asked?.abort(); found.replaceChildren(); status.textContent = ''; line.hidden = !!input.value; chosen.hidden = !input.value; chosen.replaceChildren();
    const readable = options.may(options.project(), 'read'); query.disabled = go.disabled = !readable;
    if (input.value) chosen.append(el('span', '', 'Corrige «'), isolated(titleOf(input.value)), el('span', '', '». '), button('Quitar', () => { choose(''); query.focus(); }, 'button quiet'));
    else if (!readable) status.textContent = 'Para elegir otra memoria necesitas permiso de lectura en este proyecto.';
  }
  async function look(): Promise<void> {
    const words = query.value.trim(); if (!words) { status.textContent = 'Escribe algo de la memoria que buscas.'; query.focus(); return; }
    asked?.abort(); asked = new AbortController(); const reading = asked.signal; found.replaceChildren(); status.textContent = 'Buscando…';
    const project = options.project(); const question: SearchInput = { project_ids: [project], q: words, layers: ['episodic'], categories: [], tags: [], limit: 10 };
    try {
      const answer = await api.request<SearchResult>('/v1/search', 'POST', question, reading); if (reading.aborted) return;
      const hits = (rows(answer as never) as unknown as Hit[]).filter(hit => hit.layer === 'episodic' && !hit.superseded && hit.item_id !== options.except);
      status.textContent = hits.length ? 'Elige la memoria que se corrige.' : 'No hay memorias con esas palabras.';
      for (const hit of hits) {
        const row = el('li', 'home-entry'); const pick = button(hit.title || 'Memoria sin título', () => { titles.set(hit.item_id, hit.title); choose(hit.item_id); chosen.querySelector('button')?.focus(); }, 'title-button');
        row.append(pick, badge(hit.validation_status)); found.append(row);
        // The server asks for it to replace what somebody validated.
        if (hit.validation_status === 'validated' && !options.may(project, 'validate')) { pick.disabled = true; row.append(el('span', 'hint', 'Para sustituirla necesitas permiso para validar.')); }
      }
    } catch (error) { if (!reading.aborted) status.textContent = formatError(error); }
  }
  // The form of the memory is around: Enter here looks, and does not save.
  query.addEventListener('keydown', event => { if ((event as KeyboardEvent).key === 'Enter') { event.preventDefault(); void look(); } });
  input.addEventListener('input', draw); draw(); return { input, draw, titleOf };
}
