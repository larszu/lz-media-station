#!/usr/bin/env python3
"""Gibt es eine neuere Fassung der Station? (Issue #93) — reine Logik.

Fragt auf Knopfdruck den neuesten Release bei GitHub ab und sagt: aktuell,
verfuegbar, offline oder fehlgeschlagen. Geladen und installiert wird hier
NICHTS: das macht weiter `install_pi.sh`, das die Tag-Signatur prueft und bei
einer falschen den alten Stand behaelt.

Mit einer Lizenz zaehlt ihr `updatesBis`: Ein spaeter erschienener Release
wird angezeigt, aber mit dem Hinweis, dass die Lizenz ihn nicht abdeckt.
"""
import json
import re
import urllib.error
import urllib.request

ADRESSE = "https://api.github.com/repos/larszu/lz-media-station/releases/latest"
SEITE = "https://github.com/larszu/lz-media-station/releases/latest"
BEFEHL = "bash ~/lz-media-station/install_pi.sh"
ANTWORT_MAX_B = 1024 * 1024
TEXT_MAX = 4000

_VERSION = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")


def zerlege(version):
    m = _VERSION.match(str(version or "").strip())
    return tuple(int(t) for t in m.groups()) if m else None


def aenderungen(text):
    """Der Aenderungstext ohne GitHub-Beiwerk (wie im Station Manager)."""
    zeilen = []
    for z in str(text or "").splitlines():
        if re.match(r"\s*\*\*Full Changelog\*\*", z) or re.match(r"#+\s*What's Changed\s*$", z):
            continue
        z = re.sub(r" by @[\w\[\]-]+ in https://\S+$", "", z)
        z = re.sub(r"^#+\s*", "", z)
        zeilen.append(re.sub(r"^\s*[*-]\s+", "• ", z).rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(zeilen)).strip()[:TEXT_MAX]


def hole_release(adresse=ADRESSE):
    kopf = {"Accept": "application/vnd.github+json", "User-Agent": "LZ-Media-Station"}
    with urllib.request.urlopen(urllib.request.Request(adresse, headers=kopf), timeout=10) as a:
        roh = a.read(ANTWORT_MAX_B + 1)
    if len(roh) > ANTWORT_MAX_B:
        raise ValueError("Antwort zu groß")
    return json.loads(roh)


def pruefe(aktuell, updates_bis=None, hole=hole_release):
    """`{stand: aktuell|verfuegbar|offline|fehler, …}`"""
    antwort = {"aktuell": aktuell, "seite": SEITE}
    try:
        r = hole()
    except urllib.error.HTTPError as e:
        return {**antwort, "stand": "fehler", "grund": f"HTTP {e.code}"}
    except OSError:      # auch URLError und Zeitueberschreitung
        return {**antwort, "stand": "offline"}
    except ValueError:
        return {**antwort, "stand": "fehler", "grund": "Antwort nicht lesbar"}
    neu = zerlege(r.get("tag_name")) if isinstance(r, dict) else None
    alt = zerlege(aktuell)
    if not neu or not alt or r.get("draft") or r.get("prerelease"):
        return {**antwort, "stand": "fehler", "grund": "Antwort nicht lesbar"}
    datum = str(r.get("published_at") or "")[:10]
    antwort.update(version=".".join(map(str, neu)), datum=datum or None)
    if neu <= alt:
        return {**antwort, "stand": "aktuell"}
    return {**antwort, "stand": "verfuegbar", "aenderungen": aenderungen(r.get("body")),
            "befehl": BEFEHL, "updates_bis": updates_bis,
            "lizenz_deckt": not updates_bis or (bool(datum) and datum <= updates_bis)}
