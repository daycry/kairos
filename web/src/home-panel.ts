import { button, el, field, panel, submitButton } from './portal-ui.ts';
import type { View } from './portal-routes.ts';

/** The first view: a question and the ways on. What needs attention and what is new come with T-89 and go above the links. */
export function mountHome({ target, search, go }: { target: HTMLElement; search: (question: string) => void; go: (view: View, tab?: string) => void }): void {
  const form = el('form', 'search-panel panel'); const line = el('div', 'search-line');
  const question = field(line, '¿Qué necesitas saber?', { name: 'home-query', type: 'search', max: 4000, required: true, hint: 'Busca una decisión, un problema ya resuelto o un documento.' });
  line.append(submitButton(form, 'Buscar')); form.append(line);
  form.addEventListener('submit', event => { event.preventDefault(); if (question.value.trim()) search(question.value); });
  const next = panel('Sigue donde lo dejaste'); const actions = el('div', 'card-actions');
  for (const [label, view, tab] of [['Preparar contexto', 'search', 'context'], ['Revisar el trabajo', 'work'], ['Ver las sesiones', 'sessions'], ['Conectar un agente', 'project', 'connect']] as [string, View, string?][]) {
    actions.append(button(label, () => go(view, tab), 'button secondary'));
  }
  next.append(actions); target.append(form, next);
}
