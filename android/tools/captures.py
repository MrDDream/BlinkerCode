#!/usr/bin/env python3
"""Images de l'application Android pour le site et le README, avec des projets inventés : ../site/assets/android-*.webp.

    python3 tools/captures.py <n° de série de l'émulateur> [dossier]

L'émulateur doit déjà tourner (emulator -avd … -read-only -port 5590 : emulator-5590). La vraie application, compilée par
« gradlew :app:assembleDebug », y est reliée à un serveur jetable. Un Chrome (CHROME=…) convertit les captures en WebP."""
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SDK = Path(os.environ.get("ANDROID_HOME") or Path.home() / "Android/Sdk")  # avant isole, qui change de dossier personnel
sys.path.insert(0, str(REPO / "desktop/tools"))
from isole import isolated  # noqa: E402
from vitrine import ANSWER, FILES, ICON, ICONS, OLD, SID, write  # noqa: E402
import screens  # noqa: E402

SERIAL, SIZE, DENSITY = sys.argv[1] if len(sys.argv) > 1 else "", (1080, 2340), 440
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else REPO / "site/assets"
# Le faux agent des essais, en anglais et avec une commande plausible
ENGLISH = [("   rm -rf build && npm run build", "   npm run deploy -- --env staging"), ("   Refait la version de production", "   Deploy the current branch to staging"),
           ('"commande" in text', '"staging" in text'), ('"questions" in text', '"invoices" in text'), ('"plan" in text', '"Plan" in text'),
           ("Quel format pour l'export ?", "Which format for the invoices?"), ("Lisible dans un tableur", "Opens in a spreadsheet"), ("Pour un autre programme", "For another program"),
           ("Quelles colonnes garder ?", "Which columns should I keep?"), ("Colonnes", "Columns"), ('"Client"', '"Customer"')]
LONG = time.time() + 86400


def adb(*a, raw=False):
    return subprocess.run([str(SDK / "platform-tools/adb"), "-s", SERIAL, *a], capture_output=True, text=not raw, timeout=90).stdout


def sh(*a):
    return adb("shell", *a)


def nodes():
    sh("uiautomator", "dump", "/sdcard/u.xml")
    return re.findall(r"<node [^>]*>", sh("cat", "/sdcard/u.xml"))


def center(node):
    x1, y1, x2, y2 = map(int, re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node).groups())
    return str((x1 + x2) // 2), str((y1 + y2) // 2)


def tap(what, tries=15):
    for _i in range(tries):
        for n in nodes():
            if re.search(what, n):
                sh("input", "tap", *center(n))
                time.sleep(1)
                return
        time.sleep(0.6)
    raise SystemExit(f"introuvable : {what}\n" + " | ".join(re.findall(r'(?:text|content-desc)="([^"]+)"', "".join(nodes()))))


def write_text(text):
    tap('class="android.widget.EditText"')
    sh("input", "text", text.replace(" ", "%s").replace("'", ""))
    time.sleep(1)


def fill(s):
    """Projets, conversations et chiffres inventés."""
    for name in ("Atlas", "Ledger API", "Weather", "Field notes"):
        s.web.call("POST", "/api/projects", {"name": name, "opts": {"git": True}})
    for slug, files in FILES.items():
        root = s.tmp / "projets" / slug
        for f, text in files.items():
            (root / f).parent.mkdir(parents=True, exist_ok=True)
            (root / f).write_text(text)
        (root / "public").mkdir()
        (root / "public/logo.svg").write_text(ICON.format(*ICONS[slug]))
        subprocess.run("git add -A && git commit -qm 'First version'", shell=True, cwd=root, env=s.env, check=True)
        s.web.call("POST", f"/api/projects/{slug}/icon", {"path": "public/logo.svg"})
    s.web.call("PUT", "/api/settings", {"display_name": "Alex Martin"})
    for name, text in (("release", "Prepare a release: notes, version, tag"), ("review", "Read the changes and look for mistakes"), ("test-first", "Write the test before the fix")):
        s.web.call("POST", "/api/skills", {"name": name, "description": text, "body": "x", "all": True})
    write(s.tmp / "home", s.tmp / "projets/atlas", SID + "0", [("user", "Add a CSV export of the orders, with a date filter."), ("assistant", ANSWER)], 0.1)
    for i, (slug, title, hours) in enumerate(OLD, 1):
        write(s.tmp / "home", s.tmp / "projets" / slug, SID + str(i), [("user", title), ("assistant", "Done.")], hours)
    d, now = s.tmp / "data/usage", time.time()
    d.mkdir(exist_ok=True)
    (d / "sessions").mkdir()
    (d / f"sessions/{SID}0.json").write_text(json.dumps({"t": LONG, "model": "Opus 5.6", "context": {"used_percentage": 34, "context_window_size": 200000}}))
    limit = lambda used, hours: {"used_percentage": used, "resets_at": now + hours * 3600}  # noqa: E731
    (d / "limits.json").write_text(json.dumps({"t": LONG, "rate_limits": {"five_hour": limit(34, 2.4), "seven_day": limit(52, 70)}}))
    (d / "codex_limits.json").write_text(json.dumps({"t": LONG, "rate_limits": {"plan_type": "plus", "primary": {"used_percent": 18, "window_minutes": 300, "resets_at": now + 12000},
                                                                               "secondary": {"used_percent": 41, "window_minutes": 10080, "resets_at": now + 300000}}}))
    (d / "antigravity_limits.json").write_text(json.dumps({"t": LONG, "rate_limits": {"gemini-5h": {"used_percent": 9, "reset_time": now + 9000}, "gemini-weekly": {"used_percent": 27, "reset_time": now + 400000}}}))


def main():
    shots = {}
    fake = (REPO / "desktop/tools/faux_claude.py").read_text()
    for a, b in ENGLISH:
        assert a in fake, a
        fake = fake.replace(a, b)
    with isolated(lang="en", fake=fake.replace("#!/usr/bin/env python3", "#!" + sys.executable, 1)) as s:
        fill(s)
        (s.tmp / "bin/agy").write_text((s.tmp / "bin/claude").read_text())
        (s.tmp / "bin/agy").chmod(0o755)
        s.web.call("PUT", "/api/settings", {"antigravity_bin": str(s.tmp / "bin/agy")})
        s.web.call("POST", "/api/projects/atlas/claude/repo/resume", {"id": SID + "0"})
        s.web.call("POST", "/api/projects/ledger-api/claude/repo/open?agent=codex", {"trust": True})
        s.web.call("POST", "/api/projects/weather/claude/repo/open?agent=antigravity", {"trust": True})
        adb("reverse", f"tcp:{s.gport}", f"tcp:{s.gport}")
        sh("wm", "size", "{}x{}".format(*SIZE))
        sh("wm", "density", str(DENSITY))
        sh("cmd", "overlay", "enable-exclusive", "--category", "com.android.internal.systemui.navbar.gestural")
        for k, v in (("window_animation_scale", "0"), ("transition_animation_scale", "0"), ("animator_duration_scale", "0")):
            sh("settings", "put", "global", k, v)
        sh("settings", "put", "global", "sysui_demo_allowed", "1")
        for extra in (["enter"], ["clock", "-e", "hhmm", "0930"], ["battery", "-e", "level", "100", "-e", "plugged", "false"], ["network", "-e", "wifi", "show", "-e", "level", "4", "-e", "fully", "true"], ["network", "-e", "mobile", "hide"], ["notifications", "-e", "visible", "false"]):
            sh("am", "broadcast", "-a", "com.android.systemui.demo", "-e", "command", *extra)
        adb("install", "-r", str(next((REPO / "android/app/build/outputs/apk/debug").glob("*.apk"))))
        app = re.search(r"package:(\S*blinkercode\S*)", sh("pm", "list", "packages"))[1]
        sh("pm", "clear", app)
        sh("pm", "grant", app, "android.permission.POST_NOTIFICATIONS")
        sh("am", "start", "-a", "android.intent.action.VIEW", "-d", f"'{s.link()}'", app)
        tap('text="Request access"', 25)
        for _i in range(40):
            if s.devices():
                break
            time.sleep(0.5)
        s.web.call("POST", f"/api/devices/{s.devices()[0]['id']}/approve", {})
        time.sleep(4)

        def shot(name, theme):
            time.sleep(1.5)
            shots[f"android-{name}-{theme}"] = adb("exec-out", "screencap", "-p", raw=True)
            OUT.mkdir(parents=True, exist_ok=True)
            print(name, theme, len(shots[f"android-{name}-{theme}"]) // 1024, "Ko", flush=True)
        try:
            stage(s, app, shot)
        finally:
            convert(shots)


def both(shot, name):  # clair en dernier : la suite repart toujours du même état
    for theme, night in (("dark", "yes"), ("light", "no")):
        sh("cmd", "uimode", "night", night)
        time.sleep(1.5)
        shot(name, theme)


def stage(s, app, shot):
    tap('text="Cancel"')
    write_text("/")
    both(shot, "slash")
    sh("input", "keyevent", "67")
    sh("input", "keyevent", "111")  # le clavier, sans quitter la page
    time.sleep(1)
    tap('content-desc="Usage"|text="Usage"')
    both(shot, "usage")
    tap('content-desc="Conversations"|text="Conversations"')
    both(shot, "sessions")
    tap('text="Atlas"')
    both(shot, "chat")
    s.web.call("POST", "/api/projects/atlas/chat/send", {"text": "Deploy it to staging, please.", "files": [], "key": "k1"})
    time.sleep(6)
    both(shot, "question")


def convert(shots):
    """PNG → WebP par le navigateur : aucun outil de plus à installer."""
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        chrome = screens.Chrome(screens.find_chrome(os.environ.get("CHROME")), profile)
        try:
            screens.SCREENS["x"] = (400, 400, False, "light", "en")
            tab = screens.Tab(chrome, "x")
            for name, png in shots.items():
                url = tab.js("(async () => { const i = new Image(); i.src = 'data:image/png;base64," + base64.b64encode(png).decode() + "'; await i.decode(); const c = document.createElement('canvas');"
                             " c.width = i.width; c.height = i.height; c.getContext('2d').drawImage(i, 0, 0); return c.toDataURL('image/webp', .88); })()")
                (OUT / f"{name}.webp").write_bytes(base64.b64decode(url.split(",", 1)[1]))
        finally:
            chrome.close()


if __name__ == "__main__":
    main()
