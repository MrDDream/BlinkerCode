// Toutes les comparaisons entre IA.
import { t } from '../i18n.js';
import { $, api, every, ic, isStale, routeGen, setHTML } from './core.js';
import { availableAgents, loadAgents } from './agents.js';
import { FREE, pageHeader } from './common.js';
import { pickProject } from './menus.js';
import { bind } from './router.js';
import { versusDialog } from './versus.js';
import { versusRow } from './desk-parts.js';
import { loadProjIndex, projIndex } from './shell.js';

export async function viewCompares(main) {
  const g = routeGen;
  await Promise.all([loadAgents(), loadProjIndex()]);
  if (isStale(g)) return;
  main.innerHTML = `${pageHeader(t('Comparaisons'), t('Plusieurs IA traitent la même demande, chacune dans sa copie. Tu gardes le résultat que tu préfères.'), availableAgents().length > 1 ? `<button type="button" class="btn primary" data-act="new" aria-haspopup="menu">${ic('plus', 18, 2)}${t('Comparer')}</button>` : '')}
    <section class="card dep-list" id="vsl"><div class="skeleton"><span class="spin"></span></div></section>`;
  bind(main, { new: (el) => pickProject(el, [...projIndex.values()].filter((p) => p.slug !== FREE && p.git), '', (slug) => versusDialog(slug)) });
  const load = async () => {
    const l = await api('GET', '/api/versus');
    if (!isStale(g)) setHTML($('#vsl'), l.map((c) => versusRow(c, true)).join('') || `<div class="empty stack" style="align-items:center;gap:14px">${ic('columns', 40, 1.6)}<b>${t('Aucune comparaison pour l’instant.')}</b></div>`);
  };
  await load();
  every(5000, () => load().catch(() => {}));
}
