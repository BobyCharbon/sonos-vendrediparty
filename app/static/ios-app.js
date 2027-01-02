// Barre d'onglets sur iPhone, app installée (bug iOS 26) — chargé en tête de page, avant tout affichage.
// Au lancement, iOS croit l'écran ~80 px plus court et pose la barre d'onglets trop haut (bande vide dessous),
// tant que la page n'est pas plus haute que l'écran PHYSIQUE : c'est pour ça que seul Jeux (page longue) la recalait.
// Les unités CSS (100vh, 100lvh…) suivent la hauteur erronée ; screen.height, elle, est juste.
// → La page fait toujours au moins la hauteur physique + 1 px (règle « html.ios-app body » de style.css).
// Voir CLAUDE.md et tests/e2e/test_ios_tab_bar.py. Ne jamais remplacer ça par 100vh / 100lvh / 100dvh.
// Pas de zoom (l'app doit se sentir native) : le viewport l'interdit déjà, mais Safari l'ignore ; on bloque donc
// aussi le pincement (gesturestart, propre à iOS). Le double-tap est coupé par « touch-action: manipulation » (style.css).
document.addEventListener("gesturestart", function (e) { e.preventDefault(); }, {passive: false});

(function () {
  var root = document.documentElement;
  // App VendrediParty de l'App Store : sans Casino ni Blackjack (jeux d'argent simulés, refusés par Apple pour un
  // compte individuel ; le serveur les refuse aussi, voir STORE_APP_MARK dans app/main.py).
  if (/PartyStore/.test(navigator.userAgent)) root.classList.add("party-store");
  // App iOS native (ios/) : la barre d'onglets est native (UITabBar, native-tabs.js) et la vue web s'arrête
  // au-dessus d'elle. Le bug ci-dessus ne concerne que l'app ajoutée depuis Safari : pas de correctif ici.
  if (window.PartyNative && window.PartyNative.tabs) {
    root.classList.add("native-tabs");
    // Clavier (lot C2, 23.12) : l'app raccourcit la vue web jusqu'au clavier APRÈS le toucher du champ (PartyApp.swift).
    // WebKit ne remonte qu'un champ que le clavier recouvre : celui qui était sous le futur clavier (« Chercher un lieu »
    // du formulaire) restait caché jusqu'à la première lettre. Quand la page ou le module Événements (iframe de même
    // origine) rétrécit, son champ actif caché revient au milieu de la partie visible, comme WebKit le fait d'habitude.
    follow(window);
    document.addEventListener("load", function (e) {
      if (e.target.tagName === "IFRAME") try { follow(e.target.contentWindow); } catch (err) { /* autre origine */ }
    }, true);
    return;
  }
  if (navigator.standalone !== true) return;  // seulement l'app installée sur l'écran d'accueil d'un iPhone / iPad
  root.classList.add("ios-app");
  function fit() {
    // screen.width / height ne s'échangent pas en paysage sur iOS : on prend le bon côté selon l'orientation.
    var landscape = window.matchMedia("(orientation: landscape)").matches;
    var h = landscape ? Math.min(screen.width, screen.height) : Math.max(screen.width, screen.height);
    root.style.setProperty("--ios-screen-h", h + "px");
  }
  fit();
  window.addEventListener("orientationchange", fit);
  window.addEventListener("resize", fit);

  function follow(win) {
    if (!win || win.__partyField) return;
    win.__partyField = true;
    win.addEventListener("resize", function () { revealField(win); });
  }

  // Seuls les conteneurs à défilement bougent, jamais html / body (en overflow: hidden dans le module : ils resteraient
  // décalés clavier fermé). Tests : tests/e2e/test_native_tabs.py ; essai réel : ios/PartyUITests/ClavierBandeUITests.
  function revealField(win) {
    var field = win.document.activeElement;
    if (!field || !(field.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(field.tagName))) return;
    var r = field.getBoundingClientRect(), h = win.innerHeight;
    if (r.top >= 0 && r.bottom <= h) return;
    var delta = Math.min((r.top + r.bottom - h) / 2, r.top);  // au milieu, son haut jamais caché
    for (var box = field.parentElement; box && Math.abs(delta) >= 1; box = box.parentElement) {
      if (!/(auto|scroll)/.test(win.getComputedStyle(box).overflowY) || box.scrollHeight <= box.clientHeight) continue;
      var before = box.scrollTop;
      box.scrollTop = before + delta;
      delta -= box.scrollTop - before;
    }
  }
})();
