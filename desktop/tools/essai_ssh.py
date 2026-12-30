#!/usr/bin/env python3
"""Tunnel SSH, avec un vrai serveur SSH jetable (tools/ssh/Dockerfile) : empreinte, mot de passe, clé, coupures, refus.

    docker build --build-arg UID=$(id -u) -t blinkercode-ssh tools/ssh
    python3 tools/essai_ssh.py 1|2 [dossier des captures]"""
import base64
import contextlib
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from isole import DESKTOP, PASSWORD, free_port, isolated, wait_port  # noqa: E402
import screens  # noqa: E402

IMAGE = "blinkercode-ssh"


def docker(*a, **k):
    return subprocess.run(["docker", *a], capture_output=True, text=True, **k)


class Sshd:
    """Joint BlinkerCode par la boucle locale de ce poste, comme le ferait le serveur loué."""
    def __init__(self, port):
        self.port, self.name, self.word = port, f"bc-sshd-{port}", secrets.token_hex(12)
        docker("run", "-d", "--rm", "--name", self.name, "--network", "host", IMAGE, "sleep", "600", check=True)
        self.sh("ssh-keygen -q -t ed25519 -N '' -f /etc/ssh/ssh_host_ed25519_key")
        self.password(self.word)
        self.start()

    def sh(self, cmd, **k):
        return docker("exec", *(["-i"] if "input" in k else []), self.name, "sh", "-c", cmd, **k).stdout

    def password(self, word):
        self.sh("chpasswd", input=f"alex:{word}\n")

    def start(self, *options):
        extra = " ".join(f"-o {o}" for o in options)
        self.sh(f"/usr/sbin/sshd -E /tmp/log -p {self.port} -o ListenAddress=127.0.0.1 -o HostKey=/etc/ssh/ssh_host_ed25519_key -o UsePAM=no -o PerSourcePenalties=no {extra}")
        wait_port(self.port)

    def stop(self):
        self.sh("for p in /proc/[0-9]*; do grep -qs sshd $p/comm && kill -9 ${p#/proc/}; done")

    def print(self):
        return self.sh("ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub").split()[1]

    def log(self, what):
        return self.sh("cat /tmp/log").count(what)


@contextlib.contextmanager
def pc(data):
    """Le client, dans un conteneur : ssh y a son propre dossier .ssh, pas celui de la personne."""
    port, other, name = free_port(), free_port(), f"bc-pc-{os.getpid()}"
    data.mkdir(exist_ok=True)

    def up():
        docker("run", "-d", "--name", name, "--network", "host", "--user", str(os.getuid()), "-e", "HOME=/home/pc", "-v", f"{DESKTOP}:{DESKTOP}:ro", "-v", f"{data}:/data", IMAGE,
               str(DESKTOP / "target/debug/examples/dev"), "/data", str(DESKTOP / "dist"), str(port), str(other), check=True)
        wait_port(port)
    try:
        up()
        yield f"http://127.0.0.1:{port}", name
    finally:
        docker("rm", "-f", name)


def main():
    part, shots, bad, j = sys.argv[1], Path(sys.argv[2]) if len(sys.argv) > 2 else None, [], json.dumps
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    def expect(ok, what):
        print(("  ok   " if ok else "  ÉCHEC ") + what, flush=True)
        if not ok:
            bad.append(what)
    sshd = Sshd(free_port())
    try:
        with isolated() as s, pc(s.tmp / "pc") as (d, box), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
            # 127.0.0.2 : une adresse que ce PC ne joint pas. Seul le tunnel mène au serveur
            s.web.call("PUT", "/api/desk", {"enabled": True, "hosts": ["127.0.0.2"], "password": PASSWORD})
            chrome = screens.Chrome(screens.find_chrome(None), profile)
            screens.SCREENS["clair"] = (1200, 860, False, "light", "fr")
            tab = screens.Tab(chrome, "clair")
            tab("Page.navigate", url=d + "/")

            def app(method, path, body=None):
                return tab.js(f"fetch('/app/{path}', {{ method: '{method}', headers: {{ 'X-BlinkerCode': '1', 'Content-Type': 'application/json' }}, body: {j(j(body)) if body is not None else 'undefined'} }}).then(async (r) => ({{ status: r.status, ...(await r.json()) }}))")

            def shot(name):
                tab.js("Promise.all([document.fonts.ready, new Promise((r) => setTimeout(r, 300))]).then(() => 1)")
                if shots:
                    (shots / f"{name}.png").write_bytes(base64.b64decode(tab("Page.captureScreenshot")["data"]))

            def until(js, what, wait=12):
                expect(tab.until(js, wait), what)

            def fill(sel, v):
                tab.js(f"(() => {{ const i = document.querySelector({j(sel)}); i.value = {j(v)}; i.dispatchEvent(new Event('input', {{ bubbles: true }})); }})()")

            def ssh_running():
                return int(docker("exec", box, "sh", "-c", "cat /proc/[0-9]*/comm 2>/dev/null | grep -cx ssh").stdout.strip() or 0)

            def dialog(word, wait=15):
                until(f"[...document.querySelectorAll('dialog[open]')].pop()?.textContent.includes({j(word)})", f"question : {word}", wait)

            def answer(v=None, keep=False, button="primary"):
                last = "[...document.querySelectorAll('dialog[open]')].pop()"
                if v is not None:
                    tab.js(f"(() => {{ const f = {last}.querySelector('form'); f.v.value = {j(v)}; if (f.keep) f.keep.checked = {j(keep)}; }})()")
                tab.js(f"{last}.querySelector('.btn.{button}').click()")

            to = f"alex@127.0.0.1:{sshd.port}"

            def pair():
                until("!!document.querySelector('#pair')", "page d'association")
                fill("#pair [name=link]", s.desk_link())
                until("document.querySelector('#pair-ssh').open && document.querySelector('#pair-to').textContent.includes('que par SSH')", "lien d'un serveur joignable seulement par lui-même : SSH proposé")
                fill("#pair [name=ssh]", to)

            def approve():
                until("!!document.querySelector('.pair-code')", "code à comparer")
                dev = next(x for x in s.devices() if x["status"] == "pending")
                s.web.call("POST", f"/api/devices/{dev['id']}/approve", {})
                until("document.documentElement?.dataset.link === 'up' && !!document.querySelector('#side-agents')", "relié", 20)

            def opened():
                st = app("GET", "state")
                return st["way"] == "desk" and st["ssh"]["open"] and not st["ssh"]["stop"]

            if part == "1":
                pair()
                shot("association")
                tab.js("document.querySelector('#pair .btn.primary').click()")
                dialog("Est-ce bien ton serveur")
                expect(tab.js(f"document.querySelector('.ssh-print').textContent.includes({j(sshd.print())})"), "la vraie empreinte du serveur est montrée")
                shot("empreinte")
                answer(button="ghost")
                time.sleep(.5)
                expect(sshd.log("Failed password") + sshd.log("Accepted") == 0 and ssh_running() == 0 and "pending" not in j(s.devices()), "refusée : rien n'est envoyé, ssh est arrêté")
                tab.js("document.querySelector('#pair .btn.primary').click()")
                dialog("Est-ce bien ton serveur")
                answer()
                dialog("Mot de passe SSH")
                shot("mot-de-passe")
                answer("faux")
                dialog("Le serveur a refusé cette réponse")
                expect(sshd.log("Failed password") == 1, "un mauvais mot de passe : un seul essai chez le serveur")
                answer(sshd.word)
                approve()
                expect(opened(), "administration par le tunnel")
                expect(app("GET", "state")["ssh"]["kept"] is False and sshd.word not in (s.tmp / "pc/settings.json").read_text(), "mot de passe pas retenu sans l'avoir demandé")
                tab.js("location.hash = '#/parametres'")
                until("document.querySelector('.desk-dl')?.textContent.includes('par le tunnel SSH')", "dit dans les paramètres")
                shot("parametres")
                # Coupures : rouvert tout seul, le mot de passe est encore en mémoire
                docker("exec", box, "sh", "-c", "for p in /proc/[0-9]*; do [ \"$(cat $p/comm 2>/dev/null)\" = ssh ] && kill -9 ${p#/proc/}; done")
                tab.until("document.documentElement?.dataset.link !== 'up'", 5)
                until("document.documentElement?.dataset.link === 'up'", "ssh arrêté : tunnel rouvert tout seul", 20)
                sshd.stop()
                until("document.documentElement?.dataset.link === 'down'", "serveur SSH coupé : hors ligne", 20)
                sshd.start()
                until("document.documentElement?.dataset.link === 'up'", "serveur SSH revenu : relié de nouveau", 45)
                expect(opened(), "toujours par le tunnel")
                # Réouverture de l'application
                docker("restart", "-t", "1", box)
                tab.until("fetch('/app/state', { headers: { 'X-BlinkerCode': '1' } }).then((r) => r.ok, () => false)", 10)
                tab("Page.reload")
                dialog("Mot de passe SSH", 20)
                expect(app("GET", "state")["way"] == "gate", "application rouverte : par la passerelle en attendant le mot de passe SSH")
                answer(sshd.word)
                until("fetch('/app/state', { headers: { 'X-BlinkerCode': '1' } }).then((r) => r.json()).then((s) => s.way === 'desk')", "administration retrouvée", 20)
                s.gw.terminate()
                docker("restart", "-t", "1", box)
                tab.until("fetch('/app/state', { headers: { 'X-BlinkerCode': '1' } }).then((r) => r.ok, () => false)", 10)
                tab("Page.reload")
                dialog("Mot de passe SSH", 20)
                expect(tab.js("document.querySelector('#desk-link').textContent.includes('Tunnel SSH fermé')"), "sans passerelle : redemandé aussi, et dit")
                shot("redemande")
                answer(sshd.word, keep=True)
                until("document.documentElement?.dataset.link === 'up'", "relié", 20)
                docker("restart", "-t", "1", box)
                tab.until("fetch('/app/state', { headers: { 'X-BlinkerCode': '1' } }).then((r) => r.ok, () => false)", 10)
                tab("Page.reload")
                until("document.documentElement?.dataset.link === 'up'", "mot de passe retenu : plus rien à demander", 20)
                # Mot de passe changé sur le serveur : un essai, puis plus rien
                sshd.password("autre")
                n = sshd.log("Failed password")
                docker("restart", "-t", "1", box)
                tab.until("fetch('/app/state', { headers: { 'X-BlinkerCode': '1' } }).then((r) => r.ok, () => false)", 10)
                tab("Page.reload")
                tab("Page.navigate", url=d + "/#/parametres")
                time.sleep(12)
                expect(sshd.log("Failed password") == n + 1, f"mot de passe retenu devenu faux : un seul essai en 12 s ({sshd.log('Failed password') - n})")
                st = app("GET", "state")["ssh"]
                expect(st["stop"] and st["stop"]["code"] == "ssh-refused", f"et la raison est gardée ({st['stop']})")
            else:
                s.gw.terminate()
                # Clé SSH : aucune question à part l'empreinte
                docker("exec", box, "sh", "-c", "mkdir -p -m 700 ~/.ssh && ssh-keygen -q -t ed25519 -N phrase-de-la-cle -f ~/.ssh/id_ed25519")
                pub = docker("exec", box, "cat", "/home/pc/.ssh/id_ed25519.pub").stdout
                sshd.sh("mkdir -p /home/alex/.ssh && cat > /home/alex/.ssh/authorized_keys && chown -R alex /home/alex/.ssh && chmod -R go= /home/alex/.ssh", input=pub)
                # Rien ne passe pour une option de ssh
                for body in ({"host": "-oProxyCommand=touch /data/pris", "user": "alex"}, {"host": "127.0.0.1", "user": "-oProxyCommand=touch /data/pris"}, {"host": "127.0.0.1;touch /data/pris", "user": "alex"}, {"host": "127.0.0.1", "user": "alex", "key": "../cle"}):
                    r = app("POST", "pair", {"link": s.desk_link(), "name": "x", "ssh": body})
                    expect(r["status"] == 409 and r["code"] == "ssh-form", f"refusé : {body}")
                expect(not (s.tmp / "pc/pris").exists() and ssh_running() == 0, "rien n'a été lancé")
                pair()
                tab.js("document.querySelector('#pair .btn.primary').click()")
                dialog("Est-ce bien ton serveur")
                answer()
                dialog("Phrase secrète de ta clé")
                answer("fausse")
                dialog("Mot de passe SSH")
                expect(sshd.log("Failed password") == 0 and "fausse" not in sshd.sh("cat /tmp/log"), "phrase secrète fausse : elle ne part pas au serveur comme mot de passe")
                answer(button="ghost")
                time.sleep(.5)
                tab.js("document.querySelector('#pair .btn.primary').click()")
                dialog("Phrase secrète de ta clé")
                answer("phrase-de-la-cle")
                approve()
                expect(opened() and sshd.log("Accepted publickey") == 1 and sshd.log("Accepted password") == 0, "clé SSH : pas de mot de passe")
                # Pas le bon BlinkerCode au bout, tunnel interdit, empreinte changée, serveur absent : dit clairement, l'ancien tunnel reste
                me = {"host": "127.0.0.1", "user": "alex", "port": sshd.port}
                r = app("POST", "ssh", {**me, "port": 1})
                expect(r.get("code") == "ssh-net" and opened(), f"serveur SSH absent ({r.get('error')})")
                r = app("POST", "ssh", {**me, "key": "/home/pc/absente"})
                expect(r.get("code") == "ssh-key", "clé absente")
                sshd.stop()
                sshd.start("AllowTcpForwarding=no")
                r = app("POST", "ssh", me)
                expect(r.get("code") == "ssh-forward", f"tunnels interdits par le serveur ({r})")
                sshd.stop()
                sshd.start()
                r = app("POST", "ssh", me)
                expect(r["status"] == 200, "de nouveau permis")
                until("document.documentElement?.dataset.link === 'up'", "relié", 30)
                sshd.stop()
                sshd.sh("rm /etc/ssh/ssh_host_*; ssh-keygen -q -t ed25519 -N '' -f /etc/ssh/ssh_host_ed25519_key")
                sshd.start()
                n = sshd.log("Accepted")
                r = app("POST", "ssh", {**me, "accept": sshd.print()})
                expect(r.get("code") == "ssh-changed" and sshd.log("Accepted") == n, "empreinte changée : refusé, même en l'acceptant")
                until("document.documentElement?.dataset.link === 'down'", "hors ligne", 30)
                tab.js("location.hash = '#/parametres'")
                until("document.querySelector('.ssh-stop')?.textContent.includes('Attention')", "et le danger est écrit dans les paramètres", 15)
                shot("empreinte-changee")
                docker("exec", box, "sh", "-c", f"ssh-keygen -R '[127.0.0.1]:{sshd.port}'")
                tab.js("document.querySelector('[data-act=ssh-again]').click()")
                dialog("Est-ce bien ton serveur")
                answer()
                until("document.documentElement?.dataset.link === 'up'", "retirée puis vérifiée : relié", 30)
                # Retirer le tunnel, puis le PC
                until("!!document.querySelector('[data-act=ssh-off]')", "bouton pour le retirer")
                tab.js("document.querySelector('[data-act=ssh-off]').click()")
                until("document.documentElement?.dataset.link === 'down'", "tunnel retiré : plus joignable", 20)
                expect(ssh_running() == 0 and app("GET", "state")["ssh"] is None, f"ssh est arrêté ({ssh_running()} {app('GET', 'state')['ssh']})")
                r = app("POST", "ssh", me)
                expect(r.get("code") == "ssh-passphrase", "tunnel retiré : la phrase secrète est oubliée")
                r = app("POST", "ssh", {**me, "passphrase": "phrase-de-la-cle"})
                until("document.documentElement?.dataset.link === 'up'", "remis depuis un PC déjà relié", 30)
                r = app("POST", "unpair")
                time.sleep(.5)
                expect(r["told"] and ssh_running() == 0 and not s.devices() and app("GET", "state")["ssh"] is None, "déconnecté : prévenu par le tunnel, puis tout est fermé")
            log = docker("logs", box)
            expect("panicked" not in log.stdout + log.stderr, "aucune panne du noyau")
            chrome.close() if hasattr(chrome, "close") else None
    finally:
        docker("rm", "-f", sshd.name)
    print("Tout passe." if not bad else f"{len(bad)} échec(s)")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
