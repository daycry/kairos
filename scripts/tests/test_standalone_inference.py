"""T-05 of ready-for-vps: in the quick package whoever searches does not wait for the indexing. The real service over HTTP, with an encoder that the test opens and closes."""
import asyncio
import importlib.util
from pathlib import Path
import re
import sys
import threading
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'server'))
try:
    import httpx
    import uvicorn
except ImportError:  # a machine without the requirements of the server; the CI has them
    httpx = None


class Encoder:
    """One window for each `|` of the text. A computation with `slow` in it waits until the test lets it go."""
    def __init__(self):
        self.gate, self.lock = threading.Event(), threading.Lock()
        self.running, self.most, self.done = 0, 0, []

    def parts(self):
        return (lambda texts: [text.split('|') for text in texts]), self.compute, lambda windows, vectors: [[float(len(group))] for group in windows]

    def compute(self, chunk):
        with self.lock:
            self.running += 1
            self.most = max(self.most, self.running)
        if any('slow' in window for window in chunk):
            self.gate.wait(20)
        with self.lock:
            self.running -= 1
            self.done.append(chunk)
        return [0] * len(chunk)


@unittest.skipIf(httpx is None, 'the requirements of the server are not installed')
class Turns(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        spec = importlib.util.spec_from_file_location('kairos_standalone_inference', ROOT / 'packaging/standalone/inference.py')
        self.service = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.service)
        self.encoder = Encoder()
        self.service.app.state.encoder = self.encoder.parts()
        self.server = uvicorn.Server(uvicorn.Config(self.service.app, host='127.0.0.1', port=0, log_level='critical', lifespan='off'))
        self.running = asyncio.create_task(self.server.serve())
        while not self.server.started:
            await asyncio.sleep(0.01)
        port = self.server.servers[0].sockets[0].getsockname()[1]
        self.client = httpx.AsyncClient(base_url=f'http://127.0.0.1:{port}', timeout=20, trust_env=False)

    async def asyncTearDown(self):
        self.encoder.gate.set()
        await self.client.aclose()
        self.server.should_exit = True
        await self.running

    def ask(self, *texts, search=False):
        return asyncio.create_task(self.client.post('/api/embed', json={'model': 'multilingual-e5-small', 'input': list(texts)}, headers={'X-Kairos-Caller': 'query'} if search else {}))

    async def until(self, true):
        for _ in range(1000):
            if true():
                return
            await asyncio.sleep(0.01)
        self.fail('it did not happen in ten seconds')

    async def waiting(self, turn, count=1):
        await self.until(lambda: len(turn._waiters or ()) == count)

    async def test_a_search_does_not_wait_for_the_indexing(self):
        indexed = self.ask('slow')
        await self.until(lambda: self.encoder.running == 1)
        found = await asyncio.wait_for(self.ask('one', search=True), 10)
        self.assertEqual((found.status_code, found.json(), indexed.done()), (200, {'embeddings': [[1.0]]}, False))
        self.encoder.gate.set()
        self.assertEqual((await indexed).status_code, 200)

    async def test_there_is_one_of_each_kind_at_a_time(self):
        asked = [self.ask('slow %d' % n, search=n % 2 == 0) for n in range(8)]
        await self.until(lambda: self.encoder.running == 2)
        await self.waiting(self.service.indexing, 3)
        await self.waiting(self.service.searching, 3)
        self.assertEqual(self.encoder.running, 2)
        self.encoder.gate.set()
        self.assertEqual({answer.status_code for answer in await asyncio.gather(*asked)}, {200})
        self.assertEqual((self.encoder.most, len(self.encoder.done)), (2, 8))

    async def test_a_long_search_waits_for_the_batch_in_hand_and_not_for_the_document(self):
        document = self.ask('|'.join(['slow'] * 12))  # three batches
        await self.until(lambda: self.encoder.running == 1)
        long = self.ask('a|b', search=True)
        await self.waiting(self.service.indexing)
        self.assertFalse(long.done(), 'the memory of the two would add up')
        self.assertEqual(self.encoder.running, 1)
        self.encoder.gate.set()
        self.assertEqual((await long).json(), {'embeddings': [[2.0]]})
        await document
        self.assertEqual(self.encoder.most, 1)
        self.assertEqual(self.encoder.done.index(['a', 'b']), 1, 'after the first batch, before the others')

    async def test_searches_without_end_do_not_stop_the_indexing(self):
        self.encoder.gate.set()
        stop = asyncio.Event()

        async def search():
            while not stop.is_set():
                await self.ask('x', search=True)
        searches = [asyncio.create_task(search()) for _ in range(4)]
        for _ in range(5):
            self.assertEqual((await asyncio.wait_for(self.ask('text'), 10)).status_code, 200)
        stop.set()
        await asyncio.gather(*searches)

    async def test_a_search_that_was_given_up_while_it_waited_is_not_computed(self):
        first = self.ask('slow', search=True)
        await self.until(lambda: self.encoder.running == 1)
        gone = self.ask('gone', search=True)
        await self.waiting(self.service.searching)
        gone.cancel()
        await asyncio.gather(gone, return_exceptions=True)
        await self.until(lambda: len(self.server.server_state.connections) == 1)  # the service knows that it went
        self.encoder.gate.set()
        await first
        self.assertEqual((await self.ask('after', search=True)).status_code, 200)
        self.assertNotIn(['gone'], self.encoder.done)

    async def test_without_the_header_it_is_indexing_and_the_batches_are_the_ones_of_before(self):
        self.encoder.gate.set()
        await self.ask('a|b|c', 'd|e|f')
        self.assertEqual(self.encoder.done, [['a', 'b', 'c', 'd'], ['e', 'f']], 'of four in four over all the texts: with others the vectors would change')
        self.assertEqual((await self.ask(*'abcde')).status_code, 400)


class TheImage(unittest.TestCase):
    def test_what_the_image_checks_of_itself_uses_the_encoder_as_the_service_does(self):
        """The build of the image asks the encoder for one vector. No other test builds it, and it once kept calling the encoder as before."""
        check = re.search(r'^RUN python -c "(.+)"$', (ROOT / 'packaging/standalone/Dockerfile.inference').read_text(encoding='utf-8'), re.M)[1]
        split, compute, _ = Encoder().parts()
        for size in (384, 3):
            fake = types.SimpleNamespace(load_encoder=lambda: (split, compute, lambda windows, vectors: [[0.0] * size for _ in windows]))
            with self.subTest(size=size), patch.dict(sys.modules, inference=fake):
                if size == 384:
                    exec(check, {})
                else:
                    self.assertRaises(AssertionError, exec, check, {})


if __name__ == '__main__':
    unittest.main()
