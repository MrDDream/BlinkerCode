// Ce que l'interface demande à l'application elle-même (« /app/… »), et les raisons d'un échec dans la langue choisie.
import { t } from '../i18n.js';

/** Posé par l'application sur la page (core/src/bridge.rs). */
export const LINUX = document.documentElement.dataset.os === 'linux';

// WebView2 peut perdre le corps d'une requête fait d'un Blob : les morceaux de fichiers partent en octets simples
const send = window.fetch.bind(window);
window.fetch = async (url, o) => send(url, o?.body instanceof Blob ? { ...o, body: await o.body.arrayBuffer() } : o);

const WHY = {
  offline: () => t('Serveur injoignable. Vérifie ta connexion, puis réessaie.'),
  unpaired: () => t('Aucun serveur associé.'),
  pending: () => t('En attente de validation dans BlinkerCode.'),
  gone: () => t('Ce PC a été retiré de BlinkerCode.'),
  closed: () => t('Cette action n’est pas possible depuis ce PC.'),
  link: () => t('Ce lien n’est pas un lien d’association de BlinkerCode.'),
  phone: () => t('Ce lien est celui d’un téléphone. Il faut celui de « Ajouter › Un PC ».'),
  cleartext: () => t('Refusé : ce lien mène à une adresse d’Internet sans chiffrement (HTTP). Il faut une adresse en https://.'),
  locked: () => t('BlinkerCode est verrouillé'),
  'ssh-missing': () => LINUX ? t('Le programme ssh n’est pas installé. Ajoute le paquet openssh-client (openssh-clients sous Fedora).') : t('Le client OpenSSH de Windows n’est pas installé. Ajoute-le : Paramètres de Windows › Système › Fonctionnalités facultatives › Client OpenSSH.'),
  'ssh-form': () => t('Cette adresse SSH, ou le chemin de la clé, ne convient pas.'),
  'ssh-key': () => t('Clé privée introuvable à cet emplacement.'),
  'ssh-host': () => t('Le serveur SSH n’est pas encore connu de ce PC : vérifie son empreinte.'),
  'ssh-changed': () => t('Attention : le serveur ne se présente plus avec la même empreinte SSH. Quelqu’un intercepte peut-être la connexion. Si tu l’as réinstallé, retire l’ancienne avec la commande ssh-keygen -R suivie de son adresse, puis réessaie.'),
  'ssh-password': () => t('Le mot de passe SSH est nécessaire.'),
  'ssh-passphrase': () => t('La phrase secrète de ta clé SSH est nécessaire.'),
  'ssh-code': () => t('Le serveur SSH demande un code.'),
  'ssh-refused': () => t('Le serveur SSH a refusé la connexion : vérifie l’utilisateur, la clé ou le mot de passe.'),
  'ssh-forward': () => t('Connecté en SSH, mais BlinkerCode ne répond pas sur ce serveur, ou SSH y interdit les tunnels (AllowTcpForwarding).'),
  'ssh-other': () => t('Connecté en SSH, mais ce n’est pas le BlinkerCode attendu qui répond.'),
  talks: () => t('Trop de conversations détachées : ferme d’abord une de leurs fenêtres.'),
  install: () => LINUX ? t('Le paquet n’a pas pu être installé.') : t('L’installation n’a pas pu démarrer.'),
  update: () => t('Le fichier reçu n’est pas celui de BlinkerCode : rien n’a été installé.'),
  shortcut: () => t('Ces touches ne conviennent pas.'),
  key: () => LINUX ? t('La clé de ce PC n’a pas pu être créée ou lue. Si ton trousseau de clés est fermé, ouvre-le puis réessaie.') : t('Windows n’a pas pu créer ou lire la clé de ce PC.'),
};
export const why = (d, status = 0) => (['ssh-net', 'ssh-config'].includes(d?.code) ? t('La connexion SSH n’aboutit pas : {why}', { why: d.error }) : d?.code === 'disk' ? t('Impossible d’enregistrer ce fichier sur ce PC : {why}', { why: d.error }) : WHY[d?.code] ? WHY[d.code]() + (d.code === 'install' && d.error ? ` ${d.error}` : '') : d?.error || t('Erreur {status}', { status }));

/** Flux d'un terminal, avec ce que le web attend d'un EventSource. L'application garde la connexion ouverte et en rend les morceaux. */
export class Stream {
  constructor(url) {
    this.readyState = 0; this.on = {};
    this.run(url.match(/\/api\/term\/([\w-]+)\/stream/)[1]);
  }
  addEventListener(name, fn) { this.on[name] = fn; }
  close() { this.readyState = 2; }
  async run(id) {
    for (let after = 0, miss = 0; this.readyState !== 2;) {
      let d;
      try { d = await app('GET', `term?id=${id}&after=${after}`); miss = 0; } catch (e) {
        if ((e.status === 423 || e.code === 'app') && miss++ < 600) { await new Promise((ok) => setTimeout(ok, 1000)); continue; } // verrouillée : le terminal attend
        d = { data: [], end: 'lost' };
      }
      if (this.readyState === 2) return;
      this.readyState = 1; after = d.v;
      for (const data of d.data) this.onmessage?.({ data });
      if (d.end) { this.readyState = 2; if (d.end === 'exit') this.on.exit?.(); else this.onerror?.(); }
    }
  }
}

/** Fichier du serveur, enregistré par l'application dans le dossier Téléchargements. */
export const saveUrl = (url, name) => app('POST', 'save', { url, name });
/** Contenu déjà ici (sauvegarde), enregistré au même endroit. */
export async function saveBytes(name, bytes) {
  const r = await fetch(`/app/keep?name=${encodeURIComponent(name)}`, { method: 'POST', headers: { 'X-BlinkerCode': '1', 'Content-Type': 'application/octet-stream' }, body: bytes.buffer });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(why(d, r.status));
  return d;
}

export async function app(method, path, body) {
  let r;
  try {
    r = await fetch(`/app/${path}`, { method, headers: { 'X-BlinkerCode': '1', 'Content-Type': 'application/json' }, body: method === 'GET' ? undefined : JSON.stringify(body || {}) });
  } catch (_) { throw Object.assign(new Error(t('L’application ne répond plus. Ferme-la, puis rouvre-la.')), { code: 'app' }); }
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(why(d, r.status)), { status: r.status, code: d.code, detail: d.error });
  return d;
}
