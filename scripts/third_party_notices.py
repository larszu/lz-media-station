#!/usr/bin/env python3
"""Erzeugt THIRD_PARTY_NOTICES.md: alle Fremdkomponenten der Station und des Station Managers.

WOHER DIE ANGABEN KOMMEN.
* Python: die Pakete aus `requirements.txt` und `requirements-camera.txt` samt
  allen Abhängigkeiten, gelesen aus der Umgebung, in der das Skript läuft
  (`importlib.metadata`). Deshalb in einer frischen venv ausführen, in die
  beide Dateien installiert sind – sonst fehlt etwas oder es steht ein
  Werkzeug der Entwicklungsumgebung mit drin.
* Station Manager: alle Laufzeitpakete aus `station-manager/package-lock.json`
  (Einträge ohne `dev`), die Lizenztexte aus `station-manager/node_modules`.
  Vorher dort `npm ci` ausführen.
* Systemprogramme und eingebettete Fremdteile: feste Liste unten, weil sie
  sich nicht maschinell aus einer Paketliste lesen lassen.

Aufruf (aus dem Repo-Wurzelverzeichnis):

    python3 -m venv /tmp/tpn && /tmp/tpn/bin/pip install -r requirements.txt -r requirements-camera.txt
    (cd station-manager && npm ci)
    /tmp/tpn/bin/python scripts/third_party_notices.py

`tests/test_third_party_notices.py` prüft, dass jede Abhängigkeit aus den
Anforderungsdateien und dem Lockfile in der Datei steht.
"""
import json
import re
import sys
from importlib import metadata
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
ZIEL = WURZEL / "THIRD_PARTY_NOTICES.md"
MANAGER = WURZEL / "station-manager"

#: Lizenztexte über dieser Größe werden nicht eingefügt, sondern mit ihrem
#: Ort im installierten Paket genannt (betrifft die Sammeldateien von OpenCV
#: und NumPy, die jeweils Dutzende eingebetteter Bibliotheken aufzählen).
MAX_TEXT = 8000

#: Programme, die die Station aufruft, aber nicht mitbringt. Sie kommen aus der
#: Paketverwaltung des Betriebssystems (install_pi.sh oder von Hand) und laufen
#: als eigene Prozesse; die Station bindet keinen ihrer Teile ein.
SYSTEMPROGRAMME = [
    ("Python 3", "PSF-2.0", "Interpreter, der die Station ausführt"),
    ("Chromium / Google Chrome / Microsoft Edge", "BSD-3-Clause u. a. (Chromium)", "Kiosk-Browser für `/display` (`start.sh`, `displays.py`)"),
    ("gpiozero (Debian-Paket `python3-gpiozero`)", "BSD-3-Clause", "Ultraschallsensor und Taster am GPIO (`sensor.py`, `button_sensor.py`); fehlt es, läuft die Station ohne GPIO"),
    ("FFmpeg (`ffmpeg`, `ffprobe`)", "LGPL-2.1-or-later; GPL-2.0-or-later in Debian-Builds", "Medien-Check und Multicast-Kanal, Aufruf als eigenes Programm (`medien_check.py`, `multicast.py`)"),
    ("libCEC (`cec-client`)", "GPL-2.0-or-later", "Fernseher per HDMI-CEC schalten, Aufruf als eigenes Programm (`tv_cec.py`); optional"),
    ("Avahi (`avahi-daemon`, `avahi-browse`)", "LGPL-2.1-or-later", "mDNS-Ankündigung `_lzstation._tcp` und Suche"),
    ("PulseAudio-Werkzeuge (`pactl`)", "LGPL-2.1-or-later", "Lautstärke und Audioausgänge (`displays.py`)"),
    ("NetworkManager (`nmcli`)", "GPL-2.0-or-later", "Netzwerk- und WLAN-Einstellungen aus der Verwaltung"),
    ("X.Org `xrandr`, `xvfb`", "MIT", "Bildschirme aufzählen (Linux)"),
    ("curl, git", "curl-Lizenz (MIT-artig); GPL-2.0-only", "Installation und Aktualisierung (`install_pi.sh`, `start.sh`)"),
]

#: Fremdcode, der nicht als Paket, sondern als Anlehnung oder als optionaler
#: Download im Repo steckt.
EINGEBETTET = [
    {
        "name": "QR Code generator library (Project Nayuki)",
        "lizenz": "MIT",
        "ort": "`static/anzeige/widgets.js` (QR-Code-Widget): eigene Umsetzung nach ISO/IEC 18004, deren Aufbau der Referenzimplementierung folgt",
        "url": "https://www.nayuki.io/page/qr-code-generator-library",
        "text": (
            "Copyright (c) Project Nayuki. (MIT License)\n"
            "https://www.nayuki.io/page/qr-code-generator-library\n\n"
            "Permission is hereby granted, free of charge, to any person obtaining a copy of\n"
            "this software and associated documentation files (the \"Software\"), to deal in\n"
            "the Software without restriction, including without limitation the rights to\n"
            "use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of\n"
            "the Software, and to permit persons to whom the Software is furnished to do so,\n"
            "subject to the following conditions:\n"
            "- The above copyright notice and this permission notice shall be included in\n"
            "  all copies or substantial portions of the Software.\n"
            "- The Software is provided \"as is\", without warranty of any kind, express or\n"
            "  implied, including but not limited to the warranties of merchantability,\n"
            "  fitness for a particular purpose and noninfringement. In no event shall the\n"
            "  authors or copyright holders be liable for any claim, damages or other\n"
            "  liability, whether in an action of contract, tort or otherwise, arising from,\n"
            "  out of or in connection with the Software or the use or other dealings in the\n"
            "  Software."
        ),
    },
    {
        "name": "YuNet face detector (OpenCV Model Zoo)",
        "lizenz": "MIT",
        "ort": "`models/face_detection_yunet.onnx`, nicht im Repo; lädt nur `scripts/fetch_yunet.py` auf Wunsch herunter",
        "url": "https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet",
        "text": None,
    },
]


def _norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def _anforderungen(datei):
    namen = []
    for zeile in (WURZEL / datei).read_text(encoding="utf-8").splitlines():
        zeile = zeile.split("#", 1)[0].strip()
        if not zeile:
            continue
        namen.append(_norm(re.split(r"[<>=!~;\[ ]", zeile, maxsplit=1)[0]))
    return namen


def _marker_gilt(req):
    """Umgebungsmarker wie `python_version < "3.10"` auswerten (über `packaging`, falls da)."""
    if ";" not in req:
        return True
    try:
        from packaging.markers import Marker
    except ImportError:
        try:
            from pip._vendor.packaging.markers import Marker
        except ImportError:
            return True
    return Marker(req.split(";", 1)[1]).evaluate({"extra": ""})


def _abhaengigkeiten(start):
    """Hülle aller installierten Distributionen, die `start` braucht."""
    gesehen, offen = {}, list(start)
    while offen:
        name = offen.pop()
        if name in gesehen:
            continue
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            sys.exit(f"Paket {name!r} ist in dieser Umgebung nicht installiert. "
                     "Erst `pip install -r requirements.txt -r requirements-camera.txt`.")
        gesehen[name] = dist
        for req in dist.requires or []:
            if "extra ==" in req or not _marker_gilt(req):
                continue
            offen.append(_norm(re.split(r"[<>=!~;\[ (]", req, maxsplit=1)[0]))
    return gesehen


def _lizenz_py(dist):
    md = dist.metadata
    if md.get("License-Expression"):
        return md["License-Expression"]
    lic = (md.get("License") or "").strip()
    if lic and "\n" not in lic and len(lic) < 60:
        return lic
    klassen = [c.split("::")[-1].strip() for c in md.get_all("Classifier") or [] if c.startswith("License ::")]
    return "; ".join(klassen) or "siehe Lizenztext"


def _url_py(dist):
    md = dist.metadata
    for eintrag in md.get_all("Project-URL") or []:
        bez, _, url = eintrag.partition(",")
        if bez.strip().lower() in ("source", "source code", "homepage", "repository"):
            return url.strip()
    return md.get("Home-page") or ""


def _lizenzdateien_py(dist):
    dateien = []
    for f in dist.files or []:
        teile = str(f).lower()
        if ".dist-info/" not in teile:
            continue
        rest = teile.split(".dist-info/", 1)[1]
        if rest.startswith("licenses/") and "/" in rest[len("licenses/"):]:
            continue  # eingebettete Unterlizenzen: stehen in der Sammeldatei
        if re.search(r"(licen[cs]e|copying|notice)", rest):
            dateien.append(f)
    return sorted(dateien, key=str)


def _python_abschnitt():
    basis = _anforderungen("requirements.txt")
    kamera = _anforderungen("requirements-camera.txt")
    alle = _abhaengigkeiten(basis + kamera)
    nur_basis = set(_abhaengigkeiten(basis))
    zeilen = [
        "## 1. Python-Pakete der Station",
        "",
        "Nicht im Lieferumfang: Die Station wird als Quellcode ausgeliefert (`install_pi.sh` "
        "klont das Repo). Diese Pakete installiert der Betreiber selbst aus der Paketverwaltung "
        "(Debian `python3-flask` bzw. `pip install -r requirements.txt`). Versionen: Stand der "
        "Erzeugung dieser Datei; installiert wird die jeweils aktuelle passende Version.",
        "",
        "| Paket | Version | Lizenz | Gebraucht für | Quelle |",
        "|---|---|---|---|---|",
    ]
    for name in sorted(alle, key=str.lower):
        d = alle[name]
        zweck = "Web-Server (`requirements.txt`)" if name in nur_basis else "Kamera-Abstandsquelle, optional (`requirements-camera.txt`)"
        zeilen.append(f"| {d.metadata['Name']} | {d.version} | {_lizenz_py(d)} | {zweck} | {_url_py(d)} |")
    zeilen += ["", "OpenCV bringt in seinen Wheels FFmpeg (LGPL-2.1, als dynamische Bibliotheken) und weitere "
               "Bibliotheken mit; deren Lizenzen stehen in `cv2/LICENSE-3RD-PARTY.txt` im installierten Paket.", ""]
    zeilen.append("### Lizenztexte der Python-Pakete")
    zeilen.append("")
    for name in sorted(alle, key=str.lower):
        d = alle[name]
        for f in _lizenzdateien_py(d):
            pfad = f.locate()
            groesse = pfad.stat().st_size
            zeilen.append(f"#### {d.metadata['Name']} {d.version} – `{f.name}`")
            zeilen.append("")
            if groesse > MAX_TEXT:
                zeilen.append(f"Umfangreicher Sammeltext ({groesse // 1024} KB), nicht eingefügt; "
                              f"im installierten Paket unter `{f}`.")
            else:
                zeilen += ["```text", pfad.read_text(encoding="utf-8", errors="replace").strip(), "```"]
            zeilen.append("")
    return zeilen


def _manager_abschnitt():
    lock = json.loads((MANAGER / "package-lock.json").read_text(encoding="utf-8"))
    pakete = lock["packages"]
    electron = pakete.get("node_modules/electron", {}).get("version", "?")
    zeilen = [
        "## 2. Station Manager (Desktop-App, Installer für Windows und macOS)",
        "",
        "Im Installer enthalten. Die Electron-Laufzeit bringt ihre eigenen Lizenzhinweise mit: "
        f"Electron {electron} (MIT) legt `LICENSE.electron.txt` und `LICENSES.chromium.html` (Chromium und dessen "
        "Fremdbibliotheken, darunter FFmpeg als LGPL-Bibliothek) in den Ressourcen-Ordner der App, "
        "daneben diese Datei und `LICENSE-LZ-Media-Station.txt`.",
        "",
        "| Paket | Version | Lizenz | Quelle |",
        "|---|---|---|---|",
    ]
    laufzeit = sorted((k, v) for k, v in pakete.items() if k and not v.get("dev"))
    for pfad, v in laufzeit:
        name = pfad.split("node_modules/")[-1]
        zeilen.append(f"| {name} | {v.get('version', '?')} | {v.get('license', '?')} | https://www.npmjs.com/package/{name} |")
    zeilen += ["", "### Lizenztexte der Laufzeitpakete", ""]
    for pfad, v in laufzeit:
        name = pfad.split("node_modules/")[-1]
        ordner = MANAGER / pfad
        if not ordner.is_dir():
            sys.exit(f"{ordner} fehlt. Erst `npm ci` in station-manager/.")
        texte = sorted(p for p in ordner.iterdir()
                       if p.is_file() and re.match(r"(licen[cs]e|copying|notice)", p.name, re.I))
        zeilen.append(f"#### {name} {v.get('version', '?')}")
        zeilen.append("")
        if not texte:
            zeilen.append(f"Kein Lizenztext im Paket; Lizenzangabe in package.json: {v.get('license', '?')}.")
        for t in texte:
            zeilen += ["```text", t.read_text(encoding="utf-8", errors="replace").strip(), "```"]
        zeilen.append("")
    return zeilen


def _system_abschnitt():
    zeilen = [
        "## 3. Systemprogramme (nicht im Lieferumfang)",
        "",
        "Die Station ruft diese Programme als eigene Prozesse auf, wenn sie installiert sind. Sie "
        "stammen aus der Paketverwaltung des Betriebssystems und werden weder mitgeliefert noch "
        "in die Station eingebunden. GPL-lizenzierte Programme darunter (FFmpeg in Debian-Builds, "
        "libCEC, NetworkManager, git) bleiben dadurch getrennte Programme.",
        "",
        "| Programm | Lizenz | Wofür |",
        "|---|---|---|",
    ]
    zeilen += [f"| {n} | {l} | {z} |" for n, l, z in SYSTEMPROGRAMME]
    zeilen += ["", "## 4. Eingebetteter oder optional geladener Fremdcode", ""]
    for e in EINGEBETTET:
        zeilen += [f"### {e['name']}", "", f"- Lizenz: {e['lizenz']}", f"- Ort: {e['ort']}", f"- Quelle: {e['url']}", ""]
        if e["text"]:
            zeilen += ["```text", e["text"], "```", ""]
    return zeilen


def erzeugen():
    kopf = [
        "# THIRD_PARTY_NOTICES – LZ Media Station",
        "",
        "Fremdkomponenten der LZ Media Station (Station auf Raspberry Pi, Linux, macOS, Windows) und "
        "des LZ Media Station Managers (Desktop-App). Die LZ Media Station selbst ist proprietär, "
        "siehe [LICENSE](LICENSE).",
        "",
        "Erzeugt mit `scripts/third_party_notices.py`; nicht von Hand bearbeiten.",
        "",
    ]
    return "\n".join(kopf + _python_abschnitt() + _manager_abschnitt() + _system_abschnitt()).rstrip() + "\n"


if __name__ == "__main__":
    ZIEL.write_text(erzeugen(), encoding="utf-8")
    print(f"geschrieben: {ZIEL.relative_to(WURZEL)}")
