[BlinkerCode](../README.md) · **English** · [Français](fr/configuration.md)

# Configuration and security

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
[`deploy/.env.example`](../deploy/.env.example)).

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
