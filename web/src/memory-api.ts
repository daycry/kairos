import type { ApiKey, Auth, CapturePolicy, Generation, GenerationInput, Identity, Invitation, InvitationInput, IssuedInvitation, IssuedKey, KeyInput, MemoryEvent, Payload, ListedUser, OAuthDecided, OAuthDecision, OAuthRequest, ProjectGrant, ProjectMember, Receipt, ShareLevel, UserGrants, UserState, WebSession } from './memory-types.ts';

const messages: Record<string, string> = {
  unauthorized: 'La sesión ha caducado. Vuelve a entrar.',
  forbidden: 'Tu acceso no permite esta acción.',
  capture_disabled: 'La captura está desactivada. Actívala en la política del proyecto antes de guardar memoria.',
  capture_off: 'La captura está desactivada. Actívala en la política del proyecto antes de guardar memoria.',
  conflict: 'La versión o el identificador ya cambió. Revisa el elemento antes de crear otra versión.',
  corpus_answer_budget_exceeded: 'Se ha alcanzado el presupuesto de admisión de este corpus. Reiniciar la conversación no restablece ese presupuesto.',
  corpus_answer_input_budget: 'La selección y el historial superan el tamaño admitido. Acota las fuentes o empieza una conversación nueva.',
  generation_managed_by_environment: 'Esta instalación configura la generación de texto con variables de entorno.',
  invalid_generation_model: 'Comprueba el ID del modelo: letras, números y los signos . / : _ -. No puede parecer una clave: esa la pide la orden que aplica el cambio. En OpenCode va sin prefijo y no puede ser uno de los gratuitos.',
  invalid_generation_endpoint: 'Comprueba la dirección del servidor: la URL base, http:// o https://, sin usuario ni parámetros. No puede ser un servicio de Kairos ni una dirección interna del contenedor.',
  invalid_generation_functions: 'Activa la extracción, las respuestas o las dos. Para apagar la generación de texto, elige «Apagada».',
  validation_error: 'Revisa los campos y sus límites antes de volver a enviar.',
  sensitive_source_requires_review: 'Esta corrección o fuente validada contiene datos sensibles. Revisa y retira esos datos antes de crear un nuevo envío.',
  invalid_email: 'Revisa el correo: no es una dirección válida.',
  invitation_invalid: 'La invitación ya no sirve: puede estar usada, revocada o caducada. Pide otra al administrador.',
  google_unavailable: 'Google no responde. Espera un momento y vuelve a intentarlo.',
  use_public_url: 'El acceso con Google se hace desde la dirección pública de Kairos y el servidor no ha indicado una válida. Pide esa dirección al administrador.',
  oidc_not_configured: 'El acceso con Google no está configurado en este servidor.',
  rate_limited: 'Se alcanzó el límite de peticiones.',
  quota_exceeded: 'Se agotó la cuota diaria de escrituras.',
  too_many_streams: 'Se alcanzó el límite de flujos de actividad abiertos.',
  too_many_codes: 'Has escrito demasiados códigos que no sirven.',
  project_quota_exceeded: 'No caben más proyectos: se ha llegado al máximo por persona.',
  project_owner: 'Es de quien lleva el proyecto: antes hay que pasárselo a otra persona.',
  offer_to_owner: 'El proyecto ya es de esa persona.',
  personal_project_not_transferable: 'Un proyecto personal no se puede pasar a otra persona.',
  invalid_owner_offer: 'Esa oferta ya no está: se ha retirado, respondido o cambiado.',
};

export class MemoryApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId?: string;
  readonly retryAt?: number;
  /** Only of `use_public_url`: the origin where Google login works, as the server says it. */
  publicUrl?: string;
  constructor(status: number, code: string, requestId?: string, retryAt?: number) {
    const fallback = status === 401 ? messages.unauthorized : status === 403 ? messages.forbidden
      : status === 404 ? 'No se encuentra: ya no existe, o ya no tienes acceso.'
      : status === 409 ? messages.conflict : status === 422 || status === 400 ? messages.validation_error
      : status === 503 ? 'El servicio no está disponible. Puedes volver a intentarlo.'
      : status === 429 ? 'El servidor ha rechazado la petición por un límite. Puedes volver a intentarlo más tarde.'
      : status === 0 ? 'No se pudo confirmar la respuesta del servidor. Comprueba la conexión y vuelve a intentar.'
      : 'No se pudo completar la solicitud. Puedes volver a intentarlo.';
    super(messages[code] ?? fallback);
    this.name = 'MemoryApiError'; this.status = status; this.code = code;
    this.retryAt = retryAt;
    this.requestId = requestId && /^[a-zA-Z0-9_-]{1,100}$/.test(requestId) ? requestId : undefined;
  }
}

/** `value` when it is only an origin: HTTPS, or HTTP on this computer (the rule of MEMORY_PUBLIC_URL). */
function publicOrigin(value: unknown): string | undefined {
  if (typeof value !== 'string' || !URL.canParse(value)) return undefined;
  const url = new URL(value);
  return url.origin === value && (url.protocol === 'https:' || url.protocol === 'http:' && ['localhost', '127.0.0.1'].includes(url.hostname)) ? value : undefined;
}

const QUOTA_EXEMPT_POSTS = new Set(['/v1/auth/google/start', '/v1/search', '/v1/context', '/v1/details', '/v1/graph', '/v1/timeline']);
const PROJECT_READ_POST = /^\/v1\/projects\/[^/]+\/(?:observations\/get|corpora\/.+\/query)$/;
/** These routes wait on their own: neither a refused login nor too many searches of a person (a limit of 15 minutes) block the work of the portal. */
const OWN_WAIT_ROUTES = new Set(['/v1/auth/me', '/v1/auth/google/start', '/v1/users/lookup']);

const changes = (route: string, method: string): boolean => method !== 'GET' && !(method === 'POST' && (QUOTA_EXEMPT_POSTS.has(route) || PROJECT_READ_POST.test(route)));
/** The server did not say what happened with a change: it may have been made. */
export const unanswered = (error: unknown): boolean => !(error instanceof MemoryApiError && error.status >= 400 && error.status < 500 && error.status !== 429);

/** Session cookie is owned by the browser; the anti-CSRF token exists only in memory. */
export class MemoryApi {
  private csrf = '';
  private actor = '';
  private renewing?: Promise<void>;
  private sessions = 0;
  private changing = 0;
  private readonly waits = new Map<string, MemoryApiError>();
  /** The events this page sent, by their id: the live activity does not tell a person what they did themselves. */
  readonly sent = new Map<string, SentEvent>();
  private readonly fetcher: typeof fetch;
  private readonly base: string;
  constructor(fetcher: typeof fetch = globalThis.fetch.bind(globalThis), base = '/memory-api') { this.fetcher = fetcher; this.base = base; }
  clearSession(): void { this.csrf = ''; this.waits.clear(); }
  private async send(path: string, method: string, accept: string, body?: unknown, signal?: AbortSignal): Promise<Response> {
    if (!path.startsWith('/v1/')) throw new Error('Unsupported API route');
    const route = path.split('?')[0];
    const bucket = OWN_WAIT_ROUTES.has(route) ? route : 'work';
    const writes = changes(route, method);
    const wait = route === '/v1/auth/logout' ? undefined : [
      this.waits.get(bucket),
      route === '/v1/activity' ? this.waits.get('streams') : undefined,
      writes ? this.waits.get('quota') : undefined,
    ].reduce<MemoryApiError | undefined>((latest, error) =>
      (error?.retryAt ?? 0) > (latest?.retryAt ?? Date.now()) ? error : latest, undefined);
    if (wait) throw wait;
    const headers: Record<string, string> = { Accept: accept };
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    if (method !== 'GET' && this.csrf) headers['X-CSRF-Token'] = this.csrf;
    try {
      const response = await this.fetcher(`${this.base}${path}`, { method, headers, credentials: 'include', cache: 'no-store',
        body: body === undefined ? undefined : JSON.stringify(body), signal });
      if (response.status !== 429) return response;
      const detail = this.responseError(response, await response.json().catch(() => undefined));
      // Only the three limit codes wait. Any other 429 is an error without a wait.
      const key = detail.code === 'too_many_streams' ? 'streams' : detail.code === 'quota_exceeded' ? 'quota'
        : detail.code === 'rate_limited' ? bucket : undefined;
      if (key && detail.retryAt! >= (this.waits.get(key)?.retryAt ?? 0)) this.waits.set(key, detail);
      throw detail;
    } catch (error) {
      if (error instanceof MemoryApiError || signal?.aborted || error instanceof Error && error.name === 'AbortError') throw error;
      throw new MemoryApiError(0, 'network_error');
    }
  }
  private responseError(response: Response, data: unknown): MemoryApiError {
    const envelope = data && typeof data === 'object' ? data as Record<string, unknown> : {};
    const detail = envelope.error && typeof envelope.error === 'object' ? envelope.error as Record<string, unknown> : envelope;
    const requestId = detail.request_id ?? envelope.request_id ?? response.headers.get('X-Request-ID');
    const code = typeof detail.code === 'string' ? detail.code : 'request_failed';
    let retryAt;
    if (response.status === 429) {
      const header = response.headers.get('Retry-After') ?? '';
      const seconds = /^\d+$/.test(header) ? Number(header) : 1;
      retryAt = Date.now() + Math.min(86401, Math.max(1, seconds)) * 1000;
    }
    const error = new MemoryApiError(response.status, code, typeof requestId === 'string' ? requestId : undefined, retryAt);
    if (code === 'use_public_url') error.publicUrl = publicOrigin(detail.public_url);
    return error;
  }
  /** A change is on its way: whoever leaves now does not know how it ends. */
  get sending(): boolean { return this.changing > 0; }
  async request<T>(path: string, method = 'GET', body?: unknown, signal?: AbortSignal): Promise<T> {
    if (!changes(path.split('?')[0], method)) return this.exchange<T>(path, method, body, signal);
    this.changing++;
    try { return await this.exchange<T>(path, method, body, signal); } finally { this.changing--; }
  }
  private async exchange<T>(path: string, method: string, body?: unknown, signal?: AbortSignal): Promise<T> {
    const used = this.csrf;
    let response = await this.send(path, method, 'application/json', body, signal);
    // Every page that opens renews the only CSRF token of the session, and leaves this one with the old. A 403 has changed nothing: it is sent once more.
    // Not the answer to an application: that page shows the request again before the person decides again.
    if (response.status === 403 && method !== 'GET' && used && !path.startsWith('/v1/oauth/') && await this.renewed(used)) response = await this.send(path, method, 'application/json', body, signal);
    if (response.status === 204) return undefined as T;
    let data: unknown;
    try { data = await response.json(); }
    catch { throw new MemoryApiError(response.ok ? 502 : response.status, 'invalid_response', response.headers.get('X-Request-ID') ?? undefined); }
    if (!response.ok) {
      if (response.status === 401) this.clearSession();
      throw this.responseError(response, data);
    }
    return data as T;
  }
  /** Whether there is another token than `used`. Those that are refused at the same time read it once. */
  private async renewed(used: string): Promise<boolean> {
    if (this.csrf === used) await (this.renewing ??= this.renew().finally(() => { this.renewing = undefined; }));
    return !!this.csrf && this.csrf !== used;
  }
  private async renew(): Promise<void> {
    const turn = this.sessions; const found = await this.request<Auth>('/v1/auth/me').catch(() => undefined);
    // Another account may have entered in the other page: what this one shows is never sent in its name.
    if (found?.actor?.id === this.actor && typeof found.csrf_token === 'string' && turn === this.sessions) this.csrf = found.csrf_token;
  }
  /** Without a cursor it starts from now: the first frame is `ready`, with the cursor to go on from. An older server does not know it, and starts from the first event.
   * `at`: the time of the server when it answered; not a number when it does not say it. */
  async openActivity(projectId: string, cursor: string, signal: AbortSignal): Promise<{ body: ReadableStream<Uint8Array>; at: number }> {
    const query = new URLSearchParams({ project_id: projectId });
    if (cursor) query.set('cursor', cursor); else query.set('start', 'now');
    const response = await this.send(`/v1/activity?${query}`, 'GET', 'text/event-stream', undefined, signal);
    if (!response.ok) throw this.responseError(response, await response.json().catch(() => undefined));
    if (!response.body || !response.headers.get('Content-Type')?.startsWith('text/event-stream')) {
      await response.body?.cancel();
      throw new MemoryApiError(502, 'activity_unavailable');
    }
    return { body: response.body, at: Date.parse(response.headers.get('Date') ?? '') };
  }
  /** Who the session cookie belongs to. The only way to open a session is Google (`googleStart`). */
  async authenticate(): Promise<Auth> {
    const turn = ++this.sessions;
    const result = await this.request<Auth>('/v1/auth/me');
    if (!result.actor || !Array.isArray(result.actor.scopes) || typeof result.csrf_token !== 'string') throw new MemoryApiError(502, 'invalid_response');
    // An answer that a newer read has left behind may be of another session: its token is not used.
    if (turn === this.sessions) { this.csrf = result.csrf_token; this.actor = result.actor.id; }
    return result;
  }
  /** The address of Google where a login starts; the cookie that ties it to this browser stays with the browser. */
  async googleStart(returnTo: string, invitation = ''): Promise<string> {
    const { authorize_url } = await this.request<{ authorize_url: string }>('/v1/auth/google/start', 'POST',
      invitation ? { purpose: 'invitation', invitation_token: invitation, return_to: returnTo } : { purpose: 'login', return_to: returnTo });
    return authorize_url;
  }
  async logout(): Promise<void> { await this.request('/v1/auth/logout', 'POST'); this.clearSession(); }

  // Access (T-75, CA-43): one method per operation of memory-platform.openapi.json. Ids go encoded; the server decides each call
  // (a control shown from `capabilities` can still get 403), and the CSRF token of the session travels with every change.
  async ownIdentities(): Promise<Identity[]> { return (await this.request<{ items: Identity[] }>('/v1/auth/identities')).items; }
  async ownSessions(): Promise<WebSession[]> { return (await this.request<{ items: WebSession[] }>('/v1/auth/sessions')).items; }
  revokeOtherSessions(): Promise<{ revoked: number }> { return this.request('/v1/auth/sessions/revoke-others', 'POST'); }
  async users(): Promise<ListedUser[]> { return (await this.request<{ items: ListedUser[] }>('/v1/users/directory')).items; }
  setUserDisabled(userId: string, disabled: boolean): Promise<UserState> { return this.request(`/v1/users/${encodeURIComponent(userId)}`, 'PATCH', { disabled }); }
  replaceGrants(userId: string, grants: ProjectGrant[]): Promise<UserGrants> { return this.request(`/v1/users/${encodeURIComponent(userId)}/grants`, 'PUT', { grants }); }
  async userSessions(userId: string): Promise<WebSession[]> { return (await this.request<{ items: WebSession[] }>(`/v1/users/${encodeURIComponent(userId)}/sessions`)).items; }
  revokeUserSessions(userId: string): Promise<{ id: string; revoked: number }> { return this.request(`/v1/users/${encodeURIComponent(userId)}/sessions/revoke`, 'POST'); }
  /** The text generation of the instance (CA-76): never the key. A change waits until the job `reconfigure` applies it in the server. */
  generation(): Promise<Generation> { return this.request('/v1/generation'); }
  requestGeneration(change: GenerationInput): Promise<Generation> { return this.request('/v1/generation/requests', 'POST', change); }
  cancelGeneration(id: string): Promise<Generation> { return this.request(`/v1/generation/requests/${encodeURIComponent(id)}`, 'DELETE'); }
  async invitations(): Promise<Invitation[]> { return (await this.request<{ items: Invitation[] }>('/v1/invitations')).items; }
  /** The answer carries the link, once. Kairos sends no e-mail. */
  createInvitation(invitation: InvitationInput): Promise<IssuedInvitation> { return this.request('/v1/invitations', 'POST', invitation); }
  revokeInvitation(id: string): Promise<{ id: string; revoked: boolean }> { return this.request(`/v1/invitations/${encodeURIComponent(id)}`, 'DELETE'); }
  /** What an application asks for (`/app/connect`), and the answer of the user: `redirect_to` carries it back. */
  oauthRequest(id: string): Promise<OAuthRequest> { return this.request(`/v1/oauth/requests/${encodeURIComponent(id)}`); }
  decideOAuthRequest(id: string, decision: OAuthDecision): Promise<OAuthDecided> { return this.request(`/v1/oauth/requests/${encodeURIComponent(id)}/decision`, 'POST', decision); }
  /** The request that waits with the code of a device (`/app/device`): from now on only this user sees it and answers it. */
  async verifyDeviceCode(userCode: string): Promise<string> { return (await this.request<{ request_id: string }>('/v1/oauth/device/verify', 'POST', { user_code: userCode })).request_id; }
  /** `projectId`: only the ones that reach it, of those this person sees. */
  async keys(projectId = ''): Promise<ApiKey[]> { return (await this.request<{ items: ApiKey[] }>(projectId ? `/v1/keys?project_id=${encodeURIComponent(projectId)}` : '/v1/keys')).items; }
  createKey(key: KeyInput): Promise<IssuedKey> { return this.request('/v1/keys', 'POST', key); }
  /** The old key keeps working for `graceSeconds` (0 stops it at once); the new one is valid for `days`. */
  rotateKey(keyId: string, graceSeconds: number, days: number): Promise<IssuedKey> {
    return this.request(`/v1/keys/${encodeURIComponent(keyId)}/rotate`, 'POST', { grace_seconds: graceSeconds, ttl_days: days });
  }
  revokeKey(keyId: string): Promise<{ id: string; revoked: boolean }> { return this.request(`/v1/keys/${encodeURIComponent(keyId)}`, 'DELETE'); }
  async members(projectId: string): Promise<ProjectMember[]> { return (await this.request<{ items: ProjectMember[] }>(`/v1/projects/${encodeURIComponent(projectId)}/members`)).items; }
  /** The only person with exactly this e-mail or username; `user_not_found` (404) without one. */
  lookupUser(who: string): Promise<{ actor_id: string; username: string }> { return this.request(`/v1/users/lookup?q=${encodeURIComponent(who)}`); }
  /** Replaces the level this person had; `admin`, if it has it, stays. */
  setMember(projectId: string, actorId: string, level: ShareLevel): Promise<ProjectMember> { return this.request(`/v1/projects/${encodeURIComponent(projectId)}/members/${encodeURIComponent(actorId)}`, 'PUT', { level }); }
  removeMember(projectId: string, actorId: string): Promise<{ removed: boolean }> { return this.request(`/v1/projects/${encodeURIComponent(projectId)}/members/${encodeURIComponent(actorId)}`, 'DELETE'); }
  /** The project changes hands only when `actorId` accepts it. */
  offerProject(projectId: string, actorId: string): Promise<unknown> { return this.request(`/v1/projects/${encodeURIComponent(projectId)}/owner`, 'PUT', { actor_id: actorId }); }
  withdrawOffer(projectId: string): Promise<void> { return this.request(`/v1/projects/${encodeURIComponent(projectId)}/owner/offer`, 'DELETE'); }
  acceptProject(projectId: string): Promise<unknown> { return this.request(`/v1/projects/${encodeURIComponent(projectId)}/owner/accept`, 'POST'); }
  declineProject(projectId: string): Promise<void> { return this.request(`/v1/projects/${encodeURIComponent(projectId)}/owner/decline`, 'POST'); }
  capturePolicy(projectId: string, signal?: AbortSignal): Promise<CapturePolicy> { return this.request(`/v1/projects/${encodeURIComponent(projectId)}/capture-policy`, 'GET', undefined, signal); }
  /** The extractions that stopped while the server did not extract go back to the queue. */
  reprocessExtraction(projectId: string): Promise<{ reprocessed: number }> { return this.request(`/v1/projects/${encodeURIComponent(projectId)}/extraction/reprocess`, 'POST'); }
}

/** One line is one value: commas, quotes, Unicode and internal spaces are data. */
export function lines(value: string): string[] { return [...new Set(value.split(/\r?\n/).map(item => item.trim()).filter(Boolean))]; }
export function safeHttpUrl(value: string): string | null {
  try { const url = new URL(value); return url.protocol === 'http:' || url.protocol === 'https:' ? url.href : null; }
  catch { return null; }
}
export function can(scopes: readonly string[], scope: string): boolean { return scopes.includes(scope) || scopes.includes('admin'); }

/** Freeze the exact event before transport. A lost response must retry this same object. */
export function createEvent(input: { projectId: string; sessionId: string; agentId: string; type: string; payload: Payload; itemId?: string; version?: number },
  uuid: () => string = () => crypto.randomUUID(), now: () => string = () => new Date().toISOString()): MemoryEvent {
  if (input.itemId && (!Number.isInteger(input.version) || input.version! < 2)) throw new Error('Una actualización necesita la siguiente versión (mínimo 2).');
  if (!input.projectId || !input.sessionId.trim() || !input.agentId.trim()) throw new Error('Selecciona un proyecto e indica sesión y agente.');
  return JSON.parse(JSON.stringify({ event_id: uuid(), item_id: input.itemId || uuid(), version: input.version ?? 1,
    project_id: input.projectId, session_id: input.sessionId.trim(), agent_id: input.agentId.trim(),
    event_type: input.type, occurred_at: now(), payload: input.payload })) as MemoryEvent;
}

/** `doubt`: its answer was lost, and it may be stored. `stored`: the server said so, in its answer or in the live activity. It holds nothing of what was written. */
interface SentEvent { state: 'sending' | 'doubt' | 'stored'; arrived?: () => boolean }
export class EventSubmission {
  private event?: MemoryEvent;
  private receipt?: Receipt;
  private running = false;
  private sent?: SentEvent;
  private readonly arrived?: () => boolean;
  /** `arrived`: the live activity says that a submission without an answer was stored. `false`, if the form is no longer there to finish it. */
  constructor(arrived?: () => boolean) { this.arrived = arrived; }
  get pending(): MemoryEvent | undefined { return this.event; }
  /** The form has closed: what was sent may still arrive, but there is nothing here to finish. */
  forget(): void { if (this.sent) this.sent.arrived = undefined; }
  async submit(api: MemoryApi, build: () => MemoryEvent): Promise<Receipt> {
    if (this.running) throw new Error('El envío sigue en curso.');
    if (this.receipt) return this.receipt;
    this.event ??= createSnapshot(build()); const event = this.event;
    const stored = (): Receipt => this.receipt = { event_id: event.event_id, item_id: event.item_id, version: event.version, status: 'accepted', jobs: [], unread: true };
    const sent: SentEvent = this.sent ??= { state: 'sending', arrived: this.arrived }; if (sent.state === 'stored') return stored();
    this.running = true; sent.state = 'sending'; api.sent.set(event.event_id, sent);
    try {
      const receipt = await api.request<Receipt>('/v1/events', 'POST', this.event);
      if (receipt.event_id !== this.event.event_id || receipt.item_id !== this.event.item_id || receipt.version !== this.event.version ||
        !['accepted', 'duplicate', 'superseded'].includes(receipt.status) || !Array.isArray(receipt.jobs)) throw new MemoryApiError(502, 'invalid_receipt');
      this.receipt = receipt; sent.state = 'stored';
      return receipt;
    } catch (error) {
      if (this.sent!.state === 'stored') return stored(); // it arrived in the live activity while its answer was waited for
      sent.state = 'doubt'; throw error;
    } finally { this.running = false; }
  }
}
function createSnapshot(event: MemoryEvent): MemoryEvent { return JSON.parse(JSON.stringify(event)) as MemoryEvent; }

export interface Activity { event_id: string; project_id: string; event_type?: string; ref?: string; created_at?: string }
export interface ActivityOptions {
  api: MemoryApi; projectId: string; signal: AbortSignal; receive: (activity: Activity) => void;
  /** Something of this page was stored without an answer, and its form is gone: the view is behind, but nobody else did anything. */
  own?: () => void;
  /** It started from now, and something was written after the view was read: that will not come. */
  missed?: () => void;
  state: (state: 'connecting' | 'live' | 'reconnecting' | 'stopped' | 'limited' | 'paused', code?: string, error?: MemoryApiError) => void;
  refreshIdentity: () => Promise<unknown>;
  initialCursor?: string; saveCursor?: (cursor: string) => void;
}

// Activity frames are small metadata records. Keep only the current frame and
// the unfinished line while decoding UTF-8 across chunks.
async function* activityFrames(body: ReadableStream<Uint8Array>) {
  const reader = body.getReader(), decoder = new TextDecoder();
  let buffer = '', type = '', id = '', data = '', frameSize = 0;
  try {
    for (;;) {
      const chunk = await reader.read();
      if (chunk.done) return;
      buffer += decoder.decode(chunk.value, { stream: true });
      let end;
      while ((end = buffer.indexOf('\n')) >= 0) {
        frameSize += end + 1;
        if (frameSize > 65536) throw new MemoryApiError(502, 'activity_unavailable');
        const line = buffer.slice(0, end).replace(/\r$/, '');
        buffer = buffer.slice(end + 1);
        if (!line) {
          if (data) yield { type, id, data: data.slice(0, -1) };
          type = id = data = '';
          frameSize = 0;
          continue;
        }
        const colon = line.indexOf(':');
        const field = colon < 0 ? line : line.slice(0, colon);
        const value = colon < 0 ? '' : line.slice(colon + 1).replace(/^ /, '');
        if (field === 'event') type = value;
        if (field === 'data') data += value + '\n';
        if (field === 'id' && !value.includes('\0')) id = value;
      }
      if (buffer.length + frameSize > 65536) throw new MemoryApiError(502, 'activity_unavailable');
    }
  } finally { await reader.cancel().catch(() => undefined); reader.releaseLock(); }
}

/** A look at another tab is not leaving: the stream is given back after this. */
const margin = 10_000;
/** Fetch exposes HTTP 429 and Retry-After before consuming the activity stream. */
export class ActivitySubscription {
  private connection?: AbortController;
  private timer?: ReturnType<typeof setTimeout>;
  private cursor = '';
  private disposed = false;
  private hidden = false;
  private halted = false;
  private leaving?: ReturnType<typeof setTimeout>;
  /** What `show` does: connect again, or nothing when it follows, or when it stopped and the person has to say. */
  private resumes = false;
  private seen = new Set<string>();
  /** Without a cursor an older server sends the whole history of the project: what was written before this moment is already in the view. */
  private before?: number;
  private readonly opened = Date.now();
  private readonly options: ActivityOptions;
  constructor(options: ActivityOptions) { this.options = options; this.cursor = options.initialCursor ?? ''; options.signal.addEventListener('abort', () => this.dispose(), { once: true }); }
  connect(): void {
    if (this.disposed || this.options.signal.aborted) return;
    this.resumes = this.halted = false; this.cut();
    const connection = new AbortController();
    this.connection = connection;
    this.options.state('connecting');
    void this.read(connection.signal);
  }
  private cut(): void { this.connection?.abort(); clearTimeout(this.timer); }
  /** Nobody looks at the page. A session has few streams, and they are for the tabs that are seen. `now`: it was already hidden when it opened. */
  hide(now = false): void {
    if (this.disposed) return; this.hidden = true; clearTimeout(this.leaving);
    if (now) this.pause(); else this.leaving = setTimeout(() => { if (!this.halted) this.pause(); }, margin);
  }
  /** It goes on from its cursor: nothing is lost, and nothing comes twice. */
  show(): void { this.hidden = false; clearTimeout(this.leaving); if (this.resumes) this.connect(); }
  private pause(): void { this.cut(); this.resumes = true; this.options.state('paused'); }
  private async read(signal: AbortSignal): Promise<void> {
    try {
      const { body, at } = await this.options.api.openActivity(this.options.projectId, this.cursor, signal);
      if (signal.aborted) { await body.cancel(); return; }
      // The first connection only, and it may come minutes after the view was read: what counts is when the view opened. Three seconds more say again, rather than hide, what was written between the two.
      this.before ??= this.cursor ? NaN : at - (Date.now() - this.opened) - 3000;
      this.options.state('live');
      for await (const frame of activityFrames(body)) {
        if (signal.aborted) return;
        if (frame.type === 'activity') this.receive(frame.data, frame.id);
        if (frame.type === 'ready' && frame.id) this.ready(frame.id, frame.data);
        if (frame.type === 'error') {
          let code = 'activity_unavailable';
          try { const error = JSON.parse(frame.data).error; if (typeof error?.code === 'string') code = error.code; } catch { /* Public fallback. */ }
          throw new MemoryApiError(0, code);
        }
        if (frame.type === 'end') {
          this.options.state('reconnecting');
          this.timer = setTimeout(() => this.connect(), 3000);
          return;
        }
      }
      throw new MemoryApiError(0, 'activity_unavailable');
    } catch (error) {
      if (signal.aborted) return;
      if (error instanceof MemoryApiError && error.retryAt !== undefined) {
        this.options.state('limited', error.code, error);
        this.timer = setTimeout(() => this.connect(), Math.max(0, error.retryAt - Date.now()));
      } else {
        const code = error instanceof MemoryApiError ? error.code : 'activity_unavailable';
        // A computer that sleeps, or a phone that freezes the page, cuts the connection: coming back is enough.
        this.halted = !(this.hidden && ['network_error', 'activity_unavailable'].includes(code)); this.resumes = !this.halted;
        this.options.state('stopped', code);
        void this.options.refreshIdentity().catch(() => undefined);
      }
    }
  }
  /** All that comes from here on is new, whatever its date: it may have been being saved. */
  private ready(id: string, data: string): void {
    let last = NaN; try { last = Date.parse(JSON.parse(data).last_at); } catch { /* It does not say when the last event was. */ }
    const missed = last >= this.before!; this.reach(id); this.before = NaN; if (missed) this.options.missed?.();
  }
  private reach(id: string): void { this.cursor = id; this.options.saveCursor?.(id); }
  private receive(data: string, id: string): void {
    let value: Activity;
    try { value = JSON.parse(data); } catch { return; }
    if (value?.project_id !== this.options.projectId || typeof value.event_id !== 'string') return;
    if (id) this.reach(id);
    if (this.seen.has(value.event_id)) return;
    this.seen.add(value.event_id);
    if (this.seen.size > 500) this.seen.delete(this.seen.values().next().value!);
    const own = this.options.api.sent.get(value.event_id);
    if (own) { const doubt = own.state === 'doubt'; own.state = 'stored'; if (doubt && !own.arrived?.()) this.options.own?.(); return; }
    if (Date.parse(String(value.created_at)) < this.before!) return;
    this.options.receive({ event_id: value.event_id, project_id: value.project_id,
      event_type: typeof value.event_type === 'string' ? value.event_type : undefined,
      ref: typeof value.ref === 'string' ? value.ref : undefined, created_at: typeof value.created_at === 'string' ? value.created_at : undefined });
  }
  dispose(): void {
    this.disposed = true;
    clearTimeout(this.leaving); this.cut();
  }
}

export function mergePages<T extends Record<string, unknown>>(current: T[], incoming: T[], collection: string): T[] {
  const identity = (row: T): string => `${String(row.project_id ?? '')}:${String(collection === 'history' || collection === 'activity-log' ? row.event_id ?? row.id : collection === 'sessions' ? row.session_id ?? row.id : collection === 'documents' ? row.document_id : row.item_id ?? row.id ?? row.job_id ?? row.event_id)}`;
  const result = new Map(current.map(row => [identity(row), row]));
  for (const row of incoming) {
    const key = identity(row); const old = result.get(key);
    if (!old || Number(row.version ?? 0) >= Number(old.version ?? 0)) result.set(key, row);
  }
  return [...result.values()];
}
