"""OGraf-Grafiken: Manifeste, Schritte, HTTP-Weg, die mitgelieferte Bauchbinde.

Ob eine Grafik im Browser wirklich erscheint, sieht dieser Test nicht; er haelt
fest, welche Aufrufe die Station verschickt und dass nur Dateien aus dem Ordner
der Grafik herausgehen."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL))

import api_ograf  # noqa: E402
import main  # noqa: E402
import ograf as O  # noqa: E402
import web_ui  # noqa: E402

GUT = {"$schema": "https://ograf.ebu.io/v1/specification/json-schemas/graphics/schema.json",
       "id": "tafel", "name": "Tafel", "main": "g.mjs", "supportsRealTime": True, "supportsNonRealTime": False}


def lege_an(wurzel, ordner="tafel", datei="t.ograf.json", modul=True, **abweichung):
    d = Path(wurzel, ordner)
    d.mkdir(exist_ok=True)
    (d / datei).write_text(json.dumps({k: v for k, v in dict(GUT, **abweichung).items() if v is not None}), encoding="utf-8")
    if modul:
        (d / "g.mjs").write_text("export default class extends HTMLElement {}", encoding="utf-8")


class Manifeste(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = d.name

    def test_gute_grafik(self):
        lege_an(self.d, customActions=[{"id": "blink", "name": "Blinken", "schema": None}, "Unsinn"])
        gut, schlecht = O.grafiken(self.d)
        self.assertEqual(schlecht, [])
        g = gut["tafel"]
        self.assertEqual((g["main"], g["schritte"], [a["id"] for a in g["aktionen"]]), ("/grafiken/tafel/g.mjs", 1, ["blink"]))

    def test_unbrauchbares_wird_mit_grund_genannt(self):
        Path(self.d, "geheim.js").write_text("x")
        for wert, stueck in (({"id": None}, "id"), ({"id": "a/b"}, "id"), ({"main": "../geheim.js"}, "main"),
                             ({"main": "fehlt.mjs"}, "main"), ({"$schema": "https://example.org"}, "$schema"),
                             ({"supportsRealTime": False}, "supportsRealTime"), ({"stepCount": -2}, "stepCount"),
                             ({"stepCount": True}, "stepCount"), ({"customActions": 5}, "customActions"),
                             # Sonst reisst eine kaputte Grafik /api/ograf fuer alle um.
                             ({"schema": {"default": "x"}}, "schema"), ({"schema": {"properties": {"a": None}}}, "schema"),
                             ({"schema": [1]}, "schema")):
            with self.subTest(wert=wert):
                lege_an(self.d, **wert)
                gut, schlecht = O.grafiken(self.d)
                self.assertEqual(gut, {})
                self.assertTrue(schlecht[0]["grund"].startswith(stueck), schlecht)
        Path(self.d, "tafel/t.ograf.json").write_text("{kaputt")
        self.assertIn("nicht lesbar", O.grafiken(self.d)[1][0]["grund"])

    def test_doppelte_kennung_und_fehlender_ordner(self):
        lege_an(self.d, "a")
        lege_an(self.d, "b")
        gut, schlecht = O.grafiken(self.d)
        self.assertEqual((gut["tafel"]["main"], schlecht[0]["datei"]), ("/grafiken/a/g.mjs", "b/t.ograf.json"))
        self.assertEqual(O.grafiken(str(Path(self.d, "gibtsnicht"))), ({}, []))

    def test_vorgaben(self):
        schema = {"properties": {"name": {"type": "string", "default": "A"}, "an": {"type": "boolean", "default": False},
                                 "ort": {"type": "object", "properties": {"plz": {"default": 1}}}, "ohne": {"type": "string"}}}
        self.assertEqual(O.vorgaben(schema), {"name": "A", "an": False, "ort": {"plz": 1}})
        self.assertIsNone(O.vorgaben(None))


class Schritte(unittest.TestCase):
    def grafik(self, schritte=1):
        return {"id": "g", "schritte": schritte, "schema": {"properties": {"name": {"default": "A"}}}, "aktionen": [{"id": "blink"}]}

    def spiele(self, g, st, *aktionen, sofort=False):
        ziele = []
        for a in aktionen:
            ziele += [x["params"].get("goto", x["methode"]) for x in st.tue(g, sofort, *(a if isinstance(a, tuple) else (a,)))]
        return ziele, st.stand(g, sofort)["an"]

    def test_ein_schritt_zweites_play_blendet_aus(self):
        # Tabelle „target step" der Spezifikation: aktuell 0 von 1, delta 1 -> Ende.
        st = O.Steuerung()
        self.assertEqual(self.spiele(self.grafik(), st, "play"), ([0], True))
        self.assertEqual(self.spiele(self.grafik(), st, "play"), ([1], False))
        self.assertEqual(self.spiele(self.grafik(), st, "play"), ([0], True))
        self.assertEqual(self.spiele(self.grafik(), st, ("play", {"schritt": 0})), ([0], True))

    def test_mehrere_schritte(self):
        self.assertEqual(self.spiele(self.grafik(3), O.Steuerung(), "play", "play", "play"), ([0, 1, 2], True))
        self.assertEqual(self.spiele(self.grafik(3), O.Steuerung(), "play", "play", "play", "play"), ([0, 1, 2, 3], False))
        self.assertEqual(self.spiele(self.grafik(3), O.Steuerung(), "play", "stop", "play"), ([0, "stopAction", 0], True))

    def test_ohne_schritte_und_offene_anzahl(self):
        self.assertEqual(self.spiele(self.grafik(0), O.Steuerung(), "play", "play"), ([0, 0], False))
        self.assertEqual(self.spiele(self.grafik(-1), O.Steuerung(), *["play"] * 5), ([0, 1, 2, 3, 4], True))

    def test_sofort_gezeigtes_steht_schon_auf_schritt_null(self):
        self.assertEqual(self.spiele(self.grafik(3), O.Steuerung(), "play", sofort=True), ([1], True))
        self.assertEqual(O.Steuerung().stand(self.grafik(), True)["an"], True)
        self.assertEqual(self.spiele(self.grafik(), O.Steuerung(), ("update", {"daten": {}}), sofort=True)[1], True)

    def test_daten_erst_setzen_dann_zeigen(self):
        st, g = O.Steuerung(), self.grafik()
        aufrufe = st.tue(g, False, "play", {"daten": {"name": "B"}})
        self.assertEqual([a["methode"] for a in aufrufe], ["updateAction", "playAction"])
        st.tue(g, False, "update", {"daten": {"zusatz": [1]}})
        s = st.stand(g, False)
        self.assertEqual((s["daten"], s["nr"]), ({"name": "B", "zusatz": [1]}, 2))
        self.assertEqual([a["methode"] for a in s["abgleich"]], ["updateAction", "playAction"])
        self.assertTrue(all(a["params"]["skipAnimation"] for a in s["abgleich"]))
        neu = O.Steuerung(json.loads(json.dumps(st.fuer_datei(["g"]))))
        self.assertEqual(neu.stand(g, False), s)

    def test_lehnt_ab_und_laesst_den_stand(self):
        st, g = O.Steuerung(), self.grafik()
        for aktion, eingabe in (("play", {"schritt": -1}), ("play", {"schritt": "1"}), ("play", {"schritt": True}),
                                ("update", {}), ("update", {"daten": [1]}), ("update", {"daten": {"x": "y" * 70000}}),
                                ("aktion", {"id": "fremd"}), ("aktion", {}), ("loesche", {})):
            with self.subTest(aktion=aktion), self.assertRaises(ValueError):
                st.tue(g, False, aktion, eingabe)
        self.assertEqual(st.stand(g, False)["nr"], 0)

    def test_eigene_aktion_aendert_den_stand_nicht(self):
        st = O.Steuerung()
        self.assertEqual(st.tue(self.grafik(), False, "aktion", {"id": "blink", "inhalt": 5}),
                         [{"methode": "customAction", "params": {"id": "blink", "payload": 5}}])
        self.assertEqual(st.stand(self.grafik(), False)["nr"], 0)

    def test_kaputte_datei(self):
        self.assertEqual(O.Steuerung({"g": 1, "h": {"daten": 3}}).stand(self.grafik(), False)["nr"], 0)


class HttpWeg(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        for ziel, wert in ((api_ograf, ("PFAD", str(Path(d.name, "ograf.json")))),):
            p = mock.patch.object(ziel, *wert)
            p.start()
            self.addCleanup(p.stop)
        self.c = main.Controller(json.loads(json.dumps(main.DEFAULT_CONFIG)))
        self.c.save_config = lambda: None
        self.c.ausloeser_faden = False
        self.app = web_ui.create_app(self.c).test_client()

    def ins_layout(self):
        self.c.config["layouts"]["zone-near"]["regionen"].append(
            {"id": "g", "typ": "widget", "widget": {"typ": "ograf", "grafik": "bauchbinde", "sofort": False}})

    def test_steuern_nur_was_im_layout_steht(self):
        self.assertEqual(self.app.post("/api/ograf/bauchbinde/play").status_code, 404)
        self.ins_layout()
        q = self.c.bus.abonnieren()
        r = self.app.post("/api/ograf/bauchbinde/play", json={"daten": {"name": "Erika Muster"}})
        self.assertEqual((r.status_code, r.get_json()["an"], r.get_json()["daten"]["name"]), (200, True, "Erika Muster"))
        e = q.get_nowait()["daten"]
        self.assertEqual((e["typ"], e["id"], e["nr"], len(e["aufrufe"])), ("ograf", "bauchbinde", 1, 2))
        self.assertEqual(self.app.post("/api/ograf/bauchbinde/play", json={"schritt": -1}).status_code, 400)
        self.assertEqual(self.app.post("/api/ograf/bauchbinde/play", json=[1]).status_code, 400)
        self.assertEqual(self.app.get("/api/ograf/fehlt").status_code, 404)

    def test_felder_in_der_reihenfolge_des_gestalters(self):
        g = next(g for g in json.loads(self.app.get("/api/ograf").data)["grafiken"] if g["id"] == "bauchbinde")
        self.assertEqual(list(g["schema"]["properties"]), ["name", "funktion"])
        self.assertFalse(g["im_layout"])

    def test_dateien_nur_aus_dem_ordner(self):
        r = self.app.get("/grafiken/bauchbinde/bauchbinde.mjs")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.headers["Content-Type"].startswith("text/javascript"))
        self.assertEqual(r.headers["Access-Control-Allow-Origin"], "*")
        r.close()
        for pfad in ("/grafiken/bauchbinde/../../main.py", "/grafiken/bauchbinde/..%2F..%2Fmain.py",
                     "/grafiken/../main.py", "/grafiken/%2E%2E/main.py", "/grafiken/gibtsnicht/x.js"):
            r = self.app.get(pfad)
            self.assertEqual(r.status_code, 404, pfad)
            r.close()


class Mitgeliefert(unittest.TestCase):
    def test_alles_unter_grafiken_ist_brauchbar(self):
        gut, schlecht = O.grafiken()
        self.assertIn("bauchbinde", gut)
        self.assertEqual(schlecht, [])

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_die_vorlage_hat_alle_pflichtmethoden(self):
        js = ("globalThis.HTMLElement=class{};const m=await import(process.argv[1]);"
              "console.log(JSON.stringify(Object.getOwnPropertyNames(m.default.prototype)))")
        r = subprocess.run(["node", "--input-type=module", "-e", js, (WURZEL / "grafiken/bauchbinde/bauchbinde.mjs").as_uri()],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual({"load", "dispose", "playAction", "stopAction", "updateAction", "customAction"} - set(json.loads(r.stdout)), set())

    def test_der_rahmen_hat_keine_eigene_herkunft(self):
        js = (WURZEL / "static/anzeige/widgets.js").read_text(encoding="utf-8")
        block = js.split("WIDGETS.ograf = {", 1)[1].split("\n    WIDGETS.", 1)[0]
        self.assertIn("setAttribute('sandbox', 'allow-scripts')", block)


if __name__ == "__main__":
    unittest.main()
