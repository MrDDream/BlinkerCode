// Page Mon compte.
import { LANG, setLang, t } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, ago, api, applyTheme, ask, confirmBox, enc, every, fail, ic, isStale, routeGen, themePref, toast } from './core.js';
import { setMe, squareImage } from './shell.js';
import { bind } from './router.js';
import { copyText, drawQr } from './menus.js';
import { pageHeader } from './common.js';
import { setSettingsTab } from './settings.js';
import { installApp, installPrompt } from './pwa.js';
import { confirmFields, formDialog } from './dialogs.js';
import { bindPasskeys } from './passkeys.js';
import { homeDialog, sideDialog } from './custom.js';

/* ----------------------------------------------------------------- mon compte */
// Ce qui concerne la personne connectée : mot de passe, double authentification, sessions, appareils.
export async function viewAccount(main, tab = 'profil') {
  const gen = routeGen;
  const s = await api('GET', '/api/settings');
  if (isStale(gen)) return;
  main.innerHTML = `${pageHeader(t('Mon compte'), t('Ton profil, ta connexion et tes appareils. Le reste est dans les {link}.', { link: `<a href="#/parametres">${t('Paramètres du serveur')}</a>` }))}
    <div id="settings" class="stack">
      <nav class="stabs" aria-label="${t('Mon compte')}">${[['profil', t('Profil'), 'edit'], ['securite', t('Connexion'), 'shield'], ['appareils', t('Appareils'), 'phone']].map(([id, l, icon]) => `<a href="#/compte/${id}" ${id === tab ? 'aria-current="page"' : ''}>${ic(icon, 22, 2)}${l}</a>`).join('')}</nav>
      <div class="spanes">${tab === 'profil' ? `
        <form class="card form-section" id="me-form"><h2>${t('Profil')}</h2>
          <div class="me-row"><span class="side-av big" id="me-av"></span><div class="stack" style="gap:8px"><div class="row" style="gap:8px">
            <button type="button" class="btn" data-act="av-pick">${ic('image', 18, 2)}${t('Choisir une photo')}</button><button type="button" class="btn ghost" data-act="av-del" id="av-del" ${s.avatar ? '' : 'hidden'}>${t('Retirer')}</button></div>
            <span class="hint">${t('Recadrée en carré. Visible seulement dans ton BlinkerCode.')}</span></div>
            <input type="file" id="av-file" accept="image/*" hidden></div>
          <div class="fgrid"><label class="field"><span>${t('Pseudo')}</span><div class="row nowrap" style="gap:8px"><input name="display_name" class="grow" maxlength="40" autocomplete="nickname" value="${esc(s.display_name || '')}" placeholder="${esc(s.system_user || '')}"><button class="btn primary">${t('Enregistrer')}</button></div>
            <span class="hint">${t('Seulement pour l’affichage : ta connexion ne change pas. Vide : le nom du compte du serveur.')}</span></label></div></form>
        <section class="card form-section"><h2>${t('Affichage')}</h2>
          <div class="field"><span>${t('Thème')}</span><div class="picks" role="group" aria-label="${t('Thème')}">${[['auto', t('Automatique'), t('Suit ton appareil')], ['light', t('Clair'), ''], ['dark', t('Sombre'), '']].map(([id, l, h]) => `<button type="button" class="pick th" data-act="theme" data-v="${id}" aria-pressed="${id === themePref}">
            <span class="thp ${id}" aria-hidden="true">${(id === 'auto' ? ['light', 'dark'] : [id]).map((k) => `<span class="${k}"><i></i><u><b></b><b></b><em></em></u></span>`).join('')}</span><span class="pick-t"><b>${l}</b>${h ? `<small>${h}</small>` : ''}</span><span class="pick-c">${ic('check', 14, 3)}</span></button>`).join('')}</div></div>
          <div class="field"><span>${t('Présentation')}</span><div class="row" style="gap:8px"><button type="button" class="btn" data-act="custom-side">${ic('columns', 18, 2)}${t('Personnaliser la barre latérale')}</button><button type="button" class="btn" data-act="custom-home">${ic('grid', 18, 2)}${t('Personnaliser l’accueil')}</button></div></div>
          <div class="field"><span>${t('Langue')}</span><div class="picks" role="group" aria-label="${t('Langue')}">${[['fr', 'Français', 'FR'], ['en', 'English', 'EN']].map(([id, l, c]) => `<button type="button" class="pick" lang="${id}" data-act="lang" data-v="${id}" aria-pressed="${id === LANG}"><span class="lgc" aria-hidden="true">${c}</span><span class="pick-t"><b>${l}</b></span><span class="pick-c">${ic('check', 14, 3)}</span></button>`).join('')}</div></div></section>` : tab === 'appareils' ? `
        <section class="card form-section"><div class="card-head"><h2>${t('Appareils mobiles')}</h2><button type="button" class="btn primary" data-act="dev-pair" id="dev-add" hidden>${ic('plus', 18, 2)}${t('Ajouter un appareil')}</button></div>
          <div class="stack" id="devices"><div class="skeleton"><span class="spin"></span></div></div></section>
        <section class="card form-section"><h2>${t('Application web')}</h2><div id="pwa-box" class="pwa-box"></div></section>` : `
        <form class="card form-section" id="pwd-form">
        <h2>${t('Mot de passe')}${s.oidc?.only ? ` <span class="pill">${t('Inactif : OIDC seul')}</span>` : ''}</h2>
        ${s.password_from_env ? `<p class="muted">${t('Le mot de passe est défini par la variable BLINKERCODE_PASSWORD.')}</p>` : `
        <div class="fgrid">
          <label class="field"><span>${t('Mot de passe actuel')}</span><input name="current_password" type="password" autocomplete="current-password"></label>
          <label class="field"><span>${t('Nouveau mot de passe')}</span><input name="new_password" type="password" autocomplete="new-password" minlength="8"></label>
        </div><div class="row"><p class="hint grow">${t('Changer le mot de passe déconnecte tous les autres appareils.')}</p><button class="btn primary">${t('Changer le mot de passe')}</button></div>`}</form>
        <section class="card form-section tfa" id="tfa"></section>
        <section class="card form-section" id="pkeys"></section>
        <section class="card form-section"><h2>${t('Sessions ouvertes')}</h2>
        <div class="row"><p class="hint grow">${t('Sessions : 7 jours sans utilisation, renouvelées à l’usage. Un appareil perdu ou un doute : déconnecte tout, celui-ci reste connecté.')}</p>
          <button type="button" class="btn" data-act="logout-all">${ic('logout', 18, 2)}${t('Déconnecter tous les appareils')}</button></div></section>`}
      </div>
    </div>`;
  if (tab === 'profil') {
    setMe(s.display_name || s.system_user, s.avatar);
    $('#me-form').onsubmit = async (e) => {
      e.preventDefault();
      const f = e.target;
      try {
        const r = await api('PUT', '/api/settings', { display_name: f.display_name.value }) || {};
        const n = r.display_name ?? f.display_name.value.trim();
        f.display_name.value = n;
        setMe(n || s.system_user, window.__avatar);
        toast(t('Enregistré'));
      } catch (err) { fail(err); }
    };
    $('#av-file').onchange = async (e) => {
      const file = e.target.files[0];
      e.target.value = '';
      if (!file) return;
      let img;
      try { img = await squareImage(file); } catch (_) { toast(t('Cette image ne peut pas être lue. Essaie en JPEG ou PNG.'), true); return; }
      try { setMe('', (await api('PUT', '/api/me/avatar', img)).avatar); if ($('#av-del')) $('#av-del').hidden = false; toast(t('Photo enregistrée')); } catch (err) { fail(err); }
    };
  }
  if ($('#pwd-form')) $('#pwd-form').onsubmit = async (e) => {
    e.preventDefault();
    const f = e.target;
    if (!f.new_password?.value) { f.new_password?.focus(); return; }
    try { await api('PUT', '/api/settings', { new_password: f.new_password.value, current_password: f.current_password.value }); f.reset(); toast(t('Mot de passe changé')); } catch (err) { fail(err); }
  };
  // Appareils mobiles : passerelle, ajout par QR code, validation, révocation
  let dev = null, pairing = null;
  const drawDevices = () => {
    const box = $('#devices');
    if (!box || !dev) return;
    if (pairing && !dev.pairing) pairing = null;
    const waiting = dev.devices.filter((d) => d.status === 'pending');
    box.innerHTML = `${dev.enabled ? '' : `<div class="notice row" style="justify-content:space-between"><span>${t('L’accès mobile est désactivé sur ce serveur.')}</span><a class="btn" href="#/parametres" data-act="to-mobile">${t('Ouvrir les paramètres')}</a></div>`}
      ${waiting.map((d) => `<div class="notice warn stack" style="gap:10px"><b>${t('{name} demande l’accès', { name: esc(d.name) })}</b>
        <span>${t('{model}, depuis {ip}. Compare ce code avec celui affiché sur le téléphone :', { model: esc(d.model || 'Android'), ip: esc(d.ip) })}</span>
        <span class="mono" style="font-size:28px;letter-spacing:4px">${esc(d.code.slice(0, 3))} ${esc(d.code.slice(3))}</span>
        <div class="row" style="gap:8px"><button type="button" class="btn" data-act="dev-refuse" data-id="${esc(d.id)}">${t('Refuser')}</button><button type="button" class="btn primary" data-act="dev-ok" data-id="${esc(d.id)}">${t('Le code est identique : valider')}</button></div></div>`).join('')}
      ${pairing ? `<div class="tfa-setup"><div class="qr" id="dev-qr" role="img" aria-label="${t('QR code à scanner avec le téléphone')}"></div>
        <div class="stack" style="gap:12px;min-width:0"><p class="small" style="margin:0">${t('Installe l’application, puis scanne ce code avec l’appareil photo du téléphone. Il est valable 5 minutes et ne sert qu’une fois.')}</p>
          ${/Android/i.test(navigator.userAgent) ? `<p class="small muted" style="margin:0">${t('L’application est sur ce téléphone ? Pas besoin de scanner :')}</p><div class="row"><a class="btn primary" href="${esc(pairing)}">${ic('phone', 18, 2)}${t('Ouvrir dans l’application')}</a></div>` : ''}
          <div class="row" style="gap:8px"><button type="button" class="btn" data-act="dev-copy">${ic('copy', 18, 2)}${t('Copier le lien')}</button><button type="button" class="btn ghost" data-act="dev-cancel">${t('Annuler')}</button></div></div></div>` : ''}
      ${dev.enabled && !dev.devices.some((d) => d.status === 'active') && !waiting.length && !pairing ? `<div class="empty">${t('Aucun appareil. Ajoute ton téléphone avec un QR code.')}</div>` : ''}
      ${dev.devices.filter((d) => d.status === 'active').map((d) => `<div class="list-row" style="flex-wrap:wrap;padding-inline:0"><span class="lead" aria-hidden="true">${ic('phone', 20, 2)}</span><div class="two" style="flex:1 1 200px"><span>${esc(d.name)}</span><span class="sub">${esc(d.model || 'Android')} · ${d.seen ? t('vu {when} depuis {ip}', { when: ago(d.seen), ip: esc(d.ip) }) : t('jamais connecté')}</span></div>
        <div class="row nowrap" style="gap:8px"><button type="button" class="btn sm ghost" data-act="dev-name" data-id="${esc(d.id)}" data-name="${esc(d.name)}">${t('Renommer')}</button><button type="button" class="btn sm danger" data-act="dev-revoke" data-id="${esc(d.id)}" data-name="${esc(d.name)}">${t('Révoquer')}</button></div></div>`).join('')}`;
    $('#dev-add').hidden = !dev.enabled || !!pairing;
    if (pairing) drawQr($('#dev-qr'), pairing);
  };
  const loadDevices = async () => {
    try {
      const n = await api('GET', '/api/devices');
      if (dev && JSON.stringify({ ...n, pairing: !!n.pairing }) === JSON.stringify({ ...dev, pairing: !!dev.pairing })) return;
      dev = n;
      drawDevices();
    } catch (_) { /* prochain passage */ }
  };
  if (tab === 'appareils') loadDevices();
  every(3000, () => { if (tab === 'appareils') loadDevices(); });
  const devAct = async (method, path, body) => { try { dev = await api(method, path, body); drawDevices(); } catch (e) { fail(e); } };
  /* --- double authentification --- */
  let tfa = s.totp || { enabled: false, recovery_left: 0 };
  const recoveryBox = (codes) => `<div class="stack" style="gap:10px"><div class="notice warn">${t('{strong} : ils ne seront plus affichés. Chacun permet une connexion si tu n’as plus ton téléphone.', { strong: `<b>${t('Note ces codes de secours maintenant')}</b>` })}</div>
    <div class="codes mono">${codes.map((c) => `<span>${esc(c)}</span>`).join('')}</div>
    <div class="row" style="gap:8px"><button type="button" class="btn" data-act="tfa-copy" data-codes="${esc(codes.join('\n'))}">${ic('copy', 18, 2)}${t('Copier les codes')}</button><button type="button" class="btn primary" data-act="tfa-done">${t('J’ai noté mes codes')}</button></div></div>`;
  const drawTfa = (mode = '', extra = null) => {
    const box = $('#tfa');
    if (!box) return;
    const head = `<h2 class="row" style="gap:10px">${t('Double authentification')} ${tfa.enabled ? `<span class="pill ok"><span class="dot"></span>${t('Activée')}</span>` : `<span class="pill">${t('Désactivée')}</span>`}</h2>`;
    if (mode === 'setup') {
      box.innerHTML = `${head}
        <div class="tfa-setup">
          <div class="qr" id="tfa-qr" role="img" aria-label="${t('QR code à scanner avec l’application d’authentification')}"></div>
          <div class="stack" style="gap:12px;min-width:0">
            <p class="small" style="margin:0"><b>1.</b> ${t('Dans Google Authenticator, Aegis, 2FAS ou Bitwarden, ajoute un compte en scannant ce QR code.')}</p>
            <div class="stack" style="gap:4px"><span class="small muted">${t('Ou saisis cette clé à la main :')}</span>
              <div class="row nowrap" style="gap:8px"><div class="pathbox grow" style="letter-spacing:1px">${esc(extra.secret.match(/.{1,4}/g).join(' '))}</div><button type="button" class="btn icon" data-act="tfa-copy" data-codes="${esc(extra.secret)}" aria-label="${t('Copier la clé')}">${ic('copy', 18)}</button></div></div>
            <p class="small" style="margin:0"><b>2.</b> ${t('Tape le code à 6 chiffres affiché par l’app.')}</p>
            <div class="row" style="gap:8px;align-items:flex-end"><label class="field" style="width:180px"><span class="sr">${t('Code')}</span><input id="tfa-code" class="mono" inputmode="numeric" autocomplete="one-time-code" placeholder="123 456" maxlength="7"></label>
              <button type="button" class="btn primary" data-act="tfa-enable">${t('Vérifier et activer')}</button><button type="button" class="btn ghost" data-act="tfa-cancel">${t('Annuler')}</button></div>
          </div></div>`;
      drawQr($('#tfa-qr'), extra.uri);
      const inp = $('#tfa-code');
      inp.focus();
      inp.onkeydown = (ev) => { if (ev.key === 'Enter') { ev.preventDefault(); $('[data-act=tfa-enable]').click(); } };
      return;
    }
    if (mode === 'codes') { box.innerHTML = head + recoveryBox(extra); return; }
    box.innerHTML = head + (tfa.enabled
      ? `<p class="small muted" style="margin:0">${t('Chaque connexion demande le code de ton application d’authentification. Codes de secours restants : {n}.', { n: `<b>${tfa.recovery_left}</b>` })}</p>
        <div class="row" style="gap:8px"><button type="button" class="btn" data-act="tfa-recovery">${ic('refresh', 18, 2)}${t('Nouveaux codes de secours')}</button><button type="button" class="btn danger" data-act="tfa-disable">${t('Désactiver')}</button></div>`
      : `<p class="small muted" style="margin:0">${t('En plus du mot de passe, chaque connexion demandera un code à 6 chiffres donné par une application comme Google Authenticator, Aegis, 2FAS ou Bitwarden.')}</p>
        <div><button type="button" class="btn tonal" data-act="tfa-setup">${ic('shield', 18, 2)}${t('Activer la double authentification')}</button></div>`);
  };
  drawTfa();
  if ($('#pkeys')) bindPasskeys($('#pkeys'), () => tfa.enabled);
  /* --- application installable (PWA) --- */
  const drawPwa = () => {
    const box = $('#pwa-box');
    if (!box) return;
    const standalone = matchMedia('(display-mode: standalone)').matches || navigator.standalone;
    box.innerHTML = `<img src="/icone-192.png" alt="" width="48" height="48"><div class="stack" style="gap:4px;min-width:0;flex:1">
      ${standalone ? `<b>${t('BlinkerCode est ouvert comme application')}</b><span class="small muted">${t('Icône sur l’écran d’accueil, fenêtre à part, interface gardée en cache.')}</span>`
        : installPrompt ? `<b>${t('Installer BlinkerCode')}</b><span class="small muted">${t('Une icône sur l’écran d’accueil ou dans le menu des applications, une fenêtre à part, une page claire si le serveur est injoignable.')}</span>`
          : window.isSecureContext ? `<b>${t('Installation proposée par le navigateur')}</b><span class="small muted">${t('Sur Chrome et Edge : menu ⋮ › Installer BlinkerCode. Sur iPhone : Partager › Sur l’écran d’accueil.')}</span>`
            : `<b>${t('Installation : il faut une adresse en HTTPS')}</b><span class="small muted">${t('Les navigateurs n’installent une application web qu’en HTTPS. Ouvre BlinkerCode par un nom de domaine (Sécurité › Accès réseau) ou par le HTTPS de NetBird ou Tailscale. En HTTP, « Sur l’écran d’accueil » ajoute seulement un raccourci.')}</span>`}</div>
      ${installPrompt && !standalone ? `<button type="button" class="btn primary" data-act="pwa-install">${ic('download', 18, 2)}${t('Installer')}</button>` : ''}`;
  };
  drawPwa();
  bind(main, {
    'custom-side': sideDialog,
    'custom-home': homeDialog,
    'tfa-setup': () => formDialog(`<h2>${t('Activer la double authentification')}</h2>${confirmFields(false)}`, async (f) => {
      drawTfa('setup', await api('POST', '/api/2fa/setup', { password: f.password.value }));
    }, t('Continuer')),
    'tfa-cancel': () => drawTfa(),
    'tfa-enable': async (el) => {
      const code = $('#tfa-code').value.trim();
      if (!code) { $('#tfa-code').focus(); return; }
      el.disabled = true;
      try {
        const r = await api('POST', '/api/2fa/enable', { code });
        tfa = { enabled: true, recovery_left: r.recovery.length };
        toast(t('Double authentification activée'));
        drawTfa('codes', r.recovery);
      } catch (e) { fail(e); el.disabled = false; $('#tfa-code').select(); }
    },
    'tfa-copy': (el) => copyText(el.dataset.codes, t('Copié')),
    'tfa-done': () => drawTfa(),
    'tfa-recovery': async () => {
      const code = await ask({ title: t('Nouveaux codes de secours'), text: t('Les anciens codes ne marcheront plus.'), label: t('Code de l’application'), placeholder: '123 456', inputmode: 'numeric', okLabel: t('Générer') });
      if (!code) return;
      try { const r = await api('POST', '/api/2fa/recovery', { code }); tfa.recovery_left = r.recovery.length; drawTfa('codes', r.recovery); } catch (e) { fail(e); }
    },
    'tfa-disable': async () => {
      const password = await ask({ title: t('Désactiver la double authentification'), label: t('Mot de passe'), type: 'password', okLabel: t('Suivant') });
      if (!password) return;
      const code = await ask({ title: t('Désactiver la double authentification'), label: t('Code de l’application ou code de secours'), placeholder: '123 456', okLabel: t('Désactiver'), danger: true });
      if (!code) return;
      try { tfa = await api('POST', '/api/2fa/disable', { password, code }); toast(t('Double authentification désactivée')); drawTfa(); } catch (e) { fail(e); }
    },
    'dev-pair': async () => { try { pairing = (await api('POST', '/api/devices/pair', {})).link; dev = await api('GET', '/api/devices'); drawDevices(); } catch (e) { fail(e); } },
    'dev-cancel': async () => { pairing = null; try { await api('DELETE', '/api/devices/pair'); } catch (_) { /* expiré */ } drawDevices(); },
    'dev-copy': () => copyText(pairing),
    'dev-ok': (el) => devAct('POST', `/api/devices/${enc(el.dataset.id)}/approve`, {}),
    'dev-refuse': (el) => devAct('POST', `/api/devices/${enc(el.dataset.id)}/refuse`, {}),
    'dev-name': async (el) => { const name = await ask({ title: t('Renommer l’appareil'), label: t('Nom'), value: el.dataset.name }); if (name) devAct('PATCH', `/api/devices/${enc(el.dataset.id)}`, { name }); },
    'dev-revoke': async (el) => { if (await confirmBox(t('Révoquer {name} ?', { name: el.dataset.name }), t('L’appareil perd l’accès tout de suite. Il faudra l’ajouter à nouveau pour s’en servir.'), t('Révoquer'))) devAct('DELETE', `/api/devices/${enc(el.dataset.id)}`); },
    'logout-all': async () => {
      if (!await confirmBox(t('Déconnecter tous les appareils ?'), t('Téléphones, autres navigateurs et applications installées devront se reconnecter. Cet appareil reste connecté.'), t('Déconnecter'))) return;
      try { await api('POST', '/api/logout-all'); toast(t('Tous les autres appareils sont déconnectés')); } catch (e) { fail(e); }
    },
    'pwa-install': async () => { await installApp(); drawPwa(); },
    'av-pick': () => $('#av-file').click(),
    'av-del': async () => { try { await api('DELETE', '/api/me/avatar'); setMe('', 0); $('#av-del').hidden = true; toast(t('Photo retirée')); } catch (e) { fail(e); } },
    theme: (el) => { applyTheme(el.dataset.v); $$('[data-act=theme]', main).forEach((x) => x.setAttribute('aria-pressed', String(x === el))); },
    lang: async (el) => {
      if (el.dataset.v === LANG) return;
      try { await api('PUT', '/api/settings', { language: el.dataset.v }); } catch (_) { /* ignoré : le choix reste dans ce navigateur */ }
      setLang(el.dataset.v);
    },
    'to-mobile': () => { setSettingsTab('mobile'); try { localStorage.setItem('blinkercode.stab', 'mobile'); } catch (_) { /* rien */ } },
  });
}
