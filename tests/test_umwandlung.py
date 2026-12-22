"""Video-Umwandlung (umwandlung.py, api_umwandlung.py; #32).

Die Warteschlange laeuft gegen ein winziges, mit ffmpeg erzeugtes Video —
nicht gegen eine Attrappe. Fehlt ffmpeg, wird dieser Teil uebersprungen; der
reine Teil laeuft immer.
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WURZEL)

import main  # noqa: E402
import medien_check  # noqa: E402
import umwandlung as U  # noqa: E402
import web_ui  # noqa: E402


class Rein(unittest.TestCase):
    def test_bildrate_wird_genau_halbiert(self):
        self.assertEqual(U.zielrate("50/1"), "50/2")
        self.assertEqual(U.zielrate("60000/1001"), "60000/2002")
        self.assertEqual(U.zielrate("120/1"), "30")
        for lassen in ("25/1", "30000/1001", "0/0", None):
            self.assertIsNone(U.zielrate(lassen))

    def test_fortschritt(self):
        self.assertEqual(U.fortschritt("out_time_us=5000000\n", 10), 50)
        self.assertEqual(U.fortschritt("out_time_us=99000000", 10), 99)
        for nichts in ("frame=3", "out_time_us=N/A", "progress=end", ""):
            self.assertIsNone(U.fortschritt(nichts, 10))
        self.assertIsNone(U.fortschritt("out_time_us=5", None))

    def test_namen(self):
        self.assertEqual(U.freier_name("film.mov", set()), "film-1080p.mp4")
        self.assertEqual(U.freier_name("film.mov", {"film-1080p.mp4"}), "film-1080p-2.mp4")
        self.assertEqual(U.endname("film.mp4", {"film.mp4"}), "film.mp4")
        self.assertEqual(U.endname("film.mov", {"film.mov"}), "film.mp4")
        self.assertEqual(U.endname("film.mov", {"film.mov", "film.mp4"}), "film-2.mp4")

    def test_ersetze_name_trifft_werte_und_schluessel_und_sonst_nichts(self):
        d = {"layouts": {"a": {"playlist": [{"name": "f.mov"}, {"name": "f.mov.bak"}]}},
             "untertitel": {"f.mov": {"de": "f.vtt"}}, "liste": ["f.mov", 3, None]}
        self.assertTrue(U.ersetze_name(d, "f.mov", "f.mp4"))
        self.assertEqual(d, {"layouts": {"a": {"playlist": [{"name": "f.mp4"}, {"name": "f.mov.bak"}]}},
                             "untertitel": {"f.mp4": {"de": "f.vtt"}}, "liste": ["f.mp4", 3, None]})
        self.assertFalse(U.ersetze_name(d, "f.mov", "x"))


@unittest.skipUnless(U.verfuegbar(), "ffmpeg fehlt")
class Echt(unittest.TestCase):
    def setUp(self):
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        alt = web_ui.MEDIA_DIRS["videos"]
        web_ui.MEDIA_DIRS["videos"] = self.ordner
        self.addCleanup(web_ui.MEDIA_DIRS.__setitem__, "videos", alt)
        self.c = main.Controller(json.loads(json.dumps(main.DEFAULT_CONFIG)))
        self.c.save_config = lambda: None
        # Eigener Ordner wie im Betrieb: sonst zaehlt `dateien` die gerade
        # geschriebene Zustandsdatei mit.
        zustand = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, zustand, True)
        self.c.umwandlung_pfad = os.path.join(zustand, "umwandlung.json")
        self.app = web_ui.create_app(self.c).test_client()

    def video(self, name="film.mov", dauer="1", groesse="2560x1440"):
        pfad = os.path.join(self.ordner, name)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size={groesse}:rate=60:duration={dauer}",
                        "-f", "lavfi", "-i", f"sine=duration={dauer}", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", pfad], check=True)
        return pfad

    def warte(self, bedingung, frist=60):
        ende = time.monotonic() + frist
        while time.monotonic() < ende:
            d = self.app.get("/api/umwandlung").get_json()
            if bedingung(d["auftraege"]):
                return d["auftraege"]
            time.sleep(0.05)
        self.fail(f"Frist abgelaufen: {d}")

    def dateien(self):
        return sorted(os.listdir(self.ordner))

    def test_wandelt_und_ersetzt_ueberall(self):
        self.video()
        self.c.config["untertitel"] = {"film.mov": {"de": "film.vtt"}}
        self.assertEqual(self.app.post("/api/umwandlung/film.mov").status_code, 200)
        a = self.warte(lambda x: x and x[0]["stand"] in ("fertig", "fehler"))[0]
        self.assertEqual(a["stand"], "fertig", a)
        self.assertEqual(self.dateien(), ["film-1080p.mp4", "film.mov"])   # Original bleibt
        self.assertEqual(medien_check.pruefe_datei(os.path.join(self.ordner, a["neu"])), (True, []))
        d = self.app.post("/api/umwandlung/film.mov/uebernehmen").get_json()
        self.assertEqual((d["name"], d["auftraege"]), ("film.mp4", []))
        self.assertEqual(self.dateien(), ["film.mp4"])
        self.assertEqual(list(self.c.config["untertitel"]), ["film.mp4"])

    def fertig(self, name):
        self.app.post(f"/api/umwandlung/{name}")
        a = self.warte(lambda x: x and x[0]["stand"] in ("fertig", "fehler"))[0]
        self.assertEqual(a["stand"], "fertig", a)
        return a["neu"]

    def test_hochkant_behaelt_seine_pixel(self):
        for quelle, ziel in (("1080x1920", (1080, 1920)), ("2160x3840", (1080, 1920)), ("1440x1440", (1080, 1080))):
            self.video("h.mp4", "0.2", quelle)
            pfad = os.path.join(self.ordner, self.fertig("h.mp4"))
            aus = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                  "stream=width,height", "-of", "json", pfad], stdout=subprocess.PIPE, check=True).stdout
            s = json.loads(aus)["streams"][0]
            self.assertEqual((s["width"], s["height"]), ziel, quelle)
            self.app.delete("/api/umwandlung/h.mp4")

    def test_ein_schon_benutztes_ergebnis_bleibt_beim_uebernehmen_sichtbar(self):
        for name in ("film.mov", "a.mp4"):
            self.video(name, "0.2")
            self.assertEqual(self.app.post("/api/config", json={"near": {"videos": [self.fertig(name)]}}).status_code, 200)
            neu = self.app.post(f"/api/umwandlung/{name}/uebernehmen").get_json()["name"]
            self.assertEqual(self.c.config["near"]["videos"], [neu])
            self.assertIn(neu, self.dateien())

    def test_verwerfen_und_neu_hochladen_fuehren_zum_original_zurueck(self):
        pfad = self.video("a.mp4", "0.2")
        inhalt = Path(pfad).read_bytes()
        for weg in (lambda: self.app.delete("/api/umwandlung/a.mp4"),
                    lambda: self.app.post("/api/upload/videos", data={"file": (io.BytesIO(inhalt), "a.mp4")})):
            self.app.post("/api/config", json={"near": {"videos": [self.fertig("a.mp4")]}})
            self.assertEqual(weg().status_code, 200)
            self.assertEqual((self.c.config["near"]["videos"], self.dateien()), (["a.mp4"], ["a.mp4"]))

    def test_mp4_behaelt_den_namen_und_verwerfen_laesst_das_original(self):
        pfad = self.video("a.mp4")
        vorher = Path(pfad).read_bytes()
        self.app.post("/api/umwandlung/a.mp4")
        self.warte(lambda x: x[0]["stand"] == "fertig")
        self.assertEqual(self.app.delete("/api/umwandlung/a.mp4").status_code, 200)
        self.assertEqual(self.dateien(), ["a.mp4"])
        self.assertEqual(Path(pfad).read_bytes(), vorher)
        self.app.post("/api/umwandlung/a.mp4")
        self.warte(lambda x: x[0]["stand"] == "fertig")
        self.assertEqual(self.app.post("/api/umwandlung/a.mp4/uebernehmen").get_json()["name"], "a.mp4")
        self.assertEqual(self.dateien(), ["a.mp4"])
        self.assertNotEqual(Path(pfad).read_bytes(), vorher)

    def test_abbrechen_raeumt_auf_und_die_naechste_laeuft_weiter(self):
        self.video("lang.mp4", "30", "1920x1080")
        self.video("kurz.mp4")
        self.app.post("/api/umwandlung/lang.mp4")
        self.app.post("/api/umwandlung/kurz.mp4")
        x = self.warte(lambda x: x[0]["stand"] == "laeuft")
        self.assertEqual([a["stand"] for a in x], ["laeuft", "wartet"])
        self.app.delete("/api/umwandlung/lang.mp4")
        x = self.warte(lambda x: x[0]["stand"] == "fertig")
        self.assertEqual(len(x), 1)
        self.assertEqual(self.dateien(), ["kurz-1080p.mp4", "kurz.mp4", "lang.mp4"])

    def test_kaputte_datei_ist_ein_fehler_mit_text(self):
        with open(os.path.join(self.ordner, "kaputt.mp4"), "wb") as f:
            f.write(b"kein Video")
        self.app.post("/api/umwandlung/kaputt.mp4")
        a = self.warte(lambda x: x[0]["stand"] == "fehler")[0]
        self.assertTrue(a["fehler"])
        self.assertEqual(self.dateien(), ["kaputt.mp4"])

    def test_geaendertes_original_wird_nicht_ersetzt(self):
        pfad = self.video("a.mp4")
        self.app.post("/api/umwandlung/a.mp4")
        self.warte(lambda x: x[0]["stand"] == "fertig")
        with open(pfad, "ab") as f:
            f.write(b"neu")
        self.assertEqual(self.app.post("/api/umwandlung/a.mp4/uebernehmen").status_code, 409)

    def test_fertiges_ueberlebt_den_neustart_reste_nicht(self):
        self.video("a.mp4")
        self.app.post("/api/umwandlung/a.mp4")
        self.warte(lambda x: x[0]["stand"] == "fertig")
        open(os.path.join(self.ordner, "b-1080p.mp4.teil"), "w").close()
        neu = web_ui.create_app(self.c).test_client()
        self.assertEqual([a["stand"] for a in neu.get("/api/umwandlung").get_json()["auftraege"]], ["fertig"])
        self.assertEqual(self.dateien(), ["a-1080p.mp4", "a.mp4"])
        self.assertEqual(neu.post("/api/umwandlung/a.mp4/uebernehmen").status_code, 200)

    def test_automatisch_nur_wenn_eingeschaltet_und_noetig(self):
        quelle = self.video("quelle.mp4")
        gut = self.video("gut.mp4", groesse="640x360")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", gut, "-r", "25", gut + ".mp4"], check=True)

        def lade(pfad, name):
            with open(pfad, "rb") as f:
                return self.app.post("/api/upload/videos", data={"file": (io.BytesIO(f.read()), name)}).get_json()
        self.assertTrue(lade(quelle, "eins.mp4")["hinweise"])
        self.assertEqual(self.app.get("/api/umwandlung").get_json()["auftraege"], [])   # Vorgabe: aus
        self.assertEqual(self.app.put("/api/umwandlung", json={"automatisch": "ja"}).status_code, 400)
        self.assertTrue(self.app.put("/api/umwandlung", json={"automatisch": True}).get_json()["automatisch"])
        lade(gut + ".mp4", "passt.mp4")
        lade(quelle, "zwei.mp4")
        self.assertEqual([a["name"] for a in self.app.get("/api/umwandlung").get_json()["auftraege"]], ["zwei.mp4"])
        self.warte(lambda x: x[0]["stand"] == "fertig")

    def test_unbekannte_datei_und_pfad_nach_draussen(self):
        self.assertEqual(self.app.post("/api/umwandlung/gibtsnicht.mp4").status_code, 400)
        self.assertIn(self.app.post("/api/umwandlung/..%2Fmain.py").status_code, (400, 404))
        self.assertEqual(self.app.delete("/api/umwandlung/x.mp4").status_code, 404)


if __name__ == "__main__":
    unittest.main()
