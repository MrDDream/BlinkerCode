// Page de connexion.
import { disconnectLive } from '../live.js';
import { syncLang, t } from '../i18n.js';
import { esc } from '../load.js';
import { $, api, cleanups, ic, setCleanups } from './core.js';
import { canPasskey, keyError, passkeyLogin } from './passkeys.js';
import { setLivePrev } from './direct.js';
import { start } from './router.js';

/* -------------------------------------------------------------- connexion */
export function renderLogin() {
  cleanups.forEach((f) => f()); setCleanups([]);
  disconnectLive();
  setLivePrev(null);
  $('#app').innerHTML = `<div class="login"><form class="card" id="login">
    <div class="brand"><div class="brand-logo"><svg viewBox="12 14 80 72" aria-hidden="true"><path fill="currentColor" fill-rule="evenodd" d="M12 14h20v22h20l14 12v26L52 86H12zM32 53v16h10l4-4v-8l-4-4z"/><path class="brand-dot" d="M74 68h18v18H74z"/></svg></div><div><b>BlinkerCode</b><span>${t('Console du serveur')}</span></div></div>
    <div id="login-sso" class="stack" style="gap:12px" hidden></div>
    <div id="login-pw" class="stack" style="gap:16px">
    <label class="field"><span>${t('Mot de passe')}</span><input type="password" name="password" autocomplete="current-password" required autofocus></label>
    <label class="field" id="code-field" hidden><span>${t('Code de l’application d’authentification')}</span><input name="code" inputmode="numeric" autocomplete="one-time-code" placeholder="123 456" maxlength="12"><span class="hint">${t('Les 6 chiffres affichés par l’app, ou un code de secours.')}</span></label>
    <p class="hint" id="login-err" role="alert"></p>
    <button class="btn primary lg">${t('Se connecter')}</button>
    <p class="hint">${t('Mot de passe initial : affiché au premier lancement et dans {path}.', { path: '<span class="mono">~/.config/blinkercode/mot-de-passe-initial.txt</span>' })}</p>
    </div>
  </form></div>`;
  fetch('/api/auth-info', { cache: 'no-store' }).then((r) => r.json()).then((info) => {
    const sso = $('#login-sso'), pw = $('#login-pw');
    syncLang(info.language);
    if (!sso || !pw) return;
    if (info.oidc) {
      sso.hidden = false;
      sso.innerHTML = `<a class="btn primary lg sso-btn" href="/auth/oidc/start">${ic('lock', 20, 2)}${t('Se connecter avec {name}', { name: esc(info.oidc.label) })}</a>
        ${info.password ? `<div class="or"><span>${t('ou')}</span></div>` : ''}`;
      if (info.password) $('button.primary', pw)?.classList.replace('primary', 'tonal');
    }
    if (info.passkey && canPasskey()) {
      sso.hidden = false;
      sso.insertAdjacentHTML('afterbegin', `<button type="button" class="btn primary lg sso-btn" id="login-key">${ic('key', 20, 2)}${t('Utiliser une clé d’accès')}</button>${info.oidc ? '' : `<div class="or"><span>${t('ou')}</span></div>`}`);
      $('.btn.primary:not(#login-key)', sso)?.classList.replace('primary', 'tonal');
      $('button.primary', pw)?.classList.replace('primary', 'tonal');
      $('#login-key').onclick = async (e) => {
        const b = e.currentTarget;
        b.disabled = true;
        try { await passkeyLogin(); await start(); } catch (err) { $('#login-err').textContent = keyError(err); $('#login-err').style.color = 'var(--err)'; }
        b.disabled = false;
      };
    }
    if (!info.password) {
      pw.hidden = true;
      $('[name=password]', pw).required = false;
      if (!info.oidc) { sso.hidden = false; sso.innerHTML = `<p class="hint">${t('Connexion par mot de passe désactivée et OIDC indisponible : voir {var} dans le README.', { var: '<span class="mono">BLINKERCODE_OIDC_DISABLE=1</span>' })}</p>`; }
    }
  }).catch(() => { /* page de connexion classique */ });
  $('#login').onsubmit = async (e) => {
    e.preventDefault();
    const btn = $('button', e.target);
    btn.disabled = true;
    try {
      const body = { password: e.target.password.value };
      if (!$('#code-field').hidden) body.code = e.target.code.value.trim();
      await api('POST', '/api/login', body);
      await start();
    } catch (err) {
      const needCode = err.data?.totp;
      if (needCode && $('#code-field').hidden) {
        // Mot de passe accepté : deuxième étape, le code de l'application
        $('#code-field').hidden = false;
        $('#login-err').textContent = '';
        e.target.code.focus();
        return;
      }
      if (needCode) { e.target.code.value = ''; e.target.code.focus(); }
      $('#login-err').textContent = err.message;
      $('#login-err').style.color = 'var(--err)';
    } finally { btn.disabled = false; }
  };
}
