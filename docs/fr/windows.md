[BlinkerCode](../../README.fr.md) · [English](../windows.md) · **Français**

# Application Windows

**[Télécharger l'installeur](https://mrddream.github.io/BlinkerCode/download/windows/)** (`BlinkerCode-Windows-v<version>.exe`)

Une application pour Windows 11 (pas encore essayée sous Windows 10), reliée à ton serveur : les mêmes pages que l'interface web, plus une icône près de
l'horloge, des notifications auxquelles tu peux répondre, et une petite fenêtre qui s'ouvre partout avec `Ctrl+Alt+B`. Rien ne
tourne sur le PC à part elle. Elle s'installe sans droits administrateur ; comme elle n'est pas signée, Windows demande de
confirmer (**Informations complémentaires › Exécuter quand même**).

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
