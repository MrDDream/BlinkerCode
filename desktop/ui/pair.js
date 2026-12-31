// Association : coller le lien, comparer le code, attendre la validation.
import { disconnectLive } from '../live.js';
import { LANG, t } from '../i18n.js';
import { esc } from '../load.js';
import { $, cleanups, setCleanups, toast } from './core.js';
import { app } from './desk.js';
import { sshAsk, sshFields, sshRead } from './desk-ssh.js';
import { lockedFirst } from './desk-lock.js';
import { start } from './router.js';

const LOGO = '<svg viewBox="12 14 80 72" aria-hidden="true"><path fill="currentColor" fill-rule="evenodd" d="M12 14h20v22h20l14 12v26L52 86H12zM32 53v16h10l4-4v-8l-4-4z"/><path class="brand-dot" d="M74 68h18v18H74z"/></svg>';
let turn = 0; // la page affichée ; une attente plus ancienne s'arrête

/** Ouvre la bonne page : la liste, l'attente ou l'association. */
export async function boot(message = '') {
  turn++;
  const s = await app('GET', 'state').catch((e) => ({ error: e.message }));
  if (s.error) { page(`<h1>BlinkerCode</h1><p class="notice err">${esc(s.error)}</p>`); return; }
  if (s.locked) { page(''); lockedFirst(boot); return; }
  app('POST', 'prefs', { lang: LANG }).catch(() => { /* le menu de l'icône garde sa langue */ });
  if (!s.paired) return ask(s, message);
  if (s.code) return wait(s);
  await start();
}

function page(html) {
  cleanups.forEach((f) => { try { f(); } catch (_) { /* rien */ } });
  setCleanups([]);
  disconnectLive();
  $('#app').innerHTML = `<div class="pairing"><main class="pair-box"><div class="pair-logo">${LOGO}</div>${html}</main></div>`;
}

function ask(s, message) {
  page(`<h1>${t('Relier ce PC à BlinkerCode')}</h1>
    ${message ? `<p class="notice warn" role="status">${esc(message)}</p>` : ''}
    <ol class="pair-steps"><li>${t('Dans l’interface web de BlinkerCode, clique sur ton nom en bas à gauche, puis ouvre {path}.', { path: `<b>${t('Mon compte')} › ${t('Appareils')}</b>` })}</li>
      <li>${t('Clique sur {button}, puis sur {copy}.', { button: `<b>${t('Ajouter')} › ${t('Un PC')}</b>`, copy: `<b>${t('Copier le lien')}</b>` })} <span class="muted">${t('Serveur sans interface web : lance {command} dessus.', { command: '<code>blinkercode pair</code>' })}</span></li>
      <li>${t('Colle ce lien ici. Il sert une seule fois et expire au bout de 5 minutes.')}</li></ol>
    <form id="pair" class="stack">
      <label class="field"><span>${t('Lien d’association')}</span><input name="link" class="mono" required autofocus autocomplete="off" spellcheck="false" placeholder="blinkercode://…"></label>
      <div class="pair-to" id="pair-to" hidden></div>
      <details class="ssh-box" id="pair-ssh" hidden><summary>${t('Serveur loué en ligne, sans VPN : passer par SSH')}</summary><div class="stack">${sshFields()}</div></details>
      <label class="field"><span>${t('Nom de ce PC dans BlinkerCode')}</span><input name="name" maxlength="60" required autocomplete="off" value="${esc(s.machine)}"></label>
      <p class="hint err" id="pair-err" role="alert"></p>
      <button class="btn primary lg">${t('Associer')}</button>
    </form>`);
  const f = $('#pair'), err = $('#pair-err'), to = $('#pair-to'), via = $('#pair-ssh');
  let n = 0, l = null;
  f.link.oninput = async () => {
    const me = ++n;
    err.textContent = '';
    to.hidden = true;
    if (!f.link.value.trim()) return;
    try {
      const r = await app('POST', 'link', { link: f.link.value });
      if (me !== n) return;
      l = r;
      via.hidden = !l.admin;
      if (l.alone) via.open = true;
      to.innerHTML = `<span>${t('Serveur')}</span>${l.alone && !l.gate ? `<p class="small">${t('Ce serveur n’est joignable que par SSH. Indique plus bas l’adresse que tu utilises pour t’y connecter.')}</p>` : `<b class="mono">${esc(l.server)}</b>`}${l.gate ? `<p class="small ok">${l.alone ? t('Pour l’administrer, passe par SSH plus bas. Sans cela, ce PC aura les droits d’un téléphone.') : t('Administration directe et chiffrée sur le réseau du serveur ou ton VPN. Ailleurs, ce PC aura les droits d’un téléphone.')}</p>` : l.admin && !l.alone ? `<p class="small ok">${t('Administration directe, chiffrée. Ce PC doit être sur le même réseau que le serveur, ou sur ton VPN.')}</p>` : ''}${l.cleartext ? `<p class="small">${t('Réseau local ou VPN, sans chiffrement : ce que tu envoies peut être lu par quelqu’un de ce réseau. Un VPN chiffre déjà.')}</p>` : ''}`;
      to.hidden = false;
    } catch (e) { if (me === n) err.textContent = e.message; }
  };
  f.onsubmit = async (e) => {
    e.preventDefault();
    const b = $('button', f);
    b.disabled = true;
    err.textContent = '';
    try {
      const ssh = !via.hidden && via.open && f.ssh.value.trim() ? sshRead(f) : null;
      await sshAsk((a) => app('POST', 'pair', { link: f.link.value, name: f.name.value, ...(ssh && { ssh: { ...ssh, ...a } }) }));
      await boot();
    } catch (x) { err.textContent = x.code === 'offline' && l?.admin ? t('Serveur injoignable à cette adresse. Ce PC est-il sur le même réseau, ou connecté au VPN ? Pour un serveur loué en ligne, passe par SSH.') : x.status === 403 ? t('BlinkerCode a refusé ce lien : il a peut-être expiré ou déjà servi. Crée-en un autre.') : x.message; b.disabled = false; }
  };
}

function wait(s) {
  const me = turn;
  page(`<h1>${t('Compare ce code')}</h1>
    <p class="pair-code" aria-label="${s.code.split('').join(' ')}">${esc(s.code.slice(0, 3))} ${esc(s.code.slice(3))}</p>
    <p>${t('BlinkerCode affiche une demande au nom de {name}. Accepte-la seulement si le code est le même.', { name: `<b>${esc(s.name)}</b>` })}</p>
    <p class="pair-wait" id="pair-wait" role="status"><span class="spin"></span><span>${t('En attente de ta validation…')}</span></p>
    <button type="button" class="btn ghost" id="pair-no">${t('Annuler')}</button>`);
  $('#pair-no').onclick = async (e) => {
    e.target.disabled = true;
    try { await app('POST', 'unpair'); } catch (x) { toast(x.message, true); }
    boot();
  };
  (async () => {
    while (me === turn) {
      let text = t('En attente de ta validation…');
      try {
        if ((await app('POST', 'approved')).approved) { if (me === turn) boot(); return; }
      } catch (e) {
        if (me !== turn) return;
        if (e.code === 'gone' || e.code === 'unpaired') { boot(t('La demande a été refusée dans BlinkerCode.')); return; }
        text = e.message;
      }
      if (me !== turn) return;
      $('#pair-wait span:last-child').textContent = text;
      await new Promise((ok) => setTimeout(ok, 2000));
    }
  })();
}
