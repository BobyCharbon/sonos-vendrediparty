# Visuels App Store de Vendredi Party

Tout ce qu'il faut pour la page produit de l'App Store et le partage, au même endroit. Les captures sont de vraies
captures de l'app App Store (la BETA en est la copie exacte ; simulateur, configuration Release, mêmes réglages que la
production : `/api/features` de la prod lu le 28.11.2026, `bar: false` pour l'app App Store), posées dans un fond aux
couleurs de Party avec un titre. Données de démonstration inventées (aucune vraie personne, aucun visage), base de TEST
seulement. Refaites dans la nuit du 28 au 29.11.2026 (passes le 29.11 entre 0 h et 1 h) sur develop 90725201, après la relecture indépendante du 28.11 (11 captures à refaire sur 20) : quatre onglets (Jeux, Événements,
Discussions, Réglages), jamais l'onglet Musique (il n'existe qu'après un code de soirée à 6 chiffres).

Jamais à l'écran : onglet Musique, bar, boisson, emoji 🍻🍺🥃🍸🍹🍷, jeu caché de l'app (`HIDDEN_GAMES` d'app/store_app.py :
Casino, Blackjack, Beer pong, Biskit, Purify, Pyramide, Je n'ai jamais, Qui de nous ?, Roulette, Tu me connais ?, Le Masque),
Zicou, Agenda, Pronos, confettis, Souvenirs, couverture IA, « ✨ IA » de la fiche, prénom tapé librement dans un jeu
(captures du 28.11 : prénoms de la liste `PLAYER_NAMES`, abandonnée le 30.11 : les invités tapent leur prénom ;
 captures des jeux 03 et 09 À REFAIRE sur le nouveau build), prix de l'app, logo Apple. Icône de l'app reprise telle quelle (`ios/Party/Assets.xcassets/AppIcon.appiconset/icon-1024.png`).

Repris le 29.11 (relecture du 28.11) :
- données : karaoké de « Créer avec l'IA » le samedi 9 janvier (plus le 12.12 de la soirée de Zoé), sans « 20 places »
  inventé, « 20 h » insécable ; sondage aux 5 mêmes votants par date, le 23 janv. nettement en tête (4 oui · 1 si besoin ·
  0 non) ; pot commun « Week-end à Zinal » (21.11, passé), plus « Week-end au chalet » ; 2 messages de plus dans la soirée
  disco pour le 6,9" seulement (`chat-plus`, après la passe du Duo, dont le fil était déjà plein) ;
- défilements (VisuelsAppStoreUITests, glissés tenus jusqu'à 2 pt près) : Duo 01 (« Avec l'IA » sorti par le haut, 2e carte
  entière, « À venir » caché), Duo 02 (date, lieu, adresse, « Itinéraire » entiers, bas avant « À propos »), Duo 09
  (L'Échauffement entier en haut, 5 jeux et « Commencer »), 6,9" 09 (remonté jusqu'aux tuiles « Vitesse » entières, « Tous
  les jeux » au-dessus de l'indicateur ; la jauge passe sous la barre d'état, entre l'heure et les icônes) ;
- titre de 09 sur 2 lignes (`<br>` dans `SHOTS`) : même mise en page que les 9 autres ;
- QR : la passe sert l'adresse publique de la prod (`PARTY_PUBLIC_URL` pour la salle de jeux, `EXPO_PUBLIC_QR_ORIGIN` du module
  pour le billet). Décodés (CoreImage, brut ET maquettes) : 03 `https://party.bobycharbon.ch/?game=4398` (Duo : 2235),
  07 `https://party.bobycharbon.ch/?tab=events&event=…&ticket=…` (jeton d'un billet de démonstration, effacé avec les données).
Contrôle du 29.11 : les 20 écrans bruts relus (moitié de la taille, puis bords haut et bas recadrés à 100 %) ; tailles, RVB
sans alpha (`sips`) et copies identiques à l'octet vérifiées par script ; arbres d'accessibilité (`.txt`) fouillés (Musique,
boissons, jeux cachés, Zicou, Agenda, Pronos, Souvenirs, autres plateformes, 127.0.0.1) : seuls des faux positifs connus
(« scroll bar », « Tab Bar », « Ajouter à mon agenda », libellé « … Google Maps » de l'icône de carte de 05, et, sous
l'écran natif du Pot commun, la page Réglages cachée avec son lien d'invitation en 127.0.0.1, jamais à l'écran).
Pastilles : celles des DONNÉES (`demo_data.py quiet`, qui rejoue aussi l'état « lu » de Léa), « 2 » et « 2 » sur chaque
capture. Une passe la nuit date les messages d'« aujourd'hui » après l'heure réelle : ouvrir la discussion de la soirée la
marquait lue à 0 h et ses 4 messages de 8 h redevenaient non lus (pastille 6) ; la discussion de l'événement est donc la
DERNIÈRE étape de la passe, et `quiet` remet l'état « lu » avant chaque passe. Billet : même code (BGH ZHH) sur les
deux appareils (une seule base de données pour les deux passes). Passes d'un seul tenant, sauf 10 du Duo (refaite seule
après la remise des 3 dépenses sur un même jour : sur deux jours, « Courses » passait sous « Ajouter une dépense »).
Référence sans `E2E_HOOKS` : PAS refaite le 29.11. L'app elle-même n'a pas changé depuis la référence du 28.11 (même code
iOS ; seuls le test, les données, le module construit pour la passe et les maquettes ont changé), et cette référence avait
montré des écrans identiques au pixel, sauf le code et le QR de la salle de jeux (03) et le bas de la liste 6,9" 01 (carte
« Absent » d'une autre recette, que `demo_only.js` cache) ; 05 n'en a pas (fiche figée par les hooks). Méthode, pour la
refaire : `xcodebuild build … PARTY_SWIFT_CONDITIONS=` dans un autre dossier de build, `build-for-testing` avec `E2E_HOOKS`,
dans le `.xctestrun` produit `UITargetAppPath` remplacé par l'app sans hooks, puis `xcodebuild test-without-building
-xctestrun … -only-testing:PartyUITests/VisuelsAppStoreUITests/testCaptures` (sans `ia`, `TEST_RUNNER_VISUELS_JS` vide).
Restent : bas d'écran où le contenu continue sous la barre ou l'indicateur sans trancher de texte (6,9" 01 « On attend ta
réponse », 03 tuiles « Nouveau », 06 champ « Proposer une date » sous la barre d'onglets, 09 bas des tuiles « Vitesse » ;
Duo 03 tuiles « Jeux 3D », 09 haut d'une 3e rangée de tuiles), « Ajouter à mon agenda » au-dessus du sondage sur le Duo
(calendrier abonné, pas l'app Agenda), dates relatives (« Dans 5 jours ») qui vieilliront.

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
| `04-discussion-evenement.png` | Discute avec ceux qui viennent | La discussion de la soirée, entre invités | Discussion native de l'événement (annonce épinglée) : fil plein sous le bandeau, aucune bulle coupée (6,9" : 2 messages de plus, `chat-plus`) |
| `05-ia.png` | Décris ta soirée, l’IA prépare tout | Tu vérifies, tu invites et tu publies | « Créer avec l'IA », étape 1 « La soirée » : karaoké chez Léa le samedi 9 janvier à 20 h, places illimitées |
| `06-sondage.png` | Fixe la date avec ta bande | Chacun vote : oui, si besoin ou non | Sondage de dates d'un week-end (carte « Quelle date ? » posée sous la barre du haut) : 5 votants par date, le 23 janv. en tête |
| `07-billet.png` | Ton billet dans ta poche | Ton code, scanné à l’entrée par l’organisateur | Billet QR d'un événement à billets |
| `08-discussions.png` | Groupes, messages et soirées | Toutes tes conversations au même endroit | Discussions (Néon) : « Archivées 1 » (Vendredi Party, archivée par Léa), Les Lucioles (photo), 2 messages privés, 2 événements ; aucune ligne sous « Nouveau message » (Duo : liste remontée juste assez, bouton rond) ; uniquement des conversations de démonstration (le test échoue sinon) |
| `09-meninges.png` | Méninges, ton jeu solo | Vitesse, mémoire, logique : 5 mini-jeux par jour | Méninges (Jeux › Jeux solo) après une semaine de jeu de Léa : 860 °M, 7 jours d'affilée, six domaines, conseil (Vitesse / Flexibilité), L'Échauffement du jour, premières tuiles (Duo : L'Échauffement et les tuiles) |
| `10-pot-commun.png` | Les comptes sans prise de tête | Pot commun : qui a payé quoi, qui doit combien | Pot commun « Week-end à Zinal » (passé : 3 dépenses du 21.11) |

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
| `demo_data.py` | Crée (`create`) puis efface (`clean`) les données de démonstration sur la base de **TEST** (jamais la prod) : 12 personnes inventées, 5 événements, 4 groupes (Léa n'est que dans Les Lucioles, qu'elle a créé, avec sa photo), 2 messages privés, groupe Vendredi Party archivé par Léa, discussions de 2 événements, billet, pot commun « Week-end à Zinal » (3 dépenses des 21-22.11 : un week-end passé, jamais le week-end au chalet dont la date se vote), sondage du chalet (les 5 mêmes votants à chaque date, le 23 janv. nettement en tête), une semaine de Méninges de Léa (21 parties envoyées par le serveur local `/api/brain/result`, puis redatées aux 7 jours avant la passe pour la série ; Vitesse en force, Flexibilité à travailler), messages d'« aujourd'hui » datés du jour de la passe (`VISUELS_DAY=AAAA-MM-JJ` pour le fixer : `create` et les captures le même jour), `chat-plus` / `chat-moins` (2 messages de plus dans la soirée disco, pour le 6,9"), calendrier « Vendredi Party » de Léa déjà lu une fois (la fiche ne propose donc pas « Autre agenda : Google, Outlook… »). `quiet` (aussi lancé par `create`, à relancer avant chaque passe : la base est partagée) rend les pastilles justes par les données : Léa répond « Pas présent » aux événements à venir des autres recettes (sondages : « Non » à chaque date ; jamais un événement public « à boisson » que l'app App Store cache, sa réponse le ferait apparaître), ses notifications hors démo sont marquées lues ; « ne vient pas » ne prévient jamais l'organisateur (`flush_rsvp_digests` ne garde que oui / peut-être ; par l'API SQL, `auth.uid()` est nul et `notify_rsvp` n'écrit rien) ; il vérifie que seuls la soirée jeux et le sondage du chalet attendent Léa (pastille 2). `clean` vérifie qu'il ne reste rien (comptes, événements, groupes, pots, fichiers, réponses, votes et notifications de Léa). Une seule transaction qui efface les notifications qu'elle crée : aucun vrai membre de la base de test n'est prévenu. |
| `demo_only.js` | Injecté par `PARTY_DEBUG_JS` (build de recette `E2E_HOOKS` seulement, jamais l'App Store) : sur la liste des événements, cache les cartes qui ne sont pas de la démonstration. Seul masquage restant, indispensable : la base de TEST est partagée et une sortie où Léa a répondu « Pas présent » reste dans « À venir » ; aucune donnée de Léa ne la retire sans toucher aux événements des autres. Pastilles (onglet Événements, « Sondages »), bandeau des sondages, bulles, fiche, salle de jeux : jamais touchés. 05 dépend aussi des hooks (fiche « Créer avec l'IA » figée par `ia_draft.json`). |
| `ia_draft.json` | Fiche figée de « Créer avec l'IA » (`PARTY_DEBUG_AI_EVENT`) : la vraie fenêtre de l'app, sans appel à l'IA. Karaoké chez Léa le samedi 9 janvier à 20 h (jamais le 12.12, soirée de Zoé où elle est Présente, ni le 19.12, lendemain du « Karaoké de décembre ») ; aucune limite de places (« Places illimitées »), « 20 h » avec une espace insécable ; même phrase dans `TEST_RUNNER_VISUELS_AI_SAID` (captures.sh). |
| `captures.sh` | Lance `ios/PartyUITests/VisuelsAppStoreUITests.swift` (Release) sur un simulateur, app réinstallée à neuf : captures brutes, chacune avec son arbre d'accessibilité (`.txt`) ; le test échoue si un onglet Musique est à l’écran, si la pastille de l’onglet Événements n’est pas `EVENTS_BADGE` (2 par défaut), si une marque de tiers (Google, Outlook) est sur la fiche ou si une conversation hors démo est dans la liste des Discussions. |
| `apercu.sh` | Filme le simulateur pendant `testApercu` et produit l'aperçu 886 × 1920 (ffmpeg). |
| `maquettes.py` | Pose chaque capture dans sa maquette (titre, fond, téléphone) et dessine les bannières (Playwright / Chromium, police Bricolage Grotesque de Party). |

Étapes (depuis la racine du dépôt, avec `.venv`) :

```sh
# 1. Module Événements construit contre la base de TEST, puis serveur local avec les drapeaux de la prod
cd web/events && EXPO_PUBLIC_SUPABASE_URL=https://ewromqfsmcqsthftyhzm.supabase.co \
  EXPO_PUBLIC_SUPABASE_ANON_KEY="$(cat ~/.config/supabase-claude/test-publishable-key)" \
  EXPO_PUBLIC_QR_ORIGIN=https://party.bobycharbon.ch \
  npx expo export -p web --clear --output-dir /tmp/visuels-dist && cd ../..
# (post-traitement de web/events/scripts/postbuild.mjs sur /tmp/visuels-dist/index.html)
SUPABASE_URL=https://ewromqfsmcqsthftyhzm.supabase.co SUPABASE_ANON_KEY="$(cat ~/.config/supabase-claude/test-publishable-key)" \
  DATA_DIR=/tmp/visuels-data EVENTS_WEB_DIR=/tmp/visuels-dist PARTY_PUBLIC_URL=https://party.bobycharbon.ch \
  COMPAGNON_ENABLED=0 DISCUSSIONS_ENABLED=1 BAR_ENABLED=1 INVITES_V2_ENABLED=1 AGENDA_ENABLED=0 PRONOS_ENABLED=0 PATATES_ENABLED=0 \
  SOUVENIRS_ENABLED=0 COVERS_ENABLED=0 \
  .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8851 --lifespan off &
# 2. Images et données de démonstration (base de TEST)
.venv/bin/python tools/appstore_visuels/demo_assets.py /tmp/visuels-assets
.venv/bin/python tools/appstore_visuels/demo_data.py create /tmp/visuels-assets
# QR des captures : celui de la salle de jeux suit PARTY_PUBLIC_URL (serveur), celui du billet EXPO_PUBLIC_QR_ORIGIN (module,
# sinon l'adresse de la page, 127.0.0.1) : tous deux l'adresse publique de la prod, jamais 127.0.0.1 ni un jeton lisible ailleurs.
# 3. Simulateurs dédiés (jamais ceux des autres sessions ; le 28.11 : 237DCBCD « iPhone 18 Pro Max » et 95B164DA « iPhone Duo »)
xcrun simctl create "Party Visuels 6.9" "iPhone 17 Pro Max"      # → UDID 6,9"
xcrun simctl create "Party Visuels Duo" com.apple.CoreSimulator.SimDeviceType.iPhone-Duo \
  com.apple.CoreSimulator.SimRuntime.iOS-27-2-iPhone19-4         # → UDID Duo
# Duo d'abord, fil de la soirée disco de base ; puis 2 messages de plus pour le 6,9" seulement (écran plus haut).
.venv/bin/python tools/appstore_visuels/demo_data.py chat-moins && .venv/bin/python tools/appstore_visuels/demo_data.py quiet
tools/appstore_visuels/captures.sh <UDID Duo> 8851 docs/app-store/visuels/brut/duo
.venv/bin/python tools/appstore_visuels/demo_data.py chat-plus && .venv/bin/python tools/appstore_visuels/demo_data.py quiet
tools/appstore_visuels/captures.sh <UDID 6,9"> 8851 docs/app-store/visuels/brut
# 4. Maquettes, bannières, copie dans ios/appstore/screenshots(-duo)/
.venv/bin/python tools/appstore_visuels/maquettes.py docs/app-store/visuels/brut docs/app-store/visuels/brut/duo
# 5. (Plus d'aperçu vidéo pour l'instant ; apercu.sh <UDID 6,9"> 8851 <dossier> le referait.)
# 6. Toujours effacer les données de démonstration
.venv/bin/python tools/appstore_visuels/demo_data.py clean
```

La spectatrice « Léa » se connecte avec le numéro de test 079 000 02 10 (code fixe de la base de TEST). Changer un titre :
`SHOTS` dans `maquettes.py`. Changer un écran : `VisuelsAppStoreUITests.swift`.
