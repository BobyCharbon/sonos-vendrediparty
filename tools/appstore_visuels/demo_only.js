// Captures App Store : la base de TEST est partagée avec les recettes. Sur la liste des événements, on ne garde que les
// cartes des événements de démonstration (demo_data.py). Seul masquage restant, indispensable : Léa répond « Pas présent »
// aux événements des autres recettes (pastilles justes, demo_data.py quiet), mais une sortie où l'on a répondu reste
// affichée dans « À venir » ; aucune donnée de Léa ne la retire sans toucher aux événements des autres.
// Pastilles (onglet Événements, « Sondages ») et bandeau des sondages : jamais touchés, ils viennent des données.
// Injecté par PARTY_DEBUG_JS (build de recette E2E_HOOKS seulement), jamais dans l'app de l'App Store.
(function () {
  var keep = ['Anniversaire de Zoé', 'Raclette chez Inès', 'Soirée crêpes de la Chandeleur', 'Karaoké de janvier', 'Week-end au chalet'];
  var card = /, (date à définir|aujourd|demain|hier|lun|mar|mer|jeu|ven|sam|dim|\d)/i;
  function clean(doc) {
    var path = doc.location.pathname.replace(/\/+$/, '');
    if (path !== '' && path !== '/events') return;  // la liste seulement (jamais la fiche)
    doc.querySelectorAll('[role="link"][aria-label]').forEach(function (a) {
      var label = a.getAttribute('aria-label') || '';
      // Bulles « Tes groupes » jamais touchées (« Groupe Les Lucioles, 1 non lus » ressemble à une carte).
      if (a.closest('[data-testid="group-bubbles"]')) return;
      if (!card.test(label) || keep.some(function (t) { return label.indexOf(t) === 0; })) return;
      var shell = a.parentElement && a.parentElement.parentElement;
      if (shell) shell.style.display = 'none';
    });
  }
  setInterval(function () {
    var frames = document.querySelectorAll('iframe');
    for (var i = 0; i < frames.length; i++) {
      try {
        var doc = frames[i].contentDocument;
        if (doc && doc.body) clean(doc);
      } catch (e) { /* autre origine */ }
    }
  }, 150);
})();
