#!/usr/bin/env python3
"""HTTP-Schnittstelle der Video-Umwandlung (Logik: `umwandlung.py`).

`/api/umwandlung`              GET   `{verfuegbar, automatisch, auftraege}`
`/api/umwandlung`              PUT   `{automatisch: bool}` — nach jedem Upload, zu dem der Medien-Check etwas sagt
`/api/umwandlung/<name>`       POST  ein Video einreihen
`/api/umwandlung/<name>`       DELETE  abbrechen oder das Ergebnis verwerfen; das Original bleibt
`/api/umwandlung/<name>/uebernehmen`  POST  das Ergebnis ersetzt das Original, auch in Layouts und Listen

Fortschritt kommt als SSE-Ereignis `umwandlung` (dieselben Daten wie GET).
"""
import os

from flask import Blueprint, jsonify, request
from werkzeug.utils import secure_filename

import umwandlung as U
import zustand

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PFAD = os.path.join(BASE_DIR, "umwandlung.json")


def erzeuge_blueprint(controller):
    from web_ui import MEDIA_DIRS
    bp = Blueprint("umwandlung", __name__)
    pfad = getattr(controller, "umwandlung_pfad", None) or PFAD
    daten = zustand.lade(pfad, {"automatisch": False, "fertig": []})

    def stand():
        return {"verfuegbar": U.verfuegbar(), "automatisch": bool(daten["automatisch"]),
                "auftraege": schlange.zustand()}

    def melde():
        fertig = schlange.fertige()
        if fertig != daten["fertig"]:
            daten["fertig"] = fertig
            zustand.speichere(pfad, daten)
        controller.bus.senden("umwandlung", stand())

    def umbenannt(alt, neu):
        """Layouts, Listen und Untertitel von `alt` auf `neu` umstellen."""
        with controller.lock:
            getroffen = U.ersetze_name(controller.config, alt, neu)
            if getroffen:
                controller.save_config()
        for fn in controller.medien_umbenannt:
            fn(alt, neu)
        if getroffen:
            controller.melde_config()

    schlange = U.Warteschlange(MEDIA_DIRS["videos"], melde, daten["fertig"], umbenannt)
    controller.umwandlung = schlange

    def nach_upload(media_type, name, hinweise):
        """Vom Upload gerufen: ein laufender Auftrag zur alten Datei gilt nicht mehr."""
        if media_type != "videos":
            return
        schlange.entferne(name)
        if daten["automatisch"] and hinweise and U.verfuegbar():
            schlange.hinzu(name)

    controller.nach_upload.append(nach_upload)

    @bp.route("/api/umwandlung")
    def api_umwandlung():
        return jsonify(stand())

    @bp.route("/api/umwandlung", methods=["PUT"])
    def api_umwandlung_setzen():
        roh = request.get_json(silent=True)
        if not isinstance(roh, dict) or not isinstance(roh.get("automatisch"), bool):
            return jsonify({"error": "automatisch: true oder false"}), 400
        daten["automatisch"] = roh["automatisch"]
        zustand.speichere(pfad, daten)
        return jsonify(stand())

    @bp.route("/api/umwandlung/<name>", methods=["POST"])
    def api_umwandlung_start(name):
        try:
            schlange.hinzu(secure_filename(name))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        return jsonify(stand())

    @bp.route("/api/umwandlung/<name>", methods=["DELETE"])
    def api_umwandlung_entfernen(name):
        if not schlange.entferne(secure_filename(name)):
            return jsonify({"error": "Kein Auftrag zu dieser Datei"}), 404
        return jsonify(stand())

    @bp.route("/api/umwandlung/<name>/uebernehmen", methods=["POST"])
    def api_umwandlung_uebernehmen(name):
        alt = secure_filename(name)
        try:
            neu = schlange.uebernimm(alt)
        except ValueError as e:
            return jsonify({"error": str(e)}), 409
        if neu != alt:
            umbenannt(alt, neu)
            schlange.loesche_original(alt)   # erst jetzt: vorher zeigt noch jemand darauf
        controller.melde_config()
        return jsonify({**stand(), "name": neu})

    return bp
