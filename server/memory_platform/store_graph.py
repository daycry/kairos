"""Store mixin: timeline, native facts and graph data."""
from collections import Counter
from contextlib import closing
import hashlib
import re

from psycopg import Rollback

from .auth_scope import require_each,savepoint
from .errors import NotFound
from .store_common import LexicalResults, as_dict, clean, fts_inline, unarchived, within

FACT_TEXT="concat_ws(' ',f.fact->>'subject',f.fact->>'predicate',f.fact->>'object',f.fact->>'evidence_quote')"

# What one search of facts examines (no index covers their text): of the newest live memories, the validated ones first, as many as fit in these characters of facts.
# Measured on a busy machine: 1 s for 10,000 memories of 20,000 characters, 3 to 4 s when the facts reach the cap.
FACTS_SEARCH_MEMORIES,FACTS_SEARCH_CHARS=10_000,2_000_000

DOCUMENT_REF=re.compile(r'\bdocumental:([a-z0-9][a-z0-9_-]{0,63}):([0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}):[0-9]+\b')


def document_ids(project_id,evidence):
    """The documents of the SAME project that the evidence of a memory cites (`documental:<project>:<document>:<version>`); a reference to another project is ignored: it is not this reader's."""
    return {found.lower() for text in evidence or () if isinstance(text,str) for project,found in DOCUMENT_REF.findall(text) if project==project_id}


def tag_names(tags,prefixes):
    """The `(prefix, name)` of the tags `prefix:name` with one of these prefixes and a name that is not blank, each once and in order."""
    found=dict.fromkeys((tag.partition(':')[0],tag.partition(':')[2].strip()) for tag in tags or () if isinstance(tag,str))
    return [(prefix,name) for prefix,name in found if prefix in prefixes and name]


# The closed list of structural predicates (CA-70), documented in `docs/integration.md`: a version only adds. Any other predicate is free text and is drawn as a plain fact.
STRUCTURAL_PREDICATES_VERSION=1
STRUCTURAL_PREDICATES=('tiene_tarea','toca','pertenece_a','tiene_artefacto','se_apoya_en','afecta_a')
# The bounds of the Map (DC-12). `limit` (100 at most) is for memories, documents and entities; the nodes that only join them have their own.
MAX_ANCHOR_NODES,MAX_LINKS,MAX_FACT_LINKS=100,400,100
# The edges of a memory in order of priority, with the label the Map shows. None comes from a model: they are the data the memory was stored with.
EDGE_LABELS={'supersedes':'sustituye a','evidence':'se apoya en','mentions':'menciona','session':'de la sesión','initiative':'de la iniciativa','artifact':'del artefacto'}


def _document_node(project_id,document_id,version,title,category,tags):
    ref=f"documental:{project_id}:{document_id}:{version}"
    return {'id':ref,'name':title,'type':'document','project_id':project_id,'category':category,'tags':tags,'ref':ref,'validation_status':'validated'}


def _entity_node(project_id,name,ref,validation_status):
    return {'id':'entity:'+project_id+':'+hashlib.sha256(name.casefold().encode()).hexdigest()[:24],'name':name,'type':'entity','project_id':project_id,'category':'','tags':[],'ref':ref,'validation_status':validation_status}


def _anchor_node(project_id,kind,name):
    return {'id':kind+':'+project_id+':'+hashlib.sha256(name.encode()).hexdigest()[:24],'name':name,'type':kind,'project_id':project_id,'category':'','tags':[]}


def _documents(store,actor,projects,limit,q,categories,tags):
    """`(project, document without its text)` for what the search finds among what `list_documents` gives for each project, in that order: `limit` at most, which is all that fits in the map.
    One query, read row by row: only one text is held at a time. Without a search the texts stay in the database. The comparison is of Python: `casefold` is not the `lower` of the database."""
    wanted,found,projects=q.casefold(),[],list(dict.fromkeys(projects))  # one asked for twice is drawn once, and must not take the place of another
    with store.transaction() as c:
        require_each(store,c,actor,projects,'read')
        # A savepoint: to leave before the last row cancels the query, and that would end the transaction.
        with savepoint(c),closing(c.cursor().stream("""SELECT p.id AS asked,d.id,CASE WHEN %s THEN d.body ELSE d.body-'content' END AS body FROM unnest(%s::text[]) WITH ORDINALITY AS p(id,place)
            CROSS JOIN LATERAL (SELECT * FROM memory.documents WHERE project_id=p.id AND NOT deleted ORDER BY id LIMIT %s) d ORDER BY p.place,d.id""",(bool(q),projects,min(limit,100)))) as rows:
            for row in rows:
                doc=row['body']
                text=doc.pop('content','')
                if q and wanted not in (doc.get('title','')+' '+text).casefold():
                    continue
                if categories and doc.get('category') not in categories:
                    continue
                if tags and not set(doc.get('tags',[])).intersection(tags):
                    continue
                found.append((row['asked'],doc))
                if len(found)>=limit:
                    raise Rollback()
    return found


def _related(store,actor,projects,memories,documents,cited_too):
    """`(memory, the memories it replaced)` for the memories of the map, in one query (index `memory_items_superseded`), and whether there are more than the links of a map; in `documents`, those their
    evidence cites that were not loaded, in another."""
    cited={(item['project_id'],found) for item in memories for found in document_ids(item['project_id'],item.get('evidence'))}-set(documents) if cited_too else set()
    with store.transaction() as c:
        require_each(store,c,actor,projects,'read')
        replaced={}
        rows=c.execute("""SELECT i.project_id,i.id,i.version,i.superseded_by,i.payload->>'title' AS title,i.payload->>'category' AS category,COALESCE(i.payload->>'validation_status','observed') AS validation_status
            FROM unnest(%s::text[],%s::text[]) AS p(project_id,id) JOIN memory.memory_items i ON i.project_id=p.project_id AND i.superseded_by=p.id
            WHERE NOT i.deleted AND i.archived_at IS NULL ORDER BY i.occurred_at DESC,i.id LIMIT %s""",([item['project_id'] for item in memories],[item['item_id'] for item in memories],MAX_LINKS+1)).fetchall()
        for row in rows[:MAX_LINKS]:
            replaced.setdefault((row['project_id'],row['superseded_by']),[]).append(row)
        if cited:
            for row in c.execute("""SELECT d.project_id,d.id,d.version,d.body->>'title' AS title,COALESCE(d.body->>'category','') AS category,COALESCE(d.body->'tags','[]'::jsonb) AS tags
                FROM unnest(%s::text[],%s::text[]) AS p(project_id,id) JOIN memory.documents d ON d.project_id=p.project_id AND d.id=p.id WHERE NOT d.deleted""",([pid for pid,_ in cited],[found for _,found in cited])):
                documents[row['project_id'],row['id']]=_document_node(row['project_id'],row['id'],row['version'],row['title'],row['category'],row['tags'])
    return [(item,replaced.get((item['project_id'],item['item_id']),())) for item in memories],len(rows)>MAX_LINKS


def _edges(item,replaced,documents,projected):
    """`(ref of the memory, {kind: the nodes it is joined to})`, from what was already read. Every node is of the project of the memory."""
    pid,ref=item['project_id'],item['ref']
    names={'iniciativa':'initiative','artefacto':'artifact'}
    found={kind:[] for kind in EDGE_LABELS}
    for row in replaced:
        old=f"episodic:{pid}:{row['id']}:{row['version']}"
        found['supersedes'].append({'id':old,'name':row['title'] or '','type':'memory','project_id':pid,'category':row['category'] or '','tags':[],'ref':old,'validation_status':row['validation_status'],'superseded':True})
    found['evidence']=[documents[pid,cited] for cited in sorted(document_ids(pid,item.get('evidence'))) if (pid,cited) in documents]
    if projected:
        found['mentions']=[_entity_node(pid,fact[end],ref,item['validation_status']) for fact in item.get('facts') or () for end in ('subject','object')]
    if item['session_id'].strip():
        found['session'].append(dict(_anchor_node(pid,'session',item['session_id']),agent_id=item['agent_id']))
    for prefix,name in tag_names(item.get('tags'),names):
        found[names[prefix]].append(_anchor_node(pid,names[prefix],name))
    return ref,{kind:list({node['id']:node for node in nodes}.values()) for kind,nodes in found.items()}


class _Map:
    """The nodes and links of one answer, with their bounds."""
    def __init__(self,limit):
        self.limit,self.nodes,self.links,self.drawn=limit,{},[],set()
        self.shown=self.anchors=0
        self.truncated={'links':False,'anchors':False}

    def node(self,value):
        """A memory, a document or an entity: `limit` of them."""
        if value['id'] not in self.nodes:
            if self.shown>=self.limit:
                return False
            self.shown+=1
        self.nodes[value['id']]=value
        return True

    def anchor(self,value):
        """A node that is there for what it joins: out of `limit`, with a bound of its own."""
        if value['id'] not in self.nodes:
            if self.anchors>=MAX_ANCHOR_NODES:
                self.truncated['anchors']=True
                return False
            self.anchors+=1
            self.nodes[value['id']]=value
        return True

    def link(self,key,value):
        if key in self.drawn:
            return True
        if len(self.links)>=MAX_LINKS:
            self.truncated['links']=True
            return False
        self.drawn.add(key)
        self.links.append(value)
        return True

    def facts(self,facts):
        for fact,ends in facts:
            if fact['ref'] in self.drawn or not all(end['id'] in self.nodes for end in ends):
                continue
            if sum(link['kind']=='fact' for link in self.links)>=MAX_FACT_LINKS:
                self.truncated['links']=True
                return
            self.link(fact['ref'],{'source':ends[0]['id'],'target':ends[1]['id'],'label':fact['predicate'],'project_id':fact['project_id'],'evidence_refs':[fact['ref']],'evidence_quote':fact['evidence_quote'],'valid_from':fact.get('valid_from'),'valid_until':fact.get('valid_until'),
                                   'kind':'fact',**({'structural':True} if fact['predicate'] in STRUCTURAL_PREDICATES else {})})

    def edge(self,ref,kind,target):
        self.link((ref,kind,target['id']),{'source':ref,'target':target['id'],'label':EDGE_LABELS[kind],'project_id':target['project_id'],'evidence_refs':[ref],'kind':kind})

    def memories(self,edges):
        """First one edge for each memory, so that none is isolated while there is room: the one to what most memories share, and among equals the one of most priority. Then the rest by priority.
        A document or an entity that no longer fits in `limit` takes a place among the anchors if it joins something: a cited document, an entity two memories mention, or the only thing a memory has."""
        joined=Counter(target['id'] for _,kinds in edges for targets in kinds.values() for target in targets)
        def admit(kind,target,only=False):
            if target['id'] in self.nodes or (kind in ('evidence','mentions') and self.node(target)):
                return True
            if kind=='mentions' and joined[target['id']]<2 and not only:
                self.truncated['anchors']=True
                return False
            return self.anchor(target)
        for ref,kinds in edges:
            for kind,target in sorted(((kind,target) for kind,targets in kinds.items() for target in targets),key=lambda edge:(-joined[edge[1]['id']],edge[0]=='mentions' and joined[edge[1]['id']]<2)):  # stable: `kinds` comes by priority
                if admit(kind,target,only=True):
                    self.edge(ref,kind,target)
                    break
        for kind in EDGE_LABELS:
            for ref,kinds in edges:
                for target in kinds[kind]:
                    if admit(kind,target):
                        self.edge(ref,kind,target)

    def answer(self,projects):
        counted=Counter(link['kind'] for link in self.links)
        return {'nodes':list(self.nodes.values()),'links':self.links,'partial':False,
                'stats':{'nodes':len(self.nodes),'links':len(self.links),'project_ids':projects,'links_by_kind':{kind:counted[kind] for kind in ('fact',*EDGE_LABELS)},'truncated':self.truncated}}


class GraphMixin:
    def timeline(self,actor,request):
        request=as_dict(request)
        projects=request['project_ids']
        limit=min(max(request.get('limit',20),1),100)
        anchor=request.get('anchor')
        with self.transaction() as c:
            for pid in projects:
                self._require(c,actor,pid,'read')
            anchor_time=None
            if anchor:
                if anchor['project_id'] not in projects:
                    raise NotFound()
                found=c.execute('SELECT occurred_at,version FROM memory.memory_items WHERE project_id=%s AND id=%s AND NOT deleted',(anchor['project_id'],anchor['item_id'])).fetchone()
                if not found or found['version']!=anchor['version']:
                    raise NotFound()
                anchor_time=found['occurred_at']
            rows=c.execute('SELECT * FROM memory.memory_items WHERE project_id=ANY(%s) AND NOT deleted AND archived_at IS NULL AND (%s::timestamptz IS NULL OR occurred_at<%s::timestamptz) AND (%s::timestamptz IS NULL OR occurred_at>%s::timestamptz) ORDER BY abs(EXTRACT(epoch FROM occurred_at-COALESCE(%s::timestamptz,clock_timestamp()))),occurred_at DESC,project_id,id LIMIT %s',(projects,request.get('before'),request.get('before'),request.get('after'),request.get('after'),anchor_time,limit)).fetchall()
            items=[self._item(row) for row in rows]
            items.sort(key=lambda item:(item['occurred_at'],item['project_id'],item['item_id']))
            return {'items':items,'anchor':anchor,'partial':False,'ordering':'recorded_time','validity':'source_declared_only'}

    def search_native_facts(self,actor,project_ids,q='',limit=20,categories=None,tags=None,*,include_archived=False,between=None):
        categories,tags=categories or None,tags or None
        if isinstance(project_ids,str):
            project_ids=[project_ids]
        source=f"""i.project_id=ANY(%s) AND NOT i.deleted AND i.superseded_by IS NULL{unarchived('i.',include_archived)}{within('i.',between)}
                AND EXISTS(SELECT 1 FROM memory.projects p WHERE p.id=i.project_id AND COALESCE((p.policy->>'temporal_projection')::boolean,false))
                AND (%s::text[] IS NULL OR i.payload->>'category'=ANY(%s))
                AND (%s::text[] IS NULL OR (i.payload->'tags') ?| %s)"""
        wanted,text,search=(project_ids,categories,categories,tags,tags),'',()
        found=LexicalResults()
        with self.transaction() as c:
            require_each(self,c,actor,project_ids,'read')
            if q:
                newest=c.execute(f"""SELECT project_id,id,size,sum(size) OVER (ORDER BY validated DESC,occurred_at DESC,project_id,id) AS seen FROM (
                    SELECT i.project_id,i.id,i.occurred_at,COALESCE(r.validation_status='validated',false) AS validated,COALESCE(length(NULLIF(r.facts,'[]')::text),0) AS size
                    FROM memory.memory_items i CROSS JOIN LATERAL jsonb_to_record(i.payload) AS r(validation_status text,facts jsonb) WHERE {source} ORDER BY i.occurred_at DESC,i.project_id,i.id LIMIT %s) n ORDER BY seen""",(*wanted,FACTS_SEARCH_MEMORIES+1)).fetchall()
                examined=[row for row in newest[:FACTS_SEARCH_MEMORIES] if row['seen']<=FACTS_SEARCH_CHARS]
                found.scan_limited=len(examined)<len(newest)
                examined=[row for row in examined if row['size']]  # the others have no facts: their payloads are not read again
                if not examined:
                    return found
                text=f'AND (i.project_id,i.id) IN (SELECT * FROM unnest(%s::text[],%s::text[])) AND {fts_inline(FACT_TEXT)}'
                search=([row['project_id'] for row in examined],[row['id'] for row in examined],q,q,q)
            rows=c.execute(f"""SELECT i.project_id,i.id,i.version,i.canonical_hash,i.payload,i.occurred_at,i.archived_at,f.fact,f.ordinality FROM memory.memory_items i
                CROSS JOIN LATERAL jsonb_array_elements(COALESCE(i.payload->'facts','[]'::jsonb)) WITH ORDINALITY AS f(fact,ordinality)
                WHERE {source} {text}
                ORDER BY (i.payload->>'validation_status'='validated') DESC,i.occurred_at DESC,i.project_id,i.id,f.ordinality LIMIT %s""",(*wanted,*search,min(max(limit,1),MAX_FACT_LINKS+1))).fetchall()
            found.extend(self._native_fact(row) for row in rows)
            return found

    def _native_fact(self,row):
        fact=row['fact']
        return dict(fact,ref=f"native:{row['project_id']}:{row['id']}:{row['version']}:{row['ordinality']}",project_id=row['project_id'],item_id=row['id'],version=row['version'],canonical_hash=row['canonical_hash'],title=row['payload'].get('title',''),category=row['payload'].get('category',''),tags=row['payload'].get('tags',[]),source=row['payload'].get('source'),validation_status=row['payload'].get('validation_status','unverified'),evidence=fact['evidence_quote'],superseded=False,validity='declared' if fact.get('valid_from') or fact.get('valid_until') else 'unknown',recorded_at=clean(row['occurred_at']),**({'archived':True} if row['archived_at'] else {}))

    def get_native_fact(self,actor,project_id,item_id,version,ordinal):
        with self.transaction() as c:
            self._require(c,actor,project_id,'read')
            row=c.execute("""SELECT i.*,f.fact,f.ordinality FROM memory.memory_items i
                CROSS JOIN LATERAL jsonb_array_elements(COALESCE(i.payload->'facts','[]'::jsonb)) WITH ORDINALITY AS f(fact,ordinality)
                JOIN memory.projects p ON p.id=i.project_id
                WHERE i.project_id=%s AND i.id=%s AND i.version=%s AND f.ordinality=%s
                AND NOT i.deleted AND i.superseded_by IS NULL
                AND COALESCE((p.policy->>'temporal_projection')::boolean,false)""",(project_id,str(item_id),version,ordinal)).fetchone()
            if not row:
                raise NotFound()
            return self._native_fact(row)

    def graph_data(self,actor,request):
        request=as_dict(request)
        projects=request['project_ids']
        q=request.get('q','')
        limit=min(max(request.get('limit',100),1),100)
        layers=request.get('layers',['episodic','documental','temporal'])
        view=_Map(limit)
        with self.transaction() as c:
            require_each(self,c,actor,projects,'read')
            projected={row['id'] for row in c.execute("SELECT id FROM memory.projects WHERE id=ANY(%s) AND COALESCE((policy->>'temporal_projection')::boolean,false)",(projects,))} if 'temporal' in layers else set()
        memories,documents,facts=[],{},[]
        if 'episodic' in layers:
            for item in self.search_items(actor,projects,q,limit,request.get('categories'),request.get('tags')):
                if item.get('lexical_match'):
                    continue  # graph nodes come from exact lexical matches only; approximate title matches would be unmarked nodes
                if view.node({'id':item['ref'],'name':item.get('title',''),'type':'memory','project_id':item['project_id'],'category':item.get('category',''),'tags':item.get('tags',[]),'ref':item['ref'],'validation_status':item['validation_status']}):
                    memories.append(item)
        if 'documental' in layers:
            for pid,doc in _documents(self,actor,projects,limit,q,request.get('categories'),request.get('tags')):
                found=_document_node(pid,doc['document_id'],doc['version'],doc['title'],doc.get('category',''),doc.get('tags',[]))
                if view.node(found):
                    documents[pid,doc['document_id']]=found
        if 'temporal' in layers:
            found=self.search_native_facts(actor,projects,q,MAX_FACT_LINKS+1,request.get('categories'),request.get('tags'))
            view.truncated['links']=len(found)>MAX_FACT_LINKS or getattr(found,'scan_limited',False)
            for fact in found[:MAX_FACT_LINKS]:
                ends=[_entity_node(fact['project_id'],value,f"episodic:{fact['project_id']}:{fact['item_id']}:{fact['version']}",fact['validation_status']) for value in (fact['subject'],fact['object'])]
                for end in ends:
                    view.node(end)
                facts.append((fact,ends))
        view.facts(facts)
        if memories:
            related,more=_related(self,actor,projects,memories,documents,'documental' in layers)
            view.truncated['links']|=more
            view.memories([_edges(item,old,documents,item['project_id'] in projected) for item,old in related])
            view.facts(facts)  # those whose two entities entered with the memories that mention them
        if any(fact['ref'] not in view.drawn for fact,_ in facts):  # an entity of it did not fit
            view.truncated['links']=True
        return view.answer(projects)
