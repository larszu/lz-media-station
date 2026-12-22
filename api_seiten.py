#!/usr/bin/env python3
"""HTTP-Schnittstelle fuer Webseiten, Dokumente und Bildpruefung.

`/api/seiten`                       GET/PUT  Webseiten je Name: url, zoom, aktualisieren_s, vorladen, verbindung
`/api/seiten/dokument`              GET      hochgeladene Dokumente mit Seitenzahl
`/api/seiten/dokument`              POST     Datei hochladen (PDF, DOCX, PPTX, ODP)
`/api/seiten/dokument/<name>`       DELETE   Dokument samt Seitenbildern entfernen, auch aus allen Layouts
`/api/seiten/dokument/<name>/bilder`  POST   jede Seite als Bild in die Bibliothek (`dokumente.py`); ein neuer Lauf ersetzt die Seiten in allen Layouts
`/api/seiten/dokument/<name>/einfuegen`  POST  `{layout, region, standard_dauer_s?}` — die Seiten ans Ende der Playlist
`/api/seiten/dokument/<name>/plan`  GET/PUT  Dauer je Seite (`{standard_dauer_s, dauern: {"2": 30}}`)
`/api/seiten/bildpruefung`          POST     `{bild, ziel_breite, ziel_hoehe[, zuschnitt]}` — vor der Veroeffentlichung

Die Logik steht in `seiten.py`. Stockmaterial und Canva sind Quellen, die ein
Konto brauchen: Bilder von dort laufen ueber den normalen Upload in die
Bibliothek und werden dann hier geprueft.
"""
import os
import tempfile
import threading

from flask import Blueprint, jsonify, request
from werkzeug.utils import secure_filename

import dokumente as D
import layouts as L
import lizenz
import seiten as S
import zustand

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PFAD = os.path.join(BASE_DIR, "seiten.json")
DOK_DIR = os.path.join(BASE_DIR, "dokumente")
MAX_DOK_B = 50 * 1024 * 1024


def erzeuge_blueprint(controller):
    bp = Blueprint("seiten", __name__)
    daten = zustand.lade(PFAD, {"seiten": {}, "plaene": {}, "bilder": {}})
    umsetzung = threading.Lock()   # eine zur Zeit: der Pi spielt nebenbei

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
            for f in sorted(f for f in os.listdir(DOK_DIR) if not f.startswith(".")):
                mehr = {"bilder": daten["bilder"].get(f, []),
                        "standard_dauer_s": daten["plaene"].get(f, {}).get("standard_dauer_s", 15)}
                try:
                    liste.append({"name": f, "seiten": D.seitenzahl(os.path.join(DOK_DIR, f)), **mehr})
                except ValueError as e:
                    liste.append({"name": f, "seiten": None, "fehler": str(e), **mehr})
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
        # Erst pruefen, dann ersetzen: eine kaputte Datei darf die gute gleichen
        # Namens nicht mitnehmen. Die Seitenbilder haengen an ihr.
        fd, neu = tempfile.mkstemp(prefix=".neu-", suffix=os.path.splitext(name)[1], dir=DOK_DIR)
        os.close(fd)
        try:
            f.save(neu)
            if os.path.getsize(neu) > MAX_DOK_B:
                return jsonify({"error": "Datei groesser als 50 MB"}), 413
            n = D.seitenzahl(neu)
            os.replace(neu, os.path.join(DOK_DIR, name))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        finally:
            if os.path.exists(neu):
                os.remove(neu)
        return jsonify({"name": name, "seiten": n})

    @bp.route("/api/seiten/dokument/<name>/plan")
    def api_seiten_plan(name):
        p = os.path.join(DOK_DIR, os.path.basename(name))
        if not os.path.isfile(p):
            return jsonify({"error": "Dokument unbekannt"}), 404
        cfg = daten["plaene"].get(name, {"standard_dauer_s": 15, "dauern": {}})
        try:
            return jsonify({**cfg, "plan": S.plan(D.seitenzahl(p), cfg["standard_dauer_s"], cfg["dauern"])})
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
            plan = S.plan(D.seitenzahl(p), cfg["standard_dauer_s"], cfg["dauern"])
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        daten["plaene"][name] = cfg
        zustand.speichere(PFAD, daten)
        return jsonify({**cfg, "plan": plan})

    def bild_ordner():
        import web_ui
        return web_ui.MEDIA_DIRS["images"]

    def aendere_layouts(aenderung):
        """Wie `api_layouts.schreibe`: aendern, spiegeln, Pro pruefen, speichern, melden."""
        with controller.lock:
            vorher = lizenz.schnappschuss(controller)
            aenderung(controller.config.setdefault("layouts", {}))
            for zone in L.ZONEN:
                L.spiegle_zone(controller.config, zone)
            lizenz.geschuetzt(controller, vorher)
            controller.save_config()
        controller.melde_config()

    def tausche(alt, neu):
        """Die Seiten `alt` ueberall durch `neu` ersetzen, dann die alten Bilder loeschen."""
        def aendern(layouts):
            for layout in layouts.values():
                for region in layout.get("regionen", []):
                    region["playlist"] = D.ersetze_seiten(region.get("playlist") or [], alt, neu)
        if alt and alt != neu:
            aendere_layouts(aendern)
            for name in set(alt) - set(neu):
                try:
                    os.remove(os.path.join(bild_ordner(), os.path.basename(name)))
                except OSError:
                    pass

    @bp.route("/api/seiten/dokument/<name>/bilder", methods=["POST"])
    def api_seiten_bilder(name):
        p = os.path.join(DOK_DIR, os.path.basename(name))
        if not os.path.isfile(p):
            return jsonify({"error": "Dokument unbekannt"}), 404
        if not umsetzung.acquire(blocking=False):
            return jsonify({"error": "Es wird gerade ein anderes Dokument umgesetzt"}), 409
        try:
            neu = D.setze_um(p, bild_ordner())
            tausche(daten["bilder"].get(name, []), neu)
            daten["bilder"][name] = neu
            zustand.speichere(PFAD, daten)
        except D.Fehlt as e:
            return jsonify({"error": str(e)}), 501
        except (RuntimeError, OSError) as e:
            return jsonify({"error": str(e)}), 422
        finally:
            umsetzung.release()
        return jsonify({"name": name, "bilder": neu})

    @bp.route("/api/seiten/dokument/<name>/einfuegen", methods=["POST"])
    def api_seiten_einfuegen(name):
        bilder = daten["bilder"].get(name)
        if not bilder:
            return jsonify({"error": "Zu diesem Dokument gibt es noch keine Seitenbilder"}), 409
        roh = request.get_json(silent=True) or {}
        with controller.lock:   # die Region darf sich bis zum Schreiben nicht aendern
            layout = controller.config.get("layouts", {}).get(roh.get("layout"))
            region = next((r for r in (layout or {}).get("regionen", [])
                           if r.get("id") == roh.get("region") and r.get("typ") == "medien"), None)
            if region is None:
                return jsonify({"error": "layout/region: gibt es nicht"}), 404
            cfg = daten["plaene"].get(name, {"standard_dauer_s": 15, "dauern": {}})
            cfg = {**cfg, "standard_dauer_s": roh.get("standard_dauer_s", cfg["standard_dauer_s"])}
            try:
                plan = S.plan(len(bilder), cfg["standard_dauer_s"], cfg["dauern"])
            except ValueError as e:
                return jsonify({"error": str(e)}), 400

            def aendern(_layouts):
                # Schon enthaltene Seiten zuerst heraus: zweimal druecken verdoppelt nichts.
                rest = [i for i in region.get("playlist") or [] if i.get("name") not in bilder]
                region["playlist"] = rest + [
                    L.pruefe_item({"typ": "image", "name": b, "dauer_s": s["dauer_s"]})
                    for b, s in zip(bilder, plan)]
            aendere_layouts(aendern)
        daten["plaene"][name] = cfg
        zustand.speichere(PFAD, daten)
        return jsonify({"ok": True, "eintraege": len(region["playlist"])})

    @bp.route("/api/seiten/dokument/<name>", methods=["DELETE"])
    def api_seiten_loeschen(name):
        p = os.path.join(DOK_DIR, os.path.basename(name))
        if not os.path.isfile(p):
            return jsonify({"error": "Dokument unbekannt"}), 404
        tausche(daten["bilder"].pop(name, []), [])
        daten["plaene"].pop(name, None)
        zustand.speichere(PFAD, daten)
        os.remove(p)
        return jsonify({"ok": True})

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
