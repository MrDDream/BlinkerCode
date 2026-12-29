// Page Nouveau projet.
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, api, DEPLOY, enc, fail, ic, isStale, overview, routeGen, setHTML, toast } from './core.js';
import { AGENT_IDS, AGENT_LABELS } from './names.js';
import { agentDef, agentModes, agentOn, agentsInfo, claudeOn, isOther, loadAgents, permTitle } from './agents.js';
import { loadProjIndex, setProjIndexAt } from './shell.js';
import { bind } from './router.js';
import { pageHeader } from './common.js';
import { forgeLogo, forgeName, importDialog } from './forges.js';

/* ------------------------------------------------------------- nouveau projet */
// Fonction : les libellés sont traduits à l'affichage, pas au chargement du module
const TEMPLATES = () => [['node', 'Node.js'], ['python', 'Python'], ['android', 'Android (Kotlin)'], ['static', t('Site statique')]];
const slugify = (s) => (s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60) || 'projet';

export async function viewNew(main) {
  const gen = routeGen;
  const [settings] = await Promise.all([api('GET', '/api/settings').catch(() => ({})), loadAgents()]);
  if (isStale(gen)) return;
  const root = overview?.root || settings.projects_root || '';
  // opts.agent : agent démarré après la création ('' : aucun)
  // IA démarrée après la création : celle par défaut parmi les IA installées
  const others = AGENT_IDS.filter(isOther);
  const defAgent = agentsInfo?.default_agent;
  const npAgent = claudeOn() && !(isOther(defAgent) && agentOn(defAgent)) ? 'claude' : agentOn(defAgent) ? defAgent : others.find(agentOn) || '';
  const S = { source: 'vide', template: 'node', opts: { git: true, claudemd: claudeOn(), agentsmd: others.some(agentOn), deploy: false, domain: false, agent: npAgent } };
  const npMode = (a) => (isOther(a) ? settings[`${a}_default_mode`] || agentDef(a)?.default_mode || 'auto' : settings.default_mode || 'acceptEdits');
  const npPermLabel = permTitle;
  const npModes = (a) => agentModes(a).map((m) => `<option value="${esc(m.id)}" ${m.id === npMode(a) ? 'selected' : ''}>${esc(m.label)}</option>`).join('');
  const OPTIONS = [
    ['git', t('Initialiser Git'), t('Avec un premier commit')],
    ['claudemd', t('Créer un CLAUDE.md'), t('Consignes pour Claude, écrites à partir de la description')],
    ['agentsmd', t('Créer un AGENTS.md (Codex, Antigravity)'), t('Consignes pour les autres agents, écrites à partir de la description')],
    ...(DEPLOY.provider ? [
      ['deploy', t('Créer l’application dans {name}', { name: DEPLOY.name }), t('Relie le dépôt à une nouvelle application {name} (dépôt public)', { name: DEPLOY.name })],
      ['domain', t('Exposer via un sous-domaine'), settings.domain_suffix ? t('Domaine attribué dans {name} : {domain}', { name: DEPLOY.name, domain: `<slug>.${settings.domain_suffix}` }) : t('Renseigne le domaine de base dans Paramètres')],
    ] : []),
  ];
  main.innerHTML = `<div class="narrow">
    ${pageHeader(t('Nouveau projet'), t('Choisis un point de départ, donne un nom : le reste est prêt.'), `<a class="btn icon" href="#/projets" aria-label="${t('Annuler')}">${ic('x', 22, 2)}</a>`)}
    <form id="np" class="np" novalidate>
      <div class="choices" role="radiogroup" aria-label="${t('Point de départ')}" id="np-sources"></div>
      <div id="np-git" class="stack" hidden><label class="field"><span>${t('Adresse du dépôt')}</span><input name="repo" type="url" placeholder="${t('https://github.com/utilisateur/depot.git')}"></label>
        <div class="row"><button type="button" class="btn" data-act="import">${ic('download', 18, 2)}${t('Choisir dans mes comptes Git')}</button><span class="hint" id="np-imported"></span></div></div>
      <div class="row" id="np-tpl" hidden style="gap:8px"></div>
      <label class="field"><span>${t('Nom du projet')}</span><input name="name" required placeholder="${t('Mon nouveau projet')}" autocomplete="off"><span class="hint">${t('Dossier : {path}', { path: '<span class="mono" id="np-path"></span>' })}</span></label>
      <label class="field"><span>${t('À quoi sert-il ?')}</span><textarea name="description" rows="3" placeholder="${t('Les technos, le but, ce que les agents doivent savoir')}"></textarea></label>
      <div class="np-opts">
        ${OPTIONS.map(([id, l, h]) => `<label class="check"><span><b>${l}</b><small>${esc(h)}</small></span><input type="checkbox" role="switch" class="switch" data-opt="${id}" ${S.opts[id] ? 'checked' : ''}></label>`).join('')}
        <div class="check np-agent"><span><b>${t('Démarrer un agent')}</b><small>${t('Il s’ouvre dans le projet dès sa création')}</small></span>
          <span class="row"><label id="np-mode" ${npAgent ? '' : 'hidden'}><span class="sr" id="np-mode-l">${npPermLabel(npAgent || 'claude')}</span><select name="mode" class="sm">${npModes(npAgent || 'claude')}</select></label>
          <label><span class="sr">${t('Agent')}</span><select name="agent" id="np-agent" class="sm"><option value="" ${npAgent ? '' : 'selected'}>${t('Aucun')}</option>
            ${AGENT_IDS.filter((a) => (a === 'claude' ? claudeOn() : agentOn(a))).map((a) => `<option value="${a}" ${npAgent === a ? 'selected' : ''}>${AGENT_LABELS[a]}</option>`).join('')}</select></label></span></div>
      </div>
      <ol class="steps" id="np-steps" hidden></ol>
      <div class="row np-end" id="np-result"><button class="btn primary lg" id="np-submit">${t('Créer le projet')}</button><a class="btn ghost" href="#/projets">${t('Annuler')}</a></div>
    </form></div>`;
  const form = $('#np');
  const draw = () => {
    const name = form.name.value.trim();
    $('#np-path').textContent = `${root}/${name ? slugify(name) : '…'}`;
    setHTML($('#np-sources'), [['vide', t('Dossier vide'), t('Tu pars de rien')], ['git', t('Importer un dépôt'), t('GitHub, GitLab, Forgejo ou une adresse Git')], ['modele', t('Partir d’un modèle'), t('Une structure prête à coder')]]
      .map(([id, l, h]) => `<button type="button" class="choice" role="radio" aria-checked="${id === S.source}" data-act="source" data-v="${id}"><b>${l}</b><small>${h}</small></button>`).join(''));
    $('#np-git').hidden = S.source !== 'git';
    $('#np-tpl').hidden = S.source !== 'modele';
    setHTML($('#np-tpl'), TEMPLATES().map(([id, l]) => `<button type="button" class="chip" aria-pressed="${id === S.template}" data-act="tpl" data-v="${id}">${l}</button>`).join(''));
    $('#np-mode').hidden = !S.opts.agent;
    // Dépôt importé : il a déjà son historique et ses propres consignes
    for (const k of ['git', 'claudemd', 'agentsmd']) $(`[data-opt=${k}]`).closest('.check').hidden = S.source === 'git';
    if ($('[data-opt=domain]')) $('[data-opt=domain]').closest('.check').hidden = !S.opts.deploy;
  };
  bind(main, {
    import: async () => {
      const r = await importDialog();
      if (!r) return;
      const { repo, account } = r;
      S.source = 'git';
      form.repo.value = repo.clone_url;
      if (!form.name.value.trim()) form.name.value = repo.name;
      if (!form.description.value.trim() && repo.description) form.description.value = repo.description;
      $('#np-imported').innerHTML = `${forgeLogo(account.kind, 14)} ${t('{repo} sur {forge}', { repo: esc(repo.full_name), forge: esc(forgeName(account.kind)) })}${repo.private ? ` · ${t('privé : cloné avec le jeton du compte lié')}` : ''}`;
      draw();
      toast(t('{name} sélectionné', { name: repo.full_name }));
    },
    source: (el) => { S.source = el.dataset.v; draw(); },
    tpl: (el) => { S.template = el.dataset.v; draw(); },
  });
  main.oninput = draw;
  main.onchange = (e) => {
    if (e.target.dataset.opt) { S.opts[e.target.dataset.opt] = e.target.checked; draw(); }
    if (e.target.id === 'np-agent') {
      S.opts.agent = e.target.value;
      if (S.opts.agent) {
        form.mode.innerHTML = npModes(S.opts.agent);
        $('#np-mode-l').textContent = npPermLabel(S.opts.agent);
      }
      draw();
    }
  };
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (!form.name.value.trim()) { form.name.focus(); toast(t('Donne un nom au projet'), true); return; }
    const btn = $('#np-submit');
    btn.disabled = true;
    btn.innerHTML = `<span class="spin"></span>${t('Création…')}`;
    try {
      const r = await api('POST', '/api/projects', {
        name: form.name.value.trim(), description: form.description.value, source: S.source,
        repo: form.repo.value.trim(), template: S.template, opts: { ...S.opts, claude: S.opts.agent === 'claude' }, mode: form.mode.value,
      });
      $('#np-steps').hidden = false;
      $('#np-steps').innerHTML = r.steps.map((s) => `<li><span class="n ${s.ok ? 'ok' : 'err'}">${s.ok ? ic('check', 12, 3) : ic('x', 12, 3)}</span><span class="stack" style="gap:2px"><span>${esc(s.label)}</span>${s.detail ? `<code>${esc(s.detail)}</code>` : ''}</span></li>`).join('');
      $('#np-result').innerHTML = `<a class="btn primary lg" href="#/projets/${enc(r.slug)}">${t('Ouvrir le projet')}</a>`;
      toast(t('Projet créé'));
      setProjIndexAt(0); loadProjIndex();
      // Tout s'est bien passé : on va directement dans le projet
      if (r.steps.every((x) => x.ok) && form.isConnected) location.hash = `#/projets/${enc(r.slug)}`;
    } catch (err) {
      fail(err);
      btn.disabled = false;
      btn.textContent = t('Créer le projet');
    }
  };
  draw();
  form.name.focus();
}
