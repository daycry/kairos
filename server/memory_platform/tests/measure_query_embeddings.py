"""How long a search waits for its vector in the quick package, and the memory it takes (T-01, T-04 and T-05 of ready-for-vps). Not a test of the suite: the name keeps it out of the discovery.

It runs inside the image of the service `inference`, alone and without a network:

    docker run --rm --network none --cpus 2 -e PYTHONPATH=/app -v <this file>:/m.py:ro -v <another inference.py>:/other.py:ro --entrypoint python kairos-local/inference:<version> /m.py [/other.py]

It starts the real service with the real encoder, the one of the image or the one given, and asks it as the API and the worker do: each one with its connection open, one request at a time, and the
searches with their header. The worker sends a long document without stopping, in batches of 4 fragments. `VECTORS` prints a digest: two versions of the service with the same one need no new index.
"""
import asyncio
import hashlib
import json
import statistics
import subprocess
import sys
import time

import httpx

URL, MODEL = 'http://127.0.0.1:8090/api/embed', 'multilingual-e5-small'
SECONDS = 5  # for each case
FRAGMENT = ('El worker reparte los trabajos de la cola y guarda un vector por fragmento. ' * 12)[:750]
LONG = ('palabra distinta para llenar la ventana entera del modelo ' * 200)[:7900]


class Caller:
    def __init__(self, search):
        self.client, self.turn = httpx.AsyncClient(timeout=90, trust_env=False), asyncio.Semaphore(1)
        self.headers, self.prefix = ({'X-Kairos-Caller': 'query'}, 'query: ') if search else ({}, 'passage: ')

    async def ask(self, *texts):
        async with self.turn:
            return (await self.client.post(URL, json={'model': MODEL, 'input': [self.prefix + text for text in texts], 'truncate': True}, headers=self.headers)).raise_for_status().json()['embeddings']


async def index(until, texts=None):
    worker, sent = Caller(False), 0
    while time.monotonic() < until:
        await worker.ask(*(texts or ['%d %s' % (sent + i, FRAGMENT) for i in range(4)]))
        sent += 1
    return sent


async def searches(together):
    """For `SECONDS`, laps of `together` searches at once behind the single turn of the API."""
    api, taken, ends, lap = Caller(True), [], time.monotonic() + SECONDS, 0

    async def search(n):
        started = time.perf_counter()
        await api.ask('como se reparte el trabajo %d' % n)
        taken.append((time.perf_counter() - started) * 1000)
    while time.monotonic() < ends:
        await asyncio.gather(*(search(lap * together + i) for i in range(together)))
        lap += 1
    taken.sort()
    return {'searches': len(taken), 'median_ms': round(statistics.median(taken)), 'p95_ms': round(taken[min(len(taken) - 1, int(len(taken) * .95))])}


async def connection():
    """The same request with a client made for it, as up to 0.13.0, and with one that stays open."""
    kept, times = Caller(True), {'new_ms': [], 'kept_ms': []}
    for n in range(25):
        for name, who in (('new_ms', None), ('kept_ms', kept)):
            started = time.perf_counter()
            await (who or Caller(True)).ask('conexion %d' % n)
            times[name].append((time.perf_counter() - started) * 1000)
    return {name: round(statistics.median(taken), 1) for name, taken in times.items()}


def peak(process):
    with open('/proc/%d/status' % process.pid) as status:
        return int(next(line for line in status if line.startswith('VmHWM')).split()[1]) // 1024


async def main(process):
    for _ in range(120):
        try:
            await Caller(True).ask('Kairos')
            break
        except httpx.HTTPError:
            await asyncio.sleep(0.5)
    started = peak(process)
    fixed = await Caller(False).ask(FRAGMENT, 'corto', FRAGMENT * 4, 'otro texto algo mas largo que el segundo')
    print('VECTORS', hashlib.sha256(json.dumps(fixed).encode()).hexdigest(), flush=True)
    print('MEASURE connection', json.dumps(await connection()), flush=True)
    for busy in (False, True):
        begun = time.monotonic()
        work = asyncio.create_task(index(begun + 3 * SECONDS)) if busy else None
        found = {together: await searches(together) for together in (1, 4, 8)}
        print('MEASURE wait', json.dumps({'indexing': busy, 'searches_together': found, 'batches_a_minute': round(await work * 60 / (time.monotonic() - begun)) if work else None}), flush=True)

    async def ask_for_ever(text):
        api, until = Caller(True), time.monotonic() + 2 * SECONDS
        while time.monotonic() < until:
            await api.ask(text)
    await asyncio.gather(index(time.monotonic() + 2 * SECONDS, [LONG] * 4), ask_for_ever(LONG), ask_for_ever(LONG[:1700]))
    print('MEASURE memory', json.dumps({'at_the_start_mb': started, 'peak_mb': peak(process)}), flush=True)


if __name__ == '__main__':
    service = subprocess.Popen([sys.executable, '/app/inference.py' if len(sys.argv) < 2 else sys.argv[1]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        asyncio.run(main(service))
    finally:
        service.terminate()
        service.wait(10)
