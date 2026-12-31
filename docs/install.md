[BlinkerCode](../README.md) · **English** · [Français](fr/install.md)

# Install, update, uninstall

## Install

You need a **Linux server** with systemd (Ubuntu, Debian, Fedora, Arch, openSUSE…) and a local network or a VPN to reach
it. Paste this line in its terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/MrDDream/BlinkerCode/main/install.sh | bash
```

Choose "Quick": the installer says what it is going to do, asks for one agreement, then installs what is missing, starts
BlinkerCode and prints an address and a password. **Open that address: the rest happens in the browser.**

**In a virtual machine**, pick the processor type `host` when you create it (Proxmox: CPU › Type). Proxmox's default type hides
instructions Antigravity needs; Claude Code and Codex do without them.

1. Choose your password.
2. Install your AI (Claude Code, Codex, Antigravity) and connect it to your account, without a terminal.
3. To put projects online, install Coolify or Dokploy: the account and the connection are made for you.
4. Connect your phone, if you have a domain name.

You can skip everything and find it later in Settings. Run the same line again to **update**.

- **New server, connected as root**: the installer offers to create a normal user and continues with it.
- **Server on the Internet (VPS)**: it never opens BlinkerCode to everyone. You choose between your VPN, an SSH tunnel
  (the command is given) or only your current address.
- **Fixed IP**: reserve the server's address in your router, or use its VPN address.

Prefer to read the script first:

```bash
git clone https://github.com/MrDDream/BlinkerCode.git ~/blinkercode
~/blinkercode/install.sh
```

<details>
<summary><b>What the administrator permission allows, and how to remove it</b></summary>

Coolify, Dokploy and the Codex and Antigravity sandboxes need administrator rights. For that, the installer (or the "Allow" button in
Settings) copies a small program, `deploy/blinkercode-admin`, to `/usr/local/lib/blinkercode/`, with a sudo rule that
only allows running this program, with a fixed list of actions:

| Action | What it does |
| --- | --- |
| `status` | Tell what is installed, the memory and the disk |
| `codex-sandbox` | Install `bubblewrap` and, on Ubuntu, load the AppArmor profile Ubuntu provides for it alone |
| `antigravity-sandbox` | On Ubuntu, load an AppArmor profile that lets `~/.local/bin/agy` alone isolate its commands |
| `coolify`, `dokploy` | Run the official script, after checking the ports, memory and disk |
| `coolify-account`, `coolify-link` | Create your account and one access key, once, for a Coolify installed from here |
| `remove` | Remove the program and the rule |

- The browser cannot give it a command, an address or a path.
- **Anyone signed in to BlinkerCode can start these installations.** Connected phones cannot.
- Coolify and Dokploy open their sign-in page to the server's whole network, regardless of the `ufw` firewall: on a VPS,
  give them an HTTPS domain name soon.
- Your user is not added to the `docker` group, which would give it full access to the server.
- To remove it: Settings › Agents › "Remove permission", or `~/blinkercode/install.sh --remove-admin`.
- To do without it: `--no-admin` when installing.

</details>

<details>
<summary><b>Install everything by hand</b></summary>

```bash
sudo apt install python3 tmux git          # Python 3.10 or newer

# Claude Code
curl -fsSL https://claude.ai/install.sh | bash
claude auth login

# OpenAI Codex
curl -fsSL https://chatgpt.com/codex/install.sh | sh    # or: npm install -g @openai/codex
codex login --device-auth
sudo apt install bubblewrap                              # needed by Codex's sandbox

# Google Antigravity
curl -fsSL https://antigravity.google/cli/install.sh | bash
agy login --no-browser   # open the link on your computer, then paste the code
```

Then `~/blinkercode/install.sh`, choice "Custom": folder, port, networks, password, systemd or Docker.

</details>

<details>
<summary><b>Installer options</b></summary>

| Option | Effect |
| --- | --- |
| `--yes` | Accept the defaults (never runs sudo) |
| `--lang en\|fr` | Language of the installer and initial language of BlinkerCode (default: English) |
| `--mode systemd\|docker` | Installation mode |
| `--dir PATH` | Where to clone BlinkerCode |
| `--projects PATH` | Projects folder |
| `--headless` | Without a web interface: everything is set up from the desktop app (systemd) |
| `--port N` | Port of BlinkerCode, for the web interface and the apps |
| `--networks CIDRs` | Networks allowed to connect |
| `--quick` | Quick installation, without the first menu |
| `--admin`, `--no-admin` | Give the administrator permission or not (only effect on an existing installation) |
| `--remove-admin` | Take that permission back |
| `--dry-run` | Show every action without changing anything |
| `--help` | Show the help |

With the one-liner: `curl … | bash -s -- --dry-run`.

</details>

## With Docker Compose

The image `ghcr.io/mrddream/blinkercode` (amd64 and arm64) runs as **your** user, with your home directory
mounted at the same path, and drives a **tmux server on the host**: agent sessions and terminals really run
on the server and survive container restarts.

**1. Prepare the host** (tmux service on the host, prints your user's values):

```bash
git clone https://github.com/MrDDream/BlinkerCode.git ~/blinkercode
cd ~/blinkercode
./deploy/prepare-host.sh
sudo loginctl enable-linger $USER
```

**2. Create `deploy/.env`** with your values (`id` shows your UID and GID):

```dotenv
# Required: your home directory and your user on the host
BLINKERCODE_HOME=/home/alice
HOST_USER=alice
HOST_UID=1000
HOST_GID=1000

# Optional: image version ("latest" or a release such as 0.5.0), language (en or fr), port
BLINKERCODE_VERSION=latest
BLINKERCODE_LANG=en
BLINKERCODE_PORT=8787

# Optional: networks allowed to connect (your LAN and VPN), projects folder, server name, Coolify API
BLINKERCODE_ALLOWED_NETWORKS=192.168.0.0/16,100.64.0.0/10
#BLINKERCODE_PROJECTS_ROOT=/home/alice/projects
#BLINKERCODE_HOSTNAME=my-server
#COOLIFY_URL=http://host.docker.internal:8000
```

**3. Start it** with the provided [`deploy/docker-compose.yml`](../deploy/docker-compose.yml):

```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d
```

<details>
<summary><b>The <code>docker-compose.yml</code> file</b></summary>

```yaml
services:
  blinkercode:
    image: ghcr.io/mrddream/blinkercode:${BLINKERCODE_VERSION:-latest}
    restart: unless-stopped
    ports:
      - "0.0.0.0:${BLINKERCODE_PORT:-8787}:8787"        # IPv4 only
    extra_hosts:
      - "host.docker.internal:host-gateway"
    environment:
      BLINKERCODE_HOST: 0.0.0.0
      BLINKERCODE_PORT: 8787
      BLINKERCODE_LANGUAGE: ${BLINKERCODE_LANG:-en}
      BLINKERCODE_ALLOWED_NETWORKS: ${BLINKERCODE_ALLOWED_NETWORKS:-192.168.0.0/16,100.64.0.0/10}
      BLINKERCODE_TMUX_SOCKET: ${BLINKERCODE_HOME:?BLINKERCODE_HOME must be set}/.config/blinkercode/tmux.sock
      BLINKERCODE_HOSTNAME: ${BLINKERCODE_HOSTNAME:-}
      PROJECTS_ROOT: ${BLINKERCODE_PROJECTS_ROOT:-}
      BLINKERCODE_UPDATE_CHECK: ${BLINKERCODE_UPDATE_CHECK:-1}
      COOLIFY_URL: ${COOLIFY_URL:-http://host.docker.internal:8000}
      HOST_USER: ${HOST_USER:?HOST_USER must be set}
      HOST_UID: ${HOST_UID:-1000}
      HOST_GID: ${HOST_GID:-1000}
      HOST_HOME: ${BLINKERCODE_HOME}
    volumes:
      - ${BLINKERCODE_HOME}:${BLINKERCODE_HOME}
    healthcheck:
      test: ["CMD-SHELL", "python3 -c \"import socket; socket.create_connection(('127.0.0.1', 8787), 5)\""]
      interval: 60s
      timeout: 10s
      retries: 3
      start_period: 300s
    mem_limit: 2g
    pids_limit: 1024
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    cap_add: [CHOWN, DAC_OVERRIDE, FOWNER, FSETID, SETUID, SETGID, KILL]
```

The commented file in the repository also has a development variant that runs the cloned code instead of
the image.

</details>

> [!NOTE]
> Agents must be installed **inside your home directory** (for example `~/.local/bin`, where the official
> installers put `claude`, `codex` and `agy`): a global npm install under `/usr` is not visible from the container.

`./install.sh --mode docker` does all of the above for you.

## Systemd service by hand

```bash
git clone https://github.com/MrDDream/BlinkerCode.git ~/blinkercode
cd ~/blinkercode
mkdir -p ~/.config/blinkercode ~/.config/systemd/user
cp deploy/blinkercode.env.example ~/.config/blinkercode/blinkercode.env && chmod 600 ~/.config/blinkercode/blinkercode.env
cp deploy/blinkercode.service ~/.config/systemd/user/     # adjust the path if not in ~/blinkercode
systemctl --user daemon-reload && systemctl --user enable --now blinkercode
sudo loginctl enable-linger $USER                        # keep it running without an open session
```

`~/.config/blinkercode/blinkercode.env`:

```dotenv
BLINKERCODE_HOST=0.0.0.0
BLINKERCODE_PORT=8787
BLINKERCODE_LANGUAGE=en
BLINKERCODE_ALLOWED_NETWORKS=192.168.0.0/16,100.64.0.0/10
#PROJECTS_ROOT=/home/alice/projects
#BLINKERCODE_PASSWORD=
```

Useful commands:

```bash
systemctl --user status blinkercode
journalctl --user -u blinkercode -f
systemctl --user restart blinkercode
```

## With Coolify or Dokploy

1. On the host, run step 1 of [Docker Compose](#with-docker-compose) (clone, `prepare-host.sh`, linger).
2. Create a **Docker Compose** resource (Coolify: *+ New › Docker Compose Empty*; Dokploy: *Compose*) and
   paste [`deploy/docker-compose.yml`](../deploy/docker-compose.yml).
3. Add the variables of the `.env` above in the resource's environment variables, then deploy.
   No domain needed: access is through port 8787.

## Without a web interface

`install.sh --headless` (or **Without a web page** in the menu) installs BlinkerCode without opening any page: you set it up from
the Windows app. At the end, the installer asks for a password, then prints a link. Paste it in the app and check that both
sides show the same code. The first PC gets every right, since nothing else could set the server up.

- The app uses BlinkerCode's own port (8787): there is no other port to open. The connection is encrypted, with a certificate
  your server creates and the link identifies. It answers only your local network and VPN, never a public address. On a rented
  server without a VPN, it listens to the server alone: the app then opens an SSH tunnel, with your SSH key or
  password, after you check the server's fingerprint.
- The `blinkercode` command on the server works without your PC: `pair`, `devices`, `password`, `2fa off`, `web on|off`,
  `desk on|off`, `status`. It is also the way back in if you lose the PC.
- An installation with a web interface can do both, on the same port: **My account › Devices › Add › A PC**. A PC that is
  already connected gets these rights from its shield icon, without a new link.

## First login

Open `http://<server-IP>:8787` from a device on your local network or VPN. The initial password is printed
by the installer and stored in `~/.config/blinkercode/mot-de-passe-initial.txt` (never in the logs). Change it
in **My account › Sign-in** (click your name, then Settings): the file is then deleted.

All configuration and data live in `~/.config/blinkercode/` (permissions 700 / 600).

## Updating

BlinkerCode checks the [releases](https://github.com/MrDDream/BlinkerCode/releases) at most once a day and
shows a badge when a new version is out (`BLINKERCODE_UPDATE_CHECK=0` to disable).

**From the browser.** Click the badge, then **Install version…**. BlinkerCode downloads the release, restarts, and the page
reloads. Your agents and terminals keep running, and if the new version does not start, the previous one comes back (except
with Coolify: set the previous number in `BLINKERCODE_VERSION`, then redeploy).

| Installation | One click |
| --- | --- |
| Installer, systemd service from a Git clone | Yes |
| Docker Compose | Yes, if your user can run `docker` without `sudo` |
| Coolify | Yes, once Coolify is connected in **Settings › Deployment** |
| Dokploy, or code changed by hand | No: use the steps below |

**From a terminal.** The line used to install also updates, and keeps your settings:

```bash
# Installer (keeps your settings)
~/blinkercode/install.sh

# systemd
cd ~/blinkercode && git pull --ff-only && systemctl --user restart blinkercode

# Docker Compose
docker compose -f deploy/docker-compose.yml --env-file deploy/.env pull
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d
```

With Coolify or Dokploy, redeploy the resource.

### Coming from Helmshell

The project was called Helmshell up to version 0.3. An existing installation keeps working after the update: its
settings, passwords, open sessions and backups are all kept. **Version 0.3 does not announce this update**, because the
repository has a new name: update by hand, once. It goes on using `~/.config/helmshell`
and its `helmshell` services, and the old `HELMSHELL_…` variables are still read.

- **Installer or systemd**: run `install.sh` from your existing folder, or `git pull` and restart `helmshell`.
- **Docker Compose**: run `install.sh` from your existing folder and accept the update. It renames the variables in
  `deploy/.env` (a copy is kept) and removes the old container.
- **Coolify or Dokploy**: your current Compose file goes on working with a cloned folder. To switch to the new file,
  rename the variables and set `BLINKERCODE_CONFIG=.config/helmshell`.
- **Android**: the new app has a new identifier, so Android treats it as another app. Uninstall Helmshell, install
  BlinkerCode, then pair the phone again (**Settings › Mobile access**).

## Uninstalling

On the server, as your user or as `root`:

```bash
blinkercode uninstall
```

You choose between everything and the program only (settings kept for later). The command lists what goes and what stays, then
asks **twice**: a yes, then the word `uninstall`. Add `--dry-run` to see it without changing anything.

| Deleted | Kept |
| --- | --- |
| The program and its services | Your projects, their files and Git history |
| Settings, password, paired devices, scheduled tasks, statistics and local backups (unless you keep them) | Claude Code, Codex and Antigravity, their accounts and conversations |
| The `blinkercode` command, administrator permission, Antigravity sandbox fix and firewall opening | Coolify, Dokploy and the sites online |

Inside your projects, the `.blinkercode` folder (attached files) and the restore points stay too. If you changed BlinkerCode's own
code, its folder is kept.

Without the command (older version, Docker Compose), this does the same:

```bash
curl -fsSL https://raw.githubusercontent.com/MrDDream/BlinkerCode/main/install.sh | bash -s -- --uninstall
```

With Coolify or Dokploy, delete the resource there first, then run this line on the server.
