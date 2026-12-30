// Page d’un projet — Fichiers du projet : arborescence, aperçu, édition, recherche.
import { t, tp } from '../i18n.js';
import { esc } from '../load.js';
import { isMarkdown, renderMarkdown } from '../md.js';
import { createEditor } from '../editor.js';
import { $, ago, api, ask, confirmBox, enc, fail, fmtBytes, ic, onLeave, setHTML, toast } from './core.js';
import { copyText, menu } from './menus.js';

/* -------------------------------------------------------------------- projet */
export function highlight(path, text) {
  const ext = (path.split('.').pop() || '').toLowerCase();
  const isMd = ext === 'md' || ext === 'markdown';
  const isConf = ['yml', 'yaml', 'toml', 'ini', 'env', 'conf'].includes(ext) || path.endsWith('.env');
  const hashComment = ['py', 'sh', 'yml', 'yaml', 'toml', 'rb', 'conf', 'env', 'dockerfile'].includes(ext) || /dockerfile$/i.test(path);
  return text.split('\n').map((l) => {
    let cls = '';
    if (isMd && /^#{1,6}\s/.test(l)) cls = 'h';
    else if (/^\s*(\/\/|\/\*|\*|<!--)/.test(l) || (hashComment && /^\s*#/.test(l))) cls = 'c';
    else if (isConf && /^\s*[\w.-]+\s*[:=]/.test(l)) {
      const m = l.match(/^(\s*[\w.-]+\s*[:=])(.*)$/);
      return `<div class="ln"><span><span class="k">${esc(m[1])}</span><span class="s">${esc(m[2])}</span></span></div>`;
    }
    return `<div class="ln"><span${cls ? ` class="${cls}"` : ''}>${esc(l) || ' '}</span></div>`;
  }).join('');
}

const IMG_EXT = ['png', 'jpg', 'jpeg', 'gif', 'webp', 'avif', 'ico', 'svg'];
const PDF_EXT = ['pdf'];

/* Fichiers en cours d'édition quand la page a été quittée (« projet\0chemin ») : repris au retour, jamais perdus sans le dire. */
const drafts = new Map();
let current = () => false;  // la page ouverte a-t-elle un texte non enregistré ?
window.addEventListener('beforeunload', (e) => { if (drafts.size || current()) e.preventDefault(); });

/* Recherche floue pour Ctrl P : toutes les lettres dans l’ordre, bonus aux débuts de mots et au nom du fichier */
function fuzzyScore(q, path) {
  const t = path.toLowerCase();
  let i = 0, score = 0, prev = -2;
  for (const ch of q) {
    const j = t.indexOf(ch, i);
    if (j < 0) return -1;
    score += j === prev + 1 ? 3 : 1;
    if (j === 0 || '/._-'.includes(t[j - 1])) score += 2;
    prev = j; i = j + 1;
  }
  const base = t.slice(t.lastIndexOf('/') + 1);
  if (base.includes(q)) score += 10;
  return score - t.length / 100;
}

/** `page` : ce que les parties de la page partagent (état, projet, fonctions des autres parties). */
export function filesPart(page) {
  const { S, P, info, slug } = page;
  /* --- fichiers --- */
  async function loadDir(path) {
    try { S.children.set(path, await api('GET', `${P}/tree?path=${enc(path)}`)); } catch (e) {
      if (path && (e.status === 400 || e.status === 404)) {
        for (const x of [...S.expanded]) if (x === path || x.startsWith(`${path}/`)) { S.expanded.delete(x); S.children.delete(x); }
        return;
      }
      fail(e); S.children.set(path, []);
    }
  }
  function flat(path, depth, out) {
    for (const n of S.children.get(path) || []) {
      out.push({ ...n, depth });
      if (n.dir && S.expanded.has(n.path)) flat(n.path, depth + 1, out);
    }
    return out;
  }
  function drawFilesLayout() {
    $('#pane').innerHTML = `<div class="files card">
      <div class="files-tree">
        <form class="files-search" id="fsearch" role="search"><label class="searchbox">${ic('search', 15)}<span class="sr">${t('Rechercher dans le projet')}</span><input type="search" name="q" placeholder="${t('Rechercher dans le projet')}" value="${esc(S.search?.q || '')}" title="${t('Ctrl Maj F')}"></label></form>
        <div class="files-tools"><button type="button" class="btn sm ghost" data-act="finder" title="Ctrl P">${ic('file', 14)}${t('Ouvrir…')} <kbd>Ctrl P</kbd></button><div class="row nowrap" style="gap:4px">
          <button class="btn icon sm ghost" data-act="mkdir" aria-label="${t('Nouveau dossier')}" title="${t('Nouveau dossier')}">${ic('folderPlus', 16)}</button>
          <button class="btn icon sm ghost" data-act="newfile" aria-label="${t('Nouveau fichier')}" title="${t('Nouveau fichier')}">${ic('filePlus', 16)}</button>
          <button class="btn icon sm ghost" data-act="upload" aria-label="${t('Importer des fichiers')}" title="${t('Importer des fichiers')}">${ic('upload', 16)}</button>
          <button class="btn icon sm ghost" data-act="refresh" aria-label="${t('Actualiser')}" title="${t('Actualiser')}">${ic('refresh', 16)}</button>
          <input type="file" id="upload-input" multiple hidden></div></div>
        <ul class="tree" role="tree" aria-label="${t('Arborescence de {name}', { name: esc(info.name) })}" id="tree"></ul>
        <div class="drop" id="drop">${t('Glisse des fichiers ici pour les envoyer')}</div>
      </div>
      <div class="files-main" id="fpane"></div>
    </div>`;
    $('#upload-input').onchange = (e) => { uploadFiles([...e.target.files]); e.target.value = ''; };
    const drop = $('#drop');
    for (const el of [drop, $('#tree')]) {
      el.addEventListener('dragover', (e) => { e.preventDefault(); drop.classList.add('over'); });
      el.addEventListener('dragleave', () => drop.classList.remove('over'));
      el.addEventListener('drop', (e) => { e.preventDefault(); drop.classList.remove('over'); uploadFiles([...e.dataTransfer.files]); });
    }
    if (!S.children.has('')) loadDir('').then(drawTree);
  }
  function drawTree() {
    if (S.left || !$('#tree')) return;
    const items = flat('', 0, []);
    setHTML($('#tree'), items.length ? items.map((n) => `<li role="treeitem" aria-selected="${n.path === S.sel}" ${n.dir ? `aria-expanded="${S.expanded.has(n.path)}"` : ''} class="${n.heavy ? 'heavy' : ''}">
      <button type="button" data-act="pick" data-path="${esc(n.path)}" data-dir="${n.dir ? 1 : ''}" style="padding-left:${8 + n.depth * 16}px">
        ${n.dir ? `<span style="color:var(--muted);display:flex">${ic(S.expanded.has(n.path) ? 'chevronDown' : 'chevron', 14)}</span><span style="color:var(--accent);display:flex">${ic(S.expanded.has(n.path) ? 'folderOpen' : 'folder', 16)}</span>`
    : `<span style="width:14px"></span><span style="color:var(--muted);display:flex">${ic('file', 16)}</span>`}
        <span class="name">${esc(n.name)}</span>${n.modified ? `<span class="m" title="${t('Modifié (Git)')}">M</span>` : ''}
      </button></li>`).join('') : (S.children.has('') ? `<li class="empty small">${t('Dossier vide')}</li>` : '<li class="skeleton"><span class="spin"></span></li>'));
  }
  async function refreshTree() {
    await Promise.all([...S.expanded].map(loadDir));
    drawTree();
  }
  const targetDir = () => (!S.sel ? '' : (S.selDir ? S.sel : S.sel.split('/').slice(0, -1).join('/')));
  const joinPath = (dir, name) => (dir ? `${dir}/${name}` : name);

  const crumbs = (path) => {
    const parts = path.split('/');
    return `<nav class="fcrumbs mono small" aria-label="${t('Chemin')}">${parts.map((part, i) => (i < parts.length - 1
      ? `<button type="button" data-act="crumb" data-path="${esc(parts.slice(0, i + 1).join('/'))}">${esc(part)}</button><span class="muted">/</span>`
      : `<span>${esc(part)}</span>`)).join('')}</nav>`;
  };
  function drawPreview() {
    const pane = $('#fpane');
    if (S.left || !pane || S.tab !== 'fichiers') return;
    S.cm = null;
    const tok = ++S.pvGen;
    // Téléphone : la liste, puis le fichier (ou les résultats) en pleine largeur
    pane.parentElement.classList.toggle('reading', !!(S.searchView || (S.sel && !S.selDir)));
    if (S.searchView) { drawSearch(); return; }
    if (!S.sel) {
      pane.innerHTML = `<div class="empty stack" style="align-items:center;gap:10px">${t('Choisis un fichier dans l’arborescence.')}<span class="small muted"><kbd>Ctrl P</kbd> ${t('pour ouvrir un fichier par son nom')} · <kbd>${t('Ctrl Maj F')}</kbd> ${t('pour chercher dans tout le projet')}</span></div>`;
      return;
    }
    const f = S.file;
    const ext = (S.sel.split('.').pop() || '').toLowerCase();
    const md = isMarkdown(S.sel) && f && !f.binary;
    const head = (extra = '') => `<div class="content-head">${S.selDir ? '' : `<button class="btn icon ghost files-back" data-act="files-back" aria-label="${t('Retour aux fichiers')}">${ic('arrowLeft', 20, 2)}</button>`}<div class="grow" style="min-width:0">${crumbs(S.sel)}<div class="small muted">${extra}</div></div><div class="row nowrap" style="gap:6px">
      ${md && !S.editing ? `<div class="seg sm" role="group" aria-label="${t('Affichage')}"><button type="button" data-act="md-view" data-v="0" aria-pressed="${!S.mdSource}">${t('Aperçu')}</button><button type="button" data-act="md-view" data-v="1" aria-pressed="${S.mdSource}">${t('Source')}</button></div>` : ''}
      ${f && !f.binary && !f.truncated && !S.selDir && !S.editing ? `<button class="btn tonal" data-act="edit">${ic('edit', 18, 2)}${t('Modifier')}</button>` : ''}
      ${S.editing ? `<button class="btn sm ghost" data-act="cancel-edit">${t('Annuler')}</button><button class="btn sm primary" data-act="save" title="Ctrl S">${t('Enregistrer')}</button>` : ''}
      <button class="btn sm icon ghost" data-act="fmenu" aria-label="${t('Actions sur {path}', { path: esc(S.sel) })}">${ic('dots', 16)}</button>
    </div></div>`;
    if (S.selDir) {
      const kids = S.children.get(S.sel);
      pane.innerHTML = head(`${t('Dossier')} · ${kids ? tp(kids.length, '{n} élément', '{n} éléments') : '…'}`)
        + `<div class="empty">${t('Les nouveaux fichiers, dossiers et imports iront dans ce dossier.')}</div>`;
      return;
    }
    if (!f) { pane.innerHTML = `${head()}<div class="skeleton"><span class="spin"></span></div>`; return; }
    const meta = `${fmtBytes(f.size)} · ${t('modifié {when}', { when: ago(f.mtime) })}${f.truncated ? ` · ${t('aperçu tronqué (fichier trop gros pour l’éditeur)')}` : ''}`;
    const url = `${P}/download?inline=1&path=${enc(S.sel)}`;
    if (IMG_EXT.includes(ext) && !S.editing) {
      pane.innerHTML = head(meta) + `<div class="preview-img"><img alt="${esc(S.sel)}" src="${url}"></div>`;
    } else if (PDF_EXT.includes(ext)) {
      pane.innerHTML = head(meta) + `<iframe class="pdf" title="${esc(S.sel)}" src="${url}"></iframe>`;
    } else if (f.binary) {
      pane.innerHTML = `${head(meta)}<div class="empty">${t('Fichier binaire : pas d’aperçu. Télécharge-le ou demande à une IA.')}</div>`;
    } else if (md && !S.editing && !S.mdSource) {
      pane.innerHTML = `${head(meta)}<div class="md card-pad" id="mdview"><div class="skeleton"><span class="spin"></span></div></div>`;
      renderMarkdown(f.content, { base: P, path: S.sel }).then((h) => { if (tok === S.pvGen && $('#mdview')) $('#mdview').innerHTML = h; })
        .catch(() => { if (tok === S.pvGen && $('#mdview')) $('#mdview').outerHTML = `<pre class="code">${highlight(S.sel, f.content)}</pre>`; });
    } else {
      pane.innerHTML = `${head(meta)}<div class="cmbox" id="cmbox"><div class="skeleton"><span class="spin"></span></div></div>`;
      const line = S.gotoLine;
      S.gotoLine = 0;
      createEditor($('#cmbox'), {
        value: S.editing ? (S.draft ?? f.content) : f.content, path: S.sel, readOnly: !S.editing, line, onSave: save,
      }).then((cm) => {
        if (tok !== S.pvGen || S.left) return;
        S.cm = cm;
        if (S.editing) cm.focus();
      }).catch(() => {
        // Éditeur indisponible : éditeur simple
        if (tok !== S.pvGen || !$('#cmbox')) return;
        $('#cmbox').innerHTML = S.editing
          ? `<textarea class="editor" id="editor" spellcheck="false">${esc(S.draft ?? f.content)}</textarea>`
          : `<pre class="code">${highlight(S.sel, f.content)}</pre>`;
        if (S.editing) {
          const ta = $('#editor');
          S.cm = { getValue: () => ta.value, focus: () => ta.focus() };
          ta.onkeydown = (e) => { if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); save(); } };
        }
      });
    }
  }
  async function openFile(path, edit = false) {
    S.file = null; S.editing = false; S.draft = null; S.searchView = false;
    drawPreview();
    let f = null;
    try { f = await api('GET', `${P}/file?path=${enc(path)}`); } catch (e) { fail(e); }
    if (S.sel !== path || S.left) return;
    if (!f) { S.sel = null; drawTree(); drawPreview(); return; }
    S.file = f;
    S.editing = edit && !f.binary && !f.truncated;
    const kept = drafts.get(`${slug}\0${path}`);
    if (kept && !f.binary && !f.truncated) {
      drafts.delete(`${slug}\0${path}`);
      if (kept.content !== f.content) {
        S.editing = true; S.draft = kept.content;
        S.file = { ...f, version: kept.version };  // changé depuis : l'enregistrement le dira
        toast(t('Tes modifications non enregistrées sont reprises'));
      }
    }
    drawPreview();
  }
  const dirty = () => S.editing && (S.cm ? S.cm.getValue() : S.draft ?? S.file?.content) !== S.file?.content;
  current = () => !S.left && dirty();
  // Page quittée (lien, retour, autre projet) : le texte est gardé, et un message permet d'y revenir
  onLeave(() => {
    if (!S.sel || !dirty()) return;
    const path = S.sel;
    drafts.set(`${slug}\0${path}`, { content: S.cm ? S.cm.getValue() : S.draft, version: S.file.version });
    toast(t('{path} n’est pas enregistré : ton texte est gardé', { path }), false, [{ label: t('Reprendre'), run: () => { location.hash = `#/projets/${enc(slug)}/fichiers?fichier=${enc(path)}`; } },
      { label: t('Abandonner'), run: () => drafts.delete(`${slug}\0${path}`) }]);
  });
  const okToLeaveFile = async () => !dirty() || !!(await confirmBox(t('Abandonner les modifications ?'), t('Les changements non enregistrés de {path} seront perdus.', { path: S.sel }), t('Abandonner')));
  async function openInFiles(path, edit = false, line = 0) {
    if (path !== S.sel && !await okToLeaveFile()) return;
    S.sel = path; S.selDir = false; S.file = null; S.editing = false; S.draft = null; S.searchView = false;
    S.gotoLine = line;
    const parts = path.split('/');
    for (let i = 1; i < parts.length; i++) S.expanded.add(parts.slice(0, i).join('/'));
    page.setTab('fichiers');
    await refreshTree();
    await openFile(path, edit);
  }
  async function save(_el, _e, over = false) {
    if (!S.cm || !S.editing) return;
    const content = S.cm.getValue(), path = S.sel;
    try {
      const r = await api('PUT', `${P}/file?path=${enc(path)}`, { content, version: over ? undefined : S.file.version });
      S.file = { ...S.file, content, version: r.version, size: new Blob([content]).size, mtime: Date.now() / 1000 };
      S.editing = false; S.draft = null;
      toast(t('Fichier enregistré'));
      drawPreview(); refreshTree(); page.loadGit().then(() => { page.drawTabs(); page.drawPills(); });
    } catch (e) {
      if (e.status !== 409) { fail(e); return; }
      // Une IA ou un autre appareil l'a modifié pendant l'édition
      if (await confirmBox(t('{path} a changé sur le serveur', { path }), t('Une IA ou un autre appareil l’a modifié depuis que tu l’as ouvert. Si tu enregistres, ta version remplace la sienne. Sinon, ton texte reste ici, non enregistré.'), t('Remplacer par ma version')) && S.sel === path) save(null, null, true);
    }
  }

  /* --- recherche dans le projet --- */
  async function runSearch(q) {
    q = (q || '').trim();
    if (q.length < 2) { toast(t('Tape au moins 2 caractères'), true); return; }
    if (!await okToLeaveFile()) return;
    S.search = { q, loading: true };
    S.searchView = true; S.editing = false;
    drawPreview();
    try { S.search = { q, ...(await api('GET', `${P}/search?q=${enc(q)}`)) }; } catch (e) { S.search = { q, error: e.message }; }
    if (S.searchView) drawPreview();
  }
  function drawSearch() {
    const pane = $('#fpane');
    const r = S.search;
    if (!pane || !r) return;
    const head = `<div class="content-head"><div style="min-width:0"><b>${t('Recherche « {q} »', { q: esc(r.q) })}</b><div class="small muted">${r.loading ? t('Recherche…') : r.error ? '' : `${r.truncated ? t('{n}+ résultats', { n: r.results.length }) : tp(r.results.length, '{n} résultat', '{n} résultats')} ${tp(r.files, 'dans {n} fichier', 'dans {n} fichiers')}`}</div></div>
      <button class="btn sm ghost" data-act="search-close">${ic('x', 14)}${t('Fermer')}</button></div>`;
    if (r.loading) { pane.innerHTML = `${head}<div class="skeleton"><span class="spin"></span></div>`; return; }
    if (r.error) { pane.innerHTML = `${head}<div class="notice err">${esc(r.error)}</div>`; return; }
    const byFile = new Map();
    for (const x of r.results) { if (!byFile.has(x.path)) byFile.set(x.path, []); byFile.get(x.path).push(x); }
    const words = r.q.toLowerCase();
    const mark = (t) => {
      const i = t.toLowerCase().indexOf(words);
      return i < 0 ? esc(t) : `${esc(t.slice(0, i))}<mark>${esc(t.slice(i, i + words.length))}</mark>${esc(t.slice(i + words.length))}`;
    };
    pane.innerHTML = head + (byFile.size ? `<div class="sresults">${[...byFile].map(([path, hits]) => `<div class="sfile"><div class="sfile-name mono small">${ic('file', 14)}${esc(path)} <span class="muted">· ${hits.length}</span></div>
      ${hits.map((h) => `<button type="button" class="shit" data-act="search-go" data-path="${esc(path)}" data-line="${h.line}"><span class="n">${h.line}</span><span class="t">${mark(h.text.trim())}</span></button>`).join('')}</div>`).join('')}</div>`
      : `<div class="empty">${t('Aucun résultat.')}</div>`);
  }

  /* --- Ctrl P : ouvrir un fichier par son nom --- */
  async function openFinder() {
    if ($('#finder')) return;
    const d = document.createElement('dialog');
    d.id = 'finder';
    d.className = 'palette';
    d.innerHTML = `<div class="pal-in">${ic('file', 18)}<input id="fd-q" role="combobox" aria-expanded="true" aria-autocomplete="list" placeholder="${t('Nom du fichier dans {name}', { name: esc(info.name) })}" autocomplete="off" aria-label="${t('Fichier')}" aria-controls="fd-list"></div>
      <ul id="fd-list" role="listbox" aria-label="${t('Fichiers')}"><li class="muted">${t('Chargement…')}</li></ul>
      <div class="pal-foot small muted"><span><kbd>↑</kbd><kbd>↓</kbd> ${t('choisir')}</span><span><kbd>${t('Entrée')}</kbd> ${t('ouvrir')}</span><span><kbd>${t('Échap')}</kbd> ${t('fermer')}</span></div>`;
    document.body.append(d);
    d.addEventListener('close', () => d.remove());
    d.addEventListener('click', (e) => { if (e.target === d) d.close(); });
    d.showModal();
    let files = [], items = [], sel = 0;
    const list = $('#fd-list', d), inp = $('#fd-q', d);
    const draw = () => {
      const q = inp.value.toLowerCase().replace(/\s+/g, '');
      items = q ? files.map((f) => [fuzzyScore(q, f), f]).filter((x) => x[0] >= 0).sort((a, b) => b[0] - a[0]).slice(0, 14).map((x) => x[1]) : files.slice(0, 14);
      sel = Math.min(sel, Math.max(0, items.length - 1));
      list.innerHTML = items.length ? items.map((f, i) => {
        const cut = f.lastIndexOf('/');
        return `<li role="option" id="fd-${i}" aria-selected="${i === sel}" data-i="${i}">${ic('file', 15)}<span class="grow ellipsis"><b>${esc(f.slice(cut + 1))}</b> <span class="small muted mono">${esc(cut > 0 ? f.slice(0, cut) : '')}</span></span></li>`;
      }).join('') : `<li class="muted" aria-disabled="true">${t('Aucun fichier')}</li>`;
      inp.setAttribute('aria-activedescendant', items.length ? `fd-${sel}` : '');
      $('[aria-selected=true]', list)?.scrollIntoView({ block: 'nearest' });
    };
    const run = (i) => { const f = items[i]; if (!f) return; d.close(); openInFiles(f); };
    inp.oninput = () => { sel = 0; draw(); };
    inp.onkeydown = (e) => {
      const n = Math.max(items.length, 1);
      if (e.key === 'ArrowDown') { e.preventDefault(); sel = (sel + 1) % n; draw(); } else if (e.key === 'ArrowUp') { e.preventDefault(); sel = (sel - 1 + n) % n; draw(); } else if (e.key === 'Enter') { e.preventDefault(); run(sel); }
    };
    list.onclick = (e) => { const li = e.target.closest('[data-i]'); if (li) run(+li.dataset.i); };
    inp.focus();
    try { files = await api('GET', `${P}/files`); } catch (e) { fail(e); }
    if (d.open) draw();
  }
  async function uploadFiles(files) {
    const dir = targetDir();
    let ok = 0;
    for (const f of files) {
      try { await api('PUT', `${P}/upload?path=${enc(joinPath(dir, f.webkitRelativePath || f.name))}`, f); ok++; } catch (e) { fail(e); }
    }
    if (ok) { toast(dir ? tp(ok, '{n} fichier envoyé dans {dir}', '{n} fichiers envoyés dans {dir}', { dir }) : tp(ok, '{n} fichier envoyé', '{n} fichiers envoyés')); S.expanded.add(dir); refreshTree(); }
  }
  async function renameSel() {
    const to = await ask({ title: t('Renommer ou déplacer'), label: t('Nouveau chemin (depuis la racine du projet)'), value: S.sel, okLabel: t('Renommer') });
    if (!to || to === S.sel) return;
    try { await api('POST', `${P}/rename`, { from: S.sel, to }); S.sel = to; await refreshTree(); if (!S.selDir) openFile(to); else drawPreview(); } catch (e) { fail(e); }
  }
  async function deleteSel() {
    const path = S.sel;
    if (!await confirmBox(t('Supprimer {path} ?', { path }), S.selDir ? t('Le dossier et son contenu vont dans la corbeille (page Serveur), restaurable pendant 30 jours.') : t('Le fichier va dans la corbeille (page Serveur), restaurable pendant 30 jours.'), t('Supprimer'))) return;
    try {
      const r = await api('POST', `${P}/delete`, { path });
      S.sel = null; S.file = null; S.editing = false;
      await refreshTree(); drawPreview();
      toast(t('{path} mis à la corbeille', { path }), false, { label: t('Annuler'), run: async () => {
        try { const back = await api('POST', `/api/trash/${enc(r.trash_id)}/restore`); toast(t('{path} restauré', { path: back.path })); if (!S.left) refreshTree(); } catch (e) { fail(e); }
      } });
    } catch (e) { fail(e); }
  }

  Object.assign(page, { drawFilesLayout, drawPreview, drawTree, loadDir, openFinder, openInFiles, refreshTree, runSearch });
  return {
    finder: openFinder,
    crumb: async (el) => {
      const path = el.dataset.path;
      if (!await okToLeaveFile()) return;
      S.sel = path; S.selDir = true; S.file = null; S.editing = false; S.searchView = false;
      S.expanded.add(path);
      if (!S.children.has(path)) await loadDir(path);
      drawTree(); drawPreview();
    },
    'files-back': async () => {
      if (!await okToLeaveFile()) return;
      S.sel = null; S.file = null; S.editing = false; S.draft = null;
      drawTree(); drawPreview();
    },
    'md-view': (el) => { S.mdSource = el.dataset.v === '1'; drawPreview(); },
    'search-go': (el) => openInFiles(el.dataset.path, false, +el.dataset.line),
    'search-close': () => { S.searchView = false; drawPreview(); },
    'edit-doc': (el) => openInFiles(el.dataset.path, true),
    'create-doc': async () => {
      // Modèle de CLAUDE.md, dans la langue de l’interface
      const content = `# ${info.name}\n\n${info.description || t('[Décris ici le projet, ses technos et ce que Claude doit savoir.]')}\n\n## ${t('Règles')}\n\n- ${t('Réponds et commente en français')}\n- ${t('Ne commite jamais de secrets : ils vont dans .env')}\n`;
      try {
        await api('POST', `${P}/newfile`, { path: 'CLAUDE.md' });
        await api('PUT', `${P}/file?path=CLAUDE.md`, { content });
        S.children.delete('');
        await loadDir('');
        await openInFiles('CLAUDE.md', true);
      } catch (e) { fail(e); }
    },
    pick: async (el) => {
      const path = el.dataset.path;
      if (path !== S.sel && !el.dataset.dir && !await okToLeaveFile()) return;
      if (path !== S.sel && el.dataset.dir && dirty()) { S.expanded.has(path) ? S.expanded.delete(path) : S.expanded.add(path); await loadDir(path); drawTree(); return; }
      S.sel = path; S.selDir = !!el.dataset.dir;
      if (S.selDir) {
        S.file = null; S.editing = false; S.draft = null;
        if (S.expanded.has(path)) S.expanded.delete(path);
        else { S.expanded.add(path); if (!S.children.has(path)) await loadDir(path); }
        drawTree(); drawPreview();
      } else { drawTree(); openFile(path); }
    },
    refresh: () => refreshTree(),
    mkdir: async () => {
      const dir = targetDir();
      const name = await ask({ title: t('Nouveau dossier'), label: t('Nom (dans {dir})', { dir: dir || t('la racine') }), okLabel: t('Créer') });
      if (!name) return;
      try { await api('POST', `${P}/mkdir`, { path: joinPath(dir, name) }); S.expanded.add(dir); refreshTree(); } catch (e) { fail(e); }
    },
    newfile: async () => {
      const dir = targetDir();
      const name = await ask({ title: t('Nouveau fichier'), label: t('Nom (dans {dir})', { dir: dir || t('la racine') }), placeholder: 'notes.md', okLabel: t('Créer') });
      if (!name) return;
      const path = joinPath(dir, name);
      try { await api('POST', `${P}/newfile`, { path }); await openInFiles(path, true); } catch (e) { fail(e); }
    },
    upload: () => $('#upload-input')?.click(),
    fmenu: (el) => menu(el, [
      !S.selDir ? { label: t('Télécharger'), icon: 'download', run: () => { location.href = `${P}/download?path=${enc(S.sel)}`; } } : null,
      { label: t('Renommer ou déplacer'), icon: 'edit', run: renameSel },
      { label: t('Copier le chemin'), icon: 'copy', run: () => copyText(`${info.path}/${S.sel}`, t('Chemin copié')) },
      { label: t('Supprimer'), icon: 'trash', danger: true, run: deleteSel },
    ]),
    edit: () => { S.editing = true; S.draft = null; drawPreview(); },
    'cancel-edit': () => { S.editing = false; S.draft = null; drawPreview(); },
    save,
  };
}
