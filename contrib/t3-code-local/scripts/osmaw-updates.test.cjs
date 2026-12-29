const { test } = require('node:test');
const assert = require('node:assert/strict');
const { mkdtemp, readFile, rm } = require('node:fs/promises');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const { checkRelease, downloadTo } = require('./osmaw-updates.cjs');
const base = 'https://github.com/osmawx/t3code/releases';
const name = 'T3-Code-Local-1.1.2-arm64.dmg';
const digest = 'a'.repeat(64);
const latest = () => new Response(null, { status:302, headers:{location:`${base}/tag/v1.1.2`} });
const fallback = checksum => async url => {
  if (url.startsWith('https://api.github.com/')) return new Response(null,{status:403});
  if (url === `${base}/latest`) return latest();
  assert.equal(url,`${base}/download/v1.1.2/SHA256SUMS`);
  return new Response(checksum);
};
test('rate-limited API falls back to the same repository with a mandatory checksum', async () => {
  assert.deepEqual(await checkRelease('1.1.1', fallback(`${digest}  ${name}\n`)),
    {version:'1.1.2',url:`${base}/tag/v1.1.2`,download:`${base}/download/v1.1.2/${name}`,sha256:digest});
  assert.equal(await checkRelease('1.1.2', fallback('')),undefined);
  await assert.rejects(checkRelease('1.1.1',fallback(`${digest}  wrong.dmg`)),/Invalid release checksum/);
});
test('streams the asset only through allowed HTTPS redirects', async () => {
  const dir = await mkdtemp(join(tmpdir(),'osmaw-update-test-'));
  const target = join(dir,'asset.dmg');
  try {
    const url = `${base}/download/v1.1.2/${name}`;
    const cdn = 'https://release-assets.githubusercontent.com/asset';
    await downloadTo(url, target, async (address, options) => {
      assert.equal(options.redirect,'manual');
      if (address === url) return new Response(null,{status:302,headers:{location:cdn}});
      assert.equal(address,cdn);
      return new Response('fixture bytes');
    });
    assert.equal(await readFile(target,'utf8'),'fixture bytes');
    await assert.rejects(downloadTo(url,target,async () =>
      new Response(null,{status:302,headers:{location:'https://example.test/asset'}})),/Invalid download host/);
  } finally { await rm(dir,{recursive:true,force:true}); }
});
