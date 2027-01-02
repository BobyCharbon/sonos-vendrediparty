# Consignes pour Claude (sessions locales et corrections automatiques « claude-fix »)

## Branches
- Toute correction va sur `develop`. Jamais de code poussé directement sur `main` : l'admin teste sur le site
  de test puis merge lui-même `develop` → `main`.

## Barre d'onglets sur iPhone (bug iOS 26, app installée) — ne jamais le réintroduire
Symptôme : dans l'app installée sur l'écran d'accueil, au lancement sur un onglet à page courte (Musique,
Événements, Réglages, admin…), la barre d'onglets est posée ~80 px trop haut avec une bande vide dessous ; seul
Jeux (page longue) la recalait. Cause : iOS croit l'écran plus court tant que la page n'est pas plus haute que
l'écran PHYSIQUE. Les unités CSS (100vh, 100lvh, 100dvh) suivent cette hauteur erronée, et un défilement
programmé (scrollTo) ne corrige rien : deux fausses corrections l'ont prouvé.

Correction en place (à garder telle quelle) :
- `app/static/ios-app.js`, chargé en tête de index.html ET admin.html (avant style.css) : en app installée
  (`navigator.standalone`), ajoute `html.ios-app` et `--ios-screen-h` = hauteur physique (`screen.height`) ;
- `html.ios-app body { min-height: calc(var(--ios-screen-h, 100lvh) + 1px); }` (app/static/style.css) :
  vaut pour tous les onglets, sans liste ;
- tests : `tests/e2e/test_ios_tab_bar.py` (vrai navigateur : écran 844 px, viewport 765 px, chaque onglet de
  l'app et de l'admin doit dépasser l'écran physique) + `test_ios_installed_app_page_height_follows_the_physical_screen`.

Pour tout onglet, page installable ou vue plein écran, nouveau ou existant :
- ne jamais mettre `overflow: hidden`, `height: 100vh` / `100dvh` ou un `min-height` réduit sur `html` / `body` ;
- ne jamais remplacer `--ios-screen-h` par une unité CSS de viewport ;
- une nouvelle page installable (manifest) doit charger `/static/ios-app.js` en tête, comme index.html et admin.html ;
- un contenu plein écran = un panneau `position: fixed` au-dessus de la page (comme `.events-panel`),
  la page derrière gardant sa hauteur.

Un navigateur de bureau ne reproduit pas le bug lui-même : seul un vrai iPhone (app fermée puis rouverte) le confirme.

App iOS native (ios/, WKWebView) : la barre d'onglets y est une vraie UITabBar, sous la vue web. La page la décrit
(`app/static/native-tabs.js` → `window.PartyNative.tabs.update`) et l'app renvoie les touchers (`PartyTabs.select`).
`ios-app.js` ajoute alors `html.native-tabs` au lieu de `html.ios-app` (pas de bug iOS 26 dans une WKWebView) ;
la barre web reste dans le DOM, sans place ni visibilité. Un nouvel onglet = un bouton `#tabs [data-tab]` de plus
(icône SF Symbol dans `ios/Party/NativeTabBar.swift`). Tests : `tests/e2e/test_native_tabs.py`.

## iPhone Duo (pliable d'Apple, iOS 27.1, 18.11) — règles à garder
- Compilée avec un SDK < iOS 27.1, l'app tourne en mode compatibilité sur le Duo (petit iPhone entouré de noir). Le job
  iPhone de `ios-testflight.yml` tourne sur l'image GitHub `xcode-27`, Xcode épinglé (≥ 27.1) ; jamais `macos-15` ni
  `latest-stable` (test `test_testflight_builds_the_iphone_app_with_the_ios_27_1_sdk`). Cible minimale : iOS 16 ; toute API
  du Duo sous `#available(iOS 27.1, *)`. Cycle de vie par scènes (SwiftUI `App`) : exigé par les derniers SDK, à garder.
- Barre d'onglets : sur les autres iPhone, `NativeTabBar` (UITabBar en bas) inchangée. Quand le système veut une barre
  verticale (`traitCollection.verticalBarEdge`, lue par `VerticalBarEdgeReader` : écran extérieur, intérieur en paysage),
  `SystemTabBar` la remplace : un vrai `UITabBarController` aux écrans vides et transparents, par-dessus la page, qui ne
  prend que les touchers de sa bande (une UITabBar posée à la main ne passe JAMAIS à la verticale). Même pont
  (`PartyNative.tabs` / `PartyTabs.select`), la page décide toujours. La vue web ne change jamais de place dans l'arbre
  SwiftUI (sinon elle est recréée et la page rechargée au pliage).
- Éléments flottants natifs (« Réglages », « Vue invité », bulle de Zicou, `SecretCardsView`, `PartyNoticeView`) : zones
  sûres de CHAQUE côté (colonne de la barre d'état à droite sur l'écran extérieur), jamais seulement le haut ; jamais sur
  le pli (cartes de la Pyramide à droite du pli en livre, bulle au-dessus du pli posé en portable).
- Pont du pli (`ios/Party/Fold.swift`) : WebKit ne voit pas le pli. L'app pose sur `<html>` `data-posture`
  (closed / flat / book / laptop / half) et `--fold-x/-y/-width/-height` (px, seulement si un pli traverse la page),
  `window.PartyFold` et l'événement `party-fold` ; page principale seulement, rien sur un iPhone sans charnière. Mise en
  page d'après le pli (régions réservées), jamais d'après l'angle de la charnière (Apple : entrée de jeu seulement).
  `ios-app.js` / `html.native-tabs` inchangés.
- « Retour » en haut de la barre verticale (comme Safari, demande du 19.11) : chaque écran vide de `SystemTabBar` est
  dans un `UINavigationController` (son bouton de gauche monte dans la barre). Affiché seulement s'il y a un écran
  derrière : la page le dit (`state.back` de native-tabs.js = `PartyBack.can()` : pile `Nav`, ou module). Dans le module,
  il TOUCHE le bouton de l'écran, comme le doigt en haut à gauche (`lib/shellBack.ts` : bouton visible nommé Retour… /
  Annuler / Fermer, le plus haut à gauche ; feuille ouverte : son « Fermer » ; signaux `party-events:back` /
  `party-shell:back`) ; jamais `router.back()` à l'aveugle (fiche ouverte de l'extérieur : pas d'historique, bouton
  sans effet, retour de l'admin du 19.11). Sinon « ‹ Réglages » (`pageDetail`). Test réel : `test_retour_duo_browser_live.py`.
  Écrans natifs (Discussions, Musique) : leur propre retour. Tests : `testBackSitsAtTheTopOfTheVerticalBar…`,
  `test_back_of_the_duo_vertical_bar_follows_the_page_stack`.
- Écran ≥ 900 px dans l'app (Duo déplié) : la page ne garde pas la place de son rail web (caché), et le panneau des
  Événements / Discussions / Réglages prend toute la largeur (style.css, `html.native-tabs`, retour du 19.11 ; test
  `test_wide_screen_in_the_app_keeps_no_room_for_the_hidden_web_rail`).
- Portrait gardé dans project.yml (iPhone classiques) ; l'écran intérieur du Duo l'ignore : tout écran doit suivre toute
  taille, et le pliage / dépliage garder l'état (page, brouillon, partie).
- Tests : `PartyTests/DuoTests.swift` ; `PartyUITests/DuoTabBarUITests.swift` (simulateur « iPhone Duo » :
  `TEST_RUNNER_PARTY_DUO_UI=1 TEST_RUNNER_PARTY_DUO_VERTICAL=1` ; autre iPhone : sans `…_VERTICAL`). La charnière ne se
  règle qu'à la main dans Device Hub (aucune commande `simctl`) : écran intérieur, livre et portable sur le vrai Duo.

## Page Party ↔ module Événements (iframe)
- Une page ouverte de l'extérieur (app iPhone : `PartyEvents.open('/events/event/<id>/invite')`) doit mettre à jour
  `frameAt` (app/static/index.html) : sinon, au « prêt » du module, la page le renvoie à son ancienne page (bug de prod du
  06.11 : l'étape 2 « Qui est invité » se refermait). Test : `test_iphone_app_opens_step_two_in_the_party_page_and_it_stays_open`.
  Essai réel simulateur + base de TEST : `ios/PartyUITests/AIEventRealE2EUITests.swift` (ignoré sans son environnement).
  En configuration Release (comme l'App Store) : `xcodebuild test -configuration Release ENABLE_TESTABILITY=YES
  PARTY_SWIFT_CONDITIONS=E2E_HOOKS PARTY_BASE_URL=http://127.0.0.1:<port>` ; `E2E_HOOKS` ne va jamais dans project.yml
  ni dans un workflow (test `test_recette_hooks_never_reach_the_app_store_build`). Brouillon de recette : `"notify": false`
  (la base de TEST contient de vrais comptes).
- Étape 2 « Qui est invité » : un toucher sur « qui voit » publie (ou envoie pour validation) ; on invite APRÈS, l'événement
  en ligne. Jamais de lien « disponible à la publication ».

## Module Événements (web/events) — défilement tactile
- Jamais de règle `overscroll-behavior` ni `touch-action` sur `*` (web/events/scripts/postbuild.mjs). Sous Android,
  Chrome traite chaque carte en `overflow: hidden` comme un conteneur de défilement : avec
  `overscroll-behavior: contain`, le doigt posé sur une carte ne faisait plus défiler la liste (retour #10).
  `touch-action: pan-x pan-y` sur `*` ne corrige rien et bloque le zoom à deux doigts.
- Test réel : `test_android_finger_on_an_event_card_scrolls_the_list` (geste tactile Chrome, départ sur une carte).
  Tout bug de défilement / toucher doit d'abord être reproduit par un test de ce type avant d'être corrigé.
- Feuilles et fenêtres (Inviter, QR, Signaler, billet, payer, CGU, toute nouvelle) : `components/SheetGesture.tsx` —
  `useSheetDrag` (glisser vers le bas depuis la poignée / le titre, ou le contenu tout en haut, ferme), ✕ `SheetClose`
  en haut à droite, fond `SheetBackdrop` qui ferme, marge `useSheetTop` (jamais sous la barre d'état d'iOS, qui garde
  les touchers : la poignée ne s'attrapait pas). Une feuille ouverte prévient Party (`party-events:sheet`) qui cache la
  pastille de Zicou (elle couvrait le ✕, vidéo de l'admin du 06.11). Tests : `tests/test_sheets_touch_scroll_browser.py`,
  `ios/PartyUITests/InviteSheetScrollUITests.swift` (simulateur + base de TEST).
- Billets QR : option par événement (`events.tickets_enabled`, éteinte par défaut) activée par l'organisateur lui-même ;
  l'IA de création / modification (app/ai_events.py, ai_event_edit.py) ne l'active JAMAIS (hors de son schéma) ; un QR
  n'existe que si l'option est active ET le billet remis (`issue_event_ticket`, ou place payée confirmée).
- « Créer avec l'IA » en étapes (06.11) : 1 « La soirée » (l'IA ne demande JAMAIS qui inviter ni qui voit
  l'événement ; ce qui est dit spontanément n'est qu'un pré-réglage), récapitulatif + « C'est juste ? » ;
  2 « Qui est invité » (web `/event/<id>/invite`, brouillon public + lien en attendant) : le bandeau / choix « qui voit »
  (public + lien public par défaut, en surbrillance) est ICI, puis les invités, puis Publier ; 3 la fiche s'ouvre.
  Jamais de bandeau ni de choix de visibilité à l'étape 1. Accord IA, filtre de modération et droits inchangés.
- Lien d'invitation « Plusieurs » (11.11) : sans limite de places par défaut (∞ = 10000 en base, `create_event_invite(e, 0)`),
  − / + pour 50 à 2 places ; valable jusqu'au lendemain de l'événement (suit sa date, sondage sans date : 1 an), jamais de
  choix de durée à l'écran ; l'organisateur l'arrête quand il veut (« Arrêter », `revoke_invite_link`).
  Tests : `tests/supabase_live/test_lien_sans_limite_live.py`, `tests/test_invitations_v2_browser.py`.
- Menu de partage commun (avis 83ebee37aa0f, 11.11) : chaque invité a la carte « Invités » de l'organisateur avec les
  CHIFFRES seulement (jamais un nom, ni relance ni retrait), crée ses propres liens nommés (20 en attente au plus), les recopie
  et les arrête (`event_guest_list` vue `guest`, `create_event_invite`, `revoke_invite_link`, migration 20261111120000).
  Tout lien se nomme (« Plusieurs » compris) et se recopie (« Copier ») : le même lien, jamais un nouveau.
  Tests : `tests/supabase_live/test_partage_commun_live.py`, `tests/test_partage_commun_browser.py`.
- Accord de l'organisateur (12.11) : sans lien public (sur invitation, groupe, Membres Vendredi Party), la personne venue par
  le lien d'un INVITÉ attend l'accord (`event_join_requests`, `accept_invite` → `pending`, « À accepter » dans la carte
  Invités, `decide_join_request`) ; elle ne voit ni la fiche ni l'adresse avant. Seuls l'organisateur et les co-organisateurs
  (et `events.manage_all`) font entrer directement (`private.needs_approval`). Leur lien vaut accord, même après un refus (refus par erreur). Événement public : inchangé.
  Tests : `tests/supabase_live/test_invitation_accord_live.py`, `tests/test_invitation_accord_browser.py`.
- Relances (19.11, migration 20261119140000) : carte Invités repliée → « ↻ Relancer les N qui n'ont pas répondu » → confirmation
  → bilan (`NudgeSheet`) : prévenus par Party (`nudge_invitees`, une par jour, organisateurs et co-organisateurs) ou lien à
  partager (partage, WhatsApp, Messages, Copier, TOUJOURS appelés dans le toucher : Safari / l'app iPhone refusent
  navigator.share après une attente du réseau ; noté relancé une fois le partage parti). `private.has_app` = iPhone (APNs)
  OU webapp (Web Push, session ouverte) + notifications et « Invitations » allumées ; bloqué : ni notification ni partage ;
  terminé / date limite passée : refus. Texte « Invitation de X · Tu viens ? Réponds en un geste. ». Tests :
  `tests/supabase_live/test_relances_live.py` (push calculé par le code de send-push / send-web-push),
  `test_relances_browser_live.py`, `tests/test_relances_browser.py`.
- Web Push (send-web-push, retour de l'admin du 21.11 : relance à Lidia, webapp iPhone, acceptée par Apple en 8 s mais
  affichée 1 h plus tard) : `Urgency: high` pour toute notification (`normal` seulement pendant une pause, lune /
  Discussions) et TTL 24 h (`deliveryOptions`, target.ts). Jamais revenir à `normal` / 1 h : Apple attendait que
  l'iPhone se réveille de lui-même et jetait la notification après 1 h. Déployé en prod le 21.11 (Ok prod de l'admin).
  Test : `test_a_notification_is_pushed_right_away_and_kept_a_day`.
- Agenda (11.11) : partout la même méthode, le calendrier abonné « Vendredi Party » de la personne (un lien par personne,
  `calendar_feed_token(e, add)` / `calendar_feed`, `/api/calendar-feed/<jeton>.ics`) : ajouter un événement (bouton
  « Ajouter à mon agenda », « Valider mes dates ») l'y met, et l'agenda suit tout changement sans rouvrir Party. Ouvrir une
  fiche n'ajoute rien (add = false). Une fois l'agenda activé, chaque réponse Présent / Peut-être (ou vote Oui / Si besoin)
  y met l'événement toute seule (`private.feed_includes`), Pas présent l'en retire ; titre « [Peut-être] » / « [Si besoin] ». Fichier .ics ponctuel / calendrier natif de l'app seulement en secours.
  Choix de l'agenda (avis du 19.11) : hors iPhone, jamais Google d'office (`AgendaChoices` : Apple, Google, Outlook, « Samsung
  ou autre » = lien copié + ICSx⁵, « Juste cet événement ») ; « ✓ Dans ton agenda » veut seulement dire « lu par un agenda » :
  « Pas dans ton agenda ? Le rajouter » et Réglages › Agenda Vendredi Party (`/settings/calendar`, `calendar_feed_link`).
  Tests : `tests/test_calendar_feed.py`, `tests/test_calendar_poll_dates.py`, `tests/supabase_live/test_agenda_abonnement_live.py`.
- Groupes : on ne réserve un événement qu'aux groupes dont on FAIT PARTIE, « Membres Vendredi Party » compris
  (écrans : `choosableGroups` / `mayUseVip`, assistant IA ; base : migration 20261106090000, triggers
  `guard_event_group` et `guard_event_vip_visibility`). Un admin (events.manage_all) garde tous les groupes.
- Étape 2 « Qui est invité », carte « 👥 Des groupes » (avis 8eb031acd60f, 13.11) : on coche les Membres Vendredi Party et/ou
  un ou plusieurs groupes, puis « Publier pour … » (jamais de publication au premier toucher pour les groupes) ; un seul
  « Prévenir » pour tous les groupes cochés. Public et « Sur invitation » publient toujours d'un toucher.
- Paiement (maquette validée le 15.11, migration 20261115120000) : l'organisateur choisit « On me paie » (défaut, lien
  facultatif : Revolut…), « Paiement en ligne » (lien https obligatoire : billetterie) ou « Sur place » (`events.payment_mode`,
  `payment_url`). « On me paie » : la personne note « J'ai payé », l'organisateur confirme « Reçu ✓ » (jamais payé sur sa
  seule parole : une place payée remet le billet QR). En ligne (demande du 19.11, migration 20261119180000) : « J'ai payé »
  se note et compte sans « Reçu ✓ » (« ✓ Payé en ligne », liste « Ont payé » chez l'organisateur), mais ne passe jamais la
  place en `paid` (pas de billet QR sur sa parole). Sur place : aucun « J'ai payé » ni « Reçu ✓ » (`declare_ticket_payment`
  refuse) ; l'entrée peut cocher « payé ». Un organisateur qui encaisse sur son site : « On me paie » + son lien. L'IA ne
  choisit jamais le mode. Le lien de l'événement remplace celui du même service dans le profil (un seul « Payer avec Revolut »).
  Tests : `tests/supabase_live/test_paiement_mode_live.py`, `test_paiement_mode_browser_live.py` (recette réelle),
  `test_event_tickets_browser.py`.
  « A payé ✓ » (20.11) : dans la carte « Paiements » de la fiche, l'organisateur coche lui-même qui a payé (sur le site
  ou à lui, sans l'avoir noté) et peut « Annuler » (`set_ticket_paid`, « On me paie » et en ligne) ; l'invité ne se note
  jamais payé lui-même. Tests : `test_the_organizer_marks_a_guest_as_paid_from_the_event`,
  `test_the_organizer_marks_paid_himself_and_a_guest_cannot`.
  « Paiement ouvert » (16.11, migration 20261116130000, `events.payment_open`, allumé par défaut) : l'organisateur prépare
  tout puis l'allume ; éteint, les invités voient « ⏳ paiement bientôt possible » sans lien ni bouton, `event_pay_info`
  ne donne aucun lien, `declare_ticket_payment` refuse « J'ai payé ». Tests : `test_paiement_mode_live.py`,
  `test_event_tickets_browser.py`, `test_event_organizer_browser.py`.
  L'allumer prévient les « Présent » pas encore payés (« 💳 Le paiement est ouvert », texte générique : place, billet,
  réservation ; seulement si l'organisateur garde « Prévenir les participants à l'ouverture », `events.payment_open_notify`,
  allumé par défaut ; interrupteur `event_changed`, une fois par personne, jamais « Sur place » ; migration 20261117135000,
  `test_paiement_ouvert_notification_live.py`).
  Tout lien de paiement est un vrai lien (`Button href` → `<a target="_blank">`), jamais `Linking.openURL` / `window.open`
  depuis un toucher : Safari en navigation privée l'ignorait (avis du 16.11). La fiche reste ouverte derrière.
- Bar : devise du bar par événement, francs (défaut) ou euros (« Options » › Devise, `event_bars.currency`,
  `bar_set_currency`, migration 20261116090000), choisie avant les premières commandes payantes ; montants affichés
  (`barChf` / `barUnit`), messages de la base (`private.bar_chf(n, e)`) et carte Wallet suivent. Tests :
  `test_bar_options_live.py`, `test_bar_options_browser.py`, `test_bar_wallet.py`.
  Carte Wallet du bar : chaque geste qui change le solde ou « À servir » (commande, service, annulation, correction,
  remboursement confirmé, réglages) prévient l'iPhone aussitôt (`walletAfter` dans lib/bar.ts → `/api/wallet/notify`) ;
  la base redate le pass, mais sans ce signal Cartes gardait l'ancien solde (bug du 16.11).
  Récapitulatif de la soirée (organisateurs, 16.11, migration 20261116100000) : « 📄 Récapitulatif de la soirée » dans
  « Gérer le bar » → qui a pris quoi (articles, quantités), montant, remboursé, reste dû ; par article ; barmans ; tris
  (doit le plus, a pris le plus, plus commandé…) ; en direct toute la soirée ; « Exporter en PDF » (lib/pdf.ts, écrit à la
  main, aucune bibliothèque : partagé sur téléphone, téléchargé sinon). Tests : `test_bar_recap_live.py`,
  `test_bar_options_browser.py`. Bar et Discussions allumés en prod le 16.11.2026 (BAR_ENABLED / DISCUSSIONS_ENABLED dans compose.yaml de la stack) ; migrations du bar appliquées.
  Notification « verre servi » (16.11, migration 20261116120000) : titre « 🍹 Barman : −2 Vodka Red Bull », texte « Servi par
  … · 9 CHF · à rembourser : … · soirée » : se comprend sans l'ouvrir ; coupable (« Bar : verres servis », web et iPhone).
- Temps réel de l'événement (avis du 16.11, migration 20261116110000) : bar, billets, paiements et covoiturage passent par
  des fonctions, invisibles du temps réel Supabase. Chaque changement écrit un signal `live_pings` (personne, événement,
  sans contenu ; RLS : on ne lit que les siens) pour chaque personne concernée ; `useLivePing(eventId, reload)` (lib/data.ts)
  relit l'écran aussitôt (fiche, billet, tous les écrans du bar). Toute nouvelle table « par fonctions » visible sur la fiche
  ou dans le bar = un déclencheur `live_ping`. La relecture régulière reste en secours. Test : verre servi visible chez
  l'invité en ~1 s (`test_a_served_glass_shows_on_the_guest_screen_without_reloading`, `test_bar_recap_live.py`).
  TOUT l'événement en temps réel (avis du 16.11, migration 20261116140000) : chaque table de l'événement a le déclencheur
  `event_changed` → signal sans contenu sur le canal public `event:<id>` (`private.party_signal`, une fois par transaction),
  suppressions comprises (le temps réel par tables ne voit pas une suppression filtrée : vote ou « J'amène » retiré). Liste :
  canal `events` ; rôle / statut / groupes d'une personne : `user:<id>` (`access_changed`, droits relus par auth.tsx) ;
  droits des rôles : `access`. Côté web : `useSignal` / `useLivePing` (lib/data.ts). Toute nouvelle table de l'événement
  = ajoutée à la liste de `event_changed`. Test réel : `tests/supabase_live/test_temps_reel_tout_browser_live.py` (~0,9 s).
- Covoiturage (avis 34d5c07f2e56, 13.11, migration 20261113090000) : option de l'organisateur (`events.carpool_enabled`,
  éteinte par défaut, jamais allumée par l'IA) ; seuls les participants (Présent / Peut-être) et les organisateurs y prennent
  part, tout par les fonctions `carpool*` (table sans accès direct, places comptées sous verrou, ville filtrée comme un nom,
  CGU) ; « Pas présent » fait quitter le covoiturage. Carte `CarpoolCard` (« Je conduis » : 4 places par défaut). Aucun argent ni partage de frais ici.
  Tests : `tests/supabase_live/test_covoiturage_live.py`, `test_covoiturage_browser_live.py`, `tests/test_covoiturage_browser.py`.
- « Fixer cette date » demande toujours « Fixer la soirée au … ? » (Confirmer / Annuler, avis ebfbd8e94fa5, 22.11 : toucher
  par erreur). Test : `test_fixing_a_poll_date_asks_for_a_confirmation`.
- Date fixée (bouton « Fixer » ou formulaire) : les créneaux du sondage et leurs votes ne sont JAMAIS effacés (cachés ;
  repasser en « Date à définir » les retrouve). Le formulaire les effaçait : votes du paintball perdus (prod, 13.11).
  Test : `test_editing_a_fixed_date_keeps_the_poll_dates_and_their_votes`. Ces créneaux cachés ne comptent nulle part en date
  fixe : agenda (votes pris seulement en sondage, migration 20261115230000), IA de modification (`draft_of`). Recette réelle :
  `tests/supabase_live/test_sondage_date_fixee_browser_live.py`.
- Événements récurrents (demande du 16.11, migration 20261116170000) : « Répéter » sous la date (chaque jour, semaine,
  2 semaines, mois, année ; « Jusqu'au » facultatif), `set_event_recurrence` (organisateurs de l'événement ET droit `events.recurring` : Admin, Co-admin, Organisateur au départ,
  réglable dans Rôles et droits ; l'arrêter : tout organisateur ; la règle part de CET événement).
  UNE seule date à la fois : `private.spawn_series` (pg_cron, 5 min) crée la suivante seulement quand la précédente est
  terminée (sa fin, sinon le lendemain 0 h), en recopiant la DERNIÈRE (options, groupes, invités un à un, co-organisateurs,
  étiquettes, « qui amène quoi » de l'organisateur ; jamais réponses, votes, messages, billets, bar, covoiturage, liens) ;
  publiée comme un événement neuf (invités un à un prévenus, public silencieux, jamais d'annonce au groupe). Mois comptés
  depuis la 1re date, heure de Suisse. Fiche « 🔁 … · la suivante s'affiche après celle-ci », carte 🔁.
  Tests : `tests/supabase_live/test_evenements_recurrents_live.py`, `test_a_weekly_event_is_set_from_the_form…`.
- Discussion de l'événement façon WhatsApp (demande du 16.11, migration 20261116180000) : app iPhone = écran NATIF
  (`ConversationView`, le même que Discussions : `ChatsStore(forEvents: true)`, routes `/api/account/event-chat/*`,
  app/event_chats.py) ouvert par `PartyNative.chat.openEvent(id)` (fiche › Discussion, page `/event/<id>/chat`, notification
  `?tab=events&event=<id>&chat=1` : send-push / send-web-push) ; web = `GroupChat` mode `event`. Séparateurs de jours,
  séries par personne, heure dans la bulle, @citations en couleur, citation → message d'origine, bouton ↓, bandeau des
  annonces et épinglés (1/N), annonce en carte, photos et vocaux (dossier `<événement>/` de chat-photos).
  @toutlemonde (invités + participants) et @present (Présent / Peut-être) : organisation de l'événement et admins /
  co-admins seulement (`private.event_chat_staff`) ; annonce = 📣 ou @annonce (épinglée, notifiée à tous). La base décide
  d'après le texte (`guard_message_change`), l'app ne fait que proposer. Les invités sans réponse ne sont listés qu'à
  l'organisation (`event_chat_people`). @surnom (avis f0e2fd838ab8, 22.11, migration 20261122131000) : TOUT participant
  cite l'organisation, les Présent / Peut-être et, hors événement public, les invités sans réponse ; jamais en blocage
  (`event_chat_taggable` = suggestions web / iPhone, champ `taggable` d'app/event_chats.py ; la garde ne garde que
  ceux-là dans `mentions`) ; l'invité sans réponse cité est notifié (sans « Répondre »). Temps réel natif : signal `event:<id>`. Tests : `test_discussion_evenement_live.py`,
  `test_discussion_evenement_browser_live.py`, `tests/test_event_chats_native.py`, `tests/test_event_chat_browser.py`,
  `EventChatTests`, recette `RecetteDiscussionUITests` (Release + serveur local + base de TEST).
- Discussions, son et photos (avis c54e83dc5130 et 48a0eefd44ce, 22.11) : ouvrir Discussions ou une conversation ne touche
  JAMAIS à `AVAudioSession` (l'ancien `warmUp` du micro coupait Spotify) ; seuls le toucher du micro (`VoiceRecorder.start`)
  et la lecture d'un vocal (`VoicePlayer.toggle`) l'activent, rendue ensuite avec `.notifyOthersOnDeactivation`. Aucun
  média en lecture automatique sur le web. Toucher une photo de bulle (groupe, événement, à deux ; annonce comprise) =
  plein écran `EventChatPhotoViewer` (zoom, glisser vers le bas, « Enregistrer » dans Photos, partage) ; web : `PhotoViewer`
  `save` (partage du téléphone, sinon téléchargement). Test : `tests/test_chat_media_audio.py`.
- Discussion d'un événement RÉSERVÉE à ceux qui viennent (décision de l'admin du 19.11, migration 20261119120000) : Présent /
  Peut-être et l'organisation (créateur, co-organisateurs, admins : `private.event_chat_member`, `event_chat_open`) la voient
  dans Discussions, la lisent (RLS « lire messages »), y écrivent, la trouvent et en reçoivent les notifications ; pas répondu
  ou Absent : rien (fiche : « réponds Présent ou Peut-être pour la rejoindre », `CHAT_FOR_GUESTS` web et serveur). @toutlemonde
  et les annonces ne touchent donc plus les invités sans réponse. Recherche des Discussions : « Événements »
  (`chat_event_search`, mes événements même sans message) et « Messages » (`chat_search`). Tests :
  `tests/supabase_live/test_discussion_evenement_presents_live.py`, `test_discussions_recherche_evenements_live.py`.
- Sondages de la fiche (19.11, migration 20261119170000) : juste sous « Tu viens ? » ; sur un événement à date fixe, on ne
  vote qu'après Présent ou Peut-être (organisation et admins toujours : `private.event_chat_member`, déclencheur
  `poll_votes_presence`, refus `present_required`) ; sinon « Réponds Présent ou Peut-être pour voter. ». Sondage de dates :
  inchangé. Tests : `tests/supabase_live/test_sondage_presents_live.py`, `test_a_poll_asks_to_answer_present_or_maybe_before_voting`.
- Réponses (20.11, migration 20261120090000) : l'organisateur n'est prévenu que de « vient » / « peut-être » (réponses
  regroupées `flush_rsvp_digests`, lien d'invitation `link_join`) ; « ne vient pas » ne notifie jamais. Tests :
  `test_rsvp_digest_live.py`, `test_lien_invitation_reponse_live.py`.
- Public par défaut (formulaire et IA) ; un événement public ne prévient JAMAIS personne à sa publication (base : `events_public_silent`, 20261106200000).
- Modifier un événement (avis 27b5eea5121c, 20.11, migration 20261120200000) : notification seulement quand le LIEU change
  (nom, sinon adresse ; espaces ignorés), la DATE de début d'une date fixe (à la minute), ou le retour au sondage. Titre = le
  nom de l'événement ; texte = une phrase par changement (demande de l'admin) : « La date a été modifiée au 05.12 à 20:30. »,
  « Le nouveau lieu de l'événement est Salle B. ». Description, titre, prix, heure de fin, lien du lieu : rien.
  La date est gardée exprès (venir le mauvais jour). Les sondages gardent « Nouveau sondage » (notify_poll). Test :
  `test_only_place_date_or_a_new_vote_tell_participants_of_a_change` (test_notifications_recette_live.py).
- Activité (la cloche, avis 85cd4af01e3e) : glisser une notification NON lue de droite à gauche (≥ 80 px) la marque lue
  sans l'ouvrir ; un toucher l'ouvre toujours (et la marque lue, comme « Tout marquer lu » pour VoiceOver : react-native-web
  ignore accessibilityActions). Test réel au doigt :
  `test_swiping_a_notification_left_marks_it_read_without_opening_it`.
- Photo de profil en grand (avis 163be6ce5df6) : toucher la photo du mini-profil ou de la fiche l'ouvre en plein écran, le
  fichier enregistré (1024 px), jamais une miniature ; zoom (iPhone : pincer / double toucher ; web : double toucher puis
  glisser pour se déplacer), glisser vers le bas, toucher hors de la photo ou ✕ ferme.
  Web `PhotoTap` (components/ProfilePhotoViewer.tsx), iPhone `opensProfilePhoto` (Chats/People/ProfilePhotoViewer.swift).
- Discussions, ordre des épinglées (avis e75a1d5af3ee, migration 20261120200100) : `reorder_chat_pins` réécrit les pinned_at
  de MES épingles (la première = à gauche) ; iPhone : « Réorganiser les épinglées » (appui long d'une tuile ou « … »,
  `ChatPinOrderSheet`), web : « Déplacer à gauche / à droite » (appui long). Tests : `test_pinned_chats_follow_the_order_i_choose`,
  `test_pinned_chats_move_left_and_right_and_the_order_stays`.
- iPhone, tuiles épinglées : JAMAIS de `.contextMenu` ni de `Menu` sur une tuile. Toutes les tuiles sont dans UNE ligne de
  la `List`, où iOS ne garde qu'un menu contextuel (l'appui long ouvrait le menu de la PREMIÈRE tuile : « Désépingler »
  touchait la mauvaise discussion) ; un `Menu` s'ouvrait sous le doigt et se choisissait en le levant. Appui long =
  `confirmationDialog` des actions de CETTE tuile (`tileActions`). Recette : `RecetteAvis2011UITests` (Release + TEST).
- Tout ✕ en `position: absolute` dans une feuille web a `zIndex` : le ✕ du menu d'une discussion était recouvert par la
  ligne du nom et ne fermait rien (recette du 20.11).

## Avis du 13.11.2026 (à garder)
- Ouverture de l'app (web, iPhone, Android plus tard) : toujours l'onglet Événements (`startTab()`, index.html), sauf au
  milieu d'une partie (dernier onglet Jeux + partie en cours). Les tests qui veulent Musique la touchent eux-mêmes.
- « Nouveau compte » (migration 20261113100000) : ceux qui ont `members.approve` sont prévenus quand un profil devient
  complet, une seule fois ; interrupteur `notification_prefs.member_signups` (web + iPhone, section « Comptes et
  modération »), respecté par `web_push_allowed`. Tests : `tests/supabase_live/test_nouveau_compte_live.py`.
- Origine des inscriptions (avis 01da90202166, 22.11, migration 20261122133000) : `private.signup_sources` (compte < 24 h) :
  lien d'événement / de groupe / personnel (noté par la base : `note_invite_join`, `invite_link_arrivals`, avec qui), lien
  « Partager » ou directe + plateforme (`note_signup`, appelé à la connexion : web sign-in.tsx, iPhone /api/account/verify) ;
  un lien l'emporte sur « Partager » qui l'emporte sur directe ; comptes d'avant = « Inconnu ». Lecture : droit
  `members.signup_source` (Admin ; `admin_signup_sources`, `admin_signup_stats`) : fiche « Inscrit via … » (web member/[id],
  iPhone MemberDetailView) et compte par source dans Membres. Tout nouveau lien d'inscription = une source de plus.
  Tests : `tests/supabase_live/test_origine_inscription_live.py`, `tests/test_origine_inscription_browser.py`.
- Bandeau « Ne rate rien de cet événement » en haut de la fiche (`NotifyBanner`) tant que les notifications de CET appareil
  sont éteintes ; app iPhone : `PartyNative.push.enable()` (demande d'iOS + abonnement ; refusées : Réglages d'iOS).
- Groupes : « Inviter avec un lien » (lien réutilisable du groupe) en haut de son groupe, web et iPhone ; le groupe s'ouvre
  juste après sa création. Qui ouvre le lien rejoint directement (connexion SMS et profil d'abord).
- Recette simulateur de ces avis : `ios/PartyUITests/RecetteAvisUITests.swift` (serveur local + base de TEST).
- Date de création (« Événement créé le … · modifié le … », « Sondage créé le … ») tout en bas de chaque fiche (`createdLine`).
- « Lieu à définir » (avis 2237524ab14b) : dit à l'IA, la date est réservée sans lieu (`place_kind` « later », `LATER_PLACE`
  en base, aucune question d'adresse, pas d'itinéraire sur la fiche) ; un lieu dit exige toujours son adresse complète
  confirmée. Tests : `test_place_to_be_defined_*`, `AIEventPlaceLaterTests`, recette `test8AIPlaceToBeDefined`.

## Message pour tout le monde et mises à jour (avis eb710b132330, 13.11.2026)
- Réglages › « Annonce et maintenance » (Root / Admin, web `notice-admin.js`, iPhone ligne native → page `notice`) :
  Maintenance (écran qui couvre l'app, sauf chez l'admin : bandeau « Gérer »), Information, Annonce (bandeau en haut,
  ✕ par message). Serveur : `app/notice.py`, `/api/notice` (public), `/api/admin/notice` (session admin, journal).
- Affichage : `app/static/notice.js` en tête de index.html ET admin.html (avant tout appel au serveur) ; sur tous les
  onglets ; nouveau message aussitôt par le flux `/api/events` (événement `notice`) et l'en-tête `X-Party-Notice`.
  App iPhone : `PartyNative.notice.update` → `PartyNoticeView` natif par-dessus tous les écrans (Réglages compris).
- Mise à jour du serveur : TOUJOURS `deploy/update.sh prod|test` (pose « Mise à jour en cours » avant de redémarrer,
  le serveur revenu l'efface ; l'annonce de l'admin est gardée à part). Serveur injoignable (502/503/504, flux coupé) :
  « Mise à jour en cours » / « Party ne répond pas », réessai tout seul ; jamais « injoignable ». iOS : `OfflineView`
  (réessai automatique, page d'erreur du relais jamais affichée).
- Fin de la maintenance ou serveur revenu (15.11) : `notice.js` recharge TOUTE la page (`location.reload()`), web et app
  iPhone ; sinon la page garde l'ancienne version et Jeux / Événements restent vides. Ne jamais retirer ce rechargement.
- Tests : `tests/test_notice.py`, `tests/e2e/test_notice.py` (serveur arrêté puis relancé), `PartyNoticeTests`.

## Jamais coincé hors de Party (retour de l'admin du 19.11 : invité du paintball sans moyen de voir les autres événements)
- Le module Événements ouvert SEUL (pas dans le cadre `#eventsFrame` : lien, agenda, app iPhone ouverte par un lien) ne
  garde que les pages qui doivent l'être : invite, share, group-invite, join, prono-invite, sign-in, welcome, terms,
  privacy, admin (`ALONE`, web/events/src/lib/partyShell.ts). Toute autre page repart aussitôt dans Party, même page
  (`leaveIfAlone(path)` dans _layout.tsx, chemin du ROUTEUR, jamais `location.pathname` qui est en retard) ; jamais
  pendant le passage par « / » juste après la connexion quand un lien attend (`toLink`, `LINK_INTENT`) : sinon la
  réponse de l'invité était perdue (recette du 19.11). Fins de parcours : `openInParty(path)` (« Voir l'événement »,
  « Découvrir Party » de « Demande envoyée »). Party ouvre `?tab=events&event=<id>` ou `&path=<chemin>`
  (`PartyEvents.validPath`, gardé au rechargement). Tests simulés du module seul : `localStorage.party_module_alone = '1'`
  (`mock_services`). Recettes réelles : `test_inconnu_jamais_coince_browser_live.py`, aides `tests/supabase_live/party_shell.py`.

## Inscription des invités (avis 39f148377a8f, 10.11.2026) — profil complet, parcours normal
- Toute personne invitée (lien d'invitation, lien public « Partager », groupe) passe par la connexion NORMALE de l'app
  (`/sign-in` : pays, numéro, code SMS), puis « Faisons connaissance » (`IdentityForm` : prénom, nom, surnom ; photo
  facultative ; CGU au premier surnom), puis revient à l'invitation (intention gardée, `lib/inviteIntent.ts`, 10 min).
  Plus jamais de compte « au prénom seul » : `accept_invite` refuse `profile_required` (migration 20261110090000).
- Sondage de dates : on vote les dates (jamais « Présent » sur la page publique d'un sondage) ; la carte compte les
  votants (`voters`). La purge des invités légers compte les votes (bug du paintball : votants effacés avec leurs votes).
- La base refuse toute réponse (`rsvps`) ou vote (`date_votes`) CRÉÉ pour soi avec un profil incomplet (`profile_required`,
  déclencheurs `rsvps_identity` / `date_votes_identity`, migration 20261110100000) ; l'organisateur note toujours une présence
  (`set_rsvp_for`). Photo jamais exigée : « vivement conseillée » (web et iOS, `test_photo_facultative.py`).
- Recette réelle du 10.11 (migration 20261110100100) : un lien « Après l'événement » suit la date fixée (`follows_event`) ;
  supprimer l'événement supprime ses liens ; un votant retiré du groupe garde le sondage ; on quitte soi-même un groupe
  (jamais Membres Vendredi Party). Dans Party installée (app iPhone, écran d'accueil), rien ne propose d'installer Party
  (`insideInstalledApp`). Lien « Partager » rechargé : l'adresse garde `?tab=events&event=<id>` (jamais un billet).
  Tests : `test_invitations_recette_live.py`, `test_reponse_profil_complet_live.py`, `test_invitations_recette_browser.py`,
  `test_shared_link_reload_browser.py`.
- Tests : `tests/supabase_live/test_inscription_complete_live.py`, `test_inscription_complete_browser_live.py` (vrai
  navigateur ; base de TEST ou copie locale via PARTY_TEST_SUPABASE_URL / PARTY_TEST_DB_CONTAINER / PARTY_TEST_EVENTS_DIST).

## Avis (liste commune site de test ↔ prod, 22.11)
- Une seule liste, gardée par la prod (`app/feedback_remote.py`, `/api/feedback-sync`). « Mes avis » d'une personne : ceux
  de l'appareil (`guest_id`) ET ceux de son compte sur l'autre site / l'autre app (`owner` = HMAC du numéro avec
  FEEDBACK_SYNC_SECRET, `feedback_owner`, jeton en en-tête `Authorization`, jamais dans l'adresse). Test : `tests/test_feedback_sync.py`.
- Écran admin des avis = « Boîte de réception » (maquette 1, 02.12, `app/static/feedback-admin.js`, web et /admin) :
  8 étapes (`STAGES` d'app/feedback.py : À trier, À décider, À étudier, À faire, En cours, À vérifier, Plus tard, Classé)
  qui REGROUPENT les 11 statuts ; jamais de nouvelle clé de statut ni de nouveau champ stocké (la prod garde la liste et
  refuse l'inconnu). « Classé » demande Terminé / Pas retenu (l'auteur est prévenu, confirmation). « ＋ Nouvel avis » :
  texte mis au propre par l'IA (`/api/admin/feedback/ai`, accord une fois, sujet `admin:host`), texte d'origine gardé.
  App App Store / BETA TestFlight : ni « Ton avis » ni Boîte depuis la 1.0 (16.12, lot D : la Boîte se gère sur le site,
  `FEEDBACK_IN_APP`) ; la BETA locale garde l'écran natif (l'arrangement du 04.12 ne vaut plus que là). Test : `test_music_is_native_for_everyone_and_the_host_keeps_his_tools`. Test : `tests/e2e/test_feedback_tab.py`.
- Claude (session, script, workflow « claude-fix ») ne lit, ne résume ni ne traite QUE les avis `claude_ok` (accord IA de
  l'auteur, `may_send_to_claude`) et ceux de l'admin ou de Claude ; les autres restent à l'admin seul (politique de
  confidentialité : « Sans accord, ton avis reste chez l'administrateur » ; contrôle Apple du 15.12, 5.1.2(i)).
- Quand Claude travaille sur un avis : le passer « En cours » (`progress`) dès le début, puis « À vérifier » (`verify`) dès que
  c'est sur le site de test ; jamais laissé « Prêt à faire » pendant le travail (`set_fields(ids, {"status": …}, by="claude")`
  par `main.feedback` du conteneur `vendrediparty-test`).

## Jeux — requêtes simultanées
- Tous les téléphones interrogent la partie chaque seconde, en parallèle. Toute lecture-modification d'une partie
  (action, avancée automatique type `quiz.tick`, image des jeux temps réel) passe par le verrou unique
  `app/game_lock.py` (`GAMES_LOCK` dans main.py) ; `store.save` le prend aussi. Ne jamais créer de verrou par jeu
  ni modifier une partie hors de ce verrou (bug corrigé : une question de quiz ratée retirait toutes les vies,
  la main de Blackjack était distribuée plusieurs fois).
- Test : `tests/test_game_concurrency.py` (requêtes simultanées, une seule étape appliquée).
- Une partie en plein écran ne vaut que dans l'onglet Jeux : `showTab` appelle `syncGameChrome()` à chaque changement
  d'onglet (sinon « Se connecter » d'un jeu laissait un écran vide sans barre d'onglets, native comprise ; avis 8d5ec90f63da).
  Test : `tests/e2e/test_purity_game.py`.
- Accueil des Jeux (maquette approuvée le 15.11.2026) : carte « Salle de jeux » (Créer une salle / ou rejoindre + code),
  puis « 🧠 Jeux solo » (Méninges). Les jeux à plusieurs ne se lancent que dans la salle : leurs cartes restent dans
  `#gHome`, sections cachées (`hidden`), car `openRoomSheet` les recopie. Dans un jeu de la salle, changer de jeu = ☰ ›
  « Terminer ce jeu et revenir à la salle » (animateur seulement) ; plus de bouton en bas du jeu (demande du 29.12). Tests : `test_room_votes_ui.py`,
  helper `show_game_cards` pour les tests d'une partie seule.
- Tout prénom ou texte saisi par un joueur passe par `esc()` avant d'entrer dans du HTML, attributs compris
  (test : `tests/e2e/test_names_escaped.py`).
- Tout texte libre d'un jeu montré aux autres (prénom ajouté par l'animateur, roue, réponse écrite, règle, devinette)
  passe aussi le filtre commun : `games.shown_text` (« name » refuse, « answer » masque une insulte) ; en base, prénom,
  nom, nom de lien d'invitation et nom du lieu sont filtrés (migration 20261114123000). Test : `tests/test_compliance_1411_contenu.py`.
- Président « Cascade » (choisi par l'admin le 30.12, après 3 maquettes, 2 tours de relecture) : table « stade » basse,
  adversaires sur l'arc du haut, main en rangées chevauchées ; à mon tour TOUT tient sans défiler (375x667 à 670x950, 3 à 6
  joueurs) ; pas de barre grisée hors tour. « Passer en avance » (prahead, privé, part sous le verrou, « Pas de X » sous un
  « … ou rien », tombe au pli ramassé, coché en VERT, jamais doré) ; préparer ses cartes hors tour et la paire hors tour sont
  gardés (demande de l'admin) ; ce que chacun a fait (seats[].did) ; temps de réflexion doux (turn_secs) ; classement en
  direct quand j'ai fini. Sécurité : jamais de place reprise par prénom pendant la manche (president dans
  SECRET_SEAT_GAMES) ; mélange par secrets.SystemRandom. Tests : tests/e2e/test_president_ecran.py, test_president_final.py,
  tests/test_president_securite.py.
- Pyramide (avis 4c55c231a4d2) : après la distribution, phase « look » : chacun voit SES cartes (et l'animateur celles
  des joueurs sans téléphone) au moins `PYR_LOOK_SECONDS` (30 s), puis l'animateur lance la pyramide (`plook`). Dans l'app
  iPhone, la page ne dessine pas ces cartes : `PartyNative.secret.update` → panneau natif `SecretCardsView`, qu'une
  capture ou un enregistrement d'écran rend noir (ScreenshotProof). Navigateur : impossible de bloquer une capture.
  Tests : `tests/test_games.py`, `tests/e2e/test_pyramid_memorise.py`, `SecretCardsTests`, `SecretCardsUITests`
  (TEST_RUNNER_PARTY_SECRET_SHOT=/chemin.png : vraie capture du système, contrôlée noire).

## Version 1.0 de l'app App Store (16.12) — fait foi sur les sections plus bas
- Manifeste `docs/app-store/manifeste-v1.md` (décision de l'admin du 16.12 : « le strict minimum, toute la partie
  événement »). DEDANS : Événements complets, billets QR + Cartes, Discussions (messages directs, demandes, groupes,
  événement), Pot commun (et lecture des reçus par l'IA), « Créer avec l'IA », Signaler / Bloquer, Réglages. DEHORS (absent
  du binaire distribué, refusé par le serveur pour l'app ; le site et Android gardent TOUT) : Jeux (tous), Musique,
  extension Partager, « Mes amis dans Party » (contacts du téléphone), « Ton avis », Boîte « Retours » de l'hôte, Apple TV,
  Zicou, Agenda, Pronos, confettis, Souvenirs, éditeur de couverture, « Modifier avec l'IA », bar.
- Porte fermée du serveur : `store_app.GAMES_IN_APP` / `MUSIC_IN_APP` / `CONTACTS_IN_APP` / `FEEDBACK_IN_APP` (False) :
  routes, fichiers `/static` et `/static-store`, flux, notifications APNs refusés à l'app (404 « Introuvable », jamais de
  renvoi au site) ; `/api/features` dit `games` / `music` false pour l'app. Code dormant gardé : ses tests rouvrent la porte
  (`store_doors_open`, `store_feedback_open`). Natif : Jeux, Musique, Partager, Contacts, « Ton avis » sous `#if BETA`
  (BETA locale seulement ; BETA TestFlight et App Store sans) ; double verrou `WebModel.cutTabs` / `TabBarState` : même
  décrits par la page, ni bouton ni écran ; `?tab=games|music|pet|feedback`, `?game=`, `?pin=`, QR, notification →
  Événements, sans impasse. PartyWidgets et PartyShare ne sont embarquées par aucune app : le workflow TestFlight ne signe
  rien dans PlugIns et échoue si une extension revient.
- Textes légaux de l'app = variante `storeApp` du site par COUPES (privacy.tsx et terms.ts : `STORE_DROP_TITLES`,
  `STORE_DROP_PARAGRAPHS`, `STORE_CUTS` ; version des CGU inchangée), recopiée MOT POUR MOT dans `PrivacyView.appSections`
  / `TermsView.appSections` ; le texte complet du site (`sections`) n'est compilé que dans la BETA locale. Paragraphe neuf :
  dans BLOCKS / ALL_SECTIONS (site et app) ; fonction DEHORS : une coupe de plus. Accord IA version 5 : texte de l'app
  (« Créer avec l'IA » et tickets du Pot commun, portée « app »), le site garde le sien.
- Filtre commun des menaces (migration 20261216110000 : menaces, incitation au suicide, propositions sexuelles, vente de
  drogue, partout). Numéros invités (20261216120000 groupes, 20261223100000 événements) : le numéro d'une personne sans
  compte n'est gardé que pour lui montrer l'invitation, jamais envoyé ni révélé ; effacé à l'inscription, avec le groupe /
  l'événement / le compte de qui invite, dans l'heure quand l'invitation n'est plus en attente, au plus tard 90 jours (dès
  le lendemain d'un événement daté) ; dit dans la politique (web et app). Clavier : un champ touché sous le futur clavier
  remonte au-dessus (PartyApp.swift `homeBarInset`, ios-app.js) ; jamais `ignoresSafeArea(.keyboard)` sur la racine.
- Dossier Apple (notes, guide PDF `tools/guide/`, fiche, App Privacy, âge, checklist § 0) : rien de DEHORS sauf pour dire
  qu'il n'y est pas ; chaque libellé cité existe dans le code en mode App Store ; partie A ≤ 3 950 (octets UTF-8 + retours à
  la ligne : App Store Connect compte 4 000 OCTETS) ; App Privacy = les 14 types de PrivacyInfo.xcprivacy (23.12 : Contacts =
  numéros tapés pour inviter une personne sans compte + graphe social, jamais le carnet d'adresses ; Product Interaction en
  App Functionality + Analytics : la base note l'origine d'une inscription par un lien d'invitation). Tests :
  `test_store_sans_jeux_ni_musique.py`, `test_store_sans_partage_amis_avis.py`, `test_ios_v1_minimale.py`,
  `test_dossier_apple_v1.py`, `StoreLockTests`.
- Binaire distribué (lot G, 23.12) : « Modifier avec l'IA » sous `#if BETA`. Une clé de `PartyNative` n'existe que là où
  sa fonction est compilée (`trialKeys` : BETA || E2E_HOOKS ; `betaKeys` : BETA), jamais `null` dans l'app App Store. Une
  adresse `?tab=events` n'y garde que `WebModel.eventsParams` (tab, event, ticket, chat, activity, path) : tout nouveau
  paramètre d'une page de l'app doit y être ajouté. Un interrupteur de notification, un drapeau de /api/features ou un type
  de signalement d'une fonction absente prend la même garde que la fonction. Aucun mot d'alcool ni de jeu dans un texte
  compilé (`WORDS` de test_ios_v1_minimale), ni émoji de boisson (🍻 🍷 🍺 🥃 🍸 🍹 🥂 🍾 : `NewChatGroupView.emojis` en a 16
  sous BETA, 14 sinon ; le serveur montre 🎉), ni « bêta » visible ; la devinette du Pot commun n'emploie que des mots du
  serveur. Contrôle : `strings` et `nm` sur le dSYM de l'archive.
- Tour 2 du contrôle de la 1.0 (23.12) : Réglages natifs sans « Amis » (referral_join, aussi dans `storeAppSkips` et
  `STORE_HIDDEN_KINDS`) ni « Bêta-testeur » hors BETA ; Administration pour admin / groupAdmin seulement ; Pot commun sans
  en-tête « Autres apps » (gardé sous BETA || E2E_HOOKS). En-tête de la liste : « + Proposer » en toutes lettres à toute
  largeur dans l'app (mot des notes de revue ; revue possible sur iPad en mode compatible). CGU et politique lisibles sans
  JavaScript (`<noscript>` posé par le serveur : `SUPPORT_EMAIL`, `<PARTY_PUBLIC_URL>/support`). Le job tvos de
  ios-testflight.yml ne tourne qu'à la demande « test » : jamais d'Apple TV dans la fiche de la 1.0. Un retour arrière qui
  resserre `content_reports_target_kind_check` refuse s'il reste un signalement du type retiré, jamais d'effacement.
  Suppression du compte (politique, web = iPhone) : messages directs, de groupe et d'événement effacés (cascade +
  `chat_files_of_account`) ; ce qui reste pour les autres y est listé.
- App iPhone sur iPad (mode compatible, iPadOS 26+) : la pastille des boutons de fenêtre (● ● ●) couvre le coin haut
  gauche ; `frameInsets` (app/static/events-shell.js) donne au module 40 pt de plus en haut quand le User-Agent dit
  « iPad » ET « PartyApp-iOS/ » (relevé sur le simulateur), jamais sur iPhone ni sur le web. Test :
  `tests/test_ipad_window_buttons_browser.py` ; recette simulateur du 23.12 (retour « ‹ Événements » aux 4 endroits).

## App App Store : jeux et page servie (contrôle Apple du 26.11)
- Depuis la 1.0 (16.12) : aucun jeu dans l'app (`GAMES_IN_APP` false, 404) ; ce qui suit vaut pour le code dormant et le
  jour où les jeux reviendront dans une mise à jour revue.
- Page et scripts des jeux pour PartyStore servis par `/static-store/` (`app/store_static.py`) : les blocs `<store-cut>` et les
  commentaires sont retirés, les lignes `// <store>` remplacent leur voisine. Tout nouveau texte de boisson dans un JS / CSS de la
  page DOIT être coupé pour l'app, sinon `tests/test_store_static.py` échoue (DRINK_RE sur tout ce qui est servi). Zicou jamais servi.
- Case « J'ai 18 ans ou plus et j'accepte les conditions d'utilisation » sous « Comment tu t'appelles ? » (app App Store, invité
  sans compte ; une fois par appareil, `vp_games_terms`) ; le serveur refuse tout texte lu par la table sans elle (`check_game_terms`,
  403 `games_terms`, qui rouvre la case). « Plus tard » ramène à l'accueil des jeux. Tests : `tests/e2e/test_games_terms_store.py`.
- Mot du Fantôme (L'Intrus) jamais montré ; Le Reflet dit « estimation / devine », jamais « pari ».
- Cloche Activité et push (send-push) : texte neutre dans l'app App Store quand DRINK_RE correspond.
- Pot commun (décision de l'admin du 26.11) : « Présent » ajoute d'office au pot de l'événement ; « Pas présent » NE retire PAS
  (on quitte dans Réglages › Pot commun) ; fiche, politique et notes le disent.

## Annonces aux groupes (décision du 06.11.2026, migration 20261106220000)
- Un événement public ne prévient jamais personne. Un événement de groupe (groupe choisi ou Membres Vendredi Party) ne
  prévient le groupe que par « Prévenir le groupe » (`events.announce_group`, éteint par défaut) : demande à valider
  (`event_announcements` : créateur / admins / organisateurs du groupe, droit `groups.announce_approve`, première réponse
  gagne, d'office après 48 h par pg_cron), ou envoi direct si l'organisateur est valideur ou le groupe « libre ».
- Jamais de notification à un groupe hors de `private.send_announcement` (ni `private_invite` à un membre venu par le
  groupe, ni « Nouvel événement » aux Membres VIP) : `private.should_invite` le garantit ; l'IA n'allume jamais
  `announce_group`. Tests : `tests/supabase_live/test_annonces_groupe_live.py`, banc des bots phase `annonces`.

## Base Supabase (Événements, comptes)
- Deux bases (décision du 24 octobre 2026) : une base de TEST pour le site de test (développement, tests, données
  jetables) et la base de PRODUCTION. Tant que la base de test n'est pas branchée, le site de test lit encore la prod.
- Les migrations (`supabase/migrations/`) ne sont jamais appliquées par le déploiement Docker ni par le workflow.
  Claude les écrit, les applique et les teste sur la base de TEST ; il ne les applique en PRODUCTION qu'après
  l'accord explicite de l'admin, donné à chaque fois, pour cette migration précise. Jamais de SQL d'écriture en prod
  sans cet accord.
- Application en PRODUCTION : uniquement par `python3 supabase/tools/apply_prod.py supabase/prod/<fichier>.sql`
  (fichiers préparés dans `supabase/prod/`, avec leur retour arrière), et seulement après le « Ok prod » de l'admin
  pour cette migration. Le script refuse tout autre fichier et une migration déjà en prod ; `sbq.py` reste en lecture seule.
- Toute la structure doit vivre dans `supabase/migrations/` : rejouer les migrations sur une base vide doit recréer
  la base de test à l'identique de la prod (c'est ainsi qu'on passe en prod).
- Une migration doit être purement additive et rejouable (`add column if not exists`, `drop policy if exists`
  avant `create policy`, `create or replace function`, `drop trigger if exists`), pour ne jamais casser la prod.
- Les CGU sont exigées en prod (terms_enforced) : tout nouveau chemin qui publie du contenu doit gérer terms_required (feuille CGU puis nouvel essai). Serveur : `db_refusal` / `refusal` lèvent `TermsRequired` → 403 `{"code": "terms_required"}` ; iOS : `PartyAPIError.termsRequired` + `TermsAcceptSheet` ; web : `useTermsGate().ensure()`. Tests : `tests/test_terms_required.py`, `tests/supabase_live/test_terms_required_live.py`, `AIEventTermsTests`.
- Vérifier les politiques RLS existantes : une politique `for update` donne accès à toute la ligne ; protéger les
  colonnes sensibles avec un trigger de garde (modèle : `guard_profile`, `guard_bring_item`).

## Conformité App Store / Play Store (jeux, Zicou, économie) — contrôle du 04.11.2026
Avant de concevoir une nouvelle mécanique de jeu ou d'économie (tirage, coffre, monnaie, échange, concours, cadeau
d'événement, classement, notification, mesure de données), faire d'abord une revue de conformité et dire les blocages à
l'admin. Toujours :
- Jamais d'argent réel ni de lot réel (boisson, bon, place, objet physique) dans le jeu ; le paiement entre amis et les
  billets de Party ne touchent jamais un objet du jeu. Pas de NFT, de crypto ni de portefeuille.
- Hasard : chances affichées pour chaque tirage, même pour un objet masqué (« Objet mystère : 2 % ») ; pas de tirage payé
  en pièces sans revue ; pas d'animation de machine à sous.
- Tirages d'événement et concours : faits par le serveur, dans les bornes fixées par l'admin ; l'éligibilité ne dépend
  JAMAIS d'un paiement (billet) ; chances et exemplaires publiés avant puis figés ; règlement dans l'app avec « Apple et
  Google ne sont ni organisateurs ni sponsors » (Apple 5.3.1, 5.3.2).
- Contenu des joueurs (noms, mots, offres, vitrine, codes) : filtre, « Signaler », blocage commun à toute l'app, CGU
  acceptées avant le premier contenu/échange, contact publié (Apple 1.2, Google UGC). Aucun texte libre de joueur à
  l'Apple TV ni dans un widget sans modération.
- Échanges : objet contre objet seulement ; CGU « aucune valeur monétaire, vente interdite » ; journal, plafonds, délais ;
  un code d'échange transfère un objet possédé, il n'en crée jamais (pas de code promo admin).
- Récompenses : jamais pour noter l'app, laisser un avis, télécharger ou partager (3.2.2) ; jamais pour boire ni pour un
  jeu à boire (1.4.3) ; inviter des amis n'est jamais obligatoire.
- Notifications : chaque type a son interrupteur, le jeu marche sans, pas de pub sans consentement (4.5.4), ton sans
  culpabilité. Live Activity seulement pour un épisode borné (< 8 h) ; le compagnon permanent va dans le widget.
- Revue Apple : toute grosse fonction livrée par le web (échanges, tirages, rangs, numérotés) est décrite dans les Notes for
  Review d'une version soumise AVANT son ouverture en production iOS, avec un compte de démo (2.3.1(a), 2.5.19).
- Données : toute nouvelle mesure → politique de confidentialité, App Privacy, Data safety, durée de conservation ; aucun
  SDK tiers d'analyse ou de pub ; tout part avec la suppression du compte.
- Questionnaire d'âge App Store Connect à refaire dès qu'on ajoute concours, tirage, chat, contenu de joueur ou achat.
  Distribution (décision de l'admin du 09.11.2026) : les 26 pays francophones de l'App Store (Suisse, France, Belgique,
  Luxembourg, Canada, Afrique francophone, Maghreb, Liban, Maurice, Seychelles, Vanuatu) ; tout autre pays ou une app
  Android publique → nouvelle revue. UE (France, Belgique, Luxembourg) : statut DSA déclaré et RGPD dans la politique.

## Revue Apple du 16.11.2026 (bar et Discussions ouverts en prod) — à garder
- Dossier de soumission : `docs/app-store/` (notes, tutoriel, fiche, checklist) ; `ios/appstore/review-notes.txt` = partie A
  (octets UTF-8 + retours à la ligne ≤ 3 950 depuis le 23.12, `tests/test_dossier_apple_v1.py`). Données de démo en prod : « Soirée démo Vendredi Party » (Apple-test
  co-organisateur, bar ouvert) et groupe « Démo Apple » (`supabase/prod/2026-11-16-demo-apple-bar-discussions-*.sql`).
- Bloquer (`set_direct_block`) masque aussitôt les messages de la personne (événement, groupes web `GroupChat.tsx` et natif
  `group_chats.py`) ET la signale aux modérateurs (une fois). Bar : ni tabac ni drogue (`bar_item_allowed`) ; bar PAYANT
  seulement sur un événement non public (`bar_private_only`, `event_public_bar_guard`). Jeux : classement aux points,
  jamais aux gorgées. CGU 2026-11-16 (18 ans et plus, « Paiements, billets et bar »). Pas de mise en prod pendant une revue.
  Tests : `tests/test_compliance_1611.py`, `tests/supabase_live/test_conformite_app_store_live.py`.

## Refus Apple 1.4.3 (25.11) — à garder
- Règle : JAMAIS de jeu à boire ni de gorgées dans l'app App Store (« PartyStore » dans l'User-Agent, et tout appel natif
  `X-Party-Native: ios`, site de test compris : la BETA est la copie de l'app App Store). Ni boisson, ivresse, drogue, emoji 🍻🍺🥃🍸🍹🍷, mode Hot / Mix, ni bar.
- Décision de l'admin du 25.11 : pour la 1.0.0, TOUS les jeux à boire par leur origine, leur mécanique ou leurs textes sont
  BLOQUÉS dans l'app (`HIDDEN_GAMES` : Casino, Blackjack, Beer pong, Biskit, Purify Test, Pyramide, Je n'ai jamais, Qui de
  nous ?, Roulette), ainsi que toute option de gorgées : PAS de « ⭐ Mode points » qui les remplacerait (`options.sips` forcé à 0
  par `store_app.flag`, réglage > 0 refusé : `refused_settings`), ni thème WTF de Pour ou contre (`HIDDEN_THEMES`), ni paquet
  « Entre amis » de Qui est le plus… (`HIDDEN_PACKS`). Ils ne reviendront que dans une MISE À JOUR décrite à Apple : le code
  « en points » reste en place, éteint (`STORE_POINTS = false`, games.js). Jamais un jeu bloqué renommé ou converti.
- Le SERVEUR le garantit (`app/store_app.py`) : jeux cachés et toute partie du web avec gorgées ou mode Hot refusés (création,
  salle, vote, code / QR, lecture : « Ce jeu n'est pas disponible dans l'app. », jamais de renvoi au site) ; partie de l'app
  (ou rejointe par l'app) = `store` : questions et mots filtrés (`drinky` = `DRINK_RE` + `STORE_EXCLUDE`, ivresse sans le mot),
  textes écrits par les joueurs refusés s'ils parlent de boisson (`check_text`) ; salle où l'app est entrée : rien de caché.
  Page : `STORE`, `STORE_HIDDEN`, `storeScrubCards`, `candy()` (ne fait plus que retirer les phrases de boisson et renommer
  « Trou du cul » en « Dernier » ; sa conversion en points ne vaut que si `STORE_POINTS`). Catégorie vide : jamais de titre.
- ONGLET MUSIQUE de l'app App Store et de la BETA TestFlight : plus du tout depuis la 1.0 (16.12) : ni onglet, ni code à
  6 chiffres, ni écran natif, ni Activité en direct (`MUSIC_IN_APP` false, `#if BETA`). L'onglet « pendant la soirée
  rejointe » du 27.11 (`joinMusicByCode`, `setMusicIn` décidé par `/api/state`, `PartyMusic.check`) ne vit plus que dans le
  code dormant et la BETA locale ; il ne reviendra que par une mise à jour revue. Le web garde son onglet.
- Autres traces cachées dans l'app : « ✨ IA » de la fiche, étiquettes `#bar`, notifications `bar_*` de l'Activité, page du
  bar, sections Pronos / bar des CGU et bar / Purify de la confidentialité (`storeApp`, web ; `AppConfig.isStoreApp`, iOS au
  prochain build), emoji 🍻 du Pot commun (🥤 pour tous), fiche d'un événement public « à boisson » ouverte par un lien.
- Notes de revue : décrire ce qui est retiré (jamais « en points »), dire que le site est à part. Build natif suivant : Info.plist
  sans action rapide Musique, texte caméra sans le bar, stats sans Purify, CGU / confidentialité filtrées, tvOS
  `StoreGames.hidden` = `HIDDEN_GAMES`.
- Invités : jeux illimités sans compte dans l'app (`games_free`, main.py ; code dormant depuis la 1.0) ; le web garde son plafond.
- Événement PUBLIC dont le titre, la description, le lieu ou les mini-sondages parlent d'alcool : absent de la liste et de la
  recherche de l'app App Store, sauf pour ses invités, participants et organisateurs (`web/events/src/lib/storeEvents.ts`).
  Bar : `data-bar="off"` et `/api/features` bar=false ; `send-push` n'envoie aucune notification `bar_*` à l'app App Store.
- Undercover s'appelle « L'Intrus » et Mr. White « le Fantôme » partout (marque d'un tiers) ; identifiants inchangés.
- Tour 2 (25.11) : le build 216 ne repart JAMAIS (CGU, confidentialité, stats Purify, phrase caméra, emojis 🍻 🍷, action
  rapide Musique écrits dans le binaire) : nouveau build depuis fix-143. Serveur : `/api/features` (et `data-pronos` /
  `data-agenda`, routes `/api/account/pronos|agenda/*`) éteint Pronos, confettis et Agenda pour l'app App Store quel que soit
  le site (seule une version revue les rouvrira, en lisant la version de l'app) ; abonnements natifs sans tag « bar »
  (`account_subscriptions`) ; titres de Musique jamais limités en invité dans l'app (`guest_tracks`) ; questions « si tu étais
  une boisson » exclues (`STORE_EXCLUDE`), Le Masque filtré (`deck(S, store)`, `masque` dans `BANK_GAMES`) ; « 🚩 Signaler »
  sur la réponse de Tu me connais ? (`treport`, journal `game.report`). Fiche : URL d'assistance `/support` (page du serveur,
  sans ressource externe) ; `?app=ios` sur `/events/terms` et `/events/privacy` sert le texte de l'app dans Safari.
  Confidentialité de l'app (web et iOS) : sans paragraphe ni mention des Pronos. Test anti-alcool de TOUS les jeux :
  `tests/test_store_app.py` (`test_every_game_*`).
- Tour 3 (25.11) : « Mes stats de jeu » de l'app sans Purify Test (bouton retiré, `statsTab = "brain"`) et `/api/purity/*`
  en 404 pour l'app (`no_purity_in_store`) ; un « Signaler » de jeu prévient aussi l'admin (`notify_admin`, type « Retours »,
  Apple 1.2) ; pass Wallet avec « Contact » au dos (éditeur, support@, `<PARTY_PUBLIC_URL>/support` ; Apple 1.5) ; extension
  « Partager › Party » : plus embarquée depuis la 1.0 (16.12 ; `ShareModel.isStoreApp` gardé pour la BETA locale) ;
  L'Intrus sans « iPhone / Android » (2.3.10) ; exemple de l'IA des tickets sans « vin » ; carte du Divan « lendemain d'une
  fête » exclue. CGU version 2026-11-25 (`20261125100000`, prod : `supabase/prod/2026-11-25-cgu-apply.sql` AVEC le
  déploiement) ; surnom de l'admin sans U+F8FF (logo Apple) ni 🇨🇭 : `supabase/prod/2026-11-25-surnom-sans-logo-apply.sql`.
  Jamais de code à 6 chiffres dans les notes de revue (test) : la Musique se montre par une vidéo jointe.
- Tour 4 (25.11) : Quiz de l'app sans question qui cite une autre plateforme mobile (`clean_platforms`, Android / .apk ;
  2.3.10). Confidentialité (web et iOS au prochain build) : chaque sous-traitant tenu par contrat à une protection au moins
  égale (5.1.1(i)), paragraphe et durée du Pot commun, ce qui reste pour les autres après la suppression du compte (groupes
  créés, sondages, « qui amène quoi », nom dans un Pot commun). Le fichier prod du surnom retire aussi U+F8FF des
  notifications déjà envoyées (anciennes valeurs dans son retour arrière). Notes : jamais « for friends » seul ni « groupe
  d'amis » (app pour tous, Intro des Guidelines) ; un événement réservé au groupe « Démo Apple » est publié tout de suite
  (les publics passent par la modération) ; Pronos / Agenda / Zicou « absents de cette app », jamais « éteints sur le
  serveur » (2.5.19). Pour la mise à jour qui les rouvrira : seulement au-dessus d'une version donnée (« PartyApp-iOS/x.y »
  lu dans l'User-Agent), JAMAIS pour la 1.0.0 ; ne jamais passer `STORE_POINTS` à true pour toutes les versions.
  `metadata-fr.json` › `ageRating` déclare aussi Profanity, Sexual Content et Cartoon Violence (Infrequent/Mild).
- Tour 5 (25.11) : le nouveau build éteint lui-même Zicou, bar, Agenda et Pronos dans l'app App Store, quoi que dise le
  serveur (`SettingsStore.loadParty`, sauf `E2E_HOOKS` des recettes) : notes « This build never opens them », jamais
  « absent ». Pot commun : « Rembourser » (plus « Payer » ni carte bancaire, 3.1.3(e)). Apple TV : aucune ligne « Boit » /
  « Distribue » / gorgées dans l'app App Store (`Outcome.of`, `CardGames`) ; aucune version tvOS jointe à la 1.0.0.
  Garde web des Pronos élargi à `/group/<id>/pronos`. Confidentialité : serveur hébergé en France chez l'éditeur, base
  Supabase à Zurich ; feuille d'accord IA : l'avis peut aussi être publié sur GitHub (visible par tous) et lu par Claude.
  Fiche : « pour toutes tes soirées entre amis » (jamais « pour une bande d'amis » : app pour tous).
- Tour 6 (25.11) : `DRINK_RE` (store_app.py) et sa copie `storeEvents.ts` comprennent aussi les mots d'une sortie à boire
  et du tabac (happy hour, afterwork, pinte, Oktoberfest, ti-punch, binouze, pub crawl, margarita, shooters, Ricard,
  Heineken, chicha, narguilé, vapoter, puff, Jäger, pils, IPA) : toute nouvelle liste de mots va dans LES DEUX fichiers
  (test `test_the_filter_catches_everyday_party_drink_and_tobacco_words`). Page publique de l'Agenda : responsable =
  l'éditeur établi en France (jamais « Vendredi Party (Suisse) »). Guide : index des jeux avec lien universel (4.7.4),
  publication directe dans « Démo Apple » (public / sur invitation : validation). Partie A : voir « Version 1.0 ».
- Tour 7 (25.11) : un fichier de retour arrière de `supabase/prod/` ne recopie JAMAIS le texte d'un message ou d'une
  notification (dépôt GitHub PUBLIC ; historique de fix-143 réécrit pour retirer les 27 notifications) ; le fichier du
  surnom corrige aussi les 3 noms `tc_members` (Pot commun d'Apple-test). Pot commun filtré : nom du pot, noms des membres,
  titres et notes des dépenses (`private.moderate_tc_text`, migration 20261125110000, prod
  `2026-11-25-pot-commun-filtre-apply.sql`). Accord IA version 5 depuis le 16.12 (`CONSENT_VERSION`, `AIConsent.version`) : texte du site (« Ton avis », « publié
  sur GitHub, où tout le monde peut le lire », « Modifier avec l'IA ») et texte de l'app (« Créer avec l'IA » et tickets du
  Pot commun seulement, portée « app ») ; tout changement de ce qui est envoyé ou de qui le lit = version +1. Fiche de la
  1.0 : ni extension, ni Musique, ni jeux.
- Aucune RÉPONSE écrite de joueur dans les jeux de l'app (décision de l'admin du 28.11, question 1 choix b ; plus de jeux dans
  la 1.0 du 16.12 : règles gardées pour le code dormant et leur retour dans une mise à jour revue) :
  réponses à choisir (Fantôme de L'Intrus : 6 mots, `white_choices`, numéro envoyé, au Fantôme seul) ; jeux à texte écrit
  cachés (`TEXT_GAMES` = Tu me connais ?, Le Masque, dans `HIDDEN_GAMES`) ; dilemmes de la banque seulement ; classement
  Méninges des autres en « Joueur N » (`brain.store_board`) ; classement général du Quiz de l'app aussi, depuis le
  15.12 (`quiz.leaderboard(store, me)` : les autres en « Joueur N », celui qui regarde garde son nom ; le web inchangé). Aucun champ de réponse libre dans `/static-store/` (lignes
  `<!-- store-cut -->`). Tout nouveau champ de réponse de jeu = une liste ou des choix.
  PRÉNOMS des jeux (décision de l'admin du 30.11 ; jeux hors de l'app 1.0 : code dormant) : la liste de 50 prénoms du
  28.11 est abandonnée, retour au fonctionnement d'avant : compte Party connecté = le surnom du compte (`useIdentity`, aucune question ; seule la case des 18 ans des
  jeux reste à cocher, le champ prénom est caché) ; invité = prénom TAPÉ, filtré (`name_refusal` : refusé → 400 à l'entrée,
  « + Ajouter », prénom changé, Musique), « 🚩 Signaler ce prénom », « Joueur N » seulement pour un prénom refusé par
  l'app (prénom du web, `store_app.scrub_names`) ou signalé (`alias_reported`). Musique native : champ texte (MusicView).
  `/api/games/names` reste seulement pour les builds iOS qui ont la feuille de prénoms du 28.11. Ni photo ni fiche de
  compte dans la vue de jeu de l'app (`full_view`, gardé, à revoir par l'admin). Case des CGU des jeux AVANT le champ prénom
  (jamais sous la barre d'onglets) ; nom entier dans ☰ › Participants (`.g-pname`). Tests : `tests/test_store_sans_texte.py`
  (sentinelle dans chaque champ NON prénom, app ET web ; prénoms du 30.11), `tests/test_store_sans_texte_recette.py`,
  `tests/e2e/test_store_noms_recette.py`, `tests/test_name_report.py`.
- Tout nouveau jeu, option ou texte : se demander s'il passe dans PartyStore. Tests : `tests/test_store_app.py`,
  `tests/e2e/test_store_app_no_drinks.py`. Le web et Android gardent tout.
- **La BETA iPhone (TestFlight) = copie EXACTE de l'app envoyée à Apple** (décision de l'admin du 27.11 : « il faut que la bêta
  soit une version 100 % correcte pour Apple ») : `AppConfig.isStoreApp` vaut vrai pour les deux apps (« PartyStore », mêmes
  coupures), seuls `isBetaBundle` (site et base de TEST), le nom et l'icône diffèrent ; ios-testflight.yml la compile SANS
  « BETA » (`PARTY_SWIFT_CONDITIONS=` vide). Zicou, Agenda, Pronos, Souvenirs ne s'essaient plus dans la BETA : site de test
  (navigateur) ou recettes E2E_HOOKS seulement. Test : `test_store_app_never_opens_the_test_site_nor_any_supabase_project…`.

## Zicou : bêta seulement (décision de l'admin, 04.11.2026)
- Zicou est ÉTEINT hors site de test par `compagnon_enabled()` (`app/features.py` : `COMPAGNON_ENABLED`
  "1"/"0", sinon allumé seulement si l'adresse publique est `partytest.bobycharbon.ch`). Éteint : `/api/pet/*`,
  `/api/tv/zicou`, `/zicou/*`, `/static/pet/*` → 404 « Zicou arrive bientôt. », aucune réaction calculée
  (`zicou_react`), la page reçoit `data-compagnon="off"` et perd ses blocs `<!-- compagnon -->…<!-- /compagnon -->`
  (index.html) ; module Événements : `compagnonOn` (`web/events/src/lib/features.ts`) ; iOS : `GET /api/features`.
- Tout nouvel élément de Zicou (route, onglet, carte, réglage, notification, écran natif) passe par ce drapeau.
- Bulle de Zicou (avis 3cd6d282745b) : dans l'app iOS BETA, elle est native (`ios/Party/Pet/ZicouBubble.swift`,
  déplaçable vers 6 emplacements, Réglages › « Bulle de Zicou ») ; la page la décrit (`PartyNative.zicou.update`,
  pet/zicou-home.js) et cache sa pastille (`html.native-zicou`). Navigateur : `zc_bubble_off`. Tests :
  `tests/e2e/test_zicou_bubble.py`, `ZicouBubbleTests`, `ZicouBubbleUITests` (serveur local, TEST_RUNNER_PARTY_ZICOU_UI=1).
- Jamais allumé en production ni migré en production avant que l'admin dise « le projet Compagnon est complet ».
- Énergie (avis 34a9511228e3) : couché avec « Dodo 🌙 » (`life["dodo"]`), il dort jusqu'à être reposé (100) ou
  « Réveiller ☀️ » ; seul un Zicou tombé de fatigue tout seul se réveille en rouvrant l'app (`WAKE_ON_VISIT`, pet_loop.visit).
  Tests : `test_put_to_bed_with_dodo_*` (test_pet_balance.py), `test_dodo_is_kept_*` (test_pet_api.py).
- Ne jamais changer l'icône de Vendredi Party.
- Tests : `tests/test_compagnon_flag.py`, `tests/e2e/test_compagnon_off.py` (les autres tests tournent allumé).
- Nom : toujours « Zicou » dans un texte visible (web, module Événements, iOS, Apple TV, admin, notifications, réglages,
  CGU, erreurs de la base), JAMAIS « Compagnon » ; les identifiants de code (pet, compagnon_enabled…) restent.
- Pièces : être présent ou répondre à un événement ne rapporte rien automatiquement. Les pièces d'un événement passent
  par le droit `zicou.event_coins` (page des cadeaux Zicou de l'événement, 5 à 100 par présent, versées une fois par la
  base, journal `pet_event_coin_grants`, migration 20261105090000).

## Discussions : vitesse (demande de l'admin du 18.11 : « fluide, rapide, le plus rapide possible ») — à garder
- Envoi optimiste PARTOUT : la bulle s'affiche avant toute réponse (« Envoi… »), le champ se vide, on écrit la suite.
  Réseau absent : 2 nouveaux essais (0,8 s, 2,5 s), puis « Pas envoyé · Toucher pour réessayer » ; renvoyé tout seul
  au retour du réseau (web : événement `online` / lecture réussie ; iPhone : prochaine lecture de la conversation). Même
  identifiant à chaque essai ; « déjà enregistré » (409 / 23505) = envoyé (`already_sent`, serveur ; web : `outbox.ts`).
  Refus de la base (filtre, demande, CGU) : jamais renvoyé, le texte revient dans le champ s'il est vide. Un message en
  attente n'est jamais perdu quand l'écran se ferme (web : file `components/chats/conversation/outbox.ts` ; iPhone :
  `ChatsStore.outgoing` par conversation) ; jamais renvoyé avec le jeton d'un autre compte (`authors`).
- Rien d'affiché n'attend une relecture complète : message reçu en temps réel = ligne montrée aussitôt (web : `onRow`
  de `useRealtime`), puis relecture ; réactions LUES AVEC les messages (jointure PostgREST, web et `/chats/open`) ;
  iPhone : champs v2 (carte, citation) lus dans la MÊME réponse que la conversation (`Conversation.extras`), plus de
  deuxième `/chats/open` ; liste : l'adresse du temps réel vient avec `chat_list` ; CGU lues dès l'ouverture.
- Cache : liste (web : localStorage par compte, effacé à la déconnexion ; iPhone : fichier + mémoire), conversations
  (mémoire), 3 premières discussions préchargées (lecture seule : `prefetch` ne consomme pas le bandeau « Tu es dans le
  groupe », rien n'est marqué lu, jamais une demande reçue), conversation ouverte au toucher depuis la liste sans
  requête « est-ce un message direct ? » (`knownKinds`). La conversation s'ouvre EN BAS du fil (web : tout le fil rendu
  d'un coup + `onContentSizeChange`) : avant, un long fil s'ouvrait en haut.
- SQL (migration 20261118190000) : `met_events` part des soirées en commun ; `dm_link` une seule fois par personne dans
  « Nouveau message » (`chat_person_linked`). Réponses identiques (vérifié sur TEST).
- Mesures : `ios/PartyUITests/VitesseDiscussionsUITests.swift` (marques `ChatTiming`, E2E_HOOKS seulement),
  `tests/supabase_live/test_discussions_vitesse_browser_live.py` ; tests `tests/test_chats_send_browser.py`,
  `ChatsSendTests` (iOS), `test_group_chats_native.py` (jointure, préchargement, déjà enregistré).

## Contrôle Apple du 16.12 (partie Événements) — à garder
- Résultats d'un mini-sondage : quiconque voit l'événement (`can_see_event`), Guest et Guest+ compris (comptes de démo),
  règle « résultats après le vote » intacte ; jamais `is_active()` seul (`private.poll_result_rows`, migration
  20261216100000). Nom d'un organisateur montré à d'autres : `private.shows_name`, sinon le surnom, jamais le prénom
  d'office (carte « Rejoindre aussi le groupe »). Tout texte libre d'un événement, adresse et précision du prix
  (`payment_info`) comprises, passe le filtre commun, seulement quand il CHANGE. Test : `test_evenements_finitions_live.py`.
- Une fonction absente de l'app App Store a ses préfixes de notification à la fois dans `storeAppSkips`
  (send-push/apns.ts) et dans `STORE_HIDDEN_KINDS` (cloche) : bar_, pet_, prono_, booking_, souvenir. Les fonctions Edge
  ne suivent pas develop toutes seules : redéployer send-push / send-web-push sur TEST quand elles changent.
- Feuille Inviter : le lien « Plusieurs » se prépare à l'OUVERTURE (jamais créé au toucher : Safari et l'app refusent
  le partage après une attente du réseau) ; « Une personne » : premier toucher = « Lien prêt : touche encore ».
- Sans le droit `polls.create`, l'IA ne propose ni ne crée de mini-sondage. Dans l'app App Store, l'IA ne pose aucune
  étiquette ni couverture « à boisson » (DRINK_RE).
- Fiche : la couverture d'un événement s'AFFICHE dans l'app (posée par l'assistant, gardée sur notre serveur) ; seul
  l'éditeur de couverture est absent, et les notes de revue le disent ainsi.
- Écran natif ouvert avant la page (notification touchée app fermée) : jamais « Connecte-toi » pendant que la page
  charge la session ; `ChatsStore` relit le jeton (10 s au plus, « Chargement… »). Tests : `NotificationColdStartUITests`,
  `ChatsColdStartTests`.
- Recettes XCUITest : seuls les numéros de `ios/PartyUITests/TestPhones.swift` (code fixe de la base de TEST) ;
  0790000005 et 0790000008 n'en ont pas (vrai SMS). Recette réelle (serveur local, base de TEST) : module construit par
  `sh tests/bots/build_events.sh`, jamais web/events/dist (il vise la prod, exprès, pour les tests simulés).
- Avant de pousser un changement de web/events : `npm run typecheck` et `npm run lint` (la CI de l'image les exige ;
  la suite pytest ne lance pas eslint).

## Tests
`python -m pytest -q --ignore=tests/e2e` avant tout commit.

### Avant toute mise en production : recette RÉELLE (règle de l'admin, 06.11.2026)
Des tests avec des faux (Supabase simulé, écrans isolés) ne suffisent pas : l'assistant IA « testé » a cassé en prod
(CGU exigées en prod seulement, invitations v2 allumées en prod). Avant tout merge dans `main` et tout changement de
réglage de prod :
- Parcourir pour de vrai chaque parcours touché, de bout en bout, comme un utilisateur : app iPhone dans le simulateur
  (configuration Release, comme l'App Store) + serveur local branché sur la base TEST, et le site web dans un vrai
  navigateur (Playwright), avec des captures de chaque étape.
- Avec EXACTEMENT les réglages de la prod : drapeaux (`/api/features` de prod : compagnon, discussions, invites_v2…),
  `terms_enforced`, rôles/droits du compte (admin ET simple membre ET Guest), données réalistes.
- Changer un réglage de prod (drapeau, CGU, droit) = refaire la recette des parcours qu'il touche AVANT de le changer.
- Le rapport dit ce qui a été testé pour de vrai et ce qui ne l'a été qu'avec des faux. Pas de « prêt » sans recette.
- La production n'est pas un banc d'essai : en cas de doute, ça reste sur develop / le site de test.

## Groupes : nouveau graphisme (17.11)
- Maquette A « Néon & couvertures » + bulles et QR de B. Chaque groupe a un emoji (liste fermée) et une des 6 couleurs
  (`member_groups.emoji` / `color`, contraintes + `private.group_look_guard`, migration 20261117100000) ; couverture =
  dégradé de la couleur + emoji. Photo FACULTATIVE (demande du 17.11, migration 20261117130000) : `member_groups.photo_path`
  (compartiment privé `group-photos`, dossier = le groupe ; écrire : qui le gère ; lire : ses membres + modérateurs ; garde
  `private.group_photo_guard`, CGU) remplace l'emoji et devient la couverture ; « Signaler la photo du groupe » (`group_photo`,
  « Masquer » la retire, fichier retiré par l'appli). Membres Vendredi Party : JAMAIS de photo, son image = le logo officiel
  de Party (`/static/icon-192.png`), personne ne la change ; 🎉 lavande fixe. Tests : `test_groupes_photo_live.py`,
  `test_groupes_photo_browser_live.py`.
  Mêmes listes : `web/events/src/lib/groups.ts`, `ios/Party/Chats/GroupLook.swift`.
- Web : `/groups` (liste façon WhatsApp, `my_groups_overview`), `/group/new` (2 étapes : nom/emoji/couleur avec CGU, puis
  Inviter : lien WhatsApp/Copier/Autre + QR + `group_invite_suggestions` = personnes croisées à un événement, jamais tout
  le site), `/group/<id>` (page : `group_events`, « Créer un événement pour le groupe » = `/event/new?group=<id>`, groupe
  coché, « Prévenir » éteint), `/group/<id>/settings` (Modifier, numéro, règles, retirer, liens, quitter, supprimer),
  `/group/<id>/invite`. Bulles « Tes groupes » en haut d'Événements, étiquette du groupe sur les cartes (mes groupes seulement).
- iOS : lignes de Discussions avec emoji/couleur (`my_chats`). Groupes 100 % NATIFS (demande du 18.11 « tout en natif »,
  `ios/Party/Chats/Groups/`) : liste, page, réglages, Nouveau groupe (2 étapes), Inviter (lien, QR CoreImage, personnes
  croisées), mêmes règles que les pages web. ✎ « Nouveau groupe » et Réglages › Groupes : `OpenGroupPageAction` →
  `WebModel.groupRoute` (plein écran natif) ; « Gérer le groupe » (infos d'une discussion) : page native poussée sur place.
  Serveur : relais `/api/account/chats/rpc` + `app/group_pages.py` (mêmes lectures / écritures que le web, session du
  membre ; RLS vide → `forbidden`), photo `POST /api/account/chats/group-photo`. Restent web : la fiche d'un événement et
  « Créer un événement pour le groupe » (`/event/new?group=<id>`, onglet Événements). Discussions coupées : pages web d'avant.
  Tests : `tests/test_group_pages.py`, `tests/supabase_live/test_groupes_natifs_live.py`, `GroupsNativeTests`, recette
  `RecetteGroupesNatifsUITests` (Release + serveur local + base de TEST).
- Tests : `tests/test_groups_browser.py`, `tests/supabase_live/test_groupes_graphisme_live.py`,
  `test_groupes_graphisme_browser_live.py`, `GroupLookTests`.
- Réglages du groupe pour son admin (demande du 23.11, migration 20261123110000, maquette « Réglages du groupe ») : rôles
  Admin du groupe (créateur) / Co-admin (`group_admins` : comme l'admin SAUF supprimer et transmettre) / Organisateur
  (`group_organizers`) / Membre (`set_group_role`) ; « Qui peut… » une colonne par droit `member_groups.who_*` (invite,
  events, announce, write, pin, edit, remove ; 'admins' | 'staff' | 'members', `set_group_right`), défauts = comportement
  d'avant (`members_invite` / `everyone_tag` gardés en accord par `guard_group_rights`) ; la BASE fait respecter chaque
  droit (`private.group_may` : may_invite_group, guard_event_group, guard_group_message, politique d'écriture de
  group_messages, pin_group_message, `update_group_look` / `set_group_photo`, politique « retirer du groupe » →
  `may_remove_member`). « Accepter chaque nouveau membre » (`join_approval`, éteint) : le lien du groupe (ou l'invitation
  d'un simple membre) crée une demande (`private.group_join_requests`, `decide_group_join`). `transfer_group` : l'ancien
  créateur reste co-admin. Écrans : `group_admin_panel` (web settings.tsx + right.tsx, lib/groupRights.ts ; iPhone
  GroupSettingsView + GroupRights.swift) ; base d'avant : l'ancien écran (repli). Un événement PUBLIC passe toujours par
  l'équipe ; jamais Membres Vendredi Party ; les admins du site gardent l'accès. Tests : `test_reglages_groupe_admin_live.py`,
  `test_groups_browser.py`, `test_group_pages.py`, `GroupRightsTests`, recette `RecetteReglagesGroupeUITests`.
- Ajouter quelqu'un (avis f0e9bf158133, 22.11, migration 20261122134000) : JAMAIS de liste des membres de Party, seulement
  « numéro exact ou nom » (`group_people_search` : numéro complet, ou 3 lettres d'un nom / prénom / surnom → 5 au plus ;
  surnom, photo, initiale du nom, jamais le numéro ; ni blocages, ni profils incomplets, ni comptes non actifs, ni membres,
  ni ceux qui refusent les demandes ; 30 recherches / heure). Invitation à accepter (`invite_to_group`, lien direct OU
  demande). « Tous les membres peuvent inviter » (`members_invite`, ALLUMÉ par défaut, `private.may_invite_group`) et
  « Événements à valider » (`events_need_approval`, éteint) dans Règles du groupe (web settings, iPhone natif) ; jamais
  Membres Vendredi Party. Tests : `tests/supabase_live/test_groupes_simples_live.py`, `tests/test_groups_browser.py`.

## Invités → groupe (17.11, migration 20261117110000)
- Option par événement `events.guest_group` (éteinte par défaut, jamais allumée par l'IA : hors du schéma de ai_events.py /
  ai_event_edit.py) : un seul groupe, que l'organisateur gère ET dont il fait partie (`private.manages_guest_group`, garde
  `events_guest_group_guard`), jamais Membres Vendredi Party. Étape 2 « Qui est invité » et carte Invités › « Régler »
  (`set_event_guest_group`, « Nouveau groupe » = groupe créé d'un coup, nom filtré, CGU).
- Case « Rejoindre aussi le groupe « … » de … » DÉCOCHÉE par défaut (RGPD Planet49, Apple 5.1.2), grande, sous les réponses,
  texte complet (`JOIN_DETAIL`, lib/guestGroup.ts). L'écran envoie `join_group` true/false AVEC la réponse
  (`accept_invite_group` ; fiche : `set_guest_group_choice`) ; sans paramètre ou false : jamais d'entrée. Coché : entrée pour
  Je viens, Peut-être ET Pas présent ; en attente d'accord : à l'accord (déclencheur `rsvps_guest_group`). Pas de case sur un
  sondage de dates. Répondu sans cocher : bouton « Rejoindre le groupe » sur la fiche, sans relance ni notification.
- Jamais : blocage (organisateur ou créateur du groupe), profil incomplet, personne partie du groupe après la création de
  l'événement (`private.group_departures` : groupe, personne, date ; noté seulement quand on part soi-même, jamais par la
  cascade d'un groupe ou d'un compte supprimé ; effacé quand elle revient d'elle-même).
- Après l'entrée : notification personnelle `group_added` (interrupteur `notification_prefs.group_added`, web + iPhone,
  `web_push_allowed`, `may_receive_push`, `drop_blocked_notification` ; toucher → discussion du groupe) ; bandeau
  « Tu es dans le groupe X · Quitter » une fois (`take_group_join_note`, web GroupChat, iOS ConversationView). Aucune
  notification aux membres (le créateur garde « X a rejoint ton groupe ») ; jamais d'annonce (send_announcement seul).
- « 🎉 Garder cette bande ? » (`keep_band`) : organisateur, de la fin à 7 jours après, une seule fois (`private.band_offers`),
  INVITATIONS à accepter seulement, jamais ceux qui ont décoché ni ceux partis. `invite_to_group` refuse aussi une personne en blocage avec le créateur du groupe.
- Un événement qui RÉUNIT ses invités dans un groupe compte parmi les événements du groupe (page, prochain événement de
  la liste ; `private.group_event_ids`, migration 20261117120000), toujours sous `can_see_event`.
- Recette iPhone (Release + serveur local + base de TEST) : `ios/PartyUITests/RecetteGroupesUITests.swift` (case cochée,
  « Absent », groupe dans Discussions, bandeau Quitter, Réglages › Groupes, page du groupe).
- Tests : `tests/supabase_live/test_invites_groupe_live.py`, `test_invites_groupe_browser_live.py` (recette réelle),
  `tests/test_invites_groupe.py`, `tests/test_invites_groupe_browser.py`, `GuestGroupTests` (iOS).

## Agenda (17.11, migration 20261117140000) — base, serveur, page publique, écrans web ; écrans iPhone à suivre
- Rendez-vous créés dans Party : `agenda_items` (propriétaire seul, RLS), calendriers `agenda_calendars` (« Mes soirées
  Party », « Juste pour moi », agendas .ics à adresse secrète, lus par le serveur pour leur seul propriétaire :
  `POST /api/account/agenda/ics`, app/agenda_ics.py, https seulement, jamais une adresse privée). Contrat complet des
  fonctions : `agenda_*` (relais iPhone `POST /api/account/agenda/rpc`, liste blanche `RELAY` d'app/agenda.py).
- Partage des dispos : groupe par groupe (`agenda_set_sharing`, tout décoché, accord daté, jamais Membres Vendredi Party
  d'office), bloqués exclus, quitter le groupe = arrêt (déclencheur), arrêter = tout effacé ; le serveur ne reçoit que des
  plages « pris » arrondies à 30 min sur 60 jours (`agenda_set_busy`, jamais titre ni lieu). « Qui est libre ? » :
  `agenda_group_free` (ceux qui ne partagent pas : `shares: false`, sans état, jamais « N'a pas partagé »).
- Liens publics (`private.agenda_links`, jeton 144 bits, 10 au plus, PERMANENTS par défaut ou 90 jours (`expires_at` null =
  permanent, migration 20261117150000), arrêter / rallumer à la même adresse, vues
  pour le propriétaire seul) ; page `GET /d/<jeton>` rendue par le serveur (app/agenda.py) : vouvoiement, polices système,
  aucune ressource externe (CSP nonce), noindex / no-referrer, même 404 neutre pour inconnu / arrêté / expiré, délai minimum
  choisi par lien (`min_notice_min` : sur le moment, 30 min, 1 h, 2 h, 8 h, 12 h par défaut, 24 h, 48 h, 7 jours ; sous 24 h le jour
  même devient possible ; `agenda_link_set_notice`), 60 jours au plus. Plusieurs durées par lien (`agenda_links.durations`,
  15 min à 4 h, 6 au plus, `agenda_link_set_durations` ; la plus courte = `duration_min`) : la personne qui réserve choisit
  (« Durée » sur la page, `slots_by`, `duration` de `agenda_booking_request`, refusée si le lien ne la propose pas ; migration
  20261117200000). Toute adresse depuis PARTY_PUBLIC_URL, jamais un domaine en dur.
- Demandes de rendez-vous (option du lien, éteinte par défaut) : créneau réservé 48 h, 5 en attente par lien, 1 par e-mail /
  téléphone, 3 / h par IP hachée (24 h), 20 / jour par lien, champ piège + 3 s de saisie, filtre (lien refusé dans le
  message, motif dit à l'inconnu), Accepter / Refuser / Signaler (`content_reports` : `booking_request`, `agenda_link`) /
  Bloquer l'expéditeur (empreintes) / Couper ; suivi par lien secret `/d/r/<secret>` (Annuler, Effacer mes données, .ics).
  Effacé aussitôt si refus / annulation / 48 h sans réponse, 30 jours après le rendez-vous sinon (pg_cron `agenda-tick`) ;
  l'agenda du membre garde « Rendez-vous · Prénom N. ». Jamais de SMS, d'appel ni de rapprochement avec un compte Party.
- Chaque lien choisit « Ce qui te rend occupé » (`agenda_links.calendars` : id des calendriers de Party / .ics, `ios:<id>`
  pour l'iPhone, jamais un nom ; null = tout, liens d'avant ; nouveau lien : tout coché). Les plages arrivent par calendrier
  (`agenda_busy.cal`, `for_groups`) : « Qui est libre ? » ne lit que les calendriers qui comptent pour les groupes ; l'iPhone
  envoie aussi ceux choisis par un lien actif (`AgendaStore.linkCalendars`), aussitôt après l'enregistrement du lien
  (`syncBusyNow`). Les demandes de rendez-vous rendent toujours occupé. Plages SANS calendrier (`cal = ''`, app d'avant le
  build 199) : comptent pour tous les liens (bug du 17.11, lien toujours libre). Marges par lien : `buffer_before_min` /
  `buffer_after_min` (0 à 240, par 5 ; écran : Aucune, 30 min, 1 h, 1 h 30, car les plages sont arrondies à 30 min) autour de tout ce qui rend occupé
  (`private.agenda_link_busy`, migration 20261117160000).
- Adresse lisible (migration 20261117170000) : `<site>/agenda/<nom>/<lien>` (app/agenda.py, `agenda_resolve` → même page,
  demande, signalement, aperçu ; le jeton n'apparaît jamais dans la page). Nom choisi une fois (`private.agenda_handles`,
  unique sur le site, 3–30, réservés `agenda_handle_reserved`, filtré comme un surnom ; `agenda_handle_set`) ; nom du lien
  `agenda_links.slug` unique pour soi (`agenda_link_set_slug`). Écran : « Adresse du lien » Lisible (défaut) / En lettres.
  `/d/<jeton>` marche toujours. Nom changé / lien arrêté : l'adresse lisible ne montre plus rien. Tests : `test_agenda.py`,
  `test_a_readable_address_agenda_name_link`, `test_links_empty_state_*`. Tests : `test_each_link_chooses_the_calendars_*`,
  `test_a_link_can_be_permanent`, `test_in_the_iphone_app_a_link_picks_iphone_calendars_*`, `AgendaTests`.
- Notification `booking_request` / `booking_cancelled` sans coordonnée ni texte libre, interrupteur
  `notification_prefs.booking_requests` (allumé) ; pastille `agenda_badge()` + signal `user:<id>`. E-mails : pas en v1,
  point d'accroche `mail_state`, statut `to_confirm` et `private.agenda_settings.double_opt_in`.
- Tests : `tests/test_agenda.py`, `tests/supabase_live/test_agenda_live.py`, `test_agenda_page_browser_live.py` (vrai
  navigateur : grille, liste, demande, réservée, acceptée).
- Écrans web (module Événements, `/agenda`, direction A validée) : semaine en jours empilés (par défaut, puis la dernière
  vue), jour avec trous « Libre · 1 h + Ajouter », mois ; `item` (titre, jour, heures ; « Plus d'options » ; « Juste pour
  moi ») ; `calendars` (« Voir ici » / « Partager », agendas .ics) ; `share` (tout décoché, groupe par groupe, le bouton
  compte les groupes) ; `free` = maquette A du 23.11 : calendrier des mois jour par jour dans l'ordre (dès la semaine
  d'aujourd'hui, « auj. »), chaque case « n/N » et d'autant plus verte que plus de monde est libre, meilleur jour encadré néon
  + carte « ★ Le mieux », résumé « X soirs où au moins ~60 % sont libres » ; toucher un jour = feuille (Disponible / Occupé
  en mots + rayures, Organiser / Faire voter) ; vote = 2–3 jours cochés ; le soir 18 h – 23 h, la journée 8 h – 17 h
  (`MODES`) ; « Les autres membres » grisés SANS texte ; « Organiser » → `/event/new?group&title&start&end`, « Faire voter » → `&poll=<iso,…>`) ;
  `links` (6B avant chaque lien, modèles, plages, champs Non / Facultatif / Obligatoire, aperçu) ; `requests` (Accepter,
  Refuser, Signaler → `agenda_booking_report` via ReportSheet `send`, Bloquer, Couper). Code : `lib/agenda.ts` (heure de
  Suisse, `rankDays`, `personState`, pont `nativeAgenda()` facultatif), `components/agenda/`. Entrées : « 📅 Agenda » de
  l'en-tête d'Événements et Réglages › Autres apps › Agenda (web : Settings.tsx), pastille `useAgendaBadge` (signal
  `user:<id>`). Web : plages des agendas .ics cochés → `agenda_set_busy('web')` (jamais de titre). Tests :
  `tests/test_agenda_browser.py` (base simulée), `tests/supabase_live/test_agenda_web_browser_live.py` (recette réelle).
- Tutoriel et assistant (23.11, `components/agenda/Tutorial.tsx`) : 5 cartes à CHAQUE arrivée sur l'Agenda tant que
  « Ne plus me le rappeler » n'est pas touché (`prefs.tutorial_off`, jsonb, sans migration) ; ✕ / Passer = pour cette fois ;
  « ❓ Revoir le tutoriel » en bas de l'accueil. `welcome_seen` (ancienne carte « Bienvenue ») ne cache plus rien. Assistant
  « Configurer mon agenda en 3 étapes » = les écrans existants avec `?setup=1` (Calendriers, Partager : tout décoché) puis
  `/agenda/setup` ; carte checklist sur l'accueil tant que relié + partagé ne sont pas faits (✕ = `prefs.setup_off`).
  Tests : `test_the_tutorial_opens_on_arrival_*`, `test_the_setup_wizard_leads_through_the_three_steps`.
- Avant la prod : privacy.tsx (section publique des demandes), CGU, App Privacy (e-mail), phrase EventKit, notes de revue.

## Agenda et Pronos gardés en test (décision de l'admin du 19.11)
- `agenda_enabled()` / `pronos_enabled()` (app/features.py, AGENDA_ENABLED / PRONOS_ENABLED, sinon site de test seulement) :
  éteints, `/api/account/agenda/*`, `/d/*`, `/agenda/*`, `/api/account/pronos/*`, `/prono/*` → 404 ; la page porte
  `data-agenda="off"` / `data-pronos="off"` (module : `agendaOn` / `pronosOn`, lib/features.ts : ni ligne « Autres apps »,
  ni « 📅 Agenda », ni carte Pronos de la fiche, ni bouton du groupe, ni interrupteur de notification ; leurs pages ramènent à
  l'accueil) ; iPhone : `/api/features` `agenda` / `pronos` (SettingsStore.agendaOn / pronosOn). Confettis éteints avec les Pronos.
- Leurs migrations (20261117140000-150000-160000-170000-180000-200000-210000, 20261118090000, 20261118095000 CGU) ne sont PAS
  en prod : à appliquer dans l'ordre le jour où l'admin les ouvre (aucune n'est redéfinie par une migration passée en prod
  le 19.11, sauf la contrainte content_reports_target_kind_check qu'elles complètent). Tests : `tests/test_apps_flag.py`.

## Pronos entre amis (avis f071c5f46e3d, 17.11, migration 20261117180000)
- Revue de conformité : paris AVEC argent (même payé hors de Party, TWINT, Revolut, Pot commun) = NON (Apple 5.1.1(ix),
  5.3.4, LJAr, ANJ). Seule voie : « Pronos » POUR L'HONNEUR, des points au classement du groupe. Jamais les mots pari / mise
  / pot / cagnotte / cote / gain à l'écran, aucun champ d'enjeu, aucun lien de paiement, Pot commun ou bar à côté, jamais
  de pièces de Zicou, jamais de prono sur l'alcool. La base refuse montants, devises, mise, tournée, TWINT… (`private.prono_text`).
- Tout par fonctions `prono_*` (schéma private, aucun accès direct). Réponses CACHÉES par la base (organisateur et admins
  compris) jusqu'au dévoilement : à la fin (`reveal = 'close'`) ou avec le résultat (`'result'`) ; réponse libre : toujours
  à la fin. Avant : on voit seulement QUI a joué. Après la 1re réponse : question et choix figés, fin déplaçable, Annuler.
- Qui joue : un de MES groupes (jamais Membres Vendredi Party), les participants d'un événement (« Pronos de la soirée »),
  des personnes croisées (`private.prono_known`), un lien `/prono/<jeton>` (connexion SMS, profil complet, CGU).
  Créateur : tout membre au profil complet + CGU ; il joue aussi. Types : choix (2–8), nombre (le plus proche), libre
  (l'organisateur coche), une personne. Points 1–10 choisis par l'organisateur ; classement par groupe, remise à zéro par qui
  gère le groupe. L'IA ne crée jamais de prono.
- Blocage : jamais dans le prono de l'autre ni vu ni notifié. Signaler : `prono` (report_content) et `prono_answer`
  (`prono_report_answer`, cible « <prono>:<auteur> ») ; « Masquer » cache le prono / la réponse.
- Notifications `prono_new`, `prono_result`, `prono_due` (pg_cron `pronos-tick`, à l'organisateur) ; interrupteur
  `notification_prefs.pronos` ; toucher → `/?tab=events&prono=<id>` (écran natif dans l'app iPhone).
- Web : `/pronos` (Réglages › Autres apps), `/prono/new`, `/prono/<id>`, `/group/<id>/pronos` (liste + classement),
  `/prono-invite/<jeton>`, carte sur la fiche. iPhone : écrans NATIFS (`ios/Party/Pronos/`, relais
  `POST /api/account/pronos/rpc`, app/pronos.py, photos signées) ouverts par `PartyNative.pronos` (open / list / create).
- Avant la prod : CGU (« aucun enjeu d'argent ni de boisson »), privacy.tsx, notes de revue Apple + compte démo dans une
  version acceptée AVANT l'ouverture, questionnaire d'âge relu (Gambling Non, Simulated Gambling None).
- Tests : `tests/test_pronos.py`, `tests/supabase_live/test_pronos_live.py`, `test_pronos_browser_live.py` (vrai
  navigateur), `PronosTests`, recette `ios/PartyUITests/RecettePronosUITests.swift` (Release + serveur local + base de TEST).

## Pronos v2 et confettis (ex-patates) (demande du 18.11, migration 20261118090000, CGU 2026-11-18)
- Les « patates » sont devenues des « confettis 🎊 » (décision de l'admin du 18.11) : TEXTE visible seulement, règles
  identiques. Les noms de code restent les anciens noms internes et ne se renomment jamais : `patates`, `patates_on`,
  `patates_enabled`, `PATATES_ENABLED`, `PronoPatates`, `PatateBadge`, `potato`, `harvest`, `compost`, `prono-patates-*`…
  La réaction stockée en base reste la valeur '🥔' (contrainte de `prono_react`) ; l'écran montre 🎊 (« Réaction confettis »).
- Argent réel (même « 5 balles » réglées à côté, même déguisé en confettis) : JAMAIS (Apple 5.1.1(ix) / 5.3.4, LJAr). Les
  confettis : monnaie pour rire, gratuits, jamais achetables / vendables / échangeables / transférables / convertibles,
  aucun lot, aucun lien avec Zicou, le bar, les billets, Pot commun. Revue : scratchpad pronos-v2/conformite-patates.md.
- Un sac par personne ET par terrain (groupe `g:` ou soirée `e:`) ; 100 au départ, remonte à 100 chaque lundi 0 h (heure de
  Suisse) s'il est plus bas, jamais cumulé ; 0 à 20 🎊 par prono ; partage de la piste au plus fort reste (somme nulle, JAMAIS
  de cote fixe) ; rendus si unanimes / personne / un seul lanceur / annulé / contestation gagnée ; versés 12 h après le
  résultat (contestation, vote 24 h) par `pronos-tick`. Saison = confettis ramassés ce mois-ci ; historique du sac à soi seul.
- Vocabulaire à l'écran : lancer, la piste, ramasser (« Tu ramasses »), au balai, ton sac, rendus (accords au MASCULIN) ;
  JAMAIS pari, mise, miser, cote, gain, cagnotte, jackpot, balles, CHF / €, ni coin / jeton / pièce pour les confettis (les
  pièces sont à Zicou) ; anglais (notes de revue) : « Confetti (free, valueless play tokens) », jamais « coins » ; aucune
  chance ni multiplicateur avant le dévoilement ; confettis animés seulement si juste. Rappel « Les confettis n'ont aucune
  valeur… » sous chaque sac (`NO_VALUE`, `PronoPatates.noValue`).
- Deux interrupteurs : serveur `patates_enabled()` (PATATES_ENABLED, sinon site de test seulement ; `/api/features`
  « patates ») ET base `private.prono_settings.patates_enabled` (éteint par défaut, allumé sur TEST). Prod : allumer
  seulement après une version iOS acceptée qui décrit les confettis (Notes for Review), questionnaire d'âge « Simulated
  Gambling » Frequent (18+), CGU 2026-11-18 en prod.
- Types : choice, yesno, overunder (ligne en demi-unité), number (« sans dépasser »), when (« C'est arrivé ! »), person,
  text, majority (« Devine ce que pense la bande », tranché seul), award (Trophée de la soirée : 8 catégories POSITIVES
  fermées, ≥ 3 votants, on se retire, jamais de confettis). 21 modèles `prono_templates()` (jamais d'alcool).
- Graphisme « Néon club » (maquettes pronos-v2/maquettes) : web `components/pronos/Kit.tsx` (+ list/, create/, play/,
  reveal/, board/), iPhone `ios/Party/Pronos/PronoKit.swift` (+ PronoRevealView). Le dévoilement web s'ouvre dans un `Modal`
  (sinon la fiche passait par-dessus) ; iPhone : `PronosStore.call` lit `/api/features` au premier appel.
- Tests : `tests/supabase_live/test_pronos_v2_live.py`, `test_pronos_browser_live.py` (recette réelle avec confettis),
  `tests/test_pronos_v2.py`, `tests/test_compliance_pronos.py`, `PronosTests`, recette `RecettePronosUITests` (Release).

## Discussions v2 (18.11, migrations 20261118120000 / 20261118121000)
- Qui écrit à qui : la BASE décide (`private.dm_link` → 'direct' / 'request' / 'none', `chat_link` pour les écrans).
  Direct : conversation acceptée, groupe en commun HORS Membres Vendredi Party, événement NON public en commun, organisateur
  ↔ personne qui a répondu à SON événement. Demande : VP seul en commun, même événement public, contact du répertoire,
  recherche. Aucun : blocage (deux sens), compte inactif, profil / CGU manquants, « Demandes de message : Personne ».
  L'app ne fait que proposer ; jamais de suggestion « tout le site » ni de recherche par numéro.
- Listes « Nouveau message » (`chat_people_search`, `chat_people_suggestions`) : `private.dm_link_listed` = même lien SANS
  les CGU de qui cherche (migration 20261119090000) ; écrire garde `dm_link` → feuille des CGU. Sinon, à chaque nouvelle
  version des CGU, la recherche était vide pour tous (retour du 19.11). Test : `test_discussions_recherche_cgu_live.py`.
- Demande de message (`open_direct_chat`, `direct_chats.status`) : UN message texte, sans photo, vocal, lien ni numéro
  (garde `guard_direct_message`, `request_pending`) ; Accepter / Supprimer / Bloquer / Signaler ; l'expéditeur n'est
  jamais prévenu d'un refus. Plafonds : 10 nouvelles / 24 h, 30 en attente (`limit`) ; devinette de numéro : 20 échecs
  / 24 h. Refusée : effacée aussitôt ; ignorée : 30 jours (`chat-requests-tick`). Notification `message_request`
  (« … veut t'écrire », sans contenu, une fois) + interrupteur `notification_prefs.message_requests` (web + iPhone).
- Réglages (`chat_prefs`, `chat_prefs_get` / `chat_prefs_set`) : « Demandes de message » Tout membre / Personne et
  « Confirmations de lecture » (réciproques) dans Réglages › Confidentialité, web (`settings/privacy.tsx`) et iPhone
  (`ChatPrefsSection`). « écrit… » = signal en direct, jamais en base ; ni Vu ni écrit… dans une demande ou avec un bloqué.
- Root : ne lit JAMAIS les messages directs, les demandes ni les groupes privés (`member_groups.private_chat`, créés par
  « Nouveau message », `create_chat_group`) ; il lit les autres groupes (dit dans privacy.tsx et les CGU). Jamais VP privé.
- iPhone : tout passe par `POST /api/account/chats/rpc` (app/chat_rpc.py, liste blanche RELAY, mêmes erreurs que
  pronos/rpc, terms_required → 403). Toute nouvelle fonction publique des Discussions = ajoutée à RELAY.
- Mini-profil (`member_mini`) au toucher d'un nom ou d'une photo PARTOUT (web `useMiniProfile().open`, iPhone natif),
  « Envoyer un message » désactivé avec la raison si 'none'. « Déjà vu N fois » = soirées PASSÉES où les deux étaient
  présents (Présent, organisation, billet scanné), sous `can_see_event`, calculé à l'affichage, jamais stocké.
- Fichiers : signaler un message avec photo / vocal le copie dans `moderation-evidence` (modérateurs seuls, effacé avec le
  signalement) ; case « Joindre les 10 messages précédents » décochée ; « Masquer » prévient l'auteur (`content_hidden`,
  motif + contestation) ; fichiers orphelins de `chat-photos` / `group-photos` effacés par le serveur (6 h) ; photos et
  vocaux 90 jours ; messages directs jusqu'à la suppression du compte de l'un des deux.
- Textes : CGU 2026-11-18 « Messages directs et demandes » et politique « Discussions et messages directs » (web = iPhone,
  mot pour mot) ; phrase Contacts (project.yml) avec les suggestions ; notes de revue (section DISCUSSIONS, 2 comptes de
  démo). Tests : `tests/test_compliance_discussions.py`, `tests/supabase_live/test_discussions_v2_live.py`,
  `tests/test_chat_rpc.py`, `tests/test_discussions_moderation.py`.

## Discussions v2 « Néon club » (demande du 18.11, migrations 20261118120000 et 20261118121000)
- Contrat complet : scratchpad de la session (discussions/contrat.md) ; règles de la base : qui écrit à qui = `private.dm_link`
  (direct / request / none), JAMAIS décidé par l'app. Demande de message : un seul message texte, 10 par jour, 30 en attente,
  purge `chat-requests-tick` ; accepter / supprimer / signaler / bloquer. Groupes privés (`member_groups.private_chat`).
- Mini-profil (`member_mini`) : « Jamais rencontré » / « Déjà vu N fois » = soirées PASSÉES vécues ensemble
  (`private.met_events`, sous `can_see_event`), les 3 plus récentes ; à venir ensemble, groupes en commun.
- « Envoyer un message » depuis tout profil ; « Nouveau message » (une personne → direct, plusieurs → nouveau groupe).
- Web : supabase direct (`/chats`, `/chats/new`, `/chats/requests`, `/chats/archived`) ; iPhone : écrans natifs
  (ios/Party/Chats/List, People, Conversation) par le relais `POST /api/account/chats/rpc` (app/chat_rpc.py, liste blanche).
  Pastille de l'onglet : `chat_badge`. `direct_chats` n'est PAS dans la publication temps réel : demandes suivies par le
  signal `user:<id>` (`direct_chat_changed`) ; ne jamais l'ajouter à un `useRealtime`.
- Tests : `tests/test_chats_*_browser.py`, `tests/test_chat_rpc.py`, `tests/test_compliance_discussions.py`,
  `tests/supabase_live/test_discussions_v2_live.py`, `test_discussions_moderation_live.py`, recette réelle
  `test_discussions_v2_browser_live.py`, iOS `ChatsListTests`, `ChatsPeopleTests`, `ConversationV2Tests`.
- Avant la prod : correctif D1 (les admins lisaient photos et vocaux des messages directs), clé vault `storage_secret_key`,
  compte démo « Apple-test 2 », représentant UE, notes de revue Apple.

## Note privée sur un profil (avis ede29a5bb24e, 22.11, migration 20261122132000)
- `public.member_notes` (auteur, personne, 500 caractères ; cascade sur les deux comptes) : RLS auteur SEUL, jamais lue par la
  personne notée ni montrée à un admin, jamais partagée ; `member_note_get` / `member_note_set` (vide = effacer), relais iPhone
  (RELAY d'app/chat_rpc.py). Bloc « 📝 Ma note privée · Visible par toi seul » : mini-profil web (`PrivateNote.tsx`) + fiche
  `/member/<id>`, iPhone `PrivateNoteCard`. Tests : `tests/supabase_live/test_notes_privees_live.py`, `test_chats_people_browser.py`.

## Groupes libres (décision de l'admin du 22.11, migration 20261122150000)
- « Chacun est libre de faire ce qu'il veut avec son groupe » : un événement réservé UNIQUEMENT à des groupes ordinaires
  (visibility 'invited', sans lien public, au moins un groupe non système en attente ou accepté : `private.group_only_event`)
  ne passe JAMAIS par la validation du site, même d'un Guest ; la règle du groupe (`events_need_approval` →
  `event_groups.status`, `answer_group_event`) décide seule. Public, Membres Vendredi Party, « Sur invitation » sans groupe :
  validation du site inchangée (`require_approval`). Statut décidé par `guard_event` à la publication (brouillon puis statut) ;
  insertion directe « pending » puis groupe : `zzz_event_groups_free_publish`. Un événement publié qui s'ÉLARGIT (invitation /
  groupe → public ou Membres VP) sans `events.publish_direct` repasse « pending ». Modifier un événement publié : toujours
  `events.edit_own_published`. Celui qui a `events.create` organise ce qu'il crée (`is_organizer`, Guest compris).
- Validation du site : Admin, Co-admin ET Organisateur (`events.approve`) ; ceux-là voient les propositions (`can_see_event`).
  Choisir « Public » sans publish_direct dit AVANT de publier qui valide et que l'équipe peut modifier / refuser / retirer
  (`PUBLIC_REVIEW`, VisibilityChoice.tsx ; formulaire, étape 2) ; CGU « Événements publics et groupes ».
- Admins du site (`sees_all_groups`) : TOUS les groupes et leurs membres, groupes privés de Discussions compris, JAMAIS leur
  contenu (`private.reads_group`, chat-photos inchangés) ; la page d'un groupe privé ne leur donne ni Discussion ni Réglages.
- Tests : `tests/supabase_live/test_groupes_libres_live.py`.
- Modifier son événement (22.11, migration 20261122160000) : le CRÉATEUR modifie toujours son événement publié. Public,
  Membres VP ou « Sur invitation » sans groupe, sans `events.publish_direct` ni `events.edit_own_published` : il repasse
  « pending » (nouvelle validation du site, formulaire : « ta modification repasse en validation »). Réservé à ses groupes :
  le groupe décide (`private.regroup_after_edit` : simple membre d'un groupe « Événements à valider » → event_groups
  « pending » ; qui gère le groupe : libre). Réenregistré sans changement : rien. created_by / approved_by intouchables.
- Droits de l'équipe : `events.edit_others` (« Modifier les événements des autres » : organise l'événement d'un autre,
  jamais son brouillon, jamais son statut) et `events.remove_others` (« Retirer / annuler les événements des autres » :
  annuler seulement), Admin et Co-admin au départ, PAS Organisateur (l'admin les donne). `private.own_event` = créateur
  ou co-organisateur ; tout autre non-admin passe par ces droits dans `guard_event`.
- Rôle « Modérateur » (`moderator`, entre Organisateur et Co-admin) : droits de l'Organisateur + `moderation.reports`,
  `chat.moderate`, `events.approve`, `members.approve` ; jamais `members.ban`, `members.roles`, `events.manage_all`,
  edit_others / remove_others. Sous le seuil Co-admin : ni admin du site, ni tous les groupes. Tout seuil de rang se
  compare par clé (`role_rank('coadmin')`), jamais par nombre.
- Tests : `tests/supabase_live/test_modifier_moderer_live.py`, `tests/test_modifier_moderer_browser.py`.

## Souvenirs (avis 74d36b93e7bd, 24.11, migration 20261124090000) — socle base + serveur + écrans web ; écrans iPhone à suivre
- Option par événement `events.souvenirs_enabled` (éteinte par défaut, jamais allumée par l'IA : hors du schéma de
  ai_events.py / ai_event_edit.py) et `souvenirs_keep` (« Garder les photos après la story », ALLUMÉ par défaut) ; réglés
  par l'organisation seule (`souvenir_settings`, garde `souvenirs_guard`), FIGÉS dès la 1re photo (`souvenirs_locked`).
- Prise de vue : Présent (jamais en liste d'attente : migration 20261124140000), Peut-être et organisation (`private.souvenir_circle`), profil complet, CGU ; du début à la fin + 2 h
  (sans fin : début + 12 h), avant le dévoilement ; 3 photos par personne (plusieurs jours : 3 en tout), jamais revues,
  annulables 5 s (`souvenir_cancel`, 8 s en base). Envoi par le serveur seulement : `POST /api/account/souvenirs/photo`
  (app/souvenirs.py, 25 Mo au plus par photo, AUCUN plafond par soirée), puis `souvenir_take`. Seul le serveur crée une
  photo : ticket à usage unique (`souvenir_upload_ticket(e, p_key)`, 2 min, table `private.souvenir_tickets`) avec SA clé —
  variable `SOUVENIRS_SECRET` = secret `souvenirs_server_key` du coffre de la base (à renseigner dans les piles prod et test,
  sinon « L'appareil photo n'est pas encore prêt », 503) ; `souvenir_take` le consomme. Ne jamais mettre
  `souvenir_upload_ticket`, `souvenir_readable` ni `souvenir_trash_*` dans `RELAY`. La règle de dépôt du compartiment
  storage (`souvenir_may_upload`, ticket exigé) reste, mais plus rien n'y écrit.
- FICHIERS SUR LE DISQUE DU SERVEUR (décision de l'admin du 24.11, migration 20261124150000 ; plan Free de Supabase : 1 Go,
  5 Go de sortie par mois) : `DATA_DIR/souvenirs/<événement>/<auteur>/` — `<id>.orig.jpg` = l'ORIGINAL, jamais réencodé
  (seuls GPS, numéros de série, propriétaire et MakerNote quittent l'EXIF ; date, orientation et réglages restent ; octets
  de l'image, du SOS à la fin, identiques : `strip_jpeg`) ; `<id>.screen.jpg` = version écran 2048 px JPEG 85 (story, grilles,
  relecture) ; au bout de `SOUVENIRS_ORIGINAL_DAYS` (7 par défaut) la tâche du serveur remplace l'original par `<id>.jpg`
  (2560 px, JPEG 90, date gardée), qui reste 13 mois. PNG / WebP : un JPEG 95 neuf. Moins de 1 Go libre : 503.
  « ⭐ Garder », « Enregistrer » et le téléchargement donnent l'original (`original` du relais) pendant les 7 jours.
- Lecture : le relais demande à la base, avec le jeton de la personne, ce qu'elle peut voir (`souvenir_readable(paths)` →
  `souvenir_may_read`), puis chaque photo reçoit `url` (écran) et `original` = liens RELATIFS signés par le serveur (HMAC
  dérivé de DATA_DIR/secret, 10 à 15 min, stables 5 min) `GET /api/souvenirs/file/<jeton>?v=screen|original[&download=nom]`
  (`Cache-Control: private`, ETag, 304). Modération : `POST /api/account/souvenirs/links` (reports.tsx `souvenirLinks`,
  moderation_api `souvenir_links`), la copie porte toujours `bucket: souvenirs`. Jamais de lien signé Supabase Storage.
- Effacement : toute ligne effacée met son chemin dans `private.souvenir_trash` ; le SERVEUR la vide toutes les 5 min
  (`souvenir_trash_take` / `souvenir_trash_done`, sa clé ; `Souvenirs.chores` : corbeille + originaux de 7 jours) et efface
  les 3 fichiers ; la base n'y touche plus (`souvenir_files_gc_now` : anciens objets du compartiment seulement). Copie de nuit
  vers le NAS, miroir `rsync --delete` (deploy/souvenirs-nas.md / .sh, cron de l'hôte, à appliquer par l'admin) ; Admin ›
  Réglages › Serveur : « 📸 Souvenirs : N photos · X Mo sur le serveur · dernière copie NAS : … » (`/api/admin/souvenirs`,
  `souvenirs/.derniere-copie-nas`). 150000 à réappliquer après toute réapplication de 090000.
  Corps : `BIG_BODY` (main.py) autorise 25 Mo sur la seule route photo (12 Mo ailleurs).
  Tests : `tests/test_souvenirs.py` (EXIF, pixels à l'octet, 2048, 2560 après 7 jours, lien expiré / falsifié, droit refusé,
  corbeille), `test_souvenirs_live.py` (bloc « disque »).
- L'organisation (créateur, co-organisateurs, `events.manage_all`) voit TOUJOURS les photos avant le dévoilement, sans
  réglage (`souvenir_review`), et en retire (`souvenir_remove`) : l'avis « 📸 Souvenirs actif » aux invités doit le dire.
- Dévoilement : fin + 24 h (pg_cron `souvenirs-tick`) ou « Dévoiler maintenant » (`souvenir_reveal_now`, JAMAIS avant la fin) ;
  notification `souvenirs_revealed` au cercle, une fois (interrupteur `notification_prefs.souvenirs`). Story de 24 h
  (`souvenir_story`) : toutes les photos au cercle ; « ⭐ Garder dans mes souvenirs » (`souvenir_keep` / `souvenir_unkeep`,
  table `souvenir_keeps` = une RÉFÉRENCE, jamais une copie) seulement si `souvenirs_keep`. Mes photos y sont d'office.
- Après la story : `souvenir_mine` = mes photos (`origin` « taken ») + gardées (« kept »), ordre chronologique, 13 mois.
  `souvenirs_keep` éteint : rien ne reste, `souvenir_keep` refusé, lignes et fichiers effacés à la fin des 24 h.
  Plus de partage par l'auteur ni d'onglet « Partagées » ; plus de « Je suis sur cette photo » (décisions du 24.11).
- Une photo gardée disparaît des souvenirs des autres si l'auteur la supprime (`souvenir_delete`), si l'organisation la
  retire, si elle est signalée / masquée, ou en cas de blocage (dans les deux sens, partout : story, souvenirs, compteur).
- Signaler (`report_content` type `souvenir`, motif `my_image` « Je suis sur la photo et je ne veux pas qu'elle soit
  montrée » en plus des habituels) : masquée AUSSITÔT pour tous ; modérateurs prévenus (`report_new`) ET organisation
  (`souvenir_reported`, interrupteur `souvenirs` dans Réglages › Notifications, may_receive_push, blocage) ; l'organisation la retire ou la remet (`souvenir_restore`) ; la modération
  de Party a le dernier mot (« Masquer » efface, « Classer » remet). Décision de l'admin (24.11) : le signalement va à
  l'organisation, qui décide ; elle VOIT donc la photo masquée par un signalement (`souvenir_may_read` : `hidden_at` +
  `souvenir_staff` ; lien signé dans `reported` de `souvenir_review`), les autres non ; retirée par la modération ou
  supprimée : plus rien. Test : `test_the_organization_sees_a_reported_photo_to_decide_never_one_removed_by_moderation`.
- Toute ligne effacée (auteur, organisation, modération, compte, événement, story sans « garder », 13 mois) met son fichier
  dans `private.souvenir_trash`, vidée par le serveur (disque, puis NAS la nuit). Temps réel : `event_changed` sur `souvenir_photos`. Compteur : `souvenir_counter` (le NOMBRE
  seulement, jamais qui ni quoi). Bulles : `souvenir_stories`, `souvenir_mark_seen` (`souvenir_seen`).
- Bon sens (24.11, migration 20261124130000, à réappliquer après toute réapplication de 090000 / 120000) : nouvelle ligne
  d'événement (récurrents) = verrou et dévoilement à zéro pour tous les rôles ; `souvenir_restore` refuse sa propre photo et
  un signalement `my_image` ouvert (modération seule ; `can_restore` dans `reported`) ; événement non publié : ni dévoilement
  ni notification ni story ; date déplacée : dévoilement posé avant la nouvelle fin retiré, notification réarmée ; 5 photos
  masquées au plus par signaleur et par soirée (au-delà : modération seule) ; story refusée à qui a dit Présent lui-même après
  la fin (`private.souvenir_late`, `souvenir_viewer`), sauf s'il a pris une photo. Tests : `test_souvenirs_live.py` (bloc « bon sens »).
  Écran : `can_restore` faux → pas de « Remettre », « La modération décide » ; un refus de `souvenir_restore` s'affiche tel quel
  puis la liste est relue. Événement annulé : la fiche garde « Mes souvenirs » (sans appareil ni story) s'il reste des photos.
- Avant la prod : CGU, privacy.tsx (13 mois, EXIF retirés), notes de revue + démo déjà dévoilée, NSCameraUsageDescription,
  anti-capture iPhone de la story (comme `SecretCardsView`), story réservée à l'app iPhone.
- Écrans web (maquette souvenirs-v2, module Événements, `components/souvenirs/`, `lib/souvenirs.ts`) : tout par le relais
  `POST /api/account/souvenirs/rpc` (liens signés) ; carte de la fiche `SouvenirsCard` (avis avant le dévoilement, appareil
  jetable, « 📸 Prendre une photo · N restantes » = `<input capture>` → `/api/account/souvenirs/photo`, « Annuler » 5 s SANS
  aperçu, compteur, compte à rebours, carte du dévoilement, « 👀 Relire les photos (N) » + « Dévoiler maintenant », signal
  `event:<id>`) ; `StoryViewer` (seulement si `keep` ; sinon « se regarde dans l'app iPhone »), `MySouvenirs` (Toutes / Prises par
  moi / Gardées, lien `download=`), `ReviewSheet` (signalées en tête avec le motif, Retirer / Remettre ; mes photos absentes) ;
  réglages `SouvenirsSettings` dans le formulaire (avertissement orange, figés) ; liens `?souvenirs=1|review` (events-shell.js,
  ouverts une fois). App iPhone : `PartyNative.souvenirs.camera / story / save` (pont-ios.md), retour par
  `window.PartySouvenirs.changed(id)` (index.html le passe au cadre). Modération : la copie porte `bucket: souvenirs`
  (reports.tsx, moderation_api.py). Didacticiel `SouvenirsTutorial` (modèle de l'Agenda) : 5 cartes (+ 2 pour l'organisation,
  variante sans enregistrement), d'office UNE seule fois par appareil (localStorage `party-souvenirs-tutorial-off`, posé
  dès qu'il s'ouvre ; avis « bon sens » du 24.11), jamais d'office par un lien `?souvenirs=` ; ensuite « ❔ Comment ça
  marche » sur la carte et dans les réglages. Texte visible du réglage `souvenirs_keep` : « Garder les photos après la
  story » (jamais « Autoriser l'enregistrement »). Envoi web : le fichier TEL QUEL (jamais réduit dans le navigateur),
  délai de 60 s, « ↻ Réessayer » renvoie la même photo. « Mes souvenirs » reste visible hors du cercle (passé « Pas
  présent ») s'il reste des photos ; « 👀 Relire » caché après la story (lien d'un signalement seul).
  Bandeau « 📸 Les souvenirs sont arrivés » en haut de la discussion de l'événement pendant la story (`souvenir_counter`,
  aucune migration) : web `SouvenirsChatBanner` (GroupChat mode event → fiche `?souvenirs=1` ou story native), iPhone
  `SouvenirChatBanner` (ConversationView, `openStory`). Test : `test_the_event_chat_shows_the_arrived_souvenirs_and_opens_the_story`.
  iPhone : le bandeau est un VStack (un Group vide ne lançait jamais son `.task` : bandeau jamais affiché, recette du 24.11) ;
  échec de lecture → nouvel essai 5 s. Story native ouverte par une notification : la fiche derrière reçoit `?souvenirs=native`
  (WebModel, events-shell.js) : ni story web ni didacticiel d'office par-dessus.
- Tests : `tests/test_souvenirs.py`, `tests/supabase_live/test_souvenirs_live.py`, `tests/test_souvenirs_browser.py`,
  `tests/supabase_live/test_souvenirs_browser_live.py` (recette réelle).
- App iPhone (24.11, contrat pont-ios.md) : `PartyNative.souvenirs.camera(id)` (appareil NATIF AVFoundation, jamais la
  Photothèque ni d'aperçu, « N poses », « Annuler » 5 s, refus full / closed / profile_required, terms_required → CGU puis
  nouvel essai), `.story(id)` (story native : photo + auteur dans ScreenshotProof comme SecretCardsView, ⭐ Garder, ⋯ Signaler
  motif my_image en tête / Bloquer `set_direct_block`, `souvenir_mark_seen`), `.save(url)` (Photos, ajout seulement, le fichier
  tel quel avec sa date ; liens `/api/souvenirs/file/` du serveur de l'app seulement, relatifs rattachés à AppConfig.baseURL) ; à la fermeture : `window.PartySouvenirs.changed(id)` (page et cadre).
  Appareil : pleine résolution (`maxPhotoDimensions` le plus grand), `.quality`, JPEG 0,95, fichier du capteur envoyé tel
  quel (au-delà de 24 Mo seulement : 0,9). Story : photos déjà vues gardées par photo (`SouvenirImageCache`, mémoire +
  Caches/souvenirs, 3 jours). Code : `ios/Party/Souvenirs/`. Bulles en haut des Discussions (`souvenir_stories` : story néon, labo gris + cadenas + compte
  à rebours, migration 20261124120000). Toucher : `souvenirs_revealed` → `?souvenirs=1` (story native), `souvenir_reported`
  → `?souvenirs=review` (fiche) ; send-push et send-web-push. Réglages › Notifications › Souvenirs. Recette simulateur :
  `PARTY_E2E_SOUVENIR_CAMERA=1` (image de test, DEBUG / E2E_HOOKS seulement), `ios/PartyUITests/RecetteSouvenirsUITests.swift`.
  Tests : `SouvenirsTests`, `tests/test_souvenirs_ios.py`.

## Couverture d'événement (demande de l'admin du 25.11, migration 20261125120000)
- « 🖼️ Changer la couverture » (fiche et formulaire Modifier ; mêmes droits que Modifier : créateur, co-organisateurs,
  `events.manage_all`, `events.edit_others` hors brouillon) → `CoverSheet` : 📷 Ma photo (recadrage 16:9, `PhotoCropper`
  `aspect`), 🔎 Proposées (Pexels si `PEXELS_API_KEY`, sinon Openverse cc0 / pdm / by), 🌐 Officielle (Claude + recherche web
  d'Anthropic trouve la page de l'organisateur / salle / billetterie, puis son og:image ; jamais moteur de recherche, réseau
  social ni banque d'images), 🎨 Affiche Party, Retirer. JAMAIS d'image générée par un modèle d'image.
- Serveur seul (`app/event_covers.py`, `/api/account/event-cover/*`) : toute image téléchargée (link_reader, adresses
  publiques) puis réencodée par `Covers.keep` (EXIF / GPS retirés) ; vignettes en `data:` ; l'app choisit par `pick`
  (30 min, la personne et l'événement), jamais par une adresse. CGU exigées (`my_terms` → 403 terms_required). Écriture
  avec le jeton de la personne (RLS + garde de statut : un créateur sans `edit_own_published` repasse en validation).
  4 recherches / minute, 40 / jour par personne. Crédit `events.cover_credit` / `cover_credit_url` sous la couverture.
- Sans boisson : requêtes, titres et textes alternatifs filtrés (`DRINK_RE`) puis tri par Claude (vision) quand l'IA est
  permise (droit `ai.use` + accord) ; sinon requêtes tirées de mots connus, jamais le texte de la personne. Image officielle :
  IA exigée ; dans l'app App Store (« PartyStore »), refusée pour un événement ou une page à boisson.
- Didacticiel : bulle « Nouveau » une fois par appareil (localStorage `party-cover-tip-off`). Temps réel : `event_changed`.
- Avant la prod : clé Pexels dans les piles (sinon Openverse), politique de confidentialité (Pexels / Openverse reçoivent des
  mots-clés, Anthropic le titre / texte / lieu et la recherche web), migration en prod.
- Tests : `tests/test_event_covers.py`, `tests/test_event_cover_browser.py`, recette `tests/supabase_live/test_couverture_browser_live.py`,
  `ios/PartyUITests/RecetteCouvertureUITests.swift`.
