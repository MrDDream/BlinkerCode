#!/usr/bin/env python3
"""Liens de téléchargement du site : la bonne release, le bon fichier, et rien de cassé si un fichier manque."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import downloads  # noqa: E402


def rel(v, *names, **more):
    return {"draft": False, "prerelease": False, "assets": [{"name": n, "size": 6_659_282, "browser_download_url": f"{downloads.REPO}/releases/download/v{v}/{n}"} for n in names], **more}


def both(v):
    return f"BlinkerCode-Linux-v{v}.deb", f"BlinkerCode-Linux-v{v}.deb.sig", f"BlinkerCode-Linux-v{v}.rpm", f"BlinkerCode-Android-v{v}.apk", f"BlinkerCode-Windows-v{v}.exe", f"BlinkerCode-Windows-v{v}.exe.sig"


old, new = rel("0.9.0", *both("0.9.0")), rel("0.10.0", *both("0.10.0"))
got = downloads.pick([old, new])
assert {s: f[0] for s, f in got.items()} == {"android": "0.10.0", "windows": "0.10.0", "deb": "0.10.0", "rpm": "0.10.0"}, got
assert got["windows"][1].endswith("/v0.10.0/BlinkerCode-Windows-v0.10.0.exe")
# Release sans installeur, brouillon ou préversion : le fichier d'avant reste proposé
assert downloads.pick([rel("0.11.0", "BlinkerCode-Android-v0.11.0.apk"), new])["windows"][0] == "0.10.0"
for flag in ("draft", "prerelease"):
    assert downloads.pick([rel("0.11.0", *both("0.11.0"), **{flag: True}), new])["android"][0] == "0.10.0"
for bad in ([], [rel("1.0.0")], [rel("1.0.0", "BlinkerCode-Windows-v1.0.0.exe.sig", "autre.apk")]):
    try:
        downloads.pick(bad)
    except ValueError:
        continue
    raise AssertionError(bad)

home = (ROOT / "site/index.html").read_text(encoding="utf-8")
page = downloads.fill(home, got)
assert "releases/latest" not in page and "<!--file:" not in page
assert page.count(got["windows"][1]) == home.count('data-file="windows"') == 2 and page.count(got["android"][1]) == home.count('data-file="android"') == 2
assert page.count(got["deb"][1]) == home.count('data-file="deb"') == 2 and page.count(got["rpm"][1]) == home.count('data-file="rpm"') == 1
# Avant la première release avec les paquets Linux : le site se fait quand même, et ces boutons mènent aux releases
before = downloads.pick([rel("0.9.0", *[n for n in both("0.9.0") if "Linux" not in n])])
assert set(before) == {"android", "windows"}
early = downloads.fill(home, before)
assert "<!--file:" not in early and early.count("releases/latest") == 3
assert "Version 0.10.0, 6.7 MB. " in page and "Version 0.10.0, 6,7 Mo. " in page
assert f'content="0; url={got["android"][1]}"' in downloads.page("android", got["android"][1])
print("ok : téléchargements du site")
