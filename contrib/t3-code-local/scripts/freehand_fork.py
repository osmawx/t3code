"""Install verified osmawx/FreeHand releases for T3, without replacing the global CLI."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path.home() / '.local/share/bb-freehand/osmawx'
RELEASES = 'repos/osmawx/FreeHand/releases'


def binary(name):
    for directory in ('/opt/homebrew/bin', '/usr/local/bin', Path.home() / '.local/bin'):
        if path := shutil.which(name, path=str(directory)):
            return path
    raise FileNotFoundError(name)


def github(endpoint, accept='application/vnd.github+json'):
    return subprocess.check_output([binary('gh'), 'api', '--hostname', 'github.com', '-H',
                                    'Accept: ' + accept, RELEASES + endpoint], timeout=30)


def download(asset):
    return github('/assets/' + str(asset['id']), 'application/octet-stream')


def numbers(version):
    return tuple(map(int, version.replace('-osmawx.', '.').split('.')))


def select(releases):
    candidates = []
    for release in releases:
        match = re.fullmatch(r'osmawx-([0-9]+\.[0-9]+\.[0-9]+)\.([0-9]+)', release['tag_name'])
        if release.get('draft') or not match:
            continue
        base, build = match.groups()
        for asset in release['assets']:
            if (asset['name'] == f'freehand_ai-{base}-py3-none-any.whl' and type(asset['id']) is int
                    and re.fullmatch(r'sha256:[a-f0-9]{64}', asset.get('digest') or '')):
                candidates.append((f'{base}-osmawx.{build}', asset))
    if not candidates:
        raise ValueError('No verified osmawx/FreeHand releases')
    return max(candidates, key=lambda item: numbers(item[0]))


def prepare(target, wheel):
    uv = binary('uv')
    python = target / 'bin/python'
    subprocess.run([uv, 'venv', '--no-project', '--python', '3.12', target], check=True)
    subprocess.run([uv, 'pip', 'install', '--python', python, '--only-binary', ':all:', wheel], check=True)
    subprocess.run([python, '-I', '-c', '''import sys, freehand
from freehand import acp, connections, session, ui
from freehand.runtime.agent import Agent
if freehand.__version__ != sys.argv[1] or not callable(Agent.tool_context_compact):
    raise SystemExit('Unexpected Freehand wheel')''', target.name.split('-')[0]], check=True)


def activate(root, version, asset):
    data = download(asset)
    if 'sha256:' + hashlib.sha256(data).hexdigest() != asset['digest']:
        raise ValueError('Freehand wheel SHA-256 mismatch')
    target = root / version
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        wheel = Path(tmp) / asset['name']
        wheel.write_bytes(data)
        if not target.exists():
            try:
                prepare(target, wheel)
                (target / 'verified').write_text(asset['digest'])
            except BaseException:
                shutil.rmtree(target, ignore_errors=True)
                raise
        if (target / 'verified').read_text() != asset['digest'] or not os.access(target / 'bin/python', os.X_OK):
            raise ValueError('Existing Freehand installation does not match release')
        marker = Path(tmp) / 'current'
        marker.write_text(version)
        marker.replace(root / 'current')


def main(action, root=ROOT):
    if action == 'latest':
        print(select(json.loads(github('?per_page=100')))[0])
        return
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    current = root / 'current'
    with (root / 'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if action == 'microsoft':
            current.unlink(missing_ok=True)
            print('Microsoft FreeHand')
            return
        if action == 'update' and not current.exists():
            raise SystemExit('Fork no longer selected')
        version, asset = select(json.loads(github('?per_page=100')))
        if current.exists():
            selected = current.read_text()
            if numbers(selected) >= numbers(version) and os.access(root / selected / 'bin/python', os.X_OK):
                print(selected)
                return
            if numbers(selected) > numbers(version):
                raise ValueError('Selected Freehand version is unavailable; refusing to downgrade')
        activate(root, version, asset)
        print(version)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['latest', 'install', 'update', 'microsoft'])
    main(parser.parse_args().action)
