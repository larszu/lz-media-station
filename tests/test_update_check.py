"""Update-Hinweis der Station (update_check.py, api_update.py; #93)."""
import json
import os
import sys
import unittest
import urllib.error

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WURZEL)

import main  # noqa: E402
import update_check as U  # noqa: E402
from web_ui import create_app, lies_version  # noqa: E402


def release(**k):
    return {"tag_name": "v3.3.0", "published_at": "2027-01-05T10:00:00Z", "body": "* Neu by @x in https://github.com/a/b/pull/1",
            "draft": False, "prerelease": False, **k}


def wirft(e):
    def hole():
        raise e
    return hole


class Pruefen(unittest.TestCase):
    def test_neuere_version_mit_aenderungen_und_befehl(self):
        d = U.pruefe("3.2.2", hole=release)
        self.assertEqual((d["stand"], d["version"], d["datum"]), ("verfuegbar", "3.3.0", "2027-01-05"))
        self.assertEqual(d["aenderungen"], "• Neu")
        self.assertIn("install_pi.sh", d["befehl"])
        self.assertTrue(d["lizenz_deckt"])

    def test_gleich_oder_aelter_ist_aktuell(self):
        for v in ("3.3.0", "3.10.0", "4.0.0"):
            self.assertEqual(U.pruefe(v, hole=release)["stand"], "aktuell")

    def test_lizenzgrenze_am_tag_genau(self):
        for bis, deckt in (("2027-01-05", True), ("2027-01-04", False), (None, True)):
            with self.subTest(bis=bis):
                self.assertIs(U.pruefe("3.2.2", bis, release)["lizenz_deckt"], deckt)

    def test_ohne_datum_deckt_eine_befristete_lizenz_nicht(self):
        self.assertFalse(U.pruefe("3.2.2", "2027-01-05", lambda: release(published_at=None))["lizenz_deckt"])

    def test_offline_und_fehler(self):
        self.assertEqual(U.pruefe("3.2.2", hole=wirft(urllib.error.URLError("weg")))["stand"], "offline")
        self.assertEqual(U.pruefe("3.2.2", hole=wirft(TimeoutError()))["stand"], "offline")
        d = U.pruefe("3.2.2", hole=wirft(urllib.error.HTTPError("x", 403, "nein", {}, None)))
        self.assertEqual((d["stand"], d["grund"]), ("fehler", "HTTP 403"))
        for falsch in (lambda: [], lambda: {}, lambda: release(prerelease=True), lambda: json.loads("{")):
            self.assertEqual(U.pruefe("3.2.2", hole=falsch)["stand"], "fehler")


class Schnittstelle(unittest.TestCase):
    def test_route_fragt_erst_auf_post(self):
        app = create_app(main.Controller(json.loads(json.dumps(main.DEFAULT_CONFIG))))
        rufe = []
        app.config["UPDATE_HOLE"] = lambda: rufe.append(1) or release(tag_name="v99.0.0")
        c = app.test_client()
        self.assertIn(b"card-update", c.get("/admin").data)
        self.assertEqual(rufe, [])
        d = c.post("/api/update/pruefen").get_json()
        self.assertEqual((d["stand"], d["aktuell"]), ("verfuegbar", lies_version()))
        self.assertEqual(rufe, [1])


if __name__ == "__main__":
    unittest.main()
