import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import freehand_fork as fork


def release(build):
    return {'tag_name': f'osmawx-0.1.5.{build}', 'prerelease': True, 'assets': [{
        'name': 'freehand_ai-0.1.5-py3-none-any.whl', 'id': 123,
        'digest': 'sha256:' + hashlib.sha256(b'wheel').hexdigest()}]}


class ForkTests(unittest.TestCase):
    def test_selects_highest_complete_release_not_first_or_draft(self):
        versions = [release(2), release(10), dict(release(11), draft=True),
                    dict(release(12), assets=[]), dict(release(13), tag_name='osmawx-../13')]
        versions[1]['assets'][0]['digest'] = 'bad'
        self.assertEqual(fork.select(versions)[0], '0.1.5-osmawx.2')
        self.assertEqual(fork.select(versions + [release(10)])[0], '0.1.5-osmawx.10')

    def test_failed_download_or_smoke_test_keeps_active_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            current = root / 'current'
            current.write_text('0.1.5-osmawx.2')
            with patch.object(fork, 'download', return_value=b'corrupt'), patch.object(fork, 'prepare') as prepare:
                with self.assertRaisesRegex(ValueError, 'SHA-256'):
                    fork.activate(root, *fork.select([release(3)]))
                prepare.assert_not_called()
            with patch.object(fork, 'download', return_value=b'wheel'), patch.object(fork, 'prepare', side_effect=RuntimeError):
                with self.assertRaises(RuntimeError):
                    fork.activate(root, *fork.select([release(3)]))
            self.assertEqual(current.read_text(), '0.1.5-osmawx.2')
            self.assertFalse((root / '0.1.5-osmawx.3').exists())

    def test_install_repairs_missing_selected_environment(self):
        import json
        with tempfile.TemporaryDirectory() as tmp, patch.object(fork, 'github', return_value=json.dumps([release(2)])), \
                patch.object(fork, 'activate') as activate, patch('builtins.print'):
            root = Path(tmp)
            (root / 'current').write_text('0.1.5-osmawx.2')
            fork.main('install', root)
            activate.assert_called_once_with(root, *fork.select([release(2)]))

    def test_update_rollback_and_stale_update_request(self):
        import json
        with tempfile.TemporaryDirectory() as tmp, patch.object(fork, 'github', return_value=json.dumps([release(10)])), \
                patch.object(fork, 'download', return_value=b'wheel'), patch('builtins.print'):
            root = Path(tmp)
            current = root / 'current'
            current.write_text('0.1.5-osmawx.2')
            def prepare(target, wheel):
                (target / 'bin').mkdir(parents=True)
                (target / 'bin/python').symlink_to('/usr/bin/python3')
            with patch.object(fork, 'prepare', side_effect=prepare) as install:
                fork.main('update', root)
                self.assertEqual(current.read_text(), '0.1.5-osmawx.10')
                fork.main('microsoft', root)
                self.assertFalse(current.exists())
                with self.assertRaises(SystemExit):
                    fork.main('update', root)
                fork.main('install', root)
                self.assertEqual(current.read_text(), '0.1.5-osmawx.10')
                install.assert_called_once()
