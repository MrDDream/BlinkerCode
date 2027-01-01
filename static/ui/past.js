// Conversations passées : combien en montrer, et de quel projet. Un choix propre à cet appareil, le même partout où elles sont listées.
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, api, enc, ic } from './core.js';
import { FREE, projectIcon } from './common.js';
import { openPop, popover } from './menus.js';
import { norm } from './palette.js';
import { projIndex } from './shell.js';
import { agentId } from './agents.js';
import { archived, canArchive, freshPersonal, personal } from './personal.js';

const COUNTS = [5, 10, 20, 50, 100], KEY = 'blinkercode.past';
let pref = { n: 50, slug: '' }, arch = false; // les archives ne restent pas affichées d'une visite à l'autre
try { const p = JSON.parse(localStorage.getItem(KEY)); if (COUNTS.includes(p?.n)) pref = { n: p.n, slug: String(p.slug || '') }; } catch (_) { /* par défaut */ }
// Projet supprimé depuis : le filtre ne cache pas tout
const slugOf = () => (pref.slug && pref.slug !== FREE && projIndex.size && !projIndex.has(pref.slug) ? '' : pref.slug);
export const pastPref = () => ({ n: pref.n, slug: slugOf(), arch: arch && canArchive(), name: slugOf() === FREE ? t('Sans projet') : projIndex.get(slugOf())?.name || slugOf() });

/** Conversations à montrer, les plus récentes d'abord : sans les archives, ou seulement elles. */
export async function loadPast() {
  await freshPersonal().catch(() => { /* celles déjà connues */ });
  const { n, slug, arch: kept } = pastPref(), put = (personal().archived || []).filter((c) => !slug || c.slug === slug);
  const list = await api('GET', `/api/claude/history?limit=${Math.min(100, Math.max(n, 60) + put.length)}${slug ? `&project=${enc(slug)}` : ''}`);
  const all = list.filter((c) => c.prompts > 0 && (!slug || c.slug === slug)); // un serveur plus ancien ne trie pas par projet
  if (!kept) return all.filter((c) => !archived(c));
  // Trop vieille pour l'historique demandé : ce que les archives savent d'elle suffit à la lister
  const seen = new Map(all.map((c) => [`${agentId(c.agent)} ${c.id}`, c]));
  return [...put].reverse().map((c) => seen.get(`${c.agent} ${c.id}`) || { ...c, title: c.title || t('Conversation'), project: c.slug === FREE ? t('Sans projet') : projIndex.get(c.slug)?.name || c.slug, mtime: 0 })
    .sort((a, b) => b.mtime - a.mtime);
}
export const pastButton = () => {
  const { slug, name, n, arch: kept } = pastPref(), l = t('Filtrer les conversations');
  return `<button type="button" class="btn icon sm" data-past aria-haspopup="dialog" aria-pressed="${!!slug || kept}" aria-label="${l}" title="${l}${kept ? ` · ${t('Archives')}` : ''}${esc(` · ${name ? `${name} · ` : ''}${n}`)}">${ic('filter', 18, 2)}</button>`;
};
function set(p) {
  pref = { ...pref, ...p };
  try { localStorage.setItem(KEY, JSON.stringify(pref)); } catch (_) { /* le temps de la page */ }
  document.dispatchEvent(new Event('past-pref'));
}
/** Passe des conversations aux archives, ou l'inverse. */
export function showArchives(on) { arch = on; set({}); }
function open(anchor) {
  const place = anchor.closest('[id]')?.id;
  const all = [...projIndex.values()].sort((a, b) => (b.last_activity || 0) - (a.last_activity || 0));
  const row = (slug, icon, name) => `<button type="button" class="fopt" role="option" aria-selected="${slug === slugOf()}" data-slug="${esc(slug)}" data-v="${esc(norm(name))}">${icon}<span class="grow ellipsis">${esc(name)}</span>${ic('check', 16, 2.4)}</button>`;
  const pop = popover(anchor, `<div class="fpop ppop pastpop" role="dialog" aria-label="${t('Filtrer les conversations')}">
    ${canArchive() ? `<span class="flabel" id="past-a">${t('À montrer')}</span><div class="seg sm" role="group" aria-labelledby="past-a">${[[0, t('Conversations')], [1, t('Archives')]].map(([v, l]) => `<button type="button" data-arc="${v}" aria-pressed="${!!v === arch}">${l}</button>`).join('')}</div>` : ''}
    <span class="flabel" id="past-n">${t('Nombre à afficher')}</span><div class="seg sm" role="group" aria-labelledby="past-n">${COUNTS.map((n) => `<button type="button" data-n="${n}" aria-pressed="${n === pref.n}">${n}</button>`).join('')}</div>
    <span class="flabel" id="past-p">${t('Projet')}</span>
    ${all.length > 6 ? `<label class="fpop-search">${ic('search', 18, 2)}<span class="sr">${t('Rechercher un projet')}</span><input type="search" placeholder="${t('Rechercher un projet')}…" autocomplete="off" spellcheck="false"></label>` : ''}
    <div class="fpop-list" role="listbox" aria-labelledby="past-p">${row('', ic('folder', 20, 2), t('Tous les projets'))}${row(FREE, ic('message', 20, 2), t('Sans projet'))}${all.map((p) => row(p.slug, projectIcon(p), p.name)).join('')}</div></div>`, (e) => {
    const b = e.target.closest('[data-n], [data-slug], [data-arc]');
    if (!b) return;
    const [k, v] = b.dataset.arc ? ['arc', b.dataset.arc === '1'] : b.dataset.n ? ['n', +b.dataset.n] : ['slug', b.dataset.slug];
    if (k === 'arc') showArchives(v); else set({ [k]: v });
    if (openPop === pop && place) pop._anchor = $(`#${place} [data-past]`) || pop._anchor; // le bouton vient d'être redessiné
    for (const x of $$(`[data-${k}]`, pop)) x.setAttribute(k !== 'slug' ? 'aria-pressed' : 'aria-selected', String(x === b));
  });
  if (!pop) return;
  const inp = $('input', pop);
  if (inp) inp.oninput = () => { const q = norm(inp.value.trim()); for (const o of $$('[data-slug]', pop)) o.hidden = !o.dataset.v.includes(q); };
}
document.addEventListener('click', (e) => { const b = e.target.closest?.('[data-past]'); if (b) open(b); });
