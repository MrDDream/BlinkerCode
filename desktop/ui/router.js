// Routeur du client de bureau : adresse → page. Même forme que celui du web, dont les autres modules se servent.
import { esc } from '../load.js';
import { t } from '../i18n.js';
import { $, api, cleanups, routeGen, setCleanups, setRouteGen } from './core.js';
import { app } from './desk.js';
import { markNav, renderShell } from './shell.js';
import { closePop } from './menus.js';
import { viewHome } from './desk-home.js';
import { viewLive, viewPast } from './desk-chat.js';
import { viewApp, viewMe, viewServerSettings } from './desk-admin.js';
import { viewCompares } from './desk-compare.js';
import { viewDeploys } from './desk-deploys.js';
import { viewDeployments } from './deployments.js';
import { viewProject as viewFull } from './project.js';
import { can, loadRights } from './rights.js';
import { viewServer } from './server.js';
import { viewTerminal } from './terminal.js';
import { viewWelcome } from './welcome.js';
import { viewNew, viewProject } from './desk-projects.js';
import { viewUsage } from './desk-usage.js';
import { viewDigest } from './digest.js';
import { viewAgents } from './sessions.js';
import { viewProjects } from './projects.js';
import { viewSchedules } from './schedules.js';
import { viewSkills } from './skills.js';
import { viewVersus } from './versus.js';

const ROUTES = [
  [/^#\/?$/, viewHome],
  [/^#\/projets\/([^/?]+)\/claude(?:\?(.*))?$/, viewLive],
  [/^#\/conversation\/([^/?]+)\/([\w-]+)(?:\?agent=([a-z]+))?$/, viewPast],
  [/^#\/projets$/, viewProjects],
  [/^#\/nouveau$/, viewNew],
  [/^#\/projets\/([^/?]+)(?:\/(fichiers|git|site|versions|deploiement|reglages))?(?:\?(.*))?$/, (main, ...a) => (can('edit') ? viewFull : viewProject)(main, ...a)],
  [/^#\/planifiees$/, viewSchedules],
  [/^#\/skills$/, viewSkills],
  [/^#\/agents$/, viewAgents],
  [/^#\/deploiements$/, (main) => (can('deploy') ? viewDeployments : viewDeploys)(main)],
  [/^#\/utilisation$/, viewUsage],
  [/^#\/comparaisons$/, viewCompares],
  [/^#\/comparer\/([0-9a-f]{10})$/, viewVersus],
  [/^#\/resume$/, viewDigest],
  [/^#\/parametres$/, viewApp],
  [/^#\/parametres\/serveur$/, viewServerSettings, 'settings'],
  [/^#\/compte\/(securite|appareils)$/, viewMe, 'settings'],
  [/^#\/bienvenue(?:\/([a-z]+))?$/, viewWelcome, 'settings'],
  [/^#\/serveur$/, viewServer, 'edit'],
  [/^#\/terminal$/, viewTerminal, 'terminal'],
];

export async function start() {
  // Les droits décident des pages : attendus un instant, puis repris dès qu'ils arrivent
  await Promise.race([loadRights(), new Promise((ok) => setTimeout(ok, 1500))]);
  renderShell();
  // Serveur neuf, sans interface web : c'est d'ici qu'il se configure
  if (can('settings') && /^#?\/?$/.test(location.hash)) { try { if ((await api('GET', '/api/me')).setup) history.replaceState(null, '', '#/bienvenue'); } catch (_) { /* accueil */ } }
  route();
}
// Droits changés : la page à l'écran en dépend peut-être
document.addEventListener('desk-rights', () => { if (/^#\/(parametres|compte|serveur|terminal|deploiements|planifiees|bienvenue|projets\/[^/?]+(?!\/claude)(\/|$))/.test(location.hash) && !document.querySelector('dialog[open]')) route(); });

// Fenêtre d'une seule conversation : toute autre page s'ouvre dans la grande
const SOLO = 'solo' in document.documentElement.dataset, TALK = /^#\/(projets\/[^/?]+\/claude|conversation\/)/;
let stay = location.hash;
export function route() {
  if (!$('#main')) return;
  if (SOLO && !TALK.test(location.hash)) {
    if (location.hash !== stay) { app('POST', 'show', { page: location.hash || '#/' }).catch(() => {}); history.replaceState(null, '', stay); }
    return;
  }
  stay = location.hash;
  setRouteGen(routeGen + 1);
  cleanups.forEach((f) => { try { f(); } catch (_) { /* rien */ } });
  setCleanups([]);
  const hash = location.hash || '#/', main = $('#main');
  markNav(hash);
  closePop();
  main.onclick = main.onchange = main.oninput = main.onsubmit = null;
  main.className = 'main';
  main.innerHTML = '<div class="skeleton"><span class="spin"></span></div>';
  $('#content').scrollTo(0, 0);
  for (const [rx, view, right] of ROUTES) {
    const m = hash.match(rx);
    if (!m) continue;
    if (right && !can(right)) { main.innerHTML = `<div class="empty">${t('Ce PC n’a pas ce droit en ce moment.')} <a href="#/parametres">${t('Paramètres')}</a></div>`; return; }
    let args;
    try { args = m.slice(1).map((x) => (x === undefined ? x : decodeURIComponent(x))); } catch (_) { break; }
    Promise.resolve(view(main, ...args)).catch((e) => { if (e.status !== 401) main.innerHTML = `<div class="notice err">${esc(e.message)}</div>`; });
    return;
  }
  main.innerHTML = `<div class="empty">${t('Page introuvable.')} <a href="#/">${t('Retour au tableau de bord')}</a></div>`;
}
window.addEventListener('hashchange', route);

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
