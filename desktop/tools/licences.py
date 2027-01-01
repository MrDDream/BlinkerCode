#!/usr/bin/env python3
"""Licences des composants livrés dans l'application : ui/licences.txt, à refaire quand Cargo.lock ou ../static/vendor change.

    python3 tools/licences.py            # écrit
    python3 tools/licences.py --verifie  # échoue si le fichier n'est plus à jour"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
STATIC = HERE.parent / "static"
OUT = HERE / "ui/licences.txt"
CACHE = Path.home() / ".cache/blinkercode-desktop"
TARGETS = ("x86_64-pc-windows-msvc", "x86_64-unknown-linux-gnu")  # une seule liste pour les deux applications
FILE = re.compile(r"^(licen[cs]e|copying|notice|unlicense|copyright)([-_. ].*)?$", re.I)


def mark():
    """Ce dont dépend la liste."""
    lock = re.sub(r'(name = "blinkercode-[a-z]+"\nversion = )"[^"]*"', r"\1", (HERE / "Cargo.lock").read_text())  # sans notre propre version
    h = hashlib.sha256(lock.encode())
    h.update((STATIC / "vendor/VERSIONS.json").read_bytes())
    return h.hexdigest()[:16]


def crates():
    found = {}
    for target in TARGETS:
        found |= {(c[0], c[1]): c for c in _crates(target)}
    return [found[k] for k in sorted(found)]


def _crates(target):
    meta = json.loads(subprocess.run([HERE / "tools/dk", "cargo", "metadata", "--format-version", "1", "--locked", "--filter-platform", target], capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL).stdout)
    by, nodes = {p["id"]: p for p in meta["packages"]}, {n["id"]: n for n in meta["resolve"]["nodes"]}
    todo, seen = [i for i in meta["workspace_members"]], set()
    while todo:
        i = todo.pop()
        if i in seen:
            continue
        seen.add(i)
        todo += [d["pkg"] for d in nodes[i]["deps"] if any(k["kind"] is None for k in d["dep_kinds"])]  # ni essais, ni fabrication
    for i in sorted(seen - set(meta["workspace_members"]), key=lambda i: by[i]["name"]):
        p = by[i]
        folder = Path(p["manifest_path"].replace("/cache/", f"{CACHE}/", 1)).parent
        texts = [f.read_text(errors="replace") for f in sorted(folder.iterdir()) if f.is_file() and FILE.match(f.name)]
        yield p["name"], p["version"], p["license"] or "?", p["repository"] or f"https://crates.io/crates/{p['name']}", texts, p["authors"]


def web():
    for f in sorted([*STATIC.glob("fonts/*LICENSE*"), *STATIC.glob("vendor/**/*")]):
        if f.is_file() and (FILE.match(f.name) or "LICENSE" in f.name or f.parent.name == "licenses"):
            name = f.name.split("-LICENSE")[0] if f.parent.name == "fonts" else f.stem if f.parent.name == "licenses" else "/".join(f.relative_to(STATIC / "vendor").parts[:-1])
            yield name, "", "", "", [f.read_text(errors="replace")], []
    yield next(STATIC.glob("vendor/qrcode-generator@*")).name, "", "MIT", "https://github.com/kazuhikoarase/qrcode-generator", [], ["Kazuhiko Arase"]
    # Lié dans le programme par webview2-com-sys
    yield "WebView2 Loader", "", "BSD-3-Clause", "https://www.nuget.org/packages/Microsoft.Web.WebView2", [], ["Copyright (C) Microsoft Corporation"]


def main():
    head = f"# {mark()}"
    if "--verifie" in sys.argv:
        ok = OUT.is_file() and OUT.read_text().splitlines()[0] == head
        print("licences à jour" if ok else "licences à refaire : python3 tools/licences.py")
        return not ok
    listing, texts, bare = [], {}, []
    for name, version, kind, url, found, authors in [*web(), *crates()]:
        listing.append(" ".join(x for x in (name, version, f"({kind})" if kind else "", url) if x))
        for text in found:
            text = re.sub(r"[ \t]+\n", "\n", text.replace("\r\n", "\n")).strip()
            texts.setdefault(re.sub(r"\s+", " ", text), (text, []))[1].append(f"{name} {version}".strip())
        if not found:
            bare.append(f"{name} {version} : {kind}{', ' + ', '.join(re.sub(' *<[^>]*>', '', a) for a in authors) if authors else ''}")
    line = "\n\n" + "=" * 78 + "\n"
    out = [head, "", "BlinkerCode uses the following components. Each one stays under its own licence; the source of each is at the address given.", "", *listing]
    if bare:
        out += ["", "These come without a licence file. Their licence is named here; the same text is given below for another component:", *bare]
    body = "\n".join(out) + "".join(f"{line}{', '.join(sorted(set(who)))}\n\n{text}" for text, who in sorted(texts.values(), key=lambda x: x[1][0].lower()))
    OUT.write_text(body + "\n")
    print(f"{len(listing)} composants, {len(texts)} textes, {len(bare)} sans fichier, {OUT.stat().st_size // 1024} Ko")
    for b in bare:
        print("  ", b)
    return 0


if __name__ == "__main__":
    sys.exit(main())
