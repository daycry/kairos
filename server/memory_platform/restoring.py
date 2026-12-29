"""What was withdrawn after a copy was made, applied again to the database restored from it (T-08 and T-09 of ready-for-vps, design.md 4).

A copy brings back what it had: a key revoked since, somebody who was disabled, a text erased for good. The rule: whatever gives access in the copy and is not open in the current database, or is
open for less, is closed; and what was erased is erased again. Only taken away, never given.

To restore, the copy is an earlier moment of the database in use, and the two are compared: `to_close`, `to_erase`.

To go back (`--undo`) they are not: each one went its own way after the exchange, the database that comes back is newer than the copy, and the same number of version may be two different texts. So
only what the database in use wrote down SINCE the exchange counts: what it closed (`closed_since`) and what it erased (`erased_since`), by the identifier of each event AND its instant: the
identifier of an extraction comes from the number of the version, and two databases may repeat it.

When the database in use does not know all that was withdrawn (`--unknown`), whatever may be made again is closed (`nothing_known`), and what it does say is withdrawn as well (`and_known`).

Everything here is identifiers, states and dates: no text, no e-mail and no digest of a key."""
import json

from . import erasure
from .errors import MemoryError, NotFound
from .store_access import close_access

REASON = 'text erased'  # of common words only: `erase-text` refuses a reason that repeats what it erases


def _rows(c, statement, table=None):
    """The rows as JSON: a database of an earlier version of the schema has fewer columns, and a `table` that it does not have yet reads as nothing."""
    if table and not c.execute('SELECT to_regclass(%s) IS NOT NULL AS there', (table,)).fetchone()['there']:
        return []
    return [row['row'] for row in c.execute(statement).fetchall()]


def open_state(store):
    """Everything that gives access in a database, with the least that says how far."""
    with store.transaction() as c:
        c.execute("SET LOCAL TimeZone='UTC'")
        users = c.execute('SELECT to_jsonb(t) AS row FROM memory.actors t').fetchall()
        grants = c.execute('SELECT actor_id,project_id,permission FROM memory.project_grants').fetchall()
        keys = c.execute('SELECT to_jsonb(t) AS row FROM memory.api_keys t').fetchall()
        projects = _rows(c, 'SELECT to_jsonb(t) AS row FROM memory.projects t')
        identities = _rows(c, 'SELECT to_jsonb(t) AS row FROM memory.actor_identities t', 'memory.actor_identities')
        invitations = _rows(c, 'SELECT to_jsonb(t) AS row FROM memory.invitations t WHERE t.used_at IS NULL AND t.revoked_at IS NULL', 'memory.invitations')
        links = _rows(c, 'SELECT to_jsonb(t) AS row FROM memory.pending_links t WHERE t.consumed_at IS NULL AND t.revoked_at IS NULL', 'memory.pending_links')
    return {
        'users': {row['row']['id']: {'active': not row['row']['disabled'], 'admin': row['row']['is_admin']} for row in users},
        'grants': sorted([row['actor_id'], row['project_id'], row['permission']] for row in grants),
        'identities': sorted([row['issuer'], row['subject'], row['actor_id']] for row in identities),
        'keys': {row['row']['id']: {'of': row['row']['actor_id'], 'until': row['row'].get('expires_at'), 'replaced_by': row['row'].get('replaced_by')} for row in keys if not row['row'].get('revoked_at')},
        'revoked': sorted(row['row']['id'] for row in keys if row['row'].get('revoked_at')), 'projects': sorted(row['id'] for row in projects),
        'invitations': sorted(row['id'] for row in invitations), 'links': sorted(row['id'] for row in links),
        'offers': {row['id']: [row['offer_to'], row['offer_by'], row['offer_at']] for row in projects if row.get('offer_to')},
        'owners': {row['id']: row['owner_actor_id'] for row in projects if row.get('owner_actor_id')}}


def to_close(before, now):
    """What was open `before` and is not open `now`, or is somebody else's."""
    def lost(what):
        kept = {tuple(row) for row in now[what]}
        return [row for row in before[what] if tuple(row) not in kept]

    def no_longer(state):
        return sorted(user for user, was in before['users'].items() if was[state] and not now['users'].get(user, {}).get(state))
    return {'disabled': no_longer('active'), 'demoted': no_longer('admin'), 'grants': lost('grants'), 'identities': lost('identities'),
            'keys': sorted(set(before['keys']) - set(now['keys'])),
            # In both, and not with the same end: the shorter one is good always, whoever set it (`close_access` compares them).
            'shortened': {key: state for key, state in now['keys'].items() if state['until'] and key in before['keys'] and before['keys'][key] != state},
            'invitations': sorted(set(before['invitations']) - set(now['invitations'])), 'links': sorted(set(before['links']) - set(now['links'])),
            'offers': sorted(project for project, offer in before['offers'].items() if now['offers'].get(project) != offer),
            'owners': {project: now['owners'].get(project) for project, owner in before['owners'].items() if now['owners'].get(project) != owner}}


def closed_since(store, restored, at, closing):
    """Add to `closing` what the database in use closed after `at` and was not open at that moment: something that was opened and closed again since, or that only the database that comes back
    had. The audit names the user, and both databases know it by the same identifier or by the same Google account."""
    with store.transaction() as c:
        rows = c.execute("""SELECT action,project_id,resource_id FROM memory.audit_events WHERE happened_at>%s::timestamptz
            AND action IN ('user.disabled','user.admin_withdrawn','identity.unlinked','keys.revoked','key.revoked','grants.replaced','member.set','member.removed') ORDER BY id""", (at,)).fetchall()
    now, there = open_state(store), open_state(restored)
    disabled, demoted, unlinked, keys_of, keys, grants = set(), set(), set(), set(), set(), set()
    for row in rows:
        what, named = row['action'], row['resource_id']
        if what in ('grants.replaced', 'member.set', 'member.removed'):
            change = json.loads(named)
            lost = change['before'] if what == 'grants.replaced' else {row['project_id']: change['before']}
            kept = change.get('after', {}) if what == 'grants.replaced' else {row['project_id']: change.get('after', [])}
            grants |= {(change['user'], project, permission) for project, permissions in lost.items() for permission in set(permissions) - set(kept.get(project, ()))}
        else:
            {'user.disabled': disabled, 'user.admin_withdrawn': demoted, 'identity.unlinked': unlinked, 'keys.revoked': keys_of, 'key.revoked': keys}[what].add(named)
    disabled = {user for user in disabled if not now['users'].get(user, {}).get('active')}
    demoted = {user for user in demoted if not now['users'].get(user, {}).get('admin')}
    kept_accounts = {tuple(row) for row in now['identities']}
    grants -= {tuple(row) for row in now['grants']}
    # Invited again after the restore: another identifier, the same person.
    owner = {(issuer, subject): user for issuer, subject, user in there['identities']}
    same = {user: owner[issuer, subject] for issuer, subject, user in now['identities'] if (issuer, subject) in owner}
    disabled, demoted, keys_of = ({*users, *(same[user] for user in users if user in same)} for users in (disabled, demoted, keys_of))
    grants |= {(same[user], project, permission) for user, project, permission in grants if user in same}
    theirs = {key for key, state in there['keys'].items() if state['of'] in keys_of}
    more = {'disabled': disabled, 'demoted': demoted, 'keys': keys | theirs - set(now['keys'])}
    return {**closing, **{name: sorted(set(closing[name]) | found) for name, found in more.items()},
            'identities': sorted({tuple(row) for row in closing['identities']} | {tuple(row) for row in there['identities'] if row[2] in unlinked and tuple(row) not in kept_accounts}),
            'grants': sorted({tuple(row) for row in closing['grants']} | grants)}


def still_open(restored, now, closing):
    """How many users, keys and grants are open in the database that comes back and not in the one in use, and stay so: whoever goes back has to know."""
    left = to_close(open_state(restored), now)
    return {name: len({tuple(row) if isinstance(row, list) else row for row in left[name]} - {tuple(row) if isinstance(row, list) else row for row in closing[name]})
            for name in ('disabled', 'keys', 'grants', 'identities')}


def nothing_known(before, keep_keys=False):
    """The current database cannot be read: whatever may have been withdrawn and can be made again is closed. Users, grants and identities stay as in the copy, and whoever restores is told so."""
    return {'disabled': [], 'demoted': [], 'grants': [], 'identities': [], 'keys': [] if keep_keys else sorted(before['keys']), 'shortened': {},
            'invitations': before['invitations'], 'links': before['links'], 'offers': sorted(before['offers']), 'owners': {}}


def and_known(closing, there, now):
    """Add to `nothing_known` what the database in use does say. Only of the users and projects that both have: one that it never had was not withdrawn from it. The owners stay as in the
    copy: the database in use may be of before somebody gave a project away, and here nothing is given."""
    known, both = to_close(there, now), set(there['users']) & set(now['users'])
    return {**closing, 'disabled': [user for user in known['disabled'] if user in both], 'demoted': [user for user in known['demoted'] if user in both],
            'grants': [row for row in known['grants'] if row[0] in both and row[1] in now['projects']], 'identities': [row for row in known['identities'] if row[2] in both],
            'keys': sorted(set(closing['keys']) | set(there['keys']) & set(now['revoked'])), 'shortened': known['shortened']}


def erased_state(store):
    """What was erased for good, by the marks that `erase-text` leaves. `whole`: the projects erased whole, which only the audit says, and the audit is pruned: `audit` is the time it covers."""
    with store.transaction() as c:
        c.execute("SET LOCAL TimeZone='UTC'")
        found = {'versions': {}, 'documents': [], 'whole': [], 'audit': [None, None], 'emptied': []}
        if not c.execute("SELECT 1 FROM information_schema.columns WHERE table_schema='memory' AND table_name='documents' AND column_name='erased_at'").fetchone():
            return found  # a version from before `erase-text`
        for row in c.execute("""WITH gone AS MATERIALIZED (SELECT project_id,item_id,version FROM memory.item_versions WHERE body->'payload'->'erased'='true'::jsonb)
                SELECT g.project_id,g.item_id,array_agg(g.version ORDER BY g.version) AS erased,(SELECT count(*) FROM memory.item_versions v WHERE v.project_id=g.project_id AND v.item_id=g.item_id) AS n
                FROM gone g GROUP BY 1,2 ORDER BY 1,2""").fetchall():
            found['versions'].setdefault(row['project_id'], {})[row['item_id']] = {'erased': row['erased'], 'all': len(row['erased']) == row['n']}
        found['documents'] = [[row['project_id'], row['id']] for row in c.execute('SELECT project_id,id FROM memory.documents WHERE erased_at IS NOT NULL ORDER BY 1,2').fetchall()]
        found['whole'] = [[row['project_id'], row['at']] for row in c.execute("""SELECT project_id,to_jsonb(happened_at)#>>'{}' AS at FROM memory.audit_events
            WHERE action=%s AND resource_id::jsonb->'target'->>'kind'='project' ORDER BY id""", (erasure.AUDIT_ACTION,)).fetchall()]
        # Not the row that a pruning leaves, which is new and says nothing of what there was.
        span = c.execute("""SELECT to_jsonb(min(happened_at))#>>'{}' AS oldest,to_jsonb(max(happened_at))#>>'{}' AS newest FROM memory.audit_events WHERE action<>'retention_prune'""").fetchone()
        found['audit'] = [span['oldest'], span['newest']]
        # The list of work that an erased project keeps. A client may call one of its own the same: the empty state and the fixed digest are what no client can write.
        found['emptied'] = [row['project_id'] for row in c.execute("""SELECT project_id FROM memory.team_work_lists WHERE name='erased' AND canonical_hash=%(blank)s
            UNION SELECT project_id FROM memory.agent_work_lists WHERE name='erased' AND canonical_hash=%(blank)s ORDER BY 1""", {'blank': erasure.BLANK}).fetchall()]
        return found


def _decided(doubtful, erased, kept):
    """What somebody said about the projects in doubt. Of any other one it is refused: a wrong identifier would erase a healthy project for good."""
    strange = sorted((set(erased) | set(kept)) - set(doubtful))
    if strange:
        raise MemoryError('restore_project_not_in_doubt', 'There is no doubt about ' + ', '.join(strange) + ': take that option away', 409)
    return sorted(set(doubtful) - set(erased) - set(kept))


def to_erase(before, now, erased=(), kept=()):
    """The targets of `erase-text` that take away again what is erased `now` and was not in the copy, and the projects that somebody has to decide about.

    A project erased whole loses more than its memories (lists of work, corpora, titles), and only its row of the audit says so. When the audit was pruned since the copy, the empty list that it
    leaves says it too. With neither, a project where something was erased is in doubt: `erased` and `kept` are what whoever restores has decided."""
    done = {tuple(row) for row in before['whole']}
    whole = {row[0] for row in now['whole'] if tuple(row) not in done}
    oldest, newest = now['audit'][0], before['audit'][1]
    pruned = newest is not None and (oldest is None or oldest > newest)
    if pruned:
        whole |= set(now['emptied']) - set(before['emptied'])
    targets = []
    for project, items in now['versions'].items():
        for item, state in items.items():
            new = sorted(set(state['erased']) - set(before['versions'].get(project, {}).get(item, {}).get('erased', ())))
            targets += [{'kind': 'memory', 'project_id': project, 'id': item, 'version': version} for version in (([None] if state['all'] else new) if new else ())]
    known = {tuple(row) for row in before['documents']}
    targets += [{'kind': 'document', 'project_id': project, 'id': document} for project, document in now['documents'] if (project, document) not in known]
    return _with_projects(whole, targets, pruned, erased, kept)


def _with_projects(whole, targets, pruned, erased, kept):
    undecided = _decided({target['project_id'] for target in targets} - whole if pruned else (), erased, kept)
    whole = whole | set(erased)
    return [{'kind': 'project', 'project_id': project} for project in sorted(whole)] + [target for target in targets if target['project_id'] not in whole], undecided


def erasures(store, at=None):
    """What the database in use erased after `at` (always, without it): what the audit says and the events that it erased."""
    with store.transaction() as c:
        since = {'at': at or '-infinity'}
        rows = c.execute("""SELECT happened_at AS at,resource_id::jsonb->'target' AS target FROM memory.audit_events WHERE action=%(what)s AND happened_at>%(at)s::timestamptz ORDER BY id""",
                         {**since, 'what': erasure.AUDIT_ACTION}).fetchall()
        events = c.execute("SELECT id,created_at AS at,project_id,body->>'item_id' AS item,(body->>'version')::integer AS version FROM memory.events WHERE erased_at>%(at)s::timestamptz", since).fetchall()
        documents = [(row['project_id'], row['id']) for row in c.execute('SELECT project_id,id FROM memory.documents WHERE erased_at>%(at)s::timestamptz', since).fetchall()]
        pruned = at is not None and c.execute("SELECT 1 FROM memory.audit_events WHERE action='retention_prune' AND happened_at>%(at)s::timestamptz AND NOT EXISTS (SELECT 1 FROM memory.audit_events o WHERE o.happened_at<=%(at)s::timestamptz) LIMIT 1",
                                              since).fetchone() is not None
    return {'always': at is None, 'rows': [dict(row) for row in rows], 'events': [dict(row) for row in events], 'documents': documents, 'pruned': pruned}


def erased_since(found, restored, erased=(), kept=()):
    """The targets that erase in `restored` what `erasures` found, the projects in doubt, and the versions that cannot be told: their event was pruned, and the same number may be another text here.
    A version is found by its event and the instant it was written. Of another instant, it is the same text when a person or a client wrote it, who sent it again to the second database, and another
    one when it was extracted."""
    with restored.transaction() as c:
        oldest = c.execute("SELECT min(happened_at) AS at FROM memory.audit_events WHERE action<>'retention_prune'").fetchone()['at']
        written = {(row['at'], row['target']) for row in c.execute("SELECT happened_at AS at,(resource_id::jsonb->'target')::text AS target FROM memory.audit_events WHERE action=%s", (erasure.AUDIT_ACTION,)).fetchall()}
        # One that this database has written down as well, or older than all that it remembers, is of before the two went apart: what was written after it stays.
        rows = [row['target'] for row in found['rows'] if (oldest is None or row['at'] > oldest) and (row['at'], _text(c, row['target'])) not in written]
        versions = [{'kind': 'memory', 'project_id': row['project_id'], 'id': row['item'], 'version': row['version']} for row in c.execute("""SELECT e.project_id,e.body->>'item_id' AS item,(e.body->>'version')::integer AS version
            FROM memory.events e JOIN unnest(%s::text[],%s::timestamptz[]) AS f(id,at) ON e.id=f.id
            WHERE e.erased_at IS NULL AND (e.created_at=f.at OR NOT EXISTS (SELECT 1 FROM memory.memory_items i WHERE i.project_id=e.project_id AND i.id=e.body->>'item_id' AND i.parent_item_id IS NOT NULL))
            ORDER BY e.id""",
            ([row['id'] for row in found['events']], [row['at'] for row in found['events']])).fetchall()]
        with_event = {(row['project_id'], row['item'], row['version']) for row in found['events']}
        lost = sorted({(target['project_id'], target['id'], target['version']) for target in rows if target['kind'] == 'memory' and target.get('version') is not None} - with_event)
        untold = [[row['project_id'], row['item_id'], row['version']] for row in c.execute("""SELECT v.project_id,v.item_id,v.version FROM memory.item_versions v
            JOIN unnest(%s::text[],%s::text[],%s::integer[]) AS w(project_id,item_id,version) USING (project_id,item_id,version) WHERE v.body->'payload'->'erased' IS DISTINCT FROM 'true'::jsonb ORDER BY 1,2,3""",
            [list(column) for column in zip(*lost)] or [[], [], []]).fetchall()]
    whole, undecided = {target['project_id'] for target in rows if target['kind'] == 'project'}, []
    if found['always']:
        # A restore that repeats the erasure of a project writes it down again, at another instant: it may be the one that this database has, and what was written after that one is legitimate.
        doubtful = whole & {json.loads(target)['project_id'] for _, target in written if json.loads(target)['kind'] == 'project'}
        undecided, whole, erased, kept = _decided(doubtful, erased, kept), whole - doubtful | set(erased), (), ()
    targets = [{'kind': 'memory', 'project_id': target['project_id'], 'id': target['id'], 'version': None} for target in rows if target['kind'] == 'memory' and target.get('version') is None]
    targets += versions + [{'kind': 'document', 'project_id': project, 'id': document} for project, document in found['documents']]
    targets, more = _with_projects(whole, targets, found['pruned'], erased, kept)
    return targets, undecided + more, [row for row in untold if row[0] not in whole]


def _text(c, target):
    return c.execute('SELECT %s::jsonb::text AS text', (json.dumps(target),)).fetchone()['text']


def erase_again(store, targets):
    """How many of the targets had something to erase. One that this database does not have is nothing to do."""
    if not targets:
        return 0
    with store.transaction() as c:
        admin = c.execute('SELECT id FROM memory.actors WHERE is_admin AND NOT disabled ORDER BY username,id LIMIT 1').fetchone()
    if not admin:
        raise MemoryError('restore_no_admin', 'The copy has no active administrator to erase as', 409)
    erased, actor = 0, {'id': admin['id'], 'credential_type': 'bootstrap'}
    for target in targets:
        try:
            erased += erasure.erase(store, target, actor, REASON, statistics=False)['status'] == 'erased'
        except NotFound:
            continue
    for kind in {target['kind'] for target in targets}:
        erasure.refresh_statistics(store, kind)
    return erased


def withdraw(store, closing, accept_no_admin=False):
    """Close it all in one transaction. It changes nothing when it would leave the portal without an administrator that can sign in, if there was one."""
    with store.transaction() as c:
        had = _administered(c)
        closed = close_access(store, c, closing)
        if had and not _administered(c) and not accept_no_admin:
            raise MemoryError('restore_no_admin', 'No active administrator with a Google identity would be left', 409)
        return closed


def _administered(c):
    return c.execute('SELECT 1 FROM memory.actors a JOIN memory.actor_identities i ON i.actor_id=a.id WHERE a.is_admin AND NOT a.disabled LIMIT 1').fetchone() is not None


def clock(store):
    with store.transaction() as c:
        return c.execute("SELECT to_jsonb(clock_timestamp())#>>'{}' AS now").fetchone()['now']


def missing_users(store, now):
    """How many active users of the other database this one does not have."""
    with store.transaction() as c:
        here = {row['id'] for row in c.execute('SELECT id FROM memory.actors').fetchall()}
    return sum(state['active'] and user not in here for user, state in now['users'].items())
