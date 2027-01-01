[BlinkerCode](../README.md) · **English** · [Français](fr/windows.md)

# Windows app

**[Download the installer](https://mrddream.github.io/BlinkerCode/download/windows/)** (`BlinkerCode-Windows-v<version>.exe`)

An app for Windows 11 (not tested yet on Windows 10), connected to your server: the same pages as the web interface, plus an icon next to the clock,
notifications you can answer, and a small window that opens anywhere with `Ctrl+Alt+B`. Nothing else runs on the PC. It installs
without administrator rights; as it is not signed, Windows asks you to confirm (**More info › Run anyway**).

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
