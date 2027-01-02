// App iOS native (ios/) : la barre d'onglets est une vraie UITabBar, dessinée par l'app.
// La page reste la référence : elle décrit ses onglets à l'app (libellés, onglet actif, badges, plein écran)
// à chaque changement, et l'app lui renvoie les touchers (PartyTabs.select), qui passent par le même clic qu'ici.
// Sans pont natif (navigateur, app Android, PWA), ce fichier ne fait rien. Tests : tests/e2e/test_native_tabs.py.
(function () {
  const bridge = window.PartyNative && window.PartyNative.tabs;
  const bar = document.getElementById("tabs");
  if (!bridge || !bar) return;

  const DOT = "●";

  /** null : pas de badge ; "" : un point ; sinon le texte (nombre…). */
  function badgeOf(button) {
    const badge = button.querySelector(".badge");
    if (!badge || badge.classList.contains("hidden") || getComputedStyle(badge).display === "none") return null;
    const text = badge.textContent.trim();
    return text === DOT ? "" : text;
  }

  // Onglets que l'app peut afficher en natif. L'hôte aussi : l'app lui propose « Gérer la soirée » /
  // « Gérer les retours », qui rouvrent l'onglet de la page avec ses réglages. Réglages (account) : écran natif,
  // qui ouvre encore dans la page les écrans du compte pas encore natifs (profil, confidentialité…).
  const NATIVE_SCREENS = ["music", "feedback", "chats", "account"]; // <store-cut/>
  // App App Store et BETA, version 1.0 (décision de l'admin du 16.12) : ni Musique ni Jeux, jamais décrits à l'app.
  // « Ton avis » et la boîte « Retours » de l'hôte aussi (sortis de l'app, 16.12) : ni écran natif ni page décrite.
  // <store> const NATIVE_SCREENS = ["chats", "account"];
  // <store> const OUT_OF_APP = ["music", "games", "stats", "host", "feedback"];
  // fbIsAdmin est déclarée plus loin dans index.html : tant qu'elle n'existe pas, on est invité.
  const isHost = () => typeof fbIsAdmin === "function" && fbIsAdmin();

  function describe() {
    const soon = document.documentElement.classList.contains("events-soon");
    const host = isHost(), screen = document.body.dataset.tab || null;
    // Admin : « Retours » = la Boîte de réception de la page (02.12), jamais l'ancien écran natif. Réglages ne
    // s'allume pas dessous, sinon l'app couvrirait la page de ses Réglages natifs (TabBarState.nativeScreen).
    const webInbox = host && screen === "feedback";
    return {
      native: host ? NATIVE_SCREENS.filter((id) => id !== "feedback") : NATIVE_SCREENS,
      host,
      // Page affichée, y compris une page des Réglages sans bouton dans la barre (« Ton avis » : écran natif).
      screen,
      // Ligne « Ton avis » / « Retours » des Réglages natifs (sortie de la barre le 4.11) : libellé et pastille.
      feedback: typeof window.fbInfo === "function" ? window.fbInfo() : null, // <store-cut/>
      // <store> feedback: null,
      // Un jeu en plein écran masque la barre web (display: none) : la barre native suit.
      hidden: getComputedStyle(bar).display === "none",
      // Un écran derrière (couche de la page ou page du module) : bouton Retour de la barre verticale (iPhone Duo).
      back: !!(window.PartyBack && window.PartyBack.can()),
      // Onglet masqué par la page (« Ton avis » sans le droit d'écrire un avis) : absent de la barre native aussi.
      tabs: [...bar.querySelectorAll("button[data-tab]")].filter((button) => !button.classList.contains("hidden")).map((button) => ({ // <store-cut/>
      // <store> tabs: [...bar.querySelectorAll("button[data-tab]")].filter((button) => !button.classList.contains("hidden") && !OUT_OF_APP.includes(button.dataset.tab)).map((button) => ({
        id: button.dataset.tab,
        label: (button.querySelector("span")?.textContent || "").trim(),
        active: button.classList.contains("on") && !webInbox,
        badge: badgeOf(button),
        soon: ["events", "chats"].includes(button.dataset.tab) && soon,
      })),
    };
  }

  let sent = "";
  let pending = false;
  function send() {
    pending = false;
    const state = describe();
    const json = JSON.stringify(state);
    if (json === sent) return;
    sent = json;
    bridge.update(state);
  }
  // Plusieurs changements dans la même image (onglet + badge + titre) : un seul envoi.
  function schedule() {
    if (pending) return;
    pending = true;
    requestAnimationFrame(send);
  }

  new MutationObserver(schedule).observe(bar, { subtree: true, childList: true, characterData: true, attributes: true });
  new MutationObserver(schedule).observe(document.body, { attributes: true, attributeFilter: ["class", "data-tab"] });
  new MutationObserver(schedule).observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
  addEventListener("pageshow", schedule);
  addEventListener("party-nav", schedule);

  window.PartyTabs = {
    /** Toucher d'un onglet natif : même chemin qu'un toucher dans la page (clic délégué → showTab). */
    select(id) {
      const button = [...bar.querySelectorAll("button[data-tab]")].find((b) => b.dataset.tab === id);
      if (button) button.click();
      // Page sans bouton dans la barre (« Ton avis », sous Réglages) : ouverte directement, liens profonds compris.
      else if (typeof showTab === "function") showTab(id);
    },
    /** Bouton Retour de la barre verticale (iPhone Duo). */
    back() { window.PartyBack && window.PartyBack.go(); },
    /** La page a changé quelque chose hors de la barre (pastille de « Ton avis ») : nouvelle description. */
    refresh: schedule,
  };
  // Première description seulement une fois la page lue : sinon l'app App Store recevait d'abord l'onglet Musique, caché
  // juste après par index.html (STORE_APP), et le montrait un instant au démarrage (recette de nuit du 28.11).
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", send, { once: true });
  else send();
})();
