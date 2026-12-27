// «Papelera» (T-13 of memory-learning, design.md 4.10): what was withdrawn from a project, and how to bring it back.
import { MemoryApiError, unanswered, type MemoryApi } from './memory-api.ts';
import type { MemoryRef } from './memory-card.ts';
import { trashIn, type Capabilities, type Project, type TrashItem, type TrashPage, type TrashRestored } from './memory-types.ts';
import { badge, button, check, date, el, empty, formatError, isolated, projectChoice, put } from './portal-ui.ts';
import { about, mountRows, toldBox, untitled, type Entry, type Message } from './row-list.ts';

export interface TrashPanel {
  target: HTMLElement; api: MemoryApi; signal: AbortSignal; projects: Project[]; category: string; capabilities: Capabilities;
  announce: (message: (string | HTMLElement)[]) => void; openMemory: (memory: MemoryRef) => void;
}
type Refresh = () => Promise<boolean>;
/** `busy`: its recovery is on its way. */
interface Row extends Entry { version: number; busy: (on: boolean) => void }

const nothing: Refresh = async () => true;

const kinds: [string, string][] = [
  ['Archivar', 'para lo que ya no hace falta. Deja de salir en las búsquedas, el contexto y las listas, y quien puede validar la desarchiva en «Revisión».'],
  ['Retirar', 'para lo que no debe usarse. Deja de salir en las listas y en las búsquedas y viene aquí, donde quien puede escribir la recupera.'],
  ['Borrar para siempre', 'quita el texto. Solo lo hace un administrador y no se puede deshacer. Lo borrado así no aparece aquí.'],
];

/** From what the server answers. `asked`: the box «Volver a extraer» was ticked. */
function restored({ extracted, archived }: TrashRestored, title: string, asked: boolean): Message {
  const more = [
    archived ? ' Estaba archivada y sigue archivada.' : '',
    extracted === 'restored' ? ' También ha vuelto lo que Kairos extrajo de ella.'
      : extracted === 'requested' ? ' Se ha pedido volver a extraer de ella.'
      : extracted === 'disabled' ? ' Lo que Kairos extrajo de ella, o tenía pendiente de extraer, no ha vuelto: la extracción está apagada en este servidor.'
      // With the box ticked, only a recovery that was already done answers this.
      : extracted === 'stays_out' ? ` Lo que Kairos extrajo de ella, o tenía pendiente de extraer, no ha vuelto.${asked ? ' No se ha pedido volver a extraer: ya se había recuperado antes.' : ''}`
      : asked ? ' No se ha pedido volver a extraer de ella.' : '',
  ].join('');
  return () => [...about('Memoria ', title, ' recuperada.'), ...(more ? [more] : [])];
}

/** The trash of one project at a time, for whoever writes and reads in it. Returns its refresh. */
export function mountTrash(options: TrashPanel): Refresh {
  const { target, signal, capabilities, category } = options;
  if (!capabilities.features?.trash) { empty(target, 'Este servidor todavía no tiene la papelera', 'Hay que actualizar Kairos para ver y recuperar aquí lo retirado.'); return nothing; }
  const allowed = options.projects.filter(project => trashIn(capabilities, project.id));
  if (!allowed.length) {
    empty(target, options.projects.length === 1 ? 'En este proyecto no puedes ver la papelera' : 'No puedes ver la papelera', 'Hace falta poder escribir y leer en el proyecto. Pídeselo a quien lo administra.');
    return nothing;
  }
  const chooser = el('div', 'trash-project'); const place = el('div'); target.append(chooser, place);
  let shown: AbortController | undefined; let refresh = nothing;
  /** Recovered or gone while the page was open, whichever project was chosen since. */
  const done = new Set<string>();
  signal.addEventListener('abort', () => shown?.abort(), { once: true });
  projectChoice(chooser, 'trash-project', allowed, id => {
    shown?.abort(); shown = new AbortController(); place.replaceChildren();
    if (category) place.append(el('p', 'hint', 'La papelera es del proyecto entero, no solo de la categoría elegida.'));
    refresh = withdrawn(options, place, shown.signal, allowed.find(project => project.id === id)!, done);
  });
  return () => refresh();
}

function withdrawn({ api, capabilities, announce, openMemory }: TrashPanel, target: HTMLElement, signal: AbortSignal, project: Project, done: Set<string>): Refresh {
  const route = `/v1/projects/${encodeURIComponent(project.id)}/trash`;
  const validates = !!capabilities.projects?.[project.id]?.permissions.includes('validate');
  const difference = el('ul', 'trash-kinds muted');
  for (const [name, what] of kinds) { const item = el('li'); item.append(el('strong', '', `${name}: `), el('span', '', what)); difference.append(item); }
  const status = el('p', 'trash-status'); status.setAttribute('role', 'status'); status.tabIndex = -1;
  target.append(el('p', 'muted', 'Las memorias que alguien retiró de este proyecto. Su texto no se borró y se pueden recuperar.'),
    el('p', 'callout', 'Lo retirado se guarda sin plazo. Un administrador puede borrarlo para siempre con erase-text.'), difference);
  const sending = new Set<string>();
  const listed = el('div'); target.append(listed);
  const list = mountRows<TrashItem, TrashPage, Row>({
    signal, target: listed, status, prefix: 'trash', loading: 'Cargando la papelera…',
    page: from => { const query = new URLSearchParams({ limit: '50' }); if (from) query.set('cursor', from); return api.request<TrashPage>(`${route}?${query}`, 'GET', undefined, signal); },
    id: item => item.item_id, key: item => JSON.stringify(item), draw, done: item => done.has(withdrawal(item)),
    counted: (size, more) => `${size} ${size === 1 ? 'memoria retirada cargada' : 'memorias retiradas cargadas'}${more ? ' · hay más' : ''}`,
    nothing: none => empty(none, 'La papelera está vacía', 'No hay memorias retiradas.'),
  });
  const { rows, read, around, first, held } = list;
  /** The withdrawal and not only the memory: withdrawn again, it is a new one. */
  function withdrawal(item: TrashItem): string { return `${project.id}:${item.item_id}:${item.version}`; }
  void read(false, 1);
  return list.refresh;

  function draw(item: TrashItem): Row {
    const node = el('article', 'result-card trash-item'); node.dataset.id = item.item_id; const title = item.title || untitled;
    const meta = el('div', 'card-meta'); meta.append(badge(item.validation_status), el('span', '', `Retirada el ${date(item.withdrawn_at)}`));
    if (item.extracted_from) meta.append(el('span', 'tag', 'extraída'));
    const heading = el('h3'); heading.append(isolated(title));
    const named = (label: string, action: (event: Event) => void, kind: string) => {
      const made = button(label, undefined, kind); made.setAttribute('aria-label', `${label}: ${title}`);
      // The second click of a double click lands on what has just appeared or moved up.
      made.addEventListener('click', event => { if (!((event as MouseEvent).detail > 1)) action(event); });
      return made;
    };
    const ask = el('div', 'trash-ask'); ask.hidden = true; ask.setAttribute('role', 'group'); ask.setAttribute('aria-label', `Recuperar: ${title}`);
    let controls: { button: HTMLButtonElement[]; box?: HTMLInputElement } = { button: [] };
    const busy = (on: boolean) => {
      for (const made of controls.button) if (on) made.setAttribute('aria-disabled', 'true'); else made.removeAttribute('aria-disabled');
      if (controls.box) controls.box.disabled = on;
    };
    const open = named('Recuperar', () => {
      if (!ask.hidden) { (ask.firstElementChild as HTMLElement).focus(); return; }
      const what = el('p', '', `Vuelve como versión nueva, con el texto que tenía al retirarla.${item.extracted === 'returns' ? ' Vuelve también lo que Kairos extrajo de ella.' : ''}`); what.tabIndex = -1;
      ask.replaceChildren(what);
      let box: HTMLInputElement | undefined;
      if (item.extracted === 'stays_out') {
        box = check(ask, 'Volver a extraer'); box.setAttribute('aria-label', `Volver a extraer: ${title}`);
        const hint = el('p', 'hint', 'Lo que Kairos extrajo de ella, o tenía pendiente de extraer, no vuelve solo. Con la casilla se le pide que lo extraiga otra vez.');
        hint.id = `trash-hint-${crypto.randomUUID()}`; box.setAttribute('aria-describedby', hint.id); ask.append(hint);
      }
      const confirm = named('Confirmar recuperación', () => void restore(item, title, box?.checked ?? false), 'button primary');
      const cancel = named('Cancelar', () => {
        if (sending.has(item.item_id)) return;
        ask.hidden = true; ask.replaceChildren(); told.replaceChildren(); open.setAttribute('aria-expanded', 'false'); open.focus();
      }, 'button secondary');
      const buttons = el('div', 'card-actions'); buttons.append(confirm, cancel); ask.append(buttons);
      controls = { button: [confirm, cancel], box };
      ask.hidden = false; open.setAttribute('aria-expanded', 'true'); what.focus();
    }, 'button secondary');
    open.setAttribute('aria-expanded', 'false');
    const actions = el('div', 'card-actions'); actions.append(open);
    const told = toldBox('trash-said'); node.append(meta, heading, actions, ask, told);
    return { node, focus: open, told, key: JSON.stringify(item), version: item.version, busy };
  }

  /** Sent once. To repeat it is safe, but only the person does. */
  async function restore(item: TrashItem, title: string, extract: boolean): Promise<void> {
    const id = item.item_id; if (sending.has(id)) return; sending.add(id);
    const pressed = rows.get(id); if (pressed) { pressed.busy(true); put(pressed.told, 'Guardando…'); }
    try {
      let answer: TrashRestored;
      try {
        answer = await api.request<TrashRestored>(`${route}/${encodeURIComponent(id)}/restore`, 'POST', { version: item.version, extract });
      } catch (error) {
        await failed(item, title, error); return;
      }
      done.add(withdrawal(item)); const message = restored(answer, title, extract);
      if (signal.aborted) { announce(message()); return; }
      const row = rows.get(id); if (!row || row.version !== item.version) { put(status, message()); return; }
      const link = button('Abrir su ficha', undefined, 'button secondary'); link.setAttribute('aria-label', `Abrir su ficha: ${title}`);
      link.addEventListener('click', () => { list.opened(id, link); openMemory({ project_id: project.id, item_id: id, title }); });
      const actions = el('div', 'card-actions'); actions.append(link);
      await list.drop(id, row, message, actions);
    } finally { sending.delete(id); pressed?.busy(false); }
  }

  /** What happened, to be said next to the row. `source`: of an extracted memory, whether the one it came from is still there. */
  function refusal(item: TrashItem, error: unknown, source: TrashItem['source']): string | (string | HTMLElement)[] {
    const code = error instanceof MemoryApiError ? error.code : ''; const answered = error instanceof MemoryApiError ? error.status : 0;
    if (answered === 404) return 'Ya no está en la papelera.';
    if (code === 'trash_conflict') return 'Ha cambiado mientras la mirabas.';
    if (code === 'trash_source_changed') return source === 'gone' ? 'La memoria de la que se extrajo no está. Si sigue en la papelera, recupérala antes.' : 'La memoria de la que se extrajo ha cambiado desde entonces, así que esta ya no puede volver.';
    if (code === 'capture_disabled') return 'Este proyecto tiene la captura desactivada. Actívala para recuperar memorias.';
    if (code === 'forbidden') {
      if (!validates && item.validation_status === 'validated') return 'Estaba validada, o lo está algo que se extrajo de ella. Para recuperarla necesitas permiso para validar.';
      // The list does not say whether what was extracted is validated: the answer is the same for both causes.
      if (!validates && item.extracted === 'returns') return 'No se ha recuperado. O lo que se extrajo de ella está validado y necesitas permiso para validar, o era una captura completa y el proyecto ya no la admite.';
      return 'No se ha recuperado. Tu acceso no lo permite, o era una captura completa y el proyecto ya no la admite.';
    }
    if (code === 'sensitive_source_requires_review') return 'El filtro de secretos encuentra en ella algo que hoy no se guardaría, así que no puede volver. Guarda en una memoria nueva lo que necesites, sin ese dato, y pide a un administrador que borre esta de forma definitiva.';
    // The two answers of a server that wrote nothing because something was held.
    if (code === 'store_busy' || code === 'store_timeout') return 'Kairos está ocupado. Inténtalo otra vez. Repetir no crea otra copia.';
    if (answered !== 429 && unanswered(error)) return 'No se ha podido confirmar que se haya recuperado: puede que sí. Puedes volver a pulsar «Confirmar recuperación»: repetirlo no crea otra copia.';
    return `No se ha recuperado. ${formatError(error)}`;
  }

  async function failed(item: TrashItem, title: string, error: unknown): Promise<void> {
    const id = item.item_id; const code = error instanceof MemoryApiError ? error.code : ''; const gone = error instanceof MemoryApiError && error.status === 404;
    let source = item.source;
    /** Away from its row, it has to say which memory it is about. */
    const titled: Message = () => [...about('', title, ': '), ...[refusal(item, error, source)].flat()];
    if (gone) done.add(withdrawal(item));
    if (signal.aborted) { announce(titled()); return; }
    if (error instanceof MemoryApiError && error.status === 401) { list.shut(); put(status, refusal(item, error, source)); if (held(undefined)) status.focus(); return; }
    const row = rows.get(id);
    // Also the answer of somebody who is out of the project: the list says whether it can still be read.
    if (gone) { if (row) await list.drop(id, row, titled); else put(status, titled()); await list.verify(); return; }
    if (!row) { put(status, titled()); return; }
    put(row.told, refusal(item, error, source));
    if (code !== 'trash_conflict' && code !== 'trash_source_changed') return;
    // The list says how it is now.
    const here = held(row.node); const near = [id, ...around(id)];
    if (!await read(false, rows.size)) return;
    const fresh = rows.get(id); const back = first(near);
    if (fresh) { source = (JSON.parse(fresh.key) as TrashItem).source; put(fresh.told, refusal(item, error, source)); }
    else put(back?.told ?? status, titled());
    // The person may have gone on to another row while the list was being read.
    if (here && held(back?.node)) (back?.focus ?? status).focus();
  }
}
