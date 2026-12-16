#!/usr/bin/env python3
"""Dynamische Playlists: aus Tags und Unterlisten zusammengesetzt.

Neue Inhalte sollen von selbst auf passenden Displays landen. Eine
**dynamische Liste** besteht aus Bausteinen:

- `{"tag": "foyer"}`            alle gueltigen Medien mit diesem Tag
- `{"liste": "id", "gewicht": 2}`  eine Unterliste, `gewicht`-mal hintereinander
- `{"medium": "name"}`          ein festes Medium

Jedes Medium kann `tags`, `von`/`bis` (Gueltigkeit), `zuschnitt`
(`{x,y,w,h}` in Prozent), `rotation` (0/90/180/270) und `vorladen` (Webseiten)
tragen; das wird je Eintrag in die aufgeloeste Liste uebernommen.

REIN, ohne Flask und ohne Uhr (das Datum wird hereingereicht):

- `pruefe_listen` lehnt ab und nennt das Feld — auch **zyklische Verweise**
  (A enthaelt B enthaelt A) und Verweise ins Leere.
- `aufloesen` liefert die flache Reihenfolge fuer ein Display. Ergibt die
  Auswahl nichts, wird der `ersatz` abgespielt; ohne Ersatz bleibt die Liste
  leer und der Aufrufer behaelt sein Programm.
- `Aufloeser` merkt sich je Liste und Display die **letzte gueltige**
  Aufloesung: ist die Quelle voruebergehend nicht lesbar (Netz, Platte), spielt
  das Display weiter, was es zuletzt hatte.
"""
import copy
import re

KENNUNG = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
MAX_LISTEN = 60
MAX_BAUSTEINE = 40
MAX_TIEFE = 8
MAX_GEWICHT = 10
MAX_EINTRAEGE = 500
ROTATIONEN = (0, 90, 180, 270)
TAG = re.compile(r"^[A-Za-z0-9äöüÄÖÜß_-]{1,30}$")


def pruefe_listen(roh):
    """`{id: {name, bausteine, ersatz?, anzeigen?}}` pruefen. ValueError nennt das Feld."""
    if not isinstance(roh, dict):
        raise ValueError("listen: Objekt erwartet")
    if len(roh) > MAX_LISTEN:
        raise ValueError(f"listen: hoechstens {MAX_LISTEN}")
    sauber = {}
    for lid, l in roh.items():
        if not isinstance(lid, str) or not KENNUNG.match(lid):
            raise ValueError(f"{lid!r}: Kennung klein, Ziffern, Bindestrich (1..40)")
        if not isinstance(l, dict):
            raise ValueError(f"{lid}: Objekt erwartet")
        name = l.get("name", lid)
        if not isinstance(name, str) or not name.strip() or len(name) > 64:
            raise ValueError(f"{lid}.name: Text mit 1 bis 64 Zeichen")
        bausteine = l.get("bausteine", [])
        if not isinstance(bausteine, list) or len(bausteine) > MAX_BAUSTEINE:
            raise ValueError(f"{lid}.bausteine: Liste mit hoechstens {MAX_BAUSTEINE} Eintraegen")
        b_sauber = []
        for i, b in enumerate(bausteine):
            b_sauber.append(_pruefe_baustein(f"{lid}.bausteine[{i}]", b))
        e = {"name": name.strip(), "bausteine": b_sauber}
        if l.get("ersatz") is not None:
            e["ersatz"] = _pruefe_ersatz(f"{lid}.ersatz", l["ersatz"])
        anz = l.get("anzeigen")
        if anz is not None:
            if not isinstance(anz, list) or not all(isinstance(a, str) and a for a in anz):
                raise ValueError(f"{lid}.anzeigen: Liste von Anzeige-Kennungen")
            e["anzeigen"] = anz
        sauber[lid] = e
    for lid, l in sauber.items():
        for b in l["bausteine"]:
            if "liste" in b and b["liste"] not in sauber:
                raise ValueError(f"{lid}: Unterliste {b['liste']!r} gibt es nicht")
    kreis = _zyklus(sauber)
    if kreis:
        raise ValueError("zyklischer Verweis: " + " -> ".join(kreis))
    return sauber


def _pruefe_baustein(wo, b):
    if not isinstance(b, dict):
        raise ValueError(f"{wo}: Objekt erwartet")
    arten = [k for k in ("tag", "liste", "medium") if k in b]
    if len(arten) != 1:
        raise ValueError(f"{wo}: genau eins von tag|liste|medium")
    art = arten[0]
    wert = b[art]
    if not isinstance(wert, str) or not wert:
        raise ValueError(f"{wo}.{art}: Text erwartet")
    if art == "tag" and not TAG.match(wert):
        raise ValueError(f"{wo}.tag: Buchstaben, Ziffern, _ und - (1..30)")
    ergebnis = {art: wert}
    if art == "liste":
        g = b.get("gewicht", 1)
        if isinstance(g, bool) or not isinstance(g, int) or not 1 <= g <= MAX_GEWICHT:
            raise ValueError(f"{wo}.gewicht: ganze Zahl von 1 bis {MAX_GEWICHT}")
        ergebnis["gewicht"] = g
    return ergebnis


def _pruefe_ersatz(wo, e):
    if not isinstance(e, dict) or not isinstance(e.get("name"), str) or not e["name"]:
        raise ValueError(f"{wo}: Objekt mit name erwartet")
    typ = e.get("typ", "image")
    if typ not in ("video", "image", "web"):
        raise ValueError(f"{wo}.typ: video|image|web")
    return {"typ": typ, "name": e["name"]}


def _zyklus(listen):
    """Erster Kreis als Pfad, sonst None (Tiefensuche)."""
    zustand = {}

    def besuche(lid, pfad):
        zustand[lid] = 1
        for b in listen[lid]["bausteine"]:
            ziel = b.get("liste")
            if ziel is None:
                continue
            if zustand.get(ziel) == 1:
                return pfad[pfad.index(ziel):] + [ziel] if ziel in pfad else [lid, ziel]
            if ziel not in zustand:
                k = besuche(ziel, pfad + [ziel])
                if k:
                    return k
        zustand[lid] = 2
        return None

    for lid in listen:
        if lid not in zustand:
            k = besuche(lid, [lid])
            if k:
                return k
    return None


def _gilt(medium, heute):
    von, bis = medium.get("von"), medium.get("bis")
    return not ((von and heute < von) or (bis and heute > bis))


def _eintrag(medium):
    e = {"typ": medium.get("typ", "image"), "name": medium["name"]}
    for feld in ("dauer_s", "zuschnitt", "rotation", "vorladen"):
        if medium.get(feld) is not None:
            e[feld] = copy.deepcopy(medium[feld])
    if e.get("rotation") not in (None, *ROTATIONEN):
        e.pop("rotation")
    return e


def aufloesen(listen, lid, medien, heute, anzeige=None, _tiefe=0, _besucht=()):
    """Flache Reihenfolge der Eintraege von Liste `lid` fuer `anzeige`.

    `medien`: `[{name, typ, tags, von, bis, ...}]`; `heute`: "YYYY-MM-DD".
    Zyklen und zu tiefe Verschachtelung brechen still ab (die Pruefung beim
    Schreiben verhindert sie ohnehin); es gibt hoechstens MAX_EINTRAEGE.
    """
    liste = listen.get(lid)
    if liste is None or lid in _besucht or _tiefe > MAX_TIEFE:
        return []
    if anzeige is not None and liste.get("anzeigen") and anzeige not in liste["anzeigen"]:
        return []
    aus = []
    for b in liste["bausteine"]:
        if "tag" in b:
            aus.extend(_eintrag(m) for m in sorted(medien, key=lambda m: m["name"])
                       if b["tag"] in (m.get("tags") or []) and _gilt(m, heute))
        elif "medium" in b:
            aus.extend(_eintrag(m) for m in medien if m["name"] == b["medium"] and _gilt(m, heute))
        else:
            unter = aufloesen(listen, b["liste"], medien, heute, anzeige,
                              _tiefe + 1, _besucht + (lid,))
            aus.extend(unter * b.get("gewicht", 1))
        if len(aus) >= MAX_EINTRAEGE:
            return aus[:MAX_EINTRAEGE]
    if not aus and liste.get("ersatz") and _tiefe == 0:
        aus = [_eintrag(liste["ersatz"])]
    return aus


class Aufloeser:
    """Merkt sich je (Liste, Anzeige) die letzte gueltige Aufloesung."""

    def __init__(self):
        self._letzte = {}

    def hole(self, listen_quelle, lid, medien_quelle, heute, anzeige=None):
        """`*_quelle` sind aufrufbare Lieferanten (koennen OSError werfen).

        Rueckgabe `(eintraege, veraltet)`. Bei Lesefehler: letzte gueltige
        Liste mit `veraltet=True`; gab es noch keine: leere Liste.
        """
        schluessel = (lid, anzeige)
        try:
            listen = listen_quelle()
            medien = medien_quelle()
            eintraege = aufloesen(listen, lid, medien, heute, anzeige)
        except (OSError, ValueError, KeyError, TypeError):
            return list(self._letzte.get(schluessel, [])), True
        self._letzte[schluessel] = eintraege
        return eintraege, False
