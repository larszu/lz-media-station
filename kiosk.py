#!/usr/bin/env python3
"""Touch-Kiosk: vom laufenden Programm in eine zuruecksetzbare Sitzung wechseln.

Ein Besucher beruehrt einen Beitrag im Programm und landet in der
interaktiven Mediathek (Wegweiser, Webseite, Medienbibliothek). Nach
Inaktivitaet wird **alles** zurueckgesetzt — Navigation, Eingaben,
Suchbegriffe — und das reguelaere Programm laeuft weiter. Der naechste
Besucher sieht nichts vom Vorgaenger.

REIN: ohne Flask, ohne Netz, ohne Platte; die Zeit wird hereingereicht. Die
Sitzung lebt nur im Speicher und wird beim Zuruecksetzen nicht archiviert —
auch ein Neustart oder ein Ausfall des Netzes laesst nichts zurueck.
"""
import threading

ZIEL_TYPEN = ("wegweiser", "web", "bibliothek")
INAKTIV_MIN_S = 5
INAKTIV_MAX_S = 3600
INAKTIV_VORGABE_S = 60
MAX_BEITRAEGE = 100
MAX_DATEN = 50
WERT_MAX = 500


def pruefe_einstellung(roh):
    """`{inaktiv_s, ziele: {beitrag: {typ, ziel}}}` pruefen. ValueError nennt das Feld."""
    if not isinstance(roh, dict):
        raise ValueError("Objekt erwartet")
    inaktiv = roh.get("inaktiv_s", INAKTIV_VORGABE_S)
    if isinstance(inaktiv, bool) or not isinstance(inaktiv, int) \
            or not INAKTIV_MIN_S <= inaktiv <= INAKTIV_MAX_S:
        raise ValueError(f"inaktiv_s: ganze Zahl von {INAKTIV_MIN_S} bis {INAKTIV_MAX_S}")
    ziele = roh.get("ziele", {})
    if not isinstance(ziele, dict) or len(ziele) > MAX_BEITRAEGE:
        raise ValueError(f"ziele: Objekt mit hoechstens {MAX_BEITRAEGE} Beitraegen")
    sauber = {}
    for beitrag, z in ziele.items():
        if not isinstance(beitrag, str) or not beitrag or len(beitrag) > 120:
            raise ValueError("ziele: Beitragsname 1 bis 120 Zeichen")
        if not isinstance(z, dict) or z.get("typ") not in ZIEL_TYPEN:
            raise ValueError(f"ziele.{beitrag}.typ: {'|'.join(ZIEL_TYPEN)}")
        ziel = z.get("ziel", "")
        if not isinstance(ziel, str) or len(ziel) > 500:
            raise ValueError(f"ziele.{beitrag}.ziel: Text bis 500 Zeichen")
        if z["typ"] == "web" and not ziel.startswith(("http://", "https://")):
            raise ValueError(f"ziele.{beitrag}.ziel: eine http(s)-Adresse")
        sauber[beitrag] = {"typ": z["typ"], "ziel": ziel}
    return {"inaktiv_s": inaktiv, "ziele": sauber}


class Kiosk:
    def __init__(self, einstellung=None):
        self._sperre = threading.Lock()
        self.einstellung = einstellung or {"inaktiv_s": INAKTIV_VORGABE_S, "ziele": {}}
        self._leeren()

    def _leeren(self):
        self.aktiv = False
        self.beitrag = None
        self.seite = None
        self.pfad = []
        self.daten = {}
        self.letzte_eingabe = 0.0
        self.besucher = getattr(self, "besucher", 0)

    def beruehrt(self, beitrag, jetzt):
        """Ein Beitrag wurde beruehrt: Kiosk starten, wenn er ein Ziel hat."""
        with self._sperre:
            z = self.einstellung["ziele"].get(beitrag)
            if z is None:
                return None
            self._leeren()
            self.besucher += 1
            self.aktiv = True
            self.beitrag = beitrag
            self.seite = z["ziel"]
            self.letzte_eingabe = float(jetzt)
            return dict(z)

    def eingabe(self, jetzt, schluessel=None, wert=None):
        """Jede Beruehrung verlaengert die Sitzung; Eingaben bleiben nur hier."""
        with self._sperre:
            if not self.aktiv:
                return False
            self.letzte_eingabe = float(jetzt)
            if schluessel is not None:
                if not isinstance(schluessel, str) or not schluessel or len(schluessel) > 60:
                    raise ValueError("schluessel: Text mit 1 bis 60 Zeichen")
                if not isinstance(wert, (str, int, float, bool)) or (
                        isinstance(wert, str) and len(wert) > WERT_MAX):
                    raise ValueError(f"wert: Text bis {WERT_MAX} Zeichen oder Zahl")
                if schluessel not in self.daten and len(self.daten) >= MAX_DATEN:
                    raise ValueError(f"hoechstens {MAX_DATEN} Eingaben je Sitzung")
                self.daten[schluessel] = wert
            return True

    def navigiere(self, seite, jetzt):
        with self._sperre:
            if not self.aktiv:
                return False
            if not isinstance(seite, str) or not seite or len(seite) > 500:
                raise ValueError("seite: Text mit 1 bis 500 Zeichen")
            if self.seite:
                self.pfad.append(self.seite)
            self.pfad = self.pfad[-30:]
            self.seite = seite
            self.letzte_eingabe = float(jetzt)
            return True

    def zurueck(self, jetzt):
        with self._sperre:
            if not self.aktiv or not self.pfad:
                return False
            self.seite = self.pfad.pop()
            self.letzte_eingabe = float(jetzt)
            return True

    def beenden(self):
        with self._sperre:
            war = self.aktiv
            self._leeren()
            return war

    def tick(self, jetzt):
        """Nach Inaktivitaet zuruecksetzen. True, wenn gerade zurueckgesetzt wurde."""
        with self._sperre:
            if self.aktiv and float(jetzt) - self.letzte_eingabe >= self.einstellung["inaktiv_s"]:
                self._leeren()
                return True
            return False

    def zustand(self):
        with self._sperre:
            return {"modus": "kiosk" if self.aktiv else "programm", "beitrag": self.beitrag,
                    "seite": self.seite, "pfad": list(self.pfad), "daten": dict(self.daten),
                    "inaktiv_s": self.einstellung["inaktiv_s"], "besucher": self.besucher}
