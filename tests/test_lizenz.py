"""Free/Pro nach lz-lizenz (lizenz.py, api_lizenz.py).

WAS HIER GESICHERT WIRD:

- Bis zum Shop-Start (Katalog `lizenzpflicht: false`) sperrt NICHTS.
- Mit Lizenzpflicht und ohne Lizenz: Free = ein Bildschirm, Playlist,
  Vollbild, Vorschau. Neue Layouts, Wochenprogramm, Zeitplan, Auslöser,
  Widgets, IPTV, Chromecast, Proof of Play, Verwaltung per Station Manager
  und ein zweiter Bildschirm werden abgelehnt (402) — sichtbar, mit Text.
- DIE UEBERGANGSREGEL: eine 3.x-Station mit Layouts, Programm, Zeitplan und
  zwei Bildschirmen laeuft nach dem Update weiter, auch ohne Lizenz und mit
  eingeschalteter Lizenzpflicht; nur Neuanlegen/Erweitern ist gesperrt.
- Lizenzdatei: gueltig -> Pro; kaputt, fremdes Produkt, Updates abgelaufen
  -> Free; nur Passendes wird gespeichert, und zwar ausserhalb des
  Programmordners.
- Jede Pro-Kennung des Katalogs wird im Code abgefragt; Tippfehler werfen.
- Release-Sperre: kein Testschluessel, Produktivschluessel vorhanden.
"""
import json
import math
import os
import re
import shutil
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import lizenz as L  # noqa: E402
import lizenz_hilfe as H  # noqa: E402
import main  # noqa: E402
from scripts import lizenz_schluessel as LS  # noqa: E402
from vendor import lz_lizenz as LZ  # noqa: E402
from web_ui import create_app  # noqa: E402

FIXTURE = WURZEL / "tests" / "fixtures" / "config-3x-pro.json"


def frische_config():
    return json.loads(json.dumps(main.DEFAULT_CONFIG))


def config_3x():
    """Die 3.x-Konfiguration so, wie `main.load_config` sie liest."""
    tmp = tempfile.mkdtemp()
    try:
        pfad = os.path.join(tmp, "config.json")
        shutil.copy(FIXTURE, pfad)
        alt = main.CONFIG_FILE
        main.CONFIG_FILE = pfad
        try:
            return main.load_config()
        finally:
            main.CONFIG_FILE = alt
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


class Basis(unittest.TestCase):
    pflicht = None

    def setUp(self):
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.addCleanup(LZ.setze_lizenzpflicht, L.PRODUKT, None)
        self.addCleanup(LZ.setze_lizenz, L.PRODUKT, None)
        self.tag = "2027-06-01"
        LZ.setze_lizenzpflicht(L.PRODUKT, self.pflicht)

    def lizenz(self, **k):
        k.setdefault("schluessel", H.TEST_SCHLUESSEL)
        k.setdefault("heute", lambda: self.tag)
        k.setdefault("umgebung", {})
        return L.Lizenz(ordner=self.ordner, **k)

    def station(self, cfg=None, bestehend=False, weitere=None):
        self.c = main.Controller(cfg or frische_config())
        self.c.save_config = lambda: None
        self.c.ausloeser_faden = False
        self.c.lizenz = self.lizenz()
        self.c.lizenz.laden(self.c.config, bestehende_installation=bestehend, weitere=weitere)
        self.app = create_app(self.c)
        self.k = self.app.test_client()
        return self.c

    def puls(self, kennung, seit="2027-06-01T10:00:00Z"):
        return self.k.post("/api/anzeige/puls", json={"kennung": kennung, "seit": seit}).get_json()


class KatalogStandard(Basis):
    """Lizenzpflicht aus (heute): nichts ist gesperrt, nur Etiketten."""

    def test_lizenzpflicht_ist_bis_zum_shop_start_aus(self):
        self.assertFalse(LZ.KATALOG["produkte"][L.PRODUKT]["lizenzpflicht"])
        self.assertFalse(LZ.lizenzpflicht(L.PRODUKT))

    def test_nichts_ist_gesperrt(self):
        lz = self.lizenz()
        lz.laden(frische_config(), bestehende_installation=False)
        for f in L.PRO:
            self.assertTrue(LZ.darf(L.PRODUKT, f), f)
            self.assertEqual(lz.erlaubter_umfang(f), math.inf, f)
        z = lz.zustand()
        self.assertEqual(z["gesperrt"], [])
        self.assertEqual(z["edition"], "free")
        self.assertEqual(z["hinweis"], "Alle Funktionen sind bis zum Verkaufsstart frei nutzbar.")

    def test_ohne_lizenzpflicht_geht_alles_ueber_die_api(self):
        self.station()
        a = self.k.post("/api/layouts", json={"name": "Foyer", "vorlage": "l-form"})
        self.assertEqual(a.status_code, 201, a.get_json())
        self.assertEqual(self.k.post("/api/config", json={"zeitplan": {"aktiv": True}}).status_code, 200)
        self.assertNotIn("lizenz", self.puls("a-eins"))
        self.assertNotIn("lizenz", self.puls("a-zwei"))
        a = self.k.put("/api/layouts/zone-far", headers={"X-LZ-Manager": "3.2.0"},
                       json=self.c.config["layouts"]["zone-far"])
        self.assertEqual(a.status_code, 200)

    def test_der_bestand_waechst_solange_alles_frei_ist(self):
        self.station()
        self.k.post("/api/layouts", json={"name": "Foyer", "vorlage": "l-form"})
        self.puls("a-eins")
        self.puls("a-zwei")
        bestand = json.loads(Path(self.ordner, L.BESTAND_DATEINAME).read_text())["umfang"]
        self.assertEqual(bestand["layouts"], 1)
        self.assertEqual(bestand["widgets"], 1)
        self.assertEqual(bestand["bildschirme-unbegrenzt"], 2)

    def test_identity_nennt_die_edition(self):
        self.station()
        d = self.k.get("/api/identity").get_json()
        self.assertEqual(d["lizenz"]["edition"], "free")
        self.assertFalse(d["lizenz"]["lizenzpflicht"])


class FreeMitLizenzpflicht(Basis):
    """Frische Installation, Lizenzpflicht an, keine Lizenz."""
    pflicht = True

    def setUp(self):
        super().setUp()
        self.station(bestehend=False)

    def test_free_spielt_seine_playlist_und_bearbeitet_sie(self):
        layout = json.loads(json.dumps(self.c.config["layouts"]["zone-far"]))
        layout["regionen"][0]["playlist"] = [{"typ": "image", "name": "a.jpg"}]
        a = self.k.put("/api/layouts/zone-far", json=layout)
        self.assertEqual(a.status_code, 200, a.get_json())
        a = self.k.post("/api/config", json={"far": {"images": ["b.jpg"]}, "system_name": "Kiosk"})
        self.assertEqual(a.status_code, 200, a.get_json())
        # Vorschau ist Free
        self.assertEqual(self.k.get("/api/programm/vorschau").status_code, 200)

    def test_neues_layout_ist_pro(self):
        a = self.k.post("/api/layouts", json={"name": "Foyer"})
        self.assertEqual(a.status_code, 402)
        d = a.get_json()
        self.assertEqual(d["lizenz"]["gesperrt"], "layouts")
        self.assertIn("In Pro", d["error"])
        self.assertEqual(set(self.c.config["layouts"]), {"zone-near", "zone-mid", "zone-far"},
                         "nichts uebernommen")

    def test_geteilter_bildschirm_und_widget_sind_pro(self):
        import layouts as LY
        geteilt = LY.standard_layout("Nah", "geteilt")
        self.assertEqual(self.k.put("/api/layouts/zone-near", json=geteilt).status_code, 402)
        ticker = LY.standard_layout("Nah", "ticker")
        a = self.k.put("/api/layouts/zone-near", json=ticker)
        self.assertEqual(a.status_code, 402)
        self.assertEqual(a.get_json()["lizenz"]["gesperrt"], "widgets")

    def test_wochenprogramm_zeitplan_ausloeser_iptv_chromecast_sind_pro(self):
        e = {"id": "e1", "name": "E", "layout_id": "zone-far", "zonen": [], "tage": ["mo"],
             "von": "09:00", "bis": "12:00", "prioritaet": 5, "gueltig_von": None,
             "gueltig_bis": None, "aktiv": True}
        a = self.k.put("/api/programm", json={"eintraege": [e], "ausnahmen": []})
        self.assertEqual((a.status_code, a.get_json()["lizenz"]["gesperrt"]), (402, "wochenprogramm"))
        a = self.k.post("/api/config", json={"zeitplan": {"aktiv": True}})
        self.assertEqual((a.status_code, a.get_json()["lizenz"]["gesperrt"]), (402, "zeitplan"))
        self.assertFalse(self.c.config["zeitplan"]["aktiv"], "Patch komplett verworfen")
        a = self.k.put("/api/ausloeser", json=[{"id": "w", "name": "W", "aktiv": True,
                                                "quelle": {"typ": "webhook", "token": ""},
                                                "aktion": {"typ": "zeige_layout", "layout_id": "zone-far"}}])
        self.assertEqual((a.status_code, a.get_json()["lizenz"]["gesperrt"]), (402, "ausloeser"))
        self.assertEqual(self.c.config["ausloeser"], [])
        self.assertEqual(self.k.post("/api/multicast/start", json={}).status_code, 402)
        self.assertEqual(self.k.post("/api/cast/play", json={"ip": "10.0.0.9"}).status_code, 402)
        a = self.k.post("/api/config", json={"cast": {"aktiv": True}})
        self.assertEqual((a.status_code, a.get_json()["lizenz"]["gesperrt"]), (402, "chromecast"))

    def test_nur_ein_bildschirm(self):
        self.assertNotIn("lizenz", self.puls("a-eins", "2027-06-01T10:00:00Z"))
        zweiter = self.puls("a-zwei", "2027-06-01T10:05:00Z")
        self.assertEqual(zweiter["lizenz"]["gesperrt"], "bildschirme-unbegrenzt")
        # Die Vorschau im Editor und der IPTV-Kanal zaehlen nicht als Schirm.
        a = self.k.post("/api/anzeige/puls", json={"kennung": "vorschau1", "vorschau": True}).get_json()
        self.assertNotIn("lizenz", a)
        # Der erste bleibt frei.
        self.assertNotIn("lizenz", self.puls("a-eins", "2027-06-01T10:00:00Z"))

    def test_mehrschirm_spieler_oeffnet_nur_einen(self):
        auswahl, hinweis = L.begrenze_schirme(self.c, None, schirme=[{}, {}, {}])
        self.assertEqual(auswahl, [0])
        self.assertIn("einem Bildschirm", hinweis)

    def test_proof_of_play_wird_ohne_pro_nicht_erfasst(self):
        a = self.k.post("/api/wiedergabe", json={"kennung": "a-eins", "eintraege": []}).get_json()
        self.assertEqual(a["erfasst"], False)

    def test_station_manager_darf_lesen_aber_nicht_verwalten(self):
        kopf = {"X-LZ-Manager": "3.2.0"}
        self.assertEqual(self.k.get("/api/status", headers=kopf).status_code, 200)
        self.assertEqual(self.k.get("/api/identity", headers=kopf).status_code, 200)
        a = self.k.post("/api/config", headers=kopf, json={"system_name": "X"})
        self.assertEqual((a.status_code, a.get_json()["lizenz"]["gesperrt"]), (402, "verwaltung"))
        # ohne Manager-Kopf (Verwaltung im Browser der Station) geht es
        self.assertEqual(self.k.post("/api/config", json={"system_name": "X"}).status_code, 200)

    def test_mit_testlizenz_ist_alles_offen(self):
        a = self.k.post("/api/lizenz", json={"text": H.testlizenz()})
        self.assertEqual(a.status_code, 200, a.get_json())
        self.assertEqual(a.get_json()["lizenz"]["edition"], "pro")
        self.assertEqual(self.k.post("/api/layouts", json={"name": "Foyer"}).status_code, 201)
        self.assertNotIn("lizenz", self.puls("a-zwei", "2027-06-01T10:05:00Z"))
        self.assertTrue(Path(self.ordner, L.LIZENZ_DATEINAME).is_file())
        # entfernen -> wieder Free, Vorhandenes bleibt
        self.assertEqual(self.k.delete("/api/lizenz").get_json()["lizenz"]["edition"], "free")
        self.assertIn("foyer", self.c.config["layouts"])


class Uebergangsregel(Basis):
    """Eine 3.x-Station mit Layouts, Programm, Zeitplan und zwei Bildschirmen
    bekommt das Update — und spaeter wird die Lizenzpflicht eingeschaltet."""
    pflicht = True

    def setUp(self):
        super().setUp()
        self.station(config_3x(), bestehend=True)

    def test_laeuft_ohne_lizenz_weiter(self):
        c = self.c
        # Layout der Zone, Widgets, Programm und Zeitplan wirken wie vorher.
        c.active = True
        c.zone = "near"
        montag_mittag = datetime(2027, 6, 7, 12, 0)
        self.assertEqual(c.layout_fuer_zone("near", montag_mittag), "foyer")
        self.assertEqual(c.layout_fuer_zone("far", datetime(2027, 6, 7, 19, 0)), "abend")
        szene = c.get_scene(jetzt=montag_mittag)
        self.assertEqual(szene["layout_id"], "foyer")
        self.assertEqual(len(szene["layout"]["regionen"]), 3)
        self.assertFalse(c.ist_offen(datetime(2027, 6, 6, 12, 0)), "Sonntag zu laut Zeitplan")
        self.assertTrue(c.ist_offen(montag_mittag))

    def test_zwei_bildschirme_bleiben(self):
        # In der Uebergangszeit melden sich beide Schirme ...
        self.assertNotIn("lizenz", self.puls("a-eins", "2027-06-01T10:00:00Z"))
        self.assertNotIn("lizenz", self.puls("a-zwei", "2027-06-01T10:01:00Z"))
        # ... und Wochen spaeter laufen sie immer noch; ein dritter nicht.
        self.tag = "2027-08-01"
        self.assertFalse(self.c.lizenz.in_uebergang())
        self.assertNotIn("lizenz", self.puls("a-zwei", "2027-06-01T10:01:00Z"))
        self.assertEqual(self.puls("a-drei", "2027-08-01T09:00:00Z")["lizenz"]["gesperrt"],
                         "bildschirme-unbegrenzt")

    def test_bearbeiten_geht_neuanlegen_nicht(self):
        self.tag = "2027-08-01"
        foyer = json.loads(json.dumps(self.c.config["layouts"]["foyer"]))
        foyer["name"] = "Foyer neu"
        self.assertEqual(self.k.put("/api/layouts/foyer", json=foyer).status_code, 200)
        programm = self.k.get("/api/programm").get_json()
        programm["eintraege"][0]["von"] = "17:00"
        self.assertEqual(self.k.put("/api/programm", json=programm).status_code, 200)
        self.assertEqual(self.k.post("/api/config", json={"zeitplan": self.c.config["zeitplan"]}).status_code, 200)
        # Neu anlegen / erweitern: gesperrt
        self.assertEqual(self.k.post("/api/layouts", json={"name": "Drittes"}).status_code, 402)
        mehr = json.loads(json.dumps(programm))
        mehr["eintraege"].append(dict(mehr["eintraege"][0], id="nacht", name="Nacht"))
        self.assertEqual(self.k.put("/api/programm", json=mehr).status_code, 402)
        # Loeschen geht, und der Platz kann wieder belegt werden (Bestand)
        self.assertEqual(self.k.delete("/api/layouts/abend").status_code in (200, 409), True)

    def test_verwaltung_zeigt_den_hinweis(self):
        z = self.k.get("/api/lizenz").get_json()
        self.assertEqual(z["edition"], "free")
        for f in ("layouts", "widgets", "wochenprogramm", "zeitplan"):
            self.assertIn(f, z["bestand_weiter"])
        self.assertIsNone(z["hinweis"])

    def test_bestand_ueberlebt_den_neustart(self):
        self.tag = "2027-08-01"
        lz = self.lizenz()
        lz.laden(frische_config(), bestehende_installation=True)
        self.assertEqual(lz.erlaubter_umfang("layouts"), 2)
        self.assertEqual(lz.erlaubter_umfang("wochenprogramm"), 2)


class Lizenzdatei(Basis):
    def test_keine_datei_ist_free(self):
        lz = self.lizenz()
        self.assertIsNone(lz.laden(frische_config()))
        self.assertEqual(lz.zustand()["edition"], "free")

    def test_gueltige_lizenz_wird_gespeichert_und_beim_start_gelesen(self):
        e = self.lizenz().einspielen(H.testlizenz())
        self.assertTrue(e["gueltig"])
        lz = self.lizenz()
        self.assertEqual(lz.laden(frische_config())["grund"], "ok")
        self.assertEqual(lz.zustand()["edition"], "pro")

    def test_falsche_dateien_bleiben_free_und_werden_nicht_gespeichert(self):
        lz = self.lizenz()
        for text, grund in (("kaputt", "format"),
                            (H.testlizenz(produkt="lz-scopes"), "produkt")):
            e = lz.einspielen(text)
            self.assertEqual((e["gueltig"], e["grund"]), (False, grund))
            self.assertFalse(Path(self.ordner, L.LIZENZ_DATEINAME).exists())
        self.assertEqual(lz.zustand()["edition"], "free")

    def test_produktivschluessel_kennt_die_testlizenz_nicht(self):
        lz = L.Lizenz(ordner=self.ordner, umgebung={})
        self.assertEqual(lz.einspielen(H.testlizenz())["grund"], "schluessel-unbekannt")

    def test_updates_abgelaufen(self):
        lz = self.lizenz(release_datum="2027-03-01")
        e = lz.einspielen(H.testlizenz(updates_bis="2027-01-31", ausgestellt="2026-02-01"))
        self.assertEqual(e["grund"], "updates-abgelaufen")
        self.assertEqual(lz.zustand()["edition"], "free")
        self.assertIn("2027-01-31", LZ.meldung(e, "de"))

    def test_aeltere_lizenz_ersetzt_keine_neuere(self):
        lz = self.lizenz(release_datum="2027-03-01")
        neu = H.testlizenz(updates_bis="2098-12-01")
        lz.einspielen(neu)
        datei = Path(self.ordner, L.LIZENZ_DATEINAME)
        for bis in ("2027-01-31", "2097-12-01"):  # abgelaufen; noch gueltig, aber kuerzer
            e = lz.einspielen(H.testlizenz(updates_bis=bis, ausgestellt="2026-02-01"))
            self.assertEqual(lz.zustand()["updates_bis"], "2098-12-01", bis)
            self.assertTrue(e["behalten"])
            self.assertEqual(lz.zustand()["edition"], "pro")
            self.assertEqual(datei.read_text(encoding="utf-8").strip(), neu.strip())
        # Auch nach dem Neustart, bevor irgendwer `laden()` gerufen hat.
        neustart = self.lizenz(release_datum="2027-03-01")
        self.assertTrue(neustart.einspielen(H.testlizenz(updates_bis="2097-12-01"))["behalten"])
        self.assertEqual(neustart.zustand()["edition"], "pro")
        # Die Verlaengerung ersetzt weiterhin, eine unlesbare Datei steht nicht im Weg.
        laenger = H.testlizenz(updates_bis="2099-12-01")
        self.assertNotIn("behalten", lz.einspielen(laenger))
        self.assertEqual(datei.read_text(encoding="utf-8").strip(), laenger.strip())
        datei.write_text("kaputt", encoding="utf-8")
        self.assertTrue(lz.einspielen(neu)["gueltig"])
        self.assertEqual(datei.read_text(encoding="utf-8").strip(), neu.strip())

    def test_aeltere_lizenz_ueber_die_api_mit_hinweis(self):
        self.station()
        self.k.post("/api/lizenz", json={"text": H.testlizenz(updates_bis="2098-12-01")})
        a = self.k.post("/api/lizenz", json={"text": H.testlizenz(updates_bis="2097-12-01")})
        self.assertEqual(a.status_code, 200, a.get_json())
        self.assertRegex(a.get_json()["meldung"], "älter.*2098-12-01")
        self.assertRegex(a.get_json()["meldung_en"], "older.*2098-12-01")
        self.assertEqual(a.get_json()["lizenz"]["updates_bis"], "2098-12-01")

    def test_upload_als_datei(self):
        import io
        self.station()
        a = self.k.post("/api/lizenz", data={"datei": (io.BytesIO(H.testlizenz().encode()), "pro.lzlizenz")},
                        content_type="multipart/form-data")
        self.assertEqual(a.status_code, 200, a.get_json())
        self.assertIn("Pro ist aktiv", a.get_json()["meldung"])
        self.assertIn("Pro is active", a.get_json()["meldung_en"])
        a = self.k.post("/api/lizenz", json={"text": "unsinn"})
        self.assertEqual(a.status_code, 422)

    def test_ort_liegt_ausserhalb_des_programmordners(self):
        linux = L.lizenz_ordner(umgebung={}, plattform="linux")
        self.assertTrue(linux.endswith(os.path.join(".config", "lz-media-station")))
        self.assertFalse(linux.startswith(str(WURZEL)))
        win = L.lizenz_ordner(umgebung={"APPDATA": r"C:\Users\x\AppData\Roaming"}, plattform="win32")
        self.assertIn("LZ Media Station", win)
        self.assertEqual(L.lizenz_ordner(umgebung={"LZ_LIZENZ_ORDNER": "/srv/l"}), "/srv/l")

    def test_umgebungsvariable_schaltet_die_lizenzpflicht(self):
        L.Lizenz(umgebung={"LZ_LIZENZPFLICHT": "1"})
        self.assertTrue(LZ.lizenzpflicht(L.PRODUKT))
        L.Lizenz(umgebung={"LZ_LIZENZPFLICHT": "0"})
        self.assertFalse(LZ.lizenzpflicht(L.PRODUKT))

    def test_kaputter_bestand_startet_wie_beim_ersten_mal(self):
        Path(self.ordner, L.BESTAND_DATEINAME).write_text("{kaputt")
        lz = self.lizenz()
        lz.laden(config_3x(), bestehende_installation=True)
        self.assertEqual(lz.bestand["umfang"]["layouts"], 2)


class Kennungen(unittest.TestCase):
    def test_tippfehler_werfen(self):
        with self.assertRaises(KeyError):
            L.Lizenz().erlaubter_umfang("layoutz")

    def test_jede_pro_kennung_wird_im_code_abgefragt(self):
        """Eine Kennung zaehlt nur, wenn sie in einer echten Abfrage steht:
        darf_nutzen/pruefe_nutzung/erlaubter_umfang/erfasse/Gesperrt in der
        Station, `gesperrt(…)` im Manager, oder als Umfang der Konfiguration."""
        code = ""
        for pfad in list(WURZEL.glob("*.py")) + [WURZEL / "station-manager" / "lizenz.js"]:
            if pfad.name != "lizenz.py":
                code += pfad.read_text(encoding="utf-8")
        umfang = re.search(r"def umfang_aus_config.*?\n\n\nclass", (WURZEL / "lizenz.py").read_text(), re.S).group(0)
        fehlt = []
        for f in L.PRO:
            q = re.escape(f)
            abfrage = re.search(r"(darf_nutzen|pruefe_nutzung|erlaubter_umfang|Gesperrt|sperrtext)\(\"%s\"" % q, code) \
                or re.search(r"erfasse\(\{\"%s\"" % q, code) \
                or re.search(r"gesperrt\(\w+, '%s'\)" % q, code) \
                or re.search(r"\"%s\": " % q, umfang)
            if not abfrage:
                fehlt.append(f)
        self.assertEqual(fehlt, [], "Pro-Kennungen ohne Abfrage im Code")

    def test_free_kennungen_sind_bewusst_nie_gesperrt(self):
        self.assertEqual(set(L.NIE_GESPERRT), {"ein-bildschirm", "playlist", "vollbild", "vorschau"})
        for f in L.NIE_GESPERRT:
            self.assertTrue(LZ.darf(L.PRODUKT, f))

    def test_katalog_wie_von_lars_entschieden(self):
        self.assertEqual(set(L.PRO), {"bildschirme-unbegrenzt", "wochenprogramm", "zeitplan", "verwaltung",
                                      "layouts", "widgets", "ausloeser", "proof-of-play", "gruppen",
                                      "iptv", "chromecast"})
        self.assertEqual(set(L.NAMEN), set(L.PRO))


class ReleaseSperre(unittest.TestCase):
    def test_eingebaut_ist_nur_der_produktivschluessel(self):
        self.assertEqual(LS.pruefe_schluessel(), [])
        self.assertNotIn("test-1", L.OEFFENTLICHE_SCHLUESSEL)

    def test_testschluessel_oder_leer_sperrt(self):
        self.assertTrue(LS.pruefe_schluessel(H.TEST_SCHLUESSEL))
        self.assertTrue(LS.pruefe_schluessel({}))
        self.assertTrue(LS.pruefe_schluessel({"x": "kurz"}))

    def test_release_datum(self):
        self.assertRegex(L.lies_release_datum() or "", r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual(LS.pruefe_release("v3.2.0", "2026-12-17", "3.2.0", "2026-12-18"), [])
        self.assertTrue(LS.pruefe_release("v3.2.0", "2026-12-17", "3.1.0", "2026-12-18"))
        self.assertTrue(LS.pruefe_release("v3.2.0", "2026-10-01", "3.2.0", "2026-12-18"))
        self.assertTrue(LS.pruefe_release("v3.2.0", "2026-12-20", "3.2.0", "2026-12-18"))


if __name__ == "__main__":
    unittest.main()


class GeschuetzterVerkaufsbuild(Basis):
    """The staged protected profile may not be unlocked by an env flag or a new restore."""

    def setUp(self):
        super().setUp()
        from unittest.mock import patch
        self.profil = patch.object(L, 'VERKAUFSBUILD', True)
        self.profil.start()
        self.addCleanup(self.profil.stop)

    def test_paid_ignoriert_runtime_override_und_restore_import(self):
        l = self.lizenz(umgebung={'LZ_LIZENZPFLICHT':'0'})
        l.laden(frische_config(), bestehende_installation=False)
        self.assertTrue(l.zustand()['lizenzpflicht'])
        self.assertTrue(l.zustand()['verkaufsbuild'])
        self.station(bestehend=False)
        vorher=json.dumps(self.c.config, sort_keys=True)
        self.assertEqual(self.k.post('/api/restore', json=config_3x()).status_code,402)
        self.assertEqual(json.dumps(self.c.config, sort_keys=True),vorher)
        self.assertEqual(self.k.post('/api/config',json={'system_name':'Free'}).status_code,200)
        self.assertEqual(self.k.post('/api/layouts',json={'name':'Neu'}).status_code,402)
        self.assertEqual(self.k.get('/api/identity').get_json()['lizenz']['verkaufsbuild'],True)
        self.assertEqual(self.k.post('/api/lizenz',json={'text':H.testlizenz()}).status_code,200)
        if os.name == 'posix':
            self.assertEqual(Path(self.ordner,L.LIZENZ_DATEINAME).stat().st_mode & 0o777,0o600)
        self.assertEqual(self.k.post('/api/restore',json=config_3x()).status_code,200)

    def test_paid_bestand_nicht_aus_roher_config_oder_kaputter_datei(self):
        for roh in ('{bad', '[]'):
            Path(self.ordner,L.BESTAND_DATEINAME).write_text(roh)
            l=self.lizenz(); l.laden(config_3x(),bestehende_installation=True,weitere={'bildschirme-unbegrenzt':5})
            self.assertFalse(l.in_uebergang()); self.assertFalse(l.bestand['umfang'])
            self.assertEqual(l.erlaubter_umfang('bildschirme-unbegrenzt'),1)
            self.assertEqual(l.erlaubter_umfang('layouts'),0)

    def test_paid_alter_bestand_bleibt_abgesichert_und_alte_lizenz_laeuft(self):
        from unittest.mock import patch
        with patch.object(L,'VERKAUFSBUILD',False):
            alt=self.lizenz(umgebung={'LZ_LIZENZPFLICHT':'0'}); alt.laden(config_3x(),bestehende_installation=True,weitere={'bildschirme-unbegrenzt':2})
        l=self.lizenz(release_datum='2027-01-01');l.laden(config_3x());self.assertEqual(l.erlaubter_umfang('layouts'),2);self.assertEqual(l.erlaubter_umfang('bildschirme-unbegrenzt'),2)
        self.assertFalse(l.in_uebergang())
        self.assertTrue(l.einspielen(H.testlizenz())['gueltig']); self.tag='2100-01-01'
        self.assertTrue(self.lizenz(release_datum='2027-01-01').laden()['gueltig'])
        self.assertFalse(self.lizenz(release_datum='2100-01-01').laden()['gueltig'])
        self.assertTrue(self.lizenz(release_datum='2027-01-01').laden()['gueltig'])

    def test_paid_update_keine_oeffentliche_abfrage(self):
        self.station()
        self.app.config['UPDATE_HOLE']=lambda: (_ for _ in ()).throw(AssertionError('kein GitHub-Zugriff'))
        r=self.k.post('/api/update/pruefen').get_json();self.assertEqual(r['stand'],'fehler');self.assertNotIn('seite',r);self.assertNotIn('befehl',r)
