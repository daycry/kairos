"""What each session of a page was about (T-92, CA-08 point 1): a title and the initiatives, taken from its live memories, because the id of a session tells a person nothing."""
import json

WINDOW = 100  # the newest live memories of a session that are looked at
TITLE = 200
INITIATIVES = 3
SUMMARY = 16_384  # characters: the summary a client leaves when a session ends is far shorter

# One query for the whole page (at most 100 sessions), each one through the index `memory_items_session`. The technical captures (`agent-activity`) name nothing. The title is the one of the newest
# memory that somebody saved, and only without any, the one of the automatic summary (`agent-session`). `iniciativa:` has 11 characters.
HEADINGS = """WITH recent AS MATERIALIZED (
        SELECT s.id AS session_id,m.id,m.occurred_at,m.title,m.tags,m.category IS NOT DISTINCT FROM 'agent-session' AS automatic,
            CASE WHEN m.category='agent-session' AND char_length(m.content)<=%(summary)s THEN m.content END AS summary
        FROM unnest(%(sessions)s::text[]) AS s(id) CROSS JOIN LATERAL (
            SELECT i.id,i.occurred_at,f.title,f.category,f.tags,f.content FROM (SELECT x.id,x.occurred_at,x.payload FROM memory.memory_items x
                WHERE x.project_id=%(project)s AND x.session_id=s.id AND NOT x.deleted AND x.superseded_by IS NULL AND x.archived_at IS NULL ORDER BY x.occurred_at DESC,x.id DESC LIMIT %(window)s) i
            CROSS JOIN LATERAL jsonb_to_record(i.payload) AS f(title text,category text,tags jsonb,content text)) m
        WHERE m.category IS DISTINCT FROM 'agent-activity'
    ), named AS (
        SELECT q.session_id,array_agg(q.name ORDER BY q.memories DESC,q.name COLLATE "C") AS initiatives FROM (
            SELECT r.session_id,left(btrim(substr(t.tag,12)),%(title)s) AS name,count(DISTINCT r.id) AS memories
            FROM recent r CROSS JOIN LATERAL jsonb_array_elements_text(CASE WHEN jsonb_typeof(r.tags)='array' THEN r.tags ELSE '[]'::jsonb END) AS t(tag)
            WHERE starts_with(t.tag,'iniciativa:') GROUP BY 1,2) q
        WHERE q.name<>'' GROUP BY q.session_id
    ), titled AS (
        SELECT r.session_id,(array_agg(left(r.title,%(title)s) ORDER BY r.automatic,r.occurred_at DESC,r.id DESC) FILTER (WHERE btrim(r.title)<>''))[1] AS title,
            (array_agg(r.summary ORDER BY r.occurred_at DESC,r.id DESC) FILTER (WHERE r.summary IS NOT NULL))[1] AS summary
        FROM recent r GROUP BY r.session_id
    ) SELECT t.session_id,t.title,t.summary,n.initiatives FROM titled t LEFT JOIN named n ON n.session_id=t.session_id"""


def _of_summary(content):
    """The initiative that `kairos-mem` writes in the summary of a session."""
    try:
        name = json.loads(content or '').get('iniciativa')
    except (ValueError, AttributeError, RecursionError):
        return []
    return [name.strip()[:TITLE]] if isinstance(name, str) and name.strip() else []


def headed(c, project, sessions):
    """The same sessions with `title` (null when nothing gives one) and `initiatives`, the most named first."""
    if not sessions:
        return sessions
    found = {row['session_id']: row for row in c.execute(HEADINGS, {'sessions': [row['id'] for row in sessions], 'project': project, 'window': WINDOW, 'title': TITLE, 'summary': SUMMARY}).fetchall()}
    return [{**row, 'title': (known := found.get(row['id'], {})).get('title'), 'initiatives': (known.get('initiatives') or _of_summary(known.get('summary')))[:INITIATIVES]} for row in sessions]
