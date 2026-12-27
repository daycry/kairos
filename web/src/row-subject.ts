// What a row of the records is about (T-14 of memory-learning): jobs, deliveries and events say the name of the memory, not only its identifier.
import type { MemoryRef } from './memory-card.ts';
import type { Row } from './memory-types.ts';
import { badge, button, el, isolated, text } from './portal-ui.ts';

export type OpenMemory = (memory: MemoryRef) => void;
/** What the server says of it. `older`: the row is of a version that is not the current one. A removed one, withdrawn or erased, comes without title. */
export interface Subject { type: 'memory' | 'document'; state: 'live' | 'archived' | 'replaced' | 'removed'; title?: string | null; older?: boolean }

/** Nothing from a server that does not say it, or for a row of nothing that is stored: the row stays as it was. */
export function subjectOf(row: Row): Subject | undefined {
  const said = row.subject as Subject | null | undefined; return said && typeof said === 'object' ? said : undefined;
}
const labels: Partial<Record<Subject['state'], string>> = { archived: 'Archivada', replaced: 'Sustituida' };
function name({ type, state, title }: Subject): string {
  if (state === 'removed') return type === 'document' ? 'Documento retirado o borrado' : 'Memoria retirada o borrada';
  return text(title) || (type === 'document' ? 'Documento sin título' : 'Memoria sin título');
}
/** What the text filter finds of what is seen. */
export function subjectWords(row: Row): string[] {
  const subject = subjectOf(row); return subject ? [name(subject), labels[subject.state] ?? ''] : [];
}

/** The heading of the row: the name, which opens the card of a memory. `key` names the row, so that who comes back from the card is where they were even if the list was read again meanwhile. */
export function headRow(card: HTMLElement, row: Row, key: string, fallback: string, open: OpenMemory): void {
  card.dataset.row = key; card.tabIndex = -1;
  const heading = el('h3'); const subject = subjectOf(row);
  if (!subject) { heading.textContent = fallback; card.append(heading); return; }
  const said = isolated(name(subject));
  if (subject.type === 'memory' && subject.state !== 'removed') {
    const link = button('', () => {
      open({ project_id: text(row.project_id), item_id: text((row.body as Row | undefined)?.item_id ?? row.item_id), title: text(subject.title) });
      // The dialog gives the focus back to what was pressed. If that is gone, to the same row as it is now.
      [...document.querySelectorAll<HTMLDialogElement>('dialog')].filter(d => d.open).at(-1)?.addEventListener('close', () => { if (!link.isConnected) returnTo(key); }, { once: true });
    }, 'title-button');
    link.setAttribute('aria-haspopup', 'dialog'); link.append(said); heading.append(link);
  } else heading.append(said);
  card.append(heading);
  const about = el('p', 'hint subject-state');
  if (subject.type === 'document') about.append(el('span', '', 'Documento'));
  const label = labels[subject.state]; if (label) about.append(badge(subject.state, '', () => label));
  if (subject.older) about.append(el('span', '', 'Fila de una versión anterior; el título es el de ahora.'));
  if (about.childNodes.length) card.append(about);
}

function returnTo(key: string): void {
  const card = [...document.querySelectorAll<HTMLElement>('[data-row]')].find(one => one.dataset.row === key);
  (card?.querySelector<HTMLElement>('.title-button') ?? card)?.focus();
}

/** The identifiers: one click away, each with its button to copy it. */
export function technical(card: HTMLElement, values: [label: string, value: string][]): void {
  const box = el('details', 'event-detail technical'); const items = el('ul');
  for (const [label, value] of values) {
    if (!value) continue;
    const item = el('li', '', `${label}: ${value}`); const said = el('span', 'form-status'); said.setAttribute('role', 'status');
    const copy = button('Copiar', async () => {
      try { await navigator.clipboard.writeText(value); said.textContent = 'Copiado.'; }
      catch { said.textContent = 'No se pudo copiar. Selecciona el texto y cópialo a mano.'; }
    }, 'button quiet');
    copy.setAttribute('aria-label', `Copiar ${label.toLowerCase()}: ${value}`);
    item.append(copy, said); items.append(item);
  }
  box.append(el('summary', '', 'Datos técnicos'), items); card.append(box);
}
