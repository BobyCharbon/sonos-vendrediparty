# App Store Connect : VendrediParty 1.0.0 (ch.bobycharbon.party)

À saisir ou à vérifier avant « Ajouter pour vérification ». Contrôlé dans le code le 09.11.2026 (develop, 99e16c1),
drapeaux de prod lus sur https://party.bobycharbon.ch/api/features : `compagnon: false`, `discussions: true`,
`invites_v2: true`. **Mis à jour le 16.11.2026** : `discussions: true` en production ; `bar: false` pour l'app App Store
(« PartyStore », refus 1.4.3, 25.11 ; le web garde le bar) ; dossier complet et
à jour dans `docs/app-store/` (checklist-envoi.md fait foi pour App Privacy et le questionnaire d'âge).
**Version 1.0 (lot E, 23.12.2026)** : l'app ne garde que les événements (manifeste `docs/app-store/manifeste-v1.md`) ; les sections 1, 3 à 7 ci-dessous sont réécrites pour elle.

## 1. Fiche de la version

| Champ | Valeur |
|---|---|
| Nouveautés (What's New) | **Rien** : 1.0.0 est la première version, Apple n'affiche pas ce champ. |
| Notes pour la revue (App Review Information › Notes) | Copier `ios/appstore/review-notes.txt` (3915 octets UTF-8 + 23 retours à la ligne = 3938, au plus 3 950 : App Store Connect compte 4 000 OCTETS ; version 1.0 du 23.12.2026 : ni jeux ni musique, TRY IT sur la Soirée démo, la publication dans « Démo Apple » et la demande d'Apple-test 2 ; plus aucune phrase sur un code compilé jamais ouvert). |
| URL d'assistance (Support URL) | `https://party.bobycharbon.ch/support` (page d'assistance : contact support@vendrediparty.ch, éditeur, questions fréquentes ; 25.11) |
| URL de confidentialité (Privacy Policy URL) | `https://party.bobycharbon.ch/events/privacy?app=ios` (texte de l'app App Store, sans bar ni Pronos ; 25.11) |
| URL marketing | Vide. **Jamais** `vendrediparty.ch` : ce domaine n'a pas de site (aucun enregistrement A), seulement la messagerie. |
| Prix / disponibilité | Gratuit, les 26 pays francophones de l’App Store (décision du 09.11.2026) |
| Chiffrement | Aucun chiffrement propre (`ITSAppUsesNonExemptEncryption = false` dans Info.plist) |
| Contenu de tiers | Oui, avec les droits : lieux par Google (recherche d'un lieu) ; image de la page d'un lien donné à « Créer avec l'IA » (couverture de l'événement, gardée sur notre serveur). Plus de titres de musique (Spotify, Deezer, YouTube, Apple Music) : la musique n'est pas dans la 1.0. |

Les deux pages sont dessinées en JavaScript : `curl` reçoit une page sans texte, un navigateur affiche bien tout.
À ouvrir une fois dans Safari pour vérifier.

**Script d'envoi** : `tools/appstore_submit.py submit` (workflow « App Store », mode submit) n'envoie pas de « Nouveautés » pour une première version. Il exige que le compte de démo soit déjà saisi dans App Store Connect (section 3).

## 2. Contact pour la revue (App Review Information › Contact)

À vérifier dans App Store Connect (le script le reprend de la revue précédente, rien n'est dans le dépôt) :
- Prénom, nom : la personne joignable pendant la revue.
- Téléphone : un numéro qui répond vraiment (format +41…).
- E-mail : support@vendrediparty.ch. Le domaine a bien un serveur de messagerie (MX `mta-gw.infomaniak.ch`) :
  s'envoyer un mail de test et vérifier qu'il arrive.

## 3. Sign-in information (compte de démo)

| Champ | Valeur |
|---|---|
| Sign-in required | Oui |
| User name | `+41 79 000 09 99` (compte « Apple-test ») |
| Password | Le code fixe à 6 chiffres : Supabase prod › Authentication › Providers › Phone › Test OTP. Jamais dans le dépôt. |

À faire avant l'envoi :
- Fait le 09.11 (prod) : « Apple-test » est **Guest+**, profil complet (prénom Apple, nom Review, photo neutre « AR »). La photo de profil est facultative depuis le 09.11.
- Guest+ n'a pas `events.publish_direct`, mais depuis les groupes libres (22.11) un événement réservé à un de ses
  groupes (« Démo Apple ») est publié aussitôt, sans validation du site. Seuls un événement public, Membres Vendredi
  Party ou « Sur invitation » sans groupe partent « pour validation » : prévoir de valider (ou refuser) rapidement ces
  propositions d'« Apple-test » pendant la revue.
- Vérifier que le code fixe marche encore en production (connexion sur un iPhone avec l'app App Store/TestFlight) et
  que le plafond mensuel de l'IA n'est pas atteint.

## 4. Classification par âge (questionnaire d'Apple, version 2025 et questions du 16.11.2026) — recalculée pour la 1.0 (23.12)

Résultat attendu : **18+** (cocher « Override to Higher Age Rating : 18+ », `metadata-fr.json` › `ageRatingOverrideV2`) :
Party est réservée aux 18 ans et plus (CGU). Version 1.0 : plus aucun jeu (Quiz, jeux 3D, dilemmes), donc plus de
concours, de violence de dessin animé ni de thèmes adultes de l'éditeur ; restent les contenus des membres (événements,
photos, messages) et les discussions. Clés de `metadata-fr.json` › `ageRating` entre parenthèses : `tools/appstore_submit.py
fill` envoie la déclaration ENTIÈRE (26 réponses + `ageRatingOverrideV2`, attributs de l'API App Store Connect 4.6.1),
`check` relit tous ses attributs. Fréquences : `NONE`, `INFREQUENT`, `FREQUENT` (`INFREQUENT_OR_MILD` et
`FREQUENT_OR_INTENSE` sont dépréciées depuis l'API 4.1). Non envoyés : `kidsAgeBand` (pas dans la catégorie Enfants),
`koreaAgeRatingOverride` et `gracRatingClassificationNumber` (Corée hors distribution), `developerAgeRatingInfoUrl`
(facultative), `ageRatingOverride` (dépréciée). Shared Location et Dating and Relationships : questions annoncées le
02.11.2026, exigées pour tout envoi depuis le 16.11.2026 et pour toutes les apps au 12.01.2027.

| Question | Réponse | Pourquoi |
|---|---|---|
| Parental Controls (`parentalControls`) | Non | Aucun contrôle parental dans l'app |
| Age Assurance (`ageAssurance`) | Non | Pas de vérification d'âge (ni API Declared Age Range, ni estimation, ni pièce d'identité) : CGU « 18 ans et plus » acceptées avant le premier contenu, note 18+ |
| Unrestricted Web Access (`unrestrictedWebAccess`) | Non | La vue web ne charge que party.bobycharbon.ch et la base Supabase ; tout autre lien part dans Safari (`AppConfig.isInternal`, Spotify n'y est plus depuis le 16.12) |
| User-Generated Content (`userGeneratedContent`) | Oui | Événements, sondages, photos, profils, groupes, dépenses du Pot commun, messages ; filtre de mots, « Signaler », « Bloquer » |
| Messaging and Chat (`messagingAndChat`) | Oui | Messages directs, demandes de message, discussions de groupe et d'événement |
| Social Media (`socialMedia`) | Oui | Profils, groupes, messages privés et discussions entre membres |
| Social Media Disabled for Users Under 13 (`socialMediaAgeRestricted`) | Non | Apple exige au moins l'API Declared Age Range avant d'ouvrir les fonctions sociales : l'app ne l'appelle pas (réservée aux 18 ans et plus par les CGU, note 18+). Clé déduite : la doc de l'API dit seulement « fonctions sociales limitées par l'âge » |
| Shared Location (`sharedLocation`) | Non | Aucune position partagée : ni CoreLocation dans l'app, ni géolocalisation dans la page ; l'adresse d'un événement et la ville du covoiturage (option d'un événement) sont du texte |
| Advertising (`advertising`) | Non | Aucune publicité |
| Profanity or Crude Humor (`profanityOrCrudeHumor`) | Peu fréquent (`INFREQUENT`) | Rien de l'éditeur ; textes écrits par les membres (filtrés, signalables) |
| Horror/Fear Themes (`horrorOrFearThemes`) | Aucun | |
| Alcohol, Tobacco, or Drug Use or References (`alcoholTobaccoOrDrugUseOrReferences`) | Peu fréquent (`INFREQUENT`) | Rien de l'éditeur (ni jeu, ni bar) ; un événement privé ou un message de membre peut citer une boisson ; les événements publics qui en parlent ne sont pas listés dans l'app (`storeEvents.ts`) |
| Dating and Relationships (`datingAndRelationships`) | Non | Ni profils de rencontre, ni mise en relation amoureuse, ni compagnon virtuel : on se retrouve à des événements |
| Medical or Treatment Information (`medicalOrTreatmentInformation`) | Aucun | |
| Health or Wellness Topics (`healthOrWellnessTopics`) | Non | |
| Mature or Suggestive Themes (`matureOrSuggestiveThemes`) | **Peu fréquent** (`INFREQUENT` ; était Fréquent avec les jeux) | Plus de jeux ni de dilemmes ; restent les contenus des membres, tous adultes |
| Sexual Content or Nudity (`sexualContentOrNudity`) | Peu fréquent (`INFREQUENT`) | Rien de l'éditeur ; photos et textes des membres, filtrés et signalables (gardé par prudence) |
| Graphic Sexual Content and Nudity (`sexualContentGraphicAndNudity`) | Aucun | |
| Cartoon or Fantasy Violence (`violenceCartoonOrFantasy`) | **Aucun** (était Peu fréquent : jeux 3D) | Plus aucun jeu dans l'app |
| Realistic Violence (`violenceRealistic`) | Aucun | |
| Prolonged Graphic or Sadistic Realistic Violence (`violenceRealisticProlongedGraphicOrSadistic`) | Aucun | |
| Guns or Other Weapons (`gunsOrOtherWeapons`) | Aucun | |
| Simulated Gambling (`gamblingSimulated`) | **Aucun** (19.11) | Ni jeux, ni Casino, ni Pronos dans cette version |
| Contests (`contests`) | **Aucun** (était Fréquent : Quiz) | Plus de jeux ni de classements |
| Gambling (argent réel) (`gambling`) | Non | Aucun argent réel dans l'app (paiements entre personnes, hors de l'app) |
| Loot Boxes (`lootBox`) | Non | Aucun tirage |

Si Apple calcule moins que 18+, choisir 18+ (la description et les notes disent 18+). **À refaire** pour toute version qui
rouvrira des jeux (Contests, Cartoon Violence, Mature Themes), Zicou (Loot Boxes), le bar, une publicité, un accès web
libre, une vérification d'âge, un partage de position ou une fonction de rencontre.

**Pronos et confettis : PAS dans cette version (décision de l'admin du 19.11 : gardés en test).** Le jour où ils
ouvriront, dans une version revue et dans cet ordre : questionnaire Simulated Gambling **Fréquent** ; section PRONOS dans
les notes (confettis sans valeur, partage de la piste, plafonds) ; App Privacy (Gameplay Content avec les Pronos) ; CGU
2026-11-18 en prod ; version **acceptée** ; seulement ensuite PRONOS_ENABLED / PATATES_ENABLED en production.

## 5. Confidentialité de l'app (App Privacy) — version 1.0 (23.12)

Réponse générale : **des données sont collectées** ; **aucune n'est utilisée pour le suivi (tracking)** ; aucune
publicité, aucun SDK d'analyse. Le manifeste `ios/Party/PrivacyInfo.xcprivacy` du build déclare exactement **14 types** :
cocher exactement ces 14 dans App Store Connect, chacun **lié à l'identité : oui**, **suivi : non**, **finalité : App
Functionality**, et pour **Product Interaction seulement, la finalité Analytics EN PLUS** (`tests/test_dossier_apple_v1.py`
compare ce tableau au manifeste).

**Analytics pour Product Interaction** (contrôle du tour 1, 23.12) : depuis l'app, le serveur n'enregistre plus l'origine
d'une inscription à la connexion (« Partager », directe, plateforme : correctif serveur du 23.12), mais la base note encore
l'arrivée par un lien d'invitation (lien d'événement, de groupe ou personnel) d'un compte de moins de 24 h, lue par les
statistiques de l'admin (`private.signup_sources`). Déclarer donc, par prudence, Analytics en plus d'App Functionality pour
Product Interaction (lié à l'identité : oui, suivi : non) ; la politique le dit déjà (« Origine de ton inscription »).
Le manifeste la porte depuis le contrôle du tour 2 (`NSPrivacyCollectedDataTypePurposeAnalytics` : BETA 240 et le build
App Store fait au même commit) ; le build 239 ne l'avait pas.

**Contacts** (contrôle du tour 2, 23.12) : les numéros tapés pour inviter une personne qui n'a pas de compte (groupe ou
événement, gardés jusqu'à son inscription, 90 jours au plus) et le graphe social (groupes, blocages, personnes croisées).
L'app ne lit jamais le carnet d'adresses (aucune phrase Contacts dans le build). Lié à l'identité : oui, suivi : non,
finalité : App Functionality seulement. Déjà coché pour l'ancienne app (« Mes amis dans Party », sorti de l'app) : le
garder coché, avec cette seule finalité.

| Catégorie App Store Connect | Type | Ce que c'est dans la 1.0 | Manifeste |
|---|---|---|---|
| Contact Info | Phone Number | Connexion par code SMS (numéro du compte) | `NSPrivacyCollectedDataTypePhoneNumber` |
| Contact Info | Name | Prénom, nom, surnom du compte ; nom noté à la main dans les présences d'un événement | `NSPrivacyCollectedDataTypeName` |
| Contacts | Contacts | Numéros tapés pour inviter une personne sans compte (groupe ou événement), gardés jusqu'à son inscription, 90 jours au plus ; graphe social : groupes, blocages, personnes croisées. Jamais le carnet d'adresses | `NSPrivacyCollectedDataTypeContacts` |
| Financial Info | Payment Info | IBAN et titulaire : organisateur « On me paie », profil de paiement du Pot commun | `NSPrivacyCollectedDataTypePaymentInfo` |
| Financial Info | Other Financial Info | Liens de paiement (Twint, Revolut, PayPal…) de l'organisateur et du Pot commun | `NSPrivacyCollectedDataTypeOtherFinancialInfo` |
| User Content | Photos or Videos | Photo de profil, de groupe, de discussion, ticket du Pot commun, photo ou capture donnée à « Créer avec l'IA » | `NSPrivacyCollectedDataTypePhotosorVideos` |
| User Content | Audio Data | Messages vocaux des Discussions | `NSPrivacyCollectedDataTypeAudioData` |
| User Content | Emails or Text Messages | Messages des Discussions : directs, demandes, groupes, événements | `NSPrivacyCollectedDataTypeEmailsOrTextMessages` |
| User Content | Other User Content | Événements, réponses, votes, sondages, « qui amène quoi », covoiturage, groupes, dépenses du Pot commun, note privée, signalements | `NSPrivacyCollectedDataTypeOtherUserContent` |
| Purchases | Purchase History | « J'ai payé » et place payée d'un événement (le paiement se fait hors de l'app) | `NSPrivacyCollectedDataTypePurchaseHistory` |
| Search History | Search History | Recherches de personnes (« Ajouter quelqu'un », « Nouveau message »), gardées 1 h ; texte d'une recherche de lieu, envoyé à Google | `NSPrivacyCollectedDataTypeSearchHistory` |
| Identifiers | User ID | Identifiant du compte | `NSPrivacyCollectedDataTypeUserID` |
| Identifiers | Device ID | Identifiant d'appareil tiré au hasard, jeton de notifications APNs, inscription Wallet | `NSPrivacyCollectedDataTypeDeviceID` |
| Usage Data | Product Interaction | Journal des appels à l'IA (plafonds mensuels), journal des connexions et des actions d'administration ; origine d'une inscription par un lien d'invitation (statistiques de l'admin : finalité Analytics en plus) | `NSPrivacyCollectedDataTypeProductInteraction` |

**À DÉCOCHER dans App Store Connect** (cochés pour l'ancienne app, plus dans le manifeste de la 1.0) :
**Other Diagnostic Data** (n'était joint qu'aux avis), **Customer Support** (« Ton avis » sorti), **Gameplay Content**
(plus aucun jeu ni stats de jeu). Jamais cochés : e-mail, adresse postale, autres coordonnées, santé, forme,
localisation (aucun CoreLocation : les adresses d'événement et la ville du covoiturage sont du contenu), données
sensibles, historique de navigation, Crash Data, Performance Data, publicité, autres données.

Historique (avant la 1.0) : 12 types le 14.11, 15 le 16.11, 16 le 26.11, 17 le 27.11 (avec Contacts, Gameplay Content,
Other Diagnostic Data et Customer Support), 13 le 16.12, 14 depuis le 23.12 (Contacts revient, pour les numéros invités et
le graphe social ; Analytics en plus pour Product Interaction). L'écran natif Réglages › Confidentialité est daté du
23 décembre 2026 comme la politique web (numéros invités ajoutés), et l'accord IA s'y retire (« IA de Party »).

## 6. Description, sous-titre, mots-clés

Textes envoyés : `metadata-fr.json` (recopiés dans `docs/app-store/fiche-app-store.md`). Version 1.0 : ils ne parlent que
de ce qui est dans l'app (événements, invitations, billets, discussions, groupes, Pot commun). Ne **jamais** y mettre :
- jeux, quiz, Méninges, salle de jeux, musique, soirée Musique, Partager › Party, contacts, « Mes amis », « Ton avis »,
  Apple TV (absents de la 1.0) ;
- Zicou, Compagnon, mascotte, collection, coffre ; Casino, Blackjack, roulette, mise, jetons, pari, jackpot ;
- gorgées, shot, boire, alcool, bar ; billets payants, « paiement dans l'app », « achète » ;
- noms de marques dans les mots-clés (Spotify, Sonos, YouTube, Twint, Apple Music, Claude : 2.3.7), une autre
  plateforme mobile ; « gratuit », prix, classement des stores, mots-clés de concurrents ;
- plus de **100 octets** de mots-clés : App Store Connect compte en OCTETS (« é » = 2 ; `tests/test_dossier_apple_v1.py`).

## 7. Captures

**Refaites le 23.12.2026 (lot F)** avec le code de la 1.0 : `ios/appstore/screenshots/` (6,9", 1320 × 2868) et
`ios/appstore/screenshots-duo/` (iPhone Duo, écran extérieur, 1398 × 2034), 10 + 10, `01-evenements` à `10-pot-commun`
(liste et légendes : `docs/app-store/fiche-app-store.md` ; méthode : `docs/app-store/visuels/README.md`). Seulement des
écrans DEDANS, barre à 3 onglets (**Événements, Discussions, Réglages**), aucun onglet Jeux ni Musique, aucun Zicou,
aucune boisson. `tools/appstore_submit.py screens` les envoie (anciennes captures retirées d'abord, `03-jeux` et
`09-meninges` comprises). **Vidéo d'aperçu** (6,9" et iPhone Duo) : à **supprimer** dans App Store Connect (elle montre
l'onglet Musique ; `screens` retire aussi tous les aperçus). Le workflow `ios-screenshots.yml` compile en Debug AVEC la
condition BETA : ne pas utiliser son artefact.

## 8. Apple TV

L'app Apple TV (`ios/PartyTV`) a le même identifiant `ch.bobycharbon.party` : elle appartient au même
enregistrement App Store (achat universel). `appstore_submit.py` n'envoie que la plateforme iOS : pas de version
tvOS dans cette soumission. Le guide PDF le dit (B7, B9) ; la partie A ne cite pas tvOS. Ne pas créer de version tvOS sans ses propres notes.
