"""Die Companion-Tabelle in docs/ausloeser.md: jede Zeile muss funktionieren.

Wer einen Knopf danach baut, sieht im Fehlerfall nur einen roten Punkt. Der
Test schickt deshalb genau die Anfragen aus der Doku an die Station."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL))

import main  # noqa: E402
import web_ui  # noqa: E402


def zeilen():
    doku = (WURZEL / "docs/ausloeser.md").read_text(encoding="utf-8")
    teil = doku.split("### Knöpfe in Bitfocus Companion", 1)[1].split("\n## ", 1)[0]
    for m in re.finditer(r"^\| ([^|]+) \| (POST|DELETE) \| `([^`]+)` \| (?:`(.+)`|–) \|$", teil, re.M):
        yield m.group(1), m.group(2), m.group(3), json.loads(m.group(4)) if m.group(4) else None


class JedeZeileGeht(unittest.TestCase):
    def test_anfragen_aus_der_doku(self):
        c = main.Controller(json.loads(json.dumps(main.DEFAULT_CONFIG)))
        c.save_config = lambda: None
        c.ausloeser_faden = False
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(web_ui.MEDIA_DIRS, {"images": d}), \
                mock.patch("api_timer.PFAD", str(Path(d, "timer.json"))):
            Path(d, "pause.png").write_bytes(b"x")
            app = web_ui.create_app(c).test_client()
            r = app.put("/api/ausloeser", json=[{
                "id": "durchsage", "name": "Durchsage", "aktiv": True, "quelle": {"typ": "webhook"},
                "aktion": {"typ": "zurueck"}}])
            self.assertEqual(r.status_code, 200, r.get_json())
            c.config["layouts"]["zone-near"]["regionen"].append(
                {"id": "t", "typ": "widget", "widget": {"typ": "timer"}})
            alle = list(zeilen())
            self.assertEqual(len(alle), 15)
            for name, methode, pfad, inhalt in alle:
                with self.subTest(knopf=name):
                    r = app.open(pfad, method=methode, json=inhalt)
                    self.assertEqual(r.status_code, 200, r.get_json())


if __name__ == "__main__":
    unittest.main()
