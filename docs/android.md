[BlinkerCode](../README.md) · **English** · [Français](fr/android.md)

# Android app

[`android/`](../android) is a native app (Kotlin, Jetpack Compose, Android 8+) made for conversations with your agents:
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
- **Skills**: write them, pick the AIs and projects that use them, or import them from a repository after reading what they contain.
- **Shared with the web**: pinned and archived conversations, saved messages.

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

1. Download `BlinkerCode-Android-v<version>.apk` from the [latest release](https://mrddream.github.io/BlinkerCode/download/android/)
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

**Build it** (only to change the app: the ready-made APK is in the [latest release](https://mrddream.github.io/BlinkerCode/download/android/))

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
