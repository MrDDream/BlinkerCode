// Application verrouillée : Windows Hello avant de montrer quoi que ce soit. C'est l'application qui retient les données (core/src/bridge.rs), pas cet écran.
import { connectLive, onLock } from '../live.js';
import { t } from '../i18n.js';
import { ic } from './core.js';
import { app, LINUX } from './desk.js';

let cover = null, then = null;
const small = () => !!document.querySelector('#quick');

async function ask() {
  const b = cover?.querySelector('[data-l=ask]'), why = cover?.querySelector('.hint');
  if (!b || b.disabled) return;
  b.disabled = true;
  why.textContent = '';
  try { if ((await app('POST', 'unlock')).unlocked) { off(); return; } why.textContent = LINUX ? t('Ton bureau ne t’a pas reconnu.') : t('Windows ne t’a pas reconnu.'); } catch (e) { why.textContent = e.detail || e.message; }
  if (b.isConnected) { b.disabled = false; b.focus(); }
}
function on() {
  if (cover) return;
  cover = document.createElement('dialog');
  cover.className = 'desk-locked';
  cover.innerHTML = `<div class="stack">${ic('lock', 34, 1.8)}<h1>${t('BlinkerCode est verrouillé')}</h1><button type="button" class="btn primary" data-l="ask">${t('Déverrouiller')}</button><button type="button" class="btn ghost" data-l="close">${t('Fermer la fenêtre')}</button><p class="hint err" role="alert"></p></div>`;
  cover.onclick = (e) => { const w = e.target.closest('[data-l]')?.dataset.l; if (w === 'ask') ask(); if (w === 'close') app('POST', 'window', { do: small() ? 'quick-hide' : 'close' }).catch(() => {}); };
  const mine = cover;
  mine.addEventListener('cancel', (e) => e.preventDefault());
  mine.addEventListener('close', () => { if (cover === mine) mine.showModal(); }); // Échap insistant
  document.body.append(mine);
  mine.showModal();
  // Une seule question d'elle-même, et seulement devant la personne ; ensuite, c'est au bouton
  if (document.hasFocus()) ask(); else addEventListener('focus', ask, { once: true });
}
function off() {
  const c = cover, f = then;
  cover = then = null;
  removeEventListener('focus', ask);
  c?.close();
  c?.remove();
  f?.();
}
onLock((locked) => (locked ? on() : off()));

/** Verrouillée dès l'ouverture : `next` part une fois la personne reconnue, ici ou dans l'autre fenêtre. */
export function lockedFirst(next, side = false) {
  then = next;
  on();
  connectLive(side);
}
