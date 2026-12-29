const { createWriteStream, createReadStream } = require('node:fs');
const { mkdtemp, rm, readFile, writeFile, chmod } = require('node:fs/promises');
const { tmpdir } = require('node:os');
const { join, dirname, basename, resolve } = require('node:path');
const { spawn } = require('node:child_process');
const { pipeline } = require('node:stream/promises');
const { Readable } = require('node:stream');
const { createHash } = require('node:crypto');
const bundle = 'io.github.osmawx.t3code';

const repo = 'osmawx/t3code';
const stable = /^(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}$/;

function availableRelease(release, current) {
  const version = /^v/.test(release?.tag_name) ? release.tag_name.slice(1) : '';
  if (!stable.test(version) || !stable.test(current) || release.draft !== false || release.prerelease !== false) return;
  const previous = current.split('.').map(Number);
  const difference = version.split('.').map((part, i) => Number(part) - previous[i]).find(Boolean);
  if (!(difference > 0) || !Array.isArray(release.assets)) return;
  const asset = release.assets.find((a) => a?.state === 'uploaded' && a.name === `T3-Code-Local-${version}-arm64.dmg`);
  const url = `https://github.com/${repo}/releases/tag/v${version}`;
  const download = `https://github.com/${repo}/releases/download/v${version}/T3-Code-Local-${version}-arm64.dmg`;
  if (!asset || asset.browser_download_url !== download || !/^sha256:[a-f0-9]{64}$/.test(asset.digest ?? '')) return;
  return { version, url, download, sha256: asset.digest.slice(7) };
}

async function checkRelease(current, fetch) {
  const response = await fetch(`https://api.github.com/repos/${repo}/releases/latest`, {
    headers: { Accept: 'application/vnd.github+json', 'User-Agent': 'T3-Code-Local-Updater' },
    redirect: 'error', signal: AbortSignal.timeout(10_000),
  });
  if (response.ok) return availableRelease(await response.json(), current);
  await response.body?.cancel();
  if (![403, 429].includes(response.status)) throw new Error(`GitHub returned HTTP ${response.status}`);

  // Shared proxies can exhaust GitHub's unauthenticated API limit. Read the
  // canonical GitHub release redirect and require the checksum asset for newer builds.
  const base = `https://github.com/${repo}/releases`;
  const latest = await fetch(`${base}/latest`, { redirect:'manual', signal:AbortSignal.timeout(10_000) });
  const url = latest.headers.get('location');
  await latest.body?.cancel();
  const start = `${base}/tag/v`;
  const version = url?.startsWith(start) ? url.slice(start.length) : '';
  if (latest.status !== 302 || !stable.test(version) || !stable.test(current)) throw new Error('No stable release redirect');
  const previous = current.split('.').map(Number);
  if (!(version.split('.').map((part, i) => Number(part) - previous[i]).find(Boolean) > 0)) return;
  const name = `T3-Code-Local-${version}-arm64.dmg`;
  const download = `${base}/download/v${version}/${name}`;
  const sumResponse = await fetchAsset(`${base}/download/v${version}/SHA256SUMS`, fetch, AbortSignal.timeout(15_000));
  if (Number(sumResponse.headers.get('content-length')) > 4096) throw new Error('Oversize checksum file');
  const sum = (await sumResponse.text()).trim().split(/\s+/);
  if (sum.length !== 2 || !/^[a-f0-9]{64}$/.test(sum[0]) || sum[1] !== name) throw new Error('Invalid release checksum');
  return { version, url, download, sha256: sum[0] };
}

async function fetchAsset(url, fetch, signal) {
  let address = new URL(url);
  for (let redirects = 0; redirects <= 5; redirects++) {
    if (address.protocol !== 'https:' || address.username || address.password || address.port ||
        !['github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'].includes(address.hostname)) {
      throw new Error('Invalid download host');
    }
    const response = await fetch(address.href, { redirect: 'manual', signal });
    const location = response.headers.get('location');
    if (response.status >= 300 && response.status < 400 && location) {
      await response.body?.cancel();
      address = new URL(location, address);
      continue;
    }
    if (response.status !== 200 || !response.body) {
      await response.body?.cancel();
      throw new Error(`Download failed: HTTP ${response.status}`);
    }
    return response;
  }
  throw new Error('Too many redirects');
}

async function downloadTo(url, destination, fetch) {
  const signal = AbortSignal.timeout(15 * 60_000);
  const response = await fetchAsset(url, fetch, signal);
  await pipeline(Readable.fromWeb(response.body), createWriteStream(destination, { flags: 'wx', mode: 0o600 }), { signal });
}

function appRoot(execPath = process.execPath) {
  return resolve(dirname(execPath), '..', '..');
}

function run(command, args) {
  return new Promise((resolvePromise, rejectPromise) => {
    const child = spawn(command, args, { stdio: ['ignore', 'pipe', 'pipe'] });
    const err = [], out = [];
    child.stdout.on('data', (chunk) => out.push(chunk));
    child.stderr.on('data', (chunk) => err.push(chunk));
    child.on('error', rejectPromise);
    child.on('close', (code) => code === 0 ? resolvePromise(Buffer.concat(out).toString('utf8')) : rejectPromise(new Error(`${command} exited ${code}: ${Buffer.concat(err)}`)));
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

async function imageDigest(image) {
  const hash = createHash('sha256');
  for await (const chunk of createReadStream(image)) hash.update(chunk);
  return hash.digest('hex');
}

async function validateBundle(path, version) {
  await run('/usr/bin/codesign', ['--verify', '--deep', '--strict', path]);
  for (const [key, expected] of [['CFBundleIdentifier', bundle], ['CFBundleShortVersionString', version]]) {
    const value = await run('/usr/libexec/PlistBuddy', ['-c', `Print ${key}`, join(path, 'Contents/Info.plist')]);
    if (value.trim() !== expected) throw new Error(`Update has unexpected ${key}`);
  }
}

async function installAndRelaunch(newApp, root, { app, dialog }, version) {
  await validateBundle(newApp, version);
  const { response } = await dialog.showMessageBox({
    type: 'info', title: 'T3 Osmaw', message: 'Update ready',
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
    'backup="$(dirname "$staged")/previous.app"', 'mv "$dst" "$backup"',
    'if ! mv "$staged" "$dst"; then mv "$backup" "$dst"; exit 1; fi',
    'open "$dst"', 'rm -rf "$(dirname "$staged")"',
  ].join('\n'));
  await chmod(helper, 0o755);
  spawn('/bin/sh', [helper, String(process.pid), root, staged], { detached: true, stdio: 'ignore' }).unref();
  app.quit();
  return true;
}

// Electron's fetch rejects manual redirects; net.request exposes them without following.
function electronFetch(net, url, options) {
  if (options.redirect !== 'manual') return net.fetch(url, options);
  return new Promise((resolve, reject) => {
    options.signal.throwIfAborted();
    const request = net.request({ url, redirect:'manual', credentials:'omit' });
    const abort = () => { reject(options.signal.reason); request.abort(); };
    options.signal.addEventListener('abort', abort, {once:true});
    request.on('error', reject);
    request.once('redirect', (status, _method, location) => {
      resolve(new Response(null, {status, headers:{location}}));
      request.abort();
    });
    request.once('response', response => {
      response.on('error', reject);
      resolve({status:response.statusCode, headers:new Headers(response.headers), body:Readable.toWeb(response),
        text:async () => { const chunks=[]; for await (const chunk of response) chunks.push(chunk); return Buffer.concat(chunks).toString('utf8'); }});
    });
    request.end();
  });
}

function start(current, { app, dialog, net }) {
  let pending;
  const fetch = (url, options) => electronFetch(net, url, options);
  const ok = message => ({checked:true,message});
  const fail = message => ({checked:false,message});
  const execute = async manual => {
    if (process.env.T3CODE_DISABLE_AUTO_UPDATE === '1') return fail('App updates are disabled.');
    try {
      const release = await checkRelease(current, fetch);
      if (!release) return ok(`Version ${current} is up to date.`);
      const marker = join(app.getPath('userData'), 'osmawx-last-offered-release');
      if (!manual && release.version === await readFile(marker, 'utf8').catch(() => undefined)) return ok(null);
      const dir = await mkdtemp(join(tmpdir(), 't3-code-local-'));
      try {
        const image = join(dir, `${release.version}.dmg`);
        await downloadTo(release.download, image, fetch);
        if (await imageDigest(image) !== release.sha256) throw new Error('Update checksum mismatch');
        const newApp = await extractAppFromDmg(image, dir);
        const installed = await installAndRelaunch(newApp, appRoot(), { app, dialog }, release.version);
        await writeFile(marker, release.version).catch(() => {});
        return ok(installed ? 'Restarting to install the update…' : `Version ${release.version} is available. Check again to install it.`);
      } finally {
        await rm(dir, { recursive: true, force: true }).catch(() => {});
      }
    } catch (error) {
      console.error('T3 Osmaw update check failed:', error);
      return fail('Could not check or install the update. Try again or download the release from GitHub.');
    }
  };
  const check = (manual = false) => {
    if (pending && manual) return pending;
    if (!pending) pending = execute(manual).finally(() => { pending = undefined; });
    return pending;
  };
  if (process.env.T3CODE_DISABLE_AUTO_UPDATE !== '1') app.whenReady().then(() => {
    setTimeout(() => void check(), 30_000).unref();
    setInterval(() => void check(), 6 * 60 * 60 * 1000).unref();
  }).catch(() => {});
  return {version:current,check};
}

module.exports = { availableRelease, checkRelease, downloadTo, appRoot, validateBundle, imageDigest, start };
