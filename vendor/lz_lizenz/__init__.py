"""Offline-Prüfung von LZ-Lizenzdateien (lz-lizenz/1) – Gegenstück zu @larszu/lz-lizenz (TypeScript).

Beide Fassungen bestehen dieselben Testvektoren (testvektoren/vektoren.json). Python ≥ 3.9, keine Pflicht-Abhängigkeit.

    from lz_lizenz import pruefe_lizenz, setze_lizenz, ist_pro, darf
    e = pruefe_lizenz(text, produkt="lz-media-station", release_datum="2027-03-01", schluessel=OEFFENTLICHE_SCHLUESSEL)
    setze_lizenz("lz-media-station", e)
    if darf("lz-media-station", "layouts"): ...
"""

import base64
import binascii
import datetime as _dt
import json
import os
import re

from ._ed25519 import verify as _verify

__all__ = ["pruefe_lizenz", "ist_pro", "darf", "gesperrt", "ist_pro_funktion", "lizenzpflicht", "setze_lizenzpflicht", "lizenz_fehlt", "setze_lizenz", "lizenz_zustand", "meldung", "KATALOG", "FORMAT"]

FORMAT = "lz-lizenz/1"
PRAEFIX = "lz-lizenz/1."

with open(os.path.join(os.path.dirname(__file__), "produkte.json"), encoding="utf-8") as _f:
    KATALOG = json.load(_f)

_DATUM = re.compile(r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")
_B64URL = re.compile(r"^[A-Za-z0-9_-]*$")


def _ist_datum(x):
    return isinstance(x, str) and _DATUM.match(x) is not None


def _b64url(text):
    """Strikt wie die TypeScript-Fassung: nur Alphabet, keine Auffüllung, kanonische Restbits."""
    if not isinstance(text, str) or not _B64URL.match(text) or len(text) % 4 == 1:
        raise ValueError("base64url")
    roh = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    if base64.urlsafe_b64encode(roh).decode("ascii").rstrip("=") != text:
        raise ValueError("base64url nicht kanonisch")
    return roh


def _free(grund, **extra):
    e = {"gueltig": False, "grund": grund, "edition": "free", "verlaengerungFuerNeuere": False}
    e.update(extra)
    return e


def _lese_huelle(text):
    try:
        roh = json.loads(text.lstrip("﻿"))
    except (ValueError, TypeError):
        return None
    if not isinstance(roh, dict) or roh.get("format") != FORMAT:
        return None
    for k in ("schluessel", "daten", "signatur"):
        if not isinstance(roh.get(k), str) or not roh[k]:
            return None
    return roh


def _lese_inhalt(text):
    try:
        i = json.loads(text)
    except ValueError:
        return None
    if not isinstance(i, dict):
        return None
    if i.get("v") not in (1, 2) or type(i.get("v")) is not int:
        return None
    if not isinstance(i.get("id"), str) or not re.match(r"^L-[A-Z0-9]{4,32}$", i["id"]):
        return None
    if not isinstance(i.get("produkt"), str) or not re.match(r"^[a-z0-9-]{2,64}$", i["produkt"]):
        return None
    if i.get("edition") != "pro":
        return None
    if not isinstance(i.get("kaeufer"), str) or not re.match(r"^k_[a-z0-9]{8,64}$", i["kaeufer"]):
        return None
    if not _ist_datum(i.get("ausgestellt")) or not _ist_datum(i.get("updatesBis")):
        return None
    if i["updatesBis"] < i["ausgestellt"]:
        return None
    if i["v"] == 1 and "nutzungBis" in i:
        return None
    if i["v"] == 2:
        if not _ist_datum(i.get("nutzungBis")) or i["nutzungBis"] < i["ausgestellt"]:
            return None
        try:
            _dt.date.fromisoformat(i["nutzungBis"])
        except ValueError:
            return None
    return {k: i[k] for k in ("v", "id", "produkt", "edition", "kaeufer", "ausgestellt", "updatesBis", "nutzungBis") if k in i}


def pruefe_lizenz(text, produkt, release_datum, schluessel, heute=None):
    """Prüft eine Lizenzdatei offline. Rückgabe wie in TypeScript:
    ``{"gueltig", "grund", "edition", "verlaengerungFuerNeuere", ["lizenz"]}``.

    ``schluessel``: Kennung → base64url der 32 Rohbytes des öffentlichen Schlüssels.
    ``release_datum``: Erscheinungsdatum dieser Programmversion (JJJJ-MM-TT).
    """
    if not _ist_datum(release_datum):
        raise ValueError("release_datum muss JJJJ-MM-TT sein")
    h = _lese_huelle(text)
    if h is None:
        return _free("format")
    pub_text = schluessel.get(h["schluessel"]) if isinstance(schluessel, dict) else None
    if not pub_text:
        return _free("schluessel-unbekannt")
    try:
        sig = _b64url(h["signatur"])
        pub = _b64url(pub_text)
        daten = _b64url(h["daten"])
    except (ValueError, binascii.Error):
        return _free("format")
    if len(sig) != 64 or len(pub) != 32:
        return _free("format")
    if not _verify(pub, (PRAEFIX + h["daten"]).encode("utf-8"), sig):
        return _free("signatur")
    try:
        inhalt = _lese_inhalt(daten.decode("utf-8"))
    except UnicodeDecodeError:
        inhalt = None
    if inhalt is None:
        return _free("daten")
    heute = heute or _dt.datetime.now(_dt.timezone.utc).date().isoformat()
    neuere = heute > inhalt["updatesBis"]
    if inhalt["produkt"] != produkt:
        return _free("produkt", lizenz=inhalt)
    if inhalt["v"] == 2:
        if heute < max(inhalt["ausgestellt"], release_datum):
            return _free("uhrzeit", lizenz=inhalt)
        if heute > inhalt["nutzungBis"]:
            return _free("nutzung-abgelaufen", lizenz=inhalt)
    if release_datum > inhalt["updatesBis"]:
        return _free("updates-abgelaufen", lizenz=inhalt, verlaengerungFuerNeuere=True)
    return {"gueltig": True, "grund": "ok", "edition": "pro", "verlaengerungFuerNeuere": neuere, "lizenz": inhalt}


# --- Feature-Gate -----------------------------------------------------------------------------

_zustand = {}
_pflicht = {}


def _produkt(kennung):
    p = KATALOG["produkte"].get(kennung)
    if p is None:
        raise KeyError("Unbekanntes Produkt: %s" % kennung)
    return p


def setze_lizenz(produkt, ergebnis):
    _produkt(produkt)
    if ergebnis is None:
        _zustand.pop(produkt, None)
    else:
        _zustand[produkt] = ergebnis


def lizenz_zustand(produkt):
    return _zustand.get(produkt)


def _art(produkt, funktion):
    p = _produkt(produkt)
    if p["art"] == "freeware":
        return "free"
    if funktion in p.get("pro", []):
        return "pro"
    if funktion in p.get("free", []):
        return "free"
    raise KeyError("Unbekannte Funktion %r für %s (katalog/produkte.json)" % (funktion, produkt))


def lizenzpflicht(produkt):
    """Lizenzpflicht aktiv? Katalogfeld ``lizenzpflicht`` (Standard aus bis zum Shop-Start), überschreibbar."""
    p = _produkt(produkt)
    if p["art"] != "verkauf":
        return False
    if produkt in _pflicht:
        return _pflicht[produkt]
    return p.get("lizenzpflicht") is True


def setze_lizenzpflicht(produkt, an):
    """Abweichend vom Katalog setzen (Tests, Vorschau); ``None`` stellt den Katalogwert wieder her."""
    _produkt(produkt)
    if an is None:
        _pflicht.pop(produkt, None)
    else:
        _pflicht[produkt] = bool(an)


def ist_pro_funktion(produkt, funktion):
    """Gehört die Funktion zur Pro-Edition? Für das Etikett „In Pro“."""
    return _art(produkt, funktion) == "pro"


def ist_pro(produkt, funktion=None):
    """Ohne ``funktion``: läuft das Produkt als Pro? Mit: ist es eine freigeschaltete Pro-Funktion?"""
    p = _produkt(produkt)
    aktiv = p["art"] == "verkauf" and bool((_zustand.get(produkt) or {}).get("gueltig"))
    if funktion is None:
        return aktiv
    return _art(produkt, funktion) == "pro" and aktiv


def darf(produkt, funktion):
    """Free-Funktionen immer, Pro-Funktionen nur mit gültiger Lizenz – bei ausgeschalteter Lizenzpflicht auch ohne."""
    if _art(produkt, funktion) == "free":
        return True
    if not lizenzpflicht(produkt):
        return True
    return ist_pro(produkt, funktion)


def gesperrt(produkt, funktion):
    """Pro-Funktion bei aktiver Lizenzpflicht ohne gültige Lizenz."""
    return not darf(produkt, funktion)


def lizenz_fehlt(produkt):
    """Für Produkte ohne Free-Version: Lizenzpflicht aktiv und keine gültige Lizenz."""
    return lizenzpflicht(produkt) and not ist_pro(produkt)


def meldung(e, sprache="de"):
    g = e["grund"]
    bis = (e.get("lizenz") or {}).get("updatesBis", "")
    if sprache == "en":
        texte = {
            "ok": ("Pro is active. Your update period ended on %s; this version stays Pro, newer versions need a renewal." % bis)
            if e.get("verlaengerungFuerNeuere") else ("Pro is active. Updates until %s." % bis),
            "uhrzeit": "Check your system date.",
            "nutzung-abgelaufen": "Pro licence expired.",
            "updates-abgelaufen": "Your licence covers versions released until %s. This version is newer – renew updates or use an older version." % bis,
            "produkt": "This licence belongs to another product.",
            "signatur": "The licence file has been modified or is damaged.",
            "schluessel-unbekannt": "The licence file was not issued by the LZ licence service.",
        }
        return texte.get(g, "This is not a valid LZ licence file.")
    texte = {
        "ok": ("Pro ist aktiv. Der Update-Zeitraum endete am %s; diese Version bleibt Pro, für neuere Versionen brauchst du eine Verlängerung." % bis)
        if e.get("verlaengerungFuerNeuere") else ("Pro ist aktiv. Updates bis %s." % bis),
        "uhrzeit": "Bitte Systemdatum prüfen.",
        "nutzung-abgelaufen": "Die Pro-Laufzeit ist abgelaufen.",
        "updates-abgelaufen": "Deine Lizenz gilt für Versionen bis %s. Diese Version ist neuer – verlängere die Updates oder nutze eine ältere Version." % bis,
        "produkt": "Diese Lizenz gehört zu einem anderen Produkt.",
        "signatur": "Die Lizenzdatei ist verändert oder beschädigt.",
        "schluessel-unbekannt": "Die Lizenzdatei stammt nicht aus dem LZ-Lizenzdienst oder ist für eine andere Programmfassung.",
    }
    return texte.get(g, "Das ist keine gültige LZ-Lizenzdatei.")
