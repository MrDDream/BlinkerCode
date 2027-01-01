// « / » en début de message : skills et commandes que l'agent comprend, à choisir dans une liste.
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { agentShort } from './agents.js';
import { $$, api, enc, setHTML } from './core.js';

const FRESH = 20_000;
const cache = new Map();
/** `w` : { slug, branch, agent, stage }. Un serveur plus ancien ne connaît pas cette route : pas de liste. */
function load(w) {
  const q = new URLSearchParams({ agent: w.agent, ...(w.branch ? { branch: w.branch } : {}), ...(w.stage ? { stage: w.stage } : {}) });
  const url = `/api/projects/${enc(w.slug)}/chat/commands?${q}`, had = cache.get(url);
  if (had && Date.now() - had.at < FRESH) return had.rows;
  const rows = api('GET', url).catch(() => []);
  cache.set(url, { at: Date.now(), rows });
  return rows;
}
const plain = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
/** Les commandes de l'IA, puis les skills ; dans chaque groupe, le début du nom d'abord, puis un morceau du nom, puis la description. */
export function match(rows, typed) {
  const q = plain(typed), rank = (x) => { const n = plain(x.name); return n.startsWith(q) || n.split(':').pop().startsWith(q) ? 0 : n.includes(q) ? 1 : q.length > 2 && plain(x.description).includes(q) ? 2 : 3; };
  return rows.map((x) => [rank(x), x]).filter(([r]) => r < 3).sort((a, b) => !!b[1].own - !!a[1].own || a[0] - b[0]).map(([r, x]) => ({ ...x, rank: r }));
}

let uid = 0;
/** `where()` dit à qui le message ira ; null : pas de liste. */
export function wireSlash(ta, where) {
  const id = `slash-${++uid}`, box = document.createElement('div');
  let list = [], at = 0, turn = 0, shut = '', who = '';
  box.className = 'slash'; box.id = id; box.hidden = true;
  box.setAttribute('role', 'listbox'); box.setAttribute('aria-label', t('Skills et commandes'));
  const form = ta.closest('form');
  form.append(box);
  for (const [k, v] of [['role', 'combobox'], ['aria-autocomplete', 'list'], ['aria-controls', id], ['aria-expanded', 'false']]) ta.setAttribute(k, v);
  const close = () => { turn++; box.hidden = true; ta.setAttribute('aria-expanded', 'false'); ta.removeAttribute('aria-activedescendant'); };
  const mark = () => {
    $$('[role=option]', box).forEach((o, i) => o.setAttribute('aria-selected', String(i === at)));
    ta.setAttribute('aria-activedescendant', `${id}-${at}`);
    const o = $$('[role=option]', box)[at];
    (at && o ? o : box.firstElementChild)?.scrollIntoView({ block: 'nearest' });
  };
  const show = () => {
    const row = (x, i) => `<div class="sl-row" role="option" id="${id}-${i}" data-i="${i}"><span class="sl-n"><b>${esc(x.text)}</b>${x.hint ? ` <span>${esc(x.hint)}</span>` : ''}</span><small>${esc(x.description)}</small></div>`;
    const group = (own, title) => { const l = list.map((x, i) => (!!x.own === own ? row(x, i) : '')).join(''); return l && `<div role="group" aria-label="${title}"><div class="sl-h" aria-hidden="true">${title}</div>${l}</div>`; };
    setHTML(box, group(true, t('Commandes de {agent}', { agent: agentShort(who) })) + group(false, t('Skills')));
    // Du côté où il y a le plus de place : au-dessus dans une conversation, en dessous sur l'accueil
    const r = form.getBoundingClientRect(), up = r.top > innerHeight - r.bottom;
    box.classList.toggle('up', up);
    box.style.maxHeight = `${Math.max(120, Math.min(340, (up ? r.top : innerHeight - r.bottom) - 16))}px`;
    box.hidden = false;
    ta.setAttribute('aria-expanded', 'true');
    mark();
  };
  const update = async () => {
    const m = /^\/([\w:.-]*)$/.exec(ta.value), w = m && document.activeElement === ta && ta.value !== shut ? where() : null;
    if (ta.value !== shut) shut = '';
    if (!w) { close(); return; }
    const n = ++turn, rows = await load(w);
    if (n !== turn || !ta.isConnected) return;
    list = match(rows, m[1]); who = w.agent;
    at = Math.max(0, list.findIndex((x) => x.rank === Math.min(...list.map((y) => y.rank)))); // le plus proche de ce qui est tapé, même dans le second groupe
    if (list.length) show(); else close();
  };
  const choose = (i) => {
    const x = list[i];
    close();
    ta.value = `${x.text} `;
    ta.dispatchEvent(new Event('input', { bubbles: true }));
    ta.focus();
  };
  ta.addEventListener('input', update);
  ta.addEventListener('blur', close);
  // Avant la touche Entrée de la zone de saisie, qui enverrait le message
  ta.addEventListener('keydown', (e) => {
    if (box.hidden || e.isComposing) return;
    const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (step) { at = (at + step + list.length) % list.length; mark(); }
    else if (e.key === 'Escape') { shut = ta.value; close(); }
    else if (e.key === 'Enter' && !e.shiftKey && list[at].text === ta.value) { close(); return; } // déjà écrite en entier : elle part
    else if (e.key === 'Tab' && !e.shiftKey || e.key === 'Enter' && !e.shiftKey) choose(at);
    else return;
    e.preventDefault(); e.stopImmediatePropagation();
  }, true);
  box.onpointerdown = (e) => e.preventDefault(); // la zone de saisie garde le curseur
  box.onclick = (e) => { const o = e.target.closest('[data-i]'); if (o) choose(+o.dataset.i); };
}
