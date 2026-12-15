import assert from 'node:assert/strict';
import { test } from 'node:test';
import { freehandUsageFormat } from './freehand-usage.mjs';

const format = freehandUsageFormat('/home/me/.freehand/sessions/s1/log/journal.jsonl');

test('reads individual Freehand model calls with cached input and reasoning counted once', () => {
  const row = { kind: 'model_call', ts: 1797029631.867, request_model: 'test-model',
    input_tokens: 100, cached_tokens: 60, cache_write_tokens: 30, output_tokens: 10,
    reasoning_tokens: 4, cost_usd: 0.001 };
  assert.deepEqual(format.parseLine(JSON.stringify(row)), [{
    provider: 'freehand', timestampMs: 1797029631867, model: 'test-model', sessionId: 's1',
    totals: { uncachedInputTokens: 10, cachedInputTokens: 60, cacheCreationTokens: 30,
      outputTokens: 10, reasoningTokens: 4 }, reportedCostUsd: 0.001,
    speed: 'standard', dedupeKey: null,
  }]);
});

test('ignores malformed and unrelated events, retains unknown prices', () => {
  assert.deepEqual(format.parseLine('{'), []);
  assert.deepEqual(format.parseProjected({ kind: 'tool_call', input_tokens: 100 }), []);
  assert.equal(format.parseProjected({ kind: 'model_call', ts: 1797029632,
    model: 'test-model', output_tokens: 1 })[0].reportedCostUsd, null);
});
