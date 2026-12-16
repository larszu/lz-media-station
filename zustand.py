#!/usr/bin/env python3
"""Kleiner JSON-Speicher fuer die Erweiterungen: laden mit Vorgabe, atomar schreiben.

Mehrere `api_*.py`-Module halten ein wenig eigenen Zustand (Raumname, Rollen,
Nachweise) neben `config.json`. Dieses Modul ist ihr gemeinsamer, winziger
Unterbau: eine kaputte oder fehlende Datei ergibt die Vorgabe, nie einen
Absturz; geschrieben wird erst in eine Nachbardatei und dann umbenannt, damit
ein Stromausfall keine halbe Datei hinterlaesst.
"""
import copy
import json
import os
import threading

_SPERRE = threading.Lock()


def lade(pfad, standard):
    """Inhalt von `pfad`, ergaenzt um fehlende Schluessel aus `standard`."""
    ergebnis = copy.deepcopy(standard)
    try:
        with open(pfad, encoding="utf-8") as f:
            daten = json.load(f)
        if isinstance(daten, dict) and isinstance(ergebnis, dict):
            ergebnis.update(daten)
        elif isinstance(daten, type(standard)):
            ergebnis = daten
    except (OSError, ValueError):
        pass
    return ergebnis


def speichere(pfad, daten):
    """Atomar schreiben. Gibt True zurueck; wirft nicht bei OSError."""
    tmp = pfad + ".tmp"
    with _SPERRE:
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(daten, f, ensure_ascii=False, indent=2)
            os.replace(tmp, pfad)
            return True
        except OSError:
            return False
