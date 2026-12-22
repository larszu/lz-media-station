"""Fernsteuerbare Timer: Rechnung, Neustart, HTTP-Weg und die Anzeige."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL))

import api_timer  # noqa: E402
import main  # noqa: E402
import timer as T  # noqa: E402
import web_ui  # noqa: E402


class Uhr:
    def __init__(self, t=100.0):
        self.t = t

    def __call__(self):
        return self.t


class Rechnung(unittest.TestCase):
    def setUp(self):
        self.uhr, self.wand = Uhr(), Uhr(1_000_000.0)
        self.t = T.Timer(uhr=self.uhr, wanduhr=self.wand)

    def tue(self, aktion, **daten):
        return self.t.tue("a", aktion, daten)

    def test_schreibweise(self):
        for s, soll in ((0, "0:00"), (12, "0:12"), (300, "5:00"), (3725, "1:02:05"), (-5, "-0:05"), (-3725, "-1:02:05")):
            self.assertEqual(T.text(s), soll)

    def test_herunter_bis_ueber_die_zeit(self):
        self.assertEqual(self.tue("start", dauer_s=60)["text"], "1:00")
        self.uhr.t += 0.5
        self.assertEqual(self.t.stand("a")["text"], "1:00")
        self.uhr.t += 59
        self.assertEqual((self.t.stand("a")["text"], self.t.stand("a")["abgelaufen"]), ("0:01", False))
        self.uhr.t += 0.5
        self.assertEqual((self.t.stand("a")["text"], self.t.stand("a")["abgelaufen"]), ("0:00", True))
        self.uhr.t += 12
        self.assertEqual(self.t.stand("a")["text"], "-0:12")

    def test_pause_haelt_an_und_start_laeuft_weiter(self):
        self.tue("start", dauer_s=60)
        self.uhr.t += 10
        self.assertFalse(self.tue("umschalten")["laeuft"])
        self.uhr.t += 100
        self.assertEqual(self.t.stand("a")["text"], "0:50")
        self.tue("umschalten")
        self.tue("start")                       # zweimal starten schadet nicht
        self.uhr.t += 10
        self.assertEqual(self.t.stand("a")["text"], "0:40")
        self.tue("pause")
        self.assertEqual(self.tue("pause")["text"], "0:40")

    def test_plus_und_reset(self):
        self.tue("start", dauer_s=60)
        self.uhr.t += 30
        self.assertEqual(self.tue("plus", sekunden=60)["text"], "1:30")
        self.assertEqual(self.tue("plus", sekunden=-100)["text"], "-0:10")
        s = self.tue("reset")
        self.assertEqual((s["text"], s["laeuft"]), ("1:00", False))

    def test_stoppuhr(self):
        self.tue("start", richtung="hoch")
        self.uhr.t += 61.9
        self.assertEqual(self.t.stand("a")["text"], "1:01")
        self.assertEqual(self.tue("plus", sekunden=-300)["text"], "0:00")
        self.uhr.t += 5
        self.assertEqual(self.t.stand("a")["text"], "0:05")
        self.assertEqual(self.tue("stellen", dauer_s=60)["richtung"], "runter")

    def test_lehnt_ab_und_laesst_den_stand(self):
        self.tue("stellen", dauer_s=60)
        for aktion, daten in (("start", {"dauer_s": 0}), ("start", {"dauer_s": "10"}), ("start", {"dauer_s": True}),
                              ("start", {"dauer_s": float("nan")}), ("start", {"dauer_s": 90, "richtung": "quer"}),
                              ("stellen", {}), ("plus", {}), ("explodiere", {})):
            with self.subTest(aktion=aktion, daten=daten), self.assertRaises(ValueError):
                self.t.tue("a", aktion, daten)
        self.assertEqual(self.t.stand("a")["text"], "1:00")

    def test_neustart_auch_nach_einem_neustart_des_rechners(self):
        self.tue("start", dauer_s=600)
        self.uhr.t += 60
        datei = json.loads(json.dumps(self.t.fuer_datei(["a"])))
        self.wand.t += 30
        neu = T.Timer(datei, uhr=Uhr(3.0), wanduhr=self.wand)       # monotone Uhr faengt neu an
        self.assertEqual((neu.stand("a")["text"], neu.stand("a")["laeuft"]), ("8:30", True))
        self.assertEqual(self.t.fuer_datei([]), {})

    def test_kaputte_datei(self):
        t = T.Timer({"a": 5, "b": {"stand_s": "x", "dauer_s": 1, "richtung": "hoch"}, "c": {}})
        self.assertEqual(t.stand("a")["text"], "5:00")


class HttpWeg(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = mock.patch.object(api_timer, "PFAD", str(Path(d.name, "timer.json")))
        p.start()
        self.addCleanup(p.stop)
        self.c = self.controller()
        self.app = web_ui.create_app(self.c).test_client()

    def controller(self):
        c = main.Controller(json.loads(json.dumps(main.DEFAULT_CONFIG)))
        c.save_config = lambda: None
        c.ausloeser_faden = False
        c.config["layouts"]["zone-near"]["regionen"].append(
            {"id": "t", "typ": "widget", "widget": {"typ": "timer", "timer": "saal-1"}})
        return c

    def test_nur_timer_aus_layouts(self):
        self.assertEqual([t["id"] for t in self.app.get("/api/timer").get_json()["timer"]], ["saal-1"])
        self.assertEqual(self.app.get("/api/timer/saal-2").status_code, 404)
        self.assertEqual(self.app.post("/api/timer/saal-2/start").status_code, 404)

    def test_aktion_geht_an_die_anzeigen_und_ueberlebt_den_neustart(self):
        q = self.c.bus.abonnieren()
        r = self.app.post("/api/timer/saal-1/start", json={"dauer_s": 600})
        self.assertEqual((r.status_code, r.get_json()["text"]), (200, "10:00"))
        e = q.get_nowait()
        self.assertEqual((e["typ"], e["daten"]["typ"], e["daten"]["id"], e["daten"]["laeuft"]), ("befehl", "timer", "saal-1", True))
        neu = web_ui.create_app(self.controller()).test_client().get("/api/timer/saal-1").get_json()
        self.assertEqual((neu["dauer_s"], neu["laeuft"]), (600, True))

    def test_fehler_nennen_das_feld(self):
        r = self.app.post("/api/timer/saal-1/start", json={"dauer_s": -1})
        self.assertEqual(r.status_code, 400)
        self.assertIn("dauer_s", r.get_json()["error"])
        self.assertEqual(self.app.post("/api/timer/saal-1/start", json=[1]).status_code, 400)

    def test_kennungen_ohne_unsinn(self):
        def region(w, typ="widget"):
            return {"typ": typ, "widget": w}
        cfg = {"layouts": {"a": {"regionen": [region({"typ": "timer"}), region({"typ": "timer", "timer": "<b>"}),
                                              region({"typ": "timer", "timer": 5}), region({"typ": "uhr", "timer": "x"}),
                                              region({"typ": "timer", "timer": "y"}, "medien"), region({"typ": "timer", "timer": "b"})]},
                           "c": {"regionen": [region({"typ": "timer", "timer": "b"})]}}}
        self.assertEqual(T.kennungen(cfg), ["timer", "b"])


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class AnzeigeRechnetGleich(unittest.TestCase):
    def test_widget_und_station_zeigen_dieselbe_zahl(self):
        faelle = []
        for richtung in T.RICHTUNGEN:
            for vergangen in (0, 0.4, 59.6, 60, 60.4, 72.5, 3725.2, 7000):
                t = T.Timer({"a": {"dauer_s": 60, "richtung": richtung, "stand_s": vergangen, "seit": None}})
                faelle.append(t.stand("a"))
        js = ("const T=require(process.argv[1]).timer;"
              "console.log(JSON.stringify(JSON.parse(process.argv[2]).map(s=>{const j=T.jetzt(s,0);return [T.text(j.wert),j.abgelaufen]})))")
        r = subprocess.run(["node", "-e", js, str(WURZEL / "static/anzeige/widgets.js"), json.dumps(faelle)],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(json.loads(r.stdout), [[f["text"], f["abgelaufen"]] for f in faelle], r.stderr)


class Oberflaeche(unittest.TestCase):
    def test_die_karte_kennt_nur_aktionen_die_es_gibt(self):
        js = (WURZEL / "static/module/timer.js").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r'data-tue="([a-z]+)"', js)) - set(T.AKTIONEN), set())


if __name__ == "__main__":
    unittest.main()
