<div align="center">

<img src="static/logo.svg" alt="BlinkerCode logo" width="96" height="96">

# BlinkerCode

**Your coding agents, on your own server.**

[![Latest release](https://img.shields.io/github/v/release/MrDDream/BlinkerCode?label=release&color=1A1A18)](https://github.com/MrDDream/BlinkerCode/releases/latest)
[![Tests](https://img.shields.io/github/actions/workflow/status/MrDDream/BlinkerCode/tests.yml?branch=main&label=tests)](https://github.com/MrDDream/BlinkerCode/actions/workflows/tests.yml)
[![Docker image](https://img.shields.io/badge/ghcr.io-mrddream%2Fblinkercode-1A1A18?logo=docker&logoColor=white)](https://github.com/MrDDream/BlinkerCode/pkgs/container/blinkercode)
[![License: Apache 2.0 with Commons Clause](https://img.shields.io/badge/license-Apache_2.0_%2B_Commons_Clause-F0562B)](LICENSE)

[Website](https://mrddream.github.io/BlinkerCode/) · [Live demo](https://mrddream.github.io/BlinkerCode/demo/) · **English** · [Français](README.fr.md)

</div>

BlinkerCode is a **self-hosted web console** for **Claude Code**, **OpenAI Codex** and **Google Antigravity**. From a
browser, the [Android app](#android-app) or the [Windows app](#windows-app), you get your agents' conversations, your projects, their files and Git
history, terminals, and your **Coolify** or **Dokploy** deployments, in one place.

Start an agent on a project, close the tab, and pick it up later from your phone: sessions live in tmux on
the server, and BlinkerCode notifies you when an agent is done or waiting for your answer.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/screens/home-dark.webp">
    <img src="https://mrddream.github.io/BlinkerCode/screens/home-light.webp" alt="BlinkerCode home screen: a box to start a task, running agents, daily summary and pending questions" width="100%">
  </picture>
</p>

<table>
  <tr>
    <td width="33%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/screens/chat-dark.webp">
        <img src="https://mrddream.github.io/BlinkerCode/screens/chat-light.webp" alt="A conversation with an agent, the files it changed and background tasks" width="100%">
      </picture>
      <br><sub><b>Conversation</b></sub>
    </td>
    <td width="33%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/screens/git-dark.webp">
        <img src="https://mrddream.github.io/BlinkerCode/screens/git-light.webp" alt="Git tab: changes, partial commit, branches and history" width="100%">
      </picture>
      <br><sub><b>Git</b></sub>
    </td>
    <td width="33%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/screens/deploy-dark.webp">
        <img src="https://mrddream.github.io/BlinkerCode/screens/deploy-light.webp" alt="Deployments: status, logs and actions" width="100%">
      </picture>
      <br><sub><b>Deployments</b></sub>
    </td>
  </tr>
</table>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/screens/mobile-home-dark.webp">
    <img src="https://mrddream.github.io/BlinkerCode/screens/mobile-home-light.webp" alt="BlinkerCode home screen on a phone" width="220">
  </picture>
  &nbsp;&nbsp;
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/screens/mobile-chat-dark.webp">
    <img src="https://mrddream.github.io/BlinkerCode/screens/mobile-chat-light.webp" alt="A conversation with an agent on a phone" width="220">
  </picture>
</p>

> [!WARNING]
> **BlinkerCode gives a shell on your server.** Keep it on your local network or behind a VPN
> (Tailscale, NetBird, WireGuard). Do not forward its port to the Internet; for access through a domain
> name, read [Network access](#network-access) first.

## Contents

- [Features](#features)
- [Getting started](#getting-started): [install](#install) · [Docker Compose](#with-docker-compose) · [systemd](#systemd-service-by-hand) · [Coolify / Dokploy](#with-coolify-or-dokploy) · [first login](#first-login)
- [Updating](#updating)
- [Uninstalling](#uninstalling)
- [AI agents](#ai-agents)
- [Android app](#android-app)
- [Windows app](#windows-app)
- [Working with several AIs](#working-with-several-ais)
- [Configuration](#configuration)
- [Environment variables](#environment-variables)
- [Security](#security)
- [Development](#development)
- [License and credits](#license-and-credits)

## Features

### Claude Code, Codex and Antigravity, side by side

- One terminal per project and per agent, in **tmux**: close the browser, the agent keeps working.
- **Open Claude**, **Open Codex**, **Open Antigravity**, or **Open AI** with a picker when several are installed.
- **Background tasks**: hand off a job, read the result later, get notified at the end.
- **Skills**: write one once, attach it to your projects; every agent finds it there, or only the ones you pick. Import them
  from a Git repository, or by pasting the author's `claude plugin install`, `codex plugin add` or `npx skills add` lines.
- **Type `/`** in a message to pick a skill or a command the agent understands, in the browser, on Windows and on Android.
- **Local AIs**: Qwen, Devstral, gpt-oss… from Ollama, LM Studio or vLLM, run by Codex without an OpenAI account.
- **Scheduled tasks**: a prompt or a command, once or on a schedule, on a project or for the whole server.
- **Live state** (working, waiting for your approval), **usage** of each plan in the sidebar, **context**
  used by each session, past **conversations** to read or resume.
- **Parallel branches**: one `git worktree` and one agent session per branch.

### Your projects in the browser

- Every sub-folder of the projects folder is a project, with its logo, platforms and technologies.
- **Files**: CodeMirror editor, search, Markdown, images and PDF preview.
- **Git**: partial commit, branches, history, diff, push / pull, import from GitHub, GitLab, Codeberg,
  Forgejo or Gitea.
- **Terminals**: persistent tmux sessions for the server, each project and each agent.

### Deployments

- **Coolify** or **Dokploy** applications: status, domains, logs, variables, deploy / restart / stop.
- New projects can be linked to an application right away.

### Built for your phone

- Installable app (PWA) with a layout designed for small screens.
- Native [Android app](#android-app) made for conversations with your agents.
- **ntfy**, **Gotify** or **Discord** notifications, with **Yes / No** buttons that answer an agent's question.

### On your PC

- [Windows app](#windows-app) with the same pages as the browser, an icon next to the clock, notifications you can answer, and a
  small window that opens anywhere with `Ctrl+Alt+B`. A conversation can move to its own window, on another screen.
- A server can do **without a web interface**: everything is then set up from this app.

### Made for a private network

- Access limited to your LAN, VPN, or a domain behind a trusted proxy.
- Password with optional 2FA (TOTP), passkeys, or OIDC (Authentik, Keycloak, Pocket ID…). Strict CSP.

### Light and yours

- Python 3 standard library, `tmux` and `git`: no database, no build step, no CDN; fonts are served
  by your server too.
- English or French, light and dark themes.
- **Ctrl K** command palette, **?** for shortcuts, `g` then a letter to switch pages.

<details>
<summary><b>Every screen at a glance</b></summary>

| Screen | What it does |
| --- | --- |
| Home | Give an agent a task, answer pending questions, items to handle (stopped sessions, failed tasks and deployments, uncommitted files), background tasks, recent projects |
| Projects | List or cards with each project's logo, platforms and technologies, filters, search, size |
| Project | Overview (rendered README, activity), Files, Git, Agents (conversation or terminal, attached files, changes to review, background tasks), Deployment, Settings |
| New project | Empty folder, Git clone or import, template (Node, Python, Android, static site), `CLAUDE.md` / `AGENTS.md`, Coolify / Dokploy application |
| Agents | Open agents and past conversations of every project |
| Terminal | Persistent tmux sessions (server, project, agent) |
| Deployments | Coolify or Dokploy applications: status, domains, logs, history, actions |
| Server | CPU, memory and disk over 1 h to 30 days, deployment tool resources, trash (30 days) |
| Settings | Agents, Deployment, Git accounts, Notifications, Security, Mobile access |
| My account | Click your name, then Settings: display name, photo, theme, language, sign-in (password, 2FA, passkeys), devices |

</details>

## Getting started

### Install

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

### With Docker Compose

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

**3. Start it** with the provided [`deploy/docker-compose.yml`](deploy/docker-compose.yml):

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

### Systemd service by hand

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

### With Coolify or Dokploy

1. On the host, run step 1 of [Docker Compose](#with-docker-compose) (clone, `prepare-host.sh`, linger).
2. Create a **Docker Compose** resource (Coolify: *+ New › Docker Compose Empty*; Dokploy: *Compose*) and
   paste [`deploy/docker-compose.yml`](deploy/docker-compose.yml).
3. Add the variables of the `.env` above in the resource's environment variables, then deploy.
   No domain needed: access is through port 8787.

### Without a web interface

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

### First login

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

## AI agents

Claude Code, OpenAI Codex and Google Antigravity are independent: install one or more. BlinkerCode finds them
in the `PATH` or `~/.local/bin` (override with `CLAUDE_BIN` / `CODEX_BIN` / `ANTIGRAVITY_BIN`). Log each one
in once, in a terminal: `claude` then `/login`, `codex login --device-auth`, or `agy login --no-browser`.

| | Claude Code | Codex | Antigravity |
| --- | :---: | :---: | :---: |
| Terminal per project and per branch (tmux) | ✅ | ✅ | ✅ |
| Background tasks with notification | ✅ | ✅ | ✅ |
| Live state: working, waiting for an answer | ✅ | ✅ | ✅ |
| Plan usage always in view, without using tokens | ✅ (`/usage`) | ✅ (`account/rateLimits/read`) | ✅ (`agy usage`) |
| Context used by each session | ✅ | ✅ | ✅ |
| Past conversations: read, resume | ✅ | ✅ | ✅ |
| Permission modes | 5 modes, from "ask" to "auto" | Read only, Automatic, Full access | Plan first, Accept edits, Automatic, Full access |
| Remote Control (link and QR code) | ✅ claude.ai, Claude app | — | ✅ antigravity.google.com |

- **Agents tab of a project**: a terminal on the tmux session of the project, created when needed with the
  agent inside. When the agent exits, its conversation stays on screen with a button to resume it. Over SSH:
  `tmux -S ~/.config/blinkercode/tmux.sock attach -t <Project>` (container) or `tmux attach -t <Project>` (systemd).
- **Background tasks** run the agent non-interactively. If a repository has its own agent configuration
  (`.claude/settings.json`, `.mcp.json`, `.codex/config.toml`, `.agents/hooks.json`, `.agents/mcp_config.json`),
  BlinkerCode asks first whether you trust it.
- **Parallel branches** (Git tab): one working copy per branch in `<projects>/.branches/`, with its own sessions.
- **Codex sandbox**: Settings › Agents checks that it starts. The "Fix" button installs `bubblewrap`;
  without it, the Read only and Automatic modes refuse every command.
- **Local AIs** (Settings › Agents › Local AI): give the address of a model server (Ollama, LM Studio, vLLM or any other
  that answers on `/v1/responses`). Its models are added to Codex's list. Pick one that can use tools, with at least 64,000
  tokens of context. A conversation keeps its provider: to go from a local model to OpenAI, open a new one.
- **Antigravity**: BlinkerCode runs the official `agy` binary as is, in its terminal interface or with
  `agy --output-format stream-json` for background tasks, and never touches your Google tokens. It adds a
  status line to the sessions it opens (context, quota, state), only for those sessions. In background tasks,
  an action that would need your approval is refused without a question: pick Automatic or Full access for
  tasks that run commands. Without a system keyring (a headless server), `agy` keeps its token in a file in
  your home. With a Gemini API key instead of a Google account (`GEMINI_API_KEY` and `"modelProvider": "gemini"`
  in `~/.gemini/antigravity-cli/settings.json`), everything works except the usage figures. Antigravity reads
  the project's `AGENTS.md`: the new project form can create one. The first time you open it, `agy` asks
  for a color scheme and whether to share usage data with Google: answer once in its terminal.
- **Antigravity Remote Control**: the Remote Control button types `/remote-control` in the session (or the
  launch option starts `agy --remote-control`); BlinkerCode shows the antigravity.google.com link and its QR
  code, to follow the session from the web or your phone with the same Google account. `/remote-control off`
  in the terminal turns it off. Your Google account must have the feature enabled. Codex has no equivalent
  for the CLI on Linux: OpenAI's remote access goes through the ChatGPT desktop app (macOS, Windows).
- **"Illegal instruction" when connecting an AI**: the processor of the server lacks instructions the AI needs. Antigravity 1.6
  requires `pclmulqdq` and SSE4.2 (`grep -c pclmulqdq /proc/cpuinfo` must not answer 0). In a virtual machine, set the processor
  type to `host`, then shut it down and start it again: restarting from inside keeps the old processor.
- **Antigravity's Automatic mode** needs user namespaces. On Ubuntu 23.10+, AppArmor forbids them by default
  (`kernel.apparmor_restrict_unprivileged_userns = 1`): `agy` then falls back to asking, and background tasks
  have their commands refused. The "Fix" button in Settings › Agents (or the installation itself, once BlinkerCode has the
  administrator permission) loads an AppArmor profile for `agy` alone; the system-wide protection stays on. That file belongs
  to your account: a program already running as you could take its place and get the same right.

## Android app

[`android/`](android) is a native app (Kotlin, Jetpack Compose, Android 8+) made for conversations with your agents:
- **Conversations**: live sessions, readable messages, dictation, photos and files (50 MB each, also shared from other apps),
  saved messages, pinned conversations, past ones to resume, and a search through the text of messages.
- **An agent's questions**: forms from Claude, Codex and Antigravity are shown one question at a time, with single or
  multiple choices and a free answer.
- **Claude's plans**: read the proposed plan in full, formatted, then approve it or write what should change.
- **Offline**: your latest conversations stay readable, and messages you write leave when the network is back.
- **Code and deployments**: review what changed, commit it, follow and redeploy your Coolify or Dokploy apps.
  Environment variables, domains and deletions stay in the web interface.
- **Versions**: go back to your files as they were before a message, or give several AIs the same request (attached files, permissions of your choice) and keep the best.
- **Handover and summary**: pass a conversation to another AI when the quota runs low, read the daily summary and set it up.
- **Project files**: browse and read them, with coloured code, search and adjustable text size. **Off by default**: give this right to the phone in **My account › Devices**.
  Read only; `.env`, keys and other secret files recognised by name stay closed, including in Git
  changes and comparisons.
- **Site preview**: see a project's site, start it and stop it. **Off by default**: give this right to the phone in **My
  account › Devices**. Read only (a form sends nothing there), and only sites started from the project.
- **Home screen**: a widget shows current sessions and the ones waiting for you; the app icon has shortcuts.
- **Shared with the web**: pinned conversations and saved messages.

**How it connects.** On your local network or VPN, the app connects straight to BlinkerCode, over an encrypted connection on the
port already in use. From the Internet, it goes through a small gateway, the only thing exposed:

```
Local network or VPN      phone ── Wi-Fi or VPN ─────> BlinkerCode, port 8787            nothing to install, no extra port
Anywhere, without a VPN   phone ── HTTPS ──> proxy ──> mobile gateway ──> BlinkerCode    only the gateway is exposed
```

| Choice | What you need | Good to know |
| --- | --- | --- |
| **VPN** (Tailscale, NetBird, WireGuard…) | The VPN on both the server and the phone | Works at home and away. **Recommended.** |
| **Local network** | The phone on the same network | At home only. The phone tries the local address and the VPN one |
| **Internet** | A domain name and an HTTPS proxy | Works without a VPN |

- A phone reaches a short list of routes, and nothing else, with or without the gateway. The gateway holds no secret.
  A connected device can change your display name and photo, never your password, two-factor authentication or devices.
- Each phone creates its own key, which cannot leave it. **You approve every device in BlinkerCode**, by comparing a
  6-digit code, and can revoke it at any time. Every request is signed: a proxy on the way cannot act in your name or
  replay a request. A proxy that terminates TLS can still read what goes through it.

**Set it up**

1. Download `BlinkerCode-Android-v<version>.apk` from the [latest release](https://github.com/MrDDream/BlinkerCode/releases/latest)
   on your phone and open it. Android asks once whether your browser may install apps.
2. In **Settings › Mobile access**, choose **Local network or VPN**, then **Turn on mobile access**: there is nothing to install or
   type. Or choose **From anywhere, without a VPN**, then where the gateway goes:
   - **Coolify** or **Dokploy**, when connected to BlinkerCode on the same machine: the service, the domain and the HTTPS
     certificate are created for you. The domain must already point to your server.
   - **On this server**: a systemd service of your user, without Docker. BlinkerCode shows the target for your reverse proxy,
     with an example for Caddy and one for Nginx. Never expose port 8787.
3. The status under the address tells whether it really leads to BlinkerCode. Turn access on if it is not on yet.
4. In **My account › Devices**, **Add › A phone** and scan the QR code. On Android 17 and later, allow access to **nearby
   devices**: without it, Android blocks servers on the local network.

The QR code holds the server's address: if you change the gateway's, link your phones again. The direct connection needs version
0.5.0 of the app. A local gateway installed by an earlier version keeps working on its own port (8788): remove it in **Settings ›
Mobile access** to switch to the direct connection.

The gateway follows BlinkerCode's updates. With Docker Compose you can also start it by hand:
`docker compose --profile mobile -f deploy/docker-compose.yml --env-file deploy/.env up -d`.

**Build it** (only to change the app: the ready-made APK is in the [latest release](https://github.com/MrDDream/BlinkerCode/releases/latest))

```bash
cd android                        # JDK 21 and the Android SDK (ANDROID_HOME) required
./gradlew :app:assembleDebug      # → app/build/outputs/apk/debug/
./gradlew :app:testDebugUnitTest :app:lintDebug
```

**Notifications.** The app tells you when an agent is done, asks a question, or gets close to its usage limit. You can answer
from the notification, once the phone is unlocked. They come straight from your gateway, over a connection kept open, with no
third-party service. Allow background use when Android offers it: alerts come on time, without a permanent notification. ntfy,
Gotify and Discord still work alongside.

**Updates.** When mobile access is on, BlinkerCode gets the app that matches its own version from the GitHub release, checks that
it is signed with the official key, and offers it to your phones; the previous file is then removed. Turning off **Check for
updates** in Settings stops this. You can also put `BlinkerCode-Android-v<version>.apk` yourself in the `app/` folder of BlinkerCode's data (`~/.config/blinkercode/app/` by
default). Android rejects a file signed with another key: to replace the official app with one you built, uninstall it first, then
pair the phone again. BlinkerCode never replaces an APK signed with your own key.

## Windows app

**[Download the installer](https://github.com/MrDDream/BlinkerCode/releases/latest)** (`BlinkerCode-Windows-v<version>.exe`)

An app for Windows 11 (not tested yet on Windows 10), connected to your server: the same pages as the web interface, plus an icon next to the clock,
notifications you can answer, and a small window that opens anywhere with `Ctrl+Alt+B`. Nothing else runs on the PC. It installs
without administrator rights; as it is not signed, Windows asks you to confirm (**More info › Run anyway**).

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/assets/windows-chat-dark.webp">
    <img src="https://mrddream.github.io/BlinkerCode/assets/windows-chat-light.webp" alt="BlinkerCode for Windows: a conversation, with the Git panel open next to it" width="100%">
  </picture>
</p>

**Pair the PC.** In BlinkerCode: **My account › Devices › Add**, copy the link, paste it in the app, then check that both sides
show the same code. Without a web interface, `blinkercode pair` prints this link on the server (as `root` too).

**What the PC can do.** At first, the same as a phone. With an **A PC** link, or later with the shield icon of the device, you
give it administration rights one by one: edit files, deploy, terminal, server settings. They only work through your local
network, your VPN or an SSH tunnel, never through the gateway, and sensitive actions ask for the BlinkerCode password again.

**Rented server, no VPN.** The app opens a tunnel by itself with the `ssh` program of Windows, using your SSH key or password,
after showing you the server's fingerprint. Nothing more to open than the SSH port.

**On the PC.** The keys stay in Windows and are never shown to the interface. **Settings** lets you ask for Windows Hello when
the app opens, and change the shortcut, the start with Windows and the notifications. **Sign out** also removes the PC from the
server.

**Updates.** Since 0.5.1, once your server is up to date, the app offers the matching version: click **Install version …** in the
sidebar or in **Settings**. It closes, installs and opens again, and your PC stays paired. The file comes through your server, but
the app only accepts installers signed with the project's key. From 0.5.0, install 0.5.1 by hand once, over the old one.

## Working with several AIs

- **Compare several AIs**: the same request to Claude, Codex and Antigravity, each in its own copy of the project; keep the
  version you prefer. Your work in progress is committed first, or set aside then put back, as you choose.
  You can attach files, choose each AI's mode and read two versions side by side.
- **Continue with another AI**: when a quota is almost used up, BlinkerCode prepares a summary of the conversation, which you check
  before sending it to the other AI. The first one is not called.
- **Go back**: files return to what they were before a message, and going back can itself be undone.
- **Failed deployment analysis** (off by default, set per project): an AI reads the end of the log and the project, then suggests a
  fix without changing anything. Secrets recognised in the log are masked before it is sent, but not every secret can be recognised.
  Five analyses a day at most. With Coolify, the token must be allowed to read sensitive data, otherwise the AI works without the log.
  “Apply the fix” then asks the same AI to correct a copy of the project: you review the changes, then keep or discard them. Nothing
  is pushed or deployed.
- **Site preview**: a project's development server shown inside BlinkerCode, with no open port. The page is isolated: it can't
  reach your session or BlinkerCode. Some sites that depend on their own address may not display properly.
- **Usage history**: Claude and Codex tokens per day or week, project and model, in the Android app too.
- **Your way**: pinned conversations, saved messages, message search (Ctrl K), customizable home.

### Delegating to another AI

From the app you can hand a sub-task to another agent, in the project folder or in a separate copy, and send the result back to
the conversation. Claude Code and Codex can also ask for it themselves, through a small local MCP tool: **nothing starts
until you approve** the full prompt and its permissions, in the web interface or the app. Antigravity has to be given the
tool once, in **Settings › Agents**. The feature can be turned off there too.

## Configuration

Everything below is set from the **Settings** page.

### Network access

**Settings › Security › Network access** chooses where BlinkerCode answers from. Other addresses get a 403
before even reaching the login page. Until something is checked there, `BLINKERCODE_ALLOWED_NETWORKS` applies.

| Choice | Allows |
| --- | --- |
| Local network | 192.168.x and the machine itself (10.x and 172.16-31.x are used by Docker: add them as specific IPs) |
| VPN | 100.64.0.0/10 by default (Tailscale, NetBird), or your subnets (WireGuard…) |
| Domain name | BlinkerCode behind a proxy (Traefik, Caddy, nginx…): enter the domain and the **trusted proxy** |
| Specific IPs | Always allowed; with a domain, they also restrict access through it |

<details>
<summary><b>Host names, firewall and recovery</b></summary>

- BlinkerCode refuses to save a setting that would cut your own connection. Locked out anyway: set
  `BLINKERCODE_ACCESS_RESET=1`, restart, fix the setting, then remove the variable.
- **Host names**: BlinkerCode answers to its IP, local or VPN names (`my-server`, `*.local`, `*.ts.net`,
  `*.netbird.cloud`…) and the configured domains; any other name gets a 421 (DNS rebinding protection).
  Add names with `BLINKERCODE_ALLOWED_HOSTS=name1,name2`.
- **Firewall**: with Docker, the published port bypasses UFW, so the filter above is what protects you. With
  systemd, open the port on the VPN interface only, e.g. `sudo ufw allow in on wt0 to any port 8787 proto tcp`.
  If your router lets IPv6 in, enable its IPv6 firewall.

</details>

### Login

- **Password** (PBKDF2) with optional **two-factor authentication** (TOTP) and 8 recovery codes. The password is
  asked again to turn it on, and to add or remove a passkey.
- **Passkeys** (fingerprint, face or device PIN), added in My account › Sign-in. They need an HTTPS address with a domain
  name: browsers don't offer them on `http://192.168.…`.
- **OIDC** (Authentik, Keycloak, Pocket ID, Authelia, Zitadel, Google…): redirect URI
  `<BlinkerCode address>/auth/oidc/callback`, access limited to verified e-mails or a group, optional
  "OIDC only". Provider down: `BLINKERCODE_OIDC_DISABLE=1` and restart.
- 7-day sessions renewed on use; **Sign out all devices** in My account.
- Lost 2FA phone and no recovery code: empty `totp_secret` in `~/.config/blinkercode/config.json`, then restart.

### Alerts, summary and backups

- **Server alerts**: disk or memory almost full and failed deployments, sent to the notification service and linked phones
  (Settings › Notifications).
- **Daily summary** (off by default): what the AIs did, what is waiting for you and what failed, at the time and with the content
  chosen in Settings › Notifications. No quota used.
- **Backup** (Settings › Backup): one file encrypted with your passphrase, holding settings, tokens, skills, scheduled
  tasks, icons and devices. Projects, conversations and sign-in data are not in it. Restoring deletes nothing; the
  previous state is kept in `~/.config/blinkercode/avant-restauration`.
- **Automatic backup** (off by default): one a week, encrypted, in `sauvegardes/` in BlinkerCode's folder. The passphrase is kept there
  in a file only your account can read. Download a backup from time to time: they are on the same disk.

### Notifications

**ntfy** (long secret topic, preferably with a token), **Gotify** or **Discord**. When an agent asks a
question, the **Yes / No** buttons answer it: signed links, valid 10 minutes, single use.

### Git accounts

GitHub, GitLab, Codeberg, Forgejo or Gitea, with a token. **Import** in a new project lists your
repositories; the token also authenticates `clone`, `pull` and `push` over HTTPS, through git's environment
(never the command line nor `.git/config`).

### Deployment

Pick *None*, *Coolify* or *Dokploy*. Without a tool, everything related to deployment disappears.

- **Coolify**: *Keys & Tokens › API tokens* (*root* or *write*), API URL `http://localhost:8000` (systemd)
  or `http://host.docker.internal:8000` (container).
- **Dokploy**: *Settings › Profile › API/CLI*, URL `http://host.docker.internal:3000` from the container.

### Appearance and app

Theme and language are in **My account › Profile** (click your name, then Settings); the installable app (PWA) is in **My account › Devices**. Browsers only
install apps over **HTTPS**: use a domain name or your VPN's HTTPS.

## Environment variables

All optional. systemd: `~/.config/blinkercode/blinkercode.env`; container: `deploy/.env` (see
[`deploy/.env.example`](deploy/.env.example)).

<details>
<summary><b>All variables</b></summary>

| Variable | Purpose |
| --- | --- |
| `BLINKERCODE_HOST`, `BLINKERCODE_PORT` | Listening address and port (`0.0.0.0`, `8787`) |
| `BLINKERCODE_HEADLESS=1` | First start without a web interface |
| `BLINKERCODE_DESK_PORT`, `BLINKERCODE_DESK_HOST` | A separate port and listening address for the apps' direct connection (by default, those of BlinkerCode) |
| `BLINKERCODE_LANGUAGE` | Initial interface language: `en` or `fr` |
| `BLINKERCODE_PASSWORD` | Fixed password (otherwise generated, changeable in Settings) |
| `BLINKERCODE_ALLOWED_NETWORKS` | Allowed networks until network access is configured in Settings |
| `BLINKERCODE_ALLOWED_HOSTS` | Extra accepted host names |
| `BLINKERCODE_ACCESS_RESET=1` | Ignore the network access setting (recovery) |
| `BLINKERCODE_OIDC_DISABLE=1` | Disable OIDC and restore the password (recovery) |
| `BLINKERCODE_PUBLIC_URL` | BlinkerCode's address as seen from your devices (notification links, OIDC) |
| `BLINKERCODE_DATA` | Data folder (`~/.config/blinkercode`) |
| `BLINKERCODE_TMUX_SOCKET` | Socket of the host tmux server (container mode) |
| `BLINKERCODE_HOSTNAME` | Displayed server name |
| `PROJECTS_ROOT` | Projects folder |
| `CLAUDE_BIN`, `CODEX_BIN`, `ANTIGRAVITY_BIN` | Paths of the `claude`, `codex` and `agy` executables |
| `BLINKERCODE_UPDATE_CHECK=0` | Do not check GitHub for new releases |
| `COOLIFY_URL`, `COOLIFY_TOKEN`, `DOKPLOY_URL`, `DOKPLOY_TOKEN` | Deployment tool (also in Settings) |

</details>

## Security

- Every phone and PC has its own rights, given in **My account › Devices** and taken back at once. A phone can never get those of
  a PC, and a PC that comes through the mobile gateway has only those of a phone.
- Signed `HttpOnly` + `SameSite=Strict` session cookie, anti-CSRF header, login attempt limits, login log.
- Strict CSP (no external script), `nosniff`, `frame-ancestors 'none'`, host name check.
- File paths confined to the project; repository content treated as untrusted (sanitized Markdown, bounded
  reads, confirmation before trusting an agent configuration).
- Server secrets are never passed to terminals or agent sessions.
- Container: pinned base image, IPv4 only, no privilege escalation, reduced capabilities, memory and process
  limits. Images are built by GitHub Actions with actions pinned by commit SHA.

Found a vulnerability? Report it privately in the [Security tab](https://github.com/MrDDream/BlinkerCode/security)
rather than in a public issue.

## Development

```bash
BLINKERCODE_PORT=8787 python3 server.py    # start
python3 tests/smoke.py                   # isolated instance, calls every route
python3 tests/features.py                # skills, scheduled tasks, models, gateway installation
python3 tests/skills_ia.py               # skills kept for one AI, import from a repository, slash commands, local AIs
python3 tests/access.py                  # encrypted backup and passkeys
python3 tests/versions.py                # going back, AI comparison and site preview
python3 tests/setup.py                   # first start wizard and installer
python3 tests/uninstall.py               # uninstalling, in a throwaway folder
python3 tests/mobile.py                  # phone gateway: pairing, signatures, allowed routes
python3 tests/desk.py                    # administration from a PC, server without a web interface
python3 tests/gardefous.py               # booby-trapped repositories, prompts and messages
python3 tests/legacy.py                  # installation made under the former name (Helmshell)
python3 tests/routine.py                 # handover between AIs, automatic backup and daily summary
python3 tests/test_updates.py            # update check against a fake GitHub API
python3 tests/selfupdate.py              # one-click update, Android app offered to phones
python3 tests/check_i18n.py              # every string translated
python3 tests/screens.py                 # every page in a real browser (Chrome)
python3 tests/check_js.py static/*.js static/ui/*.js    # JavaScript syntax (without node)
bash -n install.sh && ./install.sh --dry-run --yes
```

<details>
<summary><b>Repository layout and tools</b></summary>

```
server.py      HTTP server
gateway.py     gateway for the Android app
blinkercode/   API routes, authentication, projects, Git, agents (tmux), terminals, tasks, access, OIDC, TOTP,
               notifications, Git forges, Coolify / Dokploy, server stats, update check
android/       Android app (Kotlin, Jetpack Compose)
desktop/       Windows app (Rust, Tauri), its interface is built from static/: see desktop/README.md
static/        interface (vanilla JS, no build step), vendor/, icons, locales
deploy/        docker-compose.yml, .env.example, container script, systemd services
site/          website (GitHub Pages): landing page, live demo
tests/         smoke test, update check, translations, JavaScript check
tools/         libraries, icons, logos, site build and screenshots
Dockerfile     image published to ghcr.io/mrddream/blinkercode
```

```bash
python3 tools/vendor.py                 # browser libraries → static/vendor (checksums verified)
python3 tools/fetch_icons.py            # icons → static/icons.js
python3 tools/make_icons.py             # logo and app icons
python3 tools/fetch_platform_logos.py   # platform logos
python3 tools/build_site.py --serve 8799   # website and demo on http://127.0.0.1:8799/BlinkerCode/
```

Releases: set the same number in [`VERSION`](VERSION), `android/app/build.gradle.kts` and `desktop/Cargo.toml`, tag `vX.Y.Z` and push the tag; the
[Docker workflow](.github/workflows/docker.yml) publishes the image. The APK and the Windows installer are attached
to the release by hand, after `./gradlew :app:assembleRelease` with your own key in `android/keystore.properties`, and
`desktop/tools/installeur.sh`. Next to the installer, attach its `.sig` file, made by `desktop/tools/signer.py`: without it, the
Windows app offers no update.

</details>

## License and credits

BlinkerCode is free to use, and its source code is public, under the [Apache 2.0 license with the Commons Clause](LICENSE):

- **Allowed**: use it for yourself or at work, change it, share it for free, with its license.
- **Not allowed**: sell it, or sell a service based on it, such as paid hosting or paid support.

This summary does not replace the license. Versions up to 0.4.0 were released under the MIT license. Bundled libraries, icons and fonts keep their own
licenses: see [THIRD_PARTY.md](THIRD_PARTY.md).

BlinkerCode is an independent project, **not affiliated with Anthropic, OpenAI or Google**. Claude and Claude
Code are trademarks of Anthropic; OpenAI and Codex are trademarks of OpenAI; Google and Antigravity are
trademarks of Google LLC.
