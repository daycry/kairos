import { MemoryApiError, type MemoryApi } from './memory-api.ts';
import { canOpenDiagnostics, type Capabilities, type CapturePolicy, type Policy, type Project } from './memory-types.ts';
import { permissionNames } from './credentials.ts';
import type { View } from './portal-routes.ts';
import { button, check, doneUnread, el, field, formatError, formError, isolated, panel, paragraph, projectChoice, submitButton, confirmAction, type Sentence } from './portal-ui.ts';

interface CapturePanel {
  target: HTMLElement; api: MemoryApi; signal: AbortSignal; capabilities: Capabilities; projects: Project[]; projectId: string; actorId: string;
  failure: (target: HTMLElement, error: unknown, retry?: () => void) => void;
  /** The projects of this person have changed: reads them again, draws the portal in this one and says why. */
  moved: (projectId: string, message: Sentence) => Promise<void>;
  go: (view: View, tab?: string) => void;
}

const modes: [Policy['capture_mode'], string, string][] = [
  ['off', 'Desactivada', 'No se guarda nada nuevo. Lo que ya hay sigue ahí y se puede buscar.'],
  ['summary', 'Resúmenes y aprendizajes', 'Los agentes guardan decisiones, correcciones y resúmenes, no las conversaciones.'],
  ['full', 'Contenido completo (opt-in)', 'Además, el texto completo de las respuestas, solo en los programas donde cada persona lo haya aceptado.'],
];
const unconfirmed = 'Confirma la revisión del consentimiento para activar contenido completo.';
/** What to capture, with what each choice does. `asked`: the place of what full content asks for, each time that it is chosen. */
function captureChoice(form: HTMLElement, name: string, value: string, help: (mode: string) => string, changed: () => void) {
  const mode = field(form, 'Memoria que se puede capturar', { name, value, choices: modes.map(([id, label]) => [id, label]) }); const said = el('p', 'hint'); said.id = `mode-${crypto.randomUUID()}`; mode.setAttribute('aria-describedby', said.id); form.append(said);
  const asked = el('div'); let consent: HTMLInputElement | undefined;
  const tell = () => {
    said.textContent = help(mode.value); asked.replaceChildren(); consent = undefined;
    if (mode.value === 'full') consent = check(asked, 'He revisado la captura de contenido completo y su consentimiento explícito en los clientes.');
  };
  mode.addEventListener('change', () => { tell(); changed(); }); tell();
  return { mode, asked, agreed: () => { if (mode.value !== 'full') return true; if (!consent) tell(); return !!consent?.checked; } };
}
const extractions = (count: number) => count === 1 ? '1 extracción' : `${count} extracciones`;

/** «Proyecto › Captura»: what a project keeps, for whoever decides it; what it is and one's own access, for the rest; and a new project. */
export function mountCapture({ target, api, signal, capabilities, projects, projectId, actorId, failure, moved, go }: CapturePanel): void {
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
    const may = capabilities.projects?.[known.id];
    box.append(paragraph('', ['En «', isolated(known.title), '»: ', mode?.[0] === 'off' ? 'La captura está desactivada: los agentes no guardan nada nuevo.' : mode?.[2] ?? 'No disponible.']),
      el('p', 'hint', `Tu acceso: ${permissionNames(may?.permissions ?? [])}. Para cambiarlo${may?.leave ? '' : ' o salir'}, pídeselo a quien administra el proyecto.`));
    if (may?.leave) box.append(leaving(known));
    grid.append(box);
  } else if (projects.length) grid.append(panel('Qué se guarda', 'Elige un proyecto en el menú para ver qué guarda.'));
  if (capabilities.actions.includes('projects.create')) grid.append(creation());

  function leaving(project: Project): HTMLElement {
    const box = el('div'); const said = el('p', 'form-status'); said.setAttribute('role', 'status'); const name = () => isolated(project.title);
    const leave = button('Salir del proyecto', () => confirmAction(signal, 'Salir del proyecto', ['Dejarás de ver «', name(), '» en tu próxima petición, y tus agentes y tokens también. Lo que has guardado se queda. Para volver, alguien que lo administre tendrá que darte acceso.'], async () => {
      if (leave.disabled) return; leave.disabled = true; said.textContent = '';
      try { await api.removeMember(project.id, actorId); } catch (error) { if (!signal.aborted) { leave.disabled = false; said.textContent = formatError(error); } return; }
      if (signal.aborted) return;
      try { await moved('', ['Has salido de «', name(), '».']); } catch { if (!signal.aborted) said.textContent = doneUnread; }
    }), 'button danger quiet');
    box.append(leave, said); return box;
  }

  function creation(): HTMLElement {
    const quota = capabilities.project_quota; const create = panel('Crear proyecto', 'La captura decide qué guardan los agentes en el proyecto. Puedes elegirla ahora o más tarde, en esta misma página.');
    if (quota && quota.used >= quota.limit) { create.append(el('p', 'hint', `Tienes ${quota.used} de ${quota.limit} proyectos: no cabe otro. Puedes pasar uno a otra persona en Compartir.`)); return create; }
    const form = el('form'); const id = field(form, 'Identificador', { name: 'id', required: true, max: 64, hint: 'Minúsculas, números, guiones y guiones bajos.' }) as HTMLInputElement; id.pattern = '[a-z0-9][a-z0-9_\\-]{0,63}';
    const title = field(form, 'Nombre del proyecto', { name: 'title', required: true, max: 200 });
    const capture = captureChoice(form, 'new-capture', 'off', mode => mode === 'off' ? 'No se guarda nada: si un agente intenta guardar algo, el servidor lo rechaza.' : modes.find(([id]) => id === mode)?.[2] ?? '', () => { status.textContent = ''; }); form.append(capture.asked);
    const status = formError(form); const send = submitButton(form, 'Crear proyecto'); create.append(form);
    form.addEventListener('submit', async event => {
      event.preventDefault(); if (send.disabled) return;
      if (!capture.agreed()) { status.textContent = unconfirmed; return; }
      const made = id.value; const chosen = capture.mode.value; let said = 'Proyecto creado. La captura está desactivada: los agentes no podrán guardar nada hasta que la actives aquí.'; send.disabled = true;
      try {
        await api.request('/v1/projects', 'POST', { id: made, title: title.value, capture_mode: 'off', temporal_projection: false });
      } catch (error) {
        send.disabled = false; if (form.isConnected) status.textContent = error instanceof MemoryApiError && error.code === 'conflict' ? 'Ya hay un proyecto con ese identificador. Elige otro.' : formatError(error);
        return;
      }
      // The server makes every project with the capture off: what was chosen is its first change.
      if (chosen !== 'off') try {
        await api.request(`/v1/projects/${encodeURIComponent(made)}/policy`, 'PUT', { capture_mode: chosen, temporal_projection: false });
        said = 'Proyecto creado. Los agentes ya pueden guardar en él.';
      } catch (error) { said = `Proyecto creado, pero la captura sigue desactivada. ${formatError(error)} Elígela otra vez aquí.`; }
      // A late response must never replace a different view or its form.
      if (form.isConnected) try { await moved(made, said); } catch { status.textContent = doneUnread; }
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
    const form = el('form'); const { mode: capture, asked, agreed } = captureChoice(form, 'capture_mode', now.capture_mode, mode => modes.find(([id]) => id === mode)?.[2] ?? '', () => { feedback.textContent = ''; });
    const temporal = check(form, 'Conservar hechos y relaciones de los nuevos eventos', now.temporal_projection);
    const extraction = el('div'); form.append(extraction); drawExtraction(id, extraction, found);
    form.append(asked); const feedback = formError(form); const save = submitButton(form, 'Guardar política');
    form.addEventListener('submit', async event => {
      event.preventDefault(); if (save.disabled) return;
      if (!agreed()) { feedback.textContent = unconfirmed; return; }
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
