[BlinkerCode](../README.md) · **English** · [Français](fr/linux.md)

# Linux app

**[Download the .deb](https://mrddream.github.io/BlinkerCode/download/deb/)** for Ubuntu 22.04 or later and Debian 12 or later · **[Download the .rpm](https://mrddream.github.io/BlinkerCode/download/rpm/)** for Fedora

```bash
sudo apt install ./BlinkerCode-Linux-v*.deb    # Ubuntu, Debian
sudo dnf install ./BlinkerCode-Linux-v*.rpm    # Fedora
```

For 64-bit Intel and AMD PCs. The same app as [on Windows](windows.md): the pages of the web interface, notifications you can answer,
a small window to ask something, and an SSH tunnel to a rented server. Pairing, rights and the tunnel are explained in that guide.

It was tried with GNOME and Xfce on virtual desktops. KDE and a real PC have not been tried yet: tell us what you see in the
[issues](https://github.com/MrDDream/BlinkerCode/issues).

**Icon next to the clock.** Closing the window leaves the app there, so that it keeps notifying you. GNOME shows such icons only
with the AppIndicator extension, which Ubuntu includes. Without it, closing the window stops the app.

**Shortcut.** `Ctrl+Alt+B` opens the small window from any program. On Wayland, turn it on in **Settings**: your desktop asks for
your approval once. If your desktop gives no shortcuts to apps, create one in its keyboard settings with the command
`BlinkerCode --quick`. The first screenshot also asks for your approval.

**Lock.** In **Settings**, you can ask for your session password when the app opens, and after 5 minutes without a window on screen.

**Keys.** The key of this PC is encrypted with one kept in your keyring (GNOME, KDE or another). Without a keyring, it stays in a
file that only your account can read, and **Settings** says so.

**Updates.** Once your server is up to date, the app offers the matching version: click **Install version …** in the sidebar or in
**Settings**, then type an administrator password. The app opens again and stays paired. The file comes through your server, but only
packages signed with the project's key are installed.

**Uninstall.** Use **Settings › Sign out** first, to remove the PC from the server, then `sudo apt remove blinkercode-desktop` or
`sudo dnf remove blinkercode-desktop`.
