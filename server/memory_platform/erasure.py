"""`admin erase-text` (T-15, K-01): take a text out of the database for good, with a rehearsal and an audit.

«Withdraw» only hides a memory. This replaces its text, in every place `erasure_schema.COLUMNS` lists, by a fixed notice, and leaves the rows that keep the rest coherent: the identifier of the event (a
client that sends it again gets its receipt with `erased: true` and stores nothing), the version numbers and the links. What was computed from the text goes away (vectors, fragments, cached
answers), and every hash of it, because the hash of a short text can be guessed. What a PERSON wrote over an extracted memory is not computed from it: it stays, and the report names it.
A version of a person with the same text as an extracted one (a validation) is not written by anybody: it goes with it.

One table of steps serves the rehearsal and the erasure: each step has ONE condition that says which rows still hold something. The rehearsal counts them in a READ ONLY transaction. The erasure counts
them, changes them and counts them again under the same locks, and nothing is committed unless the second count is zero.

Lock order, the one of the writers it can meet: the project (an ingestion and a write of work hold it `FOR SHARE`), the jobs (the worker locks its job before the memory), the corpora (a query locks its
corpus before the memories) and then the memories or the document. A publication and a corpus being built hold the project `FOR SHARE` too, so nothing new appears after the lock. The commands of the
operator call this module; there is no route nor tool for it."""
import contextlib
import hashlib
import json
import re
import threading
import unicodedata
import uuid

from . import observability
from .auth_scope import savepoint
from .erasure_schema import COLUMNS, HASH, TEXT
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
WAIT = '2s'  # what a writer waits for the erasure before it is told to try again (`_short_waits`)
WATCH = 0.25  # seconds between two looks at who waits
STATISTICS_TIMEOUT = '10s'  # to lock a table whose statistics are refreshed
RARE = 20  # a word that at least so many of the erased texts hold gives none of them away
# Words of an ordinary reason, without accents. They say nothing of the text even when it has them; any other word of the reason that the text holds is refused.
COMMON = frozenset("""about accident accidentally address agent agente antigua antiguo asked azar because been belongs borra borrado borramos borrar borre capture captura captured city client cliente clientes
 clients company compania confidencial confidential contains contenia content contenido contract contrasena contrasenas contrato correo credencial credenciales credential credentials customer customers data
 dato datos dejo delete deleted derecho desde direccion document documento documentos documents ella ello email empleado employee empresa entro eran erase erased erasure error esta estaba estar este esto exposed
 expuesta expuesto filtrada filtrado form from gdpr guardada guardado guardo habia have held hold holds incidencia incident informacion information inside into keys know law leaked left legal lopd mail
 memoria memorias memories memory message mensaje mistake name nombre nota notas note notes numero number olvido para passport password passwords pedido persona personal personales personas people person petition
 peticion phone pide pidio policy politica porque private privacidad privacy privada privado project proyecto prueba request requested review revision right salio saved secret secreto secretos secrets security
 seguridad session sesion shared solicita solicito solicitud stored supresion telefono telephone tenia test text texto textos that there they this token tokens user usuario usuarios version was wants with wrong
 written wrote""".split())

PARAMETERS = {'note': canonical(NOTE), 'blank': BLANK, 'state': canonical(EMPTY_STATE), 'receipt': canonical({'status': 'erased', 'erased': True}),
              'source': canonical({'sha256': hashlib.sha256(CONTENT.encode()).hexdigest()})}  # a published document always has the hash of its content (`content-manifest` checks it)


class Step:
    """Rows of `table` (alias `t`) that still hold something (`where`) and what is done with them: `change` is the SET of an UPDATE, or None to delete them. `before` runs first.
    `may_arrive`: rows without any text that nothing stops meanwhile: they go with the rest, but alone they are not a reason to erase (`_counts`)."""
    def __init__(self, table, where, change=None, before=None, may_arrive=False):
        self.table, self.name, self.where, self.before, self.may_arrive = table, f'memory.{table}', where, before, may_arrive
        self.sql = f'DELETE FROM memory.{table} t WHERE {where}' if change is None else f'UPDATE memory.{table} t SET {change} WHERE {where}'
        self.count = f'SELECT count(*) AS n FROM memory.{table} t WHERE {where}'
        self.analyze, self.holds_rows = f'ANALYZE memory.{table}', f'SELECT 1 FROM memory.{table} LIMIT 1'


def _within(item, version, whole):
    """The condition «this version of this memory or document is erased»."""
    return 'true' if whole else f'({item},{version}) IN (SELECT * FROM unnest(%(items)s::text[],%(versions)s::int[]))'


def _mark(item, version):
    """The canonical hash of an erased version: of its identifiers, so two versions never share it, and of nothing that was written."""
    return f"encode(sha256(convert_to('erased:'||%(project)s::text||':'||{item}||':'||({version})::text,'UTF8')),'hex')"


# What stays of an event: who, when and which. `supersedes` is the identifier of the memory it corrected, and `restored_from` the version a recovery copied: without it the chain of copies is lost.
_KEPT = ','.join(f"'{name}',t.body->'{name}'" for name in ('event_id', 'project_id', 'item_id', 'version', 'event_type', 'session_id', 'agent_id', 'occurred_at', 'restored_from'))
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
    # A memory and a document may have the same identifier, and only the job of a receipt says which of the two it is of.
    receipts = 'true' if whole else f"{this} AND EXISTS(SELECT 1 FROM memory.jobs j WHERE j.id=t.job_id AND j.resource_type='{resource}')"
    if resource == 'item' and not whole:  # the receipt of an extraction is of the source and holds the memory it made: it goes with either, and not with another version of them
        receipts = (f"({receipts} OR t.destination='extract' AND (t.receipt->>'derived_item_id'=ANY(%(emptied)s) OR t.receipt->>'derived_item_id'=ANY(%(derived)s) "
                    "AND (t.item_id,t.version) IN (SELECT * FROM unnest(%(sources)s::text[],%(source_versions)s::int[]))))")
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
    linked = f"({parent} AND t.parent_hash<>{_mark('t.parent_item_id', 't.parent_version')})"  # the link to the source keeps the hash of the source
    # What a person wrote over an extracted memory: its text stays, but it is withdrawn with its source, as withdrawing the source does.
    followers = [] if whole else [Step('memory_items', f't.project_id=%(project)s AND NOT {gone} AND ({linked} OR {parent} AND NOT t.deleted)', f"deleted=true,parent_hash={_mark('t.parent_item_id', 't.parent_version')}")]
    version = _within('t.item_id', 't.version', whole)
    payload = _NOTE_OF.format('t.payload')
    return followers + [
        Step('events', f't.project_id=%(project)s AND {event} AND (t.erased_at IS NULL OR t.body<>{EVENT_BODY} OR t.receipt<>{EVENT_RECEIPT})',
             f"body={EVENT_BODY},receipt={EVENT_RECEIPT},canonical_hash={_mark('t.id', '0')},erased_at=COALESCE(t.erased_at,clock_timestamp())"),
        Step('item_versions', f't.project_id=%(project)s AND {version} AND t.body<>{EVENT_BODY}', f"body={EVENT_BODY},canonical_hash={_mark('t.item_id', 't.version')}"),
        Step('memory_items', f't.project_id=%(project)s AND {gone} AND (t.payload<>{payload} OR NOT t.deleted OR {linked} OR ({closed} AND t.erased_at IS NULL))',
             f"payload={payload},canonical_hash={_mark('t.id', 't.version')},deleted=true,search_vector=''::tsvector,search_vector_es=''::tsvector,search_vector_en=''::tsvector,"
             f"parent_hash=CASE WHEN {parent} THEN {_mark('t.parent_item_id', 't.parent_version')} ELSE t.parent_hash END,erased_at=CASE WHEN {closed} THEN COALESCE(t.erased_at,clock_timestamp()) ELSE t.erased_at END"),
    ]


def _corpus_steps(whole):
    if whole:
        of_project = 't.corpus_id IN (SELECT id FROM memory.agent_corpora WHERE project_id=%(project)s)'
        return [Step('corpus_answers', 't.project_id=%(project)s'), Step('agent_corpus_queries', of_project), Step('agent_corpus_entries', of_project), Step('agent_corpora', 't.project_id=%(project)s')]
    entry = f"SELECT 1 FROM memory.agent_corpus_entries e WHERE e.corpus_id=k.id AND {_within('e.item_id', 'e.version', False)}"
    held = f"EXISTS({entry.replace('k.id', 't.id')})"
    # `pending`: an erasure takes every earlier generation with it, because nobody knows what it held. What is erased already is in none of the later ones, and they stay.
    return [
        # A generated answer does not say which memories the model read. It is clean only when its generation is the current one and that generation holds nothing erased; any other goes whole, with
        # its question (also the one that found nothing) and the hash of its generation, which confirms a guess of the only text that is missing. The same for a query.
        Step('corpus_answers', f"""t.project_id=%(project)s AND %(pending)s AND (t.question<>'' OR t.result IS NOT NULL OR t.request_hash<>%(blank)s OR t.generation_hash<>%(blank)s) AND NOT EXISTS(SELECT 1 FROM memory.agent_corpora k
              WHERE k.id=t.corpus_id AND k.version=t.generation AND k.canonical_hash=t.generation_hash AND NOT EXISTS({entry}))""",
             "question='',result=NULL,request_hash=%(blank)s,generation_hash=%(blank)s,state='invalidated',error_code='corpus_answer_invalidated',finished_at=COALESCE(t.finished_at,clock_timestamp())"),
        Step('agent_corpus_queries', f"""t.corpus_id IN (SELECT id FROM memory.agent_corpora WHERE project_id=%(project)s) AND %(pending)s AND NOT EXISTS(SELECT 1 FROM memory.agent_corpora k
              WHERE k.id=t.corpus_id AND k.canonical_hash=t.result->'corpus'->>'hash' AND NOT EXISTS({entry}))"""),
        # With one of its memories gone it already had to be rebuilt. `primed_hash` may be of an earlier generation: then it was not primed any more.
        Step('agent_corpora', f"t.project_id=%(project)s AND ((t.canonical_hash<>%(blank)s AND {held}) OR (%(pending)s AND t.primed_hash<>t.canonical_hash))",
             f'canonical_hash=CASE WHEN {held} THEN %(blank)s ELSE t.canonical_hash END,primed_hash=NULL,primed_version=NULL'),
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
    'memory': _corpus_steps(False) + _derived_steps('item', False) + _memory_steps(False) + [Step(table, 't.project_id=%(project)s AND t.item_id=ANY(%(unused)s)') for table in ('item_usage', 'review_queue')],
    'document': _derived_steps('document', False) + _document_steps(False),
    'project': (_corpus_steps(True) + _derived_steps('item', True) + _memory_steps(True) + _document_steps(True) + _work_steps() + [
        Step('audit_events', "t.project_id=%(project)s AND t.resource_id IS NOT NULL AND (t.action LIKE 'work.%%' OR t.action LIKE 'team.work.%%' OR t.action='corpus.answer.reserved')", 'resource_id=NULL'),
        Step('projects', 't.id=%(project)s AND t.title<>t.id', 'title=t.id'),
        Step('item_usage', 't.project_id=%(project)s'), Step('review_queue', 't.project_id=%(project)s'), Step('usage_batches', 't.project_id=%(project)s', may_arrive=True)]),
}


def _versions(c, project, item):
    """The versions of a memory: `extracted` when Kairos made it (with `source`, the version of the source it was made for), `erased` when its text is gone already. A person wrote the rest: an ingestion
    accepts no `provenance`."""
    return c.execute("""SELECT version,CASE WHEN jsonb_typeof(body->'payload'->'provenance'->'parent_version')='number' THEN (body->'payload'->'provenance'->>'parent_version')::int END AS source,
        CASE WHEN jsonb_typeof(body->'restored_from')='number' THEN (body->>'restored_from')::int END AS restored_from,body->>'event_type' AS event_type,
        COALESCE(jsonb_typeof(body->'payload'->'provenance')='object',false) AS extracted,COALESCE(body->'payload'->'erased'='true'::jsonb,false) AS erased
        FROM memory.item_versions WHERE project_id=%s AND item_id=%s ORDER BY version""", (project, item)).fetchall()


def _wrote(payload):
    """The text of a version, without its spacing, and its facts. The rest (state, evidence, tags, category, source) says something about the text."""
    return ([' '.join(str(payload.get(name) or '').split()) for name in ('title', 'content', 'problem', 'correction')],
            [{name: value for name, value in fact.items() if value is not None} for fact in payload.get('facts') or []], payload.get('structured') or None)


def _linked(history, versions):
    """`versions` and what the trash ties to them: a copy that a recovery made and the version it copied, both ways, and the withdrawal that was put on top of one of them, which may hold its
    title (and not the other way round)."""
    while True:
        found = set(versions)
        for row in (*history, *reversed(history)):  # both ways: a chain of copies is followed whole in one pass, from either end
            if row['restored_from'] is not None and (row['version'] in found or row['restored_from'] in found):
                found |= {row['version'], row['restored_from']}
            if row['event_type'] == 'delete' and row['version'] - 1 in found:
                found.add(row['version'])
        if found == versions:
            return versions
        versions = found


def _with_same_text(c, project, item, versions):
    """`versions`, what `_linked` adds and every other version of the memory that says what an extracted one of them says, until nothing more is added. Whoever validates an extracted memory sends
    its text again, perhaps with fewer facts."""
    history = _versions(c, project, item)
    while True:
        found = _same_as_extracted(c, project, item, history, _linked(history, versions))
        if found == versions:
            return versions
        versions = found


def _same_as_extracted(c, project, item, history, versions):
    if not any(row['extracted'] and row['version'] in versions for row in history) or all(row['erased'] or row['version'] in versions for row in history):
        return versions
    wrote = {row['version']: _wrote(row['payload']) for row in c.execute("SELECT version,body->'payload' AS payload FROM memory.item_versions WHERE project_id=%s AND item_id=%s", (project, item)).fetchall()}
    made = [wrote[row['version']] for row in history if row['extracted'] and row['version'] in versions]

    def same(version):
        text, facts, structured = wrote[version]
        return any(text == other and all(fact in known for fact in facts) and structured in (None, document) for other, known, document in made)
    return versions | {row['version'] for row in history if not row['erased'] and row['version'] not in versions and same(row['version'])}


def _closure(c, project, item, only=None):
    """`{memory: versions}` of the memory and of what Kairos extracted from those versions, however far. An extraction read the version of its job or a later one, so one made for an earlier version may
    have read the erased one: it goes as well. One made for a later version could not. What a person wrote over an extracted version is not reached, unless it is
    the same text: `_plan` names it."""
    found, waiting = {}, [(item, None if only is None else {only})]
    while waiting:
        current, versions = waiting.pop()
        if versions is None:
            versions = {row['version'] for row in _versions(c, project, current)}
            versions |= {row['version'] for row in c.execute('SELECT version FROM memory.memory_items WHERE project_id=%s AND id=%s', (project, current)).fetchall()}
        versions = _with_same_text(c, project, current, versions)
        if versions <= found.get(current, set()):
            continue
        found[current] = found.get(current, set()) | versions
        for child in c.execute('SELECT id FROM memory.memory_items WHERE project_id=%s AND parent_item_id=%s ORDER BY id', (project, current)).fetchall():
            read = {row['version'] for row in _versions(c, project, child['id']) if row['erased'] or row['extracted'] and (row['source'] is None or row['source'] <= max(versions))}
            if read:
                waiting.append((child['id'], read))
    return found


def _not_included(c, project, item, history, reached):
    """What stays and may repeat the text, of EVERY memory the erasure reaches: their other versions, and the memories that corrected them or that they corrected, also when a later version of the
    corrected one broke the link."""
    ids = sorted(reached)
    with_text = "EXISTS(SELECT 1 FROM memory.item_versions h WHERE h.project_id=%(project)s AND h.item_id={} AND h.body->'payload'->'erased' IS NULL)"
    pairs = c.execute(f"""SELECT DISTINCT old,new FROM (SELECT id AS old,superseded_by AS new FROM memory.memory_items WHERE project_id=%(project)s AND superseded_by IS NOT NULL
            UNION SELECT body->'payload'->>'supersedes',item_id FROM memory.item_versions WHERE project_id=%(project)s AND body->'payload'->>'supersedes' IS NOT NULL) p
        WHERE (old=ANY(%(ids)s) AND NOT new=ANY(%(ids)s) AND {with_text.format('new')}) OR (new=ANY(%(ids)s) AND NOT old=ANY(%(ids)s) AND {with_text.format('old')})
        ORDER BY old,new LIMIT {LISTED}""", {'project': project, 'ids': ids}).fetchall()
    return {'versions': [{'id': found, 'version': row['version'], 'extracted': row['extracted']} for found in ids for row in history[found] if row['version'] not in reached[found] and not row['erased']][:LISTED],
            'replaced': [{'id': pair['old'], 'replaced_by': pair['new']} for pair in pairs if pair['new'] in reached],
            'replaced_by': [{'id': pair['new'], 'replaces': pair['old']} for pair in pairs if pair['old'] in reached],
            'extracted_from': c.execute('SELECT parent_item_id FROM memory.memory_items WHERE project_id=%s AND id=%s', (project, item)).fetchone()['parent_item_id']}


def _withdrawal_named(history, item, version, reached):
    """The warning of the report when the version asked for is a withdrawal (the trash gives that one) and the version under it keeps its text: erasing it does not take the memory away."""
    rows = {row['version']: row for row in history}
    under = None if version is None or rows[version]['event_type'] != 'delete' else rows.get(version - 1)
    if not under or under['erased'] or under['version'] in reached:
        return {}
    return {'text_left': {'id': item, 'version': under['version']},
            'warning': f'WARNING: version {version} is a withdrawal. Erasing it does NOT erase the text of the memory, which stays in version {under["version"]} and in the history. '
                       'To erase what is in the trash, run --memory without --version.'}


def _plan(c, target):
    """What the target reaches now: the parameters of the steps and what the report says of it."""
    c.execute('SET LOCAL jit=off')  # for the whole transaction: with many memories, to compile the statements took most of the time of each erasure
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
    row = c.execute('SELECT parent_item_id FROM memory.memory_items WHERE project_id=%s AND id=%s', (project, item)).fetchone()
    if not row or version is not None and version not in {found['version'] for found in _versions(c, project, item)}:
        raise NotFound()
    reached = _closure(c, project, item, version)
    history = {found: _versions(c, project, found) for found in reached}
    current = {found['id']: found for found in c.execute('SELECT id,version,deleted,parent_item_id,parent_version FROM memory.memory_items WHERE project_id=%s AND id=ANY(%s)', (project, list(reached))).fetchall()}
    withdrawn = sorted(found for found, versions in reached.items() if current[found]['version'] in versions)
    following = {found for found, row in current.items() if row['parent_version'] in reached.get(row['parent_item_id'], ())}  # they follow an erased version of their source
    pairs = sorted((found, number) for found, versions in reached.items() for number in versions)
    sources = sorted({(current[found]['parent_item_id'], row['source']) for found in reached for row in history[found] if row['version'] in reached[found] and row['source'] is not None})
    plan['touched'] = sorted({*reached, *([row['parent_item_id']] if row['parent_item_id'] else [])})
    plan['values'].update(items=[found for found, _ in pairs], versions=[number for _, number in pairs], withdrawn=withdrawn, closed=[item] if item in withdrawn else [], derived=sorted(reached),
                          # Whose use goes: what this withdraws and what was withdrawn before. An old version of what goes on takes nothing.
                          unused=sorted(found for found, row in current.items() if row['deleted'] or found in withdrawn or found in following),
                          emptied=[found for found in sorted(reached) if {row['version'] for row in history[found]} <= reached[found]],
                          sources=[found for found, _ in sources], source_versions=[number for _, number in sources],
                          pending=any(not history[found] or any(not row['erased'] and row['version'] in reached[found] for row in history[found]) for found in reached))
    plan['report'] = {'memories': [{'id': found, 'versions': sorted(reached[found]), 'withdrawn': found in withdrawn or found in following, 'extracted': found != item}
                                   for found in [item, *sorted(set(reached) - {item})]][:LISTED],
                      'not_included': _not_included(c, project, item, history, reached), **_withdrawal_named(history[item], item, version, reached[item])}
    return plan


def _counts(c, plan):
    found = {}
    for step in STEPS[plan['steps']]:
        found[step.table] = found.get(step.table, 0) + c.execute(step.count, plan['values']).fetchone()['n']
    arriving = {step.table for step in STEPS[plan['steps']] if step.may_arrive}
    # With only those there is nothing to erase: the same command again has to end.
    return found if any(n for table, n in found.items() if table not in arriving) else dict.fromkeys(found, 0)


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
            **({'vacuum': 'VACUUM (FULL, ANALYZE) ' + ', '.join([*sorted({step.name for step in STEPS[plan['steps']] if step.table in rows}), 'pg_catalog.pg_statistic'])} if rows else {})}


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


def _plain(text):
    return ''.join(letter for letter in unicodedata.normalize('NFKD', text.lower()) if not unicodedata.combining(letter))


def _refuse_repeated(c, plan, reason):
    """The audit keeps the reason: it must not repeat a name, a number or any other uncommon word of what is being erased."""
    words = sorted({word for word in re.findall(r'\w+', _plain(reason)) if word not in COMMON and len(word) >= (3 if any(map(str.isdigit, word)) else 4)})
    if not words:
        return
    held = {'memory': f"SELECT t.body->'payload' AS body FROM memory.item_versions t WHERE t.project_id=%(project)s AND {_within('t.item_id', 't.version', False)}",
            'document': f"SELECT t.body FROM memory.document_versions t WHERE t.project_id=%(project)s AND {_within('t.document_id', 't.version', False)}",
            'project': """SELECT t.body->'payload' AS body FROM memory.item_versions t WHERE t.project_id=%(project)s UNION ALL SELECT t.body FROM memory.document_versions t WHERE t.project_id=%(project)s
                UNION ALL SELECT t.state FROM memory.agent_work_lists t WHERE t.project_id=%(project)s UNION ALL SELECT t.state FROM memory.team_work_lists t WHERE t.project_id=%(project)s"""}[plan['steps']]
    repeated = c.execute(f"""WITH held AS MATERIALIZED (SELECT (SELECT memory.kairos_unaccent(lower(string_agg(v.value#>>'{{}}',' '))) FROM jsonb_path_query(h.body,'strict $.**') AS v(value)
            WHERE jsonb_typeof(v.value)='string') AS words FROM ({held}) h WHERE h.body->'erased' IS NULL)
        SELECT 1 FROM unnest(%(words)s::text[]) AS w(word) WHERE (SELECT count(*) FROM (SELECT 1 FROM held WHERE held.words ~ ('\\m'||w.word||'\\M') LIMIT {RARE}) seen) BETWEEN 1 AND {RARE - 1} LIMIT 1""",
                         {**plan['values'], 'words': words}).fetchone()
    if repeated:
        raise MemoryError('invalid_reason', 'The reason repeats words of the text being erased, and the audit keeps it: say it with other words', 422)


@contextlib.contextmanager
def _short_waits(store, holder):
    """While `holder` (the process of PostgreSQL that erases) works, nobody waits for it more than WAIT. A writer of the project waits with its connection taken, and a few of them would leave the API
    without connections for its other projects. PostgreSQL cancels the statement that waits: the client gets a 503 `store_timeout`, which it repeats, and the worker repeats it by itself. Only who waits for
    a ROW counts, from the moment it began to wait: a `VACUUM FULL` or a migration waits for a whole table and is left alone. It is a courtesy: whoever this role may not cancel goes on waiting, up to
    its own `statement_timeout`."""
    from psycopg import Error
    done, told = threading.Event(), set()

    def new(exc):  # each kind of failure is told once, not at every look
        return type(exc) not in told and not told.add(type(exc))

    def look():
        with store.transaction() as c:
            while not done.wait(WATCH):
                for row in c.execute("""SELECT DISTINCT pid FROM pg_locks WHERE NOT granted AND locktype IN ('transactionid','tuple') AND clock_timestamp()-waitstart>%s::interval
                        AND %s=ANY(pg_blocking_pids(pid))""", (WAIT, holder)).fetchall():
                    try:
                        with savepoint(c):
                            c.execute('SELECT pg_cancel_backend(%s)', (row['pid'],))
                    except Error as exc:  # this one may not be cancelled: go on with the others
                        if new(exc):
                            observability.log_failure('erase_watch_failed', exc, 'warning', code=exc.sqlstate)

    def watch():
        while not done.wait(WATCH):
            try:
                look()
            except Exception as exc:  # a lost connection is opened again
                if new(exc):
                    observability.log_failure('erase_watch_failed', exc, 'warning', code=getattr(exc, 'sqlstate', None))
    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    try:
        yield
    finally:
        done.set()
        watcher.join(5)


# What the planner keeps of the columns of a table that can hold a text, and of the expressions of its indexes.
SAMPLES = """SELECT 1 FROM pg_catalog.pg_stats s WHERE s.schemaname='memory' AND COALESCE(s.most_common_vals::text,s.histogram_bounds::text,s.most_common_elems::text) IS NOT NULL
    AND ((s.tablename=%(name)s AND s.attname=ANY(%(columns)s)) OR s.tablename IN (SELECT k.relname FROM pg_catalog.pg_index i JOIN pg_catalog.pg_class k ON k.oid=i.indexrelid WHERE i.indrelid=%(table)s::regclass)) LIMIT 1"""


def refresh_statistics(store, kind):
    """The planner of PostgreSQL keeps samples of the columns, whole short texts among them, until the next ANALYZE. After the COMMIT: whatever happens here, the text is erased. It says `failed` when a
    table could not be done, and the same command again finishes it: it always does all the tables of its kind, because what it finds then says nothing of what was pending."""
    failed = []

    def warned(notice):
        failed.append(step.table)
        observability.log_event('erase_statistics_failed', 'warning', reason=step.table)
    for step in {step.table: step for step in STEPS[kind]}.values():
        try:
            with store.transaction() as c:
                c.execute("SELECT set_config('lock_timeout',%s,true)", (STATISTICS_TIMEOUT,))
                c.add_notice_handler(warned)  # without permission it only warns and skips the table
                c.execute(step.analyze)
                table = {'table': step.name, 'name': step.table, 'columns': [name for name, kind in COLUMNS[step.table].items() if kind in (TEXT, HASH)]}
                # ANALYZE leaves the samples of an empty table as they were, and only a superuser may delete them.
                if not c.execute(step.holds_rows).fetchone() and c.execute(SAMPLES, table).fetchone():
                    c.execute('DELETE FROM pg_catalog.pg_statistic WHERE starelid=%(table)s::regclass OR starelid IN (SELECT indexrelid FROM pg_catalog.pg_index WHERE indrelid=%(table)s::regclass)', table)
        except Exception as exc:
            failed.append(step.table)
            observability.log_failure('erase_statistics_failed', exc, 'warning', code=getattr(exc, 'sqlstate', None), reason=step.table)  # never the message: it may carry the text
    return 'failed' if failed else 'refreshed'


def erase(store, target, actor, reason, statistics=True):
    """Erase for good, in one transaction that ends whole or changes nothing. `actor` is the administrator who answers for it. Whoever erases many things leaves the statistics for the end
    (`refresh_statistics`): until then they may hold words of the text."""
    from psycopg import errors
    reason = checked_reason(reason)
    for attempt in range(ATTEMPTS):
        try:
            report = _erase(store, target, actor, reason)
            break
        except errors.DeadlockDetected:
            if attempt == ATTEMPTS - 1:
                raise MemoryError('erase_busy', 'Other writers hold these rows', 409) from None
        except (errors.LockNotAvailable, errors.QueryCanceled):  # the second: another erasure of the project got tired of this one
            raise MemoryError('erase_busy', 'Other writers hold these rows', 409) from None
    return {**report, 'statistics': refresh_statistics(store, target['kind'])} if statistics else report


def _erase(store, target, actor, reason):
    with store.transaction() as c, contextlib.ExitStack() as waits:
        store._global_admin(c, actor)
        _refuse_repeated(c, _plan(c, target), reason)
        c.execute("SELECT set_config('lock_timeout',%s,true)", (LOCK_TIMEOUT,))
        waits.enter_context(_short_waits(store, c.execute('SELECT pg_backend_pid() AS pid').fetchone()['pid']))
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
            raise MemoryError('erase_incomplete', 'Rows still hold the text in ' + ', '.join(sorted(left)), 500)  # rolls everything back
        details = {'target': report['target'], 'rows': report['rows'], 'reason': reason}
        if target['kind'] != 'project':  # of a project its identifier and the counts say it all
            details.update({name: report[name] for name in ('events', 'memories', 'documents') if name in report})
        store._audit(c, actor, AUDIT_ACTION, target['project_id'], json.dumps(details, sort_keys=True, ensure_ascii=False, separators=(',', ':')))
        return report
