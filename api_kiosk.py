#!/usr/bin/env python3
"""HTTP-Schnittstelle des Touch-Kiosks (Wechsel aus dem Programm, Zuruecksetzen).

`/api/kiosk`               GET   Zustand (Programm oder Kiosk; setzt nach Inaktivitaet zurueck)
`/api/kiosk/einstellung`   GET/PUT  Inaktivitaetszeit und Touchziel je Beitrag
`/api/kiosk/beruehrt`      POST  `{beitrag}` — Besucher beruehrt einen Beitrag
`/api/kiosk/eingabe`       POST  `{[schluessel, wert]}` — Beruehrung/Eingabe (haelt die Sitzung wach)
`/api/kiosk/navigiere`     POST  `{seite}` oder `{zurueck: true}`
`/api/kiosk/ende`          POST  Sitzung sofort beenden

Die Logik steht in `kiosk.py`. Die Sitzung liegt nur im Speicher; auf der
Platte steht allein die Einstellung (`kiosk.json`). Beim Zuruecksetzen schickt
der Kern einen `zeige_layout`-Befehl mit `layout_id: null` — das Programm
laeuft wieder.
"""
import os
import time

from flask import Blueprint, jsonify, request

import kiosk as K
import zustand

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PFAD = os.path.join(BASE_DIR, "kiosk.json")


def erzeuge_blueprint(controller):
    bp = Blueprint("kiosk", __name__)
    einst = zustand.lade(PFAD, {"inaktiv_s": K.INAKTIV_VORGABE_S, "ziele": {}})
    try:
        einst = K.pruefe_einstellung(einst)
    except ValueError:
        einst = {"inaktiv_s": K.INAKTIV_VORGABE_S, "ziele": {}}
    kiosk = K.Kiosk(einst)

    def bus():
        return getattr(controller, "bus", None)

    def zuruecksetzen_melden(zurueck):
        if zurueck and bus():
            bus().senden("befehl", {"typ": "zeige_layout", "layout_id": None, "dauer_s": None})

    @bp.route("/api/kiosk")
    def api_kiosk():
        zuruecksetzen_melden(kiosk.tick(time.time()))
        return jsonify(kiosk.zustand())

    @bp.route("/api/kiosk/einstellung")
    def api_kiosk_einstellung():
        return jsonify(kiosk.einstellung)

    @bp.route("/api/kiosk/einstellung", methods=["PUT"])
    def api_kiosk_einstellung_setzen():
        try:
            neu = K.pruefe_einstellung(request.get_json(silent=True))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        kiosk.einstellung = neu
        zustand.speichere(PFAD, neu)
        return jsonify(neu)

    @bp.route("/api/kiosk/beruehrt", methods=["POST"])
    def api_kiosk_beruehrt():
        d = request.get_json(silent=True) or {}
        ziel = kiosk.beruehrt(d.get("beitrag"), time.time())
        if ziel is None:
            return jsonify({"error": "Für diesen Beitrag ist kein Touchziel eingestellt"}), 404
        if bus():
            bus().senden("befehl", {"typ": "kiosk", "ziel": ziel, "beitrag": d.get("beitrag")})
        return jsonify(kiosk.zustand())

    @bp.route("/api/kiosk/eingabe", methods=["POST"])
    def api_kiosk_eingabe():
        d = request.get_json(silent=True) or {}
        try:
            ok = kiosk.eingabe(time.time(), d.get("schluessel"), d.get("wert"))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        if not ok:
            return jsonify({"error": "keine Kiosk-Sitzung"}), 409
        return jsonify(kiosk.zustand())

    @bp.route("/api/kiosk/navigiere", methods=["POST"])
    def api_kiosk_navigiere():
        d = request.get_json(silent=True) or {}
        try:
            ok = kiosk.zurueck(time.time()) if d.get("zurueck") else kiosk.navigiere(
                d.get("seite"), time.time())
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        if not ok:
            return jsonify({"error": "keine Kiosk-Sitzung oder kein Schritt zurück"}), 409
        return jsonify(kiosk.zustand())

    @bp.route("/api/kiosk/ende", methods=["POST"])
    def api_kiosk_ende():
        zuruecksetzen_melden(kiosk.beenden())
        return jsonify(kiosk.zustand())

    return bp
