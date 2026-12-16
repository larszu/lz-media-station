#!/usr/bin/env python3
"""HTTP-Schnittstelle der Datenquellen (Dashboards, gebrandete Anzeigen).

`/api/daten`                  GET/PUT  Verbindungen (vom Betreiber freigegeben) und Quellen
`/api/daten/status`           GET      Datenstand und Fehler je Quelle (fuers CMS)
`/api/daten/<qid>`            GET      was ein Display bekommt: Daten, veraltet oder Ersatz
`/api/daten/<qid>/aktualisieren`  POST  sofort neu holen

Die Logik steht in `datenquellen.py`. Das Token einer Verbindung liegt in
einer Umgebungsvariablen und verlaesst die Station nie: weder `GET /api/daten`
noch die Display-Sicht enthalten es. Beim Aufruf von `/api/daten/<qid>` holt
der Kern bei Bedarf nach (Intervall), nie mehr als eine Quelle je Aufruf.
"""
import os
import time

from flask import Blueprint, jsonify, request

import datenquellen as D
import zustand

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PFAD = os.path.join(BASE_DIR, "datenquellen.json")


def erzeuge_blueprint(controller):
    bp = Blueprint("datenquellen", __name__)
    try:
        modell = D.pruefe_modell(zustand.lade(PFAD, {"verbindungen": {}, "quellen": {}}))
    except ValueError:
        modell = {"verbindungen": {}, "quellen": {}}
    quellen = D.Quellen(modell, abruf=lambda url, token: D.abruf_standard(url, token))

    @bp.route("/api/daten")
    def api_daten():
        return jsonify(quellen.modell)

    @bp.route("/api/daten", methods=["PUT"])
    def api_daten_setzen():
        try:
            neu = D.pruefe_modell(request.get_json(silent=True))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        quellen.modell = neu
        zustand.speichere(PFAD, neu)
        return jsonify(neu)

    @bp.route("/api/daten/status")
    def api_daten_status():
        return jsonify(quellen.status())

    @bp.route("/api/daten/<qid>")
    def api_daten_quelle(qid):
        if qid not in quellen.modell["quellen"]:
            return jsonify({"error": "Quelle unbekannt"}), 404
        if quellen.faellig(qid, time.time()):
            quellen.aktualisieren(qid, time.time())
        return jsonify(quellen.ausgabe(qid))

    @bp.route("/api/daten/<qid>/aktualisieren", methods=["POST"])
    def api_daten_aktualisieren(qid):
        if qid not in quellen.modell["quellen"]:
            return jsonify({"error": "Quelle unbekannt"}), 404
        s = quellen.aktualisieren(qid, time.time())
        return jsonify({"stand": s["stand"], "fehler": s["fehler"], "entzogen": s["entzogen"]})

    return bp
