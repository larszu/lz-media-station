#!/usr/bin/env python3
"""OGraf-Grafiken: Bauchbinde, Spielstand, Tafel aus fremden Editoren (#54).

OGraf (EBU, https://ograf.ebu.io) beschreibt eine Sendegrafik als Ordner:
eine `*.ograf.json` mit Name, Feldern und Schritten und ein JavaScript-Modul,
dessen Vorgabe-Export eine HTMLElement-Klasse mit `load`, `playAction`,
`stopAction`, `updateAction`, `customAction` und `dispose` ist. Hier steht, was
die Station dazu wissen muss: welche Grafiken es unter `grafiken/` gibt, was
gerade gezeigt wird und welche Aufrufe eine Aktion bedeutet.

DIE STATION ZAEHLT DIE SCHRITTE, nicht die Grafik: sie schickt immer den
Zielschritt (`goto`). So stehen zwei Schirme gleich, auch wenn einer spaeter
dazukam oder neu geladen hat.

EINE GRAFIK GEHOERT ZU EINEM LAYOUT, wie ein Timer: steuern laesst sich, was
in einem Layout als Widget `ograf` steht.
"""
import copy
import json
import os
import re
import threading

GRAFIKEN_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "grafiken")
ENDUNG = ".ograf.json"
ORDNER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")
SCHEMA = re.compile(r"^https://ograf\.ebu\.io/v1/")
AKTIONEN = ("play", "stop", "update", "aktion")
DATEN_MAX = 65536


def lies_manifest(pfad):
    """Geprueft wird, was die Station braucht. ValueError nennt den Grund."""
    try:
        with open(pfad, encoding="utf-8") as f:
            m = json.load(f)
    except (OSError, ValueError) as e:
        raise ValueError(f"nicht lesbar ({e})") from None
    if not isinstance(m, dict) or not SCHEMA.match(str(m.get("$schema"))):
        raise ValueError("$schema: keine OGraf-Grafik der Version 1")
    for feld in ("id", "name", "main"):
        if not isinstance(m.get(feld), str) or not m[feld]:
            raise ValueError(f"{feld}: fehlt")
    if "/" in m["id"]:
        raise ValueError("id: darf kein / enthalten")
    if m.get("supportsRealTime") is not True:
        raise ValueError("supportsRealTime: die Grafik ist nicht fuer Livebetrieb gebaut")
    schritte = m.get("stepCount", 1)
    if isinstance(schritte, bool) or not isinstance(schritte, int) or schritte < -1:
        raise ValueError("stepCount: ganze Zahl ab -1")
    ordner = os.path.realpath(os.path.dirname(pfad))
    main = os.path.realpath(os.path.join(ordner, m["main"]))
    if not main.startswith(ordner + os.sep) or not os.path.isfile(main):
        raise ValueError(f"main: {m['main']} liegt nicht im Ordner der Grafik")
    schema = m.get("schema") if m.get("schema") is not None else {}
    felder = schema.get("properties", {}) if isinstance(schema, dict) else None
    if not isinstance(felder, dict) or not all(isinstance(f, dict) for f in felder.values()) \
            or not isinstance(schema.get("default", {}), dict):
        raise ValueError("schema: muss ein Objekt mit Feldern beschreiben")
    if not isinstance(m.get("customActions") or [], list):
        raise ValueError("customActions: muss eine Liste sein")
    return {"id": m["id"], "name": m["name"], "beschreibung": str(m.get("description") or ""),
            "main": f"/grafiken/{os.path.basename(ordner)}/{os.path.relpath(main, ordner).replace(os.sep, '/')}",
            "schema": schema, "schritte": schritte,
            "aktionen": [{"id": a["id"], "name": str(a.get("name") or a["id"]), "schema": a.get("schema")}
                         for a in m.get("customActions") or [] if isinstance(a, dict) and isinstance(a.get("id"), str)]}


def grafiken(ordner=None):
    """({id: Grafik}, [{datei, grund}]) — jede `grafiken/<ordner>/*.ograf.json`."""
    ordner = ordner or GRAFIKEN_DIR
    gut, schlecht = {}, []
    for name in sorted(os.listdir(ordner)) if os.path.isdir(ordner) else []:
        pfad = os.path.join(ordner, name)
        if not ORDNER.match(name) or not os.path.isdir(pfad):
            continue
        for datei in sorted(d for d in os.listdir(pfad) if d.endswith(ENDUNG)):
            try:
                g = lies_manifest(os.path.join(pfad, datei))
                if g["id"] in gut:
                    raise ValueError(f"id: {g['id']} gibt es schon ({gut[g['id']]['main']})")
                gut[g["id"]] = g
            except ValueError as e:
                schlecht.append({"datei": f"{name}/{datei}", "grund": str(e)})
    return gut, schlecht


def vorgaben(schema):
    """Startwerte aus den `default`-Angaben des JSON-Schemas."""
    if not isinstance(schema, dict):
        return None
    if "default" in schema:
        return copy.deepcopy(schema["default"])
    if isinstance(schema.get("properties"), dict):
        werte = {k: vorgaben(v) for k, v in schema["properties"].items()}
        return {k: v for k, v in werte.items() if v is not None}
    return None


def in_layouts(config):
    """{id: gleich_zeigen} aller Grafiken, die in einem Layout stehen."""
    heraus = {}
    for layout in (config.get("layouts") or {}).values():
        for region in layout.get("regionen") or []:
            w = region.get("widget") or {}
            if region.get("typ") == "widget" and w.get("typ") == "ograf" and isinstance(w.get("grafik"), str) and w["grafik"]:
                heraus.setdefault(w["grafik"], w.get("sofort") is not False)
    return heraus


class Steuerung:
    """Was jede Grafik gerade tun soll: {id: {an, schritt, daten, nr}}.

    `nr` zaehlt die Befehle. Eine Anzeige, die einen verpasst hat, sieht beim
    naechsten Abgleich eine andere Nummer und holt `abgleich` nach."""

    def __init__(self, gespeichert=None):
        self._lock = threading.Lock()
        self._s = {gid: s for gid, s in (gespeichert or {}).items()
                   if isinstance(s, dict) and isinstance(s.get("daten"), dict) and isinstance(s.get("nr"), int)
                   and isinstance(s.get("schritt"), int) and s.get("an") in (True, False, None)}

    def _hole(self, gid):
        return self._s.get(gid) or {"an": None, "schritt": 0, "daten": {}, "nr": 0}

    def stand(self, grafik, sofort):
        s = self._hole(grafik["id"])
        daten = dict(vorgaben(grafik["schema"]) or {}, **s["daten"])
        an = sofort if s["an"] is None else s["an"]     # noch nie bedient: das Widget entscheidet
        return dict(grafik, an=an, schritt=s["schritt"], daten=daten, nr=s["nr"], abgleich=[
            {"methode": "updateAction", "params": {"data": daten, "skipAnimation": True}},
            {"methode": "playAction", "params": {"goto": s["schritt"], "skipAnimation": True}} if an
            else {"methode": "stopAction", "params": {"skipAnimation": True}}])

    def tue(self, grafik, sofort, aktion, eingabe=None):
        """Aktion ausfuehren: die Aufrufe an die Grafik. ValueError nennt das Feld."""
        eingabe = eingabe or {}
        if aktion not in AKTIONEN:
            raise ValueError(f"aktion: {'|'.join(AKTIONEN)}")
        with self._lock:
            s = copy.deepcopy(self._hole(grafik["id"]))
            an = sofort if s["an"] is None else s["an"]
            aufrufe = []
            if aktion == "aktion":
                if eingabe.get("id") not in [a["id"] for a in grafik["aktionen"]]:
                    raise ValueError("id: diese Aktion kennt die Grafik nicht")
                return [{"methode": "customAction", "params": {"id": eingabe["id"], "payload": eingabe.get("inhalt")}}]
            if aktion == "update" or (aktion == "play" and "daten" in eingabe):
                daten = eingabe.get("daten")
                if not isinstance(daten, dict) or len(json.dumps(daten)) > DATEN_MAX:
                    raise ValueError(f"daten: Objekt, hoechstens {DATEN_MAX // 1024} kB")
                s["daten"].update(daten)
                aufrufe.append({"methode": "updateAction", "params": {"data": daten}})
            if aktion == "play":
                ziel = eingabe.get("schritt", s["schritt"] + 1 if an else 0)
                if isinstance(ziel, bool) or not isinstance(ziel, int) or not 0 <= ziel <= 9999:
                    raise ValueError("schritt: ganze Zahl ab 0")
                # Hinter dem letzten Schritt ist die Grafik weg. Ohne Schritte
                # (0) laeuft sie einmal durch und geht von selbst.
                n = grafik["schritte"]
                s["an"] = n == -1 or ziel < n
                s["schritt"] = ziel if s["an"] else 0
                aufrufe.append({"methode": "playAction", "params": {"goto": 0 if n == 0 else ziel}})
            elif aktion == "stop":
                s.update(an=False, schritt=0)
                aufrufe.append({"methode": "stopAction", "params": {}})
            else:
                s["an"] = an
            s["nr"] += 1
            self._s[grafik["id"]] = s
            return aufrufe

    def fuer_datei(self, behalten):
        with self._lock:
            return {gid: s for gid, s in self._s.items() if gid in behalten}
