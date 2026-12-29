"""Signature d'un fichier APK (schémas v2 et v3 d'Android), avec la seule bibliothèque standard.

`signers` lit les certificats annoncés ; `verify` contrôle vraiment la signature et le contenu.
Format : https://source.android.com/docs/security/features/apksigning/v2"""
import hashlib
import hmac
import mmap
import struct

MAGIC = b"APK Sig Block 42"
SCHEMES = {0x7109871A: 2, 0xF05368C0: 3}
# RSA PKCS#1 v1.5 : identifiant Android → (empreinte, préfixe DER de cette empreinte)
RSA = {0x0103: ("sha256", bytes.fromhex("3031300d060960864801650304020105000420")),
       0x0104: ("sha512", bytes.fromhex("3051300d060960864801650304020305000440"))}
CHUNK = 1024 * 1024


class BadApk(Exception):
    pass


def _parts(data):
    """Suite d'éléments précédés de leur longueur (32 bits)."""
    out, i = [], 0
    while i < len(data):
        n = struct.unpack_from("<I", data, i)[0]
        if i + 4 + n > len(data):
            raise BadApk("length")
        out.append(data[i + 4:i + 4 + n])
        i += 4 + n
    return out


def _take(data, count):
    """Les `count` premiers éléments, puis ce qui reste."""
    out = []
    for _i in range(count):
        n = struct.unpack_from("<I", data, 0)[0]
        if 4 + n > len(data):
            raise BadApk("length")
        out.append(data[4:4 + n])
        data = data[4 + n:]
    return out, data


def _layout(m):
    """(début du bloc de signature, début du répertoire du zip, début de sa fin, {version: bloc})."""
    end = m.rfind(b"PK\x05\x06", max(0, len(m) - 65557))
    if end < 0 or end + 22 > len(m) or end + 22 + struct.unpack_from("<H", m, end + 20)[0] != len(m):
        raise BadApk("zip")
    size, directory = struct.unpack_from("<II", m, end + 12)
    if directory + size != end or directory < 32 or m[directory - 16:directory] != MAGIC:
        raise BadApk("unsigned")
    length = struct.unpack_from("<Q", m, directory - 24)[0]
    start = directory - length - 8
    if length < 24 or start < 0 or struct.unpack_from("<Q", m, start)[0] != length:
        raise BadApk("block")
    blocks, i = {}, start + 8
    while i < directory - 24:
        n, key = struct.unpack_from("<QI", m, i)
        if n < 4 or i + 8 + n > directory - 24:
            raise BadApk("block")
        if key in SCHEMES:
            blocks[SCHEMES[key]] = bytes(m[i + 12:i + 8 + n])
        i += 8 + n
    if not blocks:
        raise BadApk("unsigned")
    return start, directory, end, blocks


def _signers(block, version):
    """[(données signées, signatures, clé publique, empreinte du certificat, [(algorithme, empreinte du contenu)])]"""
    out = []
    for s in _parts(_take(block, 1)[0][0]):
        (signed,), rest = _take(s, 1)
        if version == 3:
            rest = rest[8:]  # versions d'Android concernées
        (signatures, key), _rest = _take(rest, 2)
        (digests, certs), _rest = _take(signed, 2)
        cert = _parts(certs)[0]
        pairs = [(struct.unpack_from("<I", d)[0], _take(d[4:], 1)[0][0]) for d in _parts(digests)]
        signs = [(struct.unpack_from("<I", d)[0], _take(d[4:], 1)[0][0]) for d in _parts(signatures)]
        out.append((signed, signs, key, cert, pairs))
    if not out:
        raise BadApk("unsigned")
    return out


def _der(data, i=0):
    """Élément DER à la position i : (type, début, fin)."""
    tag, n, i = data[i], data[i + 1], i + 2
    if n & 0x80:
        k = n & 0x7F
        n, i = int.from_bytes(data[i:i + k], "big"), i + k
    if i + n > len(data):
        raise BadApk("der")
    return tag, i, i + n


def _rsa_key(spki):
    """Clé publique RSA (module, exposant) d'un SubjectPublicKeyInfo."""
    _tag, i, _end = _der(spki)
    _tag, _i, i = _der(spki, i)          # algorithme
    tag, i, end = _der(spki, i)          # chaîne de bits, avec un octet de bourrage
    if tag != 3 or spki[i] != 0:
        raise BadApk("key")
    inner = spki[i + 1:end]
    _tag, i, _end = _der(inner)
    tag, a, b = _der(inner, i)
    tag2, c, d = _der(inner, b)
    if tag != 2 or tag2 != 2:
        raise BadApk("key")
    return int.from_bytes(inner[a:b], "big"), int.from_bytes(inner[c:d], "big")


def _rsa_ok(spki, algorithm, signature, message):
    name, prefix = RSA[algorithm]
    n, e = _rsa_key(spki)
    size = (n.bit_length() + 7) // 8
    if size < 256 or len(signature) != size:
        return False
    tail = prefix + hashlib.new(name, message).digest()
    want = b"\x00\x01" + b"\xff" * (size - len(tail) - 3) + b"\x00" + tail
    return hmac.compare_digest(pow(int.from_bytes(signature, "big"), e, n).to_bytes(size, "big"), want)


def _content(m, start, directory, end, name):
    """Empreinte du fichier sans son bloc de signature, par morceaux d'un mégaoctet."""
    tail = bytearray(m[end:])
    struct.pack_into("<I", tail, 16, start)  # comme si le bloc de signature n'existait pas
    chunks = []
    for part in ((m, 0, start), (m, directory, end), (bytes(tail), 0, len(tail))):
        data, a, b = part
        for i in range(a, b, CHUNK):
            c = data[i:min(i + CHUNK, b)]
            chunks.append(hashlib.new(name, b"\xa5" + struct.pack("<I", len(c)) + c).digest())
    return hashlib.new(name, b"\x5a" + struct.pack("<I", len(chunks)) + b"".join(chunks)).digest()


def _open(path):
    f = open(path, "rb")
    try:
        return f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    except (OSError, ValueError):
        f.close()
        raise BadApk("zip") from None


def signers(path):
    """Empreintes SHA-256 des certificats annoncés par le fichier (rien n'est vérifié). Vide si le fichier est illisible."""
    try:
        f, m = _open(path)
        with f, m:
            blocks = _layout(m)[3]
            return {hashlib.sha256(s[3]).hexdigest() for v, b in blocks.items() for s in _signers(b, v)}
    except (OSError, BadApk, struct.error, IndexError, ValueError):
        return set()


def verify(path, certificate):
    """Vrai si le fichier entier est signé par la clé dont le certificat a cette empreinte SHA-256."""
    try:
        f, m = _open(path)
        with f, m:
            start, directory, end, blocks = _layout(m)
            version = max(blocks)
            all_signers = _signers(blocks[version], version)
            if len(all_signers) != 1:
                return False
            signed, signs, key, cert, digests = all_signers[0]
            if hashlib.sha256(cert).hexdigest() != certificate or key not in cert:  # la clé est celle du certificat
                return False
            usable = [(a, s) for a, s in signs if a in RSA]
            if not usable or [a for a, _s in signs] != [a for a, _d in digests]:
                return False
            return all(_rsa_ok(key, a, s, signed) and hmac.compare_digest(dict(digests)[a], _content(m, start, directory, end, RSA[a][0]))
                       for a, s in usable)
    except (OSError, BadApk, struct.error, IndexError, ValueError, KeyError):
        return False
