#!/usr/bin/env python3
"""Mise à jour en un clic et application Android proposée aux téléphones.

    python3 tests/selfupdate.py
Rien ne touche au vrai BlinkerCode ni au réseau : dépôt Git local, faux systemctl, faux GitHub, dossier temporaire."""
import hashlib
import http.server
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = Path(tempfile.mkdtemp(prefix="blinkercode-maj-"))
for k in [k for k in os.environ if k.startswith(("BLINKERCODE_", "HELMSHELL_", "COOLIFY_", "DOKPLOY_"))] + ["TMUX", "TMUX_PANE"]:
    os.environ.pop(k, None)
os.environ.update(HOME=str(BASE), BLINKERCODE_DATA=str(BASE / "data"), TMUX_TMPDIR=str(BASE), PATH=f"{BASE / 'bin'}:{os.environ['PATH']}",
                  GIT_CONFIG_GLOBAL="/dev/null", GIT_AUTHOR_NAME="Alex", GIT_AUTHOR_EMAIL="alex@example.com", GIT_COMMITTER_NAME="Alex",
                  GIT_COMMITTER_EMAIL="alex@example.com")
(BASE / "data").mkdir()
(BASE / "bin").mkdir()
sys.path.insert(0, str(ROOT))
from blinkercode import antigravity, apk_signature, claude, config, desktop_app, installer, mobile_app, projects, selfupdate, updates  # noqa: E402
from blinkercode.mobile_routes import allowed  # noqa: E402
from blinkercode.util import ApiError, host_run, run, tmux_cmd  # noqa: E402

failures = 0


def check(label, fn):
    global failures
    try:
        fn()
        print("ok   ", label)
    except Exception as e:  # noqa: BLE001
        failures += 1
        print("ÉCHEC", label, "→", type(e).__name__, e)


def git(*a, cwd):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


# --- Dépôt officiel et installation, avec un faux systemctl qui « démarre » la version présente sur le disque ----------
SRC, APP, MARK = BASE / "officiel", BASE / "app", selfupdate.MARK
(BASE / "bin/systemctl").write_text(f"""#!/bin/bash
echo "$*" >> {BASE}/systemctl.log
case "$*" in
  *restart*) v=$(cat {APP}/VERSION); [ -f {APP}/plante ] || echo "$v" > {MARK} ;;
  *is-active*) [ ! -f {APP}/plante ] ;;
  *MainPID*) cat {BASE}/pid ;;
esac
""")
(BASE / "bin/journalctl").write_text("#!/bin/bash\necho 'Traceback : exemple'\n")
for f in ("systemctl", "journalctl"):
    (BASE / "bin" / f).chmod(0o755)


def release(version, **files):
    (SRC / "VERSION").write_text(version + "\n")
    for name, text in files.items():
        (SRC / name.replace("__", "/").replace("_py", ".py")).write_text(text)
    git("add", "-A", cwd=SRC)
    git("commit", "-qm", version, cwd=SRC)
    git("tag", "v" + version, cwd=SRC)


(SRC / "blinkercode").mkdir(parents=True)
git("init", "-qb", "main", cwd=SRC)
release("1.0.0", server_py="print(1)\n", gateway_py="print(1)\n", blinkercode__a_py="a = 1\n")
git("clone", "-q", str(SRC), str(APP), cwd=BASE)
selfupdate.REPO, updates.REPO_DIR, selfupdate.WAIT = str(SRC), APP, 6
offer = {"available": True, "latest": "1.1.0"}
updates.check = lambda force=False: dict(offer)
version = lambda: (APP / "VERSION").read_text().strip()  # noqa: E731


def update(to):
    offer.update(latest=to)
    selfupdate.start()
    end = time.time() + 40
    while installer.running():
        assert time.time() < end, installer.progress()
        time.sleep(0.1)
    return installer.progress()


def plans():
    assert selfupdate.plan() == {"how": "", "why": "manual"}  # pas de service : lancé à la main
    try:
        selfupdate.start()
        raise AssertionError("lancé à la main, mais accepté")
    except ApiError as e:
        assert e.status == 409
    (BASE / "pid").write_text(f"{os.getpid()}\n")
    assert selfupdate.plan() == {"how": "git", "why": ""}


def git_ok():
    release("1.1.0", blinkercode__a_py="a = 2\n")
    (APP / "notes.txt").write_text("fichier de la personne")
    job = update("1.1.0")
    assert job["state"] == "done" and version() == "1.1.0" and job["target"] == "1.1.0", job
    assert (APP / "notes.txt").exists() and git("status", "--porcelain", cwd=APP) == "?? notes.txt"
    assert run(tmux_cmd("has-session", "-t", "=_installation"), timeout=5)[0] != 0


def git_only_release():
    (SRC / "blinkercode/a.py").write_text("a = 'pas encore publié'\n")
    git("commit", "-qam", "suite", cwd=SRC)
    offer.update(available=False)
    try:
        selfupdate.start()
        raise AssertionError("déjà à jour, mais accepté")
    except ApiError as e:
        assert e.status == 409
    offer.update(available=True)
    job = update("1.1.0")
    assert job["state"] == "done" and (APP / "blinkercode/a.py").read_text() == "a = 2\n"  # le tag, pas la branche


def git_broken_code():
    release("1.2.0", blinkercode__a_py="a = (\n")
    before = git("rev-parse", "HEAD", cwd=APP)
    (BASE / "systemctl.log").write_text("")
    job = update("1.2.0")
    assert job["state"] == "failed" and job["error"] == "code" and version() == "1.1.0" and git("rev-parse", "HEAD", cwd=APP) == before, job
    assert "restart" not in (BASE / "systemctl.log").read_text()


def git_rollback():
    release("1.3.0", blinkercode__a_py="a = 3\n", plante="")
    job = update("1.3.0")
    assert job["state"] == "failed" and job["error"] == "rolled-back" and version() == "1.1.0" and "exemple" in job["log"], job
    assert MARK.read_text().strip() == "1.1.0"


def git_local_changes():
    (SRC / "plante").unlink()
    release("1.4.0", blinkercode__a_py="a = 4\n")
    (APP / "blinkercode/a.py").write_text("a = 'à moi'\n")
    job = update("1.4.0")
    assert job["state"] == "failed" and job["error"] == "local" and (APP / "blinkercode/a.py").read_text() == "a = 'à moi'\n", job
    git("checkout", "-q", "--", "blinkercode/a.py", cwd=APP)
    assert update("1.4.0")["state"] == "done" and version() == "1.4.0"
    job = update("9.9.9")
    assert job["error"] == "download" and version() == "1.4.0", job


def strange_version():
    for v in ("1.4.0; id", "$(id)", "1.4", "", "v1.5.0"):
        offer.update(latest=v)
        try:
            selfupdate.start()
            raise AssertionError(f"version acceptée : {v}")
        except ApiError as e:
            assert e.status == 409


def closed_to_phones():
    for method in ("GET", "POST"):
        assert not allowed(method, "/m/api/update"), method
    for bad in ("blinkercode",):
        try:
            installer.start(bad)
            raise AssertionError("lancé par la route des installations")
        except ApiError as e:
            assert e.status == 404


def coolify_way():
    calls = []
    os.environ.update(BLINKERCODE_TMUX_SOCKET=str(BASE / "absent"), BLINKERCODE_DOCKER="1", COOLIFY_RESOURCE_UUID="abc123")
    try:
        selfupdate.coolify.configured = lambda: False
        assert selfupdate.plan() == {"how": "", "why": "coolify"}
        selfupdate.coolify.configured = lambda: True
        selfupdate.coolify._call = lambda method, path, body=None, timeout=15: calls.append((method, path)) or {}
        assert selfupdate.plan()["how"] == "coolify"
        offer.update(latest="99.0.0")
        selfupdate.image_ready = lambda v: False
        try:
            selfupdate.start()
            raise AssertionError("image absente, mais accepté")
        except ApiError as e:
            assert e.status == 409 and not calls
        selfupdate.image_ready = lambda v: True
        assert selfupdate.start()["state"] == "running" and calls == [("POST", "/services/abc123/restart?latest=true")], calls
        selfupdate.started()  # redémarré avec la même version : l'image n'a pas changé
        wait(lambda: not installer.running())
        assert installer.progress()["error"] == "image"
        selfupdate.start()
        selfupdate.__version__ = "99.0.0"
        selfupdate.started()
        wait(lambda: not installer.running())
        assert installer.progress()["state"] == "done" and MARK.read_text() == "99.0.0\n"
    finally:
        for k in ("BLINKERCODE_TMUX_SOCKET", "BLINKERCODE_DOCKER", "COOLIFY_RESOURCE_UUID"):
            os.environ.pop(k, None)


def wait(fn, seconds=10):
    end = time.time() + seconds
    while not (r := fn()):
        assert time.time() < end, "trop long"
        time.sleep(0.05)
    return r


# --- Application Android : une vraie signature v2, faite ici avec une petite clé d'essai -----------------------------
def der(tag, body):
    n = len(body)
    return bytes([tag]) + (bytes([n]) if n < 128 else bytes([0x82]) + n.to_bytes(2, "big")) + body


def make_key():
    out = subprocess.run(["openssl", "genrsa", "-traditional", "2048"], capture_output=True, text=True)
    if out.returncode:
        out = subprocess.run(["openssl", "genrsa", "2048"], capture_output=True, text=True, check=True)
    pem = BASE / f"cle{time.time_ns()}.pem"
    pem.write_text(out.stdout)
    return pem, subprocess.run(["openssl", "rsa", "-in", str(pem), "-pubout", "-outform", "DER"], capture_output=True, check=True).stdout


def signed_apk(key, content=b"contenu", algorithm=0x0103):
    import struct
    pem, spki = key
    pack = lambda b: struct.pack("<I", len(b)) + b  # noqa: E731
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("classes.dex", content * 300_000)
    data = buf.getvalue()
    end = data.rfind(b"PK\x05\x06")
    directory = struct.unpack_from("<I", data, end + 16)[0]
    name = apk_signature.RSA[algorithm][0]
    digest = apk_signature._content(data, directory, directory, end, name)
    cert = der(0x30, der(0x30, spki))
    signed = pack(pack(struct.pack("<I", algorithm) + pack(digest))) + pack(pack(cert)) + pack(b"")
    sig = subprocess.run(["openssl", "dgst", "-" + name, "-sign", str(pem)], input=signed, capture_output=True, check=True).stdout
    signer = pack(signed) + pack(pack(struct.pack("<I", algorithm) + pack(sig))) + pack(spki)
    value = pack(pack(signer))
    pair = struct.pack("<QI", len(value) + 4, 0x7109871A) + value
    size = len(pair) + 24
    block = struct.pack("<Q", size) + pair + struct.pack("<Q", size) + apk_signature.MAGIC
    tail = bytearray(data[end:])
    struct.pack_into("<I", tail, 16, directory + len(block))
    return data[:directory] + block + data[directory:end] + bytes(tail), hashlib.sha256(cert).hexdigest()


OURS, OTHER = make_key(), make_key()
good, mobile_app.CERTIFICATE = signed_apk(OURS)
FOLDER = BASE / "data/app"
served = {"body": good, "status": 200, "hits": 0}


class GitHub(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        served["hits"] += 1
        served["path"] = self.path
        body = served["body"] if "files" not in served else served["files"].get(self.path)
        self.send_response(404 if body is None else served["status"])
        body = body or b""
        if served["status"] == 302:
            self.send_header("Location", served["to"])
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except ConnectionError:  # refusé avant la fin : c'est ce qu'on attend dans certains essais
            pass

    def log_message(self, *a):
        pass


def agent_scripts():
    """Dans l'image Docker, le code est dans /opt/blinkercode : un agent, sur l'hôte, ne peut rien y lancer."""
    (projects.root() / "essai").mkdir(parents=True, exist_ok=True)
    cmd = claude._claude_cmd("essai")
    s = json.loads(cmd[cmd.index("--settings") + 1])
    used = [s["statusLine"]["command"], s["hooks"]["PreToolUse"][0]["hooks"][0]["command"], json.loads(antigravity._settings())["statusLine"]["command"]]
    for command, name in zip(used, ("statusline.py", "form_hook.py", "agy_statusline.py"), strict=True):
        copy = config.DATA_DIR / "mcp" / name
        assert command == f"python3 {copy}", command
        assert copy.read_text() == (ROOT / "blinkercode" / name).read_text(), name
    copy.write_text("ancienne version")
    antigravity._settings()
    assert "ancienne" not in copy.read_text()


def signature():
    f = BASE / "essai.apk"
    for algorithm in apk_signature.RSA:
        data, cert = signed_apk(OURS, algorithm=algorithm)
        f.write_bytes(data)
        assert apk_signature.verify(f, cert) and apk_signature.signers(f) == {cert}
    for i in (100, len(good) // 2, len(good) - 30):
        b = bytearray(good)
        b[i] ^= 1
        f.write_bytes(b)
        assert not apk_signature.verify(f, mobile_app.CERTIFICATE), i
    # Contenu signé par une autre clé qui annonce notre certificat
    forged, theirs = signed_apk(OTHER)
    f.write_bytes(forged)
    assert not apk_signature.verify(f, mobile_app.CERTIFICATE) and apk_signature.verify(f, theirs)
    for data in (b"", b"PK", good[:-1], good + b"x", b"\0" * 5000):
        f.write_bytes(data)
        assert not apk_signature.verify(f, mobile_app.CERTIFICATE) and not apk_signature.signers(f)


def names():
    return sorted(p.name for p in FOLDER.iterdir()) if FOLDER.exists() else []


def apk_fetch():
    mobile_app.__version__ = "2.0.0"
    assert mobile_app.fetch() and names() == ["BlinkerCode-Android-v2.0.0.apk"] and served["path"] == "/v2.0.0/BlinkerCode-Android-v2.0.0.apk"
    assert mobile_app.info()["version"] == "2.0.0"
    hits = served["hits"]
    assert not mobile_app.fetch() and served["hits"] == hits  # déjà là


def apk_failures():
    mobile_app.__version__ = "2.1.0"
    for change in ({"status": 404}, {"body": good[:-50]}, {"body": signed_apk(OTHER)[0]}, {"status": 302, "to": "http://127.0.0.1:1/x.apk"},
                   {"status": 302, "to": "https://example.com/x.apk"}):
        keep = dict(served)
        served.update(change)
        try:
            mobile_app.fetch()
            raise AssertionError(f"accepté : {list(change)}")
        except (OSError, ValueError):
            pass
        finally:
            served.clear()
            served.update(keep)
        assert names() == ["BlinkerCode-Android-v2.0.0.apk"], names()  # l'ancienne reste proposée
    assert mobile_app.fetch() and names() == ["BlinkerCode-Android-v2.1.0.apk"]  # puis elle est remplacée


def apk_own_build():
    mobile_app.__version__ = "2.2.0"
    own = FOLDER / "BlinkerCode-Android-v2.1.5.apk"
    own.write_bytes(signed_apk(OTHER)[0])
    hits = served["hits"]
    assert not mobile_app.fetch() and served["hits"] == hits and own.exists() and len(names()) == 2
    own.unlink()


def apk_when():
    hits = served["hits"]
    mobile_app.refresh()
    time.sleep(0.2)
    assert served["hits"] == hits  # accès mobile désactivé
    config.update(mobile_enabled=True, update_check=False)
    mobile_app.refresh()
    time.sleep(0.2)
    assert served["hits"] == hits  # vérification des mises à jour désactivée
    config.update(update_check=True)
    mobile_app.refresh()
    mobile_app.refresh()
    wait(lambda: names() == ["BlinkerCode-Android-v2.2.0.apk"])
    assert served["hits"] == hits + 1


def desk_app(kind):
    import base64
    import json
    exe = b"MZ" + b"x" * 700_000
    key = BASE / "windows.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", str(key)], check=True, capture_output=True)
    sys.path.insert(0, str(ROOT / "desktop/tools"))
    import signer
    system = "Windows" if kind == "exe" else "Linux"
    named = BASE / f"BlinkerCode-{system}-v3.0.0.{kind}"
    named.write_bytes(exe)
    card, public = signer.sign(named, key)
    assert len(public) == 64 and len(base64.b64decode(card["signature"])) == 64
    mine = lambda: [n for n in names() if system in n and f".{kind}" in n]  # noqa: E731
    desktop_app.__version__ = "3.0.0"
    FOLDER.mkdir(parents=True, exist_ok=True)
    (FOLDER / f"BlinkerCode-{system}-v2.0.0.{kind}").write_bytes(b"ancien")
    old = {"version": "2.0.0", "sha256": "0" * 64, "signature": "A" * 86 + "=="}
    (FOLDER / f"BlinkerCode-{system}-v2.0.0.{kind}.sig").write_text(json.dumps(old))
    keep = mine()
    files, good_files = {}, {f"/v3.0.0/{named.name}": exe, f"/v3.0.0/{named.name}.sig": json.dumps(card).encode()}
    served["files"] = files
    for change in ({}, {f".{kind}": exe[:-1]}, {f".{kind}": exe + b"x"}, {".sig": b"{}"}, {".sig": json.dumps({**card, "version": "3.0.1"}).encode()}, {".sig": json.dumps({**card, "sha256": "0" * 64}).encode()}):
        files.clear()
        files.update({k: change.get(k[-4:], v) for k, v in good_files.items()} if change else {})
        try:
            desktop_app.fetch(kind)
            raise AssertionError(f"accepté : {list(change)}")
        except (OSError, ValueError):
            pass
        assert mine() == keep and desktop_app.info(kind)["version"] == "2.0.0", mine()  # l'ancien reste proposé
    files.update(good_files)
    config.update(update_check=False)
    desktop_app.refresh(kind)
    time.sleep(0.2)
    assert mine() == keep  # vérification des mises à jour désactivée
    config.update(update_check=True)
    desktop_app.refresh(kind)
    wait(lambda: desktop_app.info(kind)["version"] == "3.0.0" and len(mine()) == 2)
    info = desktop_app.info(kind)
    assert {k: info[k] for k in card} == card and info["size"] == len(exe) and not desktop_app.fetch(kind)
    served.pop("files")


try:
    github = http.server.ThreadingHTTPServer(("127.0.0.1", 0), GitHub)
    threading.Thread(target=github.serve_forever, daemon=True).start()
    mobile_app.DOWNLOADS = f"http://127.0.0.1:{github.server_address[1]}"
    for label, fn in [
        ("installation reconnue : service, ou lancée à la main", plans),
        ("mise à jour : version suivante, fichiers de la personne gardés", git_ok),
        ("la version publiée, jamais le code pas encore publié", git_only_release),
        ("code illisible : refusé avant le redémarrage", git_broken_code),
        ("nouvelle version qui ne démarre pas : retour à celle d'avant", git_rollback),
        ("dossier modifié, version introuvable : rien ne change", git_local_changes),
        ("numéro de version étrange : refusé", strange_version),
        ("fermé aux téléphones et à la route des installations", closed_to_phones),
        ("Coolify : image attendue, relance, fin constatée", coolify_way),
        ("scripts lancés par les IA : dans le dossier de données, que l'hôte voit", agent_scripts),
        ("signature des APK : vraie, altérée, autre clé", signature),
        ("application Android : récupérée une fois", apk_fetch),
        ("application Android : échec, l'ancienne reste ; réussite, elle part", apk_failures),
        ("application Android compilée par la personne : intacte", apk_own_build),
        ("application Android : seulement si l'accès mobile est activé", apk_when),
        *((f"application de bureau (.{k}) : complète et avec sa fiche, sinon l'ancienne reste", lambda k=k: desk_app(k)) for k in ("exe", "deb", "rpm")),
    ]:
        check(label, fn)
finally:
    run(["tmux", "kill-server"], timeout=5)
    shutil.rmtree(BASE, ignore_errors=True)
print("\nTout est OK" if not failures else f"\n{failures} échec(s)")
sys.exit(1 if failures else 0)
