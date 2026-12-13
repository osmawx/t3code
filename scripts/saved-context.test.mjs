import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, rmSync, writeFileSync, symlinkSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { withSavedContext } from './saved-context.mjs';

const nativeId = '20261213-193613-79b8db';
function fixture(t) {
  const root = mkdtempSync(join(tmpdir(), 'saved-context-'));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const dir = join(root, 'sessions', nativeId);
  mkdirSync(join(dir, '.state'), { recursive: true });
  const meta = join(dir, '.state/meta.json');
  writeFileSync(meta, JSON.stringify({ last_context_tokens: 68000, input_tokens: 900000 }));
  const config = join(dir, 'config.json');
  writeFileSync(config, JSON.stringify({ context_window: 272000, other: 'private' }));
  const active = { id: 'active', driver: 'acpRegistry', providerInstanceId: 'freehand', nativeThreadRef: { nativeId }, contextUsage: null };
  const snapshot = { projection: { thread: { activeProviderThreadId: active.id }, providerThreads: [{ ...active, id: 'old' }, active] } };
  return { root, meta, config, active, snapshot, read: () => withSavedContext(snapshot, root) };
}

test('backfills only the active Freehand session, never overwriting live usage or changing stored records', t => {
  const { active, read, snapshot } = fixture(t);
  for (const id of ['freehand', 'freehand-nessy']) {
    active.providerInstanceId = id;
    const [old, current] = read().projection.providerThreads;
    assert.equal(old.contextUsage, null);
    assert.deepEqual(current.contextUsage, { usedTokens: 68000, maxTokens: 272000 });
    assert.equal(active.contextUsage, null);
  }
  active.contextUsage = { usedTokens: 42 };
  assert.equal(read(), snapshot);
  active.contextUsage = null;
  active.providerInstanceId = 'another';
  assert.equal(read(), snapshot);
});

test('ignores stale, malformed, missing and out-of-session data', t => {
  const { root, meta, config, active, snapshot, read } = fixture(t);
  rmSync(config);
  assert.deepEqual(read().projection.providerThreads[1].contextUsage, { usedTokens: 68000 });
  symlinkSync(join(root, 'sessions', nativeId), join(root, 'sessions', '20261213-193613-000000'));
  for (const id of ['20261213-193613-000000', '../sessions/' + nativeId, null]) {
    active.nativeThreadRef.nativeId = id;
    assert.equal(read(), snapshot);
  }
  active.nativeThreadRef.nativeId = nativeId;
  for (const data of ['{', '{"last_context_tokens":-3}', '{"last_context_tokens":999,"transcript_edit_pending":true}']) {
    writeFileSync(meta, data);
    assert.equal(read(), snapshot);
  }
  rmSync(meta);
  assert.equal(read(), snapshot);
});
