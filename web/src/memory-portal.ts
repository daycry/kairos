import './memory-portal.css';
import { MemoryApi, MemoryApiError, EventSubmission, ActivitySubscription, createEvent, lines, unanswered } from './memory-api.ts';
import { el, button, badge, date, empty, formatError, field, check, givenNow, submitButton, dialog, isolated, leaveDialogs, list, losesOnLeave, offering, paragraph, payload, pendingWhile, put, reason, retryAfterLimit, rows, statusName, text, waitClock, type Sentence } from './portal-ui.ts';
import { mountHome } from './home-panel.ts';
import { startVisit, stillHere } from './last-visit.ts';
import { mountMemory } from './memory-panel.ts';
import { memoryPicker } from './memory-picker.ts';
import { extractedNote, keepsExtracted, memoryOf, memoryRow, openMemory, withoutCapture, type MemoryTools } from './memory-card.ts';
import { answerName, contextWarning, layerName, tagName, typeName } from './server-names.ts';
import { entries, menu, routeOf, tabsOf, type View } from './portal-routes.ts';
import { connectEntry, connectPage, devicePage, requestInAddress } from './connect-page.ts';
import { deviceEntry } from './device-page.ts';
import { googleEntry, inviteEntry, takeInvitation, takeLoginError } from './entry-pages.ts';
import { projectScope } from './project-scope.ts';
import { canOpenAccount, canOpenDiagnostics, offersTo } from './memory-types.ts';
import type { Actor, Capabilities, Project, ProjectList, Layer, Hit, Piece, SearchInput, SearchResult, ContextBudget, ContextGroup, ContextResult, Row, Payload, NoteVersions, ProjectCapabilities } from './memory-types.ts';

const layerNames: Record<Layer, string> = { episodic: layerName('episodic'), documental: layerName('documental'), temporal: layerName('temporal') };

let invitation = takeInvitation(); // first of all: the token leaves the address before any request
const api = new MemoryApi();
const mount = document.querySelector<HTMLDivElement>('#memory-app')!;
let actor: Actor | undefined;
let projects: Project[] = [];
/** How many this person sees, when the server does not give them all. */
let allProjects = 0;
let projectId = '';
let category = '';
let view: View = 'home';
let tab = '';
let controller = new AbortController();
let issuingKey = false;
/** The place of this page in the history of the browser, written in each of its steps: to put back a step that is held, it has to be known how many they were. */
let step = 0;

function warnOnLeave(event: BeforeUnloadEvent): void {
  event.preventDefault();
  event.returnValue = true;
}

function protectNavigation(busy: boolean): void {
  if (issuingKey === busy) return;
  issuingKey = busy;
  sidebar.inert = busy;
  const account = mount.querySelector<HTMLButtonElement>('[data-view="account"]');
  if (account) account.disabled = busy;
  holdTabs(busy);
  if (busy) window.addEventListener('beforeunload', warnOnLeave);
  else window.removeEventListener('beforeunload', warnOnLeave);
}
function holdTabs(held: boolean): void { mount.querySelectorAll<HTMLButtonElement>('[data-tab]').forEach(b => { b.disabled = held; }); }
let main: HTMLElement;
let notice: HTMLElement;
let sidebar: HTMLElement;
let closeMenu = () => {};
let content: HTMLElement;
const activityCursors = new Map<string, string>();
/** What is written in «Buscar», shared with «Contexto». It never goes to the address: a question may be private. */
interface Place { project?: string; filter?: string }
interface Draft { q: string; layers: Layer[]; category: string; tags: string; /** Tokens of the context; none is the whole texts. */ budget: string; /** Days of the calendar, only of the search. */ from: string; to: string }
let draft: Draft | undefined;
let keepDraft: (() => void) | undefined;
let refreshLiveMemory: ((manual?: boolean) => Promise<boolean>) | undefined;
/** Reads the view again without drawing it from scratch, in the views whose live activity waits for the person. */
let refreshView: (() => Promise<boolean>) | undefined;
/** What the view shows only (a state, a session), as the address says it. Each view reads its own values and ignores the rest. */
let filter = '';

function link(text: string, href: string, className = ''): HTMLAnchorElement { const a = el('a', className, text); a.href = href; return a; }
function brand(home = false): HTMLElement {
  const box = home ? link('', '/', 'wordmark') : el('div', 'wordmark');
  const icon = el('img'); icon.src = '/brand/kairos-mark.svg'; icon.alt = ''; icon.width = 34; icon.height = 34;
  box.append(icon, el('span', '', 'Kairos'));
  if (home) box.setAttribute('aria-label', 'Kairos, inicio');
  return box;
}
/** The projects of a search, a context or a Map: the one of the side bar, or the chosen ones when there are more than fit. */
let wide = projectScope(api, () => projects);
function scope(): string[] { return projectId ? [projectId] : wide.ids(); }
function chooseProjects(parent: HTMLElement, changed: () => void = () => {}): void { if (!projectId) wide.draw(parent, controller.signal, changed); }
/** What this person may do in a project, as the server publishes it (DC-04). */
function may(id: string, permission: ProjectCapabilities['permissions'][number]): boolean { return !!capabilities.projects?.[id]?.permissions.includes(permission); }
function publishes(project: Project): boolean { return may(project.id, 'publish') && may(project.id, 'validate'); }
function inView(): Project[] { return projects.filter(p => !projectId || p.id === projectId); }
let capabilities: Capabilities;
async function loadIdentity(): Promise<void> {
  const identity = await api.authenticate();
  if (actor?.id !== identity.actor.id) wide = projectScope(api, () => projects);  // what one person chose is not of the next one, whatever way they came in
  actor = identity.actor;
  capabilities = identity.capabilities ?? { actions: [], delegate: {}, delegate_keys: {} };
}
/** One set of tools for the only card of a memory, opened from any view. */
function memoryTools(): MemoryTools {
  return { api, projects, author: actor?.username ?? actor?.id ?? 'portal', may, announce, measures: !!capabilities.features?.usage, archives: !!capabilities.features?.review, trash: !!capabilities.features?.trash,
    correct: (memory, saved) => memoryDialog(memory, false, saved),
    openSession: (project, session) => { document.querySelectorAll('dialog').forEach(d => d.close()); navigate('sessions', undefined, false, { project, filter: `session:${session}` }); },
    changed: () => refreshLiveMemory ? refreshLiveMemory(true) : refreshView?.() };
}
const card = (row: Row) => memoryRow(memoryTools(), row);
function announce(message: Sentence): void { if (notice) put(notice, message); }
/** For answers that name a memory and may arrive late: not to another account that has entered in this browser. */
function toWhoeverAsked(): (message: Sentence) => void { const who = actor?.id; return message => { if (actor?.id === who) announce(message); }; }
/** `retry` only reads: after a limit it is called once without anybody pressing the button. */
function failure(target: HTMLElement, error: unknown, retry?: () => unknown): void {
  target.replaceChildren(); const box = el('div', 'state error'); const words = el('p'); box.append(el('strong', '', 'No se pudo cargar'), words); let said = formatError(error);
  if (retry) {
    const action = button('Volver a intentar', () => void retry(), 'button secondary'); const clock = waitClock(); box.append(clock, action);
    said = reason(error) + retryAfterLimit({ error, clock, button: action, owner: target, retry }).said;
  }
  words.textContent = said;
  if (error instanceof MemoryApiError && error.status === 401) box.append(button('Volver a entrar', () => { actor = undefined; showLogin(); }, 'button secondary'));
  target.append(box); announce(said);
}
async function boot(): Promise<void> {
  if (invitation) { showInvite(invitation.token); mount.setAttribute('aria-busy', 'false'); return; }
  if (location.pathname === connectPage) { showConnect(); mount.setAttribute('aria-busy', 'false'); return; }
  if (location.pathname === devicePage) { showDevice(); mount.setAttribute('aria-busy', 'false'); return; }
  mount.replaceChildren(el('p', 'boot-status', 'Comprobando tu sesión…'));
  try {
    await loadIdentity(); await loadProjects(); const here = placeNow(); if (here === undefined) history.replaceState({ step }, ''); else step = here; const redirected = openAddress(); shell();
    const refused = takeLoginError() || redirected; if (refused) announce(refused); // a login or an invitation refused in a browser that already has a session
  }
  catch (error) {
    if (error instanceof MemoryApiError && error.retryAt !== undefined) failure(mount, error, boot);
    else showLogin(error instanceof MemoryApiError && error.status === 401 ? undefined : error);
  }
  finally { mount.setAttribute('aria-busy', 'false'); }
}
async function loadProjects(): Promise<void> {
  const result = await api.request<ProjectList>('/v1/projects?view=summary');
  if (!Array.isArray(result.projects)) throw new MemoryApiError(502, 'invalid_response');
  const before = new Map(projects.map(p => [p.id, p.categories])); allProjects = result.truncated ? result.total ?? 0 : 0;
  const waiting = categoryState === 'reading'; categoryRead?.abort(); categoryRead = undefined;
  projects = result.projects.map(p => ({ ...p, categories: p.categories ?? before.get(p.id) }));
  categoryState = result.truncated === undefined || projects.every(p => p.categories) ? 'read' : 'unread';
  if (waiting) { if (categoryState === 'read') { drawProjects(); drawCategories(); } else void needCategories(); } // the person had asked for them
}
let categoryState: 'unread' | 'reading' | 'read' | 'failed' = 'unread';
let categoryRead: AbortController | undefined;
/** The filters of the view, if it has them: drawn again when the categories change. */
let drawCategories = () => {};
/** To know the categories the server reads every memory: they are asked for once, and only when they are going to be seen. After a failure only the person asks again. */
async function needCategories(again = false): Promise<void> {
  if (categoryState !== 'unread' && !(again && categoryState === 'failed')) return;
  const { signal } = categoryRead = new AbortController(); const draw = () => { drawProjects(); drawCategories(); };
  categoryState = 'reading'; draw();
  try {
    const known = new Map((await api.request<ProjectList>('/v1/projects', 'GET', undefined, signal)).projects.map(p => [p.id, p.categories])); if (signal.aborted) return;
    projects.forEach(p => { p.categories = known.get(p.id) ?? []; }); categoryState = 'read';
  } catch { if (signal.aborted) return; categoryState = 'failed'; }
  draw();
}
/** Runs when the person unfolds it. `toggle` alone does not tell: it also comes when the page opens it. */
function whenUnfolded(details: HTMLDetailsElement, run: () => void): void {
  let pressed = false; details.querySelector('summary')!.addEventListener('click', () => { pressed = true; });
  details.addEventListener('toggle', () => { if (pressed && details.open) run(); pressed = false; });
}
/** What is said in the place of the categories while they are not there. */
function categoryNote(): HTMLElement[] {
  if (categoryState === 'unread') return [button('Ver categorías', () => { void needCategories(); }, 'button quiet')];
  if (categoryState === 'reading') return [el('p', 'hint', 'Cargando categorías…')];
  return categoryState === 'failed' ? [el('p', 'hint', 'No se han podido cargar las categorías.'), button('Reintentar', () => { void needCategories(true); }, 'button quiet')] : [];
}
function showInvite(token: string): void {
  entryScreen(...inviteEntry(api, token)); document.title = 'Invitación · Kairos';
}
function showConnect(): void {
  entryScreen(connectEntry(api, requestInAddress())); document.title = 'Conectar una aplicación · Kairos';
}
function showDevice(): void {
  entryScreen(deviceEntry(api)); document.title = 'Conectar un equipo · Kairos';
}
function showLogin(error?: unknown): void {
  const entry = googleEntry(api, takeLoginError() || (error ? formatError(error) : ''));
  entryScreen(el('h2', '', 'Entra a tu memoria'), el('p', 'muted', 'Entra con la cuenta de Google vinculada a tu usuario. Si no tienes acceso, pídelo al administrador.'), entry,
    el('p', 'hint', 'Tu sesión se conserva de forma segura en este navegador. Las claves para agentes se gestionan dentro del portal.'));
  document.title = 'Entrar · Kairos';
}
function entryScreen(...content: HTMLElement[]): void {
  controller.abort(); categoryRead?.abort(); activityCursors.clear(); draft = undefined; keepDraft = undefined; wide = projectScope(api, () => projects); document.querySelectorAll('dialog').forEach(d => d.remove());
  mount.replaceChildren(); const screen = el('main', 'login-screen'); screen.id = 'main';
  const story = el('section', 'login-story'); story.append(brand(), el('span', 'eyebrow', 'CONTINUIDAD PARA TU TRABAJO'),
    el('h1', '', 'El siguiente paso empieza con lo aprendido.'), el('p', '', 'Memoria de agentes, fuentes documentales e historia. Un lugar para recuperar contexto, revisar evidencia y evitar repetir errores.'));
  const layers = el('div', 'login-layers'); for (const [name, desc] of [['01 · Memoria', 'Decisiones y aprendizajes'], ['02 · Documentos', 'Conocimiento con fuentes'], ['03 · Historia', 'Cambios y vigencia']]) { const row = el('div'); row.append(el('strong', '', name), el('span', '', desc)); layers.append(row); } story.append(layers);
  const box = el('section', 'login-box'); box.append(el('span', 'eyebrow', 'ESPACIO PRIVADO'), ...content);
  screen.append(story, box); mount.append(screen); box.querySelector('button')?.focus();
}

function shell(): void {
  mount.replaceChildren(); const layout = el('div', 'layout');
  sidebar = el('aside', 'sidebar'); sidebar.id = 'sidebar'; sidebar.append(brand(true), el('p', 'workspace-label', 'CONTINUIDAD PARA TUS AGENTES'));
  const nav = el('nav', 'navigation'); nav.setAttribute('aria-label', 'Menú principal');
  for (const id of menu(capabilities)) {
    const b = button('', () => navigate(id), 'nav-item'); b.dataset.view = id;
    const icon = el('span', 'nav-icon', entries[id].icon); icon.setAttribute('aria-hidden', 'true'); b.append(icon, el('span', '', entries[id].title)); nav.append(b);
  }
  sidebar.append(nav); const scopeBox = el('section', 'project-section'); scopeBox.append(el('h2', '', 'Proyectos'));
  const projectSearch = field(scopeBox, 'Filtrar proyectos', { name: 'project-filter', type: 'search' });
  const projectList = el('div', 'project-list');
  const renderProjects = () => {
    projectList.replaceChildren(); const all = button('Todos los proyectos autorizados', () => selectProject(''), 'project-item'); all.setAttribute('aria-pressed', String(!projectId)); projectList.append(all);
    const term = projectSearch.value.toLocaleLowerCase();
    for (const p of projects.filter(p => `${p.title} ${p.id}`.toLocaleLowerCase().includes(term))) {
      const details = el('details', 'project-tree'); details.open = p.id === projectId;
      const summary = el('summary', '', p.title); summary.title = p.id; details.append(summary);
      const choose = button('Todo el proyecto', () => selectProject(p.id), 'project-item'); choose.setAttribute('aria-pressed', String(p.id === projectId && !category)); details.append(choose);
      for (const cat of p.categories ?? (p.id === projectId && category ? [category] : [])) { const b = button(cat, () => selectProject(p.id, cat), 'category-item'); b.setAttribute('aria-pressed', String(p.id === projectId && cat === category)); details.append(b); }
      if (!p.categories) details.append(...categoryNote()); whenUnfolded(details, () => { void needCategories(); });
      projectList.append(details);
    }
    if (!projects.length) projectList.append(el('p', 'hint', 'No tienes proyectos asignados.'));
    if (allProjects) projectList.append(el('p', 'hint', `Se muestran ${projects.length} de tus ${allProjects} proyectos. Los demás no salen aquí ni en lo que pides para todos.`));
  };
  projectSearch.addEventListener('input', renderProjects); renderProjects();
  drawProjects = () => {
    const trees = () => [...projectList.querySelectorAll<HTMLDetailsElement>('details')]; const name = (tree: Element) => tree.querySelector<HTMLElement>('summary')!.title;
    const opened = trees().filter(tree => tree.open).map(name); const focused = document.activeElement as HTMLElement | null; const inside = focused?.closest('.project-list') ? focused : undefined;
    const tree = inside?.closest('details'); const said = inside?.textContent; const of = tree ? name(tree) : ''; renderProjects();
    for (const each of trees()) each.open ||= opened.includes(name(each));
    if (inside) { const place = tree ? trees().find(each => name(each) === of) : projectList; ([...(place?.querySelectorAll('summary') ?? []), ...(place?.querySelectorAll('button') ?? [])].find(item => item.textContent === said) ?? (tree && place?.querySelector('summary')) ?? projectSearch).focus(); }
  };
  scopeBox.append(projectList); sidebar.append(scopeBox);
  const foot = el('div', 'sidebar-footer'); foot.append(el('p', 'hint', 'Memoria, fuentes y mapa en un único espacio.')); sidebar.append(foot);
  const area = el('div', 'workspace'); const top = el('header', 'topbar');
  const toggle = button('Menú', () => { const open = layout.classList.toggle('sidebar-open'); toggle.setAttribute('aria-expanded', String(open)); }, 'button secondary menu-button'); toggle.setAttribute('aria-controls', 'sidebar'); toggle.setAttribute('aria-expanded', 'false');
  closeMenu = () => { layout.classList.remove('sidebar-open'); toggle.setAttribute('aria-expanded', 'false'); };
  const identity = el('div', 'identity'); identity.append(el('span', 'avatar', (actor?.username ?? actor?.id ?? 'U').slice(0, 1).toUpperCase()), el('span', '', actor?.username ?? 'Usuario'));
  const logout = button('Salir', async () => { logout.disabled = true; controller.abort(); try { await api.logout(); actor = undefined; activityCursors.clear(); showLogin(); } catch (e) { announce(formatError(e)); logout.disabled = false; renderView(false); } }, 'button quiet');
  top.append(toggle, el('span', 'topbar-label', 'TU ESPACIO DE TRABAJO'), identity);
  if (canOpenAccount(capabilities)) {
    const account = button('Mi cuenta', () => navigate('account'), 'button quiet');
    account.dataset.view = 'account'; top.append(account);
  }
  top.append(logout);
  main = el('main', 'main'); main.id = 'main'; main.tabIndex = -1;
  notice = el('div', 'live-status'); notice.setAttribute('role', 'status'); notice.setAttribute('aria-live', 'polite');
  area.append(top, notice, main); layout.append(sidebar, area); mount.append(layout); renderView(false);
}
/** Draws the list of projects again, as the person had it: what was open, and the button that had the focus. */
let drawProjects = () => {};
function selectProject(id: string, cat = ''): void {
  if (issuingKey) return;
  keepDraft?.(); if (draft) draft.category = cat; keepDraft = undefined;
  projectId = id; category = cat; filter = ''; writeUrl(); shell(); main.focus();
}
/** Takes the view, the project and the category from the address. An old one is rewritten in place: going back must not find it again. Returns why the view is another one. */
function openAddress(): string {
  const route = routeOf(location.search, capabilities); const params = new URLSearchParams(location.search);
  view = route.view; tab = route.tab; category = params.get('category') ?? ''; filter = params.get('filter') ?? '';
  projectId = projects.find(p => p.id === params.get('project'))?.id ?? '';
  if (route.address !== undefined) history.replaceState({ step }, '', `${location.pathname}?${route.address}${location.hash}`);
  return route.refused ? 'Diagnóstico es solo para quien administra Kairos.' : '';
}
/** The person chose another state in a list: the address follows, without a step back. */
function filtered(value: string): void { filter = value; writeUrl(true); }
function writeUrl(replace = false): void {
  const p = new URLSearchParams(); p.set('view', view); if (tab && tab !== entries[view].tabs[0].id) p.set('tab', tab);
  if (projectId) p.set('project', projectId); if (category) p.set('category', category); if (filter) p.set('filter', filter);
  if (location.search === `?${p}`) return;
  if (!replace) step++;
  history[replace ? 'replaceState' : 'pushState']({ step }, '', `${location.pathname}?${p}`);
}
/** Opens a view, in the project and with the filter of `place`. From one of its tabs the focus stays on the tab that was pressed. */
function navigate(next: View, section?: string, fromTab = false, place: Place = {}): void {
  if (issuingKey) return;
  const tabs = tabsOf(next, capabilities);
  view = next; tab = (tabs.find(item => item.id === section) ?? tabs[0])?.id ?? '';
  filter = place.filter ?? '';
  // Who leads to a place counted the whole project: the category that was chosen would hide a part of it.
  const moved = place.project !== undefined && place.project !== projectId || (place.project !== undefined || !!place.filter) && !!category;
  if (moved) { projectId = place.project ?? projectId; category = ''; }
  writeUrl(); closeMenu(); if (moved) { shell(); main.focus(); } else { announce(''); renderView(!fromTab); }
  if (fromTab) mount.querySelectorAll<HTMLButtonElement>('[data-tab]').forEach(b => { if (b.dataset.tab === tab) b.focus(); });
}
/** Mounts a panel that is loaded on demand, unless the view has changed meanwhile. */
function open<T>(module: Promise<T>, mountPanel: (module: T, signal: AbortSignal) => void): void {
  const { signal } = controller; const target = content;
  void module.then(loaded => { if (!signal.aborted) mountPanel(loaded, signal); }).catch(error => { if (!signal.aborted) failure(target, error); });
}
/** Whose visit started when this page was loaded. */
let visitor = '';
/** This person is here now. Returns when their visit before this one ended. `arrives`: the tab is seen again. */
function visit(arrives = false): number | undefined {
  if (!actor) return undefined; const first = visitor !== actor.id; visitor = actor.id; return (arrives || first ? startVisit : stillHere)(actor.id);
}
function renderView(focus = true): void {
  visit();
  keepDraft?.(); keepDraft = undefined;
  controller.abort(); controller = new AbortController(); refreshLiveMemory = refreshView = undefined; drawCategories = () => {}; main.replaceChildren();
  mount.querySelectorAll<HTMLButtonElement>('[data-view]').forEach(b => b.setAttribute('aria-current', b.dataset.view === view ? 'page' : 'false'));
  const entry = entries[view]; const tabs = tabsOf(view, capabilities); const section = tabs.find(item => item.id === tab);
  const heading = el('div', 'page-heading'); const textBox = el('div'); const current = projects.find(p => p.id === projectId);
  textBox.append(el('span', 'eyebrow', `${current?.title ?? 'TODOS LOS PROYECTOS'}${category ? ` / ${category}` : ''}`), el('h1', '', entry.title), el('p', 'muted', entry.subtitle)); heading.append(textBox);
  if (view === 'home' || view === 'memory') {
    const actions = el('div', 'heading-actions'); const rule = tab === 'rules';
    if ((view === 'home' || tab === 'documents') && inView().some(publishes)) actions.append(button('Publicar documento', () => publishDialog(), 'button secondary'));
    if (tab !== 'documents' && inView().some(p => may(p.id, 'write'))) {
      const add = button('', () => memoryDialog(undefined, rule), 'button primary'); const plus = el('span', '', '+'); plus.setAttribute('aria-hidden', 'true');
      add.append(plus, el('span', '', rule ? 'Nueva regla' : 'Nueva memoria')); actions.append(add);
    }
    const keeping = rule ? inView().filter(p => may(p.id, 'write') && p.capture_mode !== 'off') : [];
    if (keeping.length) actions.append(button('Importar reglas', () => open(import('./rules-import.ts'), ({ importRules }, signal) => importRules({ api, signal, projects: keeping, projectId, author: actor?.username ?? actor?.id ?? 'portal', changed: memoryTools().changed })), 'button secondary'));
    if (actions.childNodes.length) heading.append(actions);
  }
  main.append(heading);
  // The list of projects was cut, and the one of the address is not in it: what is drawn is of the others.
  if (allProjects && !projectId && new URLSearchParams(location.search).get('project')) main.append(el('p', 'callout', `El proyecto de esta dirección no está entre los ${projects.length} que se muestran: ves lo de todos ellos.`));
  if (tabs.length) {
    const nav = el('nav', 'settings-tabs'); nav.setAttribute('aria-label', `Secciones de ${entry.title}`);
    for (const { id, title } of tabs) {
      const b = button(title, () => navigate(view, id, true), 'button secondary'); b.dataset.tab = id;
      b.setAttribute('aria-current', id === tab ? 'page' : 'false'); nav.append(b);
    }
    main.append(nav);
  }
  content = el('div', 'view-content'); main.append(content);
  document.title = [section && section.title !== entry.title ? section.title : '', entry.title, 'Kairos'].filter(Boolean).join(' · ');
  if (projectId && (section ?? entry).live) activityView();
  if (focus) main.focus();
  const { signal } = controller;
  if (view === 'account') {
    open(import('./account-panel.ts'), ({ mountAccountPanel }) => mountAccountPanel({ target: content, api, capabilities, actorId: actor!.id, signal }));
    return;
  }
  if (view === 'project') { projectView(); return; }
  if (view === 'review') {
    const chosen = tab;
    const heard = toWhoeverAsked();
    open(import('./review-panel.ts'), ({ mountReview }) => { refreshView = mountReview({ target: content, api, signal, projects: inView(), category, capabilities, tab: chosen, announce: heard, memoryCard: card, openMemory: memory => openMemory(memoryTools(), memory) }); });
    return;
  }
  if (view === 'home') for (const { id, offer } of offersTo(capabilities, actor!.id)) {
    const box = el('div', 'callout'); box.append(paragraph('', [...offering(offer), isolated(projects.find(p => p.id === id)?.title ?? id), '». Tú decides si lo aceptas.']), button('Ver la oferta', () => navigate('project', 'share', false, { project: '' }), 'button primary')); content.append(box);
  }
  if (view === 'diagnostics' && tab === 'health') { open(import('./diagnostics-panel.ts'), ({ mountHealth }) => mountHealth({ target: content, api, signal })); return; }
  if (view === 'diagnostics' && tab === 'users') { accessView('users'); return; }
  if (!projects.length) {
    const creates = capabilities.actions.includes('projects.create');
    empty(content, 'Empieza con un proyecto', creates ? 'Crea un proyecto. La captura empieza desactivada.' : 'Pide al administrador acceso a un proyecto para consultar su memoria.');
    if (creates) content.append(button('Crear proyecto', () => navigate('project', 'capture'))); return;
  }
  const panel = { target: content, api, signal, projects: inView(), category, announce };
  if (view === 'home') refreshView = mountHome({ ...panel, projectId, capabilities, actorId: actor!.id, may, lastVisit: () => visit(), go: (next, section, place) => navigate(next, section, false, place), openMemory: (memory, next) => openMemory(memoryTools(), memory, next), newMemory: () => memoryDialog(), search: question => { draft = { ...emptyDraft(), q: question }; navigate('search'); content.querySelector('form')?.requestSubmit(); } });
  else if (view === 'search') {
    if (tab === 'map') mapView();
    else if (tab === 'ask') open(import('./corpus-panel.ts'), ({ mountCorpusPanel }) => mountCorpusPanel({ ...panel, writable: panel.projects.length === 1 && may(panel.projects[0].id, 'write') }));
    else searchView(tab === 'context');
  }
  else if (view === 'work') open(import('./work-board.ts'), ({ mountWorkBoard }) => mountWorkBoard({ ...panel, visibility: tab === 'mine' ? 'private' : 'team', writable: id => may(id, 'write'), hold: holdTabs, filter }));
  else if (view === 'sessions') open(import('./sessions-panel.ts'), ({ mountSessions }) => { refreshLiveMemory = mountSessions({ ...panel, failure, memoryCard: card, openMemory: memory => openMemory(memoryTools(), memory), filter, showAll: () => navigate('sessions') }); });
  else if (view === 'diagnostics') {
    const section = tab as 'operations' | 'deliveries' | 'events';
    open(import('./diagnostics-panel.ts'), ({ mountDiagnostics }) => { const refresh: (manual?: boolean) => Promise<boolean> = mountDiagnostics({ ...panel, may, filter, filtered,
      openMemory: memory => openMemory(memoryTools(), memory) }, section);
      // «Entregas» is read again by itself; the other two, when the person asks («Actualizar vista»), without drawing the view from scratch.
      if (section === 'deliveries') refreshLiveMemory = refresh; else refreshView = () => refresh(true); });
  }
  else if (tab === 'trash') {
    const heard = toWhoeverAsked();
    open(import('./trash-panel.ts'), ({ mountTrash }) => { refreshView = mountTrash({ target: content, api, signal, projects: inView(), category, capabilities, announce: heard, openMemory: memory => openMemory(memoryTools(), memory) }); });
  }
  else refreshLiveMemory = mountMemory({ ...panel, filter, filtered, memoryCard: card, openDocument: detailsDialog }, tab as 'memories' | 'rules' | 'documents');
}
const anotherAccount = 'En este navegador ha entrado otra cuenta. Esta página es ahora la suya.';
/** The projects of this person have changed while something else is on the page: reads them and draws only their list. The view and what is written in it stay. `undefined`: they are of another account. */
async function projectsRead(): Promise<Project[] | undefined> {
  const before = actor?.id; await loadIdentity(); await loadProjects();
  if (before !== actor!.id) { await projectsChanged(projectId, anotherAccount); return undefined; }
  drawProjects(); drawCategories(); return projects;
}
/** The projects of this person have changed: the menu too. Draws the portal in `id`, if it can still be entered. `false`: the person went to another view meanwhile, and nothing is drawn. */
async function projectsChanged(id: string, message: Sentence): Promise<boolean> {
  const { signal } = controller; await loadIdentity(); if (signal.aborted) return false; await loadProjects(); if (signal.aborted) return false;
  projectId = projects.find(p => p.id === id)?.id ?? ''; category = ''; const tabs = tabsOf(view, capabilities); tab = (tabs.find(item => item.id === tab) ?? tabs[0])?.id ?? '';
  writeUrl(true); shell(); announce(message); main.focus(); return true;
}
function projectView(): void {
  if (tab === 'keys') { accessView('keys'); return; }
  if (tab === 'share') {
    open(import('./members-panel.ts'), ({ mountMembers }, signal) => mountMembers({ target: content, api, signal, capabilities, actorId: actor!.id, projects, projectId, moved: projectsChanged, go: navigate,
      reload: async () => {
        const before = actor!.id; await loadIdentity(); await loadProjects();
        // Another account signed in from another tab: what this page says is of the one before, «Tú» included.
        if (!signal.aborted && actor!.id !== before) await projectsChanged(projectId, anotherAccount);
        return { capabilities, projects };
      } }));
    return;
  }
  if (tab === 'connect') { open(import('./agent-panel.ts'), ({ mountConnect }) => mountConnect({ target: content, capabilities, projects, projectId, go: navigate })); return; }
  open(import('./project-panel.ts'), ({ mountCapture }, signal) => {
    mountCapture({ target: content, api, signal, capabilities, projects, projectId, failure, go: navigate, actorId: actor!.id, moved: projectsChanged, read: projectsRead, announce });
  });
}
function accessView(section: 'keys' | 'users'): void {
  controller.signal.addEventListener('abort', () => protectNavigation(false), { once: true });
  open(import('./access-panel.ts'), ({ mountKeys, mountUsers }, signal) => (section === 'keys' ? mountKeys : mountUsers)({ target: content, api, capabilities, signal, actorId: actor!.id, projects, projectId, protectNavigation, only: section === 'keys' && filter ? filter : undefined, showAll: () => navigate('project', 'keys'), everywhere: () => selectProject(''),
    signedOut: () => { api.clearSession(); actor = undefined; showLogin(); } }));
}
function activityView(): void {
  const signal = controller.signal; const selected = projectId;
  const bar = el('section', 'activity-bar'); bar.setAttribute('aria-label', 'Actividad en vivo');
  bar.dataset.state = 'connecting'; const status = el('span', 'hint', 'Conectando actividad en vivo…'); const news = el('span', 'activity-news');
  news.setAttribute('role', 'status'); const update = button('Actualizar vista', async () => {
    const again = refreshLiveMemory ? refreshLiveMemory(true) : refreshView?.(); if (!again) { renderView(false); return; }
    if (await again && !signal.aborted) { news.textContent = ''; update.hidden = true; }
  }, 'button secondary'); update.hidden = true;
  const reconnect = button('Reconectar actividad', () => follow(() => feed.connect()), 'button secondary'); reconnect.hidden = true;
  const follow = (go: () => void) => { try { reconnect.hidden = true; go(); } catch { status.textContent = 'La actividad en vivo no está disponible en este navegador.'; reconnect.hidden = false; } };
  let timer: ReturnType<typeof setTimeout> | undefined;
  /** The view is behind: a list is read again by itself, a moment later so that several events are one reading; the others wait for the person. */
  const behind = (said: string, done: string) => { if (signal.aborted) return; news.textContent = said; update.hidden = false;
    if (refreshLiveMemory) { if (timer) clearTimeout(timer); timer = setTimeout(async () => {
      if (signal.aborted) return; news.textContent = `${said}. Actualizando memoria…`;
      const updated = await refreshLiveMemory?.(); if (signal.aborted) return;
      news.textContent = updated ? done : `${said}. Vuelve a actualizar la lista.`; update.hidden = !!updated;
    }, 250); }
  };
  const feed = new ActivitySubscription({ api, projectId: selected, signal, initialCursor: activityCursors.get(selected), saveCursor: cursor => activityCursors.set(selected, cursor),
    // Checking stream access must not renew the CSRF token underneath an
    // in-flight form submission. This authenticated read rechecks the session.
    refreshIdentity: () => api.request('/v1/projects?view=summary', 'GET', undefined, signal),
    state: (value, code, error) => {
      if (signal.aborted) return; bar.dataset.state = value;
      status.textContent = value === 'limited' ? formatError(error)
        : value === 'live' ? 'Actividad en vivo conectada'
        : value === 'connecting' ? 'Conectando actividad en vivo…'
        : value === 'reconnecting' ? 'Reconectando actividad…'
        : value === 'paused' ? 'Actividad en pausa mientras esta pestaña no se ve.'
        : code === 'unauthorized' || code === 'forbidden' || code === 'not_found' ? 'Se ha detenido la actividad. Revisa tu sesión o el acceso al proyecto.'
        : 'La actividad está desconectada. Puedes reconectarla.';
      reconnect.hidden = value !== 'stopped';
    },
    own: () => { if (!signal.aborted) memoryTools().changed(); },
    missed: () => behind('Puede haber actividad nueva', 'Memoria actualizada'),
    receive: () => behind('Hay actividad nueva', 'Memoria actualizada con la actividad recibida') });
  signal.addEventListener('abort', () => { if (timer) clearTimeout(timer); }, { once: true });
  bar.append(status, news, update, reconnect); main.insertBefore(bar, content);
  document.addEventListener('visibilitychange', () => { if (document.hidden) feed.hide(); else feed.show(); }, { signal });
  if (document.hidden) feed.hide(true); else follow(() => feed.connect());
}
function mapView(): void {
  const form = el('form', 'panel'); const query = field(form, 'Buscar en el mapa', { name: 'map-query', type: 'search', max: 4000, hint: 'Opcional. El proyecto y la categoría seleccionados en la barra lateral delimitan el mapa.' });
  const layerField = el('fieldset', 'layers'); layerField.append(el('legend', '', 'Contenido del mapa'));
  const layers = (Object.keys(layerNames) as Layer[]).map(layer => ({ layer, input: check(layerField, layerNames[layer], true) }));
  chooseProjects(form); form.append(layerField); const tags = field(form, 'Etiquetas del mapa', { name: 'map-tags', multiline: true, hint: 'Una etiqueta por línea. Puedes dejarlo vacío para incluir todas.' });
  submitButton(form, 'Aplicar al mapa'); const target = el('section', 'memory-map'); target.setAttribute('aria-label', 'Mapa del conocimiento'); content.append(form, target);
  const viewSignal = controller.signal; let mapController: AbortController | undefined; let generation = 0;
  viewSignal.addEventListener('abort', () => mapController?.abort(), { once: true });
  const asked = (): SearchInput => ({ project_ids: scope(), q: query.value, layers: layers.filter(l => l.input.checked).map(l => l.layer), categories: category ? [category] : [], tags: lines(tags.value), limit: 100 });
  const draw = async (again?: SearchInput) => {
    mapController?.abort(); mapController = new AbortController(); const signal = mapController.signal; const current = ++generation;
    const pending = projectId ? undefined : wide.ready(); if (pending) { target.replaceChildren(el('p', 'loading', 'Preparando el mapa integrado…')); await pending; if (viewSignal.aborted || signal.aborted || current !== generation) return; }
    const input = again ?? asked();
    if (!input.layers.length) { failure(target, new Error('Selecciona al menos una capa para el mapa.')); return; }
    if (!input.project_ids.length) { failure(target, new Error('Elige al menos un proyecto para el mapa.')); return; }
    target.replaceChildren(el('p', 'loading', 'Preparando el mapa integrado…'));
    try {
      const { mountMemoryMap } = await import('./memory-map.ts');
      if (viewSignal.aborted || signal.aborted || current !== generation) return;
      mountMemoryMap({ target, api, input, signal, announce, openSource: node => {
        if (!node.ref) return;
        const memory = memoryOf(node.ref, node.name); if (memory) { openMemory(memoryTools(), memory); return; }
        detailsDialog({ ref: node.ref, item_id: node.id, title: node.name, project_id: node.project_id,
          layer: node.type === 'document' ? 'documental' : node.type === 'memory' ? 'episodic' : 'temporal', excerpt: '', version: 0,
          validation_status: node.validation_status ?? 'unknown', source: node.source });
      } });
    } catch (error) { if (!signal.aborted && !viewSignal.aborted) failure(target, error, () => draw(input)); }
  };
  form.addEventListener('submit', event => { event.preventDefault(); void draw(); }); void draw();
}
/** The categories of the projects in view, and the one that is asked for even if no project says it. */
function categoryChoices(asked: string): [string, string][] {
  const known = new Set(inView().flatMap(p => p.categories ?? [])); if (asked) known.add(asked);
  return [['', 'Todas las categorías'], ...[...known].sort((a, b) => a.localeCompare(b, 'es')).map((name): [string, string] => [name, name])];
}
function emptyDraft(): Draft { return { q: '', layers: Object.keys(layerNames) as Layer[], category, tags: '', budget: '', from: '', to: '' }; }
const budgets: [string, string][] = [['', 'Textos enteros, hasta 12.000 caracteres'], ...[1000, 2000, 4000, 8000].map((size): [string, string] => [String(size), `Hasta ${size.toLocaleString('es')} tokens`])];
function searchView(contextMode: boolean): void {
  const kept = draft ?? emptyDraft();
  const form = el('form', 'search-panel panel'); const searchLine = el('div', 'search-line');
  const query = field(searchLine, '¿Qué necesitas resolver?', { name: 'q', type: 'search', value: kept.q, max: 4000, required: true, hint: 'Describe la tarea, una decisión o el problema que quieres evitar.' });
  const go = submitButton(form, contextMode ? 'Preparar contexto para la tarea' : 'Buscar'); searchLine.append(go); form.prepend(searchLine);
  const filters = el('div', 'search-filters'); const layerField = el('fieldset', 'layers'); layerField.append(el('legend', '', 'Capas de conocimiento'));
  const chosen = (Object.keys(layerNames) as Layer[]).map(layer => ({ layer, input: check(layerField, layerNames[layer], kept.layers.includes(layer)) })); filters.append(layerField);
  const details = el('details', 'advanced-filters'); details.append(el('summary', '', 'Categoría y etiquetas'));
  const cat = field(details, 'Categoría', { name: 'category', value: kept.category, choices: categoryChoices(kept.category) }); const note = el('div'); details.append(note);
  const tags = field(details, 'Etiquetas', { name: 'tags', multiline: true, value: kept.tags, hint: 'Una etiqueta por línea. Las comas y las comillas forman parte de la etiqueta.' }); filters.append(details); form.append(filters);
  const budget = contextMode && capabilities.features?.usage ? field(form, 'Cuánto puede ocupar', { name: 'budget', value: kept.budget, choices: budgets, hint: 'Con un límite recibes una lista corta de lo reciente, lo validado y lo relevante. El agente abre en Kairos lo que necesite.' }) : undefined;
  drawCategories = () => { const chosen = cat.value; cat.replaceChildren(...categoryChoices(chosen).map(([value, text]) => { const option = el('option', '', text); option.value = value; return option; })); cat.value = chosen; const held = !!note.querySelector('button') && note.querySelector('button') === document.activeElement; note.replaceChildren(...categoryNote()); if (held) cat.focus(); };
  note.replaceChildren(...categoryNote()); whenUnfolded(details, () => { void needCategories(); });
  details.open = !!kept.tags;
  const dates = !contextMode && capabilities.features?.search_dates ? el('fieldset', 'search-dates') : undefined; const dateNote = el('p', 'form-status'); dateNote.setAttribute('role', 'status');
  if (dates) dates.append(el('legend', '', 'Fecha de la memoria'));
  const from = dates && field(dates, 'Desde', { name: 'from', type: 'date', value: kept.from }); const to = dates && field(dates, 'Hasta', { name: 'to', type: 'date', value: kept.to }); if (dates) { for (const day of [from, to]) (day as HTMLInputElement).max = '9999-12-31'; dates.append(dateNote); filters.append(dates); }
  const sayDates = () => { dateNote.textContent = from?.value || to?.value ? 'Los documentos no tienen fecha, así que no salen con este filtro.' : ''; }; from?.addEventListener('input', sayDates); to?.addEventListener('input', sayDates); sayDates();
  chooseProjects(filters);
  keepDraft = () => { draft = { q: query.value, layers: chosen.filter(c => c.input.checked).map(c => c.layer), category: cat.value, tags: tags.value, budget: budget?.value ?? kept.budget, from: from?.value ?? kept.from, to: to?.value ?? kept.to }; };
  const actions = el('div', 'search-actions');
  const reset = button('Limpiar filtros', () => { searchController?.abort(); query.value = ''; cat.value = ''; tags.value = ''; if (budget) budget.value = ''; if (from) from.value = ''; if (to) to.value = ''; sayDates(); chosen.forEach(c => c.input.checked = true); result.replaceChildren(); start(); query.focus(); }, 'button quiet'); actions.append(reset); form.append(actions);
  const result = el('section', 'results'); result.setAttribute('aria-label', 'Resultados de recuperación'); content.append(form, result);
  const start = () => contextMode ? empty(result, 'Prepara la tarea con lo que ya sabes', 'Describe lo que vas a hacer y Kairos reúne en un texto las decisiones, los errores conocidos y sus fuentes.')
    : empty(result, 'Busca en tu conocimiento', 'Busca memoria, documentos y hechos. Cada resultado conserva su origen y su estado de validación.');
  start();
  let searchController: AbortController | undefined; let request = 0;
  controller.signal.addEventListener('abort', () => searchController?.abort(), { once: true });
  const asked = (): SearchInput => ({ project_ids: scope(), q: query.value, layers: chosen.filter(c => c.input.checked).map(c => c.layer), categories: cat.value ? [cat.value] : [], tags: lines(tags.value), limit: FIRST_HITS, ...(budget?.value ? { max_tokens: Number(budget.value) } : {}),
    ...(from?.value ? { occurred_from: startOf(from.value) } : {}), ...(to?.value ? { occurred_to: endOf(to.value) } : {}), ...(!contextMode && capabilities.features?.search_highlight ? { highlight: true } : {}) });
  const run = async (again?: SearchInput) => {
    searchController?.abort(); searchController = new AbortController(); const signal = searchController.signal; const requestId = ++request;
    if ([from, to].some(day => day?.value && Number.isNaN(Date.parse(`${day.value}T00:00:00`)))) { failure(result, new Error('Revisa las fechas: el año lleva cuatro cifras.')); return; }
    let input = again ?? asked();  // what was asked when it was sent: the wait changes only where
    const pending = projectId ? undefined : wide.ready(); if (pending) { result.replaceChildren(el('p', 'loading', 'Buscando en las capas seleccionadas…')); await pending; if (signal.aborted || requestId !== request) return; input = { ...input, project_ids: scope() }; }
    if (!input.layers.length) { result.replaceChildren(); failure(result, new Error('Selecciona al menos una capa de conocimiento.')); return; }
    if (!input.project_ids.length) { failure(result, new Error('Elige al menos un proyecto donde buscar.')); return; }
    if (input.occurred_from && input.occurred_to && input.occurred_from > input.occurred_to) { failure(result, new Error('La fecha «Desde» es posterior a la de «Hasta».')); return; }
    result.setAttribute('aria-busy', 'true'); result.replaceChildren(el('p', 'loading', contextMode ? 'Preparando contexto con fuentes…' : 'Buscando en las capas seleccionadas…'));
    go.disabled = true;
    try {
      const response = await api.request<SearchResult | ContextResult>(contextMode ? '/v1/context' : '/v1/search', 'POST', contextMode && !input.max_tokens ? { ...input, max_chars: 12000 } : input, signal);
      if (signal.aborted || requestId !== request) return;
      if (!Array.isArray(response.items)) throw new MemoryApiError(502, 'invalid_response');
      const shared = contextMode ? (response as ContextResult).budget : undefined;
      result.replaceChildren(); const summary = el('div', 'results-heading'); summary.append(el('h2', '', contextMode ? 'Contexto para tu tarea' : 'Fuentes recuperadas')); if (!shared) summary.append(el('span', 'result-count', `${hits(response.items.length)} recibido${response.items.length === 1 ? '' : 's'}`)); result.append(summary);
      backendStatus(result, response.backends, response.partial);
      if (contextMode) {
        const responseContext = response as ContextResult;
        const advice = el('div', 'callout'); advice.append(el('strong', '', 'Comprueba la evidencia antes de aplicar un aprendizaje'), el('p', '', 'Observado y sin validar describen experiencias, no reglas aprobadas. Una corrección puede sustituir información anterior.'));
        for (const warning of responseContext.warnings ?? []) {
          const { said, about } = contextWarning(warning); const line = el('p', '', said); if (about) line.append(isolated(response.items.find(hit => hit.ref === about)?.title || about)); advice.append(line);
        }
        result.append(advice);
        if (responseContext.context) result.append(contextText(responseContext.context, shared ? budgetSaid(shared, !!responseContext.truncated) : []));
      }
      if (shared ? !(response as ContextResult).context : !response.items.length) empty(result, 'No hay coincidencias', 'Prueba otra descripción, amplía las capas o revisa el proyecto seleccionado.');
      else { for (const hit of response.items) result.append(hitCard(hit)); if (!contextMode) offerMore(input, response.items, signal); }
      announce(`${shared ? `Contexto preparado: unos ${shared.estimated_tokens.toLocaleString('es')} tokens` : hits(response.items.length)}${response.partial ? '. Hay capas no disponibles.' : '.'}`);
    } catch (e) { if (!signal.aborted) failure(result, e, () => run(input)); }
    finally { if (requestId === request) { go.disabled = false; result.setAttribute('aria-busy', 'false'); } }
  };
  /** The rest of the same question, below what is already seen, which does not move. The question is the one of what is on the screen, not what the form says now. */
  function offerMore(input: SearchInput, seen: Hit[], signal: AbortSignal): void {
    if (seen.length < FIRST_HITS) return;
    const foot = el('div', 'results-more'); const status = el('p', 'form-status'); status.setAttribute('role', 'status');
    const more = button('Ver más', async () => {
      more.disabled = true; status.textContent = 'Buscando más…';
      try {
        const answer = await api.request<SearchResult>('/v1/search', 'POST', { ...input, limit: MOST_HITS }, signal); if (signal.aborted) return;
        if (!Array.isArray(answer.items)) throw new MemoryApiError(502, 'invalid_response');
        const known = new Set(seen.map(placeOf)); const added = answer.items.filter(hit => !known.has(placeOf(hit))).slice(0, MOST_HITS - seen.length); const cards = added.map(hitCard);
        for (const card of cards) result.insertBefore(card, foot); more.remove(); const total = seen.length + added.length; const count = result.querySelector('.result-count'); if (count) count.textContent = `${hits(total)} recibidos`;
        status.textContent = `${added.length ? `${hits(added.length)} más.` : 'No hay más resultados.'}${total >= MOST_HITS ? ` ${MOST_HITS} es el máximo: concreta la búsqueda para ver otros.` : ''}`;
        const next = cards[0]?.querySelector<HTMLElement>('.title-button'); if (!next) status.tabIndex = -1; (next ?? status).focus();  // the button that had it is gone
      } catch (error) { if (!signal.aborted) { more.disabled = false; status.textContent = formatError(error); } }
    }, 'button secondary'); foot.append(more, status); result.append(foot);
  }
  form.addEventListener('submit', e => { e.preventDefault(); void run(); });
  refreshView = async () => { if (request) await run(); return true; };
}
const FIRST_HITS = 20; const MOST_HITS = 100;
const hits = (count: number) => `${count} resultado${count === 1 ? '' : 's'}`;
/** A hit is the same one in two answers by its place, not by its version: it may have been corrected between them. */
const placeOf = (hit: Hit) => `${hit.layer}\n${hit.project_id}\n${hit.item_id}`;
/** A day of the calendar of who searches, whole: from its first moment to its last. */
const startOf = (date: string) => new Date(`${date}T00:00:00`).toISOString();
const endOf = (date: string) => new Date(`${date}T23:59:59.999`).toISOString();
/** A text in pieces, with the ones that matched marked. Each one goes in as text: nothing of a memory becomes markup. */
function inPieces(target: HTMLElement, pieces: Piece[]): HTMLElement { target.append(...pieces.map(({ text: said, match }) => el(match ? 'mark' : 'span', '', said))); return target; }
const groupNames: [ContextGroup, string][] = [['recent', 'Reciente'], ['validated', 'Validado'], ['relevant', 'Relevante para tu tarea']];
/** The limit is of the whole answer that an agent receives; what is copied here is only its text, which is what the groups share. */
function budgetSaid({ max_tokens: most, estimated_tokens: taken, split }: ContextBudget, cut: boolean): HTMLElement[] {
  const size = (tokens: number) => tokens.toLocaleString('es'); const shares = el('ul', 'evidence');
  for (const [group, name] of groupNames) { const { items, tokens } = split[group]; shares.append(el('li', '', `${name}: ${items ? `${size(items)} (unos ${size(tokens)} tokens)` : 'nada'}`)); }
  const text = groupNames.reduce((sum, [group]) => sum + split[group].tokens, 0);
  return [el('p', '', `Con los avisos que recibe un agente, la respuesta entera ocupa unos ${size(taken)} tokens de los ${size(most)} que has elegido. Lo que copias aquí son unos ${size(text)}:`), shares, ...(cut ? [el('p', 'callout', 'No ha cabido todo. Elige más espacio o concreta más la tarea.')] : [])];
}
/** The text to take to an agent. The browser gives the clipboard only to a page with HTTPS or of the same computer: without it, the text is left selected. */
function contextText(value: string, about: HTMLElement[]): HTMLElement {
  const box = el('section', 'context-text panel'); const words = el('pre', 'prose', value); const said = el('p', 'form-status'); said.setAttribute('role', 'status');
  const copy = button('Copiar', async () => {
    try { await navigator.clipboard.writeText(value); said.textContent = 'Contexto copiado.'; }
    catch { getSelection()?.selectAllChildren(words); said.textContent = 'No se ha podido copiar solo. El texto está seleccionado: usa Copiar en tu navegador.'; }
  }, 'button primary'); copy.setAttribute('aria-label', 'Copiar el contexto');
  const heading = el('div', 'results-heading'); heading.append(el('h3', '', 'Contexto recuperado'), copy); box.append(heading, said, ...about, words); return box;
}
function backendStatus(parent: HTMLElement, backends: SearchResult['backends'] = {}, partial = false): void {
  const row = el('div', 'backend-status');
  for (const [name, value] of Object.entries(backends ?? {})) row.append(badge(text(value.status, 'unknown'), `${layerName(name)}: `, answerName));
  if (partial) row.append(el('span', 'partial-label', 'Resultados parciales · alguna capa no ha respondido')); if (row.childNodes.length) parent.append(row);
}
function source(parent: HTMLElement, sourceValue: unknown): void {
  if (!sourceValue || typeof sourceValue !== 'object') return;
  const s = sourceValue as Row; const uri = text(s.uri); if (!uri) return;
  const row = el('p', 'source-line'); row.append(el('span', 'muted', 'Fuente: ')); // text, never a link: whoever wrote the memory chose the address
  if (s.label) row.append(isolated(text(s.label)), el('span', '', ' · ')); row.append(isolated(uri));
  if (s.sha256) row.append(el('span', 'source-hash', ` · SHA-256 ${text(s.sha256)}`)); parent.append(row);
}
function hitCard(hit: Hit): HTMLElement {
  const card = el('article', 'result-card'); const meta = el('div', 'card-meta'); meta.append(badge(hit.layer, layerNames[hit.layer] ? '' : 'Capa: ')); meta.firstElementChild!.textContent = layerNames[hit.layer] ?? hit.layer;
  meta.append(el('span', '', projects.find(p => p.id === hit.project_id)?.title ?? hit.project_id), badge(hit.validation_status), el('span', '', `Versión ${hit.version}`)); if (hit.superseded) meta.append(badge('superseded')); if (hit.occurred_at) meta.append(el('span', '', date(hit.occurred_at))); card.append(meta);
  const memory = memoryOf(hit.ref, hit.title) ?? (hit.layer === 'episodic' ? { project_id: hit.project_id, item_id: hit.item_id, title: hit.title } : undefined);
  const title = el('h3'); title.append(button(hit.title || 'Sin título', () => memory ? openMemory(memoryTools(), memory) : detailsDialog(hit), 'title-button'));
  const found = hit.highlight; if (found?.title.length) { const heading = title.querySelector('.title-button') as HTMLElement; heading.replaceChildren(); inPieces(heading, found.title); }
  const excerpt = found?.text.length ? inPieces(el('p', 'excerpt'), [...(found.before ? [{ text: '… ' }] : []), ...found.text, ...(found.after ? [{ text: ' …' }] : [])]) : el('p', 'excerpt', hit.excerpt); card.append(title, excerpt);
  if (hit.category || hit.tags?.length) { const tags = el('div', 'tags'); if (hit.category) tags.append(el('span', 'category-label', hit.category)); for (const tag of hit.tags ?? []) tags.append(el('span', 'tag', tagName(tag))); card.append(tags); }
  source(card, hit.source); return card;
}
function detailsDialog(hit: Hit): void {
  const { dialog: d, body } = dialog(hit.title || 'Detalle de la fuente'); const abort = new AbortController(); d.addEventListener('close', () => abort.abort(), { once: true });
  const retrieve = async () => {
    body.replaceChildren(el('p', 'loading', 'Abriendo la fuente…'));
    try {
      const response = await api.request<{ items: Row[]; truncated?: boolean }>('/v1/details', 'POST', { refs: [hit.ref], max_chars: 16000 }, abort.signal);
      if (abort.signal.aborted) return; body.replaceChildren(); const items = rows(response);
      if (!items.length) { empty(body, 'Fuente no disponible', 'Puede haber cambiado de versión o haber sido retirada. Vuelve a buscar.'); return; }
      for (const raw of items) { const item = payload(raw); body.append(badge(text(item.validation_status, hit.validation_status)), el('p', 'hint', `${text(item.project_id, hit.project_id)} · Versión ${text(item.version, String(hit.version))}`));
        if (item.superseded) body.append(el('p', 'callout', 'Esta versión fue sustituida. Consulta la corrección vigente antes de aplicarla.'));
        for (const [key, label] of [['problem', 'Problema observado'], ['correction', 'Corrección'], ['content', 'Contenido']] as const) if (item[key]) body.append(el('h3', '', label), el('pre', 'prose', text(item[key])));
        const evidence = list(item.evidence); body.append(el('h3', '', 'Evidencia')); if (evidence.length) { const ul = el('ul', 'evidence'); evidence.forEach(e => ul.append(el('li', '', e))); body.append(ul); } else body.append(el('p', 'muted', 'No hay evidencia adjunta a este resultado.'));
        source(body, item.source ?? hit.source);
      }
      if (response.truncated) body.append(el('p', 'callout', 'Se ha alcanzado el límite de detalle de esta consulta. El contenido mostrado es parcial.'));
      if (hit.layer === 'documental' && hit.version > 0 && may(hit.project_id, 'publish') && may(hit.project_id, 'validate')) body.append(button('Retirar este documento', () => removeDocumentDialog(hit), 'button quiet danger'));
    } catch (e) { if (!abort.signal.aborted) failure(body, e, retrieve); }
  }; void retrieve();
}
function publishDialog(): void {
  const { dialog: d, body, status } = dialog('Publicar un documento', 'Publica una fuente validada en el espacio gestionado de este proyecto. Su recepción y su indexación se comprueban por separado.');
  const allowed = projects.filter(publishes);
  const form = el('form'); const fields = el('fieldset', 'form-fields');
  const project = field(fields, 'Proyecto', { name: 'document_project', required: true, value: projectId || allowed[0].id, choices: allowed.map(p => [p.id, p.title]) });
  const title = field(fields, 'Título', { name: 'document_title', required: true, max: 500 });
  const contentField = field(fields, 'Contenido', { name: 'document_content', required: true, multiline: true, max: 200000 });
  const origin = field(fields, 'Referencia de origen', { name: 'document_source', required: true, max: 2000 });
  fields.append(el('p', 'hint', 'La huella de la fuente se calcula a partir del contenido que envías. Conserva la referencia al documento original.'));
  const categoryField = field(fields, 'Categoría', { name: 'document_category', max: 200, value: category });
  const tags = field(fields, 'Etiquetas', { name: 'document_tags', multiline: true, hint: 'Una etiqueta por línea.' });
  const evidence = field(fields, 'Evidencia de validación', { name: 'document_evidence', required: true, multiline: true, hint: 'Una referencia por línea. La validación conserva la identidad de quien publica.' });
  form.append(fields); const send = submitButton(form, 'Publicar documento'); body.append(form);
  let snapshot: { project: string; document: Row } | undefined; let busy = false; let completed = false;
  pendingWhile(d, () => busy || !!snapshot && !completed); d.addEventListener('cancel', e => { if (busy || (snapshot && !completed && !confirm('La publicación aún no está confirmada. Comprueba sus operaciones antes de crear otra. ¿Cerrar el formulario?'))) e.preventDefault(); });
  form.addEventListener('submit', async e => { e.preventDefault(); send.disabled = true; busy = true;
    try {
      if (!snapshot) {
        const refs = lines(evidence.value); if (!refs.length) throw new Error('Añade evidencia de la validación.');
        const hash = [...new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(contentField.value)))].map(byte => byte.toString(16).padStart(2, '0')).join('');
        snapshot = { project: project.value, document: { document_id: crypto.randomUUID(), version: 1, title: title.value, content: contentField.value,
          category: categoryField.value, tags: lines(tags.value), source: { uri: origin.value, sha256: hash }, validation: { status: 'validated', evidence: refs, validated_by: actor!.id } } };
      }
      fields.disabled = true; status.textContent = 'Enviando documento…';
      const receipt = await api.request<Row>(`/v1/projects/${encodeURIComponent(snapshot.project)}/documents`, 'POST', snapshot.document);
      if (receipt.item_id !== snapshot.document.document_id || receipt.version !== 1 || !Array.isArray(receipt.jobs)) throw new MemoryApiError(502, 'invalid_receipt');
      completed = true; send.hidden = true; status.textContent = `Documento recibido · ${receipt.jobs.length} trabajos asociados.${whereToCheck()}`;
      operationsButton(d, body); memoryTools().changed();
    } catch (error) { status.textContent = formatError(error); if (snapshot) { send.textContent = 'Reintentar la misma publicación'; status.textContent += ` Se conserva el documento ${text(snapshot.document.document_id)} con la versión 1.`; } send.disabled = false; }
    finally { busy = false; }
  });
}
/** What follows a write is seen in the operations, and only the administrator has them. */
function whereToCheck(): string { return canOpenDiagnostics(capabilities) ? ' Comprueba su estado en Diagnóstico › Operaciones.' : ' El servidor la procesa en segundo plano.'; }
function operationsButton(d: HTMLDialogElement, body: HTMLElement): void {
  if (canOpenDiagnostics(capabilities)) body.append(button('Ver operaciones', () => { d.close(); navigate('diagnostics', 'operations'); }, 'button secondary'));
}
function removeDocumentDialog(hit: Hit): void {
  const { dialog: d, body, status } = dialog('Retirar documento', 'La fuente se excluye de las lecturas centrales y se registra su retirada de los destinos gestionados. No va a la papelera: para que vuelva, hay que publicarlo otra vez.');
  body.append(el('p', '', hit.title), el('p', 'hint', `Proyecto ${hit.project_id} · Nueva versión ${hit.version + 1}`));
  let asked = false; pendingWhile(d, () => asked && !remove.hidden);
  const remove = button('Confirmar retirada', async () => { remove.disabled = asked = true;
    try { await api.request(`/v1/projects/${encodeURIComponent(hit.project_id)}/documents/${encodeURIComponent(hit.item_id)}?version=${hit.version + 1}`, 'DELETE');
      remove.hidden = true; status.textContent = 'Retirada recibida.' + whereToCheck(); memoryTools().changed();
    } catch (error) { asked = unanswered(error); status.textContent = formatError(error); remove.textContent = 'Reintentar la misma retirada'; remove.disabled = false; }
  }, 'button danger'); body.append(remove);
}

/** The session of what a person writes here, where no agent opened one: theirs, of today. A session belongs to one agent, so it cannot be the same for all. */
function portalSession(author: string): string { const now = new Date(); const two = (part: number) => String(part).padStart(2, '0'); return `portal-${author}-${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`; }
function memoryDialog(existing?: Row, rule = false, saved?: () => void): void {
  const editing = !!existing; const opened = existing ? payload(existing) : undefined;
  /** The version that this form follows: the one that was opened or, if somebody wrote another one meanwhile, that one. */
  let base = opened;
  const { dialog: d, body, status } = dialog(editing ? 'Corregir memoria' : rule ? 'Nueva regla del proyecto' : 'Nueva memoria', rule ? 'Guarda una guía con procedencia. Su validación exige permiso y evidencia; el texto no se ejecuta como una instrucción.' : 'Guarda una experiencia con su origen. El registro de una nota no la convierte en conocimiento aprobado.');
  const form = el('form', 'memory-form'); const fields = el('fieldset'); fields.className = 'form-fields';
  const allowed = projects.filter(p => may(p.id, 'write'));
  const project = field(fields, 'Proyecto', { name: 'project', required: true, value: text(existing?.project_id, projectId || allowed[0]?.id), choices: allowed.map(p => [p.id, p.title]) });
  if (editing) project.disabled = true;
  const title = field(fields, 'Título', { name: 'title', required: true, value: text(opened?.title), max: 500 });
  const contentField = field(fields, 'Contenido y contexto aplicable', { name: 'content', required: true, multiline: true, value: text(opened?.content), max: 100000 });
  fields.append(el('p', 'hint', 'Puedes marcar fragmentos como <private>…</private>. El servidor oculta esos fragmentos y aplica sus reglas de detección antes de guardar o procesar; revisa siempre el texto porque no identifica todos los datos sensibles. El formulario permanece en la memoria de esta página hasta el envío.'));
  // The rest already has a value. None is `required`: the browser cannot point at a field that is folded.
  const advanced = el('details', 'form-advanced'); advanced.open = editing; advanced.append(el('summary', '', 'Avanzado')); fields.append(advanced); const author = actor?.username ?? actor?.id ?? 'portal';
  const type = field(advanced, 'Tipo de memoria', { name: 'event_type', value: text(opened?.event_type, 'note'), choices: [['note', 'Nota'], ['learning', 'Aprendizaje'], ['correction', 'Corrección'], ['summary', 'Resumen de sesión']] });
  const row = el('div', 'field-grid'); const session = field(row, 'Sesión de origen', { name: 'session_id', max: 200, value: text(opened?.session_id, portalSession(author)) });
  const agent = field(row, 'Agente o autor', { name: 'agent_id', max: 200, value: text(opened?.agent_id, author) }); advanced.append(row);
  const problem = field(advanced, 'Problema observado', { name: 'problem', multiline: true, max: 10000, value: text(opened?.problem) });
  const correction = field(advanced, 'Corrección o decisión', { name: 'correction', multiline: true, max: 10000, value: text(opened?.correction) });
  const evidence = field(advanced, 'Evidencia', { name: 'evidence', multiline: true, value: list(opened?.evidence).join('\n'), hint: 'Una referencia por línea: prueba, incidencia o fuente que permite comprobar el aprendizaje.' });
  const validation = field(advanced, 'Estado de validación', { name: 'validation_status', choices: [] });
  const offerStates = () => {
    const chosen = validation.value || text(base?.validation_status, 'unverified'); const states = ['unverified', 'observed', ...(may(project.value, 'validate') ? ['validated'] : [])];
    validation.replaceChildren(...states.map(state => { const option = el('option', '', statusName(state)); option.value = state; return option; }));
    validation.value = states.includes(chosen) ? chosen : 'unverified';
  };
  project.addEventListener('change', offerStates); offerStates(); givenNow(validation);
  const cat = field(advanced, 'Categoría', { name: 'category', max: 200, value: editing ? text(opened?.category) : category });
  const tags = field(advanced, 'Etiquetas', { name: 'tags', multiline: true, value: withoutCapture(list(opened?.tags)).join('\n'), hint: 'Una etiqueta por línea. Conserva comas, comillas y acentos.' });
  const sourceOf = (memory?: Row) => memory?.source && typeof memory.source === 'object' ? memory.source as Row : {};
  const uri = field(advanced, 'Referencia de origen', { name: 'source_uri', max: 2000, value: text(sourceOf(opened).uri), hint: 'URL o identificador de la fuente. No se ejecuta ni se interpreta como una instrucción.' });
  const closed = new AbortController(); d.addEventListener('close', () => closed.abort(), { once: true });
  const replaced = memoryPicker(advanced, { api, signal: closed.signal, may, project: () => project.value, value: text(opened?.supersedes), title: text(existing?.supersedes_title), except: text(existing?.item_id),
    label: 'Memoria que corrige (opcional)', hint: 'Busca la memoria anterior por su título o su texto. La nueva la sustituye.' }); const supersedes = replaced.input;
  project.addEventListener('change', () => { supersedes.value = ''; replaced.draw(); });
  let number = Number(existing?.version); const place = el('p', 'callout'); const placed = () => { place.textContent = `Elemento ${text(existing?.item_id)} · Versión actual ${number} → nueva versión ${number + 1}`; }; if (editing) { placed(); fields.append(place); }
  const policy = el('p', 'hint'); const policyText = () => { const p = projects.find(p => p.id === project.value); policy.textContent = p?.capture_mode === 'off' ? 'Captura desactivada en este proyecto. Un administrador debe activarla en Proyecto › Captura antes de guardar.' : 'La política del servidor decide qué captura admite este proyecto.'; }; project.addEventListener('change', policyText); policyText(); fields.append(policy);
  // The browser gives back the line breaks of a field in its own way: that is not a change of the text.
  const plain = (value: string, input: unknown) => input instanceof HTMLInputElement ? value.replace(/[\r\n]/g, '') : value.replace(/\r\n?/g, '\n');
  /** Each field, with its name and what it says of a version. `clash`: the person and somebody else changed it. */
  const shown: { input: typeof title; name: string; of: (memory: Row) => string; say?: (value: string) => string; clash?: boolean }[] = [
    { input: type, name: 'Tipo de memoria', of: memory => text(memory.event_type, 'note'), say: typeName }, { input: title, name: 'Título', of: memory => text(memory.title) }, { input: contentField, name: 'Contenido', of: memory => text(memory.content) },
    { input: session, name: 'Sesión de origen', of: memory => text(memory.session_id) }, { input: agent, name: 'Agente o autor', of: memory => text(memory.agent_id) },
    { input: problem, name: 'Problema observado', of: memory => text(memory.problem) }, { input: correction, name: 'Corrección o decisión', of: memory => text(memory.correction) },
    { input: evidence, name: 'Evidencia', of: memory => list(memory.evidence).join('\n') }, { input: validation, name: 'Estado de validación', of: memory => text(memory.validation_status, 'unverified'), say: statusName },
    { input: cat, name: 'Categoría', of: memory => text(memory.category) }, { input: tags, name: 'Etiquetas', of: memory => withoutCapture(list(memory.tags)).join('\n') },
    { input: uri, name: 'Referencia de origen', of: memory => text(sourceOf(memory).uri) }, { input: supersedes, name: 'Memoria que corrige', of: memory => text(memory.supersedes), say: replaced.titleOf }];
  const untouched = (input: typeof title) => !!base && plain(input.value, input) === plain(shown.find(item => item.input === input)!.of(base), input);
  const sameText = () => [title, contentField, problem, correction].every(untouched);
  /** What would be sent now. A field nobody touched goes as it was stored, not as the browser gives it back. */
  const draft = (): Payload => {
    const written = (input: typeof title, key: string) => untouched(input) ? text(base?.[key]) : input.value; const entries = (input: typeof title, stored: string[]) => untouched(input) ? stored : lines(input.value);
    const p: Payload = { title: written(title, 'title'), content: written(contentField, 'content'), category: cat.value, tags: [...new Set([...entries(tags, withoutCapture(list(base?.tags))), ...(rule ? ['kairos:rule'] : [])])], validation_status: validation.value,
      problem: written(problem, 'problem'), correction: written(correction, 'correction'), evidence: entries(evidence, list(base?.evidence)) };
    if (uri.value) p.source = untouched(uri) ? sourceOf(base) as unknown as Payload['source'] : { uri: uri.value }; // its label and its mark are of that source
    if (base?.structured && sameText()) p.structured = base.structured as Payload['structured'];
    if (supersedes.value) p.supersedes = supersedes.value;
    // A fact quotes the text it comes from: the ones the new text no longer says are left behind.
    const kept = (Array.isArray(base?.facts) ? base.facts as Row[] : []).filter(fact => text(fact.evidence_quote) && [p.content, p.problem, p.correction].join('\n').includes(text(fact.evidence_quote)));
    if (kept.length) p.facts = kept;
    return p;
  };
  let derived = existing?.derived as Parameters<typeof extractedNote>[1]; const theirs = el('div', 'their-version'); const change = el('p', 'callout text-change'); change.setAttribute('role', 'status');
  const label = () => {
    const gone = base && !keepsExtracted(base, draft()) ? extractedNote(sameText() ? 'Con este cambio' : 'Al cambiar el texto', derived) : ''; const said = [gone, base?.structured && !sameText() ? 'Su ficha estructurada describe el texto anterior: no pasa a la versión nueva.' : ''].filter(Boolean).join(' ');
    if (change.textContent !== said) change.textContent = said; send.textContent = !editing ? 'Guardar memoria' : gone && derived ? 'Guardar y retirar lo extraído' : 'Guardar siguiente versión';
  };
  form.append(fields, theirs, change); const send = submitButton(form, ''); label(); for (const { input } of shown) input.addEventListener('input', label);
  const abandon = button('Descartar intento y cerrar', () => { if (confirm('Se descartará este formulario. Si se perdió una respuesta, comprueba la memoria antes de crear otro registro.')) d.close(); }, 'button quiet'); abandon.hidden = true; form.append(abandon); body.append(form);
  // Without an answer, the live activity may say that it was stored: the form ends as if it had been answered.
  const start = () => new EventSubmission(() => { if (!d.open) return false; form.requestSubmit(); return true; });
  let submission = start(); let busy = false; d.addEventListener('close', () => submission.forget(), { once: true });
  const lacks = (input: typeof title, message: string): never => { advanced.open = true; input.focus(); throw new Error(message); };
  /** Somebody wrote the next version first: read it, and leave this form ready to be the one after. What the person did not touch takes the value of the new version, so that saving does not undo
   * what somebody else did; what both changed stays as the person wrote it, and is named with its new value. */
  async function overtaken(): Promise<string> {
    const id = text(existing?.item_id); const at = project.value;
    const [history, whole] = await Promise.allSettled([api.request<NoteVersions>(`/v1/notes/${encodeURIComponent(id)}/versions?${new URLSearchParams({ project_id: at })}`),
      api.request<{ items: Row[] }>(`/v1/projects/${encodeURIComponent(at)}/observations/get`, 'POST', { ids: [id], include_state: true })]);
    if (history.status === 'rejected') return history.reason instanceof MemoryApiError && history.reason.status === 404 ? 'Alguien ha retirado esta memoria. Copia lo que quieras conservar.' : `La memoria cambió mientras escribías y no se pudo leer la versión nueva. ${formatError(history.reason)}`;
    if (whole.status === 'rejected') return `La memoria cambió mientras escribías y no se pudo leer la versión nueva. ${formatError(whole.reason)}`;
    const now = whole.value.items[0]; if (!now) return 'Alguien ha retirado o sustituido esta memoria. Copia lo que quieras conservar.';
    if (!(Number(now.version) > number)) return '';
    number = Number(now.version); derived = history.value.derived; placed();
    const { versions } = history.value; const before = base!; const touched = new Set(shown.filter(({ input }) => !untouched(input)));
    base = { ...now, event_type: now.type, agent_id: (versions.find(version => version.version === number) ?? versions[0])?.agent_id ?? before.agent_id };
    const taken: string[] = []; const values = el('dl', 'key-dates their-values');
    for (const item of shown) {
      const value = item.of(base); const moved = plain(value, item.input) !== plain(item.of(before), item.input); const said = item.say?.(value) ?? value;
      if (!touched.has(item)) { if (moved) { item.input.value = value; givenNow(item.input); taken.push(item.say ? `${item.name} (${said})` : item.name); } continue; }
      item.clash = !untouched(item.input) && (moved || item.clash);
      if (item.clash) values.append(el('dt', '', item.name), el('dd', '', said || 'Sin valor'));
    }
    replaced.draw(); if (values.childNodes.length) advanced.open = true;
    offerStates(); if (!touched.has(shown.find(item => item.input === validation)!)) givenNow(validation); label();
    const box = el('div', 'memory-text memory-theirs'); box.hidden = true; box.append(el('h3', '', text(now.title, 'Sin título')));
    for (const [key, name] of [['problem', 'Problema'], ['correction', 'Corrección'], ['content', 'Contenido']] as const) { const said = text(now[key]); if (said) box.append(el('h3', '', name), el('pre', 'prose', said)); }
    const see = button('Ver la versión nueva', () => { box.hidden = !box.hidden; see.textContent = box.hidden ? 'Ver la versión nueva' : 'Ocultar la versión nueva'; see.setAttribute('aria-expanded', String(!box.hidden)); }, 'button secondary'); see.setAttribute('aria-expanded', 'false');
    theirs.replaceChildren(...(values.childNodes.length ? [el('p', '', 'Alguien cambió también estos campos. Si guardas, queda lo tuyo. En la versión nueva dicen:'), values] : []), see, box);
    return [`Se guardó la versión ${number} mientras escribías. Lo tuyo sigue aquí: si guardas, será la ${number + 1}.`, taken.length ? `Lo que no habías tocado se ha puesto al día: ${taken.join(', ')}.` : '',
      values.childNodes.length ? 'Antes de guardar, mira los campos que cambiasteis los dos.' : ''].filter(Boolean).join(' ');
  }
  pendingWhile(d, () => busy || !!submission.pending && !send.hidden); d.addEventListener('cancel', e => { if (busy || (submission.pending && !send.hidden && !confirm('El envío aún no está confirmado. Cerrar descarta el intento conservado en esta página. Comprueba la memoria antes de crear otro registro.'))) e.preventDefault(); });
  form.addEventListener('submit', async e => { e.preventDefault(); send.disabled = true; busy = true; status.textContent = 'Enviando memoria…';
    try {
      const receipt = await submission.submit(api, () => {
        if (projects.find(p => p.id === project.value)?.capture_mode === 'off') throw new Error('La captura está desactivada en este proyecto. Un administrador debe activarla en Proyecto › Captura antes de guardar memoria.');
        if ((type.value === 'learning' || type.value === 'correction') && (!problem.value.trim() || !correction.value.trim())) lacks(problem.value.trim() ? correction : problem, 'Indica el problema observado y su corrección para guardar un aprendizaje.');
        if (validation.value === 'validated' && !lines(evidence.value).length) lacks(evidence, 'Un aprendizaje validado necesita evidencia.');
        return createEvent({ projectId: project.value, sessionId: session.value.trim() || portalSession(author), agentId: agent.value.trim() || author, type: type.value, payload: draft(),
          itemId: editing ? text(existing?.item_id) : undefined, version: editing ? number + 1 : 1 });
      });
      // From the card, the card itself shows the new version; only what was hidden needs saying here.
      if (saved && !receipt.redacted) { announce('Memoria recibida. Las proyecciones se verifican por separado.'); d.close(); saved(); return; }
      fields.disabled = true; send.hidden = true; abandon.hidden = true; change.textContent = ''; theirs.replaceChildren();
      if (receipt.redacted) for (const input of [title, contentField, session, agent, problem, correction, evidence, cat, tags, uri, supersedes]) input.value = '';
      status.textContent = `${receipt.redacted ? 'Memoria guardada con datos privados ocultos. ' : ''}${receipt.unread ? 'Memoria guardada, aunque su respuesta no llegó' : statusName(receipt.status)} · Versión ${receipt.version}.${receipt.unread ? '' : ` ${receipt.jobs.length} trabajos asociados.`}${whereToCheck()}`;
      operationsButton(d, body); announce('Memoria recibida. Las proyecciones se verifican por separado.'); if (saved) saved(); else memoryTools().changed();
    } catch (err) {
      status.textContent = formatError(err); send.disabled = false;
      if (submission.pending && err instanceof MemoryApiError && err.status >= 400 && err.status < 500 && err.status !== 429) {
        submission.forget(); submission = start(); fields.disabled = false; abandon.hidden = true; label(); // nothing was written: it can be changed and sent again
        if (err.status === 409 && editing) { send.disabled = true; status.textContent = await overtaken() || status.textContent; send.disabled = false; }
        (theirs.querySelector('button') ?? send).focus(); // it was disabled while it was sent, and lost the focus
      } else if (submission.pending) { fields.disabled = true; send.textContent = 'Reintentar el mismo envío'; abandon.hidden = false; status.textContent += ` Se conserva el envío ${submission.pending.event_id} y su contenido para evitar duplicados.`; }
    } finally { busy = false; }
  });
}

function placeNow(): number | undefined { const place = (history.state as { step?: unknown } | null)?.step; return typeof place === 'number' ? place : undefined; }
/** Undoes a step of the browser that cannot be followed: goes back to the place of this page, with what comes before and after as it was. Several steps in a row are undone at once. */
let undo: ReturnType<typeof setTimeout> | undefined;
function stay(): void { clearTimeout(undo); undo = setTimeout(() => { const steps = step - (placeNow() ?? step); if (steps) history.go(steps); }, 50); }

window.addEventListener('popstate', () => {
  const was = step; const to = placeNow();
  // Without a place it is a new step, of a link inside the page.
  if (to === undefined) history.replaceState({ step: ++step }, ''); else step = to;
  if (issuingKey) { step = was; stay(); return; }
  if (!actor) return;
  const before = { view, tab, projectId, category, filter }; const redirected = openAddress();
  // A step that only changes the fragment redraws nothing.
  if (view !== before.view || tab !== before.tab || projectId !== before.projectId || category !== before.category || filter !== before.filter) {
    if (!leaveDialogs()) { ({ view, tab, projectId, category, filter } = before); step = was; stay(); return; }
    shell(); main.focus();
  }
  if (redirected) announce(redirected);
});
// The tab that is left and the one that is seen again: the time away says whether it is another visit.
document.addEventListener('visibilitychange', () => { visit(!document.hidden); });
// Going back can also leave the portal, and the page cannot stop that step: the browser asks.
window.addEventListener('beforeunload', event => { if (api.sending || losesOnLeave()) warnOnLeave(event); });
// Another link opened on this same page changes only the fragment, and the browser does not load the page again.
window.addEventListener('hashchange', () => { const next = takeInvitation(); if (next?.token) { invitation = next; void boot(); } });
void boot();
