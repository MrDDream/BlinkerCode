// Application installable (PWA).
import { t } from '../i18n.js';
import { toast } from './core.js';

/* -------------------------------------------------------------- application (PWA) */
// Le navigateur n'accepte un service worker (et donc l'installation) qu'en HTTPS ou sur localhost.
export let installPrompt = null;
if ('serviceWorker' in navigator && window.isSecureContext) {
  navigator.serviceWorker.register('/sw.js').catch(() => { /* navigation sans cache, rien de grave */ });
}
window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); installPrompt = e; });
window.addEventListener('appinstalled', () => { installPrompt = null; toast(t('BlinkerCode est installé')); });
export async function installApp() {
  if (!installPrompt) return;
  installPrompt.prompt();
  try { await installPrompt.userChoice; } catch (_) { /* fermé */ }
  installPrompt = null;
}
