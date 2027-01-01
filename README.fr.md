<div align="center">

<img src="static/logo.svg" alt="Logo de BlinkerCode" width="112" height="112">

# BlinkerCode

**Tes agents de code, sur ton propre serveur.**

[![Latest release](https://img.shields.io/github/v/release/MrDDream/BlinkerCode?label=release&color=1A1A18)](https://github.com/MrDDream/BlinkerCode/releases/latest)
[![Tests](https://img.shields.io/github/actions/workflow/status/MrDDream/BlinkerCode/tests.yml?branch=main&label=tests)](https://github.com/MrDDream/BlinkerCode/actions/workflows/tests.yml)
[![Docker image](https://img.shields.io/badge/ghcr.io-mrddream%2Fblinkercode-1A1A18?logo=docker&logoColor=white)](https://github.com/MrDDream/BlinkerCode/pkgs/container/blinkercode)
[![License: Apache 2.0 with Commons Clause](https://img.shields.io/badge/license-Apache_2.0_%2B_Commons_Clause-F0562B)](LICENSE)

[Site](https://mrddream.github.io/BlinkerCode/?lang=fr) · [Démo](https://mrddream.github.io/BlinkerCode/demo/?lang=fr) · [Documentation](#documentation) · [English](README.md) · **Français**

</div>

**Claude Code**, **Codex**, **Antigravity** ou un **modèle local** comme Qwen travaillent sur ton serveur Linux. Tu les suis depuis un
navigateur, un PC Windows ou Linux, ou un téléphone Android, avec tes projets, Git, les terminaux et tes déploiements **Coolify** ou **Dokploy** au même endroit.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/mockups/everywhere-dark.webp">
    <img src="https://mrddream.github.io/BlinkerCode/mockups/everywhere-light.webp" alt="BlinkerCode dans un navigateur sur un portable, dans l'application Windows et dans l'application Android" width="100%">
  </picture>
</p>

## Installer

Colle cette ligne sur ton serveur Linux :

```bash
curl -fsSL https://raw.githubusercontent.com/MrDDream/BlinkerCode/main/install.sh | bash
```

1. Choisis **Rapide** et donne ton accord une fois. Une adresse et un mot de passe s'affichent.
2. Ouvre cette adresse : un assistant connecte ton IA, ton outil de déploiement, ton PC et ton téléphone.

BlinkerCode se met à jour en **un clic**, depuis le badge qui annonce chaque nouvelle version.

[Docker Compose, Coolify, Dokploy, systemd, options](docs/fr/install.md) · [Sans page web](docs/fr/install.md#sans-interface-web) · [Désinstaller](docs/fr/install.md#désinstaller)

<a name="accès-réseau"></a>

> [!WARNING]
> **BlinkerCode donne un shell sur ton serveur.** Garde-le sur ton réseau local ou derrière un VPN (Tailscale, NetBird, WireGuard), et
> ne redirige jamais son port sur Internet. Pour un nom de domaine, lis d'abord [Accès réseau](docs/fr/configuration.md#accès-réseau).

## Nouveau dans la 0.5

- **Tape `/`** pour choisir une commande de l'agent ou un de tes skills, sur tous les appareils.
- **Des skills pour les agents de ton choix**, écrits par toi ou importés d'un dépôt Git ou des lignes d'installation d'un plugin.
- **Modèles locaux** (Qwen, Devstral, gpt-oss…) depuis Ollama, LM Studio ou vLLM, lancés par Codex sans compte OpenAI.
- **Application Windows et Linux**, avec des conversations dans leur propre fenêtre et des mises à jour en un clic.
- **Serveurs sans page web**, réglés depuis l'application pour PC.
- **Rien de perdu quand un agent s'arrête** : sa conversation reste, avec un bouton pour la reprendre.

## Ce qu'il fait

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/mockups/web-dark.webp">
    <img src="https://mrddream.github.io/BlinkerCode/mockups/web-light.webp" alt="La liste des projets, et l'onglet Git avec des modifications à relire" width="100%">
  </picture>
</p>

| | Claude Code | Codex | Antigravity |
| --- | :---: | :---: | :---: |
| Contrôle à distance par l'application Android | ✅ | ✅ | ✅ |
| Conversation et terminal, par projet et par branche | ✅ | ✅ | ✅ |
| Commandes et skills avec `/` | ✅ | ✅ | ✅ |
| Tâches de fond et planifiées | ✅ | ✅ | ✅ |
| Quota et contexte utilisés | ✅ | ✅ | ✅ |
| Conversations passées : lire, reprendre | ✅ | ✅ | ✅ |

- **Compare** plusieurs agents sur la même demande, **passe le relais**, **reviens** à tes fichiers d'avant n'importe quel message.
- **Fichiers et Git** dans le navigateur : modifier, relire, valider, plusieurs branches à la fois.
- **Déploiements** : état, journaux et redéploiement, et l'aperçu du site d'un projet.
- **Notifications** auxquelles tu réponds, sur Android, Windows, Linux, ntfy, Gotify ou Discord.
- **Léger** : Python et tmux, sans base de données ni script extérieur. En français ou en anglais.

[Toutes les fonctions](docs/fr/features.md) · [Les agents en détail](docs/fr/agents.md)

<a name="app-android"></a>

## Application Android

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/mockups/android-dark.webp">
    <img src="https://mrddream.github.io/BlinkerCode/mockups/android-light.webp" alt="L'application Android : conversations, une réponse, une commande à approuver et l'utilisation" width="100%">
  </picture>
</p>

Pilote les trois agents depuis ton téléphone : écris, dicte, envoie une photo, lis un plan, approuve une commande depuis la
notification. L'application parle directement à ton serveur, sans service tiers.

**[Télécharger l'APK](https://mrddream.github.io/BlinkerCode/download/android/)** (Android 8 ou plus récent) · [La configurer](docs/fr/android.md)

<a name="application-windows"></a>

## Application Windows et Linux

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://mrddream.github.io/BlinkerCode/mockups/windows-dark.webp">
    <img src="https://mrddream.github.io/BlinkerCode/mockups/windows-light.webp" alt="L'application Windows : une conversation avec le panneau Git, et la liste des commandes" width="100%">
  </picture>
</p>

Les mêmes pages dans leur propre fenêtre, une icône près de l'horloge, et `Ctrl+Alt+B` pour demander quelque chose depuis n'importe
quel programme.

**[Télécharger l'installeur](https://mrddream.github.io/BlinkerCode/download/windows/)** (Windows 11) · [La configurer](docs/fr/windows.md)

**[Télécharger le .deb](https://mrddream.github.io/BlinkerCode/download/deb/)** (Ubuntu 22.04+, Debian 12+) · **[.rpm](https://mrddream.github.io/BlinkerCode/download/rpm/)** (Fedora) · [La configurer](docs/fr/linux.md)

L'installeur n'est pas signé pour Windows, qui te demande de confirmer : **Informations complémentaires › Exécuter quand même**.

## Documentation

| Guide | Ce qu'on y trouve |
| --- | --- |
| [Fonctions](docs/fr/features.md) | Tout ce que fait BlinkerCode, écran par écran |
| [Installer, mettre à jour, désinstaller](docs/fr/install.md) | Toutes les façons d'installer, options, première connexion, mises à jour |
| [Agents IA](docs/fr/agents.md) | Claude Code, Codex, Antigravity, modèles locaux, comparer et déléguer |
| [Application Android](docs/fr/android.md) | Association, accès de l'extérieur, notifications |
| [Application Windows](docs/fr/windows.md) | Association, droits, tunnel SSH, mises à jour |
| [Application Linux](docs/fr/linux.md) | Paquets, icône, raccourci, verrou, mises à jour |
| [Configuration et sécurité](docs/fr/configuration.md) | Accès réseau, connexion, alertes, sauvegardes, variables d'environnement |
| [Développement](docs/fr/development.md) | Tests, organisation du dépôt, publication |

Une faille ? Signale-la en privé dans l'[onglet Security](https://github.com/MrDDream/BlinkerCode/security).

## Licence

Gratuit, avec un code source public, sous [licence Apache 2.0 avec la Commons Clause](LICENSE) : utilise-le chez toi ou au travail,
modifie-le, partage-le gratuitement avec sa licence. Tu ne peux ni le vendre, ni vendre un service basé dessus. Les versions
jusqu'à la 0.4.0 sont sous licence MIT. Les composants fournis gardent [leurs propres licences](THIRD_PARTY.md).

BlinkerCode est un projet indépendant, **sans lien avec Anthropic, OpenAI ou Google**. Claude, Codex et Antigravity sont des marques de
leurs propriétaires.
