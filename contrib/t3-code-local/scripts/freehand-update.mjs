import {execFile} from 'node:child_process';
import {accessSync, constants, readFileSync, realpathSync} from 'node:fs';
import {homedir} from 'node:os';
import {delimiter, dirname, isAbsolute, join} from 'node:path';
import {promisify} from 'node:util';

const exec = promisify(execFile);
const stable = /^\d+\.\d+\.\d+$/;
export const freehandReleaseUrl = 'https://pypi.org/pypi/freehand-ai/json';

function accessible(path, mode) {
  try { accessSync(path, mode); return true; } catch { return false; }
}

const forkVersion = /^\d+\.\d+\.\d+-osmawx\.\d+$/;

function compareVersions(a, b) {
  return a.localeCompare(b, 'en', {numeric:true});
}

export function freehandTool(env = process.env, home = homedir(), installer) {
  const fork = join(home, '.local/share/bb-freehand/osmawx');
  let version;
  try { version = readFileSync(join(fork, 'current'), 'utf8').trim(); }
  catch (error) { if (error.code !== 'ENOENT') throw error; }
  if (version !== undefined) {
    if (!forkVersion.test(version)) throw new Error('Invalid Freehand fork selection');
    const python = join(fork, version, 'bin/python');
    const executable = '/usr/bin/python3';
    const args = ['-I', installer];
    return {python, version, compareVersions, releaseUrl:'https://github.com/osmawx/FreeHand/releases',
      async latest() {
        try {
          const {stdout} = await exec(executable, [...args, 'latest'], {timeout:8000, maxBuffer:4096});
          return forkVersion.test(stdout.trim()) ? stdout.trim() : null;
        } catch { return null; }
      },
      update:{executable, args:[...args, 'update'], command:'Update osmawx/FreeHand', lockKey:`freehand-fork:${fork}`}};
  }
  const bin = env.UV_TOOL_BIN_DIR || env.XDG_BIN_HOME ||
    (env.XDG_DATA_HOME ? join(env.XDG_DATA_HOME, '../bin') : join(home, '.local/bin'));
  const dir = env.UV_TOOL_DIR || join(env.XDG_DATA_HOME || join(home, '.local/share'), 'uv/tools');
  if (!isAbsolute(dir) || !isAbsolute(bin)) return;
  const root = join(dir, 'freehand-ai');
  const cli = join(root, 'bin/freehand');
  const python = join(root, 'bin/python');
  const path = (env.PATH || '').split(delimiter).filter(isAbsolute);
  const find = (name, dirs) => dirs.map(dir => join(dir, name)).find(path => accessible(path, constants.X_OK));
  const globalCli = find('freehand', [...path, bin]);
  const uv = find('uv', [...path, bin, '/opt/homebrew/bin', '/usr/local/bin']);
  if (!globalCli || !accessible(python, constants.X_OK) || !accessible(join(root, 'uv-receipt.toml'), constants.R_OK)) return;
  try { if (realpathSync(globalCli) !== realpathSync(cli)) return; } catch { return; }
  return {cli, python, update: uv ? {
    executable: uv, args: ['tool', 'upgrade', 'freehand-ai'], command: 'uv tool upgrade freehand-ai',
    lockKey: `freehand-uv:${root}`, env: {UV_TOOL_DIR: dir, UV_TOOL_BIN_DIR: bin},
  } : null};
}

export async function readFreehandVersion(tool) {
  if (tool.version) return accessible(tool.python, constants.X_OK) ? tool.version : null;
  try {
    const {stdout} = await exec(tool.cli, ['--version'], {timeout: 3000, maxBuffer: 4096});
    return /^freehand (\d+\.\d+\.\d+)$/.exec(stdout.trim())?.[1] ?? null;
  } catch { return null; }
}

export function freehandGlobalLaunch(tool, bridge, env, version) {
  if (tool.version && !version) throw new Error('Freehand fork unavailable; reinstall or switch to Microsoft');
  if (!tool.version && (!version || !stable.test(version))) return;
  const [major, minor, patch] = version.split('.').map(Number);
  if (!tool.version && major === 0 && (minor === 0 || minor === 1 && patch < 5)) return;
  const catalog = join(dirname(bridge.command), '../../run-acp-catalog');
  if (!accessible(catalog, constants.R_OK)) return;
  return {...bridge, command:tool.python, env:{...env, T3_FREEHAND_ACP_CATALOG:catalog,
    ...tool.version ? {T3_FREEHAND_VERSION:version} : {}}};
}

export async function latestFreehandVersion(fetchJson = fetch) {
  try {
    const response = await fetchJson(freehandReleaseUrl, {signal: AbortSignal.timeout(4000)});
    const version = response.ok && (await response.json())?.info?.version;
    return typeof version === 'string' && stable.test(version) ? version : null;
  } catch { return null; }
}
