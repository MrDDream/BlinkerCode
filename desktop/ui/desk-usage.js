// Utilisation, en deux onglets : les limites de chaque IA, et les jetons des derniers mois (la page du web, ui/usage.js).
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, ago, api, every, isStale, routeGen, setHTML } from './core.js';
import { availableAgents, loadAgents } from './agents.js';
import { pageHeader, resetText, usageBar } from './common.js';
import { named, tabs, viewTokens } from './usage.js';
import { bind } from './router.js';

let part = ''; // onglet retenu tant que l'application est ouverte

export async function viewUsage(main) {
  const g = routeGen;
  await loadAgents();
  if (isStale(g)) return;
  const list = availableAgents(), got = new Map();
  main.innerHTML = `${pageHeader(t('Utilisation'))}<div class="du-tabs"></div><div class="du-grid" id="du"></div><section class="du-tokens" id="du-tokens"></section>`;
  const draw = () => setHTML($('#du'), list.map((a) => {
    const u = got.get(a);
    return `<section class="card desk-set"><div class="desk-line"><h2>${named(a, 28)}</h2><span class="muted">${esc(u?.plan || '')}</span></div>
      ${!u ? '<div class="skeleton"><span class="spin"></span></div>' : u.limits?.length ? u.limits.map((l) => usageBar(l.label, l.used, resetText(l.resets_at))).join('') : `<p class="muted">${esc(u.error || t('Cette IA ne donne pas ses limites pour l’instant.'))}</p>`}
      ${u?.updated ? `<span class="small muted">${t('Mis à jour {ago}', { ago: ago(u.updated) })}</span>` : ''}</section>`;
  }).join('') || `<div class="empty">${t('Aucune IA n’est installée sur le serveur.')}</div>`);
  const load = () => Promise.all(list.map(async (a) => { try { got.set(a, await api('GET', `/api/agents/${a}/usage`)); } catch (e) { if (!got.get(a)?.limits) got.set(a, { error: e.message }); } if (!isStale(g)) draw(); }));
  draw();
  load();
  every(60000, load);
  const box = $('#du-tokens');
  let asked = false;
  const show = () => {
    setHTML($('.du-tabs', main), tabs([['', t('Limites')], ['h', t('Historique')]], part, t('Utilisation'), 'du'));
    $('#du').hidden = part === 'h';
    box.hidden = part !== 'h';
    if (part === 'h' && !asked) { asked = true; tokens(); } // demandé à la première ouverture : le graphique prend la largeur affichée
  };
  bind($('.du-tabs', main), { du: (el) => { part = el.dataset.t; show(); $(`.du-tabs [data-t="${part}"]`, main).focus(); } });
  // Serveur plus ancien : il ne donne pas encore cet historique à un appareil
  async function tokens() {
    try {
      const done = viewTokens(box), h = $('h1', box); // une seule page, un seul titre principal
      h.outerHTML = `<h2>${h.innerHTML}</h2>`;
      await done;
    } catch (e) {
      if (isStale(g)) return;
      box.innerHTML = `<div class="notice">${e.status === 404 ? t('Ton serveur ne donne pas encore l’historique des jetons à cette application : mets BlinkerCode à jour.') : esc(e.message)}</div>`;
    }
  }
  show();
}
