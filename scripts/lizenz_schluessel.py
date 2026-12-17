#!/usr/bin/env python3
"""Release-Sperre fuer die Lizenzpruefung (lizenz.py).

Ein ausgelieferter Stand braucht mindestens einen oeffentlichen
Produktivschluessel aus lz-lizenz und darf den oeffentlich bekannten
Testschluessel nicht enthalten. Mit `--tag vX.Y.Z` (Release-Lauf) zusaetzlich:
`VERSION` passt zum Tag, und `RELEASE_DATUM` ist das Datum des Releases
(hoechstens 14 Tage vor dem Tag-Tag, nicht danach) — davon haengt ab, welche
Lizenzen diese Fassung freischalten.

    python3 scripts/lizenz_schluessel.py                 # Schluessel + Datumsformat
    python3 scripts/lizenz_schluessel.py --tag v3.2.0    # dazu Version und Datum
"""
import argparse
import base64
import datetime as dt
import os
import re
import sys

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WURZEL)

import lizenz  # noqa: E402

MAX_ALTER_TAGE = 14


def pruefe_schluessel(schluessel=None, test=None):
    schluessel = lizenz.OEFFENTLICHE_SCHLUESSEL if schluessel is None else schluessel
    test = lizenz.TESTSCHLUESSEL if test is None else test
    fehler = []
    if not schluessel:
        fehler.append("Kein oeffentlicher Produktivschluessel eingetragen (OEFFENTLICHE_SCHLUESSEL ist leer).")
    testwerte = set(test.values())
    for kennung, wert in schluessel.items():
        if re.match(r"^test", kennung, re.I) or wert in testwerte:
            fehler.append(f"Testschluessel {kennung!r} darf in keinem Release stehen.")
        try:
            roh = base64.urlsafe_b64decode(wert + "=" * (-len(wert) % 4))
        except (ValueError, TypeError):
            roh = b""
        if not re.match(r"^[A-Za-z0-9_-]{43}$", wert) or len(roh) != 32:
            fehler.append(f"Schluessel {kennung!r} ist kein oeffentlicher Ed25519-Schluessel (32 Byte, base64url).")
    return fehler


def pruefe_release(tag, release_datum, version, tag_datum):
    fehler = []
    if release_datum is None:
        fehler.append("RELEASE_DATUM fehlt oder ist kein Datum JJJJ-MM-TT.")
        return fehler
    if tag:
        if tag.lstrip("v") != version:
            fehler.append(f"VERSION ({version}) passt nicht zum Tag {tag}.")
        tag_tag = dt.date.fromisoformat(tag_datum)
        rd = dt.date.fromisoformat(release_datum)
        if rd > tag_tag:
            fehler.append(f"RELEASE_DATUM {release_datum} liegt nach dem Tag-Datum {tag_datum}.")
        elif (tag_tag - rd).days > MAX_ALTER_TAGE:
            fehler.append(f"RELEASE_DATUM {release_datum} ist aelter als {MAX_ALTER_TAGE} Tage vor dem "
                          f"Tag-Datum {tag_datum} - vor dem Taggen auf das Release-Datum setzen.")
    return fehler


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--tag", default="")
    p.add_argument("--tag-datum", default=dt.date.today().isoformat())
    a = p.parse_args(argv)
    with open(os.path.join(WURZEL, "VERSION"), encoding="utf-8") as f:
        version = f.read().strip()
    fehler = pruefe_schluessel() + pruefe_release(a.tag, lizenz.lies_release_datum(), version, a.tag_datum)
    if fehler:
        print("\nRELEASE GESPERRT - Lizenz:\n" + "\n".join(f"  - {x}" for x in fehler) + "\n", file=sys.stderr)
        return 1
    print(f"Lizenz ok: Schluessel {', '.join(lizenz.OEFFENTLICHE_SCHLUESSEL)}, "
          f"RELEASE_DATUM {lizenz.lies_release_datum()}, VERSION {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
