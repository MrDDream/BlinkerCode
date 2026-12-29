// Routeur : adresse → page.
import { esc } from '../load.js';
import { t } from '../i18n.js';
import { $, api, cleanups, routeGen, setCleanups, setRouteGen } from './core.js';
import { markNav, NAV, renderShell } from './shell.js';
import { closePop } from './menus.js';
import { viewDashboard } from './home.js';
import { viewProjects } from './projects.js';
import { viewProject } from './project.js';
import { viewNew } from './new.js';
import { viewAgents } from './sessions.js';
import { viewSkills } from './skills.js';
import { viewSchedules } from './schedules.js';
import { viewTerminal } from './terminal.js';
import { viewDeployments } from './deployments.js';
import { viewServer } from './server.js';
import { viewSettings } from './settings.js';
import { viewAccount } from './account.js';
import { viewUsage } from './usage.js';
import { viewVersus } from './versus.js';
import { viewSite } from './site.js';
import { viewDigest } from './digest.js';
import { viewWelcome } from './welcome.js';

/* ------------------------------------------------------------------ routeur */
const ROUTES = [
  [/^#\/?$/, viewDashboard],
  [/^#\/projets\/([^/?]+)(?:\/([a-z]+))?(?:\?(.*))?$/, viewProject],
  [/^#\/projets$/, viewProjects],
  [/^#\/nouveau$/, viewNew],
  [/^#\/skills$/, viewSkills],
  [/^#\/planifiees$/, viewSchedules],
  [/^#\/(?:agents|sessions)$/, viewAgents],
  [/^#\/terminal$/, viewTerminal],
  [/^#\/deploiements$/, viewDeployments],
  [/^#\/parametres$/, viewSettings],
  [/^#\/compte(?:\/(profil|securite|appareils))?$/, viewAccount],
  [/^#\/bienvenue(?:\/([a-z]+))?$/, viewWelcome],
  [/^#\/serveur$/, viewServer],
  [/^#\/utilisation$/, viewUsage],
  [/^#\/resume$/, viewDigest],
  [/^#\/comparer\/([0-9a-f]{10})$/, viewVersus],
  [/^#\/site\/([^/?]+)$/, viewSite],
];

// Première page après la connexion : l'assistant sur une installation neuve
export async function start() {
  const me = await api('GET', '/api/me');
  renderShell();
  if (me.setup && /^#?\/?$/.test(location.hash)) history.replaceState(null, '', '#/bienvenue');
  route();
}

export function route() {
  setRouteGen(routeGen + 1);
  cleanups.forEach((f) => { try { f(); } catch (_) { /* rien */ } });
  setCleanups([]);
  const hash = location.hash || '#/';
  markNav(hash);
  const main = $('#main');
  if (!main) return;
  closePop();
  main.onclick = main.onchange = main.oninput = main.onsubmit = null;
  main.className = 'main';
  delete main.dataset.tab;
  main.innerHTML = '<div class="skeleton"><span class="spin"></span></div>';
  window.scrollTo(0, 0);
  $('#content')?.scrollTo(0, 0);
  const mt = $('#mobar-t');
  if (mt) mt.textContent = NAV.find((n) => n[3].test(hash) && n[0] !== '#/')?.[2] || '';
  for (const [rx, view] of ROUTES) {
    const m = hash.match(rx);
    if (m) {
      Promise.resolve(view(main, ...m.slice(1).map((x) => (x === undefined ? x : decodeURIComponent(x))))).catch((e) => {
        if (e.status !== 401) main.innerHTML = `<div class="notice err">${esc(e.message)}</div>`;
      });
      return;
    }
  }
  main.innerHTML = `<div class="empty">${t('Page introuvable.')} <a href="#/">${t('Retour au tableau de bord')}</a></div>`;
}

/* Délégation d'événements : chaque vue fournit ses actions par data-act */
export function bind(root, acts) {
  root.onclick = (e) => {
    const el = e.target.closest('[data-act]');
    if (el && el.closest('.md')) return;  // contenu d'un projet : jamais d'action de l'appli
    if (el && root.contains(el) && Object.hasOwn(acts, el.dataset.act) && el.tagName !== 'INPUT' && el.tagName !== 'SELECT') {
      acts[el.dataset.act](el, e);
    }
  };
  // Cases à cocher et listes : l’action part sur « change » (pas sur le clic)
  root.onchange = (e) => {
    const el = e.target;
    if ((el.tagName === 'INPUT' || el.tagName === 'SELECT') && !el.closest('.md') && el.dataset.act && Object.hasOwn(acts, el.dataset.act)) acts[el.dataset.act](el, e);
  };
}
