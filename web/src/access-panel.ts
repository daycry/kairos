import { MemoryApiError, type MemoryApi } from './memory-api.ts';
import type { ApiKey, Capabilities, IssuedKey, ListedUser, Project, ProjectGrant, Scope, ShareLevel } from './memory-types.ts';
import { keyKind, keyOrigin, levelNames, levelScopes, permissionNames, scopeNames, tokenDays } from './credentials.ts';
import { mountInvitations } from './invitations-panel.ts';
import { button, check, confirmAction, date, el, field, fieldError, formatError, formError, isolated, panel, panelDialog, sessionRows, submitButton } from './portal-ui.ts';

interface AccessPanel {
  target: HTMLElement;
  api: MemoryApi;
  capabilities: Capabilities;
  signal: AbortSignal;
  actorId: string;
  projects: Project[];
  projectId: string;
  projectSettings: (area: HTMLElement, allowed: Project[], canCreate: boolean) => void;
  signedOut: () => void;
  protectNavigation: (busy: boolean) => void;
}
type Section = 'projects' | 'keys' | 'users';

export function mountAccessPanel(options: AccessPanel): void {
  const { target, signal, capabilities, projectSettings } = options;
  const tabs = el('nav', 'settings-tabs'); tabs.setAttribute('aria-label', 'Configuración');
  const sections: [Section, string][] = [];
  const canCreate = capabilities.actions.includes('projects.create');
  const policies = options.projects.filter(project => capabilities.delegate_keys[project.id]?.includes('admin'));
  if (canCreate || policies.length) sections.push(['projects', 'Proyectos y políticas']);
  if (Object.keys(capabilities.delegate_keys).length) sections.push(['keys', 'Tokens y claves']);
  if (capabilities.actions.includes('users.list')) sections.push(['users', 'Usuarios']);
  const initial = sections[0]?.[0];
  if (!initial) target.append(panel('Configuración administrada', 'Pide a un administrador los cambios de política o acceso.'));
  // Losing the last project does not remove a person's existing inventory.
  // Keep the read opt-in and separate from the ability to issue new tokens.
  if (!Object.keys(capabilities.delegate_keys).length && capabilities.actions.includes('account.sessions')) {
    sections.push(['keys', 'Mis tokens y claves']);
  }
  if (!sections.length) return;
  const area = el('div');
  const progress = formError(target);
  function setIssuing(busy: boolean) {
    options.protectNavigation(busy);
    for (const tab of tabs.querySelectorAll('button')) tab.disabled = busy;
    area.inert = busy;
    area.setAttribute('aria-busy', String(busy));
    progress.textContent = busy ? 'Creando el token. Espera a guardarlo antes de cambiar de vista.' : '';
  }
  let visit: AbortController;
  signal.addEventListener('abort', () => visit?.abort(), { once: true });
  function show(section: Section) {
    if (area.inert || area.dataset.current === section) return;
    visit?.abort(); visit = new AbortController();
    area.replaceChildren(); area.dataset.current = section;
    for (const child of tabs.querySelectorAll('button')) child.setAttribute('aria-current', child.dataset.section === section ? 'page' : 'false');
    if (section === 'projects') projectSettings(area, policies, canCreate);
    else mountDirectory({ ...options, target: area, signal: visit.signal, setIssuing }, section);
  }
  for (const [id, title] of sections) {
    const tab = button(title, () => show(id), 'button secondary'); tab.dataset.section = id; tabs.append(tab);
  }
  target.append(tabs, area); if (initial) show(initial);
}

function permissions(parent: HTMLElement, name: string, allowed: Scope[], selected: Scope[]) {
  const boxes = allowed.map(scope => {
    const input = check(parent, scopeNames[scope], selected.includes(scope));
    input.name = name; input.value = scope;
    return { input, scope };
  });
  return () => boxes.filter(box => box.input.checked).map(box => box.scope);
}

function projectLabel(projects: Project[], id: string): string {
  const title = projects.find(project => project.id === id)?.title;
  return title && title !== id ? title + ' (' + id + ')' : id;
}

function projectSelection(form: HTMLFormElement, options: AccessPanel) {
  const group = el('fieldset', 'selection'); group.append(el('legend', '', 'Proyectos permitidos')); group.tabIndex = -1;
  const boxes = Object.keys(options.capabilities.delegate_keys).map(id => {
    const input = check(group, projectLabel(options.projects, id), id === options.projectId);
    input.name = 'project_ids'; input.value = id;
    return input;
  });
  form.append(group);
  return { group, selected: () => boxes.filter(box => box.checked).map(box => box.value) };
}

function gatewayPanel(): HTMLElement {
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
  return onboarding;
}

interface DirectoryOptions extends AccessPanel {
  setIssuing: (busy: boolean) => void;
}

function mountDirectory(options: DirectoryOptions, section: 'keys' | 'users') {
  const { api, target, signal, capabilities } = options;
  const keys = section === 'keys';
  const creates = keys && Object.keys(capabilities.delegate_keys).length > 0;
  if (creates) target.append(gatewayPanel());
  const grid = el('div', 'settings-grid access-grid'); target.append(grid);
  if (!keys && capabilities.actions.includes('invites.manage')) {
    const invitations = el('div', 'settings-grid access-grid'); target.prepend(invitations);
    mountInvitations({ ...options, target: invitations });
  }
  const listing = panel(keys ? 'Tokens y claves emitidos' : 'Usuarios de la instancia');
  const list = el('div'); const status = formError(listing);
  const directoryView = { options, status, refresh };
  let generation = 0;
  async function refresh() {
    if (signal.aborted) return;
    const id = ++generation;
    try {
      const items = keys ? await api.keys() : await api.users();
      if (signal.aborted || generation !== id) return;
      list.replaceChildren();
      if (!items.length) list.append(el('p', 'hint', keys ? 'Sin tokens ni claves.' : 'Sin usuarios en esta lista.'));
      for (const item of items) list.append('username' in item ? userRow(directoryView, item) : keyRow(directoryView, item));
    } catch (error) {
      if (!signal.aborted && generation === id) list.replaceChildren(el('p', 'field-error', formatError(error)));
    }
  }
  listing.append(button('Actualizar lista', () => void refresh(), 'button secondary'), list);
  void refresh();
  if (creates) {
    const create = panel('Crear un token para una automatización', 'Para un proceso de CI o un servidor sin navegador. El token se muestra una sola vez y caduca. Dale solo los proyectos y permisos que necesita.');
    grid.append(create);
    const form = el('form'); form.id = 'create-key'; create.append(form);
    const name = field(form, 'Nombre del token', { name: 'name', required: true, max: 128, hint: 'Por ejemplo, el nombre del proceso que lo usará.' });
    const projects = projectSelection(form, options);
    const level = field(form, 'Permisos', { name: 'level', value: 'read', choices: levelNames, hint: 'La escritura incluye guardar memoria, publicar documentos y validar aprendizajes.' });
    const days = field(form, 'Caducidad', { name: 'ttl_days', value: tokenDays[0][0], choices: tokenDays });
    const feedback = formError(form);
    const reports = [name, projects.group, days].map(input => fieldError(input, feedback));
    const send = submitButton(form, 'Crear token');
    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (send.disabled || target.inert) return;
      reports.forEach(clear => clear());
      const project_ids = projects.selected();
      if (!project_ids.length) { reports[1]('Selecciona al menos un proyecto.'); return; }
      send.disabled = true;
      try {
        options.setIssuing(true);
        const issued = await api.createKey({ name: name.value, project_ids, scopes: levelScopes[level.value as ShareLevel], ttl_days: Number(days.value) });
        if (signal.aborted) return;
        await showKey(signal, issued);
        if (signal.aborted) return;
        feedback.textContent = 'Token creado.';
        name.value = ''; await refresh();
      } catch (error) {
        if (signal.aborted) return;
        if (error instanceof MemoryApiError && error.code === 'invalid_key_expiry') reports[2]('Selecciona 90, 180 o 365 días.');
        else feedback.textContent = formatError(error) + ' Si se perdió la respuesta, revisa la lista antes de crear otro token.';
      } finally {
        if (!signal.aborted) options.setIssuing(false);
        send.disabled = false;
      }
    });
  }
  grid.append(listing);
}

interface Directory {
  options: DirectoryOptions;
  status: HTMLElement;
  refresh: () => Promise<void>;
}

function showKey(signal: AbortSignal, issued: IssuedKey) {
  if (!issued.token) throw new MemoryApiError(502, 'missing_key');
  const { dialog: d, body, status } = panelDialog(signal, 'Guarda el token ahora',
    'Se muestra una sola vez. Guárdalo en el almacén de secretos del programa que lo va a usar y no lo compartas con nadie más.');
  if (issued.previous_expires_at) body.append(el('p', 'hint', 'La credencial anterior deja de funcionar: ' + date(issued.previous_expires_at)));
  const input = field(body, 'Token', { name: 'new-key', value: issued.token, multiline: true }) as HTMLTextAreaElement;
  input.readOnly = true; input.spellcheck = false; input.autocomplete = 'off';
  body.append(button('Copiar token', async () => {
    try { await navigator.clipboard.writeText(input.value); status.textContent = 'Token copiado.'; }
    catch { input.select(); status.textContent = 'Token seleccionado. Usa la opción Copiar de tu navegador.'; }
    status.scrollIntoView({ block: 'nearest' }); // below the button: out of sight on a phone or with the zoom at 200 %
  }, 'button secondary'));
  return new Promise<void>(resolve => {
    d.addEventListener('close', () => { input.value = ''; resolve(); }, { once: true });
  });
}

/** Why the server does not change this one for a new token (409), or '' when it does. */
function fixed(key: ApiKey): string {
  if (key.kind === 'oauth') return 'Para renovarla, vuelve a conectar la aplicación.';
  if (key.kind === 'service') return 'La crea y la renueva el administrador del servidor.';
  return key.scopes.includes('admin') ? 'Puede administrar proyectos, y un token no: crea un token nuevo y revoca esta clave.' : '';
}

function keyRow({ options: { api, signal, setIssuing, target, capabilities, actorId }, refresh, status }: Directory, key: ApiKey) {
  const row = el('article', 'access-row'); const heading = el('h3'); heading.append(isolated(key.name));
  row.append(heading, el('p', 'hint', keyKind(key)), ...keyOrigin(key), el('p', 'hint', 'Proyectos: ' + key.project_ids.join(', ') + ' · Permisos: ' + permissionNames(key.scopes)));
  if (key.owner && key.owner.id !== actorId) { const owner = el('p', 'hint'); owner.append(el('span', '', 'Usuario: '), isolated(key.owner.username)); row.append(owner); }
  const expired = !!key.expires_at && Date.parse(key.expires_at) <= Date.now();
  const badge = el('span', 'badge', key.revoked_at ? 'Revocada' : expired ? 'Caducada' : 'Activa');
  badge.dataset.status = key.revoked_at || expired ? 'revoked' : 'active';
  if (key.prefix) row.append(el('code', 'key-prefix', key.prefix));
  const dates = el('dl', 'key-dates');
  dates.append(el('dt', '', 'Caducidad'), el('dd', '', key.expires_at ? date(key.expires_at) : 'Sin caducidad'),
    el('dt', '', 'Último uso'), el('dd', '', key.last_used_at ? date(key.last_used_at) : 'Sin uso registrado'));
  row.append(badge, dates);
  if (key.revoked_at) return row;

  const form = el('form', 'access-actions');
  const grace = field(form, 'Segundos que sigue valiendo la actual', { name: 'grace_seconds', value: '86400', type: 'number', required: true,
    hint: 'Entre 0 y 604800 (7 días). Con 0 deja de funcionar al instante.' }) as HTMLInputElement;
  grace.min = '0'; grace.max = '604800'; grace.step = '1';
  const days = field(form, 'Caducidad del token nuevo', { name: 'rotate_days', value: tokenDays[0][0], choices: tokenDays });
  const rotate = submitButton(form, 'Cambiar por un token nuevo');
  const revoke = button('Revocar', () => confirmAction(signal, 'Revocar el acceso', ['El programa que usa «', isolated(key.name),
    '» perderá el acceso en su próxima petición. La memoria guardada no se borra.'], () => void run()), 'button danger quiet');
  form.append(revoke);
  const why = fixed(key);
  if (expired || why || !Object.keys(capabilities.delegate_keys).length) {
    if (why && !expired) row.append(el('p', 'hint', why));
    row.append(revoke);
  } else row.append(form);
  const feedback = formError(row); const report = fieldError(grace, feedback);
  async function run(seconds?: number) {
    if (rotate.disabled || target.inert) return;
    rotate.disabled = revoke.disabled = true; report();
    try {
      if (seconds === undefined) {
        await api.revokeKey(key.id);
        if (!signal.aborted) status.textContent = 'Acceso revocado.';
      } else {
        setIssuing(true);
        const issued = await api.rotateKey(key.id, seconds, Number(days.value));
        if (signal.aborted) return;
        await showKey(signal, issued);
        if (signal.aborted) return;
        status.textContent = 'Token nuevo creado.';
      }
      await refresh();
    } catch (error) {
      if (signal.aborted) return;
      if (error instanceof MemoryApiError && error.code === 'invalid_rotation') report('Indica de 0 a 604800 segundos enteros.');
      else feedback.textContent = formatError(error) + ' Revisa la lista antes de volver a intentarlo.';
    } finally {
      if (seconds !== undefined && !signal.aborted) setIssuing(false);
      rotate.disabled = revoke.disabled = false;
    }
  }
  form.addEventListener('submit', event => {
    event.preventDefault();
    const seconds = Number(grace.value);
    if (seconds === 0) confirmAction(signal, 'Cambiar sin margen', ['La credencial actual de «', isolated(key.name), '» dejará de funcionar inmediatamente.'], () => void run(0));
    else void run(seconds);
  });
  return row;
}

function userRow(view: Directory, user: ListedUser) {
  const { options: { api, signal, actorId, capabilities, signedOut }, refresh, status } = view;
  const row = el('article', 'access-row'); row.append(el('h3', '', user.username));
  if (typeof user.disabled !== 'boolean' || !Array.isArray(user.grants)) {
    row.append(el('p', 'hint', 'Estado y permisos por proyecto no disponibles.'));
    return row;
  }
  const badge = el('span', 'badge', user.disabled ? 'Deshabilitado' : 'Activo');
  badge.dataset.status = user.disabled ? 'revoked' : 'active'; row.append(badge);
  if (!user.grants.length) row.append(el('p', 'hint', 'Sin permisos por proyecto.'));
  for (const grant of user.grants) row.append(el('p', 'hint', grant.project_id + ': ' + grant.permissions.map(scope => scopeNames[scope]).join(', ')));
  if (!capabilities.actions.includes('users.manage')) return row;

  const self = actorId === user.id;
  const actions = el('div', 'access-actions');
  const feedback = formError(row);
  const controls: HTMLButtonElement[] = [];
  function action(label: string, callback: () => void, danger = false) {
    const control = button(label, callback, danger ? 'button danger quiet' : 'button secondary');
    actions.append(control); controls.push(control);
  }
  async function update(operation: 'sessions' | 'state') {
    controls.forEach(control => { control.disabled = true; });
    feedback.textContent = '';
    try {
      if (operation === 'sessions') {
        const result = await api.revokeUserSessions(user.id);
        if (signal.aborted) return;
        if (self) { signedOut(); return; }
        status.textContent = user.username + ' · Sesiones cerradas: ' + result.revoked;
      } else {
        const result = await api.setUserDisabled(user.id, !user.disabled);
        if (signal.aborted) return;
        status.textContent = user.username + (result.disabled ? ' · Deshabilitado. Sesiones cerradas: ' + result.sessions_revoked : ' · Rehabilitado.');
      }
      await refresh();
    } catch (error) {
      feedback.textContent = error instanceof MemoryApiError && error.status === 409
        ? 'No puedes deshabilitar tu cuenta ni al último administrador activo que puede entrar.' : formatError(error);
    } finally { controls.forEach(control => { control.disabled = false; }); }
  }
  action('Editar permisos', () => editGrants(view, user));
  action('Ver sesiones', async () => {
    const modal = panelDialog(signal, 'Sesiones de ' + user.username);
    try { sessionRows(modal.body, await api.userSessions(user.id)); }
    catch (error) { modal.status.textContent = formatError(error); }
  });
  action('Cerrar sesiones', () => confirmAction(signal, 'Cerrar sesiones de ' + user.username,
    self ? 'También se cerrará tu sesión actual.' : 'La persona deberá volver a entrar en todos los navegadores.',
    () => void update('sessions')), true);
  if (!self) {
    if (user.disabled) action('Rehabilitar', () => void update('state'));
    else action('Deshabilitar', () => confirmAction(signal, 'Deshabilitar a ' + user.username,
      'Se cerrarán todas sus sesiones y perderá el acceso.', () => void update('state')), true);
  }
  row.append(actions);
  return row;
}

function editGrants({ options: { api, signal, capabilities, projects }, refresh, status }: Directory, user: ListedUser) {
  const { dialog: d, body } = panelDialog(signal, 'Editar permisos de ' + user.username,
    'Guardar sustituye todos los permisos por proyecto. Desmarca todos los permisos de un proyecto para retirar el acceso.');
  const form = el('form');
  const delegate = capabilities.delegate;
  const editor = Object.entries(delegate).map(([id, allowed]) => {
    const group = el('fieldset', 'selection');
    group.append(el('legend', '', projectLabel(projects, id)));
    form.append(group);
    const current = user.grants.find(grant => grant.project_id === id)?.permissions ?? [];
    return { id, selected: permissions(group, id, allowed, current) };
  });
  const feedback = formError(form); const report = fieldError(form, feedback);
  form.tabIndex = -1;
  const save = submitButton(form, 'Guardar permisos'); body.append(form);
  if (user.grants.some(grant => !Object.hasOwn(delegate, grant.project_id) || grant.permissions.some(scope => !delegate[grant.project_id].includes(scope)))) {
    report('Hay permisos que no se pueden editar en esta vista. Actualiza la página antes de guardar.');
    save.disabled = true;
  }
  d.addEventListener('cancel', event => { if (save.disabled && !feedback.textContent) event.preventDefault(); });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (save.disabled) return;
    const grants: ProjectGrant[] = editor.map(group => ({ project_id: group.id, permissions: group.selected() }))
      .filter(grant => grant.permissions.length > 0);
    save.disabled = true; report();
    try {
      await api.replaceGrants(user.id, grants);
      if (signal.aborted) return;
      d.close(); status.textContent = 'Permisos guardados para ' + user.username + '.'; await refresh();
    } catch (error) {
      report(error instanceof MemoryApiError && error.status === 422 ? 'Revisa los proyectos y permisos seleccionados.' : formatError(error));
    } finally { save.disabled = false; }
  });
}
