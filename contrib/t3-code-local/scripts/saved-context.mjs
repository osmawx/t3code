import { lstatSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { homedir } from 'node:os';

// Only the two small local metadata files, never the transcript or usage journal.
function metadata(path) {
  try {
    const stat = lstatSync(path);
    if (stat.isFile() && stat.size <= 256 * 1024) return JSON.parse(readFileSync(path, 'utf8'));
  } catch { /* Missing or incomplete files leave the live ACP path in charge. */ }
}

export function withSavedContext(snapshot, root = process.env.FREEHAND_HOME || join(homedir(), '.freehand')) {
  const { projection } = snapshot;
  const active = projection.providerThreads.find(p => p.id === projection.thread.activeProviderThreadId);
  if (active?.driver !== 'acpRegistry' || active.contextUsage != null ||
      !['freehand', 'freehand-nessy'].includes(active.providerInstanceId)) return snapshot;
  const id = active.nativeThreadRef?.nativeId;
  if (!/^\d{8}-\d{6}-[a-f0-9]{6}$/.test(id)) return snapshot;
  const dir = join(root, 'sessions', id);
  try {
    if (!lstatSync(dir).isDirectory() || !lstatSync(join(dir, '.state')).isDirectory()) return snapshot;
  } catch { return snapshot; }
  const meta = metadata(join(dir, '.state/meta.json'));
  const usedTokens = meta?.last_context_tokens;
  if (meta?.transcript_edit_pending || !Number.isSafeInteger(usedTokens) || usedTokens <= 0) return snapshot;
  const maxTokens = metadata(join(dir, 'config.json'))?.context_window;
  const contextUsage = { usedTokens };
  if (Number.isSafeInteger(maxTokens) && maxTokens > 0) contextUsage.maxTokens = maxTokens;
  const providerThreads = projection.providerThreads.map(p => p === active ? { ...p, contextUsage } : p);
  return { ...snapshot, projection: { ...projection, providerThreads } };
}
