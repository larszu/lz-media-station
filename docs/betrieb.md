# Betrieb: Medien-Check, Sicherung, Neustart nach Absturz

## Medien-Check beim Upload

Der häufigste Ausfallgrund einer Medienstation ist kein Defekt, sondern eine
**Datei**: ein 4K-Video mit 60 fps sieht auf dem Notebook großartig aus und
ruckelt auf dem Pi zur Diashow. Bemerkt wurde das bisher beim Aufbau — oder in
der Ausstellung, denn der Upload war stumm: jede Datei mit erlaubter Endung
galt als gut.

Nach dem Upload eines Videos prüft die Station und meldet in der
Medienbibliothek:

| Befund | Schwelle |
|---|---|
| Auflösung zu hoch | über 1920×1080, hochkant über 1080×1920 |
| Codec ohne Hardware-Dekodierung | alles außer H.264 |
| Bildrate zu hoch | über 31 fps |
| Bitrate sehr hoch | über 20 Mbit/s |

**Es sind Hinweise, keine Sperren.** Wer weiß, was er tut (ein Pi 5 mit einem
kurzen 4K-Clip), soll nicht vom Werkzeug ausgebremst werden — die Datei ist
hochgeladen und zuweisbar.

Gemessen wird mit `ffprobe` (Teil von ffmpeg). Fehlt es, gibt es **keine
Warnung und keinen Fehler**, sondern schlicht keine Prüfung — ein fehlendes
Hilfsprogramm darf keinen Upload verhindern. „Nicht geprüft" ist dabei
ausdrücklich keine Entwarnung und wird auch nicht als solche gemeldet.

```bash
sudo apt install ffmpeg     # falls die Prüfung genutzt werden soll
```

## Videos für den Pi umwandeln

Unter **Medienbibliothek → Videos → Für den Pi umwandeln** macht die Station
aus einem Video H.264 (High) mit höchstens 1920×1080 (hochkant 1080×1920) und
30 Bildern/s, Ton als AAC, in einer MP4-Datei. Das Seitenverhältnis bleibt, kleinere Videos werden
nicht vergrößert, aus 50 und 60 fps wird genau jedes zweite Bild.

- **Von Hand**: Video wählen, „Umwandeln“.
- **Von selbst**: der Schalter darunter reiht nach dem Hochladen jedes Video
  ein, zu dem der Medien-Check etwas findet. Ab Werk ist er aus.

Es läuft immer nur eine Umwandlung, mit niedriger Priorität; die übrigen
warten. „Abbrechen“ geht jederzeit. Der Pi 5 hat keinen H.264-Encoder in
Hardware, es rechnet die CPU: Ein langes Video wandelt ein Rechner schneller um.

**Das Original bleibt**, bis du „Original ersetzen“ drückst. Dann tritt das
neue Video in allen Layouts, Listen und Untertiteln an seine Stelle, und das
Original wird gelöscht. `film.mp4` behält den Namen, aus `film.mov` wird
`film.mp4`. „Verwerfen“ löscht nur das Ergebnis; ein Layout, das es schon zeigt,
zeigt danach wieder das Original.

Fertige Ergebnisse überstehen einen Neustart der Station, eine laufende
Umwandlung nicht. Sie beginnt nur, wenn so viel Platz frei ist, wie das
Original belegt, und 500 MB dazu. Ohne `ffmpeg` fehlt der Abschnitt.

## Chromecast bleibt schwarz

Unter **Medien abfeuern → Chromecast** die Datei und das Gerät wählen, dann
**Diagnose**. Die Station prüft und schaltet dabei nichts:

- ob unter der Adresse ein Chromecast antwortet,
- was er meldet: laufende App, Ton stumm, Fernseher im Standby oder auf einem
  anderen Eingang, letzte Datei mit Fehler abgebrochen,
- ob die Station unter der Adresse erreichbar ist, die sie ihm nennt,
- ob er die zuletzt geschickte Datei abgeholt hat. Nein heißt Netz oder
  Firewall, Ja heißt: es liegt an der Datei,
- ob er Dateityp, Codec, Bildgröße und Ton abspielen kann, nach
  [Googles Liste](https://developers.google.com/cast/docs/media).

„Chromecast“ heißen drei Generationen gleich. Für sie gilt, was jede kann:
H.264 bis 1080p mit 30 oder 720p mit 60 Bildern/s. Die höheren Grenzen des
Chromecast Ultra gelten nur, wenn ihn die Suche gefunden hat. Was nicht passt,
bringt [Für den Pi umwandeln](#videos-für-den-pi-umwandeln) auf dieses Maß.

## PDF und Präsentationen

Unter **Medienbibliothek → Dokumente** eine PDF-, PPTX-, ODP- oder DOCX-Datei
hochladen (bis 50 MB, bis 200 Seiten). Die Station macht aus jeder Seite ein
Bild, dessen längere Kante 1920 Pixel hat. Danach Layout und Region wählen,
Sekunden je Seite eintragen, „Einfügen“: Die Seiten stehen am Ende der
Playlist, in der richtigen Reihenfolge.

- **Neue Fassung**: dieselbe Datei (gleicher Name) noch einmal hochladen. Ihre
  Seiten ersetzen die alten in allen Layouts und behalten die Standzeit. Kommen
  Seiten dazu, erscheinen sie dort, wo vorher alle Seiten liefen; eine Auswahl
  einzelner Seiten bleibt eine Auswahl.
- **Verloren gehen** Animationen, Übergänge, Ton und Videos in Folien.
- **Löschen** entfernt das Dokument, seine Bilder und die Einträge in den
  Layouts.

Die Station braucht dafür zwei freiwillige Programme. Fehlt eins, sagt sie es
beim Hochladen; das Dokument bleibt liegen, und „Seiten erzeugen“ holt es nach.

```bash
sudo apt install poppler-utils                              # PDF
sudo apt install libreoffice-impress libreoffice-writer     # PPTX, ODP, DOCX
```

LibreOffice ist groß. Auf einem kleinen Pi ist es einfacher, die Präsentation
am Rechner als PDF zu speichern.

## Sicherung und Wiederherstellung

Eine Station wird geklont (die nächste Ausstellung, derselbe Aufbau) oder nach
einem SD-Karten-Defekt wiederhergestellt. Bisher hieß das: die `config.json`
von Hand über SSH kopieren.

Im Admin unter **Sicherung**:

- **Konfiguration sichern** lädt alle Einstellungen als JSON herunter (Zonen
  inkl. Playlist-Optionen, Zeitplan, Sensor, Lautstärken, Netzwerk-Anzeige-IP).
- **Sicherung einspielen** ersetzt die laufende Konfiguration vollständig.

**Medien-Dateien sind nicht enthalten** — nur die Konfiguration. Die Videos und
Bilder gehen weiterhin über den Upload (oder den Bulk-Upload des Station
Managers).

### Wiederherstellen heilt, statt abzulehnen

Anders als `POST /api/config`, das einen falschen Wert mit Feldnamen
zurückweist, wird beim Einspielen **repariert**: unbrauchbare Werte fallen auf
die Vorgabe zurück, fehlende Felder werden ergänzt, unbekannte Felder wandern
nicht ein.

Der Grund ist der Ernstfall. Eine Sicherung kann aus einer älteren Fassung
stammen, in der es Felder noch nicht gab oder anders hießen. Eine
Wiederherstellung, die an einem einzigen veralteten Feld scheitert, ist genau
dann nutzlos, wenn man sie braucht: Karte tot, Ausstellung öffnet in einer
Stunde.

Sensor- und Port-Änderungen wirken erst nach einem **Neustart** der Station —
die Abstandsquelle wird beim Programmstart gebaut. Die Antwort sagt das auch,
sonst sucht jemand den Fehler in der Verdrahtung.

## Neustart nach einem Absturz

Auf dem Pi startet `start.sh` (Autostart nach der Anmeldung) zwei Wächter aus
`waechter.sh`. Sie kommen mit dem normalen Update auf die Station, einzurichten
ist nichts.

| Was passiert | Was der Wächter tut |
|---|---|
| Der Server (`main.py`) endet | nach 5 Sekunden neu starten |
| Chromium endet | nach 5 Sekunden neu starten, sobald der Server antwortet |
| Nur der Tab stürzt ab, Chromium läuft weiter | nach gut einer Minute ohne Lebenszeichen der Anzeige neu starten |
| Es scheitert immer wieder sofort | Pause verdoppeln, höchstens 60 Sekunden |
| Der Server läuft schon (systemd-Dienst, von Hand) | keinen zweiten starten |

**Wer am Gerät arbeitet, wird nicht unterbrochen.** ESC führt von der Anzeige
in die Verwaltung; dort meldet sich keine Anzeige mehr. Die Station merkt sich
deshalb, welche Seite der Browser auf diesem Gerät zuletzt geholt hat, und
hält ihn nur dann für abgestürzt, wenn das die Anzeige war
(`GET /api/betrieb/kiosk`).

```bash
tail /tmp/lz_waechter.log                    # wann wurde was neu gestartet
cat /tmp/lz_main.log.alt                     # Log des Laufs vor dem Neustart
bash ~/lz-media-station/waechter.sh stop     # alles beenden (Wartung)
~/lz-media-station/start.sh                  # wieder starten
```

`pkill -f 'python3 main.py'` beendet den Server nur kurz: der Wächter startet
ihn wieder. Das ist nach einem `git pull` der schnellste Weg zum neuen Stand.

## Fehlerseite

Geht in einer Anfrage etwas Unerwartetes schief, antworten Schnittstellen mit
`500` und `{"error": …}`. Seiten zeigen einen kurzen Hinweis und laden sich
nach 15 Sekunden neu; auf der Anzeige steht nur eine dezente Zeile auf
Schwarz. Die Ursache steht im Log, nicht in der Antwort.
