#!/usr/bin/env python3
"""HTTP-Schnittstelle der OGraf-Grafiken (`ograf.py`).

`/api/ograf`                 GET   Grafiken unter `grafiken/`, dazu unbrauchbare mit Grund
`/api/ograf/<id>`            GET   eine Grafik samt Stand
`/api/ograf/<id>/<aktion>`   POST  play [{schritt, daten}], stop, update {daten},
                                   aktion {id, inhalt}
`/grafiken/<ordner>/<pfad>`  GET   Dateien einer Grafik, nur aus ihrem Ordner

Aktionen gehen als `befehl` `{typ: "ograf", id, nr, aufrufe}` an die Anzeigen.
"""
import json
import os

from flask import Blueprint, Response, jsonify, request, send_from_directory

import ograf as O
import zustand

PFAD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ograf.json")


def erzeuge_blueprint(controller):
    bp = Blueprint("ograf", __name__)
    steuerung = getattr(controller, "ograf", None)
    if steuerung is None:
        steuerung = controller.ograf = O.Steuerung(zustand.lade(PFAD, {}))

    def stand(grafik, benutzt):
        return dict(steuerung.stand(grafik, benutzt.get(grafik["id"], True)), im_layout=grafik["id"] in benutzt)

    def antworte(daten):
        # Nicht `jsonify`: das sortiert die Felder nach dem Alphabet, und die
        # Verwaltung zeigt sie in der Reihenfolge, die der Gestalter gewaehlt hat.
        return Response(json.dumps(daten, ensure_ascii=False), mimetype="application/json")

    @bp.route("/api/ograf")
    def api_ograf():
        gut, schlecht = O.grafiken()
        benutzt = O.in_layouts(controller.config)
        return antworte({"grafiken": [stand(g, benutzt) for g in gut.values()], "unbrauchbar": schlecht})

    @bp.route("/api/ograf/<gid>")
    def api_ograf_stand(gid):
        grafik = O.grafiken()[0].get(gid)
        if grafik is None:
            return jsonify({"error": f"Grafik '{gid}' gibt es nicht unter grafiken/"}), 404
        return antworte(stand(grafik, O.in_layouts(controller.config)))

    @bp.route("/api/ograf/<gid>/<aktion>", methods=["POST"])
    def api_ograf_aktion(gid, aktion):
        grafik, benutzt = O.grafiken()[0].get(gid), O.in_layouts(controller.config)
        if grafik is None or gid not in benutzt:
            return jsonify({"error": f"Grafik '{gid}' steht in keinem Layout"}), 404
        eingabe = request.get_json(silent=True)
        if eingabe is not None and not isinstance(eingabe, dict):
            return jsonify({"error": "Inhalt: muss ein Objekt sein"}), 400
        try:
            aufrufe = steuerung.tue(grafik, benutzt[gid], aktion, eingabe)
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        zustand.speichere(PFAD, steuerung.fuer_datei(benutzt))
        neu = stand(grafik, benutzt)
        controller.bus.senden("befehl", {"typ": "ograf", "id": gid, "nr": neu["nr"], "aufrufe": aufrufe})
        return antworte(neu)

    @bp.route("/grafiken/<ordner>/<path:pfad>")
    def grafiken_datei(ordner, pfad):
        if not O.ORDNER.match(ordner):
            return jsonify({"error": "Datei nicht gefunden"}), 404
        antwort = send_from_directory(os.path.join(O.GRAFIKEN_DIR, ordner), pfad)
        # Windows kennt .mjs oft nicht, und ein Modul mit falschem Typ laedt
        # der Browser nicht.
        if pfad.endswith((".js", ".mjs")):
            antwort.headers["Content-Type"] = "text/javascript; charset=utf-8"
        # Die Grafik laeuft in einem Rahmen ohne eigene Herkunft (static/ograf.html);
        # ohne diese Freigabe duerfte er weder Modul noch Schrift laden.
        antwort.headers["Access-Control-Allow-Origin"] = "*"
        antwort.headers["Cache-Control"] = "no-store"
        return antwort

    return bp
