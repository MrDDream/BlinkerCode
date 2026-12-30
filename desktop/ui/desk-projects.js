// Page d'un projet, et création. La liste est celle du web (projects.js).
import { t, tp } from '../i18n.js';
import { esc } from '../load.js';
import { onLive } from '../live.js';
import { $, $$, api, enc, fail, ic, isStale, onLeave, routeGen, setHTML, toast, webUrl } from './core.js';
import { availableAgents, deployStatus, loadAgents } from './agents.js';
import { facets, pageHeader, projectIcon } from './common.js';
import { menu } from './menus.js';
import { bind } from './router.js';
import { versusDialog } from './versus.js';
import { app } from './desk.js';
import { appDialog } from './desk-deploys.js';
import { startNew } from './desk-home.js';
import { mountParts } from './desk-panel.js';
import { loadProjIndex, projIndex, talksOf } from './shell.js';

/** Application en ligne et conversations d'un projet. */
export function talksHtml(slug) {
  const x = projIndex.get(slug) || {}, d = deployStatus(x.app);
  return `${facets(x)}${x.app ? `<button type="button" class="ag-row dpj-app" data-act="app"><span class="dot ${d.dot}"></span><span class="two"><span class="ellipsis">${esc(x.app.name || t('Application'))}</span><span class="sub">${esc(d.short)}</span></span>${ic('chevron', 18, 2)}</button>` : ''}
      ${talksOf(slug) || `<div class="empty stack" style="align-items:center">${ic('message', 36, 1.6)}<b>${t('Aucune conversation dans ce projet.')}</b><button type="button" class="btn" data-act="new">${t('Nouvelle conversation')}</button></div>`}`;
}

export async function viewProject(main, slug, tab) {
  const g = routeGen;
  await Promise.all([loadAgents(), projIndex.has(slug) ? 0 : loadProjIndex(true)]);
  if (isStale(g)) return;
  const p = projIndex.get(slug);
  if (!p) { main.innerHTML = `<div class="empty">${t('Projet introuvable.')} <a href="#/projets">${t('Tous les projets')}</a></div>`; return; }
  const git = webUrl(String(p.remote || '').replace(/^git@([^:]+):/, 'https://$1/').replace(/\.git$/, ''));
  main.className = 'main desk-project';
  main.innerHTML = `<header class="pbar">${projectIcon(p)}<div class="pbar-t"><h1 class="ellipsis" title="${esc(p.description || p.name)}">${esc(p.name)}</h1><div class="pbar-s" id="psub"></div></div><div class="ptabs dp-tabs" role="tablist" aria-label="${esc(p.name)}"></div><span class="grow"></span>
      <span class="row nowrap" style="gap:4px"><button type="button" class="btn icon" data-act="new" aria-label="${t('Nouvelle conversation')}" title="${t('Nouvelle conversation')}">${ic('plus', 20, 2)}</button><button type="button" class="btn icon" data-act="more" aria-haspopup="menu" aria-label="${t('Autres actions')}" title="${t('Autres actions')}">${ic('dotsV', 20, 2)}</button></span></header>
    <div class="dpj-body"><section class="dpj-home"></section><div class="dpj-parts" hidden></div></div>`;
  const home = $('.dpj-home', main), bar = $('.dp-tabs', main), box = $('.dpj-parts', main);
  const top = (x = projIndex.get(slug) || p, d = deployStatus(x.app)) => {
    setHTML($('#psub'), `${x.git?.branch ? `<span class="row nowrap">${ic('branch', 14, 2)}<span class="ellipsis">${esc(x.git.branch)}</span></span>` : ''}${x.app ? `<span class="row nowrap"><span class="dot ${d.dot}"></span>${esc(d.short)}</span>` : ''}`);
    const n = x.git?.changes || 0, b = $('[data-id=git]', bar);
    let badge = b && $('.badge', b);
    if (b && n && !badge) { badge = document.createElement('span'); badge.className = 'badge'; b.append(badge); }
    if (badge) { badge.hidden = !n; badge.textContent = n; }
  };
  const talks = () => { top(); setHTML(home, talksHtml(slug)); };
  // « Conversations » est un onglet de plus, devant ceux du panneau
  const mark = (id) => {
    home.hidden = !!id; box.hidden = !id;
    const b = $('[data-act=talks]', bar), h = `#/projets/${enc(slug)}${id ? `/${id}` : ''}`;
    if (b) { b.setAttribute('aria-selected', String(!id)); b.tabIndex = id ? -1 : 0; }
    if (!id) { for (const x of $$('[data-p=tab]', bar)) { x.setAttribute('aria-selected', 'false'); x.tabIndex = -1; } talks(); }
    if (location.hash !== h) history.replaceState(null, '', h); // pas une nouvelle page : les onglets gardent leur état
  };
  const parts = mountParts(bar, box, slug, {}, tab, mark);
  bar.insertAdjacentHTML('afterbegin', `<button type="button" role="tab" data-act="talks" title="${t('Conversations')}">${ic('message', 18, 2)}<span>${t('Conversations')}</span></button>`);
  mark(tab || '');
  bind(main, {
    new: () => startNew({ slug }),
    talks: () => mark(''),
    app: () => { const a = projIndex.get(slug)?.app; if (a) appDialog(a); },
    more: (el) => menu(el, [
      availableAgents().length > 1 && p.git && { label: t('Comparer plusieurs IA'), icon: 'columns', run: () => versusDialog(slug) },
      git && { label: t('Ouvrir le dépôt'), icon: 'external', run: () => app('POST', 'browse', { url: git }).catch(fail) },
      { label: t('Tous les projets'), icon: 'folder', run: () => { location.hash = '#/projets'; } }]),
  });
  const redo = () => { if (home.hidden) top(); else talks(); };
  onLeave(onLive(redo));
  for (const n of ['desk-history', 'desk-projects']) document.addEventListener(n, redo);
  onLeave(() => { for (const n of ['desk-history', 'desk-projects']) document.removeEventListener(n, redo); parts.stop(); });
  top();
}

export async function viewNew(main) {
  main.innerHTML = `<div class="narrow">${pageHeader(t('Nouveau projet'), t('Un dossier vide ou un dépôt Git existant, sur ton serveur.'), `<a class="btn icon" href="#/projets" aria-label="${t('Annuler')}">${ic('x', 22, 2)}</a>`)}
    <form id="np" class="card desk-set"><div class="seg" role="group" aria-label="${t('Point de départ')}">${[['vide', t('Dossier vide'), 'folderPlus'], ['git', t('Dépôt Git'), 'branch']].map(([v, l, i], n) => `<button type="button" class="ico" data-act="src" data-v="${v}" aria-pressed="${!n}">${ic(i, 18, 2)}${l}</button>`).join('')}</div>
      <label class="field" id="np-git" hidden><span>${t('Adresse du dépôt')}</span><input name="repo" class="mono" placeholder="https://github.com/…" autocomplete="off" spellcheck="false" maxlength="400"><span class="hint">${t('https://… ou git@… Un dépôt privé demande que son compte soit déjà relié sur le serveur.')}</span></label>
      <label class="field"><span>${t('Nom du projet')}</span><input name="name" required maxlength="80" autocomplete="off" placeholder="${t('Mon nouveau projet')}"></label>
      <label class="field"><span>${t('À quoi sert-il ?')}</span><textarea name="description" rows="3" maxlength="2000" placeholder="${t('Les technos, le but, ce que les agents doivent savoir')}"></textarea></label>
      <div class="row" style="justify-content:flex-end;gap:8px"><a class="btn ghost" href="#/projets">${t('Annuler')}</a><button class="btn primary">${t('Créer le projet')}</button></div></form></div>`;
  const f = $('#np');
  let source = 'vide', named = false;
  f.name.oninput = () => { named = !!f.name.value; };
  // Le nom du dépôt sert de nom au projet, tant qu'on n'en a pas écrit un
  f.repo.oninput = () => { if (!named) f.elements.name.value = f.repo.value.trim().replace(/\/+$/, '').split(/[/:]/).pop().replace(/\.git$/, ''); };
  bind(main, { src: (el) => { source = el.dataset.v; $('#np-git').hidden = source !== 'git'; for (const b of f.querySelectorAll('[data-act=src]')) b.setAttribute('aria-pressed', String(b === el)); (source === 'git' ? f.repo : f.elements.name).focus(); } });
  main.onsubmit = async (e) => {
    e.preventDefault();
    const b = $('.primary', f), g = routeGen;
    b.disabled = true;
    setHTML(b, `<span class="spin"></span>${source === 'git' ? t('Copie du dépôt…') : t('Création…')}`);
    try {
      const p = await api('POST', '/api/projects', { name: f.elements.name.value, description: f.description.value, source, repo: f.repo.value.trim() });
      await loadProjIndex(true);
      toast(t('Projet créé'));
      if (!isStale(g)) location.hash = `#/projets/${enc(p.slug)}`;
    } catch (err) { fail(err); if (b.isConnected) { b.disabled = false; setHTML(b, t('Créer le projet')); } }
  };
  f.elements.name.focus();
}
