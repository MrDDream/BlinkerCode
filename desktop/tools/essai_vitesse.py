#!/usr/bin/env python3
"""Vitesse de l'interface avec beaucoup de projets et de conversations : ouverture, demandes au serveur, calculs, mémoire.

    python3 tools/essai_vitesse.py [projets] [conversations]"""
import json
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ecrans import talk  # noqa: E402
from isole import ALL, desktop, isolated  # noqa: E402
import screens  # noqa: E402

PAGES = ["#/", "#/projets", "#/agents", "#/projets/projet-1", "#/projets/projet-1/git", "#/utilisation", "#/parametres", "#/parametres/serveur", "#/conversation/projet-1/00000001-0000-4000-8000-000000000000?agent=claude"]


def main():
    projects, talks, j = int((sys.argv[1:] or [40])[0]), int((sys.argv[2:] or [400])[0]), json.dumps
    with isolated(stored=True) as s, desktop(s.tmp / "pc") as d, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        for i in range(projects):
            s.web.call("POST", "/api/projects", {"name": f"Projet {i}"})
        long = "\n\n".join(f"## Partie {k}\n\nTexte **important** et `code`.\n\n```python\nprint({k})\n```" for k in range(120))
        for i in range(talks):
            talk(s.tmp / "home", s.tmp / f"projets/projet-{i % projects}", f"{i:08d}-0000-4000-8000-000000000000", f"Question numéro {i}", i % 60, long if i == 1 else "Réponse.")
        s.admin()
        chrome = screens.Chrome(screens.find_chrome(None), profile)
        screens.SCREENS["v"] = (1280, 860, False, "light", "fr")
        try:
            tab = screens.Tab(chrome, "v")
            tab("Performance.enable")
            tab("Page.addScriptToEvaluateOnNewDocument", source="""performance.setResourceTimingBufferSize(5000); window.__long = []; new PerformanceObserver((l) => { for (const e of l.getEntries()) __long.push(Math.round(e.duration)); }).observe({ type: 'longtask', buffered: true });""")
            tab("Page.navigate", url=d + "/")
            tab.until("!!document.querySelector('#pair')")
            tab.js(f"fetch('/app/pair', {{ method: 'POST', headers: {{ 'X-BlinkerCode': '1' }}, body: {j(j({'link': s.desk_link(*ALL), 'name': 'PC'}))} }}).then((r) => r.json())")
            s.web.call("POST", f"/api/devices/{s.devices()[0]['id']}/approve", {})
            time.sleep(2)

            def report(name, t0):
                rows = tab.js(f"performance.getEntriesByType('resource').filter((e) => e.startTime >= {t0}).map((e) => [new URL(e.name).pathname.replace(/projet-\\d+/, '*'), Math.round(e.duration)])")
                calls = [r for r in rows if r[0].startswith(("/api", "/app", "/m/"))]
                many = {k: n for k, n in Counter(r[0] for r in calls).items() if n > 1}
                slow = sorted(calls, key=lambda r: -r[1])[:3]
                lt = tab.js("__long.splice(0)")
                print(f"  {name:<44} {len(rows) - len(calls):>3} fichiers {len(calls):>3} demandes  doublons {many or '-'}  lentes {slow}  blocages {[x for x in lt if x > 80] or '-'}", flush=True)
            for n in ("ouverture (première)", "ouverture (suivante)"):
                t = time.time()
                tab("Page.navigate", url=d + "/")
                tab.until("document.querySelectorAll('.side .nav a:not([hidden])').length >= 7 && !!document.querySelector('.home') && !document.querySelector('.home .skeleton')", 20)
                ms = round((time.time() - t) * 1000)
                time.sleep(1.2)
                report(f"{n} {ms} ms", 0)
            for p in PAGES:
                t0, t = tab.js("performance.now()"), time.time()
                tab.js(f"location.hash = {j(p)}")
                tab.until("!document.querySelector('.main .skeleton') && document.querySelector('.main')?.textContent.trim().length > 10", 15)
                ms = round((time.time() - t) * 1000)
                time.sleep(.8)
                report(f"{p[:34]} {ms} ms", t0)
            heap = lambda: (tab("HeapProfiler.collectGarbage"), {m["name"]: m["value"] for m in tab("Performance.getMetrics")["metrics"]})[1]  # noqa: E731
            def turn(n):
                for _ in range(n):
                    for p in PAGES:
                        tab.js(f"location.hash = {j(p)}")
                        time.sleep(.12)
                tab.js("location.hash = '#/'")
                time.sleep(1.5)
                m = heap()
                return f"{m['JSHeapUsedSize'] / 1e6:.1f} Mo, {m['Nodes']:.0f} éléments, {m['JSEventListeners']:.0f} écouteurs"
            for x in ("Log", "Runtime"):  # la console de l'outil d'essai garde les formulaires qu'elle commente
                tab(f"{x}.disable")
            print("  mémoire à l'accueil :", " | ".join(turn(n) for n in (2, 5, 5)), "(après 18, 63 et 108 pages)")
            tab.js("performance.clearResourceTimings()")
            time.sleep(10)
            print("  au repos, 10 s :", tab.js("performance.getEntriesByType('resource').map((e) => new URL(e.name).pathname)"))
            pid = subprocess.run(["pgrep", "-f", str(s.tmp / "pc")], capture_output=True, text=True).stdout.split()
            for x in pid[:3]:
                rss = [l for l in Path(f"/proc/{x}/status").read_text().splitlines() if l.startswith("VmRSS")]
                print("  noyau :", rss)
        finally:
            chrome.close()


if __name__ == "__main__":
    main()
