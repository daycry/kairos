"""Store mixin: event ingestion and fact materialization."""
import json
import uuid
from datetime import datetime, timezone

from .auth_scope import invalidate_auth
from .errors import CaptureDisabled, Conflict, Forbidden, MemoryError, NotFound
from . import schemas
from .privacy import has_sensitive, sanitize_payload
from .store_common import as_dict, canonical, digest, new_id, clean


# The closed list of the journal of a session. It is published as `docs/contracts/session-journal.v1.schema.json`, and a test keeps both equal: a client depends on it field by field, so a name may be added and never removed.
JOURNAL_REQUIRED = {'fecha', 'runtime', 'turnos', 'decisiones'}
JOURNAL_TEXTS = {'fecha', 'reason', 'iniciativa', 'fuente', 'cierre', 'resumen_por', 'runtime', 'filtro',
                 'regla_iniciativa', 'materializado_en', 'derivados_en', 'log_hasta'}
JOURNAL_LISTS = {'decisiones', 'pendientes', 'marcadores_cerrados', 'avisos'}
JOURNAL_RECORDS = {'ficheros_tocados': {'path', 'change'}, 'tareas_cambiadas': {'texto', 'iniciativa', 'id', 'antes', 'ahora'}}


def _session_journal(body):
    """Closed summary shape from kairos-mem. Never allow arbitrary nested hook input."""
    if not isinstance(body, dict) or not JOURNAL_REQUIRED <= body.keys():
        return False
    for field, value in body.items():
        if field == 'turnos':
            if type(value) is not int or value < 0:
                return False
        elif field in JOURNAL_TEXTS:
            if value is not None and not isinstance(value, str):
                return False
        elif field in JOURNAL_LISTS:
            if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
                return False
        elif field in JOURNAL_RECORDS:
            if not isinstance(value, list) or not all(
                    isinstance(item, dict) and item and item.keys() <= JOURNAL_RECORDS[field]
                    and all(isinstance(v, str) for v in item.values()) for item in value):
                return False
        else:
            return False
    return True


def generation_event_id(project_id, parent_item_id, parent_version):
    name = 'memory-generation-event:' + project_id + ':' + parent_item_id + ':' + str(parent_version)
    return str(uuid.uuid5(uuid.NAMESPACE_URL, name))


# An extraction reads the whole payload of a memory. Of what it read, these may change and what was extracted stays (`validated_by` is written here, with the validation)...
MAY_CHANGE = {'validation_status', 'validated_by', 'category'}
MAY_GROW = {'evidence', 'tags'}  # ...these may only gain entries, and any other field, a new one too, may not change
CAPTURE_TAGS = {'capture:full', 'capture:summary'}  # the marks of an automatic capture: the version a person signs does not carry them, and they say nothing of the memory


def keeps_extracted(before, after):
    """Whether what was extracted from a memory with the payload `before` stays when the next version has `after` (T-90). Something removed or changed may be what must not be kept, and the model
    read it. The only definition in the server; the notice of the portal repeats it (`web/src/memory-card.ts`) and both answer `docs/contracts/fixtures/extracted-memory.json`."""
    if any((before.get(name) or None) != (after.get(name) or None) for name in (before.keys() | after.keys())-MAY_CHANGE-MAY_GROW):
        return False
    return all(entry in (after.get(name) or ()) or (name == 'tags' and entry in CAPTURE_TAGS) for name in MAY_GROW for entry in before.get(name) or ())


def _prepare_extract(receipt, *, scanned=None, scanned_keys=None):
    if scanned is None:
        scanned = set()
    if scanned_keys is None:
        scanned_keys = {}
    payload, _ = sanitize_payload(dict(receipt.get('payload', {})), scanned=scanned, scanned_keys=scanned_keys)
    payload['validation_status'] = 'unverified'
    payload.pop('validated_by', None)
    payload.pop('supersedes', None)
    if has_sensitive(payload, scanned=scanned, scanned_keys=scanned_keys):
        raise MemoryError('sensitive_source_requires_review', 'Generated capture metadata requires privacy review', 422)
    if not isinstance(payload.get('title'),str) or not isinstance(payload.get('content'),str) or len(payload['title'])>500 or len(payload['content'])>100000:
        raise MemoryError('invalid_extraction','Extraction must contain a bounded title and content',422)
    return dict(receipt, payload=payload)


def screen(payload, session_id, agent_id, capture=None):
    """The secret filter of the ingestion, which a recovery passes as well: `(payload as it would be stored, whether the filter changed it)`. It raises when the text cannot be stored at all."""
    scanned, scanned_keys = set(), {}
    removed = {}
    try:
        payload,redacted=sanitize_payload(payload, scanned=scanned, scanned_keys=scanned_keys, report=removed)
    except MemoryError as exc:
        if payload.get('validation_status')=='validated' and exc.code in {'invalid_private_block','invalid_private_key_block'}:
            raise MemoryError('sensitive_source_requires_review','Validated sources require privacy review before capture',422) from None
        raise
    if capture and removed.get('private'):
        # The fingerprint was checked against the text as sent and is kept in the receipt and the event: a SHA-256 that still covers the private text.
        raise MemoryError('invalid_private_block','Automatic capture must remove its private blocks before it computes its fingerprint',422)
    if redacted and payload.get('validation_status')=='validated':
        raise MemoryError('sensitive_source_requires_review','Validated sources require privacy review before capture',422)
    if has_sensitive(payload, scanned=scanned, scanned_keys=scanned_keys):
        raise MemoryError('sensitive_source_requires_review','Sensitive capture metadata requires privacy review',422)
    if has_sensitive({'session_id':session_id,'agent_id':agent_id}):
        raise MemoryError('sensitive_source_requires_review','Sensitive capture metadata requires privacy review',422)
    return payload, redacted


def capture_mode_of(capture, payload):
    """The mode of an automatic capture, declared by its `capture` or by the tags of an older client; None for what a person or an agent wrote."""
    mode = capture['mode'] if capture else None
    legacy = {tag.removeprefix('capture:') for tag in payload.get('tags') or [] if tag in CAPTURE_TAGS}
    if len(legacy)>1 or mode and legacy and legacy != {mode}:
        raise MemoryError('invalid_capture_mode', 'Automatic capture mode is ambiguous', 422)
    return mode or next(iter(legacy),None)


def admit_capture(policy, event_type, auto_mode):
    """What the policy of the project admits. A withdrawal is always admitted."""
    if policy['capture_mode'] == 'off' and event_type != 'delete':
        raise CaptureDisabled()
    if auto_mode == 'full' and policy['capture_mode'] != 'full' and event_type != 'delete':
        raise Forbidden('Full automatic capture is disabled for this project')


def is_technical(capture, auto_mode, payload):
    """What gets no vector: an automatic capture, or the activity of an agent."""
    return bool(capture or auto_mode or payload.get('category') == 'agent-activity')


def write_version(c, event, content_hash, payload, *, occurred, deleted, latest_end=False):
    """The current row of a memory, its new version and its session. `event` is the immutable body; `payload`, the one of the current view. The caller holds the memory.
    `latest_end`: the event is of an earlier time (a recovery), so it never takes the end of its session back."""
    pid, iid = event['project_id'], event['item_id']
    heading = payload.get('title','')+' '+payload.get('problem','')+' '+payload.get('correction','')
    c.execute("INSERT INTO memory.memory_items(project_id,id,version,canonical_hash,event_type,payload,session_id,agent_id,occurred_at,deleted,search_vector,search_vector_es,search_vector_en) VALUES(%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s,%s,setweight(to_tsvector('simple',%s),'A') || setweight(to_tsvector('simple',%s),'A') || setweight(to_tsvector('simple',%s),'B'),memory.item_fts('spanish',%s,%s),memory.item_fts('english',%s,%s)) ON CONFLICT(project_id,id) DO UPDATE SET version=EXCLUDED.version,canonical_hash=EXCLUDED.canonical_hash,event_type=EXCLUDED.event_type,payload=EXCLUDED.payload,session_id=EXCLUDED.session_id,agent_id=EXCLUDED.agent_id,occurred_at=EXCLUDED.occurred_at,deleted=EXCLUDED.deleted,search_vector=EXCLUDED.search_vector,search_vector_es=EXCLUDED.search_vector_es,search_vector_en=EXCLUDED.search_vector_en", (pid,iid,event['version'],content_hash,event['event_type'],canonical(payload),event['session_id'],event['agent_id'],occurred,deleted,payload.get('title',''),payload.get('problem','')+' '+payload.get('correction',''),payload.get('content',''),*2*(heading,payload.get('content',''))))
    c.execute('INSERT INTO memory.item_versions VALUES(%s,%s,%s,%s,%s::jsonb)', (pid,iid,event['version'],content_hash,canonical(event)))
    ended = 'GREATEST(EXCLUDED.ended_at,memory.sessions.ended_at)' if latest_end else 'COALESCE(EXCLUDED.ended_at,memory.sessions.ended_at)'
    c.execute('INSERT INTO memory.sessions(project_id,id,agent_id,started_at,ended_at) VALUES(%s,%s,%s,%s,%s) ON CONFLICT(project_id,id) DO UPDATE SET ended_at=' + ended, (pid,event['session_id'],event['agent_id'],occurred,occurred if event['event_type']=='session_end' else None))


class IngestMixin:
    def _jobs(self, c, project_id, item_id, version, content_hash, resource_type, destinations, operation, *, embed=True):
        destinations=set(destinations).intersection({'extract','embed'})-({'embed'} if operation=='delete' else set())
        if self.embedding_enabled and embed and operation=='upsert':
            destinations.add('embed')
        ids = []
        for destination in sorted(destinations):
            jid = new_id()
            c.execute('INSERT INTO memory.jobs(id,project_id,item_id,version,canonical_hash,resource_type,destination,operation) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)', (jid, project_id, item_id, version, content_hash, resource_type, destination, operation))
            ids.append(jid)
        return sorted(ids)

    def _protect_validated(self,c,actor,project_id,item_id,current):
        protected=bool(current and current['payload'].get('validation_status')=='validated')
        children=c.execute('SELECT payload FROM memory.memory_items WHERE project_id=%s AND parent_item_id=%s AND NOT deleted FOR UPDATE',(project_id,item_id)).fetchall()
        protected=protected or any(child['payload'].get('validation_status')=='validated' for child in children)
        if protected:
            invalidate_auth(c)  # the locks above may have waited for a transaction that revoked `validate`: read the rows again, not what an earlier check of this transaction saw (CWE-367)
            self._require(c,actor,project_id,'validate')

    def _validate_facts(self,payload,source,include_payload_context=True):
        facts=payload.get('facts',[])
        if not isinstance(facts,list) or len(facts)>30:
            raise MemoryError('invalid_facts','At most 30 grounded facts are permitted',422)
        if include_payload_context:
            source='\n'.join([source,payload.get('problem',''),payload.get('correction','')])
        for fact in facts:
            if not isinstance(fact,dict):
                raise MemoryError('invalid_facts','Invalid grounded fact',422)
            for field,limit in (('subject',300),('predicate',200),('object',2000),('evidence_quote',4000)):
                if not isinstance(fact.get(field),str) or not 1<=len(fact[field])<=limit:
                    raise MemoryError('invalid_facts','Invalid grounded fact',422)
            if fact['evidence_quote'] not in source:
                raise MemoryError('invalid_evidence','Fact evidence must quote its source literally',422)
            dates=[]
            for name in ('valid_from','valid_until'):
                value=fact.get(name)
                if value:
                    try:
                        parsed=datetime.fromisoformat(str(value).replace('Z','+00:00'))
                        if parsed.tzinfo is None:
                            raise ValueError()
                    except (ValueError,TypeError):
                        raise MemoryError('invalid_validity','Fact validity requires timezone-aware timestamps',422) from None
                    dates.append(parsed)
            if len(dates)==2 and dates[1]<dates[0]:
                raise MemoryError('invalid_validity','Fact validity interval is reversed',422)

    def _materialize_extract(self,c,row,receipt, *, scanned=None, scanned_keys=None):
        payload = _prepare_extract(receipt, scanned=scanned, scanned_keys=scanned_keys)['payload']
        parent=c.execute('SELECT * FROM memory.memory_items WHERE project_id=%s AND id=%s FOR SHARE',(row['project_id'],row['item_id'])).fetchone()
        if not parent or parent['deleted'] or parent['superseded_by'] or parent['archived_at']:
            return None
        source=parent['payload']
        self._validate_facts(payload,'\n'.join(source.get(name,'') for name in ('content','problem','correction')),False)
        payload.pop('structured',None)  # the client's document is validated on ingest; a model's is never stored
        payload['source']=source.get('source',{'uri':f"memory://{row['project_id']}/{row['item_id']}"})
        # The provenance keeps the version the model read; the link below is the version of now, which may be a later one that took nothing away (`carried_extraction`).
        payload['provenance']={'parent_item_id':row['item_id'],'parent_version':row['version'],'parent_hash':row['canonical_hash'],'input_hash':receipt.get('input_hash'),'model':receipt.get('model'),'prompt_version':receipt.get('prompt_version')}
        derived_id=str(uuid.uuid5(uuid.NAMESPACE_URL,'memory-extract:'+row['project_id']+':'+row['item_id']))
        old=c.execute('SELECT * FROM memory.memory_items WHERE project_id=%s AND id=%s FOR UPDATE',(row['project_id'],derived_id)).fetchone()
        if old and old['parent_item_id']!=row['item_id']:
            raise Conflict('Derived memory identifier is already allocated')
        if old and old['erased_at']:
            return None  # an administrator erased this extracted memory itself: extracting its source again must not bring it back
        # A validated derived version cannot be overwritten by a repeated model result.
        if old and old['payload'].get('validation_status')=='validated' and not old['deleted']:
            return derived_id
        version=old['version']+1 if old else 1
        body={'item_id':derived_id,'project_id':row['project_id'],'version':version,'event_type':'learning','session_id':parent['session_id'],'agent_id':parent['agent_id'],'occurred_at':clean(parent['occurred_at']),'payload':payload}
        content_hash=digest(body)
        heading=payload['title']+' '+payload.get('problem','')+' '+payload.get('correction','')  # weight A; the content weighs B
        c.execute("INSERT INTO memory.memory_items(project_id,id,version,canonical_hash,event_type,payload,session_id,agent_id,occurred_at,deleted,search_vector,search_vector_es,search_vector_en,parent_item_id,parent_version,parent_hash) VALUES(%s,%s,%s,%s,'learning',%s::jsonb,%s,%s,%s,false,setweight(to_tsvector('simple',%s),'A') || setweight(to_tsvector('simple',%s),'B'),memory.item_fts('spanish',%s,%s),memory.item_fts('english',%s,%s),%s,%s,%s) ON CONFLICT(project_id,id) DO UPDATE SET version=EXCLUDED.version,canonical_hash=EXCLUDED.canonical_hash,event_type=EXCLUDED.event_type,payload=EXCLUDED.payload,deleted=false,superseded_by=NULL,occurred_at=EXCLUDED.occurred_at,search_vector=EXCLUDED.search_vector,search_vector_es=EXCLUDED.search_vector_es,search_vector_en=EXCLUDED.search_vector_en,parent_version=EXCLUDED.parent_version,parent_hash=EXCLUDED.parent_hash",(row['project_id'],derived_id,version,content_hash,canonical(payload),parent['session_id'],parent['agent_id'],parent['occurred_at'],*3*(heading,payload['content']),row['item_id'],parent['version'],parent['canonical_hash']))
        c.execute('INSERT INTO memory.item_versions VALUES(%s,%s,%s,%s,%s::jsonb)',(row['project_id'],derived_id,version,content_hash,canonical(body)))
        jobs=self._jobs(c,row['project_id'],derived_id,version,content_hash,'item',[],'upsert')
        generation_id=generation_event_id(row['project_id'], row['item_id'], row['version'])
        generation_body=dict(body,event_id=generation_id,generate=False)
        generation_receipt={'event_id':generation_id,'item_id':derived_id,'version':version,'status':'accepted','jobs':jobs}
        c.execute('INSERT INTO memory.events(id,project_id,canonical_hash,body,receipt) VALUES(%s,%s,%s,%s::jsonb,%s::jsonb)',(generation_id,row['project_id'],digest(generation_body),canonical(generation_body),canonical(generation_receipt)))
        c.execute("INSERT INTO memory.audit_events(action,project_id,resource_id) VALUES('memory.generated',%s,%s)",(row['project_id'],derived_id))
        return derived_id

    def ingest_event(self, actor, event):
        fingerprint_payload = event.payload.model_dump(mode='json',exclude_unset=True,exclude_none=True) if hasattr(event,'model_dump') else event['payload']
        event = as_dict(event)
        # The one point every route shares (POST /v1/events, remember, observation_add, ...): nothing is written before this passes.
        schemas.validate_event_structured(event.get('payload') or {})
        event.setdefault('generate',False)
        capture = event.get('capture')
        auto_mode = None
        journal = False
        if capture:
            expected = digest({'project': event['project_id'], 'runtime': event['agent_id'],
                               'session': event['session_id'], 'event': capture['hook_event'], 'payload': fingerprint_payload})
            # kairos-mem v1 binds SessionEnd implicitly. Never accept this digest for another hook.
            journal = (capture.get('mode') == 'summary' and capture.get('hook_event') == 'SessionEnd'
                       and event['event_type'] == 'summary' and fingerprint_payload.get('category') == 'agent-session'
                       and (fingerprint_payload.get('structured') or {}).get('schema_version') == 'session-summary.v1')
            if journal and capture.get('fingerprint') != expected:
                expected = digest({'projectId': event['project_id'], 'runtime': event['agent_id'],
                                   'session': event['session_id'], 'payload': fingerprint_payload})
            if capture.get('fingerprint') != expected or capture.get('mode') not in {'summary','full'}:
                raise MemoryError('invalid_capture_fingerprint', 'Automatic capture identity differs from its content', 422)
            auto_mode = capture['mode']
        auto_mode = capture_mode_of(capture, event['payload'])
        if auto_mode == 'summary':
            try:
                body = json.loads(event['payload'].get('content',''))
            except (ValueError,TypeError):
                raise MemoryError('invalid_capture_summary','Automatic summaries require structured content',422) from None
            flat = (isinstance(body, dict) and body and body.keys() <= {'tool', 'status', 'exit_code', 'event', 'source', 'detail', 'summary'}
                    and not any(isinstance(value, (dict, list)) for value in body.values()))
            if not flat and not (journal and _session_journal(body)):
                raise MemoryError('invalid_capture_summary','Raw automatic input requires full consent',422)
        event['event_id'], event['item_id'] = str(uuid.UUID(str(event['event_id']))), str(uuid.UUID(str(event['item_id'])))
        occurred = datetime.fromisoformat(str(event['occurred_at']).replace('Z', '+00:00'))
        if occurred.tzinfo is None:
            raise MemoryError('invalid_time', 'Timezone is required', 422)
        event['occurred_at'] = occurred.astimezone(timezone.utc).isoformat()
        self.require_permission(actor, event['project_id'], 'write')
        payload, redacted = screen(dict(event['payload']), event.get('session_id'), event.get('agent_id'), capture)
        event['payload']=payload
        payload.setdefault('facts',[])
        if payload.get('supersedes'):
            payload['supersedes'] = str(uuid.UUID(str(payload['supersedes'])))
        content_hash, pid, iid = digest(event), event['project_id'], event['item_id']
        # Keep the immutable normalized event identical to the bytes hashed above;
        # authenticated enrichment belongs to the current-view payload and audit.
        payload = dict(payload)
        with self.transaction() as c:
            self._require(c, actor, pid, 'write')
            c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', ('event:'+event['event_id'],))
            previous = c.execute('SELECT * FROM memory.events WHERE id=%s', (event['event_id'],)).fetchone()
            if previous:
                if previous['project_id'] != pid:
                    raise NotFound()
                if previous['erased_at']:
                    # `admin erase-text` took its text and its hash away: whatever is sent under this identifier is accepted and not stored. The fingerprint is the one of this request.
                    return dict(previous['receipt'], **({'capture_hash': capture['fingerprint']} if capture else {}))
                if previous['canonical_hash'] != content_hash:
                    raise Conflict()
                return previous['receipt']
            c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', ('item:'+pid+':'+iid,))
            project = c.execute('SELECT * FROM memory.projects WHERE id=%s FOR SHARE', (pid,)).fetchone()
            invalidate_auth(c)  # the two advisory locks and this one may have waited for a revocation: every check below reads the database again, not the answer of the first one (CWE-367)
            self._require(c, actor, pid, 'write')  # the permission of the start may have been revoked during the waits above
            admit_capture(project['policy'], event['event_type'], auto_mode)
            if payload.get('validation_status') == 'validated':
                self._require(c, actor, pid, 'validate')
                if not payload.get('evidence'):
                    raise MemoryError('evidence_required', 'Validation requires evidence', 422)
                payload['validated_by'] = actor['id']
            current = c.execute('SELECT * FROM memory.memory_items WHERE project_id=%s AND id=%s FOR UPDATE', (pid, iid)).fetchone()
            self._protect_validated(c,actor,pid,iid,current)
            if event['version'] != (current['version']+1 if current else 1) or (current and current['deleted']):
                raise Conflict()
            supersedes = payload.get('supersedes')
            if supersedes:
                target=c.execute('SELECT * FROM memory.memory_items WHERE project_id=%s AND id=%s AND NOT deleted FOR UPDATE', (pid, supersedes)).fetchone()
                if supersedes == iid or not target:
                    raise Conflict('Correction target must be a live item in the same project')
                self._protect_validated(c,actor,pid,supersedes,target)
                c.execute('UPDATE memory.memory_items SET superseded_by=%s WHERE project_id=%s AND id=%s', (iid, pid, supersedes))
                c.execute('UPDATE memory.memory_items SET deleted=true WHERE project_id=%s AND parent_item_id=%s',(pid,supersedes))
            deleted = event['event_type'] == 'delete'
            self._validate_facts(payload,payload.get('content',''))
            if current and not deleted and not event['generate'] and keeps_extracted(current['payload'],payload):
                # The new version takes nothing away (a validation, one evidence more): what was extracted is still true of it and moves to it in this transaction, so every reader that compares the
                # link (vectors, jobs, backfill) finds it current. Anything else withdraws it: the old version may have been corrected because it held something that must not stay.
                c.execute('UPDATE memory.memory_items SET parent_version=%s,parent_hash=%s WHERE project_id=%s AND parent_item_id=%s AND NOT deleted AND parent_version=%s AND parent_hash=%s',
                          (event['version'],content_hash,pid,iid,current['version'],current['canonical_hash']))
            else:
                c.execute('UPDATE memory.memory_items SET deleted=true WHERE project_id=%s AND parent_item_id=%s',(pid,iid))
            write_version(c, event, content_hash, payload, occurred=occurred, deleted=deleted)
            requested = bool(event['generate'] and not deleted)
            archived = bool(current and current['archived_at'] and not deleted)  # a new version does not take it out, and nothing is extracted from it
            # The switch is an instance attribute set by the process that builds the Store (`create_app`, the worker): `Store`'s frozen
            # surface (store_surface.json) takes no new constructor argument or class attribute. Unset means off.
            extraction = bool(getattr(self, 'extraction_enabled', False))
            destinations = ['extract'] if requested and extraction and not archived else []
            # Summary extraction is explicit policy, never automatic transcript capture.
            jobs = self._jobs(c,pid,iid,event['version'],content_hash,'item',destinations,'delete' if deleted else 'upsert',embed=not is_technical(capture,auto_mode,payload))
            receipt = {'event_id': event['event_id'], 'item_id': iid, 'version': event['version'], 'status': 'accepted', 'jobs': jobs}
            if requested and not extraction:
                receipt['extraction'] = 'disabled'  # P-03: accepted, but this server does not extract; additive field
            if archived:
                receipt['archived'] = True
            if capture:
                receipt['capture_hash'] = capture['fingerprint']
            if redacted:
                receipt['redacted']=True
            c.execute('INSERT INTO memory.events(id,project_id,canonical_hash,body,receipt) VALUES(%s,%s,%s,%s::jsonb,%s::jsonb)', (event['event_id'],pid,content_hash,canonical(event),canonical(receipt)))
            self._audit(c,actor,'event.accepted',pid,iid)
        return receipt
