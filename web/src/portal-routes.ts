import { canOpenDiagnostics, canOpenReview, canOpenTrash, type Capabilities } from './memory-types.ts';

/** The entries of the menu (CA-60, DC-11). «Mi cuenta» is in the header, not in the menu. */
export type View = 'home' | 'search' | 'memory' | 'review' | 'work' | 'sessions' | 'project' | 'diagnostics' | 'account';
/** `live`: the tab follows the activity of the chosen project; never one with a form that a refresh would replace. */
export interface Tab { id: string; title: string; live?: boolean }
export interface Entry { title: string; subtitle: string; icon: string; tabs: Tab[]; live?: boolean }

export const entries: Record<View, Entry> = {
  home: { title: 'Inicio', subtitle: 'Qué tienes pendiente, qué ha pasado y en qué está el equipo.', icon: '⌂', tabs: [], live: true },
  search: { title: 'Buscar', subtitle: 'Recupera fuentes y aprendizajes antes de empezar una tarea.', icon: '⌕', tabs: [
    { id: 'search', title: 'Buscar', live: true }, { id: 'context', title: 'Contexto', live: true }, { id: 'ask', title: 'Preguntar', live: true }, { id: 'map', title: 'Ver como mapa', live: true }] },
  memory: { title: 'Memoria', subtitle: 'Decisiones, problemas y correcciones, con su evidencia.', icon: '▤', tabs: [
    { id: 'memories', title: 'Memorias', live: true }, { id: 'rules', title: 'Reglas', live: true }, { id: 'documents', title: 'Documentos', live: true }, { id: 'trash', title: 'Papelera' }] },
  review: { title: 'Revisión', subtitle: 'Lo que espera tu decisión y lo archivado.', icon: '✓', tabs: [
    { id: 'proposals', title: 'Propuestas' }, { id: 'archived', title: 'Archivadas' }] },
  work: { title: 'Trabajo', subtitle: 'Tareas y próximos pasos que guardan tus agentes. Revisa qué queda por hacer.', icon: '▣', tabs: [
    { id: 'team', title: 'Equipo', live: true }, { id: 'mine', title: 'Mías', live: true }] },
  sessions: { title: 'Sesiones', subtitle: 'Qué hizo cada agente y qué dejó guardado.', icon: '◎', tabs: [], live: true },
  project: { title: 'Proyecto', subtitle: 'Decide qué se guarda, quién entra y cómo se conectan tus agentes.', icon: '⚙', tabs: [
    { id: 'capture', title: 'Captura' }, { id: 'share', title: 'Compartir' }, { id: 'keys', title: 'Claves' }, { id: 'connect', title: 'Conectar agente' }] },
  diagnostics: { title: 'Diagnóstico', subtitle: 'Comprueba el estado del servidor y resuelve lo que ha fallado.', icon: '≋', tabs: [
    { id: 'operations', title: 'Operaciones', live: true }, { id: 'deliveries', title: 'Entregas', live: true }, { id: 'events', title: 'Eventos', live: true },
    { id: 'users', title: 'Usuarios' }, { id: 'health', title: 'Salud' }] },
  account: { title: 'Mi cuenta', subtitle: 'Gestiona tus sesiones y lo que entra con tu cuenta.', icon: '', tabs: [] },
};

/** Where each view of the old menu lives now (D-08). A view that keeps its name is not here. */
const moved: Record<string, [View, string?]> = {
  observations: ['memory'], rules: ['memory', 'rules'], history: ['memory'], activity: ['sessions'], corpora: ['search', 'ask'],
  map: ['search', 'map'], operations: ['diagnostics', 'operations'], settings: ['project'],
};

/** What the menu shows to this person, in order. */
export function menu(capabilities: Capabilities): View[] {
  return (Object.keys(entries) as View[]).filter(view => view !== 'account' && (view !== 'diagnostics' || canOpenDiagnostics(capabilities)) && (view !== 'review' || canOpenReview(capabilities)));
}

/** «Claves» needs something to issue or a list of one's own to look at; «Compartir», a project to administer or one that is offered. */
export function tabsOf(view: View, capabilities: Capabilities): Tab[] {
  if (view === 'review' && !canOpenReview(capabilities)) return []; // the page explains why, and has nothing to choose
  if (view === 'memory' && !canOpenTrash(capabilities)) return entries.memory.tabs.filter(tab => tab.id !== 'trash');
  if (view !== 'project') return entries[view].tabs;
  const useful: Record<string, boolean> = {
    keys: Object.keys(capabilities.delegate_keys).length > 0 || capabilities.actions.includes('account.sessions'),
    share: Object.values(capabilities.projects ?? {}).some(project => project.share?.length || project.owner_offer),
  };
  return entries.project.tabs.filter(tab => useful[tab.id] ?? true);
}

/** The view and tab of an address. `address`: the query it should have, when it is another one; what is not ours in it stays. `refused`: it asked for Diagnóstico and may not. */
export function routeOf(search: string, capabilities: Capabilities): { view: View; tab: string; address?: string; refused: boolean } {
  const params = new URLSearchParams(search);
  const asked = params.get('view') ?? ''; const wanted = params.get('tab') ?? '';
  const [target, section = wanted] = Object.hasOwn(moved, asked) ? moved[asked] : [asked];
  const refused = target === 'diagnostics' && !canOpenDiagnostics(capabilities);
  const view = Object.hasOwn(entries, target) && !refused ? target as View : 'home';
  const tabs = tabsOf(view, capabilities);
  // With the address at hand and no tab for it, the trash still explains why.
  const tab = view === 'memory' && section === 'trash' ? section : (tabs.find(item => item.id === section) ?? tabs[0])?.id ?? '';
  if (!params.has('view') && !params.has('tab')) return { view, tab, address: undefined, refused };
  params.set('view', view);
  if (tab && tab !== tabs[0].id) params.set('tab', tab); else params.delete('tab');
  const address = params.toString();
  return { view, tab, address: address === new URLSearchParams(search).toString() ? undefined : address, refused };
}
