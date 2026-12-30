// Messages en attente : une IA qui démarre ou qui pose une question ne peut pas encore les lire. Ils partent dès qu'elle est prête,
// même si une autre page est affichée. Textes et fichiers commencés sont gardés par conversation.
import { t } from '../i18n.js';
import { api, enc, toast } from './core.js';
import { qs } from './common.js';
import { keep, kept } from './drafts.js';

export const chatKey = (slug, branch, agent) => `${slug}|${branch || ''}|${agent}`;
/** L'IA peut recevoir un message (« busy » : elle le lira à la suite). */
export const ready = (c) => !!c?.alive && (c.status === 'idle' || c.status === 'busy');

export const draftId = (key) => `chat|${key}`;
export const draftOf = (key) => kept(draftId(key));
export const keepDraft = (key, text, files) => keep(draftId(key), text, files);
// Messages revenus de l'attente : à part du texte en cours, auquel la page les ajoute en les reprenant
const backId = (key) => `retour|${key}`;
export const cameBack = (key) => { const d = kept(backId(key)); return !!(d.text || d.files.length); };
export function takeBack(key) { const d = kept(backId(key)); keep(backId(key), ''); return d; }

const waiting = new Map();
const tell = (key) => document.dispatchEvent(new CustomEvent('desk-queue', { detail: key }));
export const queuedOf = (key) => waiting.get(key) || null;
/** `files` : [{id, name}] déjà envoyés au serveur. */
export function queueMessage(slug, branch, agent, text, files = []) {
  const key = chatKey(slug, branch, agent), was = waiting.get(key);
  waiting.set(key, { slug, branch, agent, text: [was?.text, text].filter(Boolean).join('\n\n'), files: [...(was?.files || []), ...files], once: crypto.randomUUID(), sig: '' });
  tell(key);
  pump();
}
/** Reprend un message en attente, pour le corriger. */
export function unqueue(key) {
  const m = waiting.get(key);
  if (!m || m.leaving) return null;
  waiting.delete(key);
  tell(key);
  return m;
}
export function giveBack(key, m) {
  const d = takeBack(key);
  keep(backId(key), [d.text, m.text].filter(Boolean).join('\n\n'), [...d.files, ...m.files.map((f) => ({ ...f, done: true, error: '' }))]);
}
let running = false;
async function pump() {
  if (running) return;
  running = true;
  while (waiting.size) {
    for (const [key, m] of [...waiting]) {
      const base = `/api/projects/${enc(m.slug)}/chat`, of = [['branch', m.branch], ['agent', m.agent !== 'claude' ? m.agent : '']];
      try {
        const c = await api('GET', `${base}${qs([...of, ['known', m.sig]])}`);
        m.sig = c.sig || m.sig;
        if (!ready(c) || waiting.get(key) !== m) continue;
        m.leaving = true;
        // Même identifiant à chaque essai : si la réponse se perd en route, le serveur n'envoie pas deux fois
        await api('POST', `${base}/send${qs(of)}`, { text: m.text, files: m.files.map((f) => f.id), key: m.once });
        waiting.delete(key);
        tell(key);
      } catch (e) {
        m.leaving = false;
        if ([423, 429, 502, 503, 504].includes(e.status) || waiting.get(key) !== m) continue; // liaison coupée : il attend son retour
        waiting.delete(key);
        giveBack(key, m);
        tell(key);
        if (e.status !== 401) toast(t('Message non envoyé, il est revenu dans la zone de saisie : {why}', { why: e.message }), true);
      }
    }
    if (waiting.size) await new Promise((ok) => setTimeout(ok, 1200));
  }
  running = false;
}

const CHUNK = 900 * 1024;
export async function sendFile(slug, file) {
  const a = await api('POST', `/api/projects/${enc(slug)}/attachments`, { name: file.name || t('image collée'), size: file.size });
  for (let off = 0; off < file.size; off += CHUNK) await api('PUT', `/api/attachments/${a.id}?offset=${off}`, file.slice(off, off + CHUNK));
  return { id: a.id, name: a.name };
}
