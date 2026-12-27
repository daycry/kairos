"""T-11 of memory-learning: the queue of memories that nobody uses, and the archiving. On isolated PostgreSQL; the erasures are the real `erasure.erase`."""
import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import threading
import time
import unittest
from unittest.mock import patch
import uuid

from memory_platform import config, oauth_routes, observability, review, usage, worker
from memory_platform.app import session_cookie
from memory_platform.errors import MemoryError, NotFound
from memory_platform.store import Store
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.schema_history import SCHEMA_V22
from memory_platform.tests.test_erasure import OTHER, SECRET
from memory_platform.tests.test_migrations_additive import additive_violations, assert_contiguous_versions, catalog_snapshot, latest_version
from memory_platform.tests.test_usage import DAY, ORIGIN, UsageFixture

PACKAGE = Path(review.__file__).parent
TERM = review.DEFAULT_DAYS


class ReviewFixture(UsageFixture):
    def setUp(self):
        super().setUp()
        self.validator, self.headers = self.key('p1', 'p2', scopes=('read', 'write', 'validate'))

    def aged(self, item, days):
        """As if the memory and the events that brought it were that old."""
        self.sql("UPDATE memory.memory_items SET occurred_at=now()-make_interval(days=>%s) WHERE id=%s", days, item)
        self.sql("UPDATE memory.events SET created_at=now()-make_interval(days=>%s) WHERE body->>'item_id'=%s", days, item)
        return item

    def old(self, days=TERM + 20, project='p1', word=OTHER, evidence=(), status='observed', **changes):
        payload = {'title': f'Title {word}', 'content': f'Content with {word} inside', 'source': {'uri': 'fixture://x'}, 'evidence': list(evidence) or ['fixture://x'], 'validation_status': status}
        return self.aged(self.ingest(word, project_id=project, payload=payload, **changes)[0]['item_id'], days)

    def used(self, item, *ago, project='p1', **counts):
        """Rows of use so many days ago: no batch may bring days that old."""
        counts = {'injected': 0, 'cited': 0, 'opened': 0, **counts}
        self.sql("""INSERT INTO memory.item_usage(project_id,item_id,day,injected,cited,opened) SELECT %s,%s,(now() AT TIME ZONE 'UTC')::date-ago,%s,%s,%s FROM unnest(%s::int[]) ago
            ON CONFLICT(project_id,item_id,day) DO UPDATE SET injected=EXCLUDED.injected,cited=EXCLUDED.cited,opened=EXCLUDED.opened""", project, item, counts['injected'], counts['cited'], counts['opened'], list(ago))

    def measured(self, project='p1', ago=(TERM + 5, *range(40))):
        """A project whose clients send what they inject: a recent memory has it all."""
        witness = self.memory('witness1', project_id=project)
        self.used(witness, *ago, project=project, injected=1)
        return witness

    def maintain(self, days=TERM, store=None):
        """The daily maintenance, whenever the last one was."""
        self.sql("UPDATE memory.review_runs SET ran_at=now()-interval '2 days'")
        review.Maintenance(store or self.store, days).run()
        return self.queue()

    def queue(self):
        return {row['item_id']: (row['kind'], row['status']) for row in self.sql('SELECT item_id,kind,status FROM memory.review_queue')}

    def entry(self, item):
        return self.sql('SELECT * FROM memory.review_queue WHERE item_id=%s', item)[0]

    def decide(self, item, action, days=TERM, snooze=None, actor=None):
        return review.decide(self.store, actor or self.validator, 'p1', self.entry(item)['id'], action, snooze, days)

    def archive(self, item, wanted=True, actor=None, project='p1'):
        return review.archive(self.store, actor or self.validator, project, item, wanted, TERM)

    def silent_for(self, item):
        """Days until it can be proposed again, or None."""
        quiet = self.entry(item)['quiet_until']
        return quiet and round((quiet - datetime.now(timezone.utc)) / DAY)

    def audited(self, item):
        return [(row['action'], row['actor_id']) for row in self.sql("SELECT action,actor_id FROM memory.audit_events WHERE resource_id=%s AND (action LIKE 'review.%%' OR action LIKE '%%archived') ORDER BY id", item)]


class ProposalTests(ReviewFixture):
    """What is proposed and what never is (CA-09). `self.control` is a memory that nobody uses: it is there in each test, so a queue without it proves nothing."""

    def setUp(self):
        super().setUp()
        self.witness, self.control = self.measured(), self.old()

    def assert_only_the_control(self):
        self.assertEqual(self.maintain(), {self.control: ('archive', 'open')})

    def test_what_nobody_uses_is_proposed_once(self):
        self.assert_only_the_control()
        first = self.entry(self.control)
        self.assert_only_the_control()
        self.assertEqual(self.entry(self.control), first)
        self.assertEqual(self.sql("SELECT duration_ms IS NOT NULL AS timed,proposed,error_code FROM memory.review_runs WHERE project_id='p1'"), [{'timed': True, 'proposed': 0, 'error_code': None}])

    def test_to_be_injected_is_not_a_use(self):
        self.used(self.control, 0, 5, injected=9)
        self.assert_only_the_control()

    def test_what_was_used_before_the_term_is_proposed_and_within_it_is_not(self):
        self.used(self.control, TERM + 1, cited=1)
        for ago, counts in ((TERM, {'opened': 1}), (3, {'cited': 1})):
            self.used(self.old(), ago, **counts)
        self.assert_only_the_control()

    def test_the_validated_is_never_proposed_for_the_archive_but_to_be_read_again(self):
        valid = self.old(status='validated')
        self.used(self.old(status='validated'), 3, opened=1)
        self.assertEqual(self.maintain(), {self.control: ('archive', 'open'), valid: ('review', 'open')})

    def test_what_a_live_memory_cites_is_not_proposed(self):
        by_reference, by_id, archived, withdrawn, itself = (self.old() for _ in range(5))
        self.memory(payload={'title': 't', 'content': 'c', 'source': {'uri': 'x:y'}, 'evidence': [f'episodic:p1:{by_reference}:1', 'see ' + by_id.upper()]})
        self.archive(self.memory(payload={'title': 't', 'content': 'c', 'source': {'uri': 'x:y'}, 'evidence': [archived]}))
        gone = self.memory(payload={'title': 't', 'content': 'c', 'source': {'uri': 'x:y'}, 'evidence': [withdrawn]})
        self.sql('UPDATE memory.memory_items SET deleted=true WHERE id=%s', gone)
        self.sql("UPDATE memory.memory_items SET payload=payload||jsonb_build_object('evidence',jsonb_build_array(id)) WHERE id=%s", itself)
        self.assertEqual(set(self.maintain()), {self.control, withdrawn, itself})

    def test_what_has_a_live_extraction_is_not_proposed(self):
        source, other = self.old(generate=True), self.old(generate=True)
        child = self.extract(source, OTHER)
        self.sql('UPDATE memory.memory_items SET deleted=true WHERE id=%s', self.extract(other, OTHER))
        self.assertEqual(set(self.maintain()), {self.control, other, child})

    def test_what_replaced_another_is_not_proposed(self):
        first = self.old()
        self.aged(self.ingest(OTHER, payload={'title': 't', 'content': 'c', 'source': {'uri': 'x:y'}, 'supersedes': first})[0]['item_id'], TERM + 10)
        self.assert_only_the_control()

    def test_what_is_recent_or_arrived_a_short_time_ago_is_not_proposed(self):
        self.old(TERM - 1)
        late = self.old()
        self.sql("UPDATE memory.events SET created_at=now() WHERE body->>'item_id'=%s", late)
        new_version = self.old()
        self.ingest(OTHER, new_version, 2, occurred_at='2020-01-01T00:00:00Z')
        self.assert_only_the_control()

    def test_what_arrived_nobody_knows_when_is_not_proposed(self):
        item = self.old()
        self.sql("DELETE FROM memory.events WHERE body->>'item_id'=%s", item)
        self.assert_only_the_control()

    def test_an_extraction_is_as_old_as_its_source(self):
        source = self.old(generate=True)
        child = self.extract(source, OTHER)
        self.assertEqual(set(self.maintain()), {self.control, child}, 'the extraction itself is of today and does not count')
        self.sql("UPDATE memory.events SET created_at=now() WHERE body->>'item_id'=%s", source)
        self.assertEqual(set(self.maintain()), {self.control}, 'its source arrived today')

    def test_what_is_withdrawn_replaced_archived_or_erased_is_not_proposed(self):
        withdrawn, erased, archived = self.old(), self.old(word=SECRET), self.old()
        self.ingest(OTHER, withdrawn, 2, event_type='delete')
        self.eraser(erased)()
        self.archive(archived)
        self.sql('DELETE FROM memory.review_queue')
        self.assert_only_the_control()

    def test_a_project_that_sends_no_use_is_not_looked_at(self):
        item = self.old(project='p2')
        self.used(item, TERM + 9, project='p2', opened=1)  # what Kairos counts by itself says nothing of the clients
        self.used(self.memory(project_id='p2'), *range(40), project='p2', opened=1)
        self.assert_only_the_control()
        self.measured('p2')
        self.assertEqual(set(self.maintain()), {self.control, item})

    def test_the_measure_has_to_be_older_than_the_term_and_regular_and_recent(self):
        for name, ago, enough in (('younger than the term', range(TERM + 1), False), ('29 days', (TERM + 1, *range(29)), False), ('30 days', (TERM + 1, *range(30)), True),
                                  ('nothing in the last 30', (TERM + 1, *range(30, 90)), False), ('the last one 29 days ago', (TERM + 1, *range(29, 90)), True)):
            with self.subTest(name):
                self.sql('DELETE FROM memory.item_usage')
                self.sql('DELETE FROM memory.review_queue')
                self.used(self.witness, *ago, injected=1)
                self.assertEqual(set(self.maintain()), {self.control} if enough else set())

    def test_the_term_is_the_one_of_the_setting_and_zero_proposes_nothing(self):
        self.assertEqual(self.maintain(0), {})
        self.assertEqual(self.sql('SELECT 1 FROM memory.review_runs'), [])
        self.assertEqual(self.maintain(365), {}, 'nobody has measured for a year')
        self.assert_only_the_control()

    def test_what_stops_being_true_goes_and_what_was_decided_stays_until_its_silence_is_over(self):
        used, validated, withdrawn, archived, rejected, snoozed = items = [self.old() for _ in range(6)]
        self.assertEqual(set(self.maintain()), {self.control, *items})
        self.decide(rejected, 'reject'), self.decide(snoozed, 'snooze')
        for item in (used, rejected, snoozed):
            self.used(item, 0, opened=1)
        self.sql("""UPDATE memory.memory_items SET payload=payload||'{"validation_status":"validated"}' WHERE id=%s""", validated)
        self.sql('UPDATE memory.memory_items SET deleted=true WHERE id=%s', withdrawn)
        self.archive(archived)
        self.assertEqual(self.maintain(), {self.control: ('archive', 'open'), rejected: ('archive', 'rejected'), snoozed: ('archive', 'snoozed'), archived: ('archive', 'accepted')})
        self.assertEqual(self.maintain()[validated], ('review', 'open'), 'the next day it is proposed as what it is now')
        self.sql("UPDATE memory.review_queue SET quiet_until=now()-interval '1 minute' WHERE status IN ('rejected','snoozed')")
        self.assertEqual(set(self.maintain()), {self.control, validated, archived})

    def test_at_most_500_wait_the_oldest_first_and_only_the_ones_that_are_seen_count(self):
        self.sql("""INSERT INTO memory.memory_items(project_id,id,version,canonical_hash,event_type,payload,session_id,agent_id,occurred_at,search_vector)
            SELECT 'p1',lpad(n::text,8,'0')||'-0000-4000-8000-000000000000',1,'h','note','{"title":"t","content":"c"}','s','a',now()-make_interval(days=>1000-n),''::tsvector FROM generate_series(1,520) n""")
        self.sql("INSERT INTO memory.events(id,project_id,canonical_hash,body,receipt,created_at) SELECT gen_random_uuid(),'p1','h',jsonb_build_object('item_id',id),'{}',now()-interval '300 days' FROM memory.memory_items WHERE id LIKE '%-0000-4000-8000-000000000000'")
        self.sql("INSERT INTO memory.item_versions SELECT 'p1',e.body->>'item_id',1,'h',jsonb_build_object('event_id',e.id) FROM memory.events e WHERE e.canonical_hash='h'")
        name = '{:08d}-0000-4000-8000-000000000000'.format
        self.assertEqual(set(self.maintain()), {name(n) for n in range(1, 501)})
        self.assertEqual(self.sql('SELECT proposed FROM memory.review_runs')[0]['proposed'], 500)
        self.sql('UPDATE memory.memory_items SET deleted=true WHERE id=ANY(%s)', [name(n) for n in range(1, 11)])
        self.decide(name(11), 'reject')
        self.assertEqual({item for item, (_, status) in self.maintain().items() if status == 'open'}, {name(n) for n in range(12, 512)}, 'the ten that nobody sees make room, and so does the decided')
        for n in range(12, 22):
            self.used(name(n), 0, opened=1)
        with self.psycopg.connect(self.dsn) as busy:
            taken = [name(n) for n in range(12, 17)]
            busy.execute('SELECT 1 FROM memory.memory_items WHERE id=ANY(%s) FOR UPDATE', (taken,))
            left = {item for item, (_, status) in self.maintain().items() if status == 'open'}
        self.assertEqual(left, {*taken, *(name(n) for n in range(22, 512))}, 'never more than 500: the ones that somebody has locked still count')

    def test_nothing_is_done_to_any_memory_without_somebody_who_asks_for_it(self):
        """CA-24: neither the validation, nor what replaces what, nor the archive."""
        items = [self.old(), self.old(status='validated')]
        before = self.sql('SELECT * FROM memory.memory_items ORDER BY id')
        self.assertTrue({self.control, *items} <= set(self.maintain()))
        self.assertEqual(self.sql('SELECT * FROM memory.memory_items ORDER BY id'), before)


class DecisionTests(ReviewFixture):
    def setUp(self):
        super().setUp()
        self.measured()
        self.item, self.valid = self.old(), self.old(status='validated')
        self.maintain()

    def reopened(self, item):
        """Whether it is proposed again when its silence is over, and not before."""
        self.maintain()
        still = self.entry(item)['status']
        self.sql('UPDATE memory.review_queue SET quiet_until=now() WHERE item_id=%s AND quiet_until IS NOT NULL', item)
        return still, self.maintain()[item][1]

    def test_each_decision_and_how_long_it_is_silent(self):
        for item, action, days, status, silent in ((self.item, 'snooze', None, 'snoozed', 30), (self.item, 'snooze', 7, 'snoozed', 7), (self.item, 'reject', None, 'rejected', 2 * TERM),
                                                   (self.valid, 'reject', None, 'rejected', 2 * TERM), (self.valid, 'accept', None, 'accepted', 2 * TERM)):
            with self.subTest(action=action, days=days):
                entry = self.entry(item)
                answer = self.decide(item, action, snooze=days)
                quiet = self.entry(item)['quiet_until']
                self.assertEqual(answer, {'id': str(entry['id']), 'kind': entry['kind'], 'status': status, 'item_id': item, 'snoozed_until': quiet if status == 'snoozed' else None})
                self.assertEqual(self.silent_for(item), silent)
                self.assertIsNone(self.sql('SELECT archived_at FROM memory.memory_items WHERE id=%s', item)[0]['archived_at'])
                self.assertEqual(self.reopened(item), (status, 'open'))
        self.assertEqual(self.audited(self.valid), [('review.rejected', self.validator['id']), ('review.accepted', self.validator['id'])])

    def test_to_accept_the_archive_archives_and_is_silent_while_it_is_archived(self):
        before = self.sql('SELECT * FROM memory.memory_items WHERE id=%s', self.item)[0]
        self.assertEqual(self.decide(self.item, 'accept')['status'], 'accepted')
        after = self.sql('SELECT * FROM memory.memory_items WHERE id=%s', self.item)[0]
        self.assertIsNotNone(after['archived_at'])
        self.assertEqual({**after, 'archived_at': None}, before)
        self.assertEqual((self.silent_for(self.item), self.reopened(self.item)), (None, ('accepted', 'accepted')))
        self.assertEqual(self.audited(self.item), [('review.accepted', self.validator['id']), ('memory.archived', self.validator['id'])])

    def test_the_same_decision_again_changes_nothing_and_another_one_is_a_conflict(self):
        for item, action, others in ((self.item, 'accept', ('reject', 'snooze')), (self.valid, 'reject', ('accept', 'snooze'))):
            first = self.decide(item, action)
            entry, audited = self.entry(item), self.audited(item)
            self.assertEqual(self.decide(item, action), first)
            for other in others:
                with self.assertRaises(MemoryError) as refused:
                    self.decide(item, other)
                self.assertEqual((refused.exception.code, refused.exception.status), ('review_conflict', 409))
            self.assertEqual((self.entry(item), self.audited(item)), (entry, audited))

    def test_what_was_postponed_can_be_decided(self):
        self.decide(self.item, 'snooze')
        self.assertEqual(self.decide(self.item, 'accept')['status'], 'accepted')

    def test_to_archive_what_was_validated_or_used_since_is_refused(self):
        def refused():
            with self.assertRaises(MemoryError) as error:
                self.decide(self.item, 'accept')
            self.assertEqual(self.entry(self.item)['status'], 'open')
            self.assertIsNone(self.sql('SELECT archived_at FROM memory.memory_items WHERE id=%s', self.item)[0]['archived_at'])
            return error.exception.code, error.exception.status
        self.used(self.item, 0, cited=1)
        self.assertEqual(refused(), ('review_stale', 409))
        self.used(self.item, 1, opened=1)
        self.assertEqual(refused(), ('review_stale', 409), 'the count of a day before the proposal, which arrived late')
        self.sql('DELETE FROM memory.item_usage WHERE item_id=%s', self.item)
        self.sql('UPDATE memory.memory_items SET superseded_by=%s WHERE id=%s', self.valid, self.item)
        self.assertEqual(refused(), ('review_stale', 409), 'the list no longer shows it')
        self.sql('UPDATE memory.memory_items SET superseded_by=NULL WHERE id=%s', self.item)
        self.sql("""UPDATE memory.memory_items SET payload=payload||'{"validation_status":"validated"}' WHERE id=%s""", self.item)
        self.assertEqual(refused(), ('review_stale', 409))
        self.assertEqual(self.audited(self.item), [])

    def test_to_read_it_before_deciding_does_not_stop_the_decision(self):
        web = self.client()
        self.assertEqual(web.post('/v1/details', json={'refs': [f'episodic:p1:{self.item}:1']}, headers=self.headers).status_code, 200)
        self.counter.flush(force=True)
        self.assertEqual(self.sql('SELECT opened FROM memory.item_usage WHERE item_id=%s', self.item), [{'opened': 1}])
        self.assertEqual(self.decide(self.item, 'accept')['status'], 'accepted')
        self.assertIsNotNone(self.sql('SELECT archived_at FROM memory.memory_items WHERE id=%s', self.item)[0]['archived_at'])

    def test_two_people_at_once_one_decides_and_the_other_gets_a_conflict(self):
        with self.store.transaction() as c:  # both arrive while somebody holds the memory
            c.execute('SELECT 1 FROM memory.memory_items WHERE id=%s FOR UPDATE', (self.item,))
            first, one = self.start(lambda: self.decide(self.item, 'accept'))
            self.waiting(1)
            second, two = self.start(lambda: self.decide(self.item, 'reject', actor=self.root))
            self.waiting(2)
        first.join(30), second.join(30)
        decided = [outcome['result']['status'] for outcome in (one, two) if 'result' in outcome]
        refused = [outcome['error'].code for outcome in (one, two) if 'error' in outcome]
        self.assertEqual((len(decided), refused), (1, ['review_conflict']))
        self.assertEqual(self.entry(self.item)['status'], decided[0])
        self.assertEqual(self.sql('SELECT archived_at IS NOT NULL AS archived FROM memory.memory_items WHERE id=%s', self.item)[0]['archived'], decided == ['accepted'])

    def test_the_permission_is_read_again_after_the_wait(self):
        actor = self.key('p1', scopes=('read', 'write', 'validate'))[0]
        for call in (lambda: self.decide(self.item, 'accept', actor=actor), lambda: self.archive(self.item, actor=actor)):
            with self.store.transaction() as c:
                c.execute('SELECT 1 FROM memory.memory_items WHERE id=%s FOR UPDATE', (self.item,))
                thread, outcome = self.start(call)
                self.waiting(1)
                self.sql("UPDATE memory.api_keys SET scopes='[\"read\"]' WHERE id=%s", actor['key_id'])
            thread.join(30)
            self.assertEqual(getattr(outcome.get('error'), 'status', None), 403, outcome)
            self.sql("UPDATE memory.api_keys SET scopes='[\"read\",\"write\",\"validate\"]' WHERE id=%s", actor['key_id'])
        self.assertEqual((self.entry(self.item)['status'], self.audited(self.item)), ('open', []))


class ArchiveTests(ReviewFixture):
    def test_to_archive_and_back_leaves_everything_else_as_it_was(self):
        """CA-10: the text, the hash, the versions and the relations, with an extraction, a replaced memory and a collection."""
        first = self.memory(generate=True)
        child = self.extract(first, OTHER)
        last = self.ingest(OTHER, payload={'title': 't', 'content': 'c', 'source': {'uri': 'x:y'}, 'supersedes': self.memory()})[0]['item_id']
        self.ingest(OTHER, last, 2)
        self.corpus('all')
        def everything():
            found = self.dump()
            for table in ('audit_events', 'review_queue', 'agent_corpus_queries'):
                found.pop(table)
            return found
        before = everything()
        for item in (first, child, last):
            answer = self.archive(item)
            self.assertEqual((answer['item_id'], answer['archived'], answer['archived_at'] is None), (item, True, False))
            self.assertEqual(self.archive(item), answer, 'to repeat it changes nothing')
        during = everything()
        self.assertEqual([table for table in before if before[table] != during[table]], ['memory_items'])
        for item in (first, child, last):
            for _ in range(2):
                self.assertEqual(self.archive(item, False), {'item_id': item, 'archived': False, 'archived_at': None})
            self.assertEqual(self.audited(item), [('memory.archived', self.validator['id']), ('memory.unarchived', self.validator['id'])])
        self.assertEqual(everything(), before)

    def test_what_comes_back_is_not_proposed_again_for_twice_the_term_also_without_a_proposal_before(self):
        self.measured()
        proposed, never, valid = self.old(), self.old(TERM + 10), self.old(status='validated')
        self.maintain()
        self.sql('DELETE FROM memory.review_queue WHERE item_id=ANY(%s)', [never, valid])
        for item in (proposed, never, valid):
            self.archive(item)
        self.assertEqual(self.queue(), {proposed: ('archive', 'accepted')})
        for item in (proposed, never, valid):
            self.archive(item, False)
            self.assertEqual(self.silent_for(item), 2 * TERM)
        self.assertEqual(self.maintain(), {proposed: ('archive', 'rejected'), never: ('archive', 'rejected'), valid: ('review', 'rejected')})

    def test_to_take_out_what_is_not_archived_writes_nothing(self):
        item = self.memory()
        self.assertEqual(self.archive(item, False)['archived'], False)
        self.assertEqual((self.queue(), self.audited(item)), ({}, []))

    def test_the_silence_with_the_proposals_off_is_the_one_of_the_default_term(self):
        self.assertEqual([review.silence(days) for days in (0, 90, 365)], [360, 180, 730])


class RouteTests(ReviewFixture):
    def setUp(self):
        super().setUp()
        self.measured()
        self.items = [self.old(TERM + 30 - n) for n in range(3)]
        self.maintain()
        self.web = self.client()

    def get(self, headers=None, project='p1', **params):
        return self.web.get(f'/v1/projects/{project}/review', params=params, headers=self.headers if headers is None else headers)

    def post(self, path, headers=None, **request):
        return self.web.post('/v1/' + path, headers=self.headers if headers is None else headers, **request)

    def test_the_list_and_its_pages(self):
        listed = self.get().json()
        self.assertEqual({key: value for key, value in listed['items'][0].items() if key not in ('id', 'created_at', 'item_id')},
                         {'kind': 'archive', 'status': 'open', 'title': f'Title {OTHER}', 'validation_status': 'observed', 'reason': 'unused', 'snoozed_until': None})
        self.assertEqual((listed['has_more'], listed['next_cursor'], listed['measured_since']), (False, None, str(self.today - (TERM + 5) * DAY)))
        self.assertEqual({entry['item_id'] for entry in listed['items']}, set(self.items))
        found, cursor = [], None
        for _ in range(3):
            page = self.get(limit=1, **({'cursor': cursor} if cursor else {})).json()
            found, cursor = found + page['items'], page['next_cursor']
        self.assertEqual((found, cursor), (listed['items'], None))
        cursor = self.get(limit=1).json()['next_cursor']
        for refused in ({'cursor': cursor, 'status': 'snoozed'}, {'cursor': 'nothing'}, {'limit': 0}, {'limit': 101}, {'status': 'other'}):
            self.assertEqual(self.get(**refused).status_code, 422, refused)

    def test_the_list_shows_what_lives_and_is_not_archived(self):
        first, second, third = self.items
        self.archive(first)
        self.sql('UPDATE memory.memory_items SET deleted=true WHERE id=%s', second)
        self.assertEqual([entry['item_id'] for entry in self.get().json()['items']], [third])
        self.assertEqual(self.get(status='accepted').json()['items'], [])
        self.post(f"projects/p1/review/{self.entry(third)['id']}", json={'action': 'snooze', 'snooze_days': 3})
        entry = self.get(status='snoozed').json()['items'][0]
        self.assertEqual((entry['item_id'], entry['snoozed_until'] is None), (third, False))
        self.assertEqual(self.get(project='p2').json(), {'items': [], 'next_cursor': None, 'has_more': False, 'measured_since': None, 'archive_after_days': TERM})

    def test_the_list_says_the_term_of_the_server_and_that_it_is_off_with_zero(self):
        self.assertEqual(self.get().json()['archive_after_days'], TERM, 'the default')
        for days in (90, 0):
            self.web = self.client(archive_after_days=days)
            listed = self.get().json()
            self.assertEqual((listed['archive_after_days'], len(listed['items'])), (days, 3), 'what was proposed stays to be decided')

    def test_to_decide_and_to_archive(self):
        item, other, _ = self.items
        entry = str(self.entry(item)['id'])
        self.assertEqual(self.post('projects/p1/review/' + entry, json={'action': 'accept'}).json(), {'id': entry, 'kind': 'archive', 'status': 'accepted', 'item_id': item, 'snoozed_until': None})
        refused = self.post('projects/p1/review/' + entry, json={'action': 'reject'})
        self.assertEqual((refused.status_code, refused.json()['error']['code']), (409, 'review_conflict'))
        for body in ({}, {'action': 'delete'}, {'action': 'accept', 'snooze_days': 3}, {'action': 'snooze', 'snooze_days': 0}, {'action': 'snooze', 'snooze_days': 366}, {'action': 'accept', 'who': 'x'}):
            self.assertEqual(self.post(f"projects/p1/review/{self.entry(other)['id']}", json=body).status_code, 422, body)
        archived = self.post(f'notes/{other.upper()}/archive', params={'project_id': 'p1'}).json()
        self.assertEqual((archived['item_id'], archived['archived']), (other, True))
        self.assertEqual(self.post(f'notes/{other}/unarchive', params={'project_id': 'p1'}).json(), {'item_id': other, 'archived': False, 'archived_at': None})

    def calls(self, item, entry, project='p1'):
        """The three writes on a memory and on its proposal."""
        return {f'projects/{project}/review/{entry}': {'json': {'action': 'reject'}}, f'notes/{item}/archive': {'params': {'project_id': project}}, f'notes/{item}/unarchive': {'params': {'project_id': project}}}

    def test_who_may_see_and_decide(self):
        item = self.items[0]
        calls, audited = self.calls(item, self.entry(item)['id']), self.audited(item)
        reads = self.key('p1', scopes=('read', 'write'))[1]
        validates = self.key('p1', scopes=('write', 'validate'))[1]
        elsewhere = self.key('p2', scopes=('read', 'write', 'validate'))[1]
        for name, headers, listed, decided in (('nobody', {}, 401, 401), ('without validate', reads, 403, 403), ('without read', validates, 403, None), ('of another project', elsewhere, 404, 404)):
            with self.subTest(name):
                self.assertEqual(self.get(headers).status_code, listed)
                if decided:
                    self.assertEqual({self.post(path, headers, **request).status_code for path, request in calls.items()}, {decided})
        self.assertEqual(self.audited(item), audited)
        self.assertEqual(self.post(f'notes/{item}/archive', validates, params={'project_id': 'p1'}).status_code, 200, 'to decide shows no title')

    def test_an_application_with_the_level_write_archives_and_does_not_see_the_queue(self):
        actor, headers = self.key('p1', scopes=('publish', 'validate', 'write'))
        self.sql("UPDATE memory.api_keys SET kind='oauth',client_name='x',resource='r' WHERE id=%s", actor['key_id'])
        path, request = f'notes/{self.items[0]}/', {'params': {'project_id': 'p1'}}
        with patch.object(oauth_routes, 'resources', return_value=['r']):
            self.web = self.client()  # it reads them when it is created
            self.assertEqual((self.get(headers).status_code, self.post(path + 'archive', headers, **request).status_code), (403, 200))
            self.sql("UPDATE memory.api_keys SET scopes='[\"read\"]' WHERE id=%s", actor['key_id'])
            self.assertEqual((self.get(headers).status_code, self.post(path + 'unarchive', headers, **request).status_code), (403, 403))

    def test_the_metrics_read_it_once_for_many_scrapes_and_not_with_the_database_down(self):
        read, asked, down = observability._read, [], []
        def counted(store, statement, *args):
            asked.append(statement == observability.REVIEW_SQL)
            return None if down else read(store, statement, *args)
        self.addCleanup(observability.reset_queue_cache)
        with patch.object(observability, '_read', counted):
            observability.reset_queue_cache()
            for _ in range(3):
                self.web.get('/metrics')
            self.assertEqual(asked.count(True), 1)
            observability.reset_queue_cache()
            asked.clear(), down.append(True)
            self.assertIn('kairos_jobs_queue_scrape_success 0.0', self.web.get('/metrics').text)
            self.assertEqual(asked, [False, False], 'the two of the queue')

    def test_a_session_needs_its_csrf_token(self):
        session = sign_in(self.auth, 'root-user')
        self.web.cookies.set(session_cookie(False), session['session_token'])
        path, request = f'notes/{self.items[0]}/archive', {'params': {'project_id': 'p1'}}
        self.assertEqual(self.post(path, {}, **request).status_code, 403)
        self.assertEqual(self.post(path, {'Origin': ORIGIN, 'X-CSRF-Token': session['csrf_token']}, **request).status_code, 200)

    def test_an_unknown_a_foreign_a_withdrawn_and_an_erased_memory_answer_the_same(self):
        withdrawn, erased = self.items[0], self.items[1]
        foreign = self.old(project='p2')
        self.sql("INSERT INTO memory.review_queue(project_id,item_id,kind) VALUES('p2',%s,'archive')", foreign)
        entries = {item: self.entry(item)['id'] for item in (withdrawn, erased, foreign)}
        self.sql('UPDATE memory.memory_items SET deleted=true WHERE id=%s', withdrawn)
        self.eraser(erased)()
        only_p1 = self.key('p1', scopes=('read', 'write', 'validate'))[1]
        answers = set()
        for item, entry in ((str(uuid.uuid4()), uuid.uuid4()), *entries.items()):
            for path, request in self.calls(item, entry).items():
                answer = self.post(path, only_p1, **request)
                answers.add((answer.status_code, answer.json()['error']['code'], answer.json()['error']['message']))
        self.assertEqual(len(answers), 1, answers)
        self.assertEqual(answers.pop()[:2], (404, 'not_found'))
        unknown, closed = self.get(only_p1, project='nothing').json()['error'], self.get(only_p1, project='p2').json()['error']
        self.assertEqual(unknown, closed)

    def test_the_server_says_that_it_has_a_queue(self):
        self.assertIs(self.web.get('/v1/auth/me', headers=self.headers).json()['capabilities']['features']['review'], True)

    def test_the_metrics_say_how_the_last_one_went_and_name_no_project(self):
        self.sql("INSERT INTO memory.review_runs VALUES('p2',now(),1500,NULL,'timeout') ON CONFLICT(project_id) DO UPDATE SET ran_at=now(),duration_ms=1500,proposed=NULL,error_code='timeout'")
        def metrics():
            observability.reset_queue_cache()
            text = self.web.get('/metrics').text
            self.assertNotRegex(text, r'kairos_review\w*\{')
            return {name: float(value) for name, value in re.findall(r'^kairos_review_last_run_(\w+) (\S+)$', text, re.MULTILINE)}
        self.assertEqual(metrics(), {'seconds': 1.5, 'proposed': 3.0, 'failed': 1.0})
        self.sql("UPDATE memory.review_runs SET error_code='interrupted' WHERE project_id='p2'")
        self.assertEqual(metrics()['failed'], 0.0, 'it may be running')
        self.sql("UPDATE memory.review_runs SET ran_at=now()-interval '11 minutes' WHERE project_id='p2'")
        self.assertEqual(metrics()['failed'], 1.0)
        observability.refresh_review(self.store, 0)
        self.assertEqual({gauge.collect()[0].samples[0].value for gauge in (observability.REVIEW_SECONDS, observability.REVIEW_PROPOSED, observability.REVIEW_FAILED)}, {0.0}, 'turned off')


class GateFixture(ReviewFixture):
    GATE = 7711

    def setUp(self):
        super().setUp()
        self.measured()
        self.item = self.old()

    def runs(self):
        return {row['project_id']: row for row in self.sql('SELECT * FROM memory.review_runs')}

    def stopped(self):
        """The statement of the maintenance, stopped where it has chosen the memories and has not locked them yet, while the test holds the advisory lock GATE."""
        gated = review.MAINTAIN.replace('held AS MATERIALIZED (', f"gate AS MATERIALIZED (SELECT set_config('lock_timeout', '0', true) || pg_advisory_xact_lock({self.GATE})::text AS passed FROM (SELECT count(*) FROM wanted) n),\nheld AS MATERIALIZED (")
        gated = gated.replace('AND i.id = c.id\n', 'AND i.id = c.id CROSS JOIN gate\n')
        self.assertEqual(gated.count('gate'), 2)
        return patch.object(review, 'MAINTAIN', gated)


class MaintenanceTests(GateFixture):
    """One worker, once a day, and nobody waits for it (CA-26)."""
    def test_a_project_is_done_once_a_day(self):
        done = review.Maintenance(self.store, TERM)
        done.run()
        first = self.runs()
        self.assertEqual({name: row['proposed'] for name, row in first.items()}, {'p1': 1, 'p2': 0})
        self.sql('DELETE FROM memory.review_queue')
        done.run()
        self.assertEqual((self.runs(), self.queue()), (first, {}))
        self.sql("UPDATE memory.review_runs SET ran_at=now()-interval '25 hours' WHERE project_id='p1'")
        done.run()
        self.assertEqual((list(self.queue()), self.runs()['p2']), ([self.item], first['p2']))

    def test_two_workers_at_once_do_each_project_once(self):
        proposed = []
        def counted(maintenance, project):
            proposed.append(project)
            return 0
        with patch.object(review.Maintenance, '_propose', counted):
            threads = [self.start(review.Maintenance(Store(self.dsn), TERM).run)[0] for _ in range(4)]
            for thread in threads:
                thread.join(30)
        self.assertEqual(sorted(proposed), ['p1', 'p2'])

    def test_a_failure_is_written_down_the_others_go_on_and_it_waits_for_the_next_day(self):
        self.measured('p2')
        other = self.old(project='p2')
        whole = review.Maintenance._propose
        def broken(maintenance, project):
            if project == 'p1':
                with maintenance.store.transaction() as c:
                    c.execute("SET LOCAL statement_timeout='50ms'")
                    c.execute('SELECT pg_sleep(5)')
            return whole(maintenance, project)
        with patch.object(review.Maintenance, '_propose', broken):
            review.Maintenance(self.store, TERM).run()
        self.assertEqual({name: (row['error_code'], row['proposed'], row['duration_ms'] is None) for name, row in self.runs().items()}, {'p1': ('timeout', None, False), 'p2': (None, 1, False)})
        review.Maintenance(self.store, TERM).run()
        self.assertEqual(set(self.queue()), {other})
        self.assertEqual(set(self.maintain()), {self.item, other})

    def test_the_statement_has_a_limit_of_a_minute(self):
        seen = []
        with patch.object(review, 'MAINTAIN', "SELECT 1 WHERE %(project)s<>'' AND %(days)s>0 AND set_config('kairos.seen',current_setting('statement_timeout')||' '||current_setting('lock_timeout'),false)<>''"):
            original = self.store.transaction
            def spy():
                context = original()
                class Spy:
                    def __enter__(inner):
                        inner.c = context.__enter__()
                        return inner.c
                    def __exit__(inner, *error):
                        if not error[0]:
                            seen.append(inner.c.execute("SELECT current_setting('kairos.seen',true) AS s").fetchone()['s'])
                        return context.__exit__(*error)
                return Spy()
            with patch.object(self.store, 'transaction', spy):
                review.Maintenance(self.store, TERM).run()
        self.assertIn('1min 1s', seen)

    def test_the_jobs_do_not_wait_for_it(self):
        self.memory()
        with self.stopped(), self.psycopg.connect(self.dsn) as gate:
            gate.execute('SELECT pg_advisory_lock(%s)', (self.GATE,))
            thread, _ = self.start(review.Maintenance(Store(self.dsn), TERM).run)
            self.waiting(1)
            started = time.monotonic()
            job = self.store.claim_job('w1')
            self.assertIsNotNone(job)
            self.assertTrue(self.store.fail_job(job['id'], job['fence'], 'provider_error'))
            self.assertLess(time.monotonic() - started, 1)
            gate.execute('SELECT pg_advisory_unlock(%s)', (self.GATE,))
            thread.join(30)
        self.assertEqual(set(self.queue()), {self.item})

    def test_it_waits_for_no_memory_and_the_taken_one_stays_for_the_next_day(self):
        other = self.old()
        with self.store.transaction() as c:
            c.execute('SELECT 1 FROM memory.memory_items WHERE id=%s FOR NO KEY UPDATE', (self.item,))
            self.assertEqual(set(self.maintain(store=Store(self.dsn))), {other})
        self.assertEqual(set(self.maintain()), {self.item, other})

    def test_a_stop_cancels_what_runs_and_the_project_stays_interrupted(self):
        maintenance = review.Maintenance(Store(self.dsn), TERM)
        with self.stopped(), self.psycopg.connect(self.dsn) as gate:
            gate.execute('SELECT pg_advisory_lock(%s)', (self.GATE,))
            thread, outcome = self.start(maintenance.run)
            self.waiting(1)
            started = time.monotonic()
            maintenance.stop()
            thread.join(30)
            self.assertLess(time.monotonic() - started, 5)
        self.assertNotIn('error', outcome)
        self.assertEqual({name: row['error_code'] for name, row in self.runs().items()}, {'p1': 'interrupted'})
        self.assertEqual(self.queue(), {})

    def test_a_stop_that_arrives_before_the_statement_also_ends_it(self):
        maintenance, execute, stops = review.Maintenance(Store(self.dsn), TERM), self.psycopg.Connection.execute, []
        def early(c, query, *args, **kwargs):
            if args and args[0] == (review.RUN_TIMEOUT,):  # its connection is known, and its statement has not begun
                stops.append(self.start(maintenance.stop)[0])
                time.sleep(0.5)
            return execute(c, query, *args, **kwargs)
        with patch.object(self.psycopg.Connection, 'execute', early), patch.object(review, 'MAINTAIN', "SELECT pg_sleep(20) WHERE %(project)s<>'' AND %(days)s>0"):
            started = time.monotonic()
            maintenance.run()
        self.assertLess(time.monotonic() - started, 10)
        stops[0].join(20)
        self.assertEqual({name: row['error_code'] for name, row in self.runs().items()}, {'p1': 'interrupted'})

    def test_a_project_that_somebody_holds_is_left_for_the_next_look_and_the_others_go_on(self):
        self.measured('p2')
        other = self.old(project='p2')
        with self.psycopg.connect(self.dsn) as busy:
            busy.execute("SELECT 1 FROM memory.projects WHERE id='p1' FOR UPDATE")
            review.Maintenance(Store(self.dsn), TERM).run()
        self.assertEqual((list(self.runs()), list(self.queue())), (['p2'], [other]))
        review.Maintenance(Store(self.dsn), TERM).run()
        self.assertEqual(set(self.queue()), {self.item, other})

    def served(self, running, run):
        settings = config.Settings(self.dsn, embed_enabled=False)
        class Jobs(worker.Worker):
            async def run(inner):
                await running()
        with patch.object(config.Settings, 'from_env', return_value=settings), patch.object(worker.Settings, 'from_env', return_value=settings), patch.object(worker, 'Worker', Jobs), \
                patch.object(review.Maintenance, 'run', run), patch.object(observability, 'configure_logging'), patch.object(worker.generation, 'watch'):
            asyncio.run(asyncio.wait_for(worker.serve(), 20))

    def test_the_jobs_go_on_while_it_runs(self):
        began, advanced, seen = threading.Event(), threading.Event(), []
        async def running():
            while not began.is_set():
                await asyncio.sleep(0.01)
            advanced.set()
        def run(maintenance):
            began.set()
            seen.append(advanced.wait(5))
        self.served(running, run)
        self.assertEqual(seen, [True])

    def test_the_worker_runs_it_beside_its_jobs_and_ends_with_it(self):
        ran = threading.Event()
        async def running():
            while not ran.is_set():
                await asyncio.sleep(0.01)
        def run(maintenance):
            self.assertIsNone(getattr(maintenance.store, 'pool', None), 'a connection of its own')
            self.assertEqual(maintenance.days, TERM)
            ran.set()
        self.served(running, run)
        self.assertTrue(ran.is_set())


class ErasureTests(GateFixture):
    """After `erase-text` no entry of the queue names what was erased, whenever the writer arrives (CA-28)."""
    def test_a_memory_takes_its_entry_and_only_its_own(self):
        other = self.old()
        self.maintain()
        done = self.erase('--project', 'p1', '--memory', self.item)  # it also compares the rehearsal with the erasure
        self.assertEqual((done['rows']['review_queue'], set(self.queue())), (1, {other}))

    def test_the_whole_project_takes_them_all(self):
        self.old()
        self.maintain()
        self.assertEqual((self.erase('--project', 'p1', '--whole-project')['rows']['review_queue'], self.queue()), (2, {}))

    def test_withdrawn_first_and_the_version_before_erased_after(self):
        self.maintain()
        self.ingest(OTHER, self.item, 2, event_type='delete')
        self.assertEqual(set(self.queue()), {self.item})
        self.erase('--project', 'p1', '--memory', self.item, '--version', '1')
        self.assertEqual(self.queue(), {})

    def test_the_maintenance_that_had_chosen_it_before_does_not_bring_it_back(self):
        for wanted in ({}, {self.item: ('archive', 'open')}):  # without an entry, and with one that it would reopen
            with self.subTest(before=wanted), self.stopped(), self.psycopg.connect(self.dsn) as gate:
                item = self.old()
                self.sql("INSERT INTO memory.review_queue(project_id,item_id,kind,status,quiet_until) SELECT 'p1',%s,'archive','rejected',now()-interval '1 day' WHERE %s", item, bool(wanted))
                self.sql("UPDATE memory.review_runs SET ran_at=now()-interval '2 days'")
                gate.execute('SELECT pg_advisory_lock(%s)', (self.GATE,))
                thread, _ = self.start(review.Maintenance(Store(self.dsn), TERM).run)
                self.waiting(1)
                self.eraser(item)()
                gate.execute('SELECT pg_advisory_unlock(%s)', (self.GATE,))
                thread.join(30)
                self.assertEqual(set(self.queue()), {self.item})

    def test_who_decides_or_archives_while_it_is_erased_leaves_nothing(self):
        """Both wait for the memory, the erasure first. To take out of the archive is what would write a new entry."""
        calls = {'decide': lambda item, entry: review.decide(self.store, self.validator, 'p1', entry, 'accept', None, TERM),
                 'archive': lambda item, entry: self.archive(item), 'unarchive': lambda item, entry: self.archive(item, False)}
        for name, call in calls.items():
            with self.subTest(name):
                item = self.old()
                self.maintain()
                entry = self.entry(item)['id']
                if name == 'unarchive':
                    self.archive(item)
                with self.store.transaction() as c:
                    c.execute('SELECT 1 FROM memory.memory_items WHERE id=%s FOR UPDATE', (item,))
                    erasing, erased = self.start(self.eraser(item))
                    self.waiting(1)
                    deciding, decided = self.start(lambda: call(item, entry))
                    self.waiting(2)
                erasing.join(30), deciding.join(30)
                self.assertEqual(erased['result']['status'], 'erased')
                self.assertIsInstance(decided['error'], NotFound)
                self.assertEqual(set(self.queue()), {self.item})

    def test_what_the_previous_release_erased_loses_its_entry_with_the_next_migration(self):
        """0.11.0 erases texts without knowing the queue."""
        withdrawn, kept = self.old(), self.old()
        self.maintain()
        entries = self.sql('SELECT * FROM memory.review_queue')
        self.eraser(self.item)()
        self.ingest(OTHER, withdrawn, 2, event_type='delete')
        self.eraser(withdrawn, 1)()
        self.assertEqual(set(self.queue()), {kept})
        for row in entries:
            self.sql('INSERT INTO memory.review_queue(id,project_id,item_id,kind) VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING', row['id'], row['project_id'], row['item_id'], row['kind'])
        self.assertEqual(set(self.queue()), {self.item, withdrawn, kept})
        self.store.migrate()
        self.assertEqual(set(self.queue()), {kept})


class MigrationTests(ReviewFixture):
    def test_a_database_of_0110_with_data_keeps_every_row(self):
        name = 'v22_' + uuid.uuid4().hex[:12]
        def admin(statement):
            with self.psycopg.connect(self.base_dsn, autocommit=True) as c:
                c.execute(statement)
        admin(f'CREATE DATABASE {name}')
        self.addCleanup(admin, f'DROP DATABASE IF EXISTS {name} WITH (FORCE)')
        dsn = self.psycopg.conninfo.make_conninfo(self.base_dsn, dbname=name)
        with self.psycopg.connect(dsn) as c:
            c.execute(SCHEMA_V22)
        with self.psycopg.connect(dsn) as c:
            assert_contiguous_versions(self, c, 22)
            catalog = catalog_snapshot(c)
        self.assertEqual((max(catalog['versions']), ('memory_items', 'archived_at') in catalog['columns']), (22, False))
        parent = self.memory(SECRET, generate=True)
        self.extract(parent, SECRET)
        self.corpus('all')
        self.upload(self.validator, parent)
        self.eraser(self.memory(SECRET))()
        tables = {}
        for table, column in sorted(catalog['columns']):
            tables.setdefault(table, []).append(column)
        tables.pop('schema_versions')
        with self.psycopg.connect(self.dsn) as source, self.psycopg.connect(dsn) as c:
            c.execute('SET session_replication_role=replica')  # the order of the foreign keys does not matter
            for table in tables:
                written = {row[0] for row in c.execute("SELECT column_name FROM information_schema.columns WHERE table_schema='memory' AND table_name=%s AND is_generated='NEVER'", (table,))}
                columns = ','.join(column for column in tables[table] if column in written)
                with source.cursor().copy(f'COPY memory.{table}({columns}) TO STDOUT') as out, c.cursor().copy(f'COPY memory.{table}({columns}) FROM STDIN') as into:
                    for data in out:
                        into.write(data)
        def rows():
            with self.psycopg.connect(dsn) as c:
                return {table: sorted(map(str, c.execute(f'SELECT {",".join(columns)} FROM memory.{table}').fetchall())) for table, columns in tables.items()}
        before = rows()
        self.assertTrue(before['item_usage'] and before['usage_batches'])
        for _ in range(2):
            Store(dsn).migrate()
            self.assertEqual(rows(), before)
        with self.psycopg.connect(dsn) as c, self.psycopg.connect(self.dsn) as fresh:
            after = catalog_snapshot(c)
            self.assertEqual(after, catalog_snapshot(fresh))  # an upgrade and a new installation end alike
            self.assertEqual(c.execute('SELECT count(*) FROM memory.memory_items WHERE archived_at IS NOT NULL').fetchone()[0], 0)
        self.assertEqual(max(after['versions']), latest_version())
        self.assertEqual(additive_violations(catalog, after), [])

    def test_the_previous_release_may_delete_a_memory_or_a_project_with_entries(self):
        """Its probe deletes rows: without the cascade it would fail after going back."""
        self.measured()
        item = self.old()
        self.maintain()
        self.sql('DELETE FROM memory.jobs WHERE item_id=%s', item)
        self.sql('DELETE FROM memory.memory_items WHERE id=%s', item)
        self.assertEqual(self.queue(), {})


class SettingTests(unittest.TestCase):
    def test_the_term(self):
        self.assertEqual([config.archive_after_days({'MEMORY_ARCHIVE_AFTER_DAYS': value}) for value in ('0', '90', ' 180 ', '365')], [0, 90, 180, 365])
        self.assertEqual((config.archive_after_days({}), config.Settings('x').archive_after_days), (TERM, TERM))
        for value in ('', '1', '89', '366', '-1', '90.5', 'half a year', '٣٦٥'):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, '^MEMORY_ARCHIVE_AFTER_DAYS must be 0 or a whole number of days between 90 and 365$'):
                config.archive_after_days({'MEMORY_ARCHIVE_AFTER_DAYS': value})


class StaticTests(unittest.TestCase):
    WRITES = re.compile(r'\b(INSERT\s+INTO|MERGE\s+INTO|UPDATE|COPY|DELETE\s+FROM)\s+(?:ONLY\s+)?memory\s*\.\s*review_(?:queue|runs)\b', re.IGNORECASE)
    ARCHIVES = re.compile(r'\barchived_at\s*=(?!=)')

    def test_one_module_writes_the_queue_and_it_holds_the_memory(self):
        root = PACKAGE.parents[1]
        files = {path.relative_to(root).as_posix(): path.read_text(encoding='utf-8') for folder in ('server', 'scripts', 'packaging') for path in (root / folder).rglob('*')
                 if path.suffix in ('.py', '.sql', '.sh', '.ps1') and 'tests' not in path.parts}
        named = {name.rsplit('/', 1)[-1] for name, text in files.items() if 'review_queue' in text}
        self.assertEqual(named, {'review.py', 'review_schema.py', 'erasure.py', 'erasure_schema.py', 'usage.py'})
        self.assertEqual({name.rsplit('/', 1)[-1]: len(self.WRITES.findall(text)) for name, text in files.items() if self.WRITES.search(text)}, {'review.py': 8, 'usage.py': 1})  # one of them empties the queue of what comes back from the trash, which holds it (T-13)
        self.assertRegex(' '.join(review.MAINTAIN.split()), r'NOT i\.deleted AND i\.superseded_by IS NULL AND i\.archived_at IS NULL .* FOR NO KEY UPDATE OF i SKIP LOCKED\), removed AS \(DELETE .* INSERT INTO memory\.review_queue .* FROM held h ')
        source = files[(PACKAGE / 'review.py').relative_to(root).as_posix()]
        for function in ('decide', 'archive'):
            body = re.search(rf'^def {function}\(.*?(?=^def |\Z)', source, re.DOTALL | re.MULTILINE).group(0)
            self.assertLess(body.index('_hold('), self.WRITES.search(body).start(), function)
        self.assertRegex(source, r'AND NOT deleted FOR NO KEY UPDATE')

    def test_only_who_asks_archives_and_nothing_here_validates_or_replaces(self):
        """CA-24."""
        updates = {path.name: [text for text in re.findall(r'UPDATE memory\.memory_items SET [^\'"]*', path.read_text(encoding='utf-8')) if 'archived_at' in text] for path in PACKAGE.glob('*.py')}
        self.assertEqual({name: len(found) for name, found in updates.items() if found}, {'review.py': 2})
        source = (PACKAGE / 'review.py').read_text(encoding='utf-8')
        self.assertEqual(re.findall(r'UPDATE memory\.memory_items SET (\w+)', source), ['archived_at', 'archived_at'])


if __name__ == '__main__':
    unittest.main()
