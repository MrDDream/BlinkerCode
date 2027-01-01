// Le serveur ne reconnaît plus ce PC : à la place de la page de connexion du web, celle de l'association.
import { t } from '../i18n.js';
import { app } from './desk.js';
import { boot } from './pair.js';

let asked = false;
export async function renderLogin() {
  if (asked) return; // plusieurs requêtes refusées à la fois
  asked = true;
  try {
    const s = await app('GET', 'state');
    if (!s.paired || s.code) await boot(t('Ce PC a été retiré de BlinkerCode.')); // sinon : refus passager, la page dit pourquoi
  } catch (_) { /* l'application se ferme */ } finally { asked = false; }
}
