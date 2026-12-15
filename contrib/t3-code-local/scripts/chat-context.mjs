// Render with the thread's JSX runtime, locale and compact token formatter.
export function chatContextBar({ jsx, jsxs }, locale, format, { usage, fresh, compact, clear, undo, compacting }) {
  const ru = /^ru\b/i.test(locale);
  const used = usage?.usedTokens;
  const max = usage?.maxTokens;
  const known = Number.isFinite(used) && used >= 0;
  const limit = Number.isFinite(max) && max > 0;
  const percent = known && limit ? Math.min(100, Math.round(100 * used / max)) : null;
  const name = ru ? 'Контекст' : 'Context';
  const counts = (print) => print(used, locale) + (limit ? ` / ${print(max, locale)}` : '');
  const title = known
    ? `${counts(n => n.toLocaleString(locale))} ${ru ? 'токенов' : 'tokens'}`
    : ru ? 'Провайдер ещё не сообщил расход токенов' : 'No context usage reported yet';
  const button = (label, action, hint) => jsx('button', {
    type: 'button', className: 'chat-context-action', disabled: !action,
    title: hint, onClick: action, children: label,
  });
  const next = ru ? 'Следующее сообщение — с чистого листа' : 'Next message starts a fresh session';
  return jsxs('div', { className: 'chat-context', children: [
    jsxs('span', { className: 'chat-context-info', title: fresh ? next : title, children: fresh ? [next] : [
      percent !== null && jsx('span', { 'aria-hidden': true, className: 'chat-context-ring',
        style: { '--fill': `${percent}%` } }),
      `${name} ${percent === null ? '' : `${percent}%`}`,
      jsx('span', { className: 'chat-context-counts', children: known ? counts(format) : '—' }),
    ] }),
    fresh ? button(ru ? 'Отменить' : 'Undo', undo, next) : button(
      compacting ? (ru ? 'Сжатие…' : 'Compacting…') : (ru ? 'Сжать' : 'Compact'), compact,
      ru ? 'Заменить ранние сообщения кратким резюме' : 'Summarize earlier messages'),
    !fresh && button(ru ? 'Очистить' : 'Clear', clear, ru
      ? 'Начать новую сессию со следующего сообщения. Переписка останется видимой.'
      : 'Start fresh on the next message. Earlier messages stay visible.'),
  ] });
}
