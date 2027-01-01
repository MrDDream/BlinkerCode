// Réglages de cette application, pour la recherche. Ceux du serveur s'y ajoutent quand ce PC a le droit d'y toucher.
import { t } from '../i18n.js';
import { LINUX } from './desk.js';
import { finder } from './settings-index.js';

export const appItems = () => [
  ...[[t('Profil'), t('Pseudo')], [t('Thème'), `${t('Clair')} ${t('Sombre')} ${t('Noir')}`], [t('Langue'), 'Français English'], [t('Présentation'), t('Personnaliser la barre latérale')], [t('Serveur'), 'SSH VPN'], [t('Copier le diagnostic')]].map(finder('#/parametres', t('Cette application'), 'monitor')),
  ...[[t('Rester près de l’horloge')], [LINUX ? t('Démarrer avec la session') : t('Démarrer avec Windows')], [t('Notifications')], [t('Raccourci clavier')], [LINUX ? t('Verrouiller BlinkerCode') : 'Windows Hello', t('Verrouillage')]].map(finder('#/parametres', t('Sur ce PC'), 'monitor')),
];
