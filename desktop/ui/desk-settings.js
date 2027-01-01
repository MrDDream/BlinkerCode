// Compte (pseudo, photo) et réglages de l'application sur ce PC. Ceux du serveur restent dans son interface web.
import { LANG, setLang, t } from '../i18n.js';
import { esc } from '../load.js';
import { $, api, applyTheme, fail, ic, isStale, onLeave, routeGen, themePref, toast } from './core.js';
import { app } from './desk.js';
import { account, drawMe, loadMe, setAccount, signOut } from './desk-account.js';
import { homeDialog, sideDialog } from './custom.js';
import { drawPc, loadPc, pcActs } from './desk-pc.js';
import { bind } from './router.js';
import { checkUpdate, drawUpdate } from './desk-update.js';
import { sshActs, sshAsk, sshButtons, sshFields, sshName, sshRead, sshRow } from './desk-ssh.js';
import { formDialog } from './dialogs.js';
import { RIGHT_ICON, RIGHTS } from './devices.js';
import { squareImage } from './shell.js';
import { can, loadRights, rightsList } from './rights.js';

const oled = () => 'oled' in document.documentElement.dataset;
const chosen = (act, v, now, inner) => `<button type="button" class="pick ${act === 'theme' ? 'th' : ''}" data-act="${act}" data-v="${v}" aria-pressed="${v === now}">${inner}<span class="pick-c">${ic('check', 14, 3)}</span></button>`;
const sketch = (k) => `<span class="${k}"><i></i><u><b></b><b></b><em></em></u></span>`;

export async function viewDesk(main) {
  const g = routeGen;
  await Promise.all([account() ? 0 : loadMe(), loadPc()]);
  let s = await app('GET', 'state'); // après une première demande : le chemin est connu
  await loadRights();
  if (isStale(g)) return;
  const rights = s.way === 'desk' ? rightsList() : null;
  main.classList.add('desk-page');
  const profile = () => {
    const m = account();
    return `<h2>${t('Profil')}</h2>
      <div class="me-row"><span class="side-av big" id="me-av"></span>${!m || m.pc ? '' : `<div class="stack" style="gap:8px"><div class="row" style="gap:8px"><button type="button" class="btn" data-act="av-pick">${ic('image', 18, 2)}${t('Choisir une photo')}</button>${m.avatar ? `<button type="button" class="btn ghost" data-act="av-del">${t('Retirer')}</button>` : ''}</div>
        <span class="hint">${t('Recadrée en carré. Visible seulement dans ton BlinkerCode.')}</span></div><input type="file" id="av-file" accept="image/*" hidden>`}</div>
      ${!m || m.pc ? `<div class="notice">${t('Ton serveur ne donne pas encore ton pseudo et ta photo à cette application : mets BlinkerCode à jour. En attendant, elle affiche le nom de ce PC.')}</div>`
        : `<form id="me-form" class="field"><label for="me-name">${t('Pseudo')}</label><div class="row nowrap" style="gap:8px"><input id="me-name" class="grow" maxlength="40" autocomplete="off" value="${esc(m.user)}"><button class="btn primary">${t('Enregistrer')}</button></div>
          <span class="hint">${t('Seulement pour l’affichage : ta connexion ne change pas. Vide : le nom du compte du serveur.')}</span></form>`}
      ${can('settings') ? '' : `<p class="hint">${t('Le mot de passe, la double authentification et les appareils se changent dans l’interface web.')}</p>`}`;
  };
  const drawProfile = () => { $('#set-me').innerHTML = profile(); drawMe(); };
  const draw = () => {
    main.innerHTML = `${can('settings') ? '' : `<header class="page-head"><div class="titles"><h1>${t('Paramètres')}</h1><p class="muted">${t('Ton compte et cette application.')}</p></div></header>`}
      <div class="desk-cols"><div>
        <section class="card desk-set" id="set-me"></section>
        <section class="card desk-set"><h2>${t('Serveur')}</h2>
          <dl class="desk-dl"><dt>${t('Adresse')}</dt><dd class="mono">${esc(s.ssh?.open && s.way === 'desk' ? sshName(s.ssh) : s.server)}</dd><dt>${t('Liaison')}</dt><dd>${s.way === 'desk' ? (s.ssh?.open ? t('Administration par le tunnel SSH, chiffrée') : `${t('Administration directe, chiffrée')}${s.direct ? ` <span class="mono muted">${esc(new URL(s.direct).hostname)}</span>` : ''}`) : t('Passerelle mobile')}</dd><dt>${t('Nom de ce PC')}</dt><dd>${esc(s.name)}</dd>${s.ssh?.stop || (s.ssh && !(s.ssh.open && s.way === 'desk')) ? sshRow(s) : ''}
            ${rights ? `<dt>${t('Droits')}</dt><dd class="desk-rights">${rights.map((r) => `<span title="${esc(RIGHTS()[r]?.[0] || r)}">${ic(RIGHT_ICON[r] || 'check', 18, 2)}</span>`).join('')}</dd>` : ''}</dl>
          ${s.way === 'desk' ? '' : `<p class="hint">${s.desk ? t('Hors de ton réseau et de ton VPN : ce PC a les droits d’un téléphone. L’administration revient toute seule une fois sur place.') : t('Ce PC a les droits d’un téléphone. Pour qu’il règle le serveur, ouvre un terminal ou modifie les fichiers : dans l’interface web, {path}, clique sur le bouclier de ce PC et choisis ses droits. Il les reçoit tout seul.', { path: `<b>${t('Mon compte')} › ${t('Appareils')}</b>` })}</p>`}
          <div class="row" style="gap:8px">${s.desk ? '' : `<button type="button" class="btn" data-act="desk-link">${ic('shield', 18, 2)}${t('J’ai un lien d’administration')}</button>`}${sshButtons(s)}<button type="button" class="btn danger" data-act="unpair">${ic('logout', 18, 2)}${t('Se déconnecter')}</button></div></section>
        <section class="card desk-set" id="set-pc"></section>
      </div><div>
        <section class="card desk-set"><h2>${t('Affichage')}</h2>
          <div class="field"><span>${t('Thème')}</span><div class="picks" role="group" aria-label="${t('Thème')}">${[['auto', t('Automatique')], ['light', t('Clair')], ['dark', t('Sombre')], ['oled', t('Noir')]].map(([v, l]) => chosen('theme', v, oled() && themePref === 'dark' ? 'oled' : themePref, `<span class="thp ${v}" aria-hidden="true">${v === 'auto' ? sketch('light') + sketch('dark') : sketch(v === 'oled' ? 'dark oled' : v)}</span><span class="pick-t"><b>${l}</b></span>`)).join('')}</div></div>
          <div class="field"><span>${t('Langue')}</span><div class="picks" role="group" aria-label="${t('Langue')}">${[['fr', 'Français'], ['en', 'English']].map(([v, l]) => chosen('lang', v, LANG, `<span class="lgc" aria-hidden="true">${v.toUpperCase()}</span><span class="pick-t"><b>${l}</b></span>`)).join('')}</div></div>
          <div class="field"><span>${t('Présentation')}</span><div class="row" style="gap:8px"><button type="button" class="btn" data-act="side">${ic('columns', 18, 2)}${t('Personnaliser la barre latérale')}</button> <button type="button" class="btn" data-act="home">${ic('home', 18, 2)}${t('Personnaliser l’accueil')}</button></div></div></section>
        <section class="card desk-set"><div class="desk-line"><h2>${t('À propos')}</h2><span class="muted">BlinkerCode ${esc(s.version)}</span></div>
          <div id="set-update"></div>
          ${s.keyring === 'file' ? `<p class="hint">${t('Aucun trousseau de clés sur ce PC : la clé de BlinkerCode est dans un fichier que seul ton compte peut lire.')}</p>` : ''}
          <p class="hint">${t('Le diagnostic contient les versions et la dernière erreur de connexion. Ni adresse, ni contenu.')}</p>
          <div><button type="button" class="btn" data-act="diag">${ic('copy', 18, 2)}${t('Copier le diagnostic')}</button> <button type="button" class="btn ghost" data-act="licences">${ic('file', 18, 2)}${t('Licences des composants')}</button></div></section>
      </div></div>`;
    drawProfile();
    drawPc();
    drawUpdate();
  };
  const onMe = () => { if ($('#set-me') && document.activeElement?.id !== 'me-name') drawProfile(); };
  document.addEventListener('desk-me', onMe);
  const onSsh = async () => { await new Promise((ok) => setTimeout(ok, 1200)); const n = await app('GET', 'state').catch(() => s); if (!isStale(g)) { s = n; draw(); } }; // la liaison repart par le nouveau chemin
  document.addEventListener('desk-ssh', onSsh);
  const leave = new AbortController();
  onLeave(() => { leave.abort(); document.removeEventListener('desk-me', onMe); document.removeEventListener('desk-ssh', onSsh); });
  draw();
  checkUpdate();
  bind(main, {
    theme: (el) => {
      const v = el.dataset.v, dark = v === 'oled';
      if (dark) document.documentElement.dataset.oled = ''; else delete document.documentElement.dataset.oled;
      try { if (dark) localStorage.setItem('blinkercode.oled', '1'); else localStorage.removeItem('blinkercode.oled'); } catch (_) { /* rien */ }
      applyTheme(dark ? 'dark' : v);
      draw();
      $(`[data-act=theme][data-v=${v}]`, main)?.focus();
    },
    lang: (el) => setLang(el.dataset.v),
    diag: async () => {
      try { await app('POST', 'copy', { text: (await app('GET', 'diagnostic')).text }); toast(t('Diagnostic copié')); } catch (e) { fail(e); }
    },
    licences: async () => {
      try {
        const text = (await (await fetch('/ui/licences.txt')).text()).replace(/^#.*\n+/, '');
        const d = formDialog(`<h2>${t('Licences des composants')}</h2><pre class="licences" tabindex="0"></pre>`, () => {}, t('Fermer')).closest('dialog');
        $('.licences', d).textContent = text;
        $('[data-close]', d).remove();
      } catch (e) { fail(e); }
    },
    unpair: signOut,
    'desk-link': () => formDialog(`<h2>${t('Lien d’administration')}</h2>
      <p class="hint">${t('Celui que donne la commande {cmd} sur le serveur, ou {path} dans l’interface web. Il remplace l’association actuelle ; tes projets et conversations ne changent pas.', { cmd: '<span class="mono">blinkercode pair</span>', path: `<b>${t('Appareils')} › ${t('Ajouter')} › ${t('Un PC')}</b>` })}</p>
      <label class="field"><span>${t('Lien d’association')}</span><input name="link" class="mono" required autocomplete="off" spellcheck="false" placeholder="blinkercode://desk?…"></label><details class="ssh-box"><summary>${t('Serveur loué en ligne, sans VPN : passer par SSH')}</summary><div class="stack">${sshFields()}</div></details>`, async (f) => {
      if (!(await app('POST', 'link', { link: f.link.value })).admin) throw new Error(t('Ce lien est celui d’un téléphone. Il faut celui de « Ajouter › Un PC ».'));
      const ssh = f.ssh.value.trim() ? sshRead(f) : null;
      await sshAsk((a) => app('POST', 'pair', { link: f.link.value, name: s.name, ...(ssh && { ssh: { ...ssh, ...a } }) }));
      setTimeout(async () => (await import('./pair.js')).boot(), 0);
    }, t('Associer')),
    ...sshActs,
    side: sideDialog,
    home: homeDialog,
    ...pcActs,
    'av-pick': () => $('#av-file').click(),
    'av-del': async () => { try { setAccount(await api('DELETE', '/api/me/avatar')); toast(t('Photo retirée')); } catch (e) { fail(e); } },
  });
  main.onsubmit = async (e) => {
    e.preventDefault();
    const b = $('#me-form .btn');
    b.disabled = true;
    try { setAccount(await api('PUT', '/api/me', { display_name: $('#me-name').value })); toast(t('Enregistré')); drawProfile(); } catch (err) { fail(err); b.disabled = false; }
  };
  main.addEventListener('change', async (e) => {
    const file = e.target.id === 'av-file' && e.target.files[0];
    if (!file) return;
    let img;
    try { img = await squareImage(file); } catch (_) { toast(t('Cette image ne peut pas être lue. Essaie en JPEG ou PNG.'), true); return; }
    try { setAccount(await api('PUT', '/api/me/avatar', img)); toast(t('Photo enregistrée')); } catch (err) { fail(err); }
  }, { signal: leave.signal });
}
