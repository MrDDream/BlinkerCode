// Conversation avec une IA. La lecture, les questions, les formulaires et l'envoi sont ceux du web (project-chat.js) ;
// ici : le cadre, le terminal de l'IA quand ce PC y a droit, la conversation dans sa propre fenêtre, et la reprise d'une conversation passée.
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { onLive, onTalks, talksOut } from '../live.js';
import { app } from './desk.js';
import { $, $$, api, confirmBox, enc, fail, ic, isStale, onLeave, routeGen, setHTML } from './core.js';
import { agentId, agentModes, agentShort, availableAgents, isOther, loadAgents, modelPref, permTitle, setAgentPref } from './agents.js';
import { brQ, claudeHash, feedHtml, FREE, killText } from './common.js';
import { bind, route } from './router.js';
import { growArea, sendKey } from './home.js';
import { chatPart } from './project-chat.js';
import { contPref } from './launch.js';
import { mountTerminal } from './term.js';
import { can } from './rights.js';
import { handoverDialog } from './handover.js';
import { menu } from './menus.js';
import { archive, archived, canArchive, pinButton, snippets } from './personal.js';
import { wireSlash } from './slash.js';
import { pointsDialog } from './points.js';
import { takeDraft } from './site.js';
import { cameBack, chatKey, draftId, draftOf, giveBack, keepDraft, queuedOf, queueMessage, ready, takeBack, unqueue } from './desk-queue.js';
import { agentLine, duoIcon, firstHistory, liveAgents, pastTitle, projIndex, renameChat } from './shell.js';
import { startNew } from './desk-home.js';
import { bindPanel, panelButton } from './desk-panel.js';
import { versusDialog } from './versus.js';

const projName = (slug) => (slug === FREE ? t('Sans projet') : projIndex.get(slug)?.name || slug);
// Cette page est-elle la fenêtre d'une seule conversation ?
const SOLO = 'solo' in document.documentElement.dataset;
const soloButton = (l = SOLO ? t('Remettre dans la fenêtre principale') : t('Détacher dans une autre fenêtre')) => `<button type="button" class="btn icon" data-act="${SOLO ? 'talk-in' : 'talk-out'}" aria-label="${l}" title="${l}">${ic(SOLO ? 'panelOpen' : 'external', 20, 2)}</button>`;
const viewSwitch = (view) => `<div class="vsw" role="group" aria-label="${t('Affichage')}" ${can('terminal') ? '' : 'hidden'}>${[['chat', t('Conversation'), 'message'], ['term', t('Terminal'), 'term']].map(([id, l, i]) => `<button type="button" data-act="aview" data-v="${id}" aria-pressed="${id === view}" title="${l}">${ic(i, 18, 2)}<span>${l}</span></button>`).join('')}</div>`;
const head = (slug, agent, title, sub, view) => `<header class="desk-head">${duoIcon(slug, agent)}<div class="two"><h1 class="ellipsis" id="dh-t">${esc(title)}</h1><span class="sub ellipsis" id="dh-s">${esc(sub)}</span></div>
  ${view ? viewSwitch(view) : ''}<span id="dh-pin"></span>${wideButton()}${panelButton()}${view ? soloButton() : ''}<button type="button" class="btn icon" data-act="desk-more" aria-haspopup="menu" aria-label="${t('Autres actions')}" title="${t('Autres actions')}">${ic('dotsV', 20, 2)}</button></header>`;
// Conversation centrée ou sur toute la largeur : même réglage que le web, retenu sur ce PC
const wide = () => { try { return localStorage.getItem('blinkercode.wide') === '1'; } catch (_) { return false; } };
const wideButton = (on = wide(), l = on ? t('Recentrer la conversation') : t('Élargir la conversation')) => `<button type="button" class="btn icon desk-wide" data-act="desk-wide" aria-pressed="${on}" aria-label="${l}" title="${l}">${ic(on ? 'narrow' : 'widen', 20, 2)}</button>`;
const talkClass = () => `main desk-talk ${wide() ? 'wide' : ''} ${can('terminal') ? 'has-term' : ''}`;
const toggleWide = (el) => {
  try { localStorage.setItem('blinkercode.wide', wide() ? '0' : '1'); } catch (_) { return; }
  el.closest('.main').className = talkClass();
  el.outerHTML = wideButton();
  $('.desk-wide')?.focus();
};
// Chemin d'un fichier choisi dans le panneau, à l'endroit du curseur
const quote = (ta, path) => {
  const at = ta.selectionStart ?? ta.value.length, before = ta.value.slice(0, at);
  ta.setRangeText(`${before && !/\s$/.test(before) ? ' ' : ''}\`${path}\` `, at, ta.selectionEnd ?? at, 'end');
  ta.focus();
  ta.dispatchEvent(new Event('input', { bubbles: true }));
};
// Conversation ou terminal : même choix que sur le web, retenu sur ce PC
const viewPref = () => { try { return localStorage.getItem('blinkercode.aview'); } catch (_) { return ''; } };
const KEYS = [['Up', '↑', t('Flèche haut')], ['Down', '↓', t('Flèche bas')], ['Enter', t('Entrée'), t('Entrée')], ['Escape', t('Échap'), t('Échap')], ['Tab', 'Tab', t('Tabulation')]];

/** À la place d'une conversation détachée, dans la grande fenêtre. */
function viewAway(main, slug, agent, me) {
  const name = liveAgents().find((x) => x.slug === slug && x.agent === agent && (x.branch || null) === me.branch)?.name || projName(slug);
  main.className = 'main desk-talk';
  main.innerHTML = `<div class="chat-empty desk-away">${duoIcon(slug, agent)}<b>${esc(name)}</b><span class="muted">${t('Cette conversation est ouverte dans sa propre fenêtre.')}</span>
    <div class="row" style="justify-content:center"><button type="button" class="btn primary" data-act="talk-show">${t('Montrer la fenêtre')}</button><button type="button" class="btn" data-act="talk-in">${t('La ramener ici')}</button></div></div>`;
  bind(main, { 'talk-show': () => app('POST', 'detach', me).catch(fail), 'talk-in': () => app('POST', 'attach', me).catch(fail) });
}

export async function viewLive(main, slug, query) {
  const g = routeGen, q = new URLSearchParams(query || ''), agent = agentId(q.get('agent')), branch = q.get('branche') || null;
  await loadAgents();
  if (isStale(g)) return;
  const me = { slug, branch, agent };
  if (!SOLO) {
    const out = () => talksOut().some((x) => x.slug === slug && (x.branch || null) === branch && x.agent === agent), away = out();
    onLeave(onTalks(() => { if (out() !== away) route(); }));
    if (away) { viewAway(main, slug, agent, me); return; }
  }
  const P = `/api/projects/${enc(slug)}`, name = agentShort(agent), key = chatKey(slug, branch, agent);
  app('POST', 'where', me).catch(() => {}); // affichée : ses notifications s'effacent
  onLeave(() => app('POST', 'where').catch(() => {}));
  const kept = draftOf(key), back = takeBack(key), given = takeDraft(slug); // `given` : préparé ailleurs (relais d'une autre IA)
  const live = () => liveAgents().find((x) => x.slug === slug && x.agent === agent && (x.branch || null) === branch);
  let chat = null;
  const S = {
    left: false, tab: 'claude', view: can('terminal') && viewPref() === 'term' ? 'term' : 'chat', chatKey: '', chatGen: 0, chatTimer: 0, md: new Map(), pinned: true, repo: null, repoKey: '', br: branch, agent, skew: 0,
    draftMsg: [kept.text, back.text, given.text].filter(Boolean).join('\n\n'), files: [...kept.files, ...back.files, ...given.files],
    get chat() { return chat; },
    set chat(c) { chat = c; if (c && this.repo) this.repo.exists = c.exists; draw(); },
  };
  const page = { S, P, slug, BQ: () => brQ(branch, agent), draftKey: () => draftId(key), keepMsg: () => keepDraft(key, S.draftMsg, S.files), isAlt: () => isOther(agent), loadRepo, goBack: () => pointsDialog(slug, branch), drawPSkills() {},
    modeOptions: (a, cur) => agentModes(a).map((m) => `<option value="${esc(m.id)}" ${m.id === cur ? 'selected' : ''}>${esc(m.label)}</option>`).join('') };
  page.keepMsg();
  onLeave(() => { S.left = true; clearTimeout(S.chatTimer); });

  main.className = talkClass();
  main.innerHTML = `${head(slug, agent, live()?.name || projName(slug), [projName(slug), name].join(' · '), S.view)}
    <div class="desk-body"><div class="chat" id="chat" ${S.view === 'chat' ? '' : 'hidden'}>
      <div class="chat-scroll" id="chat-scroll" tabindex="0" aria-label="${t('Conversation')}"><div class="chat-in" id="chat-list"><div class="skeleton"><span class="spin"></span></div></div></div>
      <button type="button" class="btn icon chat-down" data-act="chat-down" aria-label="${t('Aller au dernier message')}" hidden>${ic('chevronDown', 20, 2)}</button>
      <div class="desk-keys" id="desk-keys" role="group" aria-label="${t('Touches à envoyer à {agent}', { agent: name })}" hidden><span>${t('Cette question se répond au clavier :')}</span>${KEYS.map(([k, l, a]) => `<button type="button" class="btn sm" data-act="desk-key" data-key="${k}" aria-label="${a}">${l}</button>`).join('')}</div>
      <div class="desk-queue" id="desk-queue" role="status"></div>
      <div class="chat-foot" id="chat-foot" hidden>
        <div id="chat-limit"></div>
        <form class="composer" id="chat-form">
          <div class="chat-files" id="chat-files"></div>
          <label class="sr" for="chat-text">${t('Message à {agent}', { agent: name })}</label>
          <textarea id="chat-text" rows="1" placeholder="${t('Message à {agent}', { agent: name })}">${esc(S.draftMsg)}</textarea>
          <div class="composer-bar"><button type="button" class="btn icon cadd" data-act="chat-add" aria-haspopup="menu" aria-label="${t('Ajouter')}" title="${t('Ajouter')}">${ic('plus', 20, 2)}</button><input type="file" id="chat-input" multiple hidden>
            <button type="button" class="cchip quiet" data-act="delegate">${ic('split', 18, 2)}<span>${t('Déléguer')}</span></button>
            <button type="button" class="cchip quiet" data-act="chat-mode" id="chat-mode" aria-haspopup="menu" title="${permTitle(agent)}" hidden></button>
            <button type="button" class="cchip quiet" data-act="chat-model" id="chat-model" aria-haspopup="menu" title="${t('Modèle')}" hidden></button>
            <span class="grow"></span><span class="small muted" id="chat-ctx"></span>
            <button class="btn icon csend" id="chat-send" aria-label="${t('Envoyer')}">${ic('arrowUp', 20, 2.2)}</button></div>
        </form></div>
    </div><div class="desk-term" id="desk-term" ${S.view === 'term' ? '' : 'hidden'}></div></div>`;

  const title = () => chat?.own_title || chat?.title || live()?.name || projName(slug);
  let named = '';
  function draw() {
    if (S.left || !$('#dh-t')) return;
    const now = title();
    if ($('#dh-t').textContent !== now) { $('#dh-t').textContent = now; $('#dh-t').title = now; }
    if (SOLO && now !== named) { named = now; app('POST', 'title', { text: `${now} · BlinkerCode` }).catch(() => {}); }
    const l = live(), state = S.repo && !S.repo.exists ? t('Fermé') : !chat || S.view === 'term' ? l?.text : !chat.alive ? t('Arrêté') : !chat.status ? t('Démarre…') : l?.rank === { waiting: 0, busy: 1, idle: 2 }[chat.status] ? l.text : agentLine({ claude: true, status: chat.status }).text;
    $('#dh-s').textContent = [now === projName(slug) ? '' : projName(slug), branch, name, state].filter(Boolean).join(' · ');
    setHTML($('#dh-pin'), chat?.id ? pinButton({ slug, agent, id: chat.id, title: now }) : '');
    $('.vsw', main).hidden = !can('terminal') || (page.ended?.() && !S.failed);
    $('#desk-keys').hidden = !(chat?.alive && chat.status === 'waiting' && !chat.menu && !chat.form);
  }
  const drawQueue = () => {
    const m = queuedOf(key);
    setHTML($('#desk-queue'), m ? `<div class="bub">${m.files.length ? `<div class="fchips">${m.files.map((f) => `<span class="fchip">${ic('file', 18, 2)}<span class="ellipsis">${esc(f.name)}</span></span>`).join('')}</div>` : ''}${m.text ? `<div class="bub-t">${esc(m.text)}</div>` : ''}</div><span class="small muted"><span class="spin sm"></span>${t('Partira dès que {agent} sera prêt', { agent: name })}<button type="button" class="btn sm ghost" data-act="queue-edit">${t('Modifier')}</button></span>` : '');
  };
  async function loadRepo() {
    while (!S.left) {
      try { S.repo = await api('GET', `${P}/claude/repo${brQ(branch, agent)}`); return; } catch (e) {
        if (e.status === 401) return;
        if (!S.left && !chat) setHTML($('#chat-list'), `<div class="chat-empty"><b>${esc(e.message)}</b></div>`);
        await new Promise((ok) => setTimeout(ok, 4000));
      }
    }
  }
  const acts = chatPart(page);
  page.canTerm = () => can('terminal');
  page.setView = (v, keep) => setView(v, keep);
  const drawFiles = () => acts['file-del']({ dataset: { i: S.files.length } }); // ne retire rien : redessine la liste
  const refill = () => { // un message revenu de l'attente retrouve sa place
    const d = takeBack(key);
    S.draftMsg = [S.draftMsg, d.text].filter(Boolean).join('\n\n');
    S.files = [...S.files, ...d.files];
    $('#chat-text').value = S.draftMsg;
    drawFiles(); growArea($('#chat-text'));
    $('#chat-text').focus();
  };
  const onQueue = (e) => {
    if (e.detail !== key || S.left) return;
    drawQueue();
    if (queuedOf(key)) return;
    if (cameBack(key)) refill();
    S.pinned = true;
    setTimeout(() => page.pollChat(), 400);
  };
  document.addEventListener('desk-queue', onQueue);
  document.addEventListener('personal', draw);
  onLeave(() => { document.removeEventListener('desk-queue', onQueue); document.removeEventListener('personal', draw); });
  // Terminal de l'IA : la même session, telle qu'elle tourne sur le serveur
  let term = null, tgen = 0;
  const stopTerm = () => { tgen++; term?.(); term = null; };
  onLeave(stopTerm);
  async function openTerm() {
    stopTerm();
    S.seen = false;
    const n = tgen, box = $('#desk-term'), stale = () => S.left || n !== tgen;
    box.innerHTML = '<div class="skeleton"><span class="spin"></span></div>';
    if (!S.repo) await loadRepo();
    if (stale()) return;
    draw();
    if (!S.repo.alive && await page.leaveTerm()) return; // fermé : sa conversation, pas le shell
    if (stale()) return;
    if (!S.repo.exists) { box.innerHTML = `<div class="chat-empty"><b>${t('{agent} n’est pas ouvert', { agent: name })}</b><button type="button" class="btn primary" data-act="claude-start-off">${t('Ouvrir {agent}', { agent: name })}</button></div>`; return; }
    box.innerHTML = '<div class="termbox"></div>';
    if (S.repo.alive) S.seen = true;
    try { const d = await mountTerminal(box.firstElementChild, 'repo', slug, { branch, agent, onEnter: page.watchExit }); if (stale()) d(); else term = d; } catch (e) { if (!stale()) box.innerHTML = `<div class="chat-empty"><b>${esc(e.message)}</b></div>`; }
  }
  function setView(v, keep = true) {
    if (v === S.view) return;
    S.view = v;
    if (keep) { try { localStorage.setItem('blinkercode.aview', v); } catch (_) { /* rien */ } }
    S.chatGen++; stopTerm();
    $('#chat').hidden = v !== 'chat'; $('#desk-term').hidden = v !== 'term';
    for (const b of $$('.vsw button', main)) b.setAttribute('aria-pressed', String(b.dataset.v === v));
    if (v === 'term') openTerm(); else { $('#desk-term').innerHTML = ''; page.openChat().then(() => { if (!S.left && S.view === 'chat' && !$('#chat-foot').hidden) $('#chat-text').focus({ preventScroll: true }); }); }
  }
  // Droit au terminal donné ou retiré pendant qu'on regarde la page
  const onRights = () => { main.className = talkClass(); draw(); if (!can('terminal')) setView('chat', false); };
  document.addEventListener('desk-rights', onRights);
  onLeave(() => document.removeEventListener('desk-rights', onRights));
  const reopen = () => { S.repo = null; S.chat = null; return S.view === 'term' ? openTerm() : page.openChat(); };
  async function open(el, cont) {
    el.disabled = true;
    try {
      await api('POST', `${P}/claude/repo/open${brQ(branch, agent)}`, { continue: cont, model: chat?.model || modelPref(agent) });
      setAgentPref(slug, agent);
    } catch (e) { fail(e); }
    await reopen();
  }
  function submit() {
    const files = S.files.filter((f) => f.done), text = $('#chat-text').value.trim();
    if ($('#chat-send').dataset.stop || ready(chat) || (!text && !files.length)) { page.sendChat(); return; }
    // Elle démarre ou attend une réponse : écrit maintenant, le message répondrait à sa place
    S.files = []; S.draftMsg = ''; $('#chat-text').value = '';
    drawFiles(); growArea($('#chat-text'));
    queueMessage(slug, branch, agent, text, files);
  }
  const panel = bindPanel($('.desk-body', main), slug, branch, (path) => { setView('chat'); quote($('#chat-text'), path); });
  bind(main, {
    ...acts,
    'chat-add': (el) => menu(el, [
      { label: t('Joindre des fichiers'), icon: 'upload', run: () => $('#chat-input').click() },
      { label: t('Messages enregistrés'), icon: 'archive', run: () => snippets($('#chat-text')) },
      slug !== FREE && projIndex.get(slug)?.git && availableAgents().length > 1 && { label: t('Comparer plusieurs IA'), icon: 'columns', run: () => versusDialog(slug, $('#chat-text').value) },
      slug !== FREE && { label: t('Revenir en arrière'), icon: 'undo', run: page.goBack }]),
    aview: (el) => { S.back = false; setView(el.dataset.v); },
    'talk-out': (el) => { page.keepMsg(); el.disabled = true; app('POST', 'detach', me).catch((e) => { fail(e); el.disabled = false; }); },
    'talk-in': () => { page.keepMsg(); app('POST', 'attach', me).catch(fail); },
    'repo-restart': (el) => open(el, true),
    'claude-start-off': (el) => open(el, contPref()),
    'queue-edit': () => { const m = unqueue(key); if (!m) return; giveBack(key, m); refill(); },
    'desk-key': async (el) => {
      try { await api('POST', `${P}/claude/repo/send${brQ(branch, agent)}`, { key: el.dataset.key }); setTimeout(() => page.pollChat(), 200); } catch (e) { fail(e); }
    },
    'desk-wide': toggleWide,
    'desk-panel': panel,
    'desk-more': (el) => menu(el, [
      chat?.id && { label: t('Renommer'), icon: 'edit', run: async () => { await renameChat({ slug, agent, branch, id: '', title: chat?.own_title || '' }); S.chat = null; page.pollChat(); } },
      !SOLO && { label: t('Nouvelle conversation'), icon: 'plus', run: () => startNew({ slug, agent, restart: true }) },
      slug !== FREE && { label: t('Ouvrir le projet'), icon: 'folderOpen', run: () => { location.hash = `#/projets/${enc(slug)}`; } },
      slug !== FREE && { label: t('Revenir en arrière'), icon: 'undo', run: page.goBack },
      chat?.alive && availableAgents().length > 1 && { label: t('Continuer avec une autre IA'), icon: 'split', run: acts.handover },
      (chat?.exists || S.repo?.exists) && { label: t('Fermer la session'), icon: 'x', danger: true, run: async () => {
        if (!await confirmBox(t('Fermer « {name} » ?', { name: title() }), killText(agent), t('Fermer'))) return;
        page.forgetEnd();
        try { await api('POST', `${P}/claude/repo/kill${brQ(branch, agent)}`); } catch (e) { fail(e); }
        reopen();
      } }]),
  });
  main.onsubmit = (e) => { if (e.target.id === 'chat-form') { e.preventDefault(); submit(); } };
  page.bindChat();
  drawQueue();
  // Ouverte ailleurs (téléphone, web) pendant qu'on regarde la page : elle s'affiche
  document.addEventListener('desk-history', draw);
  onLeave(() => document.removeEventListener('desk-history', draw));
  onLeave(onLive(() => {
    draw();
    const l = live();
    if (S.repo && !S.repo.exists && l?.rank < 3) reopen();
    else if (S.view === 'term' && term) { if (l && l.rank < 3) S.seen = true; else if (S.seen) page.leaveTerm(); }
  }));
  if (S.view === 'term') { await openTerm(); return; }
  await page.openChat();
  if (!S.left && S.view === 'chat' && !$('#chat-foot').hidden) $('#chat-text').focus({ preventScroll: true });
}

/** Reprend une conversation passée ; `text` : à lui envoyer ensuite. Une seule conversation par IA et par projet : l'autre est fermée, avec accord. */
async function resume(slug, id, agent, text) {
  const base = `/api/projects/${enc(slug)}/claude/repo`, q = brQ(null, agent), go = () => api('POST', `${base}/resume${q}`, { id });
  try { await go(); } catch (e) {
    if (e.status !== 409) { fail(e); return false; }
    const v = { agent: agentShort(agent), name: projName(slug) };
    if (!await confirmBox(t('Fermer la conversation en cours ?'), t('{agent} est déjà ouvert dans {name}. L’autre conversation sera fermée ; tu pourras la reprendre de la même façon.', v), t('Fermer et reprendre'))) return false;
    try { await api('POST', `${base}/kill${q}`); await go(); } catch (err) { fail(err); return false; }
  }
  setAgentPref(slug, agent);
  if (text) queueMessage(slug, null, agent, text);
  location.hash = claudeHash(slug, null, agent);
  return true;
}

export async function viewPast(main, slug, id, a) {
  const g = routeGen, agent = agentId(a), open = liveAgents().find((x) => x.slug === slug && x.agent === agent && x.id === id);
  if (open) { location.replace(open.href); return; }
  const conv = await api('GET', `/api/projects/${enc(slug)}/agents/history/${enc(id)}?agent=${agent}`);
  const [feed] = await Promise.all([feedHtml(conv.messages), firstHistory(), loadAgents()]);
  if (isStale(g)) return;
  const title = () => pastTitle(id) || conv.title || t('Conversation'), name = agentShort(agent), key = `passe|${id}`;
  main.className = talkClass();
  main.innerHTML = `${head(slug, agent, title(), [projName(slug), name].join(' · '))}
    <div class="desk-body"><div class="chat"><div class="chat-scroll" id="past-scroll" tabindex="0" aria-label="${t('Conversation')}"><div class="chat-in">
      ${conv.total > conv.messages.length ? `<p class="chat-note">${t('Les {n} derniers éléments sur {total}.', { n: conv.messages.length, total: conv.total })}</p>` : ''}
      ${feed ? `<div class="tfeed">${feed}</div>` : `<div class="chat-empty">${t('Conversation vide.')}</div>`}</div></div>
      <div class="chat-foot"><form class="composer" id="past-form"><label class="sr" for="past-text">${t('Message à {agent}', { agent: name })}</label>
        <textarea id="past-text" rows="1" placeholder="${t('Écris pour reprendre cette conversation')}">${esc(draftOf(key).text)}</textarea>
        <div class="composer-bar"><span class="grow"></span><button class="btn primary">${ic('play', 16, 2)}${t('Reprendre')}</button></div></form></div></div></div>`;
  const pin = () => { if (!isStale(g) && $('#dh-pin')) setHTML($('#dh-pin'), pinButton({ slug, agent, id, title: title() })); };
  pin();
  document.addEventListener('personal', pin);
  const ta = $('#past-text');
  onLeave(() => { document.removeEventListener('personal', pin); });
  ta.oninput = () => { keepDraft(key, ta.value, []); growArea(ta); };
  ta.onkeydown = (e) => { if (sendKey(e)) { e.preventDefault(); $('#past-form').requestSubmit(); } };
  wireSlash(ta, () => ({ slug, agent }));
  main.onsubmit = async (e) => {
    e.preventDefault();
    const b = $('#past-form .btn'), text = ta.value.trim();
    b.disabled = true;
    if (await resume(slug, id, agent, text)) { ta.value = ''; keepDraft(key, '', []); }
    b.disabled = false;
  };
  const panel = bindPanel($('.desk-body', main), slug, null, (path) => quote(ta, path));
  bind(main, {
    'desk-wide': toggleWide,
    'desk-panel': panel,
    'desk-more': (el) => menu(el, [
      { label: t('Renommer'), icon: 'edit', run: async () => { await renameChat({ slug, agent, branch: null, id, title: title() }); if (!isStale(g)) $('#dh-t').textContent = title(); } },
      canArchive() && { label: archived({ agent, id }) ? t('Sortir des archives') : t('Archiver la conversation'), icon: archived({ agent, id }) ? 'undo' : 'archive', run: () => archive({ slug, agent, id, title: title() }).catch(fail) },
      availableAgents().length > 1 && { label: t('Continuer avec une autre IA'), icon: 'split', run: () => handoverDialog(slug, null, agent, id).catch(fail) }]),
  });
  requestAnimationFrame(() => $('#past-scroll')?.scrollTo(0, 1e9));
}
