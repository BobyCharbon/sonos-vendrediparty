# Manifeste de la version 1.0 de l'app App Store « PartyStore » (et de sa copie BETA)

Décision de l'admin du 16.12.2026 : « le strict minimum, toute la partie événement : accepter un événement, rejoindre
un événement… ; aucun risque ; les autres fonctions viendront plus tard, mise à jour par mise à jour ». Ses réponses du
même jour aux points limites sont reportées ci-dessous. Ce fichier fait foi pour le code, les notes de revue, la fiche
App Store, App Privacy, l'âge, les CGU et la politique de confidentialité montrées dans l'app.

Le site web et Android gardent TOUT : chaque coupure vaut pour l'app App Store / BETA seulement (« PartyStore » dans
l'User-Agent, en-tête X-Party-Native: ios, `AppConfig.isStoreApp` / `storeLocked`), jamais pour le web.

## DEDANS
- Connexion (téléphone + code SMS), « Faisons connaissance » (profil : prénom, nom, surnom, photo facultative), CGU.
- Réglages natifs : compte, confidentialité, notifications, personnes bloquées, suppression du compte, CGU, politique de
  confidentialité. Assistance : l'e-mail d'assistance dans les CGU et la politique, l'URL /support sur la fiche App Store,
  aucune ligne native.
- Réglages › Administration : seulement pour les comptes de l'équipe (signalements, membres et rôles, journal, annonce,
  coût de l'IA), jamais pour les comptes de démo ; décrite aux examinateurs dans la partie A des notes.
- Événements : liste, recherche, fiche, « + Proposer » (formulaire), Modifier, Inviter (liens, personnes, groupes),
  répondre (Présent / Peut-être / Pas présent), sondage de dates, mini-sondages, co-organisateurs, relances, covoiturage,
  paiement (« On me paie », « Paiement en ligne », « Sur place » : liens externes seulement), « Ajouter à mon agenda »,
  Activité (cloche), discussion de l'événement, groupes (page, lien du groupe).
- Billets QR + carte dans l'app Cartes (Wallet) — gardés par l'admin.
- Discussions : messages directs, demandes de message, discussions de groupe et d'événement — gardées par l'admin.
- Pot commun (et la lecture des reçus) — gardé par l'admin.
- « Créer avec l'IA » (accord explicite, Anthropic) — gardé par l'admin.
- « Signaler » et « Bloquer » partout où un contenu d'un membre s'affiche.

## DEHORS — absent du binaire distribué, ignoré par l'app, refusé par le serveur pour l'app
- Jeux (onglet, parties, codes, QR, salles, stats) et Musique (onglet, écran natif, codes à 6 chiffres, Activité en
  direct, extension PartyWidgets non embarquée, action rapide). Les outils de l'hôte pour la musique et les jeux se
  gèrent sur le site.
- Extension « Partager › Party », « Mes amis dans Party » (contacts du téléphone), « Ton avis » (retours des membres) —
  sortis par l'admin.
- Boîte « Retours » native de l'hôte, Apple TV (aucune version jointe).
- Déjà dehors : Zicou, Agenda, Pronos, confettis, Souvenirs, éditeur de couverture, « Modifier avec l'IA », bar, Purify,
  jeux à boire.
- Aucune phrase « code compilé jamais ouvert » dans les notes : ce code n'est plus dans le binaire distribué.

## Règles de travail
- Couper par des drapeaux et `#if BETA` (pas de suppression de code) ; web et Android intacts.
- Double verrou : le build ignore les onglets et routes coupés, ET le serveur les refuse pour l'app.
- Toute entrée (code, QR, lien universel, notification) vers une fonction coupée ouvre Événements, sans impasse, sans
  message technique ni renvoi au site.
- Déclarations alignées sur le binaire : phrases d'autorisation (Info.plist), capacités, manifeste de confidentialité
  (PrivacyInfo.xcprivacy), App Privacy, âge, notes, CGU et politique de confidentialité montrées dans l'app.
