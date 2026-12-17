#!/usr/bin/env python3
"""HTTP-Schnittstelle der Lizenz (`/api/lizenz`) und die Sperr-Antwort.

* `GET /api/lizenz` — Edition, Lizenzpflicht, Meldung, gesperrte Funktionen,
  Bestand (siehe `lizenz.py`).
* `POST /api/lizenz` — eine `.lzlizenz`-Datei einspielen: als Datei-Upload
  (`datei`) oder JSON `{"text": "…"}`. Antwortet mit dem Pruefergebnis und
  der Meldung (DE/EN). Gespeichert wird nur, was zu dieser Station gehoert.
* `DELETE /api/lizenz` — die Lizenzdatei entfernen (zurueck auf Free).

`init` haengt zwei Dinge an die App: Jede `lizenz.Gesperrt` wird zu
**402** mit Text und Kennung — die Verwaltung zeigt die Meldung wie jede
andere. Und Anfragen des Station Managers (Kopf `X-LZ-Manager`) zaehlen als
Funktion `verwaltung`: ohne Pro antwortet die Station auf Schreibzugriffe des
Managers mit 402; Lesen (Status, Vorschau) bleibt frei.
"""
from flask import Blueprint, jsonify, request

import lizenz as L

MANAGER_KOPF = "X-LZ-Manager"
LIZENZ_MAX_B = 16 * 1024
#: Schreibwege, die der Manager auch ohne Pro nutzt: die Lizenz selbst
#: einspielen und das Vorschaubild anfordern (das ist Lesen, nur per POST).
FREI_FUER_MANAGER = ("/api/lizenz", "/api/anzeige/screenshot/anfordern")


def erzeuge_blueprint(controller):
    bp = Blueprint("lizenz", __name__)

    @bp.route("/api/lizenz")
    def api_lizenz():
        return jsonify(L.von(controller).zustand())

    @bp.route("/api/lizenz", methods=["POST"])
    def api_lizenz_einspielen():
        datei = request.files.get("datei")
        if datei is not None:
            roh = datei.read(LIZENZ_MAX_B + 1)
            try:
                text = roh.decode("utf-8")
            except UnicodeDecodeError:
                text = ""
        else:
            daten = request.get_json(silent=True) or {}
            text = daten.get("text") if isinstance(daten.get("text"), str) else ""
        if not text.strip():
            return jsonify({"error": "Keine Lizenzdatei erhalten"}), 400
        if len(text.encode("utf-8")) > LIZENZ_MAX_B:
            return jsonify({"error": "Das ist keine gültige LZ-Lizenzdatei."}), 400
        lz = L.von(controller)
        try:
            ergebnis = lz.einspielen(text)
        except OSError as e:
            return jsonify({"error": f"Lizenzdatei nicht speicherbar: {e}"}), 500
        antwort = {
            "ok": bool(ergebnis["gueltig"]),
            "grund": ergebnis["grund"],
            "meldung": L.LZ.meldung(ergebnis, "de"),
            "meldung_en": L.LZ.meldung(ergebnis, "en"),
            "lizenz": lz.zustand(),
        }
        return jsonify(antwort), (200 if ergebnis["gueltig"] else 422)

    @bp.route("/api/lizenz", methods=["DELETE"])
    def api_lizenz_entfernen():
        lz = L.von(controller)
        lz.entfernen()
        return jsonify({"ok": True, "lizenz": lz.zustand()})

    return bp


def init(app, controller):
    @app.errorhandler(L.Gesperrt)
    def gesperrt(e):
        return jsonify(e.antwort()), 402

    @app.before_request
    def verwaltung():
        if not request.headers.get(MANAGER_KOPF):
            return None
        lz = L.von(controller)
        lz.erfasse({"verwaltung": 1})
        if request.method in ("GET", "HEAD", "OPTIONS") or request.path in FREI_FUER_MANAGER:
            return None
        if not lz.darf_nutzen("verwaltung"):
            return jsonify(L.Gesperrt("verwaltung").antwort()), 402
        return None
