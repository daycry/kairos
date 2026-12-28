"""Strict request and response types matching the reviewed API contract."""
from datetime import date, datetime, timezone
from typing import Any, Annotated, Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime, model_validator
from .config import LOGIN_USERNAME_MAX_LENGTH
class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")

PERMISSION = Literal['read', 'write', 'admin', 'publish', 'validate']
OPEN = {'x-kairos-open-enum': True}  # an output enum that may grow (DC-09, G5): ignore the values you do not know

class ErrorBody(BaseModel):
    # The envelope every refusal of the API answers with (`app.error`): a stable code and a fixed message; `retry_after`, whole seconds, when the answer carries `Retry-After`
    # (a 429 of `limits.py`). Open to more fields (no `extra="forbid"`): an answer may grow.
    code: str
    message: str
    retry_after: int | None = None

class Error(Model):
    error: ErrorBody
    request_id: str

class PublicUrlBody(ErrorBody):
    public_url: str

class UsePublicUrl(Model):
    """`use_public_url`: `public_url` is the origin of MEMORY_PUBLIC_URL, never something of the request."""
    error: PublicUrlBody
    request_id: str

class Source(Model):
    uri: Annotated[str, Field(max_length=2000)]
    sha256: Annotated[str, Field(pattern='^[a-f0-9]{64}$')] | None = None
    label: Annotated[str, Field(max_length=300)] | None = None

class ProjectInput(Model):
    id: Annotated[str, Field(pattern='^[a-z0-9][a-z0-9_-]{0,63}$')]
    title: Annotated[str, Field(max_length=200)]
    capture_mode: Literal['off', 'summary', 'full'] | None = Field(default=None, description='Accepted and not applied: a project is always created with `off`. Use `PUT /v1/projects/{project_id}/policy`.')
    temporal_projection: bool | None = Field(default=None, description='Accepted and not applied: a project is always created with `false`. Use `PUT /v1/projects/{project_id}/policy`.')

class ProjectOwnerInput(Model):
    """`PUT /v1/projects/{id}/owner`: the user invited to accept ownership and get `admin`."""
    actor_id: Annotated[str, Field(min_length=1, max_length=64)]

class OwnerOffer(Model):
    to: str
    by: str
    at: str
    by_username: str | None = Field(default=None, description='The username of whoever makes the offer, for the person who receives it. It may be an e-mail address.')

class PendingOwner(Model):
    project_id: str
    owner_offer: OwnerOffer

class ProjectOwner(Model):
    project_id: str
    owner_actor_id: str

class MemberInput(Model):
    """`PUT /v1/projects/{id}/members/{actor_id}`: the level of the member. `admin` is not a level: nobody becomes an administrator of a project by being shared with it."""
    level: Literal['read', 'write', 'read_write']

class ProjectMember(Model):
    """Only project administrators can list members. The `username` may be an e-mail address if the user was invited under that name.
    The `level` describes permissions other than `admin` and is null when they match no sharing level. The `admin` flag reports the permission independently of ownership."""
    actor_id: str
    username: str
    level: Literal['read', 'write', 'read_write'] | None = None
    permissions: list[PERMISSION]
    owner: bool
    admin: bool

class ProjectMembers(Model):
    items: list[ProjectMember]

class MemberRemoved(Model):
    project_id: str
    actor_id: str
    removed: bool

class UserLookup(Model):
    """`GET /v1/users/lookup`: a signed-in user can look up an exact e-mail or username. The returned `username` may be an e-mail address if the user was invited under that name."""
    actor_id: str
    username: str

class Policy(Model):
    capture_mode: Literal['off', 'summary', 'full']
    temporal_projection: bool

class Login(Model):
    username: Annotated[str, Field(max_length=LOGIN_USERNAME_MAX_LENGTH)]
    password: Annotated[str, Field(max_length=1024)]

class GoogleStart(Model):
    """`POST /v1/auth/google/start`. A `return_to` that is not a path of the portal is replaced by `/app`."""
    purpose: Literal['login', 'invitation']
    invitation_token: Annotated[str, Field(max_length=200)] | None = None
    return_to: str | None = None  # no maximum here: a long one is not a path of the portal, and the login goes on to `/app`

class GoogleAuthorize(Model):
    authorize_url: str = Field(description='Where the browser goes to sign in with Google')

class ExtractionStatus(Model):
    """What the extraction of facts does for a project (T-10, CA-05): the portal warns when the box «keep facts and relations» has no effect."""
    server_enabled: bool = Field(description='MEMORY_EXTRACT_ENABLED of the server: false means a capture with `generate` is accepted and no `extract` job is created')
    pending_jobs: Annotated[int, Field(ge=0)] = Field(description='`extract` jobs of this project that wait or run')
    disabled_jobs: Annotated[int, Field(ge=0)] = Field(description='`extract` jobs of this project failed with `extraction_disabled`: `POST .../extraction/reprocess` puts them back in the queue once the extraction is on')

class CapturePolicy(Model):
    project_id: str
    capture_mode: Literal['off', 'summary', 'full']
    capture_allowed: bool
    extraction: ExtractionStatus

class ExtractionReprocess(Model):
    """`POST .../extraction/reprocess`: how many `extraction_disabled` jobs went back to `pending`; asking again finds none (0)."""
    project_id: str
    reprocessed: Annotated[int, Field(ge=0)]

class WorkStateChange(Model):
    list: Annotated[str, Field(min_length=1, max_length=200)]
    fields: Annotated[dict[str, Any], Field(min_length=1, max_length=32)]
    request_id: Annotated[str, Field(min_length=1, max_length=200)]
    expected_version: Annotated[int, Field(ge=0, le=2_147_483_646)] | None = None

class WorkListArchive(Model):
    """`archived: false` brings the list back. `expected_version` refuses it when the list changed meanwhile."""
    list: Annotated[str, Field(min_length=1, max_length=200)]
    archived: bool = True
    expected_version: Annotated[int, Field(ge=0, le=2_147_483_646)] | None = None

class WorkListArchived(Model):
    """`archived_at`: null when the list is back."""
    project: str
    list: str
    version: int
    archived_at: AwareDatetime | None

class CorpusSelection(Model):
    name: Annotated[str, Field(min_length=1, max_length=200)]
    description: Annotated[str, Field(max_length=2000)] = ''
    query: Annotated[str, Field(max_length=4000)] = ''
    types: Annotated[list[str], Field(max_length=100)] = Field(default_factory=list)
    concepts: Annotated[list[str], Field(max_length=100)] = Field(default_factory=list)
    files: Annotated[list[str], Field(max_length=100)] = Field(default_factory=list)
    date_start: Annotated[str, Field(max_length=100)] | None = None
    date_end: Annotated[str, Field(max_length=100)] | None = None
    limit: Annotated[int, Field(ge=1, le=500)] = 500

class ObservationIds(Model):
    include_state: bool = False
    include_content: bool = True
    ids: Annotated[list[Annotated[str, Field(min_length=1, max_length=200)]], Field(min_length=1, max_length=100)]

class UsageItem(Model):
    """How many times a memory was used in one UTC day since the last batch. At least one count is above 0."""
    item_id: Annotated[str, Field(min_length=1, max_length=200, description='The identifier exactly as Kairos gives it: another way of writing it, such as a UUID in capitals, is ignored.')]
    day: date
    injected: Annotated[int, Field(ge=0, le=100, description='Times it was put in the context of an agent.')] = 0
    cited: Annotated[int, Field(ge=0, le=100, description='Times an agent used it in its answer.')] = 0
    opened: Annotated[int, Field(ge=0, le=100, description='Times it was opened in the client. What is opened through Kairos is already counted.')] = 0

    @model_validator(mode='after')
    def counted(self):
        if not (self.injected or self.cited or self.opened):
            raise ValueError('at least one count must be above 0')
        return self

class UsageBatch(Model):
    """`POST /v1/projects/{project_id}/usage`: each memory and day once. Send the same `event_id` again to repeat it: it counts once."""
    event_id: UUID
    items: Annotated[list[UsageItem], Field(min_length=1, max_length=200)]

    @model_validator(mode='after')
    def distinct(self):
        if len({(item.item_id, item.day) for item in self.items}) != len(self.items):
            raise ValueError('a memory and day can only be once in a batch')
        return self

class UsageReceipt(Model):
    """`accepted` and `ignored` add up to the items of the batch, or are both 0 for a repeated one."""
    event_id: str
    accepted: int
    ignored: int = Field(description='Memories that do not exist, are withdrawn or erased or belong to another project, and days out of the last 30 or after tomorrow; it does not say which.')
    duplicate: bool

class ProjectUsage(Model):
    project_id: str
    days: int
    measured_since: date | None = Field(description='First day with something injected or cited. null: nobody measures this project yet.')
    injected: int
    cited: int
    opened: int
    items_used: int = Field(description='Memories cited or opened in those days.')
    rate: float | None = Field(description='Cited divided by injected, 1 at most; null without injections.')

class ItemUsage(Model):
    item_id: str
    measured_since: date | None = Field(description='First day it was injected or cited; null if never.')
    injected: int
    cited: int
    opened: int
    last_used_at: date | None = Field(description='Last day it was cited or opened; null if never.')

class ReviewProposal(Model):
    id: str
    kind: Literal['archive', 'review'] = Field(description='`archive`: nobody uses it and nothing depends on it. `review`: it is validated and nobody uses it, so somebody should read it again. '
                                               'The list may grow: ignore the values you do not know.', json_schema_extra={'x-kairos-open-enum': True})
    status: Literal['open', 'snoozed', 'accepted', 'rejected']
    item_id: str
    title: str
    validation_status: str
    reason: Literal['unused'] = Field(description='The list may grow: ignore the values you do not know.', json_schema_extra={'x-kairos-open-enum': True})
    created_at: datetime
    snoozed_until: datetime | None = None

class ReviewPage(Model):
    items: list[ReviewProposal]
    next_cursor: str | None
    has_more: bool
    measured_since: date | None = Field(description='First day with something injected or cited. null: nobody measures this project, so nothing is proposed.')
    archive_after_days: int = Field(description='Days without use after which this server proposes a memory (`MEMORY_ARCHIVE_AFTER_DAYS`). 0: it proposes nothing; what was proposed stays to be decided.')

class ReviewDecision(Model):
    """`accept` archives the memory when the proposal is of `kind` `archive`, and says that it is still good when it is `review`."""
    action: Literal['accept', 'snooze', 'reject']
    snooze_days: Annotated[int, Field(ge=1, le=365, description='Only with `snooze`; 30 without it.')] | None = None

    @model_validator(mode='after')
    def snoozed(self):
        if self.snooze_days is not None and self.action != 'snooze':
            raise ValueError('snooze_days requires snooze')
        return self

class ReviewDecided(Model):
    id: str
    kind: str
    status: str
    item_id: str
    snoozed_until: datetime | None

class ArchivedNote(Model):
    item_id: str
    archived: bool
    archived_at: datetime | None

class CorpusPrime(Model):
    fresh: bool = False

class CorpusQuery(Model):
    question: Annotated[str, Field(min_length=1, max_length=4000)]
    limit: Annotated[int, Field(ge=1, le=50)] = 10

class CorpusRebuild(Model):
    expected_version: Annotated[int, Field(ge=1, le=2_147_483_646)]
    force: bool = False

class CorpusAnswerRequest(Model):
    question: Annotated[str, Field(min_length=1, max_length=4000)]
    request_id: Annotated[str, Field(min_length=1, max_length=200)]
    expected_session_id: Annotated[str, Field(min_length=1, max_length=200)]
    expected_generation: Annotated[int, Field(ge=1)]

class Actor(Model):
    id: str
    username: str | None = None
    scopes: Annotated[list[Literal['read', 'write', 'admin', 'publish', 'validate']], Field(max_length=100)]
    project_ids: Annotated[list[Annotated[str, Field(pattern='^[a-z0-9][a-z0-9_-]{0,63}$')]], Field(max_length=100)]

class Auth(Model):
    actor: Actor
    csrf_token: str

TTL_DAYS = {'enum': [90, 180, 365]}

class KeyInput(Model):
    """`POST /v1/keys`: a token of a CI, for a session with `admin` on each project (a key gets 403). `scopes` are exactly the permissions of a level (`read`; `write`, `publish` and `validate`; or
    the four), else 422 `invalid_level`; `ttl_days` is 90, 180 or 365, else 422 `invalid_key_expiry`."""
    name: Annotated[str, Field(max_length=128)]
    project_ids: Annotated[list[Annotated[str, Field(pattern='^[a-z0-9][a-z0-9_-]{0,63}$')]], Field(max_length=100)]
    scopes: Annotated[list[Literal['read', 'write', 'admin', 'publish', 'validate']], Field(max_length=5)]
    # Both are judged by the store, after the caller is authorized (R27), so both stay optional here.
    expires_at: AwareDatetime | None = Field(default=None, deprecated=True, description='Refused since 0.7.0 with 422 `invalid_key_expiry`: send `ttl_days`.')
    ttl_days: Annotated[int, Field(strict=True)] | None = Field(default=None, description='How many days the token is valid: 90, 180 or 365. Required: without it, 422 `invalid_key_expiry`.', json_schema_extra=TTL_DAYS)

class UserInput(Model):
    username: Annotated[str, Field(max_length=LOGIN_USERNAME_MAX_LENGTH)]
    password: Annotated[str, Field(max_length=1024)]
    project_ids: Annotated[list[Annotated[str, Field(pattern='^[a-z0-9][a-z0-9_-]{0,63}$')]], Field(max_length=100)]
    scopes: Annotated[list[Literal['read', 'write', 'admin', 'publish', 'validate']], Field(max_length=5)]

class PasswordChange(Model):
    current_password: Annotated[str, Field(max_length=1024)]
    new_password: Annotated[str, Field(max_length=1024)]

class UserUpdate(Model):
    """`PATCH /v1/users/{id}`: what changes of the user. Every field is optional so that the body may grow; one with nothing to change is 422 `invalid_user_update`."""
    disabled: Annotated[bool, Field(strict=True)] | None = None

class ProjectGrant(Model):
    project_id: Annotated[str, Field(pattern='^[a-z0-9][a-z0-9_-]{0,63}$')]
    permissions: Annotated[list[PERMISSION], Field(min_length=1, max_length=5)]

class ProjectCapabilities(Model):
    """What the credential may do in ONE project (T-17, CA-15). `permissions`: its own, from `read`, `write`, `publish` and `validate` (a key carries only what it was given; the union of the scopes of
    its user says nothing of a project): decide the controls of writing, publishing and validating with this, per project. `share` (a session): the levels it may hand on there (`PUT .../members/{id}`).
    `owner` (a session): it may transfer the project (`PUT .../owner`). Absent means no."""
    permissions: list[Literal['read', 'write', 'publish', 'validate']]
    share: list[Literal['read', 'write', 'read_write']] = Field(default_factory=list)
    owner: bool = False
    owner_offer: OwnerOffer | None = None
    can_accept_owner_offer: bool = False
    leave: bool = Field(default=False, description='The person may leave the project: `DELETE .../members/{actor_id}` with its own id. Only a session has it, and never the owner. Absent means no.')

class ProjectQuota(Model):
    """The projects the user owns (the personal one does not count) and how many it may (`MEMORY_PROJECTS_PER_USER`); absent for the global administrator and for a key."""
    used: Annotated[int, Field(ge=0)]
    limit: Annotated[int, Field(ge=1)]

class ProjectFeatures(Model):
    temporal_projection: bool

class Features(Model):
    """What this server does with what a client sends (CA-71). `server_extraction`: it extracts facts itself; `fact_predicates`: version of the closed list of structural predicates;
    `projects`: per project of the credential, whether its facts are drawn on the Map (`temporal_projection`) or only stored."""
    observation_state: bool
    version: int | None = None
    server_extraction: bool | None = None
    fact_predicates: int | None = None
    projects: dict[str, ProjectFeatures] | None = None
    tool_profiles: Annotated[list[str], Field(default_factory=list, description='Values of the `X-Kairos-Tool-Profile` header that shorten the '
                             '`tools/list` of the MCP; absent in older servers. Ignore the values you do not know.')]
    search_dates: bool | None = Field(default=None, description='`POST /v1/search` takes `occurred_from` and `occurred_to`; absent in older servers.')
    search_highlight: bool | None = Field(default=None, description='`POST /v1/search` takes `highlight`; absent in older servers.')
    trash: bool | None = Field(default=None, description='The server lists what was withdrawn and recovers it (`/v1/projects/{project_id}/trash`); absent in older servers.')
    usage: bool | None = Field(default=None, description='The server counts how the memories are used (`/v1/projects/{project_id}/usage`); absent in older servers.')
    review: bool | None = Field(default=None, description='The server proposes what to archive and archives (`/v1/projects/{project_id}/review`, `/v1/notes/{item_id}/archive`); absent in older servers.')

class Capabilities(Model):
    """`GET /v1/auth/me` (T-72, design.md O2): what the credential may do, computed by the resolver. `actions`: the instance actions (a closed vocabulary);
    `delegate`: per project id, the permissions it may hand on to a new user; `delegate_keys`: those it may hand on to a new key (the same map, except for a key
    with an expiry, which may issue keys but never users). The portal shows controls from it; each route still decides."""
    actions: list[Annotated[Literal['account.password', 'account.sessions', 'projects.create', 'users.list', 'users.manage', 'apps.manage', 'invites.manage', 'tokens.ci'],
                            Field(description='An action of the instance the credential may run. The list grows (G5): ignore the values you do not know.',
                                  json_schema_extra={'x-kairos-open-enum': True})]]
    delegate: dict[str, list[PERMISSION]]
    # Both are empty for a key since T-69 (R25: only a session issues or rotates); the texts about a key with an expiry are of the servers before it, and a published text does not change (F2).
    delegate_keys: Annotated[dict[str, list[PERMISSION]], Field(description='Per project id, the permissions the credential may hand on to a new key (`POST /v1/keys`). '
                             'A key with an expiry may issue keys, but each must expire no later than it: a new key without `expires_at`, or with a later one, is 422 '
                             '`invalid_key_expiry`.')]
    projects: dict[str, ProjectCapabilities] = Field(default_factory=dict, description='Per project id the credential sees: its own permissions there and, for a session, the levels it may share and whether it may transfer the project (T-17).')
    features: Features | None = None
    project_quota: ProjectQuota | None = Field(default=None, description='The projects the user owns against its quota (T-17); absent for the global administrator, for a key and when the quota is off.')

class KeyIdentity(Model):
    """The key a request was made with (DC-7): never the token."""
    id: str
    name: str
    prefix: str
    expires_at: str | None = None
    project_ids: list[str] = Field(default_factory=list, description='What the key itself reaches (T-11), sorted: a client compares it with what a tool needs to tell a 403 of the scope from a key the server rejected.')
    scopes: list[PERMISSION] = Field(default_factory=list, description='The permissions the key itself carries (T-11), sorted.')
    kind: Literal['legacy', 'oauth', 'ci', 'service'] = Field(default='legacy', description='How it was issued: an `mp_` key, a token of an OAuth client, a token for a CI or one of the server itself. Ignore the values you do not know.', json_schema_extra={'x-kairos-open-enum': True})
    client_name: str | None = Field(default=None, description='The application an `oauth` token was issued to.')

class Identity(Model):
    """`GET /v1/auth/me`: the actor, a fresh CSRF token for a session (empty for a key), the key of a bearer request and the capabilities (both optional)."""
    actor: Actor
    csrf_token: str
    key: KeyIdentity | None = None
    capabilities: Capabilities | None = None

class GrantsInput(Model):
    """`PUT /v1/users/{id}/grants`: every permission per project the user keeps; a project left out is taken away, an empty list takes every project away."""
    grants: Annotated[list[ProjectGrant], Field(max_length=100)]

class UserGrants(Model):
    id: str
    username: str
    grants: list[ProjectGrant]

class UserDirectoryEntry(Model):
    """Administrative view. Use grants for editing, since scopes is the union across all projects."""
    id: str
    username: str
    project_ids: list[str]
    scopes: list[PERMISSION]
    disabled: bool
    grants: list[ProjectGrant]

class UserDirectory(Model):
    items: list[UserDirectoryEntry]

class KeyRotation(Model):
    """`POST /v1/keys/{id}/rotate`: how long the old key keeps working, in seconds (86400 by default, 0 = it stops on the next request, at most seven days). Every field is optional and so
    is the body itself, so that it may grow."""
    grace_seconds: Annotated[int, Field(ge=0, le=604800, strict=True)] | None = None
    ttl_days: Annotated[int, Field(strict=True)] | None = Field(default=None, description='How many days the new token is valid: 90 (by default), 180 or 365, else 422 `invalid_key_expiry`. '
                  'It is a token of a CI with the owner, name, projects, permissions, limits and quota of the old key. Only a session rotates (a key gets 403). The token of an application is 409 '
                  '`reconnect_required`; the key of a service, or one with `admin`, 409 `conflict`.', json_schema_extra=TTL_DAYS)

class KeyOwner(Model):
    id: str
    username: str

class KeyListed(Model):
    """A key or token, live or not, without its secret. The dates are in ISO 8601."""
    id: str
    name: str
    prefix: str = Field(description='Its first ten characters.')
    kind: Literal['legacy', 'oauth', 'ci', 'service'] = Field(description='How it was issued: an `mp_` key, a token of an OAuth client, a token for a CI or one of the server itself. Ignore the values you do not know.', json_schema_extra=OPEN)
    client_id: str | None = Field(description='The application an `oauth` token was issued to. `kairos-mem`: the plugin of Kairos. An https address: the application is identified by its host. Any other: it registered itself, and nobody checked its name.')
    client_name: str | None = Field(description='What that application says it is called.')
    owner: KeyOwner = Field(description='The user it acts as.')
    project_ids: list[str]
    scopes: list[PERMISSION] = Field(description='Those of a level (read, write or read_write), or any other set in a key of 0.6.0 or earlier.')
    created_at: str | None
    expires_at: str | None
    last_used_at: str | None
    revoked_at: str | None

class KeyList(Model):
    """`GET /v1/keys`: your own keys, whatever you administer; to the global administrator, those of everybody."""
    items: list[KeyListed]

class KeyRotated(Model):
    """The new key of a rotation, shown once: the token is in no list, no event and no log. `previous_expires_at` is when the old key stops (the end of the grace, never later than its own expiry)."""
    id: str
    name: str
    token: str
    project_ids: list[str]
    scopes: list[PERMISSION]
    expires_at: AwareDatetime | None = None
    kind: str | None = Field(default=None, description='`ci`: the new key is a token of a CI, whatever the old one was.', json_schema_extra=OPEN)
    previous_id: str
    previous_expires_at: AwareDatetime

class OAuthApplication(Model):
    """Who asks for access. The name is what the application says of itself (null: it gave none), so show `kind` and `host` next to it."""
    name: str | None
    kind: Literal['first_party', 'dcr', 'cimd'] = Field(description='`first_party`: the plugin kairos-mem. `dcr`: it registered itself, and nobody checked its name. `cimd`: it is identified by the document that `host` publishes.', json_schema_extra=OPEN)
    host: str | None = Field(description='Only with `cimd`.')

class OAuthProject(Model):
    id: str
    title: str
    levels: list[Literal['read', 'write', 'read_write']] = Field(description='The levels the user may give here: it has every permission of each.')

class OAuthRequest(Model):
    """`GET /v1/oauth/requests/{id}`: what the consent page shows. With no `projects`, the user can only refuse."""
    id: str
    flow: Literal['code', 'device'] = Field(description='`code`: the answer goes back to the application through the browser. `device`: the application waits elsewhere.', json_schema_extra=OPEN)
    client: OAuthApplication
    redirect_uri: str | None = Field(description='Where the browser goes back to. Null with `device`.')
    level: Literal['read', 'write', 'read_write'] = Field(description='What the application asks for: the default choice. The user may give another one.')
    projects: list[OAuthProject]
    ttl_days: list[int] = Field(description='The durations a token may have, in days.')
    default_ttl_days: int
    account: str = Field(description='The username of the session: the application will act as this user.')
    expires_at: AwareDatetime = Field(description='When the request stops being good, if nobody decides.')

class OAuthDecision(Model):
    """`POST /v1/oauth/requests/{id}/decision`. Approving needs the other three fields; they are ignored when refusing."""
    approve: Annotated[bool, Field(strict=True)]
    project_ids: Annotated[list[Annotated[str, Field(pattern='^[a-z0-9][a-z0-9_-]{0,63}$')]], Field(min_length=1, max_length=100)] | None = None
    level: Literal['read', 'write', 'read_write'] | None = None
    ttl_days: Literal[90, 180, 365] | None = None

    @model_validator(mode='after')
    def _complete(self):
        if self.approve and None in (self.project_ids, self.level, self.ttl_days):
            raise ValueError('approving needs project_ids, level and ttl_days')
        if self.project_ids and len(set(self.project_ids)) < len(self.project_ids):
            raise ValueError('a project is named more than once')
        return self

class OAuthDecided(Model):
    """Go to `redirect_to` at once: it carries the answer for the application, which is good for 60 seconds. Null with the `device` flow, where the application finds out by itself, and when an application that is no longer allowed is refused."""
    status: Literal['approved', 'denied']
    redirect_to: str | None

class OAuthDeviceCode(Model):
    """`POST /v1/oauth/device/verify`: the code that the program shows, as the user writes it (small letters, spaces and hyphens do not matter)."""
    user_code: str

class OAuthDeviceRequest(Model):
    """The request that waits with that code, for `GET /v1/oauth/requests/{id}` and its decision. Only the last user that wrote the code sees it and decides it."""
    request_id: str

class WebSession(Model):
    """One session of the user, as `GET /v1/auth/sessions` shows it, without its token, CSRF token or hashes. For sessions opened before version 13, `created_at` records migration time and `client_ip` is null."""
    id: str
    created_at: AwareDatetime | None = None
    expires_at: AwareDatetime
    client_ip: str | None = None
    current: bool

class LinkedIdentity(Model):
    """One Google account linked to the user, as `GET /v1/auth/identities` shows it. `email` is the one of the last login; it identifies nobody."""
    email: str | None = None
    created_at: AwareDatetime
    last_login_at: AwareDatetime | None = None

class LinkedIdentities(Model):
    items: list[LinkedIdentity]

class InvitationGrant(Model):
    project_id: Annotated[str, Field(pattern='^[a-z0-9][a-z0-9_-]{0,63}$')]
    level: Literal['read', 'write', 'read_write']

class InvitationInput(Model):
    """`POST /v1/invitations`. With `email`, only the Google account with that verified address may accept. `grants`: what the new user gets besides its own project; `admin` is not a level."""
    email: Annotated[str, Field(max_length=320)] | None = None
    grants: Annotated[list[InvitationGrant], Field(max_length=100)] = Field(default_factory=list)

class InvitationCreated(Model):
    """`url` carries the token in its fragment and is shown only here: Kairos keeps a hash and sends no e-mail."""
    id: str
    url: str
    email: str | None = None
    grants: list[InvitationGrant]
    expires_at: AwareDatetime

class Invitation(Model):
    """`suspended`: whoever made it is no longer an active global administrator, so it cannot be accepted."""
    id: str
    email: str | None = None
    grants: list[InvitationGrant]
    status: Literal['pending', 'used', 'revoked', 'expired', 'suspended']
    created_by: str
    created_at: AwareDatetime
    expires_at: AwareDatetime
    used_at: AwareDatetime | None = None
    used_by: str | None = Field(default=None, description='The username of the account that accepting it created')

class Invitations(Model):
    items: list[Invitation]

class InvitationRevoked(Model):
    id: str
    revoked: bool

class WebSessions(Model):
    items: list[WebSession]

class SessionsRevoked(Model):
    revoked: Annotated[int, Field(ge=0)]

class UserSessionsRevoked(Model):
    id: str
    revoked: Annotated[int, Field(ge=0)]

class UserState(Model):
    id: str
    username: str
    disabled: bool
    sessions_revoked: Annotated[int, Field(ge=0)]

class Fact(Model):
    subject: Annotated[str, Field(min_length=1, max_length=300)]
    predicate: Annotated[str, Field(min_length=1, max_length=200)]
    object: Annotated[str, Field(min_length=1, max_length=2000)]
    evidence_quote: Annotated[str, Field(min_length=1, max_length=4000)]
    valid_from: AwareDatetime | None = None
    valid_until: AwareDatetime | None = None

class Payload(Model):
    facts: Annotated[list[Fact], Field(max_length=30)] = Field(default_factory=list)
    title: Annotated[str, Field(max_length=500)]
    content: Annotated[str, Field(max_length=100000)]
    category: Annotated[str, Field(max_length=200)] | None = None
    tags: Annotated[list[Annotated[str, Field(max_length=300)]], Field(max_length=64)] | None = None
    source: Source | None = None
    problem: Annotated[str, Field(max_length=10000)] | None = None
    correction: Annotated[str, Field(max_length=10000)] | None = None
    evidence: Annotated[list[Annotated[str, Field(max_length=4000)]], Field(max_length=20)] | None = None
    validation_status: Literal['observed', 'unverified', 'validated'] | None = None
    supersedes: UUID | None = None
    # Optional structured document (C-05, P-11): validated against docs/contracts/<schema_version>.schema.json when present.
    structured: Annotated[dict[str, Any], Field(description='Structured document of schema_version observation.v1 or session-summary.v1; validated when present (docs/contracts).')] | None = None

class AutomaticCapture(Model):
    mode: Literal['summary','full']
    hook_event: Literal['SessionStart','SessionEnd','UserPromptSubmit','PostToolUse','PostToolUseFailure','Stop','SubagentStop','PreCompact','PostCompact']
    fingerprint: Annotated[str, Field(pattern='^[a-f0-9]{64}$')]

class Event(Model):
    capture: AutomaticCapture | None = None
    generate: bool = False
    event_id: UUID
    project_id: Annotated[str, Field(pattern='^[a-z0-9][a-z0-9_-]{0,63}$')]
    session_id: Annotated[str, Field(max_length=200)]
    agent_id: Annotated[str, Field(max_length=200)]
    event_type: Literal['note', 'summary', 'learning', 'correction', 'session_start', 'session_end', 'delete']
    occurred_at: AwareDatetime
    item_id: UUID
    version: Annotated[int, Field(ge=1)]
    payload: Payload

class Receipt(Model):
    capture_hash: Annotated[str, Field(pattern='^[a-f0-9]{64}$')] | None = None
    redacted: bool | None = None
    extraction: Literal['disabled'] | None = None
    erased: bool | None = None
    event_id: UUID
    item_id: UUID
    version: int
    status: Literal['accepted', 'duplicate', 'superseded']
    jobs: Annotated[list[str], Field(max_length=20)]

class DocumentValidation(Model):
    status: Literal['validated']
    evidence: Annotated[list[Annotated[str, Field(max_length=4000)]], Field(max_length=20)]
    validated_by: Annotated[str, Field(max_length=200)]

class Document(Model):
    document_id: UUID
    version: Annotated[int, Field(ge=1)]
    title: Annotated[str, Field(max_length=500)]
    content: Annotated[str, Field(max_length=200000)]
    category: Annotated[str, Field(max_length=200)] | None = None
    tags: Annotated[list[Annotated[str, Field(max_length=300)]], Field(max_length=64)] | None = None
    source: Source
    validation: DocumentValidation

class Search(Model):
    match_mode: Literal['all','any'] = 'all'
    exclude_categories: Annotated[list[Annotated[str, Field(max_length=200)]], Field(max_length=100)] = []
    semantic: bool = True
    semantic_budget_ms: Annotated[int, Field(strict=True, ge=1, le=600000, description='Optional: milliseconds the semantic layer may take, never more than the configured embeddings query deadline; when it runs out the lexical answer is returned with degraded timeout')] | None = None
    project_ids: Annotated[list[Annotated[str, Field(pattern='^[a-z0-9][a-z0-9_-]{0,63}$')]], Field(max_length=20, min_length=1)]
    q: Annotated[str, Field(max_length=4000)]
    layers: Annotated[list[Literal['episodic', 'documental', 'temporal']], Field(max_length=3)] | None = None
    limit: Annotated[int, Field(ge=1, le=100)] = 20
    categories: Annotated[list[Annotated[str, Field(max_length=200)]], Field(max_length=100)] | None = None
    tags: Annotated[list[Annotated[str, Field(max_length=300)]], Field(max_length=64)] | None = None
    abstain: bool | None = Field(None, description='Optional: answer `abstained: true` with no items when the best semantic similarity is below the threshold of the embeddings model and no lexical layer returned anything; unset follows the server setting MEMORY_ABSTAIN_DEFAULT (off by default)')
    include_archived: bool = Field(False, description='Also the archived memories, each one with `archived: true`. `POST /v1/graph` ignores it: the Map never draws them')
    occurred_from: AwareDatetime | None = Field(None, description='Only the memories dated at this moment or later. The documents have no date: with a date they are not searched, and their layer says `no_dates`. `POST /v1/graph` ignores it')
    occurred_to: AwareDatetime | None = Field(None, description='Only the memories dated at this moment or before. `POST /v1/graph` ignores it')
    highlight: bool = Field(False, description='Each hit also says its date (`occurred_at`) and brings the part of its text that matched (`highlight`). `POST /v1/graph` ignores it')

    @model_validator(mode='after')
    def _in_order(self):
        for moment in (self.occurred_from, self.occurred_to):
            try:
                moment and moment.astimezone(timezone.utc)
            except OverflowError:
                raise ValueError('That date does not exist in UTC') from None
        if self.occurred_from and self.occurred_to and self.occurred_from > self.occurred_to:
            raise ValueError('occurred_from is later than occurred_to')
        return self

    @property
    def between(self):
        return (self.occurred_from, self.occurred_to) if self.occurred_from or self.occurred_to else None

class Piece(Model):
    text: str
    match: bool | None = Field(None, description='true in the pieces to mark; absent in the others')

class Highlight(Model):
    """The title and the part of the text that matched, in pieces: together they are the text as it is stored. It is plain text, never HTML."""
    title: list[Piece]
    text: Annotated[list[Piece], Field(description='About 300 characters around the match. Without a marked piece, what matched is not in the title nor in the text: the hit was found by its meaning, by a title that looks like the query, or by another field')]
    before: bool = Field(description='There is more text before')
    after: bool = Field(description='There is more text after')

class MatchedChunk(Model):
    """The fragment that answered a semantic hit. Offsets are Unicode code points (not bytes or UTF-16 units) into title + newline + content."""
    ordinal: Annotated[int, Field(ge=0, description='Position of the fragment among those of the resource, from 0')]
    char_start: Annotated[int, Field(ge=0, description='First code point of the fragment (Unicode code points of title + newline + content)')]
    char_end: Annotated[int, Field(ge=1, description='Code point after the last one of the fragment (end-exclusive)')]

class Hit(Model):
    index_status: Literal['pending', 'ready'] | None = None
    ref: str
    layer: Literal['episodic', 'documental', 'temporal']
    project_id: Annotated[str, Field(pattern='^[a-z0-9][a-z0-9_-]{0,63}$')]
    item_id: str
    title: str
    excerpt: str
    source: Source | None = None
    validation_status: Literal['observed', 'unverified', 'validated', 'unknown']
    version: Annotated[int, Field(ge=1)]
    category: str | None = None
    tags: Annotated[list[str], Field(max_length=64)] | None = None
    superseded: bool | None = None
    lexical_match: Literal['trigram'] | None = None  # present only on hits added by the trigram fallback (approximate title match)
    archived: bool | None = Field(None, description='true when the memory is archived; only in the answer to a request with `include_archived`')
    occurred_at: AwareDatetime | None = Field(None, description='The date of the memory; only with `highlight`, and never in a document')
    highlight: Highlight | None = Field(None, description='Only in the answer to a request with `highlight`')
    matched_chunk: MatchedChunk | None = Field(None, description='Fragment that answered this semantic hit, present only when it is not the whole text; offsets are Unicode code points of title + newline + content')  # present only on semantic hits answered by a fragment that is not the whole text; offsets in Unicode code points of title+newline+content

class Degraded(Model):
    """Present when only the semantic layer fell short of what was asked: the lexical answer is complete and valid, but it is not the hybrid one."""
    layer: Literal['semantic']
    reason: Literal['timeout', 'provider_error', 'store_error', 'no_vectors', 'embeddings_disabled'] = Field(description='timeout: the embeddings query deadline (or the request semantic_budget_ms) ran out; provider_error: the embeddings provider failed; store_error: the database failed while searching vectors (both with status unavailable, partial true); no_vectors: nothing is embedded for these projects; embeddings_disabled: the server runs without embeddings (status off)')

class Confidence(Model):
    """How good the best semantic match of a search was (T-10, CA-07). Only a complete semantic answer has one; with abstention off (the default) it is the way to judge the answer."""
    score: float = Field(description='Best cosine similarity of the semantic layer, four decimals')
    model: str = Field(description='Embeddings model that scored it')
    threshold: float | None = Field(None, description='Optional: the abstention threshold of that model; absent when the model has none')
    low: bool | None = Field(None, description='Optional: true when the score is below the threshold (the answer `abstain: true` gives is `abstained`); absent without a threshold')

class SearchResult(Model):
    items: Annotated[list[Hit], Field(max_length=100)]
    backends: dict[str, Any]
    partial: bool
    degraded: Degraded | None = Field(None, description='Optional: present only when the semantic layer alone fell short; `partial` keeps its meaning')
    abstained: bool | None = Field(None, description='Optional: present only when abstention is active; true means nothing relevant was found and `items` is empty')
    abstention: Literal['uncalibrated'] | None = Field(None, description='Optional: `uncalibrated` when abstention was asked for but the embeddings model has no threshold, so the answer is the normal one')
    confidence: Confidence | None = Field(None, description='Optional: how good the best semantic match was; present only when the semantic layer answered completely (`context` carries the same field)')

class Details(Model):
    refs: Annotated[list[Annotated[str, Field(max_length=4000)]], Field(max_length=20, min_length=1)]
    max_chars: Annotated[int, Field(ge=100, le=32000)] = 16000

ContextTokens = Annotated[int, Field(strict=True, ge=800, le=8000, description='Optional: tokens the whole answer may take. The answer is then an index of recent, validated and relevant memories, one line each, with `items` empty and the real sharing out in `budget`')]

class Context(Model):
    match_mode: Literal['all','any'] = 'all'
    exclude_categories: Annotated[list[Annotated[str, Field(max_length=200)]], Field(max_length=100)] = []
    semantic: bool = True
    semantic_budget_ms: Annotated[int, Field(strict=True, ge=1, le=600000, description='Optional: milliseconds the semantic layer may take, never more than the configured embeddings query deadline; when it runs out the lexical answer is returned with degraded timeout')] | None = None
    project_ids: Annotated[list[Annotated[str, Field(pattern='^[a-z0-9][a-z0-9_-]{0,63}$')]], Field(max_length=20, min_length=1)]
    q: Annotated[str, Field(max_length=4000)]
    layers: Annotated[list[Literal['episodic', 'documental', 'temporal']], Field(max_length=3)] | None = None
    limit: Annotated[int, Field(ge=1, le=100)] = 20
    max_chars: Annotated[int, Field(ge=100, le=32000)] = 16000
    max_tokens: ContextTokens | None = None
    include_archived: bool = Field(False, description='Also the archived memories')
    categories: Annotated[list[Annotated[str, Field(max_length=200)]], Field(max_length=100)] | None = None
    tags: Annotated[list[Annotated[str, Field(max_length=300)]], Field(max_length=64)] | None = None

class Timeline(Model):
    project_ids: Annotated[list[Annotated[str, Field(pattern='^[a-z0-9][a-z0-9_-]{0,63}$')]], Field(min_length=1, max_length=20)]
    anchor_ref: Annotated[str, Field(max_length=4000)] | None = None
    before: AwareDatetime | None = None
    after: AwareDatetime | None = None
    limit: Annotated[int, Field(ge=1, le=100)] = 20

# ---- the portal reads of DC-11 (T-84): `routes_overview.py` ----
COUNT = Annotated[int, Field(ge=0)]

class OverviewJobs(Model):
    """`counts`: jobs per state, as `GET /v1/jobs?state=` lists them. A state in `capped` has that many jobs or more: the count stops there."""
    counts: dict[str, COUNT]
    capped: list[str]
    oldest_pending_at: AwareDatetime | None = None

class OverviewMemories(Model):
    """Live memories per validation status, as `GET /v1/notes?validation_status=` lists them, and those among them that are rules (`GET /v1/rules`).
    `truncated`: the project has more, and only its newest memories were counted."""
    counts: dict[str, COUNT]
    rules: dict[str, COUNT]
    truncated: bool

class OverviewWorkItem(Model):
    scope: Literal['team', 'own']
    list: str
    task: Annotated[str | None, Field(description='Absent when it is the list itself that is in progress or needs an answer.')] = None
    needs_input: bool
    updated_at: AwareDatetime

class OverviewOwnWork(Model):
    needs_input: COUNT
    doing: COUNT

class OverviewWork(Model):
    """Open work of the team and of the caller: how many lists and tasks need an answer (`needs_input`) and are in progress (`doing`), and the first of them, what needs an answer first.
    `own`: how many of them are of the caller, in private lists. `truncated`: the project has more lists, and only the newest were read."""
    needs_input: COUNT
    doing: COUNT
    own: OverviewOwnWork
    items: list[OverviewWorkItem]
    truncated: bool

class OverviewAgent(Model):
    agent_id: str
    events: COUNT
    sessions: COUNT
    last_at: AwareDatetime
    by_type: dict[str, COUNT]

class OverviewActivity(Model):
    """The events received since `since`, by agent, as `GET /v1/activity-log?order=recent&since=` lists them. `truncated`: there are more, and only the newest were counted."""
    agents: list[OverviewAgent]
    truncated: bool

class OverviewProject(Model):
    project_id: str
    title: str
    capture_mode: Literal['off', 'summary', 'full']
    temporal_projection: bool
    jobs: OverviewJobs
    memories: OverviewMemories
    work: OverviewWork
    activity: OverviewActivity

class Attention(Model):
    """Something the caller can act on. `jobs_failed`: `count` failed jobs that trying again may fix, as `GET /v1/jobs?retryable=true` lists them (`retry`, or `review` without `write`); `capture_off` and `facts_off`: the project does not capture, or stores the facts of
    `count` memories without drawing them (only for who can `enable` it); `token_expiring` (less than 7 days: `rotate`, or `review` for who may not) and `token_unused` (45 days: `revoke`): a credential of `GET /v1/keys`."""
    kind: Annotated[Literal['jobs_failed', 'token_expiring', 'capture_off', 'facts_off', 'token_unused'], Field(json_schema_extra=OPEN)]
    action: Annotated[Literal['retry', 'review', 'rotate', 'revoke', 'enable'], Field(json_schema_extra=OPEN)]
    project_id: str | None = None
    count: COUNT | None = None
    capped: Annotated[bool | None, Field(description='Only when true: there are `count` or more, the count stopped there.')] = None
    credential_id: str | None = None
    name: str | None = None
    expires_at: AwareDatetime | None = None
    last_used_at: AwareDatetime | None = None

class Overview(Model):
    """`GET /v1/overview` (A1 and A4). `attention` holds up to 20 of each kind; `attention_more` says how many more there are."""
    since: AwareDatetime
    generated_at: AwareDatetime
    projects: list[OverviewProject]
    projects_truncated: bool
    attention: list[Attention]
    attention_more: dict[str, COUNT]

class SessionMemory(Model):
    item_id: str
    version: int
    title: str
    event_type: str
    category: str | None = None
    validation_status: str
    occurred_at: AwareDatetime
    ref: str

class SessionMemories(Model):
    total: COUNT
    items: list[SessionMemory]

class SessionTool(Model):
    tool: str
    uses: COUNT
    failures: COUNT

class SessionTouched(Model):
    """An initiative, task or artifact that the tags of the memories name (`iniciativa:`, `tarea:`, `artefacto:`)."""
    kind: Annotated[Literal['initiative', 'task', 'artifact'], Field(json_schema_extra=OPEN)]
    name: str
    memories: COUNT

class SessionDocument(Model):
    document_id: str
    version: int
    title: str
    ref: str
    memories: COUNT

class SessionSummary(Model):
    """`GET /v1/sessions/{id}/summary` (A5). `technical_events`: automatic captures without knowledge, counted and not listed. `truncated`: the session has more memories (only the
    newest were read), or more of `touched` or `documents` than the ones listed, the ones of most memories first."""
    project_id: str
    session_id: str
    agent_id: str
    started_at: AwareDatetime
    ended_at: AwareDatetime | None = None
    memories: SessionMemories
    technical_events: COUNT
    tools: list[SessionTool]
    touched: list[SessionTouched]
    documents: list[SessionDocument]
    truncated: bool

class NoteVersion(Model):
    version: int
    current: bool
    event_type: str
    agent_id: str
    session_id: str
    occurred_at: AwareDatetime
    title: str
    content: str
    category: str | None = None
    tags: list[str]
    validation_status: str
    canonical_hash: str
    restored_from: int | None = Field(None, description='This version was recovered from the trash: it copies the version of this number')

class ChainedNote(Model):
    """A memory this one replaced (`older`) or that replaced it (`newer`), `distance` steps away."""
    item_id: str
    version: int
    title: str
    event_type: str
    agent_id: str
    occurred_at: AwareDatetime
    validation_status: str
    relation: Literal['newer', 'older']
    distance: Annotated[int, Field(ge=1)]
    ref: str

class DerivedNotes(Model):
    """The live memories extracted from one, without the ones another replaced. A new version keeps them if the only changes are its validation, its category, and more evidence or tags; any other change,
    or its removal, withdraws them."""
    total: COUNT
    validated: COUNT

class NoteVersions(Model):
    """`GET /v1/notes/{id}/versions` (A6). With `has_more`, ask again with `before` = the last `version` received."""
    project_id: str
    item_id: str
    superseded_by: str | None = None
    archived: bool = Field(False, description='The memory is archived: no search, list or context shows it')
    versions: list[NoteVersion]
    has_more: bool
    chain: list[ChainedNote]
    derived: DerivedNotes

class QueueDepth(Model):
    state: str
    destination: str
    count: COUNT

class QueueFailure(Model):
    destination: str
    error_code: str | None = None
    count: COUNT

class QueueWorker(Model):
    """A worker that holds jobs: how many it runs and until when its latest lease lasts."""
    worker_id: str | None = None
    running: COUNT
    lease_until: AwareDatetime | None = None
    lease_expired: bool

class ScheduledCheck(Model):
    """How the last scheduled copy, or the last round-trip probe, ended. `not_scheduled`: this installation does not repeat it, which is not a failure. `late`: another one should have ended."""
    state: Annotated[Literal['not_scheduled', 'waiting', 'ok', 'failed', 'late', 'unknown'], Field(json_schema_extra=OPEN)]
    code: str | None = None
    interval_seconds: float | None = None
    last_run_at: AwareDatetime | None = None
    last_success_at: AwareDatetime | None = None

class ScheduledChecks(Model):
    backup: ScheduledCheck
    probe: ScheduledCheck

class QueueHealth(Model):
    """`GET /v1/queue` (A9), for the global administrator. `workers` only knows the ones that hold a job: `idle_workers_visible` is false because an idle worker leaves no trace in the database."""
    generated_at: AwareDatetime
    depth: list[QueueDepth]
    oldest_pending_at: AwareDatetime | None = None
    failed: list[QueueFailure]
    workers: list[QueueWorker]
    idle_workers_visible: bool
    checks: ScheduledChecks | None = None

class GenerationInput(Model):
    """`POST /v1/generation/requests` (CA-76). Without a field for a key on purpose: the job `reconfigure` asks for it in the terminal. `endpoint` only counts for `local`."""
    provider: Literal['off', 'local', 'openai', 'anthropic', 'opencode']
    model: Annotated[str, Field(max_length=160)] = ''
    endpoint: Annotated[str, Field(max_length=500)] = ''
    extraction: bool = False
    answers: bool = False

class GenerationRequest(Model):
    """A change that waits for the job. `requested_by` is null when the console asked for it."""
    id: str
    provider: Annotated[Literal['off', 'local', 'openai', 'anthropic', 'opencode'], Field(json_schema_extra=OPEN)]
    model: str | None = None
    endpoint: str | None = None
    extraction: bool
    answers: bool
    requested_by: str | None = None
    requested_at: AwareDatetime

class Generation(Model):
    """`GET /v1/generation` (CA-76), for the global administrator. `managed`: `package` (the job of `command` applies a change) or `environment` (read only: the provider and the key are not known
    here). `key_configured` says only whether there is a key. `applied` is false while this process still runs with the settings from before the last change: it restarts by itself."""
    managed: Annotated[Literal['package', 'environment'], Field(json_schema_extra=OPEN)]
    provider: Annotated[Literal['off', 'local', 'openai', 'anthropic', 'opencode'], Field(json_schema_extra=OPEN)] | None = None
    model: str | None = None
    endpoint: str | None = None
    extraction: bool
    answers: bool
    key_configured: bool | None = None
    applied: bool
    pending: GenerationRequest | None = None
    command: str | None = None


class TrashItem(Model):
    """A withdrawn memory. `title` and `validation_status` are the ones of the version that would come back; the text is not sent."""
    item_id: str
    version: int = Field(description='The version of the withdrawal: what a recovery sends back')
    title: str
    validation_status: str
    withdrawn_at: AwareDatetime = Field(description='The date that whoever withdrew it declared')
    extracted_from: str | None = Field(description='The memory this one was extracted from')
    source: Literal['live', 'gone'] | None = Field(description='Of an extracted memory: whether its source is there, neither withdrawn nor replaced')
    extracted: Literal['returns', 'stays_out'] | None = Field(description='What was extracted from it: `returns` with it, or `stays_out` and can be asked again. The list does not run the secret filter: '
                                                                         '`returns` may end in `stays_out`')


class TrashPage(Model):
    """`GET /v1/projects/{id}/trash`: the newest withdrawal first. With `has_more`, ask again with `cursor` = `next_cursor`."""
    items: list[TrashItem]
    next_cursor: str | None = None
    has_more: bool


class JobsRetry(Model):
    """`failed`: the ones that `GET /v1/jobs?retryable=true` lists. `unknown`: the ones without a confirmed result; Kairos checks whether the content arrived before it sends it again."""
    project_id: Annotated[str, Field(max_length=200)]
    state: Literal['failed', 'unknown'] = 'failed'
    limit: Annotated[int, Field(strict=True, ge=1, le=50)] = 50
    cursor: Annotated[str, Field(max_length=1000, description='`next_cursor` of the answer before, with the same project and state.')] | None = None

class JobsRetried(Model):
    """`skipped`: somebody else was changing them, or they were no longer in that state. They are not in the next page."""
    retried: int
    skipped: int
    has_more: bool
    next_cursor: str | None

class TrashRestore(Model):
    version: Annotated[int, Field(ge=1, le=2_147_483_646, strict=True, description='The version of the withdrawal, as the list gives it')]
    extract: bool = Field(False, description='Ask to extract again when what was extracted from it does not come back')


class TrashRestored(Model):
    """The new version. The same request again gets the same answer and writes nothing."""
    item_id: str
    version: int
    event_id: str
    extracted: Literal['restored', 'requested', 'disabled', 'stays_out'] | None = None
    archived: bool = Field(description='It was archived and stays so: no search shows it')
