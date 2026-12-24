import { MemoryApiError, type MemoryApi } from './memory-api.ts';
import { canOpenDiagnostics, type Capabilities, type CapturePolicy, type Policy, type Project } from './memory-types.ts';
import { permissionNames } from './credentials.ts';
import type { View } from './portal-routes.ts';
import { button, check, el, field, formatError, formError, isolated, panel, paragraph, projectChoice, submitButton } from './portal-ui.ts';

interface CapturePanel {
  target: HTMLElement; api: MemoryApi; signal: AbortSignal; capabilities: Capabilities; projects: Project[]; projectId: string;
  failure: (target: HTMLElement, error: unknown, retry?: () => void) => void;
  /** Reads the projects again and draws the portal in the new one. */
  created: (id: string) => Promise<void>;
  go: (view: View, tab?: string) => void;
}

const modes: [Policy['capture_mode'], string, string][] = [
  ['off', 'Desactivada', 'No se guarda nada nuevo. Lo que ya hay sigue ahí y se puede buscar.'],
  ['summary', 'Resúmenes y aprendizajes', 'Los agentes guardan decisiones, correcciones y resúmenes, no las conversaciones.'],
  ['full', 'Contenido completo (opt-in)', 'Además, el texto completo de las respuestas, solo en los programas donde cada persona lo haya aceptado.'],
];
const extractions = (count: number) => count === 1 ? '1 extracción' : `${count} extracciones`;

/** «Proyecto › Captura»: what a project keeps, for whoever decides it; what it is and one's own access, for the rest; and a new project. */
export function mountCapture({ target, api, signal, capabilities, projects, projectId, failure, created, go }: CapturePanel): void {
  const grid = el('div', 'settings-grid access-grid'); target.append(grid);
  const managed = projects.filter(project => capabilities.delegate_keys[project.id]?.includes('admin'));
  const known = projects.find(project => project.id === projectId) ?? (projects.length === 1 ? projects[0] : undefined);
  const mine = projectId ? managed.filter(project => project.id === projectId) : managed;
  if (mine.length) {
    const policy = panel('Política de captura', 'Decide qué pueden guardar los agentes en este proyecto.'); const area = el('div'); let turn = 0;
    const show = (id: string) => void read(id, area, () => turn, ++turn); grid.append(policy);
    if (projectId) { policy.append(paragraph('', ['Proyecto: ', isolated(mine[0].title)]), area); show(projectId); }
    else { projectChoice(policy, 'policy-project', mine, show); policy.append(area); }
  } else if (known) {
    const box = panel('Qué se guarda'); const mode = modes.find(([id]) => id === known.capture_mode);
    box.append(paragraph('', ['En «', isolated(known.title), '»: ', mode?.[0] === 'off' ? 'La captura está desactivada: los agentes no guardan nada nuevo.' : mode?.[2] ?? 'No disponible.']),
      el('p', 'hint', `Tu acceso: ${permissionNames(capabilities.projects?.[known.id]?.permissions ?? [])}. Para cambiarlo o salir, pídeselo a quien administra el proyecto.`));
    grid.append(box);
  } else if (projects.length) grid.append(panel('Qué se guarda', 'Elige un proyecto en el menú para ver qué guarda.'));
  if (capabilities.actions.includes('projects.create')) grid.append(creation());

  function creation(): HTMLElement {
    const quota = capabilities.project_quota; const create = panel('Crear proyecto', 'Empieza con la captura desactivada: la activas cuando lo revises.');
    if (quota && quota.used >= quota.limit) { create.append(el('p', 'hint', `Tienes ${quota.used} de ${quota.limit} proyectos: no cabe otro. Puedes pasar uno a otra persona en Compartir.`)); return create; }
    const form = el('form'); const id = field(form, 'Identificador', { name: 'id', required: true, max: 64, hint: 'Minúsculas, números, guiones y guiones bajos.' }) as HTMLInputElement; id.pattern = '[a-z0-9][a-z0-9_-]{0,63}';
    const title = field(form, 'Nombre del proyecto', { name: 'title', required: true, max: 200 }); const status = formError(form); const send = submitButton(form, 'Crear proyecto'); create.append(form);
    form.addEventListener('submit', async event => {
      event.preventDefault(); if (send.disabled) return;
      send.disabled = true;
      try {
        await api.request('/v1/projects', 'POST', { id: id.value, title: title.value, capture_mode: 'off', temporal_projection: false });
        // A late response must never replace a different view or its form.
        if (form.isConnected) await created(id.value);
      } catch (error) {
        if (form.isConnected) status.textContent = error instanceof MemoryApiError && error.code === 'conflict' ? 'Ya hay un proyecto con ese identificador. Elige otro.' : formatError(error);
      } finally { send.disabled = false; }
    });
    return create;
  }

  async function read(id: string, area: HTMLElement, latest: () => number, turn: number): Promise<void> {
    area.replaceChildren(el('p', 'loading', 'Cargando política…')); const gone = () => signal.aborted || latest() !== turn;
    try {
      // What the server extracts is only information: without it the policy is still changed.
      const [policy, capture] = await Promise.all([api.request<Policy>(`/v1/projects/${encodeURIComponent(id)}/policy`, 'GET', undefined, signal), api.capturePolicy(id, signal).catch(() => undefined)]);
      if (!gone()) area.replaceChildren(policyForm(id, policy, capture?.extraction));
    } catch (error) { if (!gone()) failure(area, error, () => void read(id, area, latest, turn)); }
  }

  function policyForm(id: string, now: Policy, found: CapturePolicy['extraction']): HTMLElement {
    const form = el('form'); const capture = field(form, 'Memoria que se puede capturar', { name: 'capture_mode', value: now.capture_mode, choices: modes.map(([mode, label]) => [mode, label]) });
    const help = el('p', 'hint'); help.id = `mode-${crypto.randomUUID()}`; capture.setAttribute('aria-describedby', help.id); form.append(help);
    const tell = () => { help.textContent = modes.find(([mode]) => mode === capture.value)?.[2] ?? ''; }; capture.addEventListener('change', tell); tell();
    const temporal = check(form, 'Conservar hechos y relaciones de los nuevos eventos', now.temporal_projection);
    const extraction = el('div'); form.append(extraction); drawExtraction(id, extraction, found);
    const consent = check(form, 'He revisado la captura de contenido completo y su consentimiento explícito en los clientes.', false);
    const feedback = formError(form); const save = submitButton(form, 'Guardar política');
    form.addEventListener('submit', async event => {
      event.preventDefault(); if (save.disabled) return;
      if (capture.value === 'full' && !consent.checked) { feedback.textContent = 'Confirma la revisión del consentimiento para activar contenido completo.'; return; }
      save.disabled = true;
      try {
        const saved = await api.request<Policy>(`/v1/projects/${encodeURIComponent(id)}/policy`, 'PUT', { capture_mode: capture.value, temporal_projection: temporal.checked });
        const cached = projects.find(project => project.id === id); if (cached) cached.capture_mode = saved.capture_mode; feedback.textContent = 'Política guardada.';
      } catch (error) { feedback.textContent = formatError(error); } finally { save.disabled = false; }
    });
    return form;
  }

  /** The box above only draws the facts: where they come from depends on the server (CA-05). */
  function drawExtraction(id: string, box: HTMLElement, found: CapturePolicy['extraction'], said = ''): void {
    const enabled = found?.server_enabled ?? capabilities.features?.server_extraction; box.replaceChildren(); if (typeof enabled !== 'boolean') return;
    const stopped = found?.disabled_jobs ?? 0; const status = el('p', 'form-status', said); status.setAttribute('role', 'status'); status.tabIndex = -1;
    if (!enabled) {
      const notice = el('div', 'callout'); const admin = canOpenDiagnostics(capabilities);
      notice.append(el('p', '', 'Este servidor no extrae hechos del texto. Aunque marques la casilla, solo habrá los que envíen los agentes.'));
      if (stopped) notice.append(el('p', '', `${extractions(stopped)} ${stopped === 1 ? 'espera' : 'esperan'} a que se active.`));
      if (admin) notice.append(button('Abrir Diagnóstico → Salud', () => go('diagnostics', 'health'), 'button secondary')); else notice.append(el('p', '', 'Lo activa quien administra Kairos.'));
      box.append(notice); return;
    }
    box.append(el('p', 'hint', 'El servidor extrae hechos del texto cuando quien guarda la memoria lo pide.' + (found?.pending_jobs ? ` En cola: ${extractions(found.pending_jobs)}.` : '')));
    if (stopped) {
      const again = button('Extraer ahora', async () => {
        if (again.disabled) return; again.disabled = true; let message: string; let fresh = found;
        try { message = `En marcha: ${extractions((await api.reprocessExtraction(id)).reprocessed)}.`; if (signal.aborted) return; fresh = (await api.capturePolicy(id, signal)).extraction; }
        catch (error) { message = error instanceof MemoryApiError && error.code === 'conflict' ? 'El servidor ha dejado de extraer hechos. Actualiza la página.' : formatError(error); }
        if (signal.aborted) return; drawExtraction(id, box, fresh, message); box.querySelector<HTMLElement>('.form-status')?.focus();
      }, 'button secondary');
      box.append(el('p', '', `${extractions(stopped)} ${stopped === 1 ? 'se quedó' : 'se quedaron'} sin hacer mientras estaba apagada.`), again);
    }
    box.append(status);
  }
}

/** The address an agent needs. Anyone who can enter can connect one: the consent decides what it reaches. */
export function mountConnect({ target }: { target: HTMLElement }): void {
  const onboarding = panel('Conectar un agente', 'Basta con la dirección de la plataforma: al conectarse, el programa abre el navegador y tú decides a qué proyectos llega. Solo una automatización sin navegador necesita un token.');
  const gateway = location.origin;
  const endpoint = field(onboarding, 'Dirección de la plataforma', { name: 'agent-endpoint', value: gateway, hint: 'Usa una dirección HTTPS accesible desde el equipo del agente.' }) as HTMLInputElement;
  endpoint.readOnly = true;
  onboarding.append(el('p', 'hint', 'Conecta el cliente MCP a /mcp/ y la API HTTP a /v1 en esta dirección. La captura se activa por proyecto y cliente.'));
  const status = formError(onboarding);
  onboarding.append(button('Copiar dirección', async () => {
    try { await navigator.clipboard.writeText(gateway); status.textContent = 'Dirección copiada.'; }
    catch { endpoint.select(); status.textContent = 'Dirección seleccionada. Usa Copiar en el navegador.'; }
  }, 'button secondary'));
  target.append(onboarding);
}
