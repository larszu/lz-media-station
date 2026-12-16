#!/usr/bin/env python3
"""Redaktionsbereiche: Rollen, Freigabe vor Veroeffentlichung.

Bei mehreren Standorten sollen lokale Redaktionen nur ihre Bildschirme
bespielen. REIN (ohne Flask und Platte):

- **Arbeitsbereiche** sind ein Baum (`eltern`). Rechte gelten fuer einen
  Bereich UND seine Unterbereiche — nie fuer Geschwister oder Eltern.
- Drei getrennte Rechte: `entwurf` (anlegen/aendern), `freigabe` (Entwurf
  freigeben), `ausspielung` (freigegebene Version auf Displays verteilen).
- **Gruppen** ordnen Rechte zu (`gruppen: {name: [{bereich, rechte}]}`); die
  Gruppennamen koennen aus SAML kommen (der vorgeschaltete Dienst reicht sie
  durch). Wer keine Gruppe hat, hat nichts.
- **Vorlagen** (Marken, Layouts) gehoeren einem Bereich. Eine Aenderung ist
  ein Entwurf; verteilt wird nur die freigegebene Version. Wer einen Entwurf
  schrieb, darf ihn nicht selbst freigeben (Vier-Augen).
"""
import copy
import re

RECHTE = ("entwurf", "freigabe", "ausspielung")
KENNUNG = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
MAX_BEREICHE = 200
MAX_GRUPPEN = 100
MAX_VERSIONEN = 50
INHALT_MAX = 20000


def pruefe_modell(roh):
    """`{bereiche: {id: {name, eltern}}, gruppen: {name: [{bereich, rechte}]}}`."""
    if not isinstance(roh, dict):
        raise ValueError("Objekt erwartet")
    bereiche = roh.get("bereiche", {})
    if not isinstance(bereiche, dict) or len(bereiche) > MAX_BEREICHE:
        raise ValueError(f"bereiche: Objekt mit hoechstens {MAX_BEREICHE} Eintraegen")
    sauber_b = {}
    for bid, b in bereiche.items():
        if not isinstance(bid, str) or not KENNUNG.match(bid):
            raise ValueError(f"bereiche.{bid}: Kennung klein, Ziffern, Bindestrich")
        if not isinstance(b, dict):
            raise ValueError(f"bereiche.{bid}: Objekt erwartet")
        name = b.get("name", bid)
        if not isinstance(name, str) or not name.strip() or len(name) > 64:
            raise ValueError(f"bereiche.{bid}.name: Text mit 1 bis 64 Zeichen")
        sauber_b[bid] = {"name": name.strip(), "eltern": b.get("eltern")}
    for bid, b in sauber_b.items():
        if b["eltern"] is not None and b["eltern"] not in sauber_b:
            raise ValueError(f"bereiche.{bid}.eltern: {b['eltern']!r} gibt es nicht")
        gesehen, k = {bid}, b["eltern"]
        while k is not None:
            if k in gesehen:
                raise ValueError(f"bereiche.{bid}: Hierarchie ist ein Kreis")
            gesehen.add(k)
            k = sauber_b[k]["eltern"]
    gruppen = roh.get("gruppen", {})
    if not isinstance(gruppen, dict) or len(gruppen) > MAX_GRUPPEN:
        raise ValueError(f"gruppen: Objekt mit hoechstens {MAX_GRUPPEN} Eintraegen")
    sauber_g = {}
    for gname, regeln in gruppen.items():
        if not isinstance(gname, str) or not gname or len(gname) > 120:
            raise ValueError("gruppen: Gruppenname 1 bis 120 Zeichen")
        if not isinstance(regeln, list):
            raise ValueError(f"gruppen.{gname}: Liste erwartet")
        liste = []
        for r in regeln:
            if not isinstance(r, dict) or r.get("bereich") not in sauber_b:
                raise ValueError(f"gruppen.{gname}.bereich: unbekannt")
            rechte = r.get("rechte")
            if not isinstance(rechte, list) or not rechte or any(x not in RECHTE for x in rechte):
                raise ValueError(f"gruppen.{gname}.rechte: Liste aus {'|'.join(RECHTE)}")
            liste.append({"bereich": r["bereich"], "rechte": sorted(set(rechte))})
        sauber_g[gname] = liste
    return {"bereiche": sauber_b, "gruppen": sauber_g}


def vorfahren(bereiche, bid):
    """`bid` und alle Elternbereiche, nach oben."""
    kette = []
    while bid is not None and bid in bereiche and bid not in kette:
        kette.append(bid)
        bid = bereiche[bid]["eltern"]
    return kette


def darf(modell, gruppen, bereich, recht):
    """Hat jemand mit `gruppen` das `recht` im `bereich`? Geerbt von oben, nie seitwaerts."""
    kette = set(vorfahren(modell["bereiche"], bereich))
    for g in gruppen or ():
        for r in modell["gruppen"].get(g, []):
            if r["bereich"] in kette and recht in r["rechte"]:
                return True
    return False


class Vorlagen:
    """Versionen je Vorlage: Entwurf -> freigegeben; verteilt wird nur Freigegebenes."""

    def __init__(self, daten=None):
        self.daten = daten if daten is not None else {}

    def entwurf(self, vorlage, bereich, inhalt, autor):
        if not isinstance(inhalt, str) or len(inhalt) > INHALT_MAX:
            raise ValueError(f"inhalt: Text bis {INHALT_MAX} Zeichen")
        v = self.daten.setdefault(vorlage, {"bereich": bereich, "versionen": []})
        if v["bereich"] != bereich:
            raise ValueError(f"vorlage {vorlage}: gehoert zum Bereich {v['bereich']}")
        if len(v["versionen"]) >= MAX_VERSIONEN:
            v["versionen"] = [x for x in v["versionen"] if x["status"] == "freigegeben"][-10:]
        nr = max([x["nr"] for x in v["versionen"]] + [0]) + 1
        v["versionen"].append({"nr": nr, "inhalt": inhalt, "status": "entwurf",
                               "autor": autor, "freigabe_von": None})
        return nr

    def freigeben(self, vorlage, nr, person):
        v = self.daten.get(vorlage)
        eintrag = next((x for x in (v or {}).get("versionen", []) if x["nr"] == nr), None)
        if eintrag is None:
            raise KeyError(vorlage)
        if eintrag["autor"] == person:
            raise PermissionError("Vier-Augen: wer den Entwurf schrieb, gibt ihn nicht selbst frei")
        eintrag["status"] = "freigegeben"
        eintrag["freigabe_von"] = person

    def verteilbar(self, vorlage):
        """Die juengste freigegebene Fassung, sonst None — nie ein Entwurf."""
        v = self.daten.get(vorlage)
        frei = [x for x in (v or {}).get("versionen", []) if x["status"] == "freigegeben"]
        return copy.deepcopy(frei[-1]) if frei else None

    def bereich_von(self, vorlage):
        v = self.daten.get(vorlage)
        return v["bereich"] if v else None
