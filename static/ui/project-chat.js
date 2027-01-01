// Page d’un projet — Conversation avec un agent.
import { handoverDialog, limitNote, nearLimit } from './handover.js';
import { fmtPct, t } from '../i18n.js';
import { esc } from '../load.js';
import { renderMarkdown } from '../md.js';
import { $, $$, api, enc, fail, ic, setHTML, toast } from './core.js';
import { claudeStartFor, setClaudeStart } from './project-agents.js';
import {
  agentDefaultMode, agentLogo, agentModels, agentModes, agentShort, availableAgents, fillModel, liveModel, loadAgents, MODEL_FIELDS, modelLabel, modelPref,
  pickModel, readModel, setModelPref, localMark } from './agents.js';
import { contPref, withTrust } from './launch.js';
import { actsHtml, brQ, FREE, givenCard, liveLine, qs, taskRows, userBubble } from './common.js';
import { keep, kept } from './drafts.js';
import { answerMenu, askData, fillForm, formAnswers, formCard, formDrafts, growArea, menuCard, saveForm, sendKey } from './home.js';
import { editPlan, fillPlan, morePlan, openPlan, planCard } from './plan.js';
import { modeIcon } from './status.js';
import { AGENT_LABELS } from './names.js';
import { copyText, menu } from './menus.js';
import { snippets } from './personal.js';
import { wireSlash } from './slash.js';
import { versusDialog } from './versus.js';

/** `page` : ce que les parties de la page partagent (état, projet, fonctions des autres parties). */
export function chatPart(page) {
  const { S, P, slug } = page;
  /* --- conversation : messages lus dans les fichiers de l'agent, réponses envoyées dans son terminal --- */
  const chatOn = () => !S.left && S.tab === 'claude' && S.view === 'chat' && !!$('#chat-list');
  /* --- agent fermé (/exit) : sa conversation reste à l'écran, avec de quoi la reprendre. Jamais le shell resté derrière. ---
     S.seen : l'agent a tourné depuis que son terminal est affiché ; S.back : revenir au terminal quand il repart ;
     S.starting : relancé à cet instant ; S.failed : relancé, mais il ne tourne pas. */
  const START = 12000;
  const ended = () => !!(S.chat && !S.chat.alive && S.chat.id && S.chat.messages?.length);
  const starting = () => Date.now() - (S.starting || 0) < START;
  const forgetEnd = () => { const back = S.back; S.seen = S.back = S.failed = false; S.starting = 0; return back; };
  const chatUrl = (known) => `${P}/chat${qs([['branch', S.br], ['agent', S.agent !== 'claude' ? S.agent : ''], ['known', known]])}`;
  /** Terminal affiché : si l'agent est fermé, passe à sa conversation. Vrai si la page a changé de vue. */
  async function leaveTerm() {
    if (S.view !== 'term' || (!S.seen && (S.failed || starting()))) return false;
    const br = S.br, ag = S.agent;
    let c;
    try { c = await api('GET', chatUrl('')); } catch (_) { return false; }
    if (S.left || S.view !== 'term' || br !== S.br || ag !== S.agent) return false;
    if (c.alive) { S.seen = true; return false; }
    if (!S.seen && !(c.id && c.messages?.length)) return false; // jamais démarré : son terminal dit pourquoi
    S.seen = S.failed = false; S.back = true;
    page.setView('chat', false);
    return true;
  }
  // Entrée, Ctrl+C ou Ctrl+D dans le terminal : l'agent met un instant à se fermer
  let exitTimers = [];
  const watchExit = () => {
    exitTimers.forEach(clearTimeout);
    exitTimers = [400, 900, 1800].map((ms) => setTimeout(async () => {
      if (S.left || S.view !== 'term' || !S.seen) return;
      try { if (!(await api('GET', `${P}/claude/repo${page.BQ()}`)).alive) await leaveTerm(); } catch (_) { /* relu au prochain passage */ }
    }, ms));
  };
  function drawEnd(on) {
    let box = $('#chat-end');
    if (!box) { $('#chat-foot').insertAdjacentHTML('afterend', '<div class="chat-end" id="chat-end" role="status" hidden></div>'); box = $('#chat-end'); }
    box.hidden = !on;
    const vs = $('.vsw'), v = { agent: agentShort(S.agent) }, term = page.canTerm?.() ?? true;
    if (vs) vs.hidden = !term || (on && !S.failed);
    page.drawEnded?.();
    if (!on) return;
    const wait = starting() && !S.failed;
    setHTML(box, `<span class="small muted">${S.failed ? t('{agent} n’a pas redémarré.', v) : wait ? t('{agent} démarre…', v) : t('Conversation terminée')}</span><div class="row">
      ${S.failed && term ? `<button type="button" class="btn ghost" data-act="aview" data-v="term">${t('Voir le terminal')}</button>` : ''}<button type="button" class="btn ghost" data-act="chat-fresh" ${wait ? 'disabled' : ''}>${t('Nouvelle conversation')}</button>
      <button type="button" class="btn primary" data-act="chat-resume" ${wait ? 'disabled' : ''}>${wait ? '<span class="spin sm"></span>' : ic('play', 18, 2)}${t('Reprendre la conversation')}</button></div>`);
  }
  async function restart(path, body) {
    S.starting = Date.now(); S.failed = false;
    drawEnd(true);
    try { await api('POST', `${P}/claude/repo/${path}${page.BQ()}`, body); if (S.repo) S.repo.exists = true; } catch (e) { S.starting = 0; fail(e); }
    S.pinned = true;
    pollChat();
  }
  async function openChat() {
    const g = ++S.chatGen;
    S.chat = null; S.chatKey = ''; S.pinned = true;
    if (!S.repo) await page.loadRepo();
    if (g !== S.chatGen || !chatOn()) return;
    if (!S.repo?.exists && claudeStartFor === slug) {
      setClaudeStart(null);
      setHTML($('#chat-list'), `<div class="chat-empty">${agentLogo(S.agent, 40)}<b>${t('{agent} démarre…', { agent: agentShort(S.agent) })}</b></div>`);
      try { await api('POST', `${P}/claude/repo/open${page.BQ()}`, { continue: contPref(), model: modelPref(S.agent) }); } catch (e) { fail(e); }
      S.repo = null; S.repoKey = '';
      await page.loadRepo();
    } else if (claudeStartFor === slug) setClaudeStart(null);
    if (g === S.chatGen) pollChat(g);
  }
  async function pollChat(g = S.chatGen) {
    clearTimeout(S.chatTimer);
    if (g !== S.chatGen || !chatOn()) return;
    if ((S.repo?.exists || !S.chat || S.chat.alive) && !document.hidden) { // session fermée : lue une fois, sa conversation reste affichée
      try {
        const c = await api('GET', chatUrl(S.chat?.sig || ''));
        if (g !== S.chatGen || !chatOn()) return;
        if (c.messages === null && S.chat) c.messages = S.chat.messages, c.title = S.chat.title, c.total = S.chat.total;
        S.skew = c.now ? Date.now() / 1000 - c.now : 0; // horloge de cet appareil contre celle du serveur
        if (Math.abs(S.skew) < 3) S.skew = 0;
        S.chat = c;
        if (c.alive) { if (forgetEnd()) { drawEnd(false); page.setView('term', false); return; } } else if (S.starting && !starting()) { S.starting = 0; S.failed = true; }
      } catch (_) { /* on garde ce qui est affiché */ }
    }
    if (g !== S.chatGen || !chatOn()) return;
    await drawChat(g);
    S.chatTimer = setTimeout(() => pollChat(g), S.chat?.status === 'busy' ? 1500 : 3000);
  }
  async function md(text) {
    let h = S.md.get(text);
    if (h === undefined) {
      try { h = await renderMarkdown(text); } catch (_) { h = `<p class="plain-text">${esc(text)}</p>`; }
      if (S.md.size > 600) S.md.clear();
      S.md.set(text, h);
    }
    return h;
  }
  async function drawChat(g) {
    const list = $('#chat-list'), c = S.chat, name = agentShort(S.agent);
    const foot = $('#chat-foot'), end = ended();
    drawEnd(end);
    if (!end && (!S.repo?.exists || (c && !c.alive))) {
      foot.hidden = true;
      if (S.repo?.exists) {
        setHTML(list, `<div class="chat-empty">${agentLogo(S.agent, 40)}<b>${t('{agent} est arrêté', { agent: name })}</b><span class="muted">${t('Son terminal est resté ouvert.')}</span><button class="btn primary" data-act="repo-restart">${t('Relancer {agent}', { agent: name })}</button></div>`);
      } else {
        setHTML(list, `<div class="chat-empty">${agentLogo(S.agent, 40)}<b>${S.br ? t('{agent} n’est pas ouvert sur la branche {branch}', { agent: name, branch: esc(S.br) }) : t('{agent} n’est pas ouvert dans ce projet', { agent: name })}</b>
          <label class="row nowrap"><input type="checkbox" class="chk" id="cont-chk" ${contPref() ? 'checked' : ''}>${t('Reprendre la dernière conversation')}</label>
          <button class="btn primary" data-act="claude-start-off">${t('Ouvrir {agent}', { agent: name })}</button></div>`);
        $('#cont-chk').onchange = (e) => { try { localStorage.setItem('blinkercode.cont', e.target.checked ? '1' : '0'); } catch (_) { /* rien */ } };
      }
      return;
    }
    if (!c) return;
    if (end) foot.hidden = true;
    else if (foot.hidden) { foot.hidden = false; if (S.draftMsg) growArea($('#chat-text')); } // masqué, le champ n'avait pas de hauteur
    const msgs = c.messages || [], out = [];
    if (c.total > msgs.length) out.push(`<p class="chat-note">${t('Les {n} derniers éléments sur {total}.', { n: msgs.length, total: c.total })}</p>`);
    let tools = [], tid = 0;
    const flush = () => { if (tools.length) { out.push(actsHtml(tools, `t${tid}`)); tools = []; } };
    for (let i = 0; i < msgs.length; i++) {
      const m = msgs[i];
      // L'action en cours est montrée par la ligne animée du bas, pas encore dans le résumé
      if (m.role === 'tool' && i === msgs.length - 1 && !m.done && c.status === 'busy') continue;
      if (m.role === 'tool' && m.given?.length) { flush(); out.push(givenCard(m)); continue; }
      if (m.role === 'tool') { if (!tools.length) tid = c.total - msgs.length + i; tools.push(m); continue; }
      flush();
      if (m.role === 'user') {
        out.push(userBubble(m));
      } else {
        const h = await md(m.text);
        out.push(`<div class="rep"><div class="md">${h}</div><div class="rep-a"><button type="button" class="btn icon sm" data-act="msg-copy" data-i="${i}" aria-label="${t('Copier')}" title="${t('Copier')}">${ic('copy', 18, 2)}</button><button type="button" class="btn icon sm" data-act="msg-delegate" data-i="${i}" aria-label="${t('Déléguer')}" title="${t('Déléguer')}">${ic('split', 18, 2)}</button></div></div>`);
      }
    }
    if (g !== S.chatGen || !chatOn()) return;
    flush();
    if (!msgs.length && !c.menu && !c.form && c.status !== 'busy') out.push(`<div class="chat-empty">${agentLogo(S.agent, 40)}<b>${t('Sur quoi on travaille ?')}</b></div>`);
    if (c.status === 'waiting') {
      const r = { slug, branch: S.br, agent: S.agent };
      const plan = !c.form && c.menu?.plan;
      out.push(c.form ? formCard(c.form, name) : plan ? planCard(c.menu, askData(c.menu, r), plan.text ? await md(plan.text) : '', name, c.screen) : `<div class="ask"><b>${t('{agent} attend ta réponse', { agent: name })}</b>${c.menu ? menuCard(c.menu, r) : c.screen ? `<pre class="ask-q">${esc(c.screen)}</pre>` : ''}<div class="ask-more"><button type="button" class="btn ghost" data-act="aview" data-v="term">${t('Répondre dans le terminal')}</button></div></div>`);
    } else if (c.form) {
      out.push(formCard(c.form, name));
    } else if (c.status === 'busy') {
      out.push(liveLine(c.doing, c.doing?.turn ? Math.round(c.doing.turn + (S.skew || 0)) : 0));
    }
    const html = out.join('');
    if (html !== S.chatKey) {
      S.chatKey = html;
      const open = $$('details[open]', list).map((d) => d.dataset.k);
      list.innerHTML = html; list._h = html;
      for (const d of $$('details', list)) if (open.includes(d.dataset.k)) d.open = true;
      if (c.form) fillForm($('.aform', list));
      fillPlan($('.aplan', list));
      if (S.pinned) toEnd();
    }
    const pm = agentModes(S.agent).find((m) => m.id === c.mode), pb = $('#chat-mode');
    pb.hidden = !pm;
    if (pm) setHTML(pb, `${ic(modeIcon(pm.id), 18, 2)}<span class="ellipsis">${esc(pm.label)}</span>${ic('chevronDown', 16, 2)}`);
    const mb = $('#chat-model');
    mb.hidden = !agentModels(S.agent).length;
    setHTML(mb, `${localMark(c.model)}<span class="ellipsis">${esc(liveModel(S.agent, c))}</span>${ic('chevronDown', 16, 2)}`);
    setHTML($('#chat-ctx'), c.context?.used != null ? t('Contexte {pct}', { pct: fmtPct(c.context.used) }) : '');
    drawLimit(c);
    drawSend();
  }
  // Quota presque épuisé : proposer de continuer avec une autre IA
  function drawLimit(c) {
    const box = $('#chat-limit'), l = nearLimit(S.agent, `${c.model || ''} ${c.model_name || ''}`);
    let hid = '';
    try { hid = localStorage.getItem('blinkercode.quota') || ''; } catch (_) { /* rien */ }
    const on = l && (c.messages || []).length && availableAgents().length > 1 && hid !== `${S.agent}:${l.id}:${Math.round(l.resets_at || 0)}`;
    setHTML(box, on ? limitNote(S.agent, l) : '');
  }
  const toEnd = () => { const b = $('#chat-scroll'); if (b) b.scrollTop = b.scrollHeight; };
  // Un seul bouton rond : envoyer, ou arrêter quand l'agent travaille et que rien n'est écrit
  function drawSend() {
    const b = $('#chat-send');
    if (!b) return;
    const stop = S.chat?.status === 'busy' && !$('#chat-text').value.trim() && !S.files.length;
    b.dataset.stop = stop ? '1' : '';
    const l = stop ? t('Interrompre') : t('Envoyer');
    b.setAttribute('aria-label', l); b.title = l;
    setHTML(b, stop ? '<span class="stop-sq" aria-hidden="true"></span>' : ic('arrowUp', 20, 2.2));
    b.disabled = S.files.some((f) => !f.done && !f.error);
  }
  function drawFiles() {
    page.keepMsg();
    setHTML($('#chat-files'), S.files.map((f, i) => `<span class="fchip ${f.error ? 'err' : ''}">${f.done || f.error ? ic(f.error ? 'x' : 'file', 18, 2) : '<span class="spin sm"></span>'}<span class="ellipsis" title="${esc(f.error || f.name)}">${esc(f.name)}</span><button type="button" data-act="file-del" data-i="${i}" aria-label="${t('Retirer {name}', { name: esc(f.name) })}">${ic('x', 14, 2.4)}</button></span>`).join(''));
    drawSend();
  }
  const CHUNK = 900 * 1024;
  async function addFiles(list) {
    const mine = S.files, key = page.draftKey(); // la conversation peut changer pendant l'envoi : le fichier reste avec la sienne
    for (const file of [...list].slice(0, 10 - mine.length)) {
      const f = { name: file.name || t('image collée'), id: '', done: false, error: '' };
      mine.push(f); if (S.files === mine) drawFiles();
      try {
        const a = await api('POST', `${P}/attachments${brQ(S.br)}`, { name: f.name, size: file.size });
        f.id = a.id;
        for (let off = 0; off < file.size; off += CHUNK) await api('PUT', `/api/attachments/${f.id}?offset=${off}`, file.slice(off, off + CHUNK));
        f.done = true;
      } catch (e) { f.error = e.message; fail(e); }
      if (S.files !== mine || S.left) keep(key, kept(key).text, mine); else if ($('#chat-files')) drawFiles(); else page.keepMsg();
    }
  }
  function bindChat() {
    const ta = $('#chat-text'), box = $('#chat-scroll'), form = $('#chat-form');
    ta.oninput = () => { S.draftMsg = ta.value; page.keepMsg(); growArea(ta); drawSend(); };
    ta.onkeydown = (e) => { if (sendKey(e)) { e.preventDefault(); if (ta.value.trim() || S.files.length) form.requestSubmit(); } };
    wireSlash(ta, () => ({ slug, branch: S.br, agent: S.agent }));
    ta.onpaste = (e) => { const fs = [...(e.clipboardData?.files || [])]; if (fs.length) { e.preventDefault(); addFiles(fs); } };
    box.onscroll = () => { S.pinned = box.scrollHeight - box.scrollTop - box.clientHeight < 60; $('.chat-down').hidden = S.pinned; };
    const sendForm = async (f) => {
      for (const b of $$('footer button', f)) b.disabled = true;
      try {
        await api('POST', `${P}/chat/form${brQ(S.br, S.agent)}`, { id: f.dataset.id, answers: formAnswers(f) });
        formDrafts.clear(); S.pinned = true;
        pollChat();
      } catch (err) { fail(err); fillForm(f); }
    };
    const forward = (f) => { const at = +f.dataset.at; if (at < $$('fieldset', f).length - 1) saveForm(f, null, at + 1); else sendForm(f); };
    box.addEventListener('input', (e) => { const f = e.target.closest('.aform'); if (f) saveForm(f, e.target); });
    box.addEventListener('submit', async (e) => {
      const f = e.target.closest('.aform'), p = e.target.closest('.aplan-f');
      if (f) { e.preventDefault(); forward(f); }
      if (!p) return;
      e.preventDefault();
      const b = $('.btn', p), text = p.elements.text.value.trim();
      if (!text) { p.elements.text.focus(); return; }
      b.disabled = true;
      try { await api('POST', `${P}/chat/answer${brQ(S.br, S.agent)}`, { menu: p.dataset.menu, option: +p.dataset.i, text }); S.pinned = true; setTimeout(() => pollChat(), 300); } catch (err) { fail(err); b.disabled = false; }
    });
    box.addEventListener('click', async (e) => {
      const b = e.target.closest('[data-form]'), f = b?.closest('.aform');
      if (!f) return;
      const at = +f.dataset.at;
      if (b.dataset.form === 'prev') saveForm(f, null, at - 1);
      else if (b.dataset.form === 'next') saveForm(f, null, at + 1);
      else if (b.dataset.form === 'skip') {
        for (const x of $$('input', $$('fieldset', f)[at])) { if (x.type === 'text') x.value = ''; else x.checked = false; }
        forward(f);
      } else {
        b.disabled = true;
        try { await api('POST', `${P}/claude/repo/send${brQ(S.br, S.agent)}`, { key: 'Escape' }); setTimeout(() => pollChat(), 300); } catch (err) { fail(err); b.disabled = false; }
      }
    });
    $('#chat-input').onchange = (e) => { addFiles(e.target.files); e.target.value = ''; };
    const zone = $('#chat');
    zone.ondragover = (e) => { if (e.dataTransfer?.types?.includes('Files') && !$('#chat-foot').hidden) { e.preventDefault(); zone.classList.add('drop'); } };
    zone.ondragleave = (e) => { if (!zone.contains(e.relatedTarget)) zone.classList.remove('drop'); };
    zone.ondrop = (e) => { zone.classList.remove('drop'); if (e.dataTransfer?.files?.length && !$('#chat-foot').hidden) { e.preventDefault(); addFiles(e.dataTransfer.files); } };
    drawFiles();
    if (S.draftMsg) growArea(ta);
  }
  // Texte préparé ailleurs (élément montré dans l'aperçu) : ajouté au message, que tu relis et envoies toi-même
  function addToMessage(text) {
    const ta = $('#chat-text');
    if (!ta) return;
    if (S.view !== 'chat') $('.vsw [data-v=chat]')?.click();
    ta.value = [ta.value.trim(), text].filter(Boolean).join('\n\n');
    S.draftMsg = ta.value; page.keepMsg(); growArea(ta); drawSend();
    if ($('#chat-foot').hidden) toast(t('Remarque gardée : ouvre l’IA pour l’envoyer')); else ta.focus();
  }
  async function sendChat() {
    const ta = $('#chat-text'), text = ta.value.trim(), b = $('#chat-send');
    if (b.dataset.stop) { try { await api('POST', `${P}/claude/repo/send${page.BQ()}`, { key: 'Escape' }); toast(t('Interruption demandée')); } catch (e) { fail(e); } pollChat(); return; }
    const files = S.files.filter((f) => f.done).map((f) => f.id);
    if (!text && !files.length) { ta.focus(); return; }
    b.disabled = true;
    const key = page.draftKey();
    try {
      await api('POST', `${P}/chat/send${page.BQ()}`, { text, files });
      keep(key, '');
      if (key === page.draftKey()) { // sinon : une autre conversation est déjà affichée, avec son propre message
        S.draftMsg = ''; S.files = []; S.pinned = true;
        if ($('#chat-text')) { ta.value = ''; growArea(ta); drawFiles(); }
      }
      setTimeout(() => pollChat(), 500);
    } catch (e) { fail(e); }
    b.disabled = false;
  }
  // Confier une sous-tâche à un autre agent (ou au même, dans une copie à part)
  async function delegateDialog(prompt = '') {
    await loadAgents();
    const list = availableAgents(), first = list.find((a) => a !== S.agent) || list[0];
    if (!first) return;
    const d = document.createElement('dialog');
    d.className = 'startdlg';
    d.innerHTML = `<form method="dialog"><h2>${t('Déléguer une sous-tâche')}</h2>
      <p class="muted small" style="margin:0">${t('L’agent choisi travaille en tâche de fond ; tu seras prévenu à la fin.')}</p>
      <div class="fgrid"><label class="field"><span>${t('Agent')}</span><select name="agent">${list.map((a) => `<option value="${a}" ${a === first ? 'selected' : ''}>${AGENT_LABELS[a]}</option>`).join('')}</select></label>
        <label class="field"><span>${t('Permissions')}</span><select name="mode"></select></label>
        ${MODEL_FIELDS()}</div>
      <label class="field"><span>${t('Consigne')}</span><textarea name="prompt" rows="6" required>${esc(prompt)}</textarea></label>
      <label class="check"><span><b>${t('Copie isolée')}</b><small>${t('Nouvelle branche à partir du dernier commit : le dossier du projet n’est pas touché.')}</small></span><input type="checkbox" role="switch" class="switch" name="isolated"></label>
      <div class="row" style="justify-content:flex-end"><button type="button" class="btn ghost" data-close>${t('Annuler')}</button><button class="btn primary" value="ok">${t('Lancer')}</button></div></form>`;
    document.body.append(d);
    const f = $('form', d);
    const modes = async () => { const a = f.agent.value; fillModel(f, a, modelPref(a)); const m = await agentDefaultMode(a); if (f.agent.value === a) f.mode.innerHTML = page.modeOptions(a, m); };
    f.agent.onchange = modes;
    $('[data-close]', d).onclick = () => d.close('');
    d.addEventListener('close', async () => {
      const body = { agent: f.agent.value, mode: f.mode.value, model: readModel(f), prompt: f.prompt.value.trim(), isolated: f.isolated.checked, source: S.agent };
      d.remove();
      if (d.returnValue !== 'ok' || !body.prompt) return;
      try { await withTrust((trust) => api('POST', `${P}/delegations${brQ(S.br)}`, { ...body, trust })); toast(t('Sous-tâche lancée')); document.dispatchEvent(new CustomEvent('tasks-changed')); } catch (e) { if (!e.quiet) fail(e); }
    });
    await modes();
    d.showModal();
    f.prompt.focus();
  }
  function drawTasks() {
    if (S.tab === 'claude' && $('#tasks')) setHTML($('#tasks'), taskRows(S.tasks));
  }

  Object.assign(page, { addToMessage, bindChat, chatOn, drawFiles, ended, forgetEnd, leaveTerm, watchExit, drawTasks, openChat, pollChat, sendChat });
  return {
    'skill-set': async () => {
      try { await api('PUT', `${P}/skills`, { names: $$('#pskills input:checked:not(:disabled)').map((x) => x.value) }); toast(t('Skills du projet enregistrés')); } catch (e) { fail(e); }
      page.drawPSkills();
    },
    'chat-model': (el) => pickModel(el, S.agent, S.chat?.model, async (m) => {
      if (m === (S.chat?.model || '')) return;
      el.disabled = true;
      try { await api('POST', `${P}/chat/model${page.BQ()}`, { model: m }); setModelPref(S.agent, m); toast(t('{agent} reprend la conversation avec {model}', { agent: agentShort(S.agent), model: modelLabel(S.agent, m) })); S.chat = null; pollChat(); } catch (e) { fail(e); }
      el.disabled = false;
    }),
    'chat-mode': (el) => menu(el, agentModes(S.agent).map((m) => ({ label: m.label, icon: modeIcon(m.id), checked: m.id === S.chat?.mode, run: async () => {
      if (m.id === S.chat?.mode) return;
      el.disabled = true;
      try { await api('POST', `${P}/chat/model${page.BQ()}`, { mode: m.id }); toast(t('{agent} reprend la conversation en mode « {mode} »', { agent: agentShort(S.agent), mode: m.label })); S.chat = null; pollChat(); } catch (e) { fail(e); }
      el.disabled = false;
    } }))),
    'chat-resume': () => restart('resume', { id: S.chat.id }),
    'chat-fresh': () => restart('open', { continue: false, model: modelPref(S.agent) }),
    'plan-more': morePlan, 'plan-edit': editPlan, 'plan-open': openPlan,
    'menu-answer': async (el) => { const st = await answerMenu(el); if (st) { S.pinned = true; setTimeout(() => pollChat(), 300); } },
    handover: () => handoverDialog(slug, S.br, S.agent).catch(fail),
    'ho-hide': (el) => { try { localStorage.setItem('blinkercode.quota', el.dataset.k); } catch (_) { /* rien */ } setHTML($('#chat-limit'), ''); },
    'chat-down': () => { S.pinned = true; toEnd(); },
    'chat-add': (el) => menu(el, [{ label: t('Joindre des fichiers'), icon: 'upload', run: () => $('#chat-input').click() }, { label: t('Messages enregistrés'), icon: 'archive', run: () => snippets($('#chat-text')) }, slug !== FREE && { label: t('Revenir en arrière'), icon: 'undo', run: () => page.goBack() }, slug !== FREE && { label: t('Voir le site'), icon: 'globe', run: () => { location.hash = `#/site/${enc(slug)}`; } }, slug !== FREE && availableAgents().length > 1 && { label: t('Comparer plusieurs IA'), icon: 'columns', run: () => versusDialog(slug, $('#chat-text').value.trim(), () => { S.draftMsg = ''; const ta = $('#chat-text'); if (ta) { ta.value = ''; growArea(ta); } }) }]),
    'file-del': (el) => { const [f] = S.files.splice(+el.dataset.i, 1); drawFiles(); if (f?.id) api('DELETE', `/api/attachments/${f.id}`).catch(() => {}); },
    'msg-copy': (el) => copyText(S.chat?.messages?.[+el.dataset.i]?.text || '', t('Message copié')),
    'msg-delegate': (el) => delegateDialog(S.chat?.messages?.[+el.dataset.i]?.text || ''),
    delegate: () => delegateDialog($('#chat-text').value.trim()),
  };
}
