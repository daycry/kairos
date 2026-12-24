import type { MemoryApi } from './memory-api.ts';
import type { Capabilities, Policy, Project } from './memory-types.ts';
import { button, check, el, empty, field, formatError, formError, panel, submitButton } from './portal-ui.ts';

interface CapturePanel {
  target: HTMLElement; api: MemoryApi; signal: AbortSignal; capabilities: Capabilities; projects: Project[]; projectId: string;
  failure: (target: HTMLElement, error: unknown, retry?: () => void) => void;
  /** Reads the projects again and draws the portal, while `current` says that this form is still on the page. */
  created: (current: () => boolean) => Promise<void>;
}

/** Create a project and decide what it captures. */
export function mountCapture({ target, api, signal, capabilities, projects, projectId, failure, created }: CapturePanel): void {
  const canCreate = capabilities.actions.includes('projects.create');
  const allowed = projects.filter(project => capabilities.delegate_keys[project.id]?.includes('admin'));
  if (!canCreate && !allowed.length) { target.append(panel('Configuración administrada', 'Pide a un administrador los cambios de política o acceso.')); return; }
  const grid = el('div', 'settings-grid'); const create = panel('Crear proyecto', 'La memoria empieza con la captura desactivada. Puedes activarla después de revisar la política.');
  const form = el('form'); const id = field(form, 'Identificador', { name: 'id', required: true, max: 64, hint: 'Minúsculas, números, guiones y guiones bajos.' }) as HTMLInputElement; id.pattern = '[a-z0-9][a-z0-9_-]{0,63}';
  const title = field(form, 'Nombre del proyecto', { name: 'title', required: true, max: 200 }); const formStatus = formError(form); const send = submitButton(form, 'Crear proyecto'); create.append(form);
  form.addEventListener('submit', async e => {
    e.preventDefault();
    if (send.disabled) return;
    send.disabled = true;
    try {
      await api.request('/v1/projects', 'POST', { id: id.value, title: title.value, capture_mode: 'off', temporal_projection: false });
      // A late response must never replace a different view or its form.
      if (form.isConnected) await created(() => form.isConnected);
    } catch (err) {
      if (form.isConnected) formStatus.textContent = formatError(err);
    } finally { send.disabled = false; }
  });
  const policy = panel('Política de captura', 'La activación permite recibir los tipos de memoria elegidos. El contenido completo necesita consentimiento adicional en cada cliente.');
  if (!allowed.length) empty(policy, 'Sin proyectos', 'Crea el primer proyecto para configurar su captura.');
  else {
    const selector = field(policy, 'Proyecto', { name: 'policy-project', value: allowed.find(p => p.id === projectId)?.id ?? allowed[0].id, choices: allowed.map(p => [p.id, p.title]) }); const policyArea = el('div'); policy.append(policyArea);
    let request = 0; const read = async () => { const current = ++request; policyArea.replaceChildren(el('p', 'loading', 'Cargando política…'));
      try { const p = await api.request<Policy>(`/v1/projects/${encodeURIComponent(selector.value)}/policy`, 'GET', undefined, signal); if (current !== request || signal.aborted || !policyArea.isConnected) return; policyArea.replaceChildren();
        const f = el('form'); const capture = field(f, 'Memoria que se puede capturar', { name: 'capture_mode', value: p.capture_mode, choices: [['off', 'Desactivada'], ['summary', 'Resúmenes y aprendizajes'], ['full', 'Contenido completo (opt-in)']] });
        const temporal = check(f, 'Conservar hechos y relaciones de los nuevos eventos', p.temporal_projection);
        const extracts = capabilities.features?.server_extraction; if (typeof extracts === 'boolean') f.append(el('p', 'hint', extracts ? 'El servidor extrae hechos del texto de cada memoria.' : 'El servidor no extrae hechos del texto: solo guarda los que envían los agentes.'));
        const consent = check(f, 'He revisado la captura de contenido completo y su consentimiento explícito en los clientes.', false);
        const feedback = formError(f); const save = submitButton(f, 'Guardar política'); f.addEventListener('submit', async e => { e.preventDefault();
          if (capture.value === 'full' && !consent.checked) { feedback.textContent = 'Confirma la revisión del consentimiento para activar contenido completo.'; return; }
          save.disabled = true; try { const saved = await api.request<Policy>(`/v1/projects/${encodeURIComponent(selector.value)}/policy`, 'PUT', { capture_mode: capture.value, temporal_projection: temporal.checked });
            const cached = projects.find(p => p.id === selector.value); if (cached) cached.capture_mode = saved.capture_mode; feedback.textContent = 'Política guardada.';
          } catch (error) { feedback.textContent = formatError(error); } finally { save.disabled = false; }
        }); policyArea.append(f);
      } catch (e) { if (current === request && !signal.aborted) failure(policyArea, e, () => void read()); }
    }; selector.addEventListener('change', () => void read()); void read();
  }
  if (canCreate) grid.append(create);
  grid.append(policy); target.append(grid);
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
