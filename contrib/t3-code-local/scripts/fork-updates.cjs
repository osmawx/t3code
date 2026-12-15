const { createWriteStream } = require('node:fs');
const { mkdtemp, rm, readFile, writeFile, chmod } = require('node:fs/promises');
const { tmpdir } = require('node:os');
const { join, dirname, basename, resolve } = require('node:path');
const { spawn } = require('node:child_process');
const https = require('node:https');

const repo = 'osmawx/t3code';
const stable = /^(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}$/;

function availableRelease(release, current) {
  const version = /^v/.test(release?.tag_name) ? release.tag_name.slice(1) : '';
  if (!stable.test(version) || !stable.test(current) || release.draft !== false || release.prerelease !== false) return;
  const previous = current.split('.').map(Number);
  const difference = version.split('.').map((part, i) => Number(part) - previous[i]).find(Boolean);
  if (!(difference > 0) || !Array.isArray(release.assets)) return;
  const asset = release.assets.find((a) => a?.state === 'uploaded' && a.name === `T3-Code-Local-${version}-arm64.dmg`);
  if (!asset) return;
  return { version, url: `https://github.com/${repo}/releases/tag/v${version}`, download: asset.browser_download_url };
}

async function checkRelease(current, fetch) {
  const response = await fetch(`https://api.github.com/repos/${repo}/releases/latest`, {
    headers: { Accept: 'application/vnd.github+json', 'User-Agent': 'T3-Code-Local-Updater' },
    redirect: 'error', signal: AbortSignal.timeout(10_000),
  });
  if (response.ok) return availableRelease(await response.json(), current);
}

function downloadTo(url, destination, onProgress) {
  return new Promise((resolvePromise, rejectPromise) => {
    const stream = createWriteStream(destination);
    const request = (target, redirects) => {
      const req = https.get(target, { headers: { 'User-Agent': 'T3-Code-Local-Updater' } }, (res) => {
        if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) {
          res.resume();
          if (redirects >= 5) return rejectPromise(new Error('Too many redirects'));
          return request(new URL(res.headers.location, target), redirects + 1);
        }
        if (res.statusCode !== 200) {
          res.resume();
          return rejectPromise(new Error(`Download failed: HTTP ${res.statusCode}`));
        }
        const total = Number(res.headers['content-length']) || 0;
        let received = 0;
        res.on('data', (chunk) => {
          received += chunk.length;
          if (onProgress && total) onProgress(received, total);
        });
        res.pipe(stream);
      });
      req.on('error', rejectPromise);
      req.setTimeout(60_000, () => req.destroy(new Error('Download timeout')));
    };
    stream.on('finish', resolvePromise);
    stream.on('error', rejectPromise);
    request(url, 0);
  });
}

function appRoot(execPath = process.execPath) {
  return resolve(dirname(execPath), '..', '..');
}

function run(command, args) {
  return new Promise((resolvePromise, rejectPromise) => {
    const child = spawn(command, args, { stdio: ['ignore', 'pipe', 'pipe'] });
    const err = [];
    child.stderr.on('data', (chunk) => err.push(chunk));
    child.on('error', rejectPromise);
    child.on('close', (code) => code === 0 ? resolvePromise() : rejectPromise(new Error(`${command} exited ${code}: ${Buffer.concat(err)}`)));
  });
}

// Mount a DMG, copy the bundled .app out, then detach. Returns the path to the .app.
async function extractAppFromDmg(dmg, dir) {
  const mount = join(dir, 'mnt');
  await run('/usr/bin/hdiutil', ['attach', '-nobrowse', '-noverify', '-readonly', '-mountpoint', mount, dmg]);
  try {
    const found = await new Promise((resolvePromise, rejectPromise) => {
      const walk = spawn('/usr/bin/find', [mount, '-maxdepth', '1', '-name', '*.app'], { stdio: ['ignore', 'pipe', 'pipe'] });
      let out = '';
      walk.stdout.on('data', (chunk) => out += chunk);
      walk.on('error', rejectPromise);
      walk.on('close', (code) => code === 0 ? resolvePromise(out.trim().split('\n').filter(Boolean)) : rejectPromise(new Error('find failed')));
    });
    if (found.length !== 1) throw new Error('Expected one .app in the update image');
    const app = join(dir, basename(found[0]));
    await run('/usr/bin/ditto', [found[0], app]);
    return app;
  } finally {
    await run('/usr/bin/hdiutil', ['detach', mount]).catch(() => {});
  }
}

async function installAndRelaunch(newApp, root, { app, dialog }) {
  await run('/usr/bin/codesign', ['--verify', '--deep', '--strict', newApp]);
  const { response } = await dialog.showMessageBox({
    type: 'info', title: 'T3 Code Local', message: 'Update ready',
    detail: 'The new version has been downloaded. Restart to install it now?',
    buttons: ['Restart and Install', 'Later'], defaultId: 0, cancelId: 1,
  });
  if (response !== 0) return false;
  const stageDir = join(dirname(root), '.t3-code-local-update');
  await rm(stageDir, { recursive: true, force: true });
  const staged = join(stageDir, basename(root));
  await run('/usr/bin/ditto', [newApp, staged]);
  const helper = join(stageDir, 'apply-update.sh');
  await writeFile(helper, [
    '#!/bin/sh', 'set -e', 'pid=$1; dst=$2; staged=$3',
    'while kill -0 "$pid" 2>/dev/null; do sleep 0.5; done', 'sleep 1',
    'rm -rf "$dst"', 'mv "$staged" "$dst"', 'open "$dst"', 'rm -rf "$(dirname "$staged")"',
  ].join('\n'));
  await chmod(helper, 0o755);
  spawn('/bin/sh', [helper, String(process.pid), root, staged], { detached: true, stdio: 'ignore' }).unref();
  app.quit();
  return true;
}

function start(current, { app, dialog, net }) {
  if (process.env.T3CODE_DISABLE_AUTO_UPDATE === '1') return;
  app.whenReady().then(() => {
    let busy = false;
    const check = async () => {
      if (busy) return;
      busy = true;
      try {
        const release = await checkRelease(current, net.fetch);
        if (!release) return;
        const marker = join(app.getPath('userData'), 'osmawx-last-offered-release');
        if (release.version === await readFile(marker, 'utf8').catch(() => undefined)) return;
        const dir = await mkdtemp(join(tmpdir(), 't3-code-local-'));
        try {
          const image = join(dir, `${release.version}.dmg`);
          await downloadTo(release.download, image);
          const newApp = await extractAppFromDmg(image, dir);
          const root = appRoot();
          const installed = await installAndRelaunch(newApp, root, { app, dialog });
          if (installed) await writeFile(marker, release.version).catch(() => {});
          else await writeFile(marker, release.version).catch(() => {});
        } finally {
          await rm(dir, { recursive: true, force: true }).catch(() => {});
        }
      } catch (error) {
        console.error('T3 Code Local update check failed:', error);
      } finally {
        busy = false;
      }
    };
    const run = () => check().catch(() => {});
    setTimeout(run, 30_000).unref();
    setInterval(run, 6 * 60 * 60 * 1000).unref();
  }).catch(() => {});
}

module.exports = { availableRelease, checkRelease, downloadTo, appRoot, start };
