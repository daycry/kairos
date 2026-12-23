"""Store mixin: migration, actors, projects, policy, users and keys."""
import secrets
from contextlib import nullcontext
from pathlib import Path

from psycopg import errors as pg_errors

from .config import DEFAULT_PROJECTS_PER_USER, migration_maintenance_work_mem
from .auth import KEY_EXPIRY_MAX, SCOPES, token_hash
from .passwords import check_length, hash_password
from .privacy import has_sensitive
from .errors import Conflict, Forbidden, MemoryError, NotFound, Unauthorized
from .auth_scope import _cached, _identity, invalidate_auth
from .store_common import as_dict, canonical, new_id, clean
from .store_graph import STRUCTURAL_PREDICATES_VERSION

# The closed vocabulary of the instance actions `capabilities` publishes (T-72, design.md O2). Each one names the routes it opens (the table of
# `tests/test_capabilities.py`): `users.list` GET /v1/users; `users.manage` disable/enable, grants and the sessions of another user; `projects.create`
# POST /v1/projects (any session, T-14; never a key); `account.sessions` the sessions of the caller. Per project, `delegate` adds the
# permissions the credential may hand on to a new user and `delegate_keys` those it may hand on to a new key (`_delegate`); `projects.<id>` (T-17) the permissions of THIS credential there and,
# for a session, the levels it may share and whether it may offer ownership. Sessions also get
# account.password while POST /v1/auth/password is available (until T-43 in H2).
GLOBAL_ADMIN_ACTIONS = ('users.list', 'users.manage')
SESSION_ACTIONS = ('account.password', 'account.sessions')
CHECKED_PERMISSIONS = ('publish', 'read', 'validate', 'write')  # what `projects.<id>.permissions` may hold: the ones a client decides a control with (`admin` is what `_delegate` already shows)
OWNED_PROJECTS = 'SELECT count(*) AS n FROM memory.projects WHERE owner_actor_id=%s AND NOT personal'  # what the quota counts (`create_project`, `transfer_project`, `project_quota`)
PROJECT_PERMISSIONS = ('admin', 'publish', 'read', 'validate', 'write')  # what the creator of a project, and its new owner on a transfer (`admin` alone), receive
# The levels of sharing a project (T-16, DC-04): what each hands to the member. None includes `admin`, so sharing never makes an administrator. `_delegate` is asked for these permissions, so
# nobody hands on more than it has; `capabilities.projects.<id>.share` publishes the levels it admits.
SHARE_LEVELS = {'read': ('read',), 'write': ('publish', 'validate', 'write'), 'read_write': ('publish', 'read', 'validate', 'write')}


def _require_public_metadata(*values):
    try:
        sensitive = has_sensitive(values)
    except MemoryError:
        sensitive = True
    if sensitive:
        raise MemoryError('invalid_request', 'Request does not match the API contract', 422)


def _load_active(c, actor):
    if not actor or not actor.get('id'):
        raise Unauthorized()
    row = c.execute('SELECT * FROM memory.actors WHERE id=%s AND NOT disabled', (actor['id'],)).fetchone()
    if not row:
        raise Unauthorized()
    kind = actor.get('credential_type')
    if kind == 'bearer':
        key = c.execute('SELECT * FROM memory.api_keys WHERE id=%s AND actor_id=%s AND revoked_at IS NULL AND (expires_at IS NULL OR expires_at>clock_timestamp())', (actor.get('key_id'), actor['id'])).fetchone()
        if not key:
            raise Unauthorized()
        return row, key
    if kind == 'session':
        if not c.execute('SELECT 1 FROM memory.web_sessions WHERE id=%s AND actor_id=%s AND revoked_at IS NULL AND expires_at>clock_timestamp()', (actor.get('session_id'), actor['id'])).fetchone():
            raise Unauthorized()
    elif kind != 'bootstrap':
        raise Unauthorized()
    return row, None


def audit_issuance_credential(audit, c, actor, action, resource_id):
    kind = actor['credential_type']
    if kind in ('bearer', 'session'):
        credential_id = actor['key_id'] if kind == 'bearer' else actor['session_id']
        audit(c, actor, 'access.credential', resource_id=canonical({
            'action': action, 'resource_id': resource_id, 'credential_type': kind, 'credential_id': credential_id,
        }))


def key_alerts(store, actor, key_ids):
    """`(rotated, rotatable)` among these keys, that `list_keys` already showed to the caller (A4). `rotated`: they have a successor (`rotate_key`), so the end of their grace is not an expiry anyone
    has to act on. `rotatable`: the caller may rotate them, by the rule of `rotate_key` (the owner or the global administrator, with a credential that may issue the key)."""
    with store.transaction() as c:
        store._visible_projects(c, actor)  # leaves in the cache of the transaction what `_delegate` would read project by project
        keys = c.execute('SELECT id,actor_id,project_ids,scopes,COALESCE(quota_root_id,id) AS family,replaced_by FROM memory.api_keys WHERE id=ANY(%s)', (list(key_ids),)).fetchall()
        rotatable = set()
        for key in keys:
            try:
                if key['actor_id'] != actor['id']:
                    store._global_admin(c, actor)
                store._delegate(c, actor, key['project_ids'], key['scopes'], family=key['family'])
            except (Forbidden, NotFound):
                continue
            rotatable.add(key['id'])
    return {key['id'] for key in keys if key['replaced_by']}, rotatable


class AuthMixin:
    def migrate(self):
        with self.transaction() as c:
            c.execute('SELECT pg_advisory_xact_lock(688090884123)')
            # HNSW builds need memory; parallel builds need /dev/shm (64 MB in a default container), so build serially.
            c.execute("SELECT set_config('maintenance_work_mem',%s,true), set_config('max_parallel_maintenance_workers','0',true)",(migration_maintenance_work_mem(),))
            c.execute(Path(__file__).with_name('schema.sql').read_text(encoding='utf-8'))
            from .store_vectors import migrate_vector_indexes
            migrate_vector_indexes(c)
            from .agent_store import migrate_agent_schema
            migrate_agent_schema(c)
            from .extended_store import migrate_extended_schema
            migrate_extended_schema(c)
            from .corpus_answers import migrate_corpus_answers
            migrate_corpus_answers(c)

    def bootstrap_user(self, username, password):
        hashed = hash_password(password)
        with self.transaction() as c:
            c.execute('SELECT pg_advisory_xact_lock(688090884124)')
            if c.execute('SELECT 1 FROM memory.actors LIMIT 1').fetchone():
                raise Conflict('Bootstrap has already been completed')
            row = c.execute('INSERT INTO memory.actors(id,username,password_hash,is_admin) VALUES(%s,%s,%s,true) RETURNING id,username,is_admin', (new_id(), username, hashed)).fetchone()
            invalidate_auth(c)
        return dict(row, scopes=sorted(SCOPES), project_ids=[], credential_type='bootstrap')

    def _active(self, c, actor):
        if not actor or not actor.get('id'):
            raise Unauthorized()
        return _cached(c, ('active',) + _identity(actor), lambda: _load_active(c, actor))

    def _global_admin(self, c, actor):
        row, key = self._active(c, actor)
        if not row['is_admin'] or key:
            raise Forbidden()

    def _require(self, c, actor, project_id, permission):
        row, key = self._active(c, actor)
        if key and project_id not in key['project_ids']:
            raise NotFound()
        if row['is_admin'] and not key:
            if not _cached(c, ('exists', project_id), lambda: c.execute('SELECT 1 FROM memory.projects WHERE id=%s', (project_id,)).fetchone() is not None):
                raise NotFound()
            return
        grants = set(_cached(c, ('grants', actor['id'], project_id), lambda: frozenset(r['permission'] for r in c.execute('SELECT permission FROM memory.project_grants WHERE actor_id=%s AND project_id=%s', (actor['id'], project_id)).fetchall())))
        # A key issued by the bootstrap actor is bounded by its explicit scope/project list.
        if row['is_admin'] and key:
            grants = set(SCOPES)
        if not grants:
            raise NotFound()
        allowed = grants if not key else grants.intersection(key['scopes'])
        if permission not in allowed and 'admin' not in allowed:
            raise Forbidden()

    def _describe(self, c, row, credential_type, credential_id=None):
        """The actor of a credential just proven (`Auth` calls it after finding the token): its permissions and projects."""
        grants = c.execute('SELECT project_id,permission FROM memory.project_grants WHERE actor_id=%s', (row['id'],)).fetchall()
        actor = {'id': row['id'], 'username': row['username'], 'is_admin': row['is_admin'], 'credential_type': credential_type,
                 'scopes': sorted(SCOPES if row['is_admin'] else {g['permission'] for g in grants}),
                 'project_ids': sorted({g['project_id'] for g in grants}), 'grants': grants}
        if credential_type == 'bearer':
            key = c.execute('SELECT key.*, root.write_quota_day AS quota_day, root.write_quota_used AS quota_used FROM memory.api_keys key '
                            'JOIN memory.api_keys root ON root.id=COALESCE(key.quota_root_id,key.id) WHERE key.id=%s', (credential_id,)).fetchone()
            actor.update(is_admin=False, key_id=credential_id, scopes=key['scopes'], project_ids=key['project_ids'],
                         key={'id': key['id'], 'name': key['name'], 'prefix': key['prefix'], 'expires_at': key['expires_at'].isoformat() if key['expires_at'] else None,
                                'project_ids': sorted(key['project_ids']), 'scopes': sorted(key['scopes'])},  # T-11: the reach of the key itself (never the grants of its owner)
                         # for the limits of the request only (`limits.Limits.admit`), never published: the count of its daily quota and its own limits (T-56, T-57)
                         key_quota={'root': key['quota_root_id'] or credential_id, 'day': key['quota_day'], 'used': key['quota_used']}, key_limits=key['limits'])
        else:
            actor['session_id'] = credential_id
        actor['permissions'] = actor['scopes']
        return actor

    def _visible_projects(self, c, actor):
        """The project rows the caller sees (before the page limit): all of them for an administrator without key, the key's for an administrator's key, else the granted ones."""
        row, key = self._active(c, actor)
        if row['is_admin'] and not key:
            rows = c.execute('SELECT * FROM memory.projects ORDER BY id').fetchall()
            for project in rows:
                _cached(c, ('exists', project['id']), lambda: True)
            return rows
        if row['is_admin']:
            rows = c.execute('SELECT * FROM memory.projects WHERE id=ANY(%s) ORDER BY id', (key['project_ids'],)).fetchall()
        else:
            rows = c.execute('SELECT DISTINCT p.* FROM memory.projects p JOIN memory.project_grants g ON g.project_id=p.id WHERE g.actor_id=%s ORDER BY p.id', (actor['id'],)).fetchall()
            rows = [r for r in rows if r['id'] in key['project_ids']] if key else rows
        # What `_require` would read project by project, in one statement: whoever walks these projects asks the resolver without a query for each (T-84).
        grants = {}
        for grant in c.execute('SELECT project_id,permission FROM memory.project_grants WHERE actor_id=%s', (actor['id'],)):
            grants.setdefault(grant['project_id'], set()).add(grant['permission'])
        for project in rows:
            _cached(c, ('grants', actor['id'], project['id']), lambda: frozenset(grants.get(project['id'], ())))
        return rows

    def _admin_somewhere(self, c, actor):
        """Resolve key inventory access. Sessions may always inspect their own inventory."""
        row, key = self._active(c, actor)
        if key and 'admin' not in key['scopes']:
            raise Forbidden()
        if not row['is_admin'] and actor.get('credential_type') != 'session' and not c.execute("SELECT 1 FROM memory.project_grants WHERE actor_id=%s AND permission='admin' LIMIT 1", (actor['id'],)).fetchone():
            raise Forbidden()
        return key, bool(row['is_admin']) and not key

    @staticmethod
    def _has_owner_room(quota, owner, receiver):
        return not quota or owner == receiver or quota['used'] < quota['limit']

    @staticmethod
    def _offer_info(project):
        return {'to': project['offer_to'], 'by': project['offer_by'], 'at': project['offer_at'].isoformat()}

    def _received_offers(self, c, actor, project_id=None):
        """Check both accounts and the sender's current authority, independent of the issuing session."""
        rows = c.execute("""SELECT p.id,p.owner_actor_id,p.offer_to,p.offer_by,p.offer_at,
                 NOT p.personal AND NOT r.disabled AND p.owner_actor_id IS DISTINCT FROM p.offer_to
                 AND NOT a.disabled AND (a.is_admin OR
                    (p.owner_actor_id=p.offer_by AND EXISTS (
                        SELECT 1 FROM memory.project_grants g WHERE g.actor_id=p.offer_by
                        AND g.project_id=p.id AND g.permission='admin'))) AS valid
                 FROM memory.projects p JOIN memory.actors a ON a.id=p.offer_by
                 JOIN memory.actors r ON r.id=p.offer_to WHERE p.offer_to=%s
                 AND (%s::text IS NULL OR p.id=%s)""", (actor['id'], project_id, project_id))
        return rows.fetchall() if project_id is None else rows.fetchone()

    def _capabilities(self, c, actor):
        """What the credential may do, asked to the resolver itself (no SQL of its own: it cannot drift from what the routes check). The instance actions:
        those of the global administrator when `_global_admin` admits it (a session, never a key), and the account ones for a session (the check of
        `change_password` and of the session routes). Per visible project, each permission that `_delegate` admits alone (`admin` there and the
        permission, bounded by the projects and permissions of a key): `delegate_keys` for a new key (`create_key`), and `delegate` for a new user
        (`create_user`), the same map except for a key with an expiry, which `create_user` refuses whatever it delegates (fix1 of the review of phase 13,
        D1). A capability published here opens nothing: each route still asks the resolver.

        T-17 (CA-15, DC-04): `projects.<id>` per visible project, from the same questions: `permissions`, each of `CHECKED_PERMISSIONS` that `_require` admits for THIS credential (a key is bounded by its own
        scopes, never by the grants of its owner); `share`, the levels `_share_authorize` admits (the check of the routes of the members: a session, `admin` and every permission of the level) and `owner`,
        true when `_transfer_authorize` admits (the check of `PUT .../owner`: the owner or the global administrator) and the project is not personal (a 409 otherwise); `project_quota`, from
        `_project_quota` (the rule of `create_project`). The calculation has no SQL here: what is published cannot drift from what the routes check."""
        _, key = self._active(c, actor)
        actions = set()
        try:
            self._global_admin(c, actor)
        except Forbidden:
            pass
        else:
            actions.update(GLOBAL_ADMIN_ACTIONS)
        if actor.get('credential_type') == 'session':
            actions.update(SESSION_ACTIONS)
        if not key and actor.get('credential_type') in ('session', 'bootstrap'):
            actions.add('projects.create')  # the check of `create_project`: any session or the bootstrap, never a key
        delegate, shown, projection = {}, {}, {}
        for project in self._visible_projects(c, actor):
            entry = {'permissions': []}
            for permission in CHECKED_PERMISSIONS:
                try:
                    self._require(c, actor, project['id'], permission)
                except (Forbidden, NotFound):
                    continue
                entry['permissions'].append(permission)
            levels = [level for level in sorted(SHARE_LEVELS) if self._may_share(c, actor, project['id'], level)]
            if levels:
                entry['share'] = levels
            if not project['personal'] and self._may_transfer(c, actor, project['id']):
                entry['owner'] = True
                if project.get('offer_to') and project['offer_to'] != actor['id']:
                    entry['owner_offer'] = self._offer_info(project)
            if entry['permissions']:
                shown[project['id']] = entry
                projection[project['id']] = {'temporal_projection': bool(project['policy'].get('temporal_projection'))}
            allowed = []
            for scope in sorted(SCOPES):
                try:
                    self._delegate(c, actor, [project['id']], [scope])
                except (Forbidden, NotFound):
                    continue
                allowed.append(scope)
            if allowed:
                delegate[project['id']] = allowed
        try:
            self._issue_users(c, actor)  # the rule of `create_user` (`may_create`), asked to the same function
        except Forbidden:
            users = {}
        else:
            users = delegate
        quota = self._project_quota(c, actor)
        if not key and actor.get('credential_type') == 'session':
            for offer in self._received_offers(c, actor):
                if not offer['valid']:
                    continue
                entry = shown.setdefault(offer['id'], {'permissions': []})
                entry['owner_offer'] = self._offer_info(offer)
                if self._has_owner_room(quota, offer['owner_actor_id'], actor['id']):
                    entry['can_accept_owner_offer'] = True
        found = {'actions': sorted(actions), 'delegate': users, 'delegate_keys': delegate, 'projects': shown,
                 # T-86 (CA-71): whether the facts a client sends are drawn, in the projects where this credential may do something, and whether the server extracts them itself
                 'features': {'version': 1, 'server_extraction': bool(getattr(self, 'extraction_enabled', False)), 'fact_predicates': STRUCTURAL_PREDICATES_VERSION, 'projects': projection}}
        if quota:
            found['project_quota'] = quota
        return found

    def capabilities(self, actor):
        """`GET /v1/auth/me` (T-72): the capabilities of the caller, in a transaction of its own."""
        with self.transaction() as c:
            self._active(c, actor)
            return self._capabilities(c, actor)

    def require_permission(self, actor, project_id, permission):
        with self.transaction() as c:
            self._require(c, actor, project_id, permission)

    def _audit(self, c, actor, action, project_id=None, resource_id=None):
        c.execute('INSERT INTO memory.audit_events(actor_id,action,project_id,resource_id) VALUES(%s,%s,%s,%s)', (actor['id'], action, project_id, resource_id))

    def list_projects(self, actor):
        with self.transaction() as c:
            rows = self._visible_projects(c, actor)[:100]
            metadata = c.execute("""SELECT p.id,
                (SELECT count(*) FROM memory.memory_items i WHERE i.project_id=p.id AND NOT i.deleted AND i.superseded_by IS NULL) AS notes,
                (SELECT count(*) FROM memory.documents d WHERE d.project_id=p.id AND NOT d.deleted) AS documents,
                (SELECT count(*) FROM memory.sessions s WHERE s.project_id=p.id) AS sessions,
                (SELECT count(*) FROM memory.jobs j WHERE j.project_id=p.id) AS jobs,
                ARRAY(SELECT category FROM (
                    SELECT i.payload->>'category' AS category FROM memory.memory_items i WHERE i.project_id=p.id AND NOT i.deleted AND i.superseded_by IS NULL
                    UNION SELECT d.body->>'category' AS category FROM memory.documents d WHERE d.project_id=p.id AND NOT d.deleted
                ) categories WHERE category IS NOT NULL AND category<>'' ORDER BY category LIMIT 100) AS categories
                FROM memory.projects p WHERE p.id=ANY(%s)""",([r['id'] for r in rows],)).fetchall()
            indexed = {m['id']:m for m in metadata}
        return [dict(id=r['id'],title=r['title'],categories=indexed[r['id']]['categories'],counts={name:indexed[r['id']][name] for name in ('notes','documents','sessions','jobs')},**r['policy']) for r in rows]

    def create_project(self, actor, project):
        """`POST /v1/projects` (T-14, CA-10, DC-04): any session, or the bootstrap actor of the operator's commands; a key (and so a token) is 403.

        Whoever is not the global administrator owns what it creates (`projects.owner_actor_id`), receives the five permissions on it, and has a quota of MEMORY_PROJECTS_PER_USER
        owned projects (`store.projects_per_user`, 0 = none; the personal project does not count): 409 `project_quota_exceeded`. The count is taken under an advisory lock of the user
        and the row of the user is held `FOR SHARE` (a disabling waits), then the credential is checked AGAIN with the cache emptied, so two creations at the edge make one and a
        disabled user creates nothing. The global administrator has no quota and, as in 0.4.2, no owner and no grants of its own: it manages every project already and can assign an owner
        (`transfer_project`). The audit event is `project.created`, with the project."""
        p = as_dict(project)
        try:
            with self.transaction() as c:
                _, key = self._active(c, actor)
                if key or actor.get('credential_type') not in ('session', 'bootstrap'):
                    raise Forbidden()
                try:
                    self._global_admin(c, actor)
                except Forbidden:
                    unlimited = False
                else:
                    unlimited = True
                if not unlimited:
                    c.execute('SELECT 1 FROM memory.actors WHERE id=%s FOR SHARE', (actor['id'],))
                    c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', ('project-quota:' + actor['id'],))
                    invalidate_auth(c)
                    self._active(c, actor)  # the credential may have been closed while this waited: 401
                if c.execute('SELECT 1 FROM memory.projects WHERE id=%s', (p['id'],)).fetchone():
                    raise Conflict('Project already exists')
                _require_public_metadata(p['id'], p['title'])
                quota = getattr(self, 'projects_per_user', DEFAULT_PROJECTS_PER_USER)
                if not unlimited and quota and c.execute(OWNED_PROJECTS, (actor['id'],)).fetchone()['n'] >= quota:
                    raise MemoryError('project_quota_exceeded', 'The project quota of this user is spent', 409)
                policy = {'capture_mode': 'off', 'temporal_projection': False}
                c.execute('INSERT INTO memory.projects(id,title,policy,owner_actor_id,mapping) VALUES(%s,%s,%s::jsonb,%s,%s::jsonb)',
                          (p['id'], p['title'], canonical(policy), None if unlimited else actor['id'], '{}'))
                if not unlimited:
                    for permission in PROJECT_PERMISSIONS:
                        c.execute('INSERT INTO memory.project_grants(actor_id,project_id,permission) VALUES(%s,%s,%s)', (actor['id'], p['id'], permission))
                self._access_changed(c, actor, 'project.created', p['id'])
        except pg_errors.UniqueViolation:  # two creations of one id at once: the one that lost is a 409 as well
            raise Conflict('Project already exists') from None
        return dict(id=p['id'], title=p['title'], **policy)

    def get_policy(self, actor, project_id):
        with self.transaction() as c:
            self._require(c, actor, project_id, 'read')
            return c.execute('SELECT policy FROM memory.projects WHERE id=%s', (project_id,)).fetchone()['policy']

    def capture_policy(self, actor, project_id):
        """One read transaction checks current access and capture consent."""
        with self.transaction() as c:
            self._require(c, actor, project_id, 'read')
            allowed = True
            try:
                self._require(c, actor, project_id, 'write')
            except (Forbidden, NotFound):
                allowed = False
            policy = c.execute('SELECT policy FROM memory.projects WHERE id=%s FOR SHARE', (project_id,)).fetchone()['policy']
            # T-10 (CA-05): what the extraction does for this project. `unknown` waits for a worker like `pending` and `running`; `disabled_jobs` is what `.../extraction/reprocess` revives.
            counts = c.execute("""SELECT count(*) FILTER (WHERE state IN ('pending','running','unknown')) AS pending,
                                         count(*) FILTER (WHERE state='failed' AND error_code='extraction_disabled') AS disabled
                                  FROM memory.jobs WHERE project_id=%s AND destination='extract' AND state IN ('pending','running','unknown','failed')""", (project_id,)).fetchone()
            return {'project_id': project_id, 'capture_mode': policy['capture_mode'],
                    'capture_allowed': allowed and policy['capture_mode'] != 'off',
                    'extraction': {'server_enabled': bool(getattr(self, 'extraction_enabled', False)), 'pending_jobs': counts['pending'], 'disabled_jobs': counts['disabled']}}

    def set_policy(self, actor, project_id, policy):
        policy = as_dict(policy)
        if policy.get('capture_mode') not in {'off', 'summary', 'full'} or not isinstance(policy.get('temporal_projection'), bool):
            raise MemoryError('invalid_policy', 'Invalid capture policy', 422)
        with self.transaction() as c:
            self._require(c, actor, project_id, 'admin')
            c.execute('UPDATE memory.projects SET policy=%s::jsonb WHERE id=%s', (canonical(policy), project_id))
            invalidate_auth(c)
            self._audit(c, actor, 'policy.updated', project_id)
        return policy


    def _issue_users(self, c, actor):
        """403 for a key that may not create users, whatever it delegates (the one rule of `create_user` and of the `delegate` of `_capabilities`): one that expires (fix1 of the
        review of phase 13, D1), and one with limits of its own or in its quota family (T-100: a user it created would log in and issue keys with no limits and a family of
        their own, out of `admin set-key-limits` and of the quota). Any key of the family counts, whatever its state: clearing the limits is `admin set-key-limits` on each key.
        Such a key may still issue keys: they inherit its limits and its family (`create_key`). A session or the bootstrap is never refused here."""
        _, key = self._active(c, actor)
        if not key:
            return
        if key['expires_at'] is not None:
            raise Forbidden('An expiring API key cannot create users')
        root = key['quota_root_id'] or key['id']
        if key['limits'] is not None or _cached(c, ('family_limits', root), lambda: c.execute(
                'SELECT 1 FROM memory.api_keys WHERE (id=%s OR quota_root_id=%s) AND limits IS NOT NULL LIMIT 1', (root, root)).fetchone() is not None):
            raise Forbidden('An API key with limits, or whose family has them, cannot create users')

    def _delegate(self, c, actor, projects, scopes, *, issue_key=False, family=None):
        """403/404 unless the credential may hand out `scopes` on `projects`. `family` (a rotation, `rotate_key`): the quota family of the key rotated; a key may only rotate
        keys of its own family (T-100: any other would give it a token out of its limits and of its quota). A session or the bootstrap is not bound by it."""
        if not projects or not scopes or not set(scopes) <= SCOPES:
            raise Forbidden('Explicit projects and valid scopes are required')
        row, key = self._active(c, actor)
        if key and not set(scopes) <= set(key['scopes']):
            raise Forbidden('Cannot delegate scopes absent from this credential')
        for project in projects:
            self._require(c, actor, project, 'admin')
            for scope in scopes:
                self._require(c, actor, project, scope)
        if key and family is not None and (key['quota_root_id'] or key['id']) != family:
            raise Forbidden('An API key can only rotate keys of its own family')
        if key and issue_key:
            # Resolve the current family counters only for actual key issuance, never
            # while enumerating capabilities. A rotated issuer is not its own root.
            inherited = c.execute(
                """SELECT issuer.expires_at, issuer.limits::text AS limits_json,
                          root.id AS root_id, root.write_quota_day, root.write_quota_used
                   FROM memory.api_keys issuer
                   JOIN memory.api_keys root ON root.id=COALESCE(issuer.quota_root_id,issuer.id)
                   WHERE issuer.id=%s""", (key['id'],)).fetchone()
            if not inherited:
                raise Unauthorized()
            return inherited
        return None

    def create_user(self, actor, user, slot=None):
        """Order of DC-5 / fix1 of the review of phase 2 (gap 2): 1) authorize and refuse a duplicate, in a transaction that derives nothing; 2) the slot of the gate (`slot`, a callable that
        returns a context manager: the route gives `passwords.GATE.hold(ip)`) and the derivation of the password, OUTSIDE any transaction; 3) the insert, in a transaction that authorizes and checks the
        duplicate AGAIN, because the permissions of the credential (or the username) may have changed while the password was derived. A credential that may not create users, or a taken name,
        costs no derivation and no slot of the gate."""
        data = as_dict(user)

        def may_create(c):  # 403/401 for a credential that may not delegate this, 409 for a username that exists; no derivation
            self._delegate(c, actor, data['project_ids'], data['scopes'])
            self._issue_users(c, actor)
            if c.execute('SELECT 1 FROM memory.actors WHERE username=%s', (data['username'],)).fetchone():
                raise Conflict('Username already exists')
        with self.transaction() as c:
            may_create(c)
        _require_public_metadata(data['username'])
        check_length(data['password'])
        with (slot or nullcontext)():
            password = hash_password(data['password'])
        try:
            with self.transaction() as c:
                # The row of the delegate is locked BEFORE it is authorized again (fix1 of the review of phase 3, gap 1; the pattern of `create_key`): a disabling of the delegate or a
                # replacement of its grants holds that row until it commits, so this waits for it and the check that follows (with the cache emptied) sees it: 401 or 403, nothing created.
                # If this creation gets there first, they wait for it and come after it; the user created stays (it was authorized when it committed; disabling the delegate or taking its
                # grants away does not undo the users it created), and the audit shows `user.created` before their event.
                if actor and actor.get('id'):
                    c.execute('SELECT 1 FROM memory.actors WHERE id=%s FOR SHARE', (actor['id'],))
                    invalidate_auth(c)
                may_create(c)
                aid = new_id()
                c.execute('INSERT INTO memory.actors(id,username,password_hash) VALUES(%s,%s,%s)', (aid, data['username'], password))
                for project in data['project_ids']:
                    for scope in data['scopes']:
                        c.execute('INSERT INTO memory.project_grants VALUES(%s,%s,%s) ON CONFLICT DO NOTHING', (aid, project, scope))
                invalidate_auth(c)
                self._audit(c, actor, 'user.created', resource_id=aid)
                audit_issuance_credential(self._audit, c, actor, 'user.created', aid)
        except pg_errors.UniqueViolation:  # two creations of the same name at once: the one that lost is a 409 as well
            raise Conflict('Username already exists') from None
        return {'id': aid, 'username': data['username'], 'project_ids': data['project_ids'], 'scopes': data['scopes']}

    def list_users(self, actor, *, include_grants=False):
        with self.transaction() as c:
            self._global_admin(c, actor)
            # Read all accounts and their exact grants in one snapshot. The legacy unions
            # cannot be used to reconstruct permissions when two projects differ.
            rows = c.execute("""SELECT a.id,a.username,a.disabled,g.project_id,
                    array_agg(g.permission ORDER BY g.permission COLLATE "C") AS permissions
                FROM memory.actors a LEFT JOIN memory.project_grants g ON g.actor_id=a.id
                GROUP BY a.id,a.username,a.disabled,g.project_id ORDER BY a.username,a.id,g.project_id COLLATE "C"
                """)
            users = []
            for row in rows:
                if not users or users[-1]['id'] != row['id']:
                    users.append(dict(id=row['id'], username=row['username'], disabled=row['disabled'],
                                      project_ids=[], grants=[], scopes=set()))
                if row['project_id'] is not None:
                    user = users[-1]
                    user['project_ids'].append(row['project_id'])
                    user['grants'].append(dict(project_id=row['project_id'], permissions=row['permissions']))
                    user['scopes'].update(row['permissions'])
            for user in users:
                user['scopes'] = sorted(user['scopes'])
                if not include_grants:
                    del user['disabled'], user['grants']
            return users

    def create_key(self, actor, key):
        data = as_dict(key)
        token, kid = 'mp_'+secrets.token_urlsafe(48), new_id()
        with self.transaction() as c:
            # The row of the owner is locked BEFORE the credential is checked (fix2 of the review of phase 2, gap 1): the INSERT of the key only takes `FOR KEY SHARE` on it, which does not
            # conflict with the `UPDATE` of `admin set-password --revoke-keys`, so a key made in parallel would escape its `UPDATE api_keys`. `FOR SHARE` waits for that transaction and, once it
            # commits, the check below (a new statement, with the cache emptied) sees the session or the key revoked: 401. If this creation wins, `set-password` waits for it and revokes the new key.
            if actor and actor.get('id'):
                c.execute('SELECT 1 FROM memory.actors WHERE id=%s FOR SHARE', (actor['id'],))
                invalidate_auth(c)
            issuer = self._delegate(c, actor, data['project_ids'], data['scopes'], issue_key=True)
            _require_public_metadata(data['name'])
            # An expiry is optional (P-03: without it the key never expires), must be in the future by the clock of the database and not later than KEY_EXPIRY_MAX (fix1 of the review of
            # phase 4, gap 5: it is judged before the value is loaded); it is judged AFTER the caller is authorized (403 first).
            judged = c.execute('SELECT %s::timestamptz<=clock_timestamp() AS past, %s::timestamptz>%s::timestamptz AS late', (data.get('expires_at'), data.get('expires_at'), KEY_EXPIRY_MAX)).fetchone()
            if judged['past']:
                raise MemoryError('invalid_key_expiry', 'The expiry of a key must be in the future', 422)
            if judged['late']:
                raise MemoryError('invalid_key_expiry', 'The expiry of a key must not be later than %s' % KEY_EXPIRY_MAX, 422)
            expires = c.execute('SELECT %s::timestamptz AS at', (data.get('expires_at'),)).fetchone()
            if issuer and issuer['expires_at'] and (expires['at'] is None or expires['at'] > issuer['expires_at']):
                raise MemoryError('invalid_key_expiry', 'A key must expire no later than its issuing key', 422)
            values = (kid, actor['id'], data['name'], token_hash(token), token[:10], canonical(data['project_ids']), canonical(data['scopes']), expires['at'])
            if issuer:
                # A key issued by a key (fix1 of T-68, H4): the limits of the issuer and its quota family, as a rotation (`store_access.rotate_key`), so a key cannot escape
                # `admin set-key-limits` or a spent quota by issuing another. A key issued by a session starts a family of its own (docs/operations.md).
                c.execute('INSERT INTO memory.api_keys(id,actor_id,name,token_hash,prefix,project_ids,scopes,expires_at,limits,quota_root_id,write_quota_day,write_quota_used) '
                          'VALUES(%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s,%s::jsonb,%s,%s,%s)',
                          (*values, issuer['limits_json'], issuer['root_id'], issuer['write_quota_day'], issuer['write_quota_used']))
            else:
                c.execute('INSERT INTO memory.api_keys(id,actor_id,name,token_hash,prefix,project_ids,scopes,expires_at) VALUES(%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s)', values)
            invalidate_auth(c)
            self._audit(c, actor, 'key.created', resource_id=kid)
            audit_issuance_credential(self._audit, c, actor, 'key.created', kid)
        return {'id': kid, 'name': data['name'], 'token': token, 'key': token, 'project_ids': data['project_ids'], 'scopes': data['scopes'],
                'expires_at': expires['at'].isoformat() if expires['at'] else None}

    def list_keys(self, actor):
        with self.transaction() as c:
            key, every_key = self._admin_somewhere(c, actor)
            if not every_key:
                rows = c.execute('SELECT id,name,prefix,project_ids,scopes,revoked_at,created_at,expires_at,last_used_at FROM memory.api_keys WHERE actor_id=%s ORDER BY created_at,id', (actor['id'],)).fetchall()
                if key:
                    rows = [r for r in rows if set(r['project_ids']) <= set(key['project_ids']) and set(r['scopes']) <= set(key['scopes'])]
                if key or actor.get('credential_type') != 'session':
                    manageable = []
                    for row in rows:
                        try:
                            for project in row['project_ids']:
                                self._require(c, actor, project, 'admin')
                        except (NotFound, Forbidden):
                            if not key:
                                raise
                        else:
                            manageable.append(row)
                    rows = manageable
            else:
                rows = c.execute('SELECT id,name,prefix,project_ids,scopes,revoked_at,created_at,expires_at,last_used_at FROM memory.api_keys ORDER BY created_at,id').fetchall()
            return clean(rows)

    def revoke_key(self, actor, key_id):
        with self.transaction() as c:
            self._active(c, actor)
            row = c.execute('SELECT id,actor_id,project_ids FROM memory.api_keys WHERE id=%s', (key_id,)).fetchone()
            if not row:
                raise NotFound()
            own_session = row['actor_id'] == actor['id'] and actor.get('credential_type') == 'session'
            # The caller is authorized WITHOUT any lock first (fix1 of the review of phase 4, gap 4): one that may not revoke the key never waits for, nor makes wait, the rows of its
            # owner. For keys owned by someone else, the 404 of an unknown id and the 403 for missing permissions stay as before.
            if not own_session:
                for project in row['project_ids']:
                    self._require(c, actor, project, 'admin')
            # The rows of the OWNER of the key and of the caller, in the order of their ids (T-22; revision of phase 3, attempt 2, gap 1). `create_key`, `create_user` and
            # `rotate_key` take `FOR SHARE` on the row of their actor before they check the credential again: a creation in progress with this key makes the revocation wait
            # for it (what it created stays, it was authorized when it committed), and a creation that comes after the revocation waits for it and is refused with 401. The row of
            # the caller: the end of its own credential (a logout, a revocation, a disabling) waits for this revocation, or makes it wait and then refuse it with 401 (gap 6).
            c.execute('SELECT id FROM memory.actors WHERE id=ANY(%s) ORDER BY id FOR NO KEY UPDATE', ([actor['id'], row['actor_id']],))
            invalidate_auth(c)
            self._active(c, actor)  # again, after the waits
            if not own_session:
                for project in row['project_ids']:
                    self._require(c, actor, project, 'admin')
            c.execute('UPDATE memory.api_keys SET revoked_at=clock_timestamp() WHERE id=%s', (key_id,))
            invalidate_auth(c)
            self._audit(c, actor, 'key.revoked', resource_id=key_id)
        return {'id': key_id, 'revoked': True}
