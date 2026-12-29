// Assistant de premier lancement : mot de passe, IA, outil de déploiement, accès mobile. Tout peut être passé.
import { t } from '../i18n.js';
import { $, api, fail, ic, isStale, routeGen, toast } from './core.js';
import { agentLogo } from './agents.js';
import { bind } from './router.js';
import { mountGateway } from './gateway.js';
import { mountSetup } from './setup.js';

const AGENTS = () => [
  ['claude', 'Claude Code', t('Par Anthropic. Avec un abonnement Claude.')],
  ['codex', 'Codex', t('Par OpenAI. Avec un compte ChatGPT.')],
  ['antigravity', 'Antigravity', t('Par Google. Avec un compte Google.')],
];
const PAGES = {
  motdepasse: () => [t('Choisis ton mot de passe'), t('Il remplace celui que l’installation a affiché.'), `<form class="stack" id="wl-pw">
      <label class="field"><span>${t('Mot de passe affiché par l’installation')}</span><input name="old" type="password" autocomplete="current-password" required></label>
      <label class="field"><span>${t('Nouveau mot de passe')}</span><input name="new" type="password" autocomplete="new-password" minlength="8" required><span class="hint">${t('8 caractères au moins.')}</span></label>
      <label class="field"><span>${t('Encore une fois')}</span><input name="again" type="password" autocomplete="new-password" required></label></form>`],
  ia: () => [t('Quelle IA veux-tu utiliser ?'), t('Une seule suffit pour commencer. Tu pourras ajouter les autres plus tard.'), `<div class="wl-agents">${AGENTS().map(([id, name, by]) => `<article class="wl-agent">
      <header>${agentLogo(id, 30)}<div><b>${name}</b><span class="hint">${by}</span></div></header><div data-su="${id}"></div></article>`).join('')}</div>`],
  deploiement: () => [t('Mettre tes projets en ligne'), t('Un outil construit et héberge tes applications sur ce serveur. Pas besoin pour programmer : tu peux passer.'), '<div data-su="deploy"></div>'],
  mobile: () => [t('Ton téléphone'), t('Relie l’application Android à ce serveur, sans rien ouvrir sur Internet si tu veux. Tu peux passer et y revenir plus tard.'), '<form class="stack" id="wl-mobile"></form>'],
  fin: () => [t('Tout est prêt'), t('Crée un projet ou importe un dépôt Git, puis parle à ton IA.'), `<div class="row" style="gap:10px"><a class="btn primary" href="#/nouveau" data-act="wl-end">${ic('plus', 18, 2)}${t('Créer un projet')}</a><a class="btn" href="#/" data-act="wl-end">${t('Aller à l’accueil')}</a></div>
      <p class="hint">${t('Tout ceci se retrouve dans {link}.', { link: `<a href="#/parametres">${t('Paramètres')}</a>` })}</p>`],
};
const NAMES = () => ({ motdepasse: t('Mot de passe'), ia: t('IA'), deploiement: t('Déploiement'), mobile: t('Téléphone'), fin: t('Prêt') });

export async function viewWelcome(main, page) {
  const gen = routeGen;
  const st = await api('GET', '/api/setup');
  if (isStale(gen)) return;
  const pages = Object.keys(PAGES).filter((p) => p !== 'motdepasse' || st.initial_password);
  const cur = pages.includes(page) ? page : pages[0], i = pages.indexOf(cur);
  const [title, text, body] = PAGES[cur]();
  const last = cur === 'fin';
  main.innerHTML = `<div class="wl">
    <ol class="wl-nav" aria-label="${t('Étapes')}">${pages.map((p, k) => `<li class="${k < i ? 'past' : ''}"${k === i ? ' aria-current="step"' : ''}><span>${k < i ? ic('check', 14, 3) : k + 1}</span><b>${NAMES()[p]}</b></li>`).join('')}</ol>
    <header><h1 tabindex="-1">${title}</h1><p>${text}</p></header>
    <div class="wl-body">${body}</div>
    ${last ? '' : `<footer class="row">${i ? `<button type="button" class="btn ghost" data-act="wl-go" data-p="${pages[i - 1]}">${t('Retour')}</button>` : ''}<span class="grow"></span>
      ${cur === 'motdepasse' ? `<button type="button" class="btn ghost" data-act="wl-go" data-p="${pages[i + 1]}">${t('Plus tard')}</button>` : ''}<button type="button" class="btn primary" data-act="wl-next">${t('Continuer')}</button></footer>`}</div>`;
  const root = $('.wl', main), go = (p) => { location.hash = `#/bienvenue/${p}`; };
  const next = $('[data-act="wl-next"]', root);
  // « Passer » tant que rien n'est fait à cette étape
  const label = (s) => {
    if (!next || !['ia', 'deploiement'].includes(cur)) return;
    const ok = cur === 'ia' ? s.agents.some((a) => a.installed) : !!s.deploy.provider || !!s.job?.tool;
    next.textContent = ok ? t('Continuer') : t('Passer');
    next.classList.toggle('primary', ok);
  };
  root.addEventListener('setup', (e) => label(e.detail));
  label(st);
  const acts = {
    ...(['ia', 'deploiement'].includes(cur) ? mountSetup(root) : {}),
    ...(cur === 'mobile' ? mountGateway($('#wl-mobile', root)) : {}),
    'wl-go': (el) => go(el.dataset.p),
    'wl-end': () => { api('PUT', '/api/setup', { done: true }).catch(() => {}); },
    'wl-next': async () => {
      if (cur === 'motdepasse') {
        const f = $('#wl-pw');
        if (!f.reportValidity()) return;
        if (f.new.value !== f.again.value) { toast(t('Les deux mots de passe sont différents'), true); f.again.focus(); return; }
        next.disabled = true;
        try { await api('PUT', '/api/settings', { new_password: f.new.value, current_password: f.old.value }); } catch (e) { fail(e); next.disabled = false; return; }
        toast(t('Mot de passe changé'));
        go(pages[1] === 'motdepasse' ? pages[2] : 'ia');
        return;
      }
      go(pages[i + 1]);
    },
  };
  bind(root, acts);
  for (const f of root.querySelectorAll('form')) f.onsubmit = (e) => { e.preventDefault(); if (f.id === 'wl-pw') acts['wl-next'](); };
  if (last && st.first) api('PUT', '/api/setup', { done: true }).catch(() => {});  // vu jusqu'au bout : il ne revient plus
  $('h1', root).focus({ preventScroll: true });
}
