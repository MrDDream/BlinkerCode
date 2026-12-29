#!/usr/bin/env python3
"""Bibliothèques du navigateur, hébergées par BlinkerCode lui-même (static/vendor/<paquet>@<version>/).

Plus de CDN au chargement : la CSP peut se limiter à 'self', et une compromission de jsDelivr ne touche
plus l'appli. Chaque archive vient du registre npm officiel et son empreinte (dist.integrity, SHA-512)
est vérifiée avant extraction. Pour changer de version : modifier PACKAGES ou EDITOR (de préférence une version
sortie depuis une semaine au moins : une version piégée est en général retirée avant), relancer, puis reporter le
chemin dans le code (static/md.js, static/editor.js, static/ui/term.js ; tests/gardefous.py vérifie qu'ils existent).

    python3 tools/vendor.py
"""
import base64
import hashlib
import io
import json
import re
import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "static" / "vendor"
REGISTRY = "https://registry.npmjs.org/"

# paquet : (version, fichiers ou dossiers gardés, relatifs au paquet)
PACKAGES = {
    "marked": ("18.4.4", ["lib/marked.umd.js", "LICENSE.md"]),
    "dompurify": ("3.5.2", ["dist/purify.min.js", "LICENSE"]),
    "@xterm/xterm": ("6.0.0", ["lib/xterm.js", "css/xterm.css", "LICENSE"]),
    "@xterm/addon-fit": ("0.11.0", ["lib/addon-fit.js", "LICENSE"]),
    "qrcode-generator": ("2.0.4", ["dist/qrcode.js", "LICENSE"]),
}
# Éditeur de code : CodeMirror 6 et ses langages, en modules du navigateur (rien à compiler). Ils se citent par leur nom de
# paquet, que le navigateur ne sait pas lire : on le remplace par le chemin du fichier. Tout va dans un seul dossier au nom
# tiré des versions : deux versions d'un même module ne peuvent pas se mélanger dans le cache du navigateur.
# paquet : (version, fichier d'entrée)
EDITOR = {
    "@codemirror/autocomplete": ("6.20.4", "dist/index.js"),
    "@codemirror/commands": ("6.11.2", "dist/index.js"),
    "@codemirror/lang-angular": ("0.1.4", "dist/index.js"),
    "@codemirror/lang-cpp": ("6.0.3", "dist/index.js"),
    "@codemirror/lang-css": ("6.3.1", "dist/index.js"),
    "@codemirror/lang-go": ("6.0.1", "dist/index.js"),
    "@codemirror/lang-html": ("6.4.12", "dist/index.js"),
    "@codemirror/lang-java": ("6.0.3", "dist/index.js"),
    "@codemirror/lang-javascript": ("6.2.5", "dist/index.js"),
    "@codemirror/lang-jinja": ("6.0.1", "dist/index.js"),
    "@codemirror/lang-json": ("6.0.2", "dist/index.js"),
    "@codemirror/lang-less": ("6.0.2", "dist/index.js"),
    "@codemirror/lang-liquid": ("6.3.4", "dist/index.js"),
    "@codemirror/lang-markdown": ("6.5.3", "dist/index.js"),
    "@codemirror/lang-php": ("6.0.2", "dist/index.js"),
    "@codemirror/lang-python": ("6.2.1", "dist/index.js"),
    "@codemirror/lang-rust": ("6.0.2", "dist/index.js"),
    "@codemirror/lang-sass": ("6.0.2", "dist/index.js"),
    "@codemirror/lang-sql": ("6.10.0", "dist/index.js"),
    "@codemirror/lang-vue": ("0.1.3", "dist/index.js"),
    "@codemirror/lang-wast": ("6.0.2", "dist/index.js"),
    "@codemirror/lang-xml": ("6.1.0", "dist/index.js"),
    "@codemirror/lang-yaml": ("6.1.4", "dist/index.js"),
    "@codemirror/language": ("6.13.1", "dist/index.js"),
    "@codemirror/language-data": ("6.5.2", "dist/index.js"),
    "@codemirror/legacy-modes": ("6.5.5", "mode/"),
    "@codemirror/lint": ("6.9.8", "dist/index.js"),
    "@codemirror/search": ("6.7.3", "dist/index.js"),
    "@codemirror/state": ("6.7.6", "dist/index.js"),
    "@codemirror/streamparser": ("6.0.0", "dist/index.js"),
    "@codemirror/view": ("6.44.4", "dist/index.js"),
    "@lezer/common": ("1.5.7", "dist/index.js"),
    "@lezer/cpp": ("1.1.6", "dist/index.js"),
    "@lezer/css": ("1.3.9", "dist/index.js"),
    "@lezer/go": ("1.0.3", "dist/index.js"),
    "@lezer/highlight": ("1.2.5", "dist/index.js"),
    "@lezer/html": ("1.3.14", "dist/index.js"),
    "@lezer/java": ("1.2.4", "dist/index.js"),
    "@lezer/javascript": ("1.5.8", "dist/index.js"),
    "@lezer/json": ("1.0.3", "dist/index.js"),
    "@lezer/lr": ("1.4.14", "dist/index.js"),
    "@lezer/markdown": ("1.8.3", "dist/index.js"),
    "@lezer/php": ("1.0.6", "dist/index.js"),
    "@lezer/python": ("1.1.22", "dist/index.js"),
    "@lezer/rust": ("1.0.3", "dist/index.js"),
    "@lezer/sass": ("1.1.0", "dist/index.js"),
    "@lezer/xml": ("1.0.7", "dist/index.js"),
    "@lezer/yaml": ("1.1.0", "dist/index.js"),
    "@marijn/find-cluster-break": ("1.0.4", "src/index.js"),
    "crelt": ("1.0.7", "index.js"),
    "style-mod": ("4.1.5", "src/style-mod.js"),
    "w3c-keyname": ("2.2.8", "index.js"),
}
# Polices (licence OFL 1.1), servies par BlinkerCode : aucune page ne prévient Google qu'elle est ouverte.
# paquet : (version, nom, fichier d'origine : suffixe). La version est dans le nom : /fonts est gardé longtemps en cache.
FONTS_DIR = OUT.parent / "fonts"
FONTS = {
    "@fontsource-variable/roboto-flex": ("6.0.1", "RobotoFlex", {f"roboto-flex-{s}-opsz-normal": s for s in ("latin", "latin-ext", "extra")}),
    "@fontsource-variable/roboto-mono": ("6.0.1", "RobotoMono", {f"roboto-mono-{s}-wght-normal": s for s in ("latin", "latin-ext", "extra")}),
    "@fontsource/noto-serif": ("6.0.1", "NotoSerif", {f"noto-serif-{s}-{w}-normal": f"{s}-{w}" for s in ("latin", "latin-ext") for w in (400, 500)}),
}


def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "blinkercode-vendor"}), timeout=60) as r:
        return r.read()


def wanted(rel, keep):
    for k in keep:
        if k.endswith("/") and rel.startswith(k) and rel.endswith((".js", ".css")) and "/test" not in rel:
            return True
        if rel == k:
            return True
    return "/" not in rel and rel.upper().startswith("LICEN")


def archive(name, version):
    """Archive du registre, empreinte vérifiée."""
    meta = json.loads(fetch(f"{REGISTRY}{name.replace('/', '%2F')}/{version}"))
    tgz = fetch(meta["dist"]["tarball"])
    algo, _, b64 = meta["dist"]["integrity"].partition("-")
    if algo != "sha512" or hashlib.sha512(tgz).digest() != base64.b64decode(b64):
        raise SystemExit(f"Empreinte invalide pour {name}@{version} : archive refusée")
    return tgz


def fonts(name, version, label, files):
    for old in FONTS_DIR.glob(f"{label}-*"):
        old.unlink()
    with tarfile.open(fileobj=io.BytesIO(archive(name, version)), mode="r:gz") as tar:
        for src, suffix in files.items():
            (FONTS_DIR / f"{label}-{version}-{suffix}.woff2").write_bytes(tar.extractfile(f"package/files/{src}.woff2").read())
        (FONTS_DIR / f"{label}-LICENSE.txt").write_bytes(tar.extractfile("package/LICENSE").read())
    return len(files)


def vendor(name, version, keep):
    tgz = archive(name, version)
    dest = OUT / f"{name}@{version}"
    if dest.exists():
        shutil.rmtree(dest)
    n = 0
    with tarfile.open(fileobj=io.BytesIO(tgz), mode="r:gz") as tar:
        for m in tar.getmembers():
            if not m.isfile():
                continue
            rel = m.name.split("/", 1)[1] if "/" in m.name else m.name
            if ".." in rel.split("/") or rel.startswith("/") or not wanted(rel, keep):
                continue
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(tar.extractfile(m).read())
            n += 1
    if n == 0:
        raise SystemExit(f"{name}@{version} : aucun fichier extrait")
    return n


def editor():
    """CodeMirror 6 : un fichier par module, dans static/vendor/codemirror6-<empreinte des versions>/."""
    label = "codemirror6-" + hashlib.sha256(json.dumps(EDITOR, sort_keys=True).encode()).hexdigest()[:8]
    dest = OUT / label
    if dest.exists():
        shutil.rmtree(dest)
    files, spec = {}, {}   # chemin -> contenu ; nom cité dans le code -> chemin
    for name, (version, entry) in EDITOR.items():
        with tarfile.open(fileobj=io.BytesIO(archive(name, version)), mode="r:gz") as tar:
            for m in tar.getmembers():
                rel = m.name.split("/", 1)[-1]
                if not m.isfile() or ".." in rel.split("/"):
                    continue
                if rel == entry:
                    out = spec[name] = f"{name}.js"
                elif entry.endswith("/") and re.fullmatch(re.escape(entry) + r"[\w-]+\.js", rel):
                    out = spec[f"{name}/{rel[:-3]}"] = f"{name}/{rel}"
                elif "/" not in rel and rel.upper().startswith("LICEN"):
                    out = f"licenses/{name.replace('/', '-')}.txt"
                else:
                    continue
                files[out] = tar.extractfile(m).read().decode()
    unknown = set()

    def local(path):
        def one(m):
            if m[2].startswith("."):
                return m[0]
            if m[2] not in spec:
                unknown.add(m[2])
                return m[0]
            return f"{m[1]}'{'../' * path.count('/') or './'}{spec[m[2]]}'"
        return one
    for path, text in files.items():
        if path.endswith(".js"):
            text = re.sub(r"""(^\s*(?:import|export)\b[^'"\n]*?\bfrom\s*|^\s*import\s*|\bimport\()['"]([^'"\n]+)['"]""", local(path), text, flags=re.M)
        (dest / path).parent.mkdir(parents=True, exist_ok=True)
        (dest / path).write_text(text)
    if unknown:
        raise SystemExit(f"CodeMirror : modules à ajouter dans EDITOR : {', '.join(sorted(unknown))}")
    print(f"ok {label} : {len(files)} fichier(s), empreintes vérifiées (chemin à reporter dans static/editor.js)")
    return label


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    keep = {f"{n}@{v}" for n, (v, _) in PACKAGES.items()}
    for old in OUT.iterdir():  # anciennes versions
        if old.is_dir() and old.name.startswith("@"):
            for sub in old.iterdir():
                if f"{old.name}/{sub.name}" not in keep:
                    shutil.rmtree(sub)
        elif old.is_dir() and old.name not in keep and not old.name.startswith("codemirror6-"):
            shutil.rmtree(old)
    for name, (version, files) in PACKAGES.items():
        print(f"ok {name}@{version} : {vendor(name, version, files)} fichier(s), empreinte vérifiée")
    label = editor()
    for old in OUT.glob("codemirror6-*"):
        if old.name != label:
            shutil.rmtree(old)
    for name, (version, label, files) in FONTS.items():
        print(f"ok {name}@{version} : {fonts(name, version, label, files)} fichier(s), empreinte vérifiée")
    (OUT / "VERSIONS.json").write_text(json.dumps({n: v for n, (v, _) in {**PACKAGES, **EDITOR}.items()}, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
