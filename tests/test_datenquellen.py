"""Datenquellen: Stand, Fehler, letzte Darstellung, Zugangsentzug, kein Token am Display.

Lauf: `python3 -m unittest discover -s tests -v`
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import datenquellen as D  # noqa: E402

MODELL = D.pruefe_modell({
    "verbindungen": {"m365": {"anbieter": "m365", "token_env": "LZ_M365_TOKEN"}},
    "quellen": {"speise": {"verbindung": "m365", "typ": "csv",
                           "url": "https://example.org/speise.csv", "intervall_s": 300,
                           "ersatz": {"text": "Heute keine Daten"}}}})
UMG = {"LZ_M365_TOKEN": "geheimes-token"}


class Abruf:
    def __init__(self):
        self.antworten = []
        self.tokens = []

    def __call__(self, url, token):
        self.tokens.append(token)
        a = self.antworten.pop(0)
        if isinstance(a, Exception):
            raise a
        return a


class Verhalten(unittest.TestCase):
    def setUp(self):
        self.abruf = Abruf()
        self.q = D.Quellen(MODELL, self.abruf, UMG)

    def test_csv_wird_zu_zeilen(self):
        self.abruf.antworten = ["Gericht;Preis\nSuppe;4,50\nPizza;9\n"]
        self.q.aktualisieren("speise", 100)
        a = self.q.ausgabe("speise")
        self.assertEqual(a["modus"], "daten")
        self.assertEqual(a["daten"][0], {"Gericht": "Suppe", "Preis": "4,50"})
        self.assertFalse(a["veraltet"])

    def test_token_geht_nur_an_den_abruf_nie_an_die_anzeige(self):
        self.abruf.antworten = ["a,b\n1,2\n"]
        self.q.aktualisieren("speise", 100)
        self.assertEqual(self.abruf.tokens, ["geheimes-token"])
        for sicht in (self.q.ausgabe("speise"), self.q.status(), self.q.modell):
            self.assertNotIn("geheimes-token", json.dumps(sicht))

    def test_fehler_zeigt_die_letzte_erfolgreiche_darstellung(self):
        self.abruf.antworten = ["a,b\n1,2\n", OSError("nicht erreichbar")]
        self.q.aktualisieren("speise", 100)
        self.q.aktualisieren("speise", 500)
        a = self.q.ausgabe("speise")
        self.assertEqual(a["modus"], "daten")
        self.assertTrue(a["veraltet"])
        self.assertEqual(a["stand"], 100.0)
        self.assertIn("nicht erreichbar", self.q.status()["speise"]["fehler"])

    def test_zugangsentzug_zeigt_den_ersatz_statt_alter_daten(self):
        self.abruf.antworten = ["a,b\n1,2\n", D.Zugangsentzug()]
        self.q.aktualisieren("speise", 100)
        self.q.aktualisieren("speise", 500)
        a = self.q.ausgabe("speise")
        self.assertEqual(a["modus"], "ersatz")
        self.assertEqual(a["ersatz"]["text"], "Heute keine Daten")
        self.assertEqual(a["daten"], [])
        self.assertTrue(self.q.status()["speise"]["entzogen"])

    def test_nach_wiederhergestelltem_zugang_kommen_daten_zurueck(self):
        self.abruf.antworten = [D.Zugangsentzug(), "a,b\n1,2\n"]
        self.q.aktualisieren("speise", 100)
        self.q.aktualisieren("speise", 500)
        self.assertEqual(self.q.ausgabe("speise")["modus"], "daten")

    def test_ohne_je_geholte_daten_ersatz(self):
        self.assertEqual(self.q.ausgabe("speise")["modus"], "ersatz")

    def test_fehlendes_token_wird_benannt_und_nicht_abgerufen(self):
        q = D.Quellen(MODELL, self.abruf, {})
        q.aktualisieren("speise", 1)
        self.assertEqual(self.abruf.tokens, [])
        self.assertIn("LZ_M365_TOKEN", q.status()["speise"]["fehler"])

    def test_faellig_nach_intervall(self):
        self.abruf.antworten = ["a\n1\n"]
        self.assertTrue(self.q.faellig("speise", 0))
        self.q.aktualisieren("speise", 100)
        self.assertFalse(self.q.faellig("speise", 399))
        self.assertTrue(self.q.faellig("speise", 400))

    def test_json_werte(self):
        self.assertEqual(D.parse("json", '{"value":[{"a":1},{"a":2}]}'), [{"a": 1}, {"a": 2}])


class Modell(unittest.TestCase):
    def test_quelle_braucht_freigegebene_verbindung_und_https(self):
        with self.assertRaises(ValueError) as c:
            D.pruefe_modell({"quellen": {"x": {"verbindung": "weg", "typ": "csv", "url": "https://a"}}})
        self.assertIn("verbindung", str(c.exception))
        with self.assertRaises(ValueError) as c:
            D.pruefe_modell({"verbindungen": {"v": {"anbieter": "web"}},
                             "quellen": {"x": {"verbindung": "v", "typ": "csv", "url": "http://a"}}})
        self.assertIn("https", str(c.exception))

    def test_token_wird_nicht_als_klartext_angenommen(self):
        with self.assertRaises(ValueError):
            D.pruefe_modell({"verbindungen": {"v": {"anbieter": "web", "token_env": "geheim123abc"}}})


class Schnittstelle(unittest.TestCase):
    def test_api_ohne_token_in_antworten(self):
        import api_datenquellen
        from flask import Flask
        with tempfile.TemporaryDirectory() as d:
            api_datenquellen.PFAD = str(Path(d) / "d.json")
            app = Flask(__name__)
            app.register_blueprint(api_datenquellen.erzeuge_blueprint(object()))
            c = app.test_client()
            self.assertEqual(c.get("/api/daten/nix").status_code, 404)
            r = c.put("/api/daten", json={"verbindungen": {"v": {"anbieter": "web"}},
                      "quellen": {"x": {"verbindung": "v", "typ": "csv",
                                        "url": "https://127.0.0.1/x.csv"}}})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(c.get("/api/daten/x").get_json()["modus"], "ersatz")  # privates Ziel: Fehler -> Ersatz
            self.assertIn("Ziele im eigenen Netz", c.get("/api/daten/status").get_json()["x"]["fehler"])


if __name__ == "__main__":
    unittest.main()
