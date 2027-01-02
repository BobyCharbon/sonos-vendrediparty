# Visuels App Store de Vendredi Party

Tout ce qu'il faut pour la page produit de l'App Store et le partage, au même endroit. Les captures sont de vraies
captures de l'app App Store de la **version 1.0** (manifeste `docs/app-store/manifeste-v1.md` ; la BETA en est la copie
exacte), posées dans un fond aux couleurs de Party avec un titre. **Refaites le 23.12.2026 (lot F)** sur develop
`ce8e1582` (code de la 1.0 du lot G) : simulateur, configuration Release, serveur local branché sur la base de TEST avec
les drapeaux de la prod (`/api/features` de la prod lu le 23.12 : `compagnon`, `patates`, `agenda`, `pronos` éteints,
`discussions` et `invites_v2` allumés, `bar: false` pour l'app App Store ; plus `SOUVENIRS_ENABLED=0`, `COVERS_ENABLED=0`
et les portes de la 1.0 : `games` / `music` false pour l'app). Simulateurs « iPhone 18 Pro Max » (6,9") et « iPhone Duo »
(écran extérieur), iOS 27.2, en français, barre d'état 9:41. Données de démonstration inventées (aucune vraie personne,
aucun visage), base de TEST seulement, effacées après la passe (`demo_data.py clean` : zéro partout).

Barre d'onglets à **3 onglets** (Événements, Discussions, Réglages) sur chaque capture où elle est à l'écran : le test
(`VisuelsAppStoreUITests`) échoue sinon, et sur tout onglet Jeux ou Musique. Jamais à l'écran : jeu, salle de jeux,
Méninges, Musique, extension Partager, « Mes amis », « Ton avis », Zicou, Agenda, Pronos, confettis, Souvenirs, éditeur de
couverture, « Modifier avec l'IA », bar, boisson, emoji 🍻🍺🥃🍸🍹🍷, autre plateforme mobile, marque d'un tiers (le test
échoue sur Google / Outlook sur la fiche), adresse technique (127.0.0.1), prix de l'app, logo Apple. Icône de l'app
reprise telle quelle (`ios/Party/Assets.xcassets/AppIcon.appiconset/icon-1024.png`).

Contrôle du 23.12 : les 20 captures brutes relues une à une (pleine taille, bords haut et bas recadrés quand il le
fallait), puis les 20 maquettes ; tailles et RVB sans alpha (`sips`, `tests/test_appstore_submit.py`) ; arbres
d'accessibilité (`.txt`) passés au filtre de boisson de l'app App Store (`DRINK_RE`) et à une liste de mots (jeux,
Musique, Zicou, Agenda, Pronos, Souvenirs, Android, 127.0.0.1…) : aucun mot de boisson ni de jeu ; seuls restent « Ajouter
à mon agenda » / « Dans ton agenda » (calendrier abonné, dans l'app) et, sous les écrans natifs du Pot commun et du groupe,
la page Réglages cachée avec son lien d'invitation en 127.0.0.1, jamais à l'écran ; QR décodés (CoreImage) : 04
`https://party.bobycharbon.ch/events/invite/…` et 06 `https://party.bobycharbon.ch/?tab=events&event=…&ticket=…` (jetons de
démonstration, effacés avec les données). La passe sert l'adresse publique de la prod dans les liens et les QR
(`EXPO_PUBLIC_QR_ORIGIN` du module construit pour la passe : billet ET lien d'invitation), jamais 127.0.0.1.
Restent, assumés : bas d'écran où le contenu continue sous la barre d'onglets (01 « On attend ta réponse », 05 haut du
bouton sous « Proposer une date », 10 la 3e ligne « Pour tout régler » sous le bouton flottant « Ajouter une dépense ») ;
04 : la feuille « Inviter » reste visible, assombrie, derrière le QR (ses boutons de partage, « WhatsApp » compris, à peine
lisibles) ; dates relatives (« Dans 3 semaines ») qui vieilliront. Duo (écran court) : 01 la 2e carte continue sous le bas
de l'écran (titre entier), 02 commence au lieu (la date est au-dessus), 03 l'adresse trouvée passe sous le champ « Une
correction ? », 05 la 3e date finit au bas de l'écran, 10 commence à « Dépenses | Soldes » (le total est au-dessus) ;
08 a un dernier message de plus (`demo_data.py duo-plus`, seulement pendant l'étape `chat` du Duo) : sans lui, la bulle du
haut était coupée par la barre de la conversation.

Le build de la passe est un build de recette `E2E_HOOKS` (Release) : seuls `demo_only.js` (liste des événements) et la
fiche figée de « Créer avec l'IA » passent par les hooks ; `AppConfig.storeLocked` y est faux, mais le serveur aux drapeaux
de la prod ferme les mêmes portes, et le test compte les onglets. Passe de référence avec le binaire de l'App Store (sans
hooks) : voir plus bas.

Piège : le module Événements construit contre la base de TEST se fait dans `web/events/dist` (le post-traitement
`scripts/postbuild.mjs` y lit son `index.html`) avec `--clear` ET `TMPDIR` à soi : le cache de Metro est partagé
(`os.tmpdir()`), un `npm run build` d'une autre session sans `--clear` reprendrait le module branché sur la base de TEST.
Après la passe : refaire `npx expo export --platform web --output-dir dist --clear` puis `node scripts/postbuild.mjs`
avant tout test navigateur (ils simulent la base de production).

## Où les mettre dans App Store Connect

App Store Connect › Vendredi Party › version iOS › **Français** › *Aperçus et captures d'écran*.

### `captures-6.9/` : iPhone 6,9 pouces (obligatoire), 1320 × 2868, PNG sans transparence

Envoyés par `tools/appstore_submit.py screens` (ou glissés à la main) dans cet ordre (le maximum d'Apple ; les 3 premières
s'affichent dans les résultats de recherche). Copie identique dans `ios/appstore/screenshots/`, que
`tools/appstore_submit.py screens <clé> <version>` envoie dans l'ordre des noms (anciennes captures retirées d'abord).

| Fichier | Titre | Sous-titre | Écran montré |
|---|---|---|---|
| `01-evenements.png` | Toutes tes soirées au même endroit | Tes événements, tes groupes et tes invitations | Événements : bulles (Crée ton groupe, Membres Vendredi Party, Les Lucioles, Tout voir), bandeau « Nouveau sondage : Week-end au chalet », « Tu y vas » (Raclette chez Inès, Anniversaire de Zoé), « À venir » ; pastilles 2 et 2 venues des données |
| `02-fiche.png` | Réponds en un geste | La date, le lieu, ton agenda et ta réponse | Fiche de l'anniversaire de Zoé : date, lieu et « Itinéraire », « À propos », « ✓ Dans ton agenda », « Ta réponse » (Présent / Peut-être / Absent) |
| `03-ia.png` | Décris ta soirée, l’IA prépare tout | Tu vérifies, tu invites et tu publies | « Créer avec l'IA », étape 1 « La soirée » : karaoké chez Léa le samedi 9 janvier à 20 h, adresse trouvée dans Plans à confirmer, places illimitées |
| `04-inviter.png` | Invite avec un simple lien | Un lien ou un code à scanner : on répond sans l’app | Feuille « Inviter » du karaoké (Léa co-organise), « Montre ce code » : QR du lien « Pour plusieurs · sans limite » |
| `05-sondage.png` | Trouvez la date ensemble | Chacun vote : oui, si besoin ou non | Sondage du week-end au chalet (carte « Quelle date ? » sous la barre du haut) : 5 votants par date, le 13 févr. « En tête » |
| `06-billet.png` | Ton billet dans ta poche | Ton code, scanné à l’entrée par l’organisateur | Billet QR de la raclette (code à donner sans scanner) ; pas de badge Cartes : il n'apparaît qu'avec les certificats Wallet du serveur de prod |
| `07-discussion-evenement.png` | Toute la soirée se prépare ici | La discussion de l’événement, entre ceux qui viennent | Discussion native de l'anniversaire (annonce épinglée, « Hier ») ; 6,9" : 2 messages de plus (`chat-plus`) |
| `08-discussion-groupe.png` | Discute avec tes groupes | Tes groupes et tes messages privés au même endroit | Conversation du groupe « Les Lucioles » |
| `09-groupe.png` | Tes groupes, leurs événements | Une page par groupe, ses prochains événements | Page des Lucioles : couverture, « Créer un événement pour le groupe », « Inviter », « Discussion », prochains événements, membres |
| `10-pot-commun.png` | Qui a payé quoi, sans calcul | Pot commun : les soldes et qui rembourse qui | Pot commun « Week-end à Zinal » (passé), onglet Soldes : « Tu dois CHF 180.00 », « Pour tout régler », « Rembourser » |

### `captures-duo/` : iPhone Duo, écran extérieur, 1398 × 2034, PNG sans transparence

Facultatif aujourd'hui (Apple : « Starting in April 2027, screenshots will be required for any app using the iOS 27.1 SDK
or later »). Mêmes 10 visuels, mêmes titres, dans le même ordre, faits sur le simulateur « iPhone Duo » (écran extérieur :
la barre d'onglets du système y est verticale, à droite). Copie dans `ios/appstore/screenshots-duo/`, que
`tools/appstore_submit.py screens` envoie aussi (jeu `APP_IPHONE_DUO`, anciennes captures retirées d'abord).

### Aperçu vidéo : aucun

L'ancien tour de l'app (25.11) montrait l'onglet Musique : il est retiré du dépôt et **à supprimer dans App Store Connect**
(6,9" et Duo) ; `tools/appstore_submit.py screens` retire aussi tous les aperçus vidéo de la fiche fr-FR (`appPreviews`,
chaque `previewType`). `apercu.sh` reste pour en refaire un plus tard (886 × 1920, 15 à 30 s, 3 onglets).

### `bannieres/` : hors captures ; plus de visuels créatifs

`bannieres/` (en-tête 1920 × 1080, partage Open Graph 1200 × 630, carré 1080 × 1080) sert au site, qui garde tout : nom
« Vendredi Party », sous-titre « Musique, jeux et soirées », pastilles Soirées / Jeux / Musique (`maquettes.py` les
redessine à l'identique à chaque lancement ; jamais envoyées à Apple). L'ancien dossier `app-store-connect/` (visuels
créatifs du 20.11 : en-tête 3840 × 1646, résultats de recherche 3840 × 2560 et leurs sources) montrait « Événements, jeux,
musique » et un écran de jeux : **retiré du dépôt le 23.12** (aucun test ni outil n'en dépendait ; 2.3.14) ; ces visuels
sont aussi à retirer d'App Store Connect, version 1.0.0 et Asset Library (`checklist-envoi.md` § 0, point 11). À refaire
avec des écrans de la 1.0 seulement si l'App Store les demande.

### `brut/` : captures brutes du simulateur (sans titre ni fond)

Les 10 captures d'origine de chaque jeu, 1320 × 2868 (et `brut/duo/` pour l'iPhone Duo), au cas où l'on voudrait refaire
une maquette.

## Passe de référence avec le binaire de l'App Store (23.12)

Faite en 6,9" avec l'app compilée SANS `E2E_HOOKS` (`PARTY_SWIFT_CONDITIONS=` : `AppConfig.storeLocked` vrai, comme le
binaire envoyé à Apple ; seul écart, `PARTY_BASE_URL` local), pilotée par le même test : copie du `.xctestrun` dont
`UITargetAppPath` vise cette app, `TEST_RUNNER_VISUELS_JS` vide, sans l'étape `ia` (fiche figée par les hooks), puis
`xcodebuild test-without-building -xctestrun <copie> -only-testing:PartyUITests/VisuelsAppStoreUITests/testCaptures`.
Résultat : barre à 3 onglets vérifiée par le test sur chaque capture, aucun onglet Jeux ni Musique ; liste (01), fiche
(02), QR de l'invitation (04), page du groupe (09) et Soldes (10) identiques à la passe, aux pastilles près (la conversation
des Lucioles venait d'être ouverte par la passe du Duo) ; sans `demo_only.js`, le haut de la liste est le même (les sorties
des autres recettes sont plus bas). Seul écart à l'œil : le binaire de l'App Store montre l'indicateur d'accueil (trait du
bas), absent des captures de la passe.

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
| `demo_data.py` | Crée (`create`) puis efface (`clean`) les données de démonstration sur la base de **TEST** (jamais la prod) : 12 personnes inventées, 5 événements à venir (raclette chez Inès le 8 janvier avec billet, anniversaire de Zoé le 16, karaoké de janvier que Léa co-organise sans y avoir encore répondu, soirée crêpes de la Chandeleur où elle a dit « Peut-être », week-end au chalet en sondage), 4 groupes (Léa n'est que dans Les Lucioles, qu'elle a créé, avec sa photo), 2 messages privés, groupe Vendredi Party archivé par Léa, discussions de 2 événements, pot commun « Week-end à Zinal » (3 dépenses du 21.11, un week-end passé ; Léa n'a rien payé : elle doit sa part, « Rembourser »), sondage du chalet (les 5 mêmes votants à chaque date, le 13 févr. nettement en tête). Messages datés d'hier soir et d'avant-hier (jamais après l'heure de la passe : ouvrir une conversation la marque lue à l'heure réelle) ; `VISUELS_DAY=AAAA-MM-JJ` fixe le jour de la passe. `chat-plus` / `chat-moins` : 2 messages de plus dans la soirée disco, pour le 6,9". Calendrier « Vendredi Party » de Léa déjà lu une fois (la fiche dit « ✓ Dans ton agenda », jamais « Autre agenda : Google, Outlook… »). `quiet` (aussi lancé par `create`, à relancer avant chaque passe : la base est partagée) rend les pastilles justes par les données : Léa répond « Pas présent » aux événements à venir des autres recettes (sondages : « Non » à chaque date ; jamais un événement public « à boisson » que l'app App Store cache, sa réponse le ferait apparaître), ses notifications hors démo sont marquées lues, l'état « lu » des conversations est rejoué ; il vérifie que seuls le karaoké et le sondage du chalet attendent Léa (pastille 2). `clean` vérifie qu'il ne reste rien (comptes, événements, groupes, pots, fichiers, réponses, votes et notifications de Léa). Une seule transaction qui efface les notifications qu'elle crée : aucun vrai membre de la base de test n'est prévenu. Aucun jeu (plus de Méninges ni de salle de jeux depuis la 1.0). |
| `demo_only.js` | Injecté par `PARTY_DEBUG_JS` (build de recette `E2E_HOOKS` seulement, jamais l'App Store) : sur la liste des événements, cache les cartes qui ne sont pas de la démonstration. Seul masquage, indispensable : la base de TEST est partagée et une sortie où Léa a répondu « Pas présent » reste dans « À venir ». Pastilles, bandeau des sondages, bulles, fiche : jamais touchés. 03 dépend aussi des hooks (fiche « Créer avec l'IA » figée par `ia_draft.json`). |
| `ia_draft.json` | Fiche figée de « Créer avec l'IA » (`PARTY_DEBUG_AI_EVENT`) : la vraie fenêtre de l'app, sans appel à l'IA. Karaoké chez Léa le samedi 9 janvier à 20 h (aucune autre soirée de démonstration ce jour-là) ; « Places illimitées », « 20 h » avec une espace insécable ; même phrase dans `TEST_RUNNER_VISUELS_AI_SAID` (captures.sh). |
| `captures.sh` | Lance `ios/PartyUITests/VisuelsAppStoreUITests.swift` (Release, `E2E_HOOKS`) sur un simulateur, app réinstallée à neuf, barre d'état 9:41 : captures brutes, chacune avec son arbre d'accessibilité (`.txt`). Étapes par défaut : `events,event,invite,poll,ticket,chats,groups,pot,ia,chat,eventchat`. Le test échoue si la barre d'onglets n'est pas Événements / Discussions / Réglages (ou montre Jeux ou Musique), si la pastille de l’onglet Événements n’est pas `EVENTS_BADGE` (2 par défaut), si une marque de tiers (Google, Outlook) est sur la fiche ou si une conversation hors démo est dans la liste des Discussions ; une demande d'iOS (notifications) est acceptée avant chaque capture. |
| `apercu.sh` | Filme le simulateur pendant `testApercu` et produit l'aperçu 886 × 1920 (ffmpeg). |
| `maquettes.py` | Pose chaque capture brute de `SHOTS` dans sa maquette (titre, fond, téléphone) et dessine les bannières (Playwright / Chromium, police Bricolage Grotesque de Party). |

Étapes (depuis la racine du dépôt ; `.venv` du dépôt) :

```sh
# 1. Module Événements construit contre la base de TEST (TMPDIR à soi : cache de Metro isolé), puis serveur local
#    avec les drapeaux de la prod
cd web/events && TMPDIR=<dossier à soi> EXPO_PUBLIC_SUPABASE_URL=https://ewromqfsmcqsthftyhzm.supabase.co \
  EXPO_PUBLIC_SUPABASE_ANON_KEY="$(cat ~/.config/supabase-claude/test-publishable-key)" \
  EXPO_PUBLIC_QR_ORIGIN=https://party.bobycharbon.ch \
  npx expo export -p web --clear --output-dir dist && node scripts/postbuild.mjs && cd ../..
SUPABASE_URL=https://ewromqfsmcqsthftyhzm.supabase.co SUPABASE_ANON_KEY="$(cat ~/.config/supabase-claude/test-publishable-key)" \
  DATA_DIR=/tmp/visuels-data EVENTS_WEB_DIR="$PWD/web/events/dist" PARTY_PUBLIC_URL=https://party.bobycharbon.ch \
  COMPAGNON_ENABLED=0 DISCUSSIONS_ENABLED=1 BAR_ENABLED=1 INVITES_V2_ENABLED=1 AGENDA_ENABLED=0 PRONOS_ENABLED=0 PATATES_ENABLED=0 \
  SOUVENIRS_ENABLED=0 COVERS_ENABLED=0 \
  .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8851 --lifespan off &
# 2. Images et données de démonstration (base de TEST ; clean avant et après)
.venv/bin/python tools/appstore_visuels/demo_data.py clean
.venv/bin/python tools/appstore_visuels/demo_assets.py /tmp/visuels-assets
.venv/bin/python tools/appstore_visuels/demo_data.py create /tmp/visuels-assets
# 3. Simulateurs à soi (jamais ceux des autres sessions ; le 23.12 : « iPhone 18 Pro Max » et « iPhone Duo », iOS 27.2)
xcrun simctl create "Party Visuels 6.9" com.apple.CoreSimulator.SimDeviceType.iPhone-18-Pro-Max \
  com.apple.CoreSimulator.SimRuntime.iOS-27-2                    # → UDID 6,9"
xcrun simctl create "Party Visuels Duo" com.apple.CoreSimulator.SimDeviceType.iPhone-Duo \
  com.apple.CoreSimulator.SimRuntime.iOS-27-2-iPhone19-4         # → UDID Duo
# 6,9" avec 2 messages de plus dans la soirée disco, puis le Duo sans eux ; DERIVED_DATA à soi.
.venv/bin/python tools/appstore_visuels/demo_data.py chat-plus && .venv/bin/python tools/appstore_visuels/demo_data.py quiet
DERIVED_DATA=<dossier à soi> tools/appstore_visuels/captures.sh <UDID 6,9"> 8851 docs/app-store/visuels/brut
.venv/bin/python tools/appstore_visuels/demo_data.py chat-moins && .venv/bin/python tools/appstore_visuels/demo_data.py quiet
DERIVED_DATA=<dossier à soi> tools/appstore_visuels/captures.sh <UDID Duo> 8851 docs/app-store/visuels/brut/duo
# (garder dans brut/ les 10 captures de SHOTS, retirer les autres)
# 4. Maquettes, copie dans ios/appstore/screenshots(-duo)/ (les bannières, redessinées à l'identique, restent au site)
.venv/bin/python tools/appstore_visuels/maquettes.py docs/app-store/visuels/brut docs/app-store/visuels/brut/duo
# 5. Toujours effacer les données de démonstration, puis les simulateurs
.venv/bin/python tools/appstore_visuels/demo_data.py clean
```

La spectatrice « Léa » se connecte avec le numéro de test 079 000 02 10 (code fixe de la base de TEST). Changer un titre :
`SHOTS` dans `maquettes.py` (et `V1_SCREENSHOTS` de `tests/test_appstore_submit.py` pour un nom de fichier). Changer un
écran : `VisuelsAppStoreUITests.swift`.
