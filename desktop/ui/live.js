// État en direct : l'application tient la connexion et la rend à la page (le protocole de la fenêtre ne sait pas diffuser).
const subs = new Set();
const links = new Set();
const locks = new Set();
const outs = new Set();
let talks = [];
let locked = false;
let state = null;
let link = { link: 'wait', why: '' };
let run = 0;

const tell = (set, v) => { for (const fn of [...set]) { try { fn(v); } catch (e) { console.error(e); } } };

/** `side` : petite fenêtre, qui n'ouvre pas la page demandée par une notification. */
export function connectLive(side = false) {
  const me = ++run;
  let v = 0, went = 0;
  (async () => {
    while (me === run) {
      let d;
      try {
        const r = await fetch(`/app/live?after=${v}${side ? '&side' : ''}`, { headers: { 'X-BlinkerCode': '1' } });
        d = await r.json();
      } catch (_) { await new Promise((ok) => setTimeout(ok, 1000)); continue; }
      if (me !== run) return;
      v = d.v;
      if (!!d.locked !== locked) { locked = !!d.locked; tell(locks, locked); }
      if (locked) continue;
      if (d.link !== link.link || d.why !== link.why) { link = { link: d.link, why: d.why }; tell(links, link); }
      // Verrouillée, l'application ne dit plus rien d'elles : elles sont toujours là
      if (d.talks && JSON.stringify(d.talks) !== JSON.stringify(talks)) { talks = d.talks; tell(outs, talks); }
      if (d.go && d.go[0] > went) { went = d.go[0]; location.hash = d.go[1]; }
      if (d.state && JSON.stringify(d.state) !== JSON.stringify(state)) { state = d.state; tell(subs, state); }
    }
  })();
}
export function disconnectLive() { run++; state = null; }

/** Abonne `fn` aux mises à jour ; l'appelle tout de suite si un état est déjà connu. Renvoie le désabonnement. */
export function onLive(fn) {
  subs.add(fn);
  if (state) fn(state);
  return () => subs.delete(fn);
}
/** De même pour la liaison avec le serveur : « up », « down », « wait », « pending », « gone », « unpaired ». */
export function onLink(fn) {
  links.add(fn);
  fn(link);
  return () => links.delete(fn);
}
/** Verrouillée ou déverrouillée, par l'une ou l'autre fenêtre. */
export function onLock(fn) { locks.add(fn); }
/** Conversations détachées, chacune dans sa fenêtre : [{slug, branch, agent}]. */
export const talksOut = () => talks;
export function onTalks(fn) { outs.add(fn); return () => outs.delete(fn); }
export const liveState = () => state;
