[BlinkerCode](../../README.fr.md) · [English](../android.md) · **Français**

# App Android

[`android/`](../../android) contient une app native (Kotlin, Jetpack Compose, Android 8+) faite pour discuter avec tes agents :
- **Conversations** : sessions en direct, messages lisibles, dictée, photos et fichiers (50 Mo chacun, y compris partagés depuis
  une autre app), messages enregistrés, conversations épinglées, reprise des anciennes, recherche dans le texte des messages.
- **Questions d'un agent** : les formulaires de Claude, Codex et Antigravity s'affichent un par un, avec choix simples ou
  multiples et réponse libre.
- **Plans de Claude** : le plan proposé se lit en entier, mis en forme. On l'approuve, ou on écrit ce qu'il faut changer.
- **Hors connexion** : les dernières conversations restent lisibles, et les messages écrits partent au retour du réseau.
- **Code et déploiements** : relire ce qui a changé, valider avec un commit, suivre et relancer les applications de
  Coolify ou Dokploy. Les variables d'environnement, les domaines et les suppressions restent dans l'interface web.
- **Versions** : revenir aux fichiers d'avant un message, ou donner la même demande à plusieurs IA (fichiers joints et permissions au choix) et garder la meilleure version.
- **Relais et résumé** : passer une conversation à une autre IA quand le quota s'épuise, lire le résumé du jour et le régler.
- **Fichiers des projets** : parcourir et lire, avec le code en couleurs, la recherche et la taille du texte au choix. **Désactivé par défaut** : donne ce droit au téléphone dans
  **Mon compte › Appareils**. Lecture seule ; `.env`, clés et autres fichiers de secrets reconnus à leur nom restent fermés, y compris
  dans les changements Git et les comparaisons.
- **Aperçu du site** : voir le site d'un projet, le lancer et l'arrêter. **Désactivé par défaut** : donne ce droit au téléphone dans
  **Mon compte › Appareils**. Lecture seule (un formulaire n'y envoie rien), et seulement les sites lancés depuis le projet.
- **Écran d'accueil** : un widget montre les sessions en cours et celles qui t'attendent ; l'icône de l'app a ses raccourcis.
- **Skills** : en écrire, choisir les IA et les projets qui s'en servent, ou en importer d'un dépôt après avoir lu ce qu'ils contiennent.
- **Partagé avec le web** : conversations épinglées et archivées, messages enregistrés.

**Comment elle se connecte.** Par ton réseau local ou ton VPN, l'app va directement à BlinkerCode, en chiffré, par le port déjà
utilisé. Depuis Internet, elle passe par une petite passerelle, seule chose exposée :

```
Réseau local ou VPN    téléphone ── Wi-Fi ou VPN ──────> BlinkerCode, port 8787           rien à installer, aucun port de plus
De partout, sans VPN   téléphone ── HTTPS ──> proxy ──> passerelle mobile ──> BlinkerCode    seule la passerelle est exposée
```

| Choix | Ce qu'il faut | À savoir |
| --- | --- | --- |
| **VPN** (Tailscale, NetBird, WireGuard…) | Le VPN sur le serveur et sur le téléphone | Marche chez toi comme ailleurs. **Conseillé.** |
| **Réseau local** | Le téléphone sur le même réseau | Seulement chez toi. Le téléphone essaie l'adresse locale et celle du VPN |
| **Internet** | Un nom de domaine et un proxy HTTPS | Fonctionne sans VPN |


- Un téléphone atteint une courte liste de routes et rien d'autre, avec ou sans passerelle. La passerelle ne détient aucun secret.
  Un appareil associé peut changer ton pseudo et ta photo, jamais ton mot de passe, la double authentification ou les appareils.
- Chaque téléphone crée sa propre clé, qui ne peut pas en sortir. **Tu valides chaque appareil dans BlinkerCode**, en
  comparant un code à 6 chiffres, et tu peux le révoquer à tout moment. Chaque requête est signée : un proxy sur le trajet
  ne peut ni agir à ta place ni rejouer une requête. Un proxy qui termine le TLS peut en revanche lire ce qui y passe.

**Mise en place**

1. Télécharge `BlinkerCode-Android-v<version>.apk` depuis la [dernière version](https://mrddream.github.io/BlinkerCode/download/android/)
   sur ton téléphone et ouvre-le. Android demande une fois si ton navigateur peut installer des apps.
2. Dans **Paramètres › Accès mobile**, choisis **Réseau local ou VPN**, puis **Activer l'accès mobile** : il n'y a rien à installer
   ni à saisir. Ou choisis **De partout, sans VPN**, puis où va la passerelle :
   - **Coolify** ou **Dokploy**, s'ils sont reliés à BlinkerCode sur la même machine : le service, le domaine et le certificat
     HTTPS sont créés pour toi. Le domaine doit déjà pointer vers ton serveur.
   - **Sur ce serveur** : un service systemd de ton utilisateur, sans Docker. BlinkerCode affiche la cible à donner à ton
     reverse proxy, avec un exemple pour Caddy et pour Nginx. N'expose jamais le port 8787.
3. L'état sous l'adresse dit si elle mène bien à BlinkerCode. Active l'accès si ce n'est pas déjà fait.
4. Dans **Mon compte › Appareils**, **Ajouter › Un téléphone** et scanne le QR code. Sur Android 17 et suivants, accepte l'accès
   aux **appareils à proximité** : sans lui, Android bloque les serveurs du réseau local.

Le QR code contient l'adresse du serveur : si tu changes celle de la passerelle, relie de nouveau tes téléphones. La connexion
directe demande la version 0.5.0 de l'app. Une passerelle locale installée par une version précédente marche toujours, sur son
propre port (8788) : retire-la dans **Paramètres › Accès mobile** pour passer à la connexion directe.

La passerelle suit les mises à jour de BlinkerCode. Avec Docker Compose, tu peux aussi la lancer à la main :
`docker compose --profile mobile -f deploy/docker-compose.yml --env-file deploy/.env up -d`.

**Compilation** (seulement pour modifier l'app : l'APK prêt à installer est dans la [dernière version](https://mrddream.github.io/BlinkerCode/download/android/))

```bash
cd android                        # JDK 21 et SDK Android (ANDROID_HOME) nécessaires
./gradlew :app:assembleDebug      # → app/build/outputs/apk/debug/
./gradlew :app:testDebugUnitTest :app:lintDebug
```

**Notifications.** L'app prévient quand un agent a fini, pose une question, ou approche de sa limite d'utilisation. On peut
répondre depuis la notification, téléphone déverrouillé. Elles viennent directement de ta passerelle, par une connexion gardée
ouverte, sans service tiers. Autorise l'app en arrière-plan quand Android le propose : les alertes arrivent à l'heure et
aucune notification permanente ne s'affiche. ntfy, Gotify et Discord restent possibles à côté.

**Mises à jour.** Quand l'accès mobile est activé, BlinkerCode récupère l'app de sa propre version dans la release GitHub, vérifie
qu'elle est signée avec la clé officielle, puis la propose à tes téléphones ; le fichier précédent est alors supprimé. Désactiver
**Vérifier les mises à jour** dans Paramètres arrête cela. Tu peux aussi déposer toi-même `BlinkerCode-Android-v<version>.apk` dans le dossier `app/` des données de BlinkerCode
(`~/.config/blinkercode/app/` par défaut) : l'app propose alors de l'installer. Android refuse un fichier signé par une autre clé :
pour remplacer l'app officielle par la tienne, désinstalle-la d'abord, puis associe de nouveau le téléphone. BlinkerCode ne
remplace jamais un APK signé avec ta propre clé.
