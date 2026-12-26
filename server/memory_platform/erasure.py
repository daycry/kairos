"""`admin erase-text` (T-15, K-01): take a text out of the database for good, with a rehearsal and an audit.

«Withdraw» only hides a memory. This replaces its text, in every place `erasure_schema.COLUMNS` lists, by a fixed notice, and leaves the rows that keep the rest coherent: the identifier of the event (a
client that sends it again gets its receipt with `erased: true` and stores nothing), the version numbers and the links. What was computed from the text goes away (vectors, fragments, cached
answers), and every hash of it, because the hash of a short text can be guessed.

One table of steps serves the rehearsal and the erasure: each step has ONE condition that says which rows still hold something. The rehearsal counts them in a READ ONLY transaction. The erasure counts
them, changes them and counts them again under the same locks, and nothing is committed unless the second count is zero.

Lock order, the one of the writers it can meet: the project (an ingestion and a write of work hold it `FOR SHARE`), the jobs (the worker locks its job before the memory), the corpora (a query locks its
corpus before the memories) and then the memories or the document. The commands of the operator call this module; there is no route nor tool for it."""
import hashlib
import json
import uuid

from .errors import MemoryError, NotFound
from .privacy import has_sensitive
from .store_common import canonical

AUDIT_ACTION = 'text.erased'
TITLE = 'Texto borrado / Text erased'
CONTENT = 'Un administrador borró este texto. / An administrator erased this text.'
NOTE = {'title': TITLE, 'content': CONTENT, 'erased': True}  # `payload` of an erased memory. `Payload` accepts no `erased` from a client.
BLANK = hashlib.sha256(b'erased').hexdigest()  # what replaces a hash that identifies nothing by itself
EMPTY_STATE = {'fields': {}, 'tasks': {}}
LISTED = 200  # identifiers of each kind in the report and in the audit; the counts are always whole
LOCK_TIMEOUT = '10s'
ATTEMPTS = 3  # of the whole transaction, when PostgreSQL chooses it to break a deadlock

PARAMETERS = {'note': canonical(NOTE), 'blank': BLANK, 'state': canonical(EMPTY_STATE), 'receipt': canonical({'status': 'erased', 'erased': True}),
              'source': canonical({'sha256': hashlib.sha256(CONTENT.encode()).hexdigest()})}  # a published document always has the hash of its content (`content-manifest` checks it)


class Step:
    """Rows of `table` (alias `t`) that still hold something (`where`) and what is done with them: `change` is the SET of an UPDATE, or None to delete them. `before` runs first."""
    def __init__(self, table, where, change=None, before=None):
        self.table, self.name, self.where, self.before = table, f'memory.{table}', where, before
        self.sql = f'DELETE FROM memory.{table} t WHERE {where}' if change is None else f'UPDATE memory.{table} t SET {change} WHERE {where}'
        self.count = f'SELECT count(*) AS n FROM memory.{table} t WHERE {where}'


def _within(item, version, whole):
    """The condition «this version of this memory or document is erased»."""
    return 'true' if whole else f'({item},{version}) IN (SELECT * FROM unnest(%(items)s::text[],%(versions)s::int[]))'


def _mark(item, version):
    """The canonical hash of an erased version: of its identifiers, so two versions never share it, and of nothing that was written."""
    return f"encode(sha256(convert_to('erased:'||%(project)s::text||':'||{item}||':'||({version})::text,'UTF8')),'hex')"


# What stays of an event: who, when and which. `supersedes` is the identifier of the memory it corrected.
_KEPT = ','.join(f"'{name}',t.body->'{name}'" for name in ('event_id', 'project_id', 'item_id', 'version', 'event_type', 'session_id', 'agent_id', 'occurred_at'))
_NOTE_OF = "(%(note)s::jsonb||jsonb_strip_nulls(jsonb_build_object('supersedes',{}->'supersedes')))"
EVENT_BODY = f"jsonb_strip_nulls(jsonb_build_object({_KEPT},'generate',false,'payload',{_NOTE_OF.format('t.body->' + chr(39) + 'payload' + chr(39))}))"
EVENT_RECEIPT = ("jsonb_strip_nulls(jsonb_build_object('event_id',t.receipt->'event_id','item_id',t.receipt->'item_id','version',t.receipt->'version','status','accepted','jobs',t.receipt->'jobs','erased',true))")
WORK_RECEIPT = ("(jsonb_strip_nulls(jsonb_build_object('scope',t.receipt->'scope','project',t.receipt->'project','version',t.receipt->'version','request_id',t.receipt->'request_id',"
                "'updated_by',t.receipt->'updated_by'))||jsonb_build_object('list','erased','hash',%(blank)s::text,'state',%(state)s::jsonb,'erased',true))")


def _document_body(document):
    return f"(%(note)s::jsonb||jsonb_build_object('document_id',{document},'version',t.version,'deleted',true,'source',%(source)s::jsonb))"


def _derived_steps(resource, whole):
    """What a memory and a document have alike: vectors, fragments, receipts and jobs."""
    this = _within('t.item_id', 't.version', whole)
    of_type = 'true' if whole else f"t.resource_type='{resource}'"
    receipts = this if whole or resource == 'document' else f"({this} OR t.receipt->>'derived_item_id'=ANY(%(derived)s))"  # the receipt of an extraction holds the memory it made
    return [
        Step('embedding_chunks', f't.project_id=%(project)s AND {this} AND {of_type}'),
        Step('embeddings', f't.project_id=%(project)s AND {this} AND {of_type}'),
        Step('projection_receipts', f't.project_id=%(project)s AND {receipts} AND (t.receipt<>%(receipt)s::jsonb OR t.canonical_hash<>%(blank)s)', 'receipt=%(receipt)s::jsonb,canonical_hash=%(blank)s'),
        # `superseded` is the code of a version that is no longer there: neither the portal nor `reprocess` offers to try it again, and the worker that runs it finds its lease gone.
        Step('jobs', f"t.project_id=%(project)s AND {this} AND {of_type} AND (t.canonical_hash<>%(blank)s OR t.state NOT IN ('succeeded','failed') OR (t.state='failed' AND t.error_code IS DISTINCT FROM 'superseded'))",
             "canonical_hash=%(blank)s,state=CASE WHEN t.state='succeeded' THEN t.state ELSE 'failed' END,error_code=CASE WHEN t.state='succeeded' THEN t.error_code ELSE 'superseded' END,lease_until=NULL"),
    ]


def _memory_steps(whole):
    event = _within("t.body->>'item_id'", "(t.body->>'version')::int", whole)
    gone, closed = ('true', 'true') if whole else ('t.id=ANY(%(withdrawn)s)', 't.id=ANY(%(closed)s)')
    parent = 't.parent_item_id IS NOT NULL' if whole else _within('t.parent_item_id', 't.parent_version', False)
    version = _within('t.item_id', 't.version', whole)
    payload = _NOTE_OF.format('t.payload')
    return [
        Step('events', f't.project_id=%(project)s AND {event} AND (t.erased_at IS NULL OR t.body<>{EVENT_BODY} OR t.receipt<>{EVENT_RECEIPT})',
             f"body={EVENT_BODY},receipt={EVENT_RECEIPT},canonical_hash={_mark('t.id', '0')},erased_at=COALESCE(t.erased_at,clock_timestamp())"),
        Step('item_versions', f't.project_id=%(project)s AND {version} AND t.body<>{EVENT_BODY}', f"body={EVENT_BODY},canonical_hash={_mark('t.item_id', 't.version')}"),
        Step('memory_items', f't.project_id=%(project)s AND {gone} AND (t.payload<>{payload} OR NOT t.deleted OR ({closed} AND t.erased_at IS NULL))',
             f"payload={payload},canonical_hash={_mark('t.id', 't.version')},deleted=true,search_vector=''::tsvector,search_vector_es=''::tsvector,search_vector_en=''::tsvector,"
             f"parent_hash=CASE WHEN {parent} THEN {_mark('t.parent_item_id', 't.parent_version')} ELSE t.parent_hash END,erased_at=CASE WHEN {closed} THEN COALESCE(t.erased_at,clock_timestamp()) ELSE t.erased_at END"),
    ]


def _corpus_steps(whole):
    if whole:
        of_project = 't.corpus_id IN (SELECT id FROM memory.agent_corpora WHERE project_id=%(project)s)'
        return [Step('corpus_answers', 't.project_id=%(project)s'), Step('agent_corpus_queries', of_project), Step('agent_corpus_entries', of_project), Step('agent_corpora', 't.project_id=%(project)s')]
    entry = f"SELECT 1 FROM memory.agent_corpus_entries e WHERE e.corpus_id=k.id AND {_within('e.item_id', 'e.version', False)}"
    return [
        # A generated answer does not say which memories the model read. It is clean only when its generation is the current one and that generation holds nothing erased; any other goes whole.
        Step('corpus_answers', f"""t.project_id=%(project)s AND t.state<>'no_evidence' AND (t.question<>'' OR t.result IS NOT NULL) AND NOT EXISTS(SELECT 1 FROM memory.agent_corpora k
              WHERE k.id=t.corpus_id AND k.version=t.generation AND k.canonical_hash=t.generation_hash AND NOT EXISTS({entry}))""",
             "question='',result=NULL,request_hash=%(blank)s,generation_hash=%(blank)s,state='invalidated',error_code='corpus_answer_invalidated',finished_at=COALESCE(t.finished_at,clock_timestamp())"),
        Step('agent_corpus_queries', f"""t.corpus_id IN (SELECT id FROM memory.agent_corpora WHERE project_id=%(project)s) AND EXISTS(SELECT 1 FROM
              jsonb_array_elements(CASE WHEN jsonb_typeof(t.result->'items')='array' THEN t.result->'items' ELSE '[]'::jsonb END) AS x(item) WHERE {_within("x.item->>'id'", "(x.item->>'version')::int", False)})"""),
        Step('agent_corpora', f"t.project_id=%(project)s AND t.canonical_hash<>%(blank)s AND EXISTS({entry.replace('k.id', 't.id')})",
             'canonical_hash=%(blank)s,primed_hash=NULL,primed_version=NULL'),  # it already had to be rebuilt: one of its memories is gone
        Step('agent_corpus_entries', f"t.corpus_id IN (SELECT id FROM memory.agent_corpora WHERE project_id=%(project)s) AND {_within('t.item_id', 't.version', False)} AND t.canonical_hash<>%(blank)s", 'canonical_hash=%(blank)s'),
    ]


def _document_steps(whole):
    of, version = ('true', 'true') if whole else ('t.id=ANY(%(items)s)', _within('t.document_id', 't.version', False))
    return [
        Step('document_versions', f"t.project_id=%(project)s AND {version} AND t.body<>{_document_body('t.document_id')}", f"body={_document_body('t.document_id')},canonical_hash={_mark('t.document_id', 't.version')}"),
        Step('documents', f"t.project_id=%(project)s AND {of} AND (t.erased_at IS NULL OR NOT t.deleted OR t.body<>{_document_body('t.id')})",
             f"body={_document_body('t.id')},canonical_hash={_mark('t.id', 't.version')},deleted=true,erased_at=COALESCE(t.erased_at,clock_timestamp())"),
    ]


def _work_steps():
    """Lists of work: the requests stay (a retry gets its receipt), all under one empty list called `erased`, because the name of a list is text as well."""
    steps, blanks = [], {
        'agent': """INSERT INTO memory.agent_work_lists(project_id,actor_id,name,version,canonical_hash,state,archived_at)
          SELECT DISTINCT ON (project_id,actor_id) project_id,actor_id,'erased',1,%(blank)s,%(state)s::jsonb,clock_timestamp() FROM memory.agent_work_lists WHERE project_id=%(project)s ORDER BY project_id,actor_id
          ON CONFLICT(project_id,actor_id,name) DO UPDATE SET canonical_hash=EXCLUDED.canonical_hash,state=EXCLUDED.state,archived_at=EXCLUDED.archived_at""",
        'team': """INSERT INTO memory.team_work_lists(project_id,updated_by,name,version,canonical_hash,state,archived_at)
          SELECT DISTINCT ON (project_id) project_id,updated_by,'erased',1,%(blank)s,%(state)s::jsonb,clock_timestamp() FROM memory.team_work_lists WHERE project_id=%(project)s ORDER BY project_id,updated_at DESC
          ON CONFLICT(project_id,name) DO UPDATE SET canonical_hash=EXCLUDED.canonical_hash,state=EXCLUDED.state,archived_at=EXCLUDED.archived_at,updated_credential=NULL"""}
    for prefix, blank in blanks.items():
        lists = prefix + '_work_lists'
        steps += [Step(f'{prefix}_work_entries', f"t.project_id=%(project)s AND (t.list_name<>'erased' OR t.fields<>'{{}}'::jsonb OR t.receipt<>{WORK_RECEIPT})",
                       f"list_name='erased',fields='{{}}'::jsonb,request_hash=%(blank)s,receipt={WORK_RECEIPT}", before=blank),
                  Step(lists, "t.project_id=%(project)s AND (t.name<>'erased' OR t.state<>%(state)s::jsonb)")]
    return steps


STEPS = {
    'memory': _corpus_steps(False) + _derived_steps('item', False) + _memory_steps(False),
    'document': _derived_steps('document', False) + _document_steps(False),
    'project': (_corpus_steps(True) + _derived_steps('item', True) + _memory_steps(True) + _document_steps(True) + _work_steps() + [
        Step('audit_events', "t.project_id=%(project)s AND t.resource_id IS NOT NULL AND (t.action LIKE 'work.%%' OR t.action LIKE 'team.work.%%' OR t.action='corpus.answer.reserved')", 'resource_id=NULL'),
        Step('projects', 't.id=%(project)s AND t.title<>t.id', 'title=t.id')]),
}


def _versions(c, project, item):
    """`[(version, the version of its parent it was extracted from)]`. One that a person wrote over an extracted one follows the one before."""
    rows = c.execute("SELECT version,body->'payload'->'provenance'->>'parent_version' AS source FROM memory.item_versions WHERE project_id=%s AND item_id=%s ORDER BY version", (project, item)).fetchall()
    found, source = [], None
    for row in rows:
        source = int(row['source']) if (row['source'] or '').isdecimal() else source
        found.append((row['version'], source))
    return found


def _closure(c, project, item, only=None):
    """`{memory: versions}` of the memory and of what was extracted from those versions, however far. An extraction read the version of its job or a later one, so one made for an earlier version
    may have read the erased one: it goes as well. One made for a later version could not."""
    found, waiting = {}, [(item, None if only is None else {only})]
    while waiting:
        current, versions = waiting.pop()
        if versions is None:
            versions = {version for version, _ in _versions(c, project, current)}
            versions |= {row['version'] for row in c.execute('SELECT version FROM memory.memory_items WHERE project_id=%s AND id=%s', (project, current)).fetchall()}
        if versions <= found.get(current, set()):
            continue
        found[current] = found.get(current, set()) | versions
        for child in c.execute('SELECT id FROM memory.memory_items WHERE project_id=%s AND parent_item_id=%s ORDER BY id', (project, current)).fetchall():
            read = {version for version, source in _versions(c, project, child['id']) if source is None or source <= max(versions)}
            if read:
                waiting.append((child['id'], read))
    return found


def _plan(c, target):
    """What the target reaches now: the parameters of the steps and what the report says of it."""
    kind, project, item, version = target['kind'], target['project_id'], target.get('id'), target.get('version')
    if not c.execute('SELECT 1 FROM memory.projects WHERE id=%s', (project,)).fetchone():
        raise NotFound()
    plan = {'steps': kind, 'values': {**PARAMETERS, 'project': project}, 'touched': [], 'report': {}}
    if kind == 'project':
        return plan
    if kind == 'document':
        versions = {row['version'] for row in c.execute('SELECT version FROM memory.documents WHERE project_id=%s AND id=%s UNION SELECT version FROM memory.document_versions WHERE project_id=%s AND document_id=%s',
                                                        (project, item, project, item)).fetchall()}
        if not versions:
            raise NotFound()
        plan['values'].update(items=[item] * len(versions), versions=sorted(versions))
        plan['report'] = {'documents': [{'id': item, 'versions': sorted(versions)}]}
        return plan
    row = c.execute('SELECT version,superseded_by,parent_item_id FROM memory.memory_items WHERE project_id=%s AND id=%s', (project, item)).fetchone()
    own = {number for number, _ in _versions(c, project, item)}
    if not row or version is not None and version not in own:
        raise NotFound()
    reached = _closure(c, project, item, version)
    current = {found['id']: found['version'] for found in c.execute('SELECT id,version FROM memory.memory_items WHERE project_id=%s AND id=ANY(%s)', (project, list(reached))).fetchall()}
    withdrawn = sorted(found for found, versions in reached.items() if current[found] in versions)
    pairs = sorted((found, number) for found, versions in reached.items() for number in versions)
    derived = sorted(set(reached) - {item})
    plan['touched'] = sorted({*reached, *([row['parent_item_id']] if row['parent_item_id'] else [])})
    plan['values'].update(items=[found for found, _ in pairs], versions=[number for _, number in pairs], withdrawn=withdrawn, closed=[item] if item in withdrawn else [], derived=sorted(reached))
    texts = c.execute("SELECT version FROM memory.item_versions WHERE project_id=%s AND item_id=%s AND NOT version=ANY(%s) AND body->'payload'->'erased' IS NULL ORDER BY version", (project, item, sorted(reached[item]))).fetchall()
    replaced = c.execute('SELECT id FROM memory.memory_items WHERE project_id=%s AND superseded_by=%s ORDER BY id LIMIT %s', (project, item, LISTED)).fetchall()
    plan['report'] = {'memories': [{'id': found, 'versions': sorted(reached[found]), 'withdrawn': found in withdrawn, 'extracted': found in derived} for found in [item, *derived]][:LISTED],
                      'not_included': {'versions': [found['version'] for found in texts], 'replaced': [found['id'] for found in replaced], 'replaced_by': row['superseded_by'], 'extracted_from': row['parent_item_id']}}
    return plan


def _counts(c, plan):
    found = {}
    for step in STEPS[plan['steps']]:
        found[step.table] = c.execute(step.count, plan['values']).fetchone()['n']
    return found


def _event_ids(c, plan):
    step = next((step for step in STEPS[plan['steps']] if step.table == 'events'), None)
    return [row['id'] for row in c.execute(f'SELECT t.id FROM memory.events t WHERE {step.where} ORDER BY t.id LIMIT {LISTED}', plan['values']).fetchall()] if step else []


def _lock(c, plan):
    """Every row a writer could be holding or could take meanwhile. The project is locked already."""
    items = plan['values'].get('items') if plan['steps'] == 'document' else plan['touched']
    chosen = {'project': plan['values']['project'], 'whole': plan['steps'] == 'project', 'items': items or []}
    c.execute('SELECT count(*) FROM (SELECT 1 FROM memory.jobs WHERE project_id=%(project)s AND (%(whole)s OR item_id=ANY(%(items)s)) ORDER BY id FOR UPDATE) locked', chosen)
    if plan['steps'] != 'document':
        c.execute('SELECT count(*) FROM (SELECT 1 FROM memory.agent_corpora WHERE project_id=%(project)s ORDER BY id FOR UPDATE) locked', chosen)
        c.execute('SELECT count(*) FROM (SELECT 1 FROM memory.memory_items WHERE project_id=%(project)s AND (%(whole)s OR id=ANY(%(items)s)) ORDER BY id FOR UPDATE) locked', chosen)
    if plan['steps'] != 'memory':
        c.execute('SELECT count(*) FROM (SELECT 1 FROM memory.documents WHERE project_id=%(project)s AND (%(whole)s OR id=ANY(%(items)s)) ORDER BY id FOR UPDATE) locked', chosen)


def _report(status, target, plan, counts, events):
    rows = {table: n for table, n in counts.items() if n}
    mixed = {table: rows[table] for table in ('corpus_answers', 'agent_corpus_queries') if table in rows}
    return {'status': status, 'target': {name: value for name, value in target.items() if value is not None}, 'rows': rows, 'events': events, **plan['report'],
            **({'erased_whole': mixed} if mixed else {}),  # made from several memories: the erased one cannot be taken out of them
            **({'vacuum': 'VACUUM (FULL, ANALYZE) ' + ', '.join(sorted(step.name for step in STEPS[plan['steps']] if step.table in rows))} if rows else {})}


def resolve(store, *, project=None, event=None, memory=None, version=None, document=None, whole_project=False):
    """The target of the options of the command. An event is the version of the memory it made."""
    def identifier(value):
        try:
            return str(uuid.UUID(value))
        except ValueError:
            raise MemoryError('invalid_id', 'Not an identifier', 422) from None
    if event is not None:
        with store.transaction() as c:
            row = c.execute("SELECT project_id,body->>'item_id' AS item,(body->>'version')::int AS version FROM memory.events WHERE id=%s", (identifier(event),)).fetchone()
        if not row or project not in (None, row['project_id']):
            raise NotFound()
        return {'kind': 'memory', 'project_id': row['project_id'], 'id': row['item'], 'version': row['version']}
    if memory is not None:
        return {'kind': 'memory', 'project_id': project, 'id': identifier(memory), 'version': version}
    if document is not None:
        return {'kind': 'document', 'project_id': project, 'id': identifier(document)}
    if not whole_project:
        raise MemoryError('invalid_target', 'Nothing to erase was named', 422)
    return {'kind': 'project', 'project_id': project}


def rehearse(store, target):
    """What `erase` would do, in a transaction that cannot write."""
    with store.transaction() as c:
        c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        plan = _plan(c, target)
        counts = _counts(c, plan)
        return _report('dry_run' if any(counts.values()) else 'nothing_to_erase', target, plan, counts, _event_ids(c, plan))


def checked_reason(reason):
    reason = ' '.join((reason or '').split())
    if not 3 <= len(reason) <= 300:
        raise MemoryError('invalid_reason', 'The reason needs between 3 and 300 characters', 422)
    if has_sensitive(reason):
        raise MemoryError('invalid_reason', 'The reason looks like it holds a secret, and the audit keeps it', 422)
    return reason


def erase(store, target, actor, reason):
    """Erase for good, in one transaction that ends whole or changes nothing. `actor` is the administrator who answers for it."""
    from psycopg import errors
    reason = checked_reason(reason)
    for attempt in range(ATTEMPTS):
        try:
            return _erase(store, target, actor, reason)
        except errors.DeadlockDetected:
            if attempt == ATTEMPTS - 1:
                raise MemoryError('erase_busy', 'Other writers hold these rows', 409) from None
        except errors.LockNotAvailable:
            raise MemoryError('erase_busy', 'Other writers hold these rows', 409) from None


def _erase(store, target, actor, reason):
    with store.transaction() as c:
        store._global_admin(c, actor)
        c.execute("SELECT set_config('lock_timeout',%s,true)", (LOCK_TIMEOUT,))
        # Not FOR UPDATE: the worker writes vectors of other memories meanwhile, and their foreign key takes FOR KEY SHARE.
        c.execute('SELECT 1 FROM memory.projects WHERE id=%s FOR NO KEY UPDATE', (target['project_id'],))
        plan = _plan(c, target)
        while True:  # an extraction that ended while the jobs were being locked may have added a memory: with its job locked, no other can
            _lock(c, plan)
            again = _plan(c, target)
            if set(again['touched']) <= set(plan['touched']):
                plan = again
                break
            plan = again
        counts, events = _counts(c, plan), _event_ids(c, plan)
        report = _report('erased' if any(counts.values()) else 'nothing_to_erase', target, plan, counts, events)
        if not any(counts.values()):
            return report
        for step in STEPS[plan['steps']]:
            if step.before:
                c.execute(step.before, plan['values'])
            c.execute(step.sql, plan['values'])
        left = {table: n for table, n in _counts(c, plan).items() if n}
        if left:
            raise RuntimeError('Rows still hold the text: ' + ', '.join(sorted(left)))  # rolls everything back
        details = {'target': report['target'], 'rows': report['rows'], 'reason': reason}
        if target['kind'] != 'project':  # of a project its identifier and the counts say it all
            details.update({name: report[name] for name in ('events', 'memories', 'documents') if name in report})
        store._audit(c, actor, AUDIT_ACTION, target['project_id'], json.dumps(details, sort_keys=True, ensure_ascii=False, separators=(',', ':')))
        return report
