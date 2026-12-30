// Page d’un projet — Git : modifications, historique, branches, dépôt distant.
import { LOCALE, t, tp } from '../i18n.js';
import { esc } from '../load.js';
import { renderDiff } from '../diff.js';
import { pointsDialog } from './points.js';
import { $, $$, ago, api, ask, enc, fail, ic, toast } from './core.js';
import { agentLogo, agentShort, agentsInfo } from './agents.js';
import { importDialog, remoteInfo } from './forges.js';
import { menu } from './menus.js';
import { keep } from './drafts.js';

let diffMode = 'unified';
try { diffMode = localStorage.getItem('blinkercode.diff') || 'unified'; } catch (_) { /* défaut */ }
const setDiffMode = (m) => { diffMode = m; try { localStorage.setItem('blinkercode.diff', m); } catch (_) { /* rien */ } };
const diffSeg = () => `<div class="seg sm" role="group" aria-label="${t('Affichage du diff')}">${[['unified', t('Unifié')], ['split', t('Côte à côte')]].map(([id, l]) => `<button type="button" data-act="diff-mode" data-m="${id}" aria-pressed="${diffMode === id}">${l}</button>`).join('')}</div>`;

/** `page` : ce que les parties de la page partagent (état, projet, fonctions des autres parties). */
export function gitPart(page) {
  const { S, P, slug, info } = page;
  // État de synchronisation avec le dépôt distant (après le dernier fetch)
  const syncText = (g) => {
    if (!g?.remote) return '';
    if (!g.upstream) return t('branche pas encore poussée');
    const parts = [];
    if (g.behind) parts.push(t('{n} à récupérer', { n: g.behind }));
    if (g.ahead) parts.push(t('{n} à pousser', { n: g.ahead }));
    return parts.join(' · ') || t('à jour');
  };

  /* --- git --- */
  // Dans l'onglet Agents, la copie de la branche affichée ; ailleurs, le dossier principal
  const goBack = () => pointsDialog(slug, S.tab === 'claude' ? S.br : null, () => { loadGit().then(() => { page.drawPills(); page.drawTabs(); if (S.tab === 'git') drawGit(); }); page.refreshTree(); });
  async function loadGit() {
    try { S.git = await api('GET', `${P}/git`); } catch (_) { S.git = null; }
    if (!S.git?.repo) S.git = { repo: false, changes: [], log: [] };
  }
  function drawGit() {
    if (S.left || S.tab !== 'git' || !$('#pane')) return;
    const g = S.git;
    if (!g) { $('#pane').innerHTML = '<div class="card"><div class="skeleton"><span class="spin"></span></div></div>'; return; }
    if (!g.repo) {
      $('#pane').innerHTML = `<div class="card empty stack" style="align-items:center">${t('Ce dossier n’est pas un dépôt Git.')}<button class="btn primary" data-act="git-init">${t('Initialiser Git')}</button></div>`;
      return;
    }
    for (const p of [...S.unchecked]) if (!g.changes.some((c) => c.path === p)) S.unchecked.delete(p);
    const chosen = g.changes.filter((c) => !S.unchecked.has(c.path)).length;
    const msg = $('#commit-msg')?.value || S.commitMsg || '';
    const scroll = $('.git-diff .diffview')?.scrollTop || 0;
    $('#pane').innerHTML = `<div class="gitv ${g.changes.length ? '' : 'clean'}">
      <div class="git-left stack">
        <section class="card">
          <div class="card-head sm"><h2>${g.changes.length ? tp(g.changes.length, '{n} fichier modifié', '{n} fichiers modifiés') : t('Tout est validé')}</h2>
            <button class="btn sm tonal" data-act="branches" aria-haspopup="menu" title="${t('Changer de branche')}">${ic('branch', 14)}<span class="mono ellipsis">${esc(g.branch)}</span>${ic('chevronDown', 13)}</button></div>
          ${g.changes.length ? `<div class="git-files">
            ${g.changes.length > 1 ? `<label class="git-all small"><input type="checkbox" class="chk" data-act="check-all" ${chosen === g.changes.length ? 'checked' : ''}>${t('{n} sur {total} dans le commit', { n: chosen, total: g.changes.length })}</label>` : ''}
            ${g.changes.map((c) => `<div class="change-row"><input type="checkbox" class="chk" data-act="check" data-path="${esc(c.path)}" aria-label="${t('Inclure {path}', { path: esc(c.path) })}" ${S.unchecked.has(c.path) ? '' : 'checked'}>
              <button class="change" data-act="diff" data-path="${esc(c.path)}" aria-pressed="${c.path === S.change}" title="${esc(c.path)}">
              <span class="k ${c.kind === 'A' ? 'c-ok' : c.kind === 'D' ? 'c-err' : 'c-warn'}">${esc(c.kind)}</span><span class="p">${esc(c.path)}</span>
              <span class="nowrap"><span class="c-ok">+${c.add}</span>${c.del ? ` <span class="c-err">−${c.del}</span>` : ''}</span></button></div>`).join('')}</div>
          <div class="git-commit stack">
            <label class="field"><span>${t('Message du commit')}</span><textarea id="commit-msg" rows="3" placeholder="${t('Décris les changements')}">${esc(msg)}</textarea></label>
            <button class="btn ghost sm" style="align-self:flex-start" data-act="suggest">${agentLogo(agentsInfo?.default_agent || 'claude', 16)}${t('Rédiger avec {agent}', { agent: agentShort(agentsInfo?.default_agent) })}</button>
            <button class="btn primary" data-act="commit" data-push="1" ${chosen ? '' : 'disabled'}>${g.remote ? t('Valider et pousser') : t('Valider le commit')}${chosen < g.changes.length ? ` · ${tp(chosen, '{n} fichier', '{n} fichiers')}` : ''}</button>
            ${g.remote ? `<button class="btn" data-act="commit" ${chosen ? '' : 'disabled'}>${t('Valider sans pousser')}</button>` : ''}
          </div>` : `<div class="empty-ok small">${ic('check', 16, 2)}${t('Aucune modification en attente.')}</div>`}
        </section>
        <section class="card"><div class="card-head sm"><h2>${t('Historique')}</h2><button class="btn sm ghost" data-act="git-back">${ic('undo', 16, 2)}${t('Revenir en arrière')}</button>${g.remote ? `<div class="row nowrap" style="gap:4px"><button class="btn icon sm" data-act="git-sync" title="${t('Vérifier auprès du dépôt distant')}" aria-label="${t('Vérifier auprès du dépôt distant')}">${ic('refresh', 16, 2)}</button><button class="btn sm ghost" data-act="pull">${t('Récupérer')}</button></div>`
    : `<button class="btn sm ghost" data-act="link-remote">${t('Relier à un dépôt distant')}</button>`}</div>
          ${g.remote ? `<p class="small muted git-sync">${esc(remoteInfo(g.remote, S.accounts)?.name || '')} · ${esc(syncText(g))}</p>` : ''}
          <div id="git-log">${S.log ? (S.log.length ? S.log.map((c) => `<button type="button" class="commit-row" data-act="commit-show" data-rev="${esc(c.hash)}">
            <span class="commit-m">${esc(c.msg)}${c.refs ? ` <span class="pill sm">${esc(c.refs.replace('HEAD -> ', ''))}</span>` : ''}</span>
            <span class="small muted">${ago(c.when)} · ${esc(c.author)} · <span class="mono">${esc(c.short)}</span></span></button>`).join('')
    + (S.logEnd ? '' : `<button class="btn sm ghost" data-act="log-more">${t('Voir les commits plus anciens')}</button>`)
    : `<div class="empty small">${t('Aucun commit pour l’instant.')}</div>`) : '<div class="skeleton"><span class="spin"></span></div>'}</div></section>
        <section class="card"><div class="card-head sm"><h2>${t('Branches en parallèle')}</h2><button class="btn sm ghost" data-act="copy-new">${ic('plus', 16, 2)}${t('Nouvelle')}</button></div>
          <div id="copies" class="copies"></div></section>
      </div>
      ${g.changes.length ? `<section class="card git-diff" aria-label="${t('Différences')}">${S.change ? `<div class="diff-head"><button type="button" class="btn icon sm git-back" data-act="diff" data-path="${esc(S.change)}" aria-label="${t('Fermer le fichier')}">${ic('arrowLeft', 20, 2)}</button><span class="mono ellipsis grow">${esc(S.change)}</span>${diffSeg()}</div><div class="diffview">${renderDiff(S.diff, diffMode, { showNames: false })}</div>`
    : `<div class="empty">${t('Choisis un fichier pour voir ses changements.')}</div>`}</section>` : ''}</div>`;
    if ($('.git-diff .diffview')) $('.git-diff .diffview').scrollTop = scroll;
    if ($('#commit-msg')) $('#commit-msg').oninput = (e) => { S.commitMsg = e.target.value; keep(`commit|${slug}`, S.commitMsg); };
    // Sur un écran large, le premier fichier est ouvert d'office
    if (!S.change && g.changes.length && !S.autoDiff && matchMedia('(min-width: 1101px)').matches) { S.autoDiff = true; showDiff(g.changes[0].path); }
    if (!S.log) loadLog();
    page.drawCopies();
    if (!S.copies) page.loadCopies();
  }
  async function showDiff(path) {
    let diff;
    try { diff = (await api('GET', `${P}/git/diff?path=${enc(path)}`)).diff || t('(pas de différence affichable)'); } catch (e) { diff = e.message; }
    S.change = path; S.diff = diff;
    drawGit();
  }
  async function loadLog(more = false) {
    try {
      const list = await api('GET', `${P}/git/log?skip=${more ? S.log.length : 0}&n=30`);
      S.log = more ? S.log.concat(list) : list;
      S.logEnd = list.length < 30;
    } catch (_) { S.log = S.log || []; S.logEnd = true; }
    if (S.tab === 'git') drawGit();
  }
  async function showCommit(rev) {
    const d = document.createElement('dialog');
    d.className = 'wide';
    d.innerHTML = '<div class="skeleton"><span class="spin"></span></div>';
    document.body.append(d);
    d.addEventListener('close', () => d.remove());
    d.showModal();
    let c;
    try { c = await api('GET', `${P}/git/show?rev=${enc(rev)}`); } catch (e) { d.innerHTML = `<div class="notice err">${esc(e.message)}</div>`; return; }
    // Découpe du diff : par fichier, puis par bloc (@@), pour ne garder que ce qui correspond au filtre
    const chunks = [];
    for (const line of (c.diff || '').split('\n')) {
      if (line.startsWith('diff --git ') || !chunks.length) {
        chunks.push({ path: line.replace(/^diff --git a\/.* b\/(.*)$/, '$1'), head: [line], hunks: [] });
        continue;
      }
      const f = chunks[chunks.length - 1];
      if (line.startsWith('@@')) f.hunks.push([line]);
      else if (f.hunks.length) f.hunks[f.hunks.length - 1].push(line);
      else f.head.push(line);
    }
    let q = '';
    const total = c.files.length;
    d.innerHTML = `<div class="stack" style="gap:12px">
      <div class="row" style="justify-content:space-between;align-items:flex-start"><div style="min-width:0"><h2 style="margin:0 0 4px">${esc(c.message.split('\n')[0])}</h2>
        <span class="small muted"><span class="mono">${esc(c.hash.slice(0, 10))}</span> · ${esc(c.author)} · ${new Date(c.when * 1000).toLocaleString(LOCALE)}</span></div>
        <div class="row nowrap"><span id="cd-seg">${diffSeg()}</span><button class="btn icon" data-x="close" aria-label="${t('Fermer')}">${ic('x', 20)}</button></div></div>
      ${c.message.includes('\n') ? `<div class="quote">${esc(c.message.split('\n').slice(1).join('\n').trim())}</div>` : ''}
      <div class="cfilter"><label class="searchbox">${ic('search', 20, 2)}<span class="sr">${t('Filtrer le commit')}</span><input type="search" id="cd-q" placeholder="${t('Filtre rapide : nom de fichier ou code')}" autocomplete="off" spellcheck="false"></label>
        <span class="small muted" id="cd-n"></span></div>
      <div class="cfiles" id="cd-files">${c.files.map((f) => `<button type="button" class="chip sm" data-f="${esc(f.path)}" title="${esc(f.path)}">${esc(f.path.split('/').pop())} <span class="c-ok">+${f.add}</span>${f.del ? ` <span class="c-err">−${f.del}</span>` : ''}</button>`).join('')}</div>
      <div class="diffview tall" id="cd-diff"></div></div>`;
    const drawDiff = () => {
      const ql = q.trim().toLowerCase();
      let text = c.diff, nfiles = total;
      if (ql) {
        const out = [];
        nfiles = 0;
        for (const f of chunks) {
          const hunks = f.path.toLowerCase().includes(ql) ? f.hunks : f.hunks.filter((h) => h.slice(1).some((l) => l.toLowerCase().includes(ql)));
          if (!hunks.length && !f.path.toLowerCase().includes(ql)) continue;
          nfiles++;
          out.push(...f.head, ...hunks.flat());
        }
        text = out.join('\n');
      }
      const box = $('#cd-diff', d);
      box.innerHTML = ql && !nfiles ? `<div class="empty">${t('Rien ne correspond à « {q} » dans ce commit.', { q: esc(q.trim()) })}</div>` : renderDiff(text, diffMode);
      let hits = 0;
      if (ql) {
        // Surligne les occurrences dans le code et les noms de fichiers
        const walker = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
        const nodes = [];
        while (walker.nextNode()) if (walker.currentNode.nodeValue.toLowerCase().includes(ql)) nodes.push(walker.currentNode);
        for (const n of nodes.slice(0, 1500)) {
          const tx = n.nodeValue, frag = document.createDocumentFragment();
          let i = 0, j;
          while ((j = tx.toLowerCase().indexOf(ql, i)) >= 0) {
            frag.append(tx.slice(i, j));
            const m = document.createElement('mark');
            m.textContent = tx.slice(j, j + ql.length);
            frag.append(m);
            hits++;
            i = j + ql.length;
          }
          frag.append(tx.slice(i));
          n.replaceWith(frag);
        }
        box.querySelector('mark')?.scrollIntoView({ block: 'center' });
      }
      $('#cd-n', d).textContent = ql ? `${tp(nfiles, '{n} fichier sur {total}', '{n} fichiers sur {total}', { total })}${hits ? ` · ${tp(hits, '{n} occurrence', '{n} occurrences')}` : ''}` : `${tp(total, '{n} fichier', '{n} fichiers')} · +${c.files.reduce((a, f) => a + f.add, 0)} −${c.files.reduce((a, f) => a + f.del, 0)}`;
      $$('[data-f]', d).forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.f === q)));
    };
    drawDiff();
    const inp = $('#cd-q', d);
    let timer = null;
    inp.oninput = () => { clearTimeout(timer); timer = setTimeout(() => { q = inp.value; drawDiff(); }, 120); };
    inp.focus();
    d.onclick = (e) => {
      if (e.target === d) { d.close(); return; }
      const b = e.target.closest('[data-x], [data-act=diff-mode], [data-f]');
      if (!b) return;
      if (b.dataset.x === 'close') d.close();
      else if (b.dataset.f !== undefined) { q = q === b.dataset.f ? '' : b.dataset.f; inp.value = q; drawDiff(); }
      else { setDiffMode(b.dataset.m); $('#cd-seg', d).innerHTML = diffSeg(); drawDiff(); }
    };
  }
  async function branchMenu(anchor) {
    let b;
    try { b = await api('GET', `${P}/git/branches`); } catch (e) { fail(e); return; }
    menu(anchor, [
      ...b.local.map((x) => ({ label: x.current ? t('{name} (actuelle)', { name: x.name }) : x.name, icon: x.current ? 'check' : 'branch', run: () => { if (!x.current) checkout(x.name); } })),
      ...b.remote.slice(0, 10).map((r) => ({ label: t('{name} (distante)', { name: r }), icon: 'download', run: () => checkout(r) })),
      { label: t('Travailler sur une branche en parallèle…'), icon: 'branch', run: page.newCopy },
      { label: t('Nouvelle branche…'), icon: 'plus', run: async () => {
        const name = await ask({ title: t('Nouvelle branche'), label: t('Créée depuis {branch}', { branch: b.current }), placeholder: t('ma-fonctionnalite'), okLabel: t('Créer') });
        if (name) checkout(name, true);
      } },
    ]);
  }
  async function checkout(branch, create = false) {
    try {
      await api('POST', `${P}/git/checkout`, { branch, create });
      toast(create ? t('Branche {branch} créée', { branch }) : t('Passé sur {branch}', { branch: branch.replace(/^origin\//, '') }));
      S.log = null; S.change = null;
      await loadGit(); page.drawPane(); page.drawTabs(); page.drawPills(); page.refreshTree();
    } catch (e) { fail(e); }
  }

  /* --- dépôt distant --- */
  async function syncRemote(force = false) {
    let r;
    try { r = await api('POST', `${P}/git/fetch`, { force }); } catch (e) { if (force) fail(e); return; }
    if (S.left) return;
    if (force && r.ok === false && !r.skipped) toast(t('Dépôt distant injoignable : {output}', { output: r.output || '' }), true);
    if (!r.skipped || force) { await loadGit(); page.drawPills(); page.drawTabs(); if (S.tab === 'git') drawGit(); }
  }
  async function linkRemote() {
    const pick = await importDialog({ title: info.remote ? t('Changer de dépôt distant') : t('Relier à un dépôt distant'), allowUrl: true });
    if (!pick) return;
    const url = pick.url || pick.repo.clone_url;
    try {
      const g = await api('POST', `${P}/git/remote`, { url });
      info.remote = g.remote;
      S.git = g; S.log = null;
      const name = remoteInfo(g.remote, S.accounts).name;
      if (g.unrelated) toast(t('Relié à {name}, mais ce dépôt n’a aucun commit en commun avec le projet : vérifie que c’est le bon.', { name }), true);
      else if (!g.tracking) toast(t('Relié à {name}. La branche {branch} n’existe pas encore sur le dépôt : elle sera créée au prochain envoi.', { name, branch: g.branch }));
      else toast(t('Relié à {name} : {status}', { name, status: syncText(g) }));
      page.drawPills(); page.drawTabs(); if (S.tab === 'git') drawGit();
    } catch (e) { fail(e); }
  }

  Object.assign(page, { drawGit, goBack, linkRemote, loadGit, syncRemote });
  return {
    'side-diff': (el) => { S.autoDiff = true; page.setTab('git'); showDiff(el.dataset.path); },
    'git-back': () => goBack(),
    'diff-mode': (el) => { setDiffMode(el.dataset.m); drawGit(); },
    check: (el) => { if (el.checked) S.unchecked.delete(el.dataset.path); else S.unchecked.add(el.dataset.path); S.commitMsg = $('#commit-msg')?.value; drawGit(); },
    'check-all': (el) => { S.unchecked = el.checked ? new Set() : new Set(S.git.changes.map((c) => c.path)); S.commitMsg = $('#commit-msg')?.value; drawGit(); },
    branches: (el) => branchMenu(el),
    'log-more': () => loadLog(true),
    'commit-show': (el) => showCommit(el.dataset.rev),
    'link-remote': () => linkRemote(),
    'git-sync': async (el) => { el.disabled = true; await syncRemote(true); el.disabled = false; toast(t('Dépôt distant : {status}', { status: syncText(S.git) })); },
    'git-init': async () => {
      try { await api('POST', `${P}/git/init`); toast(t('Dépôt Git initialisé')); info.git = { branch: 'main', changes: 0 }; await loadGit(); page.drawPills(); page.drawTabs(); page.drawPane(); } catch (e) { fail(e); }
    },
    'diff-go': async (el) => {
      S.change = el.dataset.path;
      try { S.diff = (await api('GET', `${P}/git/diff?path=${enc(S.change)}`)).diff || t('(pas de différence affichable)'); } catch (e) { S.diff = e.message; }
      page.setTab('git');
    },
    diff: async (el) => {
      const path = el.dataset.path;
      S.commitMsg = $('#commit-msg')?.value;
      if (S.change === path) { S.change = null; drawGit(); return; }
      showDiff(path);
    },
    commit: async (el) => {
      const message = $('#commit-msg').value.trim();
      if (!message) { toast(t('Écris un message de commit'), true); $('#commit-msg').focus(); return; }
      const all = S.git.changes.map((c) => c.path);
      const paths = all.filter((p) => !S.unchecked.has(p));
      el.disabled = true;
      try {
        await api('POST', `${P}/git/commit`, { message, push: el.dataset.push === '1', paths });
        toast(S.git.remote && el.dataset.push === '1' ? t('Commit validé et poussé') : t('Commit validé'));
        $('#commit-msg').value = '';
        S.commitMsg = ''; keep(`commit|${slug}`, '');
        S.change = null; S.autoDiff = false; S.log = null; S.unchecked = new Set();
      } catch (e) { fail(e); }
      await loadGit(); drawGit(); page.drawTabs(); page.drawPills();
    },
    suggest: async (el) => {
      el.disabled = true;
      el.innerHTML = `<span class="spin"></span>${t('{agent} rédige…', { agent: agentShort(agentsInfo?.default_agent) })}`;
      try { const r = await api('POST', `${P}/git/suggest`); S.commitMsg = r.message; keep(`commit|${slug}`, r.message); if ($('#commit-msg')) $('#commit-msg').value = r.message; } catch (e) { fail(e); }
      el.disabled = false;
      el.innerHTML = `${ic('spark', 14)}${t('Rédiger avec {agent}', { agent: agentShort(agentsInfo?.default_agent) })}`;
    },
    pull: async () => { try { const r = await api('POST', `${P}/git/pull`); toast(r.output || t('À jour')); await loadGit(); drawGit(); page.drawPills(); } catch (e) { fail(e); } },
  };
}
