// Page d’un projet — Agents : sessions, terminal, copies de travail, historique.
import { handoverDialog } from './handover.js';
import { mountSite } from './site.js';
import { t, tp } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, ago, api, confirmBox, enc, fail, ic, setHTML, toast } from './core.js';
import {
  agentDefaultMode, agentId, agentLogo, agentModes, agentOn, agentReposOf, agentSessionOf, agentShort, agentsInfo, aiAgents, availableAgents, chooseAgent,
  claudeOn, isOther, permTitle, rcOn, rcOpened, rcSite, setAgentPref, startClaude, stopClaude,
} from './agents.js';
import { brQ, claudeHash, ctxPill, FREE, killText, openTask, openTranscript, taskRows } from './common.js';
import { sessionStatus } from './status.js';
import { keep } from './drafts.js';
import { growArea } from './home.js';
import { contPref, defaultMode, startDialog } from './launch.js';
import { mountTerminal } from './term.js';
import { archiveButton, archived, loadPersonal, pinButton } from './personal.js';
import { AGENT_IDS, AGENT_LABELS } from './names.js';
import { closePop, copyText, drawQr, menu, popover } from './menus.js';
import { answerClaude } from './direct.js';

// Projet pour lequel l'utilisateur a demandé à démarrer Claude (bouton « Ouvrir Claude », cartes de la page Sessions).
// Sans cette demande, l'onglet Claude se contente d'afficher la session si elle existe déjà.
export let claudeStartFor = null;
export const setClaudeStart = (v) => { claudeStartFor = v; };  // un module ne modifie pas la variable d’un autre
document.addEventListener('click', (e) => {
  const a = e.target.closest?.('[data-claude-start]');
  if (a) claudeStartFor = a.dataset.claudeStart;
}, true);
// Onglet Agents : vue « conversation » (défaut) ou « terminal », mémorisée sur cet appareil
// Conversation centrée (lecture confortable) ou sur toute la largeur, au choix, retenu sur cet appareil
const wideChat = () => { try { return localStorage.getItem('blinkercode.wide') === '1'; } catch (_) { return false; } };
const wideLabel = (on) => (on ? t('Recentrer la conversation') : t('Élargir la conversation'));

/** `page` : ce que les parties de la page partagent (état, projet, fonctions des autres parties). */
export function agentsPart(page) {
  const { S, P, slug, info } = page;
  /* --- Claude --- */
  async function loadClaude() {
    const req = (S.claudeReq = (S.claudeReq || 0) + 1);
    let c;
    try { c = await api('GET', `${P}/claude`); } catch (_) { return; }
    if (S.left || req !== S.claudeReq) return; // une requête plus récente est partie entre-temps
    S.claude = c;
    const { output, ...meta } = c;
    const key = JSON.stringify(meta);
    const outChanged = output !== S.claudeOut;
    S.claudeOut = output;
    if (key !== S.claudeKey) {
      S.claudeKey = key;
      page.drawSbar(); page.drawPills(); page.drawTabs();
      if (S.tab === 'claude') drawClaudeTab();
      if (S.drawer) page.drawDrawerHead();
    } else if (outChanged && S.tab === 'claude') {
      const j = $('#journal');
      if (j) {
        const atEnd = j.scrollHeight - j.scrollTop - j.clientHeight < 24;
        j.textContent = output || '';
        if (atEnd) j.scrollTop = j.scrollHeight;
      }
    }
  }
  /* Session interactive « du dépôt » : tmux nommé comme le dossier, Claude lancé dedans */
  async function loadRepo() {
    let r;
    const br = S.br, ag = S.agent;
    try { r = await api('GET', `${P}/claude/repo${page.BQ()}`); } catch (e) {
      // Copie de la branche supprimée entre-temps : retour au dossier principal
      if (e.status === 404 && br && br === S.br) pickBranch(null);
      return;
    }
    if (S.left || br !== S.br || ag !== S.agent) return;
    if (S.tab === 'claude' && S.view === 'term' && S.disposeRepo) { if (r.claude) S.seen = true; else if (S.seen) page.leaveTerm(); }
    const k = JSON.stringify(r);
    if (k === S.repoKey) return;
    const first = !S.repo;
    S.repo = r; S.repoKey = k;
    page.drawPills(); page.drawTabs();
    if (first) page.drawSbar();
    if (S.tab === 'claude') {
      drawRepoParts();
      // Session ouverte ailleurs (page Sessions, SSH…) pendant qu'on regarde l'onglet : on l'affiche
      if (S.view === 'term' && r.exists && !S.disposeRepo && $('#claude-term .cterm-off')) mountRepoTerm();
      else if (S.view === 'chat' && first === false && !S.chat) page.pollChat();
    }
  }
  function drawRepoParts() {
    const r = S.repo;
    if (!r || !$('#repo-acts')) return;
    const end = S.view === 'chat' && page.ended(); // « Reprendre » est alors sous la conversation
    $('#repo-name').textContent = `tmux · ${r.name}`;
    // Remote Control (Claude, Antigravity) : actif → lien et QR code ; sinon BlinkerCode tape /remote-control
    const rcBtn = !rcOn(S.agent) ? ''
      : r.rc ? `<button class="btn sm tonal rc-btn on" data-act="rc-pop" aria-haspopup="true" title="${t('Remote Control actif : lien et QR code')}">${ic('phone', 16, 2)}<span class="hide-sm">Remote Control</span><span class="dot ok"></span></button>`
        : r.claude ? `<button class="btn sm rc-btn" data-act="repo-rc" title="${page.isAlt() ? t('Piloter cette session depuis {site} (BlinkerCode tape /remote-control)', { site: rcSite(S.agent) }) : t('Piloter cette session depuis l’app Claude ou claude.ai (BlinkerCode tape /remote-control)')}">${ic('phone', 16, 2)}<span class="hide-sm">Remote Control</span></button>` : '';
    if (page.isAlt()) {
      // Codex, Antigravity : état lu à l'écran de leur terminal
      const v = { agent: agentShort(S.agent) };
      setHTML($('#repo-st'), end ? `<span class="pill sm">${t('Arrêté')}</span>` : !r.exists ? `<span class="pill sm">${t('Session fermée')}</span>`
        : !r.claude ? `<span class="pill sm warn"><span class="dot"></span>${t('{agent} arrêté · shell', v)}</span>`
          : r.status === 'waiting' ? `<span class="pill sm warn" title="${esc(r.question || '')}"><span class="dot"></span>${t('{agent} attend ta validation', v)}</span>${ctxPill(r.context)}`
            : `<span class="pill sm ok"><span class="dot"></span>${r.status === 'busy' ? t('{agent} travaille', v) : t('{agent} actif', v)}</span>${ctxPill(r.context)}`);
      setHTML($('#repo-acts'), `${r.exists && !r.claude && !end ? `<button class="btn sm primary" data-act="repo-restart">${ic('play', 16, 2)}${t('Relancer {agent}', v)}</button>` : ''}
        ${rcBtn}<button class="btn icon sm" data-act="repo-more" aria-label="${t('Plus d’actions sur la session tmux')}">${ic('dotsV', 20)}</button>`);
      return;
    }
    setHTML($('#repo-st'), end ? `<span class="pill sm">${t('Arrêté')}</span>` : !r.exists ? `<span class="pill sm">${t('Session fermée')}</span>`
      : r.claude ? `<span class="pill sm ok"><span class="dot"></span>${r.status === 'busy' ? t('Claude travaille') : t('Claude actif')}</span>${ctxPill(r.context)}` : `<span class="pill sm warn"><span class="dot"></span>${t('Claude arrêté · shell')}</span>`);
    setHTML($('#repo-acts'), `${r.exists && !r.claude && !end ? `<button class="btn sm primary" data-act="repo-restart">${ic('play', 16, 2)}${t('Relancer Claude')}</button>` : ''}
      ${rcBtn}
      <button class="btn icon sm" data-act="repo-more" aria-label="${t('Plus d’actions sur la session tmux')}">${ic('dotsV', 20)}</button>`);
  }
  function drawHeadless() {
    const box = $('#headless');
    if (!box) return;
    const c = S.claude;
    setHTML(box, c?.running ? `<section class="card card-pad stack" style="gap:10px"><h3>${t('Session en arrière-plan')}</h3>
      <span class="small muted">${t('Une session {cmd} tourne aussi pour ce projet : {status}.', { cmd: '<span class="mono">claude remote-control</span>', status: esc(sessionStatus(c).short.toLowerCase()) })}</span>
      <div class="row" style="gap:8px"><button class="btn sm" data-act="see-term">${ic('term', 16)}${t('Voir son terminal')}</button>${c.url ? `<a class="btn sm" href="${esc(c.url)}" target="_blank" rel="noopener">${ic('external', 16)}claude.ai</a>` : ''}<button class="btn sm danger" data-act="stop">${ic('stop', 16)}${t('Arrêter')}</button></div></section>` : '');
  }
  /* --- Branches en parallèle : une copie de travail (worktree) et une session Claude par branche --- */
  async function loadCopies() {
    try { S.copies = await api('GET', `${P}/branches`); } catch (_) { S.copies = []; }
    if (S.left) return;
    if (S.br && !S.copies.some((c) => c.branch === S.br)) { pickBranch(null); return; }
    drawBrStrip();
    if (S.tab === 'git') drawCopies();
  }
  function drawBrStrip() {
    const box = $('#brstrip');
    if (!box) return;
    const cs = S.copies || [];
    const main = S.git?.branch || info.git?.branch || t('principal');
    const chip = (b, label, sub, on, dot) => `<button type="button" class="brchip" data-act="br-pick" data-b="${esc(b)}" aria-pressed="${on}" title="${esc(sub)}">${ic('branch', 14, 2)}<span class="mono ellipsis">${esc(label)}</span>${dot ? `<span class="dot ${dot}"></span>` : ''}</button>`;
    setHTML(box, chip('', main, t('Dossier principal'), !S.br, '')
      + cs.map((c) => chip(c.branch, c.branch, t('Copie de travail : {path}', { path: c.path }), c.branch === S.br, c.claude ? (c.status === 'busy' ? 'warn' : 'ok') : '')).join('')
      + (info.git || S.git?.repo ? `<button type="button" class="brchip add" data-act="copy-new" title="${t('Travailler sur une autre branche en même temps')}">${ic('plus', 14, 2)}<span>${t('Branche')}</span></button>` : ''));
  }
  function pickBranch(b, start = false) {
    b = b || null;
    if (start) claudeStartFor = slug;
    if (b === S.br && !start) return;
    S.br = b; page.loadMsg();
    disposeRepoTerm();
    if (page.forgetEnd()) { S.view = 'term'; showView(); }
    S.repo = null; S.repoKey = '';
    if (S.tab !== 'claude') { page.setTab('claude'); return; }
    history.replaceState(null, '', claudeHash(slug, S.br, S.agent));
    drawBrStrip();
    if ($('#chat-text')) { $('#chat-text').value = S.draftMsg; growArea($('#chat-text')); page.drawFiles(); }
    if ($('#claude-term')) mountRepoTerm();
  }
  // Onglet Agents : passe d'une IA à l'autre ; chacune garde sa session tmux
  function pickAgent(a) {
    a = agentId(a);
    setAgentPref(slug, a);
    if (a === S.agent) { if (S.tab !== 'claude') page.setTab('claude'); return; }
    S.agent = a; page.loadMsg();
    disposeRepoTerm();
    if (page.forgetEnd()) S.view = 'term';
    S.repo = null; S.repoKey = '';
    page.drawPills(); page.drawTabs();
    if (S.tab !== 'claude') { page.setTab('claude'); return; }
    history.replaceState(null, '', claudeHash(slug, S.br, S.agent));
    $('#pane').innerHTML = '';
    drawClaudeTab();
  }
  async function newCopy() {
    let b = { local: [], remote: [], current: '' };
    try { b = await api('GET', `${P}/git/branches`); } catch (_) { /* liste vide */ }
    const taken = new Set([b.current, ...(S.copies || []).map((c) => c.branch)]);
    const existing = [...b.local.map((x) => x.name), ...b.remote.map((r) => r.replace(/^[^/]+\//, ''))].filter((x, i, a) => !taken.has(x) && a.indexOf(x) === i);
    const d = document.createElement('dialog');
    d.innerHTML = `<form method="dialog">
      <h2>${t('Travailler sur une autre branche')}</h2>
      <p class="muted small" style="margin:0">${t('La branche a sa propre copie du projet (dans {dir}, à côté des projets) et ses propres sessions d’IA (Claude Code, Codex, Antigravity). Le dossier principal reste sur {branch}.', { dir: '<span class="mono">.branches</span>', branch: `<span class="mono">${esc(b.current || t('sa branche'))}</span>` })}</p>
      <label class="field"><span>${t('Branche')}</span><input name="b" list="br-list" required maxlength="120" placeholder="${t('ma-fonctionnalite')}" autocomplete="off" spellcheck="false">
        <span class="hint">${t('Nouvelle branche créée depuis {branch}, ou branche existante (locale ou sur le dépôt distant).', { branch: esc(b.current || t('la branche courante')) })}</span></label>
      <datalist id="br-list">${existing.map((x) => `<option value="${esc(x)}">`).join('')}</datalist>
      ${existing.length ? `<div class="row" style="gap:6px;flex-wrap:wrap">${existing.slice(0, 8).map((x) => `<button type="button" class="chip sm mono" data-v="${esc(x)}">${esc(x)}</button>`).join('')}</div>` : ''}
      <label class="row small" style="gap:8px"><input type="checkbox" name="claude" checked class="chk">${page.isAlt() ? t('Ouvrir {agent} sur cette branche', { agent: agentShort(S.agent) }) : t('Ouvrir Claude sur cette branche')}</label>
      <div class="row" style="justify-content:flex-end">
        <button type="button" class="btn ghost" data-close>${t('Annuler')}</button>
        <button class="btn primary" value="ok">${ic('branch', 18, 2)}${t('Créer la copie')}</button>
      </div></form>`;
    document.body.append(d);
    const f = $('form', d);
    $('[data-close]', d).onclick = () => d.close('cancel');
    for (const c of $$('[data-v]', d)) c.onclick = () => { f.b.value = c.dataset.v; f.b.focus(); };
    d.addEventListener('close', async () => {
      const name = f.b.value.trim(), open = f.claude.checked;
      d.remove();
      if (d.returnValue !== 'ok' || !name) return;
      try {
        const r = await api('POST', `${P}/branches`, { branch: name });
        toast(r.existing ? t('Copie de {branch} prête', { branch: r.branch }) : t('Branche {branch} créée avec sa copie', { branch: r.branch }));
        S.copies = null;
        await loadCopies();
        if (open) pickBranch(r.branch, true); else if (S.tab === 'git') drawCopies();
      } catch (e) { fail(e); }
    });
    d.showModal();
    f.b.focus();
  }
  async function mergeCopy(c) {
    const into = c.base || t('la branche principale');
    const v = { branch: c.branch, into };
    if (!await confirmBox(t('Fusionner {branch} dans {into} ?', v),
      `${c.ahead ? tp(c.ahead, '{n} commit de {branch} rejoint {into}, dans le dossier principal.', '{n} commits de {branch} rejoignent {into}, dans le dossier principal.', v) : t('{branch} n’a pas de commit de plus que {into}, dans le dossier principal.', v)} ${t('Rien n’est poussé sur le dépôt distant. En cas de conflit, rien n’est modifié.')}`, t('Fusionner'))) return;
    try {
      await api('POST', `${P}/branches/merge`, { branch: c.branch });
      toast(t('{branch} fusionnée dans {into}', v), false, { label: t('Supprimer la copie'), run: () => removeCopy(c, { deleteBranch: true, ask: false }) });
      S.log = null;
      await page.loadGit(); loadCopies(); page.drawPane(); page.drawTabs(); page.drawPills(); page.refreshTree();
    } catch (e) { fail(e); }
  }
  async function removeCopy(c, { deleteBranch = false, ask: askFirst = true, force = false } = {}) {
    if (askFirst) {
      const d = document.createElement('dialog');
      const dir = { path: `<span class="mono">${esc(c.path)}</span>` };
      d.innerHTML = `<form method="dialog"><h2>${t('Supprimer la copie de {branch} ?', { branch: esc(c.branch) })}</h2>
        <p class="muted" style="margin:0">${c.session || Object.values(c.agents || {}).some((x) => x.session) ? t('Le dossier {path} est supprimé, et ses sessions d’IA fermées.', dir) : t('Le dossier {path} est supprimé.', dir)} ${t('Les commits restent dans le dépôt.')}${c.changes ? ` <b class="c-err">${tp(c.changes, '{n} fichier non validé sera perdu.', '{n} fichiers non validés seront perdus.')}</b>` : ''}</p>
        <label class="row small" style="gap:8px;align-items:flex-start"><input type="checkbox" name="del" class="chk" ${c.ahead ? '' : 'checked'}><span>${t('Supprimer aussi la branche {branch}', { branch: esc(c.branch) })}<br><span class="muted">${t('Seulement si elle est fusionnée. Jamais sur le dépôt distant (GitHub…).')}</span></span></label>
        <div class="row" style="justify-content:flex-end"><button type="button" class="btn ghost" data-close>${t('Annuler')}</button><button class="btn danger" value="ok">${t('Supprimer la copie')}</button></div></form>`;
      document.body.append(d);
      $('[data-close]', d).onclick = () => d.close('cancel');
      const ok = await new Promise((res) => { d.addEventListener('close', () => res(d.returnValue === 'ok')); d.showModal(); });
      deleteBranch = $('[name=del]', d).checked;
      d.remove();
      if (!ok) return;
      force = c.changes > 0;
    }
    try {
      const r = await api('POST', `${P}/branches/remove`, { branch: c.branch, delete_branch: deleteBranch, force });
      toast(r.deleted_branch ? t('Copie de {branch} supprimée, branche supprimée', { branch: c.branch })
        : r.note ? t('Copie de {branch} supprimée ({note})', { branch: c.branch, note: r.note }) : t('Copie de {branch} supprimée', { branch: c.branch }));
      if (S.br === c.branch) pickBranch(null);
      await loadCopies();
    } catch (e) { fail(e); }
  }
  function drawCopies() {
    const box = $('#copies');
    if (!box) return;
    const cs = S.copies;
    if (!cs) { box.innerHTML = '<div class="skeleton"><span class="spin"></span></div>'; return; }
    const main = S.git?.branch || '';
    setHTML(box, cs.length ? cs.map((c) => `<div class="copy-row">
        <span class="lead" aria-hidden="true">${ic('branch', 18, 2)}</span>
        <div class="two" style="flex:1;min-width:0"><span class="row nowrap" style="gap:8px;min-width:0"><b class="mono ellipsis">${esc(c.branch)}</b>${c.claude ? `<span class="pill sm ${c.status === 'busy' ? 'warn' : 'ok'}">${agentLogo('claude', 14)}${c.status === 'busy' ? t('Claude travaille') : 'Claude'}</span>` : ''}${Object.entries(c.agents || {}).filter(([, x]) => x.alive).map(([a, x]) => { const v = { agent: agentShort(a) }; return `<span class="pill sm ${x.status === 'idle' || !x.status ? 'ok' : 'warn'}">${agentLogo(a, 14)}${x.status === 'busy' ? t('{agent} travaille', v) : x.status === 'waiting' ? t('{agent} attend ta validation', v) : v.agent}</span>`; }).join('')}</span>
          <span class="sub ellipsis">${[c.changes ? tp(c.changes, '{n} non validé', '{n} non validés') : '', c.ahead ? tp(c.ahead, '{n} commit d’avance', '{n} commits d’avance') : t('à jour'), c.behind ? t('{n} de retard sur {branch}', { n: c.behind, branch: esc(main) }) : ''].filter(Boolean).join(' · ')}${c.subject ? ` · ${esc(c.subject)}` : ''}</span></div>
        <div class="row nowrap" style="gap:6px">
          ${aiAgents().map((a) => `<button class="btn sm tonal" data-act="copy-claude" data-agent="${a}" data-b="${esc(c.branch)}" title="${isOther(a) ? t('Ouvrir {agent} sur cette branche', { agent: agentShort(a) }) : t('Ouvrir Claude sur cette branche')}">${agentLogo(a, 16)}${agentShort(a)}</button>`).join('')}
          <button class="btn sm" data-act="copy-merge" data-b="${esc(c.branch)}" ${c.ahead ? '' : 'disabled'} title="${t('Fusionner dans {branch}', { branch: esc(main) })}">${ic('download', 16, 2)}<span class="hide-sm">${t('Fusionner')}</span></button>
          <button class="btn icon sm" data-act="copy-remove" data-b="${esc(c.branch)}" aria-label="${t('Supprimer la copie de {branch}', { branch: esc(c.branch) })}">${ic('trash', 16)}</button>
        </div></div>`).join('')
      : `<div class="empty small">${t('Aucune. Crée une copie pour faire travailler une IA sur une autre branche sans toucher à {branch}.', { branch: `<span class="mono">${esc(main || t('la branche courante'))}</span>` })}</div>`);
  }
  const showView = () => {
    if (!$('.ctab')) return;
    $('.ctab').dataset.view = S.view;
    $('#chat').hidden = S.view !== 'chat';
    $('#cterm-box').hidden = S.view !== 'term';
    for (const b of $$('.vsw button')) b.setAttribute('aria-pressed', String(b.dataset.v === S.view));
  };
  function setView(v, keepIt = true) {
    if (v === S.view) return;
    S.view = v;
    if (keepIt) { try { localStorage.setItem('blinkercode.aview', v); } catch (_) { /* rien */ } }
    S.draftMsg = $('#chat-text')?.value || '';
    disposeRepoTerm(); S.chatGen++;
    showView();
    mountRepoTerm();
  }
  function disposeRepoTerm() {
    S.repoGen++;
    if (S.disposeRepo) { S.disposeRepo(); S.disposeRepo = null; }
  }
  function openClaude(a) {
    claudeStartFor = slug;
    if (a && agentId(a) !== S.agent) { pickAgent(a); return; }
    if (S.tab !== 'claude') { page.setTab('claude'); return; }
    if (S.view === 'chat') page.openChat(); else if (!S.disposeRepo) mountRepoTerm();
  }
  async function mountRepoTerm() {
    if (S.view === 'chat') { page.openChat(); return; }
    const box = $('#claude-term');
    if (!box) return;
    if (!S.repo) await loadRepo();
    if (S.left || !$('#claude-term')) return;
    if (!S.repo?.claude && (S.repo?.exists || claudeStartFor !== slug)) { // fermé : sa conversation, pas le shell
      const g = S.repoGen;
      if (await page.leaveTerm() || S.left || g !== S.repoGen || S.view !== 'term' || !$('#claude-term')) return;
    }
    if (!S.repo?.exists && claudeStartFor !== slug) {
      // Pas de session : rien ne démarre tant qu'on ne le demande pas
      disposeRepoTerm();
      const nm = { name: esc(S.repo?.name || slug) }, bm = { branch: esc(S.br || '') };
      const av = { agent: agentShort(S.agent) };
      const txt = page.isAlt()
        ? [S.br ? t('Aucune session {agent} sur la branche {branch}', { ...av, ...bm }) : t('Aucune session {agent} ouverte dans ce projet', av),
          S.br ? t('{agent} s’ouvrira dans une session tmux « {name} », dans la copie de travail de cette branche.', { ...av, ...nm }) : t('{agent} s’ouvrira dans une session tmux « {name} ».', { ...av, ...nm }), t('Ouvrir {agent}', av)]
        : [S.br ? t('Aucune session Claude sur la branche {branch}', bm) : t('Aucune session Claude ouverte dans ce projet'),
          S.br ? t('Claude s’ouvrira dans une session tmux « {name} », dans la copie de travail de cette branche.', nm) : t('Claude s’ouvrira dans une session tmux « {name} ».', nm), t('Ouvrir Claude')];
      $('#claude-term').innerHTML = `<div class="cterm-off stack">
        ${agentLogo(S.agent, 40)}
        <b>${txt[0]}</b>
        <span class="small">${txt[1]} ${t('Tu peux aussi la rejoindre en SSH.')}</span>
        <button class="btn primary" data-act="claude-start-off">${ic('play', 18, 2)}${txt[2]}</button>
        <label class="cont-chk"><input type="checkbox" id="cont-chk" ${contPref() ? 'checked' : ''}><span class="box" aria-hidden="true">${ic('check', 14, 3)}</span>${t('Reprendre la dernière conversation')}</label></div>`;
      $('#cont-chk').onchange = (e) => { try { localStorage.setItem('blinkercode.cont', e.target.checked ? '1' : '0'); } catch (_) { /* rien */ } };
      return;
    }
    if (claudeStartFor === slug) claudeStartFor = null;
    $('#claude-term').innerHTML = '<div class="skeleton"><span class="spin"></span></div>';
    disposeRepoTerm();
    const g = S.repoGen;
    let d;
    S.seen = false;
    try { d = await mountTerminal(box, 'repo', slug, { branch: S.br, agent: S.agent, onEnter: page.watchExit }); } catch (e) {
      if (g === S.repoGen && $('#claude-term')) $('#claude-term').innerHTML = `<div class="empty">${esc(e.message)}</div>`;
      return;
    }
    if (S.left || g !== S.repoGen || S.tab !== 'claude' || S.view !== 'term' || !$('#claude-term')) d(); else S.disposeRepo = d;
    S.repoKey = '';
    loadRepo();
  }
  // Agent des tâches de fond : celui choisi dans le formulaire, sinon celui de l'onglet s'il est installé
  function taskAgent() {
    const avail = availableAgents();
    if (S.taskAgent && avail.includes(S.taskAgent)) return S.taskAgent;
    return avail.includes(S.agent) || !avail.length ? S.agent : avail.includes(agentsInfo?.default_agent) ? agentsInfo.default_agent : avail[0];
  }
  function modeOptions(a, cur) { return agentModes(a).map((m) => `<option value="${esc(m.id)}" ${m.id === cur ? 'selected' : ''}>${esc(m.label)}</option>`).join(''); }
  async function drawAgentHistory() {
    const ag = S.agent;
    try {
      // Conversations vides (lancement abandonné, question de confiance…) : rien à lire ni à reprendre
      const list = isOther(ag) ? await api('GET', `${P}/agents/history?agent=${ag}&limit=40`) : await api('GET', `${P}/claude/history`);
      await loadPersonal().catch(() => { /* sans archives */ });
      const h = list.filter((x) => x.prompts > 0 && !archived({ agent: ag, id: x.id }));
      if (!$('#history') || ag !== S.agent) return;
      $('#history').innerHTML = h.length ? h.slice(0, 12).map((x) => `<div class="chist-row">
          <button type="button" class="chist-main" data-act="transcript" data-id="${esc(x.id)}" title="${t('Lire la conversation')}"><span class="ellipsis">${esc(x.title)}</span><span class="small muted">${ago(x.mtime)} · ${tp(x.prompts, '{n} message', '{n} messages')}${x.task ? ` · ${t('tâche de fond')}` : ''}</span></button>
          ${pinButton({ slug, agent: ag, id: x.id, title: x.title })}${archiveButton({ slug, agent: ag, id: x.id, title: x.title })}
          <button type="button" class="btn icon sm" data-act="h-resume" data-id="${esc(x.id)}" aria-label="${t('Reprendre cette conversation dans le terminal')}" title="${t('Reprendre dans le terminal')}">${ic('play', 16, 2)}</button></div>`).join('')
        : `<div class="empty small">${t('Aucune conversation enregistrée pour ce dossier.')}</div>`;
    } catch (_) { if ($('#history') && ag === S.agent) $('#history').innerHTML = `<div class="empty small">${t('Aucune conversation enregistrée pour ce dossier.')}</div>`; }
  }
  async function drawClaudeTab() {
    if (S.left || S.tab !== 'claude' || !$('#pane')) return;
    if ($('#claude-term')) { drawRepoParts(); drawHeadless(); return; } // déjà monté : on ne touche pas au terminal
    const tAgent = taskAgent();
    const mode = S.taskMode && agentModes(tAgent).some((m) => m.id === S.taskMode) ? S.taskMode : await agentDefaultMode(tAgent);
    if (S.left || S.tab !== 'claude' || !$('#pane') || $('#claude-term')) return;
    const ag = S.agent, name = agentShort(ag);
    const choices = availableAgents();
    const pickTask = choices.length > 1 || (choices.length === 1 && choices[0] !== 'claude');
    const known = AGENT_IDS.filter((a) => a === ag || aiAgents().includes(a) || agentSessionOf(slug, a));
    $('#pane').innerHTML = `<div class="ctab ${wideChat() ? 'wide' : ''}" data-view="${S.view}">
      <section class="card cterm" aria-label="${name}">
        <div class="cterm-head">
          <div class="agsel" role="group" aria-label="${t('Agent')}">${known.map((a) => `<button type="button" data-act="agent-pick" data-agent="${a}" aria-pressed="${a === ag}" title="${AGENT_LABELS[a]}">${agentLogo(a, 20)}<span class="agsel-n">${agentShort(a)}</span><span class="dot" data-dot="${a}" hidden></span></button>`).join('')}</div>
          <span class="grow"></span>
          <span id="repo-st" class="row nowrap" style="gap:6px"></span>
          <div class="vsw" role="group" aria-label="${t('Affichage')}">${[['chat', t('Conversation'), 'message'], ['term', t('Terminal'), 'term']].map(([id, l, i]) => `<button type="button" data-act="aview" data-v="${id}" aria-pressed="${id === S.view}" title="${l}">${ic(i, 18, 2)}<span>${l}</span></button>`).join('')}</div>
          <div class="row nowrap" style="gap:2px" id="repo-acts"></div>
          <button type="button" class="btn icon cpv-t" data-act="cpv" aria-pressed="${sideSite()}" aria-label="${t('Site à côté de la conversation')}" title="${t('Site à côté de la conversation')}">${ic('columns', 20, 2)}</button>
          <button type="button" class="btn icon cside-t" data-act="cside" aria-label="${t('Détails du projet')}" title="${t('Détails du projet')}">${ic('list', 20, 2)}</button></div>
        <div class="brstrip" id="brstrip" role="group" aria-label="${t('Branche')}"></div>
        <div class="chat" id="chat" ${S.view === 'chat' ? '' : 'hidden'}>
          <button type="button" class="btn icon cwide" data-act="cwide" aria-pressed="${wideChat()}" aria-label="${wideLabel(wideChat())}" title="${wideLabel(wideChat())}">${ic(wideChat() ? 'narrow' : 'widen', 18, 2)}</button>
          <div class="chat-scroll" id="chat-scroll" tabindex="0" aria-label="${t('Conversation')}"><div class="chat-in" id="chat-list"><div class="skeleton"><span class="spin"></span></div></div></div>
          <button type="button" class="btn icon chat-down" data-act="chat-down" aria-label="${t('Aller au dernier message')}" hidden>${ic('chevronDown', 20, 2)}</button>
          <div class="chat-foot" id="chat-foot" hidden>
            <button type="button" class="chat-git" data-act="tab" data-tab="git" id="chat-git" hidden></button>
            <div id="chat-limit"></div>
            <form class="composer" id="chat-form">
              <div class="chat-files" id="chat-files"></div>
              <label class="sr" for="chat-text">${t('Message à {agent}', { agent: name })}</label>
              <textarea id="chat-text" rows="1" placeholder="${t('Message à {agent}', { agent: name })}">${esc(S.draftMsg || '')}</textarea>
              <div class="composer-bar"><button type="button" class="btn icon cadd" data-act="chat-add" aria-haspopup="menu" aria-label="${t('Ajouter')}" title="${t('Ajouter')}">${ic('plus', 20, 2)}</button><input type="file" id="chat-input" multiple hidden>
                <button type="button" class="cchip quiet" data-act="delegate">${ic('split', 18, 2)}<span>${t('Déléguer')}</span></button>
                <button type="button" class="cchip quiet" data-act="chat-mode" id="chat-mode" aria-haspopup="menu" title="${permTitle(S.agent)}"></button>
                <button type="button" class="cchip quiet" data-act="chat-model" id="chat-model" aria-haspopup="menu" title="${t('Modèle')}"></button>
                <span class="grow"></span><span class="small muted" id="chat-ctx"></span>
                <button class="btn icon csend" id="chat-send" aria-label="${t('Envoyer')}">${ic('arrowUp', 20, 2.2)}</button></div>
            </form></div>
        </div>
        <div class="cterm-box" id="cterm-box" ${S.view === 'term' ? '' : 'hidden'}>
          <div class="termbox ctermbox" id="claude-term"><div class="skeleton"><span class="spin"></span></div></div>
          <div class="keybar" role="group" aria-label="${t('Touches à envoyer à {agent}', { agent: name })}">
          ${[['Up', '↑', t('Flèche haut')], ['Down', '↓', t('Flèche bas')], ['Enter', t('Entrée'), t('Entrée')], ['Escape', t('Échap'), t('Échap')], ['Tab', 'Tab', t('Tabulation')], ['C-c', 'Ctrl C', 'Ctrl C']]
    .map(([k, l, a]) => `<button type="button" class="btn sm" data-act="repo-key" data-key="${k}" aria-label="${a}">${l}</button>`).join('')}
          </div>
          <span class="small muted mono ellipsis cterm-n" id="repo-name" title="${t('Session tmux, aussi joignable en SSH')}">tmux · ${esc(S.repo?.name || slug)}</span>
        </div>
      </section>
      <section class="cpv" id="cpv" aria-label="${t('Site du projet')}" hidden></section>
      <div class="cside" id="cside">
        <div id="headless"></div>
        <section class="card" id="side-git" hidden></section>
        <section class="card" id="side-app" hidden></section>
        <section class="card" style="overflow:hidden">
          <div class="card-head sm"><h2>${t('Tâches de fond')}</h2><button type="button" class="btn icon sm" data-act="task-new" aria-expanded="${!!S.taskDraft}" aria-controls="task-form" aria-label="${t('Nouvelle tâche de fond')}" title="${t('Nouvelle tâche de fond')}">${ic('plus', 20, 2)}</button></div>
          <form class="task-compose" id="task-form" ${S.taskDraft ? '' : 'hidden'}>
            <span class="small muted">${pickTask ? t('L’agent travaille seul et te prévient à la fin') : t('Claude travaille seul et te prévient à la fin')}</span>
            <label class="sr" for="task-prompt">${t('Consigne')}</label>
            <textarea id="task-prompt" rows="3" placeholder="${t('Ex. : ajoute des tests pour le module de paiement et corrige ce qui échoue')}">${esc(S.taskDraft || '')}</textarea>
            <div class="row task-opts" style="justify-content:space-between;gap:8px">
              <span class="row" style="gap:6px;min-width:0;flex:1 1 auto">
                ${pickTask ? `<label class="row small nowrap" style="gap:8px;min-width:0"><span class="sr">${t('Agent')}</span><select id="task-agent" class="sm">${choices.map((a) => `<option value="${a}" ${a === tAgent ? 'selected' : ''}>${AGENT_LABELS[a]}</option>`).join('')}</select></label>` : ''}
                <label class="row small nowrap" style="gap:8px;min-width:0"><span class="sr">${t('Permissions')}</span><select id="task-mode" class="sm">${modeOptions(tAgent, mode)}</select></label>
              </span>
              <button class="btn sm primary">${ic('play', 16, 2)}${t('Confier')}</button>
            </div>
          </form>
          <div id="tasks" class="ctasks">${taskRows(S.tasks)}</div>
        </section>
        <section class="card" style="overflow:hidden">
          <div class="card-head sm"><h2>${t('Conversations passées')}</h2>${page.showAgentSwitch() ? agentLogo(ag, 16) : ''}</div>
          <div class="chist" id="history"><div class="skeleton"><span class="spin"></span></div></div>
        </section>
      </div></div>`;
    $('#task-prompt').oninput = (e) => { S.taskDraft = e.target.value; keep(`task|${slug}`, S.taskDraft); };
    $('#task-mode').onchange = (e) => { S.taskMode = e.target.value; };
    const tsel = $('#task-agent');
    if (tsel) tsel.onchange = async (e) => {
      S.taskAgent = e.target.value; S.taskMode = null;
      const a = e.target.value, m = await agentDefaultMode(a);
      if ($('#task-mode') && $('#task-agent')?.value === a) $('#task-mode').innerHTML = modeOptions(a, m);
    };
    drawRepoParts(); drawHeadless(); drawBrStrip(); page.drawSideGit(); page.drawDots();
    if (!S.copies) loadCopies();
    page.bindChat();
    drawSite();
    if (S.view === 'chat') page.openChat(); else mountRepoTerm();
    drawAgentHistory();
  }

  /* --- site à côté de la conversation --- */
  const siteKey = `blinkercode.pv.${slug}`;
  const sideSite = () => { try { return slug !== FREE && localStorage.getItem(siteKey) === '1'; } catch (_) { return false; } };
  async function drawSite() {
    S.siteGen = (S.siteGen || 0) + 1;
    S.disposeSite?.(); S.disposeSite = null;
    const box = $('#cpv'), g = S.siteGen, on = sideSite() && innerWidth > 1200;
    if (!box) return;
    box.hidden = !on;
    $('.ctab').classList.toggle('pv', on);
    $('.cpv-t').setAttribute('aria-pressed', String(on));
    $('.cpv-t').hidden = slug === FREE;
    if (!on) { box.innerHTML = ''; return; }
    const end = await mountSite(box, slug, { onRemark: (text) => page.addToMessage(text) });
    if (S.left || g !== S.siteGen) end(); else S.disposeSite = end;
  }

  /* --- actions --- */
  const startHere = async () => {
    const r = await startDialog(info.name, await defaultMode(), !!(S.git?.repo || info.git));
    if (!r) return;
    await startClaude(slug, r.mode, r.cont, r.spawn);
    S.claudeKey = '';
    loadClaude();
  };
  // Dialogue de lancement (agent, reprise, permissions, Remote Control pour Claude) puis terminal de l'agent choisi
  const launchHere = async () => {
    const r = await startDialog(info.name, await defaultMode(), false, { open: true, agent: S.agent, cont: contPref() });
    if (!r) return;
    try {
      await api('POST', `${P}/claude/repo/open${brQ(S.br, r.agent)}`, { mode: r.mode, continue: r.cont, rc: r.rc, model: r.model });
    } catch (e) { fail(e); return; }
    toast(rcOpened(r.agent, r.rc));
    if (r.agent !== S.agent) { openClaude(r.agent); return; }
    S.repo = null; S.repoKey = '';
    openClaude();
  };

  Object.assign(page, { drawAgentHistory, disposeRepoTerm, drawEnded: drawRepoParts, setView, drawClaudeTab, drawCopies, loadClaude, loadCopies, loadRepo, modeOptions, newCopy, taskAgent });
  return {
    // Une seule IA installée : on l'ouvre ; les deux : fenêtre de choix
    'claude-open': async () => {
      const list = aiAgents();
      const a = list.length > 1 ? await chooseAgent(slug, info.name) : list[0];
      if (a) openClaude(a);
    },
    'agent-pick': (el) => pickAgent(el.dataset.agent),
    cwide: (el) => {
      const on = $('.ctab').classList.toggle('wide');
      try { localStorage.setItem('blinkercode.wide', on ? '1' : '0'); } catch (_) { /* rien */ }
      el.innerHTML = ic(on ? 'narrow' : 'widen', 18, 2);
      el.title = wideLabel(on);
      el.setAttribute('aria-label', wideLabel(on));
      el.setAttribute('aria-pressed', String(on));
    },
    aview: (el) => { S.back = false; setView(el.dataset.v); },
    cpv: () => {
      if (innerWidth <= 1200) { location.hash = `#/site/${enc(slug)}`; return; } // pas la place pour les deux
      const on = !sideSite();
      try { if (on) localStorage.setItem(siteKey, '1'); else localStorage.removeItem(siteKey); } catch (_) { /* rien */ }
      drawSite();
    },
    cside: () => $('.ctab').classList.toggle('side'),
    'task-new': (el) => { const f = $('#task-form'); f.hidden = !f.hidden; el.setAttribute('aria-expanded', String(!f.hidden)); if (!f.hidden) $('#task-prompt').focus(); },
    // Onglet Claude sans session : ouvrir en reprenant (ou non) la dernière conversation
    'claude-start-off': async (el) => {
      el.disabled = true;
      try {
        await api('POST', `${P}/claude/repo/open${page.BQ()}`, { continue: !!$('#cont-chk')?.checked });
        S.repo = null;
        openClaude();
      } catch (e) { el.disabled = false; fail(e); }
    },
    'br-pick': (el) => pickBranch(el.dataset.b),
    'copy-new': () => newCopy(),
    // Ouvre la copie de la branche dans l'IA choisie (chacune a sa session tmux par branche)
    'copy-claude': (el) => {
      const a = agentId(el.dataset.agent || S.agent);
      if (a !== S.agent) {
        S.agent = a; setAgentPref(slug, a); disposeRepoTerm(); S.repo = null; S.repoKey = '';
        if (S.tab === 'claude') {
          S.br = el.dataset.b || null; page.loadMsg(); claudeStartFor = slug;
          history.replaceState(null, '', claudeHash(slug, S.br, S.agent));
          $('#pane').innerHTML = ''; drawClaudeTab();
          return;
        }
      }
      pickBranch(el.dataset.b, true);
    },
    'copy-merge': (el) => { const c = S.copies?.find((x) => x.branch === el.dataset.b); if (c) mergeCopy(c); },
    'copy-remove': (el) => { const c = S.copies?.find((x) => x.branch === el.dataset.b); if (c) removeCopy(c); },
    'repo-key': async (el) => {
      try { await api('POST', `${P}/claude/repo/send${page.BQ()}`, { key: el.dataset.key }); } catch (e) { fail(e); }
    },
    task: (el) => openTask(el.dataset.id),
    transcript: (el) => openTranscript(P, el.dataset.id, S.agent),
    'h-resume': async (el) => {
      if (S.br) { toast(t('Les conversations listées sont celles du dossier principal'), true); pickBranch(null); return; }
      el.disabled = true;
      try {
        await api('POST', `${P}/claude/repo/resume${brQ(null, S.agent)}`, { id: el.dataset.id });
        toast(t('Conversation reprise dans le terminal'));
        S.repoKey = '';
        if (!S.disposeRepo) mountRepoTerm();
        loadRepo();
      } catch (e) { fail(e); }
      el.disabled = false;
    },
    'claude-menu': (el) => {
      const open = (a) => agentReposOf(slug).some((x) => x.agent === a && !x.branch) || (S.agent === a && S.repo?.claude && !S.br);
      menu(el, [
        claudeOn() || open('claude') ? { label: open('claude') ? t('Terminal Claude (tmux)') : t('Ouvrir Claude dans un terminal'), icon: 'term', run: () => openClaude('claude') } : null,
        ...AGENT_IDS.filter(isOther).map((a) => (agentOn(a) || open(a) ? { label: open(a) ? t('Terminal {agent} (tmux)', { agent: agentShort(a) }) : t('Ouvrir {agent} dans un terminal', { agent: agentShort(a) }), icon: 'term', run: () => openClaude(a) } : null)),
        { label: t('Lancer avec des options…'), icon: 'sliders', run: launchHere },
        S.claude?.running
          ? { label: t('Voir la session en arrière-plan'), icon: 'eye', run: () => page.openDrawer('claude') }
          : claudeOn() ? { label: t('Lancer Claude en arrière-plan (Remote Control)'), icon: 'phone', run: startHere } : null,
      { label: t('Confier une tâche de fond…'), icon: 'task', run: () => { page.setTab('claude'); setTimeout(() => { if ($('#task-form')) { $('#task-form').hidden = false; $('.ctab').classList.add('side'); $('#task-prompt').focus(); } }, 300); } },
      ]);
    },
    'repo-rc': async (el) => {
      el.disabled = true;
      try {
        S.repo = await api('POST', `${P}/claude/repo/rc${page.BQ()}`);
        S.repoKey = '';
        toast(S.repo.url ? t('Remote Control activé') : t('Commande /remote-control envoyée : suis la suite dans le terminal'));
        if (!S.disposeRepo && S.tab === 'claude') mountRepoTerm();
        loadRepo();
      } catch (e) { fail(e); }
      el.disabled = false;
    },
    'repo-restart': async () => { try { await api('POST', `${P}/claude/repo/restart${page.BQ()}`); S.repoKey = ''; loadRepo(); } catch (e) { fail(e); } },
    'repo-copy': () => copyText(S.repo?.url || ''),
    'rc-pop': (el) => {
      const r = S.repo;
      if (!r?.rc) return;
      const pop = popover(el, `<div class="rc-pop">
        <b class="rc-on">${ic('check', 18, 2.2)}${t('Remote Control actif')}</b>
        ${r.url ? `<div class="qr" id="qr-rc" role="img" aria-label="${t('QR code de la session')}"></div>
          <span class="small muted">${page.isAlt() ? t('Scanne avec ton téléphone pour reprendre la session sur {site}. Ce terminal reste synchronisé.', { site: rcSite(S.agent) }) : t('Scanne avec ton téléphone pour reprendre la session dans l’app Claude. Ce terminal reste synchronisé.')}</span>
          <div class="row nowrap" style="gap:6px;width:100%"><a class="btn sm tonal grow" href="${esc(r.url)}" target="_blank" rel="noopener">${ic('external', 16, 2)}${t('Ouvrir')}</a><button class="btn sm" data-x="copy">${ic('copy', 16, 2)}${t('Copier le lien')}</button></div>`
    : `<span class="small muted">${t('La session apparaît dans claude.ai/code et dans l’app Claude. BlinkerCode peut afficher son lien et son QR code en tapant /remote-control.')}</span>
          <button class="btn sm tonal" data-x="show">${ic('qr', 16, 2)}${t('Afficher le lien')}</button>`}</div>`, (e) => {
        const b = e.target.closest('[data-x]');
        if (!b) return;
        closePop();
        if (b.dataset.x === 'copy') copyText(r.url);
        if (b.dataset.x === 'show') {
          api('POST', `${P}/claude/repo/rc${page.BQ()}`).then((st) => {
            S.repo = st; S.repoKey = '';
            toast(st.url ? t('Lien Remote Control affiché : rouvre le bouton pour le QR code') : t('Commande /remote-control envoyée : suis la suite dans le terminal'));
            loadRepo();
          }).catch(fail);
        }
      });
      if (pop && r.url) drawQr($('#qr-rc', pop), r.url);
    },
    'repo-open': () => mountRepoTerm(),
    'repo-more': (el) => menu(el, [
      // Sur téléphone, le bouton Remote Control n'a pas la place d'être à côté
      S.repo?.claude && rcOn(S.agent) && !$('.rc-btn')?.offsetWidth ? { label: 'Remote Control', icon: 'phone', run: () => { if (S.repo.rc && S.repo.url) window.open(S.repo.url, '_blank', 'noopener'); else $('[data-act=repo-rc]')?.click(); } } : null,
      S.repo?.claude && availableAgents().length > 1 ? { label: t('Continuer avec une autre IA…'), icon: 'split', run: () => handoverDialog(slug, S.br, S.agent).catch(fail) } : null,
      { label: t('Ouvrir dans la page Terminal'), icon: 'term', run: () => { location.hash = '#/terminal'; } },
      S.repo?.exists ? { label: t('Fermer la session tmux'), icon: 'trash', danger: true, run: async () => {
        if (!await confirmBox(t('Fermer « {name} » ?', { name: S.repo.name }), killText(S.agent), t('Fermer'))) return;
        S.seen = false;
        disposeRepoTerm();
        try { await api('POST', `${P}/claude/repo/kill${page.BQ()}`); } catch (e) { fail(e); }
        if (S.view === 'chat') { page.forgetEnd(); S.repo = null; S.repoKey = ''; page.openChat(); return; }
        if ($('#claude-term')) $('#claude-term').innerHTML = `<div class="empty stack" style="align-items:center;gap:14px;height:100%;justify-content:center">${t('Session fermée.')}<button class="btn primary" data-act="repo-open">${ic('play', 18, 2)}${page.isAlt() ? t('Relancer {agent} dans tmux', { agent: agentShort(S.agent) }) : t('Relancer Claude dans tmux')}</button></div>`;
        S.repoKey = ''; loadRepo();
      } } : null,
    ]),
    start: startHere,
    restart: async () => {
      try { await api('POST', `${P}/claude/stop`); } catch (_) { /* déjà arrêtée */ }
      await startClaude(slug, S.claude?.mode || await defaultMode(), false, S.claude?.spawn === 'worktree' ? 'worktree' : null);
      S.claudeKey = ''; loadClaude();
    },
    'close-session': async () => { try { await api('POST', `${P}/claude/stop`); } catch (e) { fail(e); } S.claudeKey = ''; loadClaude(); },
    stop: async () => { if (await stopClaude(slug)) { S.claudeKey = ''; loadClaude(); } },
    answer: async (el) => { await answerClaude(slug, el.dataset.v, el.dataset.q); S.claudeKey = ''; loadClaude(); },
    copy: () => copyText(S.claude?.url || ''),
    qr: (el) => {
      const pop = popover(el, `<div class="qr-pop"><div class="qr" id="qr-pop" role="img" aria-label="${t('QR code de la session')}"></div><p class="small muted">${t('Scanne avec ton téléphone pour ouvrir la session dans l’app Claude.')}</p></div>`);
      if (pop) drawQr($('#qr-pop', pop), S.claude.url);
    },
  };
}
