#!/usr/bin/env python3
"""Test de l'administration depuis un PC : entrée chiffrée, droits par appareil, serveur sans interface web, commande.

    python3 tests/desk.py        (demande tmux, git et openssl)"""
import base64
import hashlib
import getpass
import json
import os
import pty
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mobile import Phone  # noqa: E402
from smoke import PASSWORD, ROOT, Client, free_port  # noqa: E402

ALL = ["files", "preview", "edit", "deploy", "terminal", "settings"]


class Pc(Phone):
    """Ce que fait l'application de bureau : comme le téléphone, par une connexion chiffrée au certificat attendu."""

    def __init__(self, tmp, name="Bureau", host="127.0.0.1"):
        super().__init__(tmp, "", name)
        self.host, self.fp = host, None

    def open(self):
        ctx = ssl.create_default_context()
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        s = ctx.wrap_socket(socket.create_connection((self.host, self.port), 10))
        got = hashlib.sha256(s.getpeercert(True)).hexdigest()
        assert not self.fp or got == self.fp, "certificat inconnu"
        assert s.version() == "TLSv1.3", s.version()
        return s

    def http(self, method, target, body=b"", headers=None, expect=200, raw=False):
        with self.open() as s:
            h = {"Host": "x", "Content-Length": str(len(body)), "Connection": "close", **(headers or {})}
            s.sendall(f"{method} {target} HTTP/1.1\r\n".encode() + "".join(f"{k}: {v}\r\n" for k, v in h.items()).encode() + b"\r\n" + body)
            data = b""
            while part := s.recv(65536):
                data += part
        head, _sep, out = data.partition(b"\r\n\r\n")
        status = int(head.split()[1])
        assert status == expect, f"{method} {target} → {status} (attendu {expect}) {out[:200]!r}"
        return out if raw else (json.loads(out) if out else {})

    def pair(self, link, expect=200, label="blinkercode-desk", **change):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(link).query)
        self.port, self.fp = urllib.parse.urlsplit(q["url"][0]).port, q["fp"][0]
        s = base64.b32decode(q["s"][0])
        self.root = self.mac(s, "helmshell-key", self.pub).digest()
        self.code = f"{int(self.mac(s, 'helmshell-code', self.pub).hexdigest()[:12], 16) % 1_000_000:06d}"
        d = {"pub": self.pub, "name": self.name, "model": "Windows 11", "mac": self.mac(s, label + "-pair", self.pub, self.name, "Windows 11").hexdigest()}
        return self.post("/m/pair", dict(d, **change), expect)

    def login(self, expect=200, label="blinkercode-desk", part="desk-session"):
        nonce = self.post("/m/challenge", {})["nonce"]
        sig = base64.b64encode(self.sign(f"{label}-session\n{self.id}\n{nonce}")).decode()
        out = self.post("/m/session", {"id": self.id, "nonce": nonce, "sig": sig}, expect)
        if out.get("session"):
            self.sid, self.key = out["session"], self.mac(self.root, part, nonce).digest()
        return out


class DirectPhone(Pc):
    """Un téléphone par l'entrée directe : il s'annonce, et garde les textes signés d'un téléphone."""

    def http(self, method, target, body=b"", headers=None, expect=200, raw=False):
        return super().http(method, target, body, {"X-Helm-App": "phone", **(headers or {})}, expect, raw)

    def pair(self, link, expect=200, **change):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(link).query)
        self.port, self.fp = urllib.parse.urlsplit(q["url"][0]).port, q["fp"][0]
        return Phone.pair(self, link, expect, **change)

    def login(self, expect=200):
        return Phone.login(self, expect)


class World:
    """BlinkerCode isolé, avec la commande « blinkercode » qui lui parle."""

    def __init__(self, tmp, **env):
        self.tmp, self.port, self.gport = tmp, free_port(), free_port()
        self.dport = int(env.get("BLINKERCODE_DESK_PORT") or self.port)  # un seul port, sauf demande
        for d in ("projets", "home"):
            (tmp / d).mkdir(parents=True)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("BLINKERCODE", "HELMSHELL"))}
        self.env.update(HOME=str(tmp / "home"), BLINKERCODE_DATA=str(tmp / "data"), PROJECTS_ROOT=str(tmp / "projets"), BLINKERCODE_PORT=str(self.port),
                        BLINKERCODE_HOST="127.0.0.1", BLINKERCODE_TMUX_SOCKET=str(tmp / "tmux.sock"),
                        BLINKERCODE_LANGUAGE="fr", SHELL="/bin/sh", BLINKERCODE_UPDATE_CHECK="0", CLAUDE_BIN="/bin/true", CODEX_BIN="/bin/true", **env)
        subprocess.run(["tmux", "-S", tmp / "tmux.sock", "new-session", "-d", "-s", "_garde"], check=True, env=self.env)
        self.start()

    def start(self):
        self.log = open(self.tmp / "srv.log", "a")
        self.srv = subprocess.Popen([sys.executable, "-B", str(ROOT / "server.py")], env=self.env, stdout=self.log, stderr=subprocess.STDOUT)
        for _i in range(150):
            if self.cli("status", "--json", check=False).returncode == 0:
                return
            time.sleep(0.1)
        raise RuntimeError((self.tmp / "srv.log").read_text()[-800:])

    def stop(self):
        self.srv.terminate()
        self.srv.wait(10)
        self.log.close()

    def cli(self, *args, input=None, check=True):
        r = subprocess.run([str(ROOT / "bin/blinkercode"), *args], env=self.env, capture_output=True, text=True, input=input, timeout=40)
        assert not check or r.returncode == 0, (args, r.stdout, r.stderr)
        return r

    def status(self):
        return json.loads(self.cli("status", "--json").stdout)

    def talk(self, args, answer):
        """La commande dans un vrai terminal : `answer(texte)` rend ce qu'il faut taper, ou None. Renvoie (code, texte)."""
        pid, fd = pty.fork()
        if not pid:
            os.execve(str(ROOT / "bin/blinkercode"), ["blinkercode", *args], self.env)
        text, end = "", time.time() + 40
        while time.time() < end:
            try:
                part = os.read(fd, 4096).decode(errors="replace")
            except OSError:
                break
            if not part:
                break
            text += part
            say = answer(text)
            if say is not None:
                os.write(fd, say.encode() + b"\n")
        return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), text

    def close(self):
        self.stop()
        subprocess.run(["tmux", "-S", self.tmp / "tmux.sock", "kill-server"], capture_output=True)


def opened(port):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def talks(port, first):
    """Ce port répond-il quelque chose à ces premiers octets ?"""
    try:
        with socket.create_connection(("127.0.0.1", port), 3) as s:
            s.sendall(first)
            return bool(s.recv(10))
    except OSError:
        return False


def page(port):
    return talks(port, b"GET /api/auth-info HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")


def direct(port):
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    try:
        with ctx.wrap_socket(socket.create_connection(("127.0.0.1", port), 3)):
            return True
    except OSError:
        return False


def until(fn, wait=8):
    end = time.time() + wait
    while time.time() < end:
        if fn():
            return True
        time.sleep(0.1)
    return False


def main():
    failures = []

    def check(label, fn):
        try:
            fn()
            print(f"  ok   {label}")
        except Exception as e:  # noqa: BLE001
            failures.append(label)
            print(f"  ÉCHEC {label} : {type(e).__name__} {e}")

    with tempfile.TemporaryDirectory(prefix="bc-desk-") as t:
        t = Path(t)
        w = World(t / "a", BLINKERCODE_PASSWORD=PASSWORD, BLINKERCODE_ALLOWED_NETWORKS="", BLINKERCODE_LOGIN_MAX_FAILS="10")
        gw = subprocess.Popen([sys.executable, "-B", str(ROOT / "gateway.py")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              env={"PATH": os.environ["PATH"], "BLINKERCODE_MOBILE_SOCKET": str(w.tmp / "data/mobile/api.sock"),
                                   "BLINKERCODE_GATEWAY_HOST": "127.0.0.1", "BLINKERCODE_GATEWAY_PORT": str(w.gport)})
        try:
            c, me = Client(f"http://127.0.0.1:{w.port}"), {"password": PASSWORD}
            c.call("POST", "/api/login", me)
            slug = c.call("POST", "/api/projects", {"name": "Demo", "git": True})["slug"]
            pc = Pc(t)

            def closed():
                s = c.call("GET", "/api/desk")
                assert not s["enabled"] and not s["running"] and s["web"] and not direct(w.dport), s
                c.call("PUT", "/api/desk", {"enabled": True}, expect=403)
                c.call("PUT", "/api/desk", {"enabled": True, "password": "faux"}, expect=403)
                c.call("POST", "/api/desk/pair", {**me, "rights": ALL}, expect=409)
                for bad in ({"hosts": ["8.8.8.8"]}, {"hosts": ["a b;c"]}):
                    c.call("PUT", "/api/desk", {**me, "enabled": True, **bad}, expect=400)
                assert not direct(w.dport)
                c.call("POST", "/api/desk/pair", {**me, "rights": ["files"], "start": True}, expect=400)
                assert not direct(w.dport), "ouverte par une demande refusée"
                assert c.call("POST", "/api/desk/pair", {**me, "rights": ALL, "start": True})["link"] and direct(w.dport)
                c.call("DELETE", "/api/devices/pair")
                assert c.call("PUT", "/api/desk", {**me, "enabled": True, "hosts": ["127.0.0.1"]})["running"] and direct(w.dport)
                for f in ("desk", "desk/cle.pem", "desk/certificat.pem", "ctl.sock"):
                    assert (w.tmp / "data" / f).stat().st_mode & 0o077 == 0, f
            check("fermée par défaut, mot de passe demandé, adresse publique refusée", closed)

            def pairing():
                c.call("POST", "/api/desk/pair", {"rights": ALL}, expect=403)
                c.call("POST", "/api/desk/pair", {**me, "rights": ["files"]}, expect=400)     # aucun droit de PC
                link = c.call("POST", "/api/desk/pair", {**me, "rights": ["edit", "files", "pirate"]})["link"]
                assert link.startswith("blinkercode://desk?")
                pc.pair(link, expect=403, mac="0" * 64)
                pc.pair(link, expect=403, name="Autre")
                pc.pair(link, expect=403, label="helmshell")                                   # preuve faite pour l'autre entrée
                pc.pair(link)
                Pc(t).pair(link, expect=403)                                                    # lien déjà utilisé
                assert pc.login()["status"] == "pending" and not pc.sid
                d = next(x for x in c.call("GET", "/api/devices")["devices"] if x["id"] == pc.id)
                assert d["desk"] and d["code"] == pc.code and d["rights"] == ["files", "edit"], d
                c.call("POST", f"/api/devices/{pc.id}/approve", {"rights": ALL})
                assert next(x for x in c.call("GET", "/api/devices")["devices"] if x["id"] == pc.id)["rights"] == ["files", "edit"], "droits élargis à la validation"
                r = pc.login()
                assert r["desk"] == [f"https://127.0.0.1:{w.dport}"] and r["gateway"] == "", r
            check("ajout d'un PC : secret, usage unique, code, droits du lien", pairing)

            def rights():
                P = f"/api/projects/{slug}"
                assert pc.call("GET", "/api/device")["rights"] == ["files", "edit"]
                assert pc.call("GET", "/api/me")["user"] is not None and pc.call("GET", "/api/projects")[0]["slug"] == slug
                pc.call("PUT", P + "/file?path=a.txt", {"content": "depuis le PC"})
                assert pc.call("GET", P + "/file?path=a.txt")["text"] == "depuis le PC"
                assert pc.call("GET", P + "/file?full=1&path=a.txt")["version"] and any(x["path"] == "a.txt" for x in pc.call("GET", P + "/tree?full=1&path="))  # de quoi modifier, comme sur le web
                for m, p in (("POST", "/api/term"), ("GET", "/api/terminals"), ("POST", P + "/run"), ("GET", "/api/settings"), ("PUT", "/api/settings"),
                             ("GET", "/api/devices"), ("PUT", f"/api/devices/{pc.id}/rights"), ("POST", "/api/desk/pair"), ("PUT", "/api/desk/web"), ("POST", "/api/backup"),
                             ("POST", "/api/2fa/setup"), ("GET", "/api/deploy/apps/x/envs"), ("GET", "/api/setup"), ("GET", "/api/route-inconnue"), ("GET", P + "/site")):
                    pc.call(m, p, None if m == "GET" else {**me, "rights": ALL}, expect=403)
                # Sans terminal, une commande planifiée et le mode sans garde-fou restent refusés, comme au téléphone
                pc.call("POST", "/api/schedules", {"slug": slug, "kind": "command", "text": "id", "when": {}}, expect=403)
                assert not any(m["id"] == "full-access" for a in pc.call("GET", "/api/agents")["agents"] for m in a.get("modes", []))
                R = f"/api/devices/{pc.id}/rights"
                c.call("PUT", R, {"rights": ["files", "edit", "terminal"]}, expect=403)          # un droit de plus : mot de passe
                old = pc.sid
                c.call("PUT", R, {**me, "rights": ["edit", "terminal", "settings"]})
                pc.call("GET", "/api/device", expect=401)                                        # session d'avant : fermée
                pc.login()
                assert pc.sid != old and pc.call("GET", "/api/settings") and pc.call("GET", "/api/terminals") is not None
                pc.call("GET", "/api/deploy/apps/x/envs", expect=403)
                pc.call("PUT", "/api/desk", {"enabled": True}, expect=403)                       # mot de passe demandé au PC aussi
                term = pc.call("POST", "/api/term", {"target": "server", "cols": 80, "rows": 24})
                pc.call("POST", f"/api/term/{term['id']}/input", {"data": "echo bon$((40+2))\n"})
                got = {}

                def read():
                    try:
                        with pc.open() as s:
                            T = f"/m/api/term/{term['id']}/stream"
                            s.sendall(f"GET {T} HTTP/1.1\r\nHost: x\r\n".encode() + "".join(f"{k}: {v}\r\n" for k, v in pc.headers("GET", T).items()).encode() + b"\r\n")
                            data = b""
                            while part := s.recv(65536):
                                data += part
                                got["text"] = b"".join(base64.b64decode(x[6:]) for x in data.split(b"\n") if x.startswith(b"data: ") and len(x) > 12)
                            got["end"] = True
                    except Exception as e:  # noqa: BLE001
                        got["error"] = e
                th = threading.Thread(target=read, daemon=True)
                th.start()
                assert until(lambda: b"bon42" in got.get("text", b"")), got
                c.call("PUT", R, {"rights": ["edit"]})                                           # retirer : sans mot de passe
                assert until(lambda: got.get("end")), "le terminal reste ouvert après le retrait du droit"
                assert "error" not in got, got
                pc.login()
                pc.call("GET", "/api/terminals", expect=403)
                c.call("PUT", R, {"rights": ["files", "preview"]})
                pc.login(expect=403)                                                             # plus aucun droit de PC
                c.call("PUT", R, {**me, "rights": ALL})
                pc.login()
            check("droits du PC : chacun sa part, ajout confirmé, retrait immédiat (terminal compris)", rights)

            def replay():
                h = pc.headers("GET", "/m/api/projects")
                pc.http("GET", "/m/api/projects", headers=h)
                pc.http("GET", "/m/api/projects", headers=h, expect=401)
                pc.http("GET", "/m/api/settings", headers=pc.headers("GET", "/m/api/projects"), expect=401)
                pc.http("GET", "/m/api/settings", headers={}, expect=401)
                for p in ("/", "/api/settings", "/app.js", "/ctl/status", "/status", "/hook/answer"):
                    pc.http("GET", p, expect=404)
                big = {"Content-Length": "1000001"}                                               # annoncé trop gros : refusé sans être lu
                pc.http("POST", "/m/session", headers=big, expect=413)
                pc.http("POST", "/m/api/backup/open", headers={**big, "X-Helm-Session": "0" * 32}, expect=413)
                with socket.create_connection(("127.0.0.1", w.port), 5) as s:                      # en clair, c'est la page web : signature et session n'y valent rien
                    s.sendall(b"GET /m/api/projects HTTP/1.1\r\nHost: x\r\nConnection: close\r\n" + "".join(f"{k}: {v}\r\n" for k, v in pc.headers("GET", "/m/api/projects").items()).encode() + b"\r\n")
                    got = s.recv(200)
                    assert b"text/html" in got, got
                for h in ("X-Forwarded-For", "Forwarded", "CF-Connecting-IP"):                      # relayé par un proxy : rien ne répond
                    with pc.open() as s:
                        s.sendall(f"POST /m/challenge HTTP/1.1\r\nHost: x\r\nContent-Length: 2\r\n{h}: 192.168.1.4\r\n\r\n{{}}".encode())
                        assert not s.recv(100), h
                ctx = ssl.create_default_context()
                ctx.check_hostname, ctx.verify_mode, ctx.maximum_version = False, ssl.CERT_NONE, ssl.TLSVersion.TLSv1_2
                try:
                    ctx.wrap_socket(socket.create_connection(("127.0.0.1", w.dport), 5))
                    raise RuntimeError("TLS 1.2 accepté")
                except (ssl.SSLError, ConnectionError):
                    pass
                mute = [socket.create_connection(("127.0.0.1", w.dport), 5) for _i in range(20)]   # muettes : les autres passent
                assert pc.call("GET", "/api/device")["name"] == "Bureau"
                for s in mute:
                    s.close()
            check("rejeu, autre adresse, en clair, TLS ancien, connexions muettes", replay)

            def two_doors():
                base = f"http://127.0.0.1:{w.gport}"
                c.call("PUT", "/api/devices", {"enabled": True, "url": base})
                ph = Phone(t, base)
                dlink = c.call("POST", "/api/desk/pair", {**me, "rights": ALL})["link"]
                ph.pair(dlink, expect=403)                                                        # lien de PC présenté à la passerelle
                q = urllib.parse.parse_qs(urllib.parse.urlsplit(dlink).query)
                s = base64.b32decode(q["s"][0])
                assert "gate" not in q, q                                                         # passerelle sans HTTPS : pas dans le lien
                # Un PC loin du réseau présente son lien à la passerelle : accepté, validé comme les autres, sans administration par là
                far = Phone(t, base)
                far.post("/m/pair", {"pub": far.pub, "name": "Loin", "model": "y", "mac": far.mac(s, "blinkercode-desk-pair", far.pub, "Loin", "y").hexdigest()})
                far.root = far.mac(s, "helmshell-key", far.pub).digest()
                assert far.login().get("status") == "pending"
                ph.post("/m/pair", {"pub": ph.pub, "name": "x", "model": "y", "mac": ph.mac(s, "blinkercode-desk-pair", ph.pub, "x", "y").hexdigest()}, 403)  # une seule fois
                c.call("POST", f"/api/devices/{far.id}/approve", {})
                got = far.login()
                assert got["admin"]["desk"] == [f"https://127.0.0.1:{w.dport}"], got
                for p in ("/api/settings", "/api/devices", "/api/terminals"):
                    far.call("GET", p, expect=404)
                c.call("DELETE", f"/api/devices/{far.id}")
                c.call("PUT", "/api/devices", {"enabled": True, "url": "https://code.example.com"})
                got = c.call("POST", "/api/desk/pair", {**me, "rights": ALL})["link"]
                assert got.startswith("blinkercode://desk?gate=https%3A%2F%2Fcode.example.com&url="), got
                c.call("PUT", "/api/devices", {"enabled": True, "url": base})
                link = c.call("POST", "/api/devices/pair", {})["link"]
                fake = Pc(t, "Faux PC")
                fake.pair(link.replace("url=", "url=" + urllib.parse.quote(f"https://127.0.0.1:{w.dport}") + "&u=") + "&fp=" + pc.fp, expect=403)  # et l'inverse
                ph.pair(link)
                c.call("POST", f"/api/devices/{ph.id}/approve", {"rights": ALL})
                d = next(x for x in c.call("GET", "/api/devices")["devices"] if x["id"] == ph.id)
                assert not d["desk"] and d["rights"] == ["files", "preview"], d
                c.call("PUT", f"/api/devices/{ph.id}/rights", {**me, "rights": ALL})
                assert next(x for x in c.call("GET", "/api/devices")["devices"] if x["id"] == ph.id)["rights"] == ["files", "preview"]
                ph.login()
                # Le téléphone, même validé, n'ouvre rien à l'entrée du PC : ni session, ni requête
                fake.port, fake.fp, fake.pem, fake.id, fake.root = pc.port, pc.fp, ph.pem, ph.id, ph.root
                fake.login(expect=403)
                fake.login(expect=401, label="helmshell")
                fake.sid, fake.key = ph.sid, ph.key
                fake.call("GET", "/api/projects", expect=401)
                # Le PC administrateur, par la passerelle, n'a que les droits du téléphone ; ses requêtes n'y passent pas non plus
                out = Phone(t, base)
                out.pem, out.id, out.root = pc.pem, pc.id, pc.root
                out.login()
                assert out.call("GET", "/api/projects")
                for p in ("/api/settings", "/api/devices", "/api/desk", "/api/terminals", "/api/device"):
                    out.call("GET", p, expect=404)
                out.sid, out.key = pc.sid, pc.key
                out.call("GET", "/api/projects", expect=401)
                assert pc.login()["gateway"] == base
            check("téléphone et passerelle : aucun passage vers l'administration", two_doors)

            def promoted():
                """PC relié comme un téléphone, puis promu : la passerelle lui dit où se trouve l'administration, preuve à l'appui."""
                base = f"http://127.0.0.1:{w.gport}"
                x = Pc(t, "Portable")
                x.http = lambda *a, **k: Phone.http(x, *a, **k)                                   # par la passerelle, en clair
                x.open = lambda: None
                x.base = base
                link = c.call("POST", "/api/devices/pair", {})["link"]
                s = base64.b32decode(urllib.parse.parse_qs(urllib.parse.urlsplit(link).query)["s"][0])
                x.root = x.mac(s, "helmshell-key", x.pub).digest()
                x.post("/m/pair", {"pub": x.pub, "name": x.name, "model": "Windows 11", "mac": x.mac(s, "helmshell-pair", x.pub, x.name, "Windows 11").hexdigest()})
                c.call("POST", f"/api/devices/{x.id}/approve", {"rights": ALL})
                mine = lambda: next(d for d in c.call("GET", "/api/devices")["devices"] if d["id"] == x.id)
                assert mine()["kind"] == "pc" and not mine()["desk"] and mine()["rights"] == ["files", "preview"], mine()
                assert "admin" not in Phone.login(x)
                R = f"/api/devices/{x.id}/rights"
                c.call("PUT", R, {"rights": ALL}, expect=403)                                    # sans mot de passe : rien
                assert not mine()["desk"]
                old = dict(sid=x.sid, key=x.key)
                c.call("PUT", R, {**me, "rights": ALL})
                assert mine()["desk"] and mine()["rights"] == ALL
                x.call("GET", "/api/projects", expect=401)                                       # session rouverte : il l'apprend aussitôt
                nonce = x.post("/m/challenge", {})["nonce"]
                sig = base64.b64encode(x.sign(f"helmshell-session\n{x.id}\n{nonce}")).decode()
                r = x.post("/m/session", {"id": x.id, "nonce": nonce, "sig": sig})
                a = r["admin"]
                assert a["fp"] == pc.fp and a["desk"] == [f"https://127.0.0.1:{w.dport}"], a
                assert a["mac"] == x.mac(x.root, "desk-offer", nonce, a["fp"], *a["desk"]).hexdigest(), "preuve fausse"
                x.sid, x.key = r["session"], x.mac(x.root, "session", nonce).digest()
                x.call("GET", "/api/settings", expect=404)                                       # par la passerelle : toujours un téléphone
                y = Pc(t, "Portable")
                y.port, y.fp, y.pem, y.id, y.root = pc.port, a["fp"], x.pem, x.id, x.root
                y.login()
                assert y.call("GET", "/api/settings") and old["sid"] != x.sid
                c.call("PUT", R, {"rights": ["files"]})
                assert "admin" not in Phone.login(x)
                y.login(expect=403)
                c.call("DELETE", f"/api/devices/{x.id}")
            check("PC déjà relié : administration donnée avec le mot de passe, sans nouveau lien", promoted)

            def direct_phone():
                """Sans passerelle : le téléphone entre par le même port, avec ses droits de téléphone et rien d'autre."""
                ph = DirectPhone(t, "Pixel direct")
                ph.port, ph.fp = pc.port, pc.fp
                try:
                    ph.post("/m/challenge", {})
                    raise RuntimeError("entrée ouverte aux téléphones sans l'avoir demandé")
                except (IndexError, ConnectionError, ssl.SSLError):
                    pass
                before = c.call("GET", "/api/devices")["url"]
                c.call("POST", "/api/gateway", {"kind": "local"})
                dlink = c.call("POST", "/api/desk/pair", {**me, "rights": ALL})["link"]
                ph.pair(dlink, expect=403)                                                        # lien de PC
                link = c.call("POST", "/api/devices/pair", {})["link"]
                Pc(t, "Faux PC").pair(link, expect=403)
                ph.pair(link)
                c.call("POST", f"/api/devices/{ph.id}/approve", {"rights": ALL})
                r = ph.login()
                assert r["desk"] == [f"https://127.0.0.1:{w.dport}"] and "gateway" not in r, r
                assert ph.call("GET", "/api/projects")[0]["slug"] == slug
                for m, p in (("GET", "/api/settings"), ("GET", "/api/devices"), ("GET", "/api/desk"), ("GET", "/api/terminals"), ("POST", "/api/term"), ("GET", "/api/device")):
                    ph.call(m, p, None if m == "GET" else {}, expect=404)
                ph.call("POST", "/api/schedules", {"slug": slug, "kind": "command", "text": "id", "when": {}}, expect=403)
                assert not any(m["id"] == "full-access" for a in ph.call("GET", "/api/agents")["agents"] for m in a.get("modes", []))
                big = {"Content-Length": "1000001"}
                ph.http("POST", "/m/api/backup/open", headers={**big, "X-Helm-Session": ph.sid}, expect=404)
                # Sans s'annoncer, ses signatures ne valent rien ; et un PC qui s'annonce téléphone n'y gagne rien
                spy = Pc(t)
                spy.port, spy.fp, spy.sid, spy.key, spy.pem, spy.id, spy.root = ph.port, ph.fp, ph.sid, ph.key, ph.pem, ph.id, ph.root
                spy.call("GET", "/api/projects", expect=401)
                spy.login(expect=403)
                pc.login()
                h = pc.headers("GET", "/m/api/projects")
                pc.http("GET", "/m/api/projects", headers={**h, "X-Helm-App": "phone"}, expect=401)
                assert pc.login()["gateway"] == ""                                                # pas de passerelle à donner au PC
                # Une connexion gardée ouverte : les droits se décident à chaque requête
                with pc.open() as s:
                    for who, extra, want in ((pc, "", b" 200 "), (ph, "X-Helm-App: phone\r\n", b" 404 "), (pc, "", b" 200 ")):
                        s.sendall(b"GET /m/api/settings HTTP/1.1\r\nHost: x\r\n" + (extra + "".join(f"{k}: {v}\r\n" for k, v in who.headers("GET", "/m/api/settings").items())).encode() + b"\r\n")
                        data = b""
                        while b"\r\n\r\n" not in data:
                            data += s.recv(65536)
                        assert want in data.split(b"\r\n")[0], data[:80]
                        head, _sep, body = data.partition(b"\r\n\r\n")
                        left = int(next(x for x in head.split(b"\r\n") if x.lower().startswith(b"content-length")).split(b":")[1]) - len(body)
                        while left > 0:
                            left -= len(s.recv(left))
                w.cli("desk", "off")                                                              # un téléphone en a encore besoin
                assert until(lambda: not c.call("GET", "/api/desk")["running"])
                time.sleep(0.7)
                ph.login()
                w.cli("desk", "on")
                c.call("PUT", "/api/devices", {"enabled": False})
                pc.login()
                try:
                    ph.login()
                    raise RuntimeError("accès mobile coupé, mais le téléphone entre")
                except (IndexError, ConnectionError, ssl.SSLError):
                    pass
                c.call("DELETE", "/api/gateway")
                c.call("PUT", "/api/devices", {"enabled": True, "url": before})
            check("téléphone par l'entrée directe : ses droits de téléphone, rien de plus", direct_phone)

            def fake_server():
                """Un autre serveur à la même adresse : le certificat ne correspond pas."""
                d = t / "faux"
                d.mkdir()
                subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-subj", "/CN=blinkercode",
                                "-keyout", d / "k", "-out", d / "c"], check=True, capture_output=True)
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                ctx.load_cert_chain(d / "c", d / "k")
                ls = socket.create_server(("127.0.0.1", 0))

                def serve():
                    try:
                        ctx.wrap_socket(ls.accept()[0], server_side=True).recv(10)
                    except OSError:
                        pass
                threading.Thread(target=serve, daemon=True).start()
                spy = Pc(t)
                spy.port, spy.fp = ls.getsockname()[1], pc.fp
                try:
                    spy.open()
                except AssertionError as e:
                    assert "certificat" in str(e)
                else:
                    raise RuntimeError("faux certificat accepté")
                before = pc.fp
                w.cli("desk", "off")
                assert until(lambda: not direct(w.dport))
                w.cli("desk", "on")
                pc.login()
                assert hashlib.sha256(ssl.PEM_cert_to_DER_cert((w.tmp / "data/desk/certificat.pem").read_text())).hexdigest() == before, "certificat changé"
            check("faux certificat ; le vrai ne change pas", fake_server)

            def networks():
                sys.path.insert(0, str(ROOT))
                os.environ["BLINKERCODE_DATA"] = str(t / "vide")
                from blinkercode import access, desk
                for ip, ok in (("8.8.8.8", False), ("2001:4860:4860::8888", False), ("::ffff:8.8.8.8", False), ("0.0.0.0", False), ("224.0.0.1", False), ("x", False),
                               ("127.0.0.1", True), ("::1", True), ("192.168.1.9", True), ("100.64.3.4", True), ("::ffff:10.1.2.3", True)):
                    assert desk.reachable(ip) is ok, ip
                access.ENV_NETS[:] = access._nets(["192.168.1.0/24", "8.8.8.0/24"])
                for ip, ok in (("192.168.1.9", True), ("192.168.2.9", False), ("100.64.3.4", False), ("127.0.0.1", True), ("8.8.8.8", False)):
                    assert desk.reachable(ip) is ok, ip
            check("adresses : jamais Internet, puis la règle d'accès réseau", networks)

            def web_off():
                c.call("PUT", "/api/desk/web", {"on": False}, expect=403)
                pc.login()
                c.call("PUT", f"/api/devices/{pc.id}/rights", {"rights": ["edit"]})
                c.call("PUT", "/api/desk/web", {**me, "on": False}, expect=409)                   # aucun PC ne pourrait plus rien régler
                c.call("PUT", f"/api/devices/{pc.id}/rights", {**me, "rights": ALL})
                pc.login()
                keep = socket.create_connection(("127.0.0.1", w.port), 5)                          # connexion gardée ouverte
                keep.sendall(b"GET /api/auth-info HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
                assert b"200" in keep.recv(4096)
                assert pc.call("PUT", "/api/desk/web", {**me, "on": False})
                assert until(lambda: not page(w.port))
                keep.sendall(b"GET /api/auth-info HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
                try:
                    assert b"HTTP/" not in keep.recv(4096), "la page répond encore"
                except ConnectionError:
                    pass
                pc.call("PUT", f"/api/devices/{pc.id}/rights", {"rights": ["edit"]}, expect=409)   # dernier PC : garde ce droit
                pc.call("PUT", "/api/desk", {**me, "enabled": False}, expect=409)
                w.stop()
                w.start()
                assert not page(w.port) and direct(w.dport), "réglage oublié au redémarrage"
                pc.login()
                pc.call("PUT", "/api/desk/web", {**me, "on": True})
                assert until(lambda: page(w.port))
                c.call("GET", "/api/me")
            check("interface web fermée et rouverte depuis le PC, gardée au redémarrage", web_off)

            def guesses():
                for _i in range(11):
                    try:
                        pc.call("POST", "/api/desk/pair", {"password": secrets.token_hex(4), "rights": ALL}, expect=403)
                    except AssertionError as e:
                        assert "429" in str(e), e
                        break
                pc.call("POST", "/api/desk/pair", {**me, "rights": ALL}, expect=429)
            check("mot de passe deviné depuis le PC : bloqué", guesses)

            def gone():
                c.call("DELETE", f"/api/devices/{pc.id}")
                pc.call("GET", "/api/device", expect=401)
                assert pc.login(expect=401)["gone"] == pc.mac(pc.root, "gone").hexdigest()
            check("PC révoqué", gone)
        finally:
            gw.kill()
            gw.wait()
            w.close()
        log = (w.tmp / "srv.log").read_text()
        check("aucune erreur dans le journal du serveur", lambda: (_ for _ in ()).throw(AssertionError(log[-1500:])) if "Traceback" in log else None)

        # --- un port à part, si on le demande
        w = World(t / "c", BLINKERCODE_PASSWORD=PASSWORD, BLINKERCODE_DESK_PORT=str(free_port()))
        try:
            def apart():
                assert page(w.port) and not opened(w.dport)
                w.cli("desk", "on")
                assert direct(w.dport) and not page(w.dport) and page(w.port) and not direct(w.port)
                w.cli("desk", "off")
                assert until(lambda: not opened(w.dport)) and page(w.port)
            check("port à part : chaque entrée sur le sien", apart)
        finally:
            w.close()

        # --- serveur neuf, sans interface web
        w = World(t / "b", BLINKERCODE_HEADLESS="1", BLINKERCODE_ALLOWED_NETWORKS="127.0.0.0/8")
        try:
            one, two = Pc(t, "Premier"), Pc(t, "Second")

            def headless():
                assert not page(w.port) and direct(w.dport)
                s = w.status()
                assert not s["web"] and s["running"] and s["admins"] == 0, s
                w.cli("password", input="court\n", check=False).returncode == 1 or (_ for _ in ()).throw(AssertionError("mot de passe trop court accepté"))
                w.cli("password", input="un-bon-mot-de-passe\n")
                assert not (w.tmp / "data/mot-de-passe-initial.txt").exists()
            check("sans interface web dès le premier démarrage ; mot de passe par la commande", headless)

            def by(pc, yes):
                seen = {}

                def answer(text):
                    link = next((x.strip() for x in text.splitlines() if x.startswith("blinkercode://desk?")), "")
                    if link and "\n" in text.partition(link)[2] and "link" not in seen:
                        seen["link"] = link
                        threading.Thread(target=pc.pair, args=(link,), daemon=True).start()
                    for q, a in yes.items():
                        if q in text and q not in seen and text.rstrip().endswith("]"):
                            seen[q] = 1
                            if q == "exactement ce code":
                                assert f"{pc.code[:3]} {pc.code[3:]}" in text, text
                            return a
                    return None
                return w.talk(["pair"], answer)

            def first():
                code, text = by(one, {"exactement ce code": "o"})
                assert code == 0 and "Donner tous les droits" not in text, text
                assert "l'adresse SSH à indiquer est celle-ci" in text and f"{getpass.getuser()}@" in text, "tunnel non expliqué"
                one.login()
                assert one.call("GET", "/api/device")["rights"] == ALL, "le premier PC doit avoir tous les droits"
                assert one.call("GET", "/api/settings")
                one.call("PUT", "/api/settings", {"new_password": "encore-meilleur-ici", "current_password": "un-bon-mot-de-passe"})
                one.call("POST", "/api/2fa/setup", {"password": "un-bon-mot-de-passe"}, expect=403)
                assert one.call("POST", "/api/2fa/setup", {"password": "encore-meilleur-ici"})["secret"]
            check("premier PC : tous les droits, code comparé ; mot de passe et 2FA réglés depuis lui", first)

            def second():
                code, text = by(two, {"Donner tous les droits": "n", "Lire les fichiers ?": "", "Aperçu des sites ?": "n", "Modifier les projets ?": "o", "Déploiements complets ?": "n",
                                      "Terminal ?": "n", "Réglages du serveur ?": "n", "exactement ce code": "o"})
                assert code == 0, text
                two.login()
                assert two.call("GET", "/api/device")["rights"] == ["files", "edit"], text
                out = w.cli("devices").stdout
                assert "Premier" in out and "Second" in out and out.index("Ordinateurs") == 0, out
                w.cli("devices", "remove", two.id[:8])
                two.login(expect=401)
                assert w.cli("devices", "remove", "zz", check=False).returncode == 1
            check("PC suivant : droits choisis un par un ; liste et retrait par la commande", second)

            def refused():
                x = Pc(t, "Inconnu\x1b[2J")
                code, text = by(x, {"Donner tous les droits": "o", "exactement ce code": "n"})
                assert code == 1 and "\x1b[2J" not in text
                x.login(expect=401)
            check("code différent : refusé", refused)

            def rescue():
                w.cli("devices", "remove", one.id[:8])
                w.stop()
                r = w.cli("pair", check=False)
                assert r.returncode == 1 and "ne tourne pas" in r.stderr, r
                w.cli("password", input="secours-du-serveur\n")
                w.cli("2fa", "off")
                w.cli("web", "on")
                w.start()
                assert page(w.port)
                Client(f"http://127.0.0.1:{w.port}").call("POST", "/api/login", {"password": "secours-du-serveur"})
                w.cli("web", "off")
                assert until(lambda: not page(w.port))
                for bad in ((), ("web",), ("web", "x"), ("desk", "on", "1"), ("2fa",), ("inconnu",)):
                    r = w.cli(*bad, check=False)
                    assert "web on|off" in r.stdout + r.stderr and r.returncode == (0 if not bad else 2), (bad, r)
            check("secours : PC perdu, serveur arrêté, mot de passe et interface web par la commande", rescue)
        finally:
            w.close()
        log = (w.tmp / "srv.log").read_text()
        check("aucune erreur dans le journal", lambda: (_ for _ in ()).throw(AssertionError(log[-1500:])) if "Traceback" in log else None)

    print("\nTout est OK" if not failures else f"\n{len(failures)} échec(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
