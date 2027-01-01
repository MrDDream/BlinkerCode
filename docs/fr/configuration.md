[BlinkerCode](../../README.fr.md) · [English](../configuration.md) · **Français**

# Configuration et sécurité

Tout ce qui suit se règle dans la page **Paramètres**.

### Accès réseau

**Paramètres › Sécurité › Accès réseau** choisit d'où BlinkerCode répond. Les autres adresses reçoivent une
erreur 403 avant même la page de connexion. Tant que rien n'y est coché, `BLINKERCODE_ALLOWED_NETWORKS` s'applique.

| Choix | Autorise |
| --- | --- |
| Réseau local | 192.168.x et la machine elle-même (10.x et 172.16-31.x servent à Docker : ajoute-les en IP précises) |
| VPN | 100.64.0.0/10 par défaut (Tailscale, NetBird), ou tes sous-réseaux (WireGuard…) |
| Nom de domaine | BlinkerCode derrière un proxy (Traefik, Caddy, nginx…) : indique le domaine et le **proxy de confiance** |
| IP précises | Toujours autorisées ; avec un domaine, elles restreignent aussi l'accès par celui-ci |

<details>
<summary><b>Noms d'hôte, pare-feu et récupération</b></summary>

- BlinkerCode refuse d'enregistrer un réglage qui couperait ta propre connexion. Bloqué quand même : mets
  `BLINKERCODE_ACCESS_RESET=1`, redémarre, corrige le réglage, puis retire la variable.
- **Noms d'hôte** : BlinkerCode répond à son IP, aux noms locaux ou VPN (`mon-serveur`, `*.local`, `*.ts.net`,
  `*.netbird.cloud`…) et aux domaines configurés ; tout autre nom reçoit une erreur 421 (protection contre le
  DNS rebinding). Ajoute des noms avec `BLINKERCODE_ALLOWED_HOSTS=nom1,nom2`.
- **Pare-feu** : avec Docker, le port publié contourne UFW, c'est donc le filtre ci-dessus qui te protège.
  Avec systemd, ouvre le port seulement sur l'interface du VPN, par exemple
  `sudo ufw allow in on wt0 to any port 8787 proto tcp`. Si ta box laisse entrer l'IPv6, active son pare-feu IPv6.

</details>

### Connexion

- **Mot de passe** (PBKDF2) avec **double authentification** (TOTP) en option et 8 codes de secours. Le mot de passe est
  redemandé pour l'activer, et pour ajouter ou supprimer une clé d'accès.
- **Clés d'accès** (empreinte, visage ou code de l'appareil), à ajouter dans Mon compte › Connexion. Elles demandent une
  adresse en HTTPS avec un nom de domaine : les navigateurs n'en proposent pas sur `http://192.168.…`.
- **OIDC** (Authentik, Keycloak, Pocket ID, Authelia, Zitadel, Google…) : URI de redirection
  `<adresse de BlinkerCode>/auth/oidc/callback`, accès limité à des e-mails vérifiés ou à un groupe, option
  « OIDC seul ». Fournisseur en panne : `BLINKERCODE_OIDC_DISABLE=1` puis redémarrage.
- Sessions de 7 jours renouvelées à l'usage ; **Déconnecter tous les appareils** dans Mon compte.
- Téléphone de double authentification perdu sans code de secours : vide `totp_secret` dans
  `~/.config/blinkercode/config.json`, puis redémarre.

### Alertes, résumé et sauvegardes

- **Alertes du serveur** : disque ou mémoire presque pleins et déploiement en échec, envoyés au service de notification et aux
  téléphones reliés (Paramètres › Notifications).
- **Résumé du jour** (désactivé par défaut) : ce que les IA ont fait, ce qui t'attend et ce qui a échoué, à l'heure et avec le contenu
  choisis dans Paramètres › Notifications. Aucun quota utilisé.
- **Sauvegarde** (Paramètres › Sauvegarde) : un fichier chiffré par ta phrase de passe, avec réglages, jetons, skills,
  tâches planifiées, icônes et appareils. Ni les projets, ni les conversations, ni ce qui sert à se connecter n'y sont.
  Restaurer ne supprime rien ; l'état d'avant est gardé dans `~/.config/blinkercode/avant-restauration`.
- **Sauvegarde automatique** (désactivée par défaut) : une par semaine, chiffrée, dans `sauvegardes/` du dossier de BlinkerCode. La phrase
  de passe y est gardée dans un fichier que seul ton compte peut lire. Télécharge une sauvegarde de temps en temps : elles sont sur
  le même disque.

### Notifications

**ntfy** (sujet long et secret, de préférence avec un jeton), **Gotify** ou **Discord**. Quand un agent pose
une question, les boutons **Oui / Non** y répondent : liens signés, valables 10 minutes, à usage unique.

### Comptes Git

GitHub, GitLab, Codeberg, Forgejo ou Gitea, avec un jeton. **Importer** dans un nouveau projet liste tes
dépôts ; le jeton authentifie aussi `clone`, `pull` et `push` en HTTPS, par l'environnement de git (jamais
dans la ligne de commande ni dans `.git/config`).

### Déploiement

Choisis *Aucun*, *Coolify* ou *Dokploy*. Sans outil, tout ce qui concerne le déploiement disparaît.

- **Coolify** : *Keys & Tokens › API tokens* (*root* ou *write*), URL de l'API `http://localhost:8000`
  (systemd) ou `http://host.docker.internal:8000` (conteneur).
- **Dokploy** : *Settings › Profile › API/CLI*, URL `http://host.docker.internal:3000` depuis le conteneur.

### Apparence et app

Thème et langue sont dans **Mon compte › Profil** (clic sur ton nom, puis Paramètres) ; l'app installable (PWA) est dans **Mon compte › Appareils**. Les navigateurs
n'installent une app qu'en **HTTPS** : utilise un nom de domaine ou le HTTPS de ton VPN.

## Variables d'environnement

Toutes facultatives. systemd : `~/.config/blinkercode/blinkercode.env` ; conteneur : `deploy/.env` (voir
[`deploy/.env.example`](../../deploy/.env.example)).

<details>
<summary><b>Toutes les variables</b></summary>

| Variable | Rôle |
| --- | --- |
| `BLINKERCODE_HOST`, `BLINKERCODE_PORT` | Adresse et port d'écoute (`0.0.0.0`, `8787`) |
| `BLINKERCODE_HEADLESS=1` | Premier démarrage sans interface web |
| `BLINKERCODE_DESK_PORT`, `BLINKERCODE_DESK_HOST` | Port et adresse d'écoute à part pour la connexion directe des applications (par défaut, ceux de BlinkerCode) |
| `BLINKERCODE_LANGUAGE` | Langue initiale de l'interface : `en` ou `fr` |
| `BLINKERCODE_PASSWORD` | Mot de passe fixe (sinon généré, modifiable dans les Paramètres) |
| `BLINKERCODE_ALLOWED_NETWORKS` | Réseaux autorisés tant que l'accès réseau n'est pas réglé dans les Paramètres |
| `BLINKERCODE_ALLOWED_HOSTS` | Noms d'hôte acceptés en plus |
| `BLINKERCODE_ACCESS_RESET=1` | Ignorer le réglage d'accès réseau (récupération) |
| `BLINKERCODE_OIDC_DISABLE=1` | Désactiver OIDC et rétablir le mot de passe (récupération) |
| `BLINKERCODE_PUBLIC_URL` | Adresse de BlinkerCode vue de tes appareils (liens des notifications, OIDC) |
| `BLINKERCODE_DATA` | Dossier des données (`~/.config/blinkercode`) |
| `BLINKERCODE_TMUX_SOCKET` | Socket du serveur tmux de l'hôte (mode conteneur) |
| `BLINKERCODE_HOSTNAME` | Nom du serveur affiché |
| `PROJECTS_ROOT` | Dossier des projets |
| `CLAUDE_BIN`, `CODEX_BIN`, `ANTIGRAVITY_BIN` | Chemins des exécutables `claude`, `codex` et `agy` |
| `BLINKERCODE_UPDATE_CHECK=0` | Ne pas consulter GitHub pour les nouvelles versions |
| `COOLIFY_URL`, `COOLIFY_TOKEN`, `DOKPLOY_URL`, `DOKPLOY_TOKEN` | Outil de déploiement (aussi dans les Paramètres) |

</details>

## Sécurité

- Chaque téléphone et chaque PC a ses propres droits, donnés dans **Mon compte › Appareils** et retirés aussitôt. Un téléphone ne peut
  jamais recevoir ceux d'un PC, et un PC qui passe par la passerelle mobile n'a que ceux d'un téléphone.
- Cookie de session signé `HttpOnly` + `SameSite=Strict`, en-tête anti-CSRF, limite des tentatives de
  connexion, journal des connexions.
- CSP stricte (aucun script externe), `nosniff`, `frame-ancestors 'none'`, contrôle du nom d'hôte.
- Chemins de fichiers confinés au projet ; contenu des dépôts traité comme non fiable (Markdown nettoyé,
  lectures bornées, confirmation avant de faire confiance à une configuration d'agent).
- Les secrets du serveur ne sont jamais transmis aux terminaux ni aux sessions d'agents.
- Conteneur : image de base épinglée, IPv4 seulement, pas d'élévation de privilèges, capacités réduites,
  limites de mémoire et de processus. Les images sont construites par GitHub Actions, avec des actions
  épinglées par SHA de commit.

Une faille ? Signale-la en privé dans l'[onglet Security](https://github.com/MrDDream/BlinkerCode/security)
plutôt que dans une issue publique.
