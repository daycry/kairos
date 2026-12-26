"""`GET /v1/activity?start=now` (K-02): a client with no cursor follows the project from now on, without its history and without losing what is being saved meanwhile."""
import json
from datetime import datetime
import unittest
import uuid
from unittest.mock import AsyncMock, Mock

import psycopg
from fastapi.testclient import TestClient

from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.errors import MemoryError, NotFound, Unauthorized
from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform.tests.test_store import create_core, event


def frames(text):
    """The frames of a stream as (event, id, data), without its comments."""
    found = []
    for block in text.split('\n\n'):
        lines = [line for line in block.splitlines() if line and not line.startswith(':')]
        if lines:
            fields = dict(line.split(': ', 1) for line in lines)
            found.append((fields['event'], fields.get('id'), json.loads(fields['data'])))
    return found


class StartNowRouteTests(unittest.TestCase):
    def setUp(self):
        self.store, auth = Mock(), Mock()
        auth.authenticate_bearer.return_value = {'id': 'actor', 'credential_type': 'bearer'}
        self.store.activity_start.return_value = {'cursor': 'cursor-of-now', 'last_at': '2026-12-25T10:00:00+00:00'}
        self.store.list_activity.side_effect = lambda actor, pid, cursor=None, limit=50: {'items': [], 'next_cursor': cursor, 'has_more': False}
        app = create_app(Settings('unused'), self.store, auth, Mock(search=AsyncMock()), activity_duration=0.5, activity_poll_interval=0.02)
        self.client = TestClient(app, headers={'Authorization': 'Bearer fixture'})

    def cursors(self):
        return [call.kwargs['cursor'] for call in self.store.list_activity.call_args_list]

    def test_the_first_frame_is_ready_with_the_cursor_of_now(self):
        response = self.client.get('/v1/activity?project_id=a&start=now')
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(frames(response.text)[0], ('ready', 'cursor-of-now', {'last_at': '2026-12-25T10:00:00+00:00'}))
        self.assertEqual(response.text.count('event: ready'), 1)
        self.assertEqual(set(self.cursors()), {'cursor-of-now'}, 'every poll goes on from the cursor of now, never from the first event')

    def test_a_cursor_wins_over_start(self):
        for url, headers in (('/v1/activity?project_id=a&start=now&cursor=mine', {}), ('/v1/activity?project_id=a&start=now', {'Last-Event-ID': 'mine'})):
            with self.subTest(url=url):
                self.store.list_activity.reset_mock()
                response = self.client.get(url, headers=headers)
                self.assertNotIn('event: ready', response.text)
                self.assertEqual(set(self.cursors()), {'mine'})
        self.store.activity_start.assert_not_called()

    def test_without_the_parameter_nothing_changes(self):
        response = self.client.get('/v1/activity?project_id=a')
        self.assertNotIn('event: ready', response.text)
        self.assertIsNone(self.cursors()[0])
        self.store.activity_start.assert_not_called()

    def test_another_value_is_refused(self):
        self.assertEqual(self.client.get('/v1/activity?project_id=a&start=yesterday').status_code, 422)

    def test_a_refusal_gives_the_slot_of_the_stream_back(self):
        self.store.activity_start.side_effect = NotFound()
        for _ in range(6):  # more than the streams a credential may have open at once
            self.assertEqual(self.client.get('/v1/activity?project_id=a&start=now').status_code, 404)


class StartNowPostgresTests(unittest.TestCase):
    def setUp(self):
        self.store, self.admin, self.pid = create_core()
        key = self.store.create_key(self.admin, {'name': 'reader', 'project_ids': [self.pid], 'scopes': ['read', 'write']})
        self.client = TestClient(create_app(Settings(self.store.dsn), store=self.store, activity_duration=1.0, activity_poll_interval=0.05),
                                 headers={'Authorization': 'Bearer ' + key['token']})

    def save(self):
        value = event(self.pid, generate=False)
        self.store.ingest_event(self.admin, value)
        return value['event_id']

    def follow(self, headers=None, **params):
        response = self.client.get('/v1/activity', params={'project_id': self.pid, **params}, headers=headers)
        self.assertEqual(response.status_code, 200, response.text)
        return frames(response.text)

    @staticmethod
    def seen(found):
        return [data['event_id'] for name, _, data in found if name == 'activity']

    def test_a_new_page_gets_none_of_the_history_and_then_each_event_once(self):
        old = [self.save() for _ in range(3)]
        self.assertEqual(self.seen(self.follow()), old, 'without the parameter, the whole history')
        first = self.follow(start='now')
        self.assertEqual(first[0][0], 'ready')
        self.assertEqual(self.seen(first), [])
        new = [self.save() for _ in range(2)]  # with the stream cut
        again = self.follow({'Last-Event-ID': first[0][1]}, start='now')
        self.assertEqual(self.seen(again), new)
        last = [identifier for name, identifier, _ in again if name == 'activity'][-1]
        self.assertEqual(self.seen(self.follow({'Last-Event-ID': last}, start='now')), [])

    def test_a_project_without_events_starts_too(self):
        first = self.follow(start='now')
        self.assertEqual((first[0][0], first[0][2], self.seen(first)), ('ready', {'last_at': None}, []))
        value = self.save()
        self.assertEqual(self.seen(self.follow(cursor=first[0][1])), [value])

    def test_ready_says_when_the_last_event_was_recorded(self):
        """A client that read its page before it connected compares it with the time of that page: with a later event, the page is behind."""
        for _ in range(2):
            self.save()
            with self.store.transaction() as c:
                last = c.execute('SELECT max(created_at) AS at FROM memory.events WHERE project_id=%s', (self.pid,)).fetchone()['at']
            said = datetime.fromisoformat(self.follow(start='now')[0][2]['last_at'])
            self.assertIsNotNone(said.tzinfo)
            self.assertEqual(said, last)

    def test_an_event_that_is_committed_after_the_cursor_is_taken_is_delivered(self):
        """`created_at` is the time of the INSERT, not of the COMMIT: a cursor with the clock of the server would leave behind what is written and not committed yet."""
        for history in (0, 1):
            with self.subTest(history=history):
                for _ in range(history):
                    self.save()
                late, take = str(uuid.uuid4()), self.store.activity_start
                with psycopg.connect(self.store.dsn) as writer:
                    writer.execute("""INSERT INTO memory.events(id,project_id,canonical_hash,body,receipt)
                                      VALUES(%s,%s,'h','{"event_type":"note","item_id":"i","version":1}','{}')""", (late, self.pid))

                    def taken(*args):
                        start = take(*args)
                        writer.commit()  # between the cursor and the first poll
                        return start
                    self.store.activity_start = taken
                    try:
                        found = self.follow(start='now')
                    finally:
                        del self.store.activity_start
                self.assertEqual((found[0][0], self.seen(found)), ('ready', [late]))

    def test_the_start_asks_for_the_permission_of_the_project(self):
        other = 'other-' + uuid.uuid4().hex[:10]
        self.store.create_project(self.admin, {'id': other, 'title': 'Another project'})
        reader = self.store.create_user(self.admin, {'username': other, 'project_ids': [other], 'scopes': ['read']})
        with self.assertRaises(NotFound):
            self.store.activity_start({'id': reader['id'], 'credential_type': 'bootstrap'}, self.pid)
        with self.assertRaises(Unauthorized):
            self.store.activity_start({}, self.pid)
        with self.assertRaises(MemoryError):  # the cursor belongs to its project
            self.store.list_activity(self.admin, other, cursor=self.store.activity_start(self.admin, self.pid)['cursor'])


if __name__ == '__main__':
    unittest.main()
