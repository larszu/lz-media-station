"""Waechter: steht jede ausgelieferte Abhaengigkeit in THIRD_PARTY_NOTICES.md?

Die Datei erzeugt `scripts/third_party_notices.py` aus einer venv und dem
Lockfile des Station Managers. Neu erzeugen vergisst man leicht, wenn eine
Abhaengigkeit dazukommt — dann fehlt ihr Lizenztext im Installer. Die
Versionen prueft der Test bewusst nicht: die Python-Pakete installiert der
Betreiber selbst, ihre Version haengt vom Tag der Installation ab.

Ausserdem: die Datei muss im Installer des Station Managers landen
(`extraResources` in station-manager/package.json).
"""
import json
import re
import unittest
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
NOTICES = WURZEL / "THIRD_PARTY_NOTICES.md"


def _norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def _anforderungen(datei):
    namen = []
    for zeile in (WURZEL / datei).read_text(encoding="utf-8").splitlines():
        zeile = zeile.split("#", 1)[0].strip()
        if zeile:
            namen.append(_norm(re.split(r"[<>=!~;\[ ]", zeile, maxsplit=1)[0]))
    return namen


class DieDrittlizenzenSindVollstaendig(unittest.TestCase):
    def setUp(self):
        self.text = NOTICES.read_text(encoding="utf-8")
        self.tabellen_namen = {_norm(m) for m in re.findall(r"^\| ([^|]+?) \|", self.text, re.M)}

    def test_python_anforderungen(self):
        for datei in ("requirements.txt", "requirements-camera.txt"):
            for name in _anforderungen(datei):
                self.assertIn(name, self.tabellen_namen,
                              f"{name} aus {datei} fehlt — scripts/third_party_notices.py neu laufen lassen")

    def test_station_manager_laufzeitpakete(self):
        lock = json.loads((WURZEL / "station-manager/package-lock.json").read_text(encoding="utf-8"))
        for pfad, eintrag in lock["packages"].items():
            if not pfad or eintrag.get("dev"):
                continue
            name = pfad.split("node_modules/")[-1]
            self.assertIn(f"#### {name} {eintrag['version']}", self.text,
                          f"{name} {eintrag['version']} fehlt — scripts/third_party_notices.py neu laufen lassen")

    def test_im_installer_enthalten(self):
        build = json.loads((WURZEL / "station-manager/package.json").read_text(encoding="utf-8"))["build"]
        quellen = [e.get("from") if isinstance(e, dict) else e for e in build.get("extraResources", [])]
        self.assertIn("../THIRD_PARTY_NOTICES.md", quellen)


if __name__ == "__main__":
    unittest.main()
