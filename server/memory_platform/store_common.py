"""Helpers shared by the Store domain mixins (re-exported by store.py)."""
import hashlib
import json
import uuid
import re
from datetime import datetime, timezone

from .errors import MemoryError


def as_dict(value):
    return value.model_dump(mode='json', exclude_none=True) if hasattr(value, 'model_dump') else dict(value)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def new_id():
    return str(uuid.uuid4())

def lexical_query(q, match_mode):
    if match_mode == 'all':
        return 'plainto_tsquery',q
    if match_mode != 'any':
        raise MemoryError('invalid_query_mode','Unsupported lexical query mode',422)
    return 'websearch_to_tsquery',' OR '.join(re.findall(r'\w+',q,flags=re.UNICODE)[:64])


# Lexical configurations searched together: the stored `simple` vector (as before) and the Spanish and English
# vectors built over unaccented text. A row matches when any configuration matches; its rank is the best of them.
_LANGUAGES = (('spanish','es'),('english','en'))


def fts_match(function, vector='search_vector'):
    """SQL predicate over the stored vectors of the table; takes three `%s` (the query once per configuration).

    `vector` may carry an alias prefix, e.g. ``i.search_vector``.
    """
    parts=[f"{vector} @@ {function}('simple',%s)"]
    parts+=[f"{vector}_{suffix} @@ {function}('{config}',memory.kairos_unaccent(%s))" for config,suffix in _LANGUAGES]
    return '('+' OR '.join(parts)+')'


def fts_rank(function, vector='search_vector'):
    """SQL rank expression (maximum over the configurations); takes three `%s`, like :func:`fts_match`."""
    parts=[f"ts_rank_cd({vector},{function}('simple',%s))"]
    parts+=[f"ts_rank_cd({vector}_{suffix},{function}('{config}',memory.kairos_unaccent(%s)))" for config,suffix in _LANGUAGES]
    return 'GREATEST('+','.join(parts)+')'


def fts_inline(expression, function='plainto_tsquery'):
    """Predicate for text matched by the three configurations; takes three `%s`, like :func:`fts_match`.

    The vectors are computed for each row (about 1 s per million characters), so the caller bounds the rows or the text it examines.
    """
    parts=[f"to_tsvector('simple',{expression}) @@ {function}('simple',%s)"]
    parts+=[f"to_tsvector('{config}',memory.kairos_unaccent({expression})) @@ {function}('{config}',memory.kairos_unaccent(%s))" for config,_suffix in _LANGUAGES]
    return '('+' OR '.join(parts)+')'


# Trigram fallback (pg_trgm): completes a lexical answer shorter than `limit` with titles close to the query.
# `word_similarity` between the query and the title key (see memory.trigram_key in schema.sql); recorded after the
# retrieval-eval run of T-17.
TRIGRAM_THRESHOLD = 0.3
# Own statement_timeout of the fallback (it can scan a large share of the titles); when it runs out the lexical rows are
# returned as they are and the answer says so (`LexicalResults.fuzzy_timed_out`).
TRIGRAM_FALLBACK_MS = 1000
# Smallest word (characters of \w) a query needs for the fallback: shorter words share a trigram with about half of the titles.
TRIGRAM_MIN_WORD = 3


class LexicalResults(list):
    """A list of search hits that also carries whether the trigram fallback ran out of time and whether the search stopped before the last memory."""
    fuzzy_timed_out = False
    scan_limited = False


def trigram_wanted(q, found, limit):
    """True when the fallback should run: fewer than `limit` hits and a query with a word of 3 or more characters."""
    return bool(q) and found < limit and any(len(word) >= TRIGRAM_MIN_WORD for word in re.findall(r'\w+',q,flags=re.UNICODE))


# Columns of memory.memory_items that Store._item reads; search paths select these instead of `*` so the three
# tsvector columns (large) never travel to Python. `alias` is a table alias such as 'i.'.
ITEM_COLUMNS = ('project_id','id','version','canonical_hash','event_type','payload','session_id','agent_id','occurred_at','deleted','superseded_by','archived_at')


def item_columns(alias=''):
    return ','.join(alias+name for name in ITEM_COLUMNS)


# The memories and the documents that the rows of a page are about, by their primary keys.
SUBJECTS = """SELECT 'memory' AS type,id,version,deleted,superseded_by,archived_at,payload->>'title' AS title FROM memory.memory_items WHERE project_id=%s AND id=ANY(%s)
    UNION ALL SELECT 'document',id,version,deleted,NULL,NULL,body->>'title' FROM memory.documents WHERE project_id=%s AND id=ANY(%s)"""


def with_subjects(c, project_id, rows):
    """`rows` of jobs, history or activity-log, each with `subject`: what it is about, with the title of TODAY and never the text of the version of the row (T-14 of memory-learning). One statement
    for the whole page. The caller has checked `read` on the project. A withdrawn one and an erased one answer the same. A row of nothing that is stored gets no `subject`."""
    about = []
    for row in rows:
        source = row.get('body') or row  # an event of `history` keeps them in its body
        kind = 'document' if row.pop('resource_type', None) == 'document' else 'memory'  # only jobs have it, and only for this: the answer only gains `subject`
        about.append((row, kind, source.get('item_id'), source.get('version')))
    ids = list({item for _, _, item, _ in about if item})
    if not ids:
        return rows
    found = {(one['type'], one['id']): one for one in c.execute(SUBJECTS, (project_id, ids, project_id, ids)).fetchall()}
    for row, kind, item, version in about:
        now = found.get((kind, item))
        if not now:
            continue
        if now['deleted']:
            row['subject'] = {'type': kind, 'state': 'removed'}
            continue
        state = 'archived' if now['archived_at'] else 'replaced' if now['superseded_by'] else 'live'
        row['subject'] = {'type': kind, 'state': state, 'title': (now['title'] or '').strip() or None, 'older': version is not None and int(version) < now['version']}
    return rows


def unarchived(alias='',include_archived=False):
    """The condition that hides the archived memories, unless they were asked for."""
    return '' if include_archived else f' AND {alias}archived_at IS NULL'


def within(alias='',between=None):
    """The condition that keeps the memories dated between two moments, both included and either of them None. The values go in the text of the query and not as parameters: they
    come from `isoformat()` of a `datetime` in UTC, which only gives digits and `-:T+.`, and eight queries with an order of parameters of their own do not have to change it."""
    if not between:
        return ''
    return ''.join(f" AND {alias}occurred_at{sign}'{moment.astimezone(timezone.utc).isoformat()}'::timestamptz" for sign,moment in zip(('>=','<='),between) if moment)


def dated(between):
    """The filter by dates as an argument that is only there when it was asked for."""
    return {'between':between} if between else {}


def clean(value):
    """Convert database UUID/datetime values without leaking internal row objects."""
    return json.loads(json.dumps(value, default=lambda v: v.isoformat() if isinstance(v, datetime) else str(v)))
