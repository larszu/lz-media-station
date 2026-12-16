#!/usr/bin/env python3
"""Datenquellen fuer Dashboards und gebrandete Anzeigen.

Die Redaktion pflegt Tabellen und Dokumente (Microsoft 365, Google, jede
CSV-/JSON-Adresse); die Anzeigen holen den Stand, ohne dass jemand eine
Anzeige neu baut. Regeln, die hier gelten:

- **Verbindungen gibt der Betreiber frei.** Eine Quelle zeigt auf eine
  freigegebene Verbindung (`verbindungen`), nie auf eine Adresse mit Passwort.
  Das Zugangs-Token liegt in einer Umgebungsvariablen der Station
  (`token_env`), nicht in der Konfiguration, und wird NIE ausgeliefert:
  `oeffentlich()` ist die einzige Sicht, die Displays bekommen.
- **Datenstand und Fehler** stehen je Quelle im CMS (`status()`).
- **Letzte erfolgreiche Darstellung** bleibt erhalten: schlaegt ein Abruf fehl,
  liefert `ausgabe()` die alten Daten mit `veraltet: true`.
- **Zugangsentzug** (HTTP 401/403): die Quelle zeigt ab sofort den
  definierten Ersatzinhalt statt alter Daten — wer den Zugang entzog, will
  nicht, dass weiter angezeigt wird, was er freigab.

Die Logik ist rein; der Abruf wird als Funktion hereingereicht.
"""
import csv
import io
import json
import os
import re
import urllib.error
import urllib.request

import widgets

KENNUNG = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
TYPEN = ("csv", "json")
ANBIETER = ("m365", "google", "web")
MAX_ZEILEN = 500
MAX_BYTES = 1_000_000
ENTZUG = (401, 403)
INTERVALL_MIN_S = 60
INTERVALL_MAX_S = 86400


class Zugangsentzug(Exception):
    """Die Quelle verweigert den Zugang (401/403)."""


def pruefe_modell(roh):
    """`{verbindungen: {id: {anbieter, token_env}}, quellen: {id: {...}}}`."""
    if not isinstance(roh, dict):
        raise ValueError("Objekt erwartet")
    verb = roh.get("verbindungen", {})
    quellen = roh.get("quellen", {})
    if not isinstance(verb, dict) or not isinstance(quellen, dict):
        raise ValueError("verbindungen/quellen: Objekt erwartet")
    sv = {}
    for vid, v in verb.items():
        if not isinstance(vid, str) or not KENNUNG.match(vid):
            raise ValueError(f"verbindungen.{vid}: Kennung klein, Ziffern, Bindestrich")
        if not isinstance(v, dict) or v.get("anbieter") not in ANBIETER:
            raise ValueError(f"verbindungen.{vid}.anbieter: {'|'.join(ANBIETER)}")
        env = v.get("token_env", "")
        if not isinstance(env, str) or (env and not re.match(r"^[A-Z][A-Z0-9_]{0,60}$", env)):
            raise ValueError(f"verbindungen.{vid}.token_env: Name einer Umgebungsvariablen (GROSS_MIT_UNTERSTRICH)")
        sv[vid] = {"anbieter": v["anbieter"], "token_env": env}
    sq = {}
    for qid, q in quellen.items():
        if not isinstance(qid, str) or not KENNUNG.match(qid):
            raise ValueError(f"quellen.{qid}: Kennung klein, Ziffern, Bindestrich")
        if not isinstance(q, dict):
            raise ValueError(f"quellen.{qid}: Objekt erwartet")
        if q.get("verbindung") not in sv:
            raise ValueError(f"quellen.{qid}.verbindung: keine freigegebene Verbindung")
        if q.get("typ") not in TYPEN:
            raise ValueError(f"quellen.{qid}.typ: {'|'.join(TYPEN)}")
        url = q.get("url")
        if not isinstance(url, str) or not url.startswith("https://") or len(url) > 800:
            raise ValueError(f"quellen.{qid}.url: eine https-Adresse")
        iv = q.get("intervall_s", 300)
        if isinstance(iv, bool) or not isinstance(iv, int) or not INTERVALL_MIN_S <= iv <= INTERVALL_MAX_S:
            raise ValueError(f"quellen.{qid}.intervall_s: ganze Zahl von {INTERVALL_MIN_S} bis {INTERVALL_MAX_S}")
        ers = q.get("ersatz", {"text": "Daten momentan nicht verfügbar"})
        if not isinstance(ers, dict) or not isinstance(ers.get("text"), str) or len(ers["text"]) > 300:
            raise ValueError(f"quellen.{qid}.ersatz: Objekt mit text (bis 300 Zeichen)")
        sq[qid] = {"verbindung": q["verbindung"], "typ": q["typ"], "url": url,
                   "intervall_s": iv, "ersatz": {"text": ers["text"]}}
    return {"verbindungen": sv, "quellen": sq}


def parse(typ, text):
    """CSV (erste Zeile = Kopf) oder JSON-Liste/-Objekt -> Zeilen als Liste von Dicts."""
    if typ == "csv":
        probe = text[:2000]
        try:
            dialekt = csv.Sniffer().sniff(probe, delimiters=",;\t")
        except csv.Error:
            dialekt = csv.excel
        zeilen = list(csv.DictReader(io.StringIO(text), dialect=dialekt))
    else:
        roh = json.loads(text)
        if isinstance(roh, dict):
            roh = roh.get("werte") or roh.get("value") or roh.get("rows") or [roh]
        if not isinstance(roh, list):
            raise ValueError("JSON: Liste oder Objekt erwartet")
        zeilen = [z if isinstance(z, dict) else {"wert": z} for z in roh]
    return [{str(k): ("" if v is None else v) for k, v in z.items() if k is not None}
            for z in zeilen[:MAX_ZEILEN]]


def abruf_standard(url, token):
    """Abruf mit Bearer-Token (aus der Umgebung). 401/403 -> Zugangsentzug."""
    url = widgets.pruefe_url(url)
    widgets.pruefe_ziel(url)
    kopf = {"User-Agent": widgets.BENUTZER_AGENT}
    if token:
        kopf["Authorization"] = f"Bearer {token}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=kopf), timeout=10) as a:
            daten = a.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        if e.code in ENTZUG:
            raise Zugangsentzug() from None
        raise OSError(f"Server antwortet mit {e.code}") from None
    except urllib.error.URLError as e:
        raise OSError(f"nicht erreichbar ({e.reason})") from None
    if len(daten) > MAX_BYTES:
        raise OSError("Antwort zu gross")
    return daten.decode("utf-8", "replace")


class Quellen:
    def __init__(self, modell, abruf=abruf_standard, umgebung=None):
        self.modell = modell
        self.abruf = abruf
        self.umgebung = os.environ if umgebung is None else umgebung
        self._stand = {}   # qid -> {"daten","stand","fehler","entzogen"}

    def aktualisieren(self, qid, jetzt):
        """Eine Quelle holen. Wirft nie; Fehler landen im Status."""
        q = self.modell["quellen"][qid]
        verb = self.modell["verbindungen"][q["verbindung"]]
        s = self._stand.setdefault(qid, {"daten": None, "stand": None, "fehler": None,
                                         "entzogen": False})
        token = self.umgebung.get(verb["token_env"]) if verb["token_env"] else None
        if verb["token_env"] and not token:
            s["fehler"] = f"Token {verb['token_env']} fehlt in der Umgebung der Station"
            return s
        try:
            s["daten"] = parse(q["typ"], self.abruf(q["url"], token))
            s["stand"] = float(jetzt)
            s["fehler"] = None
            s["entzogen"] = False
        except Zugangsentzug:
            s["entzogen"] = True
            s["fehler"] = "Zugang entzogen (401/403)"
        except (OSError, ValueError, widgets.Abrufsfehler) as e:
            s["fehler"] = str(e)[:200]
        return s

    def faellig(self, qid, jetzt):
        s = self._stand.get(qid)
        return s is None or s["stand"] is None or \
            float(jetzt) - s["stand"] >= self.modell["quellen"][qid]["intervall_s"]

    def status(self):
        """Fuer das CMS: Stand und Fehler je Quelle, ohne Daten und ohne Token."""
        return {qid: {"stand": s["stand"], "fehler": s["fehler"], "entzogen": s["entzogen"],
                      "zeilen": len(s["daten"] or [])}
                for qid, s in self._stand.items()}

    def ausgabe(self, qid):
        """Was ein Display bekommt: Daten, `veraltet` oder der Ersatzinhalt."""
        q = self.modell["quellen"][qid]
        s = self._stand.get(qid)
        if s is not None and s["entzogen"]:
            return {"modus": "ersatz", "ersatz": q["ersatz"], "daten": []}
        if s is None or s["daten"] is None:
            return {"modus": "ersatz", "ersatz": q["ersatz"], "daten": []}
        return {"modus": "daten", "daten": s["daten"], "stand": s["stand"],
                "veraltet": s["fehler"] is not None}
