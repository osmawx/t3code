"""Checks the assembled stable edition and its upgrade identity."""
import json
import os
import plistlib
import struct
import unittest
from pathlib import Path


@unittest.skipUnless(os.getenv('T3_OSMAW_APP'), 'requires assembled T3 Osmaw')
class OsmawTest(unittest.TestCase):
    def test_release_identity(self):
        contents = Path(os.environ['T3_OSMAW_APP']) / 'Contents'
        info = plistlib.loads((contents / 'Info.plist').read_bytes())
        self.assertEqual(info['CFBundleDisplayName'], 'T3 Osmaw')
        self.assertEqual(info['CFBundleIdentifier'], 'io.github.osmawx.t3code')
        resources = contents / 'Resources'
        self.assertFalse((resources / 'app-update.yml').exists())
        self.assertIn("const repo = 'osmawx/t3code';", (resources / 'fork-updates.cjs').read_text())
        with (resources / 'app.asar').open('rb') as src:
            _, size, _, length = struct.unpack('<4I', src.read(16))
            tree = json.loads(src.read(length))
            def visit(folder):
                for name, entry in folder['files'].items():
                    if name == 'main.cjs':
                        src.seek(8 + size + int(entry['offset']))
                        yield src.read(entry['size']).decode()
                    elif 'files' in entry:
                        yield from visit(entry)
            main, = visit(tree)
        self.assertIn('displayName: "T3 Osmaw"', main)
        self.assertIn('current: "t3code-v2"', main)
        self.assertNotIn("'.t3-local-preview'", main)
        self.assertNotIn("'.t3-local-only'", main)
        self.assertIn('yield* ipc.handle(ensureSshEnvironment);', main)
