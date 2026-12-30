// Réglages de l'application sur ce PC : icône, démarrage, notifications, raccourci, Windows Hello.
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, fail, setHTML } from './core.js';
import { app } from './desk.js';

const MODS = [['ctrlKey', 'Ctrl'], ['altKey', 'Alt'], ['shiftKey', 'Shift'], ['metaKey', 'Super']];
const NAMES = { Shift: t('Maj'), Super: 'Windows', Space: t('Espace') };
const keysText = (k) => k.split('+').map((x) => NAMES[x] || x).join(' + ');
/** Touches enfoncées → « Ctrl+Alt+B », ou pourquoi elles ne conviennent pas. */
function readKeys(e) {
  const mods = MODS.filter(([k]) => e[k]).map(([, n]) => n);
  const key = /^[a-z]$/i.test(e.key) ? e.key.toUpperCase() : /^F\d{1,2}$/.test(e.key) ? e.key : e.code === 'Space' ? 'Space' : /^\d$/.test(e.key) ? e.key : '';
  if (['Control', 'Alt', 'AltGraph', 'Shift', 'Meta'].includes(e.key)) return { wait: true };
  // Alt Gr vaut Ctrl + Alt : le raccourci empêcherait d'écrire ce signe partout dans Windows
  if (!key && e.ctrlKey && e.altKey && e.key.length === 1) return { why: t('Ces touches servent à écrire « {sign} » sur ton clavier. Choisis-en d’autres.', { sign: esc(e.key) }) };
  if (!key || mods.length < (key[0] === 'F' && key.length > 1 ? 1 : 2)) return { why: t('Il faut au moins deux touches parmi Ctrl, Alt, Maj et Windows, puis une lettre, un chiffre ou Espace.') };
  return { keys: [...mods, key].join('+') };
}

let P = null;
export async function loadPc() { try { P = await app('GET', 'prefs'); } catch (_) { P = null; } }
const row = (k, title, text, off = false) => `<label class="check"><span><b>${title}</b><small>${text}</small></span><input type="checkbox" role="switch" class="switch" data-act="pc" data-k="${k}" ${P[k] ? 'checked' : ''} ${off ? 'disabled' : ''}></label>`;

export function drawPc(why = '', listening = false) {
  if (!P || !$('#set-pc')) return;
  const none = P.system.hello === 'absent';
  setHTML($('#set-pc'), `<h2>${t('Sur ce PC')}</h2><div class="desk-checks">
    ${row('tray', t('Rester près de l’horloge'), t('Fermer la fenêtre ne coupe pas l’application : elle continue de te prévenir.'))}
    ${row('autostart', t('Démarrer avec Windows'), P.tray ? t('Sans ouvrir la fenêtre : seulement l’icône près de l’horloge.') : t('La fenêtre s’ouvre avec ta session.'))}
    ${row('alerts', t('Notifications'), t('Une IA a fini, pose une question ou approche de sa limite. Tu peux répondre depuis la notification.'))}
    ${P.alerts && P.system.blocked ? `<div class="notice warn">${t('Windows bloque les notifications de BlinkerCode. Autorise-les dans Paramètres › Système › Notifications.')}</div>` : ''}
    <div class="check"><span><b>${t('Raccourci clavier')}</b><small>${t('Ouvre une petite fenêtre pour demander quelque chose, où que tu sois dans Windows.')}</small></span>
      <button type="button" class="btn" data-act="pc-keys" aria-pressed="${listening}">${listening ? t('Appuie sur les touches…') : P.shortcut ? esc(keysText(P.shortcut)) : t('Aucun')}</button></div>
    ${listening ? `<p class="hint">${t('Échap pour garder l’actuel, Retour arrière pour ne plus en avoir.')}</p>` : ''}
    ${why || (P.system.shortcut && P.shortcut) ? `<div class="notice warn" role="alert">${why || t('Un autre programme utilise déjà {keys} : choisis d’autres touches.', { keys: esc(keysText(P.shortcut)) })}</div>` : ''}
    ${row('lock', 'Windows Hello', none ? t('Pas encore configuré sur ce PC : ajoute un code, une empreinte ou ton visage dans les paramètres de Windows.') : t('Ton code, ton empreinte ou ton visage à l’ouverture, et après 5 minutes sans fenêtre à l’écran. Les notifications ne montrent alors plus que leur titre.'), none && !P.lock)}</div>`);
  for (const x of $$('#set-pc [data-k]')) x.checked = !!P[x.dataset.k]; // refusé : l'interrupteur revient
}
async function save(change) {
  let why = '';
  try { P = await app('POST', 'prefs', change); } catch (e) { if (e.code === 'taken') why = t('Un autre programme utilise déjà {keys} : choisis d’autres touches.', { keys: esc(keysText(change.shortcut)) }); else fail(e); }
  drawPc(why);
}
let stop = null;
export const pcActs = {
  pc: (el) => save({ [el.dataset.k]: el.checked }).then(() => $(`[data-k=${el.dataset.k}]`)?.focus()),
  'pc-keys': () => {
    if (stop) { stop(); return; }
    const end = (why = '') => { removeEventListener('keydown', key, true); removeEventListener('blur', blur); stop = null; drawPc(why); $('[data-act=pc-keys]')?.focus(); };
    const blur = () => end();
    const key = (e) => {
      if (e.key === 'Tab' || !$('#set-pc')) { end(); return; }
      e.preventDefault(); e.stopPropagation();
      if (e.key === 'Escape') { end(); return; }
      if (e.key === 'Backspace' || e.key === 'Delete') { end(); save({ shortcut: '' }); return; }
      const r = readKeys(e);
      if (r.wait) return;
      if (r.why) { drawPc(r.why, true); return; }
      end();
      if (r.keys !== P.shortcut || P.system.shortcut) save({ shortcut: r.keys });
    };
    stop = end;
    addEventListener('keydown', key, true); addEventListener('blur', blur);
    drawPc('', true);
  },
};
