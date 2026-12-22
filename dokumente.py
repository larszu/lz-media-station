#!/usr/bin/env python3
"""PDF und Praesentationen in Bilder je Seite umsetzen (#33).

PDF geht mit `pdftoppm` (poppler) direkt, PPTX/ODP/DOCX zuerst mit LibreOffice
nach PDF. Beide Programme sind freiwillig: fehlt eins, sagt `Fehlt` im
Klartext, welches Paket gebraucht wird — hochladen kann man trotzdem.

Animationen, Uebergaenge und Videos in Folien gehen dabei verloren; es
entstehen Standbilder.

Jeder Lauf vergibt NEUE Dateinamen (mit einem Kuerzel aus dem Inhalt). So
zeigt die Anzeige nach einem neuen Import sicher die neuen Seiten und nicht,
was sie unter demselben Namen noch im Speicher hat.
"""
import hashlib
import os
import re
import shutil
import subprocess
import tempfile

import seiten as S

LANGE_SEITE_PX = 1920
SEITEN_MAX = 200
ZEITGRENZE_S = 600
OFFICE = (".pptx", ".odp", ".docx")


class Fehlt(RuntimeError):
    """Ein freiwilliges Programm ist nicht installiert."""


def _brauche(programm, paket, wofuer):
    pfad = shutil.which(programm)
    if not pfad:
        raise Fehlt(f"Für {wofuer} fehlt {programm} auf der Station: sudo apt install {paket}")
    return pfad


def _lauf(zeile, was):
    try:
        r = subprocess.run(zeile, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=ZEITGRENZE_S)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"{was}: Zeitgrenze überschritten") from None
    if r.returncode:
        letzte = (r.stdout.decode("utf-8", "replace").strip().splitlines() or [""])[-1]
        raise RuntimeError(f"{was}: {letzte[:200] or f'Fehler {r.returncode}'}")


def seitenzahl(pfad):
    """Wie `seiten.seitenzahl`, aber auch fuer PDFs mit gepackten Seitenobjekten.

    Ab PDF 1.5 liegen die Seitenobjekte oft in komprimierten Stroemen; darin
    findet die Suche ohne Zusatzprogramm nichts, und die Station wiese ein
    einwandfreies PDF ab. `pdfinfo` kommt im selben Paket wie `pdftoppm`."""
    try:
        return S.seitenzahl(pfad)
    except ValueError:
        if not pfad.lower().endswith(".pdf"):
            raise
        try:
            pdfinfo = _brauche("pdfinfo", "poppler-utils", "PDF und Präsentationen")
        except Fehlt as e:
            raise ValueError(str(e)) from None
        try:
            aus = subprocess.run([pdfinfo, pfad], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, timeout=30).stdout
        except (OSError, subprocess.TimeoutExpired):
            raise ValueError("PDF: nicht lesbar") from None
        m = re.search(rb"^Pages:\s+([1-9]\d*)", aus, re.M)
        if not m:
            raise
        return int(m.group(1))


def setze_um(pfad, bild_ordner):
    """Ein Dokument in PNG-Seiten umsetzen; gibt die Dateinamen in Reihenfolge.

    Erst wenn alle Seiten da sind, landen sie im Bilderordner."""
    ext = os.path.splitext(pfad)[1].lower()
    pdftoppm = _brauche("pdftoppm", "poppler-utils", "PDF und Präsentationen")
    with open(pfad, "rb") as f:
        kuerzel = hashlib.sha256(f.read()).hexdigest()[:6]
    stamm = re.sub(r"[^A-Za-z0-9_-]+", "-", os.path.splitext(os.path.basename(pfad))[0]).strip("-")[:60] or "dokument"
    with tempfile.TemporaryDirectory() as tmp:
        quelle = pfad
        if ext in OFFICE:
            soffice = _brauche("soffice", "libreoffice-impress libreoffice-writer", "Präsentationen und Word")
            _lauf([soffice, f"-env:UserInstallation=file://{tmp}/profil", "--headless",
                   "--convert-to", "pdf", "--outdir", tmp, pfad], "LibreOffice")
            quelle = os.path.join(tmp, os.path.splitext(os.path.basename(pfad))[0] + ".pdf")
            if not os.path.isfile(quelle):
                raise RuntimeError("LibreOffice: Dokument nicht lesbar")
        # Die laengere Kante auf 1920 px: passt fuer quer und hochkant.
        _lauf([pdftoppm, "-png", "-scale-to", str(LANGE_SEITE_PX), "-l", str(SEITEN_MAX + 1),
               quelle, os.path.join(tmp, "seite")], "PDF")
        seiten = sorted((f for f in os.listdir(tmp) if re.match(r"^seite-\d+\.png$", f)),
                        key=lambda f: int(re.search(r"\d+", f).group()))
        if not seiten:
            raise RuntimeError("PDF: keine Seiten gefunden")
        if len(seiten) > SEITEN_MAX:
            raise RuntimeError(f"Höchstens {SEITEN_MAX} Seiten")
        os.makedirs(bild_ordner, exist_ok=True)
        namen = []
        for i, f in enumerate(seiten, 1):
            name = f"{stamm}-{kuerzel}-s{i:03d}.png"
            shutil.move(os.path.join(tmp, f), os.path.join(bild_ordner, name))
            namen.append(name)
    return namen


def ersetze_seiten(playlist, alt, neu):
    """Nach einem neuen Import: die alten Seiten durch die neuen ersetzen.

    Seite n tritt an die Stelle von Seite n und behaelt Standzeit und
    Gueltigkeit; Seiten, die es nicht mehr gibt, fallen weg. Zusaetzliche
    Seiten kommen dahinter — aber nur, wenn die Liste vorher ALLE Seiten
    zeigte. Wer eine Auswahl zusammengestellt hat, behaelt seine Auswahl."""
    platz = {name: i for i, name in enumerate(alt)}
    ergebnis, gefunden, letzte = [], set(), None
    for item in playlist:
        i = platz.get(item.get("name")) if item.get("typ") == "image" else None
        if i is None:
            ergebnis.append(item)
            continue
        gefunden.add(i)
        letzte = (len(ergebnis), item)
        if i < len(neu):
            ergebnis.append({**item, "name": neu[i]})
            letzte = (len(ergebnis), item)
    if letzte and len(gefunden) == len(alt):
        stelle, vorbild = letzte
        ergebnis[stelle:stelle] = [{**vorbild, "name": n} for n in neu[len(alt):]]
    return ergebnis
