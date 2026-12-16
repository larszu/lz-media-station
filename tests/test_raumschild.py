"""Raumschild: frei/belegt, Check-in mit Verfall, spontan buchen.

2026-12-16 ist ein Mittwoch. Lauf: `python3 -m unittest discover -s tests -v`
"""
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import raumschild as R  # noqa: E402

E = dict(R.VORGABE)


def t(von, bis, titel="Budget Review", **kw):
    return {"start": f"2026-12-16T{von}:00", "ende": f"2026-12-16T{bis}:00", "titel": titel, **kw}


def um(hm):
    return datetime.fromisoformat(f"2026-12-16T{hm}:00")


class Zustand(unittest.TestCase):
    def test_ohne_termine_frei_gruen(self):
        z = R.zustand([], um("09:00"), E)
        self.assertEqual((z["zustand"], z["farbe"]), ("frei", "gruen"))

    def test_frei_nennt_die_dauer_bis_zum_naechsten_termin(self):
        z = R.zustand([t("13:00", "14:00")], um("09:00"), E)
        self.assertEqual(z["text"], "Frei für 4 Stunden")
        self.assertEqual(z["naechster"]["titel"], "Budget Review")

    def test_kurz_vor_dem_termin_orange(self):
        z = R.zustand([t("09:07", "10:00")], um("09:00"), E)
        self.assertEqual((z["zustand"], z["farbe"]), ("bald", "orange"))
        self.assertIn("beginnt in 7 Min", z["text"])

    def test_laufender_termin_ohne_checkin_wartet_orange(self):
        z = R.zustand([t("09:00", "10:00")], um("09:03"), E)
        self.assertEqual((z["zustand"], z["farbe"]), ("eincheck", "orange"))
        self.assertTrue(z["checkin_moeglich"])

    def test_eingecheckt_ist_belegt_rot(self):
        k = R.schluessel(t("09:00", "10:00"))
        z = R.zustand([t("09:00", "10:00")], um("09:03"), E, {k})
        self.assertEqual((z["zustand"], z["farbe"]), ("belegt", "rot"))
        self.assertEqual(z["text"], "Belegt, noch 57 Min")

    def test_ohne_checkin_gibt_der_raum_nach_der_frist_frei(self):
        z = R.zustand([t("09:00", "10:00")], um("09:11"), E)
        self.assertEqual(z["zustand"], "frei")

    def test_ohne_checkin_pflicht_ist_der_termin_gleich_belegt(self):
        z = R.zustand([t("09:00", "10:00")], um("09:30"), {**E, "checkin_pflicht": False})
        self.assertEqual(z["zustand"], "belegt")

    def test_ganztaegige_termine_sperren_den_raum_nicht(self):
        z = R.zustand([{"start": "2026-12-16T00:00:00", "ende": "2026-12-17T00:00:00",
                        "titel": "Feiertag", "ganztags": True}], um("09:00"), E)
        self.assertEqual(z["zustand"], "frei")


class Spontan(unittest.TestCase):
    def test_buchen_wenn_frei(self):
        self.assertTrue(R.kann_spontan_buchen([], um("09:00"), 30, E))

    def test_nicht_buchen_wenn_der_naechste_termin_hineinragt(self):
        self.assertFalse(R.kann_spontan_buchen([t("09:20", "10:00")], um("09:00"), 30, E))

    def test_spontanbuchung_braucht_keinen_checkin(self):
        s = R.spontan_termin(um("09:00"), 30)
        z = R.zustand([s], um("09:15"), E)
        self.assertEqual(z["zustand"], "belegt")


class Einstellung(unittest.TestCase):
    def test_prueft_felder_und_nennt_sie(self):
        with self.assertRaises(ValueError) as c:
            R.pruefe_einstellung({"freigabe_min": 0}, E)
        self.assertIn("freigabe_min", str(c.exception))
        with self.assertRaises(ValueError):
            R.pruefe_einstellung({"ics_url": "ftp://x"}, E)
        self.assertEqual(R.pruefe_einstellung({"raumname": "Saal 2"}, E)["raumname"], "Saal 2")


class Schnittstelle(unittest.TestCase):
    def test_checkin_und_buchen_ueber_http(self):
        import api_raumschild
        from flask import Flask
        with tempfile.TemporaryDirectory() as d:
            api_raumschild.PFAD = str(Path(d) / "r.json")
            app = Flask(__name__)
            app.register_blueprint(api_raumschild.erzeuge_blueprint(object()))
            c = app.test_client()
            self.assertEqual(c.get("/api/raumschild").get_json()["zustand"], "frei")
            self.assertEqual(c.post("/api/raumschild/checkin").status_code, 409)
            r = c.post("/api/raumschild/buchen", json={"minuten": 30})
            self.assertEqual(r.get_json()["zustand"], "belegt")
            self.assertEqual(c.post("/api/raumschild/buchen", json={"minuten": 30}).status_code, 409)
            self.assertEqual(c.put("/api/raumschild/einstellung", json={"vorlauf_min": 0}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
