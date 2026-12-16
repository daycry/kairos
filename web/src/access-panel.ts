import { MemoryApiError, type MemoryApi } from './memory-api.ts';
import type { ApiKey, Capabilities, IssuedKey, ListedUser, Project, ProjectGrant, Scope, User } from './memory-types.ts';
import { button, check, confirmAction, date, el, field, fieldError, formatError, formError, panel, panelDialog, sessionRows, submitButton } from './portal-ui.ts';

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
type Delegation = Capabilities['delegate'];
const labels: Record<Scope, string> = {
  read: 'Consultar', write: 'Capturar memoria', publish: 'Publicar documentos', validate: 'Validar aprendizajes', admin: 'Administrar',
};

export function mountAccessPanel(options: AccessPanel): void {
  const { target, signal, capabilities, projectSettings } = options;
  const tabs = el('nav', 'settings-tabs'); tabs.setAttribute('aria-label', 'Configuración');
  const sections: [Section, string][] = [];
  const canCreate = capabilities.actions.includes('projects.create');
  const policies = options.projects.filter(project => capabilities.delegate_keys[project.id]?.includes('admin'));
  if (canCreate || policies.length) sections.push(['projects', 'Proyectos y políticas']);
  if (Object.keys(capabilities.delegate_keys).length) sections.push(['keys', 'Claves para agentes']);
  if (capabilities.actions.includes('users.list') || Object.keys(capabilities.delegate).length) sections.push(['users', 'Usuarios']);
  const initial = sections[0]?.[0];
  if (!initial) target.append(panel('Configuración administrada', 'Pide a un administrador los cambios de política o acceso.'));
  // Losing the last project does not remove a person's existing inventory.
  // Keep the read opt-in and separate from the ability to issue new keys.
  if (!Object.keys(capabilities.delegate_keys).length && capabilities.actions.includes('account.sessions')) {
    sections.push(['keys', 'Mis claves']);
  }
  if (!sections.length) return;
  const area = el('div');
  const progress = formError(target);
  function setIssuing(busy: boolean) {
    options.protectNavigation(busy);
    for (const tab of tabs.querySelectorAll('button')) tab.disabled = busy;
    area.inert = busy;
    area.setAttribute('aria-busy', String(busy));
    progress.textContent = busy ? 'Emitiendo la clave. Espera a guardarla antes de cambiar de vista.' : '';
  }
  // A visit spans the settings tabs. Keep only the public rows, never form values.
  const createdHere = el('div');
  let visit: AbortController;
  signal.addEventListener('abort', () => visit?.abort(), { once: true });
  function show(section: Section) {
    if (area.inert || area.dataset.current === section) return;
    visit?.abort(); visit = new AbortController();
    area.replaceChildren(); area.dataset.current = section;
    for (const child of tabs.querySelectorAll('button')) child.setAttribute('aria-current', child.dataset.section === section ? 'page' : 'false');
    if (section === 'projects') projectSettings(area, policies, canCreate);
    else mountDirectory({ ...options, target: area, signal: visit.signal, setIssuing }, section, createdHere);
  }
  for (const [id, title] of sections) {
    const tab = button(title, () => show(id), 'button secondary'); tab.dataset.section = id; tabs.append(tab);
  }
  target.append(tabs, area); if (initial) show(initial);
}

function permissions(parent: HTMLElement, name: string, allowed: Scope[], selected: Scope[]) {
  const boxes = allowed.map(scope => {
    const input = check(parent, labels[scope], selected.includes(scope));
    input.name = name; input.value = scope;
    return { input, scope };
  });
  return () => boxes.filter(box => box.input.checked).map(box => box.scope);
}

function projectLabel(projects: Project[], id: string): string {
  const title = projects.find(project => project.id === id)?.title;
  return title && title !== id ? title + ' (' + id + ')' : id;
}

function grantSelection(form: HTMLFormElement, options: AccessPanel, delegate: Delegation) {
  const projectSet = el('fieldset', 'selection'); projectSet.append(el('legend', '', 'Proyectos permitidos'));
  const scopeSet = el('fieldset', 'selection');
  projectSet.tabIndex = scopeSet.tabIndex = -1;
  const projects = Object.keys(delegate).map(id => {
    const input = check(projectSet, projectLabel(options.projects, id), id === options.projectId);
    input.name = 'project_ids'; input.value = id;
    input.addEventListener('change', update);
    return input;
  });
  const selected = () => projects.filter(p => p.checked).map(p => p.value);
  let scopes = (): Scope[] => [];
  let hadSelection = false;
  function update() {
    const ids = selected();
    const allowed = ids.length ? delegate[ids[0]].filter(scope => ids.every(id => delegate[id].includes(scope))) : [];
    const checked: Scope[] = hadSelection ? scopes() : ['read'];
    hadSelection = ids.length > 0;
    scopeSet.replaceChildren(el('legend', '', 'Permisos comunes'));
    scopes = permissions(scopeSet, 'scopes', allowed, checked);
    if (!allowed.length) scopeSet.append(el('p', 'hint', ids.length ? 'Estos proyectos no tienen permisos comunes.' : 'Selecciona un proyecto para ver los permisos.'));
  }
  update(); form.append(projectSet, scopeSet);
  return { selected, scopes: () => scopes(), projectSet, scopeSet };
}

function gatewayPanel(): HTMLElement {
  const onboarding = panel('Conectar un agente', 'Configura una sola dirección de la plataforma y una clave limitada a sus proyectos. La plataforma reúne las tres capas y se encarga de consultar los servicios internos.');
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

function mountDirectory(options: DirectoryOptions, section: 'keys' | 'users', createdHere: HTMLElement) {
  const { api, target, signal, capabilities } = options;
  const keys = section === 'keys';
  const delegate = keys ? capabilities.delegate_keys : capabilities.delegate;
  const directory = keys || capabilities.actions.includes('users.list');
  if (keys && Object.keys(delegate).length) target.append(gatewayPanel());
  const grid = el('div', 'settings-grid access-grid'); target.append(grid);
  const listing = panel(keys ? 'Claves emitidas' : directory ? 'Usuarios de la instancia' : 'Altas de esta visita');
  const list = directory ? el('div') : createdHere; const status = formError(listing);
  const directoryView = { options, status, refresh };
  let generation = 0;
  async function refresh() {
    if (signal.aborted || !directory) return;
    const id = ++generation;
    try {
      const items = keys ? await api.keys() : await api.users();
      if (signal.aborted || generation !== id) return;
      list.replaceChildren();
      if (!items.length) list.append(el('p', 'hint', keys ? 'Sin claves emitidas.' : 'Sin usuarios en esta lista.'));
      for (const item of items) list.append('username' in item ? userRow(directoryView, item) : keyRow(directoryView, item));
    } catch (error) {
      if (!signal.aborted && generation === id) list.replaceChildren(el('p', 'field-error', formatError(error)));
    }
  }
  if (directory) {
    listing.append(button('Actualizar lista', () => void refresh(), 'button secondary'));
    void refresh();
  } else listing.append(el('p', 'hint', 'Solo el administrador general ve la lista completa. La lista se vacía al salir de Configuración o recargar.'));
  listing.append(list);
  if (Object.keys(delegate).length) {
    const create = panel(keys ? 'Crear clave para un agente' : 'Crear usuario', keys
      ? 'La clave se muestra una sola vez. Limita los proyectos y permisos a lo que necesita el agente.'
      : 'Cada persona entra con contraseña. Selecciona los proyectos y los permisos que compartirá en todos ellos.');
    grid.append(create);
    const form = el('form'); form.id = keys ? 'create-key' : 'create-user'; create.append(form);
    const name = field(form, keys ? 'Nombre de la clave' : 'Nombre de usuario', { name: keys ? 'name' : 'username', required: true, max: 128 });
    const extra = field(form, keys ? 'Caducidad (hora local)' : 'Contraseña inicial', keys
      ? { name: 'expires_at', type: 'datetime-local', hint: 'Opcional. En blanco, sin caducidad.' }
      : { name: 'password', type: 'password', required: true, max: 1024, hint: 'Entre 12 y 1024 caracteres.' }) as HTMLInputElement;
    if (!keys) {
      extra.autocomplete = 'new-password';
      signal.addEventListener('abort', () => { extra.value = ''; }, { once: true });
    }
    const selection = grantSelection(form, options, delegate);
    const feedback = formError(form);
    const reports = [name, extra, selection.projectSet, selection.scopeSet].map(input => fieldError(input, feedback));
    const send = submitButton(form, keys ? 'Crear clave' : 'Crear usuario');
    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (send.disabled || target.inert) return;
      reports.forEach(clear => clear());
      const project_ids = selection.selected(); const scopes = selection.scopes();
      const value = extra.value;
      if (!keys) extra.value = '';
      if (!project_ids.length || !scopes.length) {
        reports[project_ids.length ? 3 : 2]('Selecciona al menos un proyecto y un permiso.');
        return;
      }
      send.disabled = true;
      try {
        if (keys) {
          options.setIssuing(true);
          const issued = await api.createKey({ name: name.value, project_ids, scopes, ...(value ? { expires_at: new Date(value).toISOString() } : {}) });
          if (signal.aborted) return;
          await showKey(signal, issued);
          if (signal.aborted) return;
          feedback.textContent = 'Clave creada.';
        } else {
          const created = await api.createUser({ username: name.value, password: value, project_ids, scopes });
          if (signal.aborted) return;
          feedback.textContent = 'Usuario creado.';
          if (!directory) list.prepend(summary(created.username, created));
        }
        name.value = ''; extra.value = ''; await refresh();
      } catch (error) {
        if (signal.aborted) return;
        if (error instanceof MemoryApiError && error.code === 'invalid_password') reports[1]('La contraseña debe tener entre 12 y 1024 caracteres.');
        else if (error instanceof MemoryApiError && error.code === 'invalid_key_expiry') reports[1]('Selecciona una fecha futura admitida.');
        else if (!keys && error instanceof MemoryApiError && error.status === 409) reports[0]('Ese nombre de usuario ya existe.');
        else feedback.textContent = formatError(error) + (keys ? ' Si se perdió la respuesta, revisa la lista antes de crear otra clave.' : '');
      } finally {
        if (keys && !signal.aborted) options.setIssuing(false);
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

function summary(name: string, item: User | ApiKey) {
  const row = el('article', 'access-row');
  row.append(el('h3', '', name), el('p', 'hint', 'Proyectos: ' + item.project_ids.join(', ') + ' · Permisos: ' + item.scopes.join(', ')));
  return row;
}

function showKey(signal: AbortSignal, issued: IssuedKey) {
  if (!issued.token) throw new MemoryApiError(502, 'missing_key');
  const { dialog: d, body, status } = panelDialog(signal, 'Guarda la clave ahora',
    'Se muestra una sola vez. Compártela únicamente con el cliente autorizado y guárdala en su almacén de secretos.');
  if (issued.previous_expires_at) body.append(el('p', 'hint', 'Fin de la clave anterior: ' + date(issued.previous_expires_at)));
  const input = field(body, 'Clave del agente', { name: 'new-key', value: issued.token, multiline: true }) as HTMLTextAreaElement;
  input.readOnly = true; input.spellcheck = false; input.autocomplete = 'off';
  body.append(button('Copiar clave', async () => {
    try { await navigator.clipboard.writeText(input.value); status.textContent = 'Clave copiada.'; }
    catch { input.select(); status.textContent = 'Seleccionada. Usa la opción Copiar de tu navegador.'; }
  }, 'button secondary'));
  return new Promise<void>(resolve => {
    d.addEventListener('close', () => { input.value = ''; resolve(); }, { once: true });
  });
}

function keyRow({ options: { api, signal, setIssuing, target, capabilities }, refresh, status }: Directory, key: ApiKey) {
  const row = summary(key.name, key);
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
  const grace = field(form, 'Gracia en segundos', { name: 'grace_seconds', value: '86400', type: 'number', required: true,
    hint: 'Entre 0 y 604800. Con 0, la clave anterior deja de funcionar al instante.' }) as HTMLInputElement;
  grace.min = '0'; grace.max = '604800'; grace.step = '1';
  const rotate = submitButton(form, 'Rotar');
  const revoke = button('Revocar', () => confirmAction(signal, 'Revocar clave', 'El agente que use «' + key.name +
    '» perderá el acceso. Esta acción no borra su memoria.', () => void run()), 'button danger quiet');
  form.append(revoke);
  if (expired || !Object.keys(capabilities.delegate_keys).length) row.append(revoke);
  else row.append(form);
  const feedback = formError(row); const report = fieldError(grace, feedback);
  async function run(seconds?: number) {
    if (rotate.disabled || target.inert) return;
    rotate.disabled = revoke.disabled = true; report();
    try {
      if (seconds === undefined) {
        await api.revokeKey(key.id);
        if (!signal.aborted) status.textContent = 'Clave revocada.';
      } else {
        setIssuing(true);
        const issued = await api.rotateKey(key.id, seconds);
        if (signal.aborted) return;
        await showKey(signal, issued);
        if (signal.aborted) return;
        status.textContent = 'Clave rotada.';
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
    if (seconds === 0) confirmAction(signal, 'Rotar sin gracia', 'La clave actual de «' + key.name + '» dejará de funcionar inmediatamente.', () => void run(0));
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
  for (const grant of user.grants) row.append(el('p', 'hint', grant.project_id + ': ' + grant.permissions.map(scope => labels[scope]).join(', ')));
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
        ? 'No puedes deshabilitar tu cuenta ni al último administrador activo.' : formatError(error);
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
