#!/usr/bin/env python3
"""HTTP-Schnittstelle fuer drahtloses Praesentieren (PIN, eine Quelle zur Zeit).

`/api/teilen`            GET   Zustand: laufende Sitzung, aktive und wartende Quelle (ohne PIN)
`/api/teilen/ruhebild`   GET   wie oben, MIT PIN — nur vom Geraet selbst (Ruhebild zeigt sie an)
`/api/teilen/verfuegbar` GET   welche Wege auf dem Geraet laufen koennen (AirPlay, Miracast, Browser)
`/api/teilen/start`      POST  Meeting beginnt: neue PIN
`/api/teilen/ende`       POST  Meeting-Ende: alle trennen, PIN ungueltig
`/api/teilen/anmelden`   POST  `{quelle, pin, name}` — eine Quelle meldet sich
`/api/teilen/bestaetigen` POST `{annehmen: true|false}` — Wechsel zur wartenden Quelle
`/api/teilen/trennen`    POST  `{quelle}`

Die Logik steht in `teilen.py`. Die PIN verlaesst die Station nur ueber
`/api/teilen/ruhebild` und nur fuer Aufrufe vom Geraet selbst, damit sie auf
dem Ruhebild stehen kann, ohne dass sie jeder im Netz abfragt.
"""
import time

from flask import Blueprint, jsonify, request

import teilen as T


def erzeuge_blueprint(controller):
    bp = Blueprint("teilen", __name__)
    t = T.Teilen()

    def lokal():
        return (request.remote_addr or "") in ("127.0.0.1", "::1")

    @bp.route("/api/teilen")
    def api_teilen():
        return jsonify(t.zustand())

    @bp.route("/api/teilen/ruhebild")
    def api_teilen_ruhebild():
        if not lokal():
            return jsonify({"error": "nur vom Gerät selbst"}), 403
        return jsonify(t.zustand(mit_pin=True))

    @bp.route("/api/teilen/verfuegbar")
    def api_teilen_verfuegbar():
        return jsonify(T.verfuegbar())

    @bp.route("/api/teilen/start", methods=["POST"])
    def api_teilen_start():
        if not lokal():
            return jsonify({"error": "nur vom Gerät selbst (Companion/Kalender-Hook)"}), 403
        t.starten()
        return jsonify(t.zustand(mit_pin=True))

    @bp.route("/api/teilen/ende", methods=["POST"])
    def api_teilen_ende():
        if not lokal():
            return jsonify({"error": "nur vom Gerät selbst (Companion/Kalender-Hook)"}), 403
        t.beenden()
        return jsonify(t.zustand())

    @bp.route("/api/teilen/anmelden", methods=["POST"])
    def api_teilen_anmelden():
        d = request.get_json(silent=True) or {}
        try:
            erg = t.anmelden(d.get("quelle"), d.get("pin"), d.get("name"), time.time())
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        except PermissionError as e:
            return jsonify({"error": str(e)}), 403
        return jsonify({"ergebnis": erg, **t.zustand()})

    @bp.route("/api/teilen/bestaetigen", methods=["POST"])
    def api_teilen_bestaetigen():
        if not lokal():
            return jsonify({"error": "nur vom Gerät selbst (Companion/Bedienung am Raum)"}), 403
        d = request.get_json(silent=True) or {}
        if not t.bestaetigen(bool(d.get("annehmen")), time.time()):
            return jsonify({"error": "niemand wartet"}), 409
        return jsonify(t.zustand())

    @bp.route("/api/teilen/trennen", methods=["POST"])
    def api_teilen_trennen():
        if not lokal():
            return jsonify({"error": "nur vom Gerät selbst"}), 403
        d = request.get_json(silent=True) or {}
        if not t.trennen(d.get("quelle")):
            return jsonify({"error": "Quelle ist nicht aktiv"}), 409
        return jsonify(t.zustand())

    return bp
