#!/usr/bin/env python3
"""Raumschild: Raumname, frei/belegt, aktueller/naechster Termin, Check-in.

Fuer kleine Tablets und Pi-Displays vor dem Raum. Rein (ohne Flask und ohne
Netz, die Uhrzeit wird hereingereicht): aus der Terminliste eines Kalenders
(ICS-Link; ein veroeffentlichter Kalender von Microsoft 365, Google oder
CalDAV liefert einen) wird der Zustand des Raums.

Zustaende und Randfarbe (`farbe`, auch fuer einen LED-Streifen):

- `frei`      gruen   — kein Termin; Text sagt, wie lange noch frei
- `bald`      orange  — der naechste Termin beginnt in `vorlauf_min` Minuten
- `eincheck`  orange  — ein Termin laeuft, ist aber noch nicht eingecheckt
- `belegt`    rot     — ein Termin laeuft (eingecheckt oder ohne Check-in-Pflicht)

Ohne Check-in nach `freigabe_min` Minuten nach Beginn gilt der Termin als
verfallen: der Raum ist wieder frei. Spontan gebuchte Termine (am Schild)
zaehlen wie Kalendertermine und verlangen keinen Check-in.
"""
from datetime import datetime, timedelta

VORGABE = {
    "raumname": "Raum",
    "ics_url": "",
    "checkin_pflicht": True,
    "freigabe_min": 10,
    "vorlauf_min": 10,
    "spontan_min": 30,
}
GRENZEN = {"freigabe_min": (1, 120), "vorlauf_min": (1, 120), "spontan_min": (5, 240)}
RAUMNAME_MAX = 60
URL_MAX = 500


def pruefe_einstellung(daten, alt):
    """Neue Einstellung aus `daten` auf Basis von `alt`. ValueError nennt das Feld."""
    if not isinstance(daten, dict):
        raise ValueError("Objekt erwartet")
    neu = dict(alt)
    if "raumname" in daten:
        t = daten["raumname"]
        if not isinstance(t, str) or not t.strip() or len(t) > RAUMNAME_MAX:
            raise ValueError(f"raumname: Text mit 1 bis {RAUMNAME_MAX} Zeichen")
        neu["raumname"] = t.strip()
    if "ics_url" in daten:
        u = daten["ics_url"]
        if not isinstance(u, str) or len(u) > URL_MAX or (
                u and not u.startswith(("http://", "https://"))):
            raise ValueError("ics_url: leer oder eine http(s)-Adresse")
        neu["ics_url"] = u.strip()
    if "checkin_pflicht" in daten:
        if not isinstance(daten["checkin_pflicht"], bool):
            raise ValueError("checkin_pflicht: true/false")
        neu["checkin_pflicht"] = daten["checkin_pflicht"]
    for feld, (lo, hi) in GRENZEN.items():
        if feld in daten:
            v = daten[feld]
            if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
                raise ValueError(f"{feld}: ganze Zahl von {lo} bis {hi}")
            neu[feld] = v
    return neu


def schluessel(termin):
    """Kennung eines Termins fuer den Check-in (Beginn + Titel)."""
    return f"{termin['start']}|{termin.get('titel', '')}"


def _zeit(iso):
    return datetime.fromisoformat(iso)


def _min(delta):
    return max(0, int(delta.total_seconds() // 60))


def _dauer_text(minuten):
    if minuten >= 120:
        return f"{minuten // 60} Stunden"
    if minuten >= 60:
        return "1 Stunde" if minuten == 60 else f"1 Stunde {minuten - 60} Min"
    return f"{minuten} Min"


def zustand(termine, jetzt, einstellung, eingecheckt=()):
    """Der Zustand des Raums zum Zeitpunkt `jetzt` (naives datetime)."""
    e = {**VORGABE, **einstellung}
    laufend = None
    folgend = None
    for t in sorted(termine, key=lambda x: x["start"]):
        if t.get("ganztags"):
            continue
        start, ende = _zeit(t["start"]), _zeit(t["ende"])
        if start <= jetzt < ende:
            gecheckt = (not e["checkin_pflicht"] or t.get("spontan")
                        or schluessel(t) in eingecheckt)
            verfallen = (not gecheckt
                         and jetzt >= start + timedelta(minutes=e["freigabe_min"]))
            if verfallen:
                continue   # nicht eingecheckt, Frist um: der Raum ist frei
            if laufend is None:
                laufend = (t, gecheckt, ende)
        elif start > jetzt and folgend is None:
            folgend = (t, start)
    basis = {"raumname": e["raumname"], "uhr": jetzt.strftime("%H:%M"),
             "aktuell": None, "naechster": None}
    if folgend:
        basis["naechster"] = {"titel": folgend[0].get("titel", ""),
                              "start": folgend[0]["start"],
                              "ende": folgend[0]["ende"]}
    if laufend:
        t, gecheckt, ende = laufend
        basis["aktuell"] = {"titel": t.get("titel", ""), "start": t["start"],
                            "ende": t["ende"], "key": schluessel(t)}
        rest = _min(ende - jetzt)
        if not gecheckt:
            frist = _zeit(t["start"]) + timedelta(minutes=e["freigabe_min"])
            return {**basis, "zustand": "eincheck", "farbe": "orange",
                    "text": f"{t.get('titel', 'Termin')}: bitte einchecken "
                            f"(noch {_dauer_text(_min(frist - jetzt))})",
                    "checkin_moeglich": True}
        return {**basis, "zustand": "belegt", "farbe": "rot",
                "text": f"Belegt, noch {_dauer_text(rest)}", "checkin_moeglich": False}
    if folgend:
        bis_start = _min(folgend[1] - jetzt)
        titel = folgend[0].get("titel", "Termin")
        if bis_start <= e["vorlauf_min"]:
            return {**basis, "zustand": "bald", "farbe": "orange",
                    "text": f"{titel} beginnt in {_dauer_text(bis_start)}",
                    "checkin_moeglich": False}
        return {**basis, "zustand": "frei", "farbe": "gruen",
                "text": f"Frei für {_dauer_text(bis_start)}", "checkin_moeglich": False}
    return {**basis, "zustand": "frei", "farbe": "gruen",
            "text": "Frei", "checkin_moeglich": False}


def spontan_termin(jetzt, minuten, titel="Spontan gebucht"):
    """Ein am Schild gebuchter Termin ab `jetzt`."""
    return {"start": jetzt.replace(microsecond=0).isoformat(),
            "ende": (jetzt.replace(microsecond=0) + timedelta(minutes=minuten)).isoformat(),
            "titel": titel, "spontan": True}


def kann_spontan_buchen(termine, jetzt, minuten, einstellung):
    """Nur wenn der Raum frei ist UND der naechste Termin nicht hineinragt."""
    z = zustand(termine, jetzt, einstellung)
    if z["zustand"] not in ("frei", "bald"):
        return False
    if z["naechster"] and _zeit(z["naechster"]["start"]) < jetzt + timedelta(minutes=minuten):
        return False
    return True
