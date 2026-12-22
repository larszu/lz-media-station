#!/usr/bin/env python3
"""Videos im Hintergrund in ein Format wandeln, das der Pi fluessig spielt (#32).

Ziel: H.264 High, hoechstens 1920x1080 (hochkant 1080x1920), hoechstens 30 Bilder/s, AAC, MP4 mit
`+faststart` — dieselben Grenzen, vor denen `medien_check.py` warnt.

EINE ZUR ZEIT. Der Pi 5 hat keinen H.264-Encoder in Hardware; es rechnet die
CPU, die nebenbei die Ausstellung zeigt. Deshalb eine Warteschlange mit einem
Faden, `ffmpeg` mit niedriger Prioritaet, und Abbrechen geht jederzeit.

DAS ORIGINAL BLEIBT, bis jemand das Ergebnis uebernimmt. Erst dann tritt die
neue Datei an seine Stelle. `.mp4` behaelt dabei den Namen; aus `film.mov`
wird `film.mp4`, und `ersetze_name` zieht jede Verwendung mit.

Teil 1 (Befehl, Fortschritt, Namen) ist rein, Teil 2 (`Warteschlange`) kennt
Dateien und Prozesse, aber weder Flask noch die Konfiguration.
"""
import json
import os
import shutil
import subprocess
import threading

import medien_check

RESERVE_B = 500 * 1024 * 1024
ENDUNG_TEIL = ".teil"


# ---- Teil 1: rein -----------------------------------------------------------

def zielrate(bruch):
    """Bildrate als Bruchtext fuer ffmpeg oder None (so lassen).

    50 -> 25 und 60 -> 30: genau jedes zweite Bild, das ruckelt nicht."""
    rate = medien_check._bildrate(bruch)
    if not rate or rate <= medien_check.MAX_BILDRATE:
        return None
    zaehler, _, nenner = str(bruch).partition("/")
    if rate <= 2 * medien_check.MAX_BILDRATE:
        return f"{zaehler}/{int(nenner) * 2}"
    return "30"


def befehl(quelle, ziel, bildrate=None):
    """Die ffmpeg-Zeile. Verkleinert, vergroessert nie, haelt das Seitenverhaeltnis."""
    b, h = medien_check.MAX_BREITE, medien_check.MAX_HOEHE
    zeile = ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-y",
             "-progress", "pipe:1", "-nostats", "-i", quelle,
             "-map", "0:v:0", "-map", "0:a?", "-sn", "-dn",
             "-vf", f"scale=w='min(if(gt(ih,iw),{h},{b}),iw)':h='min(if(gt(ih,iw),{b},{h}),ih)':"
                    "force_original_aspect_ratio=decrease:force_divisible_by=2,format=yuv420p"]
    rate = zielrate(bildrate)
    if rate:
        zeile += ["-r", rate]
    return zeile + ["-c:v", "libx264", "-profile:v", "high", "-preset", "veryfast",
                    "-crf", "21", "-maxrate", "15M", "-bufsize", "30M",
                    "-c:a", "aac", "-b:a", "160k",
                    "-movflags", "+faststart", "-f", "mp4", ziel]


def fortschritt(zeile, dauer_s):
    """Prozent (0..99) aus einer Zeile von `-progress`, sonst None."""
    name, _, wert = zeile.strip().partition("=")
    if name != "out_time_us" or not dauer_s:
        return None
    try:
        return max(0, min(99, int(int(wert) / 10_000 / dauer_s)))
    except ValueError:
        return None


def freier_name(name, belegt):
    """`film.mov` -> `film-1080p.mp4`; ist das vergeben, `film-1080p-2.mp4`."""
    stamm = os.path.splitext(name)[0]
    n = 1
    while True:
        neu = f"{stamm}-1080p{'' if n == 1 else f'-{n}'}.mp4"
        if neu not in belegt:
            return neu
        n += 1


def endname(name, belegt):
    """Unter welchem Namen das Ergebnis das Original abloest."""
    stamm, ext = os.path.splitext(name)
    if ext.lower() == ".mp4":
        return name
    neu, n = f"{stamm}.mp4", 2
    while neu in belegt:
        neu, n = f"{stamm}-{n}.mp4", n + 1
    return neu


def ersetze_name(daten, alt, neu):
    """Jede Verwendung eines Dateinamens in verschachtelten Daten ersetzen.

    Trifft Werte UND Schluessel (Untertitel haengen am Videonamen). Aendert an
    Ort und Stelle; True, wenn etwas ersetzt wurde."""
    getroffen = False
    if isinstance(daten, dict):
        for k in list(daten):
            if daten[k] == alt:
                daten[k] = neu
                getroffen = True
            else:
                getroffen = ersetze_name(daten[k], alt, neu) or getroffen
            if k == alt:
                daten[neu] = daten.pop(k)
                getroffen = True
    elif isinstance(daten, list):
        for i, w in enumerate(daten):
            if w == alt:
                daten[i] = neu
                getroffen = True
            else:
                getroffen = ersetze_name(w, alt, neu) or getroffen
    return getroffen


# ---- Teil 2: Dateien und Prozesse -------------------------------------------

def verfuegbar():
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def miss(pfad):
    """(dauer_s, bildrate) per ffprobe; (None, None), wenn es nicht geht."""
    try:
        roh = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=avg_frame_rate:format=duration", "-of", "json", pfad],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20, check=True).stdout
        d = json.loads(roh)
        return float(d["format"]["duration"]), d["streams"][0].get("avg_frame_rate")
    except Exception:  # noqa: BLE001 — ohne Messung laeuft die Umwandlung ohne Prozent
        return None, None


def _kennung(pfad):
    s = os.stat(pfad)
    return [s.st_size, s.st_mtime_ns]


class Warteschlange:
    """Auftraege `{name, stand, prozent, neu, fehler}` mit
    `stand` = wartet | laeuft | fertig | fehler."""

    def __init__(self, ordner, melde=lambda: None, offene=(), umbenannt=lambda alt, neu: None):
        self.ordner = ordner
        self.melde = melde
        #: Ein fertiges Ergebnis steht wie jedes Video in der Bibliothek und kann
        #: schon in einem Layout liegen. Verschwindet sein Name, erfaehrt es der Aufrufer.
        self.umbenannt = umbenannt
        self._sperre = threading.RLock()
        self._prozess = None
        self._faden = None
        #: Fertige, noch nicht uebernommene Ergebnisse ueberleben einen Neustart.
        self.auftraege = [dict(a) for a in offene
                          if isinstance(a, dict) and a.get("stand") == "fertig"
                          and os.path.isfile(self._pfad(a.get("name")))
                          and os.path.isfile(self._pfad(a.get("neu")))]
        self._raeume_reste()

    def _pfad(self, name):
        return os.path.join(self.ordner, os.path.basename(str(name or "-")))

    def _raeume_reste(self):
        if os.path.isdir(self.ordner):
            for f in os.listdir(self.ordner):
                if f.endswith(".mp4" + ENDUNG_TEIL):
                    os.remove(os.path.join(self.ordner, f))

    def _finde(self, name):
        return next((a for a in self.auftraege if a["name"] == name), None)

    def zustand(self):
        with self._sperre:
            return [{k: v for k, v in a.items() if k != "kennung"} for a in self.auftraege]

    def fertige(self):
        with self._sperre:
            return [dict(a) for a in self.auftraege if a["stand"] == "fertig"]

    def hinzu(self, name):
        """Ein Video einreihen. ValueError sagt, was dagegen spricht."""
        pfad = self._pfad(name)
        if not verfuegbar():
            raise ValueError("ffmpeg fehlt auf dieser Station")
        if not os.path.isfile(pfad):
            raise ValueError("Datei nicht gefunden")
        with self._sperre:
            alt = self._finde(name)
            if alt and alt["stand"] in ("wartet", "laeuft"):
                return
            if alt:
                self.entferne(name)
            self.auftraege.append({"name": name, "stand": "wartet", "prozent": 0,
                                   "neu": None, "fehler": None})
            if self._faden is None:
                self._faden = threading.Thread(target=self._arbeite, daemon=True)
                self._faden.start()
        self.melde()

    def entferne(self, name):
        """Abbrechen, verwerfen oder eine Fehlermeldung wegraeumen. Das Original bleibt."""
        with self._sperre:
            a = self._finde(name)
            if not a:
                return False
            self.auftraege.remove(a)
            if a["stand"] == "laeuft" and self._prozess:
                self._prozess.kill()
            if a["stand"] == "fertig":
                self.umbenannt(a["neu"], name)
                self._loesche(self._pfad(a["neu"]))
        self.melde()
        return True

    def uebernimm(self, name):
        """Das Ergebnis tritt an die Stelle des Originals. Gibt den neuen Namen."""
        with self._sperre:
            a = self._finde(name)
            if not a or a["stand"] != "fertig":
                raise ValueError("Zu dieser Datei gibt es kein fertiges Ergebnis")
            alt, neu = self._pfad(name), self._pfad(a["neu"])
            if not os.path.isfile(neu) or not os.path.isfile(alt) or _kennung(alt) != a["kennung"]:
                raise ValueError("Die Datei wurde inzwischen geändert. Bitte neu umwandeln.")
            ziel = endname(name, set(os.listdir(self.ordner)))
            os.replace(neu, self._pfad(ziel))
            self.umbenannt(a["neu"], ziel)
            self.auftraege.remove(a)
        self.melde()
        return ziel

    def loesche_original(self, name):
        self._loesche(self._pfad(name))

    @staticmethod
    def _loesche(pfad):
        try:
            os.remove(pfad)
        except OSError:
            pass

    def _arbeite(self):
        while True:
            with self._sperre:
                a = next((x for x in self.auftraege if x["stand"] == "wartet"), None)
                if a is None:
                    self._faden = None
                    return
                a["stand"] = "laeuft"
            self.melde()
            try:
                self._wandle(a)
            except Exception as e:  # noqa: BLE001 — ein Fehler darf die Schlange nicht anhalten
                with self._sperre:
                    a.update(stand="fehler", fehler=str(e)[:300])
            self.melde()

    def _wandle(self, a):
        quelle = self._pfad(a["name"])
        kennung = _kennung(quelle)
        # Kein Ergebnis ist groesser als 15 Mbit/s erlauben, aber das Original
        # liegt daneben: lieber vorher ablehnen als die Karte fuellen.
        if shutil.disk_usage(self.ordner).free < kennung[0] + RESERVE_B:
            raise RuntimeError("Zu wenig Speicherplatz")
        neu = freier_name(a["name"], set(os.listdir(self.ordner)))
        teil = self._pfad(neu + ENDUNG_TEIL)
        dauer, rate = miss(quelle)
        zeile = befehl(quelle, teil, rate)
        if shutil.which("nice"):
            zeile = ["nice", "-n", "15"] + zeile
        try:
            with self._sperre:
                if a not in self.auftraege:
                    return
                p = self._prozess = subprocess.Popen(
                    zeile, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
            meldung = ""
            with p.stdout:
                for z in p.stdout:
                    prozent = fortschritt(z, dauer)
                    if prozent is not None and prozent != a["prozent"]:
                        a["prozent"] = prozent
                        self.melde()
                    elif "=" not in z and z.strip():
                        meldung = z.strip()
            p.wait()
            with self._sperre:
                self._prozess = None
                if a not in self.auftraege:      # abgebrochen
                    return
                if p.returncode:
                    raise RuntimeError(meldung or f"ffmpeg endete mit {p.returncode}")
                os.replace(teil, self._pfad(neu))
                a.update(stand="fertig", prozent=100, neu=neu, kennung=kennung,
                         mb_alt=round(kennung[0] / 1e6, 1),
                         mb_neu=round(os.path.getsize(self._pfad(neu)) / 1e6, 1))
        finally:
            self._loesche(teil)
