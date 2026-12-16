#!/usr/bin/env python3
"""HTTP-Schnittstelle des Raumschilds (Raumname, frei/belegt, Check-in).

`/api/raumschild`              GET   Zustand jetzt (Farbe, Text, aktueller/naechster Termin)
`/api/raumschild/einstellung`  GET/PUT  Raumname, Kalender-Link, Check-in-Frist
`/api/raumschild/checkin`      POST  den laufenden Termin einchecken
`/api/raumschild/buchen`       POST  `{minuten}` — spontan buchen, wenn frei
`/api/raumschild/anzeige`      GET   die Seite fuers Tablet (Rand in Statusfarbe)

Die Entscheidung steht in `raumschild.py`; Termine kommen ueber den
ICS-Leser der Widgets (`widgets.ics_laden`, mit Cache und Adresspruefung).
Faellt der Kalender aus, gilt der letzte bekannte Stand weiter.
"""
import os
from datetime import datetime

from flask import Blueprint, Response, jsonify, request

import raumschild as R
import widgets
import zustand

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PFAD = os.path.join(BASE_DIR, "raumschild.json")

SEITE = """<!doctype html><html lang="de"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Raumschild</title>
<style>html,body{margin:0;height:100%;background:#111;color:#fff;font-family:system-ui,sans-serif}
body{box-sizing:border-box;border:2.2vmin solid #888;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2vh;text-align:center;padding:3vw}
body.gruen{border-color:#2fb344}body.orange{border-color:#f59f00}body.rot{border-color:#e03131}
#raum{font-size:9vmin;font-weight:700}#text{font-size:6vmin}#uhr{font-size:5vmin;opacity:.7}#nxt{font-size:3.6vmin;opacity:.7}
button{font-size:5vmin;padding:2vmin 5vmin;border-radius:3vmin;border:0;background:#fff;color:#111;min-height:12vmin}</style>
<div id="raum"></div><div id="text"></div><div id="nxt"></div><div id="uhr"></div>
<button id="b" hidden></button>
<script>
const b=document.getElementById('b');let z=null;
const post=(p,d)=>fetch('/api/raumschild/'+p,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d||{})}).then(tick);
b.onclick=()=>z&&z.checkin_moeglich?post('checkin'):post('buchen',{minuten:30});
async function tick(){try{z=await (await fetch('/api/raumschild')).json();
document.body.className=z.farbe;raum.textContent=z.raumname;text.textContent=z.text;uhr.textContent=z.uhr;
nxt.textContent=z.naechster&&z.zustand!=='bald'?'Nächster Termin: '+z.naechster.titel+' ab '+z.naechster.start.slice(11,16):'';
const frei=z.zustand==='frei';b.hidden=!(z.checkin_moeglich||frei);b.textContent=z.checkin_moeglich?'Einchecken':'30 Min buchen';}catch(e){}}
tick();setInterval(tick,15000);
</script></html>"""


def erzeuge_blueprint(controller):
    bp = Blueprint("raumschild", __name__)
    gespeichert = zustand.lade(PFAD, {"einstellung": R.VORGABE, "eingecheckt": []})
    daten = {"einstellung": {**R.VORGABE, **gespeichert.get("einstellung", {})},
             "eingecheckt": list(gespeichert.get("eingecheckt", []))[-50:],
             "spontan": [], "letzte_termine": []}

    def speichern():
        zustand.speichere(PFAD, {"einstellung": daten["einstellung"],
                                 "eingecheckt": daten["eingecheckt"][-50:]})

    def termine(jetzt):
        e = daten["einstellung"]
        if e["ics_url"]:
            try:
                kal = widgets.ics_laden(e["ics_url"], tage=2)
                daten["letzte_termine"] = kal.get("termine", [])
            except Exception:  # noqa: BLE001 — Kalender weg: letzter Stand gilt
                pass
        daten["spontan"] = [t for t in daten["spontan"]
                            if datetime.fromisoformat(t["ende"]) > jetzt]
        return daten["letzte_termine"] + daten["spontan"]

    @bp.route("/api/raumschild")
    def api_raumschild():
        jetzt = datetime.now()
        return jsonify(R.zustand(termine(jetzt), jetzt, daten["einstellung"],
                                 set(daten["eingecheckt"])))

    @bp.route("/api/raumschild/einstellung")
    def api_raumschild_einstellung():
        return jsonify(daten["einstellung"])

    @bp.route("/api/raumschild/einstellung", methods=["PUT"])
    def api_raumschild_einstellung_setzen():
        try:
            daten["einstellung"] = R.pruefe_einstellung(
                request.get_json(silent=True), daten["einstellung"])
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        daten["letzte_termine"] = []
        speichern()
        return jsonify(daten["einstellung"])

    @bp.route("/api/raumschild/checkin", methods=["POST"])
    def api_raumschild_checkin():
        jetzt = datetime.now()
        z = R.zustand(termine(jetzt), jetzt, daten["einstellung"], set(daten["eingecheckt"]))
        if not z["checkin_moeglich"]:
            return jsonify({"error": "kein Termin wartet auf Check-in"}), 409
        daten["eingecheckt"].append(z["aktuell"]["key"])
        speichern()
        return jsonify(R.zustand(termine(jetzt), jetzt, daten["einstellung"],
                                 set(daten["eingecheckt"])))

    @bp.route("/api/raumschild/buchen", methods=["POST"])
    def api_raumschild_buchen():
        d = request.get_json(silent=True) or {}
        minuten = d.get("minuten", daten["einstellung"]["spontan_min"])
        lo, hi = R.GRENZEN["spontan_min"]
        if isinstance(minuten, bool) or not isinstance(minuten, int) or not lo <= minuten <= hi:
            return jsonify({"error": f"minuten: ganze Zahl von {lo} bis {hi}"}), 400
        jetzt = datetime.now()
        alle = termine(jetzt)
        if not R.kann_spontan_buchen(alle, jetzt, minuten, daten["einstellung"]):
            return jsonify({"error": "Raum ist nicht frei oder der nächste Termin beginnt zu früh"}), 409
        daten["spontan"].append(R.spontan_termin(jetzt, minuten))
        return jsonify(R.zustand(termine(jetzt), jetzt, daten["einstellung"],
                                 set(daten["eingecheckt"])))

    @bp.route("/api/raumschild/anzeige")
    def api_raumschild_anzeige():
        return Response(SEITE, mimetype="text/html")

    return bp
