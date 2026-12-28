import assert from 'node:assert/strict';
import {test} from 'node:test';
import {chmodSync, mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {freehandTool, readFreehandVersion, freehandGlobalLaunch, latestFreehandVersion} from './freehand-update.mjs';

test('both launchers update and use the same global uv tool, not the legacy venv', async t => {
  const home = mkdtempSync(join(tmpdir(), 't3-freehand-'));
  t.after(() => rmSync(home, {recursive:true, force:true}));
  const toolDir = join(home, 'uv/tools');
  const tool = join(toolDir, 'freehand-ai');
  const bin = join(home, 'bin');
  const legacy = join(home, 'bb/v0.1.5');
  mkdirSync(join(tool, 'bin'), {recursive:true});
  mkdirSync(bin);
  mkdirSync(legacy, {recursive:true});
  writeFileSync(join(legacy, 'run-acp-catalog'), '');
  writeFileSync(join(tool, 'uv-receipt.toml'), '');
  const cli = join(tool, 'bin/freehand');
  const uv = join(bin, 'uv');
  for (const path of [cli, uv, join(tool, 'bin/python')]) {
    writeFileSync(path, '#!/bin/sh\necho freehand 0.1.3\n');
    chmodSync(path, 0o700);
  }
  symlinkSync(cli, join(bin, 'freehand'));
  const env = {PATH:bin, UV_TOOL_DIR:toolDir, UV_TOOL_BIN_DIR:bin};
  const target = freehandTool(env, home);
  assert.equal(target.update.executable, uv);
  assert.deepEqual(target.update.args, ['tool', 'upgrade', 'freehand-ai']);
  assert.equal(target.update.env.UV_TOOL_DIR, toolDir);
  const bridge = {command:join(legacy, 'venv/bin/python'), args:['-I','/bridge.py','/freehand-nessy','--catalog-revision','abc']};
  assert.equal(await readFreehandVersion(target), '0.1.3');
  assert.equal(freehandGlobalLaunch(target, bridge, env, '0.1.3'), undefined);
  assert.deepEqual(freehandGlobalLaunch(target, bridge, env, '0.1.5'), {
    ...bridge, command:join(tool, 'bin/python'), env:{...env, T3_FREEHAND_ACP_CATALOG:join(legacy,'run-acp-catalog')},
  });
  rmSync(join(bin, 'freehand'));
  assert.equal(freehandTool(env, home), undefined);
});

test('only stable published versions are used; lookup failures are nonfatal', async () => {
  for (const [version, expected] of [['0.1.6','0.1.6'], ['0.1.6rc1',null], ['bad',null]]) {
    assert.equal(await latestFreehandVersion(async url => {
      assert.equal(url, 'https://pypi.org/pypi/freehand-ai/json');
      return {ok:true, json:async () => ({info:{version}})};
    }), expected);
  }
  assert.equal(await latestFreehandVersion(async () => { throw new Error('offline'); }), null);
});

test('fork pins both launchers, inherits catalog and switches back without changing uv', async t => {
  const home = mkdtempSync(join(tmpdir(), 'freehand-fork-'));
  t.after(() => rmSync(home, {recursive:true, force:true}));
  const root = join(home, '.local/share/bb-freehand/osmawx');
  const version = '0.1.5-osmawx.2';
  const python = join(root, version, 'bin/python');
  mkdirSync(join(python, '..'), {recursive:true});
  writeFileSync(python, '', {mode:0o700});
  writeFileSync(join(root, 'current'), version);
  writeFileSync(join(home, 'run-acp-catalog'), '');
  const tool = freehandTool({PATH:''}, home, '/Applications/T3 Local/freehand_fork.py');
  assert.equal(await readFreehandVersion(tool), version);
  assert.deepEqual(tool.update.args, ['-I', '/Applications/T3 Local/freehand_fork.py', 'update']);
  assert.ok(tool.compareVersions(version, '0.1.5-osmawx.10') < 0);
  assert.ok(tool.compareVersions('0.1.6-osmawx.1', '0.1.5-osmawx.10') > 0);
  for (const name of ['freehand-acp-v2', 'freehand-nessy']) {
    const bridge = {command:join(home, 'venv/bin/python'),args:['-I','/bridge.py',name]};
    const spawn = freehandGlobalLaunch(tool, bridge, {KEEP:'yes'}, version);
    assert.equal(spawn.command, python);
    assert.deepEqual(spawn.args, bridge.args);
    assert.deepEqual(spawn.env, {KEEP:'yes',T3_FREEHAND_ACP_CATALOG:join(home,'run-acp-catalog'),T3_FREEHAND_VERSION:version});
  }
  rmSync(join(root, 'current'));
  assert.equal(freehandTool({PATH:''}, home), undefined);
});
