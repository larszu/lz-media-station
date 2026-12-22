#!/usr/bin/env python3
"""Warum bleibt der Fernseher schwarz? Die Diagnose fuer den Chromecast (#53).

Der Standard-Empfaenger scheitert still: kurz ein Ladebild, dann nichts. Dieses
Modul fragt der Reihe nach ab, was die Station selbst wissen kann, und startet
oder stoppt dabei nichts:

  1. Antwortet unter der Adresse ein Chromecast (Port 8009, TLS)?
  2. Was meldet er: laufende App, Lautstaerke, Eingang, Zustand des Abspielers?
  3. Erreicht man die Station unter der Adresse, die sie ihm nennt?
  4. Hat er die zuletzt geschickte Datei ueberhaupt abgeholt?
  5. Kann er die Datei abspielen (Container, Codecs, Bildgroesse)?

WOHER DIE GRENZEN STAMMEN. `beurteile_datei` haelt sich an Googles Liste
https://developers.google.com/cast/docs/media (abgerufen 22.12.2026). Sicher
erkannt wird nur der Chromecast Ultra (Modellname im mDNS-Eintrag). „Chromecast"
heissen drei Generationen gleich; fuer sie und alle unbekannten Geraete gilt,
was JEDER Chromecast kann: H.264 bis 1080p mit 30 oder 720p mit 60 Bildern/s.

Ein Schritt ist `{"stufe": ok|hinweis|warnung|fehler, "text": …}`. Nichts hier
wirft nach aussen.
"""
import json
import os
import socket
import ssl
import subprocess
import time

import chromecast as C
import medien_check

BILD_ENDUNGEN = (".apng", ".bmp", ".gif", ".jpg", ".jpeg", ".png", ".webp")
VIDEO_ENDUNGEN = (".mp4", ".m4v", ".webm")

#: Ton, den der Empfaenger selbst dekodiert (ffprobe-Namen), und Ton, den er
#: nur an den Fernseher durchreichen kann.
TON_GUT = ("aac", "mp3", "opus", "vorbis", "flac")
TON_DURCHGEREICHT = ("ac3", "eac3")

#: Codec -> [(Breite, Hoehe, Bilder/s)]; eine Zeile muss passen.
JEDER = {"h264": [(1920, 1080, 30), (1280, 720, 60)],
         "vp8": [(1920, 1080, 30), (1280, 720, 60)]}
ULTRA = {"h264": [(1920, 1080, 60)], "vp8": [(3840, 2160, 30)],
         "hevc": [(3840, 2160, 60)], "vp9": [(3840, 2160, 60)]}


def _schritt(stufe, text):
    return {"stufe": stufe, "text": text}


# ───────────────────────────── Die Datei ───────────────────────────────────

def beurteile_datei(name, spuren, modell=""):
    """Rein: `spuren` wie `lies_spuren` sie liefert, None = nicht geprueft."""
    endung = os.path.splitext(name)[1].lower()
    if endung in BILD_ENDUNGEN:
        return [_schritt("ok", f"Bildformat {endung[1:].upper()} kann jeder Chromecast")]
    heraus = []
    if endung not in VIDEO_ENDUNGEN:
        heraus.append(_schritt("warnung", f"Dateityp {endung[1:].upper() or '?'} steht nicht auf Googles Liste — MP4 oder WebM nehmen"))
    if spuren is None:
        heraus.append(_schritt("hinweis", "Codec nicht geprüft — ffprobe fehlt oder kann die Datei nicht lesen"))
        return heraus

    ultra = modell.strip().lower() == "chromecast ultra"
    grenzen = ULTRA if ultra else JEDER
    video = next((s for s in spuren if s["art"] == "video"), None)
    ton = next((s for s in spuren if s["art"] == "audio"), None)
    if video is None:
        heraus.append(_schritt("fehler", "Die Datei hat keine Videospur"))
    else:
        codec, b, h, rate = video["codec"], video["breite"], video["hoehe"], video["rate"]
        masse = f"{codec.upper()} {b}×{h}" + (f" mit {rate:.0f} Bildern/s" if rate else "")
        if codec not in grenzen:
            if codec in ULTRA:
                heraus.append(_schritt("warnung", f"{masse} spielen nur einzelne Modelle, etwa der Chromecast Ultra — H.264 kann jeder"))
            else:
                heraus.append(_schritt("fehler", f"{masse} — diesen Codec spielt der Chromecast nicht, in H.264 umwandeln"))
        # Ein Bild mehr je Sekunde Spielraum: 30000/1001 und Messrauschen.
        elif any(b <= gb and h <= gh and (rate or 0) <= gr + 1 for gb, gh, gr in grenzen[codec]):
            heraus.append(_schritt("ok", f"{masse} passt"))
        else:
            heraus.append(_schritt("warnung", f"{masse} schafft {'der Chromecast Ultra nicht' if ultra else 'nicht jeder Chromecast'}"))
    if ton is not None and ton["codec"] in TON_DURCHGEREICHT:
        heraus.append(_schritt("warnung", f"Ton {ton['codec'].upper()} reicht der Chromecast nur durch — ohne passenden Fernseher bleibt es still; AAC geht immer"))
    elif ton is not None and ton["codec"] not in TON_GUT and not ton["codec"].startswith("pcm_"):
        heraus.append(_schritt("fehler", f"Ton {ton['codec'].upper()} spielt der Chromecast nicht — in AAC umwandeln"))
    return heraus


def lies_spuren(pfad):
    """[{art, codec, breite, hoehe, rate}] per ffprobe, None wenn das nicht geht."""
    if not medien_check.verfuegbar():
        return None
    try:
        roh = subprocess.run(
            [medien_check.PROGRAMM, "-v", "error", "-show_entries",
             "stream=codec_type,codec_name,width,height,avg_frame_rate", "-of", "json", pfad],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=medien_check.ZEITGRENZE_S, check=True).stdout
        return [{"art": s.get("codec_type"), "codec": s.get("codec_name") or "?",
                 "breite": s.get("width") or 0, "hoehe": s.get("height") or 0,
                 "rate": medien_check._bildrate(s.get("avg_frame_rate"))}
                for s in json.loads(roh).get("streams") or []] or None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


# ───────────────────────────── Das Geraet ──────────────────────────────────

def _grund(e):
    if isinstance(e, ssl.SSLError):
        return "Port 8009 ist offen, spricht aber nicht das Cast-Protokoll — ist das ein Chromecast?"
    if isinstance(e, socket.gaierror):
        return "Den Namen kennt das Netz nicht — die IP-Adresse eintragen"
    if isinstance(e, ConnectionRefusedError):
        return "Unter der Adresse läuft ein Gerät, aber kein Chromecast (Port 8009 ist zu)"
    if isinstance(e, socket.timeout):
        return "Keine Antwort — Gerät aus, falsche Adresse, anderes Netz oder WLAN mit getrennten Teilnehmern"
    return f"Keine Verbindung ({e})"


def frage_geraet(ip):
    """(schritte, erreichbar) — liest nur: GET_STATUS an Geraet und Abspieler."""
    start = time.monotonic()
    try:
        with C.CastVerbindung(ip) as c:
            c.verbinde_mit(C._PLATTFORM)
            c.sende(C._PLATTFORM, C.NS_EMPFAENGER, {"type": "GET_STATUS", "requestId": c._naechste_id()})
            antwort = c.warte_auf({"RECEIVER_STATUS"})
            if antwort is None:
                return [_schritt("fehler", "Verbunden, aber der Chromecast antwortet nicht — einmal vom Strom trennen")], False
            heraus = [_schritt("ok", f"Chromecast antwortet ({(time.monotonic() - start) * 1000:.0f} ms)")]
            status = antwort.get("status") or {}
            heraus += beurteile_status(status)
            app = _laufende_app(status)
            if app and app.get("transportId") and any(
                    n.get("name") == C.NS_MEDIEN for n in app.get("namespaces") or []):
                c.verbinde_mit(app["transportId"])
                c.sende(app["transportId"], C.NS_MEDIEN, {"type": "GET_STATUS", "requestId": c._naechste_id()})
                medien = c.warte_auf({"MEDIA_STATUS"})
                heraus += beurteile_wiedergabe((medien or {}).get("status"))
            return heraus, True
    except (OSError, ConnectionError) as e:
        return [_schritt("fehler", _grund(e))], False
    except Exception as e:  # noqa: BLE001 — eine Diagnose darf nicht selbst ausfallen
        return [_schritt("fehler", f"Unerwartete Antwort des Chromecast ({e})")], False


def _laufende_app(status):
    apps = status.get("applications") or []
    return next((a for a in apps if not a.get("isIdleScreen")), None)


def beurteile_status(status):
    heraus = []
    app = _laufende_app(status)
    heraus.append(_schritt("hinweis", f"Auf dem Chromecast läuft „{app.get('displayName') or app.get('appId')}“" if app
                           else "Es läuft gerade keine App"))
    ton = status.get("volume") or {}
    if ton.get("muted"):
        heraus.append(_schritt("warnung", "Der Ton ist stumm geschaltet"))
    elif ton.get("level") == 0:
        heraus.append(_schritt("warnung", "Die Lautstärke steht auf 0"))
    # Beides meldet nur ein Geraet, dessen Fernseher HDMI-CEC spricht.
    if status.get("isStandBy") is True:
        heraus.append(_schritt("warnung", "Der Fernseher ist im Standby"))
    elif status.get("isActiveInput") is False:
        heraus.append(_schritt("warnung", "Der Fernseher zeigt gerade einen anderen Eingang"))
    return heraus


def beurteile_wiedergabe(liste):
    """`status` aus MEDIA_STATUS; leer heisst, es ist nichts geladen."""
    if not liste:
        return [_schritt("hinweis", "Der Abspieler hat nichts geladen")]
    s = liste[0]
    zustand, grund = s.get("playerState"), s.get("idleReason")
    if zustand == "IDLE" and grund == "ERROR":
        return [_schritt("fehler", "Der Abspieler hat die letzte Datei mit einem Fehler abgebrochen")]
    texte = {"PLAYING": "Die Wiedergabe läuft", "PAUSED": "Die Wiedergabe ist angehalten",
             "BUFFERING": "Der Abspieler lädt noch — bleibt das so, ist das Netz zu langsam"}
    return [_schritt("warnung" if zustand == "BUFFERING" else "ok" if zustand == "PLAYING" else "hinweis",
                     texte.get(zustand, "Der Abspieler ist im Leerlauf"))]


# ───────────────────────────── Die Station ─────────────────────────────────

def pruefe_station(host, port, cast_ip=""):
    """Erreicht man die Station unter der Adresse, die der Chromecast bekommt?
    Eine Firewall zwischen beiden sieht man von hier aus nicht."""
    adresse = f"{host}:{port}"
    if host.startswith("127.") or host == "localhost":
        return [_schritt("fehler", f"Die Station nennt sich {adresse} — damit sucht der Chromecast bei sich selbst. Anzeige-IP in den Einstellungen eintragen")]
    try:
        socket.create_connection((host, port), 3).close()
    except OSError:
        return [_schritt("fehler", f"Die Station ist unter {adresse} nicht erreichbar — Anzeige-IP in den Einstellungen prüfen")]
    heraus = [_schritt("ok", f"Der Chromecast holt Dateien von {adresse}")]
    a, b = host.split("."), cast_ip.split(".")
    if len(a) == len(b) == 4 and (a + b == [t for t in a + b if t.isdigit()]) and a[:3] != b[:3]:
        heraus.append(_schritt("warnung", "Station und Chromecast liegen vermutlich in verschiedenen Netzen"))
    return heraus


def beurteile_abruf(abruf):
    """`{datei, geschickt, geholt}` der letzten Sendung an dieses Geraet."""
    if not abruf or (not abruf.get("geholt") and time.time() - abruf["geschickt"] < 5):
        return []   # nichts geschickt, oder er ist noch dabei
    if abruf.get("geholt"):
        return [_schritt("ok", f"{abruf['datei']} hat er abgeholt — bleibt der Schirm schwarz, liegt es an der Datei")]
    return [_schritt("fehler", f"{abruf['datei']} hat er nie abgeholt — er erreicht die Station nicht (Firewall, getrenntes WLAN)")]


def diagnose(ip, host, port, datei=None, pfad=None, modell="", abruf=None):
    """Alle Schritte in Reihenfolge. `ok` heisst: kein Schritt ist ein Fehler."""
    schritte, erreichbar = frage_geraet(ip)
    schritte += pruefe_station(host, port, ip)
    if erreichbar:
        schritte += beurteile_abruf(abruf)
    if datei:
        schritte += beurteile_datei(datei, lies_spuren(pfad) if pfad and not datei.lower().endswith(BILD_ENDUNGEN) else None, modell)
    return {"ok": not any(s["stufe"] == "fehler" for s in schritte), "schritte": schritte}
