#!/usr/bin/env python3
"""Betrieb: eigene Fehlerseite und die Auskunft fuer den Kiosk-Waechter.

`/api/betrieb/kiosk`   GET   lebt der Browser auf diesem Geraet noch? (`waechter.sh`)

FEHLERSEITE. Ein unerwarteter Fehler in einer Anfrage ergab Flasks englische
Standardseite „Internal Server Error". Schnittstellen antworten jetzt mit JSON
wie bei jedem anderen Fehler; Seiten sagen, was los ist, und versuchen es von
selbst noch einmal — vor dem Schirm im Foyer steht niemand, der neu laedt.
Die Ursache steht im Log, nicht in der Antwort.
"""
from flask import Blueprint, jsonify, render_template, request
from werkzeug.exceptions import InternalServerError

import betrieb as B
import zugang

FEHLERTEXT = "Unerwarteter Fehler in der Station — Einzelheiten stehen im Log"


def _wache(controller):
    w = getattr(controller, "kioskwache", None)
    if w is None:
        w = controller.kioskwache = B.Kioskwache()
    return w


def erzeuge_blueprint(controller):
    bp = Blueprint("betrieb", __name__)
    wache = _wache(controller)

    @bp.route("/api/betrieb/kiosk")
    def api_betrieb_kiosk():
        return jsonify(wache.zustand())

    return bp


def init(app, controller):
    wache = _wache(controller)

    @app.before_request
    def browser_gesehen():
        if (zugang.ist_lokal(request.remote_addr or "")
                and B.ist_browser(request.headers.get("User-Agent"))):
            wache.gesehen(request.path, request.query_string.decode("latin-1"),
                          request.headers.get("Referer", ""))

    @app.errorhandler(InternalServerError)
    def unerwarteter_fehler(_fehler):
        if request.path.startswith(("/api/", "/media/", "/widgets/", "/grafiken/")):
            return jsonify({"error": FEHLERTEXT}), 500
        return render_template("fehler.html", anzeige=request.path == "/display"), 500
