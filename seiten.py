#!/usr/bin/env python3
"""Webseiten und Office-Dokumente pro Display lesbar aufbereiten.

Infodisplays brauchen fuer jede Seite einen einstellbaren Ausschnitt und eine
passende Lesedauer. REIN, nur Standardbibliothek:

- **Webseite**: `zoom` (25..300 %), automatische Aktualisierung
  (`aktualisieren_s`), Vorladen (`vorladen`) und optional eine geschuetzte
  Verbindung (`verbindung`: Kennung einer vom Betreiber freigegebenen
  Verbindung; das Zugangs-Token bleibt serverseitig, siehe `datenquellen.py`).
- **Dokumente** (PDF, Word, Praesentation): `seitenzahl` liest die Seitenzahl
  ohne Zusatzprogramm (PDF: Seitenobjekte, DOCX: `docProps/app.xml`, PPTX/ODP:
  Folien); `plan` macht daraus eine Abfolge mit eigener Dauer je Seite. Die
  Bilder je Seite erzeugt `dokumente.py`.
- **Bilder**: `bildgroesse` liest Breite/Hoehe aus PNG/JPEG/GIF, `pruefe_anzeige`
  sagt vor der Veroeffentlichung, ob das (zugeschnittene) Bild die Zielaufloesung
  traegt oder hochgerechnet werden muesste.
"""
import re
import struct
import zipfile

ZOOM = (25, 300)
AKTUALISIEREN = (5, 86400)
DAUER = (1, 3600)
DOK_ENDUNGEN = (".pdf", ".docx", ".pptx", ".odp")


def pruefe_seite(roh):
    """Einstellung einer Webseite pruefen. ValueError nennt das Feld."""
    if not isinstance(roh, dict):
        raise ValueError("Objekt erwartet")
    url = roh.get("url")
    if not isinstance(url, str) or not re.match(r"^https?://\S+$", url) or len(url) > 800:
        raise ValueError("url: eine http(s)-Adresse")
    e = {"url": url, "zoom": 100, "aktualisieren_s": 0, "vorladen": False, "verbindung": None}
    if "zoom" in roh:
        z = roh["zoom"]
        if isinstance(z, bool) or not isinstance(z, int) or not ZOOM[0] <= z <= ZOOM[1]:
            raise ValueError(f"zoom: ganze Zahl von {ZOOM[0]} bis {ZOOM[1]} (Prozent)")
        e["zoom"] = z
    if "aktualisieren_s" in roh:
        a = roh["aktualisieren_s"]
        if isinstance(a, bool) or not isinstance(a, int) or not (
                a == 0 or AKTUALISIEREN[0] <= a <= AKTUALISIEREN[1]):
            raise ValueError(f"aktualisieren_s: 0 (aus) oder {AKTUALISIEREN[0]} bis {AKTUALISIEREN[1]}")
        e["aktualisieren_s"] = a
    if "vorladen" in roh:
        if not isinstance(roh["vorladen"], bool):
            raise ValueError("vorladen: true/false")
        e["vorladen"] = roh["vorladen"]
    v = roh.get("verbindung")
    if v is not None:
        if not isinstance(v, str) or not re.match(r"^[a-z0-9][a-z0-9-]{0,39}$", v):
            raise ValueError("verbindung: Kennung einer freigegebenen Verbindung")
        e["verbindung"] = v
    return e


# -- Dokumente ---------------------------------------------------------------

def seitenzahl(pfad):
    """Seitenzahl einer PDF/DOCX/PPTX-Datei oder ValueError."""
    kleinschrift = pfad.lower()
    try:
        if kleinschrift.endswith(".pdf"):
            with open(pfad, "rb") as f:
                roh = f.read(50_000_000)
            n = len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", roh))
            if n == 0:
                zaehler = re.findall(rb"/Count\s+(\d+)", roh)
                n = max((int(z) for z in zaehler), default=0)
            if n == 0:
                raise ValueError("PDF: keine Seiten gefunden")
            return n
        if kleinschrift.endswith(".pptx"):
            with zipfile.ZipFile(pfad) as z:
                n = len([x for x in z.namelist() if re.match(r"^ppt/slides/slide\d+\.xml$", x)])
            if n == 0:
                raise ValueError("PPTX: keine Folien gefunden")
            return n
        if kleinschrift.endswith(".odp"):
            with zipfile.ZipFile(pfad) as z:
                n = len(re.findall(rb"<draw:page[ >]", z.read("content.xml")))
            if n == 0:
                raise ValueError("ODP: keine Folien gefunden")
            return n
        if kleinschrift.endswith(".docx"):
            with zipfile.ZipFile(pfad) as z:
                app = z.read("docProps/app.xml").decode("utf-8", "replace")
            m = re.search(r"<Pages>(\d+)</Pages>", app)
            return max(1, int(m.group(1))) if m else 1
    except (OSError, zipfile.BadZipFile, KeyError) as e:
        raise ValueError(f"Dokument nicht lesbar ({e.__class__.__name__})") from None
    raise ValueError(f"Dateityp: {', '.join(DOK_ENDUNGEN)}")


def plan(seiten, standard_dauer_s, dauern=None):
    """Abfolge `[{seite, dauer_s}]`; `dauern` ueberschreibt je Seite (1-basiert, als Text-Schluessel)."""
    if isinstance(seiten, bool) or not isinstance(seiten, int) or not 1 <= seiten <= 1000:
        raise ValueError("seiten: ganze Zahl von 1 bis 1000")
    if isinstance(standard_dauer_s, bool) or not isinstance(standard_dauer_s, int) \
            or not DAUER[0] <= standard_dauer_s <= DAUER[1]:
        raise ValueError(f"standard_dauer_s: ganze Zahl von {DAUER[0]} bis {DAUER[1]}")
    dauern = dauern or {}
    ergebnis = []
    for s in range(1, seiten + 1):
        d = dauern.get(str(s), standard_dauer_s)
        if isinstance(d, bool) or not isinstance(d, int) or not DAUER[0] <= d <= DAUER[1]:
            raise ValueError(f"dauern.{s}: ganze Zahl von {DAUER[0]} bis {DAUER[1]}")
        ergebnis.append({"seite": s, "dauer_s": d})
    return ergebnis


def vorschau_befehl(pfad, ziel_prefix):
    """Befehl fuer Vorschaubilder (Liste fuer subprocess) oder None, wenn nichts passt."""
    kl = pfad.lower()
    if kl.endswith(".pdf"):
        return ["pdftoppm", "-png", "-r", "60", pfad, ziel_prefix]
    if kl.endswith((".docx", ".pptx")):
        return ["soffice", "--headless", "--convert-to", "pdf", "--outdir", ziel_prefix, pfad]
    return None


# -- Bilder ------------------------------------------------------------------

def bildgroesse(daten):
    """(breite, hoehe) aus PNG, GIF oder JPEG; ValueError bei allem anderen."""
    if daten[:8] == b"\x89PNG\r\n\x1a\n" and len(daten) >= 24:
        return struct.unpack(">II", daten[16:24])
    if daten[:6] in (b"GIF87a", b"GIF89a") and len(daten) >= 10:
        return struct.unpack("<HH", daten[6:10])
    if daten[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(daten):
            if daten[i] != 0xFF:
                i += 1
                continue
            marke = daten[i + 1]
            if marke in (0xD8, 0x01) or 0xD0 <= marke <= 0xD7:
                i += 2
                continue
            laenge = struct.unpack(">H", daten[i + 2:i + 4])[0]
            if marke in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, b = struct.unpack(">HH", daten[i + 5:i + 9])
                return b, h
            i += 2 + laenge
    raise ValueError("Bildformat nicht erkannt (PNG, GIF oder JPEG)")


def pruefe_anzeige(breite, hoehe, ziel_breite, ziel_hoehe, zuschnitt=None):
    """Traegt das (zugeschnittene) Bild die Zielaufloesung?

    `zuschnitt`: `{x, y, w, h}` in Prozent. Rueckgabe: `faktor` (>1 heisst
    hochgerechnet), `ok` (faktor <= 1.25) und ein Hinweis."""
    for name, v in (("breite", breite), ("hoehe", hoehe),
                    ("ziel_breite", ziel_breite), ("ziel_hoehe", ziel_hoehe)):
        if isinstance(v, bool) or not isinstance(v, int) or v < 1 or v > 100000:
            raise ValueError(f"{name}: ganze Zahl ab 1")
    b, h = breite, hoehe
    if zuschnitt:
        if not all(isinstance(zuschnitt.get(k), (int, float)) and not isinstance(zuschnitt.get(k), bool)
                   for k in ("x", "y", "w", "h")) or not (
                0 < zuschnitt["w"] <= 100 and 0 < zuschnitt["h"] <= 100
                and 0 <= zuschnitt["x"] <= 100 - zuschnitt["w"]
                and 0 <= zuschnitt["y"] <= 100 - zuschnitt["h"]):
            raise ValueError("zuschnitt: x, y, w, h in Prozent, innerhalb des Bildes")
        b, h = breite * zuschnitt["w"] / 100, hoehe * zuschnitt["h"] / 100
    faktor = max(ziel_breite / b, ziel_hoehe / h)   # fuellend: groessere Achse entscheidet
    ok = faktor <= 1.25
    hinweis = ("Auflösung reicht" if faktor <= 1.0 else
               "Bild wird leicht hochgerechnet" if ok else
               f"Bild ist zu klein: Ausschnitt {int(b)}×{int(h)} px, Ziel {ziel_breite}×{ziel_hoehe} px")
    return {"ausschnitt": {"breite": int(b), "hoehe": int(h)}, "faktor": round(faktor, 2),
            "ok": ok, "hinweis": hinweis}
