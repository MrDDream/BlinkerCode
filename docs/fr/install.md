[BlinkerCode](../../README.fr.md) · [English](../install.md) · **Français**

# Installer, mettre à jour, désinstaller

## Installer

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

## Avec Docker Compose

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

**3. Démarrer** avec le fichier fourni [`deploy/docker-compose.yml`](../../deploy/docker-compose.yml) :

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

## Service systemd à la main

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

## Avec Coolify ou Dokploy

1. Sur l'hôte, fais l'étape 1 de [Docker Compose](#avec-docker-compose) (clone, `prepare-host.sh`, linger).
2. Crée une ressource **Docker Compose** (Coolify : *+ New › Docker Compose Empty* ; Dokploy : *Compose*) et
   colle [`deploy/docker-compose.yml`](../../deploy/docker-compose.yml).
3. Ajoute les variables du `.env` ci-dessus dans les variables d'environnement de la ressource, puis
   déploie. Pas besoin de domaine : l'accès se fait par le port 8787.

## Sans interface web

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

## Première connexion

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
