// Statuts : libellés et couleurs.
import { t } from '../i18n.js';
import { agentModes } from './agents.js';

/* ---------------------------------------------------------- statuts communs */
export function sessionStatus(c) {
  if (!c || !c.running) return { label: t('Arrêtée'), cls: '', dot: '' };
  switch (c.phase) {
    case 'ready': return { label: t('Lien prêt · à ouvrir depuis claude.ai'), short: t('Lien prêt'), cls: 'ok', dot: 'ok' };
    case 'running': return { label: t('Active · visible dans claude.ai/code'), short: t('Active'), cls: 'ok', dot: 'ok' };
    case 'question': return { label: t('Confirmation demandée'), short: t('Question'), cls: 'warn', dot: 'warn' };
    case 'exited': return { label: t('Claude s’est arrêté (code {code})', { code: c.exit_code }), short: t('Arrêtée'), cls: 'err', dot: 'err' };
    default: return { label: t('Démarrage…'), short: t('Démarrage'), cls: 'warn', dot: 'warn' };
  }
}
export const MODES = [
  { id: 'default', label: t('Demander à chaque action'), hint: t('Tu valides chaque modification et commande') },
  { id: 'acceptEdits', label: t('Accepter les modifications'), hint: t('Fichiers modifiés librement, commandes validées') },
  { id: 'plan', label: t('Plan d’abord'), hint: t('Claude propose un plan avant de toucher au code') },
  { id: 'auto', label: t('Automatique'), hint: t('Claude avance seul, avec des garde-fous de sécurité') },
  { id: 'dontAsk', label: t('Ne rien demander'), hint: t('Refuse ce qui n’est pas déjà autorisé, sans poser de question') },
];
// Icône d'un mode de permission, la même pour toutes les IA (et dans l'app Android)
const MODE_ICONS = { default: 'modeAsk', acceptEdits: 'modeEdit', 'accept-edits': 'modeEdit', plan: 'modePlan', auto: 'modeAuto', dontAsk: 'modeDeny', 'read-only': 'modeRead', 'full-access': 'modeFull' };
export const modeIcon = (m) => (Object.hasOwn(MODE_ICONS, m) ? MODE_ICONS[m] : 'shield');
export const modeLabel = (m, a = 'claude') => (agentModes(a).find((x) => x.id === m) || MODES.find((x) => x.id === m) || {}).label || m || '';
