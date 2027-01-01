// Comparer plusieurs IA sur la même demande : chacune travaille dans sa copie, on garde le résultat voulu.
import { t, tp } from '../i18n.js';
import { esc } from '../load.js';
import { renderDiff } from '../diff.js';
import { renderMarkdown } from '../md.js';
import { $, $$, ago, api, confirmBox, enc, every, fail, ic, isStale, routeGen, setHTML, toast } from './core.js';
import { AGENT_LABELS } from './names.js';
import { agentDefaultMode, agentLogo, agentModels, agentModes, agentShort, availableAgents, loadAgents, modelLabel, modelPref, pickModel, localMark } from './agents.js';
import { bind } from './router.js';
import { openTask, pageHeader } from './common.js';
import { formDialog } from './dialogs.js';
import { withTrust } from './launch.js';

/** Confirme, et demande quoi faire du travail en cours dans le projet. « commit », « aside », « » ou null (annulé). */
function askKeep(agent, dirty) {
  const title = t('Garder la version de {agent} ?', { agent: agentShort(agent) }), text = t('Elle est ajoutée au projet par un commit. Les autres versions et toutes les copies sont supprimées. Rien n’est envoyé au dépôt distant.');
  if (!dirty) return confirmBox(title, text, t('Garder')).then((ok) => (ok ? '' : null));
  return new Promise((resolve) => {
    const d = document.createElement('dialog');
    d.innerHTML = `<form method="dialog"><h2>${esc(title)}</h2><p class="muted">${text}</p>
      <fieldset class="stack" style="gap:8px;border:0;padding:0;margin:0"><legend><b>${tp(dirty, 'Le projet a {n} fichier modifié, pas encore validé', 'Le projet a {n} fichiers modifiés, pas encore validés')}</b></legend>
        <label class="gw-kind"><input type="radio" name="mine" value="aside" checked><span><b>${t('Les mettre de côté, puis les remettre')}</b><span class="hint">${t('Tu les retrouves non validés, après la version gardée.')}</span></span></label>
        <label class="gw-kind"><input type="radio" name="mine" value="commit"><span><b>${t('Les valider d’abord')}</b><span class="hint">${t('Un commit est créé avec eux avant la version gardée.')}</span></span></label></fieldset>
      <div class="row" style="justify-content:flex-end"><button type="button" class="btn ghost" data-close>${t('Annuler')}</button><button class="btn primary" value="ok">${t('Garder')}</button></div></form>`;
    document.body.append(d);
    $('[data-close]', d).onclick = () => d.close('cancel');
    d.addEventListener('close', () => { const v = $('[name=mine]:checked', d).value; d.remove(); resolve(d.returnValue === 'ok' ? v : null); });
    d.showModal();
  });
}

const CHUNK = 900 * 1024;
async function sendFile(slug, file) {
  const a = await api('POST', `/api/projects/${enc(slug)}/attachments`, { name: file.name, size: file.size });
  for (let off = 0; off < file.size; off += CHUNK) await api('PUT', `/api/attachments/${a.id}?offset=${off}`, file.slice(off, off + CHUNK));
  return a;
}

/** Un diff Git → { fichier : son morceau }. */
const byFile = (diff) => {
  const out = new Map();
  for (const part of diff.split(/^(?=diff --git )/m)) if (part.trim()) out.set(part.match(/^\+\+\+ b\/(.*)$/m)?.[1] || part.match(/^diff --git .* b\/(.*)$/m)?.[1] || '', part);
  return out;
};

/** Deux versions côte à côte, fichier par fichier. */
function sideDialog(c, url) {
  const runs = c.runs.map((r, i) => ({ ...r, i })).filter((r) => r.copy && r.files.length), pair = [runs[0].i, runs[1].i], cache = new Map();
  const d = document.createElement('dialog');
  d.className = 'wide vside';
  const pick = (n) => `<label><span class="sr">${n ? t('Version de droite') : t('Version de gauche')}</span><select class="sm" data-side="${n}">${runs.map((r) => `<option value="${r.i}" ${r.i === pair[n] ? 'selected' : ''}>${esc(agentShort(r.agent))}${runs.filter((x) => x.agent === r.agent).length > 1 ? ` ${r.i + 1}` : ''}</option>`).join('')}</select></label>`;
  d.innerHTML = `<div class="tdlg"><header class="tdlg-h"><div class="two"><h2>${t('Côte à côte')}</h2><span class="sub">${esc(c.name)}</span></div>${pick(0)}${pick(1)}<button type="button" class="btn icon" data-x aria-label="${t('Fermer')}">${ic('x', 20, 2)}</button></header><div class="vdiff" id="vs-side"></div></div>`;
  const get = async (i) => { if (!cache.has(i)) cache.set(i, await api('GET', `${url}/diff?branch=${enc(c.runs[i].branch)}`)); return cache.get(i); };
  const draw = async () => {
    const now = [...pair];
    let two;
    try { two = await Promise.all(now.map(get)); } catch (e) { fail(e); return; }
    if (String(now) !== String(pair) || !d.isConnected) return;
    const maps = two.map((x) => byFile(x.diff)), names = [...new Set([...maps[0].keys(), ...maps[1].keys()])].sort();
    const cell = (m, n, i) => `<div class="vcell"><span class="vwho small muted">${esc(agentShort(c.runs[i].agent))}</span>${m.has(n) ? renderDiff(m.get(n), 'unified', { showNames: false }) : `<div class="empty small">${t('Fichier non modifié par {agent}', { agent: agentShort(c.runs[i].agent) })}</div>`}</div>`;
    setHTML($('#vs-side', d), names.map((n) => `<section class="vpair"><h3 class="dfile-name mono">${esc(n)}</h3><div class="vtwo">${cell(maps[0], n, now[0])}${cell(maps[1], n, now[1])}</div></section>`).join('')
      + (two.some((x) => x.truncated) ? `<p class="hint">${t('Suite trop longue pour être affichée.')}</p>` : ''));
  };
  d.onchange = (e) => {
    const n = +e.target.dataset.side, v = +e.target.value;
    if (v === pair[1 - n]) { pair[1 - n] = pair[n]; $(`[data-side="${1 - n}"]`, d).value = pair[1 - n]; }  // la même des deux côtés : on les échange
    pair[n] = v; draw();
  };
  d.onclick = (e) => { if (e.target === d || e.target.closest('[data-x]')) d.close(); };
  d.addEventListener('close', () => d.remove());
  document.body.append(d);
  d.showModal();
  draw();
}

export async function versusDialog(slug, prompt = '', sent = () => {}) {
  await loadAgents();
  const list = availableAgents();
  if (list.length < 2) { toast(t('Il faut au moins deux IA installées pour comparer'), true); return; }
  const models = Object.fromEntries(list.map((a) => [a, modelPref(a)])), files = [];
  const modes = Object.fromEntries(await Promise.all(list.map(async (a) => [a, await agentDefaultMode(a)])));
  const f = formDialog(`<h2>${t('Comparer plusieurs IA')}</h2><p class="hint">${t('Chaque IA traite la même demande dans sa propre copie du projet, à partir du dernier commit. Tu gardes ensuite le résultat que tu préfères.')}</p>
    <label class="field"><span>${t('Ta demande')}</span><textarea name="prompt" rows="4" required maxlength="20000">${esc(prompt)}</textarea></label>
    <div class="stack" style="gap:8px"><div class="fchips" id="vs-files" aria-live="polite"></div><label class="btn sm" style="align-self:flex-start">${ic('upload', 16, 2)}${t('Joindre des fichiers')}<input type="file" multiple hidden id="vs-add"></label></div>
    <div class="vpick">${list.map((a, i) => `<div class="hblock"><label class="check"><span class="row nowrap" style="gap:10px">${agentLogo(a, 20)}<b>${esc(AGENT_LABELS[a])}</b></span><input type="checkbox" role="switch" class="switch" name="on" value="${a}" ${i < 3 ? 'checked' : ''}></label>
      ${agentModels(a).length ? `<button type="button" class="cchip quiet" data-m="${a}" aria-haspopup="menu"></button>` : '<span class="vnone"></span>'}
      <label class="vmode"><span class="sr">${t('Permissions de {agent}', { agent: agentShort(a) })}</span><select class="sm" data-mode="${a}">${agentModes(a).map((m) => `<option value="${esc(m.id)}" title="${esc(m.hint)}" ${m.id === modes[a] ? 'selected' : ''}>${esc(m.label)}</option>`).join('')}</select></label></div>`).join('')}</div>`, async () => {
    const runs = $$('[name=on]:checked', f).map((x) => ({ agent: x.value, model: models[x.value] || '', mode: $(`[data-mode="${x.value}"]`, f).value }));
    if (runs.length < 2) throw new Error(t('Choisis au moins deux IA'));
    if (files.some((x) => !x.done)) throw new Error(t('Un fichier est encore en cours d’envoi'));
    const r = await withTrust((trust) => api('POST', `/api/projects/${enc(slug)}/versus`, { prompt: f.prompt.value, runs, trust, files: files.map((x) => x.id) }));
    sent();
    location.hash = `#/comparer/${r.id}`;
  }, t('Comparer'));
  const draw = () => { for (const b of $$('[data-m]', f)) b.innerHTML = `${localMark(models[b.dataset.m])}<span class="ellipsis">${esc(models[b.dataset.m] ? modelLabel(b.dataset.m, models[b.dataset.m]) : t('Modèle'))}</span>${ic('chevronDown', 16, 2)}`; };
  const drawFiles = () => setHTML($('#vs-files', f), files.map((x, i) => `<span class="fchip">${x.done ? ic('file', 18, 2) : '<span class="spin sm"></span>'}<span class="ellipsis" title="${esc(x.name)}">${esc(x.name)}</span><button type="button" data-rm="${i}" aria-label="${t('Retirer {name}', { name: esc(x.name) })}">${ic('x', 16, 2)}</button></span>`).join(''));
  $('#vs-add', f).onchange = async (e) => {
    const picked = [...e.target.files].slice(0, 10 - files.length);
    e.target.value = '';
    for (const file of picked) {
      const x = { name: file.name, id: '', done: false };
      files.push(x); drawFiles();
      try { x.id = (await sendFile(slug, file)).id; x.done = true; } catch (err) { files.splice(files.indexOf(x), 1); fail(err); }
      drawFiles();
    }
  };
  f.addEventListener('click', (e) => {
    const rm = e.target.closest('[data-rm]');
    if (rm) { const [x] = files.splice(+rm.dataset.rm, 1); if (x.id) api('DELETE', `/api/attachments/${x.id}`).catch(() => {}); drawFiles(); return; }
    const b = e.target.closest('[data-m]');
    if (b) pickModel(b, b.dataset.m, models[b.dataset.m], (m) => { models[b.dataset.m] = m; draw(); });
  });
  draw();
}

const CHIP = () => ({ running: ['accent', t('En cours')], ok: ['ok', t('Terminée')], error: ['err', t('Échec')], gone: ['', t('Effacée')] });
export async function viewVersus(main, id) {
  const gen = routeGen;
  await loadAgents();
  let c = await api('GET', `/api/versus/${enc(id)}`);
  if (isStale(gen)) return;
  const url = `/api/versus/${enc(id)}`, md = new Map(), fix = c.kind === 'fix';
  main.innerHTML = `${pageHeader(fix ? t('Correction') : t('Comparaison'), `<a href="#/projets/${enc(c.slug)}">${esc(c.name)}</a> · ${ago(c.created)}`, `<button type="button" class="btn" data-act="side" id="v-side" hidden>${ic('columns', 18, 2)}${t('Côte à côte')}</button><button type="button" class="btn" data-act="drop" id="v-drop">${fix ? t('Abandonner') : t('Tout abandonner')}</button>`)}
    <div class="bub vprompt"><div class="bub-t">${esc(c.prompt)}</div>${c.files?.length ? `<div class="fchips">${c.files.map((n) => `<span class="fchip">${ic('file', 18, 2)}<span class="ellipsis">${esc(n)}</span></span>`).join('')}</div>` : ''}</div><div id="v-note"></div><div class="vgrid" id="v-runs"></div>`;
  const draw = async () => {
    for (const r of c.runs) if (r.text && !md.has(r.text)) md.set(r.text, await renderMarkdown(r.text).catch(() => `<p>${esc(r.text)}</p>`));
    if (isStale(gen)) return;
    $('#v-drop').textContent = c.closed ? t('Effacer de la liste') : fix ? t('Abandonner') : t('Tout abandonner');
    $('#v-side').hidden = c.runs.filter((r) => r.copy && r.files.length).length < 2;
    setHTML($('#v-note'), c.closed ? `<div class="notice">${c.kept ? t('La version de {agent} a été ajoutée au projet. Les copies sont supprimées.', { agent: agentShort(c.kept) }) : fix ? t('Correction abandonnée : le projet n’a pas changé.') : t('Comparaison abandonnée : le projet n’a pas changé.')}</div>` : '');
    setHTML($('#v-runs'), c.runs.map((r, i) => {
      const [cls, label] = CHIP()[r.status], add = r.files.reduce((n, f) => n + f.added, 0), del = r.files.reduce((n, f) => n + f.deleted, 0), busy = r.status === 'running';
      return `<section class="card vrun" aria-label="${esc(AGENT_LABELS[r.agent])}"><div class="card-head"><h2 class="row nowrap" style="gap:10px">${agentLogo(r.agent, 24)}${esc(agentShort(r.agent))}</h2><span class="chip ${cls}">${busy ? '<span class="spin"></span>' : ''}${label}</span></div>
        <p class="muted small" style="margin:0">${[r.model && esc(modelLabel(r.agent, r.model)), esc(agentModes(r.agent).find((m) => m.id === r.mode)?.label || ''), c.closed ? '' : r.files.length ? `${tp(r.files.length, '{n} fichier', '{n} fichiers')} <span class="c-ok">+${add}</span> <span class="c-err">−${del}</span>` : busy ? '' : t('Aucun fichier modifié')].filter(Boolean).join(' · ')}</p>
        <div class="vtext md">${r.text ? md.get(r.text) : `<p class="muted small">${esc(busy ? r.last || t('Au travail…') : r.last)}</p>`}</div>
        <div class="row vacts">${r.status === 'gone' ? '' : `<button type="button" class="btn sm ghost" data-act="work" data-i="${i}">${t('Voir le travail')}</button>`}${r.files.length ? `<button type="button" class="btn sm" data-act="diff" data-i="${i}">${t('Différences')}</button>` : ''}
          ${!c.closed && r.copy && r.files.length ? `<button type="button" class="btn sm primary" data-act="keep" data-i="${i}" ${busy ? 'disabled' : ''}>${fix ? t('Garder la correction') : t('Garder cette version')}</button>` : ''}</div></section>`;
    }).join(''));
  };
  const reload = async () => { try { c = await api('GET', url); } catch (e) { return; } await draw(); };
  bind(main, {
    side: () => sideDialog(c, url),
    work: (el) => openTask(c.runs[+el.dataset.i].task),
    diff: async (el) => {
      const r = c.runs[+el.dataset.i];
      let x;
      try { x = await api('GET', `${url}/diff?branch=${enc(r.branch)}`); } catch (e) { fail(e); return; }
      const d = document.createElement('dialog');
      d.className = 'wide';
      d.innerHTML = `<div class="tdlg"><header class="tdlg-h">${agentLogo(r.agent, 24)}<div class="two"><h2>${t('Différences')}</h2><span class="sub">${esc(agentShort(r.agent))}</span></div><button type="button" class="btn icon" data-x aria-label="${t('Fermer')}">${ic('x', 20, 2)}</button></header><div class="vdiff">${renderDiff(x.diff, 'unified')}${x.truncated ? `<p class="hint">${t('Suite trop longue pour être affichée.')}</p>` : ''}</div></div>`;
      d.onclick = (e) => { if (e.target === d || e.target.closest('[data-x]')) d.close(); };
      d.addEventListener('close', () => d.remove());
      document.body.append(d);
      d.showModal();
    },
    keep: async (el) => {
      const r = c.runs[+el.dataset.i];
      await reload();  // le projet a pu changer depuis
      const mine = await askKeep(r.agent, c.dirty || 0);
      if (mine === null) return;
      el.disabled = true;
      try { const done = await api('POST', `${url}/keep`, { branch: r.branch, mine }); toast(done.aside ? t('Version de {agent} ajoutée. Certaines de tes modifications touchaient les mêmes endroits : elles sont gardées de côté dans Git (stash).', { agent: agentShort(r.agent) }) : t('Version de {agent} ajoutée au projet', { agent: agentShort(r.agent) })); } catch (e) { fail(e); el.disabled = false; }
      reload();
    },
    drop: async () => {
      if (!c.closed && !await confirmBox(t('Tout abandonner ?'), t('Les IA s’arrêtent et leurs copies sont supprimées. Le projet ne change pas.'), t('Abandonner'))) return;
      try { await api('DELETE', url); location.hash = `#/projets/${enc(c.slug)}`; } catch (e) { fail(e); }
    },
  });
  await draw();
  every(3000, () => { if (c.runs.some((r) => r.status === 'running')) reload(); });
}
