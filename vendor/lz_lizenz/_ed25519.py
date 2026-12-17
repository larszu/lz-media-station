"""Ed25519-Prüfung in reinem Python nach RFC 8032, Abschnitt 5.1.7 (nur Verify).

Ohne Abhängigkeiten, damit sie auf jeder Linux-Fotobox, einem Raspberry Pi oder im Python der
Media Station ohne Compiler läuft. Ist das Paket ``cryptography`` installiert, wird es bevorzugt.
Langsam (einige Millisekunden), aber eine Lizenz wird nur beim Start geprüft. Die Prüfung arbeitet
nur mit öffentlichen Daten, deshalb spielt fehlende Konstantzeit keine Rolle.
"""

import hashlib

_p = 2**255 - 19
_L = 2**252 + 27742317777372353535851937790883648493
_d = (-121665 * pow(121666, _p - 2, _p)) % _p
_SQRT_M1 = pow(2, (_p - 1) // 4, _p)


def _add(P, Q):
    A = (P[1] - P[0]) * (Q[1] - Q[0]) % _p
    B = (P[1] + P[0]) * (Q[1] + Q[0]) % _p
    C = 2 * P[3] * Q[3] * _d % _p
    D = 2 * P[2] * Q[2] % _p
    E, F, G, H = B - A, D - C, D + C, B + A
    return (E * F % _p, G * H % _p, F * G % _p, E * H % _p)


def _mul(s, P):
    Q = (0, 1, 1, 0)
    while s > 0:
        if s & 1:
            Q = _add(Q, P)
        P = _add(P, P)
        s >>= 1
    return Q


def _equal(P, Q):
    if (P[0] * Q[2] - Q[0] * P[2]) % _p != 0:
        return False
    return (P[1] * Q[2] - Q[1] * P[2]) % _p == 0


def _recover_x(y, sign):
    if y >= _p:
        return None
    x2 = (y * y - 1) * pow(_d * y * y + 1, _p - 2, _p)
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (_p + 3) // 8, _p)
    if (x * x - x2) % _p != 0:
        x = x * _SQRT_M1 % _p
    if (x * x - x2) % _p != 0:
        return None
    if (x & 1) != sign:
        x = _p - x
    return x


def _decompress(s):
    if len(s) != 32:
        return None
    y = int.from_bytes(s, "little")
    sign = y >> 255
    y &= (1 << 255) - 1
    x = _recover_x(y, sign)
    if x is None:
        return None
    return (x, y, 1, x * y % _p)


_gy = 4 * pow(5, _p - 2, _p) % _p
_G = (_recover_x(_gy, 0), _gy, 1, _recover_x(_gy, 0) * _gy % _p)


def _verify_pure(public, msg, signature):
    if len(public) != 32 or len(signature) != 64:
        return False
    A = _decompress(public)
    if A is None:
        return False
    R = _decompress(signature[:32])
    if R is None:
        return False
    s = int.from_bytes(signature[32:], "little")
    if s >= _L:
        return False
    h = int.from_bytes(hashlib.sha512(signature[:32] + public + msg).digest(), "little") % _L
    return _equal(_mul(s, _G), _add(R, _mul(h, A)))


def verify(public, msg, signature):
    """True, wenn ``signature`` eine gültige Ed25519-Signatur von ``msg`` unter ``public`` ist."""
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        from cryptography.exceptions import InvalidSignature
    except ImportError:  # pragma: no cover - je nach Umgebung
        return _verify_pure(public, msg, signature)
    try:
        Ed25519PublicKey.from_public_bytes(public).verify(signature, msg)
        return True
    except (InvalidSignature, ValueError):
        return False
