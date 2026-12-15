import assert from 'node:assert/strict';
import test from 'node:test';
import { chatContextBar } from './chat-context.mjs';

const element = (type, props) => ({ type, ...props });
function render(props, locale = 'ru') {
  const bar = chatContextBar({ jsx: element, jsxs: element }, locale, String, props);
  return bar.children.filter(Boolean);
}

test('current window, not cumulative usage; handles missing limits and overflow', () => {
  const usage = { usedTokens: 68000, maxTokens: 272000 };
  const [info] = render({ usage });
  assert.match(info.title, /68\D?000/);
  assert.match(JSON.stringify(info.children), /25%/);
  assert.match(JSON.stringify(render({ usage: { usedTokens: 33 } })), /33/);
  assert.doesNotMatch(JSON.stringify(render({ usage: { usedTokens: 33 } })), /%|NaN/);
  assert.match(JSON.stringify(render({ usage: { ...usage, usedTokens: 300000 } })), /100%/);
  assert.doesNotMatch(JSON.stringify(render({})), /NaN|0%/);
});

test('uses native callbacks, disables unavailable commands, allows undo', () => {
  const clicks = [];
  const actions = { compact: () => clicks.push('compact'), clear: () => clicks.push('clear'), undo: () => clicks.push('undo') };
  const [, compact, clear] = render(actions);
  compact.onClick(); clear.onClick();
  const [info, undo] = render({ ...actions, fresh: true });
  assert.match(JSON.stringify(info), /следующ/i);
  undo.onClick();
  assert.deepEqual(clicks, ['compact', 'clear', 'undo']);
  assert.ok(render({}, 'en').slice(1).every(button => button.disabled));
});
