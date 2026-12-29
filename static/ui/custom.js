// Personnaliser l'accueil et la barre latérale : blocs à glisser, à masquer, à élargir.
import { t } from '../i18n.js';
import { $, $$, fail, ic } from './core.js';
import { closeOutside, formDialog } from './dialogs.js';
import { loadPersonal, personal, savePersonal, sideList } from './personal.js';
import { NAV, navId, setMini, sideMini } from './shell.js';

/* --- ranger en glissant : à la souris partout, au doigt par la poignée, au clavier avec les flèches --- */
const grip = (name) => `<button type="button" class="grip" aria-label="${t('Déplacer {name} : flèches du clavier', { name })}" title="${t('Glisser pour déplacer')}">${ic('grip', 18, 2)}</button>`;
function sortable(box, onMove) {
  const items = () => [...box.children].filter((x) => x.dataset.id);
  const place = (el, over) => {
    const l = items();
    if (l.indexOf(el) < l.indexOf(over)) over.after(el); else over.before(el);
  };
  box.addEventListener('pointerdown', (e) => {
    const el = e.target.closest('[data-id]'), onGrip = e.target.closest('.grip');
    if (!el || e.button || (!onGrip && (e.pointerType !== 'mouse' || e.target.closest('button, input, label')))) return;
    const r = el.getBoundingClientRect(), dx = e.clientX - r.left, dy = e.clientY - r.top;
    let ghost = null, last = null;
    const move = (ev) => {
      if (!ghost) {
        if (Math.hypot(ev.clientX - e.clientX, ev.clientY - e.clientY) < 5) return;
        ghost = el.cloneNode(true);
        ghost.className += ' dragging';
        ghost.style.width = `${r.width}px`; ghost.style.height = `${r.height}px`;
        el.closest('dialog').append(ghost);
        el.classList.add('moving');
      }
      ev.preventDefault();
      ghost.style.left = `${ev.clientX - dx}px`; ghost.style.top = `${ev.clientY - dy}px`;
      const over = document.elementFromPoint(ev.clientX, ev.clientY)?.closest('[data-id]');
      // Même bloc survolé qu'au dernier échange : attendre d'en sortir, sinon deux blocs de tailles différentes s'échangent sans fin
      if (over === last) return;
      last = over;
      if (over && over !== el && over.parentElement === box) place(el, over);
    };
    const stop = () => {
      removeEventListener('pointermove', move); removeEventListener('pointerup', stop); removeEventListener('pointercancel', stop);
      if (!ghost) return;
      ghost.remove(); el.classList.remove('moving');
      onMove(items().map((x) => x.dataset.id));
    };
    if (e.pointerType === 'mouse') e.preventDefault();
    addEventListener('pointermove', move, { passive: false }); addEventListener('pointerup', stop); addEventListener('pointercancel', stop);
  });
  box.addEventListener('keydown', (e) => {
    const g = e.target.closest('.grip'), k = { ArrowUp: -1, ArrowLeft: -1, ArrowDown: 1, ArrowRight: 1 }[e.key];
    if (!g || !k) return;
    e.preventDefault();
    const el = g.closest('[data-id]'), l = items(), to = l[l.indexOf(el) + k];
    if (!to) return;
    place(el, to);
    g.focus();
    onMove(items().map((x) => x.dataset.id));
  });
}
const reorder = (list, ids) => list.sort((a, b) => ids.indexOf(a.id) - ids.indexOf(b.id));

/* --- accueil --- */
const HOME = () => ({ agents: [t('Agents en cours'), 'spark'], digest: [t('Résumé du jour'), 'calendar'], todo: [t('À traiter'), 'check'], tasks: [t('Tâches de fond'), 'task'], pins: [t('Conversations épinglées'), 'pin'], recent: [t('Projets récents'), 'folder'] });
const row = '<span class="sk-r"><i></i><u></u></span>';
const SKETCH = { agents: `<div class="sk tiles">${row.repeat(3)}</div>`, recent: `<div class="sk tiles">${row.repeat(4)}</div>`, digest: '<div class="sk"><u></u><u class="s"></u><u></u></div>', todo: `<div class="sk"><span class="sk-a"></span>${row}</div>`, tasks: `<div class="sk">${row.repeat(2)}</div>`, pins: `<div class="sk">${row.repeat(2)}</div>` };
export async function homeDialog() {
  try { await loadPersonal(); } catch (e) { fail(e); return; }
  const list = personal().home.map((b) => ({ ...b })), H = HOME();
  const f = formDialog(`<div><h2>${t('Personnaliser l’accueil')}</h2><p class="hint" style="margin:4px 0 0">${t('Glisse les blocs pour les ranger. Chacun prend la moitié ou toute la largeur.')}</p></div>
    <div class="hprev"><div class="hprev-t" aria-hidden="true"><b>${t('Sur quoi on travaille ?')}</b><span><i></i></span></div><div class="hgrid" id="hblocks"></div></div>
    <div id="hoff"></div>`, () => savePersonal({ home: list }));
  const d = f.closest('dialog'), box = $('#hblocks', f);
  d.classList.add('custdlg');
  closeOutside(d);
  const draw = () => {
    box.innerHTML = list.filter((b) => b.on).map((b) => {
      const [name, icon] = H[b.id];
      return `<div class="hb ${b.wide ? 'wide' : ''}" data-id="${b.id}"><div class="hb-h">${grip(name)}${ic(icon, 18, 2)}<b class="grow ellipsis">${name}</b>
        <button type="button" class="btn icon sm hb-w" data-w="${b.id}" aria-pressed="${b.wide}" aria-label="${t('{name} : toute la largeur', { name })}" title="${b.wide ? t('Moitié de la largeur') : t('Toute la largeur')}">${ic(b.wide ? 'narrow' : 'widen', 16, 2)}</button>
        <button type="button" class="btn icon sm" data-off="${b.id}" aria-label="${t('Masquer {name}', { name })}" title="${t('Masquer')}">${ic('x', 16, 2)}</button></div>${SKETCH[b.id]}</div>`;
    }).join('') || `<p class="hint hb-none">${t('Aucun bloc : l’accueil montre seulement la zone de demande.')}</p>`;
    const off = list.filter((b) => !b.on);
    $('#hoff', f).innerHTML = off.length ? `<span class="flabel">${t('Blocs masqués')}</span><div class="row" style="gap:8px;margin-top:8px">${off.map((b) => `<button type="button" class="chip" data-on="${b.id}" aria-label="${t('Afficher {name}', { name: H[b.id][0] })}">${ic('plus', 16, 2)}${H[b.id][0]}</button>`).join('')}</div>` : '';
  };
  f.addEventListener('click', (e) => {
    const b = e.target.closest('[data-w], [data-off], [data-on]');
    if (!b) return;
    const { w, off, on } = b.dataset, x = list.find((i) => i.id === (w || off || on));
    if (w) x.wide = !x.wide; else x.on = !!on;
    if (on) list.push(...list.splice(list.indexOf(x), 1)); // réaffiché : en bas de la page
    draw();
    ($(`[data-w="${x.id}"]`, f) || $(`[data-on="${x.id}"]`, f))?.focus();
  });
  sortable(box, (ids) => reorder(list, [...ids, ...list.filter((b) => !b.on).map((b) => b.id)]));
  draw();
}

/* --- barre latérale --- */
export async function sideDialog() {
  try { await loadPersonal(); } catch (e) { fail(e); return; }
  const list = sideList().map((b) => ({ ...b })), nav = new Map(NAV.map((n) => [navId(n[0]), n]));
  const parts = { 's-agents': [t('Agents en cours'), 'spark'], 's-pins': [t('Conversations épinglées'), 'pin'], 's-quota': [t('Quotas utilisés'), 'chart'] };
  let mini = sideMini();
  const sw = (b, name) => `<input type="checkbox" role="switch" class="switch" data-i="${b.id}" ${b.on ? 'checked' : ''} aria-label="${t('Afficher {name}', { name })}">`;
  const f = formDialog(`<h2>${t('Personnaliser la barre latérale')}</h2>
    <div class="picks sd-look only-wide" role="group" aria-label="${t('Présentation')}">${[[0, t('Icônes et noms')], [1, t('Icônes seules')]].map(([v, l]) => `<button type="button" class="pick" data-mini="${v}" aria-pressed="${!!v === mini}"><span class="sbp ${v ? 'mini' : ''}" aria-hidden="true">${'<span><i></i><u></u></span>'.repeat(3)}</span><b>${l}</b></button>`).join('')}</div>
    <div class="sb-cols"><div><span class="flabel">${t('Menus')}</span><div class="sblist" id="sb-nav">${list.filter((b) => nav.has(b.id)).map((b) => { const n = nav.get(b.id); return `<div class="sbrow" data-id="${b.id}">${grip(n[2])}${ic(n[1], 20, 2)}<span class="grow ellipsis">${n[2]}</span>${sw(b, n[2])}</div>`; }).join('')}</div></div>
    <div><span class="flabel">${t('Sections')}</span><div class="sblist">${list.filter((b) => parts[b.id]).map((b) => `<div class="sbrow">${ic(parts[b.id][1], 20, 2)}<span class="grow ellipsis">${parts[b.id][0]}</span>${sw(b, parts[b.id][0])}</div>`).join('')}</div>
      <p class="hint">${t('Une page masquée reste accessible par la recherche (Ctrl K).')}</p></div></div>`,
  async () => { await savePersonal({ side: list }); setMini(mini); });
  const d = f.closest('dialog');
  d.classList.add('custdlg', 'sb');
  closeOutside(d);
  f.addEventListener('change', (e) => { const x = list.find((b) => b.id === e.target.dataset.i); if (x) x.on = e.target.checked; });
  f.addEventListener('click', (e) => {
    const b = e.target.closest('[data-mini]');
    if (!b) return;
    mini = b.dataset.mini === '1';
    for (const x of $$('[data-mini]', f)) x.setAttribute('aria-pressed', String(x === b));
  });
  sortable($('#sb-nav', f), (ids) => reorder(list, [...ids, ...Object.keys(parts)]));
}
