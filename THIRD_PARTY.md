# Third-party components

BlinkerCode is released under the Apache 2.0 license with the Commons Clause (see `LICENSE`). It bundles the following components, each under
its own license; the license texts of the libraries are in `static/vendor/<package>@<version>/`
(CodeMirror: `static/vendor/codemirror6-*/licenses/`).

## Browser libraries (`static/vendor`, via `tools/vendor.py`)

| Component | Version | License |
| --- | --- | --- |
| [marked](https://github.com/markedjs/marked) | 18.4.4 | MIT |
| [DOMPurify](https://github.com/cure53/DOMPurify) | 3.5.2 | Apache 2.0 or MPL 2.0 |
| [CodeMirror 6](https://codemirror.net), its languages and the [Lezer](https://lezer.codemirror.net) parsers | see `static/vendor/VERSIONS.json` | MIT |
| [xterm.js](https://xtermjs.org) and addon-fit | 6.0.0 / 0.11.0 | MIT |
| [qrcode-generator](https://github.com/kazuhikoarase/qrcode-generator) | 2.0.4 | MIT |

## Android app (in the APK)

[OkHttp](https://square.github.io/okhttp/) and [Okio](https://square.github.io/okio/) (Square), [AndroidX, Jetpack Compose and Material 3](https://developer.android.com/jetpack) (Google), the [Kotlin](https://kotlinlang.org) standard library, coroutines and serialization (JetBrains), [AndroidSVG](https://bigbadaboom.github.io/androidsvg/) (Paul LeBeau): all Apache 2.0. Versions: `android/gradle/libs.versions.toml`.

## Windows app (in the installer)

[Tauri](https://tauri.app) and [Tokio](https://tokio.rs) (MIT or Apache 2.0), [rustls](https://github.com/rustls/rustls) and the other Rust libraries listed, with their full license texts, in [`desktop/ui/licences.txt`](desktop/ui/licences.txt) (also in the app: **Settings › About**). Versions: `desktop/Cargo.lock`.

## Appearance style icons (`static/icons.js`, via `tools/fetch_icons.py`)

| Family | Version | License |
| --- | --- | --- |
| [Material Symbols](https://fonts.google.com/icons) (Google) | 0.49.0 | Apache 2.0 |
| [Lucide](https://lucide.dev) | 1.76.0 | ISC |
| [Phosphor Icons](https://phosphoricons.com) | 2.1.1 | MIT |
| [Fluent UI System Icons](https://github.com/microsoft/fluentui-system-icons) (Microsoft) | 1.1.347 | MIT |
| [Tabler Icons](https://tabler.io/icons) | 3.52.0 | MIT |

## Fonts

- `static/fonts/SymbolsNerdFontMono-3.3.0.ttf`: [Nerd Fonts](https://www.nerdfonts.com) (MIT; the glyphs
  come from icon sets under free licenses, detailed by the project).
- `static/fonts/Archivo-700.woff2` and `android/app/src/main/res/font/archivo.ttf` (letters of the name only):
  [Archivo](https://github.com/Omnibus-Type/Archivo) (SIL Open Font License 1.1).
- `static/fonts/RobotoFlex-*`, `RobotoMono-*` and `NotoSerif-*` (via `tools/vendor.py`, from the
  [Fontsource](https://fontsource.org) packages, version 6.0.1): Roboto Flex, Roboto Mono and Noto Serif (SIL Open Font
  License 1.1, texts next to the files). No font is loaded from Google.

## Platform logos (`static/logos/platform`, via `tools/fetch_platform_logos.py`)

| Logo | Source | License |
| --- | --- | --- |
| Apple, Discord, Linux, Telegram | [Simple Icons](https://simpleicons.org) 16.38.0 | CC0 1.0 |
| Android | Simple Icons 16.38.0 | CC BY 3.0: the Android robot is reproduced or modified from work created and shared by Google and used according to terms described in the Creative Commons 3.0 Attribution License |
| Windows | [Devicon](https://devicon.dev) 2.18.0 | MIT |
| Web | original BlinkerCode drawing | MIT (project license) |

Tux, the Linux mascot, was created by Larry Ewing with The GIMP.

## Logos (`static/logos`)

See `static/logos/CREDITS.txt`:

| Logos | Source | License |
| --- | --- | --- |
| Technologies (`tech/`), except those below | [Devicon](https://devicon.dev) 2.16.0 | MIT |
| Technologies android, docker, golang, html5, java, node-js, python, rust, typescript; notification services (gotify, ntfy, discord) | [selfh.st icons](https://selfh.st/icons/) ([repository](https://github.com/selfhst/icons)), © selfh.st | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Avalonia | Avalonia UI | brand logo |
| Codex (`codex.svg`, OpenAI logo) | [Simple Icons](https://simpleicons.org) 15.22.0 (last release that ships it), `fill` added | CC0 1.0 |
| Antigravity (`antigravity.svg`, colour logo) | [LobeHub Icons](https://github.com/lobehub/lobe-icons) 1.107.0 (`@lobehub/icons-static-svg`), size and style attributes removed | MIT |
| Local models (`model/`: Qwen, Llama, Mistral, DeepSeek, Gemma, gpt-oss, Phi, GLM, Kimi, Granite, Nemotron, Cohere, MiniMax), via `tools/fetch_model_logos.py` | [LobeHub Icons](https://github.com/lobehub/lobe-icons) 1.107.0, size and style attributes removed | MIT |

The selfh.st icons are reproduced without modifying the drawing; only the way the SVG file is written may
differ from the current version of the original repository (style attributes). They remain under CC BY 4.0,
without warranty, as that license provides. Trademarks (Claude, OpenAI, Codex, Google, Antigravity, GitHub, GitLab, Discord,
Coolify, Dokploy…) remain the property of their owners; their logos are used only to identify them.
OpenAI and Codex are trademarks of OpenAI.
Google and Antigravity are trademarks of Google LLC.
BlinkerCode is not affiliated with any of them.
