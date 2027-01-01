[BlinkerCode](../../README.fr.md) · [English](../development.md) · **Français**

# Développement

```bash
BLINKERCODE_PORT=8787 python3 server.py    # démarrage
python3 tests/smoke.py                   # instance isolée, appelle chaque route
python3 tests/features.py                # skills, tâches planifiées, modèles, installation de la passerelle
python3 tests/skills_ia.py               # skills réservés à une IA, import depuis un dépôt, commandes « / », IA locales
python3 tests/access.py                  # sauvegarde chiffrée et clés d'accès
python3 tests/versions.py                # retour en arrière, comparaison d'IA et aperçu du site
python3 tests/setup.py                   # assistant de premier démarrage et installateur
python3 tests/uninstall.py               # désinstallation, dans un dossier jetable
python3 tests/mobile.py                  # passerelle du téléphone : association, signatures, routes permises
python3 tests/desk.py                    # administration depuis un PC, serveur sans interface web
python3 tests/gardefous.py               # dépôts, consignes et messages piégés
python3 tests/legacy.py                  # installation faite sous l’ancien nom
python3 tests/routine.py                 # relais entre IA, sauvegarde automatique et résumé du jour
python3 tests/test_updates.py            # vérification des mises à jour contre une fausse API GitHub
python3 tests/selfupdate.py              # mise à jour en un clic, app Android proposée aux téléphones
python3 tests/check_i18n.py              # toutes les phrases traduites
python3 tests/screens.py                 # chaque page dans un vrai navigateur (Chrome)
python3 tests/check_js.py static/*.js static/ui/*.js    # syntaxe JavaScript (sans node)
bash -n install.sh && ./install.sh --dry-run --yes
```

<details>
<summary><b>Organisation du dépôt et outils</b></summary>

```
server.py      serveur HTTP
gateway.py     passerelle de l'app Android
blinkercode/   routes de l'API, authentification, projets, Git, agents (tmux), terminaux, tâches, accès, OIDC, TOTP,
               notifications, forges Git, Coolify / Dokploy, statistiques, mises à jour
android/       app Android (Kotlin, Jetpack Compose)
desktop/       application Windows et Linux (Rust, Tauri), dont l'interface est assemblée depuis static/ : voir desktop/README.md
static/        interface (JS sans framework ni compilation), vendor/, icônes, traductions
deploy/        docker-compose.yml, .env.example, script du conteneur, services systemd
docs/          les guides, en anglais et en français (fr/)
site/          site web (GitHub Pages) : page d'accueil, démo en ligne ; chaque release le reconstruit avec ses liens de téléchargement
tests/         test de fumée, mises à jour, traductions, contrôle JavaScript
tools/         bibliothèques, icônes, logos, construction du site et captures
Dockerfile     image publiée sur ghcr.io/mrddream/blinkercode
```

```bash
python3 tools/vendor.py                 # bibliothèques du navigateur → static/vendor (sommes vérifiées)
python3 tools/fetch_icons.py            # icônes → static/icons.js
python3 tools/make_icons.py             # logo et icônes de l'app
python3 tools/fetch_platform_logos.py   # logos des plateformes
python3 tools/build_site.py && python3 tools/screenshots.py && python3 tools/mockups.py   # site, ses captures et ses maquettes
python3 android/tools/captures.py emulator-5590     # images de l'application Android, dans un émulateur ouvert
python3 android/tools/essai.py emulator-5590 skills  # la vraie app face à un serveur jetable (aussi : pages, conversations, rename, models)
CHROME=… python3 android/tools/logos.py            # logos des modèles locaux pour Android
python3 desktop/tools/vitrine.py                    # images de l'application Windows
python3 tools/build_site.py --serve 8799   # site et démo sur http://127.0.0.1:8799/BlinkerCode/
```

Publier une version : mets le même numéro dans [`VERSION`](../../VERSION), `android/app/build.gradle.kts` et `desktop/Cargo.toml`, crée le tag `vX.Y.Z` et pousse-le ; le
[workflow Docker](../../.github/workflows/docker.yml) publie l'image. L'APK, l'installeur Windows et les paquets Linux sont
joints à la main à la version publiée, après `./gradlew :app:assembleRelease` avec ta propre clé dans
`android/keystore.properties`, `desktop/tools/installeur.sh` et `desktop/tools/paquets.sh`. À côté de l'installeur et de chaque paquet, joins son
fichier `.sig`, créé par `desktop/tools/signer.py` : sans lui, l'application ne propose aucune mise à jour.

</details>
