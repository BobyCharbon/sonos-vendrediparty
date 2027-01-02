# Fiche App Store — Vendredi Party (iOS 1.0.0, français)

Textes à saisir dans App Store Connect › l'app › version 1.0.0 › Localisation **Français**, envoyés par
`tools/appstore_submit.py` depuis `ios/appstore/metadata-fr.json` (même texte). Réécrite le 23.12.2026 (lot E) pour la
**version 1.0** (manifeste `docs/app-store/manifeste-v1.md`) : l'app ne garde que les événements et ce qui sert à y
aller. La fiche ne cite **aucun** jeu, aucune musique, ni l'extension Partager, ni les contacts du téléphone, ni « Ton
avis », ni Zicou, l'Agenda, les Pronos, Souvenirs, l'éditeur de couverture ou le bar ; aucun mot d'alcool, aucune autre
plateforme mobile (`tests/test_dossier_apple_v1.py`). Longueurs recomptées par script le 23.12.

## Identité

| Champ | Valeur | Source / remarque |
|---|---|---|
| Nom (30 car.) | **Vendredi Party** (14) | Choix de l'admin du 16.11. Sous l'icône : « Party ! » (`PARTY_DISPLAY_NAME`, project.yml). |
| Sous-titre (30 car.) | **Événements, groupes et billets** (30) | 23.12 : plus « jeux » (aucun jeu dans la 1.0). App pour tous ceux qui organisent des événements (jamais « pour une bande d'amis » ni « association »). |
| Identifiant de lot | `ch.bobycharbon.party` | project.yml (Release) |
| SKU | `party-ios` | ios/README.md |
| Version | 1.0.0 | `MARKETING_VERSION` |
| Langue principale | Français | |
| Catégorie principale | **Style de vie** (Lifestyle) | Organiser ses événements, ses groupes et ses soirées. |
| Catégorie secondaire | **Réseaux sociaux** (Social Networking) | 23.12 : « Divertissement » venait des jeux de soirée, absents de la 1.0 ; la 1.0 a des profils, des groupes et des discussions (`socialMedia: true`). Jamais « Jeux ». |
| Prix | Gratuit | Aucun achat intégré |
| Disponibilité | Les 26 pays francophones de l'App Store (décision du 09.11.2026) | Liste exacte : dans Prix et disponibilité |
| Droits d'auteur | **© 2026 Ludovic Trombert** | Éditeur : Ludovic Trombert, développeur indépendant établi en France ; nommé dans la politique de confidentialité (PrivacyView, privacy.tsx) |

## URL

| Champ | Valeur | État |
|---|---|---|
| URL de confidentialité (obligatoire) | `https://party.bobycharbon.ch/events/privacy?app=ios` | « ?app=ios » : la politique de l'app (variante `storeApp` de privacy.tsx, la même que dans l'app : ni jeux, musique, contacts, « Ton avis », Pronos ni bar ; 23.12). Même valeur dans `metadata-fr.json`. |
| URL d'assistance (obligatoire) | `https://party.bobycharbon.ch/support` | Page d'assistance servie par le serveur (`app/main.py`, sans ressource externe) : contact `support@vendrediparty.ch`, éditeur établi en France, questions fréquentes, liens vers les CGU et la politique en version app (`?app=ios`). |
| URL marketing (facultative) | **Vide** | Jamais vers le site (il garde ses jeux) ; jamais `vendrediparty.ch` (aucun site, seulement la messagerie). |

## Texte promotionnel (170 car.)

> Organise tes événements en un geste : invitations par lien, sondage de dates, billets dans Cartes, covoiturage, discussions et pot commun.

(138 caractères ; modifiable à tout moment sans nouvelle version.)

## Description (4 000 car.)

```text
Vendredi Party réunit tes soirées et tes événements dans une seule app, pour toutes tes soirées entre amis : on s'organise, on s'invite et on se retrouve.

ÉVÉNEMENTS
• Crée un événement avec le formulaire, ou décris-le simplement à l'assistant IA (texte, voix ou photo d'une affiche) : il prépare la fiche, tu vérifies et tu publies.
• Choisis qui le voit : public, sur invitation ou réservé à tes groupes.
• Invite avec un lien, pour une personne ou pour plusieurs. Chacun répond Présent, Peut-être ou Absent, en un geste.
• Pas encore de date ? Lance un sondage : chacun vote Oui, Si besoin ou Non, puis tu fixes la date.
• Ajoute l'événement à ton agenda : il se met à jour tout seul si l'organisateur change quelque chose.
• Covoiturage entre participants, liste « qui amène quoi » et discussion de l'événement.
• Billets QR dans l'app Cartes d'Apple, scannés à l'entrée par l'organisateur.
• Événement payant ? Chacun paie l'organisateur directement, en dehors de l'app (lien de paiement, virement ou sur place), puis le note dans Party.

DISCUSSIONS
Discute avec tes groupes et en message privé : texte, photos, messages vocaux. Chaque événement a sa discussion, réservée à ceux qui viennent. Quelqu'un avec qui tu n'as aucun lien ne peut t'envoyer qu'une demande, que tu acceptes ou non. Signaler et bloquer en un geste, conditions d'utilisation claires, signalements lus et traités par l'éditeur sous 24 heures.

ET AUSSI
• Groupes avec photo, couleur et lien d'invitation réutilisable.
• Pot commun : qui a payé quoi, qui doit combien ; les remboursements se font en dehors de l'app. Si l'organisateur d'un événement en a choisi un, répondre Présent (ou y être noté Présent par l'organisateur) t'y ajoute ; tu le quittes quand tu veux.
• Notifications réglables une à une, pause en un geste.

Connexion simple par numéro de téléphone et code SMS, sans mot de passe. Suppression du compte directement dans l'app.

Sans publicité, sans suivi publicitaire, sans achat intégré. Réservé aux personnes de 18 ans et plus.
```

Longueur : 2 024 caractères (limite 4 000). 23.12 : plus de partie JEUX, plus de « Ton avis » ni de « Partager › Party » ;
modération = « signalements lus et traités par l'éditeur sous 24 heures ». Ni « mini-sondages » (les comptes de démo ne
peuvent pas en créer) ni soirée Musique. Les billets n'existent que si l'organisateur les allume ; « Sur place » est décrit
sans promesse. Aucun nom de marque tierce dans les mots-clés.

## Mots-clés (100 OCTETS : un « é » ou un « ê » en compte 2)

```text
fête,soirée,événement,invitation,sondage,anniversaire,covoiturage,billet,discussion,dépenses
```

(97 octets, 92 caractères ; 23.12 : « quiz » retiré, « discussion » et « dépenses » ajoutés, puis « groupe » retiré au
contrôle du tour 1 : 104 octets pour 100 au plus, et « groupes » est déjà dans le sous-titre ; sans espaces ; ni « party »
ni « vendredi », déjà dans le nom ; aucune marque : ni Spotify, Sonos, YouTube, Twint, Revolut, Claude, Apple — règle
2.3.7 ; aucun mot d'alcool. Test : `tests/test_dossier_apple_v1.py`, en octets.)

## Nouveautés de cette version

Version 1.0.0 = **première version** : Apple n'affiche pas ce champ (et `tools/appstore_submit.py` ne l'envoie pas).

## Captures d'écran (version 1.0, refaites le 23.12.2026, lot F)

Faites avec le code de la 1.0 (develop `ce8e1582`) dans le simulateur, configuration Release, serveur local aux drapeaux de
la prod, sur des **données fictives** (aucun vrai nom, numéro ou visage ; base de TEST, effacées après la passe). iPhone
seulement (`TARGETED_DEVICE_FAMILY: 1`) : **6,9 pouces (1320 × 2868)**, `ios/appstore/screenshots/`, et **iPhone Duo**,
écran extérieur (1398 × 2034), `ios/appstore/screenshots-duo/` : 10 + 10, dans cet ordre, PNG sans transparence.
Seulement des écrans DEDANS : barre à **3 onglets** (Événements, Discussions, Réglages), **aucun onglet Jeux ni Musique**,
aucun Zicou, aucune boisson ni bar (règle 2.3.8 : captures pour tous les publics même pour une app 18+), aucune marque
d'un tiers, aucune autre plateforme. Méthode et contrôles : `docs/app-store/visuels/README.md`. Envoi :
`tools/appstore_submit.py screens` (anciennes captures retirées d'abord).

| # | Fichier | Écran | Légende (sur la capture) |
|---|---|---|---|
| 1 | `01-evenements.png` | Événements : bulles des groupes, bandeau « Nouveau sondage », « Tu y vas » | Toutes tes soirées au même endroit |
| 2 | `02-fiche.png` | Fiche d'un événement : date, lieu, « À propos », « Dans ton agenda », « Ta réponse » (Présent / Peut-être / Absent) | Réponds en un geste |
| 3 | `03-ia.png` | « Créer avec l'IA », étape 1 « La soirée » (description tapée, fiche préparée) | Décris ta soirée, l'IA prépare tout |
| 4 | `04-inviter.png` | Feuille « Inviter », QR code du lien « Plusieurs » (« Montre ce code ») | Invite avec un simple lien |
| 5 | `05-sondage.png` | Sondage de dates (Oui / Si besoin / Non, « En tête ») | Trouvez la date ensemble |
| 6 | `06-billet.png` | Ton billet (QR et code à donner sans scanner) | Ton billet dans ta poche |
| 7 | `07-discussion-evenement.png` | Discussion de l'événement (annonce épinglée) | Toute la soirée se prépare ici |
| 8 | `08-discussion-groupe.png` | Conversation du groupe « Les Lucioles » | Discute avec tes groupes |
| 9 | `09-groupe.png` | Page d'un groupe (couverture, « Inviter », prochains événements, membres) | Tes groupes, leurs événements |
| 10 | `10-pot-commun.png` | Pot commun, onglet Soldes : « Pour tout régler », « Rembourser » | Qui a payé quoi, sans calcul |

Écarts avec la liste du lot E : 06 n'a pas le badge « Ajouter à l'app Cartes Apple » (il n'apparaît qu'avec les
certificats Wallet du serveur de prod, absents du serveur local) : légende « Ton billet dans ta poche », jamais « dans
Cartes » ; 04 montre le QR code du lien (la feuille elle-même affiche « WhatsApp », marque d'un tiers, et l'adresse
complète du lien). Remplacées : `03-jeux.png` et `09-meninges.png` (écrans de jeux), retirées du dépôt.
**Aperçu vidéo : aucun** ; l'ancien (onglet Musique) est à **supprimer** dans App Store Connect (6,9 pouces et Duo ;
`tools/appstore_submit.py screens` retire aussi tous les aperçus). Icône 1024 × 1024 sans transparence : en place
(`ios/Party/Assets.xcassets/AppIcon.appiconset/icon-1024.png`) ; ne jamais la changer.
