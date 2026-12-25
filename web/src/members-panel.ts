import { MemoryApiError, unanswered, type MemoryApi } from './memory-api.ts';
import { canOpenDiagnostics, offersTo, type Capabilities, type Project, type ProjectMember, type ShareLevel } from './memory-types.ts';
import { adminHelp, levelHelp, levelName, levelNames, levelScopes, permissionNames } from './credentials.ts';
import type { View } from './portal-routes.ts';
import { button, confirmAction, date, doneUnread, el, field, fieldError, formatError, formError, isolated, offering, panel, paragraph, pendingHere, projectChoice, put, submitButton, type Sentence } from './portal-ui.ts';

interface MembersPanel {
  target: HTMLElement; api: MemoryApi; signal: AbortSignal; capabilities: Capabilities; actorId: string; projects: Project[]; projectId: string;
  /** Reads again what this person may do and its projects. */
  reload: () => Promise<{ capabilities: Capabilities; projects: Project[] }>;
  /** The projects of this person have changed: draws the portal in this one, if it can still be entered, and says why. */
  moved: (projectId: string, message: Sentence) => Promise<unknown>;
  go: (view: View, tab?: string) => void;
}

const refused = (error: unknown, code: string) => error instanceof MemoryApiError && error.code === code;

/** «Proyecto › Compartir»: who may enter a project, with which level, and handing the project on. Only for whoever administers one, or has been offered one. */
export function mountMembers({ target, api, signal, actorId, projectId, reload, moved, go, ...now }: MembersPanel): void {
  let { capabilities, projects } = now; let shown = ''; let members: ProjectMember[] = []; let generation = 0;
  let doubt = false; pendingHere(() => doubt, signal); // a change without an answer
  const status = formError(target); status.tabIndex = -1;
  const offers = el('div'); const area = el('div'); target.append(offers, area);
  const title = (id: string) => isolated(projects.find(project => project.id === id)?.title ?? id);
  const manages = (id: string) => !!capabilities.projects?.[id]?.share?.length;
  /** Said where the person is: the button it pressed may no longer exist. */
  const say = (message: Sentence) => { put(status, message); status.focus(); };

  /** One change at a time on these controls. A refusal leaves them as they were. `after` reads and says how things are now: if it fails, the change is still made. What `change` returns is
   * the reason why there was nothing to change. */
  async function act(controls: { disabled: boolean }[], change: () => Promise<string | void>, after: (instead: string | void) => Promise<unknown>): Promise<void> {
    if (controls.some(control => control.disabled)) return;
    controls.forEach(control => { control.disabled = true; }); let instead: string | void;
    try { instead = await change(); }
    catch (error) {
      if (signal.aborted) return;
      doubt = unanswered(error); controls.forEach(control => { control.disabled = false; });
      const gone = refused(error, 'user_not_found'); if (gone) await load();
      if (!signal.aborted) say(gone ? 'Esa persona ya no está en el proyecto o su cuenta está desactivada.' : formatError(error));
      return;
    }
    if (signal.aborted) return;
    doubt = false;
    try { await after(instead); } catch { if (!signal.aborted) say(instead ?? doneUnread); }
  }
  /** An answer to an offer that is not there any more: said, and nothing else to do. */
  async function onOffer(change: () => Promise<unknown>): Promise<string | void> {
    try { await change(); } catch (error) { if (!refused(error, 'invalid_owner_offer')) throw error; return formatError(error); }
  }
  /** The offers are in what this person may do: asked again, and drawn. */
  async function refresh(message: Sentence): Promise<void> {
    const before = shown; const fresh = await reload(); if (signal.aborted) return;
    ({ capabilities, projects } = fresh);
    if (before ? !manages(before) : !offersTo(capabilities, actorId).length) { await moved(before || projectId, message); return; }
    drawOffers(); if (before) await load(); if (!signal.aborted) say(message);
  }

  // ---- what others offer to this person ----

  function drawOffers(): void {
    offers.replaceChildren(...offersTo(capabilities, actorId).map(({ id, offer, fits }) => {
      const box = panel('Te ofrecen un proyecto'); box.append(paragraph('', [...offering(offer), title(id), '», desde el ' + date(offer.at) + '. Si aceptas, pasa a ser tuyo: decides qué se guarda y quién entra.']));
      const quota = capabilities.project_quota; const accept = button('Aceptar el proyecto', () => void answer(true), 'button primary'); const decline = button('Rechazar', () => void answer(false), 'button secondary');
      box.append(el('p', 'hint', fits ? 'Si no lo esperabas, recházalo: no cambia nada.' : quota ? `Tienes ${quota.used} de ${quota.limit} proyectos: no cabe otro. Pasa antes uno tuyo a otra persona.` : 'Ahora no puedes aceptarlo.'));
      const bar = el('div', 'card-actions'); bar.append(...(fits ? [accept] : []), decline); box.append(bar);
      const answer = (yes: boolean) => act([accept, decline], () => onOffer(() => yes ? api.acceptProject(id) : api.declineProject(id)),
        instead => yes && !instead ? moved(id, ['El proyecto «', title(id), '» ya es tuyo.']) : refresh(instead ?? 'Oferta rechazada.'));
      return box;
    }));
  }

  // ---- one project ----

  const list = el('div'); const transfer = el('div');
  function show(id: string): void {
    shown = id; members = []; const grid = el('div', 'settings-grid access-grid'); const people = panel('Quién puede entrar');
    people.append(button('Actualizar la lista', () => { void refresh('Lista actualizada.').catch(error => { if (!signal.aborted) say(formatError(error)); }); }, 'button secondary'), list);
    list.replaceChildren(el('p', 'loading', 'Cargando…')); transfer.replaceChildren();
    const side = el('div'); side.append(adding(id), transfer); grid.append(people, side); place.replaceChildren(grid); void load();
  }
  async function load(): Promise<void> {
    const id = shown; const current = ++generation;
    try {
      const items = await api.members(id); if (signal.aborted || current !== generation) return;
      members = items; doubt = false; list.replaceChildren(...members.map(row)); drawTransfer();
    } catch (error) {
      if (signal.aborted || current !== generation) return;
      list.replaceChildren(el('p', 'field-error', formatError(error)), button('Volver a intentar', () => void load(), 'button secondary')); transfer.replaceChildren();
    }
  }

  function row(member: ProjectMember): HTMLElement {
    const id = shown; const me = member.actor_id === actorId; const name = () => isolated(member.username);
    const box = el('article', 'access-row'); const heading = el('h3'); heading.id = `member-${crypto.randomUUID()}`; heading.append(name());
    const badges = el('p', 'badges'); for (const label of [member.owner ? 'Propietario' : member.admin ? 'Administra' : '', me ? 'Tú' : '']) if (label) badges.append(el('span', 'badge', label));
    box.append(heading); if (badges.childNodes.length) box.append(badges);
    box.append(el('p', 'hint', member.owner || member.admin ? adminHelp : member.level ? `${levelName(member.level)}. ${levelHelp[member.level]}` : permissionNames(member.permissions)));
    if (member.owner) return box;
    const form = el('form', 'access-actions'); form.setAttribute('aria-labelledby', heading.id); const feedback = el('p', 'form-status'); feedback.setAttribute('role', 'status'); const controls: { disabled: boolean }[] = [];
    if (member.admin) { if (!me) box.append(el('p', 'hint', 'Para dejarle solo leer o escribir, quítale el acceso y vuelve a dárselo con ese nivel.')); }
    else {
      const wanted = levelField(form, 'member-level', member.level ?? '', capabilities.projects?.[id]?.share ?? []); const send = submitButton(form, 'Cambiar nivel'); send.className = 'button secondary'; controls.push(wanted, send);
      form.addEventListener('submit', event => {
        event.preventDefault(); const level = wanted.value as ShareLevel | '';
        if (!level || level === member.level) { feedback.textContent = level ? 'Ya tiene ese nivel.' : 'Elige un nivel.'; return; }
        feedback.textContent = ''; const lost = member.permissions.filter(permission => !levelScopes[level].includes(permission));
        const change = () => act(controls, async () => { await api.setMember(id, member.actor_id, level); }, async () => { await load(); if (!signal.aborted) say(['«', name(), `» tiene ahora: ${levelName(level)}.`]); });
        if (!lost.length) { void change(); return; }
        const less = [lost.includes('read') ? 'de leer y buscar' : '', lost.some(permission => permission !== 'read') ? 'de guardar, validar y publicar' : ''].filter(Boolean).join(' y ');
        confirmAction(signal, 'Cambiar el nivel', ['«', name(), `» dejará ${less} en «`, title(id), '», salvo que administre Kairos. Vale también para sus agentes y tokens, desde su próxima petición. Lo guardado no se borra.'], () => void change());
      });
    }
    const end = button(me ? 'Salir del proyecto' : 'Quitar acceso', me ? leave : remove, 'button danger quiet'); end.setAttribute('aria-describedby', heading.id); controls.push(end); form.append(end, feedback); box.append(form);
    return box;

    function remove(): void {
      const offered = capabilities.projects?.[id]?.owner_offer?.to === member.actor_id;
      confirmAction(signal, 'Quitar el acceso', ['«', name(), '» dejará de ver «', title(id), '» en su próxima petición, y sus agentes y tokens también, salvo que administre Kairos. Lo que ha guardado se queda. Si vuelves a darle acceso, sus tokens vigentes volverán a servir.', ...(offered ? [' También se retira la oferta de pasarle el proyecto.'] : [])], () => void act(controls, async () => { await api.removeMember(id, member.actor_id); }, async () => {
        const said: Sentence = ['Acceso quitado a «', name(), '».']; if (offered) await refresh(said); else { await load(); if (!signal.aborted) say(said); }
      }));
    }
    function leave(): void {
      const alone = !members.some(other => other.admin && other !== member); const stays = canOpenDiagnostics(capabilities);
      confirmAction(signal, 'Salir del proyecto', stays ? ['Dejarás de estar en la lista de «', title(id), '», pero seguirás entrando, porque administras Kairos. Tus agentes y tokens también seguirán llegando.']
        : ['Dejarás de ver «', title(id), '» en tu próxima petición, y tus agentes y tokens también. Lo que has guardado se queda. Para volver, alguien que lo administre tendrá que darte acceso.', ...(alone ? [' Nadie más lo administra: después solo podrá hacerlo quien administra Kairos.'] : [])],
      () => void act(controls, async () => { await api.removeMember(id, actorId); }, () => moved(stays ? id : '', ['Has salido de «', title(id), '».'])));
    }
  }

  function adding(id: string): HTMLElement {
    const box = panel('Dar acceso a una persona'); const form = el('form'); box.append(form);
    const who = field(form, 'Correo o usuario', { name: 'member', max: 320, hint: 'Escríbelo completo. Tiene que haber entrado ya en Kairos.' }) as HTMLInputElement; who.autocomplete = 'off'; who.spellcheck = false;
    const level = levelField(form, 'member-level', 'read', capabilities.projects?.[id]?.share ?? [], true);
    const send = submitButton(form, 'Dar acceso'); const feedback = formError(form); const report = fieldError(who, feedback); const help = el('div'); form.append(help);
    form.addEventListener('submit', async event => {
      event.preventDefault(); if (send.disabled) return;
      report(); help.replaceChildren(); const wanted = level.value as ShareLevel; const asked = who.value.trim(); if (!asked) { report('Escribe el correo o el usuario.'); return; }
      send.disabled = true; let sent = false;
      try {
        const found = await api.lookupUser(asked); if (signal.aborted) return;
        if (found.actor_id === actorId) { report('Eres tú: ya puedes entrar.'); return; }
        // Asked now: giving a level replaces the one it had, and nobody must lose access by being added again.
        const items = await api.members(id); if (signal.aborted) return;
        if (items.some(member => member.actor_id === found.actor_id)) { await load(); if (!signal.aborted) report('Ya tiene acceso. Cambia su nivel en la lista.'); return; }
        sent = true; await api.setMember(id, found.actor_id, wanted); sent = false; if (signal.aborted) return;
        who.value = ''; await load(); if (signal.aborted) return; put(feedback, ['«', isolated(found.username), `» ya tiene acceso: ${levelName(wanted)}.`]); who.focus();
      } catch (error) {
        if (signal.aborted) return;
        doubt = sent && unanswered(error);
        if (!refused(error, 'user_not_found')) { report(formatError(error)); return; }
        const invites = capabilities.actions.includes('invites.manage');
        report('No hay nadie con ese correo o usuario. Revisa que esté completo.' + (invites ? '' : ' Si aún no ha entrado nunca, pide a quien administra Kairos que le invite.'));
        if (invites) help.append(button('Invitar a una persona', () => go('diagnostics', 'users'), 'button secondary'));
      } finally { send.disabled = false; }
    });
    return box;
  }

  function drawTransfer(): void {
    const id = shown; const mine = capabilities.projects?.[id]; transfer.replaceChildren(); if (!mine?.owner) return;
    const box = panel('Pasar el proyecto a otra persona'); transfer.append(box); const offer = mine.owner_offer; const owner = members.find(member => member.owner);
    if (offer) {
      const receiver = members.find(member => member.actor_id === offer.to);
      if (offer.to === actorId) { box.append(el('p', 'hint', 'Te lo han ofrecido: responde al principio de esta página.')); return; }
      box.append(paragraph('', ['Ofrecido a ', ...(receiver ? ['«', isolated(receiver.username), '»'] : ['una persona que no está en la lista']), ` el ${date(offer.at)}. Está esperando su respuesta: hasta que acepte no cambia nada.`]));
      const back = button('Retirar la oferta', () => void act([back], () => onOffer(() => api.withdrawOffer(id)), instead => refresh(instead ?? 'Oferta retirada.')), 'button secondary'); box.append(back); return;
    }
    const choices = members.filter(member => !member.owner && member.actor_id !== actorId).map((member): [string, string] => [member.actor_id, member.username]);
    if (canOpenDiagnostics(capabilities) && owner?.actor_id !== actorId) choices.push([actorId, 'Yo']);
    box.append(el('p', 'muted', owner ? 'La otra persona tiene que aceptarlo en Kairos.' : 'Este proyecto no tiene propietario. Quien lo reciba tiene que aceptarlo en Kairos.'));
    if (!choices.length) { box.append(el('p', 'hint', 'Dale antes acceso: después podrás elegirla aquí.')); return; }
    const form = el('form'); const to = field(form, 'Nuevo propietario', { name: 'new-owner', value: choices[0][0], choices }); const send = submitButton(form, 'Ofrecer el proyecto'); box.append(form);
    form.addEventListener('submit', event => {
      event.preventDefault(); const receiver = to.value; const name = () => receiver === actorId ? ['aceptes'] : ['«', isolated(choices.find(([key]) => key === receiver)![1]), '» acepte'];
      confirmAction(signal, 'Pasar el proyecto', ['Cuando ', ...name(), ', «', title(id), receiver === actorId ? '» será tuyo.' : '» será suyo, y podrá quitarte el acceso.', ' Hasta entonces no cambia nada. ', owner?.actor_id === actorId ? 'Tú seguirás administrándolo.' : owner ? 'Quien lo tiene ahora conserva sus permisos.' : ''],
        () => void act([to, send], async () => { await api.offerProject(id, receiver); }, () => refresh(receiver === actorId ? 'Hecho. Ahora acéptalo.' : 'Oferta enviada. La verá al abrir Kairos.')));
    });
  }

  const place = el('div'); drawOffers();
  if (projectId && !manages(projectId)) {
    if (projects.some(project => project.id === projectId)) area.append(paragraph('hint', ['No administras «', title(projectId), `»: quien lo hace decide quién entra. Tu acceso: ${permissionNames(capabilities.projects?.[projectId]?.permissions ?? [])}.`]));
  } else if (projectId) { area.append(place); show(projectId); }
  else { const mine = projects.filter(project => manages(project.id)); if (mine.length) { projectChoice(area, 'share-project', mine, show); area.append(place); } }
}

/** The levels, with what the chosen one does. In a list of people only what it would change to is said. */
function levelField(form: HTMLElement, name: string, value: ShareLevel | '', levels: ShareLevel[], always = false): HTMLSelectElement {
  const box = el('div', 'level-field'); const choices = levelNames.filter(([id]) => levels.includes(id)); const help = el('p', 'hint'); help.id = `level-${crypto.randomUUID()}`;
  const input = field(box, 'Nivel de acceso', { name, value, choices: value ? choices : [['', 'Elige un nivel'], ...choices] }) as HTMLSelectElement; input.setAttribute('aria-describedby', help.id);
  const tell = () => { help.textContent = input.value && (always || input.value !== value) ? levelHelp[input.value as ShareLevel] : ''; };
  input.addEventListener('change', tell); tell(); box.append(help); form.append(box); return input;
}
