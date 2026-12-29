"""Clés d'accès (WebAuthn) : se connecter avec l'empreinte, le visage ou le code de l'appareil.

La clé privée reste dans l'appareil ; BlinkerCode ne garde que la clé publique. La vérification de la personne est
exigée (UV) : une clé d'accès vaut donc le mot de passe et le second facteur. Le navigateur lie chaque clé à un nom
de site, ce qui la rend inutilisable sur une fausse page. Il ne propose les clés qu'en HTTPS, ou sur localhost."""
import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
import urllib.parse

from . import config, p256
from .i18n import _
from .util import ApiError

TTL = 180
MAX = 20
ES256, RS256 = -7, -257
_lock = threading.RLock()
_used = {}  # défis déjà utilisés -> expiration


def b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def unb64(text):
    if not isinstance(text, str) or len(text) > 20000 or not re.fullmatch(r"[A-Za-z0-9_-]*", text):
        raise ValueError("base64url")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


# --- CBOR : seulement ce que WebAuthn utilise --------------------------------------

def cbor(data, i=0, depth=0):
    """Valeur lue à la position `i` et position suivante ; ValueError si le contenu est tronqué ou inattendu."""
    if depth > 6 or i >= len(data):
        raise ValueError("cbor")
    kind, n = data[i] >> 5, data[i] & 31
    i += 1
    if n >= 24:
        if n > 27:
            raise ValueError("cbor")
        size = 1 << (n - 24)
        if i + size > len(data):
            raise ValueError("cbor")
        n, i = int.from_bytes(data[i:i + size], "big"), i + size
    if kind == 0:
        return n, i
    if kind == 1:
        return -1 - n, i
    if kind in (2, 3):
        if i + n > len(data):
            raise ValueError("cbor")
        raw = data[i:i + n]
        return (raw if kind == 2 else raw.decode()), i + n
    if kind in (4, 5):
        if n > 100:
            raise ValueError("cbor")
        out = [] if kind == 4 else {}
        for _i in range(n):
            v, i = cbor(data, i, depth + 1)
            if kind == 4:
                out.append(v)
            else:
                if not isinstance(v, (int, str)):
                    raise ValueError("cbor")
                out[v], i = cbor(data, i, depth + 1)
        return out, i
    raise ValueError("cbor")


# --- Clés publiques ------------------------------------------------------------------

def _public_key(cose):
    if cose.get(1) == 2 and cose.get(3) == ES256 and cose.get(-1) == 1:
        pub = "04" + cose[-2].hex() + cose[-3].hex()
        p256.point(pub)
        return {"alg": ES256, "pub": pub}
    if cose.get(1) == 3 and cose.get(3) == RS256:
        n, e = int.from_bytes(cose[-1], "big"), int.from_bytes(cose[-2], "big")
        if e != 65537 or not 2048 <= n.bit_length() <= 4096:
            raise ValueError("clé RSA")
        return {"alg": RS256, "pub": f"{n:x}"}
    raise ValueError("algorithme")


SHA256_DER = bytes.fromhex("3031300d060960864801650304020105000420")


def _verify(key, message, sig):
    if key["alg"] == ES256:
        return p256.verify(key["pub"], message, sig)
    n = int(key["pub"], 16)
    size = (n.bit_length() + 7) // 8
    if len(sig) != size or int.from_bytes(sig, "big") >= n:
        return False
    digest = SHA256_DER + hashlib.sha256(message).digest()
    want = b"\x00\x01" + b"\xff" * (size - len(digest) - 3) + b"\x00" + digest
    return pow(int.from_bytes(sig, "big"), 65537, n).to_bytes(size, "big") == want


# --- Défis et vérifications communes ---------------------------------------------------

def _sig(use, body):
    return hmac.new(config.secret(), f"passkey\n{use}\n{body}".encode(), hashlib.sha256).digest()


def _challenge(use):
    """Défi signé par BlinkerCode : rien à mémoriser tant qu'il n'a pas servi."""
    body = f"{int(time.time()) + TTL}.{secrets.token_hex(16)}"
    return b64(body.encode() + b"." + _sig(use, body))


def _spend(use, challenge):
    raw = unb64(challenge)
    body, sig = raw[:-33].decode(), raw[-32:]
    exp = int(body.split(".")[0])
    now = time.time()
    if raw[-33:-32] != b"." or not hmac.compare_digest(sig, _sig(use, body)) or exp < now:
        raise ValueError("défi")
    with _lock:
        for k in [k for k, t in _used.items() if t < now]:
            del _used[k]
        if body in _used:
            raise ValueError("défi")
        _used[body] = exp + 1


def site(host):
    """Nom de site d'une clé : l'hôte de la page, sans le port."""
    name = urllib.parse.urlsplit("//" + (host or "")).hostname or ""
    if not re.fullmatch(r"[a-z0-9.-]{1,253}", name) or re.fullmatch(r"[0-9.]+", name):
        return ""  # adresse IP : les navigateurs n'y acceptent pas les clés d'accès
    return name


def _client(raw, kind, use, rp):
    c = json.loads(raw)
    origin = urllib.parse.urlsplit(str(c.get("origin")))
    if c.get("type") != kind or c.get("crossOrigin") is True or origin.hostname != rp:
        raise ValueError("origine")
    if origin.scheme != "https" and not (origin.scheme == "http" and (rp == "localhost" or rp.endswith(".localhost"))):
        raise ValueError("origine")
    _spend(use, c.get("challenge"))


def _auth_data(raw, rp):
    """(indicateurs, compteur, suite) après contrôle du site, de la présence et de l'identité de la personne."""
    if len(raw) < 37 or not hmac.compare_digest(raw[:32], hashlib.sha256(rp.encode()).digest()):
        raise ValueError("site")
    if raw[32] & 0x05 != 0x05:
        raise ValueError("personne non vérifiée")
    return raw[32], int.from_bytes(raw[33:37], "big"), raw[37:]


# --- Gestion ---------------------------------------------------------------------------

def _all():
    return config.get("passkeys") or []


def public():
    return [{k: x.get(k) for k in ("id", "name", "rp", "created", "used")} for x in _all()]


def usable(host):
    rp = site(host)
    return bool(rp) and any(x["rp"] == rp for x in _all())


def register_options(host):
    rp = site(host)
    if not rp:
        raise ApiError(_("Les clés d'accès demandent un nom de domaine en HTTPS, pas une adresse IP"))
    if len(_all()) >= MAX:
        raise ApiError(_("Trop de clés d'accès : supprimes-en une"))
    user = config.get("passkey_user")
    if not user:
        user = b64(secrets.token_bytes(16))
        config.update(passkey_user=user)
    return {"rp": {"id": rp, "name": "BlinkerCode"}, "user": {"id": user, "name": "BlinkerCode", "displayName": "BlinkerCode"},
            "challenge": _challenge("register"), "timeout": TTL * 1000, "attestation": "none",
            "pubKeyCredParams": [{"type": "public-key", "alg": a} for a in (ES256, RS256)],
            "excludeCredentials": [{"type": "public-key", "id": x["id"]} for x in _all() if x["rp"] == rp],
            "authenticatorSelection": {"residentKey": "required", "requireResidentKey": True, "userVerification": "required"}}


def register(host, data):
    rp = site(host)
    try:
        _client(unb64(data.get("client")), "webauthn.create", "register", rp)
        att, end = cbor(unb64(data.get("attestation")))
        flags, count, rest = _auth_data(att["authData"], rp)
        size = int.from_bytes(rest[16:18], "big")
        cid = rest[18:18 + size]
        if not flags & 0x40 or not 16 <= size <= 1023 or len(cid) != size:
            raise ValueError("clé absente")
        key = _public_key(cbor(rest, 18 + size)[0])
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        raise ApiError(_("Cette clé d'accès n'a pas pu être enregistrée. Recommence.")) from None
    name = " ".join(str(data.get("name") or "").split())[:60] or _("Clé d'accès")
    with _lock:
        if any(x["id"] == b64(cid) for x in _all()):
            raise ApiError(_("Cette clé est déjà enregistrée"), 409)
        if len(_all()) >= MAX:
            raise ApiError(_("Trop de clés d'accès : supprimes-en une"))
        config.update(passkeys=[*_all(), {"id": b64(cid), "name": name, "rp": rp, **key, "count": count,
                                         "created": int(time.time()), "used": None}])
    return name


def remove(cid):
    with _lock:
        left = [x for x in _all() if x["id"] != cid]
        if len(left) == len(_all()):
            raise ApiError(_("Clé d'accès introuvable"), 404)
        config.update(passkeys=left)


def login_options(host):
    # Liste vide : le navigateur propose lui-même ses clés pour ce site, rien n'est révélé avant la connexion
    return {"challenge": _challenge("login"), "rpId": site(host), "timeout": TTL * 1000, "userVerification": "required", "allowCredentials": []}


def login(host, data):
    """Nom de la clé si la signature est bonne, sinon None."""
    rp = site(host)
    try:
        with _lock:
            key = next(x for x in _all() if x["id"] == data.get("id") and x["rp"] == rp)
        client, auth = unb64(data.get("client")), unb64(data.get("auth"))
        _client(client, "webauthn.get", "login", rp)
        _flags, count, _rest = _auth_data(auth, rp)
        if not _verify(key, auth + hashlib.sha256(client).digest(), unb64(data.get("signature"))):
            return None
    except (ValueError, KeyError, TypeError, AttributeError, StopIteration):
        return None
    with _lock:
        cur = next((x for x in _all() if x["id"] == key["id"]), None)
        # Compteur qui n'avance pas : la clé a peut-être été copiée (0 = l'appareil n'en tient pas)
        if not cur or ((count or cur["count"]) and count <= cur["count"]):
            return None
        config.update(passkeys=[{**x, "count": count, "used": int(time.time())} if x["id"] == key["id"] else x for x in _all()])
    return key["name"]
