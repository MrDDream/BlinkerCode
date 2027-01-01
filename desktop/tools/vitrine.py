#!/usr/bin/env python3
"""Images de l'application Windows pour le site et le README, avec des projets inventés : ../site/assets/windows-*.webp.

    CHROME=… python3 tools/vitrine.py [dossier]"""
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from isole import REPO, TALKS, desktop, isolated  # noqa: E402
import screens  # noqa: E402

SID = "00000000-0000-4000-8000-00000000000"
FILES = {
    "atlas": {"package.json": '{"name":"atlas","dependencies":{"react":"19.0.0","typescript":"5.9.0"}}\n', "tsconfig.json": "{}\n", "src/orders.ts": "export const orders = [];\n", "README.md": "# Atlas\n\nOrder tracking for small shops.\n"},
    "ledger-api": {"pyproject.toml": '[project]\nname = "ledger"\ndependencies = ["fastapi"]\n', "app/main.py": "print('ledger')\n"},
    "weather": {"Cargo.toml": '[package]\nname = "weather"\n', "src/main.rs": "fn main() {}\n"},
    "field-notes": {"index.html": "<!doctype html><title>Field notes</title>\n", "style.css": "body{}\n"},
}
ANSWER = """The export is ready. **Orders › Export** now downloads a CSV file that opens cleanly in a spreadsheet.

- `src/export.ts` writes the file, with accents and separators handled
- `src/orders.ts` gets the button and the date filter
- three tests cover an empty list, quotes and large orders

```ts
export function toCsv(rows: Order[]) {
  const head = ['Date', 'Customer', 'Total'];
  return [head, ...rows.map(cells)].map((r) => r.map(quote).join(',')).join('\\r\\n');
}
```

All 42 tests pass. Do you want the same export for invoices?"""
TALK = [("user", "Add a CSV export of the orders, with a date filter. Keep the accents readable in a spreadsheet."), ("assistant", ANSWER),
        ("user", "Yes, and name the file after the month."),
        ("assistant", "Done: invoices use the same export, and files are named `invoices-2026-12.csv`. I also added a test for the month in the name.\n\nNothing is committed yet. The changes are in the **Git** panel, ready for you to read.")]
ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="16" fill="{}"/><g fill="none" stroke="#fff" stroke-width="5" stroke-linejoin="round" stroke-linecap="round">{}</g></svg>'
ICONS = {"atlas": ("#0b7a5e", '<path d="M32 13 50 49H14z"/>'), "ledger-api": ("#0061a4", '<path d="M18 14h28v36H18zM26 25h12M26 34h12"/>'),
         "weather": ("#b3590a", '<circle cx="32" cy="32" r="9"/><path d="M32 11v5M32 48v5M11 32h5M48 32h5"/>'), "field-notes": ("#6750a4", '<path d="M32 18c-5-4-11-5-18-4v32c7-1 13 0 18 4 5-4 11-5 18-4V14c-7-1-13 0-18 4zM32 18v32"/>')}
OLD = [("ledger-api", "Move the nightly job to a queue", 3), ("weather", "Why does the forecast load slowly?", 26), ("field-notes", "Dark theme for the reading page", 50)]


def write(home, folder, sid, rows, hours):
    d = home / ".claude/projects" / "".join(c if c.isalnum() else "-" for c in str(folder))
    d.mkdir(parents=True, exist_ok=True)
    at, out = time.time() - hours * 3600, []
    for i, (role, text) in enumerate(rows):
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(at - 240 * (len(rows) - i)))
        row = {"sessionId": sid, "cwd": str(folder), "timestamp": stamp, "isSidechain": False, "version": "2.1.0", "type": role, "uuid": f"u{i}", "message": {"role": role, "content": text}}
        if role == "user":
            row["origin"] = {"kind": "human"}
        else:
            row["message"] = {"id": f"m{i}", "role": role, "model": "claude-opus-5-6", "usage": {"input_tokens": 900, "output_tokens": 700}, "content": [{"type": "text", "text": text}]}
        out.append(json.dumps(row, separators=(",", ":")))
    f = d / f"{sid}.jsonl"
    f.write_text("\n".join(out) + "\n")
    os.utime(f, (at, at))


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "site/assets"
    out.mkdir(parents=True, exist_ok=True)
    j = json.dumps
    with isolated(lang="en", fake=TALKS) as s, desktop(s.tmp / "pc") as d, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        for name in ("Atlas", "Ledger API", "Weather", "Field notes"):
            s.web.call("POST", "/api/projects", {"name": name, "opts": {"git": True}})
        for slug, files in FILES.items():
            root = s.tmp / "projets" / slug
            for f, text in files.items():
                (root / f).parent.mkdir(parents=True, exist_ok=True)
                (root / f).write_text(text)
            color, shape = ICONS[slug]
            (root / "public").mkdir()
            (root / "public/logo.svg").write_text(ICON.format(color, shape))
            subprocess.run("git add -A && git commit -qm 'First version'", shell=True, cwd=root, env=s.env, check=True)
            s.web.call("POST", f"/api/projects/{slug}/icon", {"path": "public/logo.svg"})
        atlas = s.tmp / "projets/atlas"
        (atlas / "src/export.ts").write_text("export function toCsv(rows) {\n  return rows.join('\\r\\n');\n}\n")
        (atlas / "src/orders.ts").write_text("import { toCsv } from './export';\n\nexport const orders = [];\nexport const download = () => toCsv(orders);\n")
        s.web.call("PUT", "/api/settings", {"display_name": "Alex Martin"})
        write(s.tmp / "home", atlas, SID + "0", TALK, 0.1)
        for i, (slug, title, hours) in enumerate(OLD, 1):
            write(s.tmp / "home", s.tmp / "projets" / slug, SID + str(i), [("user", title), ("assistant", "Done.")], hours)
        (s.tmp / "bin/agy").write_text(TALKS)
        (s.tmp / "bin/agy").chmod(0o755)
        s.web.call("PUT", "/api/settings", {"antigravity_bin": str(s.tmp / "bin/agy")})
        for name, text in (("release", "Prepare a release: notes, version, tag"), ("review", "Read the changes and look for mistakes"), ("test-first", "Write the test before the fix")):
            s.web.call("POST", "/api/skills", {"name": name, "description": text, "body": "x", "all": True})
        for slug, agent in (("ledger-api", "codex"), ("weather", "antigravity")):
            s.web.call("POST", f"/api/projects/{slug}/claude/repo/open?agent={agent}", {"trust": True})
        chrome = screens.Chrome(screens.find_chrome(os.environ.get("CHROME")), profile)
        try:
            for i, theme in enumerate(("light", "dark")):
                screens.SCREENS[theme] = (1280, 800, False, theme, "en")
                tab = screens.Tab(chrome, theme)
                tab("Emulation.setDeviceMetricsOverride", width=1280, height=800, deviceScaleFactor=1.5, mobile=False)
                tab("Page.addScriptToEvaluateOnNewDocument", source=f"localStorage.setItem('blinkercode.lang', 'en'); localStorage.setItem('blinkercode.theme', '{theme}'); localStorage.setItem('blinkercode.panelt', 'git');")
                tab("Page.navigate", url=d + "/")
                if not i:
                    tab.until("!!document.querySelector('#pair')")
                    tab.js(f"fetch('/app/pair', {{ method: 'POST', headers: {{ 'X-BlinkerCode': '1' }}, body: {j(j({'link': s.link(), 'name': 'PC'}))} }}).then((r) => r.json())")
                    s.web.call("POST", f"/api/devices/{s.devices()[0]['id']}/approve", {})
                    s.rights("files", "preview")
                    time.sleep(3)
                    tab("Page.navigate", url=d + "/")
                tab.until("!!document.querySelector('.home #rec a')", 20)
                tab.js(f"location.hash = {j(f'#/conversation/atlas/{SID}0?agent=claude')}")
                if not tab.until("!!document.querySelector('.desk-talk pre') && document.querySelectorAll('#side-agents .ag-row').length === 2", 20):
                    sys.exit("la conversation reste vide")
                tab.js("document.querySelector('#desk-panel [data-p]') || document.querySelector('[data-act=desk-panel]').click()")
                tab.js("[...document.querySelectorAll('#desk-panel [role=tab]')][1]?.click()")
                tab.js("Promise.all([document.fonts.ready, new Promise((r) => setTimeout(r, 1500))]).then(() => 1)")
                def shot(name, tab=tab, theme=theme):
                    data = base64.b64decode(tab("Page.captureScreenshot", format="webp", quality=86)["data"])
                    (out / f"windows-{name}-{theme}.webp").write_bytes(data)
                    print(f"windows-{name}-{theme}.webp", len(data) // 1024, "Ko")
                shot("chat")
                tab.js("location.hash = '#/'")
                if not tab.until("!!document.querySelector('#home-form textarea, .home textarea')", 15):
                    sys.exit("l'accueil reste vide")
                time.sleep(1.5)
                shot("home")
                tab.js("document.querySelector('#home-form textarea, .home textarea').focus()")
                tab("Input.insertText", text="/")
                time.sleep(1.5)
                shot("slash")
        finally:
            chrome.close()


if __name__ == "__main__":
    main()
