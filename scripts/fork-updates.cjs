const { readFile, writeFile } = require('node:fs/promises');
const { join } = require('node:path');

const repo = 'osmawx/t3code';
const stable = /^(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}$/;

function availableRelease(release, current) {
  const version = /^v/.test(release?.tag_name) ? release.tag_name.slice(1) : '';
  if (!stable.test(version) || !stable.test(current) || release.draft !== false || release.prerelease !== false) return;
  const previous = current.split('.').map(Number);
  const difference = version.split('.').map((part, i) => Number(part) - previous[i]).find(Boolean);
  if (!(difference > 0) || !Array.isArray(release.assets) || !release.assets.some((asset) =>
    asset?.state === 'uploaded' && asset.name === `T3-Code-Local-${version}-arm64.zip`)) return;
  return { version, url: `https://github.com/${repo}/releases/tag/v${version}` };
}

async function checkRelease(current, fetch) {
  const response = await fetch(`https://api.github.com/repos/${repo}/releases/latest`, {
    headers: { Accept: 'application/vnd.github+json' }, redirect: 'error', signal: AbortSignal.timeout(10_000),
  });
  if (response.ok) return availableRelease(await response.json(), current);
}

function start(current, { app, dialog, net, shell }) {
  if (process.env.T3CODE_DISABLE_AUTO_UPDATE === '1') return;
  app.whenReady().then(() => {
    let lastOffered;
    const check = async () => {
      const marker = join(app.getPath('userData'), 'osmawx-last-offered-release');
      const release = await checkRelease(current, net.fetch);
      if (!release || release.version === lastOffered ||
          release.version === await readFile(marker, 'utf8').catch(() => undefined)) return;
      lastOffered = release.version;
      const { response } = await dialog.showMessageBox({
        type: 'info', title: 'T3 Code Local', message: `T3 Code Local ${release.version} is available`,
        detail: 'Download the new version from osmawx/t3code. Close T3 Code Local before replacing the app.',
        buttons: ['Open GitHub Release', 'Dismiss'], defaultId: 0, cancelId: 1,
      });
      await writeFile(marker, release.version).catch(() => {});
      if (response === 0) await shell.openExternal(release.url);
    };
    const run = () => check().catch(() => {});
    setTimeout(run, 30_000).unref();
    setInterval(run, 6 * 60 * 60 * 1000).unref();
  }).catch(() => {});
}

module.exports = { availableRelease, checkRelease, start };
