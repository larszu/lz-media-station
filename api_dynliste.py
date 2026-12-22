#!/usr/bin/env python3
"""HTTP-Schnittstelle der dynamischen Playlists.

`/api/dynliste`                      GET/PUT  die Listen `{id: {name, bausteine, ersatz, anzeigen}}`
`/api/dynliste/medien`               GET/PUT  Zusatzdaten je Medium: tags, von, bis, zuschnitt, rotation, vorladen
`/api/dynliste/<lid>/vorschau`       GET      `?anzeige=` — die aufgeloeste Reihenfolge vorab, je Display

Die Logik steht in `dynliste.py`. Die Medien selbst kommen aus den
Medienordnern der Station; was die Zusatzdaten betrifft, gilt: ein Medium ohne
Eintrag hat keine Tags und ist immer gueltig. PUT lehnt ab und nennt das Feld
(auch zyklische Verweise).
"""
import os
from datetime import date

from flask import Blueprint, jsonify, request

import dynliste as D
import zustand
from umwandlung import ersetze_name

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PFAD = os.path.join(BASE_DIR, "dynliste.json")
META_FELDER = ("tags", "von", "bis", "zuschnitt", "rotation", "vorladen", "dauer_s")


def _pruefe_meta(roh):
    if not isinstance(roh, dict):
        raise ValueError("medien: Objekt erwartet")
    sauber = {}
    for name, m in roh.items():
        if not isinstance(m, dict):
            raise ValueError(f"{name}: Objekt erwartet")
        e = {k: m[k] for k in META_FELDER if m.get(k) is not None}
        tags = e.get("tags", [])
        if not isinstance(tags, list) or not all(isinstance(t, str) and D.TAG.match(t) for t in tags):
            raise ValueError(f"{name}.tags: Liste von Tags (Buchstaben, Ziffern, _ und -)")
        for f in ("von", "bis"):
            if f in e and (not isinstance(e[f], str) or len(e[f]) != 10):
                raise ValueError(f"{name}.{f}: Datum YYYY-MM-DD")
        if e.get("rotation") not in (None, *D.ROTATIONEN):
            raise ValueError(f"{name}.rotation: 0, 90, 180 oder 270")
        z = e.get("zuschnitt")
        if z is not None:
            if not isinstance(z, dict) or not all(
                    isinstance(z.get(k), (int, float)) and not isinstance(z.get(k), bool)
                    and 0 <= z[k] <= 100 for k in ("x", "y", "w", "h")) or z["w"] <= 0 or z["h"] <= 0:
                raise ValueError(f"{name}.zuschnitt: x, y, w, h in Prozent (0..100)")
        sauber[name] = e
    return sauber


def erzeuge_blueprint(controller):
    bp = Blueprint("dynliste", __name__)
    daten = zustand.lade(PFAD, {"listen": {}, "medien": {}})
    aufloeser = D.Aufloeser()

    def umbenannt(alt, neu):
        """Ein Medium heisst jetzt anders (Umwandlung `film.mov` -> `film.mp4`)."""
        if ersetze_name(daten, alt, neu):
            zustand.speichere(PFAD, daten)

    getattr(controller, "medien_umbenannt", []).append(umbenannt)

    def alle_medien():
        import web_ui
        medien = []
        for art, typ in (("videos", "video"), ("images", "image")):
            d = web_ui.MEDIA_DIRS.get(art)
            if d and os.path.isdir(d):
                exts = web_ui.ALLOWED_EXT[art]
                for f in sorted(os.listdir(d)):
                    if os.path.splitext(f)[1].lower() in exts:
                        medien.append({"name": f, "typ": typ, **daten["medien"].get(f, {})})
        for name, m in daten["medien"].items():
            if m.get("typ") == "web":
                medien.append({"name": name, **m})
        return medien

    @bp.route("/api/dynliste")
    def api_dynliste():
        return jsonify(daten["listen"])

    @bp.route("/api/dynliste", methods=["PUT"])
    def api_dynliste_setzen():
        try:
            daten["listen"] = D.pruefe_listen(request.get_json(silent=True))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        zustand.speichere(PFAD, daten)
        return jsonify(daten["listen"])

    @bp.route("/api/dynliste/medien")
    def api_dynliste_medien():
        return jsonify(daten["medien"])

    @bp.route("/api/dynliste/medien", methods=["PUT"])
    def api_dynliste_medien_setzen():
        try:
            daten["medien"] = _pruefe_meta(request.get_json(silent=True))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        zustand.speichere(PFAD, daten)
        return jsonify(daten["medien"])

    @bp.route("/api/dynliste/<lid>/vorschau")
    def api_dynliste_vorschau(lid):
        if lid not in daten["listen"]:
            return jsonify({"error": "Liste unbekannt"}), 404
        eintraege, veraltet = aufloeser.hole(
            lambda: daten["listen"], lid, alle_medien,
            date.today().isoformat(), request.args.get("anzeige") or None)
        return jsonify({"liste": lid, "anzeige": request.args.get("anzeige"),
                        "eintraege": eintraege, "veraltet": veraltet})

    return bp
