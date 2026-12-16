"""Redaktionsbereiche: Rechte erben nach unten, nie seitwaerts; Freigabe Vier-Augen.

Lauf: `python3 -m unittest discover -s tests -v`
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import redaktion as R  # noqa: E402

MODELL = R.pruefe_modell({
    "bereiche": {"zentrale": {"name": "Zentrale"},
                 "nord": {"name": "Standort Nord", "eltern": "zentrale"},
                 "sued": {"name": "Standort Sued", "eltern": "zentrale"},
                 "nord-foyer": {"name": "Foyer", "eltern": "nord"}},
    "gruppen": {"redaktion-nord": [{"bereich": "nord", "rechte": ["entwurf", "freigabe", "ausspielung"]}],
                "redaktion-sued": [{"bereich": "sued", "rechte": ["entwurf"]}],
                "marke": [{"bereich": "zentrale", "rechte": ["freigabe"]}]}})


class Rechte(unittest.TestCase):
    def test_recht_gilt_im_eigenen_und_in_unterbereichen(self):
        self.assertTrue(R.darf(MODELL, ["redaktion-nord"], "nord", "freigabe"))
        self.assertTrue(R.darf(MODELL, ["redaktion-nord"], "nord-foyer", "freigabe"))

    def test_zwei_unabhaengige_standorte_keine_unberechtigte_freigabe(self):
        # Nord darf in Sued weder freigeben noch entwerfen.
        self.assertFalse(R.darf(MODELL, ["redaktion-nord"], "sued", "freigabe"))
        self.assertFalse(R.darf(MODELL, ["redaktion-nord"], "sued", "entwurf"))
        # Sued darf entwerfen, aber nicht freigeben.
        self.assertTrue(R.darf(MODELL, ["redaktion-sued"], "sued", "entwurf"))
        self.assertFalse(R.darf(MODELL, ["redaktion-sued"], "sued", "freigabe"))

    def test_untergeordnete_gruppe_hat_nichts_im_eltern_bereich(self):
        self.assertFalse(R.darf(MODELL, ["redaktion-nord"], "zentrale", "entwurf"))

    def test_zentrale_freigabe_erreicht_alle_standorte(self):
        self.assertTrue(R.darf(MODELL, ["marke"], "sued", "freigabe"))
        self.assertFalse(R.darf(MODELL, ["marke"], "sued", "entwurf"))

    def test_ohne_gruppe_nichts(self):
        self.assertFalse(R.darf(MODELL, [], "nord", "entwurf"))
        self.assertFalse(R.darf(MODELL, ["unbekannt"], "nord", "entwurf"))


class Modell(unittest.TestCase):
    def test_kreis_und_fehlende_eltern_werden_abgelehnt(self):
        with self.assertRaises(ValueError):
            R.pruefe_modell({"bereiche": {"a": {"eltern": "b"}, "b": {"eltern": "a"}}})
        with self.assertRaises(ValueError) as c:
            R.pruefe_modell({"bereiche": {"a": {"eltern": "x"}}})
        self.assertIn("eltern", str(c.exception))

    def test_gruppe_mit_unbekanntem_recht(self):
        with self.assertRaises(ValueError) as c:
            R.pruefe_modell({"bereiche": {"a": {}},
                             "gruppen": {"g": [{"bereich": "a", "rechte": ["alles"]}]}})
        self.assertIn("rechte", str(c.exception))


class Freigabe(unittest.TestCase):
    def test_nur_freigegebenes_wird_verteilt(self):
        v = R.Vorlagen()
        nr = v.entwurf("marke", "zentrale", "{farbe:rot}", "anna")
        self.assertIsNone(v.verteilbar("marke"))
        v.freigeben("marke", nr, "ben")
        self.assertEqual(v.verteilbar("marke")["inhalt"], "{farbe:rot}")
        v.entwurf("marke", "zentrale", "{farbe:blau}", "anna")   # neuer Entwurf
        self.assertEqual(v.verteilbar("marke")["inhalt"], "{farbe:rot}")

    def test_vier_augen(self):
        v = R.Vorlagen()
        nr = v.entwurf("m", "nord", "x", "anna")
        with self.assertRaises(PermissionError):
            v.freigeben("m", nr, "anna")

    def test_vorlage_gehoert_einem_bereich(self):
        v = R.Vorlagen()
        v.entwurf("m", "nord", "x", "anna")
        with self.assertRaises(ValueError):
            v.entwurf("m", "sued", "y", "anna")


class Schnittstelle(unittest.TestCase):
    def test_header_nur_mit_vertrauen_und_standortgrenze(self):
        import api_redaktion
        from flask import Flask
        with tempfile.TemporaryDirectory() as d:
            api_redaktion.PFAD = str(Path(d) / "r.json")
            app = Flask(__name__)
            app.register_blueprint(api_redaktion.erzeuge_blueprint(object()))
            c = app.test_client()
            lokal = {"environ_base": {"REMOTE_ADDR": "127.0.0.1"}}
            fern = {"environ_base": {"REMOTE_ADDR": "10.0.0.5"}}
            self.assertEqual(c.put("/api/redaktion", json={**MODELL, "vertraue_proxy": True}, **fern).status_code, 403)
            self.assertEqual(c.put("/api/redaktion", json={**MODELL, "vertraue_proxy": True}, **lokal).status_code, 200)

            def kopf(person, gruppen):
                return {"X-Remote-User": person, "X-Remote-Groups": gruppen}
            r = c.post("/api/redaktion/vorlagen/marke", json={"bereich": "sued", "inhalt": "x"},
                       headers=kopf("sven", "redaktion-sued"), **fern)
            self.assertEqual(r.status_code, 200)
            # Nord darf Sued nicht freigeben
            r = c.post("/api/redaktion/vorlagen/marke/freigabe", json={"nr": 1},
                       headers=kopf("nina", "redaktion-nord"), **fern)
            self.assertEqual(r.status_code, 403)
            # Sued selbst auch nicht (kein Freigaberecht)
            r = c.post("/api/redaktion/vorlagen/marke/freigabe", json={"nr": 1},
                       headers=kopf("sven", "redaktion-sued"), **fern)
            self.assertEqual(r.status_code, 403)
            self.assertEqual(c.get("/api/redaktion/vorlagen/marke/verteilen", **lokal).status_code, 404)
            r = c.post("/api/redaktion/vorlagen/marke/freigabe", json={"nr": 1},
                       headers=kopf("mara", "marke"), **fern)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(c.get("/api/redaktion/vorlagen/marke/verteilen", **lokal).status_code, 200)
            # ohne Vertrauen werden Koepfe ignoriert
            c.put("/api/redaktion", json={**MODELL, "vertraue_proxy": False}, **lokal)
            r = c.post("/api/redaktion/vorlagen/x", json={"bereich": "sued", "inhalt": "x"},
                       headers=kopf("sven", "redaktion-sued"), **fern)
            self.assertEqual(r.status_code, 403)


if __name__ == "__main__":
    unittest.main()
