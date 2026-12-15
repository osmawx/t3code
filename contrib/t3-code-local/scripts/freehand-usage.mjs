import { basename, dirname } from 'node:path';

const fields = [
  'kind', 'ts', 'request_model', 'model', 'input_tokens', 'cached_tokens',
  'cache_write_tokens', 'output_tokens', 'reasoning_tokens', 'cost_usd',
];
const count = (value) => Number.isSafeInteger(value) && value > 0 ? value : 0;

export function freehandUsageFormat(file) {
  const sessionId = basename(dirname(dirname(file ?? '')));
  function parseProjected(event) {
    if (event?.kind !== 'model_call' || !Number.isFinite(event.ts) || event.ts <= 0) return [];
    const model = [event.request_model, event.model].find((s) => typeof s === 'string' && s.trim());
    if (!model) return [];
    const input = count(event.input_tokens);
    const cached = Math.min(input, count(event.cached_tokens));
    const written = Math.min(input - cached, count(event.cache_write_tokens));
    const output = count(event.output_tokens);
    if (input + output === 0) return [];
    return [{
      provider: 'freehand', timestampMs: Math.round(event.ts * 1000), model, sessionId,
      totals: { uncachedInputTokens: input - cached - written, cachedInputTokens: cached,
        cacheCreationTokens: written, outputTokens: output,
        reasoningTokens: Math.min(output, count(event.reasoning_tokens)) },
      reportedCostUsd: Number.isFinite(event.cost_usd) && event.cost_usd >= 0 ? event.cost_usd : null,
      speed: 'standard', dedupeKey: null,
    }];
  }
  return {
    selectFields: Object.fromEntries(fields.map((key) => [key, true])),
    usageMarkers: ['"model_call"'],
    parseLine(line) {
      let event;
      try { event = JSON.parse(line); } catch { return []; }
      return parseProjected(event);
    },
    parseProjected,
  };
}
