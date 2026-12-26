import type { Capabilities, Project } from './memory-types.ts';
import type { View } from './portal-routes.ts';
import { button, check, el, field, formError, isolated, panel, paragraph, projectChoice } from './portal-ui.ts';

interface AgentPanel {
  target: HTMLElement; capabilities: Capabilities; projects: Project[]; projectId: string;
  go: (view: View, tab?: string, fromTab?: boolean, place?: { project?: string }) => void;
}
type Agent = 'claude' | 'codex' | 'opencode2' | 'opencode1' | 'cursor';
interface Step { title: string; where?: string; commands: string[]; then?: string; code?: boolean }
interface Way { title: string; about: string; steps: Step[] }

const agents: [Agent, string][] = [['claude', 'Claude Code'], ['codex', 'Codex'], ['opencode2', 'OpenCode 2'], ['opencode1', 'OpenCode 1'], ['cursor', 'Cursor']];
/** The recommended version of the plugin, written only here: change it with each release of kairos-mem (docs/server-install.md, «Publish the registry file of a release»). */
export const recommendedKairosMem = '1.11.0';
/** Every command below is in its README or its docs/sync.md, or in docs/install.md of Kairos: none is made up here. */
const install = `npm i -g https://github.com/daycry/kairos-mem/releases/download/kairos-mem--v${recommendedKairosMem}/daycry-kairos-mem-${recommendedKairosMem}.tgz`;

/** The tools of Kairos in the agent. The program signs in by itself, with a browser. */
const tools: Partial<Record<Agent, (origin: string) => Step[]>> = {
  claude: origin => [{ title: 'Añade Kairos y entra', commands: [`claude mcp add --transport http kairos ${origin}/mcp`, 'claude mcp login kairos'] }],
  codex: origin => [{ title: 'Añade Kairos y entra', commands: [`codex mcp add kairos --url ${origin}/mcp`, 'codex mcp login kairos'] }],
  opencode1: origin => [{ title: 'Añade Kairos a opencode.json', commands: [`{"mcp": {"kairos": {"type": "remote", "url": "${origin}/mcp"}}}`] }, { title: 'Entra', commands: ['opencode mcp auth kairos'] }],
};
/** How kairos-mem gets into each program, before and after its own command is installed and the project linked. */
const plugin: Partial<Record<Agent, { first?: Step; last?: Step }>> = {
  claude: { first: { title: 'Instala kairos-mem', commands: ['claude plugin marketplace add daycry/kairos-mem', 'claude plugin install kairos-mem@kairos-mem'], then: 'Reinicia Claude Code.' } },
  codex: { first: { title: 'Instala kairos-mem', commands: ['codex plugin marketplace add daycry/kairos-mem', 'codex plugin add kairos-mem@kairos-mem'], then: 'Abre Codex, escribe /hooks y aprueba los de kairos-mem. Hasta entonces no guarda nada.' } },
  opencode2: { last: { title: 'Actívalo en OpenCode', commands: ['kairos-mem setup --client opencode --yes'], then: 'Reinicia OpenCode.' } },
  cursor: { last: { title: 'Actívalo en Cursor', commands: ['kairos-mem setup --client cursor --yes'] } },
};

/** Each `kairos-mem login` replaces the one before: a project that is not marked in the last one stops syncing. */
const everyProject = 'Si usas varios proyectos con este Kairos, márcalos todos: cada entrada sustituye a la anterior.';

/** What to do in `agent`. `project`: the one its memory goes to, '' without one to write in. `device`: that computer has no browser. */
export function waysOf(agent: Agent, origin: string, project: string, device: boolean): Way[] {
  const ways: Way[] = []; const own = tools[agent]; const extra = plugin[agent];
  if (own && !device) ways.push({ title: 'Que el agente consulte Kairos', about: 'Se abre el navegador y eliges a qué proyectos llega y durante cuánto tiempo.', steps: own(origin) });
  if (!extra) return ways;
  const steps: Step[] = [...(extra.first ? [extra.first] : []), { title: extra.first ? 'Instala también su orden, para la terminal' : 'Instala kairos-mem', commands: [install] }];
  if (project) {
    steps.push({ title: 'Enlaza tu repositorio con el proyecto', where: 'Dentro de la carpeta del repositorio:', commands: [`kairos-mem setup --url ${origin} --project ${project} --yes`] });
    if (extra.last) steps.push({ ...extra.last, where: 'En la misma carpeta:' });
    steps.push(device ? { title: 'Entra con un código', commands: ['kairos-mem login --device'], then: 'Enseña una dirección y un código de 8 letras. Ábrela en tu móvil o en otro equipo, escribe el código y marca el proyecto. ' + everyProject + ' Aprueba solo un código que acabes de pedir tú.', code: true }
      : { title: 'Entra', commands: ['kairos-mem login'], then: 'Se abre el navegador. Marca el proyecto: al principio no hay ninguno marcado. ' + everyProject });
    if (agent === 'opencode2' && !device) steps.push({ title: 'Deja que el agente consulte Kairos', commands: ['opencode mcp auth kairos'] });
    steps.push({ title: 'Comprueba que funciona', commands: ['kairos-mem doctor --online'] });
  }
  ways.push({ title: 'Memoria automática con kairos-mem', about: 'Anota las decisiones y lo pendiente de cada sesión y se lo da al agente en la siguiente. Necesita git y Node.js 20.12 o posterior.', steps });
  return ways;
}

/** «Proyecto › Conectar agente»: the commands of the program each person uses, with the address of this Kairos and no key. */
export function mountConnect({ target, capabilities, projects, projectId, go }: AgentPanel): void {
  // The only way to a session is Google, which comes back to the public address: the one this page is open in.
  const origin = location.origin; const writable = projects.filter(project => capabilities.projects?.[project.id]?.permissions.includes('write')); const here = projects.find(project => project.id === projectId);
  let project = projectId ? writable.find(item => item.id === projectId)?.id ?? '' : writable[0]?.id ?? '';
  const box = panel('Conectar un agente', 'Elige tu programa y copia las órdenes en una terminal de ese equipo. No necesitas ninguna clave.'); target.append(box);
  const agent = field(box, 'Programa', { name: 'connect-client', value: 'claude', choices: agents }); const device = check(box, 'Ese equipo no tiene navegador (un servidor, o por SSH)'); device.name = 'connect-device';
  const steps = el('div', 'agent-ways');
  if (!projectId && writable.length) projectChoice(box, 'connect-project', writable, id => { project = id; draw(); });
  box.append(steps); agent.addEventListener('change', draw); device.addEventListener('change', draw); draw(); target.append(other());

  function draw(): void {
    const chosen = agent.value as Agent; const ways = waysOf(chosen, origin, project, device.checked); steps.replaceChildren();
    if (chosen === 'cursor') steps.append(el('p', 'callout', 'Sin probar en un Cursor real: estas órdenes siguen su documentación. Para que además consulte Kairos, quien administra el servidor tiene que permitir antes la vuelta a www.cursor.com.'));
    if (device.checked && ways.length) steps.append(el('p', 'hint', 'Sin navegador, solo kairos-mem puede entrar.'));
    if (!ways.length) steps.append(el('p', 'callout', 'OpenCode 1 necesita un navegador en ese equipo. Sin él, usa otro programa de la lista con kairos-mem.'));
    const target_ = projects.find(item => item.id === project);
    if (target_?.capture_mode === 'off') {
      const warning = el('div', 'callout'); const mine = capabilities.delegate_keys[project]?.includes('admin');
      warning.append(paragraph('', ['La captura de «', isolated(target_.title), '» está desactivada: Kairos no guardará lo que envíe el agente.', mine ? '' : ' La activa quien administra el proyecto.']));
      if (mine) warning.append(button('Activar la captura', () => go('project', 'capture', false, { project }), 'button secondary')); steps.append(warning);
    }
    for (const way of ways) {
      const section = el('section', 'agent-way'); const list = el('ol'); section.append(el('h3', '', way.title), el('p', 'muted', way.about), list); steps.append(section);
      for (const step of way.steps) {
        const item = el('li'); item.append(el('h4', '', step.title)); if (step.where) item.append(el('p', 'hint', step.where)); item.append(...step.commands.map(command));
        if (step.then) item.append(el('p', 'hint', step.then)); if (step.code) { const link = el('a', '', 'Escribir el código'); link.href = '/app/device'; item.append(link); }
        list.append(item);
      }
    }
    if (!project && ways.some(way => way.title.includes('kairos-mem'))) steps.append(paragraph('callout', ['Para guardar esa memoria en Kairos necesitas permiso de escritura', ...(here ? [' en «', isolated(here.title), '»'] : [' en algún proyecto']), '. Mientras tanto, kairos-mem la guarda en tu equipo.']));
  }
  function command(value: string): HTMLElement {
    const row = el('div', 'command'); const code = el('code', '', value); const copy = button('Copiar', async () => { said.textContent = await copied(value) ? 'Copiado.' : 'No se ha podido copiar. Selecciona el texto y cópialo.'; }, 'button secondary'); copy.setAttribute('aria-label', `Copiar: ${value}`);
    const pre = el('pre'); pre.append(code); row.append(pre, copy); const said = formError(row); return row;
  }
  async function copied(value: string): Promise<boolean> { try { await navigator.clipboard.writeText(value); return true; } catch { return false; } }
  function other(): HTMLElement {
    const more = el('details', 'panel'); more.append(el('summary', '', 'Otro programa, o una automatización'));
    const endpoint = field(more, 'Dirección de la plataforma', { name: 'agent-endpoint', value: origin, hint: 'Un programa con MCP se conecta a esta dirección seguida de /mcp/ y entra con tu cuenta. La API HTTP está en /v1.' }) as HTMLInputElement; endpoint.readOnly = true;
    const said = formError(more); more.append(button('Copiar dirección', async () => { if (await copied(origin)) said.textContent = 'Dirección copiada.'; else { endpoint.select(); said.textContent = 'Dirección seleccionada. Usa Copiar en el navegador.'; } }, 'button secondary'));
    if (Object.keys(capabilities.delegate_keys).length) more.append(el('p', 'hint', 'Un proceso de CI, que no puede iniciar sesión, necesita un token.'), button('Crear un token', () => go('project', 'keys'), 'button secondary'));
    return more;
  }
}
