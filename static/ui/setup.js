// Installations sans terminal : IA, Coolify, Dokploy, et connexion des IA. Sert dans les Paramètres et dans l'assistant.
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, api, confirmBox, fail, ic, isStale, routeGen, toast, webUrl } from './core.js';
import { agentDef, agentLogo, loadAgents } from './agents.js';
import { formDialog } from './dialogs.js';
import { mountTerminal } from './term.js';
import { copyText } from './menus.js';
import { loadUsages, refreshOverview } from './direct.js';

const TOOL = { coolify: 'Coolify', dokploy: 'Dokploy' };
const ACCOUNT = () => ({ claude: t('ton compte Claude'), codex: t('ton compte ChatGPT'), antigravity: t('ton compte Google') });
const STEPS = () => ({
  check: t('Vérification du serveur…'), download: t('Téléchargement…'), install: t('Installation…'), packages: t('Installation du paquet…'), profile: t('Correction en cours…'),
  start: t('Démarrage…'), account: t('Création de ton compte…'),
});
// Ce qui a bloqué, et quoi faire
function reason(job) {
  const d = esc(job.detail || '');
  return {
    ports: t('Un autre programme utilise déjà le port {ports} de ce serveur (souvent un serveur web). Arrête-le, puis réessaie.', { ports: d }),
    memory: t('Ce serveur a {n} Mo de mémoire. Il en faut 2 Go au moins.', { n: d }),
    disk: t('Il reste {n} Go sur le disque. Il en faut 15 au moins.', { n: d }),
    snap: t('Docker est installé avec « snap », que cet outil refuse. Retire-le ({cmd}), puis réessaie.', { cmd: '<code>sudo snap remove docker</code>' }),
    present: t('{name} est déjà installé sur ce serveur.', { name: TOOL[job.detail] || d }),
    swarm: t('Ce serveur fait partie d’un groupe Docker Swarm. L’installation de Dokploy le casserait : elle est refusée.'),
    nosystemd: t('Ce système n’a pas systemd, nécessaire à cette installation.'),
    download: t('Le téléchargement a échoué. Vérifie que ce serveur a accès à Internet, puis réessaie.'),
    packages: t('Le paquet n’a pas pu être installé. Le détail dit pourquoi.'),
    profile: t('Le système a refusé la correction. Le détail dit pourquoi.'),
    install: t('L’installation s’est arrêtée. Le détail dit pourquoi.'),
    start: t('{name} est installé, mais ne répond pas encore. Attends quelques minutes.', { name: job.name }),
    missing: t('L’installation est finie, mais la commande reste introuvable. Le détail dit pourquoi.'),
    stopped: t('L’installation a été interrompue. Tu peux la relancer.'),
    account: t('L’adresse ou le mot de passe n’est pas valable.'),
    'coolify-account': t('Coolify est installé, mais il a refusé ce compte.') + (d ? ` <span class="muted">${d}</span>` : ''),
  }[job.error] || t('L’installation s’est arrêtée. Le détail dit pourquoi.');
}
const log = (job) => (job.log ? `<details class="gw-ex"${job.open_log ? ' open' : ''}><summary>${t('Voir le détail')}${ic('chevronDown', 16, 2)}</summary><pre class="code su-log">${esc(job.log)}</pre></details>` : '');
const line = (cls, html) => `<div class="gw-state" role="status"><span class="dot ${cls}"></span><span>${html}</span></div>`;
const btn = (act, label, icon, cls = '', data = '') => `<button type="button" class="btn ${cls}" data-act="${act}" ${data}>${icon ? ic(icon, 18, 2) : ''}${label}</button>`;

/* Remplit chaque [data-su] de `root` et suit l'installation en cours. Renvoie les actions, pour bind().
   `done` : appelé quand une installation ou une connexion a changé ce qui est disponible. */
export function mountSetup(root, { done = null } = {}) {
  const gen = routeGen;
  let st = null, timer = null, openLog = false;
  const here = () => root.isConnected && !isStale(gen);

  const progress = (job) => `<div class="su-box stack">
      <div class="gw-state" role="status"><span class="spin"></span><b>${job.link === 'running' ? t('Liaison à BlinkerCode…') : STEPS()[job.step] || t('Préparation…')}</b></div>
      ${job.tool ? `<p class="hint">${t('Compte 3 à 10 minutes. Tu peux fermer cette page : l’installation continue.')}</p>` : ''}${log({ ...job, open_log: openLog })}</div>`;
  const failed = (job) => `<div class="su-box stack">${line('err', reason(job))}${log({ ...job, open_log: openLog })}
      <div class="row" style="gap:8px">${btn(job.error === 'coolify-account' ? 'su-account' : 'su-install', job.error === 'coolify-account' ? t('Créer le compte') : t('Réessayer'), 'refresh', 'primary', `data-kind="${job.kind}"`)}${btn('su-dismiss', t('Masquer'), '', 'ghost')}</div></div>`;

  const agentBox = (a) => {
    const job = st.job?.kind === a.id ? st.job : null;
    if (job?.state === 'running') return progress(job);
    if (job?.state === 'failed') return failed(job);
    const data = `data-agent="${a.id}"`;
    if (!a.installed && a.cpu?.lacks) {
      return `<div class="notice warn stack" style="gap:8px">${noCpu(a)}<div class="row" style="gap:8px">${btn('su-recheck', t('Vérifier à nouveau'), 'refresh', 'sm')}${btn('su-install', t('Installer quand même'), '', 'sm ghost', `data-kind="${a.id}" ${st.job?.state === 'running' ? 'disabled' : ''}`)}</div></div>`;
    }
    if (!a.installed) {
      return `<div class="su-line"><span class="hint grow">${t('Pas encore installé sur ce serveur.')}</span>${btn('su-install', t('Installer'), 'download', 'primary', `data-kind="${a.id}" ${st.job?.state === 'running' ? 'disabled' : ''}`)}</div>`;
    }
    if (a.account.cpu) return `<div class="notice err stack" style="gap:8px">${noCpu(a)}<div>${btn('su-recheck', t('Vérifier à nouveau'), 'refresh', 'sm')}</div></div>`;
    if (a.account.on) {
      return `<div class="su-line">${line('ok', a.account.who ? t('Connecté avec {who}', { who: `<b>${esc(a.account.who)}</b>` }) : t('Compte connecté'))}<span class="grow"></span>${btn('su-login', t('Changer de compte'), '', 'sm', data)}${btn('su-logout', t('Déconnecter'), '', 'sm ghost', data)}</div>`;
    }
    return `<div class="su-line"><span class="hint grow">${a.account.on === null ? t('L’état du compte n’a pas pu être lu.') : t('Il reste à relier {account}.', { account: ACCOUNT()[a.id] })}</span>${btn('su-login', t('Se connecter'), 'key', 'primary', data)}</div>
      ${a.id === 'antigravity' ? `<p class="hint">${t('Ou une clé API Gemini, voir le README.')}</p>` : ''}`;
  };

  const askAdmin = () => `<div class="su-box stack"><b>${t('Autoriser les installations système')}</b>
      <p class="hint">${t('Coolify, Dokploy et les bacs à sable de Codex et d’Antigravity demandent les droits d’administrateur. Tu tapes une seule fois le mot de passe de ton compte sur le serveur ; BlinkerCode ne pourra faire que ces installations, rien d’autre. Toute personne connectée à BlinkerCode pourra alors les lancer. Tu peux retirer cette autorisation quand tu veux.')}</p>
      <div>${btn('su-admin', t('Autoriser'), 'shield', 'tonal')}</div></div>`;

  // Bac à sable d'une IA bloqué par le système : un bouton le débloque, pour elle seule
  const boxFix = (k, job) => {
    if (job?.state === 'running') return progress(job);
    if (job?.state === 'failed') return failed(job);
    if (!st.admin.on || (st.admin.old && k === 'antigravity-sandbox')) return askAdmin();
    return `${k === 'antigravity-sandbox' ? `<p class="hint" style="margin:0 0 10px">${t('La correction ne concerne que le programme d’Antigravity. La protection du reste du système ne change pas.')}</p>` : ''}${btn('su-install', t('Corriger'), 'check', 'primary sm', `data-kind="${k}"`)}`;
  };

  const adminBox = () => (st.admin.on
    ? `<div class="su-line">${line('ok', t('Installations système autorisées'))}<span class="grow"></span>${btn('su-admin-off', t('Retirer l’autorisation'), '', 'sm ghost')}</div>`
    : askAdmin());

  // Clé à coller à la main, quand la liaison automatique n'a pas marché ou que l'outil était déjà là
  const guide = (tool, open) => {
    const link = webUrl(open) ? `<a href="${esc(open)}" target="_blank" rel="noopener">${TOOL[tool]} ${ic('external', 14, 2)}</a>` : `<b>${TOOL[tool]}</b>`;
    const steps = tool === 'coolify'
      ? [t('Ouvre {link} et connecte-toi.', { link }), t('Dans {a}, active l’accès à l’API. Puis dans {b}, crée une clé avec tous les droits.', { a: '<b>Settings › Advanced</b>', b: '<b>Keys &amp; Tokens › API tokens</b>' }), t('Colle la clé ici.')]
      : [t('Ouvre {link} et connecte-toi.', { link }), t('Dans {a}, crée une clé.', { a: '<b>Settings › Profile › API/CLI</b>' }), t('Colle la clé ici.')];
    return `<ol class="su-guide">${steps.map((x) => `<li>${x}</li>`).join('')}</ol>
      <div class="su-key"><input type="password" class="mono" data-key="${tool}" autocomplete="off" aria-label="${t('Clé d’accès de {name}', { name: TOOL[tool] })}" placeholder="${t('Clé d’accès')}">${btn('su-key', t('Relier'), '', 'primary', `data-tool="${tool}"`)}</div>`;
  };
  const toolCard = (id, text) => `<button type="button" class="su-tool" data-act="su-install" data-kind="${id}" ${st.job?.state === 'running' ? 'disabled' : ''}><b>${t('Installer {name}', { name: TOOL[id] })}</b><span class="hint">${text}</span></button>`;
  const deployBox = () => {
    const job = st.job?.tool ? st.job : null;
    if (job?.state === 'running') return progress(job);
    if (job?.state === 'failed') return failed(job);
    if (job && job.link === 'failed') {
      return `<div class="su-box stack">${line('warn', t('{name} est installé, mais il reste à le relier à BlinkerCode.', { name: job.name }))}
        <div>${btn('su-link', t('Réessayer la liaison'), 'refresh', '', `data-tool="${job.tool}"`)}</div><p class="hint">${t('Ou à la main :')}</p>${guide(job.tool, job.open)}</div>`;
    }
    const p = st.deploy.provider;
    if (p && st.deploy[p]) {
      return job ? `<div class="su-box stack">${line('ok', t('{name} est installé et relié à BlinkerCode.', { name: TOOL[p] }))}
        <p class="hint">${t('Connecte-toi à {name} avec l’adresse et le mot de passe que tu viens de choisir.', { name: TOOL[p] })}</p>
        <div class="row" style="gap:8px">${webUrl(job.open) ? `<a class="btn" href="${esc(job.open)}" target="_blank" rel="noopener">${ic('external', 18, 2)}${t('Ouvrir {name}', { name: TOOL[p] })}</a>` : ''}${btn('su-dismiss', t('Masquer'), '', 'ghost')}</div></div>` : root.matches('.wl') ? line('ok', t('{name} est relié à BlinkerCode.', { name: TOOL[p] })) : '';
    }
    const there = st.admin.tools?.find((x) => TOOL[x]);
    if (there) return `<div class="su-box stack">${line('warn', t('{name} est déjà installé sur ce serveur. Relie-le à BlinkerCode :', { name: TOOL[there] }))}${guide(there, `http://${location.hostname}:${there === 'coolify' ? 8000 : 3000}`)}</div>`;
    return `<div class="stack" style="gap:12px">${st.admin.on ? '' : adminBox()}
      ${st.admin.on ? `<div class="su-tools">${toolCard('coolify', t('Le plus complet. Demande 2 Go de mémoire.'))}${toolCard('dokploy', t('Plus léger, plus simple.'))}</div>` : ''}</div>`;
  };

  const draw = () => {
    if (!here() || !st) return;
    if (root.contains(document.activeElement) && document.activeElement.matches('[data-key]')) return;  // clé en cours de saisie
    for (const el of $$('[data-su]', root)) {
      const k = el.dataset.su, a = st.agents.find((x) => x.id === k);
      const job = st.job?.kind === k ? st.job : null;
      const h = a ? agentBox(a) : k === 'admin' ? adminBox() : k === 'deploy' ? deployBox()
        : BOXES[k] ? boxFix(k, job) : '';
      if (el._h === h) continue;
      const pre = $('.su-log', el), at = pre && pre.scrollTop + pre.clientHeight < pre.scrollHeight - 20 ? pre.scrollTop : null;
      el._h = h;
      el.innerHTML = h;
      const now = $('.su-log', el);
      if (now) {
        now.scrollTop = at ?? now.scrollHeight;
        now.closest('details').ontoggle = (e) => { openLog = e.target.open; if (openLog) now.scrollTop = now.scrollHeight; };
      }
    }
    const sbx = $('#agy-sbx', root);  // réglage d'AppArmor : sans intérêt tant qu'Antigravity ne démarre pas
    if (sbx) sbx.hidden = !!st.agents.find((x) => x.id === 'antigravity')?.account.cpu;
    for (const el of $$('[data-su-pill]', root)) {
      const a = st.agents.find((x) => x.id === el.dataset.suPill);
      el.innerHTML = !a?.installed || a.account.on !== false ? '' : a.account.cpu ? `<span class="pill sm err">${t('Ne démarre pas')}</span>` : `<span class="pill sm warn">${t('À connecter')}</span>`;
    }
    root.dispatchEvent(new CustomEvent('setup', { detail: st }));
  };
  const load = async (recheck = false) => {
    try { st = await api('GET', `/api/setup${recheck ? '?recheck=1' : ''}`); } catch (e) { fail(e); return; }
    draw();
    if (st.job?.state === 'running') follow();
  };
  const changed = async () => { refreshOverview(); await Promise.all([loadAgents(true).catch(() => {}), load(true)]); draw(); loadUsages(); if (done && here()) done(st); };
  const follow = () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      if (!here()) return;
      try { st.job = (await api('GET', '/api/setup/job')).job; } catch (e) { if (e.status === 401) return; follow(); return; }
      draw();
      if (st.job?.state === 'running') { follow(); return; }
      if (st.job?.state === 'done' && !st.job.tool) {
        const { kind, name } = st.job;
        await api('DELETE', '/api/setup/job').catch(() => {});
        await changed();
        const box = BOXES[kind], works = !!(box && agentDef(box.agent)?.sandbox?.ok);
        toast(!box ? t('{name} est installé', { name }) : works ? box.ok() : box.no(), !!box && !works);
        const a = here() && st.agents.find((x) => x.id === kind);
        if (a?.installed && !a.account.on && !a.account.cpu) signIn(a);  // la suite logique : relier le compte
      } else await changed();
    }, 1500);
  };
  const start = async (kind, body = {}) => { openLog = false; const r = await api('POST', '/api/setup/job', { kind, ...body }); st.job = r.job; draw(); follow(); };
  const accountDialog = (tool, kind, onSave) => formDialog(`<h2>${kind === tool ? t('Installer {name}', { name: TOOL[tool] }) : t('Ton compte {name}', { name: TOOL[tool] })}</h2>
      <p class="muted">${t('Choisis le compte qui te servira à te connecter à {name}. BlinkerCode ne garde pas ce mot de passe.', { name: TOOL[tool] })}</p>
      <label class="field"><span>${t('Adresse e-mail')}</span><input name="email" type="email" autocomplete="email" required maxlength="200"></label>
      <label class="field"><span>${t('Mot de passe')}</span><input name="password" type="password" autocomplete="new-password" required minlength="8" maxlength="200"><span class="hint">${t('8 caractères au moins, avec une majuscule, une minuscule, un chiffre et un symbole.')}</span></label>
      <label class="field"><span>${t('Encore une fois')}</span><input name="again" type="password" autocomplete="new-password" required></label>
      ${kind === tool ? `<p class="hint">${t('Le script officiel de {name} installe aussi Docker s’il manque, et utilise les ports 80, 443 et {port}.', { name: TOOL[tool], port: tool === 'coolify' ? 8000 : 3000 })} ${t('Sa page de connexion sera ouverte à tout le réseau de ce serveur, et à Internet si le serveur y est directement.')}</p>` : ''}`,
  async (f) => {
    if (f.password.value !== f.again.value) throw new Error(t('Les deux mots de passe sont différents'));
    await onSave({ email: f.email.value.trim(), password: f.password.value });
  }, kind === tool ? t('Installer') : t('Continuer'));
  // Connecté : la carte le dit tout de suite, sans attendre que les autres IA aient répondu
  const signIn = (a) => loginDialog(a, changed, (account) => {
    const x = st?.agents.find((y) => y.id === a.id);
    if (x && account) { x.account = account; draw(); }
    loadUsages();
  });

  load();
  return {
    'su-install': async (el) => {
      const kind = el.dataset.kind, tool = TOOL[kind] && kind;
      if (tool) { accountDialog(tool, kind, (acc) => start(kind, acc)); return; }
      el.disabled = true;
      try { await start(kind); } catch (e) { fail(e); el.disabled = false; }
    },
    'su-account': () => accountDialog('coolify', 'coolify-account', (acc) => start('coolify-account', acc)),
    'su-link': async (el) => {
      const link = async (acc) => { st.job = (await api('POST', '/api/setup/link', acc)).job; await changed(); };
      if (el.dataset.tool === 'dokploy') { accountDialog('dokploy', 'link', link); return; }
      el.disabled = true;
      try { await link({}); } catch (e) { fail(e); el.disabled = false; }
    },
    'su-key': async (el) => {
      const tool = el.dataset.tool, inp = $(`[data-key="${tool}"]`, root), key = inp.value.trim();
      if (!key) { inp.focus(); return; }
      el.disabled = true;
      try {
        await api('POST', '/api/setup/key', { tool, key });
        inp.value = '';
        inp.blur();
        toast(t('{name} relié à BlinkerCode', { name: TOOL[tool] }));
        await changed();
      } catch (e) { fail(e); el.disabled = false; }
    },
    'su-dismiss': async () => { try { await api('DELETE', '/api/setup/job'); st.job = null; draw(); } catch (e) { fail(e); } },
    'su-admin': () => terminalDialog('admin', t('Autoriser les installations système'), changed),
    'su-admin-off': async () => {
      if (!await confirmBox(t('Retirer l’autorisation ?'), t('BlinkerCode ne pourra plus installer Coolify, Dokploy ni corriger les bacs à sable de Codex et d’Antigravity. Ce qui est déjà installé ne change pas.'), t('Retirer'))) return;
      try { st.admin = (await api('DELETE', '/api/setup/admin')).admin; draw(); toast(t('Autorisation retirée')); } catch (e) { fail(e); }
    },
    'su-recheck': async (el) => { el.disabled = true; await load(true); if (el.isConnected) el.disabled = false; },
    'su-login': (el) => signIn(st.agents.find((x) => x.id === el.dataset.agent)),
    'su-logout': async (el) => {
      const a = st.agents.find((x) => x.id === el.dataset.agent);
      if (!await confirmBox(t('Déconnecter {agent} ?', { agent: a.label }), t('Ses conversations restent sur le serveur. Il faudra te reconnecter pour t’en servir.'), t('Déconnecter'))) return;
      el.disabled = true;
      try { await api('POST', `/api/setup/logout/${a.id}`); await changed(); } catch (e) { fail(e); el.disabled = false; }
    },
  };
}

const BOXES = {
  'codex-sandbox': { agent: 'codex', ok: () => t('Bac à sable de Codex opérationnel.'), no: () => t('Le bac à sable de Codex ne démarre toujours pas.') },
  'antigravity-sandbox': { agent: 'antigravity', ok: () => t('Mode Automatique d’Antigravity disponible.'), no: () => t('Le mode Automatique d’Antigravity n’est toujours pas disponible.') },
};

/* IA installée que le processeur du serveur ne sait pas exécuter (« Illegal instruction ») */
const noCpu = (a) => `<b>${a.installed ? t('{agent} est bien installé, mais le processeur de ce serveur ne peut pas le lancer.', { agent: esc(a.label) }) : t('Le processeur de ce serveur ne peut pas lancer {agent}.', { agent: esc(a.label) })}</b>
  ${a.cpu?.vm === false ? `<span>${t('Ce processeur est trop ancien pour cette IA. Les autres IA peuvent marcher.')}</span>` : `<span>${t('Cette machine virtuelle cache une partie du vrai processeur. Ça se règle en trois clics dans la page de Proxmox, sans commande :')}</span>
  <ol class="su-guide"><li>${t('{a} : arrête la machine.', { a: '<b>Shutdown</b>' })}</li><li>${t('{a} : choisis {b}.', { a: '<b>Hardware › Processors › Type</b>', b: '<b>host</b>' })}</li><li>${t('{a} : redémarre-la, puis reviens ici.', { a: '<b>Start</b>' })}</li></ol>
  <span class="small">${t('Avec un autre outil, cherche le type de processeur « host » ou « host-passthrough ».')}</span>`}`;

/* Terminal dans une fenêtre, commande déjà lancée */
async function terminalDialog(kind, title, onClose) {
  let name;
  try { name = (await api('POST', '/api/setup/terminal', { kind })).name; } catch (e) { fail(e); return; }
  const d = document.createElement('dialog');
  d.className = 'startdlg su-term';
  d.innerHTML = `<div class="stack"><h2>${esc(title)}</h2><div class="termbox"></div><div class="row" style="justify-content:flex-end"><button type="button" class="btn primary" data-close>${t('Fermer')}</button></div></div>`;
  document.body.append(d);
  let stop = null;
  $('[data-close]', d).onclick = () => d.close();
  d.addEventListener('close', () => { stop?.(); d.remove(); onClose(); });
  d.showModal();
  stop = await mountTerminal($('.termbox', d), 'session', null, { name });
}

/* Connexion d'une IA : on ouvre sa page officielle, puis un code passe dans un sens ou dans l'autre */
function loginDialog(a, changed, onDone) {
  const d = document.createElement('dialog');
  d.className = 'startdlg su-login';
  document.body.append(d);
  const url = `/api/setup/login/${a.id}`, began = Date.now();
  let s = { state: 'starting' }, key = '', timer = null, over = false;
  const foot = (html = '') => `<div class="row su-foot">${html}<span class="grow"></span><button type="button" class="btn ghost" data-close>${t('Annuler')}</button></div>`;
  const wait = (text) => `<div class="gw-state" role="status"><span class="spin"></span><span>${text}</span></div>`;
  const page = (label) => `<a class="btn primary" href="${esc(s.url)}" target="_blank" rel="noopener">${ic('external', 18, 2)}${label}</a>`;
  const body = () => {
    if (s.state === 'done') {
      return `<div class="su-ok">${ic('check', 28, 2.4)}<b>${t('{agent} est prêt', { agent: a.label })}</b>${s.account?.who ? `<span class="muted">${esc(s.account.who)}</span>` : ''}</div>
        <div class="row su-foot"><span class="grow"></span><button type="button" class="btn primary" data-close>${t('Terminer')}</button></div>`;
    }
    if (s.cpu) return `<div class="notice err stack" style="gap:8px">${noCpu(a)}</div><div class="row su-foot"><span class="grow"></span><button type="button" class="btn primary" data-close>${t('Fermer')}</button></div>`;
    if (s.state === 'failed' || s.state === 'off') {
      return `<div class="notice err">${t('La connexion n’a pas marché.')}${s.error ? `<br><span class="small">${esc(s.error)}</span>` : ''}</div>
        <div class="row su-foot"><button type="button" class="btn ghost" data-term>${t('Utiliser le terminal')}</button><span class="grow"></span><button type="button" class="btn ghost" data-close>${t('Annuler')}</button><button type="button" class="btn primary" data-again>${t('Réessayer')}</button></div>`;
    }
    if (s.state === 'checking') return `${wait(t('Vérification…'))}${foot()}`;
    if (s.state !== 'open' || !webUrl(s.url)) return `${wait(t('Préparation de la connexion…'))}${foot(Date.now() - began > 20000 ? `<button type="button" class="btn ghost" data-term>${t('Utiliser le terminal')}</button>` : '')}`;
    if (s.kind === 'device') {
      return `<ol class="su-steps"><li><span>${t('Copie ce code :')}</span><div class="su-code"><code>${esc(s.code)}</code><button type="button" class="btn icon" data-copy aria-label="${t('Copier')}">${ic('copy', 18, 2)}</button></div></li>
        <li><span>${t('Ouvre la page, connecte-toi, puis colle le code.')}</span>${page(t('Ouvrir la page de connexion'))}</li></ol>${wait(t('En attente de ta validation. Cette fenêtre se met à jour toute seule.'))}${foot()}`;
    }
    return `<ol class="su-steps"><li><span>${t('Ouvre la page et accepte avec {account}.', { account: ACCOUNT()[a.id] })}</span>${page(t('Ouvrir la page de connexion'))}</li>
      <li><span>${t('Colle ici le code affiché à la fin.')}</span><form class="su-key"><input name="code" class="mono" autocomplete="off" autocapitalize="off" spellcheck="false" aria-label="${t('Code de connexion')}" placeholder="${t('Code de connexion')}"><button class="btn primary">${t('Valider')}</button></form></li></ol>${foot()}`;
  };
  const draw = () => {
    const k = `${s.state}|${s.url}|${s.code}|${s.state === 'starting' && Date.now() - began > 20000}`;
    if (k === key) return;  // le code en cours de saisie reste
    key = k;
    if (s.state === 'done') onDone(s.account);
    d.innerHTML = `<div class="stack"><h2 class="su-h">${agentLogo(a.id, 26)}${t('Connecter {agent}', { agent: a.label })}</h2>${body()}</div>`;
    for (const b of $$('[data-close]', d)) b.onclick = () => d.close();
    const term = $('[data-term]', d), again = $('[data-again]', d), copy = $('[data-copy]', d), f = $('form', d);
    if (term) term.onclick = () => { d.close(); terminalDialog(a.id, t('Connecter {agent}', { agent: a.label }), changed); };
    if (again) again.onclick = begin;
    if (copy) copy.onclick = () => copyText(s.code, t('Code copié'));
    if (f) {
      f.onsubmit = async (e) => {
        e.preventDefault();
        const code = f.code.value.trim();
        if (!code) { f.code.focus(); return; }
        $('button', f).disabled = true;
        try { s = await api('PUT', url, { code }); draw(); poll(); } catch (err) { fail(err); $('button', f).disabled = false; }
      };
    }
  };
  const poll = () => {
    clearTimeout(timer);
    if (over || ['done', 'failed', 'off'].includes(s.state)) return;
    timer = setTimeout(async () => {
      if (over) return;
      try { s = await api('GET', url); } catch (e) { if (e.status === 401) { d.close(); return; } }
      draw();
      poll();
    }, s.state === 'checking' ? 700 : 1500);
  };
  const begin = async () => {
    s = { state: 'starting' };
    draw();
    try { s = await api('POST', url); } catch (e) { s = { state: 'failed', error: e.message }; }
    draw();
    poll();
  };
  d.addEventListener('close', () => {
    over = true;
    clearTimeout(timer);
    d.remove();
    if (s.state === 'done') changed(); else api('DELETE', url).catch(() => {});
  });
  draw();
  d.showModal();
  begin();
}
