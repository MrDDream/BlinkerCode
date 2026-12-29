// Popovers et menus.
import { CDN, esc, loadScript } from '../load.js';
import { t } from '../i18n.js';
import { $, $$, ic, toast } from './core.js';
import { norm } from './palette.js';
import { FREE, projectIcon } from './common.js';

/* ------------------------------------------------------ popovers et menus */
export let openPop = null;
export function closePop() {
  if (!openPop) return;
  openPop.remove();
  openPop = null;
  document.removeEventListener('mousedown', popOutside, true);
  document.removeEventListener('keydown', popKey, true);
}
function popOutside(e) { if (openPop && !openPop.contains(e.target) && !openPop._anchor.contains(e.target)) closePop(); }
function popKey(e) { if (e.key === 'Escape') { const a = openPop?._anchor; closePop(); a?.focus(); } }
// Place une fenêtre près de son bouton (à refaire si elle est remplie après l'ouverture)
export function placePop(el) {
  const anchor = el._anchor, r = anchor.getBoundingClientRect();
  el.style.top = el.style.bottom = el.style.maxHeight = '';
  const w = el.offsetWidth, h = el.offsetHeight;
  // Aligné sur le bord du bouton le plus proche du bord de l'écran : la fenêtre s'ouvre vers le centre
  const left = Math.max(8, Math.min(r.left + r.right < window.innerWidth ? r.left : r.right - w, window.innerWidth - w - 8));
  const need = Math.max(h, anchor.dataset.usage ? 360 : 0);  // quotas : rempli après l'ouverture
  const above = r.bottom + need + 14 > window.innerHeight && r.top > window.innerHeight - r.bottom;
  el.style.left = `${left}px`;
  if (above) { el.style.bottom = `${window.innerHeight - r.top + 6}px`; el.style.maxHeight = `${r.top - 14}px`; }
  else { el.style.top = `${r.bottom + 6}px`; el.style.maxHeight = `${window.innerHeight - r.bottom - 14}px`; }
}
export function popover(anchor, html, onClick) {
  if (openPop && openPop._anchor === anchor) { closePop(); return null; }
  closePop();
  const el = document.createElement('div');
  el.className = 'popover';
  el.innerHTML = html;
  el._anchor = anchor;
  document.body.append(el);
  placePop(el);
  openPop = el;
  if (onClick) el.onclick = onClick;
  setTimeout(() => {
    document.addEventListener('mousedown', popOutside, true);
    document.addEventListener('keydown', popKey, true);
  });
  return el;
}
export function menu(anchor, items) {
  const list = items.filter(Boolean);
  const el = popover(anchor, `<div class="menu" role="menu">${list.map((it, i) => `<button type="button" role="${it.checked === undefined ? 'menuitem' : 'menuitemradio'}" ${it.checked === undefined ? '' : `aria-checked="${it.checked}"`} data-i="${i}" class="${it.danger ? 'danger' : ''}">${it.lead || ic(it.icon || 'chevron', 16)}<span>${esc(it.label)}</span>${it.dot ? '<span class="dot accent" aria-hidden="true"></span>' : ''}${it.checked ? `<span class="grow"></span>${ic('check', 18, 2)}` : ''}</button>`).join('')}</div>`,
    (e) => { const b = e.target.closest('[data-i]'); if (b) { closePop(); list[+b.dataset.i].run(); } });
  if (el) {
    const btns = $$('button', el);
    btns[0]?.focus();
    el.onkeydown = (e) => {
      const i = btns.indexOf(document.activeElement);
      if (e.key === 'ArrowDown') { e.preventDefault(); btns[(i + 1) % btns.length].focus(); }
      if (e.key === 'ArrowUp') { e.preventDefault(); btns[(i - 1 + btns.length) % btns.length].focus(); }
    };
  }
  return el;
}
// Choix d'un projet : « Nouveau projet » en tête, recherche, puis tous les projets du plus récent au plus ancien
export function pickProject(anchor, list, current, onPick, free = false) {
  const all = [...list].sort((a, b) => b.last_activity - a.last_activity);
  const pop = popover(anchor, `<div class="fpop ppop">
    <button type="button" class="fopt pnew" data-new>${ic('plus', 20, 2)}<b>${t('Nouveau projet')}</b></button>
    ${free ? `<button type="button" class="fopt" data-free aria-pressed="${current === FREE}">${ic('message', 20, 2)}<span class="grow">${t('Sans projet')}</span></button>` : ''}
    <label class="fpop-search">${ic('search', 18, 2)}<span class="sr">${t('Rechercher un projet')}</span><input type="search" placeholder="${t('Rechercher un projet')}…" autocomplete="off" spellcheck="false"></label>
    <div class="fpop-list" role="listbox" aria-label="${t('Projets')}">${all.map((p) => `<button type="button" class="fopt" role="option" aria-selected="${p.slug === current}" data-slug="${esc(p.slug)}" data-v="${esc(norm(`${p.name} ${p.slug}`))}">${projectIcon(p)}<span class="grow ellipsis">${esc(p.name)}</span>${p.slug === current ? ic('check', 18, 2) : ''}</button>`).join('')}
      <div class="fpop-empty small muted" ${all.length ? 'hidden' : ''}>${all.length ? t('Aucune correspondance') : t('Aucun projet')}</div></div></div>`, (e) => {
    const b = e.target.closest('[data-slug], [data-new], [data-free]');
    if (!b) return;
    closePop();
    if ('free' in b.dataset) { onPick(FREE); return; }
    if (b.dataset.slug) onPick(b.dataset.slug); else location.hash = '#/nouveau';
  });
  if (!pop) return;
  const inp = $('input', pop), opts = $$('[data-slug]', pop), shown = () => opts.filter((o) => !o.hidden);
  inp.oninput = () => {
    const q = norm(inp.value.trim());
    for (const o of opts) o.hidden = !o.dataset.v.includes(q);
    $('.fpop-empty', pop).hidden = shown().length > 0;
  };
  pop.onkeydown = (e) => {
    const v = shown(), at = v.indexOf(document.activeElement);
    if (e.key === 'Enter' && e.target === inp) { e.preventDefault(); v[0]?.click(); }
    if (e.key === 'ArrowDown') { e.preventDefault(); v[Math.min(at + 1, v.length - 1)]?.focus(); }
    if (e.key === 'ArrowUp') { e.preventDefault(); (at > 0 ? v[at - 1] : inp).focus(); }
  };
  inp.focus();
}
export async function drawQr(box, url) {
  try {
    await loadScript(CDN + 'qrcode-generator@2.0.4/dist/qrcode.js');
    const qr = window.qrcode(0, 'M');
    qr.addData(url); qr.make();
    if (box && box.isConnected) box.innerHTML = qr.createSvgTag({ cellSize: 4, margin: 0, scalable: true, alt: t('QR code de la session') });
  } catch (_) { /* QR facultatif */ }
}
export async function copyText(text, label = t('Lien copié')) {
  let ok = false;
  try { await navigator.clipboard.writeText(text); ok = true; } catch (_) { ok = copyOld(text); }
  toast(ok ? label : t('Copie impossible : sélectionne le texte à la main'), !ok);
}
// En HTTP (réseau local), le navigateur ne donne pas accès au presse-papiers : ancienne méthode, par une sélection
function copyOld(text) {
  const el = document.createElement('textarea'), back = document.activeElement;
  el.value = text;
  el.readOnly = true;
  el.style.cssText = 'position:fixed;top:0;left:0;opacity:0;font-size:16px';
  ([...document.querySelectorAll('dialog[open]')].pop() || document.body).append(el);  // hors du dialogue, rien n'est sélectionnable
  el.focus({ preventScroll: true });
  el.setSelectionRange(0, text.length);
  let ok = false;
  try { ok = document.execCommand('copy'); } catch (_) { /* refusé */ }
  el.remove();
  back?.focus?.({ preventScroll: true });
  return ok;
}
