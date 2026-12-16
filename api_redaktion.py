#!/usr/bin/env python3
"""HTTP-Schnittstelle der Redaktionsbereiche (Rollen, Freigabe).

`/api/redaktion`                          GET/PUT  Bereiche und Gruppen-Rechte
`/api/redaktion/vorlagen`                 GET      alle Vorlagen mit Versionen
`/api/redaktion/vorlagen/<vorlage>`       POST     `{bereich, inhalt}` — neuer Entwurf
`/api/redaktion/vorlagen/<vorlage>/freigabe`  POST `{nr}` — Entwurf freigeben
`/api/redaktion/vorlagen/<vorlage>/verteilen` GET  die freigegebene Fassung fuer Displays

Wer fragt, steht im Kopf `X-Remote-User` und `X-Remote-Groups` (Komma-Liste);
die setzt der vorgeschaltete SAML-/Reverse-Proxy-Dienst. Nur wenn in
`redaktion.json` `vertraue_proxy` gesetzt ist, werden die Koepfe gelesen —
sonst ist jeder Aufruf von aussen ohne Rechte. Aufrufe vom Geraet selbst
(127.0.0.1) gelten als Betreiber und duerfen alles; so bleibt ein falsch
eingestelltes Rechtemodell reparierbar.
"""
import os

from flask import Blueprint, jsonify, request

import redaktion as R
import zustand

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PFAD = os.path.join(BASE_DIR, "redaktion.json")


def erzeuge_blueprint(controller):
    bp = Blueprint("redaktion", __name__)
    daten = zustand.lade(PFAD, {"modell": {"bereiche": {}, "gruppen": {}},
                                "vertraue_proxy": False, "vorlagen": {}})
    vorlagen = R.Vorlagen(daten["vorlagen"])

    def speichern():
        zustand.speichere(PFAD, daten)

    def wer():
        """(person, gruppen, betreiber)"""
        if (request.remote_addr or "") in ("127.0.0.1", "::1"):
            return "betreiber", [], True
        if not daten["vertraue_proxy"]:
            return None, [], False
        person = request.headers.get("X-Remote-User") or None
        gruppen = [g.strip() for g in (request.headers.get("X-Remote-Groups") or "").split(",") if g.strip()]
        return person, gruppen, False

    def verboten(text):
        return jsonify({"error": text}), 403

    @bp.route("/api/redaktion")
    def api_redaktion():
        return jsonify({**daten["modell"], "vertraue_proxy": daten["vertraue_proxy"]})

    @bp.route("/api/redaktion", methods=["PUT"])
    def api_redaktion_setzen():
        if not wer()[2]:
            return verboten("nur der Betreiber ändert Bereiche und Gruppen")
        roh = request.get_json(silent=True) or {}
        try:
            daten["modell"] = R.pruefe_modell(roh)
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        if "vertraue_proxy" in roh:
            daten["vertraue_proxy"] = bool(roh["vertraue_proxy"])
        speichern()
        return jsonify({**daten["modell"], "vertraue_proxy": daten["vertraue_proxy"]})

    @bp.route("/api/redaktion/vorlagen")
    def api_redaktion_vorlagen():
        return jsonify(vorlagen.daten)

    @bp.route("/api/redaktion/vorlagen/<vorlage>", methods=["POST"])
    def api_redaktion_entwurf(vorlage):
        person, gruppen, betreiber = wer()
        d = request.get_json(silent=True) or {}
        bereich = d.get("bereich")
        if bereich not in daten["modell"]["bereiche"]:
            return jsonify({"error": "bereich: unbekannt"}), 400
        if not (betreiber or (person and R.darf(daten["modell"], gruppen, bereich, "entwurf"))):
            return verboten("kein Entwurfsrecht in diesem Bereich")
        try:
            nr = vorlagen.entwurf(vorlage, bereich, d.get("inhalt"), person)
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        speichern()
        return jsonify({"vorlage": vorlage, "nr": nr, "status": "entwurf"})

    @bp.route("/api/redaktion/vorlagen/<vorlage>/freigabe", methods=["POST"])
    def api_redaktion_freigabe(vorlage):
        person, gruppen, betreiber = wer()
        bereich = vorlagen.bereich_von(vorlage)
        if bereich is None:
            return jsonify({"error": "Vorlage unbekannt"}), 404
        if not (betreiber or (person and R.darf(daten["modell"], gruppen, bereich, "freigabe"))):
            return verboten("kein Freigaberecht in diesem Bereich")
        try:
            vorlagen.freigeben(vorlage, (request.get_json(silent=True) or {}).get("nr"),
                               person or "betreiber")
        except KeyError:
            return jsonify({"error": "Version unbekannt"}), 404
        except PermissionError as e:
            return verboten(str(e))
        speichern()
        return jsonify(vorlagen.verteilbar(vorlage))

    @bp.route("/api/redaktion/vorlagen/<vorlage>/verteilen")
    def api_redaktion_verteilen(vorlage):
        person, gruppen, betreiber = wer()
        bereich = vorlagen.bereich_von(vorlage)
        if bereich is None:
            return jsonify({"error": "Vorlage unbekannt"}), 404
        if not (betreiber or (person and R.darf(daten["modell"], gruppen, bereich, "ausspielung"))):
            return verboten("kein Ausspielungsrecht in diesem Bereich")
        fassung = vorlagen.verteilbar(vorlage)
        if fassung is None:
            return jsonify({"error": "noch keine freigegebene Version"}), 404
        return jsonify(fassung)

    return bp
