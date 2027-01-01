// Page Paramètres.
import { t, tp } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, api, confirmBox, fail, ic, isStale, routeGen, setHTML, toast } from './core.js';
import { MODES } from './status.js';
import { AGENT_IDS, AGENT_LABELS } from './names.js';
import { agentDef, agentLogo, agentModes, loadAgents, modelLogo, setAgentsInfo } from './agents.js';
import { checkVersion } from './shell.js';
import { refreshOverview } from './direct.js';
import { bind } from './router.js';
import { setDefaultModeCache } from './launch.js';
import { pageHeader } from './common.js';
import { backupPane, bindBackup } from './backup.js';
import { bindDigest } from './digest.js';
import { mountGateway } from './gateway.js';
import { mountSetup } from './setup.js';
import { forgeLogo, forgeName, FORGES, hostOf } from './forges.js';

/* ---------------------------------------------------------------- paramètres */
// Fonctions : les libellés sont traduits à l'affichage, pas au chargement du module
const NSVC = () => [['off', t('Aucune')], ['ntfy', 'ntfy'], ['gotify', 'Gotify'], ['discord', 'Discord']];
export const STABS = () => [['claude', t('Agents'), 'spark'], ['deploy', t('Déploiement'), 'upload'], ['git', 'Git', 'branch'], ['notif', t('Notifications'), 'bell'], ['securite', t('Sécurité'), 'shield'], ['mobile', t('Accès mobile'), 'phone'], ['sauvegarde', t('Sauvegarde'), 'archive']];
const AG_OPEN = new Set();  // volets d'IA ouverts, gardés quand la page se redessine
const localPill = (on) => (on ? `<span class="dot"></span>${t('Réglée')}` : t('Aucune'));
let settingsTab = 'claude';
try { settingsTab = localStorage.getItem('blinkercode.stab') || 'claude'; } catch (_) { /* défaut */ }
if (settingsTab === 'coolify') settingsTab = 'deploy';
if (!STABS().some((x) => x[0] === settingsTab)) settingsTab = 'claude';
export async function viewSettings(main) {
  const gen = routeGen;
  const s = await api('GET', '/api/settings');
  if (isStale(gen)) return;
  if (s.agents?.agents) setAgentsInfo(s.agents);
  const codexInfo = agentDef('codex') || { available: false, bin: s.codex_bin };
  const claudeInfo = agentDef('claude') || { available: true, bin: s.claude_bin };
  const agyInfo = agentDef('antigravity') || { available: false, bin: s.antigravity_bin };
  // Délais d'actualisation de l'utilisation, communs à tous les agents
  const everyOpts = (cur) => [[2, t('Toutes les {n} min', { n: 2 })], [5, t('Toutes les {n} min', { n: 5 })], [10, t('Toutes les {n} min', { n: 10 })], [15, t('Toutes les {n} min', { n: 15 })], [30, t('Toutes les {n} min', { n: 30 })], [60, t('Toutes les heures')], [0, t('Seulement quand l’Accueil est ouvert')]]
    .map(([v, l]) => `<option value="${v}" ${v === cur ? 'selected' : ''}>${l}</option>`).join('');
  const codexModes = agentModes('codex');
  const permLabel = (a) => (a === 'claude' ? MODES.find((m) => m.id === s.default_mode) : agentModes(a).find((m) => m.id === s[`${a}_default_mode`]))?.label || '';
  main.innerHTML = `${pageHeader(t('Paramètres'), t('Chaque changement est enregistré tout de suite.'))}
    <form id="settings" class="stack" style="gap:0">
      <div class="stabs" role="tablist" aria-label="${t('Rubriques des paramètres')}">${STABS().map(([id, l, icon]) => `<button type="button" role="tab" data-act="stab" data-t="${id}" aria-selected="${id === settingsTab}">${ic(icon, 22, 2)}${l}</button>`).join('')}</div>
      <div class="spanes">
      <section class="card form-section" data-pane="claude" ${settingsTab === 'claude' ? '' : 'hidden'}>
        <h2><span class="ic2">${ic('spark', 20, 2)}</span>${t('Général')}</h2>
        <div class="fgrid wide2"><label class="field"><span>${t('Dossier racine des projets')}</span><input name="projects_root" class="mono" value="${esc(s.projects_root)}"><span class="hint">${t('Chaque sous-dossier est un projet. Pour {path} : {cmd}', { path: '<span class="mono">/srv/projets</span>', cmd: '<span class="mono">sudo mkdir -p /srv/projets &amp;&amp; sudo chown $USER: /srv/projets</span>' })}</span></label>
        <label class="field"><span>${t('Agent par défaut')}</span><select name="default_agent">${[['', t('Automatique')], ...AGENT_IDS.map((a) => [a, AGENT_LABELS[a]])].map(([v, l]) => `<option value="${v}" ${v === (s.default_agent || '') ? 'selected' : ''}>${l}</option>`).join('')}</select>
          <span class="hint">${t('Agent proposé pour les tâches de fond et les nouvelles sessions. Automatique : Claude Code s’il est installé, sinon le premier agent installé (Codex, puis Antigravity).')}</span></label>
        <label class="check"><span><b>${t('Vérifier les mises à jour')}</b><small>${t('Interroge GitHub au plus une fois par jour pour savoir si une nouvelle version de BlinkerCode est publiée. Si l’accès mobile est activé, récupère aussi l’application Android de la version installée. Rien d’autre n’est envoyé.')}</small></span><input type="checkbox" role="switch" class="switch" name="update_check" ${s.update_check !== false ? 'checked' : ''}></label>
        <label class="check"><span><b>${t('Délégation entre agents')}</b><small>${t('Claude et Codex peuvent demander qu’un autre agent fasse une sous-tâche. Rien ne démarre sans ton accord. S’applique aux prochaines sessions.')}</small></span><input type="checkbox" role="switch" class="switch" name="agents_delegate" ${s.agents_delegate !== false ? 'checked' : ''}></label>
        </div>
        <h3 class="sec-h">${t('Agents')}</h3>
        <div class="agcards">
        <details class="agcard" data-ag="claude" ${AG_OPEN.has('claude') ? 'open' : ''}><summary>${agentLogo('claude', 26)}<b>Claude Code</b>${claudeInfo.available ? `<span class="pill sm ok"><span class="dot"></span>${t('Installé')}</span>` : `<span class="pill sm warn"><span class="dot"></span>${t('Introuvable')}</span>`}<span data-su-pill="claude"></span>${claudeInfo.sandbox && !claudeInfo.sandbox.ok && claudeInfo.available ? `<span class="pill sm warn">${t('À corriger')}</span>` : ''}<span class="grow"></span><span class="hint hide-sm">${esc(permLabel('claude'))}</span>${ic('chevronDown', 20, 2)}</summary><div class="agcard-in">
        <div data-su="claude"></div>
        <div class="fgrid">
          <label class="field"><span>${t('Exécutable Claude')}</span><input name="claude_bin" class="mono" value="${esc(s.claude_bin)}"></label>
          <label class="field"><span>${t('Permissions par défaut')}</span><select name="default_mode">${MODES.map((m) => `<option value="${m.id}" ${m.id === s.default_mode ? 'selected' : ''}>${m.label}</option>`).join('')}</select></label>
        </div>
        <label class="field"><span>${t('Actualiser l’utilisation de Claude')}</span><select name="usage_every">${[[2, t('Toutes les {n} min', { n: 2 })], [5, t('Toutes les {n} min', { n: 5 })], [10, t('Toutes les {n} min', { n: 10 })], [15, t('Toutes les {n} min', { n: 15 })], [30, t('Toutes les {n} min', { n: 30 })], [60, t('Toutes les heures')], [0, t('Seulement quand l’Accueil est ouvert')]]
    .map(([v, l]) => `<option value="${v}" ${v === s.usage_every ? 'selected' : ''}>${l}</option>`).join('')}</select>
          <span class="hint">${t('Chiffres du bouton « Utilisation de Claude », lus avec la commande {cmd} de Claude Code. Elle ne sollicite pas le modèle : aucun jeton consommé.', { cmd: '<span class="mono">/usage</span>' })}</span></label>
        </div></details>
        <details class="agcard" data-ag="codex" ${AG_OPEN.has('codex') ? 'open' : ''}><summary>${agentLogo('codex', 26)}<b>Codex</b>${codexInfo.available ? `<span class="pill sm ok"><span class="dot"></span>${t('Installé')}</span>` : `<span class="pill sm warn"><span class="dot"></span>${t('Introuvable')}</span>`}<span data-su-pill="codex"></span>${codexInfo.sandbox && !codexInfo.sandbox.ok && codexInfo.available ? `<span class="pill sm warn">${t('À corriger')}</span>` : ''}<span class="grow"></span><span class="hint hide-sm">${esc(permLabel('codex'))}</span>${ic('chevronDown', 20, 2)}</summary><div class="agcard-in">
        ${codexInfo.available && codexInfo.sandbox && !codexInfo.sandbox.ok ? `<div class="notice warn stack" style="gap:8px" id="codex-sbx">
          <span>${t('Le bac à sable de Codex ne démarre pas sur ce serveur : en Lecture seule et en Automatique, toutes ses commandes sont refusées. Seul l’Accès complet fonctionne, sans protection.')}</span>
          <div data-su="codex-sandbox"></div>
          ${codexInfo.sandbox.detail ? `<span class="small muted mono">${esc(codexInfo.sandbox.detail)}</span>` : ''}
          <button type="button" class="btn sm" data-act="codex-sbx" style="align-self:flex-start">${ic('refresh', 16, 2)}${t('Vérifier à nouveau')}</button></div>`
          : codexInfo.available && codexInfo.sandbox?.ok ? `<p class="hint" style="margin:0">${ic('check', 14, 2)} ${t('Bac à sable de Codex opérationnel.')}</p>` : ''}
        <div data-su="codex"></div>
        <div class="fgrid">
          <label class="field"><span>${t('Exécutable Codex')}</span><input name="codex_bin" class="mono" value="${esc(s.codex_bin || '')}" placeholder="codex"></label>
          <label class="field"><span>${t('Permissions par défaut de Codex')}</span><select name="codex_default_mode">${codexModes.map((m) => `<option value="${esc(m.id)}" ${m.id === s.codex_default_mode ? 'selected' : ''}>${esc(m.label)}</option>`).join('')}</select></label>
        </div>
        <label class="field"><span>${t('Actualiser l’utilisation de Codex')}</span><select name="codex_usage_every">${everyOpts(s.codex_usage_every ?? 5)}</select>
          <span class="hint">${t('Chiffres du bouton « Utilisation de Codex », lus auprès du compte par le serveur d’application de Codex ({cmd}). Aucun message au modèle : aucun jeton consommé.', { cmd: '<span class="mono">account/rateLimits/read</span>' })}</span></label>
        </div></details>
        <details class="agcard" data-ag="antigravity" ${AG_OPEN.has('antigravity') ? 'open' : ''}><summary>${agentLogo('antigravity', 26)}<b>Antigravity</b>${agyInfo.available ? `<span class="pill sm ok"><span class="dot"></span>${t('Installé')}</span>` : `<span class="pill sm warn"><span class="dot"></span>${t('Introuvable')}</span>`}<span data-su-pill="antigravity"></span>${agyInfo.sandbox && !agyInfo.sandbox.ok && agyInfo.available ? `<span class="pill sm warn">${t('À corriger')}</span>` : ''}<span class="grow"></span><span class="hint hide-sm">${esc(permLabel('antigravity'))}</span>${ic('chevronDown', 20, 2)}</summary><div class="agcard-in">
        ${agyInfo.available && agyInfo.sandbox && !agyInfo.sandbox.ok ? `<div class="notice warn stack" style="gap:8px" id="agy-sbx">
          <span>${t('Le mode Automatique d’Antigravity n’est pas disponible sur ce serveur : le système l’empêche d’isoler ses commandes. Il demande alors ton accord à chaque fois, et en tâche de fond ses commandes sont refusées.')}</span>
          <div data-su="antigravity-sandbox"></div>
          <button type="button" class="btn sm" data-act="agy-sbx" style="align-self:flex-start">${ic('refresh', 16, 2)}${t('Vérifier à nouveau')}</button></div>` : ''}
        <div data-su="antigravity"></div>
        <div class="fgrid">
          <label class="field"><span>${t('Exécutable Antigravity')}</span><input name="antigravity_bin" class="mono" value="${esc(s.antigravity_bin || '')}" placeholder="agy"></label>
          <label class="field"><span>${t('Permissions par défaut d’Antigravity')}</span><select name="antigravity_default_mode">${agentModes('antigravity').map((m) => `<option value="${esc(m.id)}" ${m.id === s.antigravity_default_mode ? 'selected' : ''}>${esc(m.label)}</option>`).join('')}</select></label>
        </div>
        <label class="field"><span>${t('Actualiser l’utilisation d’Antigravity')}</span><select name="antigravity_usage_every">${everyOpts(s.antigravity_usage_every ?? 5)}</select>
          <span class="hint">${t('Chiffres du bouton « Utilisation d’Antigravity », lus auprès du compte avec {cmd}. Aucun message au modèle : aucun jeton consommé.', { cmd: '<span class="mono">agy usage</span>' })}</span></label>
        ${agyInfo.available ? `<div class="row" style="gap:16px"><span class="hint grow" style="flex:1 1 260px">${t('Antigravity garde ses outils dans ses propres réglages : pour qu’il puisse déléguer aussi, ajoute-lui l’outil de BlinkerCode.')}</span><button type="button" class="btn sm" data-act="agy-mcp" data-on="${s.agy_delegate ? '' : '1'}">${s.agy_delegate ? t('Retirer d’Antigravity') : t('Ajouter à Antigravity')}</button></div>` : ''}
        </div></details>
        <details class="agcard" data-ag="local" ${AG_OPEN.has('local') ? 'open' : ''}><summary>${ic('server', 26, 1.8)}<b>${t('IA locale')}</b><span class="pill sm ${s.local_ai_url ? 'ok' : ''}" id="lai-pill">${localPill(s.local_ai_url)}</span><span class="grow"></span><span class="hint hide-sm">Ollama, LM Studio, vLLM…</span>${ic('chevronDown', 20, 2)}</summary><div class="agcard-in">
        <p class="hint" style="margin:0">${t('Tes propres modèles (Qwen, Devstral, gpt-oss…), servis par une machine à toi. Ils s’ajoutent à la liste des modèles de Codex, qui les fait travailler sans compte OpenAI : tes messages restent chez toi.')}</p>
        ${codexInfo.available ? '' : `<div class="notice warn">${t('Installe d’abord Codex : c’est lui qui fait travailler les modèles locaux.')}</div>`}
        <div class="fgrid">
          <label class="field"><span>${t('Adresse du serveur de modèles')}</span><input name="local_ai_url" class="mono" value="${esc(s.local_ai_url || '')}" placeholder="http://localhost:11434" autocapitalize="off" spellcheck="false"><span class="hint">${t('Vue depuis ce serveur. Ollama : port 11434. LM Studio : port 1234.')}</span></label>
          <label class="field"><span>${t('Clé (facultative)')}</span><input name="local_ai_key" type="password" autocomplete="off" placeholder="${s.local_ai_key_set ? t('•••••••• (déjà enregistrée — laisse vide pour la garder)') : t('Aucune pour Ollama et LM Studio')}"></label>
        </div>
        <div class="row"><button type="button" class="btn" data-act="lai-test">${t('Tester et lister les modèles')}</button><span id="lai-out" class="small muted"></span></div>
        <div class="srow-p" id="lai-list"></div>
        <p class="hint" style="margin:0">${t('Prends un modèle qui sait se servir d’outils, avec au moins 64 000 jetons de contexte : en dessous, il perd le fil. Avec Ollama, règle {cmd}.', { cmd: '<span class="mono">OLLAMA_CONTEXT_LENGTH=64000</span>' })}</p>
        </div></details>
        </div>
        <div data-su="admin"></div>
        <div class="row" style="gap:12px"><span class="hint grow" style="flex:1 1 260px">${t('Installer et connecter les IA, l’outil de déploiement et l’accès mobile, pas à pas.')}</span><a class="btn sm" href="#/bienvenue">${ic('play', 16, 2)}${t('Relancer l’assistant')}</a></div>
      </section>
      <section class="card form-section" data-pane="deploy" ${settingsTab === 'deploy' ? '' : 'hidden'}>
        <h2><span class="ic2">${ic('upload', 20, 2)}</span>${t('Déploiement')}</h2>
        <p class="muted small" style="margin:0">${t('L’outil qui construit et héberge tes applications. Sans outil, le menu Déploiements et les onglets de déploiement disparaissent.')}</p>
        <div data-su="deploy"></div>
        <input type="hidden" name="deploy_provider" value="${esc(s.deploy_provider || '')}">
        <div class="seg" role="group" aria-label="${t('Outil de déploiement')}" style="align-self:flex-start">${[['', t('Aucun'), 'x'], ['coolify', 'Coolify', 'upload'], ['dokploy', 'Dokploy', 'upload']].map(([id, l, icon]) => `<button type="button" class="ico" data-act="dprov" data-p="${id}" aria-pressed="${id === (s.deploy_provider || '')}">${ic(icon, 18, 2)}${l}</button>`).join('')}</div>
        <div class="stack" style="gap:16px" data-prov="coolify" ${s.deploy_provider === 'coolify' ? '' : 'hidden'}>
        <div class="fgrid">
          <label class="field"><span>${t('URL de l’API (depuis le serveur)')}</span><input name="coolify_url" class="mono" value="${esc(s.coolify_url)}" placeholder="http://localhost:8000"></label>
          <label class="field"><span>${t('URL publique (lien « Ouvrir Coolify »)')}</span><input name="coolify_public_url" class="mono" value="${esc(s.coolify_public_url)}" placeholder="${t('https://coolify.exemple.fr')}"></label>
        </div>
        <label class="field"><span>${t('Jeton d’API')}</span><input name="coolify_token" type="password" autocomplete="off" placeholder="${s.coolify_token_set ? t('•••••••• (déjà enregistré — laisse vide pour le garder)') : 'Coolify › Keys & Tokens › API tokens'}"></label>
        <div class="row"><button type="button" class="btn" data-act="test">${t('Tester et charger les projets Coolify')}</button><span id="cf-test" class="small muted"></span></div>
        <div class="fgrid">
          <label class="field"><span>${t('Projet Coolify pour les nouvelles applis')}</span><select name="coolify_project_uuid" id="cf-proj"><option value="${esc(s.coolify_project_uuid)}">${s.coolify_project_uuid ? esc(s.coolify_project_uuid) : t('Le premier trouvé')}</option></select></label>
          <label class="field"><span>${t('Serveur Coolify')}</span><select name="coolify_server_uuid" id="cf-srv"><option value="${esc(s.coolify_server_uuid)}">${s.coolify_server_uuid ? esc(s.coolify_server_uuid) : t('Le premier trouvé')}</option></select></label>
          <label class="field"><span>${t('Environnement')}</span><input name="coolify_environment" value="${esc(s.coolify_environment)}"></label>
        </div>
        </div>
        <div class="stack" style="gap:16px" data-prov="dokploy" ${s.deploy_provider === 'dokploy' ? '' : 'hidden'}>
          <div class="fgrid">
            <label class="field"><span>${t('URL de Dokploy (depuis le serveur)')}</span><input name="dokploy_url" class="mono" value="${esc(s.dokploy_url)}" placeholder="http://host.docker.internal:3000"></label>
            <label class="field"><span>${t('URL publique (lien « Ouvrir Dokploy »)')}</span><input name="dokploy_public_url" class="mono" value="${esc(s.dokploy_public_url)}" placeholder="${t('https://dokploy.exemple.fr')}"></label>
          </div>
          <label class="field"><span>${t('Clé d’API')}</span><input name="dokploy_token" type="password" autocomplete="off" placeholder="${s.dokploy_token_set ? t('•••••••• (déjà enregistrée — laisse vide pour la garder)') : 'Dokploy › Settings › Profile › API/CLI › Generate'}"></label>
          <div class="row"><button type="button" class="btn" data-act="dk-test">${t('Tester et charger les projets Dokploy')}</button><span id="dk-test" class="small muted"></span></div>
          <div class="fgrid">
            <label class="field"><span>${t('Projet et environnement des nouvelles applis')}</span><select name="dokploy_environment_id" id="dk-env"><option value="${esc(s.dokploy_environment_id)}">${s.dokploy_environment_id ? esc(s.dokploy_environment_id) : t('Le premier trouvé')}</option></select></label>
            <label class="field"><span>${t('Serveur')}</span><select name="dokploy_server_id" id="dk-srv"><option value="${esc(s.dokploy_server_id)}">${s.dokploy_server_id ? esc(s.dokploy_server_id) : t('Celui de Dokploy')}</option></select></label>
          </div>
          <p class="hint" style="margin:0">${t('Avec Dokploy, les retours à une version précédente se font depuis Dokploy.')}</p>
        </div>
        <label class="field" data-prov-any ${s.deploy_provider ? '' : 'hidden'}><span>${t('Domaine de base des sous-domaines')}</span><input name="domain_suffix" class="mono" value="${esc(s.domain_suffix)}" placeholder="${t('exemple.fr')}"><span class="hint">${t('Pour l’option « Exposer via un sous-domaine » des nouveaux projets : {example}', { example: `&lt;${t('projet')}&gt;.${t('exemple.fr')}` })}</span></label>
      </section>
      <section class="card form-section" data-pane="git" ${settingsTab === 'git' ? '' : 'hidden'}>
        <h2><span class="ic2">${ic('branch', 20, 2)}</span>${t('Comptes Git')}</h2>
        <p class="muted small" style="margin:0">${t('Lie GitHub, GitLab, Gitea, Forgejo ou Codeberg pour importer tes dépôts dans un nouveau projet. Le jeton sert aussi à cloner, récupérer et pousser en HTTPS vers cette forge ; il reste sur le serveur et n’est jamais écrit dans les dépôts.')}</p>
        <div id="forge-list" class="forge-list"></div>
        <h3 style="margin-top:8px">${t('Lier un compte')}</h3>
        <div class="seg" role="group" aria-label="${t('Forge')}" id="fg-kinds" style="align-self:flex-start;flex-wrap:wrap"></div>
        <div class="stack" style="gap:8px"><span class="hint" style="font-weight:500">${t('Accès du jeton')}</span>
          <div class="seg" role="group" aria-label="${t('Accès du jeton')}" id="fg-access" style="align-self:flex-start;flex-wrap:wrap"></div></div>
        <div class="fgrid">
          <label class="field"><span>${t('Adresse de la forge')}</span><input id="fg-url" class="mono" autocomplete="off"></label>
          <label class="field"><span>${t('Jeton d’accès personnel')}</span><input id="fg-token" type="password" autocomplete="off" placeholder="${t('Colle le jeton ici')}"></label>
        </div>
        <p class="hint" id="fg-help" style="margin:0"></p>
        <div class="row" style="gap:12px"><button type="button" class="btn tonal" data-act="forge-add">${ic('plus', 18, 2)}${t('Lier le compte')}</button><span class="small" id="fg-res"></span></div>
      </section>
      <section class="card form-section" data-pane="notif" ${settingsTab === 'notif' ? '' : 'hidden'}>
        <h2><span class="ic2">${ic('bell', 20, 2)}</span>${t('Notifications')}</h2>
        <p class="muted small" style="margin:0">${t('Quand une IA (Claude Code, Codex, Antigravity) pose une question, attend ta validation, s’arrête, ou qu’une tâche se termine.')}</p>
        <input type="hidden" name="notify_service" value="${esc(s.notify_service || 'off')}">
        <div class="stack" style="gap:8px"><span class="hint" style="font-weight:500">${t('Service')}</span>
          <div class="seg" role="group" aria-label="${t('Service de notification')}" style="align-self:flex-start">${NSVC().map(([id, l]) => `<button type="button" class="ico" data-act="nsvc" data-s="${id}" aria-pressed="${id === (s.notify_service || 'off')}">${id === 'off' ? ic('x', 18, 2) : `<img class="svc-logo" src="/logos/${id}.svg" alt="" width="20" height="20">`}${l}</button>`).join('')}</div></div>
        <div class="stack" style="gap:16px" data-svc="ntfy" ${s.notify_service === 'ntfy' ? '' : 'hidden'}>
          <p class="hint" style="margin:0">${t('Installe l’app {app} (Android, iOS) et abonne-toi au même sujet : les boutons {yesno} répondent directement à Claude.', { app: '<b>ntfy</b>', yesno: `<b>${t('Oui / Non')}</b>` })} ${t('Choisis un sujet difficile à deviner : sur ntfy.sh, n’importe qui connaissant le nom peut lire les messages.')}</p>
          <div class="fgrid">
            <label class="field"><span>${t('Adresse ntfy (serveur + sujet)')}</span><input name="ntfy_url" class="mono" value="${esc(s.ntfy_url)}" placeholder="${t('https://ntfy.sh/blinkercode-un-nom-long-et-secret')}"></label>
            <label class="field"><span>${t('Jeton ntfy (facultatif)')}</span><input name="ntfy_token" type="password" autocomplete="off" placeholder="${s.ntfy_token_set ? t('•••••••• (déjà enregistré)') : t('Pour un serveur ntfy protégé')}"></label>
          </div>
        </div>
        <div class="stack" style="gap:16px" data-svc="gotify" ${s.notify_service === 'gotify' ? '' : 'hidden'}>
          <p class="hint" style="margin:0">${t('Dans Gotify : {path}, puis copie le jeton de l’application.', { path: '<b>Apps › Create Application</b>' })} ${t('Les liens {yesno} de la notification ouvrent une page de confirmation dans BlinkerCode.', { yesno: `<b>${t('Oui / Non')}</b>` })}</p>
          <div class="fgrid">
            <label class="field"><span>${t('Adresse du serveur Gotify')}</span><input name="gotify_url" class="mono" value="${esc(s.gotify_url)}" placeholder="${t('https://gotify.exemple.fr')}"></label>
            <label class="field"><span>${t('Jeton de l’application')}</span><input name="gotify_token" type="password" autocomplete="off" placeholder="${s.gotify_token_set ? t('•••••••• (déjà enregistré)') : 'Axxxxxxxxxxxxxx'}"></label>
          </div>
        </div>
        <div class="stack" style="gap:16px" data-svc="discord" ${s.notify_service === 'discord' ? '' : 'hidden'}>
          <p class="hint" style="margin:0">${t('Dans Discord : {path}.', { path: `<b>${t('Paramètres du salon › Intégrations › Webhooks › Nouveau webhook › Copier l’URL du webhook')}</b>` })} ${t('Les liens {yesno} du message ouvrent une page de confirmation dans BlinkerCode.', { yesno: `<b>${t('Oui / Non')}</b>` })}</p>
          <label class="field"><span>${t('URL du webhook')}</span><input name="discord_webhook" type="password" class="mono" autocomplete="off" placeholder="${s.discord_webhook_set ? t('•••••••• (déjà enregistrée — laisse vide pour la garder)') : 'https://discord.com/api/webhooks/…'}"></label>
        </div>
        <label class="field" data-svc-any ${s.notify_service === 'off' ? 'hidden' : ''}><span>${t('Adresse de BlinkerCode vue depuis le téléphone')}</span><input name="public_url" class="mono" value="${esc(s.public_url || location.origin)}" placeholder="${esc(location.origin)}"><span class="hint">${t('Sert aux liens et aux boutons des notifications. Le téléphone doit être sur le réseau local (ou NetBird).')}</span></label>
        <label class="check" data-svc-any ${s.notify_service === 'off' ? 'hidden' : ''}><span><b>${t('Prévenir quand l’IA a fini')}</b><small>${t('Quand une IA, dans le terminal d’un projet, passe de « travaille » à « en attente » (après au moins 20 s de travail).')}</small></span><input type="checkbox" role="switch" class="switch" name="notify_done" ${s.notify_done !== false ? 'checked' : ''}></label>
        <label class="check"><span><b>${t('Prévenir pour les quotas')}</b><small>${t('Quand une IA atteint 90 % de sa limite, puis quand elle est de nouveau disponible.')}</small></span><input type="checkbox" role="switch" class="switch" name="notify_quota" ${s.notify_quota !== false ? 'checked' : ''}></label>
        <label class="check"><span><b>${t('Prévenir en cas de problème du serveur')}</b><small>${t('Disque ou mémoire presque pleins, déploiement en échec. Aussi sur les téléphones reliés.')}</small></span><input type="checkbox" role="switch" class="switch" name="notify_server" ${s.notify_server !== false ? 'checked' : ''}></label>
        <div class="row" data-svc-any ${s.notify_service === 'off' ? 'hidden' : ''}><button type="button" class="btn" data-act="ntfy-test">${ic('bell', 18, 2)}${t('Envoyer une notification de test')}</button><span id="ntfy-res" class="small muted"></span></div>
        <div class="row" id="browser-notif"></div>
        <div class="stack dg-box" id="digest-set"></div>
      </section>
      <section class="card form-section" data-pane="securite" ${settingsTab === 'securite' ? '' : 'hidden'}>
        <h2><span class="ic2">${ic('shield', 20, 2)}</span>${t('Sécurité')}</h2>
        <p class="hint">${t('Ton mot de passe, la double authentification et tes appareils sont dans {link}.', { link: `<a href="#/compte/securite">${t('Mon compte')}</a>` })}</p>
        <div class="stack acc" id="access"></div>
        <div class="stack acc" id="oidc"></div>
      </section>
      <section class="card form-section" data-pane="mobile" ${settingsTab === 'mobile' ? '' : 'hidden'}>
        <h2>${t('Accès mobile')}</h2>
        <div class="stack" id="mobile"></div>
      </section>
      ${backupPane(settingsTab !== 'sauvegarde')}
      </div>
    </form>`;
  const form = $('#settings');
  for (const d of $$('.agcard', form)) d.ontoggle = () => { if (d.open) AG_OPEN.add(d.dataset.ag); else AG_OPEN.delete(d.dataset.ag); };
  // Enregistrement automatique. L'accès mobile a son propre bouton ; l'accès et l'OIDC aussi (une erreur couperait l'accès).
  let saveTimer = null;
  const autosave = (wait = 300) => { clearTimeout(saveTimer); saveTimer = setTimeout(() => { if (form.isConnected) saveSettings(false); }, wait); };
  form.addEventListener('change', (e) => { const f = e.target; if (f.name && !f.closest('[data-pane="securite"], [data-pane="mobile"], [data-pane="git"], [data-pane="sauvegarde"]') && form.contains(f)) autosave(); });
  bindDigest($('#digest-set', form));
  bindBackup($('[data-pane=sauvegarde]', main), !!s.totp?.enabled);
  // Téléphone : l'onglet choisi reste visible dans la rangée qui défile
  const stabs = $('.stabs', main);
  if (stabs && stabs.scrollWidth > stabs.clientWidth) $('[aria-selected=true]', stabs)?.scrollIntoView({ block: 'nearest', inline: 'center' });
  // Champs des notifications (les secrets ne partent que s'ils ont été saisis)
  const notifBody = () => {
    const body = { notify_service: form.notify_service.value, ntfy_url: form.ntfy_url.value, gotify_url: form.gotify_url.value, public_url: form.public_url.value };
    for (const k of ['ntfy_token', 'gotify_token', 'discord_webhook']) if (form[k].value) body[k] = form[k].value.trim();
    body.notify_done = form.notify_done.checked;
    body.notify_server = form.notify_server.checked;
    body.notify_quota = form.notify_quota.checked;
    return body;
  };
  const drawBrowserNotif = () => {
    const box = $('#browser-notif');
    if (!box) return;
    if (!('Notification' in window) || !window.isSecureContext) {
      box.innerHTML = `<span class="small muted">${t('Notifications du navigateur : indisponibles en HTTP sur le réseau local (le navigateur les réserve aux sites HTTPS). Utilise un des services ci-dessus, et l’onglet affiche déjà un compteur « (1) BlinkerCode ».')}</span>`;
    } else if (Notification.permission === 'granted') {
      box.innerHTML = `<span class="small c-ok">${ic('check', 14, 2)} ${t('Notifications du navigateur activées (quand l’onglet est en arrière-plan).')}</span>`;
    } else {
      box.innerHTML = `<button type="button" class="btn" data-act="browser-notif">${ic('bell', 15)}${t('Activer les notifications du navigateur')}</button>`;
    }
  };
  drawBrowserNotif();
  /* --- comptes Git --- */
  let fgKind = 'github';
  let fgAccess = 'write';
  const FG_ACCESS = [['read', t('Lecture'), t('Importer, cloner et récupérer')], ['write', t('Lecture et écriture'), t('Pousser en plus')], ['full', t('Complet'), t('Tous les droits du compte')]];
  const sc = (list) => list.map((x) => `<span class="mono">${x}</span>`).join(', ');
  const fgHelp = () => {
    const url = ($('#fg-url')?.value || '').trim().replace(/\/+$/, '');
    const a = fgAccess;
    if (fgKind === 'github') {
      if (a === 'read') return `${t('Crée un {link} : {access} sur « All repositories », puis {contents} et {metadata} en « Read-only ».', { link: `<a href="https://github.com/settings/personal-access-tokens/new" target="_blank" rel="noopener">${t('jeton à granularité fine')}</a>`, access: '<b>Repository access</b>', contents: '<b>Contents</b>', metadata: '<b>Metadata</b>' })} ${t('(Un jeton classique ne sait pas lire les dépôts privés sans le droit d’écrire.)')}`;
      const scopes = a === 'write' ? ['repo', 'read:org'] : ['repo', 'workflow', 'read:org', 'admin:repo_hook', 'delete_repo', 'write:packages'];
      return t('Crée un {link} : les droits {scopes} sont pré-cochés.', { link: `<a href="https://github.com/settings/tokens/new?scopes=${scopes.join(',')}&description=BlinkerCode" target="_blank" rel="noopener">${t('jeton classique')}</a>`, scopes: sc(scopes) });
    }
    if (fgKind === 'gitlab') {
      const scopes = a === 'read' ? ['read_api', 'read_user', 'read_repository'] : a === 'write' ? ['read_api', 'read_user', 'read_repository', 'write_repository'] : ['api'];
      return t('Crée un {link} : {scopes} pré-cochés.', { link: `<a href="${esc(url || 'https://gitlab.com')}/-/user_settings/personal_access_tokens?name=BlinkerCode&scopes=${scopes.join(',')}" target="_blank" rel="noopener">${t('jeton d’accès personnel')}</a>`, scopes: sc(scopes) });
    }
    const scopes = a === 'read' ? ['read:user', 'read:repository'] : a === 'write' ? ['read:user', 'write:repository'] : ['write:repository', 'write:user', 'write:organization', 'write:issue', 'write:package'];
    return `${url ? t('Dans {link}, génère un jeton avec {scopes}', { link: `<a href="${esc(url)}/user/settings/applications" target="_blank" rel="noopener">${t('Paramètres › Applications')}</a>`, scopes: sc(scopes) }) : t('Dans Paramètres › Applications de ta forge, génère un jeton avec {scopes}', { scopes: sc(scopes) })}${a === 'full' ? ` ${t('(ou « Tout » en écriture)')}` : ''}.`;
  };
  const drawForgeForm = () => {
    setHTML($('#fg-kinds'), FORGES.map(([k, l]) => `<button type="button" class="ico" data-act="fg-kind" data-k="${k}" aria-pressed="${k === fgKind}">${forgeLogo(k)}${l}</button>`).join(''));
    setHTML($('#fg-access'), FG_ACCESS.map(([k, l, h]) => `<button type="button" data-act="fg-access" data-a="${k}" aria-pressed="${k === fgAccess}" title="${h}">${l}</button>`).join(''));
    $('#fg-help').innerHTML = fgHelp();
  };
  const drawForges = async () => {
    let list = [];
    try { list = await api('GET', '/api/forges'); } catch (e) { fail(e); }
    const box = $('#forge-list');
    if (!box) return;
    box.innerHTML = list.map((f) => `<article class="forge-card">
        <div class="row nowrap" style="gap:14px;align-items:center">
          ${f.avatar ? `<img class="forge-avatar" src="${esc(f.avatar)}" alt="" width="48" height="48" referrerpolicy="no-referrer">` : `<span class="lead sq">${forgeLogo(f.kind, 26)}</span>`}
          <span class="two" style="min-width:0"><span class="ellipsis"><b>${esc(f.user)}</b>${f.name ? ` <span class="muted">· ${esc(f.name)}</span>` : ''}</span><span class="sub row nowrap" style="gap:6px">${forgeLogo(f.kind, 14)}${esc(forgeName(f.kind))} · <span class="mono ellipsis">${esc(hostOf(f.url))}</span></span></span>
        </div>
        <div class="row" style="gap:6px"><span class="pill sm ${f.access === 'read' ? '' : f.access === 'full' ? 'warn' : 'accent'}">${ic('lock', 12, 2)}${esc((FG_ACCESS.find((x) => x[0] === f.access) || FG_ACCESS[1])[1])}</span></div>
        <div class="row" style="gap:8px;margin-top:auto">
          <a class="btn sm tonal" href="${esc(`${f.url.replace(/\/+$/, '')}/${f.user}`)}" target="_blank" rel="noopener">${ic('external', 16, 2)}${t('Voir les dépôts')}</a>
          <button type="button" class="btn sm danger" data-act="forge-del" data-id="${esc(f.id)}" data-label="${esc(`${forgeName(f.kind)} · ${f.user}`)}">${ic('trash', 16, 2)}${t('Supprimer')}</button>
        </div></article>`).join('');
  };
  $('#fg-url').value = FORGES[0][2];
  $('#fg-url').oninput = () => { $('#fg-help').innerHTML = fgHelp(); };
  for (const id of ['fg-url', 'fg-token']) $('#' + id).onkeydown = (ev) => { if (ev.key === 'Enter') { ev.preventDefault(); $('[data-act=forge-add]').click(); } };
  drawForgeForm();
  drawForges();
  const suActs = mountSetup(form, { done: () => { if (!isStale(gen)) viewSettings(main); } });
  const gwActs = mountGateway($('#mobile'));
  /* --- accès réseau --- */
  const acc = Object.assign({ lan: false, vpn: false, vpn_cidrs: [], domain: false, domains: [], trusted_proxies: [], ips: [] }, s.access || {});
  const ainfo = s.access_info || { env: [], reset: false, vpn_default: ['100.64.0.0/10'] };
  let who = null;
  const chipsField = (key, label, ph, hint = '') => `<div class="field"><span>${label}</span>
      <div class="chipin" data-key="${key}">${acc[key].map((v, i) => `<span class="chipv mono">${esc(v)}<button type="button" data-act="acc-rm" data-key="${key}" data-i="${i}" aria-label="${t('Retirer {name}', { name: esc(v) })}">${ic('x', 14, 2.4)}</button></span>`).join('')}
        <input class="mono" data-key="${key}" placeholder="${esc(ph)}" autocomplete="off" enterkeyhint="done"></div>${hint ? `<span class="hint">${hint}</span>` : ''}</div>`;
  const atile = (k, icon, title, sub) => `<label class="otile"><input type="checkbox" data-acc="${k}" ${acc[k] ? 'checked' : ''}>
      <span class="otile-ic">${ic(icon, 20, 2)}</span><span class="otile-t"><b>${title}</b><small>${sub}</small></span><span class="otile-ck" aria-hidden="true">${ic('check', 14, 3)}</span></label>`;
  const drawAccess = () => {
    const box = $('#access');
    if (!box) return;
    const on = acc.lan || acc.vpn || acc.domain || acc.ips.length;
    const src = who?.source;
    box.innerHTML = `<h3 class="sec-h">${t('Accès réseau')}</h3>
      <p class="small muted" style="margin:0">${t('Depuis où BlinkerCode répond. Tout ce qui n’est pas coché reçoit une page « non accessible ».')}</p>
      ${ainfo.reset ? `<div class="notice warn">${t('{var} : ce réglage est ignoré tant que la variable est définie.', { var: '<b>BLINKERCODE_ACCESS_RESET=1</b>' })}</div>` : ''}
      ${!on && ainfo.env.length ? `<div class="notice">${t('Aujourd’hui, c’est la variable {var} qui s’applique : {value}. Dès qu’un accès est coché et appliqué ici, ce réglage la remplace.', { var: '<span class="mono">BLINKERCODE_ALLOWED_NETWORKS</span>', value: `<span class="mono">${esc(ainfo.env.join(', '))}</span>` })}</div>` : ''}
      <div class="otiles acc-tiles">
        ${atile('lan', 'home', t('Réseau local'), t('192.168.x (un réseau 10.x ou 172.x : IP précises)'))}
        ${atile('vpn', 'shield', 'VPN', 'NetBird, Tailscale, WireGuard')}
        ${atile('domain', 'globe', t('Nom de domaine'), t('Derrière Traefik (Coolify, Dokploy)'))}
        ${atile('ipsOn', 'lock', t('IP précises'), t('Toujours autorisées'))}
      </div>
      ${acc.vpn ? `<div class="acc-sub">${chipsField('vpn_cidrs', t('Réseaux du VPN'), t('ex. 100.101.0.0/16'), t('Vide = {def} (plage de Tailscale et NetBird). Pour WireGuard, ajoute son sous-réseau.', { def: esc(ainfo.vpn_default.join(', ')) }))}</div>` : ''}
      ${acc.domain ? `<div class="acc-sub">
        ${chipsField('domains', t('Noms de domaine acceptés'), t('blinkercode.exemple.fr'), `${t('Le domaine pointe vers le proxy, qui renvoie vers le port 8787 de BlinkerCode.')} ${t('{pattern} accepte les sous-domaines.', { pattern: `<span class="mono">*.${t('exemple.fr')}</span>` })}`)}
        ${chipsField('trusted_proxies', t('Proxy de confiance'), t('ex. 10.0.1.0/24'), t('Adresse ou réseau du proxy (le réseau Docker de Traefik). Seul lui peut annoncer l’adresse réelle du visiteur.'))}
      </div>` : ''}
      ${acc.ipsOn ? `<div class="acc-sub">${chipsField('ips', t('IP ou réseaux autorisés'), t('ex. 203.0.113.7'), acc.domain ? t('Avec le nom de domaine coché, seuls ces visiteurs passent par le domaine.') : '')}</div>` : ''}
      <div class="whoami">${who ? `<span class="small"><span class="muted">${t('Ce que voit le serveur :')}</span> <b class="mono">${esc(who.ip)}</b>${who.via_proxy ? ` ${t('(via le proxy)')}` : ''}${who.host ? ` · ${t('hôte')} <span class="mono">${esc(who.host)}</span>` : ''}${who.forwarded_for ? ` · X-Forwarded-For <span class="mono">${esc(who.forwarded_for)}</span>` : ''} · ${t('direct')} <span class="mono">${esc(who.direct)}</span><br><span class="muted">${t('Autorisé par :')}</span> ${esc(src === 'settings' ? who.rule : src === 'env' ? 'BLINKERCODE_ALLOWED_NETWORKS' : t('aucune restriction'))}</span>` : `<span class="small muted">${t('Lecture de ton adresse…')}</span>`}
        ${who ? `<button type="button" class="btn sm ghost" data-act="acc-me">${ic('plus', 16, 2)}${t('Ajouter mon adresse')}</button>` : ''}</div>
      <div class="row" style="gap:12px"><button type="button" class="btn tonal" data-act="acc-save">${ic('check', 18, 2)}${t('Appliquer l’accès réseau')}</button><span class="small" id="acc-res"></span></div>`;
    for (const inp of $$('.chipin input', box)) {
      inp.onkeydown = (ev) => {
        if (ev.key !== 'Enter' && ev.key !== ',' && ev.key !== ' ') return;
        ev.preventDefault();
        addChip(inp.dataset.key, inp.value);
      };
      inp.onblur = () => { if (inp.value.trim()) addChip(inp.dataset.key, inp.value); };
    }
    for (const cb of $$('[data-acc]', box)) cb.onchange = () => { acc[cb.dataset.acc] = cb.checked; drawAccess(); };
  };
  const addChip = (key, raw) => {
    for (const v of raw.split(/[\s,]+/).map((x) => x.trim().toLowerCase()).filter(Boolean)) if (!acc[key].includes(v)) acc[key].push(v);
    drawAccess();
    $(`.chipin input[data-key="${key}"]`)?.focus();
  };
  acc.ipsOn = acc.ips.length > 0;
  /* --- connexion OIDC --- */
  const drawOidc = () => {
    const box = $('#oidc');
    if (!box) return;
    const o = s.oidc || {};
    const pill = o.only ? `<span class="pill ok"><span class="dot"></span>${t('OIDC seul')}</span>`
      : o.tested ? `<span class="pill">${t('Testé · mot de passe encore actif')}</span>` : o.configured ? `<span class="pill warn">${t('À tester')}</span>` : `<span class="pill">${t('Désactivé')}</span>`;
    box.innerHTML = `<h3 class="sec-h row" style="gap:10px">${t('Connexion OIDC')} ${pill}</h3>
      <p class="small muted" style="margin:0">${t('Authentik, Keycloak, Pocket ID, Authelia, Zitadel, Google… BlinkerCode utilise le flux « code d’autorisation » avec PKCE. Une fois activé, seule la connexion OIDC est acceptée : la double authentification se règle chez le fournisseur.')}</p>
      ${o.env_disabled ? `<div class="notice warn">${t('{var} : l’OIDC est ignoré et le mot de passe accepté tant que la variable est définie.', { var: '<b>BLINKERCODE_OIDC_DISABLE=1</b>' })}</div>` : ''}
      <div class="field"><span>${t('URI de redirection à déclarer chez le fournisseur')}</span>
        <div class="row nowrap" style="gap:8px"><div class="pathbox grow">${esc(s.oidc_redirect)}</div><button type="button" class="btn icon" data-act="oidc-copy" aria-label="${t('Copier l’URI')}">${ic('copy', 18)}</button></div>
        <span class="hint">${t('Construite à partir de l’« Adresse de BlinkerCode » (onglet Notifications). Ouvre BlinkerCode à cette même adresse pour te connecter.')}</span></div>
      <div class="fgrid">
        <label class="field"><span>${t('Émetteur (issuer)')}</span><input id="oi-issuer" class="mono" value="${esc(s.oidc_issuer)}" placeholder="${t('https://auth.exemple.fr/application/o/blinkercode/')}"></label>
        <label class="field"><span>${t('Nom du bouton')}</span><input id="oi-label" value="${esc(s.oidc_label)}" placeholder="Authentik"></label>
        <label class="field"><span>Client ID</span><input id="oi-client" class="mono" value="${esc(s.oidc_client_id)}" autocomplete="off"></label>
        <label class="field"><span>Client secret</span><input id="oi-secret" type="password" autocomplete="off" placeholder="${s.oidc_client_secret_set ? t('•••••••• (déjà enregistré)') : t('Vide pour un client public (PKCE seul)')}"></label>
        <label class="field"><span>${t('Adresses e-mail autorisées')}</span><input id="oi-emails" class="mono" value="${esc(s.oidc_allowed_emails)}" placeholder="${t('moi@exemple.fr, autre@exemple.fr')}"></label>
        <label class="field"><span>${t('Ou groupe autorisé (claim groups)')}</span><input id="oi-group" value="${esc(s.oidc_group)}" placeholder="blinkercode-admins"></label>
      </div>
      <div class="row" style="gap:8px;flex-wrap:wrap">
        <button type="button" class="btn tonal" data-act="oidc-save">${ic('check', 18, 2)}${t('Enregistrer')}</button>
        <button type="button" class="btn" data-act="oidc-test" ${o.configured ? '' : 'disabled'}>${ic('external', 18, 2)}${t('Tester la connexion')}</button>
        <span class="small" id="oi-res"></span></div>
      <label class="check ${o.tested ? '' : 'off'}"><span><b>${t('N’autoriser que l’OIDC')}</b><small>${o.tested ? t('Le mot de passe sera refusé. Secours : définir BLINKERCODE_OIDC_DISABLE=1 et redémarrer BlinkerCode.') : t('Disponible après un test réussi : évite de t’enfermer dehors.')}</small></span>
        <input type="checkbox" role="switch" class="switch" id="oi-only" ${o.enabled ? 'checked' : ''} ${o.tested || o.enabled ? '' : 'disabled'}></label>`;
    $('#oi-only').onchange = async (ev) => {
      const want = ev.target.checked;
      if (want && !(await confirmBox(t('N’autoriser que l’OIDC ?'), t('La connexion par mot de passe sera refusée sur tous les appareils. En cas de problème avec le fournisseur, il faudra définir BLINKERCODE_OIDC_DISABLE=1 sur le serveur.'), t('Activer')))) { ev.target.checked = false; return; }
      try {
        await api('PUT', '/api/settings', { oidc_enabled: want });
        s.oidc = { ...s.oidc, enabled: want, only: want && !s.oidc.env_disabled };
        toast(want ? t('Connexion OIDC seule activée') : t('Mot de passe de nouveau accepté'));
        viewSettings(main);
      } catch (e) { ev.target.checked = !want; fail(e); }
    };
  };
  drawOidc();
  const loadWho = async () => { try { who = await api('GET', '/api/access/whoami'); } catch (_) { who = null; } drawAccess(); };
  drawAccess();
  loadWho();
  bind(main, {
    'fg-kind': (el) => {
      fgKind = el.dataset.k;
      $('#fg-url').value = FORGES.find((f) => f[0] === fgKind)[2];
      $('#fg-url').placeholder = t('https://git.exemple.fr');
      drawForgeForm();
      $(fgKind === 'forgejo' || fgKind === 'gitea' ? '#fg-url' : '#fg-token').focus();
    },
    'fg-access': (el) => { fgAccess = el.dataset.a; drawForgeForm(); },
    'forge-add': async (el) => {
      const out = $('#fg-res');
      el.disabled = true;
      out.textContent = t('Vérification du jeton…');
      out.className = 'small muted';
      try {
        const f = await api('POST', '/api/forges', { kind: fgKind, url: $('#fg-url').value.trim(), token: $('#fg-token').value.trim(), access: fgAccess });
        $('#fg-token').value = '';
        out.textContent = t('Compte {name} lié', { name: f.user });
        out.className = 'small c-ok';
        drawForges();
      } catch (e) { out.textContent = e.message; out.className = 'small c-err'; }
      el.disabled = false;
    },
    'forge-del': async (el) => {
      if (!await confirmBox(t('Supprimer le compte {name} ?', { name: el.dataset.label }), t('BlinkerCode oublie le jeton : tu ne pourras plus importer depuis ce compte, ni pousser en HTTPS avec lui. Pense à révoquer aussi le jeton sur la forge si tu ne t’en sers plus.'), t('Supprimer'))) return;
      try { await api('DELETE', `/api/forges/${el.dataset.id}`); toast(t('Compte délié')); drawForges(); } catch (e) { fail(e); }
    },
    stab: (el) => {
      settingsTab = el.dataset.t;
      try { localStorage.setItem('blinkercode.stab', settingsTab); } catch (_) { /* rien */ }
      $$('[data-act=stab]').forEach((b) => b.setAttribute('aria-selected', String(b === el)));
      $$('#settings [data-pane]').forEach((sec) => { sec.hidden = sec.dataset.pane !== settingsTab; });
    },
    nsvc: (el) => {
      const svc = el.dataset.s;
      form.notify_service.value = svc;
      $$('[data-act=nsvc]').forEach((b) => b.setAttribute('aria-pressed', String(b === el)));
      $$('#settings [data-svc]').forEach((x) => { x.hidden = x.dataset.svc !== svc; });
      $$('#settings [data-svc-any]').forEach((x) => { x.hidden = svc === 'off'; });
      if (svc === 'off') autosave();  // un service choisi s'enregistre avec son adresse
    },
    'ntfy-test': async () => {
      const out = $('#ntfy-res');
      out.textContent = t('Envoi…');
      try {
        await api('PUT', '/api/settings', notifBody());
        await api('POST', '/api/notify/test');
        out.innerHTML = `<span class="c-ok">${t('Envoyée : regarde ton téléphone.')}</span>`;
      } catch (e) { out.innerHTML = `<span class="c-err">${esc(e.message)}</span>`; }
    },
    ...suActs,
    ...gwActs,
    'agy-mcp': async (el) => { el.disabled = true; try { await api('POST', '/api/agents/antigravity/delegate', { on: !!el.dataset.on }); viewSettings(main); } catch (e) { fail(e); el.disabled = false; } },
    'oidc-copy': async () => { try { await navigator.clipboard.writeText(s.oidc_redirect); toast(t('URI copiée')); } catch (_) { /* refusé */ } },
    'oidc-save': async () => {
      const out = $('#oi-res');
      const body = { oidc_issuer: $('#oi-issuer').value, oidc_label: $('#oi-label').value, oidc_client_id: $('#oi-client').value,
        oidc_allowed_emails: $('#oi-emails').value, oidc_group: $('#oi-group').value };
      if ($('#oi-secret').value) body.oidc_client_secret = $('#oi-secret').value;
      out.textContent = t('Enregistrement…');
      try {
        await api('PUT', '/api/settings', body);
        const fresh = await api('GET', '/api/settings');
        Object.assign(s, fresh);
        drawOidc();
        $('#oi-res').innerHTML = `<span class="c-ok">${t('Enregistré.')}${s.oidc.tested ? '' : ` ${t('Teste maintenant la connexion.')}`}</span>`;
      } catch (e) { out.innerHTML = `<span class="c-err">${esc(e.message)}</span>`; }
    },
    'oidc-test': () => {
      window.open('/auth/oidc/start?test=1', '_blank', 'noopener');
      $('#oi-res').innerHTML = `<span class="muted">${t('Connecte-toi dans l’onglet ouvert, puis reviens ici.')}</span>`;
      const back = async () => {
        if (document.hidden) return;
        document.removeEventListener('visibilitychange', back);
        try { Object.assign(s, await api('GET', '/api/settings')); drawOidc(); if (s.oidc.tested) $('#oi-res').innerHTML = `<span class="c-ok">${t('Test réussi : tu peux activer « N’autoriser que l’OIDC ».')}</span>`; } catch (_) { /* ignoré */ }
      };
      document.addEventListener('visibilitychange', back);
    },
    'acc-rm': (el) => { acc[el.dataset.key].splice(Number(el.dataset.i), 1); drawAccess(); },
    'acc-me': () => {
      if (!who) return;
      const key = acc.domain && who.via_proxy ? 'ips' : acc.ipsOn ? 'ips' : null;
      if (key) addChip(key, who.ip);
      else { acc.ipsOn = true; addChip('ips', who.ip); }
    },
    'acc-save': async () => {
      const out = $('#acc-res');
      // Les champs encore en cours de saisie comptent aussi
      for (const inp of $$('#access .chipin input')) if (inp.value.trim()) for (const v of inp.value.split(/[\s,]+/).filter(Boolean)) if (!acc[inp.dataset.key].includes(v)) acc[inp.dataset.key].push(v.toLowerCase());
      const body = { lan: acc.lan, vpn: acc.vpn, vpn_cidrs: acc.vpn ? acc.vpn_cidrs : [], domain: acc.domain,
        domains: acc.domain ? acc.domains : [], trusted_proxies: acc.domain ? acc.trusted_proxies : [], ips: acc.ipsOn ? acc.ips : [] };
      out.textContent = t('Vérification…');
      try {
        await api('PUT', '/api/settings', { access: body });
        await loadWho();
        $('#acc-res').innerHTML = `<span class="c-ok">${body.lan || body.vpn || body.domain || body.ips.length ? t('Accès réseau appliqué.') : t('Plus de restriction propre à BlinkerCode.')}</span>`;
      } catch (e) { out.innerHTML = `<span class="c-err">${esc(e.message)}</span>`; }
    },
    'codex-sbx': async (el) => {
      el.disabled = true;
      try {
        setAgentsInfo(await api('GET', '/api/agents?recheck=1'));
        const sb = agentDef('codex')?.sandbox;
        toast(sb?.ok ? t('Bac à sable de Codex opérationnel.') : t('Le bac à sable de Codex ne démarre toujours pas.'), !sb?.ok);
        if (sb?.ok) $('#codex-sbx')?.remove();
      } catch (e) { fail(e); } finally { el.disabled = false; }
    },
    'agy-sbx': async (el) => {
      el.disabled = true;
      try {
        setAgentsInfo(await api('GET', '/api/agents?recheck=1'));
        const sb = agentDef('antigravity')?.sandbox;
        toast(sb?.ok ? t('Mode Automatique d’Antigravity disponible.') : t('Le mode Automatique d’Antigravity n’est toujours pas disponible.'), !sb?.ok);
        if (sb?.ok) $('#agy-sbx')?.remove();
      } catch (e) { fail(e); } finally { el.disabled = false; }
    },
    dprov: (el) => {
      const p = el.dataset.p;
      form.deploy_provider.value = p;
      for (const b of $$('[data-act=dprov]', form)) b.setAttribute('aria-pressed', String(b.dataset.p === p));
      for (const box of $$('[data-prov]', form)) box.hidden = box.dataset.prov !== p;
      for (const box of $$('[data-prov-any]', form)) box.hidden = !p;
      autosave();
    },
    'dk-test': async () => {
      const out = $('#dk-test');
      out.textContent = t('Connexion…');
      try {
        const body = { dokploy_url: form.dokploy_url.value };
        if (form.dokploy_token.value) body.dokploy_token = form.dokploy_token.value;
        await api('PUT', '/api/settings', body);
        const m = await api('GET', '/api/deploy/meta?provider=dokploy');
        fillDokploy(m);
        out.innerHTML = `<span class="c-ok">${t('Connecté : {projects}, {envs}', { projects: tp(m.projects.length, '{n} projet', '{n} projets'), envs: tp(m.environments.length, '{n} environnement', '{n} environnements') })}</span>`;
        form.dokploy_token.value = '';
      } catch (e) { out.innerHTML = `<span class="c-err">${esc(e.message)}</span>`; }
    },
    'lai-test': async () => {
      const out = $('#lai-out');
      out.textContent = t('Connexion…');
      try {
        const body = { local_ai_url: form.local_ai_url.value };
        if (form.local_ai_key.value) body.local_ai_key = form.local_ai_key.value;
        await api('PUT', '/api/settings', body);
        form.local_ai_key.value = '';
        before = { ...before, local_ai_url: form.local_ai_url.value };
        delete before.local_ai_key;
        const r = await api('GET', '/api/local-ai');
        $('#lai-pill').innerHTML = localPill(r.on);
        $('#lai-pill').classList.toggle('ok', r.on);
        out.innerHTML = !r.on ? t('Écris d’abord l’adresse du serveur de modèles.') : r.error ? `<span class="c-err">${esc(r.error)}</span>`
          : r.models.length ? `<span class="c-ok">${tp(r.models.length, '{n} modèle trouvé', '{n} modèles trouvés')}</span>` : t('Le serveur répond, mais n’a aucun modèle.');
        $('#lai-list').innerHTML = r.models.map((m) => `<span class="tchip">${modelLogo(m, 18)}${esc(m)}</span>`).join('');
        loadAgents(true);
      } catch (e) { out.innerHTML = `<span class="c-err">${esc(e.message)}</span>`; }
    },
    'browser-notif': async () => { try { await Notification.requestPermission(); } catch (_) { /* refusé */ } drawBrowserNotif(); },
    test: async () => {
      const out = $('#cf-test');
      out.textContent = t('Connexion…');
      try {
        const body = { coolify_url: form.coolify_url.value };
        if (form.coolify_token.value) body.coolify_token = form.coolify_token.value;
        await api('PUT', '/api/settings', body);
        const m = await api('GET', '/api/deploy/meta?provider=coolify');
        const fill = (sel, items, cur) => { sel.innerHTML = `<option value="">${t('Le premier trouvé')}</option>` + items.map((i) => `<option value="${esc(i.uuid)}" ${i.uuid === cur ? 'selected' : ''}>${esc(i.name)}${i.ip ? ` (${esc(i.ip)})` : ''}</option>`).join(''); };
        fill($('#cf-proj'), m.projects, s.coolify_project_uuid);
        fill($('#cf-srv'), m.servers, s.coolify_server_uuid);
        rebase();
        out.innerHTML = `<span class="c-ok">${t('Connecté : {projects}, {servers}', { projects: tp(m.projects.length, '{n} projet', '{n} projets'), servers: tp(m.servers.length, '{n} serveur', '{n} serveurs') })}</span>`;
        form.coolify_token.value = '';
        refreshOverview();
      } catch (e) { out.innerHTML = `<span class="c-err">${esc(e.message)}</span>`; }
    },
  });
  form.onsubmit = (e) => { e.preventDefault(); clearTimeout(saveTimer); saveSettings(true); };
  // Ce que l'écran montrait au départ : seules les différences partent, sinon un ancien onglet remettrait ses vieilles valeurs
  let before = settingsBody();
  const rebase = () => { before = { ...before, ...Object.fromEntries(['coolify_project_uuid', 'coolify_server_uuid', 'dokploy_environment_id', 'dokploy_server_id'].map((k) => [k, form[k].value])) }; };
  function settingsBody() {
    const body = {};
    for (const k of ['projects_root', 'claude_bin', 'default_mode', 'default_agent', 'codex_bin', 'codex_default_mode', 'local_ai_url', 'antigravity_bin', 'antigravity_default_mode', 'coolify_url', 'coolify_public_url', 'coolify_project_uuid', 'coolify_server_uuid', 'coolify_environment', 'domain_suffix', 'ntfy_url', 'public_url',
      'deploy_provider', 'dokploy_url', 'dokploy_public_url', 'dokploy_environment_id', 'dokploy_server_id']) body[k] = form[k].value;
    if (form.dokploy_token.value) body.dokploy_token = form.dokploy_token.value;
    if (form.local_ai_key.value) body.local_ai_key = form.local_ai_key.value;
    body.usage_every = Number(form.usage_every.value);
    for (const k of ['codex_usage_every', 'antigravity_usage_every']) if (form[k]) body[k] = Number(form[k].value);
    body.update_check = form.update_check.checked;
    body.agents_delegate = form.agents_delegate.checked;
    if (form.coolify_token.value) body.coolify_token = form.coolify_token.value;
    return Object.assign(body, notifBody());
  }
  async function saveSettings(full) {
    const now = settingsBody();
    const body = Object.fromEntries(Object.entries(now).filter(([k, v]) => v !== before[k]));
    try {
      await api('PUT', '/api/settings', body);
      before = now;
      setDefaultModeCache(null);
      loadAgents(true);
      checkVersion();
      toast(t('Enregistré'));
      await refreshOverview();
      if (full && !isStale(gen)) viewSettings(main);
    } catch (err) { fail(err); }
  }
  const fillDokploy = (m) => {
    const sel = (el, items, cur, first) => { if (el) el.innerHTML = `<option value="">${first}</option>` + items.map((i) => `<option value="${esc(i.uuid)}" ${i.uuid === cur ? 'selected' : ''}>${esc(i.name)}${i.ip ? ` (${esc(i.ip)})` : ''}</option>`).join(''); };
    sel($('#dk-env'), m.environments || [], s.dokploy_environment_id, t('Le premier trouvé'));
    sel($('#dk-srv'), m.servers || [], s.dokploy_server_id, t('Celui de Dokploy'));
    rebase();
  };
  if (s.dokploy_token_set) api('GET', '/api/deploy/meta?provider=dokploy').then(fillDokploy).catch(() => { /* injoignable */ });
  try {
    if (s.coolify_token_set) {
      const m = await api('GET', '/api/deploy/meta?provider=coolify');
      const fill = (sel, items, cur) => { sel.innerHTML = `<option value="">${t('Le premier trouvé')}</option>` + items.map((i) => `<option value="${esc(i.uuid)}" ${i.uuid === cur ? 'selected' : ''}>${esc(i.name)}</option>`).join(''); };
      fill($('#cf-proj'), m.projects, s.coolify_project_uuid);
      fill($('#cf-srv'), m.servers, s.coolify_server_uuid);
      rebase();
    }
  } catch (_) { /* Coolify injoignable : on garde les valeurs */ }
}

// Un module ne peut pas modifier la variable d’un autre : il passe par ces fonctions
export const setSettingsTab = (v) => { settingsTab = v; };
