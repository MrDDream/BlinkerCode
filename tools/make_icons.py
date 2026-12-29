#!/usr/bin/env python3
"""Logo de BlinkerCode (un b et son point) : SVG et icônes PNG.

Le b est un tracé dans un carré de 100 unités, posé sur un carré noir de 120. Les PNG sont rendus sans dépendance
(couverture exacte en largeur, huit sous-lignes en hauteur) :

    python3 tools/make_icons.py
"""
import math
import struct
import zlib
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "static"

TILE, INK, DOT = "#141414", "#FFFFFF", "#FF6A3D"
TILE_R = 28
B = "M12 14h20v22h20l14 12v26L52 86H12zM32 53v16h10l4-4v-8l-4-4z"
POINT = "M74 68h18v18H74z"
# Les mêmes tracés, en points (le second polygone du b est son trou)
B_POINTS = [[(12, 14), (32, 14), (32, 36), (52, 36), (66, 48), (66, 74), (52, 86), (12, 86)],
            [(32, 53), (32, 69), (42, 69), (46, 65), (46, 57), (42, 53)]]
DOT_POINTS = [[(74, 68), (92, 68), (92, 86), (74, 86)]]
FULL, BOLD, MASK = 0.78, 0.96, 0.655   # taille du dessin : logo, favicon (lisible en 16 px), icône masquable


def place(k):
    """Dessin (de 12 à 92 en largeur, de 14 à 86 en hauteur) centré dans le carré de 120."""
    return 60 - 52 * k, 60 - 50 * k


def svg(k=FULL):
    x, y = place(k)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120"><rect width="120" height="120" rx="{TILE_R}" fill="{TILE}"/>'
            f'<g transform="translate({x:g} {y:g}) scale({k})"><path fill="{INK}" fill-rule="evenodd" d="{B}"/>'
            f'<path fill="{DOT}" d="{POINT}"/></g></svg>\n')


def _rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def _cover(polys, size, sub=8):
    """Part de chaque pixel couverte par ces polygones (règle pair-impair)."""
    out = [[0.0] * size for _ in range(size)]
    for j in range(size * sub):
        y = (j + 0.5) / sub
        xs = sorted(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
                    for p in polys for a, b in zip(p, p[1:] + p[:1]) if (a[1] <= y) != (b[1] <= y))
        row = out[j // sub]
        for x0, x1 in zip(xs[::2], xs[1::2]):
            for i in range(max(0, int(x0)), min(size, math.ceil(x1))):
                row[i] += max(0.0, min(x1, i + 1) - max(x0, i)) / sub
    return out


def _tile(size):
    r, n = TILE_R, 24
    arc = [(cx + r * math.cos(t), cy + r * math.sin(t)) for cx, cy, a in ((92, 92, 0), (28, 92, 1), (28, 28, 2), (92, 28, 3))
           for t in ((a + i / n) * math.pi / 2 for i in range(n + 1))]
    return _cover([[(x * size / 120, y * size / 120) for x, y in arc]], size)


def render(size, k, rounded):
    """`rounded` : carré arrondi aux coins transparents ; sinon fond plein (iOS, icônes masquables)."""
    x0, y0 = place(k)

    def at(polys):
        return _cover([[((x0 + x * k) * size / 120, (y0 + y * k) * size / 120) for x, y in p] for p in polys], size)
    ink, dot, tile = at(B_POINTS), at(DOT_POINTS), _tile(size) if rounded else None
    bg, fg, pt = _rgb(TILE), _rgb(INK), _rgb(DOT)
    raw = bytearray()
    for j in range(size):
        raw.append(0)
        for i in range(size):
            a, b = min(1.0, ink[j][i]), min(1.0, dot[j][i])
            raw += bytes(round(bg[n] * (1 - a - b) + fg[n] * a + pt[n] * b) for n in range(3))
            raw.append(round(255 * min(1.0, tile[j][i])) if tile else 255)

    def chunk(t, data):
        return struct.pack(">I", len(data)) + t + data + struct.pack(">I", zlib.crc32(t + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


if __name__ == "__main__":
    (STATIC / "logo.svg").write_text(svg(FULL))
    (STATIC / "favicon.svg").write_text(svg(BOLD))
    for name, size, k, rounded in (("icone-192.png", 192, FULL, True), ("icone-512.png", 512, FULL, True),
                                   ("icone-masquable-512.png", 512, MASK, False), ("apple-touch-icon.png", 180, FULL, False),
                                   ("icone-32.png", 32, BOLD, True)):
        (STATIC / name).write_bytes(render(size, k, rounded))
        print("ok", name)
