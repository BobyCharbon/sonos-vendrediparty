# Visuels App Store de Vendredi Party

Tout ce qu'il faut pour la page produit de l'App Store et le partage, au même endroit. Les captures sont de vraies
captures de l'app App Store (la BETA en est la copie exacte ; simulateur, configuration Release, mêmes réglages que la
production : `/api/features` de la prod lu le 28.11.2026, `bar: false` pour l'app App Store), posées dans un fond aux
couleurs de Party avec un titre. Données de démonstration inventées (aucune vraie personne, aucun visage), base de TEST
seulement. Refaites le 28.11.2026 tard le soir sur develop f603f3df (feuilles hors de la barre verticale du Duo, invites raccourcies des Discussions, marge sous l'annonce épinglée, onglet Événements jamais sur Réglages) : quatre onglets (Jeux, Événements,
Discussions, Réglages), jamais l'onglet Musique (il n'existe qu'après un code de soirée à 6 chiffres).

Jamais à l'écran : onglet Musique, bar, boisson, emoji 🍻🍺🥃🍸🍹🍷, jeu caché de l'app (`HIDDEN_GAMES` d'app/store_app.py :
Casino, Blackjack, Beer pong, Biskit, Purify, Pyramide, Je n'ai jamais, Qui de nous ?, Roulette, Tu me connais ?, Le Masque),
Zicou, Agenda, Pronos, confettis, Souvenirs, couverture IA, « ✨ IA » de la fiche, prénom tapé librement dans un jeu
(prénoms de la liste `PLAYER_NAMES` ou « Joueur N »), prix de l'app, logo Apple. Icône de l'app reprise telle quelle (`ios/Party/Assets.xcassets/AppIcon.appiconset/icon-1024.png`).

Contrôle du 28.11 (passe sur f603f3df) : les 20 PNG ouverts, titres et sous-titres recadrés à 100 %, écrans bruts relus
en entier (Duo à 100 %, 6,9" à ~90 % puis zones douteuses à 100 %) ; tailles, RVB sans alpha et copies identiques à
l'octet vérifiées par script ; arbres d'accessibilité (`.txt`) fouillés (Musique, boissons, jeux cachés, Zicou, Agenda,
Pronos, Souvenirs…). Pastilles : celles des DONNÉES (`demo_data.py quiet`), le test vérifie « 2 » sur l'onglet Événements
de chaque capture. Même passe refaite sur un build Release SANS `E2E_HOOKS` ni `demo_only.js` (référence, 6,9" et Duo) :
écrans identiques au pixel, pastilles comprises, sauf le code et le QR de la salle de jeux (03, tirés au hasard) et, en
6,9", le bas de la liste 01 (une carte « Absent » d'une autre recette de la base de TEST, que `demo_only.js` cache) ; 05
non refaite (fiche « Créer avec l'IA » figée par les hooks, sans appel à l'IA). Référence sans hooks, à la main (les tests
unitaires ne compilent pas sans `E2E_HOOKS`) : `xcodebuild build … PARTY_SWIFT_CONDITIONS=` dans un autre dossier de build,
`build-for-testing` avec `E2E_HOOKS`, puis dans le `.xctestrun` produit, `UITargetAppPath` remplacé par l'app sans hooks et
`xcodebuild test-without-building -xctestrun … -only-testing:PartyUITests/VisuelsAppStoreUITests/testCaptures` (étapes
sans `ia`, `TEST_RUNNER_VISUELS_JS` vide). Passes d'un seul tenant, sauf 08 du Duo (seconde passe `chats` : cadrage de la
liste sous « Nouveau message »).
Restent, assumés : bas d'écran coupés par le défilement (6,9" 01, 03, 06 ; Duo 01, 02, 03, 09 : contenu qui continue sous
l'indicateur d'accueil), « Tous les jeux » de 09 (6,9") sous l'indicateur d'accueil (le remonter couperait le titre
« Méninges » en haut), fil de 04 clairsemé en 6,9" (raccourci pour le Duo), libellé d'accessibilité « … dans Google Maps »
de l'icône de carte de 05 (invisible à l'écran), « Ajouter à mon agenda » au-dessus de la carte du sondage sur le Duo
(calendrier abonné, pas l'app Agenda ; même cadrage qu'avant).

Piège : après l'export du module contre la base de TEST (étape 1), `npm run build` sans `--clear` dans `web/events`
reprend le cache de Metro et donne un `web/events/dist` branché sur la base de TEST : tous les tests navigateur (qui
simulent la base de production) échouent. Refaire `npx expo export --platform web --output-dir dist --clear` puis
`node scripts/postbuild.mjs`.

## Où les mettre dans App Store Connect

App Store Connect › Vendredi Party › version iOS › **Français** › *Aperçus et captures d'écran*.

### `captures-6.9/` : iPhone 6,9 pouces (obligatoire), 1320 × 2868, PNG sans transparence

Envoyés par `tools/appstore_submit.py screens` (ou glissés à la main) dans cet ordre (le maximum d'Apple ; les 3 premières s'affichent dans les résultats de recherche).
Copie identique dans `ios/appstore/screenshots/`, que `tools/appstore_submit.py screens <clé> <version>` envoie dans
l'ordre des noms.

| Fichier | Titre | Sous-titre | Écran montré |
|---|---|---|---|
| `01-evenements.png` | Toute la soirée sur ton téléphone | Tes événements, tes groupes et tes invitations | Événements : 4 bulles entières (Crée ton groupe, Membres Vendredi Party, Les Lucioles, Tout voir), bandeau « Nouveau sondage », « Tu y vas » ; pastille 2 venue des données |
| `02-fiche.png` | Une fiche claire, tout est dedans | La date, le lieu, l’itinéraire et qui vient | Fiche d'une soirée avec couverture, 10 présents · 2 peut-être |
| `03-jeux.png` | Une salle de jeux pour tout le groupe | Un code, tout le monde rejoint et on vote | Salle de jeux : code, QR, joueurs aux prénoms de la liste de l'app (Léa, Hugo, Inès, Tom, Zoé, Nathan, Chloé), « Le plus voté : Quiz » ; seuls les jeux de l'app |
| `04-discussion-evenement.png` | Discute avec ceux qui viennent | La discussion de la soirée, entre invités | Discussion native de l'événement (annonce épinglée) : fil court, aucune bulle coupée sous le bandeau, même sur le Duo |
| `05-ia.png` | Décris ta soirée, l’IA prépare tout | Tu vérifies, tu invites et tu publies | « Créer avec l'IA », étape 1 « La soirée » |
| `06-sondage.png` | Fixe la date avec ta bande | Chacun vote : oui, si besoin ou non | Sondage de dates d'un week-end (carte « Quelle date ? » posée sous la barre du haut) |
| `07-billet.png` | Ton billet dans ta poche | Ton code, scanné à l’entrée par l’organisateur | Billet QR d'un événement à billets |
| `08-discussions.png` | Groupes, messages et soirées | Toutes tes conversations au même endroit | Discussions (Néon) : « Archivées 1 » (Vendredi Party, archivée par Léa), Les Lucioles (photo), 2 messages privés, 2 événements ; aucune ligne sous « Nouveau message » (Duo : liste remontée juste assez, bouton rond) ; uniquement des conversations de démonstration (le test échoue sinon) |
| `09-meninges.png` | Méninges, ton jeu solo | Vitesse, mémoire, logique : 5 mini-jeux par jour | Méninges (Jeux › Jeux solo) après une semaine de jeu de Léa : 861 °M, 7 jours d'affilée, six domaines, L'Échauffement du jour |
| `10-pot-commun.png` | Les comptes sans prise de tête | Pot commun : qui a payé quoi, qui doit combien | Pot commun d'un week-end |

### `captures-duo/` : iPhone Duo, écran extérieur, 1398 × 2034, PNG sans transparence

Facultatif aujourd'hui (Apple : « Starting in April 2027, screenshots will be required for any app using the iOS 27.1 SDK
or later »). Mêmes 10 visuels, mêmes titres, dans le même ordre, faits sur le simulateur « iPhone Duo » (écran extérieur :
la barre d'onglets du système y est verticale, à droite). Copie dans `ios/appstore/screenshots-duo/`, que
`tools/appstore_submit.py screens` envoie aussi (jeu `APP_IPHONE_DUO`, anciennes captures retirées d'abord).
Le grand titre « Événements » tient sur une ligne (vérifié en pleine résolution le 28.11). Sur cet écran court, la salle
de jeux est montrée à partir du code (jamais un titre de section coupé en bas).

### Aperçu vidéo : aucun

L'ancien tour de l'app (25.11) montrait l'onglet Musique : il est retiré du dépôt et `tools/appstore_submit.py screens`
retire tous les aperçus vidéo de la fiche fr-FR (`appPreviews`, chaque `previewType`). `apercu.sh` reste pour en refaire
un plus tard (886 × 1920, 15 à 30 s, sans onglet Musique).

### `bannieres/` : en-têtes et partage (hors App Store Connect)

| Fichier | Taille | Usage |
|---|---|---|
| `en-tete-1920x1080.png` | 1920 × 1080 | En-tête promotionnel (site, présentation, réseaux) |
| `partage-1200x630.png` | 1200 × 630 | Image Open Graph du partage d'un lien (`og:image`) |
| `carre-1080x1080.png` | 1080 × 1080 | Publication carrée (Instagram, WhatsApp) |

Nom « Vendredi Party », sous-titre « Musique, jeux et soirées » (le sous-titre de la fiche App Store reste
« Événements, soirées et jeux », voir `docs/app-store/fiche-app-store.md`).

### `brut/` : captures brutes du simulateur (sans titre ni fond)

Les captures d'origine, 1320 × 2868 (et `brut/duo/` pour l'iPhone Duo), au cas où l'on voudrait refaire une maquette.

## Tailles exigées par Apple (vérifiées le 19.11.2026)

| Appareil | Captures | Aperçu vidéo |
|---|---|---|
| iPhone 6,9" (obligatoire) | 1320 × 2868 portrait | 886 × 1920 portrait |
| iPhone Duo, écran extérieur | 1398 × 2034 portrait | 886 × 1920 portrait |
| iPhone Duo, écran intérieur | 2007 × 2853 portrait | |

Jusqu'à 10 captures et 3 aperçus par taille ; images sans canal alpha (« Images can't include alpha channels or
transparencies ») ; aperçus de 15 à 30 secondes.

Relu sur le site d'Apple le 28.11.2026 (page « Screenshot specifications ») : 1320 × 2868 figure dans « iPhone with Dynamic
Island (large display) » ; la page dit que la taille exigée pour envoyer l'app est « iPhone with Dynamic Island (medium
display) » (1179 × 2556 ou 1206 × 2622), et qu'App Store Connect réduit lui-même les captures de la plus grande taille
(« Display scaling »). À contrôler dans App Store Connect au moment de l'envoi : si la case 6,3" reste exigée, y glisser les
mêmes captures réduites. App Review Guidelines (« Last Updated: October 16, 2026 ») : 2.3.3 (l'app en marche), 2.3.7
(aucun prix), 2.3.8 (4+ même pour une app 18+), 2.3.10 (aucune autre plateforme), 5.2.1 / 5.2.5 (marques de tiers et d'Apple).

## Les refaire

Tout est dans `tools/appstore_visuels/` :

| Fichier | Rôle |
|---|---|
| `demo_assets.py` | Dessine les images de démonstration (photo de profil de Léa, couvertures d'événements, photo de groupe) : emoji sur dégradés, aucune photo de banque d'images. |
| `demo_data.py` | Crée (`create`) puis efface (`clean`) les données de démonstration sur la base de **TEST** (jamais la prod) : 12 personnes inventées, 5 événements, 4 groupes (Léa n'est que dans Les Lucioles, qu'elle a créé, avec sa photo), 2 messages privés, groupe Vendredi Party archivé par Léa, discussions de 2 événements, billet, pot commun (3 dépenses), une semaine de Méninges de Léa (21 parties envoyées par le serveur local `/api/brain/result`, puis redatées du 21 au 27.11 pour la série), calendrier « Vendredi Party » de Léa déjà lu une fois (la fiche ne propose donc pas « Autre agenda : Google, Outlook… »). `quiet` (aussi lancé par `create`, à relancer avant chaque passe : la base est partagée) rend les pastilles justes par les données : Léa répond « Pas présent » aux événements à venir des autres recettes (sondages : « Non » à chaque date ; jamais un événement public « à boisson » que l'app App Store cache, sa réponse le ferait apparaître), ses notifications hors démo sont marquées lues ; « ne vient pas » ne prévient jamais l'organisateur (`flush_rsvp_digests` ne garde que oui / peut-être ; par l'API SQL, `auth.uid()` est nul et `notify_rsvp` n'écrit rien) ; il vérifie que seuls la soirée jeux et le sondage du chalet attendent Léa (pastille 2). `clean` vérifie qu'il ne reste rien (comptes, événements, groupes, pots, fichiers, réponses, votes et notifications de Léa). Une seule transaction qui efface les notifications qu'elle crée : aucun vrai membre de la base de test n'est prévenu. |
| `demo_only.js` | Injecté par `PARTY_DEBUG_JS` (build de recette `E2E_HOOKS` seulement, jamais l'App Store) : sur la liste des événements, cache les cartes qui ne sont pas de la démonstration. Seul masquage restant, indispensable : la base de TEST est partagée et une sortie où Léa a répondu « Pas présent » reste dans « À venir » ; aucune donnée de Léa ne la retire sans toucher aux événements des autres. Pastilles (onglet Événements, « Sondages »), bandeau des sondages, bulles, fiche, salle de jeux : jamais touchés. 05 dépend aussi des hooks (fiche « Créer avec l'IA » figée par `ia_draft.json`). |
| `ia_draft.json` | Fiche figée de « Créer avec l'IA » (`PARTY_DEBUG_AI_EVENT`) : la vraie fenêtre de l'app, sans appel à l'IA. |
| `captures.sh` | Lance `ios/PartyUITests/VisuelsAppStoreUITests.swift` (Release) sur un simulateur, app réinstallée à neuf : captures brutes, chacune avec son arbre d'accessibilité (`.txt`) ; le test échoue si un onglet Musique est à l’écran, si la pastille de l’onglet Événements n’est pas `EVENTS_BADGE` (2 par défaut), si une marque de tiers (Google, Outlook) est sur la fiche ou si une conversation hors démo est dans la liste des Discussions. |
| `apercu.sh` | Filme le simulateur pendant `testApercu` et produit l'aperçu 886 × 1920 (ffmpeg). |
| `maquettes.py` | Pose chaque capture dans sa maquette (titre, fond, téléphone) et dessine les bannières (Playwright / Chromium, police Bricolage Grotesque de Party). |

Étapes (depuis la racine du dépôt, avec `.venv`) :

```sh
# 1. Module Événements construit contre la base de TEST, puis serveur local avec les drapeaux de la prod
cd web/events && EXPO_PUBLIC_SUPABASE_URL=https://ewromqfsmcqsthftyhzm.supabase.co \
  EXPO_PUBLIC_SUPABASE_ANON_KEY="$(cat ~/.config/supabase-claude/test-publishable-key)" \
  npx expo export -p web --clear --output-dir /tmp/visuels-dist && cd ../..
# (post-traitement de web/events/scripts/postbuild.mjs sur /tmp/visuels-dist/index.html)
SUPABASE_URL=https://ewromqfsmcqsthftyhzm.supabase.co SUPABASE_ANON_KEY="$(cat ~/.config/supabase-claude/test-publishable-key)" \
  DATA_DIR=/tmp/visuels-data EVENTS_WEB_DIR=/tmp/visuels-dist PARTY_PUBLIC_URL=http://127.0.0.1:8851 \
  COMPAGNON_ENABLED=0 DISCUSSIONS_ENABLED=1 BAR_ENABLED=1 INVITES_V2_ENABLED=1 AGENDA_ENABLED=0 PRONOS_ENABLED=0 PATATES_ENABLED=0 \
  SOUVENIRS_ENABLED=0 COVERS_ENABLED=0 \
  .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8851 --lifespan off &
# 2. Images et données de démonstration (base de TEST)
.venv/bin/python tools/appstore_visuels/demo_assets.py /tmp/visuels-assets
.venv/bin/python tools/appstore_visuels/demo_data.py create /tmp/visuels-assets
# 3. Simulateurs dédiés (jamais ceux des autres sessions ; le 28.11 : 237DCBCD « iPhone 18 Pro Max » et 95B164DA « iPhone Duo »)
xcrun simctl create "Party Visuels 6.9" "iPhone 17 Pro Max"      # → UDID 6,9"
xcrun simctl create "Party Visuels Duo" com.apple.CoreSimulator.SimDeviceType.iPhone-Duo \
  com.apple.CoreSimulator.SimRuntime.iOS-27-2-iPhone19-4         # → UDID Duo
tools/appstore_visuels/captures.sh <UDID 6,9"> 8851 docs/app-store/visuels/brut
tools/appstore_visuels/captures.sh <UDID Duo> 8851 docs/app-store/visuels/brut/duo
# 4. Maquettes, bannières, copie dans ios/appstore/screenshots(-duo)/
.venv/bin/python tools/appstore_visuels/maquettes.py docs/app-store/visuels/brut docs/app-store/visuels/brut/duo
# 5. (Plus d'aperçu vidéo pour l'instant ; apercu.sh <UDID 6,9"> 8851 <dossier> le referait.)
# 6. Toujours effacer les données de démonstration
.venv/bin/python tools/appstore_visuels/demo_data.py clean
```

La spectatrice « Léa » se connecte avec le numéro de test 079 000 02 10 (code fixe de la base de TEST). Changer un titre :
`SHOTS` dans `maquettes.py`. Changer un écran : `VisuelsAppStoreUITests.swift`.
