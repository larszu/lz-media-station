"""Inhalts-Modus (Display 2): letzte Quelle gewinnt, Ruhebild, HDCP-Hinweis.

Lauf: `python3 -m unittest discover -s tests -v`
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import inhalt as I  # noqa: E402
import zustand  # noqa: E402


class Entscheidung(unittest.TestCase):
    def setUp(self):
        self.i = I.Inhalt()

    def test_ohne_signal_ist_ruhebild_mit_raumname_und_hinweis(self):
        a = self.i.ansicht("09:15")
        self.assertEqual(a["modus"], "ruhe")
        self.assertEqual(a["raumname"], "Konferenzraum")
        self.assertIn("USB-C", a["hinweis"])
        self.assertEqual(a["uhr"], "09:15")

    def test_signal_schaltet_um_und_verlust_zeigt_ruhebild(self):
        self.i.signal("hdmi", True, 1)
        self.assertEqual(self.i.ansicht()["quelle"], "hdmi")
        self.i.signal("hdmi", False, 2)
        self.assertEqual(self.i.ansicht()["modus"], "ruhe")

    def test_letzte_quelle_gewinnt(self):
        self.i.signal("a", True, 1)
        self.i.signal("b", True, 5)
        self.assertEqual(self.i.ansicht()["quelle"], "b")
        self.i.signal("b", False, 6)
        self.assertEqual(self.i.ansicht()["quelle"], "a")

    def test_dauermeldung_verschiebt_die_reihenfolge_nicht(self):
        self.i.signal("a", True, 1)
        self.i.signal("b", True, 5)
        self.i.signal("a", True, 9)  # nur wiederholt, nicht neu eingesteckt
        self.assertEqual(self.i.ansicht()["quelle"], "b")

    def test_wahl_haelt_bis_die_quelle_weg_ist(self):
        self.i.signal("a", True, 1)
        self.i.signal("b", True, 5)
        self.i.waehlen("a")
        self.assertEqual(self.i.ansicht()["quelle"], "a")
        self.i.signal("a", False, 6)
        self.assertEqual(self.i.ansicht()["quelle"], "b")

    def test_unbekannte_wahl_wird_abgelehnt(self):
        with self.assertRaises(ValueError):
            self.i.waehlen("nix")

    def test_geschuetzte_quelle_zeigt_hinweis_statt_schwarzbild(self):
        self.i.signal("laptop", True, 1, name="Laptop", geschuetzt=True)
        a = self.i.ansicht()
        self.assertEqual(a["modus"], "geschuetzt")
        self.assertIn("HDCP", a["hinweis"])

    def test_einstellung_prueft_felder(self):
        with self.assertRaises(ValueError) as c:
            self.i.einstellen({"raumname": ""})
        self.assertIn("raumname", str(c.exception))
        self.assertEqual(self.i.einstellen({"raumname": " Saal 1 "})["raumname"], "Saal 1")

    def test_leere_quellen_kennung_wird_abgelehnt(self):
        with self.assertRaises(ValueError):
            self.i.signal("", True, 1)


class Speicher(unittest.TestCase):
    def test_kaputte_datei_ergibt_die_vorgabe(self):
        with tempfile.TemporaryDirectory() as d:
            p = str(Path(d) / "x.json")
            Path(p).write_text("{kaputt", encoding="utf-8")
            self.assertEqual(zustand.lade(p, {"a": 1}), {"a": 1})
            self.assertTrue(zustand.speichere(p, {"a": 2}))
            self.assertEqual(zustand.lade(p, {"a": 1, "b": 3}), {"a": 2, "b": 3})


class Schnittstelle(unittest.TestCase):
    def test_umschalten_ueber_http(self):
        import api_inhalt
        from flask import Flask
        with tempfile.TemporaryDirectory() as d:
            api_inhalt.PFAD = str(Path(d) / "inhalt.json")
            app = Flask(__name__)
            app.register_blueprint(api_inhalt.erzeuge_blueprint(object()))
            c = app.test_client()
            self.assertEqual(c.get("/api/inhalt").get_json()["modus"], "ruhe")
            c.post("/api/inhalt/signal", json={"quelle": "hdmi", "an": True})
            self.assertEqual(c.get("/api/inhalt").get_json()["quelle"], "hdmi")
            self.assertEqual(c.post("/api/inhalt/signal", json={"an": True}).status_code, 400)
            self.assertIn(b"getUserMedia", c.get("/api/inhalt/anzeige").data)


if __name__ == "__main__":
    unittest.main()
