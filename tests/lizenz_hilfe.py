"""Testlizenzen fuer die Tests — signiert mit dem OEFFENTLICH bekannten
Testschluessel `test-1` aus lz-lizenz/testvektoren (Seed wie dort in
scripts/vektoren-erzeugen.ts). Dieser Schluessel steht nie in `lizenz.py`;
die Tests reichen ihn ausdruecklich herein."""
import base64
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from vendor.lz_lizenz import _ed25519 as E  # noqa: E402

SEED = hashlib.sha256("lz-lizenz testvektor 1 - NICHT PRODUKTIV".encode()).digest()
TEST_SCHLUESSEL = {"test-1": "aBPtOveDiiI5u7i9dyZpcYDzCbBld9yeAWl-JVpIHR0"}


def _b64(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _kodiere(P):
    zi = pow(P[2], E._p - 2, E._p)
    x, y = P[0] * zi % E._p, P[1] * zi % E._p
    return (y | ((x & 1) << 255)).to_bytes(32, "little")


def _schluessel(seed=SEED):
    h = hashlib.sha512(seed).digest()
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a, h[32:], _kodiere(E._mul(a, E._G))


def oeffentlich(seed=SEED):
    return _b64(_schluessel(seed)[2])


def signiere(nachricht, seed=SEED):
    a, praefix, A = _schluessel(seed)
    r = int.from_bytes(hashlib.sha512(praefix + nachricht).digest(), "little") % E._L
    R = _kodiere(E._mul(r, E._G))
    k = int.from_bytes(hashlib.sha512(R + A + nachricht).digest(), "little") % E._L
    S = (r + k * a) % E._L
    return R + S.to_bytes(32, "little")


def testlizenz(produkt="lz-media-station", updates_bis="2099-12-31", ausgestellt="2026-12-01"):
    inhalt = json.dumps({"v": 1, "id": "L-TEST0001", "produkt": produkt, "edition": "pro",
                         "kaeufer": "k_test0001", "ausgestellt": ausgestellt, "updatesBis": updates_bis},
                        separators=(",", ":"))
    daten = _b64(inhalt.encode())
    signatur = _b64(signiere(("lz-lizenz/1." + daten).encode()))
    return json.dumps({"format": "lz-lizenz/1", "schluessel": "test-1", "daten": daten,
                       "signatur": signatur}, indent=2) + "\n"
