export type Scope = 'read' | 'write' | 'admin' | 'publish' | 'validate';
export type Layer = 'episodic' | 'documental' | 'temporal';
export interface Actor { id: string; username?: string | null; scopes: Scope[]; project_ids: string[] }
export type Action = 'account.sessions' | 'projects.create' | 'users.list' | 'users.manage'
  | 'apps.manage' | 'invites.manage' | 'tokens.ci' | (string & {});
/** What the server does with what a client sends: whether it extracts facts itself and, per project, whether the facts are drawn on the map or only stored. */
export interface Features {
  observation_state: boolean; version?: number | null; server_extraction?: boolean | null; fact_predicates?: number | null;
  projects?: Record<string, { temporal_projection: boolean }> | null; tool_profiles?: string[];
  /** It counts how the memories are used, and shares the context out within a number of tokens. */
  usage?: boolean | null;
  /** It proposes what to archive, and archives. */
  review?: boolean | null;
  trash?: boolean | null;
  /** The search takes dates, and gives the part of the text that matched. */
  search_dates?: boolean | null; search_highlight?: boolean | null;
}
export interface ProjectQuota { used: number; limit: number }
/** A project offered to somebody (`to`, `by`: ids of users; `by_username`: who offers it, for whoever receives it). Until it is accepted nothing changes. */
export interface OwnerOffer { to: string; by: string; at: string; by_username?: string | null }
export interface ProjectCapabilities {
  permissions: ('read' | 'write' | 'publish' | 'validate')[];
  /** The levels this person may hand on: only whoever administers the project has any. */
  share?: ShareLevel[];
  /** It may offer the project to somebody else. */
  owner?: boolean;
  owner_offer?: OwnerOffer | null;
  can_accept_owner_offer?: boolean;
  /** It may take its own access away: never the owner. */
  leave?: boolean;
}
/** What the credential may do, computed by the server (`GET /v1/auth/me`): the portal shows controls from it; each route still decides.
 *  `delegate` per project for the grants of a user, `delegate_keys` for a new token. */
export interface Capabilities {
  actions: Action[];
  delegate: Record<string, Scope[]>;
  delegate_keys: Record<string, Scope[]>;
  features?: Features | null;
  project_quota?: ProjectQuota | null;
  projects?: Record<string, ProjectCapabilities>;
}
export function canOpenAccount({ actions }: Capabilities): boolean {
  return actions.includes('account.sessions');
}
/** Only the global administrator with a session gets `users.list` (`_capabilities` of the server): its routes answer 403 to anyone else. */
export function canOpenDiagnostics({ actions }: Capabilities): boolean {
  return actions.includes('users.list');
}
/** The queue shows titles: to see it takes `validate` and `read`; to decide, `validate`. */
export function reviewsIn({ projects }: Capabilities, id: string): boolean {
  const granted = projects?.[id]?.permissions; return !!granted?.includes('validate') && granted.includes('read');
}
export function canOpenReview(capabilities: Capabilities): boolean {
  return !!capabilities.features?.review && Object.keys(capabilities.projects ?? {}).some(id => reviewsIn(capabilities, id));
}
/** The projects that wait for this person to accept them, also the ones it cannot enter yet. */
export function offersTo({ projects }: Capabilities, actorId: string): { id: string; offer: OwnerOffer; fits: boolean }[] {
  return Object.entries(projects ?? {}).flatMap(([id, { owner_offer, can_accept_owner_offer }]) =>
    owner_offer?.to === actorId ? [{ id, offer: owner_offer, fits: !!can_accept_owner_offer }] : []);
}
/** How a key was issued; a newer server may send others. */
export type KeyKind = 'legacy' | 'oauth' | 'ci' | 'service' | (string & {});
/** The key a bearer request was made with; never the token. */
export interface KeyIdentity { id: string; name: string; prefix: string; expires_at?: string | null; project_ids?: string[]; scopes?: Scope[]; kind?: KeyKind; client_name?: string | null }
export interface Auth { actor: Actor; csrf_token: string; capabilities?: Capabilities | null; key?: KeyIdentity | null }
export interface WebSession { id: string; created_at?: string | null; expires_at: string; client_ip?: string | null; current: boolean }
/** An account of Google that opens the portal for the user. */
export interface Identity { email?: string | null; created_at: string; last_login_at?: string | null }
export type ShareLevel = 'read' | 'write' | 'read_write';
export interface InvitationInput { email?: string; grants: { project_id: string; level: ShareLevel }[] }
/** `suspended`: whoever made it no longer administers the instance. */
export interface Invitation {
  id: string; email?: string | null; grants: InvitationInput['grants']; status: 'pending' | 'used' | 'revoked' | 'expired' | 'suspended';
  created_by: string; created_at: string; expires_at: string; used_at?: string | null; used_by?: string | null;
}
/** An invitation just made: `url` carries its token and is shown once. */
export interface IssuedInvitation { id: string; url: string; expires_at: string }
export type ApplicationKind = 'first_party' | 'dcr' | 'cimd' | (string & {});
export type OAuthFlow = 'code' | 'device' | (string & {});
/** Who asks for access. `name` is what it says of itself: only `kind` and `host` are true. */
export interface OAuthApplication { name: string | null; kind: ApplicationKind; host: string | null }
export interface OAuthProject { id: string; title: string; levels: ShareLevel[] }
/** An application that waits for the answer of the user. `redirect_uri` is null when it waits elsewhere (the device flow). */
export interface OAuthRequest {
  id: string; flow: OAuthFlow; client: OAuthApplication; redirect_uri: string | null; level: ShareLevel;
  projects: OAuthProject[]; ttl_days: number[]; default_ttl_days: number; account: string; expires_at: string;
}
export type OAuthDecision = { approve: false } | { approve: true; project_ids: string[]; level: ShareLevel; ttl_days: number };
export interface OAuthDecided { status: 'approved' | 'denied'; redirect_to: string | null }
export interface ProjectGrant { project_id: string; permissions: Scope[] }
/** Who may enter a project. `level` is null when the permissions are not those of a level. */
export interface ProjectMember { actor_id: string; username: string; level?: ShareLevel | null; permissions: Scope[]; owner: boolean; admin: boolean }
export interface User { id: string; username: string; project_ids: string[]; scopes: Scope[] }
export interface ListedUser extends User { disabled: boolean; grants: ProjectGrant[] }
export interface UserState { id: string; username: string; disabled: boolean; sessions_revoked: number }
export interface UserGrants { id: string; username: string; grants: ProjectGrant[] }
export interface KeyInput { name: string; project_ids: string[]; scopes: Scope[]; ttl_days: number }
export interface KeyOwner { id: string; username: string }
/** `kind`, the application and the owner are missing in the answer of a server that only had keys. */
export interface ApiKey { id: string; name: string; kind?: KeyKind; client_id?: string | null; client_name?: string | null; owner?: KeyOwner; prefix?: string; project_ids: string[]; scopes: Scope[]; revoked_at?: string | null; created_at?: string | null; expires_at?: string | null; last_used_at?: string | null }
/** A key just made or rotated: the token is shown once and never stored. */
export interface IssuedKey { id: string; name: string; kind?: KeyKind; token: string; project_ids: string[]; scopes: Scope[]; expires_at?: string | null; previous_id?: string; previous_expires_at?: string }
/** `GET /v1/projects?view=summary`: without categories or counts. A server that does not know `view` gives the full list, and neither `total` nor `truncated`. */
export interface ProjectList { projects: Project[]; total?: number; truncated?: boolean }
export interface Project { id: string; title: string; categories?: string[]; capture_mode?: string; counts?: { notes: number; documents: number; sessions: number; jobs: number } }
export interface Policy { capture_mode: 'off' | 'summary' | 'full'; temporal_projection: boolean }
/** `GET /v1/projects/{id}/capture-policy`. `disabled_jobs`: the extractions that stopped because the server does not extract. */
export interface CapturePolicy { capture_mode: Policy['capture_mode']; capture_allowed: boolean; extraction?: { server_enabled: boolean; pending_jobs: number; disabled_jobs: number } }
export interface Source { uri: string; label?: string; sha256?: string }
export interface Hit {
  ref: string; layer: Layer; project_id: string; item_id: string; title: string;
  excerpt: string; version: number; validation_status: string; source?: Source;
  category?: string; tags?: string[]; superseded?: boolean; content?: string;
  evidence?: string[]; problem?: string; correction?: string;
  /** Only when `highlight` was asked for. A document has no date. */
  occurred_at?: string; highlight?: Highlight;
}
/** A text in pieces: the ones to mark have `match`. Together they are the text as it is stored. */
export interface Piece { text: string; match?: boolean }
export interface Highlight { title: Piece[]; text: Piece[]; before: boolean; after: boolean }
export interface SearchInput {
  project_ids: string[]; q: string; layers: Layer[]; categories: string[]; tags: string[]; limit: number;
  /** Only of the context. */
  max_tokens?: number;
  /** Only of the search: the memories dated between these two moments, both included, and the part of the text that matched. */
  occurred_from?: string; occurred_to?: string; highlight?: boolean;
}
export interface SearchResult { items: Hit[]; backends: Record<string, { status?: string; [key: string]: unknown }>; partial: boolean }
export type ContextGroup = 'recent' | 'validated' | 'relevant';
/** What the whole answer takes, as its longest form is counted, and how the text is shared out. Only when `max_tokens` was asked for; then `items` is empty. */
export interface ContextBudget { max_tokens: number; estimated_tokens: number; chars_per_token: number; split: Record<ContextGroup, { items: number; tokens: number }> }
export interface ContextResult extends SearchResult { context?: string; warnings?: string[]; max_chars?: number; truncated?: boolean; budget?: ContextBudget }
/** `GET /v1/notes/{id}/usage`. `measured_since`: the first day with something injected or cited, which only the clients send. Null is «not measured», also with `opened`, which the server counts and a client may add to. */
export interface ItemUsage { item_id: string; measured_since: string | null; injected: number; cited: number; opened: number; last_used_at: string | null }
/** `GET /v1/projects/{id}/usage`. `rate`: cited between injected, null without injections in those days. `items_used`: memories cited or opened. */
export interface ProjectUsage { project_id: string; days: number; measured_since: string | null; injected: number; cited: number; opened: number; items_used: number; rate: number | null }
/** `GET /v1/projects/{id}/trash`: what was withdrawn. `version` is the one of the withdrawal, which the recovery sends; it is not the one of the text. */
export interface TrashItem { item_id: string; version: number; title: string; validation_status: string; withdrawn_at: string; extracted_from: string | null; source: 'live' | 'gone' | null | (string & {}); extracted: 'returns' | 'stays_out' | null | (string & {}) }
export interface TrashPage { items: TrashItem[]; next_cursor: string | null; has_more: boolean }
export interface TrashRestored { item_id: string; version: number; event_id: string; extracted: 'restored' | 'requested' | 'disabled' | 'stays_out' | null | (string & {}); archived: boolean }
/** The trash shows titles and writes: to see it takes `write` and `read`. */
export function trashIn({ projects }: Capabilities, id: string): boolean {
  const granted = projects?.[id]?.permissions; return !!granted?.includes('write') && granted.includes('read');
}
export function canOpenTrash(capabilities: Capabilities): boolean {
  return !!capabilities.features?.trash && Object.keys(capabilities.projects ?? {}).some(id => trashIn(capabilities, id));
}
/** `GET /v1/projects/{id}/review`. A newer server may send other kinds and reasons. */
export interface ReviewProposal { id: string; kind: 'archive' | 'review' | (string & {}); status: string; item_id: string; title: string; validation_status: string; reason: 'unused' | (string & {}); created_at: string; snoozed_until: string | null }
/** The answer of a decision: what the proposal is now. */
export interface ReviewDecided { id: string; kind: ReviewProposal['kind']; status: string; item_id: string; snoozed_until: string | null }
/** `measured_since`: the first day with something injected or cited. Null: nobody measures the project, so nothing is proposed. */
export interface ReviewPage { items: ReviewProposal[]; next_cursor: string | null; has_more: boolean; measured_since: string | null; /** Days of the term; 0: it proposes nothing. An older server does not say it. */ archive_after_days?: number }
export interface Payload {
  title: string; content: string; category?: string; tags?: string[]; source?: Source;
  problem?: string; correction?: string; evidence?: string[];
  validation_status?: string; supersedes?: string; facts?: unknown[]; structured?: unknown;
}
export interface NoteVersion { version: number; current: boolean; event_type: string; agent_id: string; session_id: string; occurred_at: string; title: string; content: string; category?: string | null; tags: string[]; validation_status: string; /** Recovered from the trash: the number of the version it copies. */ restored_from?: number | null }
/** `GET /v1/notes/{id}/versions`, the newest first. `chain`: the memories this one replaced (`older`) or that replaced it (`newer`). */
export interface NoteVersions {
  project_id: string; item_id: string; superseded_by?: string | null; archived?: boolean; has_more: boolean; versions: NoteVersion[]; /** The live memories extracted from this one. */ derived?: { total: number; validated: number };
  chain: { item_id: string; title: string; version: number; relation: 'newer' | 'older'; distance: number; validation_status: string }[];
}
export interface OverviewWorkItem { scope: 'team' | 'own'; list: string; task?: string; needs_input: boolean; updated_at: string }
export interface OverviewAgent { agent_id: string; events: number; sessions: number; last_at: string; by_type: Record<string, number> }
export interface OverviewProject {
  project_id: string; title: string; capture_mode: string; temporal_projection: boolean; jobs?: { counts: Record<string, number>; capped: string[] };
  /** The rules are counted among the memories too. `truncated`: there are more than the count says. */
  memories: { counts: Record<string, number>; rules: Record<string, number>; truncated: boolean };
  work: { needs_input: number; doing: number; own?: { needs_input: number; doing: number }; items: OverviewWorkItem[]; truncated: boolean };
  activity: { agents: OverviewAgent[]; truncated: boolean };
}
/** Something the person can act on. The server may add kinds and actions: what is not known is left out. */
export interface Attention { kind: string; action: string; project_id?: string; credential_id?: string; name?: string; count?: number; capped?: boolean; expires_at?: string; last_used_at?: string }
/** `GET /v1/overview`: all Inicio needs, in one answer. */
export interface Overview { /** Where `activity` starts. */ since: string; projects: OverviewProject[]; projects_truncated: boolean; attention: Attention[]; attention_more: Record<string, number> }
export interface MemoryEvent {
  event_id: string; project_id: string; session_id: string; agent_id: string;
  event_type: string; occurred_at: string; item_id: string; version: number; payload: Payload;
}
export interface Receipt { event_id: string; item_id: string; version: number; status: 'accepted' | 'duplicate' | 'superseded'; jobs: string[]; redacted?: boolean;
  /** Its answer was lost: that it was stored is known from the live activity. */ unread?: true }
export type GenerationProvider = 'off' | 'local' | 'openai' | 'anthropic' | 'opencode';
export interface GenerationInput { provider: GenerationProvider; model: string; endpoint: string; extraction: boolean; answers: boolean }
/** A change of the text generation that waits for the job of the server. `requested_by` is null when the console asked for it. */
export interface GenerationRequest {
  id: string; provider: GenerationProvider | (string & {}); model: string | null; endpoint: string | null; extraction: boolean; answers: boolean; requested_by: string | null; requested_at: string;
}
/** `key_configured` says only whether there is a key. In the `environment` deployment the provider and the key are not known (null). `applied` is false until the server restarts with the last change. */
export interface Generation {
  managed: 'package' | 'environment' | (string & {}); provider: GenerationRequest['provider'] | null; model: string | null; endpoint: string | null;
  extraction: boolean; answers: boolean; key_configured: boolean | null; applied: boolean; pending: GenerationRequest | null; command: string | null;
}
export type Row = Record<string, unknown>;
/** `GET /v1/sessions/{id}/summary`. `technical_events` are counted and not listed; `truncated`: there is more than what came. */
export interface SessionSummary {
  memories: { total: number }; technical_events: number; tools: { tool: string; uses: number; failures: number }[];
  touched: { kind: 'initiative' | 'task' | 'artifact' | (string & {}); name: string; memories: number }[];
  documents: { document_id: string; title: string; version: number; ref: string; memories: number }[]; truncated: boolean;
}
/** How the last scheduled copy or the last probe ended. `not_scheduled` is not a failure: the installation does not repeat it. */
export interface ScheduledCheck {
  state: 'not_scheduled' | 'waiting' | 'ok' | 'failed' | 'late' | 'unknown' | (string & {}); code?: string | null; interval_seconds?: number | null; last_run_at?: string | null; last_success_at?: string | null;
}
/** `GET /v1/queue`: a worker without a job leaves no trace, so only the busy ones come. */
export interface QueueHealth {
  generated_at: string; depth: { state: string; destination: string; count: number }[]; oldest_pending_at?: string | null;
  failed: { destination: string; error_code?: string | null; count: number }[];
  workers: { worker_id?: string | null; running: number; lease_until?: string | null; lease_expired: boolean }[]; idle_workers_visible: boolean;
  checks?: { backup: ScheduledCheck; probe: ScheduledCheck } | null;
}
