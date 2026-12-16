#!/usr/bin/env python3
"""Drahtlos praesentieren: Sitzungen, PIN, eine Quelle zur Zeit.

Gaeste sollen ohne Kabel und ohne Installation auf Display 2 praesentieren
(AirPlay, Miracast, Browser-Teilen). Dieses Modul ist der Kern, der fuer alle
drei gleich gilt — rein, ohne Flask; die Zeit wird hereingereicht:

- **Sitzung** mit zufaelliger **PIN** je Meeting. Ohne laufende Sitzung nimmt
  niemand etwas an. Die PIN steht auf dem Ruhebild.
- **Eine Quelle gleichzeitig.** Meldet sich eine zweite, wartet sie auf
  Bestaetigung (`bestaetigen`); bis dahin laeuft die erste weiter.
- **Meeting-Ende** (`beenden`) trennt alle und macht die PIN ungueltig.
- Zu viele falsche PINs sperren die Quelle kurz (Raten ist sonst Einladung).

Die Quellen selbst sind getrennte Prozesse: AirPlay ueber UxPlay (GPLv3, ein
eigener Prozess, `airplay_befehl`), Miracast nur wenn `miracast_geeignet`
(WLAN mit P2P), Browser-Teilen ueber eine eigene Seite (WebRTC
`getDisplayMedia`). Welche davon auf diesem Geraet laufen kann, meldet
`verfuegbar`.
"""
import secrets
import shutil
import threading

QUELLEN = ("airplay", "miracast", "browser")
PIN_STELLEN = 6
FEHLVERSUCHE = 5
SPERRE_S = 60.0
PROGRAMME = {"airplay": "uxplay", "miracast": "miracle-wifid"}


def verfuegbar(finde=shutil.which):
    """Welche Wege dieses Geraet anbietet (Browser-Teilen braucht nichts extra)."""
    return {"browser": True,
            "airplay": finde(PROGRAMME["airplay"]) is not None,
            "miracast": finde(PROGRAMME["miracast"]) is not None}


def airplay_befehl(name):
    """Kommando fuer UxPlay als eigenen Prozess (Liste fuer subprocess)."""
    if not isinstance(name, str) or not name.strip() or len(name) > 40:
        raise ValueError("name: Text mit 1 bis 40 Zeichen")
    return [PROGRAMME["airplay"], "-n", name.strip(), "-nh"]


class Teilen:
    def __init__(self, zufall=secrets.randbelow):
        self._sperre = threading.Lock()
        self._zufall = zufall
        self._leeren()

    def _leeren(self):
        self.pin = None
        self.aktiv = None          # {"quelle","name","seit"}
        self.wartend = None        # {"quelle","name"}
        self._fehler = {}          # quelle -> (anzahl, gesperrt_bis)

    def starten(self):
        """Neues Meeting: neue PIN, nichts aktiv. Gibt die PIN zurueck."""
        with self._sperre:
            self._leeren()
            self.pin = f"{self._zufall(10 ** PIN_STELLEN):0{PIN_STELLEN}d}"
            return self.pin

    def beenden(self):
        """Meeting-Ende: alle trennen, PIN ungueltig."""
        with self._sperre:
            war = self.aktiv
            self._leeren()
            return war

    def anmelden(self, quelle, pin, name, jetzt):
        """Eine Quelle meldet sich. Ergebnis: `aktiv`, `wartet` oder ValueError/PermissionError."""
        if quelle not in QUELLEN:
            raise ValueError(f"quelle: {'|'.join(QUELLEN)}")
        if not isinstance(name, str) or not name.strip() or len(name) > 60:
            raise ValueError("name: Text mit 1 bis 60 Zeichen")
        with self._sperre:
            if self.pin is None:
                raise PermissionError("keine laufende Sitzung")
            anzahl, bis = self._fehler.get(quelle, (0, 0.0))
            if jetzt < bis:
                raise PermissionError("zu viele falsche PINs — kurz warten")
            if not isinstance(pin, str) or not secrets.compare_digest(pin, self.pin):
                anzahl += 1
                self._fehler[quelle] = (anzahl, jetzt + SPERRE_S if anzahl >= FEHLVERSUCHE else 0.0)
                if anzahl >= FEHLVERSUCHE:
                    self._fehler[quelle] = (0, jetzt + SPERRE_S)
                raise PermissionError("PIN falsch")
            self._fehler.pop(quelle, None)
            neu = {"quelle": quelle, "name": name.strip(), "seit": float(jetzt)}
            if self.aktiv is None or self.aktiv["quelle"] == quelle:
                self.aktiv = neu
                self.wartend = None
                return "aktiv"
            self.wartend = {"quelle": quelle, "name": neu["name"]}
            return "wartet"

    def bestaetigen(self, annehmen, jetzt):
        """Die wartende Quelle annehmen (ersetzt die aktive) oder ablehnen."""
        with self._sperre:
            if self.wartend is None:
                return False
            if annehmen:
                self.aktiv = {**self.wartend, "seit": float(jetzt)}
            self.wartend = None
            return True

    def trennen(self, quelle):
        with self._sperre:
            if self.aktiv and self.aktiv["quelle"] == quelle:
                self.aktiv = None
                return True
            return False

    def zustand(self, mit_pin=False):
        with self._sperre:
            z = {"sitzung": self.pin is not None, "aktiv": dict(self.aktiv) if self.aktiv else None,
                 "wartend": dict(self.wartend) if self.wartend else None}
            if mit_pin:
                z["pin"] = self.pin
            return z
