// Tunnel SSH vers un serveur loué en ligne : où se connecter, et les réponses aux questions de ssh (core/src/tunnel.rs).
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, fail, ic, toast } from './core.js';
import { app, LINUX, why } from './desk.js';
import { formDialog } from './dialogs.js';

const quiet = () => Object.assign(new Error(''), { quiet: true });
export const sshName = (c) => `${c.user}@${c.host}${c.port === 22 ? '' : `:${c.port}`}`;

export const sshFields = (c) => `<label class="field"><span>${t('Adresse SSH du serveur')}</span><input name="ssh" class="mono" autocomplete="off" autocapitalize="none" spellcheck="false" placeholder="${t('utilisateur@adresse')}" value="${c ? esc(sshName(c)) : ''}"></label>
  <details class="ssh-more"${c?.key ? ' open' : ''}><summary>${ic('chevron', 16, 2.2)}${t('Clé privée à utiliser')}</summary><label class="field"><span class="hint">${t('Vide : celles de ton dossier .ssh, puis le mot de passe.')}</span><input name="sshkey" class="mono" autocomplete="off" spellcheck="false" placeholder="${LINUX ? '/home/…/.ssh/id_ed25519' : 'C:\\Users\\…\\.ssh\\id_ed25519'}" value="${esc(c?.key || '')}"></label></details>`;

/** « utilisateur@adresse » ou « utilisateur@adresse:port ». */
export function sshRead(f) {
  const m = f.ssh.value.trim().replace(/^ssh(:\/\/|\s+)/, '').match(/^([^@\s]+)@(\[[^\]\s]+\]|[^:\s]+|[0-9a-f:]*::?[0-9a-f:]*)(?::(\d{1,5}))?$/i);
  if (!m) throw new Error(t('Écris l’adresse SSH sous la forme utilisateur@adresse, et :port à la fin si ce n’est pas 22.'));
  return { user: m[1], host: m[2], port: m[3] ? +m[3] : 22, key: f.sshkey.value.trim().replace(/^"(.*)"$/, '$1') };
}

function dialog(html, read, label) {
  return new Promise((ok, no) => {
    let v = null;
    const f = formDialog(html, async (x) => { v = read(x); }, label);
    f.closest('dialog').addEventListener('close', () => (v ? ok(v) : no(quiet())));
  });
}

const known = (text) => {
  const [kind, print] = text.split(' ');
  return dialog(`<h2>${t('Est-ce bien ton serveur ?')}</h2><p>${t('Première connexion SSH depuis ce PC. Le serveur se présente avec cette empreinte :')}</p>
    <p class="ssh-print mono">${esc(kind)}<br>${esc(print)}</p>
    <p class="hint">${t('Pour vérifier, compare avec ce que donne cette commande sur le serveur, ou avec la console de ton hébergeur :')}<br><span class="mono">ssh-keygen -lf /etc/ssh/ssh_host_${esc(kind.toLowerCase().replace(/[^a-z0-9]/g, ''))}_key.pub</span></p>`, () => ({ accept: print }), t('C’est la même'));
};
// Sans trousseau de clés, rien n'est retenu : le mot de passe serait en clair sur le disque
const keeps = async () => !LINUX || app('GET', 'seals').then((r) => r.seals, () => false);
const secret = async (kind, prompt, wrong) => { const keep = kind !== 'code' && await keeps(); return dialog(`<h2>${kind === 'code' ? t('Code demandé par le serveur') : kind === 'passphrase' ? t('Phrase secrète de ta clé SSH') : t('Mot de passe SSH')}</h2>
    ${wrong ? `<p class="notice err">${t('Le serveur a refusé cette réponse.')}</p>` : ''}
    <label class="field"><span>${kind === 'password' ? t('Celui de ton compte sur le serveur, pas celui de BlinkerCode.') : esc(prompt)}</span><input name="v" type="${kind === 'code' ? 'text' : 'password'}" required autocomplete="off" autofocus></label>
    ${!keep ? '' : `<label class="check"><span>${LINUX ? t('Retenir sur ce PC, chiffré avec ton trousseau de clés. Sinon, il est redemandé à chaque ouverture de BlinkerCode.') : t('Retenir sur ce PC, chiffré par Windows. Sinon, il est redemandé à chaque ouverture de BlinkerCode.')}</span><input type="checkbox" name="keep"></label>`}`,
  (f) => (kind === 'code' ? { code: f.v.value } : { [kind]: f.v.value, keep: !!f.keep?.checked }), t('Continuer')); };

/** Appelle `send(réponses)` autant de fois que ssh a une question à poser. */
let busy = 0; // une question à la fois : celle posée d'elle-même attend
export async function sshAsk(send) {
  busy++;
  try { return await talk(send); } finally { busy--; }
}
async function talk(send) {
  let a = {}, last = null;
  for (;;) {
    try { return await send(a); } catch (e) {
      const kind = String(e.code || '').replace(/^ssh-/, '');
      if (kind === 'host') a = { ...a, ...await known(e.detail || '') };
      else if (['password', 'passphrase', 'code'].includes(kind)) { last = [kind, e.detail || '']; a = { ...a, ...await secret(...last) }; } else if (kind === 'refused' && last) a = { ...a, ...await secret(...last, true) };
      else throw e;
    }
  }
}

const again = async () => { await sshAsk((a) => app('POST', 'ssh', a)); toast(t('Tunnel SSH ouvert')); document.dispatchEvent(new Event('desk-ssh')); };
export const sshActs = {
  'ssh-again': async () => { try { await again(); } catch (e) { if (!e.quiet) fail(e); } },
  'ssh-set': async () => {
    const c = (await app('GET', 'state')).ssh;
    formDialog(`<h2>${t('Tunnel SSH')}</h2><p class="hint">${t('Pour un serveur loué en ligne, sans VPN : BlinkerCode ouvre lui-même la connexion SSH et passe par elle en premier. Aucun port de plus à ouvrir.')}</p>${sshFields(c)}`, async (f) => {
      const to = sshRead(f);
      await sshAsk((a) => app('POST', 'ssh', { ...to, keep: false, ...a }));
      toast(t('Tunnel SSH ouvert'));
      document.dispatchEvent(new Event('desk-ssh'));
    }, t('Se connecter'));
  },
  'ssh-off': async () => { try { await app('POST', 'ssh-off'); toast(t('Tunnel SSH retiré')); document.dispatchEvent(new Event('desk-ssh')); } catch (e) { fail(e); } },
};

const ask = (kind) => { if (!asked && !busy && ASK.includes(kind) && !$('dialog[open]')) { asked = true; sshActs['ssh-again'](); } };

/** Liaison coupée parce que ssh attend la personne : la question est posée une fois ; ensuite, depuis les paramètres. */
let asked = false;
const ASK = ['host', 'password', 'passphrase', 'code'];
export function sshLink(l) {
  if (l.link === 'up') app('GET', 'state').then((s) => { // par la passerelle, faute de tunnel : ce PC n'a que les droits d'un téléphone
    if (!s.ssh?.stop) asked = false; else if (s.way === 'gate') ask(s.ssh.stop.code.slice(4));
  }, () => {});
  const kind = l.link === 'down' && /^ssh: (\w+)$/.exec(l.why)?.[1];
  if (!kind || kind === 'net') return '';
  ask(kind);
  return t('Tunnel SSH fermé');
}

export const sshRow = (s) => (!s.ssh ? '' : `<dt>${t('Tunnel SSH')}</dt><dd><span class="mono">${esc(sshName(s.ssh))}</span>${s.ssh.stop ? `<br><span class="ssh-stop">${esc(why(s.ssh.stop))}</span>` : ''}</dd>`);
export const sshButtons = (s) => (!s.desk ? '' : !s.ssh ? `<button type="button" class="btn" data-act="ssh-set">${ic('term', 18, 2)}${t('Passer par SSH')}</button>`
  : `${s.ssh.stop ? `<button type="button" class="btn" data-act="ssh-again">${ic('refresh', 18, 2)}${t('Rouvrir le tunnel')}</button>` : ''}<button type="button" class="btn icon" data-act="ssh-set" title="${t('Modifier le tunnel SSH')}" aria-label="${t('Modifier le tunnel SSH')}">${ic('edit', 18, 2)}</button><button type="button" class="btn icon" data-act="ssh-off" title="${t('Retirer le tunnel SSH')}" aria-label="${t('Retirer le tunnel SSH')}">${ic('trash', 18, 2)}</button>`);
