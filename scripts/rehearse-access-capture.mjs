/** Drive the tree's dispatcher and disk outbox against the isolated milestone B portal. */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { randomUUID } from 'node:crypto';
import { digest } from '../client/lib/capture.mjs';
import { Dispatcher } from '../client/lib/dispatcher.mjs';
import { Outbox } from '../client/lib/outbox.mjs';

async function run({ mode, root, url, project, captures, limited }) {
  const endpoint = new URL(url);
  assert.equal(endpoint.origin, url);
  assert.equal(endpoint.protocol, 'http:');
  assert.equal(endpoint.hostname, '127.0.0.1');
  assert.ok(Number(endpoint.port) >= 1024 && Number(endpoint.port) !== 11434);
  assert.ok(path.isAbsolute(root) && path.basename(path.dirname(root)).startsWith('kairos-access-'));
  assert.equal(project, 'access-rehearsal');
  const quota = mode === 'quota-hold' || mode === 'quota-deliver';
  assert.ok(quota || mode === 'privacy-hold' || mode === 'privacy-deliver');
  assert.equal(path.basename(root), quota ? 'quota' : 'privacy');

  const consumer = path.join(root, 'consumer');
  fs.mkdirSync(consumer, { recursive: true, mode: 0o700 });
  const config = { root: consumer, project_id: project, url, key_file: path.join(root, 'client.key'), capture: 'summary' };
  const state = path.join(root, 'outbox'), binding = digest({ root: consumer });
  let now = Date.now(), queue = new Outbox(state, binding);
  let dispatcher = new Dispatcher(config, queue, { now: () => now });

  async function capture(summary) {
    const id = randomUUID();
    const result = await dispatcher.capture('claude', {
      cwd: consumer, session_id: 'milestone-b', hook_event_name: 'Stop', event_id: id, summary,
    }, 'Stop', id);
    assert.equal(result.status, 'pending');
    return result.event_id;
  }

  try {
    if (mode === 'quota-hold') {
      assert.ok(Number.isSafeInteger(limited) && limited > 5 && limited <= 10);
      const event_id = await capture('Capture retained while the synthetic quota is exhausted.');
      await dispatcher.tick();
      let [row] = queue.pending();
      assert.equal(row.event_id, event_id);
      const wait_ms = row.next_attempt_at - now;
      assert.ok(wait_ms > 0);
      // CA-20: each further 429 reaches the server and must not spend one of the five delivery attempts.
      for (let count = 1; count < limited; count++) {
        now = row.next_attempt_at;
        await dispatcher.tick();
        [row] = queue.pending();
        assert.equal(row.event_id, event_id);
        assert.equal(row.error_code, 'quota_exceeded');
        assert.equal(row.attempts, 0);
        assert.ok(row.next_attempt_at > now);
      }
      queue.close();
      queue = new Outbox(state, binding);
      now = row.next_attempt_at - 1;
      dispatcher = new Dispatcher(config, queue, { now: () => now });
      const sequence = queue.status().sequence;
      await dispatcher.tick();
      return { event_id, phase: row.phase, code: row.error_code, limited, attempts: row.attempts,
        failures: row.failures ?? 0, wait_ms, deferred: queue.status().sequence === sequence };
    }
    if (mode === 'quota-deliver') {
      const [waiting] = queue.pending();
      assert.equal(waiting.error_code, 'quota_exceeded');
      // Only the dispatcher's clock advances; the operator has already restored the key's quota.
      now = waiting.next_attempt_at;
      dispatcher = new Dispatcher(config, queue, { now: () => now });
      await dispatcher.tick();
      const [row] = queue.pending();
      assert.equal(row.event_id, row.receipt.event_id);
      return { event_id: row.event_id, phase: row.phase, attempts: row.attempts, status: row.receipt.status };
    }
    if (mode === 'privacy-hold') {
      assert.equal(captures.length, 7);
      const event_ids = [];
      for (const summary of captures) event_ids.push(await capture(summary));
      return { event_ids };
    }
    const waiting = queue.pending(7).map(row => row.event_id);
    assert.equal(waiting.length, 7);
    // Polls for already accepted events share a batch with writes still waiting to go out.
    for (let count = 0; count < waiting.length; count++) {
      await dispatcher.tick();
      const accepted = new Set(queue.status().recent.filter(row => ['accepted', 'complete'].includes(row.phase)).map(row => row.event_id));
      if (waiting.every(id => accepted.has(id))) return { event_ids: waiting };
      now += 3000;
    }
    throw new Error('The seven S-01 captures were not accepted');
  } finally {
    queue.close();
  }
}

try {
  const chunks = [];
  for await (const chunk of process.stdin) chunks.push(chunk);
  const result = await run(JSON.parse(Buffer.concat(chunks).toString('utf8')));
  process.stdout.write(JSON.stringify(result));
} catch {
  // An error may contain a canary or a key. The caller reports the failing step.
  process.exitCode = 1;
}
