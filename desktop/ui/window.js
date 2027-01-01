// Boutons de la fenêtre et zone de déplacement : la barre de titre du système est retirée.
import { t } from '../i18n.js';
import { app } from './desk.js';

const svg = (d) => `<svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" aria-hidden="true">${d}</svg>`;
const MAX = svg('<rect x=".5" y=".5" width="9" height="9" rx="1"/>'), BACK = svg('<rect x=".5" y="2.5" width="7" height="7" rx="1"/><path d="M2.5 2.5V1.5a1 1 0 0 1 1-1h5a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1h-1"/>');

const bar = document.createElement('div');
bar.className = 'winbar';
bar.innerHTML = `<div class="winbtns"><button type="button" tabindex="-1" data-w="minimize" aria-label="${t('Réduire')}" title="${t('Réduire')}">${svg('<path d="M0 5h10"/>')}</button>
  <button type="button" tabindex="-1" data-w="maximize"></button>
  <button type="button" tabindex="-1" class="close" data-w="close" aria-label="${t('Fermer')}" title="${t('Fermer')}">${svg('<path d="M.5.5l9 9M9.5.5l-9 9"/>')}</button></div>`;
const btns = bar.firstElementChild;
document.body.prepend(bar, btns); // à côté de la zone, pour rester au-dessus des pages. En premier : ce qui s'affiche par-dessus retire sa place à la zone de déplacement
const big = btns.querySelector('[data-w=maximize]');
let full = null;

async function act(what) {
  const { maximized } = await app('POST', 'window', { do: what }).catch(() => ({ maximized: full }));
  if (maximized === full) return;
  full = maximized;
  const l = full ? t('Restaurer') : t('Agrandir');
  big.innerHTML = full ? BACK : MAX;
  big.title = l;
  big.setAttribute('aria-label', l);
}
btns.onclick = (e) => { const b = e.target.closest('[data-w]'); if (b) act(b.dataset.w); };
let later = 0;
window.addEventListener('resize', () => { clearTimeout(later); later = setTimeout(() => act('state'), 120); });
act('state');

// Windows déplace la fenêtre lui-même (« app-region ») ; ailleurs, on le lui demande
if (!CSS.supports('app-region', 'drag') && !CSS.supports('-webkit-app-region', 'drag')) {
  const zone = (e) => e.target.closest?.('.winbar, .side-top, .mobar, [data-solo] .desk-head') && !e.target.closest('a, button');
  document.addEventListener('mousedown', (e) => {
    if (e.button || !zone(e)) return;
    const move = (m) => { if (Math.hypot(m.clientX - e.clientX, m.clientY - e.clientY) > 4) { stop(); act('drag'); } };
    const stop = () => { removeEventListener('mousemove', move); removeEventListener('mouseup', stop); };
    addEventListener('mousemove', move);
    addEventListener('mouseup', stop);
  });
  document.addEventListener('dblclick', (e) => { if (zone(e)) act('maximize'); });
}
