// Accès mobile : la passerelle, commune à tous. Sert dans les Paramètres et dans l'assistant de premier lancement.
import { t, tp } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, api, confirmBox, fail, ic, toast } from './core.js';

/* Dessine le formulaire dans `box` et renvoie ses actions (data-act), à donner à bind() */
export function mountGateway(box) {
  let dev = null, gw = null, gcheck = null, gbusy = false, nets = null; // nets : adresses locales et VPN du serveur
  const gf = { from: 'local', kind: '', host: '127.0.0.1', port: 8788 };
  const GKIND = { coolify: 'Coolify', dokploy: 'Dokploy' };
  const copyRow = (text) => `<div class="copyrow"><code>${esc(text)}</code><button type="button" class="btn icon sm" data-act="gw-copy" data-text="${esc(text)}" aria-label="${t('Copier')}">${ic('copy', 16, 2)}</button></div>`;
  // Reverse proxy fait à la main : la cible, puis deux exemples prêts à coller
  const proxyHelp = (g) => {
    const host = g.host === '127.0.0.1' ? '127.0.0.1' : g.host === '0.0.0.0' ? location.hostname.replace(/^\[|\]$/g, '') : g.host;
    const target = `http://${host}:${g.port}`;
    const name = (() => { try { return new URL(dev.url).hostname; } catch (_) { return 'blinkercode-mobile.example.com'; } })();
    const caddy = `${name} {\n    reverse_proxy ${host}:${g.port}\n}`;
    const nginx = `server {\n    listen 443 ssl;\n    server_name ${name};\n    # ssl_certificate …;\n    # ssl_certificate_key …;\n    location / {\n        proxy_pass ${target};\n        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;\n        proxy_buffering off;\n        proxy_read_timeout 1h;\n    }\n}`;
    const ex = (l, code) => `<details class="gw-ex"><summary>${l}${ic('chevronDown', 16, 2)}</summary><div class="gw-code"><pre class="code">${esc(code)}</pre><button type="button" class="btn icon sm" data-act="gw-copy" data-text="${esc(code)}" aria-label="${t('Copier')}">${ic('copy', 16, 2)}</button></div></details>`;
    return `<div class="stack" style="gap:8px"><b>${t('Cible à donner à ton reverse proxy')}</b>${copyRow(target)}
      <p class="hint">${g.host === '127.0.0.1' ? t('Le proxy doit tourner sur ce serveur, hors conteneur.') : t('Ce port est ouvert en HTTP simple : ne le laisse joignable que par ton proxy.')}</p>${ex('Caddy', caddy)}${ex('Nginx', nginx)}</div>`;
  };
  const netName = (a) => (a.kind === 'vpn' ? (a.name ? t('Par mon VPN ({name})', { name: a.name }) : t('Par mon VPN')) : t('Sur mon réseau local'));
  // Pare-feu actif : BlinkerCode ne peut pas l'ouvrir lui-même, la commande est prête à coller
  const wallHelp = (g) => {
    const a = nets?.addresses.find((x) => x.ip === g.host);
    if (!a || !nets.firewall) return '';
    const cmd = nets.firewall === 'ufw' ? `sudo ufw allow in on ${a.iface} to ${a.ip} port ${g.port} proto tcp`
      : `sudo firewall-cmd --permanent --add-rich-rule='rule family="ipv4" destination address="${a.ip}" port port="${g.port}" protocol="tcp" accept' && sudo firewall-cmd --reload`;
    return `<p class="hint">${t('Un pare-feu est actif sur ce serveur. Si le téléphone n’arrive pas à se connecter, lance cette commande sur le serveur :')}</p>${copyRow(cmd)}`;
  };
  const addressRows = (l) => `<div class="stack" style="gap:6px">${l.map(([ip, name]) => `<div class="row" style="gap:10px"><code>${esc(ip)}</code><span class="small muted">${name}</span></div>`).join('')}</div>`;
  // Sans passerelle : l'application entre par le port de cette page
  const entryHelp = () => {
    const ips = gw.addresses.map((u) => new URL(u).hostname.replace(/^\[|\]$/g, ''));
    return `<div class="stack" style="gap:8px"><p class="hint">${t('Connexion chiffrée, sur le port de BlinkerCode. Le téléphone essaie ces adresses :')}</p>${addressRows(ips.map((ip) => { const a = nets?.addresses.find((x) => x.ip === ip); return [ip, a ? netName(a) : '']; }))}
      <p class="hint">${t('Il faut l’application 0.4.7 ou plus récente.')}</p></div>`;
  };
  const localHelp = (g) => {
    const vpn = nets?.addresses.find((x) => x.ip === g.host)?.kind === 'vpn';
    return `<div class="stack" style="gap:8px"><p class="hint">${vpn ? t('Rien n’est ouvert sur Internet. Le téléphone doit être connecté à ton VPN, chez toi comme ailleurs.') : t('Rien n’est ouvert sur Internet. Le téléphone doit être sur le même réseau que le serveur. Garde la même adresse au serveur : réserve-la dans ta box.')}</p>${wallHelp(g)}<p class="hint">${t('Cette passerelle occupe un port à part, sans chiffrement. Pour t’en passer : retire-la, puis choisis de nouveau « Réseau local ou VPN ».')}</p></div>`;
  };
  const GSTATE = () => ({
    ok: ['ok', t('L’adresse mène bien à BlinkerCode')],
    upstream: ['warn', t('Quelque chose répond, mais sans atteindre BlinkerCode : la passerelle doit tourner sur le même serveur')],
    other: ['warn', t('L’adresse répond, mais ce n’est pas la passerelle : vérifie la cible du proxy')],
    down: ['err', gw.installed?.kind === 'entry' ? t('L’entrée des applications ne s’est pas ouverte') : gw.installed?.local ? t('La passerelle ne répond pas : attends quelques secondes, puis vérifie de nouveau') : t('L’adresse ne répond pas : vérifie le domaine, le certificat et le proxy')],
    moved: ['err', t('Le serveur n’a plus cette adresse. Retire la passerelle, installe-la avec la nouvelle, puis relie de nouveau tes téléphones.')],
  });
  const drawMobile = () => {
    if (!box?.isConnected || !dev || !gw) return;
    const n = dev.devices.filter((d) => d.status === 'active').length;
    const url = $('#dev-url')?.value || dev.url;
    const g = gw.installed;
    const kinds = [...gw.tools.map((k) => [k, GKIND[k], t('Service, domaine et certificat HTTPS créés pour toi')]), ['direct', t('Sur ce serveur'), t('Sans Docker ni autre outil ; tu règles ensuite ton reverse proxy à la main')]];
    if (!kinds.some(([k]) => k === gf.kind)) gf.kind = kinds[0][0];
    const st = gcheck && GSTATE()[gcheck.state];
    const direct = gf.kind === 'direct', local = gf.from === 'local';
    const radio = (name, v, on, l, h) => `<label class="gw-kind"><input type="radio" name="${name}" value="${esc(v)}" ${on ? 'checked' : ''}><span><b>${l}</b><span class="hint">${h}</span></span></label>`;
    const entry = g?.kind === 'entry'; // pas de passerelle : ni adresse à saisir, ni proxy
    const port = `<label class="field"><span>${t('Port')}</span><input id="gw-port" class="mono" type="number" min="1024" max="65535" value="${esc(gf.port)}"></label>`;
    const fresh = !dev.enabled && !g; // rien de réglé : en local, l'adresse se remplit seule
    const urlField = `<label class="field"><span>${t('Adresse de la passerelle')}</span><input id="dev-url" class="mono" type="url" value="${esc(url)}" placeholder="https://blinkercode-mobile.example.com"></label>`;
    const from = `<div class="gw-kinds" role="radiogroup" aria-label="${t('D’où utiliser l’application')}">
        ${radio('gw-from', 'local', local, t('Réseau local ou VPN'), t('Rien à installer, aucun port de plus, rien sur Internet. Le téléphone passe par ton Wi-Fi ou par ton VPN (Tailscale, NetBird, WireGuard…).'))}
        ${radio('gw-from', 'web', !local, t('De partout, sans VPN'), t('Il faut un nom de domaine en HTTPS. Seule la passerelle est exposée à Internet.'))}</div>`;
    const again = dev.enabled && n ? `<p class="hint">${t('Les téléphones déjà reliés gardent l’adresse actuelle : il faudra les relier de nouveau.')}</p>` : '';
    const install = () => `${again}<div><button type="button" class="btn primary" data-act="gw-install" ${gbusy ? 'disabled' : ''}>${gbusy ? `<span class="spin"></span>${t('Installation…')}` : `${ic('download', 18, 2)}${t('Installer la passerelle')}`}</button></div>`;
    const localForm = !nets ? `<p class="hint"><span class="spin"></span> ${t('Recherche des adresses du serveur…')}</p>`
      : !nets.addresses.length ? `<p class="hint">${t('Aucune adresse locale ou VPN trouvée sur ce serveur. Installe d’abord un VPN, comme Tailscale ou NetBird, sur le serveur et sur le téléphone.')}</p><div><button type="button" class="btn" data-act="gw-nets">${ic('refresh', 18, 2)}${t('Chercher de nouveau')}</button></div>`
        : `<p class="hint">${t('Le téléphone essaiera ces adresses, chez toi comme ailleurs avec ton VPN :')}</p>${addressRows(nets.addresses.map((a) => [a.ip, netName(a)]))}${again}
          <div><button type="button" class="btn primary" data-act="gw-install" ${gbusy ? 'disabled' : ''}>${gbusy ? `<span class="spin"></span>${t('Activation…')}` : t('Activer l’accès mobile')}</button></div>`;
    const form = local ? `<div class="stack" style="gap:14px">${from}${localForm}</div>` : `<div class="stack" style="gap:14px">${from}
        <div class="gw-kinds" role="radiogroup" aria-label="${t('Où installer la passerelle')}">${kinds.map(([k, l, h]) => `<label class="gw-kind"><input type="radio" name="gw-kind" value="${k}" ${gf.kind === k ? 'checked' : ''}><span><b>${l}</b><span class="hint">${h}</span></span></label>`).join('')}</div>
        ${direct ? `<div class="gw-opts"><label class="field"><span>${t('Accessible depuis')}</span><select id="gw-host">${[['127.0.0.1', t('Ce serveur seulement (proxy sur la même machine)')], ['0.0.0.0', t('Le réseau (proxy en conteneur ou sur une autre machine)')]].map(([v, l]) => `<option value="${v}" ${gf.host === v ? 'selected' : ''}>${l}</option>`).join('')}</select></label>
          ${port}</div>` : ''}
        ${fresh ? urlField : ''}${install()}</div>`;
    box.innerHTML = `<div>${dev.enabled ? `<span class="pill ok"><span class="dot"></span>${t('Activée')}</span>` : `<span class="pill">${t('Désactivée')}</span>`}</div>
      <p class="hint">${entry || !g && local && !dev.enabled ? t('Seuls les appareils que tu valides peuvent se connecter, et chaque requête est signée par l’appareil.') : t('L’application Android passe par la passerelle mobile, un service séparé : BlinkerCode lui-même reste privé. Seuls les appareils validés peuvent se connecter, et chaque requête est signée par l’appareil.')}</p>
      ${fresh || entry ? '' : urlField}
      ${st && !(entry && gcheck.state === 'ok') ? `<div class="gw-state" role="status"><span class="dot ${st[0]}"></span><span>${st[1]}${gcheck.detail ? ` <span class="muted small">(${esc(gcheck.detail)})</span>` : ''}</span></div>` : ''}
      ${fresh ? '' : `<div class="row" style="gap:8px">${entry && dev.enabled ? '' : `<button type="button" class="btn ${dev.enabled ? '' : g ? 'primary' : ''}" data-act="dev-on">${dev.enabled ? t('Enregistrer l’adresse') : t('Activer l’accès mobile')}</button>`}
        ${dev.enabled ? `${entry ? '' : `<button type="button" class="btn" data-act="gw-check">${ic('refresh', 18, 2)}${t('Vérifier')}</button>`}<button type="button" class="btn danger" data-act="dev-off">${t('Désactiver')}</button>` : ''}<span class="grow"></span>
        <a class="btn" href="#/compte/appareils">${ic('phone', 18, 2)}${n ? tp(n, '{n} appareil', '{n} appareils') : t('Appareils')}</a></div>`}
      ${dev.enabled ? `<p class="hint">${t('Fichiers des projets, aperçu des sites : ces droits se donnent appareil par appareil, dans Mon compte › Appareils.')}</p>` : ''}
      ${g ? `<div class="gw-box stack"><div class="row" style="gap:12px"><b class="grow">${entry ? t('Connexion directe, sans passerelle') : g.local ? t('Passerelle installée, sans accès par Internet') : g.kind === 'direct' ? t('Passerelle installée sur ce serveur') : t('Passerelle installée avec {tool}', { tool: GKIND[g.kind] })}</b><button type="button" class="btn danger" data-act="gw-remove">${t('Retirer')}</button></div>${entry ? entryHelp() : g.local ? localHelp(g) : g.kind === 'direct' ? proxyHelp(g) : ''}</div>`
    : dev.enabled ? `<details class="gw-box" ${gbusy || gf.open ? 'open' : ''}><summary><b>${t('Installer une autre passerelle')}</b>${ic('chevronDown', 18, 2)}</summary><p class="hint">${t('Une passerelle installée autrement est déjà réglée : inutile si elle fonctionne.')}</p>${form}</details>`
      : `<div class="gw-box stack"><b>${t('D’où utiliser l’application')}</b>${form}</div>${local ? '' : `<div><button type="button" class="btn" data-act="dev-on">${t('J’ai déjà une passerelle : activer avec cette adresse')}</button></div>`}`}`;
    const d = $('details.gw-box', box);
    if (d) d.ontoggle = () => { gf.open = d.open; };
    $$('[name="gw-kind"]', box).forEach((r) => { r.onchange = () => { gf.kind = r.value; drawMobile(); $(`[name="gw-kind"][value="${gf.kind}"]`)?.focus(); }; });
    $$('[name="gw-from"]', box).forEach((r) => { r.onchange = () => { gf.from = r.value; drawMobile(); $('[name="gw-from"]:checked', box)?.focus(); }; });
    if ($('#gw-host')) $('#gw-host').onchange = (e) => { gf.host = e.target.value; };
    if ($('#gw-port')) $('#gw-port').oninput = (e) => { gf.port = e.target.value; };
  };
  const checkGw = async () => { try { gcheck = await api('GET', '/api/gateway/check'); } catch (_) { gcheck = null; } drawMobile(); };
  const findNets = async () => { nets = null; drawMobile(); try { nets = await api('GET', '/api/gateway/networks'); } catch (_) { nets = { addresses: [], firewall: '' }; } drawMobile(); };
  Promise.all([api('GET', '/api/devices'), api('GET', '/api/gateway')]).then(([d, g]) => { dev = d; gw = g; if (dev.enabled && gw.installed?.kind !== 'entry' && !/^http:/.test(dev.url)) gf.from = 'web'; findNets(); if (dev.enabled) checkGw(); }).catch(() => { /* rubrique vide */ });
  const devAct = async (method, path, body) => { try { dev = await api(method, path, body); gcheck = null; drawMobile(); toast(t('Enregistré')); if (dev.enabled) checkGw(); } catch (e) { fail(e); } };
  return {
    'gw-copy': async (el) => { try { await navigator.clipboard.writeText(el.dataset.text); toast(t('Copié')); } catch (_) { toast(t('Copie impossible')); } },
    'gw-nets': findNets,
    'gw-check': async (el) => { el.disabled = true; await checkGw(); },
    'gw-install': async () => {
      gbusy = true; drawMobile();
      try {
        gw = await api('POST', '/api/gateway', gf.from === 'local' ? { kind: 'local' } : { kind: gf.kind, url: $('#dev-url').value, host: gf.host, port: gf.port });
        toast(gw.installed.kind === 'entry' ? t('Accès mobile activé') : t('Passerelle installée'));
        if ($('#dev-url')) $('#dev-url').value = ''; // l'adresse enregistrée remplace celle du champ
        dev = await api('GET', '/api/devices');
      } catch (e) { fail(e); }
      gbusy = false; drawMobile();
      // Coolify et Dokploy téléchargent l'image et demandent le certificat : on regarde quelques fois
      if (gw?.installed && dev.enabled) for (let i = 0; i < (['direct', 'entry'].includes(gw.installed.kind) ? 1 : 8) && box.isConnected; i++) { await checkGw(); if (gcheck?.state === 'ok') break; await new Promise((r) => { setTimeout(r, 5000); }); }
    },
    'gw-remove': async () => { const entry = gw.installed?.kind === 'entry'; if (await confirmBox(entry ? t('Retirer la connexion directe ?') : t('Retirer la passerelle ?'), entry ? t('Les téléphones reliés ainsi ne pourront plus se connecter.') : t('Les téléphones ne pourront plus se connecter tant qu’une autre passerelle ne répond pas à cette adresse.'), t('Retirer'))) { try { gw = await api('DELETE', '/api/gateway'); dev = await api('GET', '/api/devices'); gcheck = null; drawMobile(); toast(entry ? t('Accès mobile désactivé') : t('Passerelle retirée')); if (dev.enabled) checkGw(); } catch (e) { fail(e); } } },
    'dev-on': () => devAct('PUT', '/api/devices', { enabled: true, url: $('#dev-url')?.value ?? dev.url }),
    'dev-off': async () => { const url = $('#dev-url')?.value ?? dev.url; if (await confirmBox(t('Désactiver l’accès mobile ?'), t('Les appareils sont déconnectés tout de suite. Ils restent dans la liste si tu le réactives.'), t('Désactiver'))) { devAct('PUT', '/api/devices', { enabled: false, url }); } },
  };
}
