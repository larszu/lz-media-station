#!/usr/bin/env python3
"""HTTP-Schnittstelle der Timer (`timer.py`).

`/api/timer`                GET   alle Timer, die in einem Layout stehen
`/api/timer/<id>`           GET   ein Timer; `text` ist fertig zum Anzeigen
`/api/timer/<id>/<aktion>`  POST  start [{dauer_s, richtung}], pause,
                                  umschalten, reset, stellen {dauer_s}, plus {sekunden}

Jede Aktion geht als `befehl` `{typ: "timer", …Stand}` an die Anzeigen.
"""
import os

from flask import Blueprint, jsonify, request

import timer as T
import zustand

PFAD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "timer.json")


def erzeuge_blueprint(controller):
    bp = Blueprint("timer", __name__)
    uhren = getattr(controller, "timer", None)
    if uhren is None:
        uhren = controller.timer = T.Timer(zustand.lade(PFAD, {}))

    def fehlt(tid):
        return jsonify({"error": f"Timer '{tid}' steht in keinem Layout"}), 404

    @bp.route("/api/timer")
    def api_timer():
        return jsonify({"timer": [uhren.stand(tid) for tid in T.kennungen(controller.config)]})

    @bp.route("/api/timer/<tid>")
    def api_timer_stand(tid):
        if tid not in T.kennungen(controller.config):
            return fehlt(tid)
        return jsonify(uhren.stand(tid))

    @bp.route("/api/timer/<tid>/<aktion>", methods=["POST"])
    def api_timer_aktion(tid, aktion):
        bekannt = T.kennungen(controller.config)
        if tid not in bekannt:
            return fehlt(tid)
        daten = request.get_json(silent=True)
        if daten is not None and not isinstance(daten, dict):
            return jsonify({"error": "Inhalt: muss ein Objekt sein"}), 400
        try:
            stand = uhren.tue(tid, aktion, daten)
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        zustand.speichere(PFAD, uhren.fuer_datei(bekannt))
        controller.bus.senden("befehl", dict(stand, typ="timer"))
        return jsonify(stand)

    return bp
