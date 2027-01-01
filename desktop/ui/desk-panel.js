// Panneau de droite d'une conversation : fichiers, Git, aperçu du site, versions du projet, sans quitter la discussion.
import { t } from '../i18n.js';
import { $, $$, ic, onLeave } from './core.js';
import { FREE } from './common.js';
import { onLive } from '../live.js';
import { onPress, PARTS } from './desk-parts.js';

const get = (k, or = '') => { try { return localStorage.getItem(`blinkercode.desk.${k}`) ?? or; } catch (_) { return or; } };
const set = (k, v) => { try { localStorage.setItem(`blinkercode.desk.${k}`, v); } catch (_) { /* rien */ } };
/** Onglets d'un projet : chaque partie est gardée quand on passe à une autre. `first` vide : rien n'est chargé tant qu'on n'en choisit pas un. */
export function mountParts(bar, body, slug, opts, first, onTab = () => {}) {
  const parts = PARTS(), live = new Map();
  let now = '';
  bar.innerHTML = parts.map(([id, l, icon]) => `<button type="button" role="tab" data-p="tab" data-id="${id}" aria-selected="false" tabindex="-1" title="${l}">${ic(icon, 18, 2)}<span>${l}</span></button>`).join('');
  const open = (id) => {
    const p = parts.find((x) => x[0] === id) || parts[0];
    now = p[0];
    for (const b of $$('[role=tab]', bar)) { const on = b.dataset.id === now; b.setAttribute('aria-selected', String(on)); b.tabIndex = on ? 0 : -1; }
    if (!live.has(now)) {
      const el = document.createElement('div');
      el.className = 'part';
      el.setAttribute('role', 'tabpanel'); el.setAttribute('aria-label', p[1]);
      body.append(el);
      live.set(now, { el, ...p[3](el, slug, opts) });
    } else live.get(now).refresh();
    for (const [id2, x] of live) x.el.hidden = id2 !== now;
    onTab(now);
  };
  onPress(bar, { tab: (el) => open(el.dataset.id) });
  bar.addEventListener('keydown', (e) => {
    const all = $$('[role=tab]', bar), i = all.indexOf(document.activeElement), d = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (d && i >= 0) { e.preventDefault(); const b = all[(i + d + all.length) % all.length]; b.focus(); b.click(); }
  });
  // Une IA a fini son tour dans ce projet : ce qui est affiché se met à jour
  let was = '';
  const off = onLive((st) => {
    const k = (st.repos || []).filter((r) => r.slug === slug).map((r) => `${r.agent}${r.branch || ''}${r.status}`).join();
    if (was && k !== was) live.get(now)?.refresh();
    was = k || '-';
  });
  if (first) open(first); else $('[role=tab]', bar).tabIndex = 0;
  return { open, stop: () => { off(); for (const x of live.values()) x.stop(); live.clear(); body.replaceChildren(); } };
}

export const panelButton = () => `<button type="button" class="btn icon" id="dp-b" data-act="desk-panel" aria-expanded="false" aria-controls="desk-panel" aria-label="${t('Panneau du projet')}" title="${t('Panneau du projet (Ctrl J)')}">${ic('columns', 20, 2)}</button>`;
/** `box` : la ligne qui contient la conversation. Rend l'action du bouton. */
export function bindPanel(box, slug, branch, insert) {
  if (slug === FREE) { $('#dp-b')?.remove(); return () => {}; }
  let parts = null, el = null;
  const width = (w) => Math.round(Math.max(340, Math.min(w, box.clientWidth - 420)));
  const size = (w) => { box.style.setProperty('--dp-w', `${width(w)}px`); };
  const close = () => { parts?.stop(); parts = null; el?.remove(); el = null; box.classList.remove('full'); $('#dp-b')?.setAttribute('aria-expanded', 'false'); };
  const open = (tab) => {
    el = document.createElement('aside');
    el.className = 'desk-panel'; el.id = 'desk-panel';
    el.setAttribute('aria-label', t('Panneau du projet'));
    el.innerHTML = `<div class="dp-grip" role="separator" aria-orientation="vertical" aria-label="${t('Largeur du panneau')}" tabindex="0"></div><div class="dp-top"><div class="dp-tabs" role="tablist" aria-label="${t('Panneau du projet')}"></div>
      <button type="button" class="btn icon sm" data-p="full" aria-pressed="false" aria-label="${t('Agrandir le panneau')}" title="${t('Agrandir le panneau')}">${ic('widen', 18, 2)}</button><button type="button" class="btn icon sm" data-p="close" aria-label="${t('Fermer le panneau')}" title="${t('Fermer le panneau')}">${ic('x', 18, 2)}</button></div><div class="dp-body"></div>`;
    box.append(el);
    size(+get('panelw') || 460);
    $('#dp-b')?.setAttribute('aria-expanded', 'true');
    onPress($('.dp-top', el), {
      close: () => { close(); set('panel', ''); $('#dp-b')?.focus(); },
      full: (b) => { const on = box.classList.toggle('full'), l = on ? t('Réduire le panneau') : t('Agrandir le panneau'); b.setAttribute('aria-pressed', String(on)); b.setAttribute('aria-label', l); b.title = l; b.innerHTML = ic(on ? 'narrow' : 'widen', 18, 2); },
    });
    parts = mountParts($('.dp-tabs', el), $('.dp-body', el), slug, { branch, insert: (p) => { if (matchMedia('(max-width: 1000px)').matches || box.classList.contains('full')) close(); insert(p); } }, tab, (id) => { set('panel', id); set('panelt', id); });
    const grip = $('.dp-grip', el);
    grip.onpointerdown = (e) => {
      e.preventDefault();
      grip.setPointerCapture(e.pointerId);
      box.classList.add('sizing'); // le cadre d'un site prendrait la souris au passage
      grip.onpointermove = (m) => size(box.getBoundingClientRect().right - m.clientX);
      grip.onpointerup = grip.onpointercancel = () => { grip.onpointermove = null; box.classList.remove('sizing'); set('panelw', parseInt(box.style.getPropertyValue('--dp-w'), 10)); };
    };
    grip.onkeydown = (e) => { const d = { ArrowLeft: 24, ArrowRight: -24 }[e.key]; if (d) { e.preventDefault(); size(el.clientWidth + d); set('panelw', el.clientWidth); } };
  };
  const toggle = () => { if (el) { close(); set('panel', ''); } else open(get('panelt', 'fichiers')); };
  const key = (e) => { if (!e.target.closest?.('.xterm') && e.ctrlKey && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'j' && !$('dialog[open]')) { e.preventDefault(); toggle(); } };
  const fit = () => { if (el) size(+get('panelw') || 460); };
  document.addEventListener('keydown', key);
  addEventListener('resize', fit);
  onLeave(() => { document.removeEventListener('keydown', key); removeEventListener('resize', fit); close(); });
  // Fenêtre étroite : il couvrirait la conversation, on ne l'ouvre pas sans demande
  if (get('panel') && !matchMedia('(max-width: 1000px)').matches) open(get('panel'));
  return toggle;
}
