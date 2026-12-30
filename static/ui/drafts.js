// Textes commencés et pas encore envoyés, gardés dans ce navigateur : changer de page, recharger ou fermer ne les perd pas.
const STORE = 'blinkercode.texts', MAX = 40, OLD = 30 * 86400e3;
const read = () => { try { return JSON.parse(localStorage.getItem(STORE)) || {}; } catch (_) { return {}; } };

/** Texte et fichiers déjà envoyés au serveur ({id, name}) gardés sous cette clé. */
export function kept(key) {
  const d = read()[key];
  return { text: d?.text || '', files: (d?.files || []).map((f) => ({ ...f, done: true, error: '' })) };
}
export function keep(key, text, files = []) {
  const all = read(), done = files.filter((f) => f.done && f.id).map(({ id, name }) => ({ id, name }));
  if ((text || '').trim() || done.length) all[key] = { text, files: done, at: Date.now() };
  else if (key in all) delete all[key];
  else return;
  const list = Object.entries(all).filter(([, d]) => Date.now() - d.at < OLD).sort((a, b) => b[1].at - a[1].at).slice(0, MAX);
  try { localStorage.setItem(STORE, JSON.stringify(Object.fromEntries(list))); } catch (_) { /* stockage plein ou refusé : gardé dans la page seulement */ }
}
/** À la déconnexion : rien ne reste pour la personne suivante. */
export function forgetAll() { try { localStorage.removeItem(STORE); } catch (_) { /* rien */ } }
