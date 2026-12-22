"""Nach einem Absturz wieder da: Waechter, haengender Kiosk, Fehlerseite (#77).

Der Waechter wird hier wirklich gestartet — mit einer winzigen Station und
einem Browser-Ersatz statt der echten. Ein Test, der nur nachsieht, ob im
Skript `while` steht, haette den stehengebliebenen Server nie bemerkt.

Lauf: `python3 -m unittest discover -s tests -v`
"""
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL))

import betrieb as B  # noqa: E402
import main  # noqa: E402
from web_ui import create_app  # noqa: E402

BROWSER = {"User-Agent": "Mozilla/5.0 (X11; Linux aarch64) Chrome/140"}


class Uhr:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class HaengtDerKiosk(unittest.TestCase):
    def setUp(self):
        self.uhr = Uhr()
        self.w = B.Kioskwache(uhr=self.uhr)

    def haengt_nach(self, s):
        self.uhr.t += s
        return self.w.zustand()["haengt"]

    def test_anzeige_die_sich_meldet_haengt_nicht(self):
        self.w.gesehen("/display")
        for _ in range(30):
            self.assertFalse(self.haengt_nach(10))
            self.w.gesehen("/api/anzeige/puls", herkunft="http://localhost:5000/display")

    def test_verstummte_anzeige_haengt(self):
        self.w.gesehen("/display")
        self.assertFalse(self.haengt_nach(B.STILLE_S))
        self.assertTrue(self.haengt_nach(1))

    def test_wer_die_verwaltung_offen_hat_wird_nicht_unterbrochen(self):
        self.w.gesehen("/display")
        self.w.gesehen("/admin")
        self.assertFalse(self.haengt_nach(3600))

    def test_startseite_ohne_medien_bleibt_stehen(self):
        # Sie wartet ohne Medien beliebig lang und fragt nichts mehr.
        self.w.gesehen("/")
        self.assertFalse(self.haengt_nach(3600))

    def test_nie_gemeldet_steht_auf_der_fehlerseite_des_browsers(self):
        self.assertFalse(self.haengt_nach(30))
        self.assertTrue(self.haengt_nach(31))

    def test_nach_server_neustart_genuegt_der_puls(self):
        self.w.gesehen("/api/anzeige/puls")
        self.assertEqual(self.w.zustand()["seite"], "/display")
        self.assertTrue(self.haengt_nach(B.STILLE_S + 1))

    def test_vorschau_zuschauer_und_kanal_sind_nicht_der_kiosk(self):
        self.w.gesehen("/display")
        self.uhr.t += B.STILLE_S + 1
        self.w.gesehen("/display", abfrage="vorschau=1&layout=x")
        self.w.gesehen("/display", abfrage="zuschauen=1")
        self.w.gesehen("/api/anzeige/puls", herkunft="http://127.0.0.1:5000/display?kanal=1")
        self.assertTrue(self.w.zustand()["haengt"])


class UeberHttp(unittest.TestCase):
    def setUp(self):
        self.controller = main.Controller(main.load_config())
        self.app = create_app(self.controller)

        @self.app.route("/kaputt")
        def kaputt():
            raise RuntimeError("geheimer Pfad /home/pi")

        self.app.add_url_rule("/api/kaputt", "api_kaputt", kaputt)
        self.c = self.app.test_client()

    def test_schnittstelle_antwortet_mit_json(self):
        r = self.c.get("/api/kaputt")
        self.assertEqual(r.status_code, 500)
        self.assertIn("Log", r.get_json()["error"])
        self.assertNotIn("geheim", r.get_data(as_text=True))

    def test_seite_sagt_was_los_ist_und_laedt_sich_neu(self):
        r = self.c.get("/kaputt")
        text = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 500)
        self.assertIn('http-equiv="refresh"', text)
        self.assertIn("/admin", text)
        self.assertNotIn("Internal Server Error", text)
        self.assertNotIn("geheim", text)

    def test_gewollte_fehler_bleiben_wie_sie_sind(self):
        self.assertEqual(self.c.get("/gibt-es-nicht").status_code, 404)

    def test_nur_ein_browser_auf_diesem_geraet_zaehlt(self):
        def seite():
            return self.c.get("/api/betrieb/kiosk", headers={"User-Agent": "curl/8"}).get_json()["seite"]
        self.c.get("/admin", headers=BROWSER, environ_overrides={"REMOTE_ADDR": "192.0.2.7"})
        self.assertIsNone(seite())
        self.c.get("/admin", headers={"User-Agent": "curl/8"})
        self.assertIsNone(seite())
        self.c.get("/admin", headers=BROWSER)
        self.assertEqual(seite(), "/admin")


STATION = '''
import http.server, json, os, sys
LAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "haengt")
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers()
        haengt = os.path.exists(LAGE)
        self.wfile.write(json.dumps({"haengt": haengt}).encode())
    def log_message(self, *a): pass
open("pid-server", "a").write(str(os.getpid()) + "\\n")
print("Station", flush=True)
class S(http.server.HTTPServer):
    allow_reuse_address = True
S(("127.0.0.1", int(os.environ["TEST_PORT"])), H).serve_forever()
'''

CHROMIUM = '#!/bin/bash\necho $$ >> "$TEST_ORT/pid-kiosk"\nexec sleep 600\n'


@unittest.skipUnless(all(map(shutil.which, ("bash", "curl", "ps", "pkill"))) and os.name == "posix",
                     "braucht bash, curl, ps und pkill")
class Waechter(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.ort = Path(self.d.name).resolve()
        shutil.copy(WURZEL / "waechter.sh", self.ort)
        (self.ort / "main.py").write_text(STATION)
        chromium = self.ort / "chromium"
        chromium.write_text(CHROMIUM)
        chromium.chmod(0o755)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.umgebung = {**os.environ, "TEST_PORT": str(port), "TEST_ORT": str(self.ort),
                         "HOME": str(self.ort), "LZ_URL": f"http://127.0.0.1:{port}",
                         "LZ_PYTHON": sys.executable, "LZ_CHROME": str(chromium),
                         "LZ_LAUF_DIR": str(self.ort), "LZ_LOG_DIR": str(self.ort),
                         "LZ_PAUSE_MIN": "1", "LZ_PAUSE_MAX": "1"}
        self.prozesse = []

    def tearDown(self):
        subprocess.run(["bash", "./waechter.sh", "stop"], cwd=self.ort, env=self.umgebung, timeout=40)
        for p in self.prozesse:
            p.wait(20)
        self.d.cleanup()

    def starte(self, art):
        p = subprocess.Popen(["bash", "./waechter.sh", art], cwd=self.ort, env=self.umgebung,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.prozesse.append(p)
        # `stop` prueft mit kill -0; ein nicht abgeholtes Kind gaelte als lebend.
        threading.Thread(target=p.wait, daemon=True).start()
        return p

    def pids(self, art):
        try:
            return [int(z) for z in (self.ort / f"pid-{art}").read_text().split()]
        except FileNotFoundError:
            return []

    def warte(self, bedingung, was, grenze=30):
        ende = time.time() + grenze
        while time.time() < ende:
            if bedingung():
                return
            time.sleep(0.1)
        self.fail(f"nicht eingetreten: {was}")

    @staticmethod
    def lebt(pid):
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False

    def test_abgeschossener_server_kommt_wieder(self):
        self.starte("server")
        self.warte(lambda: len(self.pids("server")) == 1, "erster Start")
        os.kill(self.pids("server")[0], signal.SIGKILL)
        self.warte(lambda: len(self.pids("server")) == 2, "Neustart")
        # Das Log des abgestuerzten Laufs ist noch da.
        self.assertIn("Station", (self.ort / "lz_main.log.alt").read_text())

    def test_laufender_server_bekommt_keinen_zweiten(self):
        fremd = subprocess.Popen([sys.executable, "main.py"], cwd=self.ort, env=self.umgebung,
                                 stdout=subprocess.DEVNULL)
        try:
            self.warte(lambda: len(self.pids("server")) == 1, "fremder Server")
            time.sleep(0.5)
            self.starte("server")
            time.sleep(4)
            self.assertEqual(len(self.pids("server")), 1)
        finally:
            fremd.kill()
            fremd.wait()

    def test_zweiter_aufruf_beendet_sich(self):
        self.starte("server")
        self.warte(lambda: self.pids("server"), "erster Start")
        self.assertEqual(self.starte("server").wait(10), 0)
        self.assertEqual(len(self.pids("server")), 1)

    def test_kiosk_kommt_nach_absturz_und_nach_haengendem_tab_wieder(self):
        self.starte("server")
        self.starte("kiosk")
        self.warte(lambda: len(self.pids("kiosk")) == 1, "Kiosk")
        os.kill(self.pids("kiosk")[0], signal.SIGKILL)
        self.warte(lambda: len(self.pids("kiosk")) == 2, "Neustart nach Absturz")
        (self.ort / "haengt").touch()
        self.warte(lambda: len(self.pids("kiosk")) >= 3, "Neustart nach haengendem Tab")
        (self.ort / "haengt").unlink()
        self.warte(lambda: not self.lebt(self.pids("kiosk")[1]), "alter Browser beendet")

    def test_neuer_kiosk_aufruf_loest_den_alten_ab(self):
        self.starte("server")
        alt = self.starte("kiosk")
        self.warte(lambda: len(self.pids("kiosk")) == 1, "Kiosk")
        self.starte("kiosk")
        self.warte(lambda: len(self.pids("kiosk")) == 2, "neuer Kiosk")
        self.assertEqual(alt.wait(10), 0)
        self.assertFalse(self.lebt(self.pids("kiosk")[0]))

    def test_stop_beendet_beide(self):
        self.starte("server")
        self.starte("kiosk")
        self.warte(lambda: self.pids("kiosk"), "Kiosk")
        subprocess.run(["bash", "./waechter.sh", "stop"], cwd=self.ort, env=self.umgebung, timeout=40)
        for art in ("server", "kiosk"):
            self.assertFalse(self.lebt(self.pids(art)[-1]), art)


class StartSkript(unittest.TestCase):
    def test_start_uebergibt_an_den_waechter(self):
        text = (WURZEL / "start.sh").read_text(encoding="utf-8")
        self.assertIn("waechter.sh server", text)
        self.assertIn("waechter.sh kiosk", text)
        self.assertNotIn("main.py", text)
        # Der Server haengt nicht am Schirm: er startet vor dem Warten darauf.
        self.assertLess(text.index("waechter.sh server"), text.index("Wayland-Socket laufen"))


if __name__ == "__main__":
    unittest.main()
