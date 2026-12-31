<div align="center">

<img src="static/logo.svg" alt="Logo de BlinkerCode" width="96" height="96">

# BlinkerCode

**Tes agents de code, sur ton propre serveur.**

[![Dernière version](https://img.shields.io/github/v/release/MrDDream/BlinkerCode?label=version&color=1A1A18)](https://github.com/MrDDream/BlinkerCode/releases/latest)
[![Tests](https://img.shields.io/github/actions/workflow/status/MrDDream/BlinkerCode/tests.yml?branch=main&label=tests)](https://github.com/MrDDream/BlinkerCode/actions/workflows/tests.yml)
[![Image Docker](https://img.shields.io/badge/ghcr.io-mrddream%2Fblinkercode-1A1A18?logo=docker&logoColor=white)](https://github.com/MrDDream/BlinkerCode/pkgs/container/blinkercode)
[![Licence : Apache 2.0 avec Commons Clause](https://img.shields.io/badge/licence-Apache_2.0_%2B_Commons_Clause-F0562B)](LICENSE)

[Site](https://mrddream.github.io/BlinkerCode/) · [Démo en ligne](https://mrddream.github.io/BlinkerCode/demo/?lang=fr) · [English](README.md) · **Français**

</div>

BlinkerCode est une **console web auto-hébergée** pour **Claude Code**, **OpenAI Codex** et **Google Antigravity**. Depuis un
navigateur, l'[app Android](#app-android) ou l'[application Windows](#application-windows), tu retrouves les conversations de tes agents, tes projets, leurs fichiers et
leur historique Git, des terminaux, et tes déploiements **Coolify** ou **Dokploy**, au même endroit.

Lance un agent sur un projet, ferme l'onglet, reprends plus tard depuis ton téléphone : les sessions vivent
dans tmux sur le serveur, et BlinkerCode te prévient quand un agent a fini ou attend ta réponse.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/screens/home-dark.webp">
    <img src="https://mrddream.github.io/BlinkerCode/screens/home-light.webp" alt="Accueil de BlinkerCode : lancer une tâche, agents en cours, résumé du jour et questions en attente" width="100%">
  </picture>
</p>

<table>
  <tr>
    <td width="33%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/screens/chat-dark.webp">
        <img src="https://mrddream.github.io/BlinkerCode/screens/chat-light.webp" alt="Une conversation avec un agent, les fichiers modifiés et les tâches de fond" width="100%">
      </picture>
      <br><sub><b>Conversation</b></sub>
    </td>
    <td width="33%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/screens/git-dark.webp">
        <img src="https://mrddream.github.io/BlinkerCode/screens/git-light.webp" alt="Onglet Git : modifications, commit partiel, branches et historique" width="100%">
      </picture>
      <br><sub><b>Git</b></sub>
    </td>
    <td width="33%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/screens/deploy-dark.webp">
        <img src="https://mrddream.github.io/BlinkerCode/screens/deploy-light.webp" alt="Déploiements : état, journaux et actions" width="100%">
      </picture>
      <br><sub><b>Déploiements</b></sub>
    </td>
  </tr>
</table>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/screens/mobile-home-dark.webp">
    <img src="https://mrddream.github.io/BlinkerCode/screens/mobile-home-light.webp" alt="Accueil de BlinkerCode sur un téléphone" width="220">
  </picture>
  &nbsp;&nbsp;
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/screens/mobile-chat-dark.webp">
    <img src="https://mrddream.github.io/BlinkerCode/screens/mobile-chat-light.webp" alt="Une conversation avec un agent sur un téléphone" width="220">
  </picture>
</p>

> [!WARNING]
> **BlinkerCode donne un shell sur ton serveur.** Garde-le sur ton réseau local ou derrière un VPN
> (Tailscale, NetBird, WireGuard). N'ouvre pas son port sur Internet ; pour un accès par nom de domaine,
> lis d'abord [Accès réseau](#accès-réseau).

## Sommaire

- [Fonctions](#fonctions)
- [Démarrer](#démarrer) : [installer](#installer) · [Docker Compose](#avec-docker-compose) · [systemd](#service-systemd-à-la-main) · [Coolify / Dokploy](#avec-coolify-ou-dokploy) · [première connexion](#première-connexion)
- [Mettre à jour](#mettre-à-jour)
- [Désinstaller](#désinstaller)
- [Agents IA](#agents-ia)
- [App Android](#app-android)
- [Application Windows](#application-windows)
- [Travailler avec plusieurs IA](#travailler-avec-plusieurs-ia)
- [Configuration](#configuration)
- [Variables d'environnement](#variables-denvironnement)
- [Sécurité](#sécurité)
- [Développement](#développement)
- [Licence et crédits](#licence-et-crédits)

## Fonctions

### Claude Code, Codex et Antigravity, côte à côte

- Un terminal par projet et par agent, dans **tmux** : ferme le navigateur, l'agent continue.
- **Ouvrir Claude**, **Ouvrir Codex**, **Ouvrir Antigravity**, ou **Ouvrir IA** avec un choix quand plusieurs sont installés.
- **Tâches de fond** : confie un travail, lis le résultat plus tard, sois prévenu à la fin.
- **Skills** : écris-en un une fois, rattache-le à tes projets ; chaque agent l'y trouve, ou seulement ceux que tu choisis.
  Importe-les d'un dépôt Git, ou colle les lignes `claude plugin install`, `codex plugin add` ou `npx skills add` de l'auteur.
- **Tape `/`** dans un message pour choisir un skill ou une commande que l'agent comprend : navigateur, Windows et Android.
- **IA locales** : Qwen, Devstral, gpt-oss… servis par Ollama, LM Studio ou vLLM, que Codex fait travailler sans compte OpenAI.
- **Tâches planifiées** : une consigne ou une commande, une fois ou à répétition, sur un projet ou pour tout le serveur.
- **État en direct** (travaille, attend ta validation), **utilisation** de chaque forfait dans la barre
  latérale, **contexte** utilisé par chaque session, **conversations** passées à relire ou reprendre.
- **Branches en parallèle** : un `git worktree` et une session d'agent par branche.

### Tes projets dans le navigateur

- Chaque sous-dossier du dossier des projets est un projet, avec son logo, ses plateformes et ses technos.
- **Fichiers** : éditeur CodeMirror, recherche, aperçu Markdown, images et PDF.
- **Git** : commit partiel, branches, historique, diff, push / pull, import depuis GitHub, GitLab, Codeberg,
  Forgejo ou Gitea.
- **Terminaux** : sessions tmux persistantes pour le serveur, chaque projet et chaque agent.

### Déploiements

- Applications **Coolify** ou **Dokploy** : état, domaines, journaux, variables, déployer / redémarrer / arrêter.
- Un nouveau projet peut être relié tout de suite à une application.

### Pensé pour ton téléphone

- App installable (PWA), avec une mise en page prévue pour les petits écrans.
- [App Android](#app-android) native, faite pour les conversations avec tes agents.
- Notifications **ntfy**, **Gotify** ou **Discord**, avec des boutons **Oui / Non** qui répondent à la
  question d'un agent.

### Sur ton PC

- [Application Windows](#application-windows) avec les mêmes pages que le navigateur, une icône près de l'horloge, des
  notifications auxquelles tu peux répondre, et une petite fenêtre qui s'ouvre partout avec `Ctrl+Alt+B`.
  Une conversation peut passer dans sa propre fenêtre, sur un autre écran.
- Un serveur peut se passer **d'interface web** : tout se règle alors depuis cette application.

### Fait pour un réseau privé

- Accès limité à ton réseau local, ton VPN, ou un domaine derrière un proxy de confiance.
- Mot de passe avec double authentification (TOTP) en option, clés d'accès, ou OIDC (Authentik, Keycloak, Pocket ID…). CSP stricte.

### Léger, et à ton goût

- Python 3 (bibliothèque standard), `tmux` et `git` : ni base de données, ni compilation, ni CDN ;
  les polices aussi sont servies par ton serveur.
- Anglais ou français, thèmes clair et sombre.
- Palette de commandes **Ctrl K**, **?** pour les raccourcis, `g` puis une lettre pour changer de page.

<details>
<summary><b>Tous les écrans en un coup d'œil</b></summary>

| Écran | Ce qu'il fait |
| --- | --- |
| Accueil | Confier une tâche à un agent, répondre à ses questions, éléments à traiter (sessions arrêtées, tâches et déploiements en échec, fichiers non validés), tâches de fond, projets récents |
| Projets | Liste ou cartes avec le logo, les plateformes et les technos de chaque projet, filtres, recherche, taille |
| Projet | Aperçu (README, activité), Fichiers, Git, Agents (conversation ou terminal, fichiers joints, modifications à relire, tâches de fond), Déploiement, Réglages |
| Nouveau projet | Dossier vide, clone ou import Git, modèle (Node, Python, Android, site statique), `CLAUDE.md` / `AGENTS.md`, application Coolify / Dokploy |
| Agents | Agents ouverts et conversations passées de tous les projets |
| Terminal | Sessions tmux persistantes (serveur, projet, agent) |
| Déploiements | Applications Coolify ou Dokploy : état, domaines, journaux, historique, actions |
| Serveur | Processeur, mémoire et disque sur 1 h à 30 jours, ressources de l'outil de déploiement, corbeille (30 jours) |
| Paramètres | Agents, Déploiement, Comptes Git, Notifications, Sécurité, Accès mobile |
| Mon compte | Clic sur ton nom, puis Paramètres : pseudo, photo, thème, langue, connexion (mot de passe, 2FA, clés d'accès), appareils |

</details>

## Démarrer

### Installer

Il te faut un **serveur Linux** avec systemd (Ubuntu, Debian, Fedora, Arch, openSUSE…) et un réseau local ou un VPN pour
le joindre. Colle cette ligne dans son terminal :

```bash
curl -fsSL https://raw.githubusercontent.com/MrDDream/BlinkerCode/main/install.sh | bash -s -- --lang fr
```

Choisis « Rapide » : l'installeur dit ce qu'il va faire, demande un seul accord, puis installe ce qui manque, lance
BlinkerCode et affiche une adresse et un mot de passe. **Ouvre cette adresse : la suite se passe dans le navigateur.**

**Dans une machine virtuelle**, choisis le type de processeur `host` à la création (Proxmox : CPU › Type). Celui que Proxmox propose
par défaut cache des instructions dont Antigravity a besoin ; Claude Code et Codex s'en passent.

1. Choisis ton mot de passe.
2. Installe ton IA (Claude Code, Codex, Antigravity) et connecte-la à ton compte, sans terminal.
3. Si tu veux mettre des projets en ligne, installe Coolify ou Dokploy : le compte et la liaison se font tout seuls.
4. Relie ton téléphone, si tu as un nom de domaine.

L'installeur est en anglais par défaut : `--lang fr` le met en français, comme le choix « Français » de son premier menu.

Tout peut être passé, et se retrouve ensuite dans les Paramètres. Relance la même ligne plus tard pour **mettre à jour**.

- **Serveur neuf, connecté en root** : l'installeur propose de créer un utilisateur normal et continue avec lui.
- **Serveur sur Internet (VPS)** : il n'ouvre jamais BlinkerCode à tout le monde. Tu choisis entre ton VPN, un tunnel SSH
  (la commande est donnée) ou ton adresse actuelle seulement.
- **IP fixe** : réserve l'adresse du serveur dans ta box, ou utilise son adresse VPN.

Tu préfères lire le script avant :

```bash
git clone https://github.com/MrDDream/BlinkerCode.git ~/blinkercode
~/blinkercode/install.sh --lang fr
```

<details>
<summary><b>Ce que permet l'autorisation d'administrateur, et comment la retirer</b></summary>

Coolify, Dokploy et les bacs à sable de Codex et d'Antigravity demandent les droits d'administrateur. L'installeur (ou le bouton
« Autoriser » des Paramètres) copie pour cela un petit programme, `deploy/blinkercode-admin`, dans
`/usr/local/lib/blinkercode/`, et une règle sudo qui ne permet de lancer que lui, avec une liste fixe d'actions :

| Action | Ce qu'elle fait |
| --- | --- |
| `status` | Dire ce qui est installé, la mémoire et le disque |
| `codex-sandbox` | Installer `bubblewrap` et, sur Ubuntu, charger le profil AppArmor fourni par Ubuntu pour lui seul |
| `antigravity-sandbox` | Sur Ubuntu, charger un profil AppArmor qui permet au seul `~/.local/bin/agy` d'isoler ses commandes |
| `coolify`, `dokploy` | Lancer le script officiel, après vérification des ports, de la mémoire et du disque |
| `coolify-account`, `coolify-link` | Créer ton compte et une clé d'accès, une seule fois, pour un Coolify installé d'ici |
| `remove` | Retirer le programme et la règle |

- Le navigateur ne peut lui donner ni commande, ni adresse, ni chemin.
- **Toute personne connectée à BlinkerCode peut lancer ces installations.** Les téléphones reliés, non.
- Coolify et Dokploy ouvrent leur page de connexion à tout le réseau du serveur, sans tenir compte du pare-feu `ufw` : sur un
  VPS, donne-leur vite un nom de domaine en HTTPS.
- Ton utilisateur n'est pas ajouté au groupe `docker`, ce qui lui donnerait un accès complet au serveur.
- Pour la retirer : Paramètres › Agents › « Retirer l'autorisation », ou `~/blinkercode/install.sh --remove-admin`.
- Pour t'en passer : `--no-admin` à l'installation.

</details>

<details>
<summary><b>Tout installer à la main</b></summary>

```bash
sudo apt install python3 tmux git          # Python 3.10 ou plus

# Claude Code
curl -fsSL https://claude.ai/install.sh | bash
claude auth login

# OpenAI Codex
curl -fsSL https://chatgpt.com/codex/install.sh | sh    # ou : npm install -g @openai/codex
codex login --device-auth
sudo apt install bubblewrap                              # nécessaire au bac à sable de Codex

# Google Antigravity
curl -fsSL https://antigravity.google/cli/install.sh | bash
agy login --no-browser   # ouvre le lien sur ton ordinateur, puis colle le code
```

Puis `~/blinkercode/install.sh`, choix « Personnalisé » : dossier, port, réseaux, mot de passe, systemd ou Docker.

</details>

<details>
<summary><b>Options de l'installeur</b></summary>

| Option | Effet |
| --- | --- |
| `--yes` | Accepter les valeurs par défaut (ne lance jamais sudo) |
| `--lang en\|fr` | Langue de l'installeur et langue initiale de BlinkerCode (anglais par défaut) |
| `--mode systemd\|docker` | Mode d'installation |
| `--dir CHEMIN` | Où cloner BlinkerCode |
| `--projects CHEMIN` | Dossier des projets |
| `--headless` | Sans interface web : tout se règle depuis l'application de bureau (systemd) |
| `--port N` | Port de BlinkerCode, pour l'interface web et les applications |
| `--networks CIDR` | Réseaux autorisés à se connecter |
| `--quick` | Installation rapide, sans le premier menu |
| `--admin`, `--no-admin` | Donner ou non l'autorisation d'administrateur (seul effet sur une installation existante) |
| `--remove-admin` | Retirer cette autorisation |
| `--dry-run` | Montrer chaque action sans rien modifier |
| `--help` | Afficher l'aide |

Avec la commande en une ligne : `curl … | bash -s -- --dry-run`.

</details>

### Avec Docker Compose

L'image `ghcr.io/mrddream/blinkercode` (amd64 et arm64) tourne avec **ton** utilisateur, ton dossier personnel
monté au même chemin, et pilote un **serveur tmux de l'hôte** : les sessions d'agents et les terminaux
tournent vraiment sur le serveur et survivent aux redémarrages du conteneur.

**1. Préparer l'hôte** (service tmux sur l'hôte, affiche les valeurs de ton utilisateur) :

```bash
git clone https://github.com/MrDDream/BlinkerCode.git ~/blinkercode
cd ~/blinkercode
./deploy/prepare-host.sh
sudo loginctl enable-linger $USER
```

**2. Créer `deploy/.env`** avec tes valeurs (`id` affiche ton UID et ton GID) :

```dotenv
# Obligatoire : ton dossier personnel et ton utilisateur sur l'hôte
BLINKERCODE_HOME=/home/alice
HOST_USER=alice
HOST_UID=1000
HOST_GID=1000

# Facultatif : version de l'image ("latest" ou une version comme 0.5.0), langue (en ou fr), port
BLINKERCODE_VERSION=latest
BLINKERCODE_LANG=fr
BLINKERCODE_PORT=8787

# Facultatif : réseaux autorisés (ton réseau local et ton VPN), dossier des projets, nom du serveur, API Coolify
BLINKERCODE_ALLOWED_NETWORKS=192.168.0.0/16,100.64.0.0/10
#BLINKERCODE_PROJECTS_ROOT=/home/alice/projets
#BLINKERCODE_HOSTNAME=mon-serveur
#COOLIFY_URL=http://host.docker.internal:8000
```

**3. Démarrer** avec le fichier fourni [`deploy/docker-compose.yml`](deploy/docker-compose.yml) :

```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d
```

<details>
<summary><b>Le fichier <code>docker-compose.yml</code></b></summary>

```yaml
services:
  blinkercode:
    image: ghcr.io/mrddream/blinkercode:${BLINKERCODE_VERSION:-latest}
    restart: unless-stopped
    ports:
      - "0.0.0.0:${BLINKERCODE_PORT:-8787}:8787"        # IPv4 seulement
    extra_hosts:
      - "host.docker.internal:host-gateway"
    environment:
      BLINKERCODE_HOST: 0.0.0.0
      BLINKERCODE_PORT: 8787
      BLINKERCODE_LANGUAGE: ${BLINKERCODE_LANG:-en}
      BLINKERCODE_ALLOWED_NETWORKS: ${BLINKERCODE_ALLOWED_NETWORKS:-192.168.0.0/16,100.64.0.0/10}
      BLINKERCODE_TMUX_SOCKET: ${BLINKERCODE_HOME:?BLINKERCODE_HOME must be set}/.config/blinkercode/tmux.sock
      BLINKERCODE_HOSTNAME: ${BLINKERCODE_HOSTNAME:-}
      PROJECTS_ROOT: ${BLINKERCODE_PROJECTS_ROOT:-}
      BLINKERCODE_UPDATE_CHECK: ${BLINKERCODE_UPDATE_CHECK:-1}
      COOLIFY_URL: ${COOLIFY_URL:-http://host.docker.internal:8000}
      HOST_USER: ${HOST_USER:?HOST_USER must be set}
      HOST_UID: ${HOST_UID:-1000}
      HOST_GID: ${HOST_GID:-1000}
      HOST_HOME: ${BLINKERCODE_HOME}
    volumes:
      - ${BLINKERCODE_HOME}:${BLINKERCODE_HOME}
    healthcheck:
      test: ["CMD-SHELL", "python3 -c \"import socket; socket.create_connection(('127.0.0.1', 8787), 5)\""]
      interval: 60s
      timeout: 10s
      retries: 3
      start_period: 300s
    mem_limit: 2g
    pids_limit: 1024
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    cap_add: [CHOWN, DAC_OVERRIDE, FOWNER, FSETID, SETUID, SETGID, KILL]
```

Le fichier commenté du dépôt contient aussi une variante de développement qui exécute le code cloné au lieu
de l'image.

</details>

> [!NOTE]
> Les agents doivent être installés **dans ton dossier personnel** (par exemple `~/.local/bin`, là où les
> installeurs officiels mettent `claude`, `codex` et `agy`) : une installation npm globale sous `/usr` n'est pas
> visible depuis le conteneur.

`./install.sh --mode docker` fait tout cela à ta place.

### Service systemd à la main

```bash
git clone https://github.com/MrDDream/BlinkerCode.git ~/blinkercode
cd ~/blinkercode
mkdir -p ~/.config/blinkercode ~/.config/systemd/user
cp deploy/blinkercode.env.example ~/.config/blinkercode/blinkercode.env && chmod 600 ~/.config/blinkercode/blinkercode.env
cp deploy/blinkercode.service ~/.config/systemd/user/     # adapte le chemin si ce n'est pas ~/blinkercode
systemctl --user daemon-reload && systemctl --user enable --now blinkercode
sudo loginctl enable-linger $USER                        # pour qu'il tourne sans session ouverte
```

`~/.config/blinkercode/blinkercode.env` :

```dotenv
BLINKERCODE_HOST=0.0.0.0
BLINKERCODE_PORT=8787
BLINKERCODE_LANGUAGE=fr
BLINKERCODE_ALLOWED_NETWORKS=192.168.0.0/16,100.64.0.0/10
#PROJECTS_ROOT=/home/alice/projets
#BLINKERCODE_PASSWORD=
```

Commandes utiles :

```bash
systemctl --user status blinkercode
journalctl --user -u blinkercode -f
systemctl --user restart blinkercode
```

### Avec Coolify ou Dokploy

1. Sur l'hôte, fais l'étape 1 de [Docker Compose](#avec-docker-compose) (clone, `prepare-host.sh`, linger).
2. Crée une ressource **Docker Compose** (Coolify : *+ New › Docker Compose Empty* ; Dokploy : *Compose*) et
   colle [`deploy/docker-compose.yml`](deploy/docker-compose.yml).
3. Ajoute les variables du `.env` ci-dessus dans les variables d'environnement de la ressource, puis
   déploie. Pas besoin de domaine : l'accès se fait par le port 8787.

### Sans interface web

`install.sh --headless` (ou **Sans page web** dans le menu) installe BlinkerCode sans ouvrir aucune page : tout se règle depuis
l'application Windows. À la fin, l'installeur demande un mot de passe, puis affiche un lien. Colle-le dans l'application et vérifie
que les deux côtés montrent le même code. Le premier PC reçoit tous les droits : rien d'autre ne permettrait de régler le serveur.

- L'application passe par le port de BlinkerCode (8787) : aucun autre port à ouvrir. La connexion est chiffrée, avec un certificat
  créé par ton serveur et reconnu grâce au lien. Il ne répond qu'à ton réseau local et à ton VPN, jamais à une adresse publique.
  Sur un serveur loué sans VPN, il n'écoute que le serveur lui-même : l'application ouvre alors un tunnel SSH, avec ta clé ou ton
  mot de passe SSH, après t'avoir fait vérifier l'empreinte du serveur.
- La commande `blinkercode`, sur le serveur, marche sans ton PC : `pair`, `devices`, `password`, `2fa off`, `web on|off`,
  `desk on|off`, `status`. C'est aussi la sortie de secours si tu perds le PC.
- Une installation avec interface web peut faire les deux, sur le même port : **Mon compte › Appareils › Ajouter ›
  Un PC**. Un PC déjà relié reçoit ces droits par son icône de bouclier, sans nouveau lien.

### Première connexion

Ouvre `http://<IP-du-serveur>:8787` depuis un appareil du réseau local ou du VPN. Le mot de passe initial est
affiché par l'installeur et rangé dans `~/.config/blinkercode/mot-de-passe-initial.txt` (jamais dans les
journaux). Change-le dans **Mon compte › Connexion** (clic sur ton nom, puis Paramètres) : le fichier est alors supprimé.

Toute la configuration et les données sont dans `~/.config/blinkercode/` (droits 700 / 600).

## Mettre à jour

BlinkerCode consulte les [versions publiées](https://github.com/MrDDream/BlinkerCode/releases) au plus une fois
par jour et affiche une pastille quand une nouvelle version sort (`BLINKERCODE_UPDATE_CHECK=0` pour désactiver).

**Depuis le navigateur.** Clique sur la pastille, puis sur **Installer la version…**. BlinkerCode télécharge la version,
redémarre, et la page se recharge. Tes agents et tes terminaux continuent, et si la nouvelle version ne démarre pas, celle
d'avant revient (sauf avec Coolify : remets le numéro d'avant dans `BLINKERCODE_VERSION`, puis redéploie).

| Installation | En un clic |
| --- | --- |
| Installateur, service systemd depuis un clone Git | Oui |
| Docker Compose | Oui, si ton utilisateur peut lancer `docker` sans `sudo` |
| Coolify | Oui, une fois Coolify relié dans **Paramètres › Déploiement** |
| Dokploy, ou code modifié à la main | Non : suis les étapes ci-dessous |

**Depuis un terminal.** La ligne qui sert à installer met aussi à jour, et garde tes réglages :

```bash
# Installeur (garde tes réglages)
~/blinkercode/install.sh --lang fr

# systemd
cd ~/blinkercode && git pull --ff-only && systemctl --user restart blinkercode

# Docker Compose
docker compose -f deploy/docker-compose.yml --env-file deploy/.env pull
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d
```

Avec Coolify ou Dokploy, redéploie la ressource.

### Tu viens de Helmshell

Le projet s'appelait Helmshell jusqu'à la version 0.3. Une installation existante continue de marcher après la mise à
jour : réglages, mots de passe, sessions ouvertes et sauvegardes sont gardés. **La version 0.3 n'annonce pas cette mise à
jour**, car le dépôt a changé de nom : fais-la une fois à la main. Elle continue
d'utiliser `~/.config/helmshell` et ses services `helmshell`, et les anciennes variables `HELMSHELL_…` sont toujours lues.

- **Installateur ou systemd** : lance `install.sh` depuis ton dossier actuel, ou `git pull` puis redémarre `helmshell`.
- **Docker Compose** : lance `install.sh` depuis ton dossier actuel et accepte la mise à jour. Il renomme les variables
  de `deploy/.env` (une copie est gardée) et retire l'ancien conteneur.
- **Coolify ou Dokploy** : ton fichier Compose actuel continue de marcher avec un dossier cloné. Pour passer au nouveau,
  renomme les variables et ajoute `BLINKERCODE_CONFIG=.config/helmshell`.
- **Android** : la nouvelle application a un nouvel identifiant, Android la voit donc comme une autre. Désinstalle
  Helmshell, installe BlinkerCode, puis associe de nouveau le téléphone (**Paramètres › Accès mobile**).

## Désinstaller

Sur le serveur, avec ton utilisateur ou en `root` :

```bash
blinkercode uninstall
```

Tu choisis entre tout et le programme seulement (les réglages restent pour plus tard). La commande liste ce qui part et ce qui
reste, puis demande **deux fois** : un oui, puis le mot `uninstall`. Ajoute `--dry-run` pour voir sans rien changer.

| Supprimé | Gardé |
| --- | --- |
| Le programme et ses services | Tes projets, leurs fichiers et leur historique Git |
| Réglages, mot de passe, appareils reliés, tâches planifiées, statistiques et sauvegardes locales (sauf si tu les gardes) | Claude Code, Codex et Antigravity, leurs comptes et leurs conversations |
| La commande `blinkercode`, l'autorisation d'administrateur, la correction du bac à sable d'Antigravity et l'ouverture du pare-feu | Coolify, Dokploy et les sites en ligne |

Dans tes projets, le dossier `.blinkercode` (fichiers joints) et les points de retour restent aussi. Si tu as modifié le code de
BlinkerCode, son dossier est gardé.

Sans la commande (ancienne version, Docker Compose), ceci fait la même chose :

```bash
curl -fsSL https://raw.githubusercontent.com/MrDDream/BlinkerCode/main/install.sh | bash -s -- --uninstall --lang fr
```

Avec Coolify ou Dokploy, supprime d'abord la ressource là-bas, puis lance cette ligne sur le serveur.

## Agents IA

Claude Code, OpenAI Codex et Google Antigravity sont indépendants : installe celui ou ceux que tu veux.
BlinkerCode les trouve dans le `PATH` ou `~/.local/bin` (sinon `CLAUDE_BIN` / `CODEX_BIN` / `ANTIGRAVITY_BIN`).
Connecte chacun une fois, dans un terminal : `claude` puis `/login`, `codex login --device-auth`, ou
`agy login --no-browser`.

| | Claude Code | Codex | Antigravity |
| --- | :---: | :---: | :---: |
| Terminal par projet et par branche (tmux) | ✅ | ✅ | ✅ |
| Tâches de fond avec notification | ✅ | ✅ | ✅ |
| État en direct : travaille, attend une réponse | ✅ | ✅ | ✅ |
| Utilisation du forfait toujours visible, sans consommer de jetons | ✅ (`/usage`) | ✅ (`account/rateLimits/read`) | ✅ (`agy usage`) |
| Contexte utilisé par chaque session | ✅ | ✅ | ✅ |
| Conversations passées : lire, reprendre | ✅ | ✅ | ✅ |
| Modes de permission | 5 modes, de « demander » à « automatique » | Lecture seule, Automatique, Accès complet | Plan d'abord, Accepter les modifications, Automatique, Accès complet |
| Remote Control (lien et QR code) | ✅ claude.ai, app Claude | — | ✅ antigravity.google.com |

- **Onglet Agents d'un projet** : un terminal sur la session tmux du projet, créée au besoin avec l'agent
  dedans. Quand l'agent se termine, sa conversation reste affichée, avec un bouton pour la reprendre. En SSH :
  `tmux -S ~/.config/blinkercode/tmux.sock attach -t <Projet>` (conteneur) ou `tmux attach -t <Projet>` (systemd).
- **Tâches de fond** : l'agent tourne sans interaction. Si un dépôt a sa propre configuration d'agent
  (`.claude/settings.json`, `.mcp.json`, `.codex/config.toml`, `.agents/hooks.json`, `.agents/mcp_config.json`),
  BlinkerCode te demande d'abord si tu lui fais confiance.
- **Branches en parallèle** (onglet Git) : une copie de travail par branche dans `<projets>/.branches/`, avec
  ses propres sessions.
- **Bac à sable de Codex** : Paramètres › Agents vérifie qu'il démarre. Le bouton « Corriger » installe
  `bubblewrap` ; sans lui, les modes Lecture seule et Automatique refusent toutes les commandes.
- **IA locales** (Paramètres › Agents › IA locale) : donne l'adresse d'un serveur de modèles (Ollama, LM Studio, vLLM ou tout
  autre qui répond sur `/v1/responses`). Ses modèles s'ajoutent à la liste de Codex. Prends-en un qui sait se servir d'outils,
  avec au moins 64 000 jetons de contexte. Une conversation garde son fournisseur : pour passer d'un modèle local à OpenAI,
  ouvres-en une nouvelle.
- **Antigravity** : BlinkerCode lance le binaire officiel `agy` tel quel, dans son interface en terminal ou avec
  `agy --output-format stream-json` pour les tâches de fond, et ne touche jamais à tes jetons Google. Il ajoute
  une ligne d'état aux sessions qu'il ouvre (contexte, quota, état), pour ces sessions seulement. En tâche de
  fond, une action qui demanderait ta validation est refusée sans question : choisis Automatique ou Accès
  complet pour les tâches qui lancent des commandes. Sans trousseau système (serveur sans bureau), `agy` garde
  son jeton dans un fichier de ton dossier personnel. Avec une clé API Gemini au lieu d'un compte Google
  (`GEMINI_API_KEY` et `"modelProvider": "gemini"` dans `~/.gemini/antigravity-cli/settings.json`), tout
  fonctionne sauf les chiffres d'utilisation. Antigravity lit le `AGENTS.md` du projet : le formulaire de
  nouveau projet peut en créer un. Au premier lancement, `agy` demande une palette de couleurs et si tu
  partages tes données d'utilisation avec Google : réponds une fois dans son terminal.
- **Remote Control d'Antigravity** : le bouton Remote Control tape `/remote-control` dans la session (ou
  l'option de lancement démarre `agy --remote-control`) ; BlinkerCode affiche le lien antigravity.google.com et
  son QR code, pour suivre la session sur le web ou depuis ton téléphone avec le même compte Google.
  `/remote-control off` dans le terminal le coupe. La fonction doit être activée sur ton compte Google. Codex
  n'a pas d'équivalent pour le CLI sous Linux : l'accès à distance d'OpenAI passe par l'app de bureau ChatGPT
  (macOS, Windows).
- **« Illegal instruction » à la connexion d'une IA** : il manque au processeur du serveur des instructions dont l'IA a besoin.
  Antigravity 1.6 demande `pclmulqdq` et SSE4.2 (`grep -c pclmulqdq /proc/cpuinfo` ne doit pas répondre 0). Dans une machine
  virtuelle, règle le type de processeur sur `host`, puis éteins-la et rallume-la : un redémarrage depuis l'intérieur garde l'ancien.
- **Mode Automatique d'Antigravity** : il a besoin des espaces de noms utilisateur. Sur Ubuntu 23.10+, AppArmor
  les interdit par défaut (`kernel.apparmor_restrict_unprivileged_userns = 1`) : `agy` repasse alors en mode
  « demander », et les commandes des tâches de fond sont refusées. Le bouton « Corriger » de
  Paramètres › Agents (ou l'installation elle-même, une fois l'autorisation d'administration donnée) charge un profil AppArmor
  pour `agy` seulement ; la protection du reste du système ne change pas. Ce fichier appartient à ton compte : un programme qui
  tourne déjà avec tes droits pourrait prendre sa place et obtenir le même droit.

## App Android

[`android/`](android) contient une app native (Kotlin, Jetpack Compose, Android 8+) faite pour discuter avec tes agents :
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
- **Partagé avec le web** : conversations épinglées et messages enregistrés.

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

1. Télécharge `BlinkerCode-Android-v<version>.apk` depuis la [dernière version](https://github.com/MrDDream/BlinkerCode/releases/latest)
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

**Compilation** (seulement pour modifier l'app : l'APK prêt à installer est dans la [dernière version](https://github.com/MrDDream/BlinkerCode/releases/latest))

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

## Application Windows

**[Télécharger l'installeur](https://github.com/MrDDream/BlinkerCode/releases/latest)** (`BlinkerCode-Windows-v<version>.exe`)

Une application pour Windows 11 (pas encore essayée sous Windows 10), reliée à ton serveur : les mêmes pages que l'interface web, plus une icône près de
l'horloge, des notifications auxquelles tu peux répondre, et une petite fenêtre qui s'ouvre partout avec `Ctrl+Alt+B`. Rien ne
tourne sur le PC à part elle. Elle s'installe sans droits administrateur ; comme elle n'est pas signée, Windows demande de
confirmer (**Informations complémentaires › Exécuter quand même**).

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/assets/windows-chat-dark.webp">
    <img src="https://mrddream.github.io/BlinkerCode/assets/windows-chat-light.webp" alt="BlinkerCode pour Windows : une conversation, avec le panneau Git ouvert à côté" width="100%">
  </picture>
</p>

**Relier le PC.** Dans BlinkerCode : **Mon compte › Appareils › Ajouter**, copie le lien, colle-le dans l'application, puis
vérifie que les deux côtés montrent le même code. Sans interface web, `blinkercode pair` donne ce lien sur le serveur (en `root` aussi).

**Ce que le PC peut faire.** Au départ, la même chose qu'un téléphone. Avec un lien **Un PC**, ou plus tard par l'icône de
bouclier de l'appareil, tu lui donnes un par un les droits d'administration : modifier les fichiers, déployer, terminal,
réglages du serveur. Ils ne marchent que par ton réseau local, ton VPN ou un tunnel SSH, jamais par la passerelle, et les
actions sensibles redemandent le mot de passe de BlinkerCode.

**Serveur loué, sans VPN.** L'application ouvre elle-même un tunnel avec le programme `ssh` de Windows, avec ta clé ou ton mot
de passe SSH, après t'avoir montré l'empreinte du serveur. Rien de plus à ouvrir que le port SSH.

**Sur le PC.** Les clés restent dans Windows et ne sont jamais montrées à l'interface. **Paramètres** permet de demander Windows
Hello à l'ouverture, de changer le raccourci, le démarrage avec Windows et les notifications. **Se déconnecter** retire aussi le
PC du serveur.

**Mises à jour.** Depuis la 0.5.1, une fois ton serveur à jour, l'application propose la version qui va avec : clique sur
**Installer la version …** dans la barre latérale ou dans **Paramètres**. Elle se ferme, s'installe et se rouvre, et ton PC reste
associé. Le fichier passe par ton serveur, mais l'application n'accepte que les installeurs signés avec la clé du projet. Depuis la
0.5.0, installe une fois la 0.5.1 à la main, par-dessus l'ancienne.

## Travailler avec plusieurs IA

- **Comparer plusieurs IA** : la même demande à Claude, Codex et Antigravity, chacun dans sa copie du projet ; tu gardes la version
  que tu préfères. Ton travail en cours est validé d'abord, ou mis de côté puis remis, comme tu veux.
  Tu peux joindre des fichiers, choisir le mode de chaque IA et lire deux versions côte à côte.
- **Continuer avec une autre IA** : quand un quota est presque épuisé, BlinkerCode prépare un résumé de la conversation, que tu relis
  avant de l'envoyer à l'autre IA. La première n'est pas sollicitée.
- **Revenir en arrière** : les fichiers redeviennent ce qu'ils étaient avant un message, et ce retour s'annule.
- **Analyse d'un déploiement en échec** (désactivée par défaut, projet par projet) : une IA lit la fin du journal et le projet, puis
  propose une correction, sans rien modifier. Les secrets reconnus dans le journal sont masqués avant l'envoi, mais ce tri ne peut pas
  tout reconnaître. Cinq analyses par jour au plus. Avec Coolify, le jeton doit pouvoir lire les données sensibles, sinon l'IA
  travaille sans le journal. Ensuite, « Appliquer la correction » demande à la même IA de corriger une copie du projet : tu relis les
  changements, puis tu les gardes ou les abandonnes. Rien n'est envoyé ni déployé.
- **Aperçu du site** : le serveur de développement d'un projet affiché dans BlinkerCode, sans ouvrir de port. La page est isolée :
  elle n'a accès ni à ta session ni à BlinkerCode. Certains sites qui dépendent de leur propre adresse peuvent mal s'afficher.
- **Historique d'utilisation** : jetons de Claude et Codex par jour ou par semaine, projet et modèle, aussi dans l'application Android.
- **À ta main** : conversations épinglées, messages enregistrés, recherche dans les messages (Ctrl K), accueil sur mesure.

### Déléguer à une autre IA

Depuis l'app, tu peux confier une sous-tâche à un autre agent, dans le dossier du projet ou dans une copie isolée, puis
envoyer le résultat dans la conversation. Claude Code et Codex peuvent aussi le demander eux-mêmes, par un petit outil MCP
local : **rien ne démarre tant que tu n'as pas validé** la consigne complète et ses permissions, dans l'interface web ou
l'app. Il faut donner l'outil une fois à Antigravity, dans **Paramètres › Agents**, où la fonction se désactive aussi.

## Configuration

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
[`deploy/.env.example`](deploy/.env.example)).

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

## Développement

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
python3 tests/legacy.py                  # installation faite sous l’ancien nom (Helmshell)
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
desktop/       application Windows (Rust, Tauri), dont l'interface est assemblée depuis static/ : voir desktop/README.md
static/        interface (JS sans framework ni compilation), vendor/, icônes, traductions
deploy/        docker-compose.yml, .env.example, script du conteneur, services systemd
site/          site web (GitHub Pages) : page d'accueil, démo en ligne
tests/         test de fumée, mises à jour, traductions, contrôle JavaScript
tools/         bibliothèques, icônes, logos, construction du site et captures
Dockerfile     image publiée sur ghcr.io/mrddream/blinkercode
```

```bash
python3 tools/vendor.py                 # bibliothèques du navigateur → static/vendor (sommes vérifiées)
python3 tools/fetch_icons.py            # icônes → static/icons.js
python3 tools/make_icons.py             # logo et icônes de l'app
python3 tools/fetch_platform_logos.py   # logos des plateformes
python3 tools/build_site.py --serve 8799   # site et démo sur http://127.0.0.1:8799/BlinkerCode/
```

Publier une version : mets le même numéro dans [`VERSION`](VERSION), `android/app/build.gradle.kts` et `desktop/Cargo.toml`, crée le tag `vX.Y.Z` et pousse-le ; le
[workflow Docker](.github/workflows/docker.yml) publie l'image. L'APK et l'installeur Windows sont
joints à la main à la version publiée, après `./gradlew :app:assembleRelease` avec ta propre clé dans
`android/keystore.properties`, et `desktop/tools/installeur.sh`. À côté de l'installeur, joins son fichier `.sig`, créé par
`desktop/tools/signer.py` : sans lui, l'application Windows ne propose aucune mise à jour.

</details>

## Licence et crédits

BlinkerCode est gratuit et son code source est public, sous [licence Apache 2.0 avec la Commons Clause](LICENSE) :

- **Permis** : l'utiliser pour toi ou au travail, le modifier, le partager gratuitement, avec sa licence.
- **Interdit** : le vendre, ou vendre un service basé dessus, comme un hébergement ou un support payants.

Ce résumé ne remplace pas la licence. Les versions jusqu'à la 0.4.0 ont été publiées sous licence MIT. Les bibliothèques, icônes et polices incluses gardent leur
propre licence : voir [THIRD_PARTY.md](THIRD_PARTY.md).

BlinkerCode est un projet indépendant, **sans lien avec Anthropic, OpenAI ni Google**. Claude et Claude Code sont
des marques d'Anthropic ; OpenAI et Codex sont des marques d'OpenAI ; Google et Antigravity sont des marques
de Google LLC.
