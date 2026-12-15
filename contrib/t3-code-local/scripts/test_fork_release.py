import json
import unittest

from test_local_build import builder


class ForkReleaseTests(unittest.TestCase):
    def test_release_uses_fork_feed_and_version(self):
        files = {
            'package.json': '{"version":"0.1.15","buildVersion":"0.1.15","name":"t3code"}',
            'main.cjs': 'disabledByEnv: true,',
        }
        builder.patch_release(files, '1.0.2')
        self.assertEqual(json.loads(files['package.json']), {
            'version': '1.0.2', 'buildVersion': '1.0.2', 'name': 't3code'})
        self.assertIn('disabledByEnv: true,', files['main.cjs'])
        self.assertIn("'fork-updates.cjs')).start(\"1.0.2\", require('electron'))", files['main.cjs'])

    def test_rejects_nonstable_or_ambiguous_versions(self):
        for version in ('v1.0.0', '1.0.0-beta.1', '1.0.0+build', '01.0.0', '1.0', '1.0.0\n'):
            with self.subTest(version=version), self.assertRaises(ValueError):
                builder.release_version(version)
