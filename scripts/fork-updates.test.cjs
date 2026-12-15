const { test } = require('node:test');
const assert = require('node:assert/strict');
const { availableRelease, checkRelease } = require('./fork-updates.cjs');

const release = (tag_name, version, fields = {}) => ({
  tag_name, draft: false, prerelease: false,
  assets: [{ name: `T3-Code-Local-${version}-arm64.zip`, state: 'uploaded' }],
  html_url: 'https://example.test/ignore-me', ...fields,
});

test('offers a newer stable Apple Silicon release from the fork', () => {
  assert.deepEqual(availableRelease(release('v1.10.0', '1.10.0'), '1.9.9'), {
    version: '1.10.0', url: 'https://github.com/osmawx/t3code/releases/tag/v1.10.0',
  });
});

test('ignores drafts, pre-releases, missing ZIPs, noncanonical versions and downgrades', () => {
  for (const candidate of [release('v1.0.0', '1.0.0'), release('v0.9.0', '0.9.0'),
    release('v1.2.0-beta.1', '1.2.0-beta.1'), release('v1.02.0', '1.02.0'),
    release('v1.2.0', '1.2.0', { draft: true }), release('v1.2.0', '1.2.0', { prerelease: true }),
    release('v1.2.0', '1.2.0', { assets: [] }), null]) {
    assert.equal(availableRelease(candidate, '1.0.0'), undefined);
  }
});

test('checks only the fixed GitHub feed and handles a missing release', async () => {
  assert.equal(await checkRelease('1.0.0', async (url, options) => {
    assert.equal(url, 'https://api.github.com/repos/osmawx/t3code/releases/latest');
    assert.equal(options.redirect, 'error');
    return { ok: false, status: 404 };
  }), undefined);
});
