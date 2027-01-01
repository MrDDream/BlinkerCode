[BlinkerCode](../README.md) · **English** · [Français](fr/features.md)

# Features

## Claude Code, Codex and Antigravity, side by side

- One terminal per project and per agent, in **tmux**: close the browser, the agent keeps working.
- **Open Claude**, **Open Codex**, **Open Antigravity**, or **Open AI** with a picker when several are installed.
- **Background tasks**: hand off a job, read the result later, get notified at the end.
- **Skills**: write one once, attach it to your projects; every agent finds it there, or only the ones you pick. Import them
  from a Git repository, or by pasting the author's `claude plugin install`, `codex plugin add` or `npx skills add` lines.
- **The same everywhere**: pinned and archived conversations, saved messages and skills follow you in the browser, on Windows, Linux
  and Android. Archiving only puts a conversation away: search still finds it.
- **Type `/`** in a message to pick a skill or a command the agent understands, in the browser, on Windows, Linux and Android.
- **Local AIs**: Qwen, Devstral, gpt-oss… from Ollama, LM Studio or vLLM, run by Codex without an OpenAI account.
- **Scheduled tasks**: a prompt or a command, once or on a schedule, on a project or for the whole server.
- **Live state** (working, waiting for your approval), **usage** of each plan in the sidebar, **context**
  used by each session, past **conversations** to read or resume.
- **Parallel branches**: one `git worktree` and one agent session per branch.

## Your projects in the browser

- Every sub-folder of the projects folder is a project, with its logo, platforms and technologies.
- **Files**: CodeMirror editor, search, Markdown, images and PDF preview.
- **Git**: partial commit, branches, history, diff, push / pull, import from GitHub, GitLab, Codeberg,
  Forgejo or Gitea.
- **Terminals**: persistent tmux sessions for the server, each project and each agent.

## Deployments

- **Coolify** or **Dokploy** applications: status, domains, logs, variables, deploy / restart / stop.
- New projects can be linked to an application right away.

## Built for your phone

- Installable app (PWA) with a layout designed for small screens.
- Native [Android app](android.md) made for conversations with your agents.
- **ntfy**, **Gotify** or **Discord** notifications, with **Yes / No** buttons that answer an agent's question.

## On your PC

- [Windows](windows.md) and [Linux](linux.md) app with the same pages as the browser, an icon next to the clock, notifications you can answer, and a
  small window that opens anywhere with `Ctrl+Alt+B`. A conversation can move to its own window, on another screen.
- A server can do **without a web interface**: everything is then set up from this app.

## Made for a private network

- Access limited to your LAN, VPN, or a domain behind a trusted proxy.
- Password with optional 2FA (TOTP), passkeys, or OIDC (Authentik, Keycloak, Pocket ID…). Strict CSP.

## Light and yours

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
