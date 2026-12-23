#!/usr/bin/env python3
"""Prepare PRIVATE EXTRACTED source only. Does not build, sign, publish, tag, or configure a live system."""
import argparse
import datetime
import os
from pathlib import Path
import re
import stat

PROFIL_PY = 'VERKAUFSBUILD = False'
PROFIL_JS = 'VERKAUFSBUILD: false, RELEASE_DATUM: null'


def vorbereiten(root):
    root = Path(root).resolve(strict=True)
    if not root.is_dir() or any((p / '.git').exists() for p in (root, *root.parents)):
        raise ValueError('Nur eine exportierte private Staging-Kopie ohne Git-Worktree verwenden.')
    if os.name != 'nt' and stat.S_IMODE(root.stat().st_mode) & 0o077:
        raise ValueError('Private Staging-Kopie braucht Modus 0700.')
    files = [root / 'verkaufsprofil.py', root / 'station-manager' / 'verkaufsprofil.js']
    if any(p.is_symlink() or not p.is_file() or root not in p.resolve().parents for p in files):
        raise ValueError('Profil-Dateien fehlen oder liegen außerhalb der staging-Kopie.')
    datum = (root / 'RELEASE_DATUM').read_text().strip()
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', datum) or datetime.date.fromisoformat(datum).isoformat() != datum:
        raise ValueError('Ungültiges RELEASE_DATUM')
    version = (root / 'VERSION').read_text().strip()
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError('Ungültige VERSION')
    import json
    if json.loads((root / 'station-manager' / 'package.json').read_text())['version'] != version:
        raise ValueError('Manager und Station VERSION müssen übereinstimmen')
    vorher = [p.read_text() for p in files]
    if vorher[0].count(PROFIL_PY) != 1 or vorher[1].count(PROFIL_JS) != 1:
        raise ValueError('Profile müssen exakt im öffentlichen Ausgangszustand sein.')
    # Both profiles are verified before changing either. Staging is disposable; a failed write invalidates it.
    files[0].write_text(vorher[0].replace(PROFIL_PY,'VERKAUFSBUILD = True'))
    files[1].write_text(vorher[1].replace(PROFIL_JS,f'VERKAUFSBUILD: true, RELEASE_DATUM: {datum!r}'))
    return version, datum


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('staging', type=Path)
    parser.add_argument('--private-staging-confirmed', action='store_true', required=True)
    a=parser.parse_args()
    version, datum=vorbereiten(a.staging)
    print(f'Privater Staging-Verkaufsbuild {version} ({datum}). Nicht veröffentlicht, nicht signiert.')

if __name__ == '__main__':
    main()
