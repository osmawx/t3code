import json
from pathlib import Path
import tempfile
import unittest

from test_local_build import builder


class ForkReleaseTests(unittest.TestCase):
    def test_release_uses_fork_feed_and_version(self):
        files = {
            'package.json': '{"version":"0.1.15","buildVersion":"0.1.15","name":"t3code"}',
            'main.cjs': 'disabledByEnv: config.disableAutoUpdate,\n'
                        'const policy = yield* DesktopUpdatePolicy;\n'
                        'const mockUpdates = config.mockUpdates && policy.message === null;\n'
                        'else if (policy.feedUrl !== void 0) yield* electronUpdater.setFeedURL({'
                        'provider: "generic", url: policy.feedUrl });',
        }
        builder.patch_release(files, '1.0.2')
        self.assertEqual(json.loads(files['package.json']), {
            'version': '1.0.2', 'buildVersion': '1.0.2', 'name': 't3code'})
        self.assertIn('disabledByEnv: config.disableAutoUpdate,', files['main.cjs'])
        self.assertNotIn('setFeedURL', files['main.cjs'])
        self.assertEqual(builder.FORK_UPDATE_CONFIG.splitlines(), [
            'provider: github', 'owner: osmawx', 'repo: t3code', 'releaseType: release',
            'updaterCacheDirName: t3code-local-updater',
        ])

    def test_rejects_nonstable_or_ambiguous_versions(self):
        for version in ('v1.0.0', '1.0.0-beta.1', '1.0.0+build', '01.0.0', '1.0', '1.0.0\n'):
            with self.subTest(version=version), self.assertRaises(ValueError):
                builder.release_version(version)

    def test_update_manifest_matches_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / 'T3-Code-Local-1.0.0-arm64.zip'
            archive.write_bytes(b'abc')
            manifest = builder.update_manifest('1.0.0', archive)
            self.assertIn("version: '1.0.0'\n", manifest)
            self.assertIn(f'  - url: {archive.name}\n', manifest)
            self.assertIn('    size: 3\n', manifest)
            self.assertIn('    sha512: 3a81oZNherrMQXNJriBBMRLm+k6JqX6iCp7u5ktV05ohkpkqJ0/BqDa6PCOj/uu9RU1EI2Q86A4qmslPpUyknw==\n', manifest)
