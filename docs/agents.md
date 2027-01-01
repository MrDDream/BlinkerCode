[BlinkerCode](../README.md) · **English** · [Français](fr/agents.md)

# AI agents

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
| Remote control from the BlinkerCode app (Android, Windows, Linux) | ✅ | ✅ | ✅ |
| The vendor's own Remote Control (link and QR code) | ✅ claude.ai, Claude app | — | ✅ antigravity.google.com |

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
