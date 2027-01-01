[BlinkerCode](../../README.fr.md) · [English](../linux.md) · **Français**

# Application Linux

**[Télécharger le .deb](https://mrddream.github.io/BlinkerCode/download/deb/)** pour Ubuntu 22.04 ou plus récent et Debian 12 ou plus récent · **[Télécharger le .rpm](https://mrddream.github.io/BlinkerCode/download/rpm/)** pour Fedora

```bash
sudo apt install ./BlinkerCode-Linux-v*.deb    # Ubuntu, Debian
sudo dnf install ./BlinkerCode-Linux-v*.rpm    # Fedora
```

Pour les PC Intel et AMD 64 bits. La même application que [sous Windows](windows.md) : les pages de l'interface web, des
notifications auxquelles tu peux répondre, une petite fenêtre pour demander quelque chose, et un tunnel SSH vers un serveur loué.
L'association, les droits et le tunnel sont expliqués dans ce guide.

Elle a été essayée avec GNOME et Xfce sur des bureaux virtuels. KDE et un vrai PC n'ont pas encore été essayés : dis-nous ce que tu
constates dans les [tickets](https://github.com/MrDDream/BlinkerCode/issues).

**Icône près de l'horloge.** Fermer la fenêtre y laisse l'application, qui continue de te prévenir. GNOME ne montre ces icônes
qu'avec l'extension AppIndicator, fournie avec Ubuntu. Sans elle, fermer la fenêtre arrête l'application.

**Raccourci.** `Ctrl+Alt+B` ouvre la petite fenêtre depuis n'importe quel programme. Sous Wayland, active-le dans **Paramètres** :
ton bureau te demande ton accord une fois. Si ton bureau ne donne pas de raccourci aux applications, crée-le dans ses réglages du
clavier, avec la commande `BlinkerCode --quick`. La première capture d'écran demande aussi ton accord.

**Verrou.** Dans **Paramètres**, tu peux demander le mot de passe de ta session à l'ouverture, et après 5 minutes sans fenêtre à l'écran.

**Clés.** La clé de ce PC est chiffrée avec une autre, gardée dans ton trousseau (GNOME, KDE ou autre). Sans trousseau, elle reste
dans un fichier que seul ton compte peut lire, et **Paramètres** le dit.

**Mises à jour.** Une fois ton serveur à jour, l'application propose la version qui va avec : clique sur **Installer la version …**
dans la barre latérale ou dans **Paramètres**, puis tape un mot de passe d'administrateur. L'application se rouvre et reste
associée. Le fichier passe par ton serveur, mais seuls les paquets signés avec la clé du projet s'installent.

**Désinstaller.** Passe d'abord par **Paramètres › Se déconnecter**, pour retirer le PC du serveur, puis
`sudo apt remove blinkercode-desktop` ou `sudo dnf remove blinkercode-desktop`.
