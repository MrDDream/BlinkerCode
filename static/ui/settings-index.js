// Réglages retrouvés par la recherche : leur titre tel qu'il est écrit dans la page, puis des mots de plus. Choisi, le réglage est montré et mis en évidence.
import { t } from '../i18n.js';
import { STABS } from './settings.js';
import { $, $$ } from './core.js';

const PARTS = () => ({
  claude: [[t('Dossier racine des projets')], [t('Agent par défaut')], [t('Vérifier les mises à jour'), 'version'], [t('Délégation entre agents')], ['Claude Code', 'Anthropic'], ['Codex', 'OpenAI ChatGPT'], [t('IA locale'), 'Ollama LM Studio vLLM Qwen'], ['Antigravity', 'Google Gemini']],
  deploy: [['Coolify'], ['Dokploy'], [t('Domaine de base des sous-domaines')]],
  git: [[t('Lier un compte'), 'GitHub GitLab Gitea Forgejo Codeberg'], [t('Jeton d’accès personnel'), 'token']],
  notif: [[t('Service'), 'ntfy Gotify Discord webhook'], [t('Prévenir quand l’IA a fini')], [t('Prévenir pour les quotas')], [t('Prévenir en cas de problème du serveur')], [t('Résumé du jour')]],
  securite: [[t('Accès réseau'), 'VPN IP NetBird Tailscale WireGuard'], [t('Connexion OIDC'), 'OpenID SSO']],
  mobile: [[t('Adresse de la passerelle'), 'Android']],
  sauvegarde: [[t('Télécharger une sauvegarde')], [t('Restaurer une sauvegarde')], [t('Sauvegarde automatique')]],
});

/** Va à la page, choisit la rubrique, puis montre le réglage dès qu'il est affiché. */
export function reveal(hash, label, tab) {
  location.hash = hash;
  const end = Date.now() + 5000;
  const look = () => {
    if (location.hash !== hash || Date.now() > end) return;
    const b = tab && $(`#settings .stabs [data-t="${tab}"]`);
    if (tab && !b) { setTimeout(look, 80); return; }
    if (b && b.getAttribute('aria-selected') !== 'true') b.click();
    const el = label && $$('#main :is(h2, h3, b, label, .field > span, .btn)').find((x) => x.textContent.trim().startsWith(label) && x.getClientRects().length && !x.closest('.stabs, nav'));
    if (!el) { if (label) setTimeout(look, 80); return; }
    const fold = el.closest('summary')?.parentElement;
    if (fold) fold.open = true;
    const box = el.closest('.agcard, .field, .check, .desk-line') || el;
    box.scrollIntoView({ block: 'center' });
    box.classList.add('found');
    setTimeout(() => box.classList.remove('found'), 2400);
  };
  setTimeout(look, 60);
}
export const finder = (hash, hint, icon) => ([label, more = '', target = label]) => ({ label, hint, more, icon, group: 'set', run: () => reveal(hash, target) });

const profile = () => [[t('Pseudo'), t('Profil')], [t('Thème'), `${t('Clair')} ${t('Sombre')}`], [t('Présentation'), t('Personnaliser la barre latérale')], [t('Langue'), 'Français English']].map(finder('#/compte/profil', t('Mon compte'), 'edit'));
const account = () => [
  ...[[t('Mot de passe')], [t('Double authentification'), '2FA TOTP'], [t('Clés d’accès'), 'passkey'], [t('Sessions ouvertes'), t('Déconnecter tous les appareils')]].map(finder('#/compte/securite', t('Connexion'), 'shield')),
  ...[[t('Appareils'), `${t('Un PC')} ${t('Un téléphone')}`]].map(finder('#/compte/appareils', t('Mon compte'), 'phone')),
];
const server = () => STABS().flatMap(([tab, name, icon]) => [
  { label: name, hint: t('Paramètres'), more: '', icon, group: 'set', run: () => reveal('#/parametres', '', tab) },
  ...PARTS()[tab].map(([label, more = '']) => ({ label, hint: name, more, icon, group: 'set', run: () => reveal('#/parametres', label, tab) })),
]);
export const settingItems = () => [...profile(), ...account(), ...server()];
