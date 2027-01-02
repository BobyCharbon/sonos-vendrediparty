# Tutoriel de la revue Apple — version française (pour l'admin)

Même parcours que la partie B de `notes-for-review.md` (en anglais, jointe en PDF pour Apple), pour la **version 1.0**
(manifeste `docs/app-store/manifeste-v1.md`, décision de l'admin du 16.12) : l'app ne garde que les événements et ce qui
sert à y aller. **Aucun jeu, aucune musique**, ni extension Partager, ni contacts du téléphone (« Mes amis dans Party »),
ni « Ton avis » : ni dans le binaire, ni servis par le serveur à l'app ; le site et Android gardent tout. Chaque **📸**
marque une capture utile. Réécrit le 23.12.2026 (lot E) sur le code de la 1.0 (develop 0e31cf6a) et la prod lue en
lecture seule (état de la démo après les 22 fichiers puis `2026-12-15-demo-redate-apply.sql`).

## 0. Avant la revue

- Compte de démo : **+41 79 000 09 99**, surnom « Apple-test » (Apple Review), rôle **Guest+ (« User+ »)**, profil complet
  avec photo, code fixe (Supabase prod › Auth › Test OTP, valable jusqu'au 31.12.2027). Le code ne s'écrit que dans App
  Store Connect (champ Password), jamais dans le dépôt. CGU retirées par demo-redate (la feuille s'affichera) ; accord IA
  redemandé (version 5, texte de l'app).
- Données de la démo (encadré « À FAIRE AVANT ENVOI » de `notes-for-review.md`) : « Soirée démo Vendredi Party » (sur
  invitation, à 28 jours, Apple-test invité ET co-organisateur, Billets QR allumés sans billet remis, ni prix, ni
  covoiturage, ni Pot commun, ni mini-sondage, discussion allumée), groupe « Démo Apple » (2 membres, 3 messages), un
  message privé de Boby, et la demande de message d'**« Apple-test 2 »** (+41 79 000 00 01, même code, rien en commun avec
  Apple-test). **Aucun Pot commun** préparé ; aucun « Démo Apple · Sondage ».
- Guest+ n'a pas « Publier sans validation » ni « Voir les événements » (il voit les événements publics et ceux où il est
  invité). Groupes libres (22.11) : un événement réservé à « Démo Apple » est publié aussitôt ; un événement public ou
  « Sur invitation » sans groupe attend une validation. Valider vite pendant la revue.
- Si Apple supprime le compte : une reconnexion avec le même numéro crée un compte neuf et vide, sans invitation, groupe ni
  message de démo.

## 1. Plan de l'app

L'app s'ouvre sur **Événements**. Barre d'onglets native, **sans autre onglet** :

| Déconnecté | Connecté | Fait en |
|---|---|---|
| Événements | Événements | page web du site (module Événements) |
| — | Discussions | natif |
| Se connecter | Réglages | natif |

Écrans natifs ouverts depuis Événements : « Créer avec l'IA », discussion de l'événement, pages de groupe, lecteur QR
d'Apple (billets, côté organisation), feuille « Ajouter à Cartes », Calendrier (sondage de dates seulement), feuille de
partage.

**Administration** (comptes de l'équipe seulement ; ni Apple-test ni Apple-test 2, aucun droit d'administration en prod,
lu le 23.12) : section **Administration** des Réglages, selon les droits du compte : **Annonce et maintenance** (bandeau
d'annonce), **Assistant IA** (qui l'utilise, ce que ça coûte ce mois-ci), **Connexions récentes** et **Administration du
groupe** : **Propositions à valider**, **Demandes d'adhésion**, **Membres**, **Rôles et droits**, **Journal des
membres**, **Utilisateurs**, **Signalements** (masquer, avertir, suspendre, bannir), **Annonces admin**, **Catégories et
tags**.

## 2. Se connecter

Pourquoi la connexion d'abord : tout est personnel (invitations, réponses, billets, discussions, groupes, Pot commun).
Un lien d'invitation se lit sans compte (qui invite, l'événement, la date, le nom du lieu, qui vient ; l'adresse exacte
après la réponse) ; répondre demande la connexion ci-dessous.

1. Onglet **Se connecter** › ligne **Se connecter** (« Avec ton numéro : tes événements et tes groupes sur tous tes
   appareils »).
2. Garder **Suisse +41**, taper `079 000 09 99` › **Recevoir un code par SMS**.
3. Taper le code fixe : la connexion part toute seule au 6e chiffre. 📸 (écran du numéro, sans le code)
4. Le dernier onglet devient **Réglages** (profil en tête) ; l'onglet **Discussions** apparaît.

Un nouveau compte complète ensuite son profil : en haut des Réglages, la ligne « Profil à compléter » ouvre « Mon profil » (sur le web, l'étape s'appelle « Faisons connaissance ») : prénom, nom, surnom de 12 caractères au plus, photo facultative.
Pourquoi le nom : Party sert à des soirées réelles, souvent chez quelqu'un ; le nom complet permet aux admins de savoir à
qui est un compte (validation des nouveaux comptes, signalements). Prénom et nom ne sont visibles que par la personne et
les admins (« 🔒 Ton prénom et ton nom ne sont visibles que par toi et les admins »), sauf si elle allume **Afficher mon
nom et prénom** (Réglages › Mon profil, éteint par défaut).

## 3. Événements

### 3.1 La liste
Pastilles **À venir · Sondages · Brouillons · Passés · Filtres** ; en haut à droite **+ Proposer** (sur une deuxième ligne
sur les très petits écrans ; il passe en bas à droite dès qu'on fait défiler), loupe et cloche (Activité) ; **✨ Avec l'IA** sous
l'en-tête (il flotte en bas à droite après défilement). 📸 (liste avec des événements de démo, sans données réelles)

### 3.2 La fiche
De haut en bas : le bandeau « Ne rate rien de cet événement » tant que les notifications de l'iPhone sont éteintes ; la
couverture (seulement si l'événement en a une, posée par l'assistant IA : § 3.4) ; le titre, avec
**💬 Discussion** juste dessous pour ceux qui sont dans la discussion (organisation, **Présent** / **Peut-être**) ;
**📨 Envoyer à un ami** ; la date ; le lieu (« Itinéraire › » seulement si le lieu a une adresse ou un lien de carte :
ce lien, sinon Plans sur l'adresse, hors de l'app ; la Soirée démo, « Chez Boby », n'a ni l'un ni l'autre, donc pas
d'« Itinéraire ») ; « À propos » ; **Ajouter à mon agenda** ; la réponse (« Tu viens ? », « Ta présence » pour
l'organisation, donc pour Apple-test sur la Soirée démo) ; le billet (et le paiement d'un événement payant) ; les
mini-sondages s'il y en a (aucun sur la Soirée démo : § 3.6) ; la carte **Discussion** ; la carte **Invités** ; le
covoiturage ; les infos (prix, places) ; les participants (« Qui vient ? ») ; côté organisation, **Présences** et
**Billets QR** ; « Qui amène quoi » ; **Signaler cet événement** ; puis la **ZONE ORGANISATEUR** (organisateurs).
En-tête : **🔔 Sourdine**, et **Modifier** pour le créateur de l'événement ou un rôle qui a le droit de modifier (« ✨ IA »
n'est jamais sur la fiche dans l'app App Store). Sur la Soirée démo, Apple-test est co-organisateur sans ce droit
(guestplus) : ni **Modifier** ni « Annuler l'événement » (voulu) ; il a **Modifier** sur les événements qu'il crée. La
fiche se met à jour en direct. Un nom ouvre le mini-profil (**Envoyer un message**, **Fiche**, **Bloquer** ·
**Signaler**) ; **Fiche** ouvre la fiche complète, avec **Signaler le profil** et **Signaler la photo**. 📸

### 3.3 Créer avec le formulaire
**+ Proposer** › **Simple** / **Avancé** › Titre, Description, Quand, Où. Le formulaire s'ouvre en « Public + lien » :
pour publier aussitôt, dans **Qui** › « Qui est invité ? », toucher **Sur invitation**, cocher **Démo Apple · 2**, puis
**Publier**. Public, ou sur invitation sans groupe : **Envoyer pour validation** (Guest+ ; un organisateur voit
**Publier**). Sinon **Enregistrer en brouillon**. Premier contenu : feuille des **CGU** à accepter.
La proposition attend dans **Brouillons** (« En attente de validation »).
**Répéter** (sous la date, en Simple comme en Avancé) : seulement avec le droit « Créer des événements récurrents »
(events.recurring : Admin, Co-admin, Modérateur, Organisateur) ; Apple-test (guestplus) et Apple-test 2 (guest) ne le
voient pas. Une date à la fois : la suivante est créée quand la précédente est finie, avec les mêmes réglages et invités
(sans leurs réponses) ; la fiche affiche « 🔁 … ».

### 3.4 Créer avec l'IA
**✨ Avec l'IA** › écran natif « Créer avec l'IA » (1 La soirée · 2 Qui est invité · 3 C'est en ligne) ›
**Décris ton événement** (texte, micro, photo d'une affiche) › **Envoyer** › première fois : feuille d'accord IA, texte de
l'app (version 5 : « Créer avec l'IA » et tickets du Pot commun seulement) (**J'accepte** / **Pas maintenant**) › « L'IA
prépare ton événement… » › éventuelles questions « Il me manque quelques infos » › lieu à confirmer sur la carte ›
**C'est juste ?** › **Oui, continuer** › page web « Qui est invité » : un toucher sur **🌍 Public + lien public**,
**👥 Des groupes** (cocher puis « Publier pour … ») ou **✉️ Sur invitation seulement** publie (ou « Envoyer pour
validation »). L'IA ne choisit jamais qui est invité ni qui voit l'événement, n'allume jamais billets, covoiturage, pot
commun ou annonce au groupe, et ne choisit jamais le mode de paiement (un prix lu par l'IA garde le mode par défaut,
**On me paie**, que l'organisateur change dans **Modifier**). L'IA reçoit ton surnom, les noms de tes groupes,
catégories et étiquettes, les personnes déjà choisies sous un alias (P1, P2…), jamais la liste des membres. 📸 (étape 1)
Couverture : un événement préparé depuis un lien, une photo ou une capture reçoit une image (en haut du récapitulatif
« C'est juste ? » et de la fiche) : l'image de la page, la photo / capture, sinon une affiche dessinée par notre serveur
(titre, date, lieu). Réencodée (métadonnées retirées) et gardée sur notre serveur ; décrit en mots seulement,
l'événement n'en a pas. L'éditeur de couverture du site (photos proposées, image officielle, téléversement) n'est pas
dans l'app ; une couverture se signale avec son événement (**Signaler cet événement**).

### 3.5 Inviter
Carte **Invités** › **+ Inviter** › **Une personne** ou **Plusieurs** (sans limite par défaut, − / + pour les places),
nom du lien facultatif › **Partager le lien…** (ou WhatsApp, Messages, QR code, Copier). Le lien « Plusieurs » est prêt
dès l'ouverture de la feuille ; « Une personne » : le premier toucher crée le lien et peut dire « Lien prêt : touche
encore « Partager le lien… » », le second partage. Chaque invité voit les **chiffres** seulement et gère ses propres liens.
Événement non public : la personne venue par le lien d'un invité attend : la carte **Invités** affiche « … attend ton
accord » (**Accepter** / **Refuser**). Groupes : Réglages › Groupes › un groupe › **Inviter** › **Le lien du groupe**
(WhatsApp, Copier, Autre, code QR). Inviter par numéro (« Inviter le numéro … » d'un groupe ; pour un événement, le champ
numéro n'existe plus avec invites_v2, allumé en prod) : pour une personne sans compte, le numéro n'est gardé que pour lui montrer l'invitation si elle s'inscrit
avec ; jamais envoyé (ni SMS ni message de Party) ; effacé à l'inscription, dans l'heure quand l'invitation n'est plus en
attente, au plus tard 90 jours après (politique de confidentialité). L'app ne lit jamais les contacts du téléphone. 📸
(feuille Inviter)
**↻ Relancer** (organisation, carte Invités repliée) : une notification par jour au plus aux invités sans réponse ;
sans app ni notification, un lien que l'organisateur partage lui-même. Événement complet avec liste d'attente :
« Complet · liste d'attente ouverte », la place libérée va au suivant, prévenu. Lien d'un groupe ouvert sans compte :
nom, emoji, couleur du groupe et surnom de qui invite, jamais les membres. Une personne bloquée ne peut être ni notée
présente ni ajoutée en co-organisatrice ; co-organisateurs proposés seulement parmi les personnes liées.

### 3.6 Répondre
**Présent** · **Peut-être** · **Absent** (le libellé à l'écran est « Absent »). L'heure de chaque réponse s'affiche.
Mini-sondages (juste après la réponse et le billet) : créés dans le formulaire par un rôle qui a le droit « polls.create »
(jamais Guest ni Guest+, donc pas les comptes de démo) ; **aucun sur la Soirée démo**.
Un invité y vote (date fixe : après Présent ou Peut-être, sinon « Réponds Présent ou Peut-être pour voter. »). Résultats
visibles tout de suite, sauf avec « Résultats après vote » : le sondage dit « Les résultats s'affichent après ton vote. »,
puis, une fois le vote fait, « ✓ Ton vote est enregistré. » jusqu'à l'arrivée des résultats.

### 3.7 Sondage de dates
Aucun sondage n'est préparé pour la démo (B4.7) : en créer un (formulaire, « Date à définir »), puis **Sondages** ›
l'événement › **Oui / Si besoin / Non** sur chaque date › **Valider mes dates**. L'organisateur : **Fixer cette date**
(« Fixer la soirée au … ? » demande confirmation). 📸

### 3.8 Agenda
**Ajouter à mon agenda** : sur iPhone, abonnement au calendrier personnel « Vendredi Party » (iOS propose lui-même de
s'abonner, sans autorisation Calendriers) ; l'événement y est, suit ensuite tout changement, et chaque réponse Présent /
Peut-être y ajoute l'événement toute seule. Sondage : après **Valider mes dates**, l'ajout des dates votées passe par le
même abonnement. Le petit lien sous le bouton (« Autre agenda : Google, Outlook… », puis « Pas dans ton agenda ? Le
rajouter ») propose les autres agendas (Google et Outlook dans Safari), le lien à copier ou **Juste cet événement** ; sur
un sondage (« Les dates vont directement dans ton calendrier »), ce dernier met les dates votées directement dans le
calendrier de l'iPhone (seul cas où l'autorisation Calendriers est demandée) et retire les autres une fois la date fixée.
L'app « Agenda » de Party (partage des dispos, liens de réservation) n'est pas dans cette version.

### 3.9 Covoiturage
Carte **Covoiturage** (option de l'organisateur, éteinte sur la Soirée démo) : **🚗 Je conduis** / **🙋 Je cherche une
place**, ville de départ facultative, **Monter** / **Prendre**. Aucun argent.

### 3.10 Billet QR et Cartes Apple
Option « Billets QR » (allumée sur la Soirée démo, AUCUN billet remis d'avance : répondre **Présent**, puis carte
**Billets QR** de la fiche, côté organisateur › **Remettre à tous les présents** ; Apple-test est co-organisateur) :
carte **Ton billet** › **Afficher ›** › QR + badge **Ajouter à l'app Cartes Apple** sur iPhone (feuille PassKit native).
L'organisateur : **Remettre le billet** (une personne) ou **Remettre à tous les présents** (carte **Billets QR**, dont
l'interrupteur s'appelle « Billets à scanner à l'entrée »), ou billet remis tout seul quand il confirme un paiement ;
**📷 Scanner les billets** dans la ZONE ORGANISATEUR, seulement billets allumés (c'est le cas de la Soirée démo). Sans
billets, un événement payant réglé sur place montre à la place **Entrée : arrivées et paiements** (page « Entrée », sans
appareil photo : arrivées et paiements sur place). 📸 (billet + badge Cartes)

### 3.11 Paiement d'un événement (hors de l'app)
Prix par personne d'un événement réel ; mode choisi par l'organisateur dans le formulaire (l'IA ne le choisit jamais :
un prix lu par l'IA garde le mode par défaut, **On me paie**) : **On me paie** (son lien
Revolut, Twint ou IBAN), **Paiement en ligne** (lien https d'une billetterie), **Sur place** (rien dans l'app).
Côté invité, après **Présent** : **Payer [organisateur] · 10 CHF** (en ligne : **Payer en ligne · 10 CHF ↗**) › le lien
s'ouvre hors de l'app › **J'ai payé** (simple note). Côté organisateur : **Reçu ✓** / **Pas reçu** (qui demande « Oui,
pas reçu (la personne est prévenue) ») ; carte **Paiements** : **A payé ✓** pour qui a payé sans le noter, annulable par
**Annuler le paiement** › « Oui, pas payé ». « Paiement ouvert » éteint : « ⏳ 10 CHF · paiement bientôt possible ».
Règle Apple : **3.1.3(e)** (biens et services réels consommés hors de l'app ; pas d'achat intégré). NB : la règle 3.1.5
concerne aujourd'hui les cryptomonnaies ; ne pas la citer à Apple. La Soirée démo est gratuite.

### 3.12 Discussion d'un événement
Option « Discussion de l'événement » (formulaire, ex-« Forum de l'événement ») : **💬 Discussion** sous le titre, ou la carte **Discussion** plus bas (ligne façon
WhatsApp : dernier message, non-lus, cloche des notifications ; toucher la ligne ouvre l'écran natif) ; mêmes règles que
les Discussions. Réservée à l'organisation et aux **Présent** / **Peut-être** ; sondage de dates : ouverte une fois la date
fixée. **@toutlemonde** et les annonces (📣, épinglées) : organisation seulement.

## 4. Discussions
Onglet **Discussions** › « Démo Apple » : texte, photos, vocaux, réponses, réactions. Premier message dans un groupe : CGU ; message direct : CGU dès « Écrire à … ».
**Appui long** sur un message › **Répondre · Copier · Signaler** (case « Joindre les 10 messages précédents » ; la photo
ou le vocal signalé est copié pour les modérateurs). Message direct seulement avec un vrai lien (groupe en commun hors
Membres Vendredi Party, événement non public en commun, organisateur d'un événement auquel on a répondu) ; sinon une
**demande de message** : un seul texte, sans photo, vocal, lien ni numéro. **Demandes** (en haut de la liste) : mini-profil
+ message, **Accepter · Supprimer · Bloquer · Signaler** ; l'expéditeur n'est jamais prévenu d'un refus. Réglages ›
Confidentialité › **Demandes de message** (Tout membre / Personne) et **Confirmations de lecture**. **Nouveau message**
(bouton rose) : suggestions de vrais liens seulement (groupes, personnes croisées à un événement des 60 derniers jours),
recherche par nom (jamais par numéro) ; 2 personnes ou plus = groupe privé, jamais lu par l'administration. Toucher un
nom ou une photo : mini-profil (« Envoyer un message », « Déjà vu N fois », Bloquer · Signaler). Bloquer : les messages
de la personne bloquée disparaissent aussitôt, les modérateurs sont prévenus ; débloquer : Réglages › Confidentialité ›
**Personnes bloquées**. **Ma note privée** (mini-profil ou fiche d'un membre) : 500 caractères, vue par moi seul, jamais
par la personne ni par l'administration. Après « Signaler » : contact pour l'urgent, traité sous 24 h. 📸

## 5. Groupes
Réglages › **Groupes** : mes groupes, **Nouveau groupe**, membres, **Inviter** › **Le lien du groupe** (WhatsApp, Copier, Autre, code QR), « Montrer mon numéro dans ce
groupe » (caché par défaut). Page d'un groupe : **Signaler le groupe** (son nom) et
**Signaler la photo du groupe**. Réglages du groupe (23.11) : l'admin du groupe donne des rôles (co-admin,
organisateur) et choisit qui peut inviter, créer des événements, écrire ou épingler ; accord facultatif de chaque
nouveau membre. « Ajouter quelqu'un » : numéro suisse exact ou 3 lettres d'un nom (jamais la liste des membres) ;
personne trouvée : « Inviter le numéro … » (§ 3.5).

## 6. Réglages
- **Notifications** : un interrupteur par type, par thème (Événements, Discussions des groupes, Comptes et modération,
  Quand j'organise…) ; la lune en haut à droite des Réglages met tout en pause.
- **Pot commun** : dépenses partagées (rien n'est payé dans l'app), scan de ticket (IA facultative, avec accord). On y
  entre par son lien, ou d'office en répondant **Présent** (ou noté Présent par l'organisateur) à un événement dont
  l'organisateur a choisi le pot (on le quitte à tout moment : Réglages › Pot commun › (le pot) › ⋯ › **Quitter ce pot
  commun**) ; les
  membres voient le nom de chacun ; les moyens de paiement de qui a créé le pot ou l'a rejoint par son lien sont
  montrés ; ajouté d'office (événement ou autre membre), ils restent cachés tant qu'il ne choisit pas **Montrer mes
  moyens de paiement dans ce pot**. Aucun pot préparé : Réglages › Pot commun › **Nouveau pot commun** ; « Rembourser » apparaît sur un virement que tu dois : dans le pot, ⋯ (en haut à droite) › **Membres** › « Ajouter quelqu'un » › un prénom › **Ajouter**, puis **Ajouter une dépense** « Payé par » ce membre, puis l'onglet **Soldes** (le pot s'ouvre sur Dépenses, sans « Rembourser ») › **Rembourser**. Un membre ajouté à la main n'a aucun moyen de paiement : la feuille « Rembourser » dit qu'il n'a pas encore rempli son profil de paiement ; IBAN et liens Revolut / Twint n'apparaissent que pour un membre entré avec son propre compte (lien du pot) qui a rempli « Mon profil de paiement ». Ajouter une dépense ou
  une photo de ticket demande les CGU ; chaque dépense et photo de ticket a **Signaler**.
- **Confidentialité** : **Personnes bloquées**, **Conditions d'utilisation** (contact support@vendrediparty.ch),
  « Demandes de message », « Confirmations de lecture », accord **IA de Party** (**Retirer mon accord** / **Donner mon
  accord**), politique de l'app.
- **Gérer mon compte** › écrire **SUPPRIMER** › **Supprimer définitivement mon compte** ; **Se déconnecter** dessous.
📸 (Réglages)

## 7. Ce qui vient du serveur (à assumer devant Apple)
L'onglet Événements = le site `party.bobycharbon.ch` dans une WKWebView ; l'app y reçoit toujours sa version à elle,
pour tous ses utilisateurs : les événements seulement (ni jeux, ni musique, ni bar). Pronos, Agenda (partage des dispos,
liens de réservation), Zicou, Souvenirs et l'éditeur de couverture ne sont pas dans cette version. Natif : barre
d'onglets, Réglages, Discussions (discussions d'événement comprises), Groupes, assistant IA, Pot commun, écran hors ligne,
bandeau d'annonce, lecteur QR, Cartes, Calendrier, notifications. La page n'appelle que les fonctions natives prévues
(`window.PartyNative`) et aucun code natif n'est téléchargé (le JavaScript des pages tourne dans WebKit) ; tout autre
site s'ouvre dans Safari. Toute grosse fonction livrée par le site doit figurer dans
les notes AVANT son ouverture en prod (règle CLAUDE.md, Apple 2.3.1(a)).
