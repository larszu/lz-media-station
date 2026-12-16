"""Werbeplaetze: Prioritaet/Ersatz, getrennte Zaehler, keine Doppelnachweise, Fristen.

Lauf: `python3 -m unittest discover -s tests -v`
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import werbung as W  # noqa: E402

EINST = W.pruefe_einstellung({"gruppen": {"foyer": {
    "anbindungen": [{"ssp": "alpha", "prio": 5}, {"ssp": "beta", "prio": 9},
                    {"ssp": "gamma", "prio": 9, "aktiv": False}],
    "ersatz": {"name": "logo.jpg"}}}})


def n(i, art="wiedergegeben", zeit="2026-12-16T10:00:00", ssp="alpha"):
    return {"id": i, "gruppe": "foyer", "anzeige": "tv1", "ssp": ssp, "art": art, "zeit": zeit}


class Wahl(unittest.TestCase):
    def test_hoechste_prioritaet_die_verfuegbar_ist(self):
        self.assertEqual(W.waehle(EINST, "foyer", {"alpha", "beta"})["ssp"], "beta")

    def test_faellt_auf_die_naechste_zurueck(self):
        self.assertEqual(W.waehle(EINST, "foyer", {"alpha"})["ssp"], "alpha")

    def test_inaktive_anbindung_zaehlt_nicht(self):
        self.assertEqual(W.waehle(EINST, "foyer", {"gamma"})["quelle"], "ersatz")

    def test_ohne_verfuegbare_ssp_der_ersatz(self):
        self.assertEqual(W.waehle(EINST, "foyer", set()), {"quelle": "ersatz", "name": "logo.jpg"})

    def test_unbekannte_gruppe(self):
        self.assertIsNone(W.waehle(EINST, "xx", {"alpha"}))


class Zaehlung(unittest.TestCase):
    def setUp(self):
        self.nw = W.Nachweise()

    def test_drei_zaehler_bleiben_getrennt(self):
        self.nw.melde(n("1", "ausgeliefert"))
        self.nw.melde(n("2", "ausgeliefert"))
        self.nw.melde(n("3", "wiedergegeben"))
        self.nw.melde(n("4", "fehler"))
        self.assertEqual(self.nw.zaehlung("foyer"),
                         {"ausgeliefert": 2, "wiedergegeben": 1, "fehler": 1})

    def test_nachlieferung_zaehlt_nicht_doppelt(self):
        self.assertTrue(self.nw.melde(n("a")))
        self.assertFalse(self.nw.melde(n("a")))      # Offline-Nachlieferung
        self.assertEqual(self.nw.zaehlung()["wiedergegeben"], 1)

    def test_filter_nach_ssp_und_zeit(self):
        self.nw.melde(n("1", ssp="alpha", zeit="2026-12-01T00:00:00"))
        self.nw.melde(n("2", ssp="beta", zeit="2026-12-16T00:00:00"))
        self.assertEqual(self.nw.zaehlung(ssp="beta")["wiedergegeben"], 1)
        self.assertEqual(self.nw.zaehlung(von="2026-12-10T00:00:00")["wiedergegeben"], 1)

    def test_ungueltiger_nachweis(self):
        with self.assertRaises(ValueError) as c:
            self.nw.melde({**n("1"), "art": "gesehen"})
        self.assertIn("art", str(c.exception))


class Aufbewahrung(unittest.TestCase):
    def test_fristen_loeschen_getrennt(self):
        nw = W.Nachweise()
        nw.melde(n("alt", zeit="2026-01-01T00:00:00"))
        nw.melde(n("neu", zeit="2026-12-10T00:00:00"))
        nw.protokolliere("x", "alt", "2025-01-01T00:00:00")
        nw.protokolliere("x", "neu", "2026-12-01T00:00:00")
        r = nw.aufraeumen("2026-12-16T00:00:00", {"telemetrie_tage": 90, "protokoll_tage": 365})
        self.assertEqual(r, {"nachweise": 1, "protokoll": 1})
        self.assertEqual(nw.zaehlung()["wiedergegeben"], 1)
        self.assertEqual([p["text"] for p in nw.protokoll()], ["neu"])

    def test_einstellung_grenzen(self):
        with self.assertRaises(ValueError) as c:
            W.pruefe_einstellung({"aufbewahrung": {"telemetrie_tage": 0}})
        self.assertIn("telemetrie_tage", str(c.exception))
        with self.assertRaises(ValueError):
            W.pruefe_einstellung({"gruppen": {"a": {"anbindungen": [{"ssp": "x", "prio": 0}]}}})


class Schnittstelle(unittest.TestCase):
    def test_ablauf(self):
        import api_werbung
        from flask import Flask
        with tempfile.TemporaryDirectory() as d:
            api_werbung.PFAD = str(Path(d) / "w.json")
            api_werbung.DB_PFAD = str(Path(d) / "w.sqlite")
            app = Flask(__name__)
            app.register_blueprint(api_werbung.erzeuge_blueprint(object()))
            c = app.test_client()
            self.assertEqual(c.put("/api/werbung", json=EINST).status_code, 200)
            self.assertEqual(c.get("/api/werbung/waehle/foyer?verfuegbar=alpha").get_json()["ssp"], "alpha")
            self.assertTrue(c.post("/api/werbung/nachweis", json=n("x")).get_json()["neu"])
            self.assertFalse(c.post("/api/werbung/nachweis", json=n("x")).get_json()["neu"])
            self.assertEqual(c.get("/api/werbung/zaehlung").get_json()["wiedergegeben"], 1)
            self.assertEqual(len(c.get("/api/werbung/protokoll").get_json()), 1)


if __name__ == "__main__":
    unittest.main()
