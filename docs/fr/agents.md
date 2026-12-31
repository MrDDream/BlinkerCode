[BlinkerCode](../../README.fr.md) · [English](../agents.md) · **Français**

# Agents IA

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
| Contrôle à distance par l'application BlinkerCode (Android, Windows, Linux) | ✅ | ✅ | ✅ |
| Remote Control de l'éditeur (lien et QR code) | ✅ claude.ai, app Claude | — | ✅ antigravity.google.com |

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
