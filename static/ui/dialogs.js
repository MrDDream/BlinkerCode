// Boîtes de dialogue avec formulaire.
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, fail } from './core.js';

// Clic à côté de la fenêtre : elle se ferme. Un texte sélectionné dedans et relâché dehors ne compte pas.
export function closeOutside(d) {
  const out = (e) => { const r = d.getBoundingClientRect(); return e.target === d && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom); };
  let from = false;
  d.addEventListener('pointerdown', (e) => { from = out(e); });
  d.addEventListener('click', (e) => { if (from && out(e)) d.close(); from = false; });
}
export function formDialog(html, onSave, okLabel = t('Enregistrer'), cls = '') {
  const d = document.createElement('dialog');
  d.className = `startdlg fdlg ${cls}`;
  d.innerHTML = `<form>${html}<div class="row" style="justify-content:flex-end"><button type="button" class="btn ghost" data-close>${t('Annuler')}</button><button class="btn primary">${esc(okLabel)}</button></div></form>`;
  document.body.append(d);
  const f = $('form', d);
  $('[data-close]', d).onclick = () => d.close();
  d.addEventListener('close', () => d.remove());
  f.onsubmit = async (e) => {
    e.preventDefault();
    const b = $('.btn.primary', f);
    b.disabled = true;
    try { await onSave(f); d.close(); } catch (err) { if (!err.quiet) fail(err); }
    b.disabled = false;
  };
  d.showModal();
  return f;
}

// Actions sensibles : le serveur redemande le mot de passe, et le code si la double authentification est active
export const confirmFields = (totp) => `<label class="field"><span>${t('Mot de passe de BlinkerCode')}</span><input name="password" type="password" autocomplete="current-password" required></label>
  ${totp ? `<label class="field"><span>${t('Code de l’application d’authentification')}</span><input name="code" inputmode="numeric" autocomplete="one-time-code" required maxlength="12"></label>` : ''}`;
