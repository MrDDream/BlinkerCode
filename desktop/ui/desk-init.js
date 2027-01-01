// Avant l'affichage : noir OLED. Première ouverture : langue du système (theme-init.js prend l'anglais par défaut).
(function () {
  try {
    if (localStorage.getItem('blinkercode.lang') === null) {
      var l = /^fr\b/i.test(navigator.language || '') ? 'fr' : 'en';
      localStorage.setItem('blinkercode.lang', l);
      document.documentElement.lang = l;
    }
    if (localStorage.getItem('blinkercode.oled') === '1') document.documentElement.dataset.oled = '';
  } catch (e) { /* stockage indisponible */ }
})();
