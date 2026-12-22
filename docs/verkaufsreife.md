# Systemanforderungen, Lizenzen, Updates und Absturzverhalten

Was ein Betreiber vor dem Kauf und vor dem Aufbau wissen muss. Alles hier ist
aus Code, Installer und CI abgeleitet; was nicht gemessen wurde, steht als
**nicht geprüft** da.

## Systemanforderungen

### Station (Server und Anzeige)

| | Anforderung | Quelle |
|---|---|---|
| **Raspberry Pi** | Raspberry Pi OS Bookworm mit Wayland/labwc-Sitzung, Benutzer `pi` | `install_pi.sh`, `start.sh` |
| Pi-Modell, RAM, Speicherkarte | **nicht geprüft**. Der Medien-Check empfiehlt Videos bis Full HD, H.264, höchstens 30 Bilder/s, und weist auf alles darüber hin | Medien-Check, [Betrieb](betrieb.md) |
| **macOS, Windows, Linux** | Python 3.10 oder neuer (die CI prüft mit 3.11) | `run-local.sh`, `run_windows.bat`, `.github/workflows/verify.yml` |
| Browser für die Anzeige | Chromium, Google Chrome oder Microsoft Edge (Vollbild je Bildschirm); andere Geräte im Netz öffnen `/display` in einem aktuellen Browser | `displays.py`, `start.sh` |
| Prozessor | Jede Plattform mit Python 3.10+; Kamera-Abstandsquelle nur, wo es OpenCV-Wheels gibt (Pi aarch64, macOS Intel und Apple Silicon, Windows x64) | `requirements-camera.txt` |
| Netz | LAN für Verwaltung und Station Manager; Internet nur für Widgets mit Feeds (Wetter, Nachrichten, Kalender) | [Widgets](widgets.md) |
| GPU | **nicht geprüft** | |

Optionale Hardware und Programme:

| | Wofür |
|---|---|
| Ultraschallsensor HC-SR04 am GPIO (Echo über Spannungsteiler auf 3,3 V) | Abstandsquelle auf dem Pi, siehe [Abstandsquellen](sensoren.md) |
| Taster am GPIO | Auslöser statt Messung |
| USB-Webcam (UVC) oder Pi-Kamera als V4L2-Gerät, dazu `requirements-camera.txt` | Kamera-Abstandsquelle |
| `ffmpeg` / `ffprobe` | Medien-Check beim Upload, Umwandeln für den Pi, Multicast-Kanal |
| `pdftoppm` (poppler), LibreOffice | PDF und Präsentationen als Bilder; beide freiwillig |
| `cec-client` (libCEC) | Fernseher per HDMI-CEC ein- und ausschalten |
| `avahi-daemon` | Station Manager findet die Station von selbst |

### Station Manager (Desktop-App)

| | Anforderung | Quelle |
|---|---|---|
| Windows | Windows 10 oder 11, x64 (Installer und portable Fassung) | Electron 45, `station-manager/package.json` |
| macOS | macOS 13 oder neuer, Intel (x64) und Apple Silicon (arm64) als getrennte DMGs | Electron 45, `.github/workflows/release.yml` |
| Linux | AppImage, x64 | `station-manager/package.json`, `.github/workflows/release.yml` |
| RAM, GPU | **nicht geprüft** | |
| Netz | dasselbe LAN wie die Stationen (mDNS `_lzstation._tcp`) oder Station per Adresse eintragen | [Handbuch](handbuch.md) |
| Stationen | LZ Media Station ab 2.1.0; Layouts, Programm und Sofortmeldung ab 3.0 | `station-manager/README.md` |

Die Installer sind ohne Zertifikate gebaut: macOS ad hoc signiert, Windows
unsigniert (SmartScreen-Hinweis beim ersten Start). Mit hinterlegten
Signier-Secrets signiert und notarisiert der Release-Lauf.

## Lizenz und Edition

Die LZ Media Station ist proprietär (siehe [LICENSE](../LICENSE)). Seit 3.2
prüft sie eine Lizenzdatei (Free/Pro nach lz-lizenz, offline). Die
Lizenzpflicht ist bis zum Verkaufsstart aus: alle Funktionen sind frei
nutzbar. Grenzen, Übergangsregel und Ablageort: [Lizenz: Free und Pro](lizenz.md).

## Drittlizenzen

[`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md) listet alle
Fremdkomponenten mit Lizenz und Lizenztext:

- **Python-Pakete** (Flask und Abhängigkeiten, optional OpenCV/NumPy): alle
  BSD, MIT oder Apache-2.0. Sie gehören nicht zum Lieferumfang; der Betreiber
  installiert sie aus Debian oder PyPI.
- **Station Manager**: `bonjour-service` und fünf weitere Laufzeitpakete, alle
  MIT. Die Datei liegt im Installer im Ressourcen-Ordner der App, neben
  `LICENSE.electron.txt` und `LICENSES.chromium.html` von Electron.
- **Systemprogramme**, die die Station als eigene Prozesse aufruft (Chromium,
  FFmpeg, libCEC, Avahi, NetworkManager, git): nicht mitgeliefert, nicht
  eingebunden. Die GPL-lizenzierten darunter bleiben getrennte Programme.

Neu erzeugen nach einer Änderung an `requirements*.txt` oder
`station-manager/package-lock.json`:

```bash
python3 -m venv /tmp/tpn && /tmp/tpn/bin/pip install -r requirements.txt -r requirements-camera.txt
(cd station-manager && npm ci)
/tmp/tpn/bin/python scripts/third_party_notices.py
```

`tests/test_third_party_notices.py` fällt durch, wenn eine Abhängigkeit in
der Datei fehlt oder die Datei nicht mehr im Installer steckt.

## Updates

**Station.** Die Karte „Update“ in der Verwaltung sieht auf Knopfdruck bei
GitHub nach und nennt Version, Datum und Änderungen; sie lädt und installiert
nichts. Erscheint ein Release nach dem `updatesBis` der Lizenz, sagt die Karte
das dazu; die installierte Version läuft unverändert weiter. Aktualisiert wird
mit

```bash
bash ~/lz-media-station/install_pi.sh
```

Das Skript holt den neuesten Release (Tag `vX.Y.Z`, nicht `main`) von GitHub
und prüft die Tag-Signatur gegen `update-signers` des installierten Standes;
bei ungültiger Signatur bleibt der alte Stand. `LZ_VERSION=v3.1.1` wählt einen
bestimmten Release, `BRANCH` holt ungeprüft einen Entwicklungszweig und schreibt Autostart und Systemeinstellungen neu.
Konfiguration (`config.json`), Medien, Statistik und Proof-of-Play bleiben
erhalten, weil sie nicht im Repo liegen. Danach die Station neu starten. Der
Stand wird über HTTPS von GitHub geladen; die Signaturprüfung wirkt, sobald in
`update-signers` ein Schlüssel steht. Von Hand geht es auch mit `git pull` im
Programmordner und einem Neustart.

**Station Manager.** Drei Schritte, jeder auf Knopfdruck: „Auf Updates prüfen“,
„Herunterladen“, „Installieren“. Beim Start sieht die installierte App einmal
nach und zeigt bei einer neuen Version den Knopf „Update verfügbar“; das lässt
sich im selben Dialog abschalten. Geladen wird nur das Paket, das zu System und
Prozessor passt, in den Ordner „Downloads“. Es muss Größe und SHA-256 haben,
die GitHub für die Datei nennt, nach dem Laden und noch einmal vor dem Öffnen;
sonst wird es gelöscht und die installierte Version bleibt.

| System | Schritt „Installieren“ |
|---|---|
| Windows, installiert | beendet den Manager und startet das Installationsprogramm |
| Windows, portabel | zeigt die neue `.exe` im Ordner |
| macOS | öffnet das DMG; die App in den Ordner „Programme“ ziehen |
| Linux | macht das AppImage ausführbar und zeigt es im Ordner |

Läuft noch eine Übertragung an Stationen, wartet das Beenden.

Ein signiertes Update-Manifest gibt es noch nicht: Die Prüfsumme kommt von
GitHub wie die Datei selbst. Von Hand geht es über die
[Release-Seite](https://github.com/larszu/lz-media-station/releases/latest).
Jeder Weg übernimmt gespeicherte Stationen, PINs und Gruppen aus dem
Benutzerordner `LZ Station Manager`.

## Absturzverhalten

**Server der Station (`main.py`).** Fehler in einzelnen Regeln, Auslösern,
Widgets und Beobachtern fängt die Steuerschleife ab und schreibt sie ins Log;
die Anzeige spielt weiter. Ein unerwarteter Fehler in einer Anfrage ergibt
HTTP 500: Schnittstellen antworten mit JSON, Seiten mit einer eigenen
Fehlerseite, die sich nach 15 Sekunden neu lädt. Endet der Serverprozess
selbst, startet ihn auf dem Pi der Wächter (`waechter.sh`, gestartet von
`start.sh`) nach fünf Sekunden neu; scheitert er immer wieder sofort, wächst
die Pause bis auf eine Minute. Einzelheiten: [Betrieb](betrieb.md). Unter
macOS und Windows (`run-local.sh`, `run_windows.bat`) gibt es keinen Wächter.

**Anzeige (`/display`).** Verliert die Anzeige die Verbindung zur Station,
spielt sie die letzte Szene weiter und zeigt „Verbindung zur Station
unterbrochen – läuft weiter“. Der Kiosk-Browser läuft ohne Fehlerdialoge
(`--noerrdialogs`, keine Wiederherstellungsleiste). Stürzt der Browser ab,
startet ihn derselbe Wächter neu. Stürzt nur sein Tab ab, merkt es die Station
daran, dass sich die Anzeige länger als eine Minute nicht meldet, und der
Wächter startet den Browser neu. Geprüft mit Ersatzprozessen in
`tests/test_betrieb.py`; auf einem Raspberry Pi **nicht geprüft**.

**Station Manager.** Stürzt das Fenster ab, erscheint die Meldung „Das Fenster
ist abgestürzt“ mit Ursache und den Knöpfen **Neu laden** und **Beenden**.
Fehler im Hauptprozess zeigt Electron in einem eigenen Fehlerdialog. Bleibt
die eingebettete Verwaltung einer Station leer, öffnet **Im Browser öffnen**
sie im Standardbrowser.

## Installer und Lizenzbedingungen

Keiner der Installer zeigt ein Lizenzfenster: der Windows-Installer (NSIS) ist
ein Ein-Klick-Installer, die DMGs haben keine Lizenzseite, und `install_pi.sh`
fragt nichts ab. Die Lizenzbedingungen stehen in [LICENSE](../LICENSE); der
Station Manager legt sie als `LICENSE-LZ-Media-Station.txt` in seinen
Ressourcen-Ordner.
