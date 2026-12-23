# À vérifier : ce que develop a de plus que main (30.11.2026)

develop compte 177 commits de plus que main (depuis le 23.11). Ci-dessous, seulement ce qui se VOIT, rangé par endroit
où tu le vérifies. Coche ce qui te convient ; dis-moi le numéro de ce qui ne va pas.

- **BETA iPhone** = l'app App Store à l'identique, branchée sur le site et la base de TEST : tout ce qui suit s'y essaie.
  Le build 235 date du 28.11 13 h 48 ; les écrans web (Jeux, Événements, Groupes web…) suivent develop sans nouveau build.
  Les points marqués **(build)** ne seront dans la BETA qu'au prochain envoi TestFlight.
- **Navigateur** = partytest.bobycharbon.ch (le site web garde tout : jeux à boire, bar, Zicou, Agenda…).

## 1. Jeux (BETA)

- [ ] 1.1 **Prénom** (corrigé le 30.11) : connecté, le jeu prend ton surnom, sans question ; sans compte, on te demande ton
      prénom dans un champ. Plus aucune liste de prénoms. **(build)** pour l'écran Musique natif.
- [ ] 1.2 Case « J'ai 18 ans ou plus et j'accepte les conditions » avant de jouer sans compte (une fois par appareil) ;
      « Plus tard » ramène à l'accueil des jeux (Méninges seul).
- [ ] 1.3 ☰ › Participants : « 🚩 Signaler ce prénom » à côté des autres joueurs → le prénom devient « Joueur N » pour toute la table.
- [ ] 1.4 Jeux absents dans l'app : en plus des jeux à boire (déjà en prod), **Tu me connais ?** et **Le Masque** (réponses
      écrites). → à toi de dire si on les rend (voir § 9).
- [ ] 1.5 L'Intrus : le Fantôme choisit son mot parmi 6 propositions (plus de champ texte). → § 9.
- [ ] 1.6 Pour ou contre : seulement les dilemmes de Party (« Plus de 400 dilemmes »), plus de dilemme proposé par un joueur.
- [ ] 1.7 Méninges : dans le classement, les autres membres s'appellent « Joueur N » (toi : ton nom). → § 9.
- [ ] 1.8 Quiz « Paliers » en points ; un mot trop long d'une réponse est coupé avec un tiret.
- [ ] 1.9 Fin de partie : « Partie terminée » sans le prénom de l'hôte.
- [ ] 1.10 « Exclure » un joueur sans téléphone et « Retirer de la roue » demandent confirmation.
- [ ] 1.11 Méninges : « kro » et quelques débuts de mots ne sont plus proposés (26 débuts retirés).

## 2. Musique (BETA)

- [ ] 2.1 Pas d'onglet Musique au départ. Jeux › Code : 6 chiffres = la soirée Musique (4 chiffres = un jeu), ou le QR de
      l'hôte → l'onglet apparaît et s'ouvre.
- [ ] 2.2 L'onglet repart (retour sur Jeux) : « Quitter la soirée », soirée arrêtée, code changé, retiré par l'hôte.
      La soirée suivante redemande le code.
- [ ] 2.3 Les prénoms des autres invités ne s'affichent plus (« par … », « demandé par … »), seulement les tiens.
- [ ] 2.4 « Un mot à l'hôte » filtré (insulte refusée) ; le clavier se ferme après l'envoi.
- [ ] 2.5 Supprimer ton compte efface aussi ta soirée Musique ; une soirée est effacée au plus tard 3 jours après.

## 3. Événements (BETA et navigateur)

- [ ] 3.1 L'onglet Événements ne reste jamais bloqué sur la page Réglages (compte pas encore complet, iPhone Duo).
- [ ] 3.2 Les événements d'une personne bloquée (dans les deux sens) disparaissent de la liste et de la recherche.
- [ ] 3.3 Co-organisateurs : seules des personnes que tu connais (événement, groupe, discussion) sont proposées.
- [ ] 3.4 « Publier » rend la main après 20 s avec un message clair, jamais de double publication.
- [ ] 3.5 Sondage de dates : « Retirer (et ses votes) ? » s'affiche sous le créneau ; ✕ d'un créneau enregistré confirmé.
- [ ] 3.6 Covoiturage : toucher un nom ouvre son mini-profil ; retraits confirmés (billets, liens, covoiturage…).
- [ ] 3.7 Pages d'invitation : « Signaler cette invitation · Traité sous 24 h ».
- [ ] 3.8 Invitation (« Je viens ! ») et après « Pas présent » : le Pot commun de l'événement est mentionné.
- [ ] 3.9 Dans l'app : pas de bouton « ✨ IA » sur la fiche (« ✨ Avec l'IA » pour créer reste) ; événements publics
      « à boisson » absents de la liste (sauf invités / organisateurs).
- [ ] 3.10 iPhone Duo : les feuilles (Inviter, QR…) ne passent plus sous la barre verticale.

## 4. Discussions (BETA et navigateur)

- [ ] 4.1 Bloquer : effet immédiat (ses messages disparaissent, aussi en direct et dans les messages à deux ; son vocal
      n'a plus de lecteur) ; mini-profil → « Débloquer ».
- [ ] 4.2 Supprimer un message, une demande de message, retirer une annonce, désépingler : toujours « … ? » Confirmer / Annuler.
- [ ] 4.3 « Signaler » dit « Traité sous 24 h · support@vendrediparty.ch ».
- [ ] 4.4 Micro qui ne démarre pas : « Le micro n'a pas pu démarrer » (plus de blocage).
- [ ] 4.5 Ma note privée : « Effacer » demande confirmation.
- [ ] 4.6 « Plus tard » sur les conditions : une phrase dit pourquoi on ne peut pas continuer (jamais muet).
- [ ] 4.7 Les annonces épinglées gardent une marge en dessous ; invites des Discussions raccourcies.

## 5. Groupes (BETA et navigateur)

- [ ] 5.1 Réglages du groupe (pour son admin) : rôles Co-admin / Organisateur / Membre, « Qui peut… » droit par droit,
      « Accepter chaque nouveau membre », transmettre le groupe.
- [ ] 5.2 Ajouter quelqu'un : numéro dans tous les formats suisses (+41 (0)79…, 0041…, 79… sans le 0) ou 3 lettres du nom.
- [ ] 5.3 Invitation de groupe reçue : « 🚩 Signaler » ; jamais d'invitation d'une personne bloquée.
- [ ] 5.4 « Signaler le groupe » (son nom).
- [ ] 5.5 Lien de groupe ouvert sans compte : aperçu (nom, emoji, couleur, qui invite).

## 6. Pot commun (BETA et navigateur)

- [ ] 6.1 Tes moyens de paiement restent cachés dans un pot tant que tu ne touches pas « Montrer mes moyens de paiement dans ce pot ».
- [ ] 6.2 Conditions demandées avant la première dépense ; « Signaler la dépense / le ticket » (jamais sur ta propre dépense).
- [ ] 6.3 « Rembourser » (plus « Payer » ni carte) ; lien https uniquement **(build)**.
- [ ] 6.4 Personne bloquée : « Personne bloquée », ses titres / notes / tickets cachés, montants gardés.
- [ ] 6.5 « Nouveau lien » et « Retirer » confirmés ; invitation au pot : « Signaler cette invitation ».

## 7. Compte, Réglages, textes (BETA)

- [ ] 7.1 Supprimer le compte : un refus est expliqué (plus « vérifie ta connexion »), contact support ; après suppression,
      plus aucune notification.
- [ ] 7.2 Bandeau des notifications : un seul bouton « Continuer », jamais de relance après un refus.
- [ ] 7.3 Conditions : « 18 ans et plus » toujours visible en bas ; version de l'app sans bar, Pronos ni jeux cachés **(build)**.
- [ ] 7.4 Accord IA version 4 : chaque personne qui utilise l'IA le réaccepte une fois.
- [ ] 7.5 Politique de confidentialité du 23 décembre 2026 (variante de l'app identique web et iPhone, lot E).
- [ ] 7.6 Écran Contacts : un seul bouton ; Zicou du profil absent ; Réglages › Notifications sans section Musique (sauf hôte).
- [ ] 7.7 Page /support : « Signalement : traité sous 24 h ; autre question : réponse sous 48 h ».

## 8. Navigateur seulement : ce qui doit rester INVISIBLE dans l'app et en prod

Allumé sur le site de test, éteint en prod et dans l'app (BETA comprise) par des interrupteurs : vérifie seulement qu'ils
n'apparaissent PAS dans la BETA.
- [ ] 8.1 Agenda (« Qui est libre ? » en calendrier du mois, tutoriel, assistant en 3 étapes).
- [ ] 8.2 Pronos et confettis.
- [ ] 8.3 Souvenirs (appareil photo jetable, story).
- [ ] 8.4 Couverture d'événement (« 🖼️ Changer la couverture »).
- [ ] 8.5 Zicou.

## 9. Reste du choix « b » du 28.11 : à garder ou à rendre ?

Les prénoms reviennent comme avant (1.1). Le reste de ce choix est encore en place, dis-moi pour chacun :
- [ ] 9.1 Tu me connais ? et Le Masque cachés dans l'app (garder caché / rendre avec réponse écrite filtrée + Signaler).
- [ ] 9.2 Fantôme de L'Intrus : 6 mots proposés (garder / revenir au mot tapé).
- [ ] 9.3 Classement Méninges : les autres en « Joueur N » (garder / remettre leur surnom).

## 10. Rien à voir à l'écran (base et serveur)

Les 20 fichiers de prod (`checklist-envoi.md`) : blocage dans le Pot commun et les invitations, filtres (sosies, phrases de
haine), journal d'un compte supprimé anonymisé, purges (recherches 1 h, photos et vocaux 90 jours, soirées Musique 3 jours).
Le 20e (16.12) se voit : un Guest invité voit les résultats d'un mini-sondage après son vote, la carte « Rejoindre aussi le
groupe » montre le surnom de l'organisateur (plus son prénom), l'adresse et la précision du prix passent le filtre.
Tout est déjà actif sur la base de TEST, donc testé par les points ci-dessus ; en prod seulement après ton « Ok prod ».
