#!/usr/bin/env python3
"""HTTP-Schnittstelle der Werbeplaetze (SSP-Anbindungen, Ausspielnachweis).

`/api/werbung`                  GET/PUT  Anbindungen je Displaygruppe, Ersatz, Aufbewahrung
`/api/werbung/waehle/<gruppe>`  GET      `?verfuegbar=a,b` — welche Anbindung/Ersatz jetzt spielt
`/api/werbung/nachweis`         POST     `{id, gruppe, anzeige, ssp, art, zeit[, kampagne]}`
`/api/werbung/zaehlung`         GET      ausgeliefert / wiedergegeben / fehler getrennt (`?gruppe=&ssp=&von=&bis=`)
`/api/werbung/protokoll`        GET      Aenderungsprotokoll
`/api/werbung/aufraeumen`        POST     Fristen jetzt anwenden

Die Logik steht in `werbung.py`. Jede Aenderung der Einstellung kommt ins
Aenderungsprotokoll. Ein Nachweis mit bekannter Kennung (Nachlieferung nach
Offline-Phase) antwortet `{"neu": false}` und zaehlt nicht doppelt.
"""
import os
from datetime import datetime

from flask import Blueprint, jsonify, request

import werbung as W
import zustand

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PFAD = os.path.join(BASE_DIR, "werbung.json")
DB_PFAD = os.path.join(BASE_DIR, "werbung.sqlite")


def erzeuge_blueprint(controller):
    bp = Blueprint("werbung", __name__)
    einst = zustand.lade(PFAD, W.VORGABE)
    try:
        einst = W.pruefe_einstellung(einst)
    except ValueError:
        einst = W.pruefe_einstellung(W.VORGABE)
    nw = W.Nachweise(DB_PFAD)
    zelle = {"einst": einst, "letzter_lauf": None}

    def jetzt():
        return datetime.now().replace(microsecond=0).isoformat()

    def tagesaufraeumen():
        heute = jetzt()[:10]
        if zelle["letzter_lauf"] != heute:
            zelle["letzter_lauf"] = heute
            nw.aufraeumen(jetzt(), zelle["einst"]["aufbewahrung"])

    @bp.route("/api/werbung")
    def api_werbung():
        return jsonify(zelle["einst"])

    @bp.route("/api/werbung", methods=["PUT"])
    def api_werbung_setzen():
        try:
            neu = W.pruefe_einstellung(request.get_json(silent=True))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        if neu != zelle["einst"]:
            nw.protokolliere(request.remote_addr or "?", "Einstellung geändert", jetzt())
        zelle["einst"] = neu
        zustand.speichere(PFAD, neu)
        return jsonify(neu)

    @bp.route("/api/werbung/waehle/<gruppe>")
    def api_werbung_waehle(gruppe):
        verfuegbar = {s for s in (request.args.get("verfuegbar") or "").split(",") if s}
        wahl = W.waehle(zelle["einst"], gruppe, verfuegbar)
        if wahl is None:
            return jsonify({"error": "Gruppe unbekannt oder weder Anbindung noch Ersatz"}), 404
        return jsonify(wahl)

    @bp.route("/api/werbung/nachweis", methods=["POST"])
    def api_werbung_nachweis():
        try:
            neu = nw.melde(request.get_json(silent=True))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        tagesaufraeumen()
        return jsonify({"neu": neu})

    @bp.route("/api/werbung/zaehlung")
    def api_werbung_zaehlung():
        a = request.args
        return jsonify(nw.zaehlung(a.get("gruppe"), a.get("ssp"), a.get("von"), a.get("bis")))

    @bp.route("/api/werbung/protokoll")
    def api_werbung_protokoll():
        return jsonify(nw.protokoll())

    @bp.route("/api/werbung/aufraeumen", methods=["POST"])
    def api_werbung_aufraeumen():
        return jsonify(nw.aufraeumen(jetzt(), zelle["einst"]["aufbewahrung"]))

    return bp
