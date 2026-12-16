"""Drahtlos praesentieren: PIN je Sitzung, eine Quelle, Meeting-Ende trennt.

Lauf: `python3 -m unittest discover -s tests -v`
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import teilen as T  # noqa: E402


class Sitzung(unittest.TestCase):
    def setUp(self):
        self.t = T.Teilen(zufall=lambda n: 4711)
        self.pin = self.t.starten()

    def test_pin_ist_sechsstellig(self):
        self.assertEqual(self.pin, "004711")

    def test_ohne_sitzung_nimmt_niemand_etwas_an(self):
        t = T.Teilen()
        with self.assertRaises(PermissionError):
            t.anmelden("browser", "000000", "Gast", 0)

    def test_richtige_pin_macht_die_quelle_aktiv(self):
        self.assertEqual(self.t.anmelden("airplay", self.pin, "iPhone", 1), "aktiv")
        self.assertEqual(self.t.zustand()["aktiv"]["quelle"], "airplay")

    def test_falsche_pin_wird_abgelehnt(self):
        with self.assertRaises(PermissionError):
            self.t.anmelden("browser", "123456", "Gast", 1)
        self.assertIsNone(self.t.zustand()["aktiv"])

    def test_nach_fuenf_fehlversuchen_ist_die_quelle_kurz_gesperrt(self):
        for i in range(T.FEHLVERSUCHE):
            with self.assertRaises(PermissionError):
                self.t.anmelden("browser", "000000", "G", 10)
        with self.assertRaises(PermissionError) as c:
            self.t.anmelden("browser", self.pin, "G", 20)   # richtige PIN, aber gesperrt
        self.assertIn("warten", str(c.exception))
        self.assertEqual(self.t.anmelden("browser", self.pin, "G", 10 + T.SPERRE_S + 1), "aktiv")

    def test_zweite_quelle_wartet_bis_zur_bestaetigung(self):
        self.t.anmelden("airplay", self.pin, "iPhone", 1)
        self.assertEqual(self.t.anmelden("browser", self.pin, "Laptop", 2), "wartet")
        self.assertEqual(self.t.zustand()["aktiv"]["quelle"], "airplay")
        self.t.bestaetigen(True, 3)
        self.assertEqual(self.t.zustand()["aktiv"]["quelle"], "browser")
        self.assertIsNone(self.t.zustand()["wartend"])

    def test_ablehnen_laesst_die_erste_weiterlaufen(self):
        self.t.anmelden("airplay", self.pin, "iPhone", 1)
        self.t.anmelden("browser", self.pin, "Laptop", 2)
        self.t.bestaetigen(False, 3)
        self.assertEqual(self.t.zustand()["aktiv"]["quelle"], "airplay")

    def test_meeting_ende_trennt_und_entwertet_die_pin(self):
        self.t.anmelden("airplay", self.pin, "iPhone", 1)
        self.t.beenden()
        self.assertIsNone(self.t.zustand()["aktiv"])
        with self.assertRaises(PermissionError):
            self.t.anmelden("airplay", self.pin, "iPhone", 2)

    def test_neue_sitzung_neue_pin_und_leer(self):
        t = T.Teilen()
        a = t.starten()
        t.anmelden("browser", a, "x", 1)
        t.starten()
        self.assertIsNone(t.zustand()["aktiv"])

    def test_pin_steht_nur_mit_ausdruecklichem_wunsch_im_zustand(self):
        self.assertNotIn("pin", self.t.zustand())
        self.assertEqual(self.t.zustand(mit_pin=True)["pin"], self.pin)


class Wege(unittest.TestCase):
    def test_verfuegbarkeit_ueber_die_vorhandenen_programme(self):
        v = T.verfuegbar(finde=lambda n: "/usr/bin/uxplay" if n == "uxplay" else None)
        self.assertEqual(v, {"browser": True, "airplay": True, "miracast": False})

    def test_airplay_befehl(self):
        self.assertEqual(T.airplay_befehl(" Raum 1 ")[:3], ["uxplay", "-n", "Raum 1"])
        with self.assertRaises(ValueError):
            T.airplay_befehl("")


class Schnittstelle(unittest.TestCase):
    def test_pin_nur_lokal_und_ablauf(self):
        import api_teilen
        from flask import Flask
        app = Flask(__name__)
        app.register_blueprint(api_teilen.erzeuge_blueprint(object()))
        c = app.test_client()
        lokal = {"environ_base": {"REMOTE_ADDR": "127.0.0.1"}}
        fern = {"environ_base": {"REMOTE_ADDR": "10.0.0.7"}}
        self.assertEqual(c.post("/api/teilen/start", **fern).status_code, 403)
        pin = c.post("/api/teilen/start", **lokal).get_json()["pin"]
        self.assertNotIn("pin", c.get("/api/teilen", **fern).get_json())
        self.assertEqual(c.get("/api/teilen/ruhebild", **fern).status_code, 403)
        self.assertEqual(c.post("/api/teilen/anmelden", json={"quelle": "browser", "pin": "x", "name": "G"},
                                **fern).status_code, 403)
        r = c.post("/api/teilen/anmelden", json={"quelle": "browser", "pin": pin, "name": "G"}, **fern)
        self.assertEqual(r.get_json()["ergebnis"], "aktiv")
        c.post("/api/teilen/ende", **lokal)
        self.assertIsNone(c.get("/api/teilen").get_json()["aktiv"])


if __name__ == "__main__":
    unittest.main()
