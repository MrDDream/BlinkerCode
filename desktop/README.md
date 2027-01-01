# BlinkerCode for Windows and Linux

The desktop client: a window connected to a BlinkerCode server, over the local network, a VPN, an SSH tunnel or the mobile
gateway. How to use it is in the [Windows](../docs/windows.md) and [Linux](../docs/linux.md) guides; this page is for people who change it.

- `core/`: Rust library without a window (pairing, signed sessions, live updates, SSH tunnel, the protocol of the interface)
- `app/`: Tauri 2 window, tray icon, notifications, shortcut, Windows Hello. No Tauri command is open to the page.
- `ui/`: screens of the desktop. Everything else comes from `../static`, put together by `tools/assemble.py`, which stops when the
  web interface no longer has something the desktop relies on.

The order of the menus and of the home blocks starts from the web one, then stays on the PC: the server does not let a device
change it. Comments in the code are in French.

## Build

Docker is the only requirement. Everything is built on Linux, the Windows installer included.

```bash
docker build -t blinkercode-desktop-build tools        # once
docker build -t blinkercode-linux-build -f tools/Dockerfile.linux tools   # once, for the Linux packages (Ubuntu 22.04)
tools/dk cargo test -p blinkercode-core                # tests of the core
tools/installeur.sh                                    # out/BlinkerCode_<version>_x64-setup.exe
tools/paquets.sh                                       # out/BlinkerCode-Linux-v<version>.deb and .rpm
python3 tools/signer.py out/BlinkerCode-Windows-v<version>.exe out/BlinkerCode-Linux-v<version>.deb out/BlinkerCode-Linux-v<version>.rpm
                                                       # writes their .sig files, that installed apps ask for before an update
python3 tools/licences.py                              # ui/licences.txt, again whenever a component changes
tools/dk sh -c 'cargo install -q --locked cargo-audit; cargo audit'   # known flaws in the components
```

The version in `Cargo.toml` must be the one in `../VERSION` (checked by the tests on GitHub).

## Tests

They start a real server and gateway in a temporary folder, with a fake agent. They need tmux, git, and Chrome (`CHROME=/path/to/chrome`).
Those with two or three parts take the number first; the last argument is a folder for screenshots.
Start no container next to them: Chrome then drops its requests (`ERR_NETWORK_CHANGED`).

```bash
tools/dk cargo build -p blinkercode-core --example dev # once, and after each change of core/
python3 tools/essai_noyau.py                           # core against a real server
python3 tools/ecrans.py shots/                         # every page, light, dark, black, English, small window
python3 tools/essai_conversation.py 1 shots/           # 1, 2: write, attach, answer, resume
python3 tools/essai_detacher.py shots/                 # terminal of a conversation, detached window
python3 tools/essai_projets.py shots/                  # projects, files, Git, preview, tasks, deployments (fake Coolify)
python3 tools/essai_reglages.py 1 shots/               # 1, 2: administration from the app
python3 tools/essai_admin.py 1                         # 1, 2, 3: rights and encrypted connection
python3 tools/essai_maj.py shots/ exe                  # exe, deb, rpm: new version announced, checked, installed (fake file); add « tel » to go through the gateway
python3 tools/essai_bureau.py 1 shots/                 # 1, 2: notifications; settings of the PC, small window, lock
python3 tools/essai_compte.py shots/                   # account, settings, scroll bars
python3 tools/essai_archives.py shots/                 # archives shared by the browser and the PC, last permission kept
python3 tools/essai_lien.py shots/                     # pairing links
python3 tools/essai_linux.py shots/                    # what the interface says on Linux
tools/essai_trousseau.sh                               # key of the PC with a real GNOME keyring, then without any
python3 tools/essai_recherche.py shots/                # search and filters
AXE=/path/to/axe.min.js python3 tools/essai_acces.py clair   # clair, sombre, noir: accessibility, keyboard, 200 % zoom, French left in English
python3 tools/essai_vitesse.py 40 400                  # opening, requests, memory, with 40 projects and 400 conversations

docker build --build-arg UID=$(id -u) -t blinkercode-ssh tools/ssh
python3 tools/essai_ssh.py 1 shots/                    # 1, 2: SSH tunnel, with a real SSH server

tools/dk cargo build -p blinkercode-desktop --features custom-protocol --bins --example bureau   # with a mock Linux desktop
python3 tools/essai_fenetre.py shots/                  # the real window, on Linux
python3 tools/essai_fenetre.py shots/ detacher         # a conversation in its own window
python3 tools/essai_fenetre.py shots/ bureau           # notifications, icon and counter; then « sans-icones », a desktop without icons

docker build -t blinkercode-gnome -f tools/Dockerfile.gnome tools   # the package in a real GNOME session on Wayland, with keyboard and mouse
python3 tools/essai_gnome.py shots/                    # after tools/paquets.sh: pairing, shortcut, screenshot, notifications
python3 tools/essai_gnome.py shots/ verrou             # the lock; « trousseau »: a closed keyring
tools/paquets.sh essai                                 # packages with a test key, and a 9.0.0 signed by it
python3 tools/essai_gnome.py shots/ maj                # a real update of the .deb
tools/essai_rpm.sh                                     # a real update of the .rpm, on Fedora
```

On Linux (`app/src/linux.rs`, `portal.rs`, `install.rs`), the desktop decides what is possible:

- The key is encrypted with one kept in the session's keyring, or stays in a file that only the person can read when there is none.
- Notifications go through D-Bus, with a reply field where the desktop has one, as KDE does.
- On a desktop without icons next to the clock, GNOME alone for instance, closing the window stops the application.
- The shortcut and screenshots go through X11, or through the portals on Wayland: the desktop then asks for approval. Without a
  portal for shortcuts, the settings give the command to bind, `BlinkerCode --quick`.
- The lock asks polkit for the session password. It is not offered when polkit is absent.
- An update runs `pkexec BlinkerCode --install`: that part, as administrator, copies the file, checks its signature itself, then
  gives it to apt, dnf or zypper. An app that does not come from a package is never offered updates.

Tried on GNOME 50 (Wayland) and Xfce (X11), in containers. KDE and a real PC have not been tried yet.

What only exists on Windows (notifications, Windows Hello, tray, shortcut, `ssh.exe`) has to be tried on a real PC.
`tools/vitrine.py` makes the pictures of the website.

## How it is protected

- The page has no Tauri command: it goes through `core/src/bridge.rs`, which refuses any other origin and any request without the
  header of the interface. What comes from the server arrives with a `sandbox` policy, and never as a script or a style.
- Keys stay in `core/src/identity.rs`. The passphrase of an SSH key and the SSH password are kept apart (`core/src/tunnel.rs`), so
  that one never leaves in place of the other.
- Administration rights are given by the server and checked by it on each request. What the interface hides is only for comfort.
- The preview of a site opens at another address than the app (`blinkersite`), read-only, without access to the app.
  `core/src/site.rs` fetches the pages and adds a small script that follows the address and gives outside links to the browser,
  only after a click.
- When the app is locked, `core/src/bridge.rs` refuses every request (423) until Windows Hello has answered. This protects from
  eyes on an open session, not from a program that runs with your rights.
- Notifications are prepared by `core/src/alerts.rs` and shown by `app/src/system.rs`. An answer given in a notification uses the
  usual chat routes, and never "always allow".
