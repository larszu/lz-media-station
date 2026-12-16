"""Dynamische Playlists: Tags, Unterlisten, Zyklen, Ersatz, letzte gueltige Liste.

Lauf: `python3 -m unittest discover -s tests -v`
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import dynliste as D  # noqa: E402

MEDIEN = [
    {"name": "a.mp4", "typ": "video", "tags": ["foyer"]},
    {"name": "b.jpg", "typ": "image", "tags": ["foyer", "aktion"], "rotation": 90,
     "zuschnitt": {"x": 0, "y": 0, "w": 50, "h": 100}},
    {"name": "c.jpg", "typ": "image", "tags": ["aktion"], "von": "2026-12-20"},
    {"name": "d.jpg", "typ": "image", "tags": ["foyer"], "bis": "2026-12-01"},
    {"name": "seite", "typ": "web", "tags": ["foyer"], "vorladen": True},
]


def namen(l):
    return [e["name"] for e in l]


class Aufloesen(unittest.TestCase):
    def test_tag_waehlt_gueltige_medien_alphabetisch(self):
        listen = D.pruefe_listen({"x": {"bausteine": [{"tag": "foyer"}]}})
        self.assertEqual(namen(D.aufloesen(listen, "x", MEDIEN, "2026-12-16")),
                         ["a.mp4", "b.jpg", "seite"])  # d abgelaufen

    def test_gueltigkeit_beginnt_am_tag(self):
        listen = D.pruefe_listen({"x": {"bausteine": [{"tag": "aktion"}]}})
        self.assertEqual(namen(D.aufloesen(listen, "x", MEDIEN, "2026-12-16")), ["b.jpg"])
        self.assertEqual(namen(D.aufloesen(listen, "x", MEDIEN, "2026-12-20")), ["b.jpg", "c.jpg"])

    def test_unterliste_mit_gewicht(self):
        listen = D.pruefe_listen({
            "haupt": {"bausteine": [{"liste": "aktion", "gewicht": 2}, {"medium": "a.mp4"}]},
            "aktion": {"bausteine": [{"tag": "aktion"}]}})
        self.assertEqual(namen(D.aufloesen(listen, "haupt", MEDIEN, "2026-12-16")),
                         ["b.jpg", "b.jpg", "a.mp4"])

    def test_zuschnitt_rotation_und_vorladen_je_eintrag(self):
        listen = D.pruefe_listen({"x": {"bausteine": [{"tag": "foyer"}]}})
        e = {x["name"]: x for x in D.aufloesen(listen, "x", MEDIEN, "2026-12-16")}
        self.assertEqual(e["b.jpg"]["rotation"], 90)
        self.assertEqual(e["b.jpg"]["zuschnitt"]["w"], 50)
        self.assertTrue(e["seite"]["vorladen"])

    def test_leere_auswahl_spielt_den_ersatz(self):
        listen = D.pruefe_listen({"x": {"bausteine": [{"tag": "nix"}],
                                        "ersatz": {"name": "logo.jpg"}}})
        self.assertEqual(namen(D.aufloesen(listen, "x", MEDIEN, "2026-12-16")), ["logo.jpg"])

    def test_vorschau_je_display_filtert(self):
        listen = D.pruefe_listen({"x": {"bausteine": [{"tag": "foyer"}], "anzeigen": ["foyer-tv"]}})
        self.assertEqual(D.aufloesen(listen, "x", MEDIEN, "2026-12-16", "kasse"), [])
        self.assertTrue(D.aufloesen(listen, "x", MEDIEN, "2026-12-16", "foyer-tv"))


class Pruefung(unittest.TestCase):
    def test_zyklus_wird_abgelehnt_und_benannt(self):
        with self.assertRaises(ValueError) as c:
            D.pruefe_listen({"a": {"bausteine": [{"liste": "b"}]},
                             "b": {"bausteine": [{"liste": "a"}]}})
        self.assertIn("zyklisch", str(c.exception))

    def test_selbstverweis_wird_abgelehnt(self):
        with self.assertRaises(ValueError):
            D.pruefe_listen({"a": {"bausteine": [{"liste": "a"}]}})

    def test_verweis_ins_leere_wird_abgelehnt(self):
        with self.assertRaises(ValueError) as c:
            D.pruefe_listen({"a": {"bausteine": [{"liste": "weg"}]}})
        self.assertIn("weg", str(c.exception))

    def test_felder_werden_genannt(self):
        for roh, feld in (({"a": {"bausteine": [{"tag": "x y"}]}}, "tag"),
                          ({"a": {"bausteine": [{"liste": "a", "gewicht": 99}]}}, "gewicht"),
                          ({"a": {"bausteine": [{"tag": "x", "medium": "y"}]}}, "genau eins"),
                          ({"A!": {}}, "Kennung")):
            with self.assertRaises(ValueError) as c:
                D.pruefe_listen(roh)
            self.assertIn(feld, str(c.exception))

    def test_aufloesen_haelt_auch_bei_zyklus_an(self):
        roh = {"a": {"name": "a", "bausteine": [{"liste": "b"}, {"medium": "a.mp4"}]},
               "b": {"name": "b", "bausteine": [{"liste": "a"}]}}
        self.assertEqual(namen(D.aufloesen(roh, "a", MEDIEN, "2026-12-16")), ["a.mp4"])


class LetzteGueltige(unittest.TestCase):
    def test_bei_lesefehler_bleibt_die_letzte_liste(self):
        listen = D.pruefe_listen({"x": {"bausteine": [{"tag": "foyer"}]}})
        a = D.Aufloeser()
        e, alt = a.hole(lambda: listen, "x", lambda: MEDIEN, "2026-12-16")
        self.assertFalse(alt)

        def kaputt():
            raise OSError("Netz weg")
        e2, alt2 = a.hole(lambda: listen, "x", kaputt, "2026-12-16")
        self.assertTrue(alt2)
        self.assertEqual(e2, e)

    def test_ohne_vorherige_liste_leer(self):
        def kaputt():
            raise OSError("weg")
        e, alt = D.Aufloeser().hole(kaputt, "x", kaputt, "2026-12-16")
        self.assertEqual((e, alt), ([], True))


class Schnittstelle(unittest.TestCase):
    def test_listen_setzen_und_vorschau(self):
        import tempfile
        import api_dynliste
        from flask import Flask
        with tempfile.TemporaryDirectory() as d:
            api_dynliste.PFAD = str(Path(d) / "d.json")
            app = Flask(__name__)
            app.register_blueprint(api_dynliste.erzeuge_blueprint(object()))
            c = app.test_client()
            self.assertEqual(c.put("/api/dynliste", json={"a": {"bausteine": [{"liste": "a"}]}}).status_code, 400)
            self.assertEqual(c.put("/api/dynliste", json={"a": {"bausteine": [{"tag": "x"}],
                             "ersatz": {"name": "logo.jpg"}}}).status_code, 200)
            self.assertEqual(c.put("/api/dynliste/medien", json={"m.jpg": {"rotation": 45}}).status_code, 400)
            r = c.get("/api/dynliste/a/vorschau?anzeige=foyer").get_json()
            self.assertEqual([e["name"] for e in r["eintraege"]], ["logo.jpg"])
            self.assertEqual(c.get("/api/dynliste/zz/vorschau").status_code, 404)


if __name__ == "__main__":
    unittest.main()
