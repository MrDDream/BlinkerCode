// Compte : qui utilise l'application (pseudo, photo), menu de son nom. Reprend celui du web (shell.js).
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, api, confirmBox, fail, setHTML } from './core.js';
import { forgetAll } from './drafts.js';
import { sideDialog } from './custom.js';
import { menu } from './menus.js';
import { showShortcuts } from './palette.js';
import { app } from './desk.js';

let me = null;
/** { user, avatar, pc } ; `pc` : le serveur ne donne pas encore le pseudo, c'est le nom de ce PC. */
export const account = () => me;
const face = () => (me?.avatar ? `<img src="/api/me/avatar?v=${Number(me.avatar)}" alt="">` : esc([...(me?.user || '?')][0].toUpperCase()));
export function drawMe() {
  if (!me) return;
  if ($('#side-name')) $('#side-name').textContent = me.user;
  for (const el of $$('#side-av, #me-av')) setHTML(el, face());
}
export function setAccount(d) {
  const now = JSON.stringify(me);
  me = { ...me, pc: false, ...d };
  drawMe();
  if (JSON.stringify(me) !== now) document.dispatchEvent(new CustomEvent('desk-me'));
}
export async function loadMe() {
  try { const d = await api('GET', '/api/me'); if (!d.user) throw new Error(); setAccount(d); } catch (_) {
    if (me && !me.pc) return;
    try { const s = await app('GET', 'state'); setAccount({ user: s.name || s.machine, avatar: 0, pc: true }); } catch (_e) { /* prochain passage */ }
  }
}

/* --- menu du nom --- */
export async function signOut() {
  if (!await confirmBox(t('Se déconnecter ?'), t('Ce PC sera dissocié de BlinkerCode. Pour revenir, il faudra coller un nouveau lien d’association.'), t('Se déconnecter'))) return;
  try {
    const { told } = await app('POST', 'unpair');
    me = null;
    history.replaceState(null, '', '#/'); // sans repasser par l'accueil, qui redemanderait tout au serveur
    await (await import('./pair.js')).boot(told ? '' : t('Ce PC a oublié le serveur, mais n’a pas pu le prévenir : retire-le aussi dans BlinkerCode.'));
    forgetAll();
  } catch (e) { fail(e); }
}
export const accountMenu = (el) => menu(el, [
  { label: t('Personnaliser la barre latérale'), icon: 'columns', run: sideDialog },
  { label: t('Raccourcis clavier'), icon: 'keyboard', run: showShortcuts },
  { label: t('Paramètres'), icon: 'sliders', run: () => { location.hash = '#/parametres'; } },
  { label: t('Se déconnecter'), icon: 'logout', run: signOut },
]);
