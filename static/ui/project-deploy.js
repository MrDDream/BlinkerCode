// Page d’un projet — Déploiement et commandes du projet.
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, ago, api, ask, confirmBox, DEPLOY, DN, domainChip, enc, fail, ic, setHTML, toast } from './core.js';
import { setSettingsTab } from './settings.js';
import { agentModels, availableAgents, deployStatus, isoAgo, loadAgents, modelLabel, pickModel, localMark } from './agents.js';
import { openTask } from './common.js';
import { AGENT_LABELS } from './names.js';
import { menu } from './menus.js';
import { formDialog } from './dialogs.js';
import { editDomains } from './deployments.js';
import { route } from './router.js';
import { deployApp, withTrust } from './launch.js';

/** `page` : ce que les parties de la page partagent (état, projet, fonctions des autres parties). */
export function deployPart(page) {
  const { S, P, info } = page;
  /* --- déploiement (Coolify ou Dokploy) --- */
  async function drawDeploy() {
    const pane = $('#pane');
    if (S.left || S.tab !== 'deploiement' || !pane) return;
    if (!DEPLOY.provider) {
      setSettingsTab('deploy'); try { localStorage.setItem('blinkercode.stab', 'deploy'); } catch (_) { /* rien */ }
      pane.innerHTML = `<div class="card empty stack" style="align-items:center;gap:14px">${t('Aucun outil de déploiement n’est configuré.')}
        <a class="btn primary" href="#/parametres">${t('Choisir Coolify ou Dokploy')}</a></div>`;
      return;
    }
    const uuid = info.app_id;
    if (!uuid) {
      pane.innerHTML = `<div class="card empty stack" style="align-items:center;gap:14px">${t('Ce projet n’est relié à aucune application {tool}.', { tool: DN() })}
        <span class="small muted">${DEPLOY.features.rollback ? t('Relie-le pour voir ici son état, ses logs, ses variables d’environnement et revenir à une version précédente.') : t('Relie-le pour voir ici son état, ses logs, ses variables d’environnement.')}</span>
        <button class="btn primary" data-act="tab" data-tab="reglages">${t('Relier à {tool}', { tool: DN() })}</button></div>`;
      return;
    }
    const cf = info.app;
    const d = deployStatus(cf);
    pane.innerHTML = `<div class="ov">
      <div class="stack" style="gap:16px;min-width:0">
        <section class="card" style="overflow:hidden"><div class="card-head sm"><h2>${t('Logs de l’application')}</h2>
          <div class="row nowrap" style="gap:8px"><label class="row small nowrap" style="gap:6px"><input type="checkbox" class="chk" data-act="cf-follow" ${S.cf.follow ? 'checked' : ''}>${t('Suivre')}</label>
          <button class="btn sm" data-act="cf-logs">${ic('refresh', 14)}${t('Actualiser')}</button></div></div>
          <pre class="journal big" id="cf-logs">${esc(S.cf.logs ?? t('Chargement…'))}</pre></section>
        <section class="card" style="overflow:hidden"><div class="card-head sm"><h2>${t('Variables d’environnement')}</h2><button class="btn sm" data-act="env-add">${ic('plus', 14)}${t('Ajouter')}</button></div>
          <div id="cf-envs"><div class="skeleton"><span class="spin"></span></div></div>
          <p class="small muted card-pad" style="margin:0;padding-top:0">${t('Les changements s’appliquent au prochain déploiement.')}</p></section>
      </div>
      <div class="stack" style="gap:16px">
        <section class="card card-pad stack" style="gap:10px">
          <div class="row" style="gap:8px"><span class="dot ${d.dot}"></span><b class="${d.cls}">${esc(cf ? d.short : t('État inconnu'))}</b><span class="muted small">· ${esc(cf?.name || uuid)}</span></div>
          <div class="app-domains">${cf?.fqdn ? cf.fqdn.split(',').map(domainChip).join('') : `<span class="small muted">${t('Aucun domaine')}</span>`}
            <button type="button" class="chip sm" data-act="cf-domains">${ic('edit', 14, 2)}${cf?.fqdn ? t('Modifier') : t('Ajouter un domaine')}</button></div>
          <div class="row"><button class="btn sm primary" data-act="deploy">${ic('upload', 14)}${t('Déployer')}</button><button class="btn sm" data-act="deploy-force">${t('Reconstruire sans cache')}</button></div>
        </section>
        <section class="card" style="overflow:hidden"><div class="card-head sm"><h2>${t('Déploiements')}</h2></div><div id="cf-deps"><div class="skeleton"><span class="spin"></span></div></div></section>
        <section class="card card-pad stack" style="gap:12px" id="cf-fail" aria-label="${t('Si un déploiement échoue')}"></section>
        ${DEPLOY.features.rollback ? `<section class="card" style="overflow:hidden"><div class="card-head sm"><h2>${t('Revenir en arrière')}</h2></div><div id="cf-images"><div class="skeleton"><span class="spin"></span></div></div></section>` : ''}
        ${DEPLOY.url ? `<a class="btn sm ghost" style="align-self:flex-start" href="${esc(DEPLOY.url)}" target="_blank" rel="noopener">${ic('external', 16, 2)}${t('Ouvrir {tool}', { tool: DN() })}</a>` : ''}
      </div></div>`;
    loadLogs(); loadEnvs(); loadFail();
    const here = () => !S.left && S.tab === 'deploiement';
    api('GET', `/api/deploy/apps/${enc(uuid)}/deployments`).then((list) => {
      if (!here()) return;
      setHTML($('#cf-deps'), list.length ? list.map((x) => {
        const ok = /finished|success/i.test(x.status), bad = /fail|error|cancel/i.test(x.status);
        return `<div class="list-row"><span class="dot ${ok ? 'ok' : bad ? 'err' : 'warn'}" title="${esc(x.status_label || x.status)}"></span><span class="two" style="flex:1;min-width:0"><span class="ellipsis" style="font-size:14px">${esc(x.label || x.message || x.status)}</span><span class="sub">${esc(x.status_label || x.status)}${x.commit ? ` · <span class="mono">${esc(x.commit)}</span>` : ''}</span></span><span class="small muted nowrap">${isoAgo(x.created)}</span></div>`;
      }).join('') : `<div class="empty small">${t('Aucun déploiement.')}</div>`);
    }).catch((e) => { if (here()) setHTML($('#cf-deps'), `<div class="empty small">${esc(e.message)}</div>`); });
    if (DEPLOY.features.rollback) api('GET', `/api/deploy/apps/${enc(uuid)}/rollback`).then((r) => {
      if (!here()) return;
      const imgs = (Array.isArray(r) ? r : (r.images || r.data || [])).map((x) => (typeof x === 'string' ? { tag: x } : x));
      const current = r.current_tag || r.current || '';
      S.cf.images = imgs;
      setHTML($('#cf-images'), imgs.length ? imgs.slice(0, 10).map((x) => {
        const tag = x.tag || x.commit || x.image_tag || '';
        const isCur = x.is_current || x.current || (current && tag === current);
        const when = x.created_at || x.created || '';
        return `<div class="list-row"><span class="mono small grow ellipsis">${esc(tag.slice(0, 12))}</span><span class="small muted nowrap">${when ? ago(Date.parse(when) / 1000) : ''}</span>
          ${isCur ? `<span class="pill sm ok">${t('Actuelle')}</span>` : `<button class="btn sm" data-act="rollback" data-tag="${esc(tag)}">${t('Revenir')}</button>`}</div>`;
      }).join('') : `<div class="empty small">${t('Aucune image précédente sur le serveur.')}</div>`);
    }).catch((e) => { if (here()) setHTML($('#cf-images'), `<div class="empty small">${esc(e.message)}</div>`); });
  }
  async function loadLogs() {
    const uuid = info.app_id;
    if (!uuid) return;
    try { S.cf.logs = (await api('GET', `/api/deploy/apps/${enc(uuid)}/logs?lines=300`)).logs || t('(aucun log)'); } catch (e) { S.cf.logs = e.message; }
    const box = $('#cf-logs');
    if (!box || S.tab !== 'deploiement') return;
    const atEnd = box.scrollHeight - box.scrollTop - box.clientHeight < 30 || box.textContent === t('Chargement…');
    box.textContent = S.cf.logs;
    if (atEnd) box.scrollTop = box.scrollHeight;
  }
  /** L'IA qui analyse un déploiement en échec (blinkercode/triggers.py). */
  async function loadFail() {
    const box = $('#cf-fail');
    await loadAgents();
    const list = availableAgents();
    let s;
    try { s = await api('GET', `${P}/on-fail`); } catch (e) { box?.remove(); return; }
    if (!box?.isConnected) return;
    if (!list.length) { box.remove(); return; }
    const draw = () => {
      const a = list.includes(s.agent) ? s.agent : list[0];
      setHTML(box, `<label class="check"><span><b>${t('Si un déploiement échoue')}</b><small>${t('Une IA lit la fin du journal et le projet, puis propose une correction. Elle ne modifie rien. Le journal lui est envoyé, secrets reconnus masqués, et chaque analyse utilise un peu de quota (5 par jour au plus).')}</small></span><input type="checkbox" role="switch" class="switch" data-of="on" ${s.on ? 'checked' : ''}></label>
        ${s.on ? `<div class="row" style="gap:8px"><label><span class="sr">${t('Agent')}</span><select class="sm" data-of="agent">${list.map((x) => `<option value="${x}" ${x === a ? 'selected' : ''}>${AGENT_LABELS[x]}</option>`).join('')}</select></label>
          ${agentModels(a).length ? `<button type="button" class="cchip" data-of-model aria-haspopup="menu">${localMark(s.model)}<span class="ellipsis">${esc(s.model ? modelLabel(a, s.model) : t('Modèle'))}</span>${ic('chevronDown', 16, 2)}</button>` : ''}</div>` : ''}
        ${s.last ? `<div class="row" style="gap:8px">${s.last.status === 'gone' ? '' : `<button type="button" class="btn sm" data-of-last>${s.last.status === 'running' ? '<span class="spin sm"></span>' : ''}${t('Dernière analyse')} · ${ago(s.last.at)}</button>`}
          ${s.last.fix ? `<a class="btn sm primary" href="#/comparer/${esc(s.last.fix)}">${t('Voir la correction')}</a>` : s.last.status === 'ok' ? `<button type="button" class="btn sm primary" data-of-fix>${t('Appliquer la correction')}</button>` : ''}</div>` : ''}`);
      if (s.last?.status === 'running') setTimeout(async () => { if (box.isConnected) { try { s = await api('GET', `${P}/on-fail`); } catch (e) { return; } if (box.isConnected) draw(); } }, 5000);
    };
    const askFix = () => formDialog(`<h2>${t('Appliquer la correction')}</h2><p class="hint">${t('L’IA qui a fait l’analyse corrige le code dans une copie du projet, à partir du dernier commit. Tu relis les changements avant de les garder. Rien n’est envoyé ni déployé.')}</p>
      <label class="field"><span>${t('Précision (facultatif)')}</span><textarea name="note" rows="3" maxlength="4000"></textarea></label>`, async (f) => {
      const c = await withTrust((trust) => api('POST', `${P}/on-fail/fix`, { note: f.note.value, trust }));
      location.hash = `#/comparer/${c.id}`;
    }, t('Corriger'));
    const save = async (d) => { try { s = await withTrust((trust) => api('PUT', `${P}/on-fail`, { ...d, trust })); } catch (e) { if (!e.quiet) fail(e); } if (box.isConnected) draw(); };
    box.onchange = (e) => { const k = e.target.dataset.of; if (k) save(k === 'on' ? { on: e.target.checked } : { agent: e.target.value, model: '' }); };
    box.onclick = (e) => {
      const m = e.target.closest('[data-of-model]');
      if (m) pickModel(m, s.agent, s.model, (v) => save({ model: v }));
      else if (e.target.closest('[data-of-last]')) openTask(s.last.task);
      else if (e.target.closest('[data-of-fix]')) askFix();
    };
    draw();
  }
  const envValue = async (id) => (await api('GET', `/api/deploy/apps/${enc(info.app_id)}/envs/${enc(id)}`)).value;
  async function loadEnvs() {
    const uuid = info.app_id;
    S.cf.reveal.clear();
    try { S.cf.envs = await api('GET', `/api/deploy/apps/${enc(uuid)}/envs`); } catch (e) { setHTML($('#cf-envs'), `<div class="empty small">${esc(e.message)}</div>`); return; }
    drawEnvs();
  }
  function drawEnvs() {
    const box = $('#cf-envs');
    if (!box || !S.cf.envs) return;
    setHTML(box, S.cf.envs.length ? `<div class="scrollx"><table class="table envs"><tbody>${S.cf.envs.map((e) => `<tr>
      <td class="mono small"><b>${esc(e.key)}</b>${e.build ? ' <span class="pill sm">build</span>' : ''}</td>
      <td class="mono small val">${S.cf.reveal.has(e.uuid) ? esc(S.cf.reveal.get(e.uuid)) : (e.filled ? '••••••••' : `<span class="muted">${t('(vide)')}</span>`)}</td>
      <td class="nowrap" style="text-align:right"><button class="btn icon sm ghost" data-act="env-reveal" data-id="${esc(e.uuid)}" aria-label="${S.cf.reveal.has(e.uuid) ? t('Masquer {key}', { key: esc(e.key) }) : t('Afficher {key}', { key: esc(e.key) })}">${ic('eye', 15)}</button>
        <button class="btn icon sm ghost" data-act="env-edit" data-id="${esc(e.uuid)}" aria-label="${t('Modifier {key}', { key: esc(e.key) })}">${ic('edit', 15)}</button>
        <button class="btn icon sm ghost" data-act="env-del" data-id="${esc(e.uuid)}" aria-label="${t('Supprimer {key}', { key: esc(e.key) })}">${ic('trash', 15)}</button></td></tr>`).join('')}</tbody></table></div>`
      : `<div class="empty small">${t('Aucune variable.')}</div>`);
  }

  /* --- commandes favorites --- */
  async function loadCommands() {
    try { S.commands = await api('GET', `${P}/commands`); } catch (e) { fail(e); S.commands = { saved: [], suggested: [] }; }
    return S.commands;
  }
  async function cmdsMenu(el) {
    const c = S.commands || await loadCommands();
    menu(el, [
      ...c.saved.map((x) => ({ label: x.label, icon: 'play', run: () => runCommand(x.cmd) })),
      ...c.suggested.slice(0, c.saved.length ? 4 : 8).map((x) => ({ label: t('{label} (suggestion)', { label: x.label }), icon: 'play', run: () => runCommand(x.cmd) })),
      { label: t('Taper une commande…'), icon: 'term', run: async () => { const cmd = await ask({ title: t('Lancer une commande'), label: t('Dans le shell du projet'), placeholder: 'npm test', okLabel: t('Lancer') }); if (cmd) runCommand(cmd); } },
      { label: t('Gérer les commandes favorites'), icon: 'sliders', run: () => page.setTab('reglages') },
    ]);
  }
  async function runCommand(cmd) {
    try {
      await api('POST', `${P}/run`, { cmd });
      if (!S.drawer || S.termTarget !== 'project') page.openDrawer('project');
      toast(t('Lancé dans le shell du projet : {cmd}', { cmd }));
    } catch (e) { fail(e); }
  }

  Object.assign(page, { cmdsMenu, drawDeploy, loadCommands, loadLogs });
  return {
    'cf-logs': () => loadLogs(),
    'cf-domains': async () => {
      const st = await api('GET', '/api/settings').catch(() => ({}));
      if (await editDomains({ uuid: info.app_id, name: info.app?.name || info.name, fqdn: info.app?.fqdn || '' }, st.domain_suffix)) setTimeout(route, 1200);
    },
    'cf-follow': (el) => { S.cf.follow = el.checked; if (el.checked) loadLogs(); },
    'deploy-force': async () => { try { await api('POST', '/api/deploy/deploy', { uuid: info.app_id, force: true }); toast(t('Reconstruction lancée')); } catch (e) { fail(e); } },
    rollback: async (el) => {
      if (!await confirmBox(t('Revenir à cette version ?'), t('{tool} redémarre l’application avec l’image {tag}.', { tool: DEPLOY.name, tag: el.dataset.tag.slice(0, 12) }), t('Revenir'))) return;
      try { await api('POST', `/api/deploy/apps/${enc(info.app_id)}/rollback`, { commit: el.dataset.tag }); toast(t('Retour en arrière lancé')); } catch (e) { fail(e); }
    },
    'env-reveal': async (el) => {
      const id = el.dataset.id;
      try { if (!S.cf.reveal.delete(id)) S.cf.reveal.set(id, await envValue(id)); drawEnvs(); } catch (e) { fail(e); }
    },
    'env-add': async () => {
      const key = await ask({ title: t('Nouvelle variable'), label: t('Nom'), placeholder: 'DATABASE_URL', okLabel: t('Suivant') });
      if (!key) return;
      const value = await ask({ title: key, label: t('Valeur'), okLabel: t('Ajouter'), empty: true });
      if (value === null) return;
      try { await api('POST', `/api/deploy/apps/${enc(info.app_id)}/envs`, { key, value, create: true }); toast(t('{key} ajoutée', { key })); loadEnvs(); } catch (e) { fail(e); }
    },
    'env-edit': async (el) => {
      const e = S.cf.envs.find((x) => x.uuid === el.dataset.id);
      if (!e) return;
      let old;
      try { old = await envValue(e.uuid); } catch (err) { fail(err); return; }
      const value = await ask({ title: e.key, label: t('Nouvelle valeur'), value: old, okLabel: t('Enregistrer'), empty: true });
      if (value === null) return;
      try { await api('POST', `/api/deploy/apps/${enc(info.app_id)}/envs`, { key: e.key, value }); toast(t('{key} modifiée', { key: e.key })); loadEnvs(); } catch (err) { fail(err); }
    },
    'env-del': async (el) => {
      const e = S.cf.envs.find((x) => x.uuid === el.dataset.id);
      if (!e || !await confirmBox(t('Supprimer {key} ?', { key: e.key }), t('La variable disparaît de {tool} au prochain déploiement.', { tool: DEPLOY.name }), t('Supprimer'))) return;
      try { await api('DELETE', `/api/deploy/apps/${enc(info.app_id)}/envs/${enc(e.uuid)}`); toast(t('{key} supprimée', { key: e.key })); loadEnvs(); } catch (err) { fail(err); }
    },
    deploy: (el) => deployApp(info.app_id, info.name),
    link: async (el) => { try { await api('PATCH', P, { app_id: el.dataset.uuid }); toast(t('Projet relié à {tool}', { tool: DEPLOY.name })); route(); } catch (e) { fail(e); } },
  };
}
