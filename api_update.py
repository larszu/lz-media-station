#!/usr/bin/env python3
"""`POST /api/update/pruefen` — nach einer neueren Fassung sehen (update_check.py).

Nur auf Knopfdruck aus der Verwaltung; die Station fragt nie von selbst.
"""
from flask import Blueprint, current_app, jsonify

import lizenz as L
import update_check as U


def erzeuge_blueprint(controller):
    bp = Blueprint("update", __name__)

    @bp.route("/api/update/pruefen", methods=["POST"])
    def api_update_pruefen():
        from web_ui import lies_version   # hier, weil web_ui dieses Modul laedt
        if L.von(controller).verkaufsbuild:
            return jsonify({"stand": "fehler", "aktuell": lies_version(), "grund": "Geschützter Update-Kanal noch nicht verfügbar; bestehende Version bleibt installiert."})
        hole = current_app.config.get("UPDATE_HOLE") or U.hole_release
        return jsonify(U.pruefe(lies_version(), L.von(controller).zustand().get("updates_bis"), hole))

    return bp
