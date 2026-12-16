"""Webseiten, Dokumente (Seitenzahl, Dauer je Seite) und Bildpruefung.

Lauf: `python3 -m unittest discover -s tests -v`
"""
import struct
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import seiten as S  # noqa: E402


def png(b, h):
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", b, h, 8, 2, 0, 0, 0)))


def jpeg(b, h):
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, h, b, 1) + b"\x01\x11\x00"
    return b"\xff\xd8" + b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\0" + b"\x01\x01\0\0\x01\0\x01\0\0" + sof


class Webseite(unittest.TestCase):
    def test_vorgaben_und_grenzen(self):
        e = S.pruefe_seite({"url": "https://intern.example/plan"})
        self.assertEqual((e["zoom"], e["aktualisieren_s"], e["vorladen"]), (100, 0, False))
        for roh, feld in (({"url": "ftp://x"}, "url"),
                          ({"url": "https://x", "zoom": 10}, "zoom"),
                          ({"url": "https://x", "aktualisieren_s": 3}, "aktualisieren_s"),
                          ({"url": "https://x", "verbindung": "Gross!"}, "verbindung")):
            with self.assertRaises(ValueError) as c:
                S.pruefe_seite(roh)
            self.assertIn(feld, str(c.exception))

    def test_verbindung_traegt_nur_eine_kennung_nie_ein_token(self):
        e = S.pruefe_seite({"url": "https://x.example", "verbindung": "intranet", "zoom": 150,
                            "aktualisieren_s": 60, "vorladen": True})
        self.assertEqual(e["verbindung"], "intranet")
        self.assertNotIn("token", str(e).lower())


class Dokumente(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.p = Path(self.d.name)

    def tearDown(self):
        self.d.cleanup()

    def test_pdf_seiten(self):
        f = self.p / "a.pdf"
        f.write_bytes(b"%PDF-1.4\n1 0 obj<</Type/Pages/Count 3>>endobj\n"
                      b"2 0 obj<</Type /Page>>endobj 3 0 obj<</Type/Page>>endobj 4 0 obj<</Type/Page>>endobj")
        self.assertEqual(S.seitenzahl(str(f)), 3)

    def test_pptx_folien(self):
        f = self.p / "a.pptx"
        with zipfile.ZipFile(f, "w") as z:
            for i in (1, 2, 3, 4):
                z.writestr(f"ppt/slides/slide{i}.xml", "<x/>")
            z.writestr("ppt/slides/_rels/slide1.xml.rels", "<x/>")
        self.assertEqual(S.seitenzahl(str(f)), 4)

    def test_docx_seiten(self):
        f = self.p / "a.docx"
        with zipfile.ZipFile(f, "w") as z:
            z.writestr("docProps/app.xml", "<Properties><Pages>7</Pages></Properties>")
        self.assertEqual(S.seitenzahl(str(f)), 7)

    def test_kaputtes_dokument_und_falscher_typ(self):
        f = self.p / "kaputt.pptx"
        f.write_bytes(b"kein zip")
        with self.assertRaises(ValueError):
            S.seitenzahl(str(f))
        with self.assertRaises(ValueError):
            S.seitenzahl(str(self.p / "a.txt"))

    def test_plan_mit_eigener_dauer_je_seite(self):
        p = S.plan(3, 10, {"2": 45})
        self.assertEqual([x["dauer_s"] for x in p], [10, 45, 10])
        with self.assertRaises(ValueError):
            S.plan(3, 10, {"1": 0})

    def test_vorschau_befehl(self):
        self.assertEqual(S.vorschau_befehl("x.pdf", "v")[0], "pdftoppm")
        self.assertEqual(S.vorschau_befehl("x.pptx", "v")[0], "soffice")
        self.assertIsNone(S.vorschau_befehl("x.txt", "v"))


class Bilder(unittest.TestCase):
    def test_groesse_aus_png_und_jpeg(self):
        self.assertEqual(tuple(S.bildgroesse(png(1920, 1080))), (1920, 1080))
        self.assertEqual(tuple(S.bildgroesse(jpeg(800, 600))), (800, 600))
        with self.assertRaises(ValueError):
            S.bildgroesse(b"nix")

    def test_volles_bild_reicht(self):
        r = S.pruefe_anzeige(3840, 2160, 1920, 1080)
        self.assertTrue(r["ok"])
        self.assertLessEqual(r["faktor"], 1.0)

    def test_zuschnitt_macht_das_bild_zu_klein(self):
        r = S.pruefe_anzeige(1920, 1080, 1920, 1080, {"x": 0, "y": 0, "w": 25, "h": 25})
        self.assertFalse(r["ok"])
        self.assertIn("zu klein", r["hinweis"])
        self.assertEqual(r["ausschnitt"], {"breite": 480, "hoehe": 270})

    def test_zuschnitt_ausserhalb_wird_abgelehnt(self):
        with self.assertRaises(ValueError):
            S.pruefe_anzeige(100, 100, 50, 50, {"x": 80, "y": 0, "w": 50, "h": 50})


class Schnittstelle(unittest.TestCase):
    def test_dokument_hochladen_und_planen(self):
        import io
        import api_seiten
        from flask import Flask
        with tempfile.TemporaryDirectory() as d:
            api_seiten.PFAD = str(Path(d) / "s.json")
            api_seiten.DOK_DIR = str(Path(d) / "dok")
            app = Flask(__name__)
            app.register_blueprint(api_seiten.erzeuge_blueprint(object()))
            c = app.test_client()
            pdf = b"%PDF-1.4 <</Type/Page>> <</Type/Page>>"
            r = c.post("/api/seiten/dokument", data={"file": (io.BytesIO(pdf), "karte.pdf")})
            self.assertEqual(r.get_json()["seiten"], 2)
            self.assertEqual(c.post("/api/seiten/dokument",
                             data={"file": (io.BytesIO(b"x"), "a.exe")}).status_code, 400)
            r = c.put("/api/seiten/dokument/karte.pdf/plan", json={"standard_dauer_s": 8, "dauern": {"2": 30}})
            self.assertEqual([p["dauer_s"] for p in r.get_json()["plan"]], [8, 30])
            self.assertEqual(c.put("/api/seiten", json={"a": {"url": "https://x.example", "zoom": 5}}).status_code, 400)
            self.assertEqual(c.put("/api/seiten", json={"a": {"url": "https://x.example", "zoom": 120}}).status_code, 200)


if __name__ == "__main__":
    unittest.main()
