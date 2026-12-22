"""PDF- und Praesentations-Import (dokumente.py, api_seiten.py; #33).

Die Umsetzung laeuft gegen ein echtes kleines PDF und `pdftoppm`; fehlt das
Programm, wird dieser Teil uebersprungen. LibreOffice wird ersetzt: geprueft
wird, dass eine Praesentation den Weg ueber PDF nimmt.
"""
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
import zipfile
import zlib
from unittest import mock

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WURZEL)

import api_seiten  # noqa: E402
import dokumente as D  # noqa: E402
import main  # noqa: E402
import seiten as S  # noqa: E402
import web_ui  # noqa: E402


def pdf(seiten, breite=842, hoehe=595, text="x"):
    """Ein gueltiges PDF mit Text je Seite (ohne Fremdbibliothek)."""
    objekte = [b"<</Type/Catalog/Pages 2 0 R>>",
               b"<</Type/Pages/Count %d/Kids[%s]>>" % (seiten, b" ".join(b"%d 0 R" % (4 + 2 * i) for i in range(seiten))),
               b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    for i in range(seiten):
        inhalt = f"BT /F1 48 Tf 60 200 Td ({text} {i + 1}) Tj ET".encode()
        objekte.append(b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 %d %d]/Resources<</Font<</F1 3 0 R>>>>/Contents %d 0 R>>"
                       % (breite, hoehe, 5 + 2 * i))
        objekte.append(b"<</Length %d>>stream\n%s\nendstream" % (len(inhalt), inhalt))
    aus, stellen = b"%PDF-1.4\n", []
    for n, o in enumerate(objekte, 1):
        stellen.append(len(aus))
        aus += b"%d 0 obj%s endobj\n" % (n, o)
    start = len(aus)
    aus += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objekte) + 1)
    aus += b"".join(b"%010d 00000 n \n" % s for s in stellen)
    return aus + b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % (len(objekte) + 1, start)


def pdf_gepackt(seiten):
    """Wie moderne Programme es schreiben: Seitenobjekte in einem Objektstrom, xref als Strom."""
    inhalte = [b"<</Type/Catalog/Pages 2 0 R>>",
               b"<</Type/Pages/Count %d/Kids[%s]>>" % (seiten, b" ".join(b"%d 0 R" % (3 + i) for i in range(seiten)))]
    inhalte += [b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 842 595]>>"] * seiten
    n = len(inhalte)
    kopf, stelle = b"", 0
    for i, o in enumerate(inhalte, 1):
        kopf += b"%d %d " % (i, stelle)
        stelle += len(o) + 1
    strom = zlib.compress(kopf + b" ".join(inhalte))
    aus = b"%PDF-1.5\n"
    objekt = len(aus)
    aus += b"%d 0 obj<</Type/ObjStm/N %d/First %d/Filter/FlateDecode/Length %d>>stream\n%s\nendstream endobj\n" % (
        n + 1, n, len(kopf), len(strom), strom)
    start = len(aus)
    zeilen = [(0, 0, 0)] + [(2, n + 1, i) for i in range(n)] + [(1, objekt, 0), (1, start, 0)]
    xref = zlib.compress(b"".join(struct.pack(">BIB", *z) for z in zeilen))
    return aus + b"%d 0 obj<</Type/XRef/Size %d/W[1 4 1]/Root 1 0 R/Filter/FlateDecode/Length %d>>stream\n%s\nendstream endobj\nstartxref\n%d\n%%%%EOF" % (
        n + 2, n + 3, len(xref), xref, start)


def bilder(*namen):
    return [{"typ": "image", "name": n, "dauer_s": 10 + i} for i, n in enumerate(namen)]


class SeitenErsetzen(unittest.TestCase):
    def test_seite_fuer_seite_mit_standzeit(self):
        film = {"typ": "video", "name": "f.mp4"}
        p = D.ersetze_seiten([film, *bilder("a1", "a2"), film], ["a1", "a2"], ["b1", "b2"])
        self.assertEqual([i["name"] for i in p], ["f.mp4", "b1", "b2", "f.mp4"])
        self.assertEqual([i.get("dauer_s") for i in p], [None, 10, 11, None])

    def test_mehr_und_weniger_seiten(self):
        film = {"typ": "video", "name": "f.mp4"}
        mehr = D.ersetze_seiten([*bilder("a1", "a2"), film], ["a1", "a2"], ["b1", "b2", "b3"])
        self.assertEqual([i["name"] for i in mehr], ["b1", "b2", "b3", "f.mp4"])
        weniger = D.ersetze_seiten([*bilder("a1", "a2"), film], ["a1", "a2"], ["b1"])
        self.assertEqual([i["name"] for i in weniger], ["b1", "f.mp4"])

    def test_eine_auswahl_bleibt_eine_auswahl(self):
        p = D.ersetze_seiten(bilder("a2"), ["a1", "a2"], ["b1", "b2", "b3"])
        self.assertEqual([i["name"] for i in p], ["b2"])

    def test_gleichnamiges_video_bleibt(self):
        p = [{"typ": "video", "name": "a1"}]
        self.assertEqual(D.ersetze_seiten(p, ["a1"], ["b1"]), p)


class Umsetzen(unittest.TestCase):
    def test_fehlendes_programm_steht_im_klartext(self):
        with mock.patch.object(D.shutil, "which", return_value=None), self.assertRaises(D.Fehlt) as c:
            D.setze_um(__file__, "/gibtsnicht")
        self.assertIn("apt install poppler-utils", str(c.exception))

    def test_gepacktes_pdf_ohne_poppler_nennt_das_paket(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.pdf")
            with open(p, "wb") as f:
                f.write(pdf_gepackt(1))
            with mock.patch.object(D.shutil, "which", return_value=None), self.assertRaises(ValueError) as c:
                D.seitenzahl(p)
        self.assertIn("poppler-utils", str(c.exception))

    def test_odp_folien_zaehlen(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.odp")
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("content.xml", '<x><draw:page draw:name="1"/><draw:page draw:name="2"/><draw:page-thumbnail/></x>')
            self.assertEqual(S.seitenzahl(p), 2)


@unittest.skipUnless(shutil.which("pdftoppm"), "pdftoppm fehlt")
class UeberDieApi(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        self.images = os.path.join(d, "images")
        for ziel, name, wert in ((api_seiten, "PFAD", os.path.join(d, "s.json")),
                                 (api_seiten, "DOK_DIR", os.path.join(d, "dok"))):
            m = mock.patch.object(ziel, name, wert)
            m.start()
            self.addCleanup(m.stop)
        m = mock.patch.dict(web_ui.MEDIA_DIRS, {"images": self.images})
        m.start()
        self.addCleanup(m.stop)
        self.c = main.Controller(json.loads(json.dumps(main.DEFAULT_CONFIG)))
        self.c.save_config = lambda: None
        self.app = web_ui.create_app(self.c).test_client()
        self.lid = next(iter(self.c.config["layouts"]))
        self.region = self.c.config["layouts"][self.lid]["regionen"][0]

    def lade(self, inhalt, name="karte.pdf"):
        r = self.app.post("/api/seiten/dokument", data={"file": (io.BytesIO(inhalt), name)})
        self.assertEqual(r.status_code, 200, r.get_json())
        return self.app.post(f"/api/seiten/dokument/{name}/bilder")

    def einfuegen(self, **k):
        return self.app.post("/api/seiten/dokument/karte.pdf/einfuegen",
                             json={"layout": self.lid, "region": self.region["id"], **k})

    def namen(self):
        region = self.c.config["layouts"][self.lid]["regionen"][0]
        return [i["name"] for i in region["playlist"]]

    def test_import_einfuegen_neu_import_loeschen(self):
        b = self.lade(pdf(3)).get_json()["bilder"]
        self.assertEqual(sorted(os.listdir(self.images)), b)
        with open(os.path.join(self.images, b[0]), "rb") as f:
            self.assertEqual(max(S.bildgroesse(f.read(100))), 1920)
        self.assertEqual(self.einfuegen(standard_dauer_s=12).status_code, 200)
        self.einfuegen(standard_dauer_s=12)                 # zweimal verdoppelt nichts
        self.assertEqual(self.namen(), b)
        self.assertEqual(self.region["playlist"][0]["dauer_s"], 12)

        neu = self.lade(pdf(4, text="neu")).get_json()["bilder"]
        self.assertFalse(set(neu) & set(b))                 # neue Namen, damit nichts Altes im Speicher bleibt
        self.assertEqual(self.namen(), neu)
        self.assertEqual(sorted(os.listdir(self.images)), neu)

        self.assertEqual(self.app.delete("/api/seiten/dokument/karte.pdf").status_code, 200)
        self.assertEqual((self.namen(), os.listdir(self.images)), ([], []))
        self.assertEqual(self.app.get("/api/seiten/dokument").get_json(), [])

    def test_pdf_mit_gepackten_seitenobjekten(self):
        inhalt = pdf_gepackt(3)
        self.assertNotIn(b"/Type/Page/", inhalt)
        self.assertEqual(len(self.lade(inhalt).get_json()["bilder"]), 3)
        self.assertEqual(self.app.get("/api/seiten/dokument").get_json()[0]["seiten"], 3)

    def test_dasselbe_noch_einmal_aendert_nichts(self):
        b = self.lade(pdf(2)).get_json()["bilder"]
        self.einfuegen()
        self.assertEqual(self.lade(pdf(2)).get_json()["bilder"], b)
        self.assertEqual((self.namen(), sorted(os.listdir(self.images))), (b, b))

    def test_hochkant_wird_nicht_verzerrt(self):
        b = self.lade(pdf(1, 595, 842)).get_json()["bilder"]
        with open(os.path.join(self.images, b[0]), "rb") as f:
            breite, hoehe = S.bildgroesse(f.read(100))
        self.assertEqual(hoehe, 1920)
        self.assertAlmostEqual(breite / hoehe, 595 / 842, delta=0.01)

    def test_kaputtes_pdf_laesst_die_alten_seiten_stehen(self):
        b = self.lade(pdf(2)).get_json()["bilder"]
        self.einfuegen()
        r = self.lade(b"%PDF-1.4 <</Type/Page>>")
        self.assertEqual(r.status_code, 422)
        self.assertTrue(r.get_json()["error"])
        self.assertEqual((self.namen(), sorted(os.listdir(self.images))), (b, b))

    def test_abgelehnter_upload_laesst_das_gute_dokument_stehen(self):
        b = self.lade(pdf(3)).get_json()["bilder"]
        vorher = self.app.get("/api/seiten/dokument").get_json()
        for inhalt, code in ((b"%PDF-1.4 abgebrochen", 400), (pdf(1) + b" " * 200, 413)):
            with mock.patch.object(api_seiten, "MAX_DOK_B", len(pdf(1)) + 100):
                r = self.app.post("/api/seiten/dokument", data={"file": (io.BytesIO(inhalt), "karte.pdf")})
            self.assertEqual(r.status_code, code)
            self.assertEqual(self.app.get("/api/seiten/dokument").get_json(), vorher)
        self.assertEqual(os.listdir(api_seiten.DOK_DIR), ["karte.pdf"])
        self.assertEqual(vorher[0]["bilder"], b)

    def test_praesentation_geht_ueber_pdf_und_sagt_wenn_libreoffice_fehlt(self):
        puffer = io.BytesIO()
        with zipfile.ZipFile(puffer, "w") as z:
            z.writestr("ppt/slides/slide1.xml", "<x/>")
        echt_which, echt_lauf = shutil.which, D._lauf
        with mock.patch.object(D.shutil, "which", side_effect=lambda p: None if p == "soffice" else echt_which(p)):
            r = self.lade(puffer.getvalue(), "folien.pptx")
        self.assertEqual(r.status_code, 501)
        self.assertIn("libreoffice", r.get_json()["error"])

        def lauf(zeile, was):
            if was != "LibreOffice":
                return echt_lauf(zeile, was)
            with open(os.path.join(zeile[zeile.index("--outdir") + 1], "folien.pdf"), "wb") as f:
                f.write(pdf(1))
        with mock.patch.object(D.shutil, "which", side_effect=lambda p: "/x/soffice" if p == "soffice" else echt_which(p)), \
                mock.patch.object(D, "_lauf", side_effect=lauf):
            r = self.app.post("/api/seiten/dokument/folien.pptx/bilder")
        self.assertEqual(len(r.get_json()["bilder"]), 1)

    def test_falsche_ziele(self):
        self.assertEqual(self.einfuegen().status_code, 409)
        self.lade(pdf(1))
        self.assertEqual(self.einfuegen(region="weg").status_code, 404)
        self.assertEqual(self.einfuegen(standard_dauer_s=0).status_code, 400)
        self.assertEqual(self.app.post("/api/seiten/dokument/x.pdf/bilder").status_code, 404)


if __name__ == "__main__":
    unittest.main()
