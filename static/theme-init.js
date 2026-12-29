// Applique le thème et la langue avant l'affichage, pour éviter un flash.
(function () {
  var t = 'auto', lang = 'en', mini = false, d = document.documentElement;
  try {
    // Réglages gardés sous l'ancien nom du projet
    Object.keys(localStorage).forEach(function (k) {
      if (k.indexOf('helmshell.') !== 0) return;
      var n = 'blinkercode.' + k.slice(10);
      if (localStorage.getItem(n) === null) localStorage.setItem(n, localStorage.getItem(k));
      localStorage.removeItem(k);
    });
    t = localStorage.getItem('blinkercode.theme') || 'auto';
    mini = localStorage.getItem('blinkercode.side') === 'mini';  // barre latérale réduite aux icônes
    lang = localStorage.getItem('blinkercode.lang') === 'fr' ? 'fr' : 'en';  // anglais par défaut, voir i18n.js
    // Anciens choix de style et de couleur, retirés
    ['blinkercode.style', 'blinkercode.seed', 'blinkercode.accent', 'blinkercode.v4'].forEach(function (k) { localStorage.removeItem(k); });
  } catch (e) { /* stockage indisponible */ }
  if (t === 'auto') t = window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
  d.dataset.theme = t;
  d.dataset.style = 'helm';
  if (mini) d.dataset.side = 'mini';
  d.lang = lang;
})();
