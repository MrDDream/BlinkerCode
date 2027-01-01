// Nouvelle version de l'application : annoncée dans la barre latérale et dans les paramètres, installée d'un clic. Le contrôle est fait par l'application (core/src/update.rs).
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, ask, fail, ic, setHTML } from './core.js';
import { LINUX, app } from './desk.js';

let found = '', busy = false, tries = 0, timer = null;
export const updateFound = () => found;
export async function checkUpdate() {
  clearTimeout(timer);
  let r = null;
  try { r = await app('POST', 'update', {}); } catch (_) { /* hors ligne : au prochain passage */ }
  if (r) found = r.version;
  // Le serveur est en train de la télécharger : on repasse bientôt, puis comme d'habitude
  clearTimeout(timer);
  timer = setTimeout(checkUpdate, !r ? 10 * 60_000 : r.pending && tries++ < 5 ? 60_000 : 6 * 3600_000);
  drawUpdate();
}
const button = (cls) => `<button type="button" class="${cls}" data-update title="${t('Installer la version {v}', { v: esc(found) })}" ${busy ? 'disabled' : ''}>${busy ? '<span class="spin sm"></span>' : ic('download', 16, 2)}<span class="ellipsis">${busy ? t('Installation…') : t('Installer la version {v}', { v: esc(found) })}</span></button>`;
export function drawUpdate() {
  if ($('#side-update')) setHTML($('#side-update'), found ? button('btn side-upd') : '');
  if ($('#set-update')) setHTML($('#set-update'), found ? button('btn primary') : '');
}
async function install() {
  if (busy || !await ask({ title: t('Installer la version {v} ?', { v: found }), text: LINUX ? t('Ton bureau te demandera un mot de passe d’administrateur. BlinkerCode se rouvre ensuite. Tes conversations continuent sur le serveur.') : t('BlinkerCode se ferme, s’installe, puis se rouvre. Tes conversations continuent sur le serveur.'), okLabel: t('Installer') })) return;
  busy = true; drawUpdate();
  try { if ((await app('POST', 'update', { install: true })).refused) { busy = false; drawUpdate(); return; } } catch (e) { busy = false; fail(e); drawUpdate(); return; }
  setTimeout(() => { busy = false; drawUpdate(); }, 60_000); // l'application se ferme bien avant
}
document.addEventListener('click', (e) => { if (e.target.closest('[data-update]')) install(); });
