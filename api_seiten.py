#!/usr/bin/env python3
"""HTTP-Schnittstelle fuer Webseiten, Dokumente und Bildpruefung.

`/api/seiten`                       GET/PUT  Webseiten je Name: url, zoom, aktualisieren_s, vorladen, verbindung
`/api/seiten/dokument`              GET      hochgeladene Dokumente mit Seitenzahl
`/api/seiten/dokument`              POST     Datei hochladen (PDF, DOCX, PPTX)
`/api/seiten/dokument/<name>/plan`  GET/PUT  Dauer je Seite (`{standard_dauer_s, dauern: {"2": 30}}`)
`/api/seiten/bildpruefung`          POST     `{bild, ziel_breite, ziel_hoehe[, zuschnitt]}` — vor der Veroeffentlichung

Die Logik steht in `seiten.py`. Stockmaterial und Canva sind Quellen, die ein
Konto brauchen: Bilder von dort laufen ueber den normalen Upload in die
Bibliothek und werden dann hier geprueft.
"""
import os

from flask import Blueprint, jsonify, request
from werkzeug.utils import secure_filename

import seiten as S
import zustand

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PFAD = os.path.join(BASE_DIR, "seiten.json")
DOK_DIR = os.path.join(BASE_DIR, "dokumente")
MAX_DOK_B = 50 * 1024 * 1024


def erzeuge_blueprint(controller):
    bp = Blueprint("seiten", __name__)
    daten = zustand.lade(PFAD, {"seiten": {}, "plaene": {}})

    def bild_pfad(name):
        import web_ui
        d = web_ui.MEDIA_DIRS.get("images")
        p = os.path.join(d, os.path.basename(name or "")) if d else None
        return p if p and os.path.isfile(p) else None

    @bp.route("/api/seiten")
    def api_seiten():
        return jsonify(daten["seiten"])

    @bp.route("/api/seiten", methods=["PUT"])
    def api_seiten_setzen():
        roh = request.get_json(silent=True)
        if not isinstance(roh, dict) or len(roh) > 100:
            return jsonify({"error": "Objekt mit hoechstens 100 Seiten erwartet"}), 400
        neu = {}
        for name, s in roh.items():
            if not isinstance(name, str) or not name or len(name) > 80:
                return jsonify({"error": "Name: 1 bis 80 Zeichen"}), 400
            try:
                neu[name] = S.pruefe_seite(s)
            except ValueError as e:
                return jsonify({"error": f"{name}.{e}"}), 400
        daten["seiten"] = neu
        zustand.speichere(PFAD, daten)
        return jsonify(neu)

    @bp.route("/api/seiten/dokument")
    def api_seiten_dokumente():
        liste = []
        if os.path.isdir(DOK_DIR):
            for f in sorted(os.listdir(DOK_DIR)):
                try:
                    liste.append({"name": f, "seiten": S.seitenzahl(os.path.join(DOK_DIR, f))})
                except ValueError as e:
                    liste.append({"name": f, "seiten": None, "fehler": str(e)})
        return jsonify(liste)

    @bp.route("/api/seiten/dokument", methods=["POST"])
    def api_seiten_hochladen():
        f = request.files.get("file")
        if f is None or not f.filename:
            return jsonify({"error": "Keine Datei"}), 400
        name = secure_filename(f.filename)
        if not name.lower().endswith(S.DOK_ENDUNGEN):
            return jsonify({"error": f"Dateityp: {', '.join(S.DOK_ENDUNGEN)}"}), 400
        os.makedirs(DOK_DIR, exist_ok=True)
        ziel = os.path.join(DOK_DIR, name)
        f.save(ziel)
        if os.path.getsize(ziel) > MAX_DOK_B:
            os.remove(ziel)
            return jsonify({"error": "Datei groesser als 50 MB"}), 413
        try:
            n = S.seitenzahl(ziel)
        except ValueError as e:
            os.remove(ziel)
            return jsonify({"error": str(e)}), 400
        return jsonify({"name": name, "seiten": n})

    @bp.route("/api/seiten/dokument/<name>/plan")
    def api_seiten_plan(name):
        p = os.path.join(DOK_DIR, os.path.basename(name))
        if not os.path.isfile(p):
            return jsonify({"error": "Dokument unbekannt"}), 404
        cfg = daten["plaene"].get(name, {"standard_dauer_s": 15, "dauern": {}})
        try:
            return jsonify({**cfg, "plan": S.plan(S.seitenzahl(p), cfg["standard_dauer_s"], cfg["dauern"])})
        except ValueError as e:
            return jsonify({"error": str(e)}), 400

    @bp.route("/api/seiten/dokument/<name>/plan", methods=["PUT"])
    def api_seiten_plan_setzen(name):
        p = os.path.join(DOK_DIR, os.path.basename(name))
        if not os.path.isfile(p):
            return jsonify({"error": "Dokument unbekannt"}), 404
        roh = request.get_json(silent=True) or {}
        cfg = {"standard_dauer_s": roh.get("standard_dauer_s", 15), "dauern": roh.get("dauern") or {}}
        try:
            plan = S.plan(S.seitenzahl(p), cfg["standard_dauer_s"], cfg["dauern"])
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        daten["plaene"][name] = cfg
        zustand.speichere(PFAD, daten)
        return jsonify({**cfg, "plan": plan})

    @bp.route("/api/seiten/bildpruefung", methods=["POST"])
    def api_seiten_bildpruefung():
        d = request.get_json(silent=True) or {}
        p = bild_pfad(d.get("bild"))
        if p is None:
            return jsonify({"error": "bild: nicht in der Bibliothek"}), 404
        try:
            with open(p, "rb") as f:
                b, h = S.bildgroesse(f.read(2_000_000))
            return jsonify(S.pruefe_anzeige(b, h, d.get("ziel_breite"), d.get("ziel_hoehe"),
                                            d.get("zuschnitt")))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400

    return bp
