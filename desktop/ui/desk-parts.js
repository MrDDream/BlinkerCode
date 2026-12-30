// Ce que la page d'un projet et le panneau de droite d'une conversation ont en commun : fichiers, Git, aperçu du site, versions.
// Chaque partie s'installe dans `root` et rend { refresh, stop }. Seulement ce qu'un appareil a le droit de faire (mobile_routes.py).
import { t, tp } from '../i18n.js';
import { esc } from '../load.js';
import { renderDiff } from '../diff.js';
import { isMarkdown, renderMarkdown } from '../md.js';
import { $, $$, ago, api, confirmBox, enc, fail, fmtBytes, ic, setHTML, toast } from './core.js';
import { agentLogo, agentShort, agentsInfo, availableAgents } from './agents.js';
import { brQ } from './common.js';
import { copyText, menu } from './menus.js';
import { pointsDialog } from './points.js';
import { highlight } from './project-files.js';
import { versusDialog } from './versus.js';
import { app } from './desk.js';

const SPIN = '<div class="skeleton"><span class="spin"></span></div>';
/** Clics des boutons « data-p » de `root`. Arrêtés là : la page autour a ses propres actions. */
export function onPress(root, acts) {
  root.addEventListener('click', (e) => {
    const el = e.target.closest('[data-p]');
    if (!el || !root.contains(el) || el.disabled || el.closest('.md') || !Object.hasOwn(acts, el.dataset.p)) return;
    e.stopPropagation();
    acts[el.dataset.p](el, e);
  });
}
const btn = (p, icon, label, more = '') => `<button type="button" class="btn icon sm" data-p="${p}" aria-label="${label}" title="${label}" ${more}>${ic(icon, 18, 2)}</button>`;
/** `off` : ce qui est dit quand le réglage du serveur l'interdit aux appareils reliés. */
const why = (e, off = '') => `<div class="empty stack part-why">${ic(e.status === 403 ? 'lock' : 'x', 30, 1.8)}<span>${e.status === 403 && off ? off : esc(e.message)}</span><button type="button" class="btn" data-p="again">${t('Réessayer')}</button></div>`;
const swap = (l, v, on) => `<button type="button" data-p="view" data-v="${v}" aria-pressed="${on}">${l}</button>`;

/* ------------------------------------------------------------------ fichiers */
const IMG = /\.(png|jpe?g|gif|webp|avif|ico|svg|bmp)$/i;
function mountFiles(root, slug, { insert } = {}) {
  const P = `/api/projects/${enc(slug)}`, dirs = new Map(), open = new Set();
  let sel = '', gen = 0, source = false, gone = false, error = null, text = '';
  root.classList.add('pfiles2');
  root.innerHTML = `<div class="pf-list"><div class="part-bar"><span class="grow ellipsis small muted" data-n></span>${btn('again', 'refresh', t('Actualiser'))}</div><ul class="tree" role="tree" aria-label="${t('Fichiers')}"></ul></div><div class="pf-view" aria-live="polite"></div>`;
  const tree = $('.tree', root), view = $('.pf-view', root);
  const url = (p) => `${P}/file?path=${enc(p)}&raw=1`;
  const load = async (path) => { const d = await api('GET', `${P}/tree?path=${enc(path)}`); if (!gone) dirs.set(path, d); };
  const rows = (path, depth) => {
    const d = dirs.get(path);
    if (!d) return `<li class="small muted" style="padding-left:${16 + depth * 16}px">…</li>`;
    return d.entries.map((e) => `<li role="none"><button type="button" role="treeitem" data-p="${e.dir ? 'dir' : 'file'}" data-path="${esc(e.path)}" ${e.dir ? `aria-expanded="${open.has(e.path)}"` : `aria-selected="${e.path === sel}"`} style="padding-left:${12 + depth * 16}px" ${e.locked && e.dir ? 'disabled' : ''} title="${esc(e.name)}">
      <span class="pf-c">${e.dir ? ic(open.has(e.path) ? 'chevronDown' : 'chevron', 14, 2) : ''}</span>${ic(e.locked ? 'lock' : e.dir ? 'folder' : IMG.test(e.name) ? 'image' : 'file', 17, 2)}<span class="name">${esc(e.name)}</span>${e.dir || e.locked ? '' : `<span class="small muted">${fmtBytes(e.size)}</span>`}</button></li>${e.dir && open.has(e.path) ? rows(e.path, depth + 1) : ''}`).join('')
      + (d.more ? `<li class="small muted" style="padding-left:${16 + depth * 16}px">${tp(d.more, '{n} élément de plus, non affiché', '{n} éléments de plus, non affichés')}</li>` : '')
      + (d.entries.length ? '' : `<li class="small muted" style="padding-left:${16 + depth * 16}px">${t('Dossier vide')}</li>`);
  };
  const draw = () => {
    if (gone) return;
    root.classList.toggle('blocked', !!error);
    if (error) { setHTML(view, why(error, t('Ce PC n’a pas le droit de lire les fichiers. Donne-le-lui sur le serveur : Mon compte › Appareils.'))); return; }
    setHTML(tree, rows('', 0));
    const n = dirs.get('')?.entries.length;
    setHTML($('[data-n]', root), n === undefined ? '' : tp(n, '{n} élément à la racine', '{n} éléments à la racine'));
  };
  const empty = () => setHTML(view, `<div class="empty">${t('Choisis un fichier pour le lire.')}</div>`);
  const refresh = async () => {
    error = null;
    try { await load(''); await Promise.all([...open].map((p) => load(p).catch(() => { open.delete(p); dirs.delete(p); }))); } catch (e) { error = e; }
    if (error || !view.childElementCount || $('.part-why', view)) { view._h = null; if (!error) empty(); }
    draw();
  };
  async function show(path) {
    const my = ++gen, name = path.split('/').pop();
    sel = path;
    root.classList.add('reading');
    draw();
    const head = (sub, tools = '') => `<div class="part-bar"><button type="button" class="btn icon sm pf-back" data-p="back" aria-label="${t('Retour à la liste')}" title="${t('Retour à la liste')}">${ic('arrowLeft', 18, 2)}</button><span class="two grow"><b class="ellipsis" title="${esc(path)}">${esc(name)}</b><span class="sub ellipsis">${esc(sub)}</span></span>${tools}
      ${insert ? btn('insert', 'message', t('Ajouter au message')) : ''}<a class="btn icon sm" href="${esc(url(path))}" download="${esc(name)}" aria-label="${t('Télécharger')}" title="${t('Télécharger')}">${ic('download', 18, 2)}</a></div>`;
    setHTML(view, `${head(path)}${SPIN}`);
    let f;
    try { f = await api('GET', `${P}/file?path=${enc(path)}`); } catch (e) { if (my === gen && !gone) setHTML(view, `<div class="part-bar">${btn('back', 'arrowLeft', t('Retour à la liste'))}<b class="ellipsis grow">${esc(name)}</b></div><div class="empty stack part-why">${ic('lock', 30, 1.8)}<span>${esc(e.message)}</span></div>`); return; }
    if (my !== gen || gone) return;
    text = f.text;
    const md = isMarkdown(path), sub = `${path.includes('/') ? `${path.slice(0, path.lastIndexOf('/'))} · ` : ''}${fmtBytes(f.size)}`;
    const tools = `${md ? `<div class="seg sm" role="group" aria-label="${t('Affichage')}">${swap(t('Rendu'), '', !source)}${swap(t('Source'), '1', source)}</div>` : ''}${f.binary || !text ? '' : btn('copy', 'copy', t('Copier'))}`;
    let body;
    if (IMG.test(name)) body = `<div class="pf-img"><img src="${esc(url(path))}" alt="${esc(name)}"></div>`;
    else if (f.binary) body = `<div class="empty">${t('Ce fichier ne s’affiche pas ici. Tu peux le télécharger.')}</div>`;
    else if (!text) body = `<div class="empty">${t('Fichier vide')}</div>`;
    else if (md && !source) body = `<div class="md pf-md">${await renderMarkdown(text, { base: P, path }).catch(() => `<pre class="code">${highlight(path, text)}</pre>`)}</div>`;
    else body = `<pre class="code" tabindex="0">${highlight(path, text)}</pre>`;
    if (my !== gen || gone) return;
    setHTML(view, `${head(sub, tools)}${f.truncated ? `<div class="notice">${t('Fichier trop long : seul le début est affiché. Le téléchargement donne le fichier entier.')}</div>` : ''}<div class="pf-body">${body}</div>`);
  }
  onPress(root, {
    again: refresh,
    back: () => { sel = ''; gen++; root.classList.remove('reading'); empty(); draw(); $(`[role=treeitem]`, tree)?.focus(); },
    dir: async (el) => {
      const p = el.dataset.path;
      if (open.has(p)) open.delete(p); else { open.add(p); draw(); try { await load(p); } catch (e) { open.delete(p); fail(e); } }
      draw();
      $$('[role=treeitem]', tree).find((x) => x.dataset.path === p)?.focus();
    },
    file: (el) => show(el.dataset.path),
    view: (el) => { source = !!el.dataset.v; show(sel); },
    copy: () => copyText(text, t('Contenu copié')),
    insert: () => insert(sel),
  });
  // Lien relatif d'un document du projet : ouvert ici
  root.addEventListener('click', (e) => {
    const a = e.target.closest('.pf-md a[href]'), href = a?.getAttribute('href') || '';
    if (!a || /^([a-z][\w+.-]*:|\/\/|#)/i.test(href)) return;
    e.preventDefault(); e.stopPropagation();
    const u = new URL(href, `http://x/${href.startsWith('/') ? '' : sel.split('/').map(enc).join('/')}`);
    try { const p = decodeURIComponent(u.pathname.slice(1)); if (p) show(p.replace(/\/$/, '')); } catch (_) { /* adresse mal écrite */ }
  });
  // Flèches dans l'arbre
  tree.addEventListener('keydown', (e) => {
    const all = $$('[role=treeitem]:not(:disabled)', tree), i = all.indexOf(document.activeElement), el = all[i];
    if (!el) return;
    const to = { ArrowDown: all[i + 1], ArrowUp: all[i - 1], Home: all[0], End: all.at(-1) }[e.key];
    if (to) { e.preventDefault(); to.focus(); } else if ((e.key === 'ArrowRight' && el.getAttribute('aria-expanded') === 'false') || (e.key === 'ArrowLeft' && el.getAttribute('aria-expanded') === 'true')) { e.preventDefault(); el.click(); }
  });
  setHTML(tree, SPIN);
  refresh();
  return { refresh, stop: () => { gone = true; } };
}

/* ----------------------------------------------------------------------- Git */
const syncText = (g) => (!g.remote ? '' : !g.upstream ? t('branche pas encore poussée') : [g.behind && t('{n} à récupérer', { n: g.behind }), g.ahead && t('{n} à pousser', { n: g.ahead })].filter(Boolean).join(' · ') || t('à jour'));
const drafts = new Map(); // message de commit en cours d'écriture, par projet
function mountGit(root, slug, { branch } = {}) {
  const P = `/api/projects/${enc(slug)}`, off = new Set(), diffs = new Map();
  let g = null, error = null, at = '', gone = false, busy = false, mode = 'unified';
  try { mode = localStorage.getItem('blinkercode.diff') || 'unified'; } catch (_) { /* défaut */ }
  root.classList.add('pgit');
  const list = () => g.changes.filter((c) => !off.has(c.path));
  const diffHtml = () => (!at ? `<div class="empty">${t('Choisis un fichier pour voir ses changements.')}</div>` : `<div class="part-bar"><button type="button" class="btn icon sm pf-back" data-p="diff" data-path="${esc(at)}" aria-label="${t('Fermer le fichier')}" title="${t('Fermer le fichier')}">${ic('arrowLeft', 18, 2)}</button><span class="mono ellipsis grow" title="${esc(at)}">${esc(at)}</span>
      <div class="seg sm" role="group" aria-label="${t('Affichage du diff')}">${swap(t('Unifié'), 'unified', mode === 'unified')}${swap(t('Côte à côte'), 'split', mode === 'split')}</div></div>
      <div class="diffview" tabindex="0">${diffs.has(at) ? renderDiff(diffs.get(at), mode, { showNames: false }) || `<div class="empty small">${t('(pas de différence affichable)')}</div>` : SPIN}</div>`);
  function draw() {
    if (gone) return;
    if (error) { setHTML(root, why(error)); return; }
    if (!g) { setHTML(root, SPIN); return; }
    if (!g.repo) { setHTML(root, `<div class="empty stack part-why">${ic('branch', 30, 1.8)}<span>${t('Ce dossier n’est pas un dépôt Git.')}</span></div>`); return; }
    const n = list().length, all = g.changes.length, agent = agentsInfo?.default_agent || 'claude', keep = $('.diffview', root)?.scrollTop || 0;
    const el = document.activeElement, was = root.contains(el) ? el.dataset?.p && [el.dataset.p, el.dataset.path] : null, typing = el?.matches?.('.pg-msg');
    root.classList.toggle('reading', !!at);
    const html = `<div class="pf-list">
        <div class="part-bar"><span class="pill">${ic('branch', 14, 2)}<span class="mono ellipsis">${esc(g.branch)}</span></span><span class="small muted ellipsis grow">${esc(syncText(g))}</span>${btn('again', 'refresh', t('Actualiser'))}</div>
        ${branch ? `<div class="notice">${t('Cette conversation travaille sur la branche {branch}, dans sa propre copie. Ici, c’est le dossier principal du projet.', { branch: esc(branch) })}</div>` : ''}
        ${all ? `<div class="git-files">${all > 1 ? `<label class="git-all small"><input type="checkbox" class="chk" data-all ${n === all ? 'checked' : ''}>${t('{n} sur {total} dans le commit', { n, total: all })}</label>` : ''}
          ${g.changes.map((c) => `<div class="change-row"><input type="checkbox" class="chk" data-path="${esc(c.path)}" aria-label="${t('Inclure {path}', { path: esc(c.path) })}" ${off.has(c.path) ? '' : 'checked'}>
            <button type="button" class="change" data-p="diff" data-path="${esc(c.path)}" aria-pressed="${c.path === at}" title="${esc(c.path)}"><span class="k ${c.kind === 'A' ? 'c-ok' : c.kind === 'D' ? 'c-err' : 'c-warn'}">${esc(c.kind)}</span><span class="p">${esc(c.path)}</span>
            <span class="nowrap"><span class="c-ok">+${c.add}</span>${c.del ? ` <span class="c-err">−${c.del}</span>` : ''}</span></button></div>`).join('')}</div>
        <form class="git-commit stack"><label class="field"><span>${t('Message du commit')}</span><textarea class="pg-msg" rows="3" placeholder="${t('Décris les changements')}"></textarea></label>
          <button type="button" class="btn ghost sm" style="align-self:flex-start" data-p="suggest">${agentLogo(agent, 16)}${t('Rédiger avec {agent}', { agent: agentShort(agent) })}</button>
          <button type="button" class="btn primary" data-p="commit" data-push="${g.remote ? 1 : ''}" ${n && !busy ? '' : 'disabled'}>${g.remote ? t('Valider et pousser') : t('Valider le commit')}${n < all ? ` · ${tp(n, '{n} fichier', '{n} fichiers')}` : ''}</button>
          ${g.remote ? `<button type="button" class="btn" data-p="commit" ${n && !busy ? '' : 'disabled'}>${t('Valider sans pousser')}</button>` : ''}</form>`
    : `<div class="empty-ok small">${ic('check', 16, 2)}${t('Aucune modification en attente.')}</div>`}
        ${g.log.length ? `<h3 class="part-h">${t('Derniers commits')}</h3><div class="pg-log">${g.log.map((c) => `<div class="commit-row"><span class="commit-m">${esc(c.msg)}</span><span class="small muted">${ago(+c.when)} · <span class="mono">${esc(c.hash)}</span></span></div>`).join('')}</div>` : ''}
      </div>${all ? `<div class="pf-view">${diffHtml()}</div>` : ''}`;
    if (root._h === html) return;
    setHTML(root, html);
    const msg = $('.pg-msg', root);
    if (msg) { msg.value = drafts.get(slug) || ''; if (typing) msg.focus(); }
    if ($('.diffview', root)) $('.diffview', root).scrollTop = keep;
    if (was && !typing) $$(`[data-p="${was[0]}"]`, root).find((x) => x.dataset.path === was[1])?.focus({ preventScroll: true });
  }
  const refresh = async () => {
    if (busy) return;
    try { g = await api('GET', `${P}/git`); error = null; } catch (e) { error = e; }
    if (gone) return;
    if (g?.repo) {
      const now = new Set(g.changes.map((c) => c.path));
      for (const p of [...off]) if (!now.has(p)) off.delete(p);
      if (at && !now.has(at)) at = '';
      if (at) read(at);
    }
    draw();
  };
  async function read(path) {
    let d;
    try { d = (await api('GET', `${P}/git/diff?path=${enc(path)}`)).diff || ''; } catch (e) { d = ''; fail(e); }
    if (gone || diffs.get(path) === d) return;
    diffs.set(path, d);
    if (path === at) draw();
  }
  root.addEventListener('input', (e) => { if (e.target.matches('.pg-msg')) drafts.set(slug, e.target.value); });
  root.addEventListener('submit', (e) => { e.preventDefault(); e.stopPropagation(); });
  root.addEventListener('change', (e) => {
    const c = e.target;
    if (c.type !== 'checkbox') return;
    e.stopPropagation();
    if (c.dataset.all !== undefined) { if (c.checked) off.clear(); else for (const x of g.changes) off.add(x.path); } else if (c.checked) off.delete(c.dataset.path); else off.add(c.dataset.path);
    draw();
    (c.dataset.all !== undefined ? $('[data-all]', root) : $$('.chk[data-path]', root).find((x) => x.dataset.path === c.dataset.path))?.focus();
  });
  onPress(root, {
    again: refresh,
    diff: (el) => { at = at === el.dataset.path ? '' : el.dataset.path; draw(); if (at) read(at); },
    view: (el) => { mode = el.dataset.v; try { localStorage.setItem('blinkercode.diff', mode); } catch (_) { /* rien */ } draw(); },
    suggest: async (el) => {
      el.disabled = true;
      setHTML(el, `<span class="spin"></span>${t('{agent} rédige…', { agent: agentShort(agentsInfo?.default_agent) })}`);
      try { drafts.set(slug, (await api('POST', `${P}/git/suggest`)).message); } catch (e) { fail(e); }
      root._h = null; draw();
    },
    commit: async (el) => {
      const message = (drafts.get(slug) || '').trim(), push = el.dataset.push === '1', paths = list().map((c) => c.path);
      if (!message) { toast(t('Écris un message de commit'), true); $('.pg-msg', root).focus(); return; }
      busy = true; draw();
      try {
        await api('POST', `${P}/git/commit`, { message, push, paths });
        toast(push ? t('Commit validé et poussé') : t('Commit validé'));
        drafts.delete(slug); off.clear(); at = '';
      } catch (e) { fail(e); }
      busy = false; root._h = null;
      await refresh();
    },
  });
  draw();
  refresh();
  return { refresh, stop: () => { gone = true; } };
}

/* ------------------------------------------------------------ aperçu du site */
// Le site s'affiche dans un cadre à une autre adresse (core/src/site.rs) : il ne peut ni lire ni commander BlinkerCode.
const SIZES = () => [['desktop', t('Ordinateur')], ['tablet', t('Tablette')], ['phone', t('Téléphone')]];
function mountPreview(root, slug) {
  const P = `/api/projects/${enc(slug)}/site`, key = `blinkercode.site.${slug}`;
  let src = null, error = null, now = null, frame = null, base = '', path = '/', gone = false, timer = 0, wanted = false, opening = 0;
  root.classList.add('ppreview');
  root.innerHTML = `<form class="part-bar"><button type="button" class="cchip" data-p="src" aria-haspopup="menu"></button><input class="pv-at mono grow" aria-label="${t('Page affichée')}" spellcheck="false" autocomplete="off">
      <div class="seg sm site-w" role="group" aria-label="${t('Largeur')}">${SIZES().map(([k, l], i) => `<button type="button" data-p="size" data-w="${k}" aria-pressed="${!i}" aria-label="${l}" title="${l}">${ic(k, 17, 2)}</button>`).join('')}</div>
      ${btn('reload', 'refresh', t('Recharger'))}<button type="button" class="btn icon sm site-stop" data-p="stop" aria-label="${t('Arrêter le site')}" title="${t('Arrêter le site')}" hidden>${ic('stop', 18, 2)}</button></form><div class="site-view" data-w="desktop"></div>`;
  const view = $('.site-view', root), bar = $('.pv-at', root);
  const all = () => (src ? [...src.here.map((x) => ({ port: x.port, name: `localhost:${x.port}` })), ...src.folders.map((f) => ({ folder: f, name: f === '.' ? t('Fichiers du projet') : t('Dossier {name}', { name: f }) }))] : []);
  const same = (a, b) => a && b && a.port === b.port && a.folder === b.folder;
  const draw = () => {
    if (gone) return;
    root.classList.toggle('blocked', !!error);
    if (error) { setHTML(view, why(error, t('Ce PC n’a pas le droit d’afficher les sites. Donne-le-lui sur le serveur : Mon compte › Appareils.'))); return; }
    setHTML($('[data-p=src]', root), `${ic(now?.folder ? 'folder' : 'globe', 17, 2)}<span class="ellipsis">${esc(now?.name || t('Choisir'))}</span>${ic('chevronDown', 15, 2)}`);
    bar.disabled = $('[data-p=reload]', root).disabled = !now;
    if (document.activeElement !== bar) bar.value = now ? path : '';
    $('[data-p=stop]', root).hidden = !src?.server?.running;
    if (frame) return;
    const s = src?.server, out = s?.output ? `<pre class="site-log">${esc(s.output.trim().slice(-4000))}</pre>` : '';
    setHTML(view, `<div class="empty stack">${!src || opening ? SPIN : s?.running ? `<b class="row nowrap" style="gap:10px"><span class="spin"></span>${t('Le site démarre…')}</b>${out}`
      : `${src.error ? `<span class="c-err">${esc(src.error)}</span>` : ''}<b>${s ? t('Le site s’est arrêté') : t('Aucun site en marche dans ce projet')}</b>${out}
        ${src.command ? `<button type="button" class="btn primary" data-p="start">${ic('play', 18, 2)}${t('Lancer le site')}</button><code class="small muted">${esc(src.command)}</code>` : `<span class="muted">${t('BlinkerCode n’a pas trouvé comment le lancer. Demande à une IA de le démarrer, puis reviens ici.')}</span>`}
        ${all().map((x, i) => `<button type="button" class="btn" data-p="pick" data-i="${i}">${ic(x.folder ? 'folder' : 'globe', 17, 2)}${esc(x.name)}</button>`).join('')}<button type="button" class="btn ghost" data-p="again">${t('Chercher à nouveau')}</button>`}</div>`);
  };
  const close = () => { frame?.remove(); frame = null; now = null; path = '/'; view._h = null; };
  const go = (to) => {
    let u;
    try { u = new URL(to || '/', base); } catch (_) { u = new URL(base); }
    if (u.origin !== new URL(base).origin && u.host !== new URL(base).host) u = new URL(base);
    path = u.pathname + u.search + u.hash;
    const f = document.createElement('iframe');
    // « allow-same-origin » : l'origine du cadre est la sienne, jamais celle de BlinkerCode. Ni nouvelle fenêtre, ni navigation de l'application.
    f.setAttribute('sandbox', 'allow-scripts allow-same-origin allow-forms allow-modals');
    f.referrerPolicy = 'no-referrer';
    f.title = t('Site du projet');
    f.src = u.href;
    frame = f;
    view._h = null;
    view.replaceChildren(f);
    draw();
  };
  const show = async (x, to = '/') => {
    const my = ++opening;
    try {
      const { token } = await api('POST', P, x.folder ? { folder: x.folder } : { port: x.port });
      const { url } = await app('POST', 'site', { slug, token });
      if (gone || my !== opening) return false;
      opening = 0; now = x; base = url;
      try { localStorage.setItem(key, JSON.stringify({ port: x.port, folder: x.folder })); } catch (_) { /* rien */ }
      go(to);
      return true;
    } catch (e) { if (my === opening) opening = 0; if (!gone) { fail(e); close(); draw(); } return false; }
  };
  const look = async () => { try { const r = await api('GET', P); if (!gone) { src = r; error = null; } } catch (e) { if (!gone) error = e; } };
  const auto = async (fresh) => {
    let last = null;
    try { last = JSON.parse(localStorage.getItem(key)); } catch (_) { /* rien */ }
    const l = all(), x = (!fresh && l.find((y) => same(y, last))) || l.find((y) => y.port) || (src?.command ? null : l[0]);
    if (x) await show(x); else draw();
  };
  const wait = () => {
    clearTimeout(timer);
    if (gone || !wanted) return;
    timer = setTimeout(async () => {
      await look();
      if (gone || !wanted) return;
      if (all().some((x) => x.port)) { wanted = false; await auto(true); } else if (error || !src?.server?.running) { wanted = false; draw(); } else { draw(); wait(); }
    }, 1200);
  };
  const again = async () => { await look(); if (gone) return; if (!error && !frame) await auto(); else draw(); };
  onPress(root, {
    again,
    src: async (el) => {
      await look();
      if (gone || error) { draw(); return; }
      menu(el, [...all().map((x) => ({ label: x.name, icon: x.folder ? 'folder' : 'globe', checked: !!same(x, now), run: () => show(x) })), { label: t('Chercher à nouveau'), icon: 'refresh', run: again }]);
    },
    pick: (el) => show(all()[+el.dataset.i]),
    size: (el) => { view.dataset.w = el.dataset.w; for (const b of $$('[data-p=size]', root)) b.setAttribute('aria-pressed', String(b === el)); },
    reload: () => now && show(now, path), // un nouvel aperçu : l'ancien a pu se fermer avec le temps
    start: async (el) => {
      el.disabled = true;
      try { const s = await api('POST', `${P}/server`, {}); if (gone) return; src.server = s; close(); wanted = true; draw(); wait(); } catch (e) { fail(e); el.disabled = false; }
    },
    stop: async () => {
      if (!await confirmBox(t('Arrêter le site ?'), t('Son serveur de développement s’arrête. Tu pourras le relancer ici.'), t('Arrêter'))) return;
      wanted = false;
      try { await api('DELETE', `${P}/server`); toast(t('Site arrêté')); } catch (e) { fail(e); }
      await look();
      if (!gone) { close(); draw(); }
    },
  });
  $('form', root).onsubmit = (e) => { e.preventDefault(); e.stopPropagation(); if (now) { const to = bar.value.trim(); bar.blur(); go(to.startsWith('/') ? to : `/${to}`); } };
  // La page dit où elle est et confie ses liens extérieurs. Un lien ne s'ouvre que si la personne vient de cliquer.
  const onMessage = (e) => {
    if (!frame || e.source !== frame.contentWindow || e.data?.blinkercode !== 1) return;
    const { at, open } = e.data;
    if (typeof at === 'string' && at.startsWith('/')) { path = at.slice(0, 2000); if (document.activeElement !== bar) bar.value = path; }
    if (typeof open === 'string' && /^https?:\/\//i.test(open) && navigator.userActivation?.isActive !== false) app('POST', 'browse', { url: open.slice(0, 4000) }).catch(fail);
  };
  addEventListener('message', onMessage);
  draw();
  (async () => { await look(); if (gone) return; if (error) { draw(); return; } if (src.server?.running && !src.here.length) { wanted = true; draw(); wait(); } else await auto(); })();
  return { refresh: () => {}, stop: () => { gone = true; clearTimeout(timer); removeEventListener('message', onMessage); close(); } };
}

/* ------------------------------------------------------------------ versions */
export const versusRow = (c, named = false) => `<a class="ag-row" href="#/comparer/${esc(c.id)}"><span class="picon">${ic('columns', 20, 2)}</span><span class="two"><span class="ellipsis">${esc(c.prompt)}</span><span class="sub ellipsis">${esc([named && c.name, ago(c.created), c.running ? tp(c.running, '{n} IA au travail', '{n} IA au travail') : c.kept ? t('Version de {agent} gardée', { agent: agentShort(c.kept) }) : c.closed ? t('Abandonnée') : t('À départager')].filter(Boolean).join(' · '))}</span></span><span class="row nowrap" style="gap:4px;flex:none">${c.agents.map((a) => agentLogo(a, 18)).join('')}</span></a>`;
function mountVersions(root, slug, { branch } = {}) {
  let gone = false, data = null, points = null, error = null;
  root.classList.add('pversions');
  const draw = () => {
    if (gone) return;
    if (error) { setHTML(root, why(error)); return; }
    if (!data) { setHTML(root, SPIN); return; }
    setHTML(root, `<section><div class="part-bar"><h3 class="part-h grow">${t('Revenir en arrière')}</h3>${btn('again', 'refresh', t('Actualiser'))}</div>
        <p class="hint">${points.git ? t('Un point est gardé avant chaque message envoyé à une IA. Choisis-en un pour voir ce qui changerait.') : t('Il faut un dépôt Git pour revenir en arrière.')}</p>
        ${points.points.slice(0, 40).map((p) => `<button type="button" class="ag-row" data-p="point" data-id="${p.id}">${p.agent && !p.back ? agentLogo(p.agent, 20) : ic('undo', 20, 2)}<span class="two"><span class="ellipsis">${esc(p.text || t('Message'))}</span><span class="sub">${ago(p.at)}</span></span></button>`).join('') || (points.git ? `<div class="empty small">${t('Aucun point pour l’instant.')}</div>` : '')}</section>
      <section><div class="part-bar"><h3 class="part-h grow">${t('Comparaisons')}</h3>${availableAgents().length > 1 && points.git ? `<button type="button" class="btn sm" data-p="versus">${ic('columns', 16, 2)}${t('Comparer')}</button>` : ''}</div>
        <p class="hint">${t('Plusieurs IA traitent la même demande, chacune dans sa copie. Tu gardes le résultat que tu préfères.')}</p>
        ${data.map((c) => versusRow(c)).join('') || `<div class="empty small">${t('Aucune comparaison dans ce projet.')}</div>`}</section>`);
  };
  const refresh = async () => {
    try {
      const [p, v] = await Promise.all([api('GET', `/api/projects/${enc(slug)}/points${brQ(branch)}`), api('GET', '/api/versus')]);
      points = p; data = v.filter((c) => c.slug === slug); error = null;
    } catch (e) { error = e; }
    draw();
  };
  onPress(root, { again: refresh, point: (el) => pointsDialog(slug, branch, refresh, el.dataset.id), versus: () => versusDialog(slug) });
  draw();
  refresh();
  return { refresh, stop: () => { gone = true; } };
}

export const PARTS = () => [['fichiers', t('Fichiers'), 'folder', mountFiles], ['git', 'Git', 'branch', mountGit], ['site', t('Aperçu du site'), 'globe', mountPreview], ['versions', t('Versions'), 'undo', mountVersions]];
