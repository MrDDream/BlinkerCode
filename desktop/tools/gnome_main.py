"""Mains et yeux de tools/essai_gnome.py, dans la session GNOME : clavier et souris par Mutter, images et fenêtres par le shell.

Obéit aux lignes de <dossier>/ordres (JSON) et répond dans <dossier>/reponses."""
import json
import subprocess
import sys
import time
from pathlib import Path

import dbus
import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf  # noqa: E402

out = Path(sys.argv[1])
bus = dbus.SessionBus()
shell = dbus.Interface(bus.get_object("org.gnome.Shell", "/org/gnome/Shell"), "org.gnome.Shell")
photo = dbus.Interface(bus.get_object("org.gnome.Shell.Screenshot", "/org/gnome/Shell/Screenshot"), "org.gnome.Shell.Screenshot")
remote = bus.get_object("org.gnome.Mutter.RemoteDesktop", "/org/gnome/Mutter/RemoteDesktop")
hands = dbus.Interface(bus.get_object("org.gnome.Mutter.RemoteDesktop", dbus.Interface(remote, "org.gnome.Mutter.RemoteDesktop").CreateSession()), "org.gnome.Mutter.RemoteDesktop.Session")
hands.Start()
KEYS = {"ctrl": 0xFFE3, "alt": 0xFFE9, "shift": 0xFFE1, "Return": 0xFF0D, "Escape": 0xFF1B, "Tab": 0xFF09, "F4": 0xFFC1, "space": 0x20}


def sym(c):
    return dbus.UInt32(KEYS.get(c) or (ord(c) if ord(c) < 256 else 0x1000000 + ord(c)))


def press(combo):
    keys = [sym(k) for k in combo.split("+")]
    for k in keys:
        hands.NotifyKeyboardKeysym(k, True)
        time.sleep(0.03)
    for k in reversed(keys):
        hands.NotifyKeyboardKeysym(k, False)


def text(t):
    for c in t:
        hands.NotifyKeyboardKeysym(sym(c), True)
        time.sleep(0.008)
        hands.NotifyKeyboardKeysym(sym(c), False)
        time.sleep(0.012)


def move(x, y):
    for _i in range(20):  # la session accélère les gestes : viser d'après la position réelle
        at = js("global.get_pointer().slice(0, 2)")
        if abs(at[0] - x) < 2 and abs(at[1] - y) < 2:
            break
        hands.NotifyPointerMotionRelative((x - at[0]) * 0.8 if abs(x - at[0]) > 3 else float(x - at[0]), (y - at[1]) * 0.8 if abs(y - at[1]) > 3 else float(y - at[1]))
        time.sleep(0.04)
    time.sleep(0.1)
    return js("global.get_pointer().slice(0, 2)")


def click(x, y):
    move(x, y)
    for down in (True, False):
        hands.NotifyPointerButton(0x110, down)
        time.sleep(0.05)


def wheel(n):
    for _i in range(abs(n)):
        hands.NotifyPointerAxisDiscrete(dbus.UInt32(0), dbus.Int32(1 if n > 0 else -1))
        time.sleep(0.01)


def look(name, x, y, w, h):
    """Combien de teintes différentes dans un morceau d'image déjà prise : une seule, il est vide."""
    whole = GdkPixbuf.Pixbuf.new_from_file(str(out / f"{name}.png"))
    data, n, row = whole.read_pixel_bytes().get_data(), whole.get_n_channels(), whole.get_rowstride()
    return len({data[r * row + c * n:r * row + c * n + 3] for r in range(y, y + h, 2) for c in range(x, x + w, 2)})


def js(code):
    ok, r = shell.Eval(code)
    return json.loads(r) if ok and r else (None if ok else str(r))


def order(o):
    what, arg = o[0], o[1:]
    if what == "run":
        return subprocess.Popen(arg[0], shell=True, stdout=open("/tmp/app.log", "a"), stderr=subprocess.STDOUT).pid
    if what == "sh":
        return subprocess.run(arg[0], shell=True, capture_output=True, text=True).stdout.strip()
    if what == "shot":
        return bool(photo.Screenshot(False, False, f"{out}/{arg[0]}.png")[0])
    return {"move": move, "press": press, "text": text, "click": click, "wheel": wheel, "look": look, "js": js}[what](*arg)


# La vue d'ensemble du démarrage retient la souris si on la ferme avant la fin de l'ouverture de session
for _i in range(200):
    if js("!Main.layoutManager._startingUp && Main.overview.visible && !Main.overview.animationInProgress"):
        break
    time.sleep(0.05)
js("Main.overview.hide(); 1")
for _i in range(100):
    if not js("Main.overview.visible"):
        break
    time.sleep(0.05)
time.sleep(0.5)
click(700, 600)  # la souris n'existe pour les programmes qu'après son premier geste
done = 0
(out / "reponses").write_text("")
while True:
    lines = (out / "ordres").read_text().splitlines() if (out / "ordres").exists() else []
    for line in lines[done:]:
        done += 1
        try:
            r = order(json.loads(line))
        except Exception as e:  # noqa: BLE001 — l'essai lit l'erreur
            r = f"erreur : {e}"
        with open(out / "reponses", "a") as f:
            f.write(json.dumps(r) + "\n")
    time.sleep(0.03)
