#!/usr/bin/env python3
"""Test de l'accès mobile : BlinkerCode isolé, vraie passerelle, et un client qui signe comme l'application.

    python3 tests/mobile.py        (demande tmux, git et openssl)"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from smoke import PASSWORD, ROOT, Client, free_port  # noqa: E402

FAKE = """#!/bin/sh
case "$*" in *--output-format*) cat > "$(dirname "$0")/recu.txt"; pwd > "$(dirname "$0")/dossier.txt"; sleep ${FAKE_SLEEP:-0}
echo '{"type":"result","subtype":"success","is_error":false,"result":"relu, rien a dire","num_turns":1,"duration_ms":5}';; *) cat;; esac
"""


SITE = """import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        to = {"/va": "/arrivee?x=1", "/loin": "https://ailleurs.example/"}.get(self.path)
        body = (self.path + " " + (self.headers.get("Cookie") or "")).encode()
        self.send_response(302 if to else 401 if self.path == "/401" else 200)
        if to: self.send_header("Location", to); self.send_header("Set-Cookie", "c=1")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass
HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
"""


class Phone:
    """Ce que fait l'application : clé ECDSA, preuve du secret, session signée requête par requête."""

    def __init__(self, tmp, base, name="Pixel"):
        self.base, self.name = base, name
        self.pem = tmp / f"{secrets.token_hex(4)}.pem"
        subprocess.run(["openssl", "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", self.pem], check=True)
        der = subprocess.run(["openssl", "ec", "-in", self.pem, "-pubout", "-outform", "DER"], capture_output=True).stdout
        self.pub = der[-65:].hex()
        self.id = hashlib.sha256(der[-65:]).hexdigest()[:16]
        self.sid = self.key = None

    def http(self, method, target, body=b"", headers=None, expect=200, raw=False):
        req = urllib.request.Request(self.base + target, data=body or None, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                status, out = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, out = e.code, e.read()
        assert status == expect, f"{method} {target} → {status} (attendu {expect}) {out[:200]!r}"
        return out if raw else (json.loads(out) if out else {})

    def post(self, path, d, expect=200):
        return self.http("POST", path, json.dumps(d).encode(), expect=expect)

    def mac(self, key, *parts):
        return hmac.new(key, "\n".join(parts).encode(), hashlib.sha256)

    def pair(self, link, expect=200, **change):
        s = base64.b32decode(urllib.parse.parse_qs(urllib.parse.urlsplit(link).query)["s"][0])
        self.root = self.mac(s, "helmshell-key", self.pub).digest()
        self.code = f"{int(self.mac(s, 'helmshell-code', self.pub).hexdigest()[:12], 16) % 1_000_000:06d}"
        d = {"pub": self.pub, "name": self.name, "model": "Pixel 9",
             "mac": self.mac(s, "helmshell-pair", self.pub, self.name, "Pixel 9").hexdigest()}
        return self.post("/m/pair", dict(d, **change), expect)

    def sign(self, text):
        f = self.pem.with_suffix(".txt")
        f.write_text(text)
        return subprocess.run(["openssl", "dgst", "-sha256", "-sign", self.pem, f], capture_output=True).stdout

    def login(self, expect=200, nonce=None):
        nonce = nonce or self.post("/m/challenge", {})["nonce"]
        sig = base64.b64encode(self.sign(f"helmshell-session\n{self.id}\n{nonce}")).decode()
        out = self.post("/m/session", {"id": self.id, "nonce": nonce, "sig": sig}, expect)
        if out.get("session"):
            self.sid, self.key = out["session"], self.mac(self.root, "session", nonce).digest()
        return dict(out, nonce=nonce)

    def headers(self, method, target, body=b"", ts=None):
        ts, n = str(ts or int(time.time() * 1000)), secrets.token_hex(12)
        sig = self.mac(self.key, method, target, ts, n, hashlib.sha256(body).hexdigest()).hexdigest()
        return {"X-Helm-Session": self.sid, "X-Helm-Time": ts, "X-Helm-Nonce": n, "X-Helm-Sig": sig}

    def call(self, method, path, d=None, expect=200, body=None, raw=False):
        body = body if body is not None else b"" if d is None else json.dumps(d).encode()
        return self.http(method, "/m" + path, body, self.headers(method, "/m" + path, body), expect, raw)


def main():
    failures = []

    def check(label, fn):
        try:
            fn()
            print(f"  ok   {label}")
        except Exception as e:  # noqa: BLE001
            failures.append(label)
            print(f"  ÉCHEC {label} : {type(e).__name__} {e}")

    with tempfile.TemporaryDirectory(prefix="helm-mob-") as tmp:
        tmp = Path(tmp)
        (tmp / "projets").mkdir()
        (tmp / "bin").mkdir()
        fake = tmp / "bin" / "claude"
        fake.write_text(FAKE)
        fake.chmod(0o755)
        port, gport = free_port(), free_port()
        T = ["tmux", "-S", str(tmp / "tmux.sock")]
        env = dict(os.environ, BLINKERCODE_DATA=str(tmp / "data"), PROJECTS_ROOT=str(tmp / "projets"), BLINKERCODE_PASSWORD=PASSWORD,
                   BLINKERCODE_PORT=str(port), BLINKERCODE_HOST="127.0.0.1", BLINKERCODE_TMUX_SOCKET=str(tmp / "tmux.sock"),
                   BLINKERCODE_ALLOWED_NETWORKS="", BLINKERCODE_UPDATE_CHECK="0", CLAUDE_BIN=str(fake), CODEX_BIN=str(fake),
                   BLINKERCODE_LANGUAGE="fr", GIT_AUTHOR_NAME="T", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="T", GIT_COMMITTER_EMAIL="t@t")
        subprocess.run([*T, "new-session", "-d", "-s", "_garde"], check=True, env=env)
        srv = subprocess.Popen([sys.executable, str(ROOT / "server.py")], env=env, stdout=open(tmp / "srv.log", "w"), stderr=subprocess.STDOUT)
        # La passerelle ne reçoit que le socket : ni le dossier de configuration, ni un secret
        gw = subprocess.Popen([sys.executable, str(ROOT / "gateway.py")], stdout=open(tmp / "gw.log", "w"), stderr=subprocess.STDOUT,
                              env={"PATH": os.environ["PATH"], "BLINKERCODE_MOBILE_SOCKET": str(tmp / "data/mobile/api.sock"),
                                   "BLINKERCODE_GATEWAY_HOST": "127.0.0.1", "BLINKERCODE_GATEWAY_PORT": str(gport)})
        try:
            c, base = Client(f"http://127.0.0.1:{port}"), f"http://127.0.0.1:{gport}"
            for p in (port, gport):
                for _i in range(80):
                    try:
                        socket.create_connection(("127.0.0.1", p), 1).close()
                        break
                    except OSError:
                        time.sleep(0.1)
            for _i in range(200):  # le socket mobile s'ouvre juste après le port web
                with socket.socket(socket.AF_UNIX) as u:
                    if u.connect_ex(str(tmp / "data/mobile/api.sock")) == 0:
                        break
                time.sleep(0.1)
            else:
                raise RuntimeError("le socket mobile ne s'ouvre pas")
            assert gw.poll() is None, "passerelle arrêtée : " + (tmp / "gw.log").read_text()[-300:]
            c.call("POST", "/api/login", {"password": PASSWORD})
            slug = c.call("POST", "/api/projects", {"name": "Demo", "git": True})["slug"]
            proj = tmp / "projets" / slug
            subprocess.run("git init -q . ; echo a > a.txt && git add a.txt && git commit -qm un", shell=True, cwd=proj, env=env, check=True)
            ph = Phone(tmp, base)

            def closed_by_default():
                ph.http("POST", "/m/challenge", b"{}", expect=404)
                c.call("POST", "/api/devices/pair", {}, expect=409)
                c.call("PUT", "/api/devices", {"enabled": True, "url": ""}, expect=400)
                c.call("PUT", "/api/devices", {"enabled": True, "url": base})
            check("désactivé par défaut", closed_by_default)

            def gateway_filter():
                for m, p in (("GET", "/"), ("GET", "/api/me"), ("POST", "/api/login"), ("GET", "/m/api/settings"), ("GET", "/m/api/devices"),
                             ("POST", "/m/api/devices/pair"), ("POST", "/m/api/term"), ("GET", "/m/../api/me"), ("PUT", "/m/api/projects/x/file"),
                             ("GET", "/m/api/projects/%2e%2e/chat"), ("GET", "/static/app.js"), ("GET", "/hook/answer")):
                    ph.http(m, p, b"{}" if m != "GET" else b"", expect=404)
                ph.http("GET", "/m/api/projects", expect=401)
                try:
                    ph.http("POST", "/m/session", b"x" * 1_000_001, expect=413)
                except (urllib.error.URLError, ConnectionError) as e:  # refusé sans lire : la coupure peut arriver avant la réponse
                    assert isinstance(getattr(e, "reason", e), (BrokenPipeError, ConnectionResetError)), e
            check("passerelle : seules les routes de l'application, signature exigée", gateway_filter)

            def pairing():
                other = Phone(tmp, base)
                other.root = b"x" * 32
                assert "gone" not in other.login(expect=401)               # inconnu
                link = c.call("POST", "/api/devices/pair", {})["link"]
                ph.pair(link, expect=403, mac="0" * 64)                    # secret inconnu
                ph.pair(link, expect=403, name="Autre")                    # demande modifiée en route
                ph.pair(link, expect=403, pub="04" + "11" * 64)            # hors de la courbe
                ph.pair(link)
                other.pair(link, expect=403)                               # QR code déjà utilisé
                assert ph.login()["status"] == "pending" and not ph.sid
                d = c.call("GET", "/api/devices")["devices"][0]
                assert d["code"] == ph.code and d["status"] == "pending" and "key" not in d and "pub" not in d, d
                c.call("POST", f"/api/devices/{ph.id}/approve", {})
                nonce = ph.login()["nonce"]
                assert ph.sid
                ph.login(expect=401, nonce=nonce)                          # défi rejoué
                ph.login(expect=401, nonce=nonce[:-1] + ("0" if nonce[-1] != "0" else "1"))
                link = c.call("POST", "/api/devices/pair", {})["link"]
                other.pair(link)
                c.call("POST", f"/api/devices/{other.id}/refuse", {})
                assert other.login(expect=401)["gone"] == other.mac(other.root, "gone").hexdigest(), "le téléphone n'efface sa liaison que sur preuve"
                assert (tmp / "data/devices.json").stat().st_mode & 0o777 == 0o600
            check("ajout d'un appareil : secret, usage unique, code, validation, refus, défi rejoué", pairing)

            def signed():
                assert ph.call("GET", "/api/projects")[0]["slug"] == slug
                # Alertes : sans numéro, seulement le point de départ ; ensuite la réponse attend du nouveau
                a = ph.call("GET", "/api/alerts")
                assert a["last"] > 0 and a["alerts"] == [], a
                t0 = time.time()
                assert ph.call("GET", f"/api/alerts?after={a['last'] + 10**9}&wait=1")["alerts"] == [] and time.time() - t0 >= 1
                # Nouveau projet : dossier vide ou dépôt distant ; le reste (déploiement, agent, chemin local) est ignoré ou refusé
                n = ph.call("POST", "/api/projects", {"name": "Depuis le tél", "source": "modele", "template": "node", "mode": "auto", "opts": {"agent": "claude", "deploy": True}})
                assert n["slug"] == "depuis-le-tel" and not any("Claude Remote" in s["label"] or "application" in s["label"] for s in n["steps"]), n
                for bad in ("/etc", "file:///etc", "ext::sh -c id", "https://a b", "--upload-pack=x"):
                    ph.call("POST", "/api/projects", {"name": "Piège", "source": "git", "repo": bad}, expect=400)
                assert "piege" not in [x["slug"] for x in ph.call("GET", "/api/projects")]
                h = ph.headers("GET", "/m/api/projects")
                ph.http("GET", "/m/api/projects", headers=h)
                ph.http("GET", "/m/api/projects", headers=h, expect=401)       # rejouée
                ph.http("GET", "/m/api/agents", headers=ph.headers("GET", "/m/api/projects"), expect=401)
                body = b'{"text":"a"}'
                t = f"/m/api/projects/{slug}/chat/send"
                ph.http("POST", t, b'{"text":"b"}', headers=ph.headers("POST", t, body), expect=401)
                ph.http("GET", "/m/api/projects", headers=ph.headers("GET", "/m/api/projects", ts=int(time.time() * 1000) - 400_000), expect=401)
                ph.http("GET", "/m/api/projects", headers=ph.headers("GET", "/m/api/projects", ts=int(time.time() * 1000) - 200_000))  # envoi lent
                ph.call("GET", "/api/devices", expect=404)
                for m, p in (("GET", "icon/candidates"), ("PUT", "icon"), ("POST", "icon"), ("DELETE", "icon")):  # logo : en lecture seulement
                    ph.call(m, f"/api/projects/{slug}/{p}", expect=404)
                assert ph.http("GET", f"/m/api/projects/{slug}/icon", expect=401)
                assert set(ph.call("GET", "/api/me")) == {"user", "avatar"}        # pseudo et photo : rien d'autre du compte
                ph.call("GET", "/api/me/avatar", expect=404)
                before = c.call("GET", "/api/settings")
                assert ph.call("PUT", "/api/me", {"display_name": "  Alex\n Martin ", "projects_root": "/", "new_password": "pirate-pirate"})["user"] == "Alex Martin"
                assert c.call("GET", "/api/settings") == {**before, "display_name": "Alex Martin"}
                ph.http("PUT", "/m/api/me", b'{"display_name": "x"}', expect=401)
                ph.call("PUT", "/api/me", {"display_name": before["display_name"]})
                assert ph.call("DELETE", "/api/me/avatar") == {"avatar": 0}
                ph.call("DELETE", "/api/me", expect=404)
            check("requêtes signées : rejeu, chemin, corps et date falsifiés", signed)

            def files():
                data = os.urandom(1_500_000)
                P = f"/api/projects/{slug}/attachments"
                a = ph.call("POST", P, {"name": "../../é vil/ph:oto.png", "size": len(data)})
                assert a["name"] == "ph_oto.png" and a["received"] == 0, a
                U = f"/api/attachments/{a['id']}"
                assert ph.call("PUT", U + "?offset=0", body=data[:900_000])["received"] == 900_000
                assert ph.call("PUT", U + "?offset=0", body=data[:900_000])["received"] == 900_000   # réponse perdue
                ph.call("PUT", U + "?offset=100", body=data[:900_000], expect=409)
                ph.call("GET", U, expect=404)                                                         # incomplet
                assert ph.call("GET", U + "?status=1")["received"] == 900_000
                ph.call("PUT", U + "?offset=900000", body=data[900_000:] + b"x", expect=413)
                assert ph.call("PUT", U + "?offset=900000", body=data[900_000:])["received"] == len(data)
                assert ph.call("GET", U, raw=True) == data
                assert subprocess.run(["git", "status", "--porcelain"], cwd=proj, capture_output=True, text=True).stdout == ""
                ph.call("POST", P, {"name": "x", "size": 60 * 1024 * 1024}, expect=413)
                ph.call("POST", P, {"name": "x", "size": -1}, expect=400)
                subprocess.run([*T, "new-session", "-d", "-s", slug, "-c", str(proj), "cat > recu.txt"], check=True)
                time.sleep(0.4)
                long = "début\nligne 2 \x1b[201~ fin\n" + "é" * 300 + "\nmot" * 1500
                ph.call("POST", f"/api/projects/{slug}/chat/send", {"text": long, "files": [a["id"]]})
                time.sleep(0.5)
                subprocess.run([*T, "send-keys", "-t", f"={slug}:", "C-d"])
                time.sleep(0.4)
                got = (proj / "recu.txt").read_text()
                (proj / "recu.txt").unlink()
                assert "é" * 300 in got and got.count("\nmot") == 1500, len(got)
                assert "ligne 2" in got and "\x1b[201~ fin" not in got and f"- .blinkercode/fichiers/{a['id']}-ph_oto.png" in got, got[-300:]
                sys.path.insert(0, str(ROOT))
                os.environ["BLINKERCODE_DATA"] = str(tmp / "data")
                from blinkercode import attachments
                text, fs = attachments.split("Regarde\n\nFichiers joints (à lire) :\n- .blinkercode/fichiers/" + a["id"] + "-ph_oto.png")
                assert text == "Regarde" and fs[0]["id"] == a["id"] and fs[0]["type"] == "image/png"
                ph.call("POST", f"/api/projects/{slug}/chat/send", {"text": "x", "files": ["0" * 16]}, expect=404)
                ph.call("DELETE", U)
                ph.call("GET", U, expect=404)
                # Un lien symbolique posé dans le dépôt ne doit pas faire écrire ailleurs
                import shutil
                shutil.rmtree(proj / ".blinkercode")
                (tmp / "ailleurs").mkdir()
                (proj / ".blinkercode").symlink_to(tmp / "ailleurs")
                ph.call("POST", P, {"name": "a.txt", "size": 3}, expect=403)
                assert not list((tmp / "ailleurs").iterdir())
                (proj / ".blinkercode").unlink()
            check("fichiers : morceaux, reprise, taille, nom et lien piégés, message long, ignorés par Git", files)

            def wait(did, *states):
                for _i in range(60):
                    d = next(x for x in ph.call("GET", "/api/delegations") if x["id"] == did)
                    if d["status"] in states:
                        return d
                    time.sleep(0.2)
                raise AssertionError(d)

            def by_user():
                d = ph.call("POST", f"/api/projects/{slug}/delegations", {"agent": "claude", "source": "codex", "prompt": "Relis a.txt", "isolated": True})
                assert d["status"] == "running" and d["mode"] == "plan" and d["work_branch"], d
                d = wait(d["id"], "done")
                assert d["result"] == "relu, rien a dire" and (tmp / "bin/recu.txt").read_text() == "Relis a.txt"
                assert "/.branches/" in (tmp / "bin/dossier.txt").read_text()
                ph.call("POST", f"/api/projects/{slug}/delegations", {"agent": "claude", "prompt": ""}, expect=400)
            check("délégation par l'utilisateur, dans une copie isolée", by_user)

            def by_agent():
                from blinkercode import config, delegate
                config._cache = None
                f = delegate.session_file(slug, "codex")
                p = subprocess.Popen([sys.executable, str(ROOT / "blinkercode/delegate_mcp.py"), str(f)], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, text=True, cwd=tmp)

                def rpc(method, **params):
                    p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
                    p.stdin.flush()
                    return json.loads(p.stdout.readline())["result"]

                def tool(name, **a):
                    r = rpc("tools/call", name=name, arguments=a)
                    return r["content"][0]["text"] if r.get("isError") else json.loads(r["content"][0]["text"])
                try:
                    assert rpc("initialize")["serverInfo"]["name"] == "blinkercode"
                    assert [t["name"] for t in rpc("tools/list")["tools"]] == ["delegate_task", "delegation_result"]
                    assert isinstance(tool("delegate_task", agent="codex", prompt="x"), str)      # à soi-même
                    d = tool("delegate_task", agent="claude", prompt="Relis")
                    assert d["status"] == "pending"
                    assert not subprocess.run([*T, "ls"], capture_output=True, text=True).stdout.count("tache-"), "lancée sans accord"
                    item = next(x for x in ph.call("GET", "/api/delegations") if x["id"] == d["id"])
                    assert item["by"] == "agent" and item["modes"] and not any(m["id"] == "full-access" for m in item["modes"])
                    ph.call("POST", f"/api/delegations/{d['id']}/approve", {"mode": "acceptEdits"})
                    ph.call("POST", f"/api/delegations/{d['id']}/approve", {}, expect=409)
                    assert tool("delegation_result", id=d["id"])["result"] == "relu, rien a dire"
                    d2 = tool("delegate_task", agent="claude", prompt="Encore")
                    ph.call("POST", f"/api/delegations/{d2['id']}/refuse", {})
                    assert tool("delegation_result", id=d2["id"])["status"] == "refused"
                    # Demande périmée
                    d3 = tool("delegate_task", agent="claude", prompt="Tard")
                    g = tmp / "data/delegations" / f"{d3['id']}.json"
                    g.write_text(json.dumps(dict(json.loads(g.read_text()), created=time.time() - 4000)))
                    ph.call("POST", f"/api/delegations/{d3['id']}/approve", {}, expect=409)
                    # Fiche falsifiée, ou celle d'une autre conversation
                    info = json.loads(f.read_text())
                    f.write_text(json.dumps(dict(info, who=json.dumps([slug, "antigravity", None]))))
                    assert tool("delegate_task", agent="claude", prompt="x") == "token"
                    f.write_text(json.dumps(info))
                    c.call("PUT", "/api/settings", {"agents_delegate": False})
                    assert "désactivée" in tool("delegate_task", agent="claude", prompt="x")
                finally:
                    p.kill()
            check("délégation demandée par un agent : accord obligatoire, refus, péremption, jeton", by_agent)

            def app_08():
                refus = lambda m, p, d=None, e=404: ph.call(m, p, d, expect=e, raw=True)
                # Partagé avec le web : épingles et messages, jamais l'accueil
                before = c.call("GET", "/api/personal")["home"]
                r = ph.call("PUT", "/api/personal", {"snippets": ["Relis"], "pins": [{"slug": slug, "agent": "claude", "id": "abc", "title": "T"}], "home": [{"id": "todo", "on": False}]})
                assert c.call("GET", "/api/personal")["snippets"] == ["Relis"] and r["pins"][0]["title"] == "T" and r["home"] == before
                # Archives communes : une à la fois d'un téléphone, jamais sa liste entière
                talk = {"slug": slug, "agent": "claude", "id": "range-1", "title": "Rangée"}
                assert [x["id"] for x in ph.call("PUT", "/api/personal", {"archive": talk})["archived"]] == ["range-1"]
                c.call("PUT", "/api/personal", {"archive": {**talk, "id": "range-2"}})
                r = ph.call("PUT", "/api/personal", {"archived": [], "archive": [{**talk, "id": "range-3"}]})
                assert [x["id"] for x in r["archived"]] == ["range-1", "range-2", "range-3"] and r["pins"][0]["title"] == "T", r
                ph.call("PUT", "/api/personal", {"unarchive": {**talk, "id": "range-2"}})
                assert [x["id"] for x in c.call("GET", "/api/personal")["archived"]] == ["range-1", "range-3"]
                refus("PUT", "/api/personal", {"archive": {**talk, "slug": "../x"}}, 400)
                assert "settings" in ph.call("GET", "/api/digest")
                assert len(ph.call("GET", "/api/usage/history?days=7&per=day&tz=UTC")["series"]) == 7
                ph.call("POST", "/api/usage/history", {}, expect=404)
                g = ph.call("PUT", "/api/digest", {"on": True, "time": "07:30", "days": [0, 2], "parts": ["failed"], "tz": "Europe/Paris"})["settings"]
                assert (g["on"], g["time"], g["days"], g["parts"]) == (True, "07:30", [0, 2], ["failed"]), g
                refus("PUT", "/api/digest", {"time": "25:00"}, 400)
                refus("POST", "/api/digest", {})
                ph.call("PUT", "/api/digest", {"on": False})
                refus("GET", "/api/backup/auto")
                ph.call("POST", f"/api/projects/{slug}/chat/handover", {"agent": "codex"}, expect=409)
                # Retour en arrière
                r = ph.call("GET", f"/api/projects/{slug}/points")
                assert r["git"] is True
                refus("DELETE", f"/api/projects/{slug}/points/1234567890123")
                # Comparaison
                v = ph.call("POST", f"/api/projects/{slug}/versus", {"prompt": "Fais mieux", "runs": [{"agent": "claude", "mode": "plan"}, {"agent": "codex", "mode": "read-only"}]})
                assert len(ph.call("GET", f"/api/versus/{v['id']}")["runs"]) == 2 and ph.call("GET", "/api/versus")[0]["id"] == v["id"]
                ph.call("DELETE", f"/api/versus/{v['id']}")
                # Fichiers : fermés par défaut, puis lecture seule, sans les secrets
                fl = f"/api/projects/{slug}"
                refus("GET", fl + "/tree", None, 403)
                refus("GET", fl + "/file?path=a.txt", None, 403)
                rights = lambda *r: c.call("PUT", f"/api/devices/{ph.id}/rights", {"rights": list(r)})
                refus("PUT", f"/api/devices/{ph.id}/rights", {"rights": ["files"]})
                assert next(d for d in rights("files", "settings", "terminal", "x")["devices"] if d["id"] == ph.id)["rights"] == ["files"], "droits de PC donnés à un téléphone"
                (proj / "src").mkdir()
                (proj / "src/a.py").write_text("print('été')\n")
                (proj / "src/b.bin").write_bytes(b"\0\1\2")
                (proj / ".env").write_text("CLE=secret")
                (proj / ".env.example").write_text("CLE=")
                (proj / "src/lien.txt").symlink_to("../.env")
                (proj / "src/dehors.txt").symlink_to("/etc/passwd")
                rows = {e["name"]: e for e in ph.call("GET", fl + "/tree?path=src")["entries"]}
                assert not rows["a.py"]["locked"] and rows["lien.txt"]["locked"] and rows["dehors.txt"]["locked"], rows
                top = {e["name"]: e["locked"] for e in ph.call("GET", fl + "/tree")["entries"]}
                assert top[".env"] and not top[".env.example"] and top.get(".git", True), top
                assert ph.call("GET", fl + "/file?path=src/a.py")["text"] == "print('été')\n"
                assert ph.call("GET", fl + "/file?path=src/b.bin")["binary"] is True
                assert ph.call("GET", fl + "/file?path=src/b.bin&raw=1", raw=True) == b"\0\1\2"
                for bad in (".env", "src/../.env", "src/lien.txt", "src/dehors.txt", ".git/config", "../../etc/passwd", "./.env", "src//..//.env"):
                    for more in ("", "&raw=1"):
                        refus("GET", fl + "/file?path=" + urllib.parse.quote(bad) + more, None, 403)
                refus("GET", fl + "/tree?path=.git", None, 403)
                refus("PUT", fl + "/file?path=src/a.py", {"content": "x"})
                for m, p in (("GET", ""), ("PUT", ""), ("POST", "/fix")):  # l'analyse et sa correction se demandent sur le web
                    refus(m, fl + "/on-fail" + p, None if m == "GET" else {})
                for p in ("mkdir", "newfile", "rename", "delete"):
                    refus("POST", fl + "/" + p, {"path": "src/a.py"})
                refus("GET", fl + "/files")
                # Un .env que Git n'ignore pas : nommé dans les changements, jamais lisible
                assert ".env" in {x["path"] for x in ph.call("GET", fl + "/git")["changes"]}
                refus("GET", fl + "/git/diff?path=.env", None, 403)
                assert "CLE=" in ph.call("GET", fl + "/git/diff?path=.env.example")["diff"]
                assert "CLE=secret" in c.call("GET", fl + "/git/diff?path=.env")["diff"]
                refus("GET", fl + "/chat/file?agent=claude&path=.env", None, 403)
                rights()
                refus("GET", fl + "/file?path=src/a.py", None, 403)
                shutil.rmtree(proj / "src")
                for f in (".env", ".env.example"):
                    (proj / f).unlink()
                # Aperçu : fermé par défaut, puis lecture seule, et seulement les sites du projet
                site = f"/api/projects/{slug}/site"
                for m, p in (("GET", ""), ("POST", ""), ("GET", "/page?t=x"), ("POST", "/server"), ("DELETE", "/server")):
                    refus(m, site + p, None if m == "GET" else {}, 403)
                rights("preview")
                (proj / "index.html").write_text("<h1>Bonjour</h1>")
                (proj / ".secret").write_text("x")
                read = lambda t, path, accept="*/*": ph.call("GET", site + "/page?" + urllib.parse.urlencode({"t": t, "path": path, "accept": accept}), raw=True).split(b"\n", 1)
                t = ph.call("POST", site, {"folder": "."})["token"]
                head, data = read(t, "/")
                assert json.loads(head) == {"status": 200, "type": "text/html"} and data == b"<h1>Bonjour</h1>"
                for bad in ("/.secret", "/../../etc/passwd", "/%2e%2e/%2e%2e/etc/passwd"):
                    assert json.loads(read(t, bad)[0])["status"] == 404 or b"Bonjour" in read(t, bad)[1], bad
                refus("GET", site + "/page?t=faux&path=/", None, 410)
                refus("POST", site, {"port": port}, 403)               # BlinkerCode lui-même, ou un autre service
                web = c.call("POST", site, {"folder": "."})["url"].partition("=")[2]
                refus("GET", site + f"/page?t={web}&path=/", None, 410)   # jeton du web
                sport = free_port()
                (proj / "srv.py").write_text(SITE)
                p = subprocess.Popen([sys.executable, "srv.py", str(sport)], cwd=proj)
                try:
                    for _i in range(50):
                        if any(x["port"] == sport for x in ph.call("GET", site)["here"]):
                            break
                        time.sleep(0.1)
                    t = ph.call("POST", site, {"port": sport})["token"]
                    assert json.loads(read(t, "/401")[0])["status"] == 401, "le refus du site n'est pas celui de l'appareil"
                    assert read(t, "/va", "text/html")[1].count(b'location.replace("/arrivee?x=1")') == 1
                    assert read(t, "/va")[1] == b"/arrivee?x=1 c=1", "redirection suivie, cookie gardé"
                    assert b"ailleurs.example" in read(t, "/loin")[1]
                finally:
                    p.kill()
                    p.wait()
                rights()
                refus("GET", site + f"/page?t={t}&path=/", None, 403)
                for f in ("index.html", ".secret", "srv.py"):
                    (proj / f).unlink()
            check("application 0.8 : préférences partagées, retour, comparaison, aperçu du site fermé par défaut", app_08)

            def revoked_stream():
                got, ended = [], threading.Event()

                def read():
                    req = urllib.request.Request(base + "/m/api/events", headers=ph.headers("GET", "/m/api/events"))
                    try:
                        with urllib.request.urlopen(req, timeout=20) as r:
                            for line in r:
                                got.append(line)
                    except OSError:
                        pass
                    ended.set()
                threading.Thread(target=read, daemon=True).start()
                until = time.time() + 15  # machine chargée : on attend le premier envoi, sans durée fixe
                while not any(b"delegations" in x for x in list(got)) and not ended.is_set() and time.time() < until:
                    time.sleep(0.05)
                assert any(b"delegations" in x for x in got) and not ended.is_set()
                c.call("DELETE", f"/api/devices/{ph.id}")
                assert ended.wait(8), "flux encore ouvert après la révocation"
                ph.call("GET", "/api/projects", expect=401)
                assert ph.login(expect=401)["gone"] == ph.mac(ph.root, "gone").hexdigest()
                assert "gone" not in ph.login(expect=401, nonce="0" * 40)
                c.call("PUT", "/api/devices", {"enabled": False, "url": base})
                ph.http("POST", "/m/challenge", b"{}", expect=404)
            check("révocation immédiate, flux en cours compris", revoked_stream)

            def client_address():
                sys.path.insert(0, str(ROOT))
                import gateway
                assert gateway.client_ip("10.0.1.5", "6.6.6.6, 8.8.8.8, 100.80.1.1") == "8.8.8.8"
                assert gateway.client_ip("10.0.1.5", "") == "10.0.1.5"
                assert gateway.client_ip("10.0.1.5", "192.168.1.4") == "192.168.1.4"
                assert [gateway.public(x) for x in ("192.168.1.4", "100.80.1.1", "8.8.8.8", "?")] == [False, False, True, True]
                assert sum(gateway.take("9.9.9.9") for _i in range(300)) < 150
            check("passerelle : adresse du client et limite de débit", client_address)

            def errors():
                log = (tmp / "srv.log").read_text()
                assert "Traceback" not in log, log[-1500:]
            check("aucune erreur interne", errors)
        finally:
            for p in (gw, srv):
                p.terminate()
                p.wait(10)
            subprocess.run([*T, "kill-server"], capture_output=True)
    print("\nTout est OK" if not failures else f"\n{len(failures)} échec(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
