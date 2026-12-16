#!/usr/bin/env python3
"""HTTP-Schnittstelle des Inhalts-Modus (Display 2 mit Capture-Eingang).

`/api/inhalt`                GET   was der Schirm zeigt (Quelle, Ruhebild, HDCP-Hinweis)
`/api/inhalt/einstellung`    PUT   Raumname, Ausgang, Hinweis
`/api/inhalt/signal`         POST  `{quelle, an[, name, geschuetzt]}` — Signal erkannt/weg
`/api/inhalt/waehlen`        POST  `{quelle}` oder `{quelle: null}` — Umschalten per Steuerung
`/api/inhalt/anzeige`        GET   die Vollbildseite ohne Bedienelemente

Die Entscheidung steht in `inhalt.py`. Die Seite fragt `/api/inhalt` jede
Sekunde, oeffnet bei einer UVC-Quelle die Capture-Karte per `getUserMedia`
und meldet Signal/Verlust selbst zurueck.
"""
import os
import time

from flask import Blueprint, Response, jsonify, request

import inhalt as I
import zustand

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PFAD = os.path.join(BASE_DIR, "inhalt.json")

SEITE = """<!doctype html><html lang="de"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Inhalt</title>
<style>html,body{margin:0;height:100%;background:#000;color:#fff;font-family:system-ui,sans-serif;overflow:hidden;cursor:none}
video{width:100%;height:100%;object-fit:contain;background:#000}
#ruhe{position:fixed;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:1.5vh;text-align:center;padding:4vw}
#raum{font-size:7vw;font-weight:700}#uhr{font-size:4vw;opacity:.8}#hinweis{font-size:2.6vw;opacity:.7;max-width:80vw}</style>
<video id="v" autoplay muted playsinline hidden></video>
<div id="ruhe"><div id="raum"></div><div id="uhr"></div><div id="hinweis"></div></div>
<script>
const v=document.getElementById('v'),ruhe=document.getElementById('ruhe');
let strom=null,quelleId=null;
const post=(p,b)=>fetch('/api/inhalt/'+p,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}).catch(()=>{});
async function oeffne(){
  if(strom)return;
  try{
    const s=await navigator.mediaDevices.getUserMedia({video:true,audio:false});
    strom=s;v.srcObject=s;
    const t=s.getVideoTracks()[0];quelleId='uvc-'+(t.label||'capture').slice(0,30);
    const an=()=>post('signal',{quelle:quelleId,name:t.label||'Capture',an:true});
    const aus=()=>post('signal',{quelle:quelleId,an:false});
    t.onunmute=an;t.onmute=aus;t.onended=()=>{aus();strom=null};
    if(!t.muted)an();
  }catch(e){}
}
async function tick(){
  try{
    const a=await (await fetch('/api/inhalt')).json();
    document.getElementById('raum').textContent=a.raumname||'';
    document.getElementById('uhr').textContent=a.uhr||new Date().toLocaleTimeString('de-DE',{hour:'2-digit',minute:'2-digit'});
    document.getElementById('hinweis').textContent=a.hinweis||'';
    const zeigeVideo=a.modus==='quelle';
    v.hidden=!zeigeVideo;ruhe.hidden=zeigeVideo;
  }catch(e){}
}
oeffne();setInterval(oeffne,5000);tick();setInterval(tick,1000);
</script></html>"""


def erzeuge_blueprint(controller):
    bp = Blueprint("inhalt", __name__)
    inh = I.Inhalt()
    inh.einstellung = zustand.lade(PFAD, I.VORGABE)

    @bp.route("/api/inhalt")
    def api_inhalt():
        return jsonify(inh.ansicht(time.strftime("%H:%M")))

    @bp.route("/api/inhalt/einstellung", methods=["PUT"])
    def api_inhalt_einstellung():
        try:
            neu = inh.einstellen(request.get_json(silent=True))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        zustand.speichere(PFAD, neu)
        return jsonify(neu)

    @bp.route("/api/inhalt/signal", methods=["POST"])
    def api_inhalt_signal():
        d = request.get_json(silent=True) or {}
        try:
            q = inh.signal(d.get("quelle"), bool(d.get("an")), time.time(),
                           name=d.get("name"), geschuetzt=bool(d.get("geschuetzt")))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        return jsonify(q)

    @bp.route("/api/inhalt/waehlen", methods=["POST"])
    def api_inhalt_waehlen():
        d = request.get_json(silent=True) or {}
        try:
            inh.waehlen(d.get("quelle"))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        return jsonify(inh.ansicht(time.strftime("%H:%M")))

    @bp.route("/api/inhalt/anzeige")
    def api_inhalt_anzeige():
        return Response(SEITE, mimetype="text/html")

    return bp
