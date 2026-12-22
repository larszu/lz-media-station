"""Die Chromecast-Diagnose — gegen einen nachgespielten Chromecast.

Der TLS-Weg laeuft gegen einen echten Server auf 127.0.0.1 mit selbst
gebautem Zertifikat (wie am Geraet), die Urteile rein aus Werten."""
import json
import os
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cast_diagnose as D  # noqa: E402
import chromecast as C  # noqa: E402
import main  # noqa: E402
import web_ui  # noqa: E402
from tests.test_i18n import norm, uebersetze, uebersetzt, web_woerterbuch  # noqa: E402


def video(codec="h264", b=1920, h=1080, rate=30.0, ton="aac"):
    return [{"art": "video", "codec": codec, "breite": b, "hoehe": h, "rate": rate},
            {"art": "audio", "codec": ton, "breite": 0, "hoehe": 0, "rate": None}]


def stufen(schritte):
    return [s["stufe"] for s in schritte]


RUHE = {"appId": "E8C28D3C", "displayName": "Backdrop", "isIdleScreen": True, "transportId": "ruhe"}
SPIELER = {"appId": C.STANDARD_EMPFAENGER, "displayName": "Default Media Receiver",
           "transportId": "web-1", "sessionId": "s1", "namespaces": [{"name": C.NS_MEDIEN}]}


class Datei(unittest.TestCase):
    def test_was_jeder_chromecast_kann(self):
        self.assertEqual(stufen(D.beurteile_datei("a.mp4", video())), ["ok"])
        self.assertEqual(stufen(D.beurteile_datei("a.mp4", video(rate=30000 / 1001))), ["ok"])
        self.assertEqual(stufen(D.beurteile_datei("a.mp4", video(b=1280, h=720, rate=60))), ["ok"])
        self.assertEqual(stufen(D.beurteile_datei("a.jpg", None)), ["ok"])

    def test_1080p60_schafft_der_ultra_aber_nicht_jeder(self):
        self.assertEqual(stufen(D.beurteile_datei("a.mp4", video(rate=60))), ["warnung"])
        self.assertEqual(stufen(D.beurteile_datei("a.mp4", video(rate=60), "Chromecast Ultra")), ["ok"])

    def test_hevc(self):
        self.assertEqual(stufen(D.beurteile_datei("a.mp4", video("hevc", 3840, 2160, 60))), ["warnung"])
        self.assertEqual(stufen(D.beurteile_datei("a.mp4", video("hevc", 3840, 2160, 60), "Chromecast Ultra")), ["ok"])

    def test_fremder_codec_behaelter_und_ton(self):
        self.assertEqual(stufen(D.beurteile_datei("a.mov", video("prores", ton="dts"))), ["warnung", "fehler", "fehler"])
        self.assertEqual(stufen(D.beurteile_datei("a.mp4", video(ton="ac3"))), ["ok", "warnung"])
        self.assertEqual(stufen(D.beurteile_datei("a.mp4", video()[1:])), ["fehler"])

    def test_ohne_ffprobe_keine_entwarnung(self):
        self.assertEqual(stufen(D.beurteile_datei("a.mp4", None)), ["hinweis"])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg fehlt")
    def test_echte_datei(self):
        with tempfile.TemporaryDirectory() as d:
            pfad = os.path.join(d, "a.mp4")
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x240:r=25:d=0.4",
                            "-f", "lavfi", "-i", "sine=d=0.4", "-c:v", "mpeg4", "-c:a", "aac", pfad], check=True)
            spuren = D.lies_spuren(pfad)
            self.assertEqual([(s["art"], s["codec"]) for s in spuren], [("video", "mpeg4"), ("audio", "aac")])
            self.assertEqual((spuren[0]["breite"], spuren[0]["hoehe"], spuren[0]["rate"]), (320, 240, 25.0))
            self.assertEqual(stufen(D.beurteile_datei("a.mp4", spuren)), ["fehler"])
            open(pfad, "w").close()
            self.assertIsNone(D.lies_spuren(pfad))


class Status(unittest.TestCase):
    def test_ruheschirm_ist_keine_app(self):
        self.assertEqual(D.beurteile_status({"applications": [RUHE]})[0]["text"], "Es läuft gerade keine App")

    def test_ton_und_eingang(self):
        s = D.beurteile_status({"applications": [SPIELER], "volume": {"level": 1, "muted": True}, "isActiveInput": False})
        self.assertEqual(stufen(s), ["hinweis", "warnung", "warnung"])
        s = D.beurteile_status({"applications": [SPIELER], "volume": {"level": 0.5, "muted": False}, "isActiveInput": True})
        self.assertEqual(stufen(s), ["hinweis"])

    def test_wiedergabe(self):
        self.assertEqual(stufen(D.beurteile_wiedergabe([{"playerState": "IDLE", "idleReason": "ERROR"}])), ["fehler"])
        self.assertEqual(stufen(D.beurteile_wiedergabe([{"playerState": "PLAYING"}])), ["ok"])
        self.assertEqual(stufen(D.beurteile_wiedergabe([])), ["hinweis"])
        self.assertEqual(stufen(D.beurteile_wiedergabe(None)), ["hinweis"])

    def test_abruf(self):
        jetzt = time.time()
        self.assertEqual(D.beurteile_abruf(None), [])
        self.assertEqual(D.beurteile_abruf({"datei": "a.mp4", "geschickt": jetzt, "geholt": None}), [])
        self.assertEqual(stufen(D.beurteile_abruf({"datei": "a.mp4", "geschickt": jetzt - 60, "geholt": None})), ["fehler"])
        self.assertEqual(stufen(D.beurteile_abruf({"datei": "a.mp4", "geschickt": jetzt - 60, "geholt": jetzt})), ["ok"])


class Station(unittest.TestCase):
    def test_loopback_und_fremdes_netz(self):
        self.assertEqual(stufen(D.pruefe_station("127.0.0.1", 5000)), ["fehler"])
        with mock.patch.object(D.socket, "create_connection"):
            self.assertEqual(stufen(D.pruefe_station("192.0.2.5", 5000, "192.0.2.9")), ["ok"])
            self.assertEqual(stufen(D.pruefe_station("192.0.2.5", 5000, "198.51.100.9")), ["ok", "warnung"])
            self.assertEqual(stufen(D.pruefe_station("192.0.2.5", 5000, "wohnzimmer.local")), ["ok"])
        with mock.patch.object(D.socket, "create_connection", side_effect=OSError):
            self.assertEqual(stufen(D.pruefe_station("192.0.2.5", 5000)), ["fehler"])


class Geraet(threading.Thread):
    """Ein Chromecast auf 127.0.0.1: TLS, Rahmen, Antwort je Kanal."""

    def __init__(self, empfaenger, medien=None):
        super().__init__(daemon=True)
        self.empfaenger, self.medien, self.gesehen = empfaenger, medien, []
        self.d = tempfile.TemporaryDirectory()
        pem = os.path.join(self.d.name, "z.pem")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=test",
                        "-keyout", pem, "-out", pem + ".crt"], check=True, capture_output=True)
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.ctx.load_cert_chain(pem + ".crt", pem)
        self.horch = socket.create_server(("127.0.0.1", 0))
        self.port = self.horch.getsockname()[1]
        self.start()

    def run(self):
        with self.ctx.wrap_socket(self.horch.accept()[0], server_side=True) as s:
            while True:
                try:
                    kopf = s.recv(4)
                    if len(kopf) < 4:
                        return
                    ns, roh = C.dekodiere(s.recv(struct.unpack(">I", kopf)[0]))
                except OSError:
                    return
                typ = json.loads(roh)["type"]
                self.gesehen.append(typ)
                if typ == "GET_STATUS":
                    antwort = ({"type": "RECEIVER_STATUS", "status": self.empfaenger} if ns == C.NS_EMPFAENGER
                               else {"type": "MEDIA_STATUS", "status": self.medien})
                    rahmen = C.kodiere("r", "s", ns, json.dumps(antwort))
                    s.sendall(struct.pack(">I", len(rahmen)) + rahmen)

    def frage(self):
        verbindung = C.CastVerbindung
        with mock.patch.object(C, "CastVerbindung", lambda ip: verbindung(ip, self.port)):
            ergebnis = D.frage_geraet("127.0.0.1")
        self.join(3)
        self.horch.close()
        self.d.cleanup()
        return ergebnis


@unittest.skipUnless(shutil.which("openssl"), "openssl fehlt")
class GegenEinGeraet(unittest.TestCase):
    def test_abgebrochene_wiedergabe_und_kein_eingriff(self):
        g = Geraet({"applications": [SPIELER], "volume": {"level": 1}}, [{"playerState": "IDLE", "idleReason": "ERROR"}])
        schritte, erreichbar = g.frage()
        self.assertTrue(erreichbar)
        self.assertEqual(stufen(schritte), ["ok", "hinweis", "fehler"])
        # Eine Diagnose schaltet nichts: kein LAUNCH, kein STOP, kein LOAD.
        self.assertEqual(set(g.gesehen), {"CONNECT", "GET_STATUS"})

    def test_ruheschirm(self):
        schritte, erreichbar = Geraet({"applications": [RUHE]}).frage()
        self.assertTrue(erreichbar)
        self.assertEqual(stufen(schritte), ["ok", "hinweis"])


class NichtErreichbar(unittest.TestCase):
    def test_gruende(self):
        for fehler, stueck in ((ConnectionRefusedError(), "Port 8009 ist zu"), (socket.timeout(), "Keine Antwort"),
                               (ssl.SSLError("x"), "Cast-Protokoll"), (socket.gaierror(), "IP-Adresse eintragen"),
                               (OSError("x"), "Keine Verbindung")):
            with mock.patch.object(C.socket, "create_connection", side_effect=fehler):
                schritte, erreichbar = D.frage_geraet("192.0.2.2")
            self.assertFalse(erreichbar)
            self.assertIn(stueck, schritte[0]["text"])


class Spielen(unittest.TestCase):
    """Zwei stille Fehlschlaege in `spiele`, die beim Bau der Diagnose auffielen."""

    def spiele(self, antworten):
        from tests.test_chromecast import _mit_fake
        patcher, fake = _mit_fake(antworten)
        with patcher:
            return C.spiele("192.0.2.2", "http://h/a.mp4"), fake

    def test_load_geht_nicht_an_den_ruheschirm(self):
        ziele = []
        echt = C.CastVerbindung.sende
        with mock.patch.object(C.CastVerbindung, "sende", lambda s, z, n, l: (ziele.append((z, l["type"])), echt(s, z, n, l))):
            (ok, _), _fake = self.spiele([
                (C.NS_EMPFAENGER, {"type": "RECEIVER_STATUS", "status": {"applications": [RUHE]}}),
                (C.NS_EMPFAENGER, {"type": "RECEIVER_STATUS", "status": {"applications": [SPIELER]}}),
                (C.NS_MEDIEN, {"type": "MEDIA_STATUS", "status": [{"playerState": "PLAYING"}]})])
        self.assertTrue(ok)
        self.assertIn(("web-1", "LOAD"), ziele)
        self.assertNotIn(("ruhe", "LOAD"), ziele)

    def test_leerlauf_mit_fehler_ist_kein_erfolg(self):
        (ok, meldung), _ = self.spiele([
            (C.NS_EMPFAENGER, {"type": "RECEIVER_STATUS", "status": {"applications": [SPIELER]}}),
            (C.NS_MEDIEN, {"type": "MEDIA_STATUS", "status": [{"playerState": "IDLE", "idleReason": "ERROR"}]})])
        self.assertFalse(ok)
        self.assertIn("nicht abspielen", meldung)


class Route(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        p = mock.patch.dict(web_ui.MEDIA_DIRS, {"videos": self.d.name})
        p.start()
        self.addCleanup(p.stop)
        Path(self.d.name, "a.mp4").write_bytes(b"x")
        self.c = main.Controller(json.loads(json.dumps(main.DEFAULT_CONFIG)))
        self.c.save_config = lambda: None
        self.c.ausloeser_faden = False
        self.app = web_ui.create_app(self.c).test_client()

    def diagnose(self, **daten):
        with mock.patch.object(D, "frage_geraet", return_value=([], True)), \
                mock.patch.object(D, "pruefe_station", return_value=[]):
            return self.app.post("/api/cast/diagnose", json=daten)

    def test_eingaben(self):
        self.assertEqual(self.diagnose().status_code, 400)
        self.assertEqual(self.diagnose(ip="x;y").status_code, 400)
        self.assertEqual(self.diagnose(ip="192.0.2.2", datei="fehlt.mp4").status_code, 404)
        self.assertEqual(self.diagnose(ip="192.0.2.2", datei="a.mp4", media_type="quatsch").status_code, 404)
        self.assertEqual(self.diagnose(ip="192.0.2.2", datei="a.mp4").status_code, 200)

    def test_die_station_merkt_ob_die_datei_geholt_wurde(self):
        with mock.patch.object(C, "spiele", return_value=(True, "")):
            self.assertEqual(self.app.post("/api/cast/play", json={"ip": "192.0.2.2", "datei": "a.mp4"}).status_code, 200)
        self.c.cast_abruf["geschickt"] -= 60
        self.app.get("/media/videos/a.mp4").close()     # jemand anderes
        self.assertFalse(self.diagnose(ip="192.0.2.2").get_json()["ok"])
        self.app.get("/media/videos/a.mp4", environ_base={"REMOTE_ADDR": "192.0.2.2"}).close()
        self.assertTrue(self.diagnose(ip="192.0.2.2").get_json()["ok"])
        self.assertEqual(self.diagnose(ip="192.0.2.3").get_json()["schritte"], [])


class Englisch(unittest.TestCase):
    def test_jeder_text_hat_eine_uebersetzung(self):
        texte = []
        for name, spuren, modell in (("a.mp4", video(), ""), ("a.mov", video("prores", ton="dts"), ""), ("a.jpg", None, ""),
                                     ("a.mp4", video("hevc", ton="ac3"), ""), ("a.mp4", video(rate=60), ""),
                                     ("a.mp4", video(rate=120), "Chromecast Ultra"), ("a.mp4", None, ""), ("a.mp4", [], "")):
            texte += D.beurteile_datei(name, spuren, modell)
        for status in ({"applications": [SPIELER], "volume": {"muted": True}, "isStandBy": True},
                       {"volume": {"level": 0}, "isActiveInput": False}):
            texte += D.beurteile_status(status)
        for w in ("PLAYING", "PAUSED", "BUFFERING", "IDLE"):
            texte += D.beurteile_wiedergabe([{"playerState": w}])
        texte += D.beurteile_wiedergabe([]) + D.beurteile_wiedergabe([{"playerState": "IDLE", "idleReason": "ERROR"}])
        texte += D.pruefe_station("127.0.0.1", 5000)
        texte += D.beurteile_abruf({"datei": "a.mp4", "geschickt": 0, "geholt": None})
        texte += D.beurteile_abruf({"datei": "a.mp4", "geschickt": 0, "geholt": 1})
        texte += [{"text": D._grund(e)} for e in (ConnectionRefusedError(), socket.timeout(), ssl.SSLError("x"), socket.gaierror(), OSError("x"))]
        with mock.patch.object(D.socket, "create_connection"):
            texte += D.pruefe_station("192.0.2.5", 5000, "198.51.100.9")
        with mock.patch.object(D.socket, "create_connection", side_effect=OSError):
            texte += D.pruefe_station("192.0.2.5", 5000)
        wb = web_woerterbuch()
        # Kein Umlaut mehr drin: sonst hat ein allgemeines Muster nur die Haelfte erwischt.
        fehlt = [t["text"] for t in texte if not uebersetzt(wb, norm(t["text"]))
                 or set("äöüß") & set(uebersetze(wb, norm(t["text"])))]
        self.assertEqual(fehlt, [])


if __name__ == "__main__":
    unittest.main()
