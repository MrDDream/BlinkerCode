<div align="center">

<img src="static/logo.svg" alt="BlinkerCode logo" width="112" height="112">

# BlinkerCode

**Your coding agents, on your own server.**

[![Latest release](https://img.shields.io/github/v/release/MrDDream/BlinkerCode?label=release&color=1A1A18)](https://github.com/MrDDream/BlinkerCode/releases/latest)
[![Tests](https://img.shields.io/github/actions/workflow/status/MrDDream/BlinkerCode/tests.yml?branch=main&label=tests)](https://github.com/MrDDream/BlinkerCode/actions/workflows/tests.yml)
[![Docker image](https://img.shields.io/badge/ghcr.io-mrddream%2Fblinkercode-1A1A18?logo=docker&logoColor=white)](https://github.com/MrDDream/BlinkerCode/pkgs/container/blinkercode)
[![License: Apache 2.0 with Commons Clause](https://img.shields.io/badge/license-Apache_2.0_%2B_Commons_Clause-F0562B)](LICENSE)

[Website](https://mrddream.github.io/BlinkerCode/) · [Live demo](https://mrddream.github.io/BlinkerCode/demo/) · [Documentation](#documentation) · **English** · [Français](README.fr.md)

</div>

**Claude Code**, **Codex**, **Antigravity** or a **local model** such as Qwen work on your Linux server. You follow them from a browser,
a Windows or Linux PC or an Android phone, with your projects, Git, terminals and **Coolify** or **Dokploy** deployments in the same place.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/mockups/everywhere-dark.webp">
    <img src="https://mrddream.github.io/BlinkerCode/mockups/everywhere-light.webp" alt="BlinkerCode in a browser on a laptop, in the Windows app and in the Android app" width="100%">
  </picture>
</p>

## Install

Paste this line on your Linux server:

```bash
curl -fsSL https://raw.githubusercontent.com/MrDDream/BlinkerCode/main/install.sh | bash
```

1. Choose **Quick** and agree once. It prints an address and a password.
2. Open that address: a wizard connects your AI, your deployment tool, your PC and your phone.

It updates in **one click**, from the badge that announces each new version.

[Docker Compose, Coolify, Dokploy, systemd, options](docs/install.md) · [Without a web page](docs/install.md#without-a-web-interface) · [Uninstall](docs/install.md#uninstalling)

<a name="network-access"></a>

> [!WARNING]
> **BlinkerCode gives a shell on your server.** Keep it on your local network or behind a VPN (Tailscale, NetBird, WireGuard), and
> never forward its port to the Internet. For a domain name, read [Network access](docs/configuration.md#network-access) first.

## New in 0.5

- **Type `/`** to pick one of the agent's commands or one of your skills, on every device.
- **Skills for the agents you pick**, written by you or imported from a Git repository or a plugin's install lines.
- **Local models** (Qwen, Devstral, gpt-oss…) from Ollama, LM Studio or vLLM, run by Codex without an OpenAI account.
- **Windows and Linux app**, with conversations in their own window and one-click updates.
- **Servers without a web page**, set up from the PC app.
- **Nothing lost when an agent stops**: its conversation stays, with a button to resume it.

## What it does

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/mockups/web-dark.webp">
    <img src="https://mrddream.github.io/BlinkerCode/mockups/web-light.webp" alt="The list of projects, and the Git tab with changes to review" width="100%">
  </picture>
</p>

| | Claude Code | Codex | Antigravity |
| --- | :---: | :---: | :---: |
| Remote control from the Android app | ✅ | ✅ | ✅ |
| Conversation and terminal, one per project and branch | ✅ | ✅ | ✅ |
| Commands and skills with `/` | ✅ | ✅ | ✅ |
| Background and scheduled tasks | ✅ | ✅ | ✅ |
| Plan usage and context | ✅ | ✅ | ✅ |
| Past conversations: read, resume | ✅ | ✅ | ✅ |

- **Compare** several agents on the same request, **hand over** a conversation, **go back** to your files before any message.
- **Files and Git** in the browser: edit, review, commit, several branches at once.
- **Deployments**: status, logs and redeploy, and a preview of a project's site.
- **Notifications** that take your answer, on Android, Windows, Linux, ntfy, Gotify or Discord.
- **Light**: Python and tmux, no database, no external script. English or French.

[All features](docs/features.md) · [The agents in detail](docs/agents.md)

## Android app

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/mockups/android-dark.webp">
    <img src="https://mrddream.github.io/BlinkerCode/mockups/android-light.webp" alt="The Android app: conversations, an answer, a command to approve, and usage" width="100%">
  </picture>
</p>

Drive the three agents from your phone: write, dictate, send a photo, read a plan, approve a command from the notification. It
talks to your server directly, with no third-party service.

**[Download the APK](https://mrddream.github.io/BlinkerCode/download/android/)** (Android 8 or later) · [Set it up](docs/android.md)

<a name="windows-app"></a>

## Windows and Linux app

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/mockups/windows-dark.webp">
    <img src="https://mrddream.github.io/BlinkerCode/mockups/windows-light.webp" alt="The Windows app: a conversation with the Git panel, and the list of commands" width="100%">
  </picture>
</p>

The same pages in a window of their own, an icon next to the clock, and `Ctrl+Alt+B` to ask something from any program.

**[Download the installer](https://mrddream.github.io/BlinkerCode/download/windows/)** (Windows 11) · [Set it up](docs/windows.md)

**[Download the .deb](https://mrddream.github.io/BlinkerCode/download/deb/)** (Ubuntu 22.04+, Debian 12+) · **[.rpm](https://mrddream.github.io/BlinkerCode/download/rpm/)** (Fedora) · [Set it up](docs/linux.md)

The installer is not signed for Windows, which asks you to confirm: **More info › Run anyway**.

## Documentation

| Guide | What is in it |
| --- | --- |
| [Features](docs/features.md) | Everything BlinkerCode does, screen by screen |
| [Install, update, uninstall](docs/install.md) | Every way to install, options, first login, updates |
| [AI agents](docs/agents.md) | Claude Code, Codex, Antigravity, local models, comparing and delegating |
| [Android app](docs/android.md) | Pairing, access from outside, notifications |
| [Windows app](docs/windows.md) | Pairing, rights, SSH tunnel, updates |
| [Linux app](docs/linux.md) | Packages, icon, shortcut, lock, updates |
| [Configuration and security](docs/configuration.md) | Network access, sign-in, alerts, backups, environment variables |
| [Development](docs/development.md) | Tests, repository layout, releases |

Found a vulnerability? Report it privately in the [Security tab](https://github.com/MrDDream/BlinkerCode/security).

## License

Free to use, with public source code, under the [Apache 2.0 license with the Commons Clause](LICENSE): use it at home or at work,
change it, share it for free with its license. You may not sell it, nor a service based on it. Versions up to 0.4.0 were released
under the MIT license. Bundled components keep [their own licenses](THIRD_PARTY.md).

BlinkerCode is an independent project, **not affiliated with Anthropic, OpenAI or Google**. Claude, Codex and Antigravity are trademarks of
their owners.
