// Ce que ce PC peut faire en ce moment : par l'entrée d'administration, les droits que le serveur lui donne ; par la passerelle, ceux d'un téléphone.
import { api } from './core.js';

let list = [];
export const can = (r) => list.includes(r);
export const isAdmin = () => ['edit', 'deploy', 'terminal', 'settings'].some(can);
export const rightsList = () => list;
/** Relit les droits. Un changement est annoncé par « desk-rights ». Vrai s'ils ont changé. */
export async function loadRights() {
  let now = [];
  try { now = (await api('GET', '/api/device')).rights || []; } catch (e) { if (e.code === 'offline' || e.code === 'app' || !e.status) return false; } // refusé : la passerelle ; injoignable : on ne sait pas
  if (now.join() === list.join()) return false;
  const more = now.length > list.length;
  list = now;
  document.dispatchEvent(new CustomEvent('desk-rights', { detail: { more } }));
  return true;
}
