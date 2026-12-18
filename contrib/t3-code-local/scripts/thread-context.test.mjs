import assert from 'node:assert/strict';
import test from 'node:test';
import * as chat from './chat-context.mjs';

const jsx = (type, props) => ({ type, ...props });
const render = (usage, locale = 'en') => chat.threadContext({ jsx, jsxs: jsx }, locale, usage);
const text = node => Array.isArray(node) ? node.map(text).join(' ') :
  node && typeof node === 'object' ? text(node.children) : node || '';

test('shows used, estimated categories, reserve and genuinely free tokens', () => {
  const view = render({ usedTokens: 199600, maxTokens: 1000000, autoCompactThreshold: 967000,
    contextParts: [{ kind: 'tools', name: 'bash', tokens: 17300 },
      { kind: 'system', name: '', tokens: 12600 }, { kind: 'memory', name: 'AGENTS.md', tokens: 5600 }] });
  const labels = text(view);
  for (const value of ['20% used', '199.6k / 1M', 'Messages', '164.1k', '16.4%', 'System tools',
    '1.7%', 'System prompt', 'Memory files', 'Autocompact buffer', '33k', 'Free space', '767.4k',
    '76.7%', 'AGENTS.md', 'bash', '≈']) assert.ok(labels.includes(value), value);
  assert.match(JSON.stringify(view), /"type":"details"/);
});

test('no fabricated categories, percentages or capacity when unavailable', () => {
  const view = render({ usedTokens: 1200 });
  assert.match(text(view), /1.2k/);
  assert.doesNotMatch(text(view), /%|Free space|Messages|Autocompact|NaN/);
  assert.match(text(render({ usedTokens: 0, maxTokens: 1200 }, 'ru')), /Свободно/);
  assert.match(text(render({ usedTokens: 2000, maxTokens: 1200, autoCompactThreshold: 900 })), /100% used/);
  assert.doesNotMatch(text(render({ usedTokens: 1100, maxTokens: 1200, autoCompactThreshold: 900 })), /-\d|300 /);
});

test('non-Freehand input and output do not double count caches or reasoning', () => {
  const labels = text(render({ usedTokens: 12000, inputTokens: 10000, cachedInputTokens: 8000,
    outputTokens: 2000, reasoningOutputTokens: 1000, maxTokens: 20000 }));
  assert.match(labels, /Input.*10k.*50.0%/);
  assert.match(labels, /Output.*2k.*10.0%/);
  assert.match(labels, /Free space.*8k.*40.0%/);
});

test('scroll activity is local to each viewport and renewed on continued scroll', async t => {
  const { showScrollbar } = await import('./scrollbars.mjs');
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const a = { dataset: {} }, b = { dataset: {} };
  showScrollbar(a); showScrollbar(b);
  t.mock.timers.tick(350);
  showScrollbar(b);
  t.mock.timers.tick(350);
  assert.equal(a.dataset.t3Scrolling, undefined);
  assert.equal(b.dataset.t3Scrolling, '');
  t.mock.timers.tick(350);
  assert.equal(b.dataset.t3Scrolling, undefined);
});
