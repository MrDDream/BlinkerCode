#!/usr/bin/env python3
"""Sauvegarde chiffrée, clés d'accès, alertes du serveur et historique d'utilisation, sur un BlinkerCode isolé avec un appareil simulé.

    python3 tests/access.py        (demande openssl)"""
import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TMP = tempfile.TemporaryDirectory()
os.environ.update(BLINKERCODE_DATA=TMP.name + "/data", PROJECTS_ROOT=TMP.name + "/projets", BLINKERCODE_LANGUAGE="fr", BLINKERCODE_PASSWORD="")
Path(TMP.name, "projets", "atlas").mkdir(parents=True)

from blinkercode import alerts, backup, config, devices, passkeys, personal, projects, schedules, skills, tokens, watchdog  # noqa: E402
from blinkercode.util import ApiError  # noqa: E402

HOST = "helm.example.org:8443"
RP = "helm.example.org"
b64 = passkeys.b64
fails = []


def check(label, fn):
    try:
        fn()
        print("ok   ", label)
    except Exception as e:  # noqa: BLE001
        fails.append(label)
        print("ÉCHEC", label, "→", type(e).__name__, e)


def refused(fn, status=None):
    try:
        fn()
    except ApiError as e:
        assert status in (None, e.status), (e.status, str(e))
        return
    raise AssertionError("aurait dû être refusé")


def enc(v):
    """CBOR minimal, pour jouer le rôle de l'appareil."""
    def head(kind, n):
        return bytes([kind << 5 | n]) if n < 24 else bytes([kind << 5 | 24, n]) if n < 256 else bytes([kind << 5 | 25]) + n.to_bytes(2, "big")
    if isinstance(v, int):
        return head(0, v) if v >= 0 else head(1, -1 - v)
    if isinstance(v, bytes):
        return head(2, len(v)) + v
    if isinstance(v, str):
        return head(3, len(v.encode())) + v.encode()
    return head(5, len(v)) + b"".join(enc(k) + enc(x) for k, x in v.items())


class Key:
    """Clé d'accès simulée : clé privée openssl, réponses au format WebAuthn."""
    def __init__(self, rsa=False):
        self.pem = tempfile.mktemp(dir=TMP.name)
        self.id, self.count = os.urandom(32), 0
        algo = ["-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048"] if rsa else ["-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256"]
        subprocess.run(["openssl", "genpkey", *algo, "-out", self.pem], check=True, capture_output=True)
        if rsa:
            n = subprocess.run(["openssl", "rsa", "-in", self.pem, "-noout", "-modulus"], capture_output=True, text=True).stdout.split("=")[1]
            self.cose = {1: 3, 3: -257, -1: bytes.fromhex(n.strip()), -2: b"\x01\x00\x01"}
        else:
            der = subprocess.run(["openssl", "pkey", "-in", self.pem, "-pubout", "-outform", "DER"], capture_output=True).stdout
            self.cose = {1: 2, 3: -7, -1: 1, -2: der[-64:-32], -3: der[-32:]}

    def client(self, kind, challenge, origin="https://" + HOST, **more):
        return json.dumps({"type": kind, "challenge": challenge, "origin": origin, **more}).encode()

    def data(self, flags, rp=RP):
        self.count += 1
        return hashlib.sha256(rp.encode()).digest() + bytes([flags]) + self.count.to_bytes(4, "big")

    def create(self, options, flags=0x45, rp=RP, **more):
        auth = self.data(flags, rp) + bytes(16) + len(self.id).to_bytes(2, "big") + self.id + enc(self.cose)
        return {"name": "Essai", "client": b64(self.client("webauthn.create", options["challenge"], **more)),
                "attestation": b64(enc({"fmt": "none", "attStmt": {}, "authData": auth}))}

    def get(self, options, flags=0x05, rp=RP, kind="webauthn.get", **more):
        client, auth = self.client(kind, options["challenge"], **more), self.data(flags, rp)
        f = Path(TMP.name, "m")
        f.write_bytes(auth + hashlib.sha256(client).digest())
        sig = subprocess.run(["openssl", "dgst", "-sha256", "-sign", self.pem, f], capture_output=True).stdout
        return {"id": b64(self.id), "client": b64(client), "auth": b64(auth), "signature": b64(sig)}


def passkey_ok():
    for k in (Key(), Key(rsa=True)):
        passkeys.register(HOST, k.create(passkeys.register_options(HOST)))
        r = k.get(passkeys.login_options(HOST))
        assert passkeys.login(HOST, r) == "Essai"
        assert passkeys.login(HOST, r) is None, "réponse rejouée"
        assert passkeys.login(HOST, k.get(passkeys.login_options(HOST))) == "Essai"


def passkey_bad():
    k = Key()
    opt = lambda: passkeys.register_options(HOST)
    refused(lambda: passkeys.register(HOST, k.create(opt(), flags=0x41)))                     # personne non vérifiée
    refused(lambda: passkeys.register(HOST, k.create(opt(), origin="https://faux.example.org")))
    refused(lambda: passkeys.register(HOST, k.create(opt(), origin="http://" + RP)))
    refused(lambda: passkeys.register(HOST, k.create(passkeys.login_options(HOST))))           # défi d'un autre usage
    refused(lambda: passkeys.register(HOST, {}))
    refused(lambda: passkeys.register_options("192.168.1.10:8787"))
    good = k.create(opt())
    passkeys.register(HOST, good)
    refused(lambda: passkeys.register(HOST, good))
    lo = lambda: passkeys.login_options(HOST)
    bad = lambda r: passkeys.login(HOST, r) is None
    assert bad(k.get(lo(), flags=0x01)) and bad(k.get(lo(), rp="autre.org")) and bad(k.get(lo(), origin="https://autre.org"))
    assert bad(k.get(lo(), kind="webauthn.create")) and bad(k.get(lo(), crossOrigin=True)) and bad(k.get(passkeys.register_options(HOST)))
    r = k.get(lo())
    assert bad({**r, "signature": r["signature"][:-6] + "AAAAAA"}) and bad({"id": r["id"]}) and bad({})
    other = Key()
    other.id = k.id
    assert bad(other.get(lo())), "autre clé privée"
    assert passkeys.login("autre.org", k.get(lo())) is None
    real, passkeys.time = passkeys.time, type("T", (), {"time": staticmethod(lambda: time.time() - 1000)})
    old = lo()
    passkeys.time = real
    k.count += 5
    assert bad(k.get(old)), "défi périmé"
    assert passkeys.login(HOST, k.get(lo())) == "Essai"
    k.count = 0
    assert bad(k.get(lo())), "compteur revenu en arrière"
    passkeys.remove(b64(k.id))
    k.count = 100
    assert bad(k.get(lo())), "clé supprimée"
    for junk in (b"", b"\xff", b"\x5b" + b"\xff" * 8, b"\x81" * 50, os.urandom(60)):
        try:
            passkeys.cbor(junk)
        except (ValueError, UnicodeDecodeError):
            pass


def recovery_limit():
    """Refaire les codes de secours : le code se devine, les essais sont donc comptés comme ceux de la connexion."""
    from blinkercode import totp
    from blinkercode.web import account, auth
    secret = totp.new_secret()
    config.update(totp_secret=secret, totp_last=0, totp_recovery=[])
    step = int(time.time() // 30)
    wrong = "000000" if all(totp.code_at(secret, step + i) != "000000" for i in range(-3, 4)) else "111111"

    class Req:
        code = wrong

        def json(self):
            return {"code": self.code}

        def client_ip(self):
            return "203.0.113.9"
    r = Req()
    try:
        for _n in range(auth.FAIL_MAX):
            refused(lambda: account.r_2fa_recovery(r, None), 403)
        r.code = totp.code_at(secret, step)
        refused(lambda: account.r_2fa_recovery(r, None), 429)      # même le bon code attend
        auth._fails.clear()
        assert len(account.r_2fa_recovery(r, None)["recovery"]) == 8 and not any(auth._fails.values())
    finally:
        auth._fails.clear()
        config.update(totp_secret="", totp_last=0, totp_recovery=[])


def fill():
    config.update(coolify_token="jeton-tres-secret", display_name="Alex", public_url="https://a.example.org", claude_bin="/nulle/part")
    config.set_password("mot de passe local")
    config.set_project_meta("atlas", name="Atlas", claude_trusted=True)
    config.set_title("claude", "abc", "Mon titre")
    skills.save({"name": "relire", "description": "Quand on relit", "body": "Lis tout", "all": True})
    schedules.save({"title": "Disque", "kind": "command", "text": "df", "when": {"type": "daily", "time": "09:00"}, "tz": "Europe/Paris"})
    projects.set_icon("atlas", b"\x89PNG\r\n\x1a\nxx", "png")
    pub = "04" + Key().cose[-2].hex()
    k = Key()
    pub = "04" + k.cose[-2].hex() + k.cose[-3].hex()
    devices.restore([{"pub": pub, "key": "ab" * 32, "status": "active", "name": "Mobile"}, {"pub": "04", "key": "x", "status": "active"}])
    assert len(devices.saved()) == 1


def round_trip():
    fill()
    refused(lambda: backup.create("court"))
    blob = backup.create("une phrase assez longue")
    assert b"jeton" not in blob and blob != backup.create("une phrase assez longue")
    refused(lambda: backup.unseal(blob, "une autre phrase"), 403)
    refused(lambda: backup.unseal(blob[:100] + bytes([blob[100] ^ 1]) + blob[101:], "une phrase assez longue"), 403)
    refused(lambda: backup.unseal(b"nimporte quoi", "x"))
    d = backup.unseal(blob, "une phrase assez longue")
    s = d["parts"]["settings"]
    assert not {"password_hash", "secret", "access", "passkeys", "totp_secret", "oidc_client_secret"} & set(s), s.keys()
    info = backup.summary(d)
    assert info["counts"] == {"settings": 1, "skills": 1, "schedules": 1, "images": 1, "devices": 1}, info
    # Un autre état : la restauration complète sans effacer
    sid = next(iter(schedules._load()))
    pw = config.load()["password_hash"]
    schedules.delete(sid)
    skills.delete("relire")
    skills.save({"name": "ici", "description": "d", "body": "b"})
    projects.remove_icon("atlas")
    devices.revoke(devices.saved()[0]["id"])
    config.remove_project_meta("atlas")
    config.set_project_meta("autre", name="Autre")
    config.update(coolify_token="", display_name="Autre", titles={})
    r = backup.restore(d, ["settings", "skills", "schedules", "images"])
    assert r["skipped"] == ["claude_bin"], r
    assert config.get("coolify_token") == "jeton-tres-secret" and config.title_of("claude", "abc") == "Mon titre"
    assert config.load()["password_hash"] == pw and "claude_trusted" not in config.project_meta("atlas")
    assert set(config.load()["projects"]) == {"atlas", "autre"} and set(skills._load()) == {"ici", "relire"}
    assert Path(TMP.name, "projets/atlas/.claude/skills/relire/SKILL.md").is_file()
    assert r["paused"] == 1 and not schedules.listing()[0]["enabled"] and projects.icon_file("atlas")
    assert devices.saved() == [], "les appareils ne reviennent que si on le demande"
    keep = config.DATA_DIR / "avant-restauration"
    assert json.loads((keep / "config.json").read_text())["display_name"] == "Autre" and keep.stat().st_mode & 0o77 == 0
    backup.restore(d, ["devices"])
    assert devices.saved()[0]["name"] == "Mobile"
    refused(lambda: backup.restore(d, []))


def crafted():
    """Un fichier bien chiffré mais au contenu étrange ne casse rien et n'écrit pas hors du dossier."""
    d = {"parts": {"settings": {"projects": {"../x": {"name": "a"}, "bon": "pas un objet"}, "forges": ["x"], "password_hash": "x", "notify_done": "oui", "projects_root": "/nulle/part"},
                   "skills": {"../../x": {"description": "a", "body": "b"}, "ok": {"description": 3, "body": "b"}}, "schedules": {"0123456789ab": {"kind": "command"}, "z": 1},
                   "images": {"icons": {"../../evil.png": base64.b64encode(b"x").decode(), "a.html": "eA==", "b.png": "%%"}, "avatar": 5}, "devices": {"list": "x", "mobile_enabled": "x"}}}
    pw, sk = config.load()["password_hash"], set(skills._load())
    r = backup.restore(d, list(backup.PARTS))
    assert "notify_done" in r["skipped"] and "projects_root" in r["skipped"], r
    assert config.load()["password_hash"] == pw and set(skills._load()) == sk and "../x" not in config.load()["projects"]
    assert not list(Path(TMP.name).rglob("evil*")) and not list(Path(TMP.name).rglob("a.html"))
    schedules.listing()


def server_alerts():
    at = alerts.after(0)["last"]
    got = lambda: [(a["key"], a["kind"]) for a in alerts.after(at)["alerts"]]
    watchdog.gauges(92, 50, 1000)
    watchdog.gauges(95, 50, 1060)
    assert got() == [("server:disk", "failed")], got()
    watchdog._told = None                          # redémarrage : pas répété
    watchdog.gauges(91, 97, 1100)
    watchdog.gauges(88, 97, 1300)                  # mémoire pleine depuis 200 s : pas encore
    assert got() == [("server:disk", "failed")], got()
    watchdog.gauges(80, 97, 1401)
    assert got() == [("server:disk", "clear"), ("server:mem", "failed")], got()
    watchdog.gauges(80, 60, 1500)
    assert got() == [("server:disk", "clear"), ("server:mem", "clear")], got()

    class Tool:
        runs, active = {"u1": ("d1", "failed"), "u2": ("e1", "finished")}, []
        apps = lambda s: [{"uuid": "u1", "name": "un"}, {"uuid": "u2", "name": "deux"}]
        deployments = lambda s: [{"app": x} for x in s.active]
        app_deployments = lambda s, u, n: [{"uuid": s.runs[u][0], "status": s.runs[u][1], "label": "corrige"}]
    tool, link = Tool(), {"u1": "atlas", "u2": ""}
    dep = lambda: [x for x in got() if x[0].startswith("deploy")]
    watchdog.deployments(tool, link, 10_000)
    assert dep() == [], "échec d'avant la veille annoncé"
    tool.active = ["un"]
    watchdog.deployments(tool, link, 10_060)
    tool.active, tool.runs["u1"] = [], ("d2", "failed")
    watchdog.deployments(tool, link, 10_120)
    watchdog.deployments(tool, link, 10_180)
    assert dep() == [("deploy:u1", "failed")], dep()
    assert alerts.after(at)["alerts"][-1]["title"].endswith("un")
    tool.runs = {"u1": ("d3", "finished"), "u2": ("e2", "failed")}
    watchdog.deployments(tool, link, 10_400)       # passage complet : échec éclair vu aussi
    assert dep() == [("deploy:u1", "clear"), ("deploy:u2", "failed")], dep()
    assert alerts.after(at)["alerts"][-1]["open"] == "deploys"
    # Veille complète, plateforme comprise : une application reliée à aucun projet est suivie aussi
    real, stats = watchdog.deployer.require, watchdog.system.stats
    watchdog.deployer.require, watchdog.deployer.configured = (lambda: tool), (lambda: True)
    watchdog.system.stats = lambda p: {"disk_used": 1, "disk_total": 10, "mem_used": 1, "mem_total": 10}
    tool.runs["u2"] = ("e3", "failed")
    before = alerts.after(at)["last"]
    watchdog.tick(20_000)
    assert [a["key"] for a in alerts.after(before)["alerts"]] == ["deploy:u2"]
    watchdog.deployer.require, watchdog.system.stats = real, stats


def history():
    """Conversations fabriquées : lignes répétées, conversation reprise, ajout au fil de l'eau, copie de branche."""
    from datetime import datetime, timezone
    home, config.HOME = config.HOME, Path(TMP.name, "maison")
    os.environ["CODEX_HOME"] = str(config.HOME / ".codex")
    d, c = config.HOME / ".claude/projects/x", config.HOME / ".codex/sessions/2026"
    d.mkdir(parents=True), c.mkdir(parents=True)
    now = datetime.now(timezone.utc).isoformat()
    root = Path(TMP.name, "projets")

    def line(mid, out, cwd):
        u = {"input_tokens": 1, "cache_creation_input_tokens": 10, "cache_read_input_tokens": 100, "output_tokens": out}
        return json.dumps({"timestamp": now, "cwd": str(cwd), "message": {"id": mid, "model": "claude-opus-5-6", "usage": u}}) + "\n"
    f = d / "a.jsonl"
    from blinkercode import branches
    f.write_text(line("m1", 5, root / "atlas") + line("m1", 7, root / "atlas") + "pas du json \"usage\"\n" + line("m2", 3, branches.base_dir("atlas") / "essai"))
    (d / "reprise.jsonl").write_text(line("m1", 7, root / "atlas"))
    count = {"input_tokens": 50, "cached_input_tokens": 40, "output_tokens": 6}
    ev = json.dumps({"timestamp": now, "payload": {"type": "token_count", "info": {"last_token_usage": count, "total_token_usage": {"total_tokens": 56}}}}) + "\n"
    (c / "b.jsonl").write_text(json.dumps({"type": "session_meta", "payload": {"cwd": str(root / "atlas" / "sous")}}) + "\n"
                               + json.dumps({"type": "turn_context", "payload": {"model": "gpt-6"}}) + "\n" + ev + ev)
    tokens.scan()
    tokens._run["at"] = time.time()
    r = tokens.report(7, "Europe/Paris")
    assert r["total"] == {"claude": [2, 20, 200, 10], "codex": [10, 0, 40, 6]}, r["total"]
    assert {p["slug"] for p in r["projects"]} == {"atlas"}, r["projects"]
    assert len(r["series"]) == 7 and sum(bool(s["agents"]) for s in r["series"]) == 1
    half = line("m3", 9, "/ailleurs")
    with open(f, "a") as h:
        h.write(half[:40])
    tokens.scan()
    with open(f, "a") as h:
        h.write(half[40:])
    tokens._db = None                              # relu depuis le disque
    tokens.scan()
    r = tokens.report(30, "Fuseau/Inconnu", "week")
    assert r["total"]["claude"] == [3, 30, 300, 19] and {p["slug"] for p in r["projects"]} == {"atlas", ""}, r
    refused(lambda: tokens.report(3))
    assert b"atlas" in tokens._file().read_bytes() and b"json" not in tokens._file().read_bytes().replace(b".jsonl", b"")
    config.HOME = home


def preferences():
    pin = {"slug": "atlas", "agent": "claude", "id": "abc-1", "title": "Un titre"}
    r = personal.save({"pins": [pin, pin], "snippets": ["un", "un", " ", "deux"]})
    assert len(r["pins"]) == 1 and r["snippets"] == ["un", "deux"], r
    r = personal.save({"home": [{"id": "recent", "on": False}, {"id": "inconnu"}, {"id": "todo", "on": True}]})
    assert [b["id"] for b in r["home"]] == ["recent", "todo", "agents", "digest", "tasks", "pins"] and r["snippets"] == ["un", "deux"], r
    home = {b["id"]: b for b in personal.save({"home": [{"id": "todo", "on": True, "wide": True}, {"id": "recent", "on": True, "wide": False}]})["home"]}
    assert home["todo"]["wide"] and not home["recent"]["wide"] and home["agents"]["wide"] and not home["pins"]["on"], home
    side = personal.save({"side": [{"id": "terminal", "on": False}, {"id": "../x", "on": True}, {"id": "home", "on": True}]})["side"]
    assert [b["id"] for b in side[:3]] == ["terminal", "home", "projets"] and not side[0]["on"] and len(side) == len(personal.SIDE), side
    assert not next(b for b in side if b["id"] == "agents")["on"] and personal.get()["snippets"] == ["un", "deux"], side
    config.set_title("claude", "abc-1", "Renommée")
    assert personal.get()["pins"][0]["title"] == "Renommée"
    # Archives : une par une ou plusieurs à la fois, sans double ; les plus anciennes ressortent au-delà de la limite
    d = personal.save({"archive": pin})
    assert d["archived"][0]["title"] == "Renommée" and len(d["pins"]) == 1, d
    d = personal.save({"archive": [pin, {**pin, "id": "abc-2"}]})
    assert [p["id"] for p in d["archived"]] == ["abc-1", "abc-2"], d
    assert [p["id"] for p in personal.save({"unarchive": {"agent": "claude", "id": "abc-1"}})["archived"]] == ["abc-2"]
    d = personal.save({"archive": [{**pin, "id": f"n-{i}"} for i in range(personal.MAX_ARCHIVED)]})["archived"]
    assert len(d) == personal.MAX_ARCHIVED and d[0]["id"] == "n-0", len(d)
    for bad in ({"archive": 3}, {"archive": [{**pin, "id": "../x"}]}, {"unarchive": "x"}, {"pins": [{**pin, "slug": "../x"}]}, {"pins": [{**pin, "agent": "A B"}]}, {"pins": 3}, {"snippets": ["x" * 9000]}, {"home": ["x"]}, {"side": 4}):
        refused(lambda: personal.save(bad))
    config.update(personal={"pins": "abîmé"})
    assert personal.get()["pins"] == [] and len(personal.get()["home"]) == 6


check("clés d'accès : ajout et connexion, ES256 et RS256, réponse rejouée refusée", passkey_ok)
check("clés d'accès : faux site, personne non vérifiée, mauvais défi, copie, suppression", passkey_bad)
check("codes de secours : essais comptés, puis refusés", recovery_limit)
check("sauvegarde : chiffrée, sans la connexion, restaurée sans rien effacer", round_trip)
check("sauvegarde : contenu fabriqué", crafted)
check("alertes du serveur : disque, mémoire, déploiement, sans répétition", server_alerts)
check("historique d'utilisation : chaque échange compté une fois, reprise de la lecture", history)
check("préférences : épingles, messages enregistrés, blocs de l'accueil", preferences)
TMP.cleanup()
print("\nTout est OK" if not fails else f"\n{len(fails)} échec(s)")
sys.exit(1 if fails else 0)
