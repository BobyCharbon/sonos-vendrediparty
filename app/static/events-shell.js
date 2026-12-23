// Pont de navigation commun aux pages invités et admin. Aucune donnée de compte ici.
// Événements : ouverts à tous les comptes (décision du 04.11, fin du « Bientôt »).
window.PartyEvents = {
  target(params, admin = false) {
    const id = params.get('event') || '';
    // Billet QR scanné avec l'appareil photo du téléphone : l'entrée de l'événement le valide (organisateurs).
    const ticket = params.get('ticket') || '';
    const validId = /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(id);
    if (validId && /^[a-f0-9]{64}$/i.test(ticket)) return '/events/event/' + id + '/scan/' + ticket.toLowerCase();
    // Notification d'un message de la discussion (?chat=1) : la discussion de l'événement.
    if (validId && params.get('chat') === '1') return '/events/event/' + id + '/chat';
    // Souvenirs (24.11) : notification du dévoilement (?souvenirs=1) → la story ; photo signalée (?souvenirs=review) → relecture ;
    // « native » (app iPhone) : la story native est déjà ouverte, la fiche ne fait rien de plus (pas de didacticiel d'office).
    const souvenirs = params.get('souvenirs') || '';
    if (validId && (souvenirs === '1' || souvenirs === 'review' || souvenirs === 'native')) return '/events/event/' + id + '?souvenirs=' + souvenirs;
    if (validId) return '/events/event/' + id;
    // Agenda (17.11) : notification d'une demande de rendez-vous (?booking=<id>) → la demande dans l'Agenda.
    const booking = params.get('booking') || '';
    if (/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(booking)) return '/events/agenda?booking=' + booking.toLowerCase();
    // Pronos (17.11) : notification d'un prono (?prono=<id>) → le prono.
    const prono = params.get('prono') || '';
    if (/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(prono)) return '/events/prono/' + prono.toLowerCase();
    if (params.get('activity') === '1') return '/events/activity';
    // Page du module ouverte seule (invitation de groupe, prono…) qui rejoint Party : web/events/src/lib/partyShell.ts.
    const path = params.get('path') || '';
    if (window.PartyEvents.validPath(path)) return '/events' + path;
    return admin ? '/events/admin' : '/events/';
  },
  /** Chemin du module venu de l'adresse (`?path=`) : lettres, chiffres, / _ - et une requête simple. */
  validPath(path) {
    return /^\/[a-z0-9/_-]{0,160}(\?[a-z0-9=&_%.,:-]{0,300})?$/i.test(path) && !path.startsWith('//');
  },
  open(target) {
    const frame = document.getElementById('eventsFrame');
    const loading = document.getElementById('eventsLoading');
    if (!frame) return;
    if (!frame.hasAttribute('src') || target) {
      loading?.classList.remove('hidden');
      frame.addEventListener('load', () => loading?.classList.add('hidden'), { once: true });
      frame.src = target || '/events/';
    }
  },
  /** Membres déjà connectés : charge le module en arrière-plan pour connaître les réponses attendues. */
  preload() {
    let session = false;
    try { session = Object.keys(localStorage).some((k) => /^sb-.+-auth-token$/.test(k)); } catch { /* Stockage bloqué. */ }
    try { this.badge(Number(sessionStorage.getItem('vp_events_pending')) || 0); } catch { /* Stockage bloqué. */ }
    if (!session) return;
    const start = () => { if (!document.getElementById('eventsFrame')?.hasAttribute('src')) this.open(); };
    if ('requestIdleCallback' in window) requestIdleCallback(start, { timeout: 4000 });
    else setTimeout(start, 1500);
  },
  /** Pastille sur l’onglet Événements et, si l’app est installée, sur son icône. */
  badge(count) {
    const n = Math.max(0, Math.min(99, Number(count) || 0));
    document.querySelectorAll('[data-events-badge]').forEach((el) => {
      el.textContent = String(n);
      el.classList.toggle('hidden', n === 0);
      // Réponses attendues et nouveautés importantes pas encore ouvertes (avis a1d340ff00dd).
      el.closest('button')?.setAttribute('aria-label', n ? `Événements, ${n} à voir` : 'Événements');
    });
    try { sessionStorage.setItem('vp_events_pending', String(n)); } catch { /* Stockage bloqué. */ }
    try {
      if (n && navigator.setAppBadge) navigator.setAppBadge(n).catch(() => {});
      else if (!n && navigator.clearAppBadge) navigator.clearAppBadge().catch(() => {});
    } catch { /* Non pris en charge. */ }
  },
};

/**
 * Marges de sécurité à appliquer DANS le module (encoche, Dynamic Island, bords arrondis).
 * Le module va jusqu’en haut de l’écran : il reçoit la marge du haut et celles des côtés ;
 * la barre d’onglets de Party gère le bas.
 */
window.PartyEvents.frameInsets = function frameInsets() {
  const none = { top: 0, right: 0, bottom: 0, left: 0 };
  if (!document.body) return none;
  const probe = document.createElement('div');
  probe.style.cssText = 'position:absolute;visibility:hidden;pointer-events:none;'
    + 'padding:env(safe-area-inset-top) env(safe-area-inset-right) 0 env(safe-area-inset-left)';
  document.body.append(probe);
  const cs = getComputedStyle(probe);
  const rail = matchMedia('(min-width: 900px)').matches;  // rail d’onglets à gauche
  const insets = {
    top: parseFloat(cs.paddingTop) || 0,
    right: parseFloat(cs.paddingRight) || 0,
    bottom: 0,
    left: rail ? 0 : parseFloat(cs.paddingLeft) || 0,
  };
  probe.remove();
  // App iPhone sur iPad (mode compatible, iPadOS 26 et plus : User-Agent « iPad » + « PartyApp-iOS/ », vérifié le 23.12
  // sur le simulateur) : la pastille des boutons de fenêtre (● ● ●) couvre le coin haut gauche de la fenêtre, et toucher
  // le début de « ‹ Événements » ouvrait ces boutons au lieu de revenir (recette de la BETA 240). Le module descend
  // sous la pastille (zone morte jusqu'à ~72 pt) ; l'iPhone, l'iPhone Duo et le web ne changent pas.
  if (/PartyApp-iOS\//.test(navigator.userAgent) && /\biPad\b/.test(navigator.userAgent)) {
    insets.top = Math.max(insets.top, 32) + 40;
  }
  return insets;
};
// Hauteur réelle de la barre d’onglets (barre d’accueil comprise) : le module s’arrête pile au-dessus.
function measureTabs() {
  const tabs = document.getElementById('tabs');
  if (tabs) document.documentElement.style.setProperty('--tabs-h', `${Math.round(tabs.getBoundingClientRect().height)}px`);
}
function watchTabs() {
  measureTabs();
  const tabs = document.getElementById('tabs');
  if (tabs && 'ResizeObserver' in window) new ResizeObserver(measureTabs).observe(tabs);
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', watchTabs, { once: true });
else watchTabs();
// Rotation, changement de taille : le module relit ses marges.
['resize', 'orientationchange', 'pageshow', 'load'].forEach((type) => window.addEventListener(type, () => {
  measureTabs();
  const frame = document.getElementById('eventsFrame');
  try { frame?.contentWindow?.postMessage({ type: 'party-shell:insets' }, location.origin); } catch { /* Cadre pas encore chargé. */ }
}));

window.addEventListener('message', (event) => {
  if (event.origin !== location.origin || event.data?.type !== 'party-events:pending') return;
  window.PartyEvents.badge(event.data.count);
});
