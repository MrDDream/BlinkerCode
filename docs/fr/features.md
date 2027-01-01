[BlinkerCode](../../README.fr.md) · [English](../features.md) · **Français**

# Fonctions

## Claude Code, Codex et Antigravity, côte à côte

- Un terminal par projet et par agent, dans **tmux** : ferme le navigateur, l'agent continue.
- **Ouvrir Claude**, **Ouvrir Codex**, **Ouvrir Antigravity**, ou **Ouvrir IA** avec un choix quand plusieurs sont installés.
- **Tâches de fond** : confie un travail, lis le résultat plus tard, sois prévenu à la fin.
- **Skills** : écris-en un une fois, rattache-le à tes projets ; chaque agent l'y trouve, ou seulement ceux que tu choisis.
  Importe-les d'un dépôt Git, ou colle les lignes `claude plugin install`, `codex plugin add` ou `npx skills add` de l'auteur.
- **Pareil partout** : conversations épinglées et archivées, messages enregistrés et skills te suivent dans le navigateur, sur
  Windows, Linux et Android. Archiver range une conversation sans la supprimer : la recherche la trouve toujours.
- **Tape `/`** dans un message pour choisir un skill ou une commande que l'agent comprend : navigateur, Windows, Linux et Android.
- **IA locales** : Qwen, Devstral, gpt-oss… servis par Ollama, LM Studio ou vLLM, que Codex fait travailler sans compte OpenAI.
- **Tâches planifiées** : une consigne ou une commande, une fois ou à répétition, sur un projet ou pour tout le serveur.
- **État en direct** (travaille, attend ta validation), **utilisation** de chaque forfait dans la barre
  latérale, **contexte** utilisé par chaque session, **conversations** passées à relire ou reprendre.
- **Branches en parallèle** : un `git worktree` et une session d'agent par branche.

## Tes projets dans le navigateur

- Chaque sous-dossier du dossier des projets est un projet, avec son logo, ses plateformes et ses technos.
- **Fichiers** : éditeur CodeMirror, recherche, aperçu Markdown, images et PDF.
- **Git** : commit partiel, branches, historique, diff, push / pull, import depuis GitHub, GitLab, Codeberg,
  Forgejo ou Gitea.
- **Terminaux** : sessions tmux persistantes pour le serveur, chaque projet et chaque agent.

## Déploiements

- Applications **Coolify** ou **Dokploy** : état, domaines, journaux, variables, déployer / redémarrer / arrêter.
- Un nouveau projet peut être relié tout de suite à une application.

## Pensé pour ton téléphone

- App installable (PWA), avec une mise en page prévue pour les petits écrans.
- [App Android](android.md) native, faite pour les conversations avec tes agents.
- Notifications **ntfy**, **Gotify** ou **Discord**, avec des boutons **Oui / Non** qui répondent à la
  question d'un agent.

## Sur ton PC

- Application [Windows](windows.md) et [Linux](linux.md) avec les mêmes pages que le navigateur, une icône près de l'horloge, des
  notifications auxquelles tu peux répondre, et une petite fenêtre qui s'ouvre partout avec `Ctrl+Alt+B`.
  Une conversation peut passer dans sa propre fenêtre, sur un autre écran.
- Un serveur peut se passer **d'interface web** : tout se règle alors depuis cette application.

## Fait pour un réseau privé

- Accès limité à ton réseau local, ton VPN, ou un domaine derrière un proxy de confiance.
- Mot de passe avec double authentification (TOTP) en option, clés d'accès, ou OIDC (Authentik, Keycloak, Pocket ID…). CSP stricte.

## Léger, et à ton goût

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
