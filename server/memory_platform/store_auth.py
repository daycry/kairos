"""Store mixin: migration, actors, projects, policy, users and keys."""
from pathlib import Path

from psycopg import errors as pg_errors

from .config import DEFAULT_PROJECTS_PER_USER, migration_maintenance_work_mem
from .auth import SCOPES
from .passwords import EXTERNAL_PASSWORD_HASH
from .privacy import has_sensitive
from .errors import Conflict, Forbidden, MemoryError, NotFound, Unauthorized
from .auth_scope import _cached, _identity, _uncached, invalidate_auth, require_each
from .store_common import as_dict, canonical, new_id, clean
from .store_graph import STRUCTURAL_PREDICATES_VERSION

# The closed vocabulary of the instance actions `capabilities` publishes (T-72, design.md O2). Each one names the routes it opens (the table of
# `tests/test_capabilities.py`): `tokens.ci` POST /v1/keys, for a session that administers some project; `users.list` GET /v1/users; `users.manage` disable/enable, grants and the sessions of another user; `invites.manage` the invitations; `projects.create`
# POST /v1/projects (any session, T-14; never a key); `account.sessions` the sessions of the caller; `apps.manage` what enters as it (`GET /v1/keys` and `DELETE /v1/keys/{id}` decide key by key). Per project, `delegate` adds the
# permissions a session may hand on, `delegate_keys` those it may give a new token (`_delegate`; both empty for a key, R25); `projects.<id>` (T-17) the permissions of THIS credential there and,
# for a session, the levels it may share and whether it may offer ownership.
GLOBAL_ADMIN_ACTIONS = ('invites.manage', 'users.list', 'users.manage')
SESSION_ACTIONS = ('account.sessions', 'apps.manage')
CHECKED_PERMISSIONS = ('publish', 'read', 'validate', 'write')  # what `projects.<id>.permissions` may hold: the ones a client decides a control with (`admin` is what `_delegate` already shows)
PROJECTS_LISTED = 100  # what `GET /v1/projects` gives at most, in its two forms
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
    has to act on. `rotatable`: the caller may rotate them, by the rule of `rotate_key` (a session of the owner or of the global administrator that may issue the key; an application, a service
    or a key with `admin` has no successor)."""
    with store.transaction() as c:
        store._visible_projects(c, actor)  # leaves in the cache of the transaction what `_delegate` would read project by project
        keys = c.execute('SELECT id,actor_id,project_ids,scopes,replaced_by,kind FROM memory.api_keys WHERE id=ANY(%s)', (list(key_ids),)).fetchall()
        rotatable = set()
        for key in keys:
            if key['kind'] not in ('legacy', 'ci') or 'admin' in key['scopes']:
                continue
            try:
                if key['actor_id'] != actor['id']:
                    store._global_admin(c, actor)
                store._delegate(c, actor, key['project_ids'], key['scopes'])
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
            from .extended_store import migrate_extended_schema, migrate_last_edit
            migrate_extended_schema(c)
            from .corpus_answers import migrate_corpus_answers
            migrate_corpus_answers(c)
            migrate_last_edit(c)
            from .erasure_schema import migrate_erased_marks
            migrate_erased_marks(c)
            from .usage_schema import migrate_usage
            migrate_usage(c)
            from .review_schema import migrate_review
            migrate_review(c)
            from .trash_schema import migrate_trash
            migrate_trash(c)
        from .usage import forget_erased
        forget_erased(self)

    def bootstrap_user(self, username, google_email=None):
        """The first account, a global administrator, on an empty database. It has no password: it enters with the Google account of `google_email`, for which it leaves a pending link in the
        same transaction (T-48), or once the operator links one (`operator_link_identity`)."""
        with self.transaction() as c:
            c.execute('SELECT pg_advisory_xact_lock(688090884124)')
            if c.execute('SELECT 1 FROM memory.actors LIMIT 1').fetchone():
                raise Conflict('Bootstrap has already been completed')
            row = c.execute('INSERT INTO memory.actors(id,username,password_hash,is_admin) VALUES(%s,%s,%s,true) RETURNING id,username,is_admin', (new_id(), username, EXTERNAL_PASSWORD_HASH)).fetchone()
            invalidate_auth(c)
            if google_email is not None:
                self._promise_identity(c, row['id'], google_email)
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
        # `admin` is every permission, for a session and for a key; the key is then bounded by its own list of projects and permissions.
        if row['is_admin'] or 'admin' in grants:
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
                                'project_ids': sorted(key['project_ids']), 'scopes': sorted(key['scopes']),
                                'kind': key['kind'], 'client_name': key['client_name']},  # T-11: the reach of the key itself (never the grants of its owner)
                         # for the limits of the request only (`limits.Limits.admit`), never published: the count of its daily quota and its own limits (T-56, T-57)
                         key_quota={'root': key['quota_root_id'] or credential_id, 'day': key['quota_day'], 'used': key['quota_used']}, key_limits=key['limits'])
        else:
            actor['session_id'] = credential_id
        actor['permissions'] = actor['scopes']
        return actor

    def _preload(self, c, actor, project_ids):
        """Leaves in the cache of the transaction what `_require` would read project by project for these ones, in one statement. It refuses nothing: `_require` decides."""
        row, key = self._active(c, actor)
        if row['is_admin'] and not key:
            if missing := _uncached(c, ('exists',), project_ids):
                known = {project['id'] for project in c.execute('SELECT id FROM memory.projects WHERE id=ANY(%s)', (missing,))}
                for project_id in missing:
                    _cached(c, ('exists', project_id), lambda: project_id in known)
        elif missing := _uncached(c, ('grants', actor['id']), project_ids):
            grants = {}
            for grant in c.execute('SELECT project_id,permission FROM memory.project_grants WHERE actor_id=%s AND project_id=ANY(%s)', (actor['id'], missing)):
                grants.setdefault(grant['project_id'], set()).add(grant['permission'])
            for project_id in missing:
                _cached(c, ('grants', actor['id'], project_id), lambda: frozenset(grants.get(project_id, ())))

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
        """`by_username` (T-92): the name of whoever makes the offer, as the list of members of a project gives it, for the person who has to answer it."""
        named = {'by_username': project['offer_by_username']} if project.get('offer_by_username') else {}
        return {'to': project['offer_to'], 'by': project['offer_by'], 'at': project['offer_at'].isoformat(), **named}

    def _may_leave(self, c, actor, project_id):
        """Whether the credential may take ITS OWN access to the project away (T-92): a session of a person (never a key, which would end the access of its owner), with permissions of its own there and
        not the owner, who hands the project on first. A global administrator without them has nothing to leave."""
        _, key = self._active(c, actor)
        if key or actor.get('credential_type') != 'session':
            return False
        return project_id in _cached(c, ('leave', actor['id']), lambda: frozenset(row['project_id'] for row in c.execute(
            'SELECT DISTINCT g.project_id FROM memory.project_grants g JOIN memory.projects p ON p.id=g.project_id WHERE g.actor_id=%s AND p.owner_actor_id IS DISTINCT FROM g.actor_id',
            (actor['id'],)).fetchall()))

    def _received_offers(self, c, actor, project_id=None):
        """Check both accounts and the sender's current authority, independent of the issuing session."""
        rows = c.execute("""SELECT p.id,p.owner_actor_id,p.offer_to,p.offer_by,p.offer_at,a.username AS offer_by_username,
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
        the session routes). Per visible project, each permission that `_delegate` admits alone (`admin` there and the
        permission): `delegate_keys` for a new token (`create_ci_token`) and `delegate` for a new user, the same map, empty for a key (R25). A capability published here opens
        nothing: each route still asks the resolver.

        T-17 (CA-15, DC-04): `projects.<id>` per visible project, from the same questions: `permissions`, each of `CHECKED_PERMISSIONS` that `_require` admits for THIS credential (a key is bounded by its own
        scopes, never by the grants of its owner); `share`, the levels `_share_authorize` admits (the check of the routes of the members: a session, `admin` and every permission of the level) and `owner`,
        true when `_transfer_authorize` admits (the check of `PUT .../owner`: the owner or the global administrator) and the project is not personal (a 409 otherwise); `leave`, true when `_may_leave` admits (the person takes its own access away, `DELETE .../members/{id}`); `project_quota`, from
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
            if self._may_leave(c, actor, project['id']):
                entry['leave'] = True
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
        if delegate:
            actions.add('tokens.ci')  # the check of `create_ci_token`: a session with `admin` on some project
        quota = self._project_quota(c, actor)
        if not key and actor.get('credential_type') == 'session':
            for offer in self._received_offers(c, actor):
                if not offer['valid']:
                    continue
                entry = shown.setdefault(offer['id'], {'permissions': []})
                entry['owner_offer'] = self._offer_info(offer)
                if self._has_owner_room(quota, offer['owner_actor_id'], actor['id']):
                    entry['can_accept_owner_offer'] = True
        found = {'actions': sorted(actions), 'delegate': delegate, 'delegate_keys': delegate, 'projects': shown,
                 # T-86 (CA-71): whether the facts a client sends are drawn, in the projects where this credential may do something, and whether the server extracts them itself
                 'features': {'version': 1, 'server_extraction': bool(getattr(self, 'extraction_enabled', False)), 'fact_predicates': STRUCTURAL_PREDICATES_VERSION, 'projects': projection,
                              'usage': True, 'review': True, 'trash': True, 'search_dates': True, 'search_highlight': True}}
        if quota:
            found['project_quota'] = quota
        return found

    def capabilities(self, actor):
        """`GET /v1/auth/me` (T-72): the capabilities of the caller, in a transaction of its own."""
        with self.transaction() as c:
            self._active(c, actor)
            return self._capabilities(c, actor)

    def require_permission(self, actor, project_id, permission):
        """`project_id` is one project, or a list of them: then all are checked in one transaction, in order, and the first one refused decides."""
        with self.transaction() as c:
            require_each(self, c, actor, project_id if isinstance(project_id, (list, tuple)) else [project_id], permission)

    def _audit(self, c, actor, action, project_id=None, resource_id=None):
        c.execute('INSERT INTO memory.audit_events(actor_id,action,project_id,resource_id) VALUES(%s,%s,%s,%s)', (actor['id'], action, project_id, resource_id))

    def list_projects(self, actor):
        with self.transaction() as c:
            rows = self._visible_projects(c, actor)[:PROJECTS_LISTED]
            metadata = c.execute("""SELECT p.id,
                (SELECT count(*) FROM memory.memory_items i WHERE i.project_id=p.id AND NOT i.deleted AND i.superseded_by IS NULL AND i.archived_at IS NULL) AS notes,
                (SELECT count(*) FROM memory.documents d WHERE d.project_id=p.id AND NOT d.deleted) AS documents,
                (SELECT count(*) FROM memory.sessions s WHERE s.project_id=p.id) AS sessions,
                (SELECT count(*) FROM memory.jobs j WHERE j.project_id=p.id) AS jobs,
                ARRAY(SELECT category FROM (
                    SELECT i.payload->>'category' AS category FROM memory.memory_items i WHERE i.project_id=p.id AND NOT i.deleted AND i.superseded_by IS NULL AND i.archived_at IS NULL
                    UNION SELECT d.body->>'category' AS category FROM memory.documents d WHERE d.project_id=p.id AND NOT d.deleted
                ) categories WHERE category IS NOT NULL AND category<>'' ORDER BY category LIMIT 100) AS categories
                FROM memory.projects p WHERE p.id=ANY(%s)""",([r['id'] for r in rows],)).fetchall()
            indexed = {m['id']:m for m in metadata}
        return [dict(id=r['id'],title=r['title'],categories=indexed[r['id']]['categories'],counts={name:indexed[r['id']][name] for name in ('notes','documents','sessions','jobs')},**r['policy']) for r in rows]

    def project_summaries(self, actor):
        """`GET /v1/projects?view=summary` (K-14): the projects of `list_projects`, without its counts and categories (nothing of the memories is read), and how many the caller sees."""
        with self.transaction() as c:
            rows = self._visible_projects(c, actor)
        return {'projects': [dict(id=r['id'], title=r['title'], **r['policy']) for r in rows[:PROJECTS_LISTED]], 'total': len(rows), 'truncated': len(rows) > PROJECTS_LISTED}

    def create_project(self, actor, project):
        """`POST /v1/projects` (T-14, CA-10, DC-04): any session, or the bootstrap actor of the operator's commands; a key (and so a token) is 403.

        Whoever is not the global administrator owns what it creates (`projects.owner_actor_id`), receives the five permissions on it, and has a quota of MEMORY_PROJECTS_PER_USER
        owned projects (`store.projects_per_user`, 0 = none; the personal project does not count): 409 `project_quota_exceeded`. The count is taken under an advisory lock of the user
        and the row of the user is held `FOR SHARE` (a disabling waits), then the credential is checked AGAIN with the cache emptied, so two creations at the edge make one and a
        disabled user creates nothing. The global administrator has no quota and, as in 0.4.2, no owner and no grants of its own: it manages every project already and can assign an owner
        (`transfer_project`). The audit event is `project.created`, with the project.

        `capture_mode` and `temporal_projection` are accepted, as always, and never applied: a client that sent them for months would start to store what people write without anybody having
        chosen it, and the consent for the full content is asked by whoever shows the policy, not here. The answer names in `ignored` the ones that asked for something else; without them
        it is the answer of before. Capture is opened by `set_policy`."""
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
        ignored = [name for name, value in policy.items() if p.get(name) not in (None, value)]
        return dict(id=p['id'], title=p['title'], **policy, **({'ignored': ignored} if ignored else {}))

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


    def _delegate(self, c, actor, projects, scopes):
        """403/404 unless the credential may hand out `scopes` on `projects`: `admin` and each of them on each project. Never a key (R25: a stolen one would renew itself for ever)."""
        if self._active(c, actor)[1]:
            raise Forbidden('An API key cannot hand out access')
        if not projects or not scopes or not set(scopes) <= SCOPES:
            raise Forbidden('Explicit projects and valid scopes are required')
        for project in projects:
            self._require(c, actor, project, 'admin')
            for scope in scopes:
                self._require(c, actor, project, scope)

    def create_user(self, actor, user):
        """A user with `scopes` on `project_ids`, which the credential must be able to delegate. No route calls it: `POST /v1/users` answers 410 `use_invitation`, and an account is born when an
        invitation is accepted (T-47). Only the tests and the rehearsal (`scripts/deploy-memory.py`) use it. The new account has no password and, until an identity is linked to it, no way in."""
        data = as_dict(user)
        try:
            with self.transaction() as c:
                # The row of the delegate is locked BEFORE it is authorized (fix1 of the review of phase 3, gap 1; the pattern of `issue_token`): a disabling of the delegate or a
                # replacement of its grants holds that row until it commits, so this waits for it and the check that follows (with the cache emptied) sees it: 401 or 403, nothing created.
                # If this creation gets there first, they wait for it and come after it; the user created stays (it was authorized when it committed; disabling the delegate or taking its
                # grants away does not undo the users it created), and the audit shows `user.created` before their event.
                if actor and actor.get('id'):
                    c.execute('SELECT 1 FROM memory.actors WHERE id=%s FOR SHARE', (actor['id'],))
                    invalidate_auth(c)
                self._delegate(c, actor, data['project_ids'], data['scopes'])
                if c.execute('SELECT 1 FROM memory.actors WHERE username=%s', (data['username'],)).fetchone():
                    raise Conflict('Username already exists')
                _require_public_metadata(data['username'])
                aid = new_id()
                c.execute('INSERT INTO memory.actors(id,username,password_hash) VALUES(%s,%s,%s)', (aid, data['username'], EXTERNAL_PASSWORD_HASH))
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

    def list_keys(self, actor, project_id=None):
        """What `GET /v1/keys` shows (CA-43, R32): to the global administrator, with a session, every credential; to anybody else its own, also when it administers a project: the list says which
        programs a person uses. `project_id` narrows what is already seen, so a project of others and one that does not exist are the same empty list."""
        with self.transaction() as c:
            key, every_key = self._admin_somewhere(c, actor)
            rows = c.execute('SELECT k.id,k.name,k.prefix,k.kind,k.client_id,k.client_name,k.project_ids,k.scopes,k.revoked_at,k.created_at,k.expires_at,k.last_used_at,a.id AS owner_id,a.username '
                             'FROM memory.api_keys k JOIN memory.actors a ON a.id=k.actor_id WHERE %s OR k.actor_id=%s ORDER BY k.created_at,k.id', (every_key, actor['id'])).fetchall()
            if key:
                rows = [r for r in rows if set(r['project_ids']) <= set(key['project_ids']) and set(r['scopes']) <= set(key['scopes'])]
            if key or actor.get('credential_type') != 'session' and not every_key:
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
            for row in rows:
                row['owner'] = {'id': row.pop('owner_id'), 'username': row.pop('username')}
            return clean([row for row in rows if project_id is None or project_id in row['project_ids']])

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
            # The rows of the OWNER of the key and of the caller, in the order of their ids (T-22; revision of phase 3, attempt 2, gap 1). `issue_token`, `create_user` and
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
