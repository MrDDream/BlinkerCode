// Page d’un projet : en-tête, onglets, aperçu, terminal du bas. Chaque onglet a son fichier (project-….js).
import { t, tp } from '../i18n.js';
import { esc } from '../load.js';
import { renderMarkdown } from '../md.js';
import { onLive } from '../live.js';
import { $, $$, ago, api, DEPLOY, DN, enc, every, fail, ic, isStale, onLeave, routeGen, setHTML, since, toast, webUrl } from './core.js';
import {
  ACT_DOT, agentId, agentOn, agentPref, agentReposOf, agentSessionOf, agentShort, aiAgents, claudeOn, deployStatus, isOther, loadAgents, setAgentPref,
} from './agents.js';
import { brQ, claudeHash, FREE, projectIcon } from './common.js';
import { modeLabel, sessionStatus } from './status.js';
import { closePop, copyText, menu } from './menus.js';
import { filesPart, highlight } from './project-files.js';
import { deployApp, withTrust } from './launch.js';
import { bind, route } from './router.js';
import { takeDraft } from './site.js';
import { keep, kept } from './drafts.js';
import { mountTerminal } from './term.js';
import { remoteInfo } from './forges.js';
import { deleteProject } from './projects.js';
import { gitPart } from './project-git.js';
import { agentsPart } from './project-agents.js';
import { chatPart } from './project-chat.js';
import { deployPart } from './project-deploy.js';
import { settingsPart } from './project-settings.js';

// Libellés évalués au rendu (langue de l’interface)
const TABS = [['apercu', () => t('Aperçu'), 'eye'], ['claude', () => t('Agents'), 'spark'], ['fichiers', () => t('Fichiers'), 'folder'], ['git', () => 'Git', 'branch'], ['deploiement', () => t('Déploiement'), 'upload'], ['reglages', () => t('Réglages'), 'sliders']];
const chatPref = () => { try { return localStorage.getItem('blinkercode.aview') === 'term' ? 'term' : 'chat'; } catch (_) { return 'chat'; } };

export async function viewProject(main, slug, tab, query) {
  const gen = routeGen;
  const P = `/api/projects/${enc(slug)}`;
  const [loaded] = await Promise.all([api('GET', P), loadAgents()]);
  if (isStale(gen)) return;
  const qAgent = new URLSearchParams(query || '').get('agent');
  const draft = takeDraft(slug);
  const S = {
    info: loaded,
    tab: TABS.some((t) => t[0] === tab) ? tab : 'apercu',
    // Onglet Agents : conversation lisible ou terminal ; dernier état reçu de la conversation
    view: chatPref(), chat: null, chatKey: '', chatGen: 0, md: new Map(), files: [], pinned: true,
    expanded: new Set(['']), children: new Map(), sel: null, selDir: false, file: null, editing: false,
    git: null, change: null, diff: '', claude: null, claudeKey: '',
    termTarget: 'project', disposeTerm: null, termGen: 0, drawer: false, left: false,
    cm: null, pvGen: 0, mdSource: false, gotoLine: 0, search: null, searchView: false,
    unchecked: new Set(), log: null, logEnd: false, liveKey: null, tasksKey: '', tasks: [], commands: null,
    cf: { logs: null, follow: false, envs: null, reveal: new Map(), deps: null, images: null },
    draftMsg: '', taskDraft: kept(`task|${slug}`).text, commitMsg: kept(`commit|${slug}`).text, repo: null, repoKey: '', repoGen: 0, disposeRepo: null, cmdsDrawn: false, accounts: [],
    // Branche affichée dans l'onglet Claude (null : dossier principal) et copies de travail des branches
    br: new URLSearchParams(query || '').get('branche') || null, copies: null,
    // Agent affiché dans l'onglet Agents : Claude Code, Codex ou Antigravity (chacun sa session tmux, son terminal,
    // son historique)
    agent: qAgent ? agentId(qAgent) : agentPref(slug),
  };
  if (qAgent) setAgentPref(slug, S.agent);
  // IA choisie mais ni installée ni ouverte dans ce projet : une autre (Claude s'il est là, sinon la première installée)
  if (isOther(S.agent) && !agentOn(S.agent) && !agentSessionOf(slug, S.agent)) S.agent = claudeOn() ? 'claude' : aiAgents()[0];
  if (S.agent === 'claude' && !claudeOn() && !agentSessionOf(slug, 'claude') && aiAgents()[0] !== 'claude') S.agent = aiAgents()[0];
  const BQ = () => brQ(S.br, S.agent);
  // Message en cours : un par conversation (branche et IA), retrouvé en revenant
  const draftKey = () => `chat|${slug}|${S.br || ''}|${S.agent}`;
  const keepMsg = () => keep(draftKey(), S.draftMsg, S.files);
  const loadMsg = () => { const d = kept(draftKey()); S.draftMsg = d.text; S.files = d.files; };
  loadMsg();
  if (draft.text || draft.files.length) { S.draftMsg = [S.draftMsg.trim(), draft.text].filter(Boolean).join('\n\n'); S.files.push(...draft.files); keepMsg(); } // préparé ailleurs
  const isAlt = () => isOther(S.agent);
  // Le choix de l'agent n'apparaît que si plusieurs sont installés (ou un autre déjà ouvert dans ce projet)
  const showAgentSwitch = () => aiAgents().length > 1 || agentReposOf(slug).some((r) => r.agent !== S.agent);
  const info = S.info;
  // Ce que les parties de la page partagent : chacune y ajoute les fonctions dont les autres ont besoin
  const page = { S, P, slug, info, main };
  onLeave(() => { S.left = true; S.chatGen++; clearTimeout(S.chatTimer); S.termGen++; if (S.disposeTerm) S.disposeTerm(); S.repoGen++; if (S.disposeRepo) S.disposeRepo(); S.siteGen = -1; S.disposeSite?.(); });

  try { localStorage.setItem('blinkercode.lastp', slug); } catch (_) { /* rien */ }
  main.classList.add('proj');
  main.dataset.tab = S.tab;
  const headHtml = `<header class="pbar">
      <a class="btn icon pback" href="#/projets" aria-label="${t('Tous les projets')}">${ic('arrowLeft', 22, 2)}</a>
      <span id="phead-icon">${projectIcon(info)}</span>
      <div class="pbar-t"><h1 class="ellipsis" title="${esc(info.path)}">${esc(info.name)}</h1><div class="pbar-s" id="psub"></div></div>${slug === FREE ? '' : `<button type="button" class="btn icon" data-act="site" aria-label="${t('Voir le site')}" title="${t('Voir le site')}">${ic('globe', 20, 2)}</button>`}
      <div class="ptabs" role="tablist" aria-label="${t('Vues du projet')}" id="tabs"></div>
      <span class="grow"></span>
      <button class="btn icon" data-act="more" aria-label="${t('Plus d’actions')}">${ic('dotsV', 22)}</button>
    </header>`;
  main.innerHTML = `
    ${headHtml}
    ${info.app_suggestion ? `<div class="notice row" style="justify-content:space-between">${t('L’application {tool} « {name} » utilise ce dépôt.', { tool: DN(), name: esc(info.app_suggestion.name) })}<button class="btn sm" data-act="link" data-uuid="${esc(info.app_suggestion.uuid)}">${t('Relier ce projet')}</button></div>` : ''}
    <div id="sbar"></div>
    <div id="pane"></div>
    <section class="drawer" id="drawer" hidden aria-label="Terminal">
      <div class="drawer-head"><div class="row" role="group" aria-label="${t('Choisir le terminal')}" id="drawer-targets" style="gap:6px"></div>
        <span class="small muted grow hide-sm">${t('Le shell reste ouvert (tmux) même si tu fermes la page.')}</span>
        <button class="btn icon sm ghost" data-act="term-close" aria-label="${t('Fermer le terminal')}">${ic('x', 16)}</button></div>
      <div class="drawer-body" id="termbox"></div>
    </section>`;

  /* --- état et en-tête --- */
  const gitSum = () => {
    if (S.git) return S.git.repo ? { branch: S.git.branch, n: S.git.changes.length } : null;
    return info.git ? { branch: info.git.branch, n: info.git.changes } : null;
  };
  function drawPills() {
    if (S.left) return;
    drawSideGit();
    if ($('#psub')) {
      const g = gitSum(), d = info.app ? deployStatus(info.app) : null;
      setHTML($('#psub'), `${g ? `<button type="button" data-act="branches" aria-haspopup="menu" title="${t('Changer de branche')}">${ic('branch', 14, 2)}<span class="ellipsis">${esc(g.branch)}</span></button>` : ''}${d ? `<span class="row nowrap"><span class="dot ${d.dot}"></span>${esc(d.short)}</span>` : ''}`);
    }
  }
  function drawSbar() {
    if (S.left || !$('#sbar')) return;
    const c = S.claude;
    let h = '';
    if (!c) h = '';
    else if (!c.running) {
      h = ''; // lancer Claude : bouton « Claude » en haut de la page
    } else if (c.phase === 'question') {
      h = `<div class="sbar warn" role="alert">${ic('spark', 22, 2)}<span class="grow" style="min-width:0"><b>${t('Claude attend une réponse')}</b> · <span class="mono small">${esc(c.question)}</span></span>
        <button class="btn" data-act="answer" data-q="${esc(c.question)}" data-v="n">${t('Non')}</button><button class="btn primary" data-act="answer" data-q="${esc(c.question)}" data-v="y">${t('Oui')}</button></div>`;
    } else if (c.phase === 'starting') {
      h = `<div class="sbar"><span class="spin" style="color:var(--warn)"></span><span class="grow">${t('Démarrage de Claude…')}</span><button class="btn sm danger" data-act="stop">${t('Arrêter')}</button></div>`;
    } else if (c.phase === 'exited') {
      h = `<div class="sbar err" role="alert"><span class="dot err"></span><span class="grow">${t('Claude s’est arrêté (code {code})', { code: esc(c.exit_code) })}</span>
        <button class="btn sm" data-act="tab" data-tab="claude">${t('Journal')}</button><button class="btn sm primary" data-act="restart">${t('Relancer la session')}</button><button class="btn sm ghost" data-act="close-session">${t('Fermer')}</button></div>`;
    } else {
      h = `<div class="sbar ok"><span class="dot ok"></span><span class="grow" style="min-width:0">${c.url ? t('Claude prêt') : t('Claude actif')} · ${esc(modeLabel(c.mode))} · ${t('depuis {when}', { when: since(c.started) })}</span>
        ${c.url ? `<button class="btn sm" data-act="qr">${ic('qr', 14)}${t('QR code')}</button><button class="btn sm" data-act="copy">${ic('copy', 14)}${t('Copier le lien')}</button>` : ''}
        <a class="btn sm" href="${esc(c.url || 'https://claude.ai/code')}" target="_blank" rel="noopener">${ic('external', 14)}${t('Ouvrir')}</a>
        <button class="btn sm danger" data-act="stop">${ic('stop', 14)}${t('Arrêter')}</button></div>`;
    }
    $('#sbar').innerHTML = h;
  }
  function drawTabs() {
    if (S.left || !$('#tabs')) return;
    const g = gitSum();
    // Icône (affichée sur mobile, au-dessus du libellé) + pastille : modifications Git, Claude ouvert
    $('#tabs').innerHTML = TABS.filter(([id]) => id !== 'deploiement' || DEPLOY.provider).map(([id, l, icon]) => `<button type="button" role="tab" data-act="tab" data-tab="${id}" aria-selected="${id === S.tab}"><span class="ti">${ic(icon, 22, 2)}${id === 'git' && g?.n ? `<span class="badge">${g.n}</span>` : ''}${id === 'claude' && (S.claude?.running || S.repo?.claude || agentReposOf(slug).length) ? `<span class="dot ${S.claude?.running ? sessionStatus(S.claude).dot : agentReposOf(slug).some((x) => x.status === 'waiting') ? 'warn' : 'ok'}"></span>` : ''}</span><span class="tl">${l()}</span></button>`).join('');
    // Sur un écran étroit, l'onglet actif reste visible si la barre défile
    const cur = $('#tabs [aria-selected="true"]');
    if (cur && $('#tabs').scrollWidth > $('#tabs').clientWidth) cur.scrollIntoView({ block: 'nearest', inline: 'center' });
  }
  function setTab(tab) {
    if (S.left) return;
    if (S.editing && S.cm) S.draft = S.cm.getValue();
    if (S.tab === 'claude' && tab !== 'claude') page.disposeRepoTerm();
    if (tab !== S.tab || !$('#pane').hasChildNodes()) {
      S.tab = tab;
      history.replaceState(null, '', tab === 'claude' ? claudeHash(slug, S.br, S.agent) : `#/projets/${enc(slug)}/${tab}`);
    }
    closePop();
    main.dataset.tab = S.tab;
    drawTabs();
    drawSbar();
    drawPane();
  }
  function drawPane() {
    if (S.left) return;
    if (S.tab === 'apercu') drawOverview();
    else if (S.tab === 'fichiers') { page.drawFilesLayout(); page.drawTree(); page.drawPreview(); }
    else if (S.tab === 'git') { page.drawGit(); page.loadGit().then(() => { page.drawGit(); drawTabs(); drawPills(); }); }
    else if (S.tab === 'claude') page.drawClaudeTab();
    else if (S.tab === 'deploiement') page.drawDeploy();
    else page.drawSettings();
  }

  /* --- aperçu --- */
  async function drawOverview() {
    $('#pane').innerHTML = `<div class="ov">
      <section class="card" style="overflow:hidden"><div class="card-head sm"><h2 id="doc-t">CLAUDE.md</h2><span id="doc-act"></span></div><div id="doc" class="doc-scroll" tabindex="0"><div class="skeleton"><span class="spin"></span></div></div></section>
      <div class="stack" style="gap:16px">
        <section class="card" style="overflow:hidden"><div class="card-head sm"><h2>${t('Activité')}</h2></div><ol class="feed" id="ov-act"><li class="none"><span class="spin"></span></li></ol></section>
        <section class="card" style="overflow:hidden"><div class="card-head sm"><h2>${t('Modifications en cours')}</h2></div><div id="ov-changes"><div class="skeleton"><span class="spin"></span></div></div></section>
      </div></div>`;
    const here = () => !S.left && S.tab === 'apercu' && $('#doc');
    // activité : en haut de la colonne, sans attendre le reste
    api('GET', `/api/activity?project=${enc(slug)}&limit=8`).then((acts) => {
      if (!here()) return;
      $('#ov-act').innerHTML = acts.length ? acts.map((a) => `<li><span class="dot ${ACT_DOT[a.kind] || ''}" aria-hidden="true"></span><span class="t">${esc(a.text)}</span><span class="w">${ago(a.t)}</span></li>`).join('')
        : `<li class="none small">${t('Rien pour l’instant.')}</li>`;
    }).catch(() => { if (here()) $('#ov-act').innerHTML = `<li class="none small">${t('Rien pour l’instant.')}</li>`; });
    // document de contexte
    await page.loadDir('');
    if (!here()) return;
    const docNode = (S.children.get('') || []).find((n) => /^claude\.md$/i.test(n.name)) || (S.children.get('') || []).find((n) => /^readme\.md$/i.test(n.name));
    if (docNode) {
      try {
        const f = await api('GET', `${P}/file?path=${enc(docNode.path)}`);
        if (!here()) return;
        $('#doc-t').textContent = docNode.name;
        $('#doc-act').innerHTML = `<button class="btn tonal" data-act="edit-doc" data-path="${esc(docNode.path)}">${ic('edit', 18, 2)}${t('Modifier')}</button>`;
        let html;
        try { html = `<div class="md card-pad">${await renderMarkdown(f.content || '', { base: P, path: docNode.path })}</div>`; } catch (_) {
          html = `<pre class="code doc">${highlight(docNode.path, f.content || '')}</pre>`;
        }
        if (!here()) return;
        $('#doc').innerHTML = html;
      } catch (e) { $('#doc').innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
    } else {
      $('#doc').innerHTML = `<div class="empty stack" style="align-items:center;gap:14px"><span>${t('Pas encore de {file} : c’est là que tu donnes à Claude le contexte du projet.', { file: '<span class="mono">CLAUDE.md</span>' })}</span>
        <button class="btn primary" data-act="create-doc">${ic('filePlus', 15)}${t('Créer {file}', { file: 'CLAUDE.md' })}</button></div>`;
    }
    // modifications
    await page.loadGit();
    if (!here()) return;
    drawTabs(); drawPills();
    const g = S.git;
    if (!g.repo) {
      $('#ov-changes').innerHTML = `<div class="card-pad stack" style="gap:10px"><span class="small muted">${t('Ce dossier n’est pas un dépôt Git.')}</span><div><button class="btn sm" data-act="git-init">${t('Initialiser Git')}</button></div></div>`;
    } else if (!g.changes.length) {
      $('#ov-changes').innerHTML = `<div class="empty-ok small">${ic('check', 16, 2)}${t('Tout est validé')}${g.log[0] ? ` · ${t('dernier commit {when}', { when: ago(Number(g.log[0].when)) })}` : ''}</div>`;
    } else {
      $('#ov-changes').innerHTML = `<div class="stack" style="gap:1px;padding:6px">${g.changes.slice(0, 6).map((c) => `<button class="change" data-act="diff-go" data-path="${esc(c.path)}">
          <span class="k ${c.kind === 'A' ? 'c-ok' : c.kind === 'D' ? 'c-err' : 'c-warn'}">${esc(c.kind)}</span><span class="p">${esc(c.path)}</span><span class="small"><span class="c-ok">+${c.add}</span>${c.del ? ` <span class="c-err">−${c.del}</span>` : ''}</span></button>`).join('')}
        ${g.changes.length > 6 ? `<span class="small muted" style="padding:4px 12px">${tp(g.changes.length - 6, 'et {n} autre', 'et {n} autres')}</span>` : ''}</div>
        <div class="card-pad" style="padding-top:6px"><button class="btn tonal" style="width:100%" data-act="tab" data-tab="git">${ic('eye', 18, 2)}${tp(g.changes.length, 'Voir la modification', 'Voir les {n} modifications')}</button></div>`;
    }
  }
  // Pastilles des agents ouverts dans ce projet
  function drawDots() {
    for (const el of $$('.agsel [data-dot]')) {
      const r = agentReposOf(slug).find((x) => x.agent === el.dataset.dot && (x.branch || null) === S.br);
      el.hidden = !r;
      if (r) el.className = `dot ${r.status === 'waiting' ? 'warn' : r.status === 'busy' ? 'accent' : 'ok'}`;
    }
  }
  // Colonne de droite : modifications Git et application en ligne
  function drawSideGit() {
    const box = $('#side-git'), app = $('#side-app');
    if (!box) return;
    const ch = S.git?.changes || [], add = ch.reduce((a, c) => a + c.add, 0), del = ch.reduce((a, c) => a + c.del, 0);
    const files = tp(ch.length, '{n} fichier', '{n} fichiers');
    box.hidden = !ch.length;
    setHTML(box, `<div class="card-head sm"><h2>${t('Modifications')}</h2><span class="small muted">${files}</span></div>
      <div class="sg-list">${ch.slice(0, 6).map((c) => `<button type="button" class="change" data-act="side-diff" data-path="${esc(c.path)}" title="${esc(c.path)}"><span class="k ${c.kind === 'A' ? 'c-ok' : c.kind === 'D' ? 'c-err' : 'c-warn'}">${esc(c.kind)}</span><span class="p"><bdi>${esc(c.path)}</bdi></span><span class="nowrap"><span class="c-ok">+${c.add}</span>${c.del ? ` <span class="c-err">−${c.del}</span>` : ''}</span></button>`).join('')}
      ${ch.length > 6 ? `<span class="small muted">${tp(ch.length - 6, 'et {n} autre', 'et {n} autres')}</span>` : ''}</div>
      <button type="button" class="btn primary" data-act="tab" data-tab="git">${t('Relire et valider')}</button>`);
    const g = $('#chat-git');
    if (g) { g.hidden = !ch.length; setHTML(g, `${ic('branch', 18, 2)}<span class="grow">${t('{files} à relire', { files })}</span><span class="c-ok">+${add}</span><span class="c-err">−${del}</span>${ic('chevron', 18, 2)}`); }
    app.hidden = !info.app;
    if (info.app) {
      const d = deployStatus(info.app), url = (info.app.fqdn || '').split(',').map((f) => webUrl(f)).filter(Boolean)[0];
      setHTML(app, `<div class="card-head sm"><h2>${esc(d.short)}</h2><span class="dot ${d.dot}"></span></div>
        ${url ? `<a class="ellipsis" href="${esc(url)}" target="_blank" rel="noopener">${esc(url.replace(/^https?:\/\//, ''))}</a>` : ''}
        ${S.git?.ahead ? `<p class="small muted">${tp(S.git.ahead, '{n} commit à pousser', '{n} commits à pousser')}</p>` : ''}
        <button type="button" class="btn" data-act="deploy">${ic('upload', 18, 2)}${t('Déployer')}</button>`);
    }
  }
  main.onsubmit = async (e) => {
    if (e.target.id === 'fsearch') { e.preventDefault(); page.runSearch(e.target.q.value); return; }
    if (e.target.id === 'chat-form') { e.preventDefault(); page.sendChat(); return; }
    if (e.target.id === 'task-form') {
      e.preventDefault();
      const prompt = $('#task-prompt').value.trim();
      if (!prompt) { toast(t('Écris la consigne'), true); $('#task-prompt').focus(); return; }
      const btn = $('button', e.target);
      btn.disabled = true;
      try {
        const agent = $('#task-agent')?.value || page.taskAgent();
        const task = await withTrust((trust) => api('POST', `${P}/tasks`, { prompt, mode: $('#task-mode').value, trust, agent }));
        S.taskDraft = ''; keep(`task|${slug}`, '');
        $('#task-prompt').value = '';
        S.tasks = [task, ...S.tasks.filter((x) => x.id !== task.id)];
        page.drawTasks();
        toast(isOther(task.agent) ? t('Tâche confiée à {agent} : tu seras prévenu à la fin', { agent: agentShort(task.agent) }) : t('Tâche confiée à Claude : tu seras prévenu à la fin'));
      } catch (err) { fail(err); }
      btn.disabled = false;
      return;
    }
    if (e.target.id !== 'psettings') return;
    e.preventDefault();
    const f = e.target;
    try {
      const body = { name: f.name.value.trim(), description: f.description.value, ...(f.coolify ? { app_id: f.coolify.value } : {}) };
      // Étiquettes : enregistrées seulement si tu les as modifiées (sinon elles restent détectées automatiquement)
      if (page.pick.tgDirty) body.tags = page.pick.tg;          // null = retour à la détection
      if (page.pick.pfDirty) body.platforms = page.pick.pf;
      await api('PATCH', P, body);
      // Les commandes ne sont enregistrées qu'une fois chargées : sinon on effacerait la liste.
      if (S.cmdsDrawn) S.commands = { ...S.commands, saved: await api('PUT', `${P}/commands`, { commands: page.cmdRowsValue() }) };
      toast(t('Réglages enregistrés'));
      route();
    } catch (err) { fail(err); }
  };

  /* --- terminal (volet du bas) --- */
  function drawDrawerHead() {
    if (S.left || !$('#drawer-targets')) return;
    const running = S.claude?.running;
    if (S.termTarget === 'claude' && !running) {
      S.termTarget = 'project';
      if (S.drawer) { mountDrawer(); return; }
    }
    $('#drawer-targets').innerHTML = `<button class="chip" data-act="term" data-t="project" aria-pressed="${S.termTarget === 'project'}">${t('Shell du projet')}</button>
      ${running ? `<button class="chip" data-act="term" data-t="claude" aria-pressed="${S.termTarget === 'claude'}">${t('Session Claude')}</button>` : ''}`;
  }
  async function mountDrawer() {
    const g = ++S.termGen;
    if (S.disposeTerm) { S.disposeTerm(); S.disposeTerm = null; }
    drawDrawerHead();
    let d;
    try { d = await mountTerminal($('#termbox'), S.termTarget, slug); } catch (e) {
      if (g === S.termGen && $('#termbox')) $('#termbox').innerHTML = `<div class="empty">${esc(e.message)}</div>`;
      return;
    }
    if (S.left || g !== S.termGen || !S.drawer) d(); else S.disposeTerm = d;
  }
  function openDrawer(target) {
    if (target) S.termTarget = target;
    S.drawer = true;
    $('#drawer').hidden = false;
    main.classList.add('with-drawer');
    mountDrawer();
  }
  function closeDrawer() {
    S.drawer = false;
    S.termGen++;
    if (S.disposeTerm) { S.disposeTerm(); S.disposeTerm = null; }
    $('#drawer').hidden = true;
    main.classList.remove('with-drawer');
  }
  Object.assign(page, { BQ, draftKey, keepMsg, loadMsg, drawDots, drawDrawerHead, drawPane, drawPills, drawSbar, drawSideGit, drawTabs, isAlt, openDrawer, setTab, showAgentSwitch });
  // Actions des boutons (data-act), par partie
  bind(main, {
    ...filesPart(page),
    ...gitPart(page),
    ...agentsPart(page),
    ...chatPart(page),
    ...deployPart(page),
    ...settingsPart(page),
    tab: (el) => setTab(el.dataset.tab),
    site: () => { location.hash = `#/site/${enc(slug)}`; },
    more: (el) => menu(el, [
      { label: S.drawer ? t('Fermer le terminal du projet') : t('Terminal du projet (Ctrl `)'), icon: 'term', run: () => (S.drawer ? closeDrawer() : openDrawer()) },
      { label: t('Commandes favorites…'), icon: 'play', run: () => page.cmdsMenu(main.querySelector('[data-act=more]')) },
      info.app ? { label: t('Déployer sur {tool}', { tool: DEPLOY.name }), icon: 'upload', run: () => deployApp(info.app_id, info.name) } : null,
      info.remote ? { label: t('Ouvrir le dépôt'), icon: 'external', run: () => window.open(remoteInfo(info.remote).web, '_blank', 'noopener') } : null,
      (S.git?.repo ?? info.git) ? { label: info.remote ? t('Changer de dépôt distant…') : t('Relier à un dépôt distant…'), icon: 'branch', run: page.linkRemote } : null,
      { label: t('Copier le chemin'), icon: 'copy', run: () => copyText(info.path, t('Chemin copié')) },
      { label: t('Réglages du projet'), icon: 'sliders', run: () => setTab('reglages') },
      { label: t('Supprimer le projet…'), icon: 'trash', danger: true, run: () => deleteProject(info, () => { location.hash = '#/projets'; }) },
    ]),
    'term-toggle': () => (S.drawer ? closeDrawer() : openDrawer()),
    'term-close': closeDrawer,
    term: (el) => { if (el.dataset.t !== S.termTarget) { S.termTarget = el.dataset.t; mountDrawer(); } },
    'see-term': () => openDrawer('claude'),
    'copy-path': () => copyText(info.path, t('Chemin copié')),
  });

  /* --- démarrage --- */
  api('GET', '/api/forges').then((l) => { S.accounts = l; drawPills(); }).catch(() => {});
  page.syncRemote();
  every(180000, () => page.syncRemote());
  drawPills();
  drawTabs();
  setTab(S.tab);
  api('GET', `/api/tasks?project=${enc(slug)}&limit=10`).then((list) => { S.tasks = list; page.drawTasks(); }).catch(() => {});
  // Direct : la session de ce projet et ses tâches. Le journal, lui, est relu toutes les 2,5 s quand l’onglet Claude est ouvert.
  onLeave(onLive((st) => {
    const ak = JSON.stringify((st.repos || []).filter((x) => x.slug === slug).map((x) => [x.agent, x.branch, x.claude, x.status, x.question]));
    if (ak !== S.aiKey) { S.aiKey = ak; drawPills(); drawTabs(); drawDots(); if (page.chatOn()) page.pollChat(); }
    const s = st.sessions.find((x) => x.slug === slug);
    const k = s ? JSON.stringify([s.phase, s.url, s.question, s.mode, s.exit_code]) : 'off';
    if (k !== S.liveKey) { S.liveKey = k; page.loadClaude(); }
    const mine = st.tasks.filter((t) => t.slug === slug);
    const tk = JSON.stringify(mine.map((t) => [t.id, t.status, t.last]));
    if (tk !== S.tasksKey) {
      const finished = S.tasksKey && mine.some((t) => t.status !== 'running' && S.tasks.find((x) => x.id === t.id)?.status === 'running');
      S.tasksKey = tk;
      const ids = new Set(mine.map((t) => t.id));
      S.tasks = [...mine, ...S.tasks.filter((t) => !ids.has(t.id))].sort((a, b) => b.started - a.started).slice(0, 10);
      page.drawTasks();
      if (finished) { page.loadGit().then(() => { drawTabs(); drawPills(); if (S.tab === 'git') page.drawGit(); }); if (S.tab === 'fichiers') page.refreshTree(); }
    }
  }));
  page.loadRepo();
  every(3000, () => { if (S.tab === 'claude') page.loadRepo(); });
  every(10000, () => { if (S.tab === 'claude' || S.tab === 'git') page.loadCopies(); });
  every(60000, () => { if (S.claude?.running) drawSbar(); }); // « depuis X min »
  every(3000, () => { if (S.tab === 'deploiement' && S.cf.follow) page.loadLogs(); });
  if (!S.git) page.loadGit().then(() => { if (!S.left) { drawTabs(); drawPills(); } });
  const wanted = new URLSearchParams(query || '').get('fichier');
  if (wanted) page.openInFiles(wanted);
  every(20000, async () => {
    if (S.tab === 'fichiers') page.refreshTree();
    if (S.tab !== 'claude') page.loadRepo();
    if (S.tab !== 'git') { await page.loadGit(); drawTabs(); drawPills(); }
  });
  const onKeys = (e) => {
    if (document.querySelector('dialog[open]')) return;
    const k = e.key.toLowerCase();
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && k === 'p') { e.preventDefault(); page.openFinder(); }
    else if ((e.ctrlKey || e.metaKey) && e.shiftKey && k === 'f') {
      e.preventDefault();
      if (S.tab !== 'fichiers') setTab('fichiers');
      $('#fsearch input')?.focus();
    } else if (e.ctrlKey && (e.key === '`' || e.code === 'Backquote')) { e.preventDefault(); if (S.drawer) closeDrawer(); else openDrawer(); }
  };
  const onDigit = (ev) => {
    const i = '123456'.indexOf(ev.detail.key);
    if (i >= 0 && TABS[i]) { ev.detail.preventDefault(); setTab(TABS[i][0]); }
  };
  document.addEventListener('keydown', onKeys);
  document.addEventListener('blinkercode-key', onDigit);
  const onTasksChanged = () => api('GET', `/api/tasks?project=${enc(slug)}&limit=10`).then((list) => { S.tasks = list; page.drawTasks(); }).catch(() => {});
  document.addEventListener('tasks-changed', onTasksChanged);
  const onPast = () => { if (S.tab === 'claude') page.drawAgentHistory(); };
  document.addEventListener('past-pref', onPast);
  onLeave(() => { document.removeEventListener('keydown', onKeys); document.removeEventListener('blinkercode-key', onDigit); document.removeEventListener('tasks-changed', onTasksChanged); document.removeEventListener('past-pref', onPast); });
}
