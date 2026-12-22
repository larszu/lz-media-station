#!/usr/bin/env python3
"""Lebt der Kiosk-Browser auf diesem Geraet noch? — rein, ohne Flask.

WARUM. Stuerzt Chromium ganz ab, sieht `waechter.sh` das am Prozess. Stuerzt
nur der TAB ab, laeuft der Browser mit einer Fehlerseite weiter, und von
aussen ist alles in Ordnung (#77). Die Station selbst merkt es: ein lebender
Browser meldet sich, ein abgestuerzter Tab nicht.

DIE FALLE. Verstummt der Browser, kann auch jemand am Geraet auf eine ruhige
Seite gegangen sein (ESC fuehrt von der Anzeige in die Verwaltung). Den
Browser dann zu beenden, naehme ihm die Arbeit weg. Deshalb zaehlt, welche
Seite zuletzt geholt wurde: nur wer auf der ANZEIGE steht, muss sich melden.

Gezaehlt wird nur, was von diesem Geraet kommt und ein Browser ist. `curl`
aus start.sh oder ein Companion auf demselben Pi sind keiner.
"""
import threading
import time

#: So lange darf die Anzeige schweigen. Sie meldet sich alle 5 bis 10 s.
STILLE_S = 60.0

SEITEN = ("/", "/admin", "/display", "/login")

#: Seitenaufrufe, die nicht der Kiosk sind: die Vorschau im Editor, das
#: Fenster „Was laeuft gerade" und der unsichtbare Browser des IPTV-Kanals.
NEBENBEI = ("vorschau=1", "zuschauen=1", "kanal=1")


def ist_browser(kennung):
    return "Mozilla/" in (kennung or "")


class Kioskwache:
    def __init__(self, uhr=time.monotonic):
        self._uhr = uhr
        self._sperre = threading.Lock()
        self._start = uhr()
        self._seite = None
        self._kontakt = None

    def gesehen(self, pfad, abfrage="", herkunft=""):
        """Ein Browser dieses Geraets hat `pfad` geholt."""
        if any(n in (abfrage or "") or n in (herkunft or "") for n in NEBENBEI):
            return
        with self._sperre:
            self._kontakt = self._uhr()
            if pfad in SEITEN:
                self._seite = pfad
            elif pfad == "/api/anzeige/puls":
                # Nach einem Neustart des Servers laeuft die Anzeige weiter,
                # ohne die Seite neu zu holen.
                self._seite = "/display"

    def zustand(self):
        with self._sperre:
            jetzt = self._uhr()
            stille = jetzt - (self._start if self._kontakt is None else self._kontakt)
            # Ohne jeden Kontakt seit dem Start des Servers steht der Browser
            # auf seiner eigenen Fehlerseite („nicht erreichbar"): von dort
            # kommt er allein nicht zurueck.
            wartet_auf_puls = self._seite in (None, "/display")
            return {"seite": self._seite, "stille_s": round(stille, 1),
                    "haengt": wartet_auf_puls and stille > STILLE_S}
