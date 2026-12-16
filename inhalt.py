#!/usr/bin/env python3
"""Inhalts-Modus fuer Display 2: Capture-Quellen, letzte gewinnt, Ruhebild.

Im Konferenzraum ist Display 2 im Meeting dauerhaft geteilt; Quellen werden
hier umgeschaltet, nicht in Teams. Dieses Modul entscheidet rein (ohne Flask,
die Uhrzeit wird hereingereicht), was der Schirm zeigt:

- Eine Quelle meldet **Signal da** -> der Schirm schaltet auf sie um.
- Mehrere Quellen: die zuletzt eingesteckte gewinnt; eine Wahl per Steuerung
  (Companion/HTTP) haelt, solange ihre Quelle ein Signal hat.
- Keine Quelle mit Signal -> Ruhebild: Raumname, Uhr, Hinweis.
- Geschuetzte Quelle (HDCP): Capture-Karten liefern dafuer nur Schwarz. Statt
  eines Schwarzbilds zeigt der Schirm einen Hinweis.

HDCP: Capture-Karten duerfen HDCP-geschuetzte Signale nicht aufzeichnen; die
Quelle (Laptop, Streaming-Box) schaltet dann auf Schwarz oder verweigert das
Bild. Die Station kann das nicht umgehen. Sie erkennt es nur, wenn die Seite
`geschuetzt` mitmeldet (Signal vorhanden, aber Bild dauerhaft schwarz).
"""
import threading

VORGABE = {
    "raumname": "Konferenzraum",
    "ausgang": "display2",
    "hinweis": "USB-C einstecken oder drahtlos teilen",
}
RAUMNAME_MAX = 60
HINWEIS_MAX = 120
KENNUNG_MAX = 40


class Inhalt:
    def __init__(self):
        self._sperre = threading.Lock()
        self.einstellung = dict(VORGABE)
        self._quellen = {}   # id -> {"name", "signal", "seit", "geschuetzt"}
        self._wahl = None

    # -- Einstellung ---------------------------------------------------------
    def einstellen(self, daten):
        """Raumname/Ausgang/Hinweis setzen. ValueError nennt das Feld."""
        if not isinstance(daten, dict):
            raise ValueError("Objekt erwartet")
        neu = dict(self.einstellung)
        for feld, grenze in (("raumname", RAUMNAME_MAX), ("ausgang", KENNUNG_MAX),
                             ("hinweis", HINWEIS_MAX)):
            if feld in daten:
                wert = daten[feld]
                if not isinstance(wert, str) or not wert.strip() or len(wert) > grenze:
                    raise ValueError(f"{feld}: Text mit 1 bis {grenze} Zeichen")
                neu[feld] = wert.strip()
        with self._sperre:
            self.einstellung = neu
        return neu

    # -- Signal --------------------------------------------------------------
    def signal(self, quelle, an, jetzt, name=None, geschuetzt=False):
        """Eine Quelle meldet Signal (`an`) oder Signalverlust."""
        if not isinstance(quelle, str) or not quelle or len(quelle) > KENNUNG_MAX:
            raise ValueError(f"quelle: Kennung mit 1 bis {KENNUNG_MAX} Zeichen")
        with self._sperre:
            q = self._quellen.setdefault(
                quelle, {"name": name or quelle, "signal": False, "seit": 0.0,
                         "geschuetzt": False})
            if name:
                q["name"] = str(name)[:KENNUNG_MAX]
            if an and not q["signal"]:
                q["seit"] = float(jetzt)   # neu eingesteckt: die letzte gewinnt
            q["signal"] = bool(an)
            q["geschuetzt"] = bool(geschuetzt) if an else False
            if not an and self._wahl == quelle:
                self._wahl = None
        return dict(q)

    def waehlen(self, quelle):
        """Quelle per Steuerung festhalten; `None` hebt die Wahl auf."""
        with self._sperre:
            if quelle is not None and quelle not in self._quellen:
                raise ValueError(f"quelle: unbekannt ({quelle})")
            self._wahl = quelle

    # -- Entscheidung --------------------------------------------------------
    def ansicht(self, uhr_text=""):
        """Was der Schirm jetzt zeigt: `quelle`, `geschuetzt` oder `ruhe`."""
        with self._sperre:
            mit_signal = {k: v for k, v in self._quellen.items() if v["signal"]}
            e = dict(self.einstellung)
            if self._wahl in mit_signal:
                gewaehlt = self._wahl
            elif mit_signal:
                gewaehlt = max(mit_signal, key=lambda k: mit_signal[k]["seit"])
            else:
                gewaehlt = None
            quellen = [{"id": k, "name": v["name"], "signal": v["signal"],
                        "geschuetzt": v["geschuetzt"]}
                       for k, v in sorted(self._quellen.items())]
            if gewaehlt is None:
                return {"modus": "ruhe", "quelle": None, "raumname": e["raumname"],
                        "hinweis": e["hinweis"], "uhr": uhr_text, "ausgang": e["ausgang"],
                        "quellen": quellen}
            q = self._quellen[gewaehlt]
            if q["geschuetzt"]:
                return {"modus": "geschuetzt", "quelle": gewaehlt, "raumname": e["raumname"],
                        "hinweis": f"{q['name']}: Das Signal ist kopiergeschuetzt (HDCP) "
                                   "und kann nicht angezeigt werden.",
                        "uhr": uhr_text, "ausgang": e["ausgang"], "quellen": quellen}
            return {"modus": "quelle", "quelle": gewaehlt, "name": q["name"],
                    "raumname": e["raumname"], "ausgang": e["ausgang"], "quellen": quellen}
