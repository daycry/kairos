import { MemoryApiError, unanswered, type MemoryApi } from './memory-api.ts';
import { canOpenDiagnostics, type Capabilities, type CapturePolicy, type Policy, type Project, type ProjectList, type ProjectUsage } from './memory-types.ts';
import { permissionNames } from './credentials.ts';
import type { View } from './portal-routes.ts';
import { button, check, day, doneUnread, el, field, figure, formatError, formError, isolated, panel, paragraph, pendingHere, projectChoice, showUse, submitButton, confirmAction, type Sentence } from './portal-ui.ts';

interface CapturePanel {
  target: HTMLElement; api: MemoryApi; signal: AbortSignal; capabilities: Capabilities; projects: Project[]; projectId: string; actorId: string;
  failure: (target: HTMLElement, error: unknown, retry?: () => void) => void;
  /** The projects of this person have changed: reads them again, draws the portal in this one and says why. `false`: the person is already in another view, and nothing was drawn. */
  moved: (projectId: string, message: Sentence) => Promise<boolean>;
  /** Reads them again for whoever is in another view: only their list is drawn. `undefined`: this browser has now another account. */
  read: () => Promise<Project[] | undefined>;
  /** Says it above the view, whatever it is by then. */
  announce: (message: Sentence) => void;
  go: (view: View, tab?: string) => void;
}

const modes: [Policy['capture_mode'], string, string][] = [
  ['off', 'Desactivada', 'No se guarda nada nuevo. Lo que ya hay sigue ahí y se puede buscar.'],
  ['summary', 'Resúmenes y aprendizajes', 'Los agentes guardan decisiones, correcciones y resúmenes, no las conversaciones.'],
  ['full', 'Contenido completo', 'Además, el texto completo de las respuestas, solo en los programas donde cada persona lo haya aceptado.'],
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
/** After a limit the same address cannot be read until it passes: a short wait, or nothing. */
const limitPassed = (error: unknown): Promise<void> => { const wait = error instanceof MemoryApiError ? (error.retryAt ?? 0) - Date.now() : 0; return wait > 0 && wait <= 5000 ? new Promise(resolve => setTimeout(resolve, wait)) : Promise.resolve(); };
/** A project whose answer was lost: it may be there already, with one of these names. `unread`: it could not be looked at either. */
interface Doubt { actorId: string; made: string; names: string[]; chosen: string; unread: boolean }
// Out of the form, which goes away with its view: whoever comes back goes on with the same project, and does not make another one.
let doubt: Doubt | undefined; let making: { name: string; end: Promise<void> } | undefined;
pendingHere(() => !!making || !!doubt?.unread);
/** In the last days, how much of what is saved is used: the least it can be, and never a mark. */
function useOf({ days, measured_since: since, injected, cited, items_used: used, rate }: ProjectUsage): HTMLElement[] {
  const inUse = !used ? figure('Ninguna memoria en uso.', 'En ese tiempo ningún agente citó una ni pidió su texto entero.')
    : used === 1 ? figure('1 memoria en uso.', 'Un agente la citó o pidió su texto entero en ese tiempo.')
    : figure(`${used.toLocaleString('es')} memorias en uso.`, 'Un agente las citó o pidió su texto entero en ese tiempo.');
  if (!since) return [el('p', '', 'Aún sin medir: ningún agente ha contado todavía qué memorias recibe o cita.'), ...(used ? [inUse] : [])];
  const share = Math.round((rate ?? 0) * 100); const count = (n: number) => n === 1 ? '1 vez' : `${n.toLocaleString('es')} veces`;
  const searching = 'los agentes también citan lo que encuentran buscando';
  return [rate === null ? figure(`No consta ninguna entrega en ${days} días, así que no hay porcentaje.`, cited ? `Sí fueron citadas ${count(cited)}: ${searching}.` : '')
    : cited > injected ? figure(`Entregadas ${count(injected)}, citadas ${count(cited)}.`, `En ${days} días. No hay porcentaje, porque ${searching}.`)
    : figure(`Citadas: ${cited && !share ? 'menos del 1' : share} %.`, `Dice si lo guardado ayuda. En ${days} días, los agentes recibieron memorias ${count(injected)} y ${cited ? `las nombraron ${count(cited)}` : 'no nombraron ninguna'}. Es un mínimo, no una nota: pueden usar una sin nombrarla.`),
  inUse, el('p', 'hint', `Se mide desde el ${day(since)}.`)];
}
const extractions = (count: number) => count === 1 ? '1 extracción' : `${count} extracciones`;

/** «Proyecto › Captura»: what a project keeps, for whoever decides it; what it is and one's own access, for the rest; and a new project. */
export function mountCapture({ target, api, signal, capabilities, projects, projectId, actorId, failure, moved, read: readAgain, announce, go }: CapturePanel): void {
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
  if (known && capabilities.features?.usage && capabilities.projects?.[known.id]?.permissions.includes('read')) {
    const use = panel('Uso de la memoria'); grid.append(use);
    void showUse(use, signal, api.request<ProjectUsage>(`/v1/projects/${encodeURIComponent(known.id)}/usage?days=30`, 'GET', undefined, signal), useOf);
  }
  if (capabilities.actions.includes('projects.create')) { const place = el('div'); place.append(creation(place)); grid.append(place); }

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

  /** `place`: where this is, to put the form there when the project that is being made ends. */
  function creation(place: HTMLElement): HTMLElement {
    if (doubt && (doubt.actorId !== actorId || projects.some(project => project.id === doubt!.made))) doubt = undefined;
    const quota = capabilities.project_quota; const create = panel('Crear proyecto', 'La captura decide qué guardan los agentes en el proyecto. Puedes elegirla ahora o más tarde, en esta misma página.');
    if (quota && quota.used >= quota.limit) { create.append(el('p', 'hint', `Tienes ${quota.used} de ${quota.limit} proyectos: no cabe otro. Puedes pasar uno a otra persona en Compartir.`)); return create; }
    if (making) {
      create.append(paragraph('form-status', ['Se está creando el proyecto «', isolated(making.name), '». Cuando termine, podrás crear otro.']));
      void making.end.then(() => { if (!signal.aborted) place.replaceChildren(creation(place)); }); return create;
    }
    const left = doubt?.unread ? doubt : undefined;
    const form = el('form'); const id = field(form, 'Identificador', { name: 'id', value: left?.made, required: true, max: 64, hint: 'Minúsculas, números, guiones y guiones bajos.' }) as HTMLInputElement; id.pattern = '[a-z0-9][a-z0-9_\\-]{0,63}';
    const title = field(form, 'Nombre del proyecto', { name: 'title', value: left?.names.at(-1), required: true, max: 200 });
    const capture = captureChoice(form, 'new-capture', left?.chosen ?? 'off', mode => mode === 'off' ? 'No se guarda nada: si un agente intenta guardar algo, el servidor lo rechaza.' : modes.find(([id]) => id === mode)?.[2] ?? '', () => { status.textContent = ''; }); form.append(capture.asked);
    const status = formError(form); const send = submitButton(form, 'Crear proyecto'); create.append(form);
    const unsure = 'No sabemos si el proyecto se creó. Vuelve a intentarlo con el mismo identificador: si ya existe, sigue con él.'; if (left) status.textContent = unsure;
    /** The name with which this person has now the project in doubt. `''`: it is not there. `undefined`: it could not be read. */
    const named = (list: Project[], { made, names }: Doubt): string => list.find(project => project.id === made && names.includes(project.title))?.title ?? '';
    const there = async (sent: Doubt): Promise<string | undefined> => {
      if (projects.some(project => project.id === sent.made)) return ''; // it was there before
      try { return named((await api.request<ProjectList>('/v1/projects?view=summary')).projects, sent); } catch { return undefined; }
    };
    form.addEventListener('submit', async event => {
      event.preventDefault(); if (send.disabled || making) return;
      if (!capture.agreed()) { status.textContent = unconfirmed; return; }
      send.disabled = true; const end = make(); making = { name: title.value, end }; void end.finally(() => { making = undefined; }); await end;
    });
    async function make(): Promise<void> {
      const made = id.value; const name = title.value; const chosen = capture.mode.value; let kept = name;
      /** For whoever is no longer in this page: the name says of what, and the place, where it is looked at. */
      const tell = (message: string) => { announce(['Proyecto «', isolated(kept), `»: ${message}`]); };
      try {
        await api.request('/v1/projects', 'POST', { id: made, title: name, capture_mode: 'off', temporal_projection: false });
      } catch (error) {
        const taken = error instanceof MemoryApiError && error.code === 'conflict';
        if (doubt?.made !== made) doubt = undefined;
        if (unanswered(error)) { doubt ??= { actorId, made, names: [], chosen, unread: true }; doubt.names.push(name); doubt.chosen = chosen; }
        const sent = doubt; if (sent) await limitPassed(error); let found = sent ? await there(sent) : '';
        if (sent && found === undefined && !form.isConnected) found = await readAgain().then(list => list && named(list, sent), () => undefined);
        if (!found) {
          if (sent) sent.unread = found === undefined;
          const said = found === undefined ? unsure : taken ? 'Ya hay un proyecto con ese identificador. Elige otro.' : formatError(error);
          send.disabled = false; if (form.isConnected) status.textContent = said; else tell(found === undefined ? 'no sabemos si se creó. Vuelve a Proyecto › Captura y pulsa Crear proyecto: si ya existe, sigue con él.' : `no se ha creado. ${said}`);
          return;
        }
        kept = found;
      }
      doubt = undefined;
      // The server makes every project with the capture off: what was chosen is its first change.
      const { now, error } = chosen === 'off' ? { now: 'off', error: undefined } : await activate(made, chosen);
      const said = now === undefined ? '. No sabemos si la captura se activó; compruébalo aquí.'
        : now !== 'off' ? '. Los agentes ya pueden guardar en él.'
        : error ? `, pero la captura sigue desactivada. ${formatError(error)} Elígela otra vez aquí.` : '. La captura está desactivada: los agentes no podrán guardar nada hasta que la actives aquí.';
      const before = 'el de un intento anterior'; // the name was changed after a lost answer, and the first one had arrived
      if (form.isConnected) try { if (await moved(made, kept === name ? `Proyecto creado${said}` : ['Proyecto creado con el nombre «', isolated(kept), `», ${before}${said}`])) return; } catch { if (form.isConnected) { status.textContent = doneUnread; return; } }
      // A late response must never replace a different view or its form: only the list of projects is drawn again.
      let unread = ''; try { if (!await readAgain()) return; } catch { unread = ' Vuelve a cargar la página para verlo en la lista.'; }
      tell(`creado${kept === name ? '' : ` con este nombre, ${before}`}${said.replace(/aquí\.$/, 'en Proyecto › Captura.')}${unread}`);
    }
    return create;
  }
  /** What the capture is after asking for `chosen`. Without a clear answer the server is asked, because the change may have been made. */
  async function activate(id: string, chosen: string): Promise<{ now?: string; error?: unknown }> {
    const path = `/v1/projects/${encodeURIComponent(id)}/policy`;
    try { return { now: (await api.request<Policy>(path, 'PUT', { capture_mode: chosen, temporal_projection: false })).capture_mode }; }
    catch (error) {
      if (!unanswered(error)) return { now: 'off', error };
      await limitPassed(error);
      try { return { now: (await api.request<Policy>(path)).capture_mode, error }; } catch { return { error }; }
    }
  }

  async function read(id: string, area: HTMLElement, latest: () => number, turn: number): Promise<void> {
    area.replaceChildren(el('p', 'loading', 'Cargando política…')); const gone = () => signal.aborted || latest() !== turn;
    try {
      // What the server extracts is only information: without it the policy is still changed.
      const [policy, capture] = await Promise.all([api.request<Policy>(`/v1/projects/${encodeURIComponent(id)}/policy`, 'GET', undefined, signal), api.capturePolicy(id, signal).catch(() => undefined)]);
      if (!gone()) area.replaceChildren(policyForm(id, policy, capture?.extraction));
    } catch (error) { if (!gone()) failure(area, error, () => read(id, area, latest, turn)); }
  }

  function policyForm(id: string, now: Policy, found: CapturePolicy['extraction']): HTMLElement {
    let lost = false; const form = el('form'); pendingHere(() => lost && form.isConnected, signal); const { mode: capture, asked, agreed } = captureChoice(form, 'capture_mode', now.capture_mode, mode => modes.find(([id]) => id === mode)?.[2] ?? '', () => { feedback.textContent = ''; });
    const temporal = check(form, 'Conservar hechos y relaciones de los nuevos eventos', now.temporal_projection);
    const extraction = el('div'); form.append(extraction); drawExtraction(id, extraction, found);
    form.append(asked); const feedback = formError(form); const save = submitButton(form, 'Guardar política');
    form.addEventListener('submit', async event => {
      event.preventDefault(); if (save.disabled) return;
      if (!agreed()) { feedback.textContent = unconfirmed; return; }
      save.disabled = true;
      try {
        const saved = await api.request<Policy>(`/v1/projects/${encodeURIComponent(id)}/policy`, 'PUT', { capture_mode: capture.value, temporal_projection: temporal.checked });
        const cached = projects.find(project => project.id === id); if (cached) cached.capture_mode = saved.capture_mode; lost = false; feedback.textContent = 'Política guardada.';
      } catch (error) { lost = unanswered(error); feedback.textContent = formatError(error); } finally { save.disabled = false; }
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
