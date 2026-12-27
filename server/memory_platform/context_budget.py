"""`context` with `max_tokens` (memory-learning T-04): an index of the recent, the validated and the relevant whose whole answer fits the budget.

`groups` reads what can enter, in one transaction, and `fit` shares the room out. Without `max_tokens` nothing here runs.
"""
import json
import math
from datetime import timezone

from .agent_tools import WARNING, untrusted
from .auth_scope import require_each

# Measured by T-01 with the real count of the provider, over 16 synthetic texts: index lines with an identifier take 1.85 characters per token in Spanish and 1.97 in English; prose, 2.58 and 3.71.
# The lines measured were those of kairos-mem: the ones of this index (`[episodic:project:uuid:version]`) are still to be measured. The minimum of `max_tokens` follows from it.
CHARS_PER_TOKEN = 2
TECHNICAL = 'agent-activity'  # the lifecycle of the client, never knowledge
PER_PROJECT = 20
RECENT_WINDOW = 2000  # the newest memories of each project looked at for PER_PROJECT that pass the filters; the scan stops when it has them
RECENT_TOTAL = 10000  # the same for all the projects together: with more than five, each one has less
TITLE_CHARS = 100
SHORTER_TITLES = (TITLE_CHARS, 60, 30, 1)
EXCERPT_CHARS = 300
QUOTAS = {'relevant': 0.5, 'validated': 0.3, 'recent': 0.2}  # in the order in which they choose
SENT = ('recent', 'validated', 'relevant')  # in the order in which they are written

FILTERS = "(%(categories)s::text[] IS NULL OR f.category=ANY(%(categories)s)) AND (%(tags)s::text[] IS NULL OR f.tags ?| %(tags)s) AND NOT (coalesce(f.category,'')=ANY(%(excluded)s::text[]))"
FIELDS = "AS f(title text,category text,tags jsonb,content text,validation_status text)"
# Written as in the index `memory_items_validated` (schema version 22), which gives them in order: no window hides an old rule behind newer memories.
VALIDATED = "AND i.payload->>'validation_status'='validated'"
NEWEST = f"""SELECT r.* FROM unnest(%(projects)s::text[]) AS p(id) CROSS JOIN LATERAL (
        SELECT p.id AS project_id,w.id,w.version,w.occurred_at,f.title,f.validation_status,length(f.content) AS size,left(f.content,1000) AS excerpt
        FROM (SELECT i.id,i.version,i.occurred_at,i.payload FROM memory.memory_items i WHERE i.project_id=p.id AND NOT i.deleted AND i.superseded_by IS NULL AND (%(archived)s OR i.archived_at IS NULL) {{only}}
              ORDER BY i.occurred_at DESC,i.id DESC LIMIT %(window)s) w CROSS JOIN LATERAL jsonb_to_record(w.payload) {FIELDS}
        WHERE {FILTERS}
        ORDER BY w.occurred_at DESC,w.id DESC LIMIT %(limit)s) r ORDER BY r.occurred_at DESC,r.project_id,r.id"""
RECENT_SQL, VALIDATED_SQL = NEWEST.format(only=''), NEWEST.format(only=VALIDATED)
FOUND = f"""SELECT 'item' AS kind,i.project_id,i.id,i.version,i.occurred_at,length(f.content) AS size FROM unnest(%(projects)s::text[],%(items)s::text[]) AS w(project_id,id)
        JOIN memory.memory_items i ON i.project_id=w.project_id AND i.id=w.id CROSS JOIN LATERAL jsonb_to_record(i.payload) {FIELDS}
        WHERE NOT i.deleted AND i.superseded_by IS NULL AND (%(archived)s OR i.archived_at IS NULL) AND {FILTERS}
    UNION ALL SELECT 'document',d.project_id,d.id,d.version,NULL,length(f.content) FROM unnest(%(projects)s::text[],%(items)s::text[]) AS w(project_id,id)
        JOIN memory.documents d ON d.project_id=w.project_id AND d.id=w.id CROSS JOIN LATERAL jsonb_to_record(d.body) {FIELDS}
        WHERE NOT d.deleted AND {FILTERS}"""


def exclusions(request):
    """The categories no group may have. The technical captures stay out unless they are asked for by their name."""
    return [*request.exclude_categories, *({TECHNICAL} - set(request.categories or []))]


def groups(store, actor, request, hits):
    """`{group: [row, ...]}` for the search `request`, which already has the `exclusions`, and its `hits`: permissions, filters, versions and withdrawals are checked again here, for the three."""
    projects = list(dict.fromkeys(request.project_ids))
    filters = {'categories': request.categories or None, 'tags': request.tags or None, 'excluded': request.exclude_categories, 'archived': request.include_archived}
    newest = {'projects': projects, 'limit': PER_PROJECT, **filters}
    with store.transaction() as c:
        require_each(store, c, actor, projects, 'read')
        recent, validated = [], []
        if request.layers is None or 'episodic' in request.layers:
            recent = c.execute(RECENT_SQL, {**newest, 'window': min(RECENT_WINDOW, RECENT_TOTAL // len(projects))}).fetchall()
            validated = c.execute(VALIDATED_SQL, {**newest, 'window': None}).fetchall()
        current = c.execute(FOUND, {**filters, 'projects': [hit['project_id'] for hit in hits], 'items': [hit['item_id'] for hit in hits]}).fetchall() if hits else []
    current = {(value['kind'], value['project_id'], value['id'], value['version']): value for value in current}
    relevant = []
    for hit in hits:
        kind = 'document' if hit['layer'] == 'documental' else 'item'
        value = current.get((kind, hit['project_id'], hit['item_id'], hit['version']))
        if value:
            about = 'hecho' if hit['layer'] == 'temporal' else 'documento · ' + cost(value) if kind == 'document' else dated(value, hit['validation_status'])
            relevant.append({'key': (kind, hit['project_id'], hit['item_id']), 'ref': hit['ref'], 'title': hit['title'], 'about': about, 'excerpt': hit['excerpt']})
    return {'recent': [memory(value) for value in recent], 'validated': [memory(value) for value in validated], 'relevant': relevant}


def cost(value):
    return '~%d tokens' % math.ceil((value['size'] or 0) / CHARS_PER_TOKEN)


def dated(value, status):
    return ' · '.join((value['occurred_at'].astimezone(timezone.utc).date().isoformat(), status, cost(value)))


def memory(value):
    return {'key': ('item', value['project_id'], value['id']), 'ref': 'episodic:%s:%s:%d' % (value['project_id'], value['id'], value['version']), 'title': value['title'] or '',
            'about': dated(value, value['validation_status'] or 'observed'), 'excerpt': value['excerpt'] or ''}


def short(text, limit):
    """In one line, so that no title or text can pass for another entry of the index."""
    text = ' '.join(text.split())
    return text if len(text) <= limit else text[:limit - 1] + '…'


def line(row, limit=TITLE_CHARS):
    return '[%s] %s · %s\n' % (row['ref'], short(row['title'], limit), row['about'])


def inside(text):
    """The characters `text` takes inside a JSON string: quotes, backslashes and control characters are escaped, the rest is not."""
    return len(json.dumps(text, ensure_ascii=False)) - 2


def sent(value):
    """The characters of the answer in the longest form in which it is sent: the text of both MCPs, with its warning and its indentation (`/v1` sends the same, compact)."""
    return len(json.dumps(untrusted(value), ensure_ascii=False, indent=2))


def fit(search, groups, max_tokens, max_chars):
    """The answer of `context`: first one line of each group, then each one fills its share, then what is left goes to lines and at last to excerpts."""
    def answer(context, truncated, tokens, split):
        return {**search, 'items': [], 'backends': {layer: {key: status[key] for key in ('status', 'reason') if key in status} for layer, status in search['backends'].items()},
                'context': context, 'warnings': [WARNING], 'truncated': truncated,
                'budget': {'max_tokens': max_tokens, 'estimated_tokens': tokens, 'chars_per_token': CHARS_PER_TOKEN, 'split': split}}

    room = max_tokens * CHARS_PER_TOKEN - sent(answer('', False, max_tokens, {group: {'items': 999, 'tokens': max_tokens} for group in SENT}))
    chosen, texts, used, written = set(), {group: [] for group in SENT}, dict.fromkeys(SENT, 0), 0

    def fits(*new):
        return sum(used.values()) + sum(map(inside, new)) <= room and written + sum(map(len, new)) <= max_chars

    def take(group, row, text):
        nonlocal written
        chosen.add(row['key'])
        texts[group].append([text, row])
        used[group] += inside(text)
        written += len(text)

    def fill(group, share):
        for row in groups[group]:
            if row['key'] not in chosen:
                text = line(row)
                if used[group] + inside(text) > share or not fits(text):
                    return
                take(group, row, text)

    first = {}
    for group in QUOTAS:
        row = next((row for row in groups[group] if row['key'] not in {other['key'] for other in first.values()}), None)
        if row:
            first[group] = row
    limit = next((limit for limit in SHORTER_TITLES if fits(*(line(row, limit) for row in first.values()))), SHORTER_TITLES[-1])
    for group, row in first.items():
        if fits(line(row, limit)):
            take(group, row, line(row, limit))
    for group, share in QUOTAS.items():
        fill(group, room * share)
    for group in QUOTAS:
        fill(group, room)
    truncated = any(row['key'] not in chosen for rows in groups.values() for row in rows)
    for group in QUOTAS:
        for entry in texts[group]:
            excerpt = short(entry[1]['excerpt'], EXCERPT_CHARS)
            text = '  ' + excerpt + '\n'
            if excerpt and fits(text):
                entry[0] += text
                used[group] += inside(text)
                written += len(text)
            elif excerpt:
                truncated = True
    context = ''.join(text for group in SENT for text, _ in texts[group])
    split = {group: {'items': len(texts[group]), 'tokens': math.ceil(used[group] / CHARS_PER_TOKEN)} for group in SENT}
    tokens = max_tokens
    for _ in range(2):  # the number is part of what is counted: it only gets shorter, and once
        tokens = math.ceil(sent(answer(context, truncated, tokens, split)) / CHARS_PER_TOKEN)
    return answer(context, truncated, tokens, split)
