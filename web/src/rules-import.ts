import { EventSubmission, MemoryApiError, createEvent, type MemoryApi } from './memory-api.ts';
import type { Project, Row } from './memory-types.ts';
import { button, check, el, field, formatError, isolated, panelDialog, payload, put, rows, submitButton, text } from './portal-ui.ts';

export interface ImportedRule { title: string; content: string }
const MAX_BYTES = 262_144; const MAX_RULES = 100; const SAVED_PAGES = 5;

/** The words of a line of Markdown, for a title: its first sentence, short. */
function titleOf(content: string): string {
  const line = content.split('\n').find(part => part.trim())!.replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1').replace(/[*`]|__/g, '').trim();
  const first = /^.+?[.!?](?=\s)/.exec(line)?.[0] ?? line;
  return first.length > 120 ? `${first.slice(0, 120).replace(/\s+\S*$/, '')}…` : first;
}

/** The rules of a Markdown: each point of a list is one, with the heading it is under, and so is each stretch of text outside a list. Nothing it says is left out. */
export function parseRules(source: string): ImportedRule[] {
  const lines = source.replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n').replace(/<!--[^]*?-->/g, '').split('\n');
  const front = lines[0] === '---' ? lines.indexOf('---', 1) : -1; if (front > 0) lines.splice(0, front + 1);
  const found: ImportedRule[] = []; let heading = ''; let headed = false; let fence = '';
  let block: { indent: number; lines: string[] } | undefined; // `indent`: of the text of a point; 0 outside a list
  const end = () => {
    const content = block?.lines.join('\n').trim() ?? ''; const point = !!block?.indent; block = undefined;
    if (!content) return;
    if (point) found.push({ title: titleOf(content), content: heading ? `${heading}\n\n${content}` : content });
    else { found.push({ title: heading && !headed ? heading : titleOf(content), content }); headed = true; }
  };
  for (const line of lines) {
    const inside = block?.indent ? line.replace(new RegExp(`^ {1,${block.indent}}`), '') : line;
    const mark = /^\s*(`{3,}|~{3,})/.exec(line)?.[1];
    if (fence || mark) {
      (block ??= { indent: 0, lines: [] }).lines.push(inside);
      if (!fence) fence = mark!; else if (mark?.startsWith(fence) && line.trim() === mark) fence = '';
      continue;
    }
    const title = /^ {0,3}#{1,6}\s+(.*?)(?:\s+#+)?\s*$/.exec(line); const rule = /^ {0,3}([-*_])(?: *\1){2,} *$/.test(line);
    if (title || rule) { end(); if (title) { heading = titleOf(title[1] || ' ') ; headed = false; } continue; }
    const point = /^( ?(?:[-*+]|\d{1,9}[.)])\s+)(?:\[[ xX]\]\s+)?(.*)$/.exec(line);
    if (point) { end(); block = { indent: point[1].length, lines: [point[2]] }; continue; }
    if (block?.indent && line.trim() && !/^\s/.test(line) && !block.lines.at(-1)!.trim()) end(); // a paragraph after the list
    (block ??= { indent: 0, lines: [] }).lines.push(inside);
  }
  end(); return found;
}

/** Choose a file or paste, look at what comes out, and only then save. */
export function importRules({ api, signal, projects, projectId, author, changed }: {
  api: MemoryApi; signal: AbortSignal;
  /** The ones where this person writes and that keep something. */
  projects: Project[]; projectId: string; author: string; changed: () => void;
}): void {
  const { dialog: d, body, status } = panelDialog(signal, 'Importar reglas', 'De un Markdown como CLAUDE.md o AGENTS.md. Las ves antes de guardar nada.');
  let busy = false; d.addEventListener('cancel', event => { if (busy) event.preventDefault(); });
  const form = el('form'); const chosen = field(form, 'Proyecto', { name: 'project', value: projects.some(p => p.id === projectId) ? projectId : projects[0].id, choices: projects.map(p => [p.id, p.title]) });
  const file = field(form, 'Fichero', { name: 'file', type: 'file' }) as HTMLInputElement; file.accept = '.md,.markdown,.txt,text/markdown,text/plain'; let origin = '';
  const source = field(form, 'O pega aquí el texto', { name: 'markdown', multiline: true }) as HTMLTextAreaElement;
  source.addEventListener('input', () => { origin = ''; });
  file.addEventListener('change', async () => {
    const [picked] = file.files ?? []; if (!picked) return;
    if (picked.size > MAX_BYTES) { status.textContent = 'El fichero es demasiado grande: hasta 256 KiB.'; return; }
    try { source.value = await picked.text(); origin = picked.name; status.textContent = ''; } catch { status.textContent = 'No se pudo leer el fichero.'; }
  });
  form.append(el('p', 'hint', 'Cada punto de una lista es una regla. Un apartado sin lista es una sola.')); const see = submitButton(form, 'Ver las reglas');
  form.addEventListener('submit', async event => {
    event.preventDefault(); if (see.disabled) return;
    const found = source.value.length > MAX_BYTES ? [] : parseRules(source.value);
    if (!found.length) { status.textContent = source.value.length > MAX_BYTES ? 'El texto es demasiado grande: hasta 256 KiB.' : 'No hay ninguna regla en este texto.'; return; }
    if (found.length > MAX_RULES) { status.textContent = `Salen ${found.length} reglas y se importan hasta ${MAX_RULES} de una vez. Divide el texto.`; return; }
    see.disabled = true; status.textContent = 'Comprobando las que ya tienes…';
    try { const known = await savedRules(chosen.value); if (!d.open) return; status.textContent = ''; preview(found, known, projects.find(p => p.id === chosen.value)!); }
    catch (error) { status.textContent = formatError(error); } finally { see.disabled = false; }
  });
  body.append(form);

  /** What the rules of the project say, to not save one twice. */
  async function savedRules(project: string): Promise<Set<string>> {
    const said = new Set<string>(); let cursor = '';
    for (let page = 0; page < SAVED_PAGES; page++) {
      const query = new URLSearchParams({ project_id: project, limit: '100' }); if (cursor) query.set('cursor', cursor);
      const answer = await api.request<{ items: Row[]; next_cursor?: string | null }>(`/v1/rules?${query}`, 'GET', undefined, signal);
      for (const row of rows(answer)) said.add(same(text(payload(row).content)));
      if (!(cursor = answer.next_cursor ?? '')) break;
    }
    return said;
  }

  function preview(found: ImportedRule[], known: Set<string>, project: Project): void {
    const session = `importacion-${crypto.randomUUID()}`; const from = origin;
    const intro = el('p'); put(intro, [`${count(found.length)} para «`, isolated(project.title), '». Se guardan sin validar: revísalas después en Memoria.']);
    const list = el('div', 'import-rules');
    const items = found.map(rule => {
      const box = el('article', 'import-rule'); const saved = known.has(same(rule.content)); const wanted = check(box, [isolated(rule.title)], !saved); wanted.disabled = saved;
      const said = el('p', 'hint', saved ? 'Ya está guardada.' : ''); if (rule.content !== rule.title) box.append(el('pre', 'prose', rule.content)); box.append(said); list.append(box);
      wanted.addEventListener('change', label); return { rule, wanted, said, submission: new EventSubmission(), done: saved, refused: false };
    });
    const pending = () => items.filter(item => item.wanted.checked && !item.done && !item.refused); let stored = 0;
    const save = button('', () => void send(), 'button primary'); const back = button('Volver al texto', () => { status.textContent = ''; body.replaceChildren(form); source.focus(); }, 'button secondary');
    const actions = el('div', 'card-actions'); actions.append(save, back); body.replaceChildren(intro, list, actions); label(); d.querySelector('h2')?.focus();

    function label(): void { const left = pending().length; save.textContent = stored ? `Guardar las ${left} que faltan` : `Guardar ${count(left)}`; save.disabled = !left; }
    async function send(): Promise<void> {
      if (busy) return; busy = true; save.disabled = back.disabled = true; for (const item of items) item.wanted.disabled = true; let stopped: unknown;
      for (const item of pending()) {
        status.textContent = `Guardando… quedan ${pending().length}.`;
        try {
          const receipt = await item.submission.submit(api, () => createEvent({ projectId: project.id, sessionId: session, agentId: author, type: 'note',
            payload: { ...item.rule, tags: ['kairos:rule'], validation_status: 'unverified', ...(from ? { source: { uri: from } } : {}) } }));
          item.done = true; stored++; item.said.textContent = receipt.redacted ? 'Guardada, con datos privados ocultos.' : 'Guardada.';
        } catch (error) {
          if (!(error instanceof MemoryApiError && [400, 413, 422].includes(error.status))) { stopped = error; break; }
          item.refused = true; item.said.textContent = `No se ha guardado. ${formatError(error)}`; // this one only: the next may be right
        }
      }
      busy = false; if (stored) changed();
      const refused = items.filter(item => item.refused).length; const left = pending().length;
      if (stopped) { status.textContent = `${stored} ${stored === 1 ? 'guardada' : 'guardadas'}. Quedan ${left}. ${formatError(stopped)}`; label(); save.focus(); return; }
      status.textContent = `${count(stored)} ${stored === 1 ? 'guardada' : 'guardadas'}, sin validar.${refused ? ` ${refused} sin guardar: mira el motivo en cada una.` : ''}`;
      actions.replaceChildren(button('Terminar', () => d.close(), 'button primary')); actions.querySelector('button')?.focus();
    }
  }
}
const same = (content: string) => content.replace(/\s+/g, ' ').trim();
const count = (n: number) => `${n} ${n === 1 ? 'regla' : 'reglas'}`;
