// Éléments partagés par plusieurs pages.
import { fmtNum, fmtPct, LOCALE, t, tp } from '../i18n.js';
import { esc } from '../load.js';
import { renderMarkdown } from '../md.js';
import { $, $$, ago, api, enc, fail, fmtBytes, ic, toast } from './core.js';
import { modeLabel } from './status.js';
import { agentId, agentShort, isOther, modelLabel, stopClaude } from './agents.js';
import { duoIcon } from './shell.js';
import { answerClaude } from './direct.js';
import { withTrust } from './launch.js';
import { CLEAN_APPROVED, CLEAN_DO, CLEAN_NOTE, fmtDur, taskKind } from './projects.js';

/* ------------------------------------------------------------ tâches Claude */
const TASK_ST = { running: ['accent', t('En cours')], ok: ['ok', t('Terminée')], error: ['err', t('En échec')], skipped: ['warn', t('Passée')], missed: ['warn', t('Manquée')] };
// Titre d'une tâche dans les listes, et dernière ligne sans la syntaxe Markdown (#, **, `…`)
const taskTitle = (tk) => tk.title || { 'clean-report': t('Inventaire de nettoyage'), clean: t('Nettoyage') }[taskKind(tk)] || tk.prompt.split('\n')[0];
const plainLine = (x) => String(x).replace(/^\s*(#{1,6}|[-*>]|\d+\.)\s+/, '').replace(/[*_`]+/g, '').replace(/\[([^\]]*)\]\([^)]*\)/g, '$1');
export const taskIcon = (tk) => (tk.agent ? duoIcon(tk.slug, tk.agent) : `<span class="picon">${ic('term', 20, 2)}</span>`);
const DOTS = '<span class="wdots" aria-hidden="true"><i></i><i></i><i></i><i></i></span>';
export const taskChip = (tk) => {
  const [cls, label] = TASK_ST[tk.status] || ['', tk.status];
  return `<span class="tchip ${cls}">${tk.status === 'running' ? DOTS : ic(tk.status === 'ok' ? 'check' : tk.status === 'error' ? 'x' : 'clock', 14, 2.4)}${esc(label)}</span>`;
};
export function taskRows(list, { project = false, actions = false } = {}) {
  return list.map((tk) => {
    const run = tk.status === 'running';
    const meta = [project && tk.name, tk.agent ? agentShort(tk.agent) : t('Commande'), run ? '' : ago(tk.finished || tk.started), !run && tk.finished && tk.started ? fmtDur(tk.finished - tk.started) : ''].filter(Boolean);
    return `<div class="trow ${run ? 'run' : ''} ${tk.status === 'error' ? 'bad' : ''}"><button type="button" class="trow-main" data-act="task" data-id="${esc(tk.id)}">${taskIcon(tk)}
      <span class="trow-t"><span class="trow-h"><b>${esc(taskTitle(tk))}</b>${taskChip(tk)}</span>
        <span class="trow-s">${esc(meta.join(' · '))}${run ? `${meta.length ? ' · ' : ''}<span data-since="${tk.started}">${clockDur(Date.now() / 1000 - tk.started)}</span>` : ''}</span>
        ${tk.last ? `<span class="trow-l">${esc(plainLine(tk.last))}</span>` : ''}</span></button>
      ${actions && tk.status === 'error' ? `<button type="button" class="btn sm" data-act="task-retry" data-id="${esc(tk.id)}">${ic('refresh', 16, 2)}${t('Relancer')}</button>` : ''}</div>`;
  }).join('');
}

/* ------------------------------------------------------ actions d'un agent, regroupées */
// Durée comme dans les applications d'agents : 45s, 9min 49s, 1h 05min
function clockDur(sec) {
  const v = Math.max(0, Math.floor(sec)), m = Math.floor(v / 60);
  return v < 60 ? `${v}s` : m < 60 ? `${m}min ${String(v % 60).padStart(2, '0')}s` : `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, '0')}min`;
}
// Un seul minuteur pour toutes les durées en cours affichées
setInterval(() => { if (!document.hidden) for (const el of $$('[data-since]')) el.textContent = clockDur(Date.now() / 1000 - +el.dataset.since); }, 1000);
const ACT_ICONS = { edit: 'edit', create: 'filePlus', run: 'term', read: 'file', search: 'search', web: 'globe', agent: 'split', other: 'spark', think: 'spark' };
const actKind = (m) => m.kind || (/edit|patch|replace/i.test(m.text) ? 'edit' : /write|create/i.test(m.text) ? 'create' : /bash|shell|command|exec|commande/i.test(m.text) ? 'run' : /web|fetch/i.test(m.text) ? 'web' : /grep|glob|search|find|list/i.test(m.text) ? 'search' : /read|view/i.test(m.text) ? 'read' : 'other');
const baseName = (p) => String(p).split('/').pop();
const actFiles = (m) => (m.paths?.length ? m.paths : m.detail ? [m.detail] : []);
const plusMinus = (add, del) => (add || del ? `<span class="pm">${add ? `<span class="c-ok">+${add}</span>` : ''}${del ? ` <span class="c-err">−${del}</span>` : ''}</span>` : '');
// « Modifié 6 fichiers, exécuté 2 commandes, lu 1 fichier » ; une action seule : son intention
function actsText(list) {
  if (list.length === 1 && list[0].desc) return list[0].desc;
  const by = {}, out = [];
  for (const m of list) (by[actKind(m)] ||= []).push(m);
  const names = (l) => [...new Set(l.flatMap(actFiles).map(baseName))];
  const created = names(by.create || []), edited = names(by.edit || []).filter((f) => !created.includes(f));
  // Un ou deux fichiers : leurs noms ; au-delà, leur nombre
  const said = (n, one, both, many) => (n.length === 1 ? one({ a: n[0] }) : n.length === 2 ? both({ a: n[0], b: n[1] }) : many(n.length));
  if (edited.length) out.push(said(edited, (v) => t('Modifié {a}', v), (v) => t('Modifié {a} et {b}', v), (n) => tp(n, 'Modifié {n} fichier', 'Modifié {n} fichiers')));
  if (created.length) out.push(said(created, (v) => t('Créé {a}', v), (v) => t('Créé {a} et {b}', v), (n) => tp(n, 'Créé {n} fichier', 'Créé {n} fichiers')));
  if (by.run) out.push(tp(by.run.length, 'Exécuté {n} commande', 'Exécuté {n} commandes'));
  if (by.read) { const n = names(by.read).length || by.read.length; out.push(tp(n, 'Lu {n} fichier', 'Lu {n} fichiers')); }
  if (by.search) out.push(tp(by.search.length, 'Fait {n} recherche', 'Fait {n} recherches'));
  if (by.web) out.push(tp(by.web.length, 'Consulté {n} page', 'Consulté {n} pages'));
  if (by.agent) out.push(tp(by.agent.length, 'Lancé {n} sous-agent', 'Lancé {n} sous-agents'));
  if (by.other) out.push(by.other.length === 1 ? t('Utilisé {a}', { a: by.other[0].text }) : tp(by.other.length, 'Utilisé {n} outil', 'Utilisé {n} outils'));
  const bad = list.filter((m) => m.error).length;
  return out.map((x, i) => (i ? x.charAt(0).toLowerCase() + x.slice(1) : x)).join(', ') + (bad ? `, ${tp(bad, '{n} a échoué', '{n} ont échoué')}` : '');
}
// Une ligne grise par suite d'actions ; dépliée : chaque action
// Image touchée : en grand, avec de quoi la télécharger et passer aux autres images de la conversation
document.addEventListener('click', (e) => {
  const a = e.target.closest?.('[data-zoom]');
  if (!a || e.ctrlKey || e.metaKey) return;
  e.preventDefault();
  const all = [...new Map($$('[data-zoom]', a.closest('dialog, .chat-in, .main') || document).map((x) => [x.dataset.zoom, x.dataset.name])).entries()];
  let at = Math.max(0, all.findIndex(([id]) => id === a.dataset.zoom));
  const many = all.length > 1, d = document.createElement('dialog');
  d.className = 'zoom';
  d.innerHTML = `<div class="zoom-h"><b class="ellipsis"></b>${many ? '<span class="small muted" id="zoom-n" aria-live="polite"></span>' : ''}<a class="btn icon ghost" aria-label="${t('Télécharger')}" title="${t('Télécharger')}">${ic('download', 18, 2)}</a><button type="button" class="btn icon ghost" data-x aria-label="${t('Fermer')}" title="${t('Fermer')}">${ic('x', 18)}</button></div>
    <div class="zoom-b"><img>${many ? `<button type="button" class="btn icon zoom-p" data-go="-1" aria-label="${t('Image précédente')}" title="${t('Image précédente')}">${ic('chevron', 22, 2)}</button><button type="button" class="btn icon zoom-s" data-go="1" aria-label="${t('Image suivante')}" title="${t('Image suivante')}">${ic('chevron', 22, 2)}</button>` : ''}</div>`;
  const img = $('img', d), show = (k) => {
    if (!all[at + k]) return;
    at += k;
    const [id, name] = all[at], url = `/api/attachments/${enc(id)}`, dl = $('a', d);
    img.src = url; img.alt = name; img.classList.remove('full');
    $('b', d).textContent = name; dl.href = `${url}?download=1`; dl.download = name;
    if (!many) return;
    $('#zoom-n', d).textContent = `${at + 1} / ${all.length}`;
    $('[data-go="-1"]', d).disabled = !at; $('[data-go="1"]', d).disabled = at === all.length - 1;
    for (const n of [at - 1, at + 1]) if (all[n]) new Image().src = `/api/attachments/${enc(all[n][0])}`; // les voisines, d'avance
  };
  show(0);
  document.body.append(d);
  d.onclose = () => d.remove();
  let x0 = null, swiped = false;
  d.onclick = (ev) => {
    const b = ev.target.closest('button');
    if (b?.dataset.go) show(+b.dataset.go);
    else if (ev.target === img) { if (!swiped) img.classList.toggle('full'); } // taille réelle, à faire défiler
    else if (ev.target === d || b || ev.target.classList.contains('zoom-b')) d.close();
  };
  d.onkeydown = (ev) => { const k = { ArrowLeft: -1, ArrowRight: 1 }[ev.key]; if (k) { ev.preventDefault(); show(k); } };
  // Au doigt : glisser vers la gauche ou la droite, sauf en taille réelle où l'on déplace l'image
  d.ontouchstart = (ev) => { swiped = false; x0 = ev.touches.length === 1 && !img.classList.contains('full') ? [ev.touches[0].clientX, ev.touches[0].clientY] : null; };
  d.ontouchend = (ev) => {
    if (!x0) return;
    const dx = ev.changedTouches[0].clientX - x0[0], dy = ev.changedTouches[0].clientY - x0[1];
    if (Math.abs(dx) > 50 && Math.abs(dx) > 1.5 * Math.abs(dy)) { swiped = true; show(dx < 0 ? 1 : -1); }
  };
  d.showModal();
});
const shots = (list) => { const l = list.flatMap((m) => m.images || []); return l.length ? `<div class="shots">${l.map((f) => `<button type="button" data-zoom="${esc(f.id)}" data-name="${esc(f.name)}" aria-label="${t('Voir {name} en grand', { name: esc(f.name) })}"><img src="/api/attachments/${enc(f.id)}" alt="" loading="lazy"></button>`).join('')}</div>` : ''; };
export function actsHtml(list, id) {
  const sum = (k) => list.reduce((a, m) => a + (m[k] || 0), 0);
  return `<details class="acts" data-k="${id}"><summary><span class="acts-t">${esc(actsText(list))}</span>${plusMinus(sum('add'), sum('del'))}${ic('chevron', 16, 2.2)}</summary>
    <div class="acts-l">${list.map((m) => `<div class="${m.error ? 'bad' : ''}">${ic(ACT_ICONS[actKind(m)], 16, 2)}<span class="acts-d">${m.desc ? `<span>${esc(m.desc)}</span>` : ''}${m.detail ? `<span class="mono" title="${esc(m.detail)}">${esc(m.detail)}</span>` : m.desc ? '' : `<span>${esc(m.text)}</span>`}</span>${plusMinus(m.add, m.del)}</div>`).join('')}</div></details>` + shots(list);
}
// Ligne animée du bas : ce que l'agent fait maintenant, et depuis quand
export function liveLine(d, since_) {
  const f = d && baseName(d.detail || '');
  const text = !d || d.kind === 'think' ? t('Réfléchit…') : d.desc || {
    edit: () => t('Modifie {a}', { a: f }), create: () => t('Crée {a}', { a: f }), run: () => t('Exécute {a}', { a: d.detail || t('une commande') }), read: () => t('Lit {a}', { a: f }),
    search: () => t('Cherche dans le projet'), web: () => t('Consulte le web'), agent: () => t('Attend un sous-agent') }[d.kind]?.() || t('Utilise {a}', { a: d.text || '' });
  return `<div class="live" role="status">${DOTS}<span class="live-t">${esc(text)}</span>${since_ ? `<span class="live-s" data-since="${since_}" aria-hidden="true">${clockDur(Date.now() / 1000 - since_)}</span>` : ''}</div>`;
}
// Fil d'une tâche ou d'une conversation passée : textes mis en forme, actions regroupées
// Fichier joint : vignette pour une image, nom pour le reste
const fileChip = (f) => `<a class="fchip" ${String(f.type).startsWith('image/') && f.type !== 'image/svg+xml' && f.id ? `data-zoom="${esc(f.id)}" data-name="${esc(f.name)}"` : ''} href="/api/attachments/${enc(f.id || '')}" target="_blank" rel="noopener">${String(f.type).startsWith('image/') && f.type !== 'image/svg+xml' && f.id ? `<img src="/api/attachments/${enc(f.id)}" alt="" loading="lazy">` : ic('file', 18, 2)}<span class="ellipsis">${esc(f.name || '')}</span></a>`;
// Fichiers remis par l'agent : à télécharger, avec un aperçu pour les images
export const givenCard = (m) => `<div class="given">${m.desc ? `<p>${esc(m.desc)}</p>` : ''}<div class="fchips">${m.given.map((f) => (!f.exists ? `<span class="fchip gone">${ic('file', 18, 2)}<span class="ellipsis">${esc(f.name)}</span><small>${t('n’est plus sur le serveur')}</small></span>`
  : `<a class="fchip" ${f.type.startsWith('image/') && f.type !== 'image/svg+xml' ? `data-zoom="${esc(f.id)}" data-name="${esc(f.name)}"` : ''} href="/api/attachments/${enc(f.id)}?download=1" download="${esc(f.name)}">${f.type.startsWith('image/') && f.type !== 'image/svg+xml' ? `<img src="/api/attachments/${enc(f.id)}" alt="" loading="lazy">` : ic('download', 18, 2)}<span class="ellipsis">${esc(f.name)}</span>${f.size ? `<small>${fmtBytes(f.size)}</small>` : ''}</a>`)).join('')}</div></div>`;
export const userBubble = (m) => `<div class="bub">${m.files?.length ? `<div class="fchips">${m.files.map(fileChip).join('')}</div>` : ''}${m.text ? `<div class="bub-t">${esc(m.text)}</div>` : ''}</div>`;
async function feedHtml(list, md) {
  const out = [];
  let acts = [];
  const flush = (i) => { if (acts.length) { out.push(actsHtml(acts, `f${i}`)); acts = []; } };
  for (const [i, e] of list.entries()) {
    if (e.role === 'tool' && !e.given?.length) { acts.push(e); continue; }
    flush(i);
    if (e.role === 'tool') { out.push(givenCard(e)); continue; }
    if (e.role === 'out') { out.push(`<pre class="journal tout">${esc(e.text)}</pre>`); continue; }
    if (e.role === 'user') { out.push(userBubble(e)); continue; }
    let h = md?.get(e.text);
    if (h === undefined) { try { h = await renderMarkdown(e.text); } catch (_) { h = `<p class="plain-text">${esc(e.text)}</p>`; } md?.set(e.text, h); }
    out.push(`<div class="rep"><div class="md">${h}</div></div>`);
  }
  flush('z');
  return out.join('');
}
export async function openTask(id) {
  if ($('#task-dlg')) $('#task-dlg').close();
  const d = document.createElement('dialog');
  d.id = 'task-dlg';
  d.className = 'wide';
  d.innerHTML = '<div class="skeleton"><span class="spin"></span></div>';
  document.body.append(d);
  let timer = null, alive = true;
  d.addEventListener('close', () => { alive = false; clearTimeout(timer); d.remove(); });
  d.addEventListener('click', (e) => { if (e.target === d) d.close(); });
  d.showModal();
  let task = null, resultHtml = null, shown = '';
  const md = new Map();
  const draw = async () => {
    let tk;
    try { tk = await api('GET', `/api/tasks/${enc(id)}`); } catch (e) { d.innerHTML = `<div class="notice err">${esc(e.message)}</div>`; return; }
    if (!alive) return;
    task = tk;
    const kind = taskKind(tk), running = tk.status === 'running', cmd = !tk.agent;
    const box = $('.task-log', d);
    const atEnd = !box || box.scrollHeight - box.scrollTop - box.clientHeight < 30;
    const evs = tk.events.map((e) => (e.k === 'tool' ? { ...e, role: 'tool', text: e.name } : { role: e.k === 'out' ? 'out' : 'assistant', text: e.t }));
    const last = evs[evs.length - 1], doing = running && last?.role === 'tool' ? evs.pop() : null;
    // Le dernier texte de l'agent est souvent son résultat : pas deux fois
    if (tk.result?.text && last?.role === 'assistant' && last.text.trim() === tk.result.text.trim()) evs.pop();
    const steps = await feedHtml(evs, md);
    if (tk.result && resultHtml === null) {
      try { resultHtml = await renderMarkdown(tk.result.text || ''); } catch (_) { resultHtml = `<p>${esc(tk.result.text || '')}</p>`; }
    }
    if (!alive) return;
    const who = agentShort(tk.agent);
    const report = kind === 'clean-report' && tk.status === 'ok';
    const nTools = evs.filter((e) => e.role === 'tool').length;
    const meta = [tk.name, cmd ? t('Commande') : who, tk.branch, tk.model && modelLabel(tk.agent, tk.model), cmd ? '' : modeLabel(tk.mode, tk.agent)].filter(Boolean);
    const body = `<div class="tdlg">
      <header class="tdlg-h">${taskIcon(tk)}<div class="two"><h2>${esc(taskTitle(tk).slice(0, 160))}</h2><span class="sub">${esc(meta.join(' · '))}</span></div>
        <span class="tdlg-st">${taskChip(tk)}<span class="small muted">${running ? `<span data-since="${tk.started}">${clockDur(Date.now() / 1000 - tk.started)}</span>` : fmtDur((tk.finished || tk.started) - tk.started)}</span></span>
        <button type="button" class="btn icon" data-x="close" aria-label="${t('Fermer')}">${ic('x', 20, 2)}</button></header>
      <div class="task-log tfeed">
        ${kind === 'clean-report' || kind === 'clean' ? '' : cmd ? `<pre class="tcmd"><span aria-hidden="true">$ </span>${esc(tk.prompt)}</pre>` : `<div class="bub"><div class="bub-t">${esc(tk.prompt)}</div></div>`}
        ${tk.result && nTools ? `<details class="tsteps" data-k="steps"><summary>${ic('chevron', 16, 2.2)}${tp(nTools, '{n} étape de travail', '{n} étapes de travail')}</summary><div class="tfeed">${steps}</div></details>` : steps}
        ${running ? (cmd ? '' : liveLine(doing && { ...doing, kind: actKind(doing) }, tk.started)) : ''}
        ${tk.result ? `<div class="tresult ${tk.result.error ? 'err' : ''}">${tk.result.error ? `<b class="c-err">${t('Échec')}</b>` : ''}<div class="md">${resultHtml}</div></div>` : ''}
        ${!running && cmd ? `<span class="small ${tk.exit_code ? 'c-err' : 'muted'}">${t('Code de sortie : {code}', { code: tk.exit_code ?? '?' })}</span>` : ''}
      </div>
      ${report ? `<div class="tapprove" title="${t('{agent} supprime ce qui est sûr dans cette liste. Les fichiers suivis par Git restent récupérables ; rien n’est validé ni poussé.', { agent: who })}">
        <span class="tq">${ic('broom', 18, 2)}<b>${t('Nettoyer selon ce rapport ?')}</b></span>
        <label class="tnote"><span class="sr">${t('Précisions')}</span><input id="clean-note" maxlength="500" placeholder="${t('Précisions (facultatif) : garde le dossier docs/…')}"></label>
        <span class="row nowrap" style="gap:6px"><button class="btn sm ghost" data-x="close">${t('Ignorer')}</button><button class="btn sm primary" data-x="approve">${ic('check', 16, 2)}${t('Valider et nettoyer')}</button></span>
      </div>` : ''}
      <footer class="row tdlg-f">${running ? `<button class="btn danger" data-x="stop">${t('Arrêter')}</button>` : `<button class="btn ghost" data-x="del">${ic('trash', 18, 2)}${t('Supprimer')}</button>`}<span class="grow"></span>
        ${running || kind === 'clean-report' ? '' : `<button class="btn" data-x="retry">${ic('refresh', 18, 2)}${t('Relancer')}</button>`}
        ${kind === 'clean-report' || cmd || tk.slug === FREE ? '' : `<a class="btn ${report ? '' : 'primary'}" href="#/projets/${enc(tk.slug)}/git" data-x="git">${t('Voir les modifications')}</a>`}</footer></div>`;
    // Rien de neuf : on ne touche pas à ce qui est déplié ou sélectionné
    if (body.replace(/(data-since="\d+[.\d]*"[^>]*>)[^<]*/g, '$1') !== shown) {
      shown = body.replace(/(data-since="\d+[.\d]*"[^>]*>)[^<]*/g, '$1');
      const open = $$('details[open]', d).map((x) => x.dataset.k), top = box?.scrollTop;
      d.innerHTML = body;
      for (const x of $$('details', d)) if (open.includes(x.dataset.k)) x.open = true;
      if (top !== undefined && !atEnd) $('.task-log', d).scrollTop = top;
    }
    const log = $('.task-log', d);
    if (log && running && atEnd) log.scrollTop = log.scrollHeight;
    if (running) timer = setTimeout(draw, 2000);
  };
  d.onclick = async (e) => {
    const b = e.target.closest('[data-x]');
    if (!b || b.closest('.md')) { if (e.target === d) d.close(); return; }
    if (b.dataset.x === 'close' || b.dataset.x === 'git') d.close();
    if (b.dataset.x === 'retry') {
      b.disabled = true;
      try { const n = await withTrust((trust) => api('POST', `/api/tasks/${enc(id)}/retry`, { trust })); toast(t('Tâche relancée')); document.dispatchEvent(new CustomEvent('tasks-changed')); openTask(n.id); } catch (err) { if (!err.quiet) fail(err); b.disabled = false; }
      return;
    }
    if (b.dataset.x === 'stop') { try { await api('POST', `/api/tasks/${enc(id)}/stop`); toast(t('Tâche arrêtée')); draw(); } catch (err) { fail(err); } }
    if (b.dataset.x === 'approve' && task?.result) {
      b.disabled = true;
      const note = ($('#clean-note', d)?.value || '').trim();
      const prompt = `${CLEAN_DO}\n\n${CLEAN_APPROVED}\n\n${task.result.text.slice(0, 15000)}${note ? `\n\n${CLEAN_NOTE} ${note}` : ''}`;
      try {
        const r = await withTrust((trust) => api('POST', `/api/projects/${enc(task.slug)}/tasks`, { prompt, mode: 'auto', kind: 'clean', trust, agent: task.agent || 'claude' }));
        toast(t('Nettoyage de {name} lancé', { name: task.name }));
        d.close();
        document.dispatchEvent(new CustomEvent('tasks-changed'));
        openTask(r.id);
      } catch (err) { fail(err); b.disabled = false; }
    }
    if (b.dataset.x === 'del') { try { await api('DELETE', `/api/tasks/${enc(id)}`); toast(t('Tâche supprimée')); d.close(); document.dispatchEvent(new CustomEvent('tasks-changed')); } catch (err) { fail(err); } }
  };
  draw();
}

export async function openTranscript(base, id, agent = 'claude') {
  const d = document.createElement('dialog');
  d.className = 'wide';
  d.innerHTML = '<div class="skeleton"><span class="spin"></span></div>';
  document.body.append(d);
  d.addEventListener('close', () => d.remove());
  d.addEventListener('click', (e) => { if (e.target === d || e.target.closest('[data-x=close]')) d.close(); });
  d.showModal();
  let conv;
  try { conv = await api('GET', isOther(agent) ? `${base}/agents/history/${enc(id)}?agent=${agentId(agent)}` : `${base}/claude/history/${enc(id)}`); } catch (e) { d.innerHTML = `<div class="notice err">${esc(e.message)}</div>`; return; }
  const feed = await feedHtml(conv.messages);
  d.innerHTML = `<div class="stack" style="gap:12px">
    <div class="row" style="justify-content:space-between"><h2 style="margin:0">${esc(conv.title || t('Conversation'))}</h2><button class="btn icon ghost" data-x="close" aria-label="${t('Fermer')}">${ic('x', 16)}</button></div>
    ${conv.total > conv.messages.length ? `<p class="small muted" style="margin:0">${t('Les {n} derniers éléments sur {total}.', { n: conv.messages.length, total: conv.total })}</p>` : ''}
    <div class="transcript tfeed">${feed || `<div class="empty small">${t('Conversation vide.')}</div>`}</div></div>`;
  const tr = $('.transcript', d);
  tr.scrollTop = tr.scrollHeight;
}

/* ------------------------------------------------------------ éléments communs */
// Filtre rapide au-dessus d'une liste : un texte et un choix. Le résultat est redessiné à chaque touche, sans redemander au serveur
export const quickFilter = (label, hint, picks) => `<div class="toolbar qf" hidden><label class="searchbox">${ic('search', 20, 2)}<span class="sr">${label}</span><input type="search" data-qf placeholder="${hint}" autocomplete="off" spellcheck="false"></label>
  <div class="seg sm" role="group" aria-label="${label}">${picks.map(([v, l, logo]) => `<button type="button" class="ico" data-qp="${v}" aria-pressed="${!v}" ${logo ? `title="${l}" aria-label="${l}"` : ''}>${logo || l}</button>`).join('')}</div></div>`;
export function wireFilter(main, draw) {
  const box = $('.qf', main), inp = $('[data-qf]', box), plain = (v) => String(v || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const f = { pick: '', has: (...texts) => { const all = plain(texts.join(' ')); return plain(inp.value).split(/\s+/).every((w) => all.includes(w)); }, show: (on) => { box.hidden = !on && !inp.value && !f.pick; } };
  inp.oninput = draw;
  $('.seg', box).onclick = (e) => { const b = e.target.closest('[data-qp]'); if (!b) return; f.pick = b.dataset.qp; for (const x of $$('[data-qp]', box)) x.setAttribute('aria-pressed', String(x === b)); draw(); };
  return f;
}
export function pageHeader(title, subtitle, actions = '') {
  return `<header class="page-head"><div class="titles"><h1>${title}</h1>${subtitle ? `<p class="muted">${subtitle}</p>` : ''}</div>${actions ? `<div class="row">${actions}</div>` : ''}</header>`;
}

// Conversations sans projet : un dossier à part, tenu par le serveur
export const FREE = 'conversation-libre';
export const projectIcon = (p, cls = '') => (p.slug === FREE ? `<span class="picon ${cls}">${ic('message', 20, 2)}</span>` : p.icon
  ? `<span class="picon has-img ${cls}"><img src="/api/projects/${enc(p.slug)}/icon?v=${p.icon}" alt="" loading="lazy"></span>`
  : `<span class="picon ${cls}">${ic('folder', cls.includes('xl') ? 40 : cls.includes('lg') ? 28 : 20, 2)}</span>`);

// Plateformes visées (Android, Windows, Linux, macOS, iOS, Web)
const PLATFORM_LOGOS = { Android: 'android.svg', Windows: 'windows.svg', Linux: 'linux.svg', macOS: 'apple.svg', iOS: 'apple.svg', Web: 'web.svg', Discord: 'discord.svg', Telegram: 'telegram.svg' };
export const PLATFORMS = ['Android', 'iOS', 'Windows', 'Linux', 'macOS', 'Web', 'Discord', 'Telegram'];
export const platformBadges = (list) => list.map((t) => `<span class="plat" title="${esc(t)}" role="img" aria-label="${esc(t)}">${PLATFORM_LOGOS[t]
  ? `<img src="/logos/platform/${PLATFORM_LOGOS[t]}" alt="" width="18" height="18"${['macOS', 'iOS', 'Linux'].includes(t) ? ' class="inv-dark"' : ''}>` : ic('globe', 18, 2)}</span>`).join('');
// Technos : logo quand on en a un (selfh.st/icons), sinon l'étiquette en texte
// Technos connues, par famille (l'ordre sert au sélecteur des réglages), avec leur logo dans /logos/tech
const TECH_GROUPS = {
  [t('Langages')]: { Kotlin: 'kotlin', Java: 'java', Swift: 'swift', Dart: 'dart', Rust: 'rust', Go: 'golang', Python: 'python', TypeScript: 'typescript', JavaScript: 'javascript', 'C#': 'csharp', 'C/C++': 'cplusplus', PHP: 'php', Ruby: 'ruby', Lua: 'lua', Elixir: 'elixir', Haskell: 'haskell', Scala: 'scala', Zig: 'zig', Shell: 'bash', HTML: 'html5', CSS: 'css3', Sass: 'sass' },
  [t('Environnements')]: { 'Node.js': 'node-js', Deno: 'denojs', Bun: 'bun', '.NET': 'dot-net' },
  [t('Mobile et bureau')]: { Flutter: 'flutter', 'React Native': 'react', 'Jetpack Compose': 'jetpackcompose', Avalonia: 'avalonia', Electron: 'electron', Tauri: 'tauri', Qt: 'qt', GTK: '' },
  [t('Web (interface)')]: { React: 'react', Vue: 'vuejs', Svelte: 'svelte', Angular: 'angular', 'Next.js': 'nextjs', Nuxt: 'nuxtjs', Astro: 'astro', Vite: 'vitejs', 'Tailwind CSS': 'tailwindcss' },
  [t('Web (serveur)')]: { Express: 'express', NestJS: 'nestjs', Django: 'django', Flask: 'flask', FastAPI: 'fastapi', Laravel: 'laravel', Symfony: 'symfony', Rails: 'rails', Spring: 'spring' },
  [t('Données')]: { PostgreSQL: 'postgresql', MySQL: 'mysql', SQLite: 'sqlite', MongoDB: 'mongodb', Redis: 'redis', Supabase: 'supabase', Firebase: 'firebase', Prisma: 'prisma' },
  [t('Infra et jeux')]: { Docker: 'docker', Kubernetes: 'kubernetes', Nginx: 'nginx', Godot: 'godot', Unity: 'unity' },
};
const TECH_LOGOS = Object.fromEntries(Object.values(TECH_GROUPS).flatMap((g) => Object.entries(g)).filter(([, f]) => f).map(([t, f]) => [t, `${f}.svg`]));
// Logos noirs : inversés en thème sombre
const DARK_TECH = new Set(['Rust', 'Deno', 'Express', 'Flask', 'Next.js', 'Symfony', 'Prisma', 'Unity', 'Django']);
const techImg = (t, size) => `<img src="/logos/tech/${TECH_LOGOS[t]}" alt="" width="${size}" height="${size}"${DARK_TECH.has(t) ? ' class="inv-dark"' : ''}>`;
// Les plateformes (Android, Windows…) ont leur propre ligne : on ne les répète pas dans les technos
export const KNOWN_TECHS = Object.values(TECH_GROUPS).flatMap((g) => Object.keys(g));
export const techGroup = (t) => Object.keys(TECH_GROUPS).find((g) => t in TECH_GROUPS[g]) || '';
export const techIcon = (t) => (TECH_LOGOS[t] ? techImg(t, 18) : '');
export const platIcon = (t) => (PLATFORM_LOGOS[t] ? `<img src="/logos/platform/${PLATFORM_LOGOS[t]}" alt="" width="18" height="18"${['macOS', 'iOS', 'Linux'].includes(t) ? ' class="inv-dark"' : ''}>` : ic('globe', 18, 2));
const techBadge = (t) => (TECH_LOGOS[t]
  ? `<span class="tech" role="img" title="${esc(t)}" aria-label="${esc(t)}">${techImg(t, 22)}</span>`
  : `<span class="tag">${esc(t)}</span>`);
// Au-delà de `max`, les premières (les plus importantes, triées par le serveur) puis « +N » qui déplie le reste
// `max` places en tout : au-delà, les max−1 premières puis « +N » (la ligne garde sa largeur)
export const techBadges = (tags, max = 5) => {
  const list = tags.filter((t) => !PLATFORMS.includes(t));
  if (list.length <= max) return list.map(techBadge).join('');
  const rest = list.slice(max - 1);
  return list.slice(0, max - 1).map(techBadge).join('')
    + `<span class="tech-rest" hidden>${rest.map(techBadge).join('')}</span>`
    + `<button type="button" class="tech tech-more" aria-expanded="false" data-n="${rest.length}" title="${esc(rest.join(', '))}" aria-label="${t('Voir les {n} autres technos : {list}', { n: rest.length, list: esc(rest.join(', ')) })}">+${rest.length}</button>`;
};
// Le bouton « +N » est dans des cartes cliquables : on l'intercepte avant elles
document.addEventListener('click', (e) => {
  const b = e.target.closest?.('.tech-more');
  if (!b) return;
  e.preventDefault(); e.stopPropagation();
  const open = b.getAttribute('aria-expanded') !== 'true';
  b.setAttribute('aria-expanded', String(open));
  b.previousElementSibling.hidden = !open;
  b.textContent = open ? '−' : `+${b.dataset.n}`;
  b.setAttribute('aria-label', open ? t('Replier les technos') : t('Voir les {n} autres technos : {list}', { n: b.dataset.n, list: b.title }));
}, true);

// Plateformes visées et technos, avec leur libellé (cartes et page du projet)
export const facets = (p, cls = '') => {
  const plat = p.platforms?.length ? platformBadges(p.platforms) : '';
  const tech = techBadges(p.tags || []);
  if (!plat && !tech) return '';
  return `<div class="facets ${cls}">${plat ? `<div class="facet"><span class="lbl">${t('Plateformes')}</span><span class="plats">${plat}</span></div>` : ''}${tech ? `<div class="facet"><span class="lbl">${t('Technos')}</span><span class="row techs" style="gap:6px">${tech}</span></div>` : ''}</div>`;
};

/* Sessions « dépôt » : Claude interactif dans le tmux qui porte le nom du dossier */
export const repoStatus = (r, agent = agentShort(r.agent)) => (isOther(r.agent) ? (!r.claude ? { short: t('Shell · {agent} arrêté', { agent }), cls: 'warn', lead: '' }
  : r.status === 'waiting' ? { short: t('{agent} attend ta validation', { agent }), cls: 'warn', lead: 'warn' }
    : r.status === 'busy' ? { short: t('{agent} travaille', { agent }), cls: 'ok', lead: 'ok' }
      : r.rc ? { short: t('Remote Control actif'), cls: 'ok', lead: 'ok' } : { short: t('{agent} actif dans le terminal', { agent }), cls: 'ok', lead: 'ok' })
  : !r.claude ? { short: t('Shell · Claude arrêté'), cls: 'warn', lead: '' }
    : r.rc ? { short: t('Remote Control actif'), cls: 'ok', lead: 'ok' } : { short: t('Claude actif dans le terminal'), cls: 'ok', lead: 'ok' });
// Session tmux d'une branche en parallèle : ?branch=x côté API, ?branche=x dans l'adresse de la page.
// Agent : ?agent=codex, ?agent=antigravity (Claude sans paramètre), dans l'API comme dans l'adresse de la page.
export const qs = (pairs) => { const q = pairs.filter(([, v]) => v).map(([k, v]) => `${k}=${enc(v)}`).join('&'); return q ? `?${q}` : ''; };
export const brQ = (b, a) => qs([['branch', b], ['agent', a && agentId(a) !== 'claude' ? agentId(a) : '']]);
export const claudeHash = (slug, b, a) => `#/projets/${enc(slug)}/claude${qs([['branche', b], ['agent', a && agentId(a) !== 'claude' ? agentId(a) : '']])}`;
export const killText = (a) => (isOther(a) ? t('{agent} et tout ce qui tourne dans cette session tmux seront arrêtés.', { agent: agentShort(a) }) : t('Claude et tout ce qui tourne dans cette session tmux seront arrêtés.'));
export const sessionActs = (reload) => ({
  stop: async (el) => { if (await stopClaude(el.dataset.slug)) reload(); },
  answer: async (el) => { await answerClaude(el.dataset.slug, el.dataset.v, el.dataset.q); reload(); },
});

/* ------------------------------------------------------------------- utilisation de Claude */
const usageLevel = (v) => (v >= 90 ? 'err' : v >= 70 ? 'warn' : '');
export function resetText(ts) {
  if (!ts) return '';
  const d = new Date(ts * 1000), now = new Date();
  const hm = d.toLocaleTimeString(LOCALE, { hour: '2-digit', minute: '2-digit' });
  if (d.toDateString() === now.toDateString()) return t('Réinitialisation à {time}', { time: hm });
  return t('Réinitialisation : {day} {time}', { day: d.toLocaleDateString(LOCALE, { weekday: 'short' }), time: hm });
}
// Contexte de la session : barre, %, jetons utilisés sur la taille de la fenêtre (ex. 123k / 1M)
export function ctxPill(c) {
  if (!c || c.used == null) return '';
  const v = Math.max(0, Math.min(100, c.used)), lvl = v >= 85 ? 'err' : v >= 60 ? 'warn' : '';
  const nums = c.tokens != null && c.size ? `${fmtTok(c.tokens)} / ${fmtTok(c.size)}` : '';
  return `<span class="pill sm ctxp ${lvl}" title="${t('Contexte utilisé : {pct}', { pct: fmtPct(v) })}${nums ? ` ${t('({n} jetons)', { n: nums })}` : ''}"><span class="ctxbar" aria-hidden="true"><i style="width:${v}%"></i></span>${fmtPct(v)}${nums ? `<span class="ctxn">· ${nums}</span>` : ''}</span>`;
}
// Jetons en abrégé : 1,2M / 1.2M, 850k
export const fmtTok = (n) => (n >= 1e6 ? `${fmtNum(Math.round(n / 1e5) / 10)}M` : n >= 1e3 ? `${fmtNum(Math.round(n / 100) / 10)}k` : String(n));
export function usageBar(label, used, sub, cls = '') {
  const v = Math.max(0, Math.min(100, used));
  return `<div class="ubar"><div class="ubar-h"><b>${esc(label)}</b><span>${t('{pct} utilisés', { pct: fmtPct(used) })}</span></div>
    <div class="meter ${cls || usageLevel(used)}" role="progressbar" aria-label="${esc(label)}" aria-valuenow="${Math.round(v)}" aria-valuemin="0" aria-valuemax="100"><i style="width:${v}%"></i></div>
    ${sub ? `<span class="small muted">${sub}</span>` : ''}</div>`;
}
