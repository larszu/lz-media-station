# Lizenz: Free und Pro

Die Station prüft ab 3.2 eine Lizenzdatei nach lz-lizenz: offline, mit einer
Ed25519-Signatur, ohne Konto, ohne Telemetrie und ohne Online-Zwang.

**Stand heute: die Lizenzpflicht ist aus.** Bis zum Verkaufsstart sind alle
Funktionen frei nutzbar. Die Verwaltung zeigt an Pro-Funktionen ein leises
Etikett „Pro“; gesperrt ist nichts.

## Was Free und was Pro ist

| Edition | Funktionen |
|---|---|
| **Free** | ein Bildschirm, Playlist je Zone, Vollbild, Vorschau |
| **Pro** | mehrere Bildschirme, Wochenprogramm, Zeitplan (Öffnungszeiten), Verwaltung mit dem Station Manager (mehrere Stationen), eigene Layouts und geteilte Bildschirme, Widgets, Auslöser, Proof of Play, Gruppen und Tags im Station Manager, IPTV-Kanal, Chromecast |

Die Grenze steht im Katalog von lz-lizenz (`vendor/lz_lizenz/produkte.json`,
Produkt `lz-media-station`). Eine Pro-Lizenz gilt je Standort; sie liegt auf
der Station. Pro kaufen: <https://lizenz.zumpelars.de/kaufen/lz-media-station>.

## Wenn die Lizenzpflicht gilt

Mit eingeschalteter Lizenzpflicht und ohne Lizenz gilt:

- Pro-Funktionen bleiben in der Verwaltung sichtbar, mit Schloss und „In Pro“.
  Wer sie neu anlegen will, bekommt die Meldung
  „In Pro: … Vorhandenes läuft weiter; Neues anlegen braucht LZ Media Station Pro.“
  (HTTP 402 mit der Kennung der Funktion).
- Ein zweiter Bildschirm (`/display`), der sich meldet, zeigt statt des
  Programms einen ruhigen Hinweis. Der Mehrschirm-Spieler (`--play-on`,
  `/api/displays/play`) öffnet nur einen Bildschirm.
- Der Station Manager sieht jede Station (Status, Vorschau, Edition), ändert
  aber nur Stationen mit Pro. Neue Gruppen und Tags vergibt er nur an
  Stationen mit Pro.
- Proof of Play erfasst nichts Neues; vorhandene Nachweise bleiben lesbar und
  exportierbar.

Ausprobieren lässt sich das spätere Verhalten mit der Umgebungsvariable
`LZ_LIZENZPFLICHT=1` beim Start der Station (`=0` schaltet aus).

## Übergangsregel: laufende Installationen fallen nie aus

Eine Station, die vor dem Update schon Pro-Funktionen nutzte, läuft nach dem
Update weiter, auch später bei eingeschalteter Lizenzpflicht und ohne Lizenz:

- **Die Wiedergabe fragt keine Lizenz.** Was in der Konfiguration steht,
  spielt die Station: Layouts, Widgets, Wochenprogramm, Zeitplan, Auslöser,
  IPTV-Kanal.
- **Gesperrt wird nur Neuanlegen und Erweitern.** Ein Schreibzugriff, der eine
  Pro-Funktion über den Bestand hinaus vergrößert (ein Layout mehr, ein
  Programmeintrag mehr, ein Zeitplan, der vorher aus war), wird abgelehnt und
  nichts davon gespeichert. Bearbeiten, Umsortieren und Löschen gehen immer.
- **Bestand** ist der größte Umfang, den die Station genutzt hat, solange die
  Funktion frei war oder mit gültiger Lizenz: Zahl der eigenen Layouts und
  Widgets, der Programmeinträge und Auslöser, der gleichzeitig gemeldeten
  Bildschirme; Zeitplan, IPTV, Chromecast, Proof of Play und Station Manager
  als genutzt oder nicht. Bis dahin darf die Station ohne Lizenz wieder
  aufbauen, was sie gelöscht hat.
- Beim **ersten Start einer Fassung mit Lizenzprüfung** wird die vorhandene
  Konfiguration in jedem Fall als Bestand übernommen. Kommt das Update auf
  eine bestehende Installation (es gab schon eine `config.json`), zählt
  14 Tage lang auch, was erst im Betrieb sichtbar wird: wie viele Bildschirme
  sich melden, ob der Station Manager verwaltet.
- Die Lizenzkarte nennt die Pro-Funktionen aus dem Bestand: „Sie laufen weiter
  und bleiben bearbeitbar; Neues anlegen braucht Pro.“

## Lizenz einspielen

Verwaltung → **System** → Karte **Lizenz** → Datei `.lzlizenz` wählen →
**Lizenz einspielen**. Die Karte zeigt das Ergebnis (Deutsch oder Englisch),
die Edition und bis wann Updates enthalten sind. Gespeichert wird nur eine
Datei, die zu dieser Station gehört und echt signiert ist. Eine ältere Datei
ersetzt keine mit späterem „Updates bis“; die Karte sagt das dazu.

Ohne Browser: `POST /api/lizenz` mit der Datei als Formularfeld `datei` oder
JSON `{"text": "…"}`; `DELETE /api/lizenz` entfernt sie.

Eine Lizenz schaltet jede Version frei, die bis zum Ende ihres
Update-Zeitraums erschienen ist (`RELEASE_DATUM` im Programmordner). Eine
neuere Version läuft danach als Free, bis die Updates verlängert sind; die
ältere bleibt Pro.

## Wo die Dateien liegen

Außerhalb des Programmordners, damit `install_pi.sh`, ein Update oder ein
neuer Klon sie nicht anfassen:

| System | Ordner |
|---|---|
| Raspberry Pi, Linux, macOS | `~/.config/lz-media-station/` (oder `$XDG_CONFIG_HOME/lz-media-station/`) |
| Windows | `%APPDATA%\LZ Media Station\` |

Darin `lizenz.lzlizenz` (die Lizenz) und `pro-bestand.json` (der Bestand).
`LZ_LIZENZ_ORDNER` legt einen anderen Ort fest. Die Konfigurationssicherung
(`/api/backup`) enthält beide nicht; eine Wiederherstellung ändert die
Lizenz nicht.

## Für Entwickler

- `lizenz.py`: Lizenzdatei, Bestand, `umfang_aus_config()`, die Prüfung
  `pruefe_wachstum()` (vor jedem Speichern unter dem Schloss der
  Konfiguration) und `pruefe_nutzung()` für Handlungen.
- `api_lizenz.py`: `/api/lizenz`, die 402-Antwort, der Kopf `X-LZ-Manager`.
- `vendor/lz_lizenz/`: Kopie von lz-lizenz (`HERKUNFT.md`), nicht hier ändern.
- `station-manager/lizenz.js`: der Manager liest die Edition aus
  `/api/identity` und prüft selbst keine Lizenzdatei.
- `scripts/lizenz_schluessel.py --tag vX.Y.Z` sperrt im Release-Lauf jedes
  Release ohne Produktivschlüssel, mit Testschlüssel, mit `VERSION` ungleich
  Tag oder mit einem `RELEASE_DATUM`, das nicht zum Release passt. Vor dem
  Taggen `VERSION` und `RELEASE_DATUM` setzen.
- Tests: `tests/test_lizenz.py` (Grenzen mit eingeschalteter Lizenzpflicht,
  Katalog-Standard, Übergangsregel mit `tests/fixtures/config-3x-pro.json`),
  `station-manager/test/lizenz.test.js`.
