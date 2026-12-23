#!/usr/bin/env python3
"""Free/Pro der LZ Media Station (lz-lizenz).

WAS FREE IST, WAS PRO. Die Grenze steht im Katalog von lz-lizenz
(`vendor/lz_lizenz/produkte.json`, Produkt `lz-media-station`), nicht hier:
Free kann **einen Bildschirm** mit Playlist, Vollbild und Vorschau. Pro bringt
mehrere Bildschirme, Wochenprogramm und Zeitplan (Oeffnungszeiten), die
Verwaltung mit dem Station Manager, eigene Layouts, Widgets, Ausloeser,
Proof of Play, Gruppen, IPTV und Chromecast.

LIZENZPFLICHT. Solange der Katalog `lizenzpflicht: false` sagt (bis zum
Shop-Start), sperrt nichts: `darf()` ist immer wahr, die Oberflaeche traegt
nur ein leises Etikett „Pro". `LZ_LIZENZPFLICHT=1` schaltet das spaetere
Verhalten zum Ausprobieren ein (`=0` aus).

BESTAND — DIE UEBERGANGSREGEL. Eine laufende Installation faellt durch ein
Update nie aus, auch nicht, wenn spaeter die Lizenzpflicht gilt:

* Was in der Konfiguration steht, spielt die Station IMMER — Layouts,
  Wochenprogramm, Zeitplan, Ausloeser, Widgets, IPTV. Die Wiedergabe fragt
  keine Lizenz.
* Gesperrt wird nur das **Neuanlegen und Erweitern**: Ein Schreibzugriff, der
  den Umfang einer Pro-Funktion (Zahl der Layouts, Programmeintraege, …)
  ueber das Erlaubte hinaus vergroessert, wird abgelehnt. Bearbeiten,
  Umsortieren und Loeschen gehen immer.
* Erlaubt ist ohne Lizenz der **Bestand**: der groesste Umfang, den die
  Station genutzt hat, solange die Funktion frei war (also bis zum
  Shop-Start) oder mit gueltiger Lizenz. Er steht in `pro-bestand.json`
  neben der Lizenzdatei. Beim ersten Start einer Fassung mit Lizenzpruefung
  wird die vorhandene Konfiguration auf jeden Fall uebernommen; kommt das
  Update auf eine BESTEHENDE Installation, zaehlt 14 Tage lang auch, was nur
  zur Laufzeit sichtbar wird (Zahl der Bildschirme, Station Manager,
  Chromecast).

WO DIE DATEIEN LIEGEN. Ausserhalb des Programmordners, damit weder
`install_pi.sh` (git reset/neu klonen) noch ein Update sie anfasst:
`~/.config/lz-media-station/` (Linux, macOS; `$XDG_CONFIG_HOME` wird
beachtet), `%APPDATA%\\LZ Media Station\\` (Windows). `LZ_LIZENZ_ORDNER`
uebersteuert den Ort.
"""
import copy
import datetime as _dt
import json
import math
import os
import re
import sys
import threading
import tempfile

import layouts as layouts_modul
from vendor import lz_lizenz as LZ
from verkaufsprofil import VERKAUFSBUILD

PRODUKT = "lz-media-station"
KAUFEN_URL = "https://lizenz.zumpelars.de/kaufen/lz-media-station"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

#: Vertrauenswuerdige oeffentliche Schluessel (Kennung -> base64url, 32 Byte).
#: Produktivschluessel lz-2027-a; der private Teil liegt nur beim Lizenzdienst.
OEFFENTLICHE_SCHLUESSEL = {"lz-2027-a": "R7DmFM5Mk8BGR122ojwtThgmByfG37DRC8eBxLU3vTQ"}

#: Oeffentlich bekannter Testschluessel aus lz-lizenz/testvektoren. Steht hier
#: nur, damit `scripts/lizenz_schluessel.py` ihn in einem Release erkennt.
TESTSCHLUESSEL = {"test-1": "aBPtOveDiiI5u7i9dyZpcYDzCbBld9yeAWl-JVpIHR0"}

LIZENZ_DATEINAME = "lizenz.lzlizenz"
BESTAND_DATEINAME = "pro-bestand.json"
UEBERGANG_TAGE = 14

KATALOG = LZ.KATALOG["produkte"][PRODUKT]
FREE = tuple(KATALOG["free"])
PRO = tuple(KATALOG["pro"])

#: So viel einer Pro-Funktion bringt schon Free mit (ein Bildschirm).
FREI_UMFANG = {"bildschirme-unbegrenzt": 1}

#: Free-Funktionen: immer erlaubt, deshalb nirgends abgefragt (bewusst).
#: `tests/test_lizenz.py` prueft, dass jede Pro-Kennung im Code abgefragt wird.
NIE_GESPERRT = FREE

NAMEN = {
    "bildschirme-unbegrenzt": "Mehrere Bildschirme",
    "wochenprogramm": "Wochenprogramm",
    "zeitplan": "Zeitplan (Öffnungszeiten)",
    "verwaltung": "Verwaltung mit dem Station Manager",
    "layouts": "Eigene Layouts und geteilte Bildschirme",
    "widgets": "Widgets",
    "ausloeser": "Auslöser",
    "proof-of-play": "Proof of Play",
    "gruppen": "Gruppen und Tags im Station Manager",
    "iptv": "IPTV-Kanal",
    "chromecast": "Chromecast",
}

_DATUM = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def lies_release_datum(pfad=None):
    """Erscheinungsdatum dieser Fassung aus der Datei `RELEASE_DATUM`.

    Python hat keinen Bauschritt; das Datum steht deshalb wie `VERSION` als
    Datei im Repo und wird mit jedem Release gesetzt
    (`scripts/lizenz_schluessel.py --tag` prueft es im Release-Lauf)."""
    pfad = pfad or os.path.join(BASE_DIR, "RELEASE_DATUM")
    try:
        with open(pfad, encoding="utf-8") as f:
            text = f.read().strip()
    except OSError:
        return None
    try:
        return text if _DATUM.fullmatch(text) and _dt.date.fromisoformat(text).isoformat() == text else None
    except ValueError:
        return None


RELEASE_DATUM = lies_release_datum() or "2026-12-17"


def lizenz_ordner(umgebung=None, plattform=None):
    """Der Ort fuer Lizenzdatei und Bestand — ausserhalb des Programmordners."""
    umgebung = os.environ if umgebung is None else umgebung
    plattform = plattform or sys.platform
    if umgebung.get("LZ_LIZENZ_ORDNER"):
        return umgebung["LZ_LIZENZ_ORDNER"]
    if plattform.startswith("win"):
        basis = umgebung.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
        return os.path.join(basis, "LZ Media Station")
    basis = umgebung.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(basis, "lz-media-station")


def pflicht_aus_umgebung(umgebung=None):
    """`LZ_LIZENZPFLICHT=1` schaltet die Lizenzpflicht ein, `=0` aus; sonst Katalog."""
    umgebung = os.environ if umgebung is None else umgebung
    wert = str(umgebung.get("LZ_LIZENZPFLICHT", "")).strip().lower()
    if wert in ("1", "true", "ja", "an"):
        return True
    if wert in ("0", "false", "nein", "aus"):
        return False
    return None


def umfang_aus_config(cfg):
    """Wie viel jeder Pro-Funktion steht in dieser Konfiguration?

    Zahlen statt Ja/Nein, damit „erweitern" erkennbar ist: ein Layout mehr,
    ein Programmeintrag mehr. Die drei Zonen-Layouts mit je einer Region sind
    Free (Playlist im Vollbild) und zaehlen nicht."""
    cfg = cfg or {}
    layouts = cfg.get("layouts") if isinstance(cfg.get("layouts"), dict) else {}
    zonen_ids = set(layouts_modul.ZONEN_LAYOUT.values())
    eigene, extra_regionen, widgets = 0, 0, 0
    for lid, layout in layouts.items():
        regionen = layout.get("regionen") if isinstance(layout, dict) else None
        regionen = regionen if isinstance(regionen, list) else []
        medien = [r for r in regionen if not (isinstance(r, dict) and r.get("typ") == "widget")]
        widgets += len(regionen) - len(medien)
        if lid in zonen_ids:
            extra_regionen += max(0, len(medien) - 1)
        else:
            eigene += 1
    programm = cfg.get("programm") if isinstance(cfg.get("programm"), dict) else {}
    ausloeser = cfg.get("ausloeser") if isinstance(cfg.get("ausloeser"), list) else []

    def aktiv(abschnitt):
        teil = cfg.get(abschnitt)
        return 1 if isinstance(teil, dict) and teil.get("aktiv") else 0

    return {
        "layouts": eigene + extra_regionen,
        "widgets": widgets,
        "wochenprogramm": len(programm.get("eintraege") or []) + len(programm.get("ausnahmen") or []),
        "zeitplan": aktiv("zeitplan"),
        "ausloeser": len(ausloeser),
        "iptv": aktiv("multicast"),
        "chromecast": aktiv("cast"),
    }


class Gesperrt(Exception):
    """Eine Pro-Funktion ueber den erlaubten Umfang hinaus — Antwort 402."""

    def __init__(self, funktion):
        self.funktion = funktion
        self.text = sperrtext(funktion)
        super().__init__(self.text)

    def antwort(self):
        return {"error": self.text, "lizenz": {"gesperrt": self.funktion,
                                               "name": NAMEN.get(self.funktion, self.funktion),
                                               "kaufen": KAUFEN_URL}}


#: Was ein zweiter Bildschirm ohne Pro zeigt (statt des Programms).
SCHIRM_TEXT = "Free spielt auf einem Bildschirm. Weitere Bildschirme gibt es mit LZ Media Station Pro."


def sperrtext(funktion):
    return (f"In Pro: {NAMEN.get(funktion, funktion)}. Vorhandenes läuft weiter; "
            f"Neues anlegen braucht LZ Media Station Pro.")


def _echt(ergebnis):
    """Gehoert zu dieser Station und ist echt signiert (auch mit abgelaufenen Updates)."""
    return bool(ergebnis) and (ergebnis["gueltig"] or ergebnis["grund"] == "updates-abgelaufen")


def meldung(ergebnis, sprache="de"):
    """Text zum Ergebnis von `Lizenz.einspielen()`."""
    if ergebnis.get("behalten"):
        bis = ergebnis["lizenz"]["updatesBis"]
        if sprache == "en":
            return f"This licence file is older than the installed one. The newer one (updates until {bis}) stays."
        return f"Diese Lizenzdatei ist älter als die eingespielte. Die neuere (Updates bis {bis}) bleibt."
    return LZ.meldung(ergebnis, sprache)


class Lizenz:
    """Lizenzdatei, Bestand und die Fragen „darf ich?" fuer EINE Station.

    `ordner=None` haelt alles nur im Speicher (Tests, Test-Apps)."""

    def __init__(self, ordner=None, schluessel=None, release_datum=None, heute=None, umgebung=None):
        self.ordner = ordner
        self.schluessel = dict(schluessel or OEFFENTLICHE_SCHLUESSEL)
        self.verkaufsbuild = VERKAUFSBUILD
        self.release_datum = release_datum or (lies_release_datum() if self.verkaufsbuild else RELEASE_DATUM)
        if self.verkaufsbuild and not self.release_datum:
            raise RuntimeError("Verkaufsbuild ohne gültiges RELEASE_DATUM — nicht starten")
        self._heute = heute
        self._lock = threading.RLock()
        self.ergebnis = None
        self.bestand = {"erfasst": None, "uebergang": False, "umfang": {}}
        pflicht = True if self.verkaufsbuild else pflicht_aus_umgebung(umgebung)
        if pflicht is not None:
            LZ.setze_lizenzpflicht(PRODUKT, pflicht)
        LZ.setze_lizenz(PRODUKT, None)

    # -- Orte und Uhr ---------------------------------------------------------

    def heute(self):
        return self._heute() if callable(self._heute) else (self._heute or _dt.date.today().isoformat())

    def _pfad(self, name):
        return os.path.join(self.ordner, name) if self.ordner else None

    @property
    def datei(self):
        return self._pfad(LIZENZ_DATEINAME)

    def _schreibe(self, name, text):
        pfad = self._pfad(name)
        if not pfad:
            return
        # A licence is a bearer credential. Use an exclusively created 0600 temporary
        # file (rather than a predictable .tmp symlink) and atomic replacement.
        os.makedirs(self.ordner, mode=0o700, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".lz-private-", dir=self.ordner)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, pfad)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    # -- Lizenzdatei ----------------------------------------------------------

    def _pruefe(self, text):
        return LZ.pruefe_lizenz(text, produkt=PRODUKT, release_datum=self.release_datum,
                                schluessel=self.schluessel, heute=self.heute())

    def _lies_datei(self):
        if not self.datei or not os.path.isfile(self.datei):
            return None
        try:
            with open(self.datei, encoding="utf-8") as f:
                return f.read()
        except (OSError, UnicodeDecodeError) as e:
            print(f"[Lizenz] Datei nicht lesbar: {e}")
            return None

    def laden(self, cfg=None, bestehende_installation=True, weitere=None):
        """Beim Start: Lizenzdatei pruefen, Bestand lesen oder einmalig anlegen."""
        with self._lock:
            text = self._lies_datei()
            # Ungueltiges bleibt liegen: eine neuere Fassung mit neuem
            # Schluessel kann es vielleicht lesen.
            self.ergebnis = self._pruefe(text) if text else None
            LZ.setze_lizenz(PRODUKT, self.ergebnis)

            gelesen = self._lies_bestand()
            umfang = umfang_aus_config(cfg) if cfg is not None else {}
            umfang.update(weitere or {})
            if gelesen is None:
                # Erster Start mit Lizenzpruefung: die vorhandene Konfiguration
                # IST der Bestand — egal, ob die Lizenzpflicht schon gilt.
                self.bestand = {"erfasst": self.heute(), "uebergang": bool(bestehende_installation and not self.verkaufsbuild),
                                "umfang": {}}
                # Paid packages never mint a fresh grandfather allowance from arbitrary local/imported configuration.
                # Existing paid entitlement can still record its actual use; genuine legacy ledger remains intact.
                self.erfasse(umfang, erzwingen=not self.verkaufsbuild, speichern=False)
                self._speichere_bestand()
            else:
                self.bestand = gelesen
                self.erfasse(umfang)
        return self.ergebnis

    def einspielen(self, text):
        """Eine Lizenzdatei pruefen und — wenn sie zu dieser Station gehoert —
        speichern. Liefert das Pruefergebnis (fuer `meldung()`).

        Nach einer Verlaengerung hat man zwei Dateien: Die aeltere ersetzt die
        neuere nicht; dann kommt das Ergebnis der neueren mit `behalten`."""
        text = str(text or "").strip()
        ergebnis = self._pruefe(text)
        if _echt(ergebnis):
            with self._lock:
                da = self._lies_datei()
                bisher = self._pruefe(da) if da else (None if self.datei else self.ergebnis)
                if _echt(bisher) and bisher["lizenz"]["updatesBis"] > ergebnis["lizenz"]["updatesBis"]:
                    self.ergebnis = bisher
                    LZ.setze_lizenz(PRODUKT, bisher)
                    return {**bisher, "behalten": True}
                self._schreibe(LIZENZ_DATEINAME, text + "\n")
                self.ergebnis = ergebnis
                LZ.setze_lizenz(PRODUKT, ergebnis)
        return ergebnis

    def entfernen(self):
        with self._lock:
            if self.datei and os.path.isfile(self.datei):
                os.remove(self.datei)
            self.ergebnis = None
            LZ.setze_lizenz(PRODUKT, None)

    # -- Bestand --------------------------------------------------------------

    def _lies_bestand(self):
        pfad = self._pfad(BESTAND_DATEINAME)
        if not pfad or not os.path.isfile(pfad):
            return None
        try:
            with open(pfad, encoding="utf-8") as f:
                roh = json.load(f)
        except (OSError, ValueError):
            # Kaputt ist nicht „leer": lieber den Start wie beim ersten Mal.
            return None
        if not isinstance(roh, dict):
            return None
        umfang = roh.get("umfang") if isinstance(roh.get("umfang"), dict) else {}
        return {
            "erfasst": roh.get("erfasst") if isinstance(roh.get("erfasst"), str) else self.heute(),
            "uebergang": bool(roh.get("uebergang")),
            "umfang": {k: int(v) for k, v in umfang.items()
                       if k in PRO and isinstance(v, int) and not isinstance(v, bool) and v > 0},
        }

    def _speichere_bestand(self):
        try:
            self._schreibe(BESTAND_DATEINAME, json.dumps(self.bestand, indent=2, ensure_ascii=False) + "\n")
        except OSError as e:
            print(f"[Lizenz] Bestand nicht gespeichert: {e}")

    def in_uebergang(self):
        if self.verkaufsbuild or not self.bestand.get("uebergang") or not self.bestand.get("erfasst"):
            return False
        try:
            start = _dt.date.fromisoformat(self.bestand["erfasst"])
            heute = _dt.date.fromisoformat(self.heute())
        except ValueError:
            return False
        return (heute - start).days < UEBERGANG_TAGE

    def erfasse(self, umfang, erzwingen=False, speichern=True):
        """Den Bestand fortschreiben — nur, solange die Funktion frei ist
        (oder lizenziert, oder in der Uebergangszeit)."""
        geaendert = False
        with self._lock:
            for funktion, n in (umfang or {}).items():
                if funktion not in PRO or not isinstance(n, int) or n <= 0:
                    continue
                if n <= self.bestand["umfang"].get(funktion, 0):
                    continue
                if erzwingen or LZ.darf(PRODUKT, funktion) or self.in_uebergang():
                    self.bestand["umfang"][funktion] = n
                    geaendert = True
            if geaendert and speichern:
                self._speichere_bestand()
        return geaendert

    # -- Fragen ---------------------------------------------------------------

    def erlaubter_umfang(self, funktion):
        """Wie viel dieser Funktion ist erlaubt? `math.inf` = unbegrenzt."""
        if LZ.darf(PRODUKT, funktion):   # wirft bei Tippfehlern
            return math.inf
        return max(FREI_UMFANG.get(funktion, 0), self.bestand["umfang"].get(funktion, 0))

    def darf_nutzen(self, funktion, umfang=1):
        return umfang <= self.erlaubter_umfang(funktion)

    def pruefe_nutzung(self, funktion, umfang=1):
        """Eine Handlung (Chromecast starten, IPTV starten): erlaubt oder Gesperrt."""
        if not self.darf_nutzen(funktion, umfang):
            raise Gesperrt(funktion)
        self.erfasse({funktion: umfang})

    def pruefe_wachstum(self, vorher, nachher):
        """Ein Schreibzugriff von `vorher` nach `nachher` (Konfigurationen).

        Abgelehnt wird nur, was eine Pro-Funktion VERGROESSERT und dabei ueber
        das Erlaubte geht. Was gleich bleibt oder schrumpft, geht immer —
        Bearbeiten und Loeschen sperren nie."""
        alt, neu = umfang_aus_config(vorher), umfang_aus_config(nachher)
        for funktion, n in neu.items():
            if n > alt.get(funktion, 0) and n > self.erlaubter_umfang(funktion):
                raise Gesperrt(funktion)
        self.erfasse(neu)

    def ist_pro(self):
        return LZ.ist_pro(PRODUKT)

    def zustand(self):
        """Fuer `/api/lizenz`, `/api/identity` und die Lizenzkarte."""
        e = self.ergebnis
        pflicht = LZ.lizenzpflicht(PRODUKT)
        gesperrt = [f for f in PRO if LZ.gesperrt(PRODUKT, f)]
        weiter = [f for f in gesperrt
                  if self.bestand["umfang"].get(f, 0) > FREI_UMFANG.get(f, 0)]
        lizenz = (e or {}).get("lizenz") or {}
        return {
            "produkt": PRODUKT,
            "edition": "pro" if self.ist_pro() else "free",
            "lizenzpflicht": pflicht,
            "verkaufsbuild": self.verkaufsbuild,
            "gueltig": bool(e and e.get("gueltig")),
            "grund": e["grund"] if e else "keine",
            "meldung": LZ.meldung(e, "de") if e else None,
            "meldung_en": LZ.meldung(e, "en") if e else None,
            "updates_bis": lizenz.get("updatesBis"),
            "lizenz_id": lizenz.get("id"),
            "release_datum": self.release_datum,
            "kaufen": KAUFEN_URL,
            "free": list(FREE),
            "pro": list(PRO),
            "namen": dict(NAMEN),
            "gesperrt": gesperrt,
            "bestand": dict(self.bestand["umfang"]),
            "bestand_weiter": weiter,
            "hinweis": (None if pflicht else
                        "Alle Funktionen sind bis zum Verkaufsstart frei nutzbar."),
            "ort": self.ordner,
        }


def von(controller):
    """Die Lizenz der Station — eine Test-App ohne `main` bekommt eine im Speicher."""
    lz = getattr(controller, "lizenz", None)
    if lz is None:
        lz = controller.lizenz = Lizenz()
    return lz


def geschuetzt(controller, vorher):
    """Nach einer Aenderung an `controller.config`, VOR dem Speichern, unter dem
    Schloss aufrufen. Geht sie zu weit, wird `vorher` wiederhergestellt und
    `Gesperrt` geworfen — die Datei bleibt unberuehrt."""
    try:
        von(controller).pruefe_wachstum(vorher, controller.config)
    except Gesperrt:
        controller.config.clear()
        controller.config.update(vorher)
        raise


def schnappschuss(controller):
    return copy.deepcopy(controller.config)


def kurz(controller):
    """Das Noetigste fuer `/api/identity` (Station Manager)."""
    z = von(controller).zustand()
    return {k: z[k] for k in ("edition", "lizenzpflicht", "verkaufsbuild", "updates_bis", "release_datum", "gesperrt", "bestand", "bestand_weiter")}


def begrenze_schirme(controller, auswahl, schirme=None):
    """Free oeffnet die Anzeige auf EINEM Bildschirm dieses Rechners.

    Liefert `(auswahl, hinweis)`; `hinweis` ist None, wenn nichts wegfiel.
    `auswahl=None` heisst „alle"."""
    grenze = von(controller).erlaubter_umfang("bildschirme-unbegrenzt")
    if grenze == math.inf:
        return auswahl, None
    if auswahl is None:
        if schirme is None:
            import displays
            schirme = displays.schirme()
        auswahl = list(range(len(schirme)))
    if len(auswahl) <= grenze:
        return auswahl, None
    return list(auswahl)[:int(grenze)], SCHIRM_TEXT
