// Clés d'accès (WebAuthn) : connexion, ajout et suppression.
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, ago, api, enc, fail, ic, toast } from './core.js';
import { confirmFields, formDialog } from './dialogs.js';

const b64 = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const raw = (s) => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0));

export const canPasskey = () => window.isSecureContext && !!window.PublicKeyCredential;
export const keyError = (e) => (e?.name === 'NotAllowedError' ? t('Demande annulée, ou aucune clé d’accès pour ce site sur cet appareil')
  : e?.name === 'InvalidStateError' ? t('Cet appareil a déjà une clé d’accès pour ce serveur') : e?.message || String(e));

export async function passkeyLogin() {
  const o = await api('POST', '/api/passkey/options', {});
  const c = await navigator.credentials.get({ publicKey: { ...o, challenge: raw(o.challenge) } });
  await api('POST', '/api/passkey/login', { id: b64(c.rawId), client: b64(c.response.clientDataJSON), auth: b64(c.response.authenticatorData), signature: b64(c.response.signature) });
}

async function create(o, name) {
  const c = await navigator.credentials.create({ publicKey: { ...o, challenge: raw(o.challenge), user: { ...o.user, id: raw(o.user.id) },
    excludeCredentials: o.excludeCredentials.map((x) => ({ ...x, id: raw(x.id) })) } });
  return api('POST', '/api/passkeys', { name, client: b64(c.response.clientDataJSON), attestation: b64(c.response.attestationObject) });
}

export async function bindPasskeys(box, totp) {
  let keys = [];
  const draw = () => {
    box.innerHTML = `<div class="card-head"><h2>${t('Clés d’accès')}</h2>${canPasskey() ? `<button type="button" class="btn" data-add>${ic('plus', 18, 2)}${t('Ajouter')}</button>` : ''}</div>
      <p class="small muted" style="margin:0">${canPasskey() ? t('Connecte-toi avec l’empreinte, le visage ou le code de ton appareil. Le mot de passe et la double authentification continuent de marcher.')
    : t('Les navigateurs ne proposent les clés d’accès que sur une adresse en HTTPS avec un nom de domaine. Celle que tu utilises maintenant ne le permet pas.')}</p>
      ${keys.map((k) => `<div class="list-row" style="padding-inline:0"><span class="lead" aria-hidden="true">${ic('key', 20, 2)}</span><div class="two" style="flex:1;min-width:0"><b class="ellipsis">${esc(k.name)}</b><span class="small muted">${esc(k.rp)} · ${k.used ? t('Utilisée {when}', { when: ago(k.used) }) : t('Jamais utilisée')}</span></div>
        <button type="button" class="btn sm ghost" data-del="${esc(k.id)}" data-name="${esc(k.name)}">${t('Supprimer')}</button></div>`).join('')}`;
    if ($('[data-add]', box)) $('[data-add]', box).onclick = add;
    $$('[data-del]', box).forEach((b) => { b.onclick = () => formDialog(`<h2>${esc(t('Supprimer la clé « {name} » ?', { name: b.dataset.name }))}</h2>
      <p class="muted">${t('Elle ne permettra plus de se connecter ici. Efface-la aussi du gestionnaire de mots de passe de l’appareil.')}</p>${confirmFields(totp())}`, async (f) => {
      keys = (await api('DELETE', `/api/passkeys/${enc(b.dataset.del)}`, { password: f.password.value, code: f.code?.value })).keys;
      draw();
    }, t('Supprimer')); });
  };
  const add = () => formDialog(`<h2>${t('Ajouter une clé d’accès')}</h2>
    <label class="field"><span>${t('Nom')}</span><input name="label" maxlength="60" required value="${/Android|iPhone|iPad/i.test(navigator.userAgent) ? t('Téléphone') : t('Ordinateur')}"></label>${confirmFields(totp())}`, async (f) => {
    const o = await api('POST', '/api/passkeys/options', { password: f.password.value, code: f.code?.value });
    try { keys = (await create(o, f.label.value)).keys; } catch (e) { toast(keyError(e), true); throw Object.assign(new Error(''), { quiet: true }); }
    draw();
    toast(t('Clé d’accès ajoutée'));
  }, t('Continuer'));
  draw();
  try { keys = (await api('GET', '/api/passkeys')).keys; if (box.isConnected) draw(); } catch (e) { fail(e); }
}
