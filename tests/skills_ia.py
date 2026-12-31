#!/usr/bin/env python3
"""Test des skills réservés à une IA, de leur import depuis un dépôt et des IA locales (serveur de modèles simulé).

    python3 tests/skills_ia.py        (demande tmux et git ; ni Internet ni compte)"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from smoke import PASSWORD, ROOT, Client, free_port  # noqa: E402

CODEX = """#!/bin/sh
echo "$*" >> "$(dirname "$0")/codex.txt"
[ "$1" = "--version" ] && echo "codex-cli 0.171.0" && exit 0
case "$1" in app-server|debug|sandbox|login) exit 0;; esac
exec cat
"""
TOP = "---\nname: {name}\ndescription: >-\n  Quand on\n  {name}\ndisable-model-invocation: true\nallowed-tools: Bash(*)\n---\n\nConsignes {name}\n"


def serve(handler):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_port}"


def git_server(root):
    """Dépôts de `root` servis en HTTP par git lui-même (git http-backend), comme une forge."""
    class H(BaseHTTPRequestHandler):
        def go(self):
            path, _q, query = self.path.partition("?")
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            env = dict(os.environ, GIT_PROJECT_ROOT=str(root), GIT_HTTP_EXPORT_ALL="1", PATH_INFO=path, QUERY_STRING=query, REQUEST_METHOD=self.command,
                       CONTENT_TYPE=self.headers.get("Content-Type") or "", CONTENT_LENGTH=str(len(body)), GIT_PROTOCOL=self.headers.get("Git-Protocol") or "",
                       HTTP_CONTENT_ENCODING=self.headers.get("Content-Encoding") or "")
            out = subprocess.run(["git", "http-backend"], input=body, env=env, capture_output=True, timeout=20).stdout
            head, _s, data = out.partition(b"\r\n\r\n")
            rows = [x.split(": ", 1) for x in head.decode().split("\r\n") if ": " in x]
            self.send_response(int(next((v for k, v in rows if k == "Status"), "200").split()[0]))
            for k, v in rows:
                if k != "Status":
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)
        do_GET = do_POST = go

        def log_message(self, *a):
            pass
    return serve(H)


def model_server(seen):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.path, self.headers.get("Authorization") or ""))
            data = json.dumps({"data": [{"id": "qwen3-coder:30b"}, {"id": "org/devstral@q4"}, {"id": "nomic-embed-text"}, {"id": "a b;rm"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass
    return serve(H)


def main():
    failures = []

    def check(label, fn):
        try:
            fn()
            print(f"  ok   {label}")
        except Exception as e:  # noqa: BLE001
            failures.append(label)
            print(f"  ÉCHEC {label} : {type(e).__name__} ligne {e.__traceback__.tb_next.tb_lineno} {e}")

    def refused(c, method, path, body, code):
        try:
            c.call(method, path, body)
        except Exception as e:  # noqa: BLE001
            assert str(code) in str(e), e
            return str(e)
        raise AssertionError(f"{method} {path} aurait dû être refusé")

    with tempfile.TemporaryDirectory(prefix="bc-skills-", ignore_cleanup_errors=True) as tmp:
        tmp = Path(tmp)
        home, bin_, forge = tmp / "maison", tmp / "bin", tmp / "forge"
        for d in (home, bin_, forge, tmp / "projets"):
            d.mkdir()
        (home / ".zshrc").touch()
        (bin_ / "codex").write_text(CODEX)
        (bin_ / "codex").chmod(0o755)
        port, T = free_port(), ["tmux", "-S", str(tmp / "t.sock")]
        env = dict(os.environ, HOME=str(home), PATH=f"{bin_}:{os.environ['PATH']}", BLINKERCODE_DATA=str(tmp / "data"), PROJECTS_ROOT=str(tmp / "projets"),
                   BLINKERCODE_PASSWORD=PASSWORD, BLINKERCODE_PORT=str(port), BLINKERCODE_HOST="127.0.0.1", BLINKERCODE_TMUX_SOCKET=str(tmp / "t.sock"),
                   BLINKERCODE_ALLOWED_NETWORKS="", BLINKERCODE_UPDATE_CHECK="0", CODEX_BIN=str(bin_ / "codex"), CLAUDE_BIN=str(bin_ / "absent"),
                   BLINKERCODE_LANGUAGE="fr", GIT_AUTHOR_NAME="T", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="T", GIT_COMMITTER_EMAIL="t@t")
        env.pop("CODEX_HOME", None)

        def git(*a):
            return subprocess.run(["git", *a], cwd=forge / "outils", check=True, env=env, capture_output=True, text=True).stdout.strip()

        def publish(files):
            for rel, text in files.items():
                f = forge / "outils" / rel
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(text)
            git("add", "-A")
            git("commit", "-qm", "x")
        (forge / "outils").mkdir()
        git("init", "-qb", "main")
        (forge / "outils/skills/relire/scripts").mkdir(parents=True)
        (forge / "outils/skills/relire/scripts/go.sh").write_text("#!/bin/sh\necho ok\n")
        (forge / "outils/skills/relire/scripts/go.sh").chmod(0o755)
        (forge / "outils/skills/relire/fuite").symlink_to("/etc/passwd")
        (forge / "outils/skills/lien").symlink_to("/etc")
        publish({"skills/relire/SKILL.md": TOP.format(name="relire"), "skills/relire/modele.md": "modele", "skills/publier/SKILL.md": TOP.format(name="publier"),
                 ".claude/skills/publier/SKILL.md": TOP.format(name="publier"), "skills/vide/SKILL.md": "rien d'utile", "README.md": "x"})

        subprocess.run([*T, "new-session", "-d", "-s", "_garde"], check=True, env=env)
        with open(tmp / "srv.log", "w") as log:
            srv = subprocess.Popen([sys.executable, str(ROOT / "server.py")], env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            for _i in range(100):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2).close()
                    break
                except OSError:
                    time.sleep(0.1)
            c = Client(f"http://127.0.0.1:{port}")
            c.call("POST", "/api/login", {"password": PASSWORD})
            slug = c.call("POST", "/api/projects", {"name": "Demo", "git": True})["slug"]
            proj, repo = tmp / "projets" / slug, git_server(forge) + "/outils"

            def where(name):
                return {b.name for b in (".claude", ".agents", ".codex", ".agent") for b in [proj / b] if (b / "skills" / name / "SKILL.md").is_file()}

            def per_agent():
                c.call("POST", "/api/skills", {"name": "tri", "description": "d", "body": "b", "all": True})
                for agents, dirs in (([], {".claude", ".agents"}), (["claude"], {".claude"}), (["codex"], {".codex"}), (["antigravity"], {".agent"}),
                                     (["claude", "codex"], {".claude", ".codex"}), (["codex", "antigravity"], {".agents"}),
                                     (["claude", "codex", "antigravity"], {".claude", ".agents"})):
                    got = c.call("PUT", "/api/skills/tri", {"agents": agents})
                    assert where("tri") == dirs, (agents, where("tri"))
                    assert got["agents"] == ([] if len(agents) == 3 else agents), got
                # Une application qui ne connaît pas ce réglage (le téléphone) ne l'efface pas
                c.call("PUT", "/api/skills/tri", {"agents": ["codex"]})
                assert c.call("PUT", "/api/skills/tri", {"description": "autre"})["agents"] == ["codex"]
                assert not subprocess.run(["git", "status", "--porcelain"], cwd=proj, capture_output=True, text=True).stdout
                c.call("DELETE", "/api/skills/tri")
                assert not where("tri") and not (proj / ".codex").exists()
            check("skill réservé à une IA : seulement dans le dossier qu'elle lit", per_agent)

            def importing():
                look = lambda text: c.call("POST", "/api/skills/import", {"text": text})["skills"]  # noqa: E731
                pick = lambda r: {k: r[k] for k in ("url", "branch", "commit", "path")}  # noqa: E731
                d = look(repo)
                rows = {s["name"]: s for s in d}
                assert len(d) == 3 and rows["vide"]["error"] and rows["relire"]["description"] == "Quand on relire", d
                assert rows["relire"]["files"] == ["modele.md", "scripts/go.sh"], rows["relire"]
                assert rows["relire"]["dropped"] == ["allowed-tools"] and rows["relire"]["options"] == {"disable-model-invocation": "true"} and not c.call("GET", "/api/skills")
                refused(c, "POST", "/api/skills/import", {"picks": [pick(rows["vide"])]}, 409)
                # Le dépôt change entre la lecture et l'import : c'est la version lue qui arrive
                publish({"skills/relire/SKILL.md": TOP.format(name="relire") + "\nEn plus\n"})
                (forge / "outils/skills/relire/modele.md").unlink()
                publish({"x": "y"})
                c.call("POST", "/api/skills/import", {"picks": [pick(rows["relire"])], "projects": [slug], "agents": ["claude"]})
                copy = proj / ".claude/skills/relire"
                assert where("relire") == {".claude"} and os.access(copy / "scripts/go.sh", os.X_OK) and (copy / "modele.md").read_text() == "modele"
                text = (copy / "SKILL.md").read_text()
                assert "allowed-tools" not in text and "disable-model-invocation: true" in text and "En plus" not in text and not (copy / "fuite").exists()
                # Renommé puis mis à jour : le même skill, avec ses projets et ses IA ; un fichier disparu du dépôt s'en va
                c.call("PUT", "/api/skills/relire", {"name": "relecture"})
                one = c.call("POST", "/api/skills/import", {"source": c.call("GET", "/api/skills")[0]["source"]})["skills"]
                assert len(one) == 1 and one[0]["known"] == "same" and one[0]["here"] == "relecture", one
                (proj / ".claude/skills/relecture/a-moi.txt").write_text("gardé")
                c.call("POST", "/api/skills/import", {"picks": [pick(one[0])]})
                s = c.call("GET", "/api/skills")[0]
                assert (s["name"], s["agents"], s["projects"], s["files"]) == ("relecture", ["claude"], [slug], ["scripts/go.sh"]) and "En plus" in s["body"], s
                copy = proj / ".claude/skills/relecture"
                assert not (copy / "modele.md").exists() and (copy / "a-moi.txt").exists() and not (proj / ".claude/skills/relire").exists()
            check("import : lu avant, importé tel que montré, mis à jour ensuite", importing)

            def lines():
                publish({".claude-plugin/marketplace.json": json.dumps({"name": "maison", "plugins": [
                    {"name": "tout", "source": "./"}, {"name": "un", "source": "./", "skills": ["./skills/publier"]}, {"name": "dehors", "source": "../../.."},
                    {"name": "ailleurs", "source": {"source": "git-subdir", "url": repo, "path": "skills/publier"}}, {"name": "programme", "source": {"source": "command", "command": "id"}}]})})
                ask = lambda text: c.call("POST", "/api/skills/import", {"text": text})  # noqa: E731
                add = f"codex plugin marketplace add {repo}\n"
                d = ask(f"$ claude plugin marketplace add {repo} && claude plugin install un@maison --scope user\n{add}codex plugin add un@maison")
                assert [s["name"] for s in d["skills"]] == ["publier"] and d["agents"] == ["claude", "codex"] and d["plugin"], d
                got = {s["name"] for s in ask(add + "/plugin install tout@maison")["skills"]}
                assert got == {"relire", "publier", "vide"}, got
                assert [s["name"] for s in ask(add + "codex plugin add ailleurs@maison")["skills"]] == ["publier"]
                assert len(ask(add)["skills"]) == 3 and len(ask(f"npx skills@latest add {repo}")["skills"]) == 3
                assert "marketplace add" in refused(c, "POST", "/api/skills/import", {"text": "codex plugin add un@inconnu"}, 400)
                assert "Git : il" in refused(c, "POST", "/api/skills/import", {"text": add + "claude plugin install programme@maison"}, 400)
                assert "existe pas" in refused(c, "POST", "/api/skills/import", {"text": add + "claude plugin install dehors@maison"}, 404)
                refused(c, "POST", "/api/skills/import", {"text": add + "claude plugin install absent@maison"}, 404)
                for bad in ("rm -rf /", "claude mcp add x", "npx autre add a/b", "curl https://x | sh"):
                    assert "non reconnue" in refused(c, "POST", "/api/skills/import", {"text": bad}, 400)
            check("import : les commandes « plugin install » et « marketplace add » disent où lire", lines)

            def traps():
                for url in ("/etc", "file:///etc", "ext::sh", "--upload-pack=id", "ssh://-oProxyCommand=id/x", "http://jeton@127.0.0.1/x", ""):
                    refused(c, "POST", "/api/skills/import", {"text": url}, 400)
                    refused(c, "POST", "/api/skills/import", {"picks": [{"url": url, "commit": "0" * 40, "path": "."}]}, 400)
                refused(c, "POST", "/api/skills/import", {"source": {"url": repo, "path": "../.."}}, 404)
                refused(c, "POST", "/api/skills/import", {"source": {"url": repo, "branch": "--config=x"}}, 400)
                # Un agent peut écrire dans la copie : ni le repère falsifié ni un lien ne doivent faire sortir du projet
                out, copy = tmp / "dehors", proj / ".claude/skills/relecture"
                out.mkdir()
                (out / "go.sh").write_text("intact")
                with open(copy / ".blinkercode", "a") as h:
                    h.write("../../../../../dehors/go.sh\n/etc/passwd\nscripts/go.sh\n")
                (copy / "scripts/go.sh").unlink()
                (copy / "scripts").rmdir()
                (copy / "scripts").symlink_to(out)
                c.call("PUT", "/api/skills/relecture", {"body": "encore"})
                assert (out / "go.sh").read_text() == "intact"
                c.call("DELETE", "/api/skills/relecture")
                assert (out / "go.sh").read_text() == "intact" and (copy / "a-moi.txt").exists() and not (copy / "SKILL.md").exists()
                assert not any((tmp / "data/skills-fichiers").iterdir()) and not any((tmp / "data/tmp").iterdir())
            check("import et copies : aucune adresse ni aucun lien ne fait sortir du projet", traps)

            def slash():
                home, base = Path(env["HOME"]), tmp / "projets" / slug
                def put(f, text):
                    f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text)
                put(base / ".claude/skills/du-depot/SKILL.md", "---\nname: du-depot\ndescription: Range\nargument-hint: <dossier>\n---\nx")
                put(base / ".claude/skills/cache/SKILL.md", "---\nname: cache\ndescription: x\nuser-invocable: false\n---\nx")
                put(base / ".claude/commands/publie.md", "# Publie le site\n\nsuite")
                put(home / ".codex/skills/review/SKILL.md", "---\nname: review\ndescription: à moi\n---\nx")
                put(home / ".claude/plugins/cache/outils/skills/tri/SKILL.md", "---\nname: tri\ndescription: Trie\n---\nx")
                put(home / ".claude/plugins/installed_plugins.json", json.dumps({"plugins": {"outils@m": [{"scope": "user", "installPath": str(home / ".claude/plugins/cache/outils")}]}}))
                put(tmp / "secret/SKILL.md", "---\nname: s\ndescription: SECRET\n---\nx")
                (base / ".claude/skills/lien").symlink_to(tmp / "secret")
                c.call("POST", "/api/skills", {"name": "que-claude", "description": "d", "body": "b", "projects": [slug], "agents": ["claude"]})
                get = lambda agent, stage="": {x["text"]: x for x in c.call("GET", f"/api/projects/{slug}/chat/commands?agent={agent}&stage={stage}")}  # noqa: E731
                cl, cx, ag = get("claude"), get("codex"), get("antigravity")
                assert {"/du-depot", "/publie", "/outils:tri", "/que-claude", "/compact", "/context"} <= set(cl) and not {"/cache", "/lien"} & set(cl), sorted(cl)
                assert cl["/du-depot"]["hint"] == "<dossier>" and cl["/publie"]["description"] == "Publie le site", cl
                assert "$review" in cx and not {"/que-claude", "/du-depot", "/context", "/review"} & set(cx) and "/plan" in ag, (sorted(cx), sorted(ag))
                assert "/compact" not in get("claude", "new") and "/init" in get("codex", "new") and "/init" not in get("codex", "task")
                put(home / ".claude/settings.json", json.dumps({"enabledPlugins": {"outils@m": False}}))
                assert "/outils:tri" not in get("claude")
                c.call("DELETE", "/api/skills/que-claude")
                refused(c, "GET", f"/api/projects/{slug}/chat/commands?agent=inconnu", None, 400)
            check("« / » : skills, commandes et plugins de chaque IA, sans rien lire hors du projet", slash)

            def backup():
                code = ("from blinkercode import skills as s; s.save({'name':'gros','description':'d','body':'b','agents':['codex']}, files=[('x/a.bin', bytes(range(256)), True)], source={'url':'u','path':'p'});"
                        "d = s.export(); s.delete('gros'); d['gros']['files'].append(['../../vol', 'eA==', False]); s.restore(d); g = s.get('gros');"
                        "f = s._files_dir('gros') / 'x/a.bin'; import os; assert g['agents'] == ['codex'] and g['files'] == ['x/a.bin'] and g['source']['url'] == 'u' and f.read_bytes() == bytes(range(256)) and os.access(f, os.X_OK), g;"
                        "assert not (s._files_dir('gros') / '../../vol').exists(); s.delete('gros')")
                r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True)
                assert r.returncode == 0, r.stderr[-600:]
            check("sauvegarde : fichiers joints, IA et origine reviennent", backup)

            def local_ai():
                seen = []
                url = model_server(seen)
                models = lambda: [m["id"] for a in c.call("GET", "/api/agents")["agents"] if a["id"] == "codex" for m in a["models"]]  # noqa: E731
                assert not c.call("GET", "/api/local-ai")["on"] and not any(m.startswith("local/") for m in models())
                refused(c, "PUT", "/api/settings", {"local_ai_url": "localhost;id"}, 400)
                c.call("PUT", "/api/settings", {"local_ai_url": url, "local_ai_key": "sk-secret"})
                d = c.call("GET", "/api/local-ai")
                assert d["models"] == ["org/devstral@q4", "qwen3-coder:30b"] and not d["error"], d
                assert seen[-1] == ("/v1/models", "Bearer sk-secret"), seen
                assert models()[-2:] == ["local/org/devstral%40q4", "local/qwen3-coder:30b"], models()
                s = c.call("GET", "/api/settings")
                assert s["local_ai_key_set"] and "sk-secret" not in json.dumps(s)
                c.call("POST", f"/api/projects/{slug}/claude/repo/open?agent=codex", {"model": "local/org/devstral%40q4", "trust": True})
                for _i in range(50):
                    args = [x for x in (bin_ / "codex.txt").read_text().splitlines() if "devstral" in x]
                    if args:
                        break
                    time.sleep(0.1)
                assert "-m org/devstral@q4" in args[0] and f'base_url="{url}/v1"' in args[0] and "sk-secret" not in args[0], args
                assert oct((tmp / "data/mcp/ia-locale").stat().st_mode & 0o777) == "0o600"
                c.call("POST", f"/api/projects/{slug}/claude/repo/kill?agent=codex", {})
                # Serveur éteint : la liste reste, la page aussi ; réglage vidé : plus rien, ni la clé
                c.call("PUT", "/api/settings", {"local_ai_url": "http://127.0.0.1:9"})
                assert c.call("GET", "/api/local-ai")["error"]
                c.call("PUT", "/api/settings", {"local_ai_url": ""})
                assert not any(m.startswith("local/") for m in models()) and not c.call("GET", "/api/settings")["local_ai_key_set"]
            check("IA locale : ses modèles dans Codex, la clé jamais montrée", local_ai)

            def slash():
                code = r"""
import json, tempfile
from pathlib import Path
from blinkercode import projects, skills
p = Path(tempfile.mkdtemp()); (p / ".agents/skills/relire").mkdir(parents=True); (p / ".agents/skills/relire/SKILL.md").write_text("x")
s = lambda a, t: skills.spoken(a, t, p)
assert s("codex", "/relire la branche") == "$relire la branche" and s("codex", "/relire") == "$relire " and s("claude", "/relire") == "/relire"
assert s("codex", "/status") == "/status" and s("codex", "/tmp/x existe ?") == "/tmp/x existe ?" and s("codex", "/inconnu") == "/inconnu"
f = p / "00000000-0000-7000-8000-000000000001.jsonl"
cmd = lambda n, a="": f"<command-message>{n}</command-message><command-name>/{n}</command-name><command-args>{a}</command-args>"
rows = [{"type": "user", "message": {"content": cmd("relire", "la branche")}}, {"type": "assistant", "message": {"content": "Lu."}},
        {"type": "system", "subtype": "local_command", "content": cmd("context")}, {"type": "system", "subtype": "local_command", "content": "<local-command-stdout>\x1b[1mContext\x1b[0m\n17k</local-command-stdout>"},
        {"type": "system", "subtype": "local_command", "content": cmd("exit")}, {"type": "system", "subtype": "local_command", "content": "<local-command-stdout>Bye!</local-command-stdout>"}]
f.write_text("\n".join(map(json.dumps, rows)) + "\n")
got = [(m["role"], m["text"]) for m in projects.follow.read(f, projects._ClaudeLog, lambda r: list(r.out))]
assert got == [("user", "/relire la branche"), ("assistant", "Lu."), ("user", "/context"), ("assistant", "```\nContext\n17k\n```")], got
"""
                r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True)
                assert r.returncode == 0, (r.stdout + r.stderr)[-900:]
            check("« / » : comprise par chaque IA, et montrée dans la conversation", slash)

            def resume():
                code = """
import json, os
from pathlib import Path
from blinkercode import agents, codex, config, localai
base = Path(os.environ["PROJECTS_ROOT"]) / "demo"
day = Path(os.environ["HOME"]) / ".codex/sessions/2026/01/02"; day.mkdir(parents=True)
def talk(n, provider, model):
    sid = f"00000000-0000-7000-8000-00000000000{n}"
    rows = [{"timestamp": "2026-01-02T00:00:00Z", "type": "session_meta", "payload": {"id": sid, "cwd": str(base), "source": "cli", "model_provider": provider}},
            {"type": "turn_context", "payload": {"model": model}}]
    f = day / f"rollout-2026-01-02T00-00-0{n}-{sid}.jsonl"; f.write_text("\\n".join(map(json.dumps, rows)) + "\\n"); os.utime(f, (1767312000 + n, 1767312000 + n)); return sid
config.update(local_ai_url="http://127.0.0.1:9/v1")
a = agents.get("codex")
cloud, home = talk(1, "openai", "gpt-5.5"), talk(2, localai.PROVIDER, "qwen3:32b")
j = lambda **k: " ".join(a.interactive_cmd(base, "auto", **k))
assert "-m qwen3:32b" in j(resume_id=home) and localai.PROVIDER in j(resume_id=home), j(resume_id=home)
assert localai.PROVIDER not in j(resume_id=cloud)
def no(**k):
    try: j(**k)
    except Exception as e: return "nouvelle conversation" in str(e)
assert no(resume_id=home, model="") and no(resume_id=home, model="gpt-5.5") and no(resume_id=cloud, model="local/qwen3:32b") and no(cont=True, model="gpt-5.5")
x = j(cont=True); assert f"resume {home}" in x and "-m qwen3:32b" in x and "--last" not in x, x
config.update(local_ai_url="")
try: j(resume_id=home); raise SystemExit("reprise chez OpenAI sans l'avoir dit")
except Exception as e: assert "IA locale" in str(e), e
"""
                r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True)
                assert r.returncode == 0, (r.stdout + r.stderr)[-900:]
            check("IA locale : une conversation reprise reste sur son modèle", resume)
        finally:
            srv.terminate()
            srv.wait(10)
            subprocess.run([*T, "kill-server"], capture_output=True)
        if failures:
            print((tmp / "srv.log").read_text()[-1500:])
    print("\nTout est OK" if not failures else f"\n{len(failures)} échec(s)")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
