#!/usr/bin/env python3
"""Let the existing T3 Freehand launchers load their catalog when using global Python."""
import os
from pathlib import Path
import tempfile

OLD = "catalog = runpy.run_path(str(Path(sys.executable).parents[2] / 'run-acp-catalog'))"
NEW = """from os import environ
catalog = runpy.run_path(environ.get('T3_FREEHAND_ACP_CATALOG')
                         or str(Path(sys.executable).parents[2] / 'run-acp-catalog'))"""


def connect(directory):
    paths = {path.resolve() for name in ('freehand-acp', 'freehand-acp-v2', 'freehand-nessy')
             if (path := directory / name).is_file()}
    for path in sorted(paths):
        if path.parent != directory.resolve():
            continue
        text = path.read_text(encoding='utf-8')
        if text.count(OLD) != 1:
            continue
        with tempfile.TemporaryDirectory(dir=path.parent) as staging:
            updated = Path(staging) / path.name
            updated.write_text(text.replace(OLD, NEW), encoding='utf-8')
            updated.chmod(path.stat().st_mode & 0o777)
            os.replace(updated, path)
        print(path)


if __name__ == '__main__':
    connect(Path.home() / '.t3/bin')
