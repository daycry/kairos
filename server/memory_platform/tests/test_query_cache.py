"""T-04 of ready-for-vps: a search that is repeated does not compute its vector again, and the connection with the service of embeddings stays open."""
import asyncio
import json
import unittest
from unittest.mock import Mock, patch

from memory_platform import config
from memory_platform.config import Settings
from memory_platform.observability import REGISTRY
from memory_platform.providers import Embeddings, ProviderError, QueryVectors
from memory_platform.retrieval import Retrieval

TEXT = 'como reparte la cola el trabajo'


def counted(outcome):
    return REGISTRY.get_sample_value('kairos_query_vectors_total', {'outcome': outcome}) or 0


class Provider:
    """A vector that says how many were computed before it. With a `gate`, each one waits for it."""
    def __init__(self, gate=None, fails=()):
        self.gate, self.fails, self.asked, self.cancelled = gate, list(fails), [], 0

    async def embed(self, text, query=False):
        assert query
        self.asked.append(text)
        number = len(self.asked)
        try:
            if self.gate:
                await self.gate.wait()
        except asyncio.CancelledError:
            self.cancelled += 1
            raise
        if self.fails:
            raise self.fails.pop(0)
        return {'embedding': [float(number)], 'model': 'm', 'verified': True}


class TheMemory(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 1000.0

    def vectors(self, provider, seconds=300, model='m'):
        return QueryVectors(lambda: provider, model, seconds, clock=lambda: self.now)

    async def test_the_same_search_of_the_same_account_is_computed_once_while_it_lasts(self):
        provider = Provider()
        vectors, before = self.vectors(provider), {name: counted(name) for name in ('hit', 'miss')}
        first = await vectors.embed(TEXT, 'ana')
        self.now += 299
        self.assertEqual((await vectors.embed(TEXT, 'ana'), len(provider.asked)), (first, 1))
        self.now += 2
        self.assertEqual((await vectors.embed(TEXT, 'ana'))['embedding'], [2.0], 'its time is over, and using it did not make it longer')
        self.assertEqual({name: counted(name) - before[name] for name in before}, {'hit': 1, 'miss': 2})

    async def test_another_account_another_text_or_another_model_is_another_one(self):
        provider = Provider()
        vectors = self.vectors(provider)
        for text, owner in ((TEXT, 'ana'), (TEXT, 'luis'), (TEXT + '?', 'ana')):
            await vectors.embed(text, owner)
        self.assertEqual(len(provider.asked), 3, 'whoever looks for the same as somebody else finds nothing done')
        vectors.model = 'other'
        await vectors.embed(TEXT, 'ana')
        self.assertEqual(len(provider.asked), 4)

    async def test_two_applications_of_the_same_person_are_two(self):
        provider = Provider()
        retrieval = Retrieval(Mock(has_vectors=Mock(return_value=True), search_items=Mock(return_value=[]), search_vectors=Mock(return_value=[])), Settings('unused'), provider)
        self.addCleanup(retrieval.close)
        for actor in ({'id': 'ana'}, {'id': 'ana', 'key_id': 'k1'}, {'id': 'ana', 'key_id': 'k2'}, {'id': 'ana', 'key_id': 'k1'}):
            await retrieval.search(actor, {'project_ids': ['a'], 'q': TEXT, 'layers': ['episodic']})
        self.assertEqual(len(provider.asked), 3)

    async def test_it_holds_neither_the_text_nor_more_than_its_room(self):
        provider = Provider()
        vectors = self.vectors(provider)
        with patch.object(QueryVectors, 'MOST', 3):
            for n in range(5):
                await vectors.embed(f'{TEXT} {n}', 'ana')
            self.assertEqual(len(vectors._kept), 3)
            await vectors.embed(f'{TEXT} 4', 'ana')
            self.assertEqual(len(provider.asked), 5)
            await vectors.embed(f'{TEXT} 0', 'ana')
            self.assertEqual(len(provider.asked), 6, 'the oldest ones went')
        self.assertNotIn(TEXT, repr(vectors.__dict__))
        self.assertEqual(vectors._asked, {})

    async def test_zero_seconds_keeps_nothing(self):
        provider = Provider()
        vectors = self.vectors(provider, 0)
        await asyncio.gather(vectors.embed(TEXT, 'ana'), vectors.embed(TEXT, 'ana'))
        self.assertEqual((len(provider.asked), len(vectors._kept)), (2, 0))

    async def test_two_equal_ones_at_once_are_one_and_each_keeps_its_own_time(self):
        provider = Provider(asyncio.Event())
        vectors, before = self.vectors(provider), counted('shared')
        hurried = asyncio.create_task(asyncio.wait_for(vectors.embed(TEXT, 'ana'), 0.05))
        await asyncio.sleep(0)
        patient = asyncio.create_task(vectors.embed(TEXT, 'ana'))
        with self.assertRaises(TimeoutError):
            await hurried
        provider.gate.set()
        self.assertEqual((await patient)['embedding'], [1.0], 'the one that asked first gave up, and the other did not notice')
        self.assertEqual((len(provider.asked), provider.cancelled, counted('shared') - before), (1, 0, 1))

    async def test_when_all_give_up_it_is_cancelled_and_who_arrives_then_starts_another(self):
        provider = Provider(asyncio.Event())
        vectors = self.vectors(provider)
        gone = [asyncio.create_task(vectors.embed(TEXT, 'ana')) for _ in range(2)]
        await asyncio.sleep(0.01)
        for task in gone:
            task.cancel()
        await asyncio.sleep(0)  # both have gone; the computation may not have ended yet
        late = asyncio.create_task(vectors.embed(TEXT, 'ana'))
        await asyncio.gather(*gone, return_exceptions=True)
        await asyncio.sleep(0.01)
        self.assertEqual((provider.cancelled, len(provider.asked)), (1, 2))
        provider.gate.set()
        self.assertEqual((await late)['embedding'], [2.0])

    async def test_a_failure_reaches_whoever_waited_and_is_not_kept(self):
        provider = Provider(asyncio.Event(), [ProviderError('provider_unavailable')])
        vectors = self.vectors(provider)
        both = [asyncio.create_task(vectors.embed(TEXT, 'ana')) for _ in range(2)]
        await asyncio.sleep(0.01)
        provider.gate.set()
        self.assertEqual([getattr(error, 'code', None) for error in await asyncio.gather(*both, return_exceptions=True)], ['provider_unavailable'] * 2)
        self.assertEqual((await vectors.embed(TEXT, 'ana'))['embedding'], [2.0])

    async def test_a_search_reads_the_permissions_every_time(self):
        asked = []
        store = Mock(has_vectors=Mock(side_effect=lambda actor, *_, **__: asked.append(actor['id']) or True), search_items=Mock(return_value=[]), search_vectors=Mock(return_value=[]))
        provider = Provider()
        retrieval = Retrieval(store, Settings('unused'), provider)
        self.addCleanup(retrieval.close)
        for _ in range(3):
            await retrieval.search({'id': 'ana'}, {'project_ids': ['a'], 'q': TEXT, 'layers': ['episodic']})
        self.assertEqual((len(provider.asked), asked, store.search_vectors.call_count), (1, ['ana'] * 3, 3), 'the vector is kept, and what it finds is not')


class Service:
    """A small HTTP/1.1 server of vectors that counts its connections and keeps the headers it receives."""
    def __init__(self):
        self.connections, self.headers, self.writers = 0, [], set()

    async def start(self, port=0):
        self.server = await asyncio.start_server(self.serve, '127.0.0.1', port)
        return self.server.sockets[0].getsockname()[1]

    async def serve(self, reader, writer):
        self.connections += 1
        self.writers.add(writer)
        try:
            while True:
                head = (await reader.readuntil(b'\r\n\r\n')).decode().lower()
                self.headers.append(head)
                body = json.loads(await reader.readexactly(int(head.split('content-length: ')[1].split('\r\n')[0])))
                answer = json.dumps({'embeddings': [[1.0, 0.5] for _ in body['input']]}).encode()
                writer.write(b'HTTP/1.1 200 OK\r\ncontent-type: application/json\r\ncontent-length: %d\r\n\r\n' % len(answer) + answer)
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()

    async def stop(self):
        self.server.close()
        for writer in self.writers:
            writer.close()
        await asyncio.sleep(0.05)


class TheConnection(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.service = Service()
        self.port = await self.service.start()
        self.embeddings = Embeddings(Settings('unused', ollama_url=f'http://127.0.0.1:{self.port}'))

    async def asyncTearDown(self):
        await self.embeddings.aclose()
        await self.service.stop()

    async def test_one_connection_serves_them_all_and_only_a_search_says_that_it_is_one(self):
        for _ in range(3):
            await self.embeddings.embed(TEXT, query=True)
        await self.embeddings.embed_many(['a', 'b'])
        self.assertEqual(self.service.connections, 1)
        self.assertEqual(['x-kairos-caller: query' in head for head in self.service.headers], [True, True, True, False])
        self.assertNotIn(TEXT, ''.join(self.service.headers))

    async def test_after_the_service_starts_again_the_next_search_works(self):
        await self.embeddings.embed(TEXT, query=True)
        await self.service.stop()
        await self.service.start(self.port)
        self.assertEqual((await self.embeddings.embed(TEXT, query=True))['embedding'], [1.0, 0.5])
        self.assertEqual(self.service.connections, 2)

    async def test_it_can_be_used_again_after_it_is_closed(self):
        await self.embeddings.embed(TEXT, query=True)
        await self.embeddings.aclose()
        await self.embeddings.aclose()
        await self.embeddings.embed(TEXT, query=True)
        self.assertEqual(self.service.connections, 2)

    async def test_the_slots_of_the_searches(self):
        for slots in (1, 3):
            with self.subTest(slots=slots):
                self.assertEqual(Retrieval(Mock(), Settings('unused', embed_query_slots=slots)).embeddings._semaphore._value, slots)


class TheSettings(unittest.TestCase):
    def test_another_loop_has_another_client(self):
        embeddings = Embeddings(Settings('unused'))

        async def client():
            return embeddings._open()
        self.assertIsNot(asyncio.run(client()), asyncio.run(client()))

    def test_the_seconds(self):
        for given, seconds in (({}, 300), ({'MEMORY_EMBED_QUERY_CACHE_SECONDS': ' '}, 300), ({'MEMORY_EMBED_QUERY_CACHE_SECONDS': '0'}, 0), ({'MEMORY_EMBED_QUERY_CACHE_SECONDS': '3600'}, 3600)):
            self.assertEqual(config.embed_query_cache_seconds(given), seconds)
        for bad in ('-1', '3601', '1.5', 'x', '٣'):
            with self.assertRaisesRegex(ValueError, 'MEMORY_EMBED_QUERY_CACHE_SECONDS'):
                config.embed_query_cache_seconds({'MEMORY_EMBED_QUERY_CACHE_SECONDS': bad})


if __name__ == '__main__':
    unittest.main()
