#!/usr/bin/env python3
"""Fernsteuerbare Timer: Redezeit, Pause, Countdown bis zum Beginn (#54).

Anders als der Zaehler (`zaehler`, laeuft auf ein Datum zu) wird ein Timer
bedient: starten, anhalten, zurueck, eine Minute mehr. Bedient wird aus der
Verwaltung oder ueber HTTP (Companion), gezeigt im Widget `timer`.

EIN TIMER GEHOERT ZU EINEM LAYOUT. Es gibt genau die Kennungen, die in einem
Layout als Widget `timer` stehen. Ein Tippfehler im Companion-Knopf wird so ein
Fehler und kein unsichtbarer zweiter Timer.

DIE ZEIT. Verschickt wird, wie viel VERGANGEN ist, nicht wann gestartet wurde:
die Anzeige zaehlt ab Empfang mit ihrer eigenen Uhr weiter, und niemand muss
Uhren abgleichen. Im Speicher rechnet die Station monoton (ein Zeitabgleich
verstellt keinen laufenden Timer); in der Datei steht die Uhrzeit, damit ein
laufender Timer einen Neustart ueberlebt.
"""
import math
import re
import threading
import time

KENNUNG = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
DAUER_MAX_S = 359999        # 99:59:59
VORGABE_S = 300
RICHTUNGEN = ("runter", "hoch")
AKTIONEN = ("start", "pause", "umschalten", "reset", "stellen", "plus")


def text(sekunden):
    """12 -> „0:12", 3725 -> „1:02:05", -5 -> „-0:05"."""
    s = abs(int(sekunden))
    kopf = f"{s // 3600}:{s % 3600 // 60:02d}" if s >= 3600 else str(s // 60)
    return f"{'-' if sekunden < 0 else ''}{kopf}:{s % 60:02d}"


def kennungen(config):
    """Alle Timer, die in einem Layout stehen, in der Reihenfolge der Layouts."""
    heraus = []
    for layout in (config.get("layouts") or {}).values():
        for region in layout.get("regionen") or []:
            w = region.get("widget") or {}
            if region.get("typ") == "widget" and w.get("typ") == "timer":
                tid = w.get("timer") or "timer"
                if isinstance(tid, str) and KENNUNG.match(tid) and tid not in heraus:
                    heraus.append(tid)
    return heraus


def _zahl(daten, feld, kleinste, groesste):
    wert = daten.get(feld)
    if isinstance(wert, bool) or not isinstance(wert, (int, float)) or not kleinste <= wert <= groesste:
        raise ValueError(f"{feld}: Zahl von {kleinste} bis {groesste}")
    return wert


class Timer:
    def __init__(self, gespeichert=None, uhr=time.monotonic, wanduhr=time.time):
        self._uhr, self._wanduhr = uhr, wanduhr
        self._lock = threading.Lock()
        #: {id: {dauer_s, richtung, stand_s, seit}} — `seit` monoton oder None.
        self._t = {}
        for tid, roh in (gespeichert or {}).items():
            try:
                stand, dauer, seit = float(roh["stand_s"]), float(roh["dauer_s"]), roh.get("seit")
                richtung = roh["richtung"] if roh["richtung"] in RICHTUNGEN else "runter"
                if seit is not None:
                    stand += max(0.0, wanduhr() - float(seit))
                if not (math.isfinite(stand) and math.isfinite(dauer)):
                    continue
            except (KeyError, TypeError, ValueError):
                continue
            self._t[tid] = {"dauer_s": dauer, "richtung": richtung, "stand_s": stand,
                            "seit": uhr() if seit is not None else None}

    def _hole(self, tid):
        return self._t.setdefault(tid, {"dauer_s": VORGABE_S, "richtung": "runter", "stand_s": 0.0, "seit": None})

    def _vergangen(self, t):
        return t["stand_s"] + (self._uhr() - t["seit"] if t["seit"] is not None else 0.0)

    def stand(self, tid):
        with self._lock:
            return self._stand(tid)

    def _stand(self, tid):
        t = self._hole(tid)
        vergangen = self._vergangen(t)
        # Herunter wird aufgerundet: 5:00 steht eine volle Sekunde, und 0:00
        # kommt genau, wenn die Zeit um ist.
        wert = math.floor(vergangen) if t["richtung"] == "hoch" else math.ceil(t["dauer_s"] - vergangen)
        return {"id": tid, "richtung": t["richtung"], "dauer_s": t["dauer_s"], "laeuft": t["seit"] is not None,
                "vergangen_s": round(vergangen, 3), "text": text(wert),
                "abgelaufen": t["richtung"] == "runter" and vergangen >= t["dauer_s"]}

    def tue(self, tid, aktion, daten=None):
        """Eine Aktion ausfuehren, neuen Stand zurueck. ValueError nennt das Feld."""
        daten = daten or {}
        if aktion not in AKTIONEN:
            raise ValueError(f"aktion: {'|'.join(AKTIONEN)}")
        with self._lock:
            t = dict(self._hole(tid))
            jetzt = self._uhr()
            if aktion == "umschalten":
                aktion = "pause" if t["seit"] is not None else "start"
            neu = "dauer_s" in daten or "richtung" in daten
            if aktion == "stellen" and not neu:
                raise ValueError("dauer_s: fehlt")
            if aktion in ("start", "stellen") and neu:
                if "dauer_s" in daten:
                    t["dauer_s"] = _zahl(daten, "dauer_s", 1, DAUER_MAX_S)
                    t["richtung"] = "runter"
                if "richtung" in daten:
                    if daten["richtung"] not in RICHTUNGEN:
                        raise ValueError(f"richtung: {'|'.join(RICHTUNGEN)}")
                    t["richtung"] = daten["richtung"]
                t.update(stand_s=0.0, seit=None)
            if aktion == "start" and t["seit"] is None:
                t["seit"] = jetzt
            elif aktion == "pause":
                t.update(stand_s=self._vergangen(t), seit=None)
            elif aktion == "reset":
                t.update(stand_s=0.0, seit=None)
            elif aktion == "plus":
                # Mehr Zeit heisst: weniger ist vergangen. So bleibt die
                # eingestellte Dauer, und Reset fuehrt auf sie zurueck.
                n = _zahl(daten, "sekunden", -DAUER_MAX_S, DAUER_MAX_S)
                t["stand_s"] += n if t["richtung"] == "hoch" else -n
                if t["richtung"] == "hoch":
                    t["stand_s"] = max(t["stand_s"], t["stand_s"] - self._vergangen(t))
            self._t[tid] = t
            return self._stand(tid)

    def fuer_datei(self, behalten):
        """Zum Speichern: nur Timer aus `behalten`, `seit` als Uhrzeit."""
        with self._lock:
            return {tid: dict(t, seit=None if t["seit"] is None else self._wanduhr() - (self._uhr() - t["seit"]))
                    for tid, t in self._t.items() if tid in behalten}
