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

## Geschützter Verkaufsbuild (nur privater Vorbereitungsweg, noch NICHT freigegeben)

Der öffentliche Quellstand und vorhandene Releases behalten `VERKAUFSBUILD=false` und die bisherige Übergangsregel; ihre Binaries werden nicht nachträglich gesperrt. Der vorbereitete private Build setzt **beide** Profil-Dateien (Station und Manager) nur in einem exportierten privaten, nicht versionierten Staging-Ordner auf `True/true`, etwa `python3 scripts/privater_verkaufsstand.py /privates/staging --private-staging-confirmed`. Ordnerzugriff 0700, keine Veröffentlichung oder Signierung durch dieses Skript. Vor jeder tatsächlichen Verkaufsversion müssen eine neue eindeutige Version und ein geprüftes tatsächliches Release-Datum gesetzt sein (der bisherige v3.3.0-Stand bleibt unverändert öffentlich). Der öffentliche Release-Lauf verweigert jedes private Profil bereits vor Paketierung; private Signier- und Upload-Pipeline darf niemals öffentlich zugängliche CI-Artefakte erzeugen.

Im geschützten Stationsprofil bleibt die Lizenzpflicht trotz `LZ_LIZENZPFLICHT=0` an. Eine neue Station bzw. beschädigte/fehlende Bestandsdatei erhält keine Pro-Berechtigungen allein durch beliebig importierte Konfiguration oder vorgegebene Hardware, keine 14-Tage-Freischaltung. Ein bestehender Bestand aus der öffentlichen Version bleibt erhalten. Der tatsächliche HTTP-Restore prüft hier auch den zulässigen Funktionsumfang atomar, nicht bloß die Konfigurationsstruktur. Bestehende Konfigurationen werden weiterhin abgespielt und unverändert/kleiner bearbeitet; ein echter Legacy-Bestand erlaubt Wiederaufbau bis zur bereits genutzten Grenze. **Migrationsgate vor Privat-Installer:** echte Bestandsinstallationen müssen über den bisherigen freigegebenen Stand eine gültige Bestandsdatei erzeugt haben und die Wiedergabe/Schirmnutzung vor der Installation nachweislich migrieren. Fehlende/kaputte Bestandsdatei auf bestehendem Kunden-System nicht automatisch durch ein beliebiges Inventar ersetzen, sondern Migration/Support durchführen; keine erzwungene Aktualisierung, kein Rücksetzen von Medien oder Konfiguration. Kein DRM gegen Administratoren, Quellcode-Manipulation oder manuell kopierte Altversionen; lokale Besitz-/Wartungsrechte bleiben erhalten.

Der geschützte Manager verwendet weiter die Stationslizenz pro Standort. Er kann auch ältere/unerreichbare Stationen anzeigen und lesen, erwirbt aus einer fehlenden oder widersprüchlichen Lizenzmeldung aber keine Pro-Berechtigung. Vor Schreib-IPC, Upload, Bulk-Konfiguration, Einbettung/Öffnen der Verwaltung und neuer Gruppenvergabe wird die zugehörige Stationsidentität frisch geprüft; weder alte Kachelzustände noch reine Renderer-Markierungen reichen. Selbst wenn die alte Station wegen ihres älteren Release-Datums noch Pro meldet, darf ein neuerer geschützter Manager keine neue Pro-Funktion nutzen, wenn sein eigenes fest eingebettetes `RELEASE_DATUM` nach dem gemeldeten (von der Station signaturgeprüften) `updates_bis` liegt. Bestehende abgedeckte Managerstände bleiben nach Ablauf nutzbar; vorhandener Verwaltungsbestand bleibt separat erhalten. Rechte zur bereits genutzten Verwaltung/Gruppe bleiben entsprechend Bestand; Lizenzimport, Vorschau, manuelle freie Stationsverwaltung bleiben möglich. Der LAN-Status ist eine Meldung des jeweiligen lokalen Servers, keine kryptografische Authentifizierung fremder Hosts. Stationen nur in eigener vertrauenswürdiger Infrastruktur verwenden; kein neuer Cloud-Account/Schlüssel oder Lizenzinhalt im Netzwerk erforderlich.

Verkaufsbuilds dürfen sich noch nicht über die öffentlichen GitHub-Updatepfade ersetzen: beide integrierten Checker bleiben fail-closed, kein GitHub-Link/Paket; der öffentliche Pi-Installer bricht vor apt/Git/Service-Änderungen ab, wenn er auf einem geschützten Stand oder dessen Zielordner ausgeführt wird. Der echte private Updater muss die gemeinsame Lizenzdienst-Registry mit unterstützten nativen Paketen, signiertem herstellergebundenem Manifest, authentisiertem Download und SHA-Prüfung integrieren. Gesetzlich erforderliche Sicherheits-/Vertragskonformitätsupdates bleiben unabhängig vom optionalen Updatejahr geschuldet; der separate signierte Wartungsnachweis aus lz-lizenz muss server- und appseitig tatsächlich implementiert/abgenommen werden, kein Datumstrick/Feature-Bypass. Bis dahin keine Verkaufsfreigabe. Ebenfalls erforderlich: echter privater signierter Station-Installer (Linux/Pi, Win/macOS soweit als Produkt vorgesehen) mit getesteter Migration/Retention und Manager-App (macOS Developer ID + notarisiert/stapled, Windows bis Azure ausdrücklich unsigniert), vollständige native/private Artefakt-Registry, Reinstall/Erstattung/Recovery und Shop-Abnahme. Kein neues öffentliches Pro-Paket, keine echten Zahlungen und keine geänderte öffentliche Lizenz-/Webseite.
