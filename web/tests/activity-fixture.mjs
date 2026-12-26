export function activityFixture(url, init) {
  let controller, closed = 0;
  const body = new ReadableStream({
    start(value) { controller = value; },
    cancel() { closed++; },
  });
  init.signal.addEventListener('abort', () => {
    if (closed) return;
    closed++;
    controller.error(new DOMException('Aborted', 'AbortError'));
  }, { once: true });
  const response = new Response(body, { headers: { 'Content-Type': 'text/event-stream' } });
  return {
    url, init, response, get closed() { return closed; },
    /** The network fails. */
    cut() { if (closed) return; closed++; controller.error(new TypeError('network')); },
    emit(type, data, cursor = '') {
      if (closed) return;
      const frame = `${cursor ? `id: ${cursor}\n` : ''}event: ${type}\ndata: ${JSON.stringify(data)}\n\n`;
      const bytes = new TextEncoder().encode(frame);
      controller.enqueue(bytes.subarray(0, 9));
      controller.enqueue(bytes.subarray(9));
    },
  };
}
