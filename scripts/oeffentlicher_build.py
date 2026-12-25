#!/usr/bin/env python3
"""Public release/CI must never package a private protected profile."""
from pathlib import Path
import sys
root = Path(__file__).resolve().parent.parent
if 'VERKAUFSBUILD = False' not in (root/'verkaufsprofil.py').read_text().splitlines() or 'module.exports = Object.freeze({ VERKAUFSBUILD: false, RELEASE_DATUM: null });' not in (root/'station-manager/verkaufsprofil.js').read_text().splitlines():
    sys.exit('Öffentlicher Build gesperrt: privater Verkaufsbuild darf nicht öffentlich paketiert werden.')
print('Öffentliches Legacy-Profil bestätigt.')
