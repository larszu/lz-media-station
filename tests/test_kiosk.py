"""Touch-Kiosk: Wechsel aus dem Programm, Zuruecksetzen, nichts vom Vorgaenger.

Lauf: `python3 -m unittest discover -s tests -v`
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import kiosk as K  # noqa: E402

EINST = {"inaktiv_s": 30, "ziele": {
    "Eingang": {"typ": "wegweiser", "ziel": "/wegweiser"},
    "Film": {"typ": "bibliothek", "ziel": "mediathek"}}}


class Sitzung(unittest.TestCase):
    def setUp(self):
        self.k = K.Kiosk(K.pruefe_einstellung(EINST))

    def test_beitrag_mit_ziel_startet_den_kiosk(self):
        self.assertEqual(self.k.beruehrt("Eingang", 0)["typ"], "wegweiser")
        z = self.k.zustand()
        self.assertEqual((z["modus"], z["seite"]), ("kiosk", "/wegweiser"))

    def test_beitrag_ohne_ziel_aendert_nichts(self):
        self.assertIsNone(self.k.beruehrt("Unbekannt", 0))
        self.assertEqual(self.k.zustand()["modus"], "programm")

    def test_nach_inaktivitaet_zurueck_ins_programm(self):
        self.k.beruehrt("Film", 0)
        self.assertFalse(self.k.tick(29))
        self.assertTrue(self.k.tick(30))
        self.assertEqual(self.k.zustand()["modus"], "programm")

    def test_eingabe_haelt_die_sitzung_wach(self):
        self.k.beruehrt("Film", 0)
        self.k.eingabe(25, "suche", "Bahnhof")
        self.assertFalse(self.k.tick(50))
        self.assertTrue(self.k.tick(55))

    def test_zwei_besucher_der_zweite_sieht_nichts_vom_ersten(self):
        self.k.beruehrt("Film", 0)
        self.k.navigiere("/mediathek/kino", 1)
        self.k.eingabe(2, "suche", "geheim")
        self.k.tick(100)                      # Besucher 1 geht
        self.k.beruehrt("Film", 200)          # Besucher 2
        z = self.k.zustand()
        self.assertEqual(z["daten"], {})
        self.assertEqual(z["pfad"], [])
        self.assertEqual(z["seite"], "mediathek")
        self.assertNotIn("geheim", str(z))
        self.assertEqual(z["besucher"], 2)

    def test_neuer_besucher_ohne_zwischenzeitliches_zuruecksetzen_beginnt_leer(self):
        self.k.beruehrt("Film", 0)
        self.k.eingabe(1, "name", "Anna")
        self.k.beruehrt("Eingang", 5)
        self.assertEqual(self.k.zustand()["daten"], {})

    def test_zurueck_navigiert_im_pfad(self):
        self.k.beruehrt("Film", 0)
        self.k.navigiere("/a", 1)
        self.k.navigiere("/b", 2)
        self.assertTrue(self.k.zurueck(3))
        self.assertEqual(self.k.zustand()["seite"], "/a")

    def test_ohne_sitzung_ignoriert_eingaben(self):
        self.assertFalse(self.k.eingabe(0, "x", "y"))
        self.assertFalse(self.k.navigiere("/a", 0))

    def test_eingabe_grenzen(self):
        self.k.beruehrt("Film", 0)
        with self.assertRaises(ValueError):
            self.k.eingabe(1, "k", "x" * 501)
        for i in range(K.MAX_DATEN):
            self.k.eingabe(1, f"k{i}", i)
        with self.assertRaises(ValueError):
            self.k.eingabe(1, "zuviel", 1)


class Einstellung(unittest.TestCase):
    def test_felder_werden_genannt(self):
        for roh, feld in (({"inaktiv_s": 1}, "inaktiv_s"),
                          ({"ziele": {"a": {"typ": "x"}}}, "typ"),
                          ({"ziele": {"a": {"typ": "web", "ziel": "ftp://x"}}}, "http")):
            with self.assertRaises(ValueError) as c:
                K.pruefe_einstellung(roh)
            self.assertIn(feld, str(c.exception))


class Schnittstelle(unittest.TestCase):
    def test_ablauf_ueber_http_offline(self):
        import api_kiosk
        from flask import Flask
        with tempfile.TemporaryDirectory() as d:
            api_kiosk.PFAD = str(Path(d) / "k.json")
            app = Flask(__name__)
            app.register_blueprint(api_kiosk.erzeuge_blueprint(object()))
            c = app.test_client()
            self.assertEqual(c.put("/api/kiosk/einstellung", json=EINST).status_code, 200)
            self.assertEqual(c.post("/api/kiosk/beruehrt", json={"beitrag": "Nix"}).status_code, 404)
            self.assertEqual(c.post("/api/kiosk/beruehrt", json={"beitrag": "Film"}).get_json()["modus"], "kiosk")
            c.post("/api/kiosk/eingabe", json={"schluessel": "s", "wert": "x"})
            self.assertEqual(c.post("/api/kiosk/ende").get_json()["daten"], {})
            self.assertEqual(c.post("/api/kiosk/eingabe", json={}).status_code, 409)


if __name__ == "__main__":
    unittest.main()
