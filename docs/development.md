[BlinkerCode](../README.md) · **English** · [Français](fr/development.md)

# Development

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
python3 tests/legacy.py                  # installation made under the former name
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
desktop/       Windows and Linux app (Rust, Tauri), its interface is built from static/: see desktop/README.md
static/        interface (vanilla JS, no build step), vendor/, icons, locales
deploy/        docker-compose.yml, .env.example, container script, systemd services
docs/          the guides, in English and in French (fr/)
site/          website (GitHub Pages): landing page, live demo; each release rebuilds it with its download links
tests/         smoke test, update check, translations, JavaScript check
tools/         libraries, icons, logos, site build and screenshots
Dockerfile     image published to ghcr.io/mrddream/blinkercode
```

```bash
python3 tools/vendor.py                 # browser libraries → static/vendor (checksums verified)
python3 tools/fetch_icons.py            # icons → static/icons.js
python3 tools/make_icons.py             # logo and app icons
python3 tools/fetch_platform_logos.py   # platform logos
python3 tools/build_site.py && python3 tools/screenshots.py && python3 tools/mockups.py   # website, its screenshots and mockups
python3 android/tools/captures.py emulator-5590     # pictures of the Android app, in a running emulator
python3 android/tools/essai.py emulator-5590 skills  # the real app against a throwaway server (also: pages, conversations, rename, models)
CHROME=… python3 android/tools/logos.py            # local model logos for Android
python3 desktop/tools/vitrine.py                    # pictures of the Windows app
python3 tools/build_site.py --serve 8799   # website and demo on http://127.0.0.1:8799/BlinkerCode/
```

Releases: set the same number in [`VERSION`](../VERSION), `android/app/build.gradle.kts` and `desktop/Cargo.toml`, tag `vX.Y.Z` and push the tag; the
[Docker workflow](../.github/workflows/docker.yml) publishes the image. The APK, the Windows installer and the Linux packages are attached
to the release by hand, after `./gradlew :app:assembleRelease` with your own key in `android/keystore.properties`, and
`desktop/tools/installeur.sh` and `desktop/tools/paquets.sh`. Next to the installer and each package, attach its `.sig` file, made by
`desktop/tools/signer.py`: without it, the app offers no update.

</details>
