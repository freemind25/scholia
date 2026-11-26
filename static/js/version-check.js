/* Scholia — détection de nouvelle version.
 *
 * Un onglet laissé ouvert après un déploiement continue d'exécuter l'ancien
 * JavaScript : les nouveaux modes (poster, diapositives, figure…) n'apparaissent
 * jamais. La page porte l'empreinte des assets au chargement ; on interroge
 * /api/version de temps en temps, et dès que l'empreinte serveur diffère on
 * propose un rechargement. Comme le HTML est servi en no-cache et que les
 * assets sont versionnés (?v=…), un simple reload suffit à tout rafraîchir.
 */
(function () {
  'use strict';

  var meta = document.querySelector('meta[name="scholia-version"]');
  if (!meta) return;
  var current = meta.getAttribute('content') || '';
  var banner = null;

  function build() {
    var bar = document.createElement('div');
    bar.className = 'version-bar';
    bar.setAttribute('role', 'status');
    bar.innerHTML =
      '<span class="version-bar-text">Une nouvelle version de Scholia est disponible.</span>' +
      '<button type="button" class="version-bar-btn">Recharger</button>';
    bar.querySelector('button').addEventListener('click', function () {
      location.reload();
    });
    document.body.appendChild(bar);
    requestAnimationFrame(function () { bar.classList.add('is-in'); });
    return bar;
  }

  function check() {
    if (banner || document.hidden) return;
    fetch('/api/version', { cache: 'no-store', headers: { 'Accept': 'application/json' } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data || !data.version || data.version === current) return;
        banner = build();
      })
      .catch(function () { /* hors ligne : on réessaiera */ });
  }

  document.addEventListener('visibilitychange', check);
  window.addEventListener('focus', check);
  setInterval(check, 90000);
  setTimeout(check, 12000);
})();
