// A paged list of rows that a person decides on one by one: the queue of «Revisión» and the trash.
import { MemoryApiError } from './memory-api.ts';
import { button, el, isolated, put, reason, retryAfterLimit, waitClock } from './portal-ui.ts';

export const untitled = 'Memoria sin título';
/** A sentence about one memory. Its title is somebody else's text. */
export const about = (before: string, title: string, after: string): (string | HTMLElement)[] => [`${before}«`, isolated(title), `»${after}`];
/** What says how something went, next to the buttons that did it. */
export function toldBox(className: string): HTMLElement { const box = el('p', className); box.setAttribute('role', 'status'); return box; }
/** Built each time it is said: the title is an element, and one cannot be in two places. */
export type Message = () => (string | HTMLElement)[];

/** A row on the screen. `told`: what happens with it is said there, next to what was pressed. `focus`: what the keyboard goes to. */
export interface Entry { node: HTMLElement; focus: HTMLButtonElement; told: HTMLElement; key: string }
export interface Page<Item> { items: Item[]; next_cursor: string | null; has_more: boolean }
export interface RowList<Item, Answer extends Page<Item>, Row extends Entry> {
  signal: AbortSignal; target: HTMLElement; status: HTMLElement;
  /** The classes of the list begin with it. */
  prefix: string;
  /** Reads a page; `from` is the cursor, nothing for the first one. Each caller writes its own request: `portal-operations.mjs` reads them from the source. */
  page: (from: string | null) => Promise<Answer>;
  loading: string;
  id: (item: Item) => string;
  /** When it changes, the row is drawn again. */
  key: (item: Item) => string;
  draw: (item: Item) => Row;
  /** Settled while this page was open: a reading that left before must not bring it back. */
  done: (item: Item) => boolean;
  /** A page came, before its rows are drawn. */
  took?: (page: Answer) => void;
  /** There is no access any more: takes away what else names the rows. */
  shut?: () => void;
  /** How many rows there are, in words; `size` is never zero. */
  counted: (size: number, more: boolean) => string;
  /** Nothing is left, and no page either. */
  nothing: (target: HTMLElement) => void;
}

export function mountRows<Item, Answer extends Page<Item>, Row extends Entry = Entry>(options: RowList<Item, Answer, Row>) {
  const { signal, target, status, prefix } = options;
  const count = el('p', 'hint'); const list = el('div'); const none = el('div');
  let last = () => read(false, 1);
  const again = button('Volver a intentar', () => void last(), 'button secondary'); again.hidden = true; const clock = waitClock(); let wait: { said: string; stop: () => void } | undefined;
  const more = button('Cargar más', () => void loadMore(), 'button secondary'); more.hidden = true;
  target.append(status, clock, again, count, list, none, more);
  const rows = new Map<string, Row>();
  /** The row whose memory was opened last, to come back to it. */
  let seen: { id: string; opener: HTMLElement } | undefined;
  let cursor: string | null = null; let generation = 0; let reading = false; let drawn = false;
  signal.addEventListener('abort', () => wait?.stop(), { once: true });
  /** The newest reading. Whoever asked for an older one waits for it. */
  let latest: Promise<boolean> = Promise.resolve(false);

  /** Reads until there are `want` rows, from the start or from where it was left (`append`). `said` stays in the status. Ends when this reading, or a newer one that overtook it, has. */
  function read(append: boolean, want: number, said?: Message): Promise<boolean> { return latest = fetchRows(append, want, said); }

  async function overtaken(said?: Message): Promise<boolean> {
    if (signal.aborted || !await latest) return false;
    if (said) put(status, said());
    return true;
  }

  async function fetchRows(append: boolean, want: number, said?: Message): Promise<boolean> {
    const current = ++generation; last = () => read(append, want, said); wait?.stop(); again.hidden = true; reading = true; more.setAttribute('aria-disabled', 'true');
    put(status, said?.() ?? (drawn ? 'Actualizando…' : options.loading));
    try {
      const found: Item[] = []; let from = append ? cursor : null; let page: Answer;
      do {
        page = await options.page(from);
        if (signal.aborted || current !== generation) return overtaken(said);
        if (!Array.isArray(page.items) || page.has_more && !page.next_cursor) throw new MemoryApiError(502, 'invalid_response');
        found.push(...page.items); from = page.has_more ? page.next_cursor : null;
      } while (from && found.filter(item => !options.done(item)).length < want);
      cursor = from; drawn = true; options.took?.(page);
      const before = new Map(rows); if (!append) rows.clear();
      for (const item of found) {
        const id = options.id(item); if (options.done(item) || rows.has(id)) continue;
        const kept = before.get(id); const entry = kept?.key === options.key(item) ? kept : options.draw(item);
        rows.set(id, entry); if (append) list.append(entry.node);
      }
      if (!append) redraw();
      put(status, said?.() ?? ''); counted(); return true;
    } catch (error) {
      if (signal.aborted || current !== generation) return overtaken(said);
      // No access any more: the titles do not stay, neither in the rows nor in what was being said.
      const shut = error instanceof MemoryApiError && [401, 403, 404].includes(error.status);
      if (shut) clear();
      wait = retryAfterLimit({ error, clock, button: again, owner: list, retry: () => last() });
      put(status, [...(shut ? [] : said?.() ?? []), ` No se pudo cargar la lista. ${reason(error)}${wait.said}`]); again.hidden = false; return false;
    } finally { if (current === generation) { reading = false; more.removeAttribute('aria-disabled'); } }
  }

  /** The rows as they are now. What was said of one that is gone stays where it was, and the keyboard too when what had it is still there. */
  function redraw(): void {
    const next = [...rows.values()].map(entry => entry.node); let at = 0;
    for (const node of Array.from(list.children) as HTMLElement[]) {
      const id = node.dataset.id ?? ''; const row = rows.get(id);
      if (row) at = next.indexOf(row.node) + 1;
      else if (node.className.includes(`${prefix}-note`)) next.splice(at++, 0, node);
    }
    const had = document.activeElement as HTMLElement | null;
    list.replaceChildren(...next);
    // Putting a node back takes the focus off it.
    if (had && had !== document.body && had !== document.activeElement && had.isConnected) had.focus({ preventScroll: true });
  }

  /** Takes away every row and what was said of them. */
  function clear(): void { rows.clear(); cursor = null; list.replaceChildren(); none.replaceChildren(); options.shut?.(); count.textContent = ''; more.hidden = true; }

  /** The session ended while acting: as when it ends while reading, and no reading on its way brings the rows back. */
  function shut(): void {
    generation++; latest = Promise.resolve(false); reading = false; more.removeAttribute('aria-disabled'); wait?.stop(); again.hidden = true; clear();
  }

  async function loadMore(): Promise<void> {
    if (reading) return; const had = rows.size;
    if (!await read(true, 1) || cursor) return;
    // The button is gone: the keyboard goes on with what it brought.
    [...rows.values()][had]?.focus.focus();
  }

  /** The ids around this one, the following ones first: where to go when it is gone. */
  function around(id: string): string[] {
    const ids = (Array.from(list.children) as HTMLElement[]).map(node => node.dataset.id ?? ''); const at = ids.indexOf(id);
    return at < 0 ? [] : [...ids.slice(at + 1), ...ids.slice(0, at).reverse()];
  }
  function first(ids: string[]): Row | undefined { return ids.map(id => rows.get(id)).find(Boolean); }
  /** The keyboard is in that row, or nowhere. */
  function held(node: HTMLElement | undefined): boolean { return document.activeElement === document.body || !!node && document.activeElement?.closest(`.${prefix}-item`) === node; }

  /** Something changed from a card: as many rows as there were, and back to the same one or its neighbour. */
  async function refresh(): Promise<boolean> {
    const opened = seen; const near = opened ? [opened.id, ...around(opened.id)] : [];
    if (!await read(false, rows.size || 1)) return false;
    if (!opened) return true;
    const back = () => { if (!opened.opener.isConnected) (first(near)?.focus ?? status).focus(); };
    const open = document.querySelector<HTMLDialogElement>('dialog');
    if (open?.open) open.addEventListener('close', back, { once: true }); else back();
    return true;
  }

  function counted(): void {
    const size = rows.size; count.textContent = size ? options.counted(size, !!cursor) : '';
    more.hidden = !cursor; none.replaceChildren(); if (!size && !cursor) options.nothing(none);
  }

  /** Only that row goes, and what happened is said in its place, with `after` under it. */
  async function drop(id: string, row: Row, message: Message, after?: HTMLElement): Promise<void> {
    const here = held(row.node); const near = around(id);
    for (const child of [...row.node.children]) if (child !== row.told) child.remove();
    row.node.className = `result-card ${prefix}-note`; row.told.tabIndex = -1; put(row.told, message()); if (after) row.node.append(after); rows.delete(id); counted();
    if (here) (first(near)?.focus ?? row.told).focus();
    if (!rows.size && cursor) await read(true, 1);
  }

  return {
    rows, read, refresh, around, first, held, counted, drop, shut,
    /** After a row is found gone: whether there is still access, keeping as many rows as there were. */
    verify: () => read(false, rows.size || 1),
    /** More pages wait. */
    hasMore: () => !!cursor,
    opened: (id: string, opener: HTMLElement) => { seen = { id, opener }; },
  };
}
