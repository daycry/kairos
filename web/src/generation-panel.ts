import { unanswered, type MemoryApi } from './memory-api.ts';
import type { Generation, GenerationInput, GenerationProvider, GenerationRequest } from './memory-types.ts';
import { button, check, confirmAction, date, el, field, formatError, formError, isolated, panel, pendingHere, submitButton } from './portal-ui.ts';

interface GenerationPanel { target: HTMLElement; api: MemoryApi; signal: AbortSignal }

const providers: Record<string, string> = {
  off: 'Apagada', local: 'Servidor compatible con OpenAI', openai: 'OpenAI', anthropic: 'Anthropic', opencode: 'OpenCode Cloud',
};
const yesNo = (value: boolean) => value ? 'sí' : 'no';

/** «Generación de texto» (CA-76), for the global administrator. The portal only asks for a change: whoever has Docker on the server applies it with a command, which asks for the key. There is no field for a key here. */
export function mountGenerationPanel({ target, api, signal }: GenerationPanel): void {
  const section = panel('Generación de texto', 'El modelo de lenguaje que extrae aprendizajes y redacta respuestas. Buscar y guardar memoria funcionan sin él.');
  const content = el('div'); const status = formError(section); status.tabIndex = -1;
  section.append(button('Actualizar', () => void refresh(), 'button secondary'), content);
  target.append(section);
  /** Said where the user is: the button it pressed may no longer exist. */
  const say = (message: string) => { status.textContent = message; status.focus(); };
  let turn = 0; let doubt = false; pendingHere(() => doubt, signal); // a change without an answer

  async function refresh(): Promise<void> {
    const id = ++turn;
    status.textContent = '';  // the same error again is announced again
    try {
      const found = await api.generation();
      if (!signal.aborted && turn === id) show(found);
    } catch (error) {
      if (signal.aborted || turn !== id) return;
      content.replaceChildren();
      status.textContent = formatError(error);  // in the live region: a screen reader says it
    }
  }

  function show(found: Generation): void {
    doubt = false; turn++;  // an older answer that is still on its way is not painted over this one
    content.replaceChildren(inUse(found));
    if (found.managed !== 'package') {
      content.append(el('p', 'hint', 'Esta instalación se configura con variables de entorno: aquí solo se consulta. Cambia MEMORY_LLM_MODEL, MEMORY_EXTRACT_ENABLED y MEMORY_CORPUS_ANSWER en el .env del servidor, '
        + 'pon OLLAMA_ALLOW_CHAT=1 si activas alguna función, y vuelve a desplegar.'));
      return;
    }
    if (found.pending) content.append(waiting(found.pending, found.command ?? ''));
    content.append(changeForm(found));
  }

  function inUse(found: Generation): HTMLElement {
    const box = el('article', 'access-row'); box.append(el('h3', '', 'En uso'));
    if (!found.applied) box.append(el('p', 'hint', 'El cambio está aplicado y Kairos se reinicia para usarlo. Puede tardar medio minuto o algo más: pulsa entonces «Actualizar».'));
    box.append(...values(found));
    if (found.key_configured !== null && found.provider !== 'off') box.append(el('p', 'hint', 'Clave de API: ' + (found.key_configured ? 'guardada' : 'sin clave')));
    return box;
  }

  function waiting(change: GenerationRequest, command: string): HTMLElement {
    const box = el('article', 'access-row'); const badge = el('span', 'badge', 'Pendiente'); badge.dataset.status = 'pending';
    const who = el('p', 'hint'); who.append(el('span', '', 'Pedido por '), isolated(change.requested_by ?? 'la consola'), el('span', '', ' · ' + date(change.requested_at)));
    box.append(el('h3', '', 'Cambio pedido'), badge, ...values(change), who);
    box.append(el('p', '', 'Todavía no se ha aplicado. Ejecuta esta orden en el servidor: muestra el cambio, pide que lo confirmes y, si hace falta, pide la clave de API en la terminal, sin mostrarla. Kairos se reinicia solo al terminar.'));
    const line = field(box, 'Orden', { name: 'generation-command', value: command, multiline: true, hint: 'Si instalaste con el ZIP, quita «-f kairos-compose.yaml». Si tu proyecto o tu fichero Compose se llaman de otra forma, usa esos nombres.' }) as HTMLTextAreaElement;
    line.readOnly = true; line.spellcheck = false; line.rows = 2;
    box.append(button('Copiar orden', async () => {
      try { await navigator.clipboard.writeText(command); say('Orden copiada.'); }
      catch { line.select(); status.textContent = 'Seleccionada. Usa la opción Copiar de tu navegador.'; }
    }, 'button secondary'));
    const cancel = button('Retirar el cambio', () => confirmAction(signal, 'Retirar el cambio', 'Kairos sigue con la configuración en uso.', async () => {
      cancel.disabled = true;
      await act(() => api.cancelGeneration(change.id), 'Cambio retirado.');
      cancel.disabled = false;
    }), 'button danger quiet');
    box.append(cancel);
    return box;
  }

  function changeForm(found: Generation): HTMLElement {
    const form = el('form'); form.append(el('h3', '', found.pending ? 'Pedir otro cambio' : 'Cambiar'));
    const provider = field(form, 'Proveedor', { name: 'generation-provider', value: found.provider ?? 'off', choices: Object.entries(providers) });
    const address = el('div'); const options = el('div'); form.append(address, options);
    const endpoint = field(address, 'Dirección del servidor', { name: 'generation-endpoint', value: found.endpoint ?? '', max: 500,
      hint: 'La URL base, por ejemplo http://host.docker.internal:8080/v1. Con clave, tiene que ser https://.' });
    const model = field(options, 'ID del modelo', { name: 'generation-model', value: found.model ?? '', max: 160 });
    const extraction = check(options, 'Extraer aprendizajes de las capturas', found.extraction); extraction.name = 'generation-extraction';
    const answers = check(options, 'Generar respuestas sobre un corpus', found.answers); answers.name = 'generation-answers';
    options.append(el('p', 'hint', 'La extracción envía al proveedor cada captura que procesa; las respuestas, la pregunta y sus fuentes. Pueden tener coste. No escribas aquí la clave de API: la pide la orden que aplica el cambio.'));
    const adapt = () => { address.hidden = provider.value !== 'local'; options.hidden = provider.value === 'off'; };
    provider.addEventListener('change', adapt); adapt();
    const send = submitButton(form, 'Pedir el cambio');
    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (send.disabled) return;
      send.disabled = true;
      const on = provider.value !== 'off';
      const input: GenerationInput = { provider: provider.value as GenerationProvider, model: on ? model.value.trim() : '', endpoint: provider.value === 'local' ? endpoint.value.trim() : '',
        extraction: on && extraction.checked, answers: on && answers.checked };
      await act(() => api.requestGeneration(input), 'Cambio pedido. Falta aplicarlo en el servidor.');
      send.disabled = false;
    });
    return form;
  }

  async function act(action: () => Promise<Generation>, done: string): Promise<void> {
    try {
      const found = await action();
      if (signal.aborted) return;
      show(found); say(done);
    } catch (error) {
      if (!signal.aborted) { doubt = unanswered(error); say(formatError(error)); }
    }
  }
  void refresh();
}

function values(of: Generation | GenerationRequest): HTMLElement[] {
  if (of.provider === 'off') return [el('p', '', providers.off)];
  return [...(of.provider ? [el('p', '', providers[of.provider] ?? of.provider)] : []), el('p', 'hint', 'Modelo: ' + (of.model ?? 'sin modelo')),
    ...(of.endpoint ? [el('p', 'hint', 'Dirección: ' + of.endpoint)] : []), el('p', 'hint', `Extracción: ${yesNo(of.extraction)} · Respuestas: ${yesNo(of.answers)}`)];
}
