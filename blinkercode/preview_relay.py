#!/usr/bin/env python3
"""Relais de l'aperçu du site, lancé sur la machine des projets (BlinkerCode peut tourner dans un conteneur, d'où
« localhost » n'est pas celui des serveurs de développement). Il n'écoute que sur un socket Unix, réservé au compte.

Première ligne reçue : « LISTE » → les ports ouverts par ce compte ; « PORT n » → tunnel vers 127.0.0.1:n."""
import json
import os
import re
import select
import socket
import sys
import threading
import time

IDLE = 1800  # s sans connexion : le relais s'arrête
state = {"open": 0, "last": time.time()}
lock = threading.Lock()


def listening():
    """{inode: port} des ports TCP en écoute de ce compte, joignables par la boucle locale."""
    out = {}
    for name in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            lines = open(name).read().splitlines()[1:]
        except OSError:
            continue
        for x in (line.split() for line in lines):
            if len(x) > 9 and x[3] == "0A" and x[7] == str(os.getuid()):
                addr, _s, port = x[1].partition(":")
                if addr in ("00000000", "0100007F", "0" * 32, "0" * 24 + "01000000"):
                    out[x[9]] = int(port, 16)
    return out


def ports():
    inodes, found = listening(), {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        base = f"/proc/{pid}"
        try:
            fds = os.listdir(base + "/fd")
            for fd in fds:
                m = re.match(r"socket:\[(\d+)\]", os.readlink(f"{base}/fd/{fd}"))
                if m and m[1] in inodes:
                    cmd = open(base + "/cmdline").read().replace("\0", " ").strip()
                    found[inodes[m[1]]] = {"port": inodes[m[1]], "cwd": os.readlink(base + "/cwd"), "cmd": cmd[:120]}
        except OSError:
            continue
    return sorted(found.values(), key=lambda x: x["port"])


def pump(a, b):
    a.setblocking(True)
    b.setblocking(True)
    ends = {a: b, b: a}
    while ends:
        ready = select.select(list(ends), [], [], 3600)[0]
        if not ready:
            return
        for s in ready:
            data = s.recv(65536)
            if data:
                ends_to = b if s is a else a
                ends_to.sendall(data)
            else:
                try:
                    (b if s is a else a).shutdown(socket.SHUT_WR)
                except OSError:
                    return
                ends.pop(s, None)


def connect(port):
    for host in ("127.0.0.1", "::1"):
        try:
            return socket.create_connection((host, port), 5)
        except OSError:
            continue
    return None


def serve(c):
    with lock:
        state["open"] += 1
    up = None
    try:
        c.settimeout(10)
        line = b""
        while not line.endswith(b"\n") and len(line) < 32:
            x = c.recv(1)
            if not x:
                return
            line += x
        if line == b"LISTE\n":
            c.sendall(json.dumps(ports()).encode())
            return
        m = re.fullmatch(rb"PORT (\d{1,5})\n", line)
        up = connect(int(m[1])) if m and 0 < int(m[1]) < 65536 else None
        c.sendall(b"+" if up else b"-")
        if up:
            pump(c, up)
    except OSError:
        pass
    finally:
        c.close()
        if up:
            up.close()
        with lock:
            state["open"] -= 1
            state["last"] = time.time()


def main(path):
    os.umask(0o077)
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    srv = socket.socket(socket.AF_UNIX)
    srv.bind(path)
    srv.listen(64)
    srv.settimeout(60)
    while True:
        try:
            c = srv.accept()[0]
        except socket.timeout:
            if not state["open"] and time.time() - state["last"] > IDLE:
                os.unlink(path)
                return
            continue
        threading.Thread(target=serve, args=(c,), daemon=True).start()


if __name__ == "__main__":
    main(sys.argv[1])
