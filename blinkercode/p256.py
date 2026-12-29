"""Vérification de signatures ECDSA P-256 / SHA-256 (clé publique seulement : aucun secret ici, donc pas de
précaution de temps constant). La bibliothèque standard de Python ne le propose pas."""
import hashlib

P = 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff
N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
B = 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b
G = (0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296,
     0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5)


def _double(p):  # coordonnées jacobiennes, a = -3
    x, y, z = p
    if not y or not z:
        return (1, 1, 0)
    d, g = z * z % P, y * y % P
    b = x * g % P
    a = 3 * (x - d) * (x + d) % P
    x3 = (a * a - 8 * b) % P
    return x3, (a * (4 * b - x3) - 8 * g * g) % P, ((y + z) ** 2 - g - d) % P


def _add(p, q):
    if not p[2]:
        return q
    if not q[2]:
        return p
    z1, z2 = p[2] * p[2] % P, q[2] * q[2] % P
    u1, u2 = p[0] * z2 % P, q[0] * z1 % P
    s1, s2 = p[1] * q[2] * z2 % P, q[1] * p[2] * z1 % P
    h, r = (u2 - u1) % P, (s2 - s1) % P
    if not h:
        return _double(p) if not r else (1, 1, 0)
    h2 = h * h % P
    h3, v = h * h2 % P, u1 * h2 % P
    x3 = (r * r - h3 - 2 * v) % P
    return x3, (r * (v - x3) - s1 * h3) % P, h * p[2] * q[2] % P


def point(hexa):
    """« 04 » + x + y (hexadécimal, 130 caractères) → point de la courbe, sinon ValueError."""
    if not isinstance(hexa, str) or len(hexa) != 130 or not hexa.startswith("04"):
        raise ValueError("clé publique")
    raw = bytes.fromhex(hexa)
    x, y = int.from_bytes(raw[1:33], "big"), int.from_bytes(raw[33:], "big")
    if x >= P or y >= P or (y * y - x * x * x + 3 * x - B) % P:
        raise ValueError("clé publique")
    return x, y


def _der(sig):
    """SEQUENCE { INTEGER r, INTEGER s } en DER strict."""
    if len(sig) < 8 or len(sig) > 72 or sig[0] != 0x30 or sig[1] != len(sig) - 2:
        raise ValueError("signature")
    out, i = [], 2
    for _i in range(2):
        if i + 2 > len(sig) or sig[i] != 2:
            raise ValueError("signature")
        n = sig[i + 1]
        body = sig[i + 2:i + 2 + n]
        if not n or len(body) != n or body[0] & 0x80 or (n > 1 and not body[0] and not body[1] & 0x80):
            raise ValueError("signature")
        out.append(int.from_bytes(body, "big"))
        i += 2 + n
    if i != len(sig):
        raise ValueError("signature")
    return out


def verify(pub_hex, message, signature):
    try:
        q, (r, s) = point(pub_hex), _der(signature)
    except ValueError:
        return False
    if not (0 < r < N and 0 < s < N):
        return False
    e = int.from_bytes(hashlib.sha256(message).digest(), "big")
    w = pow(s, -1, N)
    u1, u2 = e * w % N, r * w % N
    g, k = (*G, 1), (*q, 1)
    both, acc = _add(g, k), (1, 1, 0)
    for i in range(255, -1, -1):
        acc = _double(acc)
        bits = (u1 >> i & 1, u2 >> i & 1)
        if any(bits):
            acc = _add(acc, both if all(bits) else g if bits[0] else k)
    if not acc[2]:
        return False
    z = pow(acc[2], -1, P)
    return acc[0] * z * z % P % N == r
