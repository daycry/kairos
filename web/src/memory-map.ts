import { MemoryApi, MemoryApiError } from './memory-api.ts';
import { anchorColors, categoryColors, groupKey, linkOpacity, linkStyles } from './map-colors.ts';
import { reason, retryAfterLimit, waitClock } from './portal-ui.ts';
import { relationName } from './server-names.ts';
import type { SearchInput, Source } from './memory-types.ts';

export interface MemoryMapNode {
  id: string; name: string; type: 'memory' | 'document' | 'entity' | 'session' | 'initiative' | 'artifact'; project_id: string;
  category?: string; tags?: string[]; ref?: string; validation_status?: string; source?: Source; superseded?: boolean; agent_id?: string;
}
export interface MemoryMapLink { source: string; target: string; label: string; project_id: string; evidence_refs?: string[]; kind?: string; structural?: boolean }
export interface MemoryMapData {
  nodes: MemoryMapNode[]; links: MemoryMapLink[];
  stats: { nodes: number; links: number; memories: number; documents: number; entities: number; truncated?: { links: boolean; anchors: boolean } };
  partial: boolean;
}
interface Point { x: number; y: number; z: number }
/** What the renderer draws for a relation. All the ones of a colour have the same material. */
interface Line { scale: Point; material: Material }
interface Material { clone(): Material; dispose(): void; emissive?: { set(color: string): unknown } }
interface GraphInstance {
  graphData(data: { nodes: MemoryMapNode[]; links: MemoryMapLink[] }): GraphInstance;
  backgroundColor(value: string): GraphInstance;
  nodeLabel(value: (node: MemoryMapNode) => HTMLElement): GraphInstance;
  nodeColor(value: (node: MemoryMapNode) => string): GraphInstance;
  nodeVal(value: (node: MemoryMapNode) => number): GraphInstance;
  nodeOpacity(value: number): GraphInstance;
  linkColor(value: (link: MemoryMapLink) => string): GraphInstance;
  linkWidth(value: (link: MemoryMapLink) => number): GraphInstance;
  linkOpacity(value: number): GraphInstance;
  showNavInfo(value: boolean): GraphInstance;
  linkLabel(value: (link: MemoryMapLink) => HTMLElement): GraphInstance;
  onNodeClick(value: (node: MemoryMapNode) => void): GraphInstance;
  width(value: number): GraphInstance; height(value: number): GraphInstance;
  cooldownTicks(value: number): GraphInstance;
  enableNodeDrag(value: boolean): GraphInstance;
  camera(): { fov: number }; controls(): { addEventListener(type: 'start', listener: () => void): void };
  cameraPosition(): Point & { lookAt: Point }; cameraPosition(position: Point, lookAt: Point, duration: number): GraphInstance;
  onEngineStop(value: () => void): GraphInstance;
  onNodeHover(value: (node: MemoryMapNode | null) => void): GraphInstance;
  linkPositionUpdate(value: (line: Line, ends: unknown, link: MemoryMapLink) => boolean): GraphInstance;
  pauseAnimation(): GraphInstance; resumeAnimation(): GraphInstance;
  _destructor?: () => void;
  renderer?: () => { dispose(): void; forceContextLoss?: () => void };
}
export interface MemoryMapOptions {
  target: HTMLElement; api: MemoryApi; input: SearchInput; signal: AbortSignal;
  openSource: (node: MemoryMapNode) => void; announce: (message: string) => void;
  loadRenderer?: () => Promise<{ default: unknown }>;
}
const typeNames: Record<MemoryMapNode['type'], string> = { memory: 'Memoria', document: 'Documento', entity: 'Entidad', session: 'Sesión', initiative: 'Iniciativa', artifact: 'Artefacto' };
const validationNames: Record<string, string> = { validated: 'Validado', observed: 'Observado', unverified: 'Sin validar', unknown: 'Estado desconocido' };

function el<K extends keyof HTMLElementTagNameMap>(tag: K, className = '', text?: string): HTMLElementTagNameMap[K] {
  const n = document.createElement(tag); n.className = className; if (text !== undefined) n.textContent = text; return n;
}
function button(label: string, action: () => void): HTMLButtonElement { const b = el('button', 'button secondary', label); b.type = 'button'; b.addEventListener('click', action); return b; }

/** The kind a relation is styled and filtered by. A server before the kinds only sent facts; a kind this page does not know has a group of its own. */
export function linkGroup(link: Pick<MemoryMapLink, 'kind' | 'structural'>): string {
  const kind = link.kind ?? 'fact';
  if (kind === 'fact') return link.structural ? 'structural' : 'fact';
  return kind !== 'structural' && Object.hasOwn(linkStyles, kind) ? kind : 'other';
}
const isAnchor = (node: MemoryMapNode): boolean => Object.hasOwn(anchorColors, node.type);
const typeName = (node: MemoryMapNode): string => node.superseded ? 'Memoria sustituida' : typeNames[node.type];
const describe = (node: MemoryMapNode): string => `${typeName(node)} · ${node.project_id}${isAnchor(node) ? '' : ` · ${node.category || 'Sin categoría'}`}`;

/** What is left without the hidden kinds. A session, an initiative or an artifact is only there for its lines, so it goes with the last of them. */
function visibleGraph(data: MemoryMapData, hidden: Set<string>): { nodes: MemoryMapNode[]; links: MemoryMapLink[] } {
  const links = data.links.filter(link => !hidden.has(linkGroup(link))); const linked = new Set(links.flatMap(link => [link.source, link.target]));
  return { links, nodes: data.nodes.filter(node => !isAnchor(node) || linked.has(node.id)) };
}

/** What the status region says after a change of the filter by kind. */
function shownRelations(shown: number, total: number): string {
  const all = `${total.toLocaleString('es')} ${total === 1 ? 'relación' : 'relaciones'}`;
  if (!shown) return total === 1 ? 'No se muestra la única relación.' : `No se muestra ninguna de las ${all}.`;
  return `${shown === 1 ? 'Se muestra' : 'Se muestran'} ${shown.toLocaleString('es')} de ${all}.`;
}

/** Keep only links whose endpoints are in this response. Never join by a name across projects. */
export function graphSnapshot(data: MemoryMapData): MemoryMapData {
  if (!Array.isArray(data.nodes) || !Array.isArray(data.links)) throw new MemoryApiError(502, 'invalid_graph');
  const nodes = data.nodes.filter(node => typeof node.id === 'string' && typeof node.name === 'string' &&
    Object.hasOwn(typeNames, node.type) && typeof node.project_id === 'string').map(node => ({ ...node, tags: [...(node.tags ?? [])],
      name: node.type === 'session' ? `Sesión de ${node.agent_id || 'agente sin nombre'} · ${node.name}` : node.name }));
  const byId = new Map(nodes.map(node => [node.id, node]));
  if (byId.size !== nodes.length) throw new MemoryApiError(502, 'duplicate_graph_id');
  const links = data.links.filter(edge => typeof edge.source === 'string' && typeof edge.target === 'string' && typeof edge.label === 'string' &&
    byId.has(edge.source) && byId.has(edge.target) && byId.get(edge.source)!.project_id === edge.project_id && byId.get(edge.target)!.project_id === edge.project_id)
    .map(edge => ({ ...edge, label: relationName(edge.label), evidence_refs: [...(edge.evidence_refs ?? [])] }));
  // Counters describe exactly this bounded snapshot, including omitted bad edges.
  return { nodes, links, stats: { nodes: nodes.length, links: links.length, memories: nodes.filter(n => n.type === 'memory').length,
    documents: nodes.filter(n => n.type === 'document').length, entities: nodes.filter(n => n.type === 'entity').length,
    truncated: { links: !!data.stats?.truncated?.links, anchors: !!data.stats?.truncated?.anchors } }, partial: !!data.partial || links.length !== data.links.length || nodes.length !== data.nodes.length };
}
export function mapColors(nodes: MemoryMapNode[]): Map<string, string> {
  const groups = new Map<string, { project: string; category: string; key: string; documents: number }>();
  for (const node of nodes) { if (isAnchor(node)) continue; const category = node.category || 'Sin categoría'; const key = groupKey(node.project_id, category); if (!groups.has(key)) groups.set(key, { key, project: node.project_id, category, documents: 0 }); groups.get(key)!.documents++; }
  const colors = categoryColors([...groups.values()]);
  return new Map(nodes.map(node => [node.id, anchorColors[node.type] ?? colors.get(groupKey(node.project_id, node.category || 'Sin categoría')) ?? '#a4b3c5']));
}
export function graphNodeLabel(node: MemoryMapNode): HTMLElement {
  const label = el('div', 'map-tooltip'); label.append(el('strong', '', node.name), el('span', '', describe(node))); return label;
}

const BALL = 6; // the radius of the ball of a memory, in the units of the renderer
/** Where the camera goes to see the map whole, from the side it already looks from: the 95 % of the elements, so that a loose one does not make the rest tiny. `unit`: how much of the map is one pixel there. */
export function framing(nodes: Partial<Point>[], camera: { fov: number; width: number; height: number; from: Point; to: Point }): { position: Point; center: Point; unit: number } | undefined {
  const placed = nodes.filter((node): node is Point => Number.isFinite(node.x) && Number.isFinite(node.y) && Number.isFinite(node.z)); if (!placed.length) return undefined;
  const middle = (some: Point[]): Point => { const mean = (axis: keyof Point) => some.reduce((sum, node) => sum + node[axis], 0) / some.length; return { x: mean('x'), y: mean('y'), z: mean('z') }; };
  const away = (node: Point, point: Point) => Math.hypot(node.x - point.x, node.y - point.y, node.z - point.z); const about = middle(placed);
  const most = [...placed].sort((a, b) => away(a, about) - away(b, about)).slice(0, Math.ceil(placed.length * .95)); const center = middle(most);
  const radius = Math.max(...most.map(node => away(node, center) + BALL), 7 * BALL); // one or two balls alone do not fill the view
  const half = Math.tan(camera.fov * Math.PI / 360); const distance = radius / Math.sin(Math.atan(Math.min(1, camera.width / camera.height) * half));
  const { from, to } = camera; const length = Math.hypot(from.x - to.x, from.y - to.y, from.z - to.z); const side = length ? { x: (from.x - to.x) / length, y: (from.y - to.y) / length, z: (from.z - to.z) / length } : { x: 0, y: 0, z: 1 };
  return { center, position: { x: center.x + side.x * distance, y: center.y + side.y * distance, z: center.z + side.z * distance }, unit: 2 * distance * half / camera.height };
}

/** Owns all renderer state and subscriptions. Calling dispose never leaves a GPU loop alive. */
export function mountMemoryMap(options: MemoryMapOptions): { dispose(): void; refresh(): Promise<void> } {
  const { target, signal, api } = options;
  let disposed = false; let request = 0; let requestController: AbortController | undefined;
  let graph: GraphInstance | undefined; let observer: ResizeObserver | undefined;
  let data: MemoryMapData | undefined; let mode: 'graph' | 'list' = 'graph';
  let graphToken = 0; let selectedId = '';
  const hidden = new Set<string>(); // the kinds of relation the reader turned off: kept across refreshes, never sent to the server
  const controls = el('div', 'map-toolbar');
  const retry = button('Actualizar mapa', () => void refresh());
  const fit = button('Centrar mapa', () => frameGraph?.()); fit.disabled = true;
  const switchView = button('Usar vista de lista', () => { mode = mode === 'graph' ? 'list' : 'graph'; switchView.textContent = mode === 'graph' ? 'Usar vista de lista' : 'Mostrar mapa 3D'; if (data) render(data); });
  controls.append(retry, fit, switchView);
  const state = el('div', 'map-status'); state.setAttribute('role', 'status');
  const body = el('div', 'map-body'); target.replaceChildren(controls, state, body);
  let redrawGraph: (() => void) | undefined; let frameGraph: (() => void) | undefined;
  function disposeGraph(): void {
    graphToken++; observer?.disconnect(); observer = undefined; fit.disabled = true;
    redrawGraph = frameGraph = undefined;
    if (graph) { const old = graph; graph = undefined; old.pauseAnimation();
      if (old._destructor) old._destructor(); else { old.renderer?.().dispose(); old.renderer?.().forceContextLoss?.(); }
    }
  }
  function dispose(): void { if (disposed) return; disposed = true; requestController?.abort(); disposeGraph(); signal.removeEventListener('abort', dispose); document.removeEventListener('visibilitychange', visibility); }
  function visibility(): void { if (document.hidden) graph?.pauseAnimation(); else graph?.resumeAnimation(); }
  signal.addEventListener('abort', dispose, { once: true }); document.addEventListener('visibilitychange', visibility);
  function open(node: MemoryMapNode): void { selectedId = node.id; if (node.ref) options.openSource(node); else state.textContent = isAnchor(node) ? 'Este elemento agrupa memorias. Abre una de las que enlaza.' : 'Esta entidad no tiene una ficha propia. Abre la evidencia de una de sus relaciones.'; }
  function render(snapshot: MemoryMapData): void {
    disposeGraph(); body.replaceChildren();
    const colors = mapColors(snapshot.nodes); const counters = el('div', 'map-counters');
    for (const [key, label] of [['memories', 'Memorias'], ['documents', 'Documentos'], ['entities', 'Entidades'], ['links', 'Relaciones']] as const) {
      const count = el('div', 'counter'); count.append(el('strong', '', snapshot.stats[key].toLocaleString('es')), el('span', '', label)); counters.append(count);
    }
    body.append(counters, el('p', 'hint', 'Cifras de este mapa acotado (hasta 100 elementos solicitados, más las sesiones, iniciativas, artefactos y versiones anteriores que los enlazan). Las líneas representan relaciones con su procedencia; el color de una bola identifica proyecto y categoría, no validación.'));
    if (snapshot.stats.truncated?.links || snapshot.stats.truncated?.anchors) body.append(el('p', 'callout', 'Hay más relaciones de las que caben en el mapa. Acota por proyecto, categoría o texto para verlas.'));
    if (snapshot.partial) body.append(el('p', 'callout', 'Mapa parcial: parte de las fuentes o relaciones no está disponible.'));
    if (!snapshot.nodes.length) { body.append(el('div', 'state', 'No hay elementos para este ámbito. Amplía la categoría o guarda memoria con su fuente.')); return; }
    const legend = el('div', 'map-legend'); const groups = new Set<string>();
    for (const node of snapshot.nodes) { if (isAnchor(node)) continue; const key = groupKey(node.project_id, node.category || 'Sin categoría'); if (groups.has(key)) continue; groups.add(key);
      const item = el('span', 'map-legend-item'); const swatch = el('span', 'map-swatch'); swatch.style.backgroundColor = colors.get(node.id)!; swatch.setAttribute('aria-hidden', 'true'); item.append(swatch, el('span', '', `${node.project_id} / ${node.category || 'Sin categoría'}`)); legend.append(item);
    } body.append(legend);
    const totals = new Map<string, number>(); for (const link of snapshot.links) totals.set(linkGroup(link), (totals.get(linkGroup(link)) ?? 0) + 1);
    if (totals.size) {
      const kinds = el('fieldset', 'map-kinds'); kinds.append(el('legend', '', 'Relaciones que se muestran'));
      for (const [kind, style] of Object.entries(linkStyles)) { if (!totals.has(kind)) continue;
        const label = el('label', 'check map-kind'); const input = el('input'); input.type = 'checkbox'; input.checked = !hidden.has(kind);
        const swatch = el('span', 'map-swatch'); swatch.style.backgroundColor = style.color; swatch.setAttribute('aria-hidden', 'true');
        input.addEventListener('change', () => { if (input.checked) hidden.delete(kind); else hidden.add(kind); drawList(); redrawGraph?.(); state.textContent = shownRelations(visibleGraph(snapshot, hidden).links.length, snapshot.links.length); });
        label.append(input, swatch, el('span', '', `${style.label} (${totals.get(kind)!.toLocaleString('es')})`)); kinds.append(label);
      } body.append(kinds);
    }
    if (mode === 'graph') { const canvas = el('div', 'memory-map-canvas'); canvas.setAttribute('aria-hidden', 'true'); body.append(canvas); const help = el('div'); body.append(help); void renderGraph(snapshot, colors, canvas, help); }
    const accessible = el('section', 'map-accessible panel'); accessible.setAttribute('aria-label', 'Elementos y relaciones del mapa'); accessible.append(el('h2', '', 'Elementos y relaciones'), el('p', 'hint', 'Esta lista permite recorrer todo el mapa con teclado. Abre un elemento o la evidencia de una relación para consultar su fuente.'));
    const filterId = `map-filter-${crypto.randomUUID()}`; const filterLabel = el('label', '', 'Filtrar elementos del mapa'); filterLabel.htmlFor = filterId;
    const filter = el('input'); filter.id = filterId; filter.type = 'search'; filter.name = 'map-node-filter';
    const list = el('div', 'map-node-list'); const links = el('div', 'map-edge-list');
    const byId = new Map(snapshot.nodes.map(node => [node.id, node]));
    const drawList = () => {
      list.replaceChildren(); links.replaceChildren(); const query = filter.value.toLocaleLowerCase(); const shown = visibleGraph(snapshot, hidden);
      const visible = shown.nodes.filter(node => `${node.name} ${node.project_id} ${node.category ?? ''} ${(node.tags ?? []).join(' ')}`.toLocaleLowerCase().includes(query)); const ids = new Set(visible.map(n => n.id));
      for (const node of visible) {
        const row = el('article', 'map-node-row'); const swatch = el('span', 'map-swatch'); swatch.style.backgroundColor = colors.get(node.id)!; swatch.setAttribute('aria-hidden', 'true');
        const heading = el('h3'); const choose = button(node.name, () => open(node)); choose.className = 'title-button'; heading.append(choose);
        row.append(swatch, heading, el('p', 'hint', `${describe(node)}${isAnchor(node) ? '' : ` · ${validationNames[node.validation_status ?? 'unknown'] ?? 'Estado desconocido'}`}`)); list.append(row);
      }
      const edges = shown.links.filter(edge => ids.has(edge.source) && ids.has(edge.target));
      links.append(el('h3', '', `${edges.length} relaciones visibles`));
      for (const edge of edges) {
        const row = el('article', 'map-edge-row'); row.append(el('p', '', `${byId.get(edge.source)!.name} → ${edge.label} → ${byId.get(edge.target)!.name}`), el('p', 'hint', `Proyecto: ${edge.project_id}`));
        const evidence = edge.evidence_refs ?? [];
        if (evidence.length) evidence.forEach((ref, index) => row.append(button(`Abrir evidencia ${index + 1}`, () => options.openSource({ id: ref, ref, name: `Evidencia: ${edge.label}`, type: 'entity', project_id: edge.project_id }))));
        else row.append(el('p', 'hint', 'Sin referencia de evidencia disponible.')); links.append(row);
      }
      if (!visible.length) list.append(el('p', 'hint', 'Ningún elemento coincide con el filtro.'));
    };
    filter.addEventListener('input', drawList); accessible.append(filterLabel, filter, list, links); body.append(accessible); drawList();
  }
  /** `help`: where the map says how it is used, while there is one. The renderer writes its own in English, inside what a screen reader skips. */
  async function renderGraph(snapshot: MemoryMapData, colors: Map<string, string>, canvas: HTMLElement, help: HTMLElement): Promise<void> {
    const current = graphToken; state.textContent = 'Preparando el mapa. La lista ya está disponible.';
    let instance: GraphInstance | undefined;
    try {
      const module = await (options.loadRenderer ?? (() => import('3d-force-graph')))();
      if (disposed || signal.aborted || current !== graphToken) return;
      const Constructor = module.default as new (target: HTMLElement) => GraphInstance;
      instance = new Constructor(canvas); graph = instance;
      const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      instance.backgroundColor('#080c14').nodeLabel(graphNodeLabel).nodeColor(node => colors.get(node.id) ?? '#a4b3c5')
        .nodeVal(node => node.type === 'entity' ? 1.5 : 3).nodeOpacity(.95).linkColor(edge => linkStyles[linkGroup(edge)].color).linkWidth(edge => linkStyles[linkGroup(edge)].width).linkOpacity(linkOpacity).showNavInfo(false)
        .linkLabel(edge => el('span', 'map-tooltip', edge.label)).onNodeClick(open).cooldownTicks(reduced ? 0 : 100).enableNodeDrag(!reduced)
        .width(canvas.clientWidth || 600).height(canvas.clientHeight || 440);
      // The renderer keeps the position of a node on its object: the same objects go back in, so turning a kind off does not shuffle the map. The links it rewrites are new each time.
      const drawnNodes = new Map(snapshot.nodes.map(node => [node.id, { ...node }]));
      let shownNodes: MemoryMapNode[] = []; let lines = new Map<MemoryMapLink, Line>(); let unit = 1;
      // The lines are changed one by one, where they are: to give the renderer another width or colour makes it build all of them again and move the map.
      const bright = new Map<Material, Material>(); let pointed: [Line, Material][] = [];
      const widen = (line: Line, by = 1) => { line.scale.x = line.scale.y = unit * by; };
      const point = (node: MemoryMapNode | null) => {
        for (const [line, material] of pointed) { line.material = material; widen(line); } pointed = []; if (!node) return;
        for (const [link, line] of lines) if ([link.source, link.target].some(end => (end as unknown) === node)) {
          const plain = line.material; let lit = bright.get(plain); if (!lit) { lit = plain.clone(); lit.emissive?.set(linkStyles[linkGroup(link)].color); bright.set(plain, lit); }
          pointed.push([line, plain]); line.material = lit; widen(line, 2);
        }
      };
      instance.linkPositionUpdate((line, _ends, link) => { if (lines.get(link) !== line) { lines.set(link, line); widen(line); } return false; }).onNodeHover(point);
      redrawGraph = () => {
        point(null); lines = new Map(); const shown = visibleGraph(snapshot, hidden); shownNodes = shown.nodes.map(node => drawnNodes.get(node.id)!);
        instance!.graphData({ nodes: shownNodes, links: shown.links.map(edge => ({ ...edge })) });
      };
      redrawGraph();
      frameGraph = () => {
        const { lookAt, ...from } = instance!.cameraPosition(); const place = framing(shownNodes as Partial<Point>[], { fov: instance!.camera().fov, width: canvas.clientWidth || 600, height: canvas.clientHeight || 440, from, to: lookAt }); if (!place) return;
        instance!.cameraPosition(place.position, place.center, 0); point(null); unit = Math.min(2.5, Math.max(.4, place.unit)); for (const line of lines.values()) widen(line);
      };
      // Once, when the elements have their place, and never against what the person has already moved.
      let settled = false; instance.controls().addEventListener('start', () => { settled = true; });
      instance.onEngineStop(() => { if (settled || disposed || graph !== instance) return; settled = true; frameGraph?.(); });
      observer = new ResizeObserver(() => { if (!disposed && graph === instance) instance!.width(canvas.clientWidth).height(canvas.clientHeight); }); observer.observe(canvas);
      fit.disabled = false; if (document.hidden) instance.pauseAnimation();
      canvas.addEventListener('webglcontextlost', () => {
        if (disposed || current !== graphToken) return; disposeGraph(); help.replaceChildren(); canvas.replaceChildren(el('p', 'map-fallback', 'La vista 3D no está disponible. Puedes seguir usando la lista de elementos y relaciones.')); state.textContent = 'Se ha perdido la vista 3D. La lista conserva el mismo mapa.';
      }, { once: true });
      help.replaceChildren(el('p', 'hint map-help', 'Arrastra el fondo para girar el mapa, usa la rueda para acercarte y el botón derecho para moverlo. Señala un elemento para resaltar sus relaciones. En una pantalla táctil, gira con un dedo y acércate con dos. Pulsa un elemento para abrirlo. Con teclado, usa la lista de abajo.'));
      state.textContent = selectedId ? 'Mapa actualizado. La selección conserva su referencia de origen.' : 'Mapa listo. Selecciona un elemento o recorre la lista para abrir su fuente.';
    } catch {
      if (disposed || signal.aborted || current !== graphToken) return;
      disposeGraph(); canvas.replaceChildren(el('p', 'map-fallback', 'La vista 3D no está disponible en este navegador. El mismo contenido está en la lista de elementos y relaciones.'));
      state.textContent = 'Puedes usar la lista o volver a intentar la vista 3D.';
      canvas.append(button('Reintentar vista 3D', () => { if (data) render(data); }));
    }
  }
  async function refresh(): Promise<void> {
    if (disposed || signal.aborted) return; requestController?.abort(); requestController = new AbortController(); const local = requestController; const current = ++request;
    disposeGraph(); state.textContent = 'Cargando los elementos del mapa…'; body.replaceChildren(); target.setAttribute('aria-busy', 'true'); retry.disabled = true;
    try {
      const response = await api.request<MemoryMapData>('/v1/graph', 'POST', { ...options.input, limit: 100 }, local.signal);
      if (disposed || local.signal.aborted || current !== request) return; data = graphSnapshot(response); render(data);
      if (mode === 'list' || !data.nodes.length) state.textContent = data.nodes.length ? 'Lista del mapa actualizada.' : 'Sin elementos en este ámbito.';
      options.announce(`${data.stats.nodes} elementos y ${data.stats.links} relaciones recibidas.`);
    } catch (error) {
      if (disposed || local.signal.aborted || current !== request) return;
      const again = button('Volver a intentar', () => void refresh()); const clock = waitClock(); body.append(el('p', 'state error', 'El mapa no se ha podido recuperar.'), clock, again);
      const { said } = retryAfterLimit({ error, clock, button: again, owner: target, retry: refresh });
      state.textContent = error instanceof MemoryApiError ? reason(error) + said : 'No se pudo cargar el mapa. Vuelve a intentarlo.';
    } finally { if (!disposed && current === request) { target.setAttribute('aria-busy', 'false'); retry.disabled = false; } }
  }
  if (!signal.aborted) void refresh(); else dispose();
  return { dispose, refresh };
}
