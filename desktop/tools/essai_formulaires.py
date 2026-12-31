#!/usr/bin/env python3
"""Skills et tâches planifiées : formulaires larges, sans défilement ; import depuis un dépôt ; réglage des IA locales.

    python3 desktop/tools/essai_formulaires.py web|client [dossier des captures]

Les deux parties ne dépendent pas l'une de l'autre : à lancer en même temps."""
import base64
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from isole import PASSWORD, desktop, isolated  # noqa: E402
import screens  # noqa: E402
from skills_ia import TOP, git_server, model_server  # noqa: E402

# Tailles de fenêtre courantes d'un ordinateur (hauteur utile d'un navigateur sur un écran de 1366 × 768 : environ 650)
SIZES = {"petit": (1366, 650), "moyen": (1536, 730), "grand": (1920, 950)}


def main():
    part = sys.argv[1] if len(sys.argv) > 1 else ""
    if part not in ("web", "client"):
        sys.exit(__doc__)
    shots, bad, j = Path(sys.argv[2]) if len(sys.argv) > 2 else None, [], json.dumps
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    def expect(ok, what):
        print(("  ok   " if ok else "  ÉCHEC ") + what, flush=True)
        if not ok:
            bad.append(what)
    with isolated() as s, desktop(s.tmp / "pc") as d, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        for i in range(14):
            s.web.call("POST", "/api/projects", {"name": f"Projet {i + 1}"})
        forge = s.tmp / "forge/outils"
        for n in range(12):
            (forge / f"skills/skill-{n}/scripts").mkdir(parents=True)
            (forge / f"skills/skill-{n}/SKILL.md").write_text(TOP.format(name=f"skill-{n}") + "\n".join(f"Étape {k}" for k in range(60)))
            (forge / f"skills/skill-{n}/scripts/go.sh").write_text("echo ok\n")
        for a in (["init", "-qb", "main"], ["add", "-A"], ["-c", "user.name=T", "-c", "user.email=t@t", "commit", "-qm", "x"]):
            subprocess.run(["git", *a], cwd=forge, check=True)
        repo, models = git_server(forge.parent) + "/outils", model_server([])
        chrome = screens.Chrome(screens.find_chrome(None), profile)
        for k, (w, h) in SIZES.items():
            screens.SCREENS[k] = (w, h, False, "light", "fr")
        screens.SCREENS["tel"] = (412, 860, True, "dark", "fr")

        def look(size, url):
            tab = screens.Tab(chrome, size)
            tab("Network.enable")
            tab("Network.setBypassServiceWorker", bypass=True)
            tab("Page.addScriptToEvaluateOnNewDocument", source=f"localStorage.setItem('blinkercode.lang', 'fr'); localStorage.setItem('blinkercode.theme', {j(screens.SCREENS[size][3])});")
            tab("Page.navigate", url=url)
            return tab

        def shot(tab, name):
            tab.js("Promise.all([document.fonts.ready, new Promise((r) => setTimeout(r, 300))]).then(() => 1)")
            if shots:
                (shots / f"{part}-{name}.png").write_bytes(base64.b64decode(tab("Page.captureScreenshot")["data"]))

        def until(tab, js, what, wait=10):
            ok = tab.until(js, wait)
            expect(ok, what)
            if not ok:
                print("       ", tab.js("location.hash + ' ' + document.body.innerText.slice(-300)"), tab.errors[-2:])
                shot(tab, f"echec-{len(bad)}")

        def click(tab, sel, text=""):
            until(tab, f"(() => {{ const e = [...document.querySelectorAll({j(sel)})].find((x) => x.textContent.includes({j(text)}) && x.getClientRects().length && !x.disabled); if (e) e.click(); return !!e; }})()", f"clic {sel} {text}")

        def fits(tab, what):
            tab.js("new Promise((r) => setTimeout(r, 250))")
            m = tab.js("(() => { const d = document.querySelector('dialog[open]'), f = d.querySelector('form'), b = d.querySelector('.btn.primary').getBoundingClientRect(); return JSON.stringify([d, f].map((e) => e.scrollHeight - e.clientHeight).concat(Math.round(b.bottom - innerHeight), Math.round(d.getBoundingClientRect().width), Math.max(...[...d.querySelectorAll('.fd-col')].map((e) => e.scrollWidth - e.clientWidth)))); })()")
            over = json.loads(m)
            expect(over[0] <= 1 and over[1] <= 1 and over[2] < 0 and over[4] <= 1, f"{what} : tout tient sans défiler {over}")

        def fill(tab, name, text):
            tab.js(f"(() => {{ const e = document.querySelector('dialog[open] [name={name}]'); e.focus(); e.value = {j(text)}; e.dispatchEvent(new Event('input', {{ bubbles: true }})); e.dispatchEvent(new Event('change', {{ bubbles: true }})); }})()")

        def login(tab):
            until(tab, "document.readyState === 'complete' && !!document.querySelector('input[type=password]')", "page de connexion")
            r = tab.js(f"fetch('/api/login', {{ method: 'POST', headers: {{ 'Content-Type': 'application/json', 'X-BlinkerCode': '1' }}, body: {j(j({'password': PASSWORD}))} }}).then((r) => r.status)")
            expect(r == 200, "connexion")
            tab.js("setTimeout(() => location.reload(), 50); window.__old = 1")
            until(tab, "!window.__old && document.readyState === 'complete'", "page rechargée")

        CLOSE = "document.querySelector('dialog[open] [data-close]').click()"
        base = f"http://127.0.0.1:{s.port}" if part == "web" else d
        first = True
        for size in SIZES:
            tab = look(size, base)
            if part == "web":  # chaque fenêtre a ses propres cookies
                login(tab)
            elif first:
                until(tab, "!!document.querySelector('#pair')", "page d'association")
                s.admin()
                tab.js(f"(() => {{ const e = document.querySelector('#pair [name=link]'); e.value = {j(s.desk_link())}; e.dispatchEvent(new Event('input', {{ bubbles: true }})); }})()")
                until(tab, "!document.querySelector('#pair-to').hidden", "lien lu")
                click(tab, "#pair button")
                until(tab, "!!document.querySelector('.pair-code')", "code affiché")
                s.web.call("POST", f"/api/devices/{s.devices()[0]['id']}/approve", {})
                until(tab, "!!document.querySelector('#new-p .ellipsis')", "accueil")
            until(tab, "!!document.querySelector('#main')", f"{size} : page ouverte", 15)
            tab.js("location.hash = '#/skills'")
            click(tab, "[data-act=new]", "Nouveau skill")
            fits(tab, f"{size} : nouveau skill")
            expect(tab.js("[...document.querySelectorAll('dialog[open] .pchecks label')].filter((e) => e.getBoundingClientRect().bottom <= e.parentNode.getBoundingClientRect().bottom + 1).length >= 1"), f"{size} : les projets se voient")
            shot(tab, f"skill-{size}")
            if first:
                click(tab, ".ag-pick label", "Codex")
                click(tab, ".ag-pick label", "Antigravity")
                fill(tab, "name", "relire")
                fill(tab, "description", "Quand on relit du code")
                fill(tab, "body", "Lis tout avant de répondre.")
                click(tab, "dialog[open] .btn.primary")
                until(tab, "document.querySelector('#skills .ag-only')?.textContent.includes('Claude') && !document.querySelector('#skills .ag-only').textContent.includes('Codex')", "skill réservé à Claude, dit dans la liste")
            else:
                tab.js(CLOSE)
            tab.js("location.hash = '#/planifiees'")
            click(tab, "[data-act=new]", "Nouvelle tâche planifiée")
            until(tab, "!!document.querySelector('dialog[open] [name=mode] option')", "formulaire de tâche planifiée")
            fits(tab, f"{size} : tâche planifiée")
            fill(tab, "type", "weekly")
            fits(tab, f"{size} : tâche planifiée, certains jours")
            shot(tab, f"tache-{size}")
            tab.js(CLOSE)
            first = False
        tab.js("location.hash = '#/skills'")
        click(tab, "[data-act=import]")
        fill(tab, "text", f"$ claude plugin marketplace add {repo}\ncodex plugin marketplace add {repo}")
        click(tab, "dialog[open] .btn.primary")
        until(tab, "document.querySelectorAll('dialog[open] .im-row').length === 12 && document.querySelector('.im-view pre')?.textContent.includes('Étape 59')", "contenu du dépôt montré avant l'import")
        fits(tab, "import")
        click(tab, ".im-row .asbtn", "skill-3")
        expect(tab.js("[...document.querySelectorAll('dialog[open] [name=agent]:checked')].map((e) => e.value).join()") == "claude,codex", "les IA nommées par les commandes sont choisies")
        click(tab, "#im-all")
        until(tab, "document.querySelector('#im-n').textContent.startsWith('12 ')", "tout coché d'un coup")
        click(tab, "#im-all")
        tab.js("document.querySelectorAll('.im-row .chk')[2].click(); document.querySelectorAll('.im-row .chk')[3].click(); document.querySelector('dialog[open] [name=all]').click()")
        shot(tab, "import")
        click(tab, "dialog[open] .btn.primary")
        until(tab, "!document.querySelector('dialog[open]') && document.querySelectorAll('#skills .srow').length === 3", "deux skills importés")
        shot(tab, "liste")
        rows = "[...document.querySelectorAll('%s .srow b')].map((e) => e.textContent).join()"
        fill_q = lambda q: tab.js(f"(() => {{ const e = document.querySelector('[data-qf]'); e.value = {j(q)}; e.dispatchEvent(new Event('input', {{ bubbles: true }})); }})()")  # noqa: E731
        fill_q("RELÍT code")
        until(tab, f"{rows % '#skills'} === 'relire'", "filtre des skills : par usage, sans accents")
        fill_q("")
        click(tab, ".qf [data-qp=codex]")
        until(tab, f"{rows % '#skills'} === 'skill-10,skill-11'", "filtre des skills : ceux d'une IA")
        fill_q("rien de tel")
        until(tab, "document.querySelector('#skills').textContent.includes('Rien ne correspond')", "filtre vide : dit")
        for n, on in (("Sauvegarde", True), ("Résumé", False)):
            s.web.call("POST", "/api/schedules", {"kind": "command", "title": n, "text": f"echo {n}", "when": {"type": "daily", "time": "09:00"}, "tz": "Europe/Paris", "enabled": on})
        tab.js("location.hash = '#/planifiees'")
        until(tab, "document.querySelectorAll('#scheds .srow').length === 2", "deux tâches planifiées")
        click(tab, ".qf [data-qp=off]")
        until(tab, f"{rows % '#scheds'} === 'Résumé'", "filtre des tâches : en pause")
        click(tab, ".qf [data-qp='']")
        fill_q("resume")
        until(tab, f"{rows % '#scheds'} === 'Résumé'", "filtre des tâches : par nom")
        fill_q("")
        shot(tab, "taches")
        if part == "web":
            tab.js("location.hash = '#/parametres'")
            until(tab, "!!document.querySelector('.agcard[data-ag=local]')", "réglage des IA locales")
            tab.js("document.querySelector('.agcard[data-ag=local]').open = true")
            tab.js(f"(() => {{ const e = document.querySelector('[name=local_ai_url]'); e.value = {j(models)}; }})()")
            click(tab, "[data-act=lai-test]")
            until(tab, "document.querySelector('#lai-list').textContent.includes('qwen3-coder:30b') && [...document.querySelectorAll('#lai-list img')].map((e) => e.src.split('/').pop() + (e.naturalWidth > 0)).join() === 'mistral.svgtrue,qwen.svgtrue'", "modèles locaux trouvés, chacun avec son logo")
            tab.js("document.querySelector('.agcard[data-ag=local]').scrollIntoView({ block: 'center' })")
            shot(tab, "ia-locale")
            tab.js("import('/ui/agents.js').then(async (m) => { await m.loadAgents(true); m.pickModel(document.querySelector('[data-act=lai-test]'), 'codex', '', () => {}); return 1; })")
            until(tab, "[...document.querySelectorAll('.mpop img')].map((e) => e.src.split('/').pop()).join() === 'mistral.svg,qwen.svg'", "choix du modèle : les modèles locaux et leurs logos")
            names = ["unsloth/Llama-3.3-70B", "deepseek-r1-distill-qwen", "gemma3:27b", "gpt-oss:120b", "phi-4", "glm-4.7", "kimi-k2", "granite4", "nemotron-3", "command-r", "minimax-m2", "mon-modele"]
            got = tab.js(f"import('/ui/agents.js').then((m) => {j(names)}.map((n) => (m.modelLogo(n).match(/model\\/(\\w+)/) || [0, '-'])[1]).join())")
            expect(got == "llama,deepseek,gemma,openai,phi,glm,kimi,granite,nemotron,cohere,minimax,-", f"famille reconnue d'après le nom {got}")
            tab.js(f"import('/ui/agents.js').then((m) => {{ document.querySelector('#lai-list').innerHTML = {j(names)}.map((n) => `<span class=\"tchip\">${{m.modelLogo(n, 18)}}${{n}}</span>`).join(''); return 1; }})")
            shot(tab, "logos")
            tel = look("tel", base)
            login(tel)
            until(tel, "!!document.querySelector('#main')", "téléphone : page ouverte", 15)
            tel.js("location.hash = '#/skills'")
            click(tel, "[data-act=new]", "Nouveau skill")
            expect(tel.js("(() => { const f = document.querySelector('dialog[open] form'); return f.scrollWidth <= f.clientWidth + 1 && getComputedStyle(document.querySelector('.fd-cols')).gridTemplateColumns.split(' ').length === 1; })()"), "téléphone : une colonne, rien ne dépasse")
            shot(tel, "tel-skill")
        chrome.close() if hasattr(chrome, "close") else None
    print("\nTout est OK" if not bad else f"\n{len(bad)} échec(s) : " + " ; ".join(bad))
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
