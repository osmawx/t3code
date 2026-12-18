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

export function threadContext({ jsx, jsxs }, locale, usage) {
  const ru = /^ru\b/i.test(locale);
  const { usedTokens: used, maxTokens: max, autoCompactThreshold: threshold,
    inputTokens, outputTokens, contextParts = [] } = usage;
  const limit = Number.isFinite(max) && max > 0;
  const number = new Intl.NumberFormat(locale, { maximumFractionDigits: 1 });
  const percent = new Intl.NumberFormat(locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const count = n => n < 1000 ? String(n) : n < 999950 ? `${number.format(n / 1000)}k` : `${number.format(n / 1e6)}M`;
  const labels = ru ? {
    messages: 'Сообщения', mcp: 'Инструменты MCP', tools: 'Системные инструменты', system: 'Системный промпт',
    skills: 'Навыки', memory: 'Файлы памяти', servers: 'Инструкции MCP-серверов',
    buffer: 'Резерв автосжатия', free: 'Свободно', input: 'Вход', output: 'Выход', used: 'Занято',
  } : {
    messages: 'Messages', mcp: 'MCP tools', tools: 'System tools', system: 'System prompt',
    skills: 'Skills', memory: 'Memory files', servers: 'MCP server instructions',
    buffer: 'Autocompact buffer', free: 'Free space', input: 'Input', output: 'Output', used: 'Used context',
  };
  const rows = [];
  const add = (kind, tokens, items = []) => rows.push({ kind, tokens, items });
  const overhead = contextParts.reduce((sum, p) => sum + p.tokens, 0);
  const estimated = overhead > 0 && overhead <= used;
  if (estimated) {
    add('messages', used - overhead);
    for (const kind of ['mcp', 'tools', 'system', 'skills', 'memory', 'servers']) {
      const parts = contextParts.filter(p => p.kind === kind);
      if (parts.length) add(kind, parts.reduce((sum, p) => sum + p.tokens, 0), parts.filter(p => p.name));
    }
  } else if (inputTokens > 0 && outputTokens > 0 && inputTokens + outputTokens === used) {
    add('input', inputTokens);
    add('output', outputTokens);
  } else {
    add('used', used);
  }
  if (limit) {
    const remaining = Math.max(0, max - used);
    const buffer = usage.compactsAutomatically !== false && threshold > 0 && threshold < max ? Math.min(remaining, max - threshold) : 0;
    if (buffer) add('buffer', buffer);
    add('free', remaining - buffer);
  }
  const summary = limit ? `${Math.min(100, Math.round(100 * used / max))}% ${ru ? 'занято' : 'used'}` : labels.used;
  const hint = estimated && (ru ? 'Расход по категориям оценочный' : 'Token counts by category are estimates');
  return jsxs('div', { className: 'thread-context', children: [
    jsxs('div', { className: 'tc-summary', children: [summary,
      jsx('span', { title: [used, ...(limit ? [max] : [])].map(n => n.toLocaleString(locale)).join(' / '),
        children: limit ? `${count(used)} / ${count(max)}` : count(used) }),
    ] }),
    limit && jsx('div', { className: 'tc-meter', 'aria-hidden': true, children: rows.map(({ kind, tokens }) =>
      jsx('span', { 'data-kind': kind, style: { flexGrow: tokens } }, kind)) }),
    (limit || rows.length > 1) && jsx('div', { className: 'tc-rows', children: rows.map(({ kind, tokens, items }) => {
      const approx = estimated && kind !== 'buffer' && kind !== 'free';
      return jsxs('div', { className: 'tc-row', 'data-kind': kind, children: [
        jsx('i', { 'aria-hidden': true }),
        items.length ? jsx('a', { href: `#tc-${kind}`, children: labels[kind], onClick: event => {
          event.preventDefault();
          const details = event.currentTarget.closest('.thread-context').querySelector(`#tc-${kind}`);
          details.open = true;
          details.querySelector('summary').focus();
        } }) : jsx('span', { children: labels[kind] }),
        jsxs('span', { title: tokens.toLocaleString(locale), children: [
          approx && jsx('span', { title: hint, 'aria-label': hint, children: '≈' }), count(tokens),
        ] }),
        jsx('span', { children: limit ? `${percent.format(Math.min(100, tokens * 100 / max))}%` : '—' }),
      ] }, kind);
    }) }),
    rows.filter(row => row.items.length).map(({ kind, items }) => jsxs('details', { id: `tc-${kind}`, children: [
      jsxs('summary', { children: [labels[kind], jsx('span', { children: items.length.toLocaleString(locale) })] }),
      jsx('div', { children: items.map(({ name, tokens }, index) => jsxs('div', { children: [name,
        jsx('span', { title: tokens.toLocaleString(locale), children: `≈${count(tokens)}` }),
      ] }, index)) }),
    ] }, kind)),
  ] });
}
