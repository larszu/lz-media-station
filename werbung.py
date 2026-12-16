#!/usr/bin/env python3
"""Werbeplaetze ueber SSP-Anbindungen mit Ausspielnachweis.

Displays mit wechselnden Werbekunden brauchen ueberpruefbare Ausspielungen.
Dieses Modul haelt drei Dinge auseinander:

- **Anbindungen** je Displaygruppe: mehrere optionale SSP-Quellen mit
  Prioritaet und Ersatzinhalt. `waehle` nimmt die hoechste Prioritaet, die
  aktiv UND gerade verfuegbar ist; sonst den Ersatz. Zugangsdaten zu einer
  SSP gehoeren nicht hierher (die Station gibt nur Kennungen weiter).
- **Nachweise** in drei getrennten Zaehlern: `ausgeliefert` (Anzeige hat den
  Spot bekommen), `wiedergegeben` (er lief wirklich) und `fehler`. Ein Spot,
  der ausgeliefert, aber nie gespielt wurde, darf nie als gelaufen zaehlen.
- **Aufbewahrung**: Telemetrie und Aenderungsprotokoll haben je eine Frist
  in Tagen. Ein Nachweis traegt eine eigene Kennung; liefert eine Anzeige nach
  einem Ausfall noch einmal nach, wird er nicht doppelt gezaehlt.

SQLite aus der Standardbibliothek; die Zeit kommt als ISO-Text herein.
"""
import re
import sqlite3
import threading

ARTEN = ("ausgeliefert", "wiedergegeben", "fehler")
KENNUNG = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
TAGE_MIN, TAGE_MAX = 1, 3650
VORGABE = {"gruppen": {}, "aufbewahrung": {"telemetrie_tage": 90, "protokoll_tage": 365}}


def pruefe_einstellung(roh):
    """`{gruppen: {gid: {anbindungen: [{ssp, prio, aktiv}], ersatz}}, aufbewahrung}`."""
    if not isinstance(roh, dict):
        raise ValueError("Objekt erwartet")
    gruppen = roh.get("gruppen", {})
    if not isinstance(gruppen, dict) or len(gruppen) > 100:
        raise ValueError("gruppen: Objekt mit hoechstens 100 Eintraegen")
    sauber = {}
    for gid, g in gruppen.items():
        if not isinstance(gid, str) or not KENNUNG.match(gid):
            raise ValueError(f"gruppen.{gid}: Kennung klein, Ziffern, Bindestrich")
        if not isinstance(g, dict):
            raise ValueError(f"gruppen.{gid}: Objekt erwartet")
        anb = g.get("anbindungen", [])
        if not isinstance(anb, list) or len(anb) > 10:
            raise ValueError(f"gruppen.{gid}.anbindungen: Liste mit hoechstens 10 Eintraegen")
        liste = []
        for i, a in enumerate(anb):
            if not isinstance(a, dict) or not isinstance(a.get("ssp"), str) or not KENNUNG.match(a["ssp"]):
                raise ValueError(f"gruppen.{gid}.anbindungen[{i}].ssp: Kennung")
            prio = a.get("prio", 1)
            if isinstance(prio, bool) or not isinstance(prio, int) or not 1 <= prio <= 100:
                raise ValueError(f"gruppen.{gid}.anbindungen[{i}].prio: ganze Zahl von 1 bis 100")
            liste.append({"ssp": a["ssp"], "prio": prio, "aktiv": a.get("aktiv", True) is not False})
        ers = g.get("ersatz")
        if ers is not None and (not isinstance(ers, dict) or not isinstance(ers.get("name"), str)
                                or not ers["name"]):
            raise ValueError(f"gruppen.{gid}.ersatz: Objekt mit name")
        sauber[gid] = {"anbindungen": liste, "ersatz": {"name": ers["name"]} if ers else None}
    auf = {**VORGABE["aufbewahrung"], **(roh.get("aufbewahrung") or {})}
    for feld in ("telemetrie_tage", "protokoll_tage"):
        v = auf.get(feld)
        if isinstance(v, bool) or not isinstance(v, int) or not TAGE_MIN <= v <= TAGE_MAX:
            raise ValueError(f"aufbewahrung.{feld}: ganze Zahl von {TAGE_MIN} bis {TAGE_MAX}")
    return {"gruppen": sauber, "aufbewahrung": {k: auf[k] for k in VORGABE["aufbewahrung"]}}


def waehle(einstellung, gruppe, verfuegbar):
    """Die Anbindung mit der hoechsten Prioritaet, die aktiv und verfuegbar ist.

    `verfuegbar`: Menge der gerade erreichbaren SSP-Kennungen. Gleiche
    Prioritaet: die zuerst genannte. Ohne Treffer: der Ersatz (oder None)."""
    g = einstellung["gruppen"].get(gruppe)
    if g is None:
        return None
    treffer = [a for a in g["anbindungen"] if a["aktiv"] and a["ssp"] in verfuegbar]
    if treffer:
        beste = min(range(len(treffer)), key=lambda i: (-treffer[i]["prio"], i))
        return {"quelle": "ssp", "ssp": treffer[beste]["ssp"]}
    if g["ersatz"]:
        return {"quelle": "ersatz", "name": g["ersatz"]["name"]}
    return None


class Nachweise:
    def __init__(self, pfad=":memory:"):
        self._sperre = threading.Lock()
        self.db = sqlite3.connect(pfad, check_same_thread=False)
        self.db.execute("""CREATE TABLE IF NOT EXISTS nachweis (
            id TEXT PRIMARY KEY, gruppe TEXT, anzeige TEXT, ssp TEXT, kampagne TEXT,
            art TEXT, zeit TEXT)""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS protokoll (
            nr INTEGER PRIMARY KEY AUTOINCREMENT, zeit TEXT, wer TEXT, text TEXT)""")
        self.db.commit()

    def melde(self, n):
        """Einen Nachweis ablegen. Gibt False zurueck, wenn die Kennung schon da war."""
        if not isinstance(n, dict):
            raise ValueError("Objekt erwartet")
        for feld in ("id", "gruppe", "anzeige", "ssp", "zeit"):
            if not isinstance(n.get(feld), str) or not n[feld] or len(n[feld]) > 120:
                raise ValueError(f"{feld}: Text mit 1 bis 120 Zeichen")
        if n.get("art") not in ARTEN:
            raise ValueError(f"art: {'|'.join(ARTEN)}")
        kampagne = str(n.get("kampagne", ""))[:120]
        with self._sperre:
            cur = self.db.execute(
                "INSERT OR IGNORE INTO nachweis VALUES (?,?,?,?,?,?,?)",
                (n["id"], n["gruppe"], n["anzeige"], n["ssp"], kampagne, n["art"], n["zeit"]))
            self.db.commit()
            return cur.rowcount == 1

    def zaehlung(self, gruppe=None, ssp=None, von=None, bis=None):
        """Die drei Zaehler getrennt: ausgeliefert, wiedergegeben, fehler."""
        sql = "SELECT art, COUNT(*) FROM nachweis WHERE 1=1"
        arg = []
        for spalte, wert in (("gruppe", gruppe), ("ssp", ssp)):
            if wert:
                sql += f" AND {spalte}=?"
                arg.append(wert)
        if von:
            sql += " AND zeit>=?"
            arg.append(von)
        if bis:
            sql += " AND zeit<?"
            arg.append(bis)
        with self._sperre:
            zeilen = dict(self.db.execute(sql + " GROUP BY art", arg).fetchall())
        return {a: zeilen.get(a, 0) for a in ARTEN}

    def protokolliere(self, wer, text, zeit):
        with self._sperre:
            self.db.execute("INSERT INTO protokoll (zeit, wer, text) VALUES (?,?,?)",
                            (zeit, str(wer)[:80], str(text)[:300]))
            self.db.commit()

    def protokoll(self, anzahl=100):
        with self._sperre:
            zeilen = self.db.execute(
                "SELECT zeit, wer, text FROM protokoll ORDER BY nr DESC LIMIT ?", (anzahl,)).fetchall()
        return [{"zeit": z, "wer": w, "text": t} for z, w, t in zeilen]

    def aufraeumen(self, jetzt_iso, aufbewahrung):
        """Alles loeschen, was aelter als die Frist ist. `jetzt_iso`: 'YYYY-MM-DDTHH:MM:SS'."""
        from datetime import datetime, timedelta
        jetzt = datetime.fromisoformat(jetzt_iso)
        grenze_t = (jetzt - timedelta(days=aufbewahrung["telemetrie_tage"])).isoformat()
        grenze_p = (jetzt - timedelta(days=aufbewahrung["protokoll_tage"])).isoformat()
        with self._sperre:
            a = self.db.execute("DELETE FROM nachweis WHERE zeit<?", (grenze_t,)).rowcount
            b = self.db.execute("DELETE FROM protokoll WHERE zeit<?", (grenze_p,)).rowcount
            self.db.commit()
        return {"nachweise": a, "protokoll": b}
